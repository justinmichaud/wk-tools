"""An A/B of two refs across the fleet's servers, queued at once (PLAN.md, K21a): for each machine two workspaces,
`ab-<name>-<machine>-a` and `ab-<name>-<machine>-b` (every A/B's begins `ab-`, PREFIX), each checked out at its ref, the performance builds of both, and a
benchmark of A against B for each suite the machine's kind has, as a chain in that machine's own task queue, which
runs them in order; a benchmark queued behind a build of its preset is queued after it (the products guard: `wk bench`
gives pueue the build's tasks as its --after, and pueue fails the benchmark if the build fails).

    wk ab <name> <ref-a> <ref-b> [--machines tolken,moose] [--suites js3,sp3] [--rounds N]

Each ref is resolved once, before anything is queued, to the commit it names then (the person, 2026-12-06: "we should
make sure that wk takes a specific commit to test, so that pushing to a branch can't invalidate a result"): `git
rev-parse --verify <ref>^{commit}` in the first machine's A workspace, which `wk new` has just fetched (or holds from
an earlier `wk ab`), printed as `a: <ref> = <sha>`; every machine's workspaces are checked out at those commits. A ref
that does not resolve ends `wk ab` naming it.

Every step is the existing command typed on that machine (`wk new`, `wk enter -- git checkout --force --detach`, `wk build
--detach`, `wk bench --against --detach`), printed as it is typed. The checkout is forced: an A/B's workspace holds its
ref and nothing else of its own, but a profile-guided build applies wk's patches to it (webkit.PATCHES), and git refuses to move
from a commit with a patched file to one where upstream changed that file; forced, the tracked files are the ref's
exactly (`git status` clean, untracked files kept), and the build applies the patches again; the first that fails ends `wk ab` with its code (but a `wk build` refused because that preset is
already building there, exit 2: that build is the one wanted, and is kept; and a bench of A's that `wk status <a>
--json` there lists as queued or running is kept, not queued again), and what was
queued before it stays queued. A suite the machine's kind does not have is left out, and said. The presets are the
suites' own, the profile-guided ones (micro's is jsc-release); where either arm's commit is before upstream's CMake PGO (94556bd2,
2026-04-10: 2.46 is), both arms build and measure the plain presets, said (the person, 2026-12-06: "Do not apply pgo to
2.46, only to 2.52 onward"). With no --machines, every server of the fleet that holds workspaces and is not
shared; never a bench board, which needs its person: its medium flashed with its image and `wk board boot <board>`.

A bench board named in --machines (K21b-8) is measured from its builder, a Linux server: its two workspaces are made there
as `ab-<name>-<board>-a` and `-b`, built with the preset every suite measures on the board (wpe-release-pgo on a 64-bit
board, wpe-release on a 32-bit one) by `wk build <ws> <preset> --on <board>` (a PGO build's collection runs in the board's
group, its other phases in the builder's build group; each build deploys its slot), and benchmarked by `wk bench <a>
<suite> --against <b> --on <board>` in the board's group, after both builds.

Before anything is queued anywhere, every machine is read (`wk doctor`, of a board from its builder: its guards): one
with a row MISSING or unknown, a board that is off among them (`wk board boot <board>`), ends `wk ab` with the
doctor's report and nothing queued (the person, 2026-12-08: "wait for it to validate (~30s) then walk away and be
confident it will work"); a board a row of which did not answer ssh is read once more, 15 s later, first. A machine a
benchmark owns, where `wk doctor` is refused, is not read: the A/B is queued behind the benchmark, and its tasks read
the guards at their start. A ref the mirror lacks (a branch of the person's own, its short sha) is resolved by git in
the workspace `wk ab` is typed in (a `wk enter` shell's, or the directory's) and fetched by its full sha into each arm's
workspace from there: by path on the same machine, over wk's ssh from another. Once queued, the chain runs under pueue on each machine with no one connected; the results stay in
each arm's build/bench/ until `wk ab <name> --rm` removes the A/B's workspaces on every machine (`wk stop <ws>` then
`wk rm` of each, after one question: the A/B's own tasks end, nobody else's), with their builds and results. The command returns once everything is queued.

Under --dry-run each command is typed with --dry-run, so the wk there prints what it would do and makes nothing (a ref a
workspace it did not make cannot resolve stands as typed). Typed again, it is the same A/B again, not a cleanup to do first: a workspace that `wk ls` on the machine lists as
ready is not made again (`wk new` would refuse it), only checked out at its ref again; one half-made is given to `wk
new`, which remakes it. The builds and benchmarks are queued as the first time. `wk build` builds again whatever its
record says (`wk-built` is read by the products guard, not by `wk build`): for a plain preset that is upstream's
incremental build, with nothing to compile at the same commit and patches; a PGO preset's three phases run again,
its profile collected anew and each of its builds incremental in its own products. A failed earlier chain's tasks stay in the queue's history as
they ended.

`wk ab <name> --wait` waits for each machine's chain (`wk status <ws> --wait` there; with no --machines, the machines
whose A workspace the controller lists, so a chain queued on one board is waited for there and nowhere else), then prints the report: per
machine the commit each workspace is at (its HEAD, read there, never a ref), then per suite the latest benchmark's
summary (`wk bench <ws> <suite> --last` there: compare-results' lines under wk's, a void leg or a forced guard named at its top); a machine whose wait fails shows its failure where its results
would be, and the others' results stand. A workspace whose chain did not end measured shows the end of its latest task's log (`wk status <ws> --log`
there) under its failure. `wk ab <name> --last` prints the report again without waiting. The report is
composed from the machines' run directories each time (a board's are on its builder): no file of wk's own. The workspaces stay (the results are in
them): `wk rm` them when read.

Exit code: 0 queued, or every machine measured; 1 a step failed, a machine failed, or a suite ended NOT MEASURED, NOT
RUN or FAILED."""

