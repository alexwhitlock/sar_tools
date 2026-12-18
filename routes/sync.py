import hashlib
import json
import time
import gevent
from flask import Blueprint, Response, request, current_app
from db.database import get_connection

bp = Blueprint("sync", __name__)

_POLL_INTERVAL = 0.3    # seconds between DB version checks inside SSE loop
_CONNECT_DELAY = 0.5    # wait before sending init so just-disconnected clients clean up first
_CALTOPO_POLL_INTERVAL = 30  # seconds between CalTopo API polls

# In-memory connection registry: incident_name -> connected client count.
# Safe without locks under gevent (cooperative multitasking; no yields between reads/writes).
_connections: dict = {}

# Per-incident CalTopo poller greenlets: incident_name -> greenlet
_caltopo_pollers: dict = {}

# Per-incident kiosk notification list: incident_name -> [{seq, action, name}, ...]
# Each SSE client tracks its own last-seen seq, so all clients receive all notifications.
_notify_list: dict = {}
_notify_seq: dict = {}   # incident_name -> next sequence number


def push_kiosk_notify(incident_name: str, action: str, name: str):
    """Queue a kiosk check-in/out notification for SSE delivery to all connected clients."""
    seq = _notify_seq.get(incident_name, 0)
    _notify_list.setdefault(incident_name, []).append({"seq": seq, "action": action, "name": name})
    _notify_seq[incident_name] = seq + 1
    # Keep last 50 notifications per incident to bound memory
    if len(_notify_list[incident_name]) > 50:
        _notify_list[incident_name] = _notify_list[incident_name][-50:]


def get_connected_incidents() -> list:
    """Return incident names that currently have at least one SSE client connected."""
    return [name for name, count in _connections.items() if count > 0]


def _get_setting(incident_name: str, key: str) -> str | None:
    with get_connection(incident_name) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None


def _remember_display_tz(incident_name: str, tz_name: str):
    """Store the browser's IANA time zone on the incident (settings.display_tz) so
    snapshots written in the background use the same local time as the UI."""
    if not tz_name:
        return
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(tz_name)  # validate
        if _get_setting(incident_name, "display_tz") == tz_name:
            return
        with get_connection(incident_name) as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES ('display_tz', ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (tz_name,),
            )
            conn.commit()
    except Exception:
        pass  # unknown zone or DB issue: snapshots fall back to UTC


def _get_map_id(incident_name: str) -> str | None:
    """Return the linked CalTopo map ID for this incident, or None if not set."""
    return _get_setting(incident_name, "linked_caltopo_map_id")


def _bump_version(incident_name: str):
    """Increment sync_state.version to signal connected SSE clients to reload."""
    with get_connection(incident_name) as conn:
        conn.execute("UPDATE sync_state SET version = version + 1 WHERE id = 1")
        conn.commit()


def _caltopo_poll_loop(incident_name: str, app):
    """
    Background greenlet: polls CalTopo every _CALTOPO_POLL_INTERVAL seconds, using
    the incident's own CalTopo mode (online, or offline = CalTopo Desktop).
    When assignment data changes (and on the first poll) it refreshes the local
    assignments_cache, writes an HTML snapshot (picked up by the USB backup), and
    bumps sync_state.version so SSE clients reload.
    Exits automatically when the last SSE client disconnects from this incident.
    """
    from routes.caltopo import get_assignments_for_map
    from routes.snapshot import snapshot_incident_async
    from db.assignments_repo import upsert_assignments_from_caltopo

    last_hash = None

    with app.app_context():
        while _connections.get(incident_name, 0) > 0:
            time.sleep(_CALTOPO_POLL_INTERVAL)

            if _connections.get(incident_name, 0) <= 0:
                break

            map_id = _get_map_id(incident_name)
            if not map_id:
                continue

            try:
                mode = _get_setting(incident_name, "caltopo_mode") or "online"
                assignments = get_assignments_for_map(map_id, mode=mode)
                h = hashlib.md5(
                    json.dumps(assignments, sort_keys=True).encode()
                ).hexdigest()

                if h != last_hash:
                    # Includes the first poll, so a snapshot exists that reflects
                    # CalTopo as of when the incident was opened.
                    upsert_assignments_from_caltopo(incident_name, assignments)
                    snapshot_incident_async(incident_name)
                    if last_hash is not None:
                        _bump_version(incident_name)

                last_hash = h
            except Exception:
                pass  # transient CalTopo errors — try again next cycle


def _on_connect(incident_name: str, app):
    _connections[incident_name] = _connections.get(incident_name, 0) + 1

    if incident_name not in _caltopo_pollers:
        _caltopo_pollers[incident_name] = gevent.spawn(
            _caltopo_poll_loop, incident_name, app
        )


def _on_disconnect(incident_name: str):
    count = _connections.get(incident_name, 0) - 1
    if count <= 0:
        _connections.pop(incident_name, None)
        g = _caltopo_pollers.pop(incident_name, None)
        if g:
            g.kill()
    else:
        _connections[incident_name] = count


def _get_version(incident_name: str) -> int:
    with get_connection(incident_name) as conn:
        return conn.execute("SELECT version FROM sync_state WHERE id = 1").fetchone()[0]


def _msg(type: str, **kwargs) -> str:
    return f"data: {json.dumps({'type': type, **kwargs})}\n\n"


def _event_stream(incident_name: str, app):
    _on_connect(incident_name, app)
    try:
        # Brief pause: lets any just-disconnected client (refresh/tab switch) clean up
        # before we count, so init reports the correct user count.
        time.sleep(_CONNECT_DELAY)

        last_version = _get_version(incident_name)
        last_users = _connections.get(incident_name, 1)
        # Start from current seq so we don't replay old notifications on connect
        last_notify_seq = _notify_seq.get(incident_name, 0)
        yield _msg("init", users=last_users)

        while True:
            time.sleep(_POLL_INTERVAL)

            version = _get_version(incident_name)
            users = _connections.get(incident_name, 1)

            # Deliver any kiosk notifications queued since last poll
            for n in _notify_list.get(incident_name, []):
                if n["seq"] >= last_notify_seq:
                    yield _msg("kiosk_notify", action=n["action"], name=n["name"])
                    last_notify_seq = n["seq"] + 1

            if version != last_version:
                last_version = version
                last_users = users
                yield _msg("sync", users=users)
            elif users != last_users:
                last_users = users
                yield _msg("users", users=users)
            else:
                # Always yield every poll cycle so client disconnects are detected
                # within _POLL_INTERVAL rather than waiting for the next real event.
                yield ": k\n\n"
    finally:
        _on_disconnect(incident_name)


@bp.route("/api/sync/stream")
def stream():
    incident_name = request.args.get("incidentName", "").strip()
    if not incident_name:
        return {"error": "incidentName required"}, 400

    _remember_display_tz(incident_name, request.args.get("tz", "").strip())

    app = current_app._get_current_object()
    return Response(
        _event_stream(incident_name, app),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering if behind a proxy
        },
    )
