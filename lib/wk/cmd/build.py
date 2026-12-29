"""Build WebKit in a workspace, as a task in its server's build queue.

`wk build <ws> <preset>` sizes the job count from the cores and free memory of the place it builds in, queues the build
and follows its log. A server runs one task of wk's at a time, a build, a test or a benchmark: a second waits its turn. With no <preset> it repeats
the one the workspace built last. A plain build (jsc-release, gtk-debug, mac-release) changes nothing in the checkout: it
builds what is there (the person, 2026-12-28: an agent in the person's own checkout builds there). A build that reads
one of wk's patches to upstream (patches/, PLAN.md Patches) first applies it to the checkout, in the task, fresh (the
paths it touches put back as HEAD has them first): a patch of Tools/yocto alone is an image's or a cross build's, and
one marked `For: pgo` a profile-guided preset's, each phase's; one that does not apply ends it, NOT BUILT, before
anything is built. A build that succeeds writes the commit it built, its preset and the patches in its output
directory (`wk-built`), which `wk bench` reads. A CMake build runs upstream's clangd setup (CLANGD_AUTO_SETUP: its
`.clangd` in the checkout, a compile database of every real source file, and the checkout's `compile_commands.json`
pointed at the preset built last through the conf `wk build` writes there, webkit.clangd_conf), so clangd, Zed's in the
container, reads it. An unknown preset is refused with the list of them. A PGO preset
(jsc-release-pgo, mac-release-pgo; wpe-release-pgo for a 64-bit board) is three tasks, each after the one before and
each re-entering wk (lib/wk/bench/pgo.py), labelled <ws>:build:<preset>:gen, :collect and :use: the instrumented build,
the collection of its profile under the benchmark guards (on a board, in the board's group, the legs on the board), and
the measured build with full LTO (on a board then deployed as the slot); on a board the first is queued after the
workspace's image build and flashes still queued, where its instrumented products stand too (a chain typed again). A task that fails fails the ones after it;
`wk build <ws> --kill` kills all three. A checkout before upstream's CMake PGO (94556bd2, 2026-04-10:
2.46 is) is refused a PGO preset, naming the plain one (the person, 2026-12-06: "only to 2.52 onward").

A board's image (image-rpi5-64, image-rpi4-64, image-rpi4-32, image-rpi3-32; PLAN.md K21b-2; image-rpi5-32, the Pi 5's
32-bit userland, a target wk's patch 0002 adds, K21b-9) builds on a Linux server, in the workspace's container, as one
task: wk's patches applied, as before every build, then wk's image extras (bench, ab: lib/wk/bench/yocto/) are copied
into the checkout's Tools/yocto/image_extras/, then upstream's `Tools/Scripts/cross-toolchain-helper
--cross-target=<target>`, with WEBKIT_CROSS_IMAGE_EXTRAS=bench+ab (upstream's variable for its
--image-extras), builds the SDK (`--build-toolchain`) and the image
(`--build-image`) in its own workdir, WebKitBuild/CrossToolChains/<target>/ (hours the first time; the downloads and
Yocto's shared state are kept in the wk home's cache/yocto/). The images are copied to <ws>/build/<preset>/, and
`wk-built` there names the commit, upstream's version line (`<target> <hash>`, which the image carries as
/usr/share/cross-target-info-version) and the files. Nothing is flashed by hand: `wk board flash <board> <ws>` installs
the image from the board's rescue the first time and writes an arm's slot afterwards (K21b-22, K21b-25); the board's
name and the fleet's Wi-Fi reach it then, from the controller's store (`wk key set wifi-ssid`, `wk key set
wifi-psk`). The medium holds three systems (the `ab` extra, K21b-21: the rescue, arm a and arm b, each a boot
partition and a root, and wkdata, which an image change keeps), the rescue the default boot and an arm booted once by
the board's `wk-ab boot a|b`, so a failed boot lands in the rescue and an A/B is of whole images, a boot per leg.

`wk build <ws> wpe-release --on <board>` builds WPE for a bench board (PLAN.md K21b-3): typed anywhere, it runs on the
board's builder, in the workspace there, as upstream's cross build, `build-webkit --wpe --release
--cross-target=<the target of the board's image>`, which builds through the helper in the SDK of the image's hash (the
extras placed as the image's build places them, the same Yocto caches: the SDK of a workspace that never built the image
comes from the shared state, not from nothing). Jobs are sized as a port's compile. The products are
<ws>/build/WPE/Release_<target>/ (upstream's name for a cross configuration), and `wk-built` there names the commit, the
preset and the SDK's version line. Only wpe-release is built for a board: gtk, jsc, mac and image presets are refused.
The same task then deploys the build to the board as its slot, /var/wk/slots/<ws>-<preset>/ (K21b-5,
lib/wk/bench/slot.py): bin/, lib/, a manifest of their files' sha256 and wk-built, tarred over ssh from the builder and
checked on the board with `sha256sum -c` before they replace the slot, so a build that succeeded is on the board. A
board that does not answer fails the task after the build (`wk board boot <board>`, then the build again, which has
nothing left to compile).

The Buildroot images for the Pi 3 and the Pi 4 (image-rpi3-32-buildroot, image-rpi4-32-buildroot; PLAN.md K21b-9) are
the WPE project's Buildroot fork (WebPlatformForEmbedded/buildroot, branch `wpe`, at a pinned commit) with wk's external
tree (lib/wk/bench/buildroot/: a defconfig per board, Tailscale and the same two boot-partition files), built as one
task: wk's patches applied, then the fork's container (Ubuntu 22.04, lib/wk/bench/buildroot/Containerfile) made by the
host's podman when it is missing, and in it `make <defconfig>` then `make wpewebkit-rebuild all`, the WebKit being the
workspace's checkout (WPEWEBKIT_OVERRIDE_SRCDIR), the output under <ws>/build/buildroot/<preset>/, the downloads and
ccache in the wk home's cache/buildroot/. sdcard.img is copied to <ws>/build/<preset>/ with `wk-built` (the commit, the
fork's commit and the defconfig, the files); its two slots are K21b-14b's.

A build of another preset than the workspace's running one is queued behind it. Before anything is queued the free
disk under the workspace is read against what the build needs: about 70 GB for a Mac port's PGO chain (tolken,
2026-12-10: the instrumented tree 32 to 34 GB beside the measured products, the profiles and the jsc tree; the data
volume filled and every build died, extra-tooling-issues.md 6), the doctor's floor of 20 for any other; too little is
a barrier, which --force crosses.

Exit code: 0 built, 1 failed or killed, 2 this workspace is already building this preset. With --detach it is 0
once the build is queued, and `wk status <ws> --wait` is the outcome."""

