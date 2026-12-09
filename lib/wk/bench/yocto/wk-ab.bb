SUMMARY = "A bench board's three systems: the wk-ab script, autoboot.txt and the cmdlines, wkdata and what lives on it, systemd's runtime watchdog (wk, PLAN.md K21b-21)"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

# The script is the file beside this recipe in Tools/yocto/image_extras/ (wk build copies both there).
FILESEXTRAPATHS:prepend := "${THISDIR}:"
SRC_URI = "file://wk-ab.sh"
S = "${WORKDIR}"

inherit systemd deploy
SYSTEMD_SERVICE:${PN} = "data.mount wk-data.service var-log-journal.mount var-wk.mount wk-hostname.service wk-wifi.service"
RDEPENDS:${PN} += "wpa-supplicant avahi-daemon"
# The boot files wk adds beside upstream's (BOOTFILES_DIR_NAME, which the wks's bootimg-partition copies whole into each of
# the three boot partitions): autoboot.txt, which the firmware reads from partition 1 alone (the rescue's boot partition
# is the default; an arm is booted once by `reboot "<n>"`), and the three cmdlines, upstream's with each system's own
# root (WK_DISK, ab.conf; the roots are partitions 2, 5 and 7), chosen by config.txt's [boot_partition=N] filter.
DEPENDS += "rpi-cmdline"
do_deploy[depends] += "rpi-cmdline:do_deploy"
BOOTFILES_DIR_NAME ?= "bootfiles"
WK_DISK ?= "/dev/mmcblk0p"
# The EEPROM (K21b-24), on the Pi 4 and 5 (the Pi 3 has none): the update the first install copies onto the rescue's own
# boot partition under the bootloader's names, for its next boot to apply (recovery.bin, run by the ROM from an SD card;
# self-update from any other medium) before the medium can be the default boot at all (a one-shot `reboot "3"` from an
# SD rescue walks the card's own partitions, never another device: PARTITION_WALK). Made here with upstream's own tools
# from the firmware rpi-eeprom carries (ab.conf stages its /usr/bin into this recipe's sysroot): that firmware's default
# config, less its boot order, plus wk's: the bench medium first, then the rescue's (the Pi 4's USB then SD; the Pi 5's
# USB, SD, then NVMe), and the bootloader's watchdog, which resets a board whose kernel does not start within 60 s into
# the default partition, the rescue. Deployed as wk-* so no boot partition of the image is itself an update; the config
# beside them, readable. The digest's timestamp is the build's (not SOURCE_DATE_EPOCH's, the source's date: a self-update
# refuses a config older than the EEPROM's).
WK_EEPROM ?= ""
WK_EEPROM:raspberrypi4 = "2711"
WK_EEPROM:raspberrypi5 = "2712"
WK_BOOT_ORDER:raspberrypi4 = "0xf14"
WK_BOOT_ORDER:raspberrypi5 = "0xf614"
# The Pi 5's supply (the person's, 2026-12-08: the board died within a minute of a stream to its bus-powered USB SSD under
# an image without usb_max_current_enable=1): the bootloader told to skip USB-PD and take the supply for a 5 A one, which
# lets the ports 1.6 A, from the EEPROM and so under every slot's image, the first one too. The Pi 4 has no such limit.
WK_PSU_MAX_CURRENT ?= ""
WK_PSU_MAX_CURRENT:raspberrypi5 = "5000"
DEPENDS:append:raspberrypi4 = " rpi-eeprom"
DEPENDS:append:raspberrypi5 = " rpi-eeprom"
inherit python3native

