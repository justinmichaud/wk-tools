SUMMARY = "Tailscale, and a board's first join to the tailnet over Wi-Fi from two files on its boot partition (wk, PLAN.md K21b-2)"
# Tailscale's own licence; its release tarball carries no copy, so the checksum is over poky's common text.
LICENSE = "BSD-3-Clause"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/BSD-3-Clause;md5=550794465ba0ec5312d6919e203a55f9"

# Upstream's static release, at the old tree's pin and checksums (image/yocto/meta-wk-tailnet, which put it in its board
# images): no layer of Tools/yocto/rpi/manifest.xml has a tailscale recipe (poky d4576e3c, meta-openembedded ae7dfb12,
# meta-webkit c2ff9fad, read 2026-12-06).
PV = "1.102.2"
TS_ARCH = "unsupported"
TS_ARCH:aarch64 = "arm64"
TS_ARCH:arm = "arm"
COMPATIBLE_HOST = "(aarch64|arm).*-linux"
SRC_URI = "https://pkgs.tailscale.com/stable/tailscale_${PV}_${TS_ARCH}.tgz;name=${TS_ARCH}"
SRC_URI[arm64.sha256sum] = "2b64e9ade7e73034b5ec9e9bcd537f5ddd14ae3abb435e57e929e7486ae42660"
SRC_URI[arm.sha256sum] = "4d514c8659f21aa21b11c10200e25c38e1f5400d3b0c5bc17560b2f7d9c5c676"
S = "${WORKDIR}/tailscale_${PV}_${TS_ARCH}"

inherit systemd
SYSTEMD_SERVICE:${PN} = "tailscaled.service wk-wifi.service wk-tailnet.service"
# The image's boot partition, by wic's label (sdimage-raspberrypi.wks: `--label boot`): bench.conf leaves /boot out of the
# image's fstab, whose device names are the SD card's, so the units mount it themselves, on whatever medium it is.
# BitBake expands ${BOOT} in the function below before the shell runs it, so the quoted here-documents carry it.
BOOT = "/run/wk/boot"
# tailscaled programs the firewall with iptables; the Wi-Fi is wpa_supplicant's, and its lease the image's dhcpcd's.
RDEPENDS:${PN} = "iptables wpa-supplicant"

# Prebuilt, static and stripped by upstream.
INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
INSANE_SKIP:${PN} += "already-stripped ldflags buildpaths"
do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -D -m 0755 ${S}/tailscale ${D}${bindir}/tailscale
    install -D -m 0755 ${S}/tailscaled ${D}${sbindir}/tailscaled
    # Upstream's own unit and defaults, from the tarball.
    install -D -m 0644 ${S}/systemd/tailscaled.service ${D}${systemd_system_unitdir}/tailscaled.service
    install -D -m 0644 ${S}/systemd/tailscaled.defaults ${D}${sysconfdir}/default/tailscaled
    install -d ${D}${localstatedir}/lib/tailscale

    cat > ${D}${systemd_system_unitdir}/run-wk-boot.mount <<'UNIT'
[Unit]
Description=wk: the boot partition, where a person puts files at flash time

[Mount]
What=/dev/disk/by-label/boot
Where=${BOOT}
Type=vfat
UNIT

    # The Wi-Fi network: wk-wifi.conf (wpa_supplicant's network block, as `wpa_passphrase <ssid> <password>` prints it)
    # becomes wpa_supplicant's for wlan0, before wpa_supplicant@wlan0 starts, once.
    cat > ${D}${systemd_system_unitdir}/wk-wifi.service <<'UNIT'
[Unit]
Description=wk: the Wi-Fi network put on the boot partition at flash time
RequiresMountsFor=${BOOT}
ConditionPathExists=${BOOT}/wk-wifi.conf
Before=wpa_supplicant@wlan0.service

[Service]
Type=oneshot
ExecStart=/usr/bin/install -D -m 0600 ${BOOT}/wk-wifi.conf /etc/wpa_supplicant/wpa_supplicant-wlan0.conf
ExecStart=/bin/rm ${BOOT}/wk-wifi.conf

[Install]
WantedBy=multi-user.target
UNIT
    install -d ${D}${sysconfdir}/systemd/system/multi-user.target.wants
    ln -s ${systemd_system_unitdir}/wpa_supplicant@.service ${D}${sysconfdir}/systemd/system/multi-user.target.wants/wpa_supplicant@wlan0.service

    # The join: wk-tailnet is one line, `<the board's name> <a one-off auth key tagged as the servers are>`, as a Mac's
    # join line carries both. The name becomes the hostname and the node's; Tailscale SSH, as on every Linux machine of the
    # fleet; the key goes by a file, since argv is readable by all in /proc.
    cat > ${D}${sbindir}/wk-tailnet-join <<'SCRIPT'
#!/bin/sh
set -e
read -r name key < ${BOOT}/wk-tailnet
umask 077
printf '%s\n' "$key" > /run/wk-tailnet-key
hostnamectl set-hostname "$name"
tailscale up --ssh --auth-key=file:/run/wk-tailnet-key --hostname="$name"
rm -f /run/wk-tailnet-key ${BOOT}/wk-tailnet
SCRIPT
    chmod 0755 ${D}${sbindir}/wk-tailnet-join
    cat > ${D}${systemd_system_unitdir}/wk-tailnet.service <<'UNIT'
[Unit]
Description=wk: join the tailnet with the line put on the boot partition at flash time
RequiresMountsFor=${BOOT}
ConditionPathExists=${BOOT}/wk-tailnet
Requires=tailscaled.service
After=tailscaled.service

[Service]
Type=oneshot
ExecStart=/usr/sbin/wk-tailnet-join

[Install]
WantedBy=multi-user.target
UNIT
}

FILES:${PN} += "${systemd_system_unitdir} ${sysconfdir} ${localstatedir}/lib/tailscale"