import json
import re

from wk import webkit
from wk.api import client
from wk.bench import suites
from wk.core import act
from wk.core.act import TAIL, confirm, die, info
from wk.core.decl import CONTROLLER, SERVERS, WORKSTATION, Command, Opt
from wk.core.errors import BUSY
from wk.core.vars import VARS

COMMAND = Command(on=CONTROLLER + WORKSTATION + SERVERS, takes=("name", "ref_a?", "ref_b?"),
                  opts=(Opt("--machines", "the servers and bench boards to run on, comma-separated (every unshared server by default)", "names"),
                        Opt("--suites", "the suites to run, comma-separated (every suite the machine has by default)", "names"),
                        Opt("--rounds", "rounds of one upstream run per arm, alternated (wk_bench_rounds by default)", "n"),
                        Opt("--wait", "wait for every machine's chain, then print the report"),
                        Opt("--last", "print the report without waiting"),
                        Opt("--rm", "remove the A/B's workspaces on every machine, with their builds and results")),
                  destructive=True)
BAD = ("NOT MEASURED", "NOT RUN", "NOT BUILT", "FAILED")
OWNED, ABSENT = "a benchmark owns", "does not answer ssh"


def machines(inv, named):
    fleet = inv.fleet
    if named:
        return [fleet.get(n) for n in named.split(",")]
    return [c for c in fleet.servers() if c.holds_workspaces and not c.gateway]


def queued_on(inv, name, named):
    """The machines the A/B `name` was queued on, for its report and its removal: those named, or else every machine of the
    fleet whose A workspace, `ab-<name>-<machine>-a`, the controller lists (moose, 2026-12-15: `wk ab aa --wait` typed
    without --machines asked every server for a chain queued on the Pi 5 alone, and reached a Mac the A/B was never on)."""
    if named:
        return machines(inv, named)
    held = client.holders(inv)
    found = [c for c in inv.fleet.machines() if (c.holds_workspaces or c.kind == "board") and arms(name, c)[0][1] in held]
    if not found:
        die("no machine holds a workspace of %s (none named ab-%s-<machine>-a): `wk ab %s <ref-a> <ref-b>` queues it" % (name, name, name))
    return found