import os

from wk import webkit
from wk.bench import guards, pgo, slot
from wk.core.act import barrier, die, info
from wk.core import act, seams
from wk.core.decl import SERVERS, Command, Opt
from wk.core.errors import BUSY, Unreachable
from wk.core.vars import VARS
from wk.tasks import GROUP, launch

FLASH = """the image is in %(out)s (wk-built names its files)
    install it: `wk board flash <board> <ws>` (from the board's rescue the first time, into an arm's slot after; `wk build --help` says more)"""
COMMAND = Command(on=SERVERS, more=webkit.presets_help, takes=("ws", "preset?"), board=True,
                  opts=(Opt("--detach", "return once the build is queued"), Opt("--kill", "kill this workspace's build")))


def main(args, inv):
    ws = launch.workspace(inv, args.ws, "build")
    tasks = inv.tasks(inv.here)
    group = inv.env.get("PUEUE_GROUP")
    if args.preset and group and group in (GROUP, args.board and args.board.name):
        # A task of a PGO build, re-entered (its collection on a board in the board's group): the running build is
        # itself, so it is read before the barrier below, and its phase is its own label's (pgo.phase).
        preset = webkit.resolve(args.preset, inv.fleet.here.kind)
        if preset.pgo:
            preset = webkit.cross(preset, args.board) if args.board else preset
            return pgo.Build(inv, ws, preset, args.board).main(pgo.phase(tasks, group, ws, preset))
    building = [t for t in tasks.status() if t.group in (GROUP, args.board and args.board.name) and not t.ended]
    mine = launch.builds(building, ws.name)
    if args.kill:
        # Together: a PGO build's tasks wait for the one before, and pueue removes a task another waits for only with it.
        tasks.kill(*[t.id for t in mine])
        info("killed %s" % ", ".join(t.label for t in mine) if mine else "%s is not building" % ws.name)
        return 0
    preset = launch.preset(inv, ws, args.preset, "build")
    if args.board:
        preset = webkit.cross(preset, args.board)
    elif webkit.for_board(preset):
        die("%s is built for a 64-bit bench board, whose collection runs on the board: `wk build %s %s --on <board>` (the "
            "64-bit boards: %s)" % (preset.name, ws.name, preset.name,
                                    ", ".join(c.name for c in inv.fleet.machines() if c.kind == "board" and webkit.wide(c)) or "none"))
    room(inv, ws, preset)
    label = "%s:build:%s" % (ws.name, preset.name)
    # The same build twice is refused; a build of another preset (`wk ab` queues jsc-release-pgo then mac-release-pgo
    # in each workspace) waits its turn behind the workspace's running one, as it would behind another workspace's.
    if any(t.label.split(":")[:3] == label.split(":") for t in mine):
        barrier("%s is already building (%s)\n    `wk status %s --wait` waits for it, `wk build %s --kill` ends it"
                % (ws.name, label, ws.name, ws.name), BUSY)
    if mine:
        info("%s runs %s: this build is queued behind it" % (ws.name, ", ".join(t.label for t in mine)))
    elif building:
        info("%s runs %s: this build is queued behind it" % (inv.fleet.hostname, ", ".join(t.label for t in building)))
    clangd(inv, ws, preset)
    if preset.pgo:
        driver = inv.driver(ws.driver, inv.here)
        if not inv.here.run(driver.exec_argv(ws, webkit.PGO_ARGV + ["HEAD"])).ok:
            die("%s is at a commit before upstream's CMake PGO (%s): profile-guided builds are for 2.52 onward (the person, "
                "2026-12-06); `wk build %s %s` builds it plain" % (ws.name, webkit.PGO_SINCE[:8], ws.name, preset.pgo))
        done = already(inv, ws, preset, args.board)
        if done:
            info(done)
            return 0
        return chain(inv, tasks, ws, preset, args)
    out = ws.path + "/build"
    if preset.system in webkit.IMAGES:
        launch.start(inv, ws, preset, "build", args.detach, lambda jobs: webkit.image_argv(preset, inv.wk_home, out, jobs))
        if not args.detach and not act.flags.dry_run:
            info(FLASH % {"out": webkit.output(preset, out)})
        return 0
    after = slot.deploy(webkit.products(preset, out), args.board, slot.path(ws.name, preset.name)) if args.board else None
    return launch.start(inv, ws, preset, "build", args.detach,
                        lambda jobs: webkit.recorded(preset, inv.wk_home, out, webkit.build_argv(preset, inv.wk_home, out, jobs)), after)


