#!/usr/bin/env python3
"""ssh's KnownHostsCommand: the ssh host keys the tailnet publishes for a node, as known_hosts lines.

    KnownHostsCommand <this file> %H

ssh runs it at each connection with the name it looks the host up by (%H: the HostName or HostKeyAlias, `[name]:port`
off port 22) and adds what it prints to the keys its known_hosts files hold; any one that matches is the host's. A
node joined with `tailscale up --ssh` puts the keys its Tailscale SSH server presents into its Hostinfo, which the
coordination server hands every peer and `tailscale status --json` shows as each peer's `sshHostKeys`: this prints
those, the trust `tailscale ssh` itself gives them (cmd/tailscale/cli/ssh.go). A reinstalled node publishes its new
keys as it joins, so nobody edits a known_hosts after a reinstall.

A name is a node's only by the tailnet's own record of it: its MagicDNS name, whole or as the label before this
tailnet's suffix, or one of its Tailscale addresses; never its self-reported hostname, which any node chooses. A git
host that publishes its own ssh host keys over HTTPS (PUBLISHED: GitHub's /meta, which its documentation names as the
source of its fingerprints) is answered those, fetched at each connection and kept nowhere, and one that publishes
none is answered the keys pinned here (PINNED: Igalia's GitLab), so a clone of an ssh address works on a machine whose
known_hosts never saw the host and nobody answers a first-use prompt. A name that is none of these prints nothing,
and ssh goes on with its files. Standalone: it imports nothing of wk, and ssh runs it
twice per connection."""

import ipaddress
import json
import os
import shutil
import subprocess
import sys
import urllib.request

# Where Tailscale's CLI is when the PATH ssh was given lacks it: the open-source tailscaled's and the macOS app's.
TAILSCALE = ("tailscale", "/usr/bin/tailscale", "/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale",
             "/Applications/Tailscale.app/Contents/MacOS/Tailscale")
TIMEOUT = 5
# A git host's published ssh host keys: the URL of a JSON document whose `ssh_keys` lists them, one "<type> <key>" each.
PUBLISHED = {"github.com": "https://api.github.com/meta"}
# A git host that publishes no keys over HTTPS, pinned here instead: Igalia's GitLab (ssh on port 4429), its keys read by
# `ssh-keyscan -p 4429 gitlab.igalia.com` from ante on 2026-12-29 (the ed25519's fingerprint
# SHA256:xjYtE2PePN8CHuIhFXqYCYCi9DSmfd5HFFZrAs38sLk, which https://gitlab.igalia.com/help/instance_configuration
# shows a person). A host whose keys change is pinned again here, by a person who read the new fingerprint there.
PINNED = {"gitlab.igalia.com": ("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIF80sOfW3/ffMlDnF2ov3ihYhcnQn6Lgd8vvUR7/c2Hr",
                                "ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBKvmUPf/aU/EFckZRZEwEKde75FdARSyHfSJ88CjPcm")}


def bare(host):
    """%H without ssh's `[...]:port`."""
    if host.startswith("[") and "]:" in host:
        return host[1:host.index("]:")]
    return host


def node(status, name):
    """The node `name` is, by the tailnet's record of it, or None."""
    nodes = [status.get("Self") or {}] + list((status.get("Peer") or {}).values())
    try:
        address = str(ipaddress.ip_address(name))
    except ValueError:
        address = None
    name = name.rstrip(".").lower()
    suffix = (status.get("MagicDNSSuffix") or "").rstrip(".").lower()
    for n in nodes:
        dns = (n.get("DNSName") or "").rstrip(".").lower()
        if address and address in (n.get("TailscaleIPs") or []):
            return n
        if not address and dns and (name == dns or (suffix and name + "." + suffix == dns)):
            return n
    return None


def lines(status, host):
    """The known_hosts lines for `host` (ssh's %H, verbatim): one per key the node publishes."""
    n = node(status, bare(host))
    return ["%s %s" % (host, key.strip()) for key in (n or {}).get("sshHostKeys") or []
            if key.strip() and not any(c in key.strip() for c in "\r\n")]


def published(host):
    """The known_hosts lines for a git host in PUBLISHED, from the document it publishes; (None, why) when it did not answer."""
    url = PUBLISHED[bare(host).lower()]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "wk"}), timeout=TIMEOUT) as r:
            doc = json.loads(r.read())
    except (OSError, ValueError) as e:
        return None, "%s did not answer, so no host keys for %s: %s" % (url, bare(host), e)
    keys = doc.get("ssh_keys") if isinstance(doc, dict) else None
    if not isinstance(keys, list):
        return None, "%s lists no ssh_keys, so no host keys for %s" % (url, bare(host))
    return ["%s %s" % (host, key.strip()) for key in keys if isinstance(key, str) and key.strip() and not any(c in key for c in "\r\n")], ""


def tailscale():
    for candidate in TAILSCALE:
        found = shutil.which(candidate)
        if found:
            return found
    return None


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("usage: %s <host>  (ssh_config: KnownHostsCommand %s %%H)\n" % (argv[0], argv[0]))
        return 2
    if bare(argv[1]).lower() in PINNED:
        for key in PINNED[bare(argv[1]).lower()]:
            print("%s %s" % (argv[1], key))
        return 0
    if bare(argv[1]).lower() in PUBLISHED:
        found, why = published(argv[1])
        if found is None:
            sys.stderr.write("%s: %s\n" % (os.path.basename(argv[0]), why))
            return 1
        for line in found:
            print(line)
        return 0
    cli = tailscale()
    if cli is None:
        sys.stderr.write("%s: no tailscale CLI, so no tailnet host keys\n" % os.path.basename(argv[0]))
        return 1
    status, why = None, None
    try:
        r = subprocess.run([cli, "status", "--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT)
        if r.returncode == 0:
            status = json.loads(r.stdout)
        else:
            why = r.stderr.decode(errors="replace").strip() or "exit status %d" % r.returncode
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        why = str(e)
    if status is None:
        sys.stderr.write("%s: `tailscale status --json` failed, so no tailnet host keys: %s\n" % (os.path.basename(argv[0]), why))
        return 1
    for line in lines(status, argv[1]):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