def chosen(conf, named):
    """The suites run on `conf`: those named that its kind has, or every one it has; (the suites, those named it lacks)."""
    names = named.split(",") if named else [s.name for s in suites.SUITES]
    unknown = [n for n in names if not any(s.name == n for s in suites.SUITES)]
    if unknown:
        die("no suite named %s: the suites are %s" % (", ".join(unknown), ", ".join(s.name for s in suites.SUITES)))
    have = [s for s in suites.SUITES if s.name in names and conf.kind in s.kinds]
    return have, [n for n in names if n not in [s.name for s in have]]


def at(conf):
    """(the server `conf`'s commands are typed on, the words that end its build's, bench's and report's): a server's
    own, or for a bench board its builder's with `--on <board>` (K21b-8), which holds the workspaces and the tasks."""
    return (conf.builder, ["--on", conf.name]) if conf.kind == "board" else (conf.name, [])


def run(inv, conf, argv, **how):
    return inv.machine(at(conf)[0]).run(["wk"] + argv, **how)


def presets(conf, have):
    """The presets the suites `have` measure on `conf`: theirs, or on a board the one every suite measures there."""
    return [suites.board_preset(conf)] if conf.kind == "board" else list(dict.fromkeys(s.preset for s in have))


def made(inv, conf):
    """The workspaces ready where `conf`'s are, as `wk ls` there lists them (name, server, driver, state, origin)."""
    r = run(inv, conf, ["ls"])
    if not r.ok:
        die("%s: `wk ls` exited %d: %s" % (at(conf)[0], r.rc, r.err.strip()), r.rc)
    return {words[0] for words in (line.split() for line in r.out.splitlines()) if len(words) >= 4 and words[3] == "ready"}


def change(inv, conf, argv, **how):
    """`wk <argv>`, a state change, typed where `conf`'s workspaces are: under --dry-run the flag travels with it, so the
    wk there prints what it would do and makes nothing (moose, 2026-12-15: `wk ab --dry-run` cloned a workspace)."""
    return run(inv, conf, argv[:1] + ["--dry-run"] * act.flags.dry_run + argv[1:], **how)


def typed(inv, conf, argv):
    """`wk <argv>` typed where `conf`'s workspaces are, printed first; its exit code."""
    info("%s: wk %s" % (at(conf)[0], " ".join(argv)))
    return change(inv, conf, argv, stream=True).rc


def benches(inv, conf, ws):
    """The labels of the workspace's tasks on `conf` that have not ended, as `wk status <ws> --json` there lists them."""
    r = run(inv, conf, ["status", ws, "--json"])
    try:
        rows = json.loads(r.out)["tasks"]
    except (ValueError, KeyError, TypeError):
        die("%s: `wk status %s --json` exited %d and printed no tasks: %s" % (at(conf)[0], ws, r.rc, r.err.strip()), r.rc or 1)
    return {row["label"] for row in rows if row["state"] in ("queued", "running", "stalled")}


def last(r):
    """The last line `wk enter <ws> -- git rev-parse` printed: git's answer, whatever a first enter's setup of the workspace
    printed before it (moose, 2026-12-15: git-webkit's text made every ref name no commit)."""
    return r.out.strip().split("\n")[-1].strip()


def resolve(inv, conf, ws, ref):
    """The commit `ref` names in the workspace `ws` on `conf`, or None where it names none."""
    r = run(inv, conf, ["enter", ws, "--", "git", "rev-parse", "--verify", "--quiet", ref + "^{commit}"])
    sha = last(r)
    return sha if r.ok and re.fullmatch(r"[0-9a-f]{40,64}", sha) else None


def head(inv, conf, ws):
    """The commit the workspace `ws` on `conf` is at, read from its HEAD, or why it could not be read."""
    r = run(inv, conf, ["enter", ws, "--", "git", "rev-parse", "HEAD"])
    return last(r) if r.ok and last(r) else "unknown (%s)" % (r.err.strip() or "`git rev-parse HEAD` exited %d" % r.rc)


