#!/bin/sh
# OpenSSH's SSH_ASKPASS for a bench board or its rescue (lib/wk/core/machine.py, LAN): the password ssh asks for, from the
# environment wk gives the ssh (WK_SSH_PASSWORD; empty for a Yocto debug image's root), with SSH_ASKPASS_REQUIRE=force so
# that ssh asks this and no terminal. A board holds no credential of wk's and its host keys are never saved (the person,
# 2026-12-07: "we don't need to be secure with the pis").
printf '%s\n' "${WK_SSH_PASSWORD-}"
