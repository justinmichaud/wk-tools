SUMMARY = "A bench board's watchdog and Wi-Fi power save off (wk, PLAN.md K21b-2)"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

inherit systemd allarch
SYSTEMD_SERVICE:${PN} = "wk-watchdog.timer wk-wifi-awake.service"
RDEPENDS:${PN} = "iw"

do_install() {
    install -d ${D}${systemd_system_unitdir}
    # The bench image stays up only while a task holds it: `wk board boot`, a bench or a collection holds
    # /run/wk-keep-running (PLAN.md K21b-4), and without it the board reboots into the same image (its medium holds no
    # other). Checked each minute from
    # 10 minutes after boot, the time `wk board boot` has to see it up and hold it (a first guess; the first live boot
    # measures it).
    cat > ${D}${systemd_system_unitdir}/wk-watchdog.timer <<'UNIT'
[Unit]
Description=wk: reboot unless a task holds /run/wk-keep-running

[Timer]
OnBootSec=10min
OnUnitActiveSec=1min

[Install]
WantedBy=timers.target
UNIT
    cat > ${D}${systemd_system_unitdir}/wk-watchdog.service <<'UNIT'
[Unit]
Description=wk: reboot unless a task holds /run/wk-keep-running
ConditionPathExists=!/run/wk-keep-running

[Service]
Type=oneshot
ExecStart=/bin/systemctl reboot
UNIT
    # brcmfmac's power save gives second-long latencies; the radio stays associated (the tailnet) with it off.
    cat > ${D}${systemd_system_unitdir}/wk-wifi-awake.service <<'UNIT'
[Unit]
Description=wk: Wi-Fi power save off
BindsTo=sys-subsystem-net-devices-wlan0.device
After=sys-subsystem-net-devices-wlan0.device

[Service]
Type=oneshot
ExecStart=/usr/sbin/iw dev wlan0 set power_save off

[Install]
WantedBy=sys-subsystem-net-devices-wlan0.device
UNIT
    # Transparent huge pages at madvise, never always: khugepaged's background collapse under `always` is a night-long
    # drift source, and madvise is what a user's distribution kernel gives WebKit (K21b-17). A tmpfiles.d line, applied at
    # boot by systemd-tmpfiles.
    install -d ${D}${libdir}/tmpfiles.d
    echo 'w /sys/kernel/mm/transparent_hugepage/enabled - - - - madvise' > ${D}${libdir}/tmpfiles.d/wk-bench.conf
}

FILES:${PN} += "${systemd_system_unitdir} ${libdir}/tmpfiles.d"
