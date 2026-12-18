SAR Tools - Local Docker Deployment
====================================

Runs SAR Tools as a Docker container on a Windows PC, accessible to all
devices on the same LAN. CalTopo Desktop runs natively on the same PC
(not containerized) — SAR Tools talks to it over host.docker.internal.


PREREQUISITES
-------------
- Docker Desktop for Windows (https://www.docker.com/products/docker-desktop/)
  Settings > General > enable "Start Docker Desktop when you log in"
- A config.json with your API credentials (see config_template.json)
- CalTopo Desktop installed and running on this PC (caltopo.com/downloads),
  listening on localhost:8080


FOLDER LAYOUT (after install)
------------------------------
%USERPROFILE%\sar_tools_local_docker\               <- management scripts
  docker-compose.sar-tools.yml
  update_sar_tools.bat
  restart_sar_tools.bat
  setup.bat
  usb-backup.ps1
  config_template.json
  .env
  README.txt

%USERPROFILE%\sar-tools\                             <- SAR Tools data
  config.json                                        <- your credentials
  data\incidents\                                    <- incident databases
  html_backups\                                      <- HTML snapshots


FIRST INSTALL ON A NEW PC
--------------------------
1. Run push_to_pc.bat from the USB stick — choose (N)ew install
   Creates %USERPROFILE%\sar_tools_local_docker\ and copies scripts
2. Run setup.bat as Administrator
   Creates sar-tools\ data folders, sets browser policies,
   creates USB backup Task Scheduler task
3. Install and start CalTopo Desktop on this PC (listens on localhost:8080)
4. Edit %USERPROFILE%\sar-tools\config.json with your credentials
   (CALTOPO_OFFLINE_URL should stay http://host.docker.internal:8080 —
   SAR Tools runs in a container, so it reaches CalTopo on the host through
   host.docker.internal, not localhost)
5. Double-click update_sar_tools.bat


ACCESSING THE APP
-----------------
SAR Tools:  http://<host-ip>:5000
CalTopo:    http://localhost:8080 (this PC only, native app)

To find the host IP: open Command Prompt and run "ipconfig"
Look for the IPv4 address on your local network adapter (e.g. 192.168.1.x).


UPDATING SAR TOOLS (code updates)
----------------------------------
Double-click update_sar_tools.bat. Pulls latest from GitHub, rebuilds
the image, and restarts the container.


UPDATING CALTOPO
----------------
Download and install the latest CalTopo Desktop from caltopo.com/downloads.


UPDATING DEPLOYMENT FILES (scripts, compose files, etc.)
---------------------------------------------------------
Run push_to_pc.bat from the USB stick — choose (U)pdate.
Then run update_sar_tools.bat as normal.


START / STOP / RESTART
-----------------------
Restart SAR Tools:  double-click restart_sar_tools.bat
View SAR logs:      docker compose -f docker-compose.sar-tools.yml -p sar-tools logs -f


USB BACKUP
----------
SAR Tools automatically snapshots each incident to sar-tools\html_backups\
(last 3 kept). If a USB stick labelled "sar-tools-backup" is plugged in,
snapshots are mirrored to it automatically in the background (no window: the
"SAR Tools USB Backup" task created by setup.bat runs "whether user is logged
on or not" with no stored password and no time limit). usb-backup.ps1 is NOT in
the Docker image, so update_sar_tools.bat does not update it: use
push_to_pc.bat (U), and re-run setup.bat as Administrator if setup.bat changed.
The USB files
are readable in any browser on any PC — no server needed.


WINDOWS UPDATE CHECKLIST
-------------------------
After any Windows update on this PC, verify:
  1. Docker Desktop starts cleanly
  2. SAR Tools is running:  http://localhost:5000
  3. CalTopo Desktop is running: http://localhost:8080
  4. USB backup task ran recently (check Task Scheduler)