MAC_PGO_GB, FLOOR_GB = 70, 20
# Upstream's clangd setup needs one file of the checkout's own: the candidates its build picks the checkout's
# compile_commands.json from (webkit.clangd_conf), written before the build is queued (killed after the queue and
# typed again, the build is already building and the file is in place). A `.clangd` wk wrote before 2026-12-29 is
# removed, so that upstream's build writes its own there.
OLD_CLANGD = "# Written by wk build "


def clangd(inv, ws, preset):
    if preset.system != webkit.CMAKE:
        return
    m, src = inv.here, ws.path + "/src"
    text = webkit.clangd_conf(preset, inv.fleet.here.kind, ws.path + "/build")
    if m.read(src + "/" + webkit.CLANGD_CONF) != text:
        m.write(src + "/" + webkit.CLANGD_CONF, text)
    if (m.read(src + "/.clangd") or "").startswith(OLD_CLANGD):
        m.remove(src + "/.clangd")


def room(inv, ws, preset):
    """The free disk under the workspace, against what a build of `preset` needs (the module's docstring): a barrier
    where it is less. A df that fails is not read: the build says."""
    need = MAC_PGO_GB if preset.pgo and not preset.jsc_only and preset.system == webkit.XCODE else FLOOR_GB
    r = inv.here.run(["df", "-Pk", ws.path])
    if not r.ok:
        return
    free = int(r.out.splitlines()[-1].split()[3]) // 2 ** 20
    if free < need:
        barrier("%d GB free under %s, and %s needs about %d\n    `wk gc`, or `wk rm` a workspace that is done" % (free, ws.path, preset.name, need))


