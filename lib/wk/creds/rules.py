"""Every credential wk stores: its name, what it is for, a check of its shape, and a live probe that writes nothing.

    rule = rules.find("github-token")
    rules.every()               # each Rule: the hosts' first
    rules.HOSTS                 # the git hosts wk holds a login for: one entry each, GitHub alone today
    rule.check(value)           # None, or why the value is not one
    rule.probe(value, ctx)      # (OK | BAD | UNKNOWN, one line); UNKNOWN is an issuer that did not answer

`ctx` is a Context: the store's other values, the time, the controller's litellm_url and its name. `keep` is how
`wk key set` and `wk key login` store a value."""

import dataclasses
import base64
import json
import time
import re
import urllib.parse
from typing import Callable, Optional

from wk.core.act import barrier, die, warn
from wk.core.machine import KNOWN_HOSTS
from wk.creds import injector, net
from wk.webkit import PROJECT

OK, BAD, UNKNOWN = "ok", "bad", "unknown"

GITHUB_API = "https://api.github.com"
UPSTREAM = PROJECT["upstream"][len("https://github.com/"):-len(".git")]
BUGZILLA = PROJECT["bugzilla"]
ANTHROPIC_API = "https://api.anthropic.com"
# What Claude Code sends beside a claude.ai login's bearer (`"anthropic-beta": "oauth-2025-04-20"`, measured in its
# binary, 2.1.308): every request wk makes with one, directly or through the injector, sends the same.
OAUTH_HEADERS = {"anthropic-version": "2023-06-01", "anthropic-beta": "oauth-2025-04-20"}
TAILNET_API = "https://api.tailscale.com/api/v2"
BMC = re.compile(r"bmc/[a-z0-9][a-z0-9-]*/(user|password)")
MAC = re.compile(r"mac/[a-z0-9][a-z0-9-]*/password")
WORD = re.compile(r"[A-Za-z0-9_.-]+")


@dataclasses.dataclass(frozen=True)
class Context:
    get: Callable
    now: float
    litellm: Optional[str]
    controller: str = "the controller"
    run: Optional[Callable] = None      # runs a command on the controller (ssh, ssh-keygen): the ssh key's probe and making
    injector: Optional[str] = None      # the controller's injector, which holds the refreshed Claude login: its URL on the tailnet
    fleet: Optional[object] = None      # the fleet's confs (wk.core.fleet.Fleet): which server has wifi=, bmc=, which Mac
    machine: Optional[Callable] = None  # a machine by name (Inv.machine), to run the probes that ask a server or a Mac


@dataclasses.dataclass(frozen=True)
class Rule:
    name: str
    what: str
    check: Callable
    probe: Callable
    how: str = ""       # how a person stores it, when not `wk key set <name>`
    page: str = ""      # where its issuer makes one, filled in as far as the issuer's URL allows
    make: Optional[Callable] = None     # makes a new value here (`wk key set <name> --new`), given the Context; None where only an issuer makes one

    @property
    def set_by(self):
        return self.how or "`wk key set %s`" % self.name


@dataclasses.dataclass(frozen=True)
class Host:
    """A git host wk holds a login for, so a repository on it can be a workspace and a person's session can push to it.
    All that wk does for a host is derived from its entry in HOSTS: the address `wk new` accepts, the credential helper
    and the push over HTTPS that env.sh configures, the variables `wk enter` gives a session and `wk ai` strips an
    agent's of, and the names `wk key set` stores and checks. Adding a host is one entry and a `wk key set` of each name."""
    name: str           # as a person reads it, with no quote in it: the credential helper says it in a shell's
    host: str           # where it serves git over HTTPS, which is what a checkout's origin and a push go to
    token: Rule         # the token: its name in the store and how it is checked
    token_env: tuple    # the session's variables that hold it; the first is the one the credential helper answers git with
    user: Optional[Rule] = None     # the account's name, for a host or a tool that wants it beside the token
    user_env: tuple = ()
    ssh_port: Optional[int] = None  # the port of its ssh address, which is one way a person names a repository; None is ssh's own
    keys: str = ""                  # where a person registers an ssh key with it, for a repository named by its ssh address
    token_reads: str = ""           # what the token wk asks for reads, said where a repository is beyond it
    greets: str = ""                # what its ssh says to a key it knows (`ssh -T git@<host>`), the workstation's doctor's reading