def image(inv, conf, ws):
    """The version line of the image the workspace `ws` built for the board `conf`, read on its builder, or "none"."""
    builder = inv.machine(conf.builder)
    preset = webkit.resolve(conf.get("image"), "linux")
    lines = (builder.read(webkit.built(preset, "%s/ws/%s/build" % (inv.wk_home_on(builder), ws))) or "").splitlines()
    return lines[1].strip() if len(lines) > 1 and lines[1].strip() else "none"


# Every workspace an A/B makes begins with this, so that `wk ls` tells them apart and `wk rm 'ab-*'` takes them (the
# person, 2026-12-22: "all workspaces produced by ab tasks should start with the ab- prefix to easily identify them").
PREFIX = "ab-"


def arms(name, conf):
    return [(arm, "%s%s-%s-%s" % (PREFIX, name, conf.name, arm)) for arm in ("a", "b")]


def step(inv, conf, argv):
    """`wk <argv>` typed on `conf`; one that fails ends `wk ab` with its code."""
    rc = typed(inv, conf, argv)
    if rc:
        die("%s: `wk %s` exited %d; what was queued before it stays queued" % (conf.name, " ".join(argv), rc), rc)


def source(inv):
    """The workspace `wk ab` is typed in, on this machine (a `wk enter` shell's WK_WORKSPACE, or the directory under
    <wk home>/ws/<name>): where a ref the mirror lacks is fetched from. None where it is typed in none."""
    name = inv.env.get("WK_WORKSPACE")
    if not name:
        pwd = inv.env.get("PWD", "")
        root = inv.wk_home + "/ws/"
        name = pwd[len(root):].split("/")[0] if pwd.startswith(root) else ""
    return name or None


def local(inv, src, ref):
    """The commit `ref` names in the workspace `src` on this machine, where `wk ab` is typed: a branch of the person's own,
    a short sha, a tag, resolved by git there to the full sha the arms are fetched by (a fetch by a branch's name leaves
    FETCH_HEAD and no branch to resolve, and a short sha cannot be fetched at all: moose 2026-12-15, tolken 2026-12-09).
    None where it names none."""
    r = inv.here.run(["git", "-C", "%s/ws/%s/src" % (inv.wk_home, src), "rev-parse", "--verify", "--quiet", ref + "^{commit}"])
    sha = r.out.strip()
    return sha if r.ok and re.fullmatch(r"[0-9a-f]{40,64}", sha) else None


def fetched(inv, conf, ws, ref, src):
    """`ref` fetched into the workspace `ws` on `conf` from the workspace `src` on this machine (the person's own commits,
    which the mirror lacks: tolken, 2026-12-08, an A/B of a branch's commit): by path on the same machine, over wk's ssh
    from another (git's ssh is wk's, so this machine's host key is the tailnet's). `ref` is a full sha (local): git
    serves a commit a branch of the source reaches by its sha."""
    here = inv.fleet.here
    path = "%s/ws/%s/src" % (inv.wk_home, src)
    if at(conf)[0] == here.name:
        argv = ["git", "fetch", "--quiet", path, ref]
    else:
        there = inv.machine(at(conf)[0])
        known = "%s/tools/lib/wk/core/known_hosts.py" % inv.wk_home_on(there)
        ssh = "ssh -o BatchMode=yes -o ConnectTimeout=10 -o 'KnownHostsCommand=%s %%H'" % known
        argv = ["env", "GIT_SSH_COMMAND=" + ssh, "git", "fetch", "--quiet", "%s@%s:%s" % (here.get("user") or inv.env.get("USER", ""), here.name, path), ref]
    info("%s: fetches %s from %s on %s" % (ws, ref, src, here.name))
    return change(inv, conf, ["enter", ws, "--"] + argv).ok


