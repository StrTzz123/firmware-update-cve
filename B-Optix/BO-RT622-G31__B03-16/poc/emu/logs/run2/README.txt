Run 2 (2026-12-29 03:16-03:28 CST), same VM recipe, commands staged one by one.
guest.log: lab cmd 1-11. Relevant excerpts:
  cmd 2  - first forgery with the vendor trailer reused (CRC not restamped): ubus fwupdate test -> check_code -5, no .signature written
  cmd 4  - OTA check over plain HTTP (first request to the lab server on port 80, Host: update.snr.systems)
  cmd 5  - same forgery after the CRC restamp -> check_code -10 (only the missing partition table of the emulator)
  cmd 6  - after insmod mtd.ko + bind mount of /proc/mtd: vendor image check_code 0, forged image check_code 0, sysupgrade -T exit 0
  cmd 8/10 - OTA with archive=1 (zip) payload: download ok, fwupdated 'Data not found', error_code 3 (cause not identified)
  cmd 11 - OTA with archive=0 (plain image): error_code 0, device ran sysupgrade -F and rebooted (QEMU exit)
http_server.log: every HTTP request the lab servers received (port 8000 lab files, port 80 "update.snr.systems").