def already(inv, ws, preset, board):
    """A profile-guided build that is done and recorded (PLAN.md K21c): its measured products' `wk-built` is complete (the
    use phase ends it with the profile's line) and of the workspace's HEAD with wk's patches as they are (the products
    guard's judgement) and the measured build's configuration as it is, and for a board the slot holds that record to the byte (its deploy copied it beside the manifest
    it checked). Then nothing is queued, and a re-typed `wk ab` keeps the build it has. A phase that failed leaves no
    complete record, so the chain runs again from its first phase. The line that says so, or None."""
    out = ws.path + "/build"
    text = inv.here.read(webkit.built(preset, out))
    record = webkit.record(text)
    if record is None or not any(line.startswith("profile ") for line in text.splitlines()):
        return None
    head = inv.here.run(["git", "-C", ws.path + "/src", "rev-parse", "HEAD"])
    done = pgo.Build(inv, ws, preset, board).done()
    if not head.ok or not webkit.current(record, head.out.strip(), preset, webkit.configuration(done, inv.wk_home, out)):
        return None
    where = webkit.output(preset, out)
    if board:
        where = "%s on %s" % (slot.path(ws.name, preset.name), board.name)
        try:
            if inv.machine(board.name).read(slot.path(ws.name, preset.name) + "/" + webkit.BUILT) != text:
                return None
        except Unreachable:
            return None
    return "%s: %s is built already, of %s with its profile (%s): nothing queued" % (ws.name, preset.name, record[0][:12], where)


def chain(inv, tasks, ws, preset, args):
    """A PGO build's three tasks (lib/wk/bench/pgo.py), each `--after` the one before, each re-entering `wk build` for its
    phase: the collection in the board's group for a board, every other in the build group. Unless detached, each is
    followed in turn, and a task that fails ends the command with its log (pueue fails the ones after it)."""
    argv = [os.path.join(inv.wk_home, "bin", "wk"), "build", ws.name, preset.name] + (["--on", args.board.name] if args.board else [])
    first = pgo.Build(inv, ws, preset, args.board).resume()
    phases = pgo.PHASES[pgo.PHASES.index(first):]
    labels = [pgo.label(ws.name, preset, phase) for phase in phases]
    if first == "gen":
        info("a profile-guided build, three tasks each after the one before: %s" % ", ".join(labels))
    else:
        info("a profile-guided build whose %s of this commit: it resumes at %s, %s" % (
            "instrumented products stand" if first == "collect" else "instrumented products and profile stand", first, ", ".join(labels)))
    # A board's chain is queued after the workspace's image build and its flashes to the board that have not ended (`wk ab`
    # types those first): without that, a chain typed again whose instrumented products stood resumed at `collect`, which
    # pueue ran at once, before the image it needed was flashed (moose, 2026-12-16, TOOLING-ISSUES.md 18); a fresh chain's
    # gen was ordered behind the image build by the build group alone.
    ahead = [t.id for t in guards.ahead(inv, inv.here, ws, webkit.resolve(args.board.get("image"), inv.fleet.here.kind))] if args.board else []
    if ahead:
        info("queued after %s" % ", ".join(t.label for t in inv.tasks(inv.here).status() if t.id in ahead))
    ids = []
    for phase, label in zip(phases, labels):
        group = args.board.name if args.board and phase == "collect" else GROUP
        ids.append(tasks.add(launch.bounded(argv, VARS["wk_board_task_wait"]) if group != GROUP else argv, label, group=group,
                             after=ids[-1:] or ahead))
        if ids[-1] is None:
            ids = []        # --dry-run: what would follow names no task to wait for
    if not ids:
        return 0
    if args.detach:
        info("tasks %s are queued: `wk status %s --wait` is their outcome, `wk status %s --log` their output"
             % (", ".join(map(str, ids)), ws.name, ws.name))
        return 0
    for id, label in zip(ids, labels):
        tasks.follow(id)
        task = tasks.wait(id)
        if task.state != seams.DONE:
            launch.failed(tasks, task, label)
    info("%s finished" % ", ".join(labels))
    return 0