def present(inv, conf, ws, ref, src):
    """The commit `ref` names in `ws` on `conf`, or else what it names in the workspace `wk ab` is typed in (`src`), fetched
    into `ws` by its sha first; (the sha, or None, and why none)."""
    sha = resolve(inv, conf, ws, ref)
    why = "names no commit in %s on %s (`git rev-parse --verify %s^{commit}`)" % (ws, at(conf)[0], ref)
    if sha is None and src and src != ws:
        wanted = local(inv, src, ref)
        if wanted is None:
            why += ", nor in %s, where this is typed" % src
        elif fetched(inv, conf, ws, wanted, src):
            sha = resolve(inv, conf, ws, wanted)
            why += ", and %s, which it names in %s, is not there after its fetch" % (wanted[:12], src)
        else:
            why += ", and its fetch of %s from %s failed" % (wanted[:12], src)
    elif sha is None and not src:
        why += "; typed in a workspace that holds it, it is fetched from there"
    if sha is None and act.flags.dry_run:
        # A workspace a dry run did not make, or a fetch it did not do: the ref stands for its commit until it is typed.
        info("%s: %s is resolved in %s when this is typed for real" % (ws, ref, ws))
        return ref, ""
    return sha, why


def pinned(inv, conf, ws, named, src):
    """{arm: the commit its ref names}, resolved once in `ws` on `conf` and printed; a ref that names none, there or in the
    workspace `wk ab` is typed in, ends `wk ab`."""
    refs = {}
    for arm, ref in named.items():
        refs[arm], why = present(inv, conf, ws, ref, src)
        if refs[arm] is None:
            die("%s: %s %s: nothing is queued" % (arm, ref, why))
        info("%s: %s = %s" % (arm, ref, refs[arm]))
    return refs


def ready(inv, conf):
    """`wk doctor` of `conf` (of a board, from its builder), before anything is queued on it: a row MISSING or unknown ends
    `wk ab` with the doctor's report (the person, 2026-12-08: "wait for it to validate, then walk away and be confident it
    will work"); what waits (a rest, a load) is a benchmark's own to wait for."""
    r = run(inv, conf, ["doctor"] + at(conf)[1])
    if r.rc and OWNED in r.err:
        # A benchmark owns the machine, and `wk doctor` would run beside it (wk.core.dispatch.owned): the A/B is queued
        # behind it, and its tasks read the guards at their start (tolken, 2026-12-11, extra-tooling-issues.md 11).
        info("%s: %s; the A/B is queued behind it" % (conf.name, r.err.strip().split("\n")[0].replace("error: ", "", 1)))
        return
    if r.rc and ABSENT in r.out + r.err and at(conf)[1]:
        # A board's row read "does not answer ssh" between rows that answered (moose, 2026-12-16, TOOLING-ISSUES.md 3 and
        # 14: its Wi-Fi, or the ssh master of a session its reboot cut): read once more before refusing.
        info("%s: a row did not answer; read again in 15 s" % conf.name)
        inv.clock.sleep(15)
        r = run(inv, conf, ["doctor"] + at(conf)[1])
    if r.rc:
        die("%s is not ready (`wk doctor%s` on %s exited %d): nothing is queued\n%s"
            % (conf.name, " " + " ".join(at(conf)[1]) if at(conf)[1] else "", at(conf)[0], r.rc, (r.out + r.err).rstrip("\n")), r.rc)
    info("%s: ready" % conf.name)


