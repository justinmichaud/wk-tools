#!/usr/bin/env python3
"""/etc/kcpassword, the file a Mac's loginwindow reads the password of `autoLoginUser` from, made from a credential.

    kcpassword.py <the store's file> <the file to write>

The xcode role runs it on the controller (quiet.yml) and copies what it wrote. The file is the password's UTF-8
bytes and a zero byte, padded with zero bytes to a multiple of 12 and XOR-ed with a repeating key of 11 bytes: the
rule of pycreateuserpkg's `generate`
(https://github.com/gregneagle/pycreateuserpkg/blob/main/locallibs/kcpassword.py) and of brunerd's setAutoLogin
(https://github.com/brunerd/macAdminTools/blob/main/Scripts/setAutoLogin.sh), read 2026-12-01. The earlier rule
(Gavin Brock's: no zero byte, a multiple of 11) stopped logging in at macOS 10.15. It hides nothing: the file is
root's, mode 0600, on a Mac that holds nothing of a person's. Standalone: it imports nothing of wk."""

import os
import sys

KEY = bytes.fromhex("7d895223d2bcddeaa3b91f")
BLOCK = 12


def encode(password):
    plain = password.encode() + b"\0"
    plain += b"\0" * (-len(plain) % BLOCK)
    return bytes(byte ^ KEY[n % len(KEY)] for n, byte in enumerate(plain))


def main(argv):
    with open(argv[1]) as f:
        text = f.read()
    # A file of the store is its value and one newline (lib/wk/creds/store.py).
    with os.fdopen(os.open(argv[2], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(encode(text[:-1] if text.endswith("\n") else text))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