def ask(method, url, token=None, body=None, headers=None, timeout=net.TIMEOUT, insecure=False):
    """(status, the answer as a dict), or (None, {"message": why}) when nothing answered."""
    try:
        status, raw = net.request(method, url, dict(headers or {}, **({"Authorization": "Bearer " + token} if token else {})), body, timeout,
                                  insecure=insecure)
    except net.NoAnswer as e:
        return None, {"message": str(e)}
    try:
        doc = json.loads(raw)
    except ValueError:
        doc = {}
    return status, doc


def unanswered(what, status, doc):
    return UNKNOWN, "%s %s" % (what, "answered HTTP %d" % status if status else "did not answer (%s)" % doc["message"])


def one_word(value):
    return None if WORD.fullmatch(value) else "it is not one word of letters, digits, `_`, `.` and `-`"


def github_user_probe(value, ctx):
    status, doc = ask("GET", "%s/users/%s" % (GITHUB_API, value))
    if status == 200:
        return OK, "GitHub knows %s" % value
    if status == 404:
        return BAD, "GitHub knows no account named %s" % value
    return unanswered("GET /users/%s" % value, status, doc)


def gitlab_token_check(value):
    # GitLab's default prefix is `glpat-`, which an instance's administrator may change or remove (its documentation,
    # read 2026-12-02), and a token minted since 2025 has dots in it: only the shape every one has is checked.
    return None if WORD.fullmatch(value) and len(value) >= 20 else "a GitLab personal access token is one word of 20 characters or more (it usually starts `glpat-`)"


def gitlab_token_probe(host):
    """The probe of a personal access token of the GitLab at `host`: the token asked about itself, which is the one
    request GitLab documents for that. It can read and write repositories with those two scopes, or with `api`."""
    def probe(value, ctx):
        status, doc = ask("GET", "https://%s/api/v4/personal_access_tokens/self" % host, headers={"PRIVATE-TOKEN": value})
        if status == 401:
            return BAD, "%s does not accept this token (HTTP 401): revoked, expired or mistyped" % host
        if status != 200:
            return unanswered("GET /personal_access_tokens/self", status, doc)
        scopes = doc.get("scopes") or []
        lacking = [] if "api" in scopes else [s for s in ("read_repository", "write_repository") if s not in scopes]
        if doc.get("revoked") or doc.get("active") is False:
            return BAD, "%s says the token is revoked or no longer active" % host
        if lacking:
            return BAD, "the token lacks the scope %s: a clone needs read_repository and a push write_repository" % " and ".join(lacking)
        return OK, "%s accepts it, with %s, %s" % (host, ", ".join(scopes), "until %s" % doc["expires_at"] if doc.get("expires_at") else "with no end")
    return probe


def github_token_check(value):
    if value.startswith("github_pat_"):
        return "it is a fine-grained token, which reaches only its own account's repositories and so opens no pull request on %s: make a classic one" % UPSTREAM
    return None if value.startswith("ghp_") and WORD.fullmatch(value) else "a classic GitHub personal access token starts `ghp_`"


def github_token_probe(value, ctx):
    status, doc = ask("GET", GITHUB_API + "/user", value)
    if status == 401:
        return BAD, "GitHub does not accept this token (HTTP 401): revoked, expired or mistyped"
    if status != 200:
        return unanswered("GET /user", status, doc)
    user = ctx.get("github-user")
    if user and user != doc.get("login"):
        return BAD, "it is %s's token, and github-user is %s" % (doc.get("login"), user)
    # An empty body names no branch, so an authorised call is 422 and an unauthorised one 403: nothing is created.
    status, pulls = ask("POST", "%s/repos/%s/pulls" % (GITHUB_API, UPSTREAM), value, b"{}")
    if status == 422:
        return OK, "as %s, and it can open a pull request on %s" % (doc.get("login"), UPSTREAM)
    if status == 403:
        return BAD, "%s refuses this token a pull request (HTTP 403): a classic token needs the public_repo scope" % UPSTREAM
    return unanswered("POST /repos/%s/pulls" % UPSTREAM, status, pulls)