do_deploy() {
    install -d ${DEPLOYDIR}/${BOOTFILES_DIR_NAME}
    printf '[all]\nboot_partition=1\n' > ${DEPLOYDIR}/${BOOTFILES_DIR_NAME}/autoboot.txt
    for s in r:2 a:5 b:7; do
        sed "s|root=[^ ]*|root=${WK_DISK}${s#*:}|" ${DEPLOY_DIR_IMAGE}/${BOOTFILES_DIR_NAME}/cmdline.txt > ${DEPLOYDIR}/${BOOTFILES_DIR_NAME}/cmdline-${s%%:*}.txt
    done
    if [ -n "${WK_EEPROM}" ]; then
        firmware=${STAGING_DIR_HOST}${base_libdir}/firmware/raspberrypi/bootloader-${WK_EEPROM}/latest
        image=$(ls ${firmware}/pieeprom-*.bin | sort | tail -n 1)
        out=${DEPLOYDIR}/${BOOTFILES_DIR_NAME}
        ${PYTHON} ${STAGING_BINDIR}/rpi-eeprom-config ${image} | sed '/^BOOT_ORDER=/d; /^BOOT_WATCHDOG_TIMEOUT=/d; /^PSU_MAX_CURRENT=/d' > ${out}/wk-eeprom.txt
        printf '\n[all]\nBOOT_ORDER=%s\nBOOT_WATCHDOG_TIMEOUT=60\n' "${WK_BOOT_ORDER}" >> ${out}/wk-eeprom.txt
        [ -z "${WK_PSU_MAX_CURRENT}" ] || printf 'PSU_MAX_CURRENT=%s\n' "${WK_PSU_MAX_CURRENT}" >> ${out}/wk-eeprom.txt
        ${PYTHON} ${STAGING_BINDIR}/rpi-eeprom-config --out ${out}/wk-pieeprom.upd --config ${out}/wk-eeprom.txt ${image}
        env -u SOURCE_DATE_EPOCH sh ${STAGING_BINDIR}/rpi-eeprom-digest -i ${out}/wk-pieeprom.upd -o ${out}/wk-pieeprom.sig
        install -m 0644 ${firmware}/recovery.bin ${out}/wk-recovery.bin
    fi
}
addtask deploy before do_build after do_install
# wkdata is bound over what an image change must not lose: the journal (a directory there makes journald's storage
# persistent) and /var/wk (the slots, the payloads, the profiles); the Wi-Fi network is wk-wifi's, read from wkdata itself.
# The units that read those paths wait for the binds (RequiresMountsFor, the drop-ins).
DATA = "/data"
BINDS = "journal:/var/log/journal wk:/var/wk"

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
DefaultDependencies=no
After=data.mount
Before=local-fs.target
Conflicts=shutdown.target

[Service]
Type=oneshot
ExecStart=/bin/mkdir -p ${DATA}/journal ${DATA}/wk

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
    install -d ${D}${systemd_system_unitdir}/avahi-daemon.service.d
    printf '[Unit]\nRequiresMountsFor=%s\n' "${DATA}" > ${D}${systemd_system_unitdir}/avahi-daemon.service.d/wk-ab.conf
    # dhcpcd without its link-local fallback: where the lease is slow it takes a 169.254 address, then the lease's while
    # avahi is still probing its name, and avahi takes that flip for another host's and renames itself (the Pi 5,
    # 2026-12-09 15:31: "Host name conflict, retrying with rpi5-2", then rpi5-3.local, which no builder asks for; nobody
    # else answered rpi5.local). The unit's own command, with --noipv4ll.
    install -d ${D}${systemd_system_unitdir}/dhcpcd.service.d
    printf '[Service]\nExecStart=\nExecStart=/sbin/dhcpcd -q --nobackground --noipv4ll\n' > ${D}${systemd_system_unitdir}/dhcpcd.service.d/wk-ab.conf
    # The board's name (K21b-25): wkdata's hostname, which the first install writes (the conf's name), set before avahi
    # announces <name>.local: /etc/hostname and the kernel's, by hostname(1), not hostnamectl (which waits on dbus and
    # hostnamed, neither up this early: the Pi 4's first boot, 2026-12-08); and the Wi-Fi, the fleet's one network as
    # wpa_passphrase prints it, put on wkdata by the first install and installed into /etc/wpa_supplicant at every boot
    # (wk-wifi below), for wpa_supplicant@wlan0. wk-data.service above sits before local-fs.target without the
    # default dependencies, or sysinit.target, local-fs.target, the binds and it form a cycle that systemd breaks by
    # dropping tmpfiles-setup and local-fs from the boot (the same first boot: logind, hostnamed, resolved, polkit and
    # chronyd all failed for it).
    cat > ${D}${systemd_system_unitdir}/wk-hostname.service <<'UNIT'
[Unit]
Description=wk: the board's name, from wkdata
RequiresMountsFor=${DATA}
ConditionPathExists=${DATA}/hostname
Before=avahi-daemon.service network.target

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'cp ${DATA}/hostname /etc/hostname && hostname -F /etc/hostname'

[Install]
WantedBy=multi-user.target
UNIT
    # The network stays on wkdata and is installed into the running root at every boot (no bind of /etc/wpa_supplicant to
    # depend on, and nothing a boot can lose: the Pi 4's first image lost its Wi-Fi on its second boot, 2026-12-08).
    cat > ${D}${systemd_system_unitdir}/wk-wifi.service <<'UNIT'
[Unit]
Description=wk: the Wi-Fi network from wkdata, the fleet's one
RequiresMountsFor=${DATA}
ConditionPathExists=${DATA}/wk-wifi.conf
Before=wpa_supplicant@wlan0.service network.target

[Service]
Type=oneshot
ExecStart=/usr/bin/install -D -m 0600 ${DATA}/wk-wifi.conf /etc/wpa_supplicant/wpa_supplicant-wlan0.conf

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
