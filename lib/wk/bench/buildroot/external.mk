# wk's BR2_EXTERNAL tree (PLAN.md K21b-9): its package, and one build fix for the pinned Buildroot.
include $(sort $(wildcard $(BR2_EXTERNAL_WK_PATH)/package/*/*.mk))

# host-python 2.7 cannot build on an arm64 build host (moose): its bundled 2013 libffi's aarch64/sysv.S does not
# assemble, and at 2020.02 the host build is not given the system's libffi, which the target's python is. Upstream
# Buildroot made this change between 2021.02 and 2021.08 (HOST_PYTHON_CONF_OPTS += --with-system-ffi, host-libffi in
# its dependencies); the old tree applied it from here (image/buildroot/external/external.mk, measured 2026-08). This
# file is read after every package's .mk (2020.02 Makefile), so the two appends still reach the recipes, which expand
# them late; the configure step's prerequisites were expanded already, so host-libffi is added to them by a rule of its
# own, order-only as the original is.
HOST_PYTHON_CONF_OPTS += --with-system-ffi
HOST_PYTHON_DEPENDENCIES += host-libffi
$(HOST_PYTHON_TARGET_CONFIGURE): | host-libffi
