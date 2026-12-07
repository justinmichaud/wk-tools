SUMMARY = "A bench board's three systems: the wk-ab script, autoboot.txt and the cmdlines, wkdata and what lives on it, systemd's runtime watchdog (wk, PLAN.md K21b-21)"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

# The script is the file beside this recipe in Tools/yocto/image_extras/ (wk build copies both there).
FILESEXTRAPATHS:prepend := "${THISDIR}:"
SRC_URI = "file://wk-ab.sh"
S = "${WORKDIR}"

inherit systemd deploy
SYSTEMD_SERVICE:${PN} = "data.mount wk-data.service var-lib-tailscale.mount etc-wpa_supplicant.mount var-log-journal.mount var-wk.mount"
# The boot files wk adds beside upstream's (BOOTFILES_DIR_NAME, which the wks's bootimg-partition copies whole into each of
# the three boot partitions): autoboot.txt, which the firmware reads from partition 1 alone (the rescue's boot partition
# is the default; an arm is booted once by `reboot "<n>"`), and the three cmdlines, upstream's with each system's own
# root (WK_DISK, ab.conf; the roots are partitions 2, 5 and 7), chosen by config.txt's [boot_partition=N] filter.
DEPENDS += "rpi-cmdline"
do_deploy[depends] += "rpi-cmdline:do_deploy"
BOOTFILES_DIR_NAME ?= "bootfiles"
WK_DISK ?= "/dev/mmcblk0p"

do_deploy() {
    install -d ${DEPLOYDIR}/${BOOTFILES_DIR_NAME}
    printf '[all]\nboot_partition=1\n' > ${DEPLOYDIR}/${BOOTFILES_DIR_NAME}/autoboot.txt
    for s in r:2 a:5 b:7; do
        sed "s|root=[^ ]*|root=${WK_DISK}${s#*:}|" ${DEPLOY_DIR_IMAGE}/${BOOTFILES_DIR_NAME}/cmdline.txt > ${DEPLOYDIR}/${BOOTFILES_DIR_NAME}/cmdline-${s%%:*}.txt
    done
}
addtask deploy before do_build after do_install
# wkdata is bound over what an image change must not lose: tailscale's state (the node's identity), the Wi-Fi network wk-wifi
# puts in /etc/wpa_supplicant once, the journal (a directory there makes journald's storage persistent), and /var/wk (the
# slots, the payloads, the profiles). The units that read those paths wait for the binds (RequiresMountsFor, the drop-ins).
DATA = "/data"
BINDS = "tailscale:/var/lib/tailscale wpa_supplicant:/etc/wpa_supplicant journal:/var/log/journal wk:/var/wk"

do_install() {
    install -D -m 0755 ${S}/wk-ab.sh ${D}${sbindir}/wk-ab
    install -d ${D}${systemd_system_unitdir}
    cat > ${D}${systemd_system_unitdir}/data.mount <<'UNIT'
[Unit]
Description=wk: wkdata, what an image change must not lose

[Mount]
What=/dev/disk/by-label/wkdata
Where=${DATA}
Type=ext4

[Install]
WantedBy=local-fs.target
UNIT
    cat > ${D}${systemd_system_unitdir}/wk-data.service <<'UNIT'
[Unit]
Description=wk: wkdata's directories, made once
RequiresMountsFor=${DATA}

[Service]
Type=oneshot
ExecStart=/bin/mkdir -p ${DATA}/tailscale ${DATA}/wpa_supplicant ${DATA}/journal ${DATA}/wk

[Install]
WantedBy=local-fs.target
UNIT
    for bind in ${BINDS}; do
        where=${bind#*:}
        unit=$(echo "${where#/}" | sed 's,/,-,g').mount
        cat > ${D}${systemd_system_unitdir}/$unit <<UNIT
[Unit]
Description=wk: $where from wkdata
Requires=wk-data.service
After=wk-data.service

[Mount]
What=${DATA}/${bind%%:*}
Where=$where
Type=none
Options=bind

[Install]
WantedBy=local-fs.target
UNIT
    done
    for unit in tailscaled.service:/var/lib/tailscale wk-wifi.service:/etc/wpa_supplicant wpa_supplicant@.service:/etc/wpa_supplicant; do
        install -d ${D}${systemd_system_unitdir}/${unit%%:*}.d
        printf '[Unit]\nRequiresMountsFor=%s\n' "${unit#*:}" > ${D}${systemd_system_unitdir}/${unit%%:*}.d/wk-ab.conf
    done
    # systemd services the hardware watchdog the firmware hands over (ab.conf's kernel_watchdog_timeout); a hang resets the
    # board, which boots config.txt's slot.
    install -d ${D}${sysconfdir}/systemd/system.conf.d
    printf '[Manager]\nRuntimeWatchdogSec=30s\n' > ${D}${sysconfdir}/systemd/system.conf.d/wk-ab.conf
}

FILES:${PN} += "${systemd_system_unitdir} ${sysconfdir}"