def remove(inv, args):
    """The A/B's workspaces removed on every machine (`wk rm <ws> --yes` on each, after wk ab's one question), with their
    builds and their results under build/bench; one that `wk rm` refuses (a task of its still queued or running) is
    said and the rest go on. 0 when every workspace is gone."""
    found, wanted = [], queued_on(inv, args.name, args.machines)
    for conf in wanted:
        existing = made(inv, conf)
        found += [(conf, ws) for _, ws in arms(args.name, conf) if ws in existing]
    if not found:
        info("%s has no workspace on %s" % (args.name, ", ".join(c.name for c in wanted)))
        return 0
    confirm("remove %s: %s, with their builds and results?" % (args.name, ", ".join("%s on %s" % (ws, at(conf)[0]) for conf, ws in found)))
    bad = 0
    for conf, ws in found:
        # Its own tasks first (tolken, 2026-12-10, extra-tooling-issues.md 8: `wk rm` refused the queued arm, and `wk stop
        # --tasks` would have killed everything on the server).
        rc = typed(inv, conf, ["stop", ws, "--yes"]) or typed(inv, conf, ["rm", ws, "--yes"])
        if rc:
            info("%s on %s stays (`wk rm %s` exited %d: a task of its may still run; `wk status %s --on %s`)" % (ws, at(conf)[0], ws, rc, ws, at(conf)[0]))
            bad = 1
    return bad


def queue(inv, args):
    if not args.ref_a or not args.ref_b:
        die("an A/B needs two refs: `wk ab %s <ref-a> <ref-b>`, or `wk ab %s --wait` / `--last` for its report" % (args.name, args.name))
    rounds = args.rounds or str(VARS["wk_bench_rounds"])
    if not rounds.isdigit() or int(rounds) < 1:
        die("--rounds takes a number of runs, at least 1: %s is not one" % rounds)
    named, refs, src = {"a": args.ref_a, "b": args.ref_b}, None, source(inv)
    wanted_machines = [conf for conf in machines(inv, args.machines) if chosen(conf, args.suites)[0]]
    # Every machine is read before anything is queued on any: a machine that is not ready ends it with nothing queued.
    for conf in wanted_machines:
        ready(inv, conf)
    for conf in machines(inv, args.machines):
        have, lacks = chosen(conf, args.suites)
        if lacks:
            info("%s: %s has no %s, left out" % (conf.name, conf.kind, ", ".join(lacks)))
        if not have:
            continue
        existing = made(inv, conf)
        for arm, ws in arms(args.name, conf):
            if ws not in existing:
                step(inv, conf, ["new", ws])
            if refs is None:
                refs = pinned(inv, conf, ws, named, src)
            else:
                sha, why = present(inv, conf, ws, refs[arm], src)
                if sha is None:
                    die("%s: %s %s: what was queued before it stays queued" % (arm, refs[arm], why))
            step(inv, conf, ["enter", ws, "--", "git", "checkout", "--force", "--detach", refs[arm]])
        on = at(conf)[1]
        kind = "linux" if conf.kind == "board" else conf.kind
        wanted = presets(conf, have)
        # The person, 2026-12-06: "Do not apply pgo to 2.46, only to 2.52 onward": where either arm is before upstream's
        # CMake PGO, both arms build and measure the plain presets, so the two are built alike.
        before = [refs[arm] for arm, ws in arms(args.name, conf)
                  if (ws in existing or not act.flags.dry_run) and not run(inv, conf, ["enter", ws, "--"] + webkit.PGO_ARGV + [refs[arm]]).ok]
        plain = bool(before) and any(webkit.resolve(p, kind).pgo for p in wanted)
        if plain:
            wanted = list(dict.fromkeys(webkit.plain(p, kind) for p in wanted))
            info("%s: %s is before upstream's CMake PGO (%s): both arms measure %s"
                 % (conf.name, before[0], webkit.PGO_SINCE[:8], ", ".join(wanted)))
        if conf.kind == "board":
            # Each arm's image of the board, built in its workspace (nothing queued where its record stands) and put in the
            # arm's slot (nothing written where the slot holds it; the flash waits for the build), before anything of WebKit's
            # (K21b-23): an A/B of whole images where the two refs' images differ, of WebKit slots on one image where not.
            for arm, ws in arms(args.name, conf):
                rc = typed(inv, conf, ["build", ws, conf.get("image"), "--detach"])
                if rc == BUSY:
                    info("%s: %s is already building: kept" % (ws, conf.get("image")))
                elif rc:
                    die("%s: `wk build %s %s` exited %d; what was queued before it stays queued" % (conf.name, ws, conf.get("image"), rc), rc)
                rc = typed(inv, conf, ["board", "flash", conf.name, ws, "--slot", arm, "--detach"])
                if rc:
                    die("%s: `wk board flash %s %s --slot %s` exited %d; what was queued before it stays queued" % (conf.name, conf.name, ws, arm, rc), rc)
        for preset in wanted:
            for arm, ws in arms(args.name, conf):
                rc = typed(inv, conf, ["build", ws, preset, "--detach"] + on)
                if rc == BUSY:
                    # `wk build` refuses the same preset twice (BUSY): the build already queued or running is the one
                    # this A/B wants (tolken, 2026-12-06: a second `wk ab` stopped here with the benches unqueued).
                    info("%s: %s is already building: kept" % (ws, preset))
                    continue
                if rc:
                    die("%s: `wk build %s %s` exited %d; what was queued before it stays queued" % (conf.name, ws, preset, rc), rc)
        a, b = [ws for _, ws in arms(args.name, conf)]
        waiting = benches(inv, conf, a)
        for suite in have:
            if "%s:bench:%s" % (a, suite.name) in waiting:
                # An earlier `wk ab`'s bench, still queued or running: queued again it would run twice (tolken, 2026-12-06).
                info("%s: bench %s is already queued: kept" % (a, suite.name))
                continue
            measured = ["--preset", webkit.plain(suites.board_preset(conf) if conf.kind == "board" else suite.preset, kind)] if plain else []
            rc = typed(inv, conf, ["bench", a, suite.name, "--against", b, "--rounds", rounds, "--detach"] + measured + on)
            if rc:
                die("%s: `wk bench %s %s --against %s` exited %d; what was queued before it stays queued" % (conf.name, a, suite.name, b, rc), rc)
    info("%s is queued: `wk ab %s --wait` waits for it and prints the report" % (args.name, args.name))
    return 0


