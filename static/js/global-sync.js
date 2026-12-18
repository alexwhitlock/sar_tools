/* global-sync.js
 * Real-time sync via Server-Sent Events.
 * Only runs when an incident is selected.
 * EventSource handles reconnection automatically on network drops.
 */

import { loadTeams } from "./teams.js";
import { loadPersonnel } from "./personnel.js";
import { loadAssignments } from "./assignments.js";
import { syncLive, syncOffline, syncStop, onSyncNow } from "./sync-indicator.js";
import { refreshCommsTeams, refreshLogPanels } from "./logging.js";
import { showToast } from "./toast.js";

const SSE_RETRY_DELAY_MS = 5_000;
const TAB_IDS = ["home", "assignments", "personnel", "teams", "logging"];

let _sse = null;
let _sseRetryTimer = null;

function hasIncident() {
  const sel = document.getElementById("incidentSelect");
  return sel ? sel.value.trim() !== "" : false;
}

function incidentName() {
  return document.getElementById("incidentSelect")?.value.trim() ?? "";
}

async function syncAll() {
  await Promise.allSettled([loadTeams(), loadPersonnel(), loadAssignments()]);
  refreshCommsTeams();
  refreshLogPanels();
}

function startSSE() {
  if (_sse) return;
  if (!hasIncident()) return;

  // tz: the browser's time zone, stored on the incident so server-side snapshots
  // show the same local times as the UI.
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  const url = `/api/sync/stream?incidentName=${encodeURIComponent(incidentName())}&tz=${encodeURIComponent(tz)}`;
  _sse = new EventSource(url);

  _sse.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    syncLive(msg.users);
    if (msg.type === "init") {
      TAB_IDS.forEach(id => document.getElementById(id)?.classList.remove("offline"));
      syncAll(); // always catch up on reconnect regardless of visibility
      window.dispatchEvent(new CustomEvent("sar:online"));
    } else if (msg.type === "sync") {
      if (document.visibilityState !== "hidden") syncAll();
    } else if (msg.type === "kiosk_notify") {
      showToast(msg.name, msg.action);
    }
  };

  _sse.onerror = () => {
    closeSSE();
    syncOffline();
    TAB_IDS.forEach(id => document.getElementById(id)?.classList.add("offline"));
    window.dispatchEvent(new CustomEvent("sar:offline"));
    _sseRetryTimer = setTimeout(() => {
      _sseRetryTimer = null;
      if (hasIncident()) startSSE();
    }, SSE_RETRY_DELAY_MS);
  };
}

function closeSSE() {
  if (_sse) { _sse.close(); _sse = null; }
  if (_sseRetryTimer) { clearTimeout(_sseRetryTimer); _sseRetryTimer = null; }
}

function stopSSE() {
  closeSSE();
  syncStop();
  TAB_IDS.forEach(id => document.getElementById(id)?.classList.remove("offline"));
}

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && hasIncident()) {
    syncAll();
    if (!_sse && !_sseRetryTimer) startSSE();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  const sel = document.getElementById("incidentSelect");
  if (sel) {
    sel.addEventListener("change", () => {
      stopSSE();
      if (hasIncident()) { syncAll(); startSSE(); }
    });
  }

  onSyncNow(() => {
    if (!hasIncident()) return;
    syncAll();
  });

  window.addEventListener("sar:incident-selected", () => {
    stopSSE();
    if (hasIncident()) { syncAll(); startSSE(); }
  });

  if (hasIncident()) { syncAll(); startSSE(); }
});
