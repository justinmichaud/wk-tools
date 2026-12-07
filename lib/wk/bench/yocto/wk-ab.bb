SUMMARY = "A bench board's three systems: the wk-ab script, autoboot.txt and the cmdlines, wkdata and what lives on it, systemd's runtime watchdog (wk, PLAN.md K21b-21)"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

# The script is the file beside this recipe in Tools/yocto/image_extras/ (wk build copies both there).
FILESEXTRAPATHS:prepend := "${THISDIR}:"
SRC_URI = "file://wk-ab.sh"
S = "${WORKDIR}"

inherit systemd deploy
SYSTEMD_SERVICE:${PN} = "data.mount wk-data.service etc-wpa_supplicant.mount var-log-journal.mount var-wk.mount wk-hostname.service wk-wifi.service"
RDEPENDS:${PN} += "wpa-supplicant avahi-daemon"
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
# wkdata is bound over what an image change must not lose: the Wi-Fi network wk-wifi puts in /etc/wpa_supplicant once, the
# journal (a directory there makes journald's storage persistent), and /var/wk (the slots, the payloads, the profiles).
# The units that read those paths wait for the binds (RequiresMountsFor, the drop-ins).
DATA = "/data"
BINDS = "wpa_supplicant:/etc/wpa_supplicant journal:/var/log/journal wk:/var/wk"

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
ExecStart=/bin/mkdir -p ${DATA}/wpa_supplicant ${DATA}/journal ${DATA}/wk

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
    for unit in wpa_supplicant@.service:/etc/wpa_supplicant avahi-daemon.service:${DATA}; do
        install -d ${D}${systemd_system_unitdir}/${unit%%:*}.d
        printf '[Unit]\nRequiresMountsFor=%s\n' "${unit#*:}" > ${D}${systemd_system_unitdir}/${unit%%:*}.d/wk-ab.conf
    done
    # The board's name (K21b-25): wkdata's hostname, which the first install writes (the conf's name), set before avahi
    # announces <name>.local; and the Wi-Fi, the fleet's one network as wpa_passphrase prints it, put on wkdata by the
    # first install and installed once into /etc/wpa_supplicant (bound from wkdata, so it stays), for wpa_supplicant@wlan0.
    cat > ${D}${systemd_system_unitdir}/wk-hostname.service <<'UNIT'
[Unit]
Description=wk: the board's name, from wkdata
RequiresMountsFor=${DATA}
ConditionPathExists=${DATA}/hostname
Before=avahi-daemon.service network.target

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'hostnamectl set-hostname "$(cat ${DATA}/hostname)"'

[Install]
WantedBy=multi-user.target
UNIT
    cat > ${D}${systemd_system_unitdir}/wk-wifi.service <<'UNIT'
[Unit]
Description=wk: the Wi-Fi network put on wkdata at the first install
RequiresMountsFor=${DATA} /etc/wpa_supplicant
ConditionPathExists=${DATA}/wk-wifi.conf
Before=wpa_supplicant@wlan0.service

[Service]
Type=oneshot
ExecStart=/usr/bin/install -D -m 0600 ${DATA}/wk-wifi.conf /etc/wpa_supplicant/wpa_supplicant-wlan0.conf
ExecStart=/bin/rm ${DATA}/wk-wifi.conf

[Install]
WantedBy=multi-user.target
UNIT
    install -d ${D}${sysconfdir}/systemd/system/multi-user.target.wants
    ln -s ${systemd_system_unitdir}/wpa_supplicant@.service ${D}${sysconfdir}/systemd/system/multi-user.target.wants/wpa_supplicant@wlan0.service
    # systemd services the hardware watchdog the firmware hands over (ab.conf's kernel_watchdog_timeout); a hang resets the
    # board, which boots config.txt's slot.
    install -d ${D}${sysconfdir}/systemd/system.conf.d
    printf '[Manager]\nRuntimeWatchdogSec=30s\n' > ${D}${sysconfdir}/systemd/system.conf.d/wk-ab.conf
}

FILES:${PN} += "${systemd_system_unitdir} ${sysconfdir}"