def report(inv, args, wait):
    """The report, after waiting for each machine's chain when `wait`; 1 where a machine failed or a suite did not measure."""
    bad = 0
    for conf in queued_on(inv, args.name, args.machines):
        have, _ = chosen(conf, args.suites)
        if not have:
            continue
        a, b = [ws for _, ws in arms(args.name, conf)]
        print("== %s" % conf.name)
        if wait:
            failed = [ws for ws in (a, b) if typed(inv, conf, ["status", ws, "--wait"])]
            if failed:
                print("%s: the chain of %s did not end measured (`wk status %s --on %s` says how)" % (conf.name, ", ".join(failed), failed[0], at(conf)[0]))
                for ws in failed:
                    # The end of the last task that ran there (TOOLING-ISSUES.md 13: the report said only "did not end
                    # measured", and the failing task's log had to be found by hand).
                    r = run(inv, conf, ["status", ws, "--log"])         # its exit code is the task's: the text is what matters
                    lines = (r.out or r.err).rstrip("\n").split("\n")[-TAIL:]
                    print("%s: the end of its latest task's log (`wk status %s --log --on %s`):\n%s" % (ws, ws, at(conf)[0], "\n".join("    | " + line for line in lines)))
                bad = 1
        for arm, ws in arms(args.name, conf):
            print("%s: %s at %s%s" % (arm, ws, head(inv, conf, ws), (", image " + image(inv, conf, ws)) if conf.kind == "board" else ""))
        for suite in have:
            print("-- %s" % suite.name)
            r = run(inv, conf, ["bench", a, suite.name, "--last"] + at(conf)[1])
            text = r.out if r.ok else "no result: %s" % (r.err.strip() or "`wk bench %s %s --last` exited %d" % (a, suite.name, r.rc))
            print(text.rstrip("\n"))
            if not r.ok or any(line.startswith(BAD) for line in text.splitlines()):
                bad = 1
    return bad


def main(args, inv):
    if args.rm:
        return remove(inv, args)
    if args.wait or args.last:
        return report(inv, args, args.wait)
    return queue(inv, args)