GITHUB_READS = "it is asked for the scope public_repo alone, which reads no private repository, and an organization that enforces SSO must authorize it"


def bugzilla_user_check(value):
    return None if re.fullmatch(r"[^@\s]+@[^@\s]+", value) else "a Bugzilla login is an email address"


def bugzilla_password_check(value):
    return None if value and len(value.split()) == 1 else "it is not one word"


def bugzilla_probe(user, password):
    """The request git-webkit itself validates a login with (webkitbugspy/bugzilla.py)."""
    if not user or not password:
        return UNKNOWN, "it is checked with its other half: `wk key set %s`" % ("bugzilla-password" if user else "bugzilla-user")
    login = urllib.parse.quote(user)
    status, doc = ask("GET", "%s/rest/user/%s?login=%s&password=%s" % (BUGZILLA, login, login, urllib.parse.quote(password)))
    if status == 200:
        return OK, "%s accepts it as %s" % (BUGZILLA, user)
    if status == 401:
        return BAD, "%s does not accept this login and password together (HTTP 401)" % BUGZILLA
    return unanswered("GET /rest/user", status, doc)


def litellm_key_check(value):
    if value.startswith("sk-ant-"):
        return "it is an Anthropic key, which reaches the upstream account directly"
    return one_word(value)


def litellm_models(key, url):
    """(status, the answer) of the endpoint's model list."""
    return ask("GET", url.rstrip("/") + "/models", key)


def litellm_key_probe(value, ctx):
    if not ctx.litellm:
        return UNKNOWN, "no endpoint to ask: set litellm_url= in the controller's machines/<name>.conf"
    status, doc = litellm_models(value, ctx.litellm)
    if status == 200:
        return OK, "%s accepts it and serves it %d model(s)" % (ctx.litellm, len(doc.get("data") or []))
    if status == 401:
        return BAD, "%s does not accept this key (HTTP 401)" % ctx.litellm
    return unanswered("GET %s/models" % ctx.litellm, status, doc)


def claude_login_check(value):
    try:
        injector.parse(value)
    except ValueError as e:
        return str(e)


