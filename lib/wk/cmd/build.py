"""Build WebKit in a workspace, as a task in its server's build queue.

`wk build <ws> <preset>` sizes the job count from the cores and free memory of the place it builds in, queues the build
and follows its log. A server runs one task of wk's at a time, a build, a test or a benchmark: a second waits its turn. With no <preset> it repeats
the one the workspace built last. A build that succeeds writes the commit it built and its preset in its output
directory (`wk-built`), which `wk bench` reads. An unknown preset is refused with the list of them. A PGO preset
(jsc-release-pgo, mac-release-pgo) is a task that re-enters wk and builds three times over (lib/wk/bench/pgo.py): the
instrumented build, the collection of its profile under the benchmark guards, and the measured build with full LTO.

Exit code: 0 built, 1 failed or killed, 2 this workspace is already building. With --detach it is 0
once the build is queued, and `wk status <ws> --wait` is the outcome."""

import os

from wk import webkit
from wk.bench import pgo
from wk.core.act import barrier, info
from wk.core import seams
from wk.core.decl import SERVERS, Command, Opt
from wk.core.errors import BUSY
from wk.tasks import GROUP, launch

COMMAND = Command(on=SERVERS, more=webkit.presets_help, takes=("ws", "preset?"),
                  opts=(Opt("--detach", "return once the build is queued"), Opt("--kill", "kill this workspace's build")))


def main(args, inv):
    ws = launch.workspace(inv, args.ws, "build")
    tasks = inv.tasks(inv.here)
    if inv.env.get("PUEUE_GROUP") == GROUP and args.preset:
        # The task of a PGO build, re-entered: the running build is itself, so it is read before the barrier below.
        preset = webkit.resolve(args.preset, inv.fleet.here.kind)
        if preset.pgo:
            return pgo.Build(inv, ws, preset).main()
    building = [t for t in tasks.status() if t.group == GROUP and not t.ended]
    mine = launch.builds(building, ws.name)
    if args.kill:
        for t in mine:
            tasks.kill(t.id)
        info("killed %s" % mine[0].label if mine else "%s is not building" % ws.name)
        return 0
    if mine:
        barrier("%s is already building (%s)\n    `wk status %s --wait` waits for it, `wk build %s --kill` ends it"
                % (ws.name, mine[0].label, ws.name, ws.name), BUSY)
    preset = launch.preset(inv, ws, args.preset)
    if building:
        info("%s runs %s: this build is queued behind it" % (inv.fleet.hostname, ", ".join(t.label for t in building)))
    if preset.pgo:
        label = "%s:build:%s" % (ws.name, preset.name)
        info("%s: a profile-guided build, three builds and a collection in one task" % label)
        id = tasks.add([os.path.join(inv.wk_home, "bin", "wk"), "build", ws.name, preset.name], label, group=GROUP)
        if id is None:
            return 0
        if args.detach:
            info("task %d is queued: `wk status %s --wait` is its outcome, `wk status %s --log` its output" % (id, ws.name, ws.name))
            return 0
        tasks.follow(id)
        task = tasks.wait(id)
        if task.state != seams.DONE:
            launch.failed(tasks, task, label)
        info("%s finished" % label)
        return 0
    return launch.start(inv, ws, preset, "build", args.detach,
                        lambda jobs: webkit.recorded(preset, ws.path + "/build", webkit.build_argv(preset, inv.wk_home, ws.path + "/build", jobs)))
