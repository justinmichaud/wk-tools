################################################################################
#
# wk-tailscale: Tailscale's static release for 32-bit ARM, at the pin and checksum of wk's Yocto recipe
# (lib/wk/bench/yocto/wk-tailscale.bb), and the boot scripts that spend wk-wifi.conf and wk-tailnet (`wk build --help`).
#
################################################################################

WK_TAILSCALE_VERSION = 1.102.2
WK_TAILSCALE_SOURCE = tailscale_$(WK_TAILSCALE_VERSION)_arm.tgz
WK_TAILSCALE_SITE = https://pkgs.tailscale.com/stable
WK_TAILSCALE_LICENSE = BSD-3-Clause

define WK_TAILSCALE_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/tailscale $(TARGET_DIR)/usr/bin/tailscale
	$(INSTALL) -D -m 0755 $(@D)/tailscaled $(TARGET_DIR)/usr/sbin/tailscaled
	$(INSTALL) -D -m 0755 $(WK_TAILSCALE_PKGDIR)/S41wk-wifi $(TARGET_DIR)/etc/init.d/S41wk-wifi
	$(INSTALL) -D -m 0755 $(WK_TAILSCALE_PKGDIR)/S99wk-tailnet $(TARGET_DIR)/etc/init.d/S99wk-tailnet
endef

$(eval $(generic-package))