def claude_login_probe(value, ctx):
    oauth = injector.parse(value)
    gone = oauth.get("refreshTokenExpiresAt")
    if isinstance(gone, (int, float)) and gone <= ctx.now * 1000:
        return BAD, ("its refresh token expired %d day(s) ago, so nothing can refresh it: %s"
                     % ((ctx.now - gone / 1000) // 86400, injector.relogin(ctx.controller)))
    if oauth["expiresAt"] <= ctx.now * 1000:
        # The stored copy ages as the injector refreshes the login it holds in memory: the injector is asked for its
        # state (the person, 2026-12-29: `wk key check` had unknowns), as `wk doctor` asks it.
        if not ctx.injector:
            return UNKNOWN, "the stored copy's access token has expired; the injector holds the refreshed one, and `wk doctor` asks it"
        from wk.creds import hooks
        try:
            good, detail = hooks.holds(*net.request("GET", ctx.injector))
        except net.NoAnswer as e:
            return UNKNOWN, "the stored copy's access token has expired, and the injector at %s did not answer (%s)" % (ctx.injector, e)
        if good:
            return OK, "the stored copy's access token has expired, and %s" % detail
        return (BAD if "`wk key login`" in detail else UNKNOWN), "the stored copy's access token has expired, and the injector says: %s" % detail
    # An accepted bearer answers 200 and a refused one 401; no model is run.
    status, doc = ask("GET", ANTHROPIC_API + "/v1/models?limit=1", oauth["accessToken"], headers=OAUTH_HEADERS)
    if status == 200:
        return OK, "Anthropic accepts it; only the injector holds it"
    if status == 401:
        return BAD, ("Anthropic does not accept it (HTTP 401): the login was revoked, or another holder refreshed it and spent this one; %s"
                     % injector.relogin(ctx.controller))
    return unanswered("GET /v1/models", status, doc)


def tailnet_key_check(value):
    return None if value.startswith("tskey-auth-") and WORD.fullmatch(value) else "a tailnet auth key starts `tskey-auth-`"


def tailnet_key_probe(value, ctx):
    """An auth key is `tskey-auth-<id>-<secret>`, and the tailnet's API lists a key by its id (expiry, revocation, what a
    node it enrolls gets) to an API access token: asked with the stored tailnet-api-key, so nothing is enrolled."""
    token = ctx.get("tailnet-api-key")
    if not token:
        return UNKNOWN, "Tailscale lists a key to an API access token alone, and none is stored: `wk key set tailnet-api-key`"
    id = value.split("-")[2] if value.count("-") >= 3 else ""
    status, doc = ask("GET", TAILNET_API + "/tailnet/-/keys/" + id, token)
    if status == 200:
        expires, revoked = doc.get("expires") or "", doc.get("revoked")
        create = ((doc.get("capabilities") or {}).get("devices") or {}).get("create") or {}
        what = ", ".join(w for w in [("reusable" if create.get("reusable") else "single use") if create else "",
                                     "tagged " + " ".join(create.get("tags") or []) if create.get("tags") else "",
                                     "preauthorized" if create.get("preauthorized") else ""] if w)
        if revoked:
            return BAD, "Tailscale lists it as revoked (%s): make a new one at https://login.tailscale.com/admin/settings/keys" % revoked
        if expires and expires[:10] < time.strftime("%Y-%m-%d", time.gmtime(ctx.now)):
            return BAD, "Tailscale lists it as expired on %s: make a new one at https://login.tailscale.com/admin/settings/keys" % expires[:10]
        return OK, "Tailscale lists it%s%s" % (", expiring %s" % expires[:10] if expires else "", ", " + what if what else "")
    if status == 404:
        return BAD, "Tailscale lists no key %s: it was deleted or expired, make a new one at https://login.tailscale.com/admin/settings/keys" % id
    if status in (401, 403):
        return UNKNOWN, "Tailscale does not let the stored tailnet-api-key read keys (HTTP %d)" % status
    return unanswered("GET /tailnet/-/keys/" + id, status, doc)


def tailnet_api_key_check(value):
    return None if value.startswith("tskey-api-") and WORD.fullmatch(value) else "a tailnet API access token starts `tskey-api-`"


def tailnet_api_key_probe(value, ctx):
    status, doc = ask("GET", TAILNET_API + "/tailnet/-/devices", value)
    if status == 200:
        return OK, "Tailscale accepts it, and it lists %d device(s)" % len(doc.get("devices") or [])
    if status in (401, 403):
        return BAD, "Tailscale does not accept this token (HTTP %d): expired, revoked, or not allowed to read devices" % status
    return unanswered("GET /tailnet/-/devices", status, doc)


def one_line(value):
    return None if value and "\n" not in value else "it is not one line"


def wifi_psk_check(value):
    return None if 8 <= len(value) <= 64 and "\n" not in value else "a WPA passphrase is 8 to 63 characters, or a key of 64 hex digits"


# The install-time credentials, each asked of what uses it (the person, 2026-12-29: "I'm still seeing a number of
# unknowns"), through the passwordless sudo the install leaves its user, and shown nowhere.
NETPLAN = "cat /etc/netplan/*.yaml"
CHKPWD = "/usr/sbin/unix_chkpwd"        # PAM's own helper: the password on stdin, NUL-ended, for the user named; 0 when it is theirs
LOGINWINDOW = "/Library/Preferences/com.apple.loginwindow"


def fleetless(ctx):
    return None if ctx.fleet is not None and ctx.machine is not None else (UNKNOWN, "no fleet to ask here")


def said_by(r):
    said = (r.err or r.out).strip().splitlines()
    return said[-1][:100] if said else "exit %d" % r.rc


def wifi_ssid_probe(value, ctx):
    """The network each Linux server with wifi= in its conf is on, by its interface's link (no root)."""
    why = fleetless(ctx)
    if why:
        return why
    confs = [c for c in ctx.fleet.machines() if c.kind == "linux" and c.get("wifi")]
    if not confs:
        return UNKNOWN, "no server has wifi= in machines/, so nothing here is on it"
    on, off, other = [], [], []
    for c in confs:
        r = ctx.machine(c.name).run(["iw", "dev", c.get("wifi"), "link"])
        found = re.search(r"^\s*SSID: (.*)$", r.out, re.M)
        if not r.ok or not found:
            off.append("%s's %s is on no network (%s)" % (c.name, c.get("wifi"), said_by(r)))
        elif found.group(1).strip() == value:
            on.append("%s's %s" % (c.name, c.get("wifi")))
        else:
            other.append("%s's %s is on another network" % (c.name, c.get("wifi")))
    if other:
        return BAD, "; ".join(other + off) + ("; %s on it" % ", ".join(on) if on else "")
    if off:
        return UNKNOWN, "; ".join(off) + ("; %s on it" % ", ".join(on) if on else "")
    return OK, "%s on it" % ", ".join(on)


def wifi_psk_probe(value, ctx):
    """The passphrase each such server's netplan joins its network with, read as root and compared, never shown."""
    why = fleetless(ctx)
    if why:
        return why
    confs = [c for c in ctx.fleet.machines() if c.kind == "linux" and c.get("wifi")]
    if not confs:
        return UNKNOWN, "no server has wifi= in machines/, so nothing here joins with it"
    good, bad, unread = [], [], []
    for c in confs:
        r = ctx.machine(c.name).run(["sudo", "-n", "sh", "-c", NETPLAN])
        if not r.ok:
            unread.append("sudo on %s did not read its netplan (%s)" % (c.name, said_by(r)))
        elif value in [p.strip().strip('"') for p in re.findall(r"^\s*password:\s*(.*)$", r.out, re.M)]:
            good.append(c.name)
        else:
            bad.append("%s's netplan joins its network with another passphrase: `wk machine install` wrote that one" % c.name)
    if bad:
        return BAD, "; ".join(bad + unread)
    if unread:
        return UNKNOWN, "; ".join(unread) + ("; %s join with it" % ", ".join(good) if good else "")
    return OK, "%s's netplan joins its network with it" % " and ".join(good)


def sudo_password_probe(value, ctx):
    """The password of the user's account on each server with a BMC, the system `wk machine install` would replace:
    where the account has one (`passwd -S`, read as root through the passwordless sudo the install leaves), PAM's own
    helper is put the value on its stdin; where it has none, the one wk installed, nothing asks for this (moose,
    2026-12-29: the account locked, sudo asking none, and the stored value refused as a password it never was)."""
    why = fleetless(ctx)
    if why:
        return why
    confs = [c for c in ctx.fleet.machines() if c.kind == "linux" and c.get("bmc")]
    if not confs:
        return UNKNOWN, "no server has bmc= in machines/, so no system here is one the install would replace"
    good, bad, unasked, unused = [], [], [], []
    for c in confs:
        user, m = c.get("user") or "", ctx.machine(c.name)
        state = m.run(["sudo", "-n", "passwd", "-S", user])
        words = state.out.split()
        if not state.ok or len(words) < 2:
            unasked.append("%s did not say whether %s has a password (%s)" % (c.name, user, said_by(state)))
            continue
        if words[1] != "P":
            unused.append("%s's %s has no password (%s), so sudo asks none there and nothing uses this" % (c.name, user, "locked" if words[1] == "L" else words[1]))
            continue
        r = m.run(["sudo", "-n", CHKPWD, user, "nullok"], input=value + "\0")
        if r.ok:
            good.append("%s as %s" % (c.name, user))
        elif r.rc in (7, 20):        # PAM_AUTH_ERR, PAM_AUTHTOK_ERR: the helper ran and the password is not the user's
            bad.append("%s refuses it as %s's password" % (c.name, user))
        else:
            unasked.append("%s's %s was not asked (%s)" % (c.name, CHKPWD, said_by(r)))
    if bad:
        return BAD, "; ".join(bad + unasked + unused)
    if unasked:
        return UNKNOWN, "; ".join(unasked + unused) + ("; accepted by %s" % ", ".join(good) if good else "")
    if good:
        return OK, "accepted by %s%s" % (", ".join(good), "; " + "; ".join(unused) if unused else "")
    return UNKNOWN, "; ".join(unused) + ": it is for a system with one that `wk machine install` replaces, and none stands"


def bmc_probe(name, half, value, ctx):
    """The pair asked of the server's BMC as the install asks it: its Redfish system record, with the pair as basic auth,
    over the BMC's own certificate. `half` is the half `value` is; the other is the store's."""
    why = fleetless(ctx)
    if why:
        return why
    conf = next((c for c in ctx.fleet.machines() if c.name == name), None)
    if conf is None or not conf.get("bmc"):
        return UNKNOWN, "machines/ names no %s with a bmc=, so no BMC is asked" % name
    other = "bmc/%s/%s" % (name, "password" if half == "user" else "user")
    pair = (value, ctx.get(other)) if half == "user" else (ctx.get(other), value)
    if not all(pair):
        return UNKNOWN, "the other half, %s, is not stored: `wk key set %s`" % (other, other)
    url = "https://%s/redfish/v1/Systems/system" % conf.get("bmc")
    auth = base64.b64encode(("%s:%s" % pair).encode()).decode()
    status, doc = ask("GET", url, headers={"Authorization": "Basic " + auth}, insecure=True)
    if status == 200:
        return OK, "the BMC at %s accepts the pair%s" % (conf.get("bmc"), ", power %s" % doc["PowerState"] if doc.get("PowerState") else "")
    if status in (401, 403):
        return BAD, "the BMC at %s refuses the pair (HTTP %d)" % (conf.get("bmc"), status)
    return unanswered("GET " + url, status, doc)


def mac_password_probe(name, value, ctx):
    """What the setup made of it: /etc/kcpassword, read as root and compared to this password encoded the same way
    (wk.provision.kcpassword), then whether the Mac logs its user in by itself and has now."""
    why = fleetless(ctx)
    if why:
        return why
    conf = next((c for c in ctx.fleet.machines() if c.name == name), None)
    if conf is None or conf.kind != "mac":
        return UNKNOWN, "machines/ names no Mac %s" % name
    from wk.provision import kcpassword
    m = ctx.machine(name)
    r = m.run(["sudo", "-n", "od", "-An", "-tx1", "-v", "/etc/kcpassword"])
    if not r.ok:
        return UNKNOWN, "%s did not read /etc/kcpassword (%s): `wk machine setup %s` writes it from this" % (name, said_by(r), name)
    if "".join(r.out.split()) != kcpassword.encode(value).hex():
        return BAD, "%s's /etc/kcpassword holds another password: `wk machine setup %s` writes this one" % (name, name)
    user = conf.get("user") or ""
    auto = m.run(["defaults", "read", LOGINWINDOW, "autoLoginUser"]).out.strip()
    console = m.run(["stat", "-f", "%Su", "/dev/console"]).out.strip()
    if auto == user and console == user:
        return OK, "%s logs %s in with it by itself, and %s is logged in now" % (name, user, user)
    return UNKNOWN, "%s's /etc/kcpassword holds it, and %s" % (name, "nobody is logged in automatically" if auto != user
                                                                 else "the console is %s's, not %s's" % (console or "nobody", user))



# The one ssh key for every git host (the person, 2026-12-08: stored on the controller, forwarded everywhere, copied to
# the workstation as its backup, and never sent to an agent): an OpenSSH private key, made here by ssh-keygen (`wk key
# set ssh-key --new`), delivered by the credentials role to a workstation's and the controller's ~/.ssh and loaded into
# their ssh agent by env.sh (a person's shell alone), which wk's line forwards to a server for a person's clone, fetch
# and push; no server holds it. The probe asks each host with it (`ssh -i <the key> -T git@<host>`) whether it accepts
# it: a host that refuses wants its public half registered, which the probe prints.
SSH_KEY_FILE = "wk_git_ed25519"
KEY_HEAD = "-----BEGIN OPENSSH PRIVATE KEY-----"


def ssh_key_check(value):
    lines = value.strip().splitlines()
    return None if len(lines) >= 3 and lines[0] == KEY_HEAD and lines[-1] == "-----END OPENSSH PRIVATE KEY-----" else \
        "an OpenSSH private key starts with %s; `wk key set ssh-key --new` makes one" % KEY_HEAD


def ssh_key_probe(value, ctx):
    if ctx.run is None:
        return UNKNOWN, "no way to run ssh here"
    import os, tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, SSH_KEY_FILE)
        with open(path, "w") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(value.strip() + "\n")
        public = ctx.run(["ssh-keygen", "-y", "-f", path])
        if not public.ok:
            return BAD, "ssh-keygen reads no key in it: %s" % (public.err.strip() or "exit %d" % public.rc)
        accepted, refused, unknown = [], [], []
        for host in HOSTS:
            if not host.greets:
                continue
            argv = (["ssh", "-i", path, "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                     "-o", "KnownHostsCommand=%s %%H" % KNOWN_HOSTS] + (["-p", str(host.ssh_port)] if host.ssh_port else []) + ["-T", "git@" + host.host])
            r = ctx.run(argv)
            said = (r.out + r.err).strip()
            if host.greets in said:
                accepted.append(host.name)
            elif "Permission denied" in said:
                refused.append("%s (%s)" % (host.name, host.keys))
            else:
                unknown.append("%s: %s" % (host.name, said.splitlines()[-1][:120] if said else "nothing said"))
    pub = public.out.strip()
    if refused:
        return BAD, "refused by %s: register its public half there, `%s`%s" % ("; ".join(refused), pub, "; accepted by %s" % ", ".join(accepted) if accepted else "")
    if unknown:
        return UNKNOWN, "%s did not answer: %s%s" % ("one host" if len(unknown) == 1 else "hosts", "; ".join(unknown), "; accepted by %s" % ", ".join(accepted) if accepted else "")
    return OK, "accepted by %s; its public half is `%s`" % (", ".join(accepted), pub)


def ssh_key_make(ctx):
    """A new ed25519 key with no passphrase (the agent holds it; a passphrase would ask at every forwarded use), as its text."""
    import os, tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, SSH_KEY_FILE)
        r = ctx.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "wk git", "-f", path])
        if not r.ok:
            die("ssh-keygen made no key: %s" % (r.err.strip() or "exit %d" % r.rc))
        with open(path) as f:
            return f.read()
# The variables are those git-webkit reads a host's login from (webkitcorepy.credentials: <HOST>_USERNAME, <HOST>_TOKEN),
# and gh's own.
# Igalia's GitLab (measured from ante, moose and tolken, 2026-12-02: HTTPS on 443 answers a clone with `401`, `Basic
# realm="GitLab"`, and its ssh is on port 4429): GitLab validates no user name beside a token, so its entry has none.
HOSTS = (
    Host("GitHub", "github.com",
         Rule("github-token", "a classic GitHub personal access token (scope public_repo), for git-webkit, gh and a person's push",
              github_token_check, github_token_probe, page="https://github.com/settings/tokens/new?scopes=public_repo&description=wk"),
         ("GITHUB_COM_TOKEN", "GH_TOKEN"),
         Rule("github-user", "your GitHub account name, which git-webkit sends with the token", one_word, github_user_probe),
         ("GITHUB_COM_USERNAME",),
         keys="https://github.com/settings/ssh/new registers one, and an organization that enforces SSO authorizes it there too",
         token_reads=GITHUB_READS, greets="successfully authenticated"),
    Host("Igalia GitLab", "gitlab.igalia.com",
         Rule("igalia-gitlab-token", "a personal access token of gitlab.igalia.com (scopes read_repository and write_repository), which a "
              "person's clone, fetch and push there go with", gitlab_token_check, gitlab_token_probe("gitlab.igalia.com"),
              page="https://gitlab.igalia.com/-/user_settings/personal_access_tokens?name=wk&scopes=read_repository,write_repository"),
         ("GITLAB_IGALIA_COM_TOKEN",), ssh_port=4429, keys="https://gitlab.igalia.com/-/user_settings/ssh_keys registers one",
         token_reads="read_repository reads every repository the account can", greets="Welcome to GitLab"),
)
OTHERS = (
    Rule("bugzilla-user", "your %s login, an email address" % BUGZILLA, bugzilla_user_check,
         lambda value, ctx: bugzilla_probe(value, ctx.get("bugzilla-password"))),
    Rule("bugzilla-password", "your %s password, which git-webkit sends with bugzilla-user" % BUGZILLA, bugzilla_password_check,
         lambda value, ctx: bugzilla_probe(ctx.get("bugzilla-user"), value)),
    Rule("litellm-key", "pi's model key for the controller's litellm_url; it is the one key an agent can read", litellm_key_check, litellm_key_probe),
    Rule("claude-login", "the claude.ai login document (.credentials.json) of a `claude` logged in for this purpose alone, "
         "which `wk key login` makes; only the injector holds it", claude_login_check, claude_login_probe, "`wk key login`"),
    Rule("tailnet-auth-key", "the auth key a new server joins the tailnet with", tailnet_key_check, tailnet_key_probe),
    Rule("tailnet-api-key", "a tailnet API access token; `wk machine install` finds a reinstalled server's new node and retires its old one with it",
         tailnet_api_key_check, tailnet_api_key_probe),
    Rule("wifi-ssid", "the name of the WiFi network a server with wifi= in its conf is installed onto", one_line, wifi_ssid_probe),
    Rule("wifi-psk", "that WiFi network's passphrase", wifi_psk_check, wifi_psk_probe),
    Rule("sudo-password", "the password sudo asks for on a server whose system `wk machine install` replaces; one it installed asks for none",
         one_line, sudo_password_probe),
    Rule("ssh-key", "the one ssh key the git hosts accept: a workstation's agent holds it and wk forwards it for a person's clone, fetch "
         "and push over ssh; never a server's, never an agent's", ssh_key_check, ssh_key_probe, "`wk key set ssh-key --new` makes one", make=ssh_key_make),
)
BMC_WHAT = "one half of the login of a server's BMC, which `wk machine install` installs it through"
MAC_WHAT = "the password of a Mac server's account, which `wk machine setup` has the Mac log in with by itself"


def context(inv):
    store = inv.secrets()
    # The injector answers on the controller's tailnet address, where every server reaches it (wk.creds.hooks), and
    # not on loopback: asked for it as the doctor is.
    from wk.api import client
    from wk.creds import agent
    address, _ = client.controller_address(inv)
    return Context(store.get, inv.clock.now(), inv.fleet.here.get("litellm_url"), inv.fleet.controller.name, inv.here.run,
                   "http://%s:%d/" % (address, agent.port(inv)) if address else None, inv.fleet, inv.machine)


def keep(inv, rule, value, made=False):
    """Store `value` as `rule`'s credential, after checking it: refused when its shape is wrong, a barrier when its
    issuer refuses it, stored and said to be unverified when the issuer did not answer. One `made` here (`--new`, the
    ssh key) is stored whatever the hosts answer: none knows it yet, and the probe's words say what to register where.
    Returns what to say: "stored <name>" and the probe's verdict."""
    why = rule.check(value)
    if why:
        die("that is not %s: %s\n    nothing is stored" % (rule.what, why))
    verdict, detail = rule.probe(value, context(inv))
    if verdict == BAD and made:
        warn("%s is stored; %s" % (rule.name, detail))
    elif verdict == BAD:
        barrier("%s: %s\n    nothing is stored" % (rule.name, detail))
    if verdict == UNKNOWN:
        warn("%s is stored unverified: %s" % (rule.name, detail))
    inv.secrets().put(rule.name, value)
    return "stored %s%s" % (rule.name, ": " + detail if verdict == OK else "")


def every():
    """Each Rule: the hosts' logins first, then the rest."""
    return tuple(rule for host in HOSTS for rule in (host.user, host.token) if rule) + OTHERS


def find(name):
    """The Rule for a credential's name; refused when wk stores no such credential."""
    for rule in every():
        if rule.name == name:
            return rule
    if BMC.fullmatch(name):
        machine, half = name.split("/")[1:]
        return Rule(name, BMC_WHAT, one_line, lambda value, ctx: bmc_probe(machine, half, value, ctx))
    if MAC.fullmatch(name):
        return Rule(name, MAC_WHAT, one_line, lambda value, ctx: mac_password_probe(name.split("/")[1], value, ctx))
    die("no credential is named %s: the names are %s, bmc/<machine>/user|password and mac/<machine>/password"
        % (name, ", ".join(r.name for r in every())))


def named(names):
    """The credentials among the store's `names` that are named for a machine."""
    return [name for name in names if BMC.fullmatch(name) or MAC.fullmatch(name)]

