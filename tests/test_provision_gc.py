import unittest

from wk.core.vars import VARS

from tests.killpoints import converges, dry_run_is_the_plan
from tests.provision import HOME, lanes, server
from tests.pueue import world as pueue_world
from tests.world import ROOT, World
from wk import webkit
from wk.core import hooks
from wk.provision import hooks as hooks_mod
from wk.core.machine import Result

SMALL = {"desk": "kind=workstation", "lin": "kind=linux", "mac": "kind=mac", "vault": "kind=controller"}
LISTING = "ccache                       9 GB\ntmp                          2 MB\n"


def make():
    w = World(confs=SMALL, here="lin")
    w.machines["lin"].files.update({"/junk/tmp": "2 MB", "/junk/ccache": "9 GB"})
    w.machines["mac"].files.update({"/junk/old": "1 MB"})
    return w


class TestGc(unittest.TestCase):
    def setUp(self):
        lanes(self, "tests.provision.toy")
        self.w = make()
        self.lin = self.w.machines["lin"]

    def test_it_lists_each_row_with_its_size_asks_once_and_reclaims_them(self):
        r = self.w.wk("gc", on="lin", stdin="y\n", tty=True)
        self.assertEqual((r.code, r.out, r.err), (0, LISTING, "reclaim the 2 rows on lin? [y/N] "))
        self.assertEqual((r.effects, sorted(self.lin.files)), (["[lin] remove /junk/ccache", "[lin] remove /junk/tmp"], []))

    def test_declined_it_changes_nothing(self):
        r = self.w.wk("gc", on="lin", stdin="n\n", tty=True)
        self.assertEqual((r.code, r.effects), (1, []))
        self.assertIn("error: declined: nothing is changed", r.err)

    def test_without_a_terminal_it_does_not_ask_and_names_yes(self):
        r = self.w.wk("gc", on="lin")
        self.assertEqual((r.code, r.effects), (4, []))
        self.assertIn("pass --yes", r.err)

    def test_with_nothing_to_reclaim_it_says_so_and_asks_nothing(self):
        self.lin.files.clear()
        r = self.w.wk("gc", on="lin")
        self.assertEqual((r.code, r.out, r.err), (0, "nothing to reclaim\n", ""))

    def test_it_reclaims_on_the_machine_it_is_typed_on_alone(self):
        r = self.w.wk("gc", "--yes", on="mac")
        self.assertEqual((r.out, r.effects), ("old                          1 MB\n", ["[mac] remove /junk/old"]))

    def test_a_listing_that_failed_is_refused_and_nothing_is_reclaimed(self):
        self.lin.files["/junk-unlisted"] = "1"
        r = self.w.wk("gc", "--yes", on="lin")
        self.assertEqual((r.code, r.out, r.err, r.effects), (1, "", "error: du died in /junk\n", []))

    def test_a_dry_run_lists_asks_nothing_and_removes_nothing(self):
        r = self.w.wk("gc", "--dry-run", on="lin")
        self.assertEqual((r.code, r.out, r.plan, r.effects), (0, LISTING, ["[lin] remove /junk/ccache", "[lin] remove /junk/tmp"], []))
        self.assertIn("would ask: reclaim the 2 rows on lin? [y/N]\n", r.err)

    def test_the_dry_run_is_the_plan_and_a_killed_run_converges(self):
        dry_run_is_the_plan(self, make, "gc", "--yes")
        converges(self, make, "gc", "--yes")


class TestStaleDownloads(unittest.TestCase):
    def setUp(self):
        lanes(self, "tests.provision.own")
        self.w = World(confs=SMALL)
        self.lin = self.w.machines["lin"]
        server(self.lin)
        self.lin.files.update({HOME + "/cache/pueue-4.0.0": "xxxx", HOME + "/cache/pueue-3.4.1": "xxx"})

    def test_a_download_no_lane_pins_is_listed_with_its_size_and_reclaimed_and_a_pinned_one_is_kept(self):
        r = self.w.wk("gc", "--yes", on="lin")
        self.assertEqual((r.code, r.out), (0, "cache/pueue-3.4.1            3 MB\n"))
        self.assertEqual((r.effects, self.lin.listdir(HOME + "/cache")), (["[lin] remove %s/cache/pueue-3.4.1" % HOME], ["pueue-4.0.0"]))

    def test_a_download_that_cannot_be_sized_fails_the_listing(self):
        self.lin.on(("du", "-sk"), Result(1, "", "du: Permission denied\n"))
        r = self.w.wk("gc", "--yes", on="lin")
        self.assertEqual((r.code, r.out, r.err, r.effects), (1, "", "error: cannot size %s/cache/pueue-3.4.1 on lin: du: Permission denied\n" % HOME, []))

    def test_the_controller_keeps_its_pinned_websocat(self):
        vault = self.w.machines["vault"]
        server(vault)
        vault.files.update({HOME + "/cache/websocat-1.14.0": "x", HOME + "/cache/websocat-1.13.0": "xx"})
        r = self.w.wk("gc", "--yes", on="vault")
        self.assertEqual((r.code, r.effects), (0, ["[vault] remove %s/cache/websocat-1.13.0" % HOME]))


class TestStrays(unittest.TestCase):
    """What is in a wk home and not wk's layout is somebody's leftover: listed with its size, and removed (the person,
    2026-12-29, after every workspace was removed: "no garbage data left on any machine ... wk gc handles this")."""

    def setUp(self):
        lanes(self, "tests.provision.own")
        self.w = World(confs=SMALL)
        self.lin = self.w.machines["lin"]
        server(self.lin)
        self.lin.on(("du", "-sk"), lambda c: "2048\t%s\n" % c.argv[2])
        self.lin.files.update({HOME + "/tmp/slow/fast.json.gz": "x", HOME + "/bugzilla-user": "me", HOME + "/limits": "memory_mb 1\ncores 1\n",
                               HOME + "/ws/x/src/README": "x", HOME + "/secrets/env.sh": "x", HOME + "/claude-env.sh": "x", HOME + "/run/api.sock": ""})

    def test_a_stray_is_listed_with_its_size_and_removed_and_the_layout_is_kept(self):
        r = self.w.wk("gc", "--yes", on="lin")
        self.assertEqual((r.code, r.out), (0, "bugzilla-user                2 MB, not wk's layout in %s\ntmp                          2 MB, not wk's layout in %s\n" % (HOME, HOME)))
        self.assertEqual(r.effects, ["[lin] remove %s/bugzilla-user" % HOME, "[lin] remove %s/tmp" % HOME])
        self.assertEqual(sorted(self.lin.listdir(HOME)), ["claude-env.sh", "limits", "run", "secrets", "ws"])
        self.assertEqual(self.w.wk("gc", on="lin").out, "nothing to reclaim\n")

    def test_every_name_the_roles_write_under_the_wk_home_is_the_layouts(self):
        import glob
        import re
        from wk.provision.hooks import LAYOUT
        names = set()
        for path in glob.glob(ROOT + "/ansible/**/*.yml", recursive=True) + glob.glob(ROOT + "/ansible/**/*.j2", recursive=True):
            with open(path) as f:
                names |= set(re.findall(r"wk_home }}/([A-Za-z0-9_.-]+)", f.read()))
        names |= {"bin", "cache", "git", "ws", "secrets"}       # the wk role's layout, by a loop
        self.assertEqual(names - LAYOUT, set(), "names the roles write that LAYOUT lacks")


class TestPinnedPaths(unittest.TestCase):
    """A pin is a path in the cache: what lies beside it, at any depth on its way, is reclaimed."""

    def setUp(self):
        self.w = World(confs=SMALL)
        self.lin = self.w.machines["lin"]
        server(self.lin)
        self.lin.on(("du", "-sk"), lambda c: "1024\t%s\n" % c.argv[2])
        self.lin.files.update({HOME + "/cache/agents/claude/2.1.308/claude": "x", HOME + "/cache/agents/claude/2.1.200/claude": "xx",
                               HOME + "/cache/agents/claude/.stage/claude": "x", HOME + "/cache/agents/pi/%s/node_modules/pi" % VARS["wk_pi_version"]: "x",
                               HOME + "/cache/pueue-4.0.5/pueue": "x", HOME + "/cache/node-%s/bin/node" % VARS["wk_node"]: "x"})

    def test_an_earlier_claude_and_a_half_made_stage_are_reclaimed_and_the_pinned_ones_kept(self):
        r = self.w.wk("gc", "--yes", on="lin")
        self.assertEqual(r.effects, ["[lin] remove %s/cache/agents/claude/.stage" % HOME, "[lin] remove %s/cache/agents/claude/2.1.200" % HOME])
        self.assertIn("cache/agents/claude/2.1.200", r.out)

    def test_the_pinned_node_is_kept_and_an_earlier_pins_and_a_half_made_stage_are_reclaimed(self):
        for path in ("/cache/agents/claude/2.1.200/claude", "/cache/agents/claude/.stage/claude"):
            del self.lin.files[HOME + path]
        self.lin.files.update({HOME + "/cache/node-22.19.0/bin/node": "x", HOME + "/cache/node.stage/node.tar.xz": "x"})
        r = self.w.wk("gc", "--yes", on="lin")
        self.assertEqual(r.effects, ["[lin] remove %s/cache/node-22.19.0" % HOME, "[lin] remove %s/cache/node.stage" % HOME])
        self.assertEqual(sorted(p[len(HOME):] for p in self.lin.files if "/cache/" in p and "node" in p),
                         ["/cache/agents/pi/%s/node_modules/pi" % VARS["wk_pi_version"], "/cache/node-%s/bin/node" % VARS["wk_node"]])
        self.assertEqual(self.w.wk("gc", "--yes", on="lin").out, "nothing to reclaim\n")

    def test_the_pinned_pi_is_kept_and_an_earlier_pins_and_an_unpinned_one_are_reclaimed(self):
        for path in ("/cache/agents/claude/2.1.200/claude", "/cache/agents/claude/.stage/claude"):
            del self.lin.files[HOME + path]
        self.lin.files.update({HOME + "/cache/agents/pi/1.6.1/node_modules/pi": "x", HOME + "/cache/agents/pi/node_modules/pi": "x",
                               HOME + "/cache/agents/pi/package.json": "{}"})
        r = self.w.wk("gc", "--yes", on="lin")
        self.assertEqual(r.effects, ["[lin] remove %s/cache/agents/pi/%s" % (HOME, name) for name in ("1.6.1", "node_modules", "package.json")])
        self.assertEqual(sorted(p[len(HOME):] for p in self.lin.files if "/cache/agents/pi/" in p),
                         ["/cache/agents/pi/%s/node_modules/pi" % VARS["wk_pi_version"]])

    def test_a_mac_keeps_its_pinned_build_tools_and_an_earlier_pins_and_a_half_made_stage_are_reclaimed(self):
        self.w = World(confs=SMALL, here="mac")
        mac = self.w.machines["mac"]
        server(mac)
        mac.on(("du", "-sk"), lambda c: "1024\t%s\n" % c.argv[2])
        kept = dict.fromkeys(list(webkit.mac_tools(HOME).values()) + [HOME + "/cache/pueue-4.0.5/pueue"], "x")
        mac.files.update(dict(kept, **{HOME + "/cache/cmake-4.1.2/CMake.app/Contents/bin/cmake": "x", HOME + "/cache/ninja-1.13.1/ninja": "x",
                                       HOME + "/cache/tools.stage/cmake.archive": "x"}))
        r = self.w.wk("gc", "--yes", on="mac")
        self.assertEqual(r.effects, ["[mac] remove %s/cache/%s" % (HOME, name) for name in ("cmake-4.1.2", "ninja-1.13.1", "tools.stage")])
        self.assertEqual({path: text for path, text in mac.files.items() if "/cache/" in path}, kept)

    def test_the_controller_keeps_xcode_and_each_linux_servers_ubuntu_image(self):
        self.w = World(confs=dict(SMALL, lin="kind=linux\narch=arm64\nos=24.04"))
        vault = self.w.machines["vault"]
        server(vault)
        vault.on(("du", "-sk"), lambda c: "1024\t%s\n" % c.argv[2])
        image = VARS["wk_ubuntu"]["24.04"]["arm64"]["url"].rsplit("/", 1)[-1]
        vault.files.update({HOME + "/cache/" + VARS["wk_xcode_xip"]: "x", HOME + "/cache/" + image: "x",
                            HOME + "/cache/ubuntu-22.04.4-live-server-arm64.iso": "x", HOME + "/cache/openbao-2.7.3/bao": "x"})
        r = self.w.wk("gc", "--yes", on="vault")
        self.assertEqual(r.effects, ["[vault] remove %s/cache/openbao-2.7.3" % HOME, "[vault] remove %s/cache/ubuntu-22.04.4-live-server-arm64.iso" % HOME])


CLAUDE, SAMPLY = "agents/claude/" + VARS["wk_claude_version"], "samply-" + VARS["wk_samply_version"]
ANSIBLE = "ansible-" + VARS["wk_ansible_wheels"]["ansible"]["version"]
JETSTREAM3, SPEEDOMETER3 = "jetstream3-" + VARS["wk_jetstream3"]["commit"], "speedometer3-" + VARS["wk_speedometer3"]["commit"]
SERVER = [CLAUDE, "agents/pi/" + VARS["wk_pi_version"], "node-" + VARS["wk_node"], JETSTREAM3, SPEEDOMETER3, "pueue-" + VARS["wk_pueue_version"]]
SDK = "webkit-container-sdk-" + __import__("wk.webkit", fromlist=["PROJECT"]).PROJECT["sdk_image"].rsplit(":", 1)[1]
# What each kind's roles install under cache/ (ansible/site.yml), which is what `wk gc` keeps there: a role that comes
# to install another download is given its pin by its lane, and its row here. A Linux server's also keeps `yocto`, the
# downloads and shared state a board's image build leaves there (webkit.image_argv).
INSTALLED = {
    "desk": [CLAUDE, ANSIBLE, SAMPLY],
    "lin": SERVER[:-1] + [SAMPLY] + SERVER[-1:] + ["yocto", "buildroot", SDK],
    "box": [pin for pin in SERVER if pin not in (JETSTREAM3, SPEEDOMETER3)] + ["yocto", "buildroot", SDK],
    "mac": SERVER[:-1] + ["cmake-" + VARS["wk_cmake_version"], "ninja-" + VARS["wk_ninja_version"], "ccache-" + VARS["wk_ccache_version"], SAMPLY] + SERVER[-1:],
    "vault": [CLAUDE, "websocat-" + VARS["wk_websocat_version"], VARS["wk_xcode_xip"],
              VARS["wk_ubuntu"]["24.04"]["arm64"]["url"].rsplit("/", 1)[-1]],
}


class TestEachKindPinsWhatItsRolesInstall(unittest.TestCase):
    def test_the_pins_of_each_kind_of_machine_are_exactly_what_its_roles_install_in_its_cache(self):
        """`box` is a shared machine off the tailnet, which is given no samply and no JetStream 3."""
        w = World(confs=dict(SMALL, lin="kind=linux\narch=arm64\nos=24.04", box="kind=linux\ngateway=gw.example:22"))
        self.assertEqual({name: hooks.collect("pins", w.inv(name), w.confs[name]) for name in INSTALLED}, INSTALLED)


class TestAMacsXcodeCache(unittest.TestCase):
    """Xcode's compilation cache in the login's DerivedData (310 GB on tolken, 2026-12-29): a cache shared across
    workspaces, reclaimed by `wk gc --caches` alone (the person: "gc should be able to clean this cache optionally"),
    and not while a build task runs."""

    def setUp(self):
        lanes(self, "tests.provision.own")
        self.w = pueue_world(here="mac", confs=SMALL)
        self.mac = self.w.machines["mac"]
        server(self.mac)
        self.path = self.mac.home + hooks_mod.XCODE_CACHE
        self.mac.files[self.path + "/builtin/v1/objects"] = "x"
        self.mac.on(("du", "-sk", self.path), "325058560\t%s\n" % self.path)

    def test_plain_gc_leaves_it_and_caches_lists_it_with_its_size_and_removes_it(self):
        self.assertEqual(self.w.wk("gc").out, "nothing to reclaim\n")
        r = self.w.wk("--dry-run", "gc", "--caches")
        self.assertEqual((r.code, r.out, r.plan, r.effects),
                         (0, "%-28s 317440 MB in ~%s: the next Xcode build compiles cold\n" % ("Xcode's compilation cache", hooks_mod.XCODE_CACHE),
                          ["[mac] remove %s" % self.path], []))
        r = self.w.wk("gc", "--caches", "--yes")
        self.assertEqual((r.code, r.effects), (0, ["[mac] remove %s" % self.path]))
        self.assertEqual(self.w.wk("gc", "--caches").out, "nothing to reclaim\n")

    def test_not_while_a_build_runs_whose_xcodebuild_may_write_it(self):
        self.w.workspace("x", on="mac")
        self.assertEqual(self.w.wk("build", "x", "mac-release", "--detach").code, 0)
        self.assertEqual(self.w.wk("gc", "--caches").out, "nothing to reclaim\n")

    def test_a_linux_server_has_none(self):
        w = World(confs=SMALL)
        lin = w.machines["lin"]
        server(lin)
        lin.files[lin.home + hooks_mod.XCODE_CACHE + "/builtin/x"] = "x"
        self.assertEqual(w.wk("gc", "--caches", on="lin").out, "nothing to reclaim\n")

    def test_the_dry_run_is_the_plan_and_a_killed_run_converges(self):
        def make():
            w = pueue_world(here="mac", confs=SMALL)
            server(w.machines["mac"])
            w.machines["mac"].files[self.path + "/builtin/v1/objects"] = "x"
            w.machines["mac"].on(("du", "-sk", self.path), "1024\t%s\n" % self.path)
            return w
        dry_run_is_the_plan(self, make, "gc", "--caches", "--yes")
        converges(self, make, "gc", "--caches", "--yes")


class TestAWorkstation(unittest.TestCase):
    """A workstation holds no workspace and no pueue: its cache alone is looked into."""

    def setUp(self):
        self.w = World(confs=SMALL)
        self.desk = self.w.machines["desk"]
        self.desk.on(("du", "-sk"), lambda c: "1024\t%s\n" % c.argv[2])
        self.kept = {"%s/cache/%s/samply" % (HOME, SAMPLY): "x", "%s/cache/%s/claude" % (HOME, CLAUDE): "x",
                     "%s/cache/%s/bin/ansible-playbook" % (HOME, ANSIBLE): "x"}
        self.desk.files.update(self.kept)

    def test_with_its_pinned_samply_claude_and_ansible_alone_it_has_nothing_to_reclaim(self):
        r = self.w.wk("gc", "--yes", on="desk")
        self.assertEqual((r.code, r.out, r.err, r.effects), (0, "nothing to reclaim\n", "", []))
        self.assertEqual([call.argv for call in self.desk.calls], [])

    def test_an_earlier_samply_claude_and_ansible_and_each_half_made_stage_are_reclaimed_and_the_pinned_ones_kept(self):
        self.desk.files.update({HOME + "/cache/samply-0.12.0/samply": "x", HOME + "/cache/samply.stage/samply.tar.xz": "x",
                                HOME + "/cache/ansible-12.0.0/bin/ansible-playbook": "x",
                                HOME + "/cache/agents/claude/2.1.200/claude": "x", HOME + "/cache/agents/claude/.stage/install.sh": "x"})
        r = self.w.wk("gc", "--yes", on="desk")
        self.assertEqual((r.code, r.err), (0, ""))
        self.assertEqual(r.effects, ["[desk] remove %s/cache/%s" % (HOME, rel) for rel in
                                     ("agents/claude/.stage", "agents/claude/2.1.200", "ansible-12.0.0", "samply-0.12.0", "samply.stage")])
        self.assertEqual({path: text for path, text in self.desk.files.items() if "/cache/" in path}, self.kept)
        self.assertEqual(self.w.wk("gc", on="desk").out, "nothing to reclaim\n")

    def test_what_a_server_alone_is_given_is_not_kept_on_a_workstation(self):
        self.desk.files.update({HOME + "/cache/pueue-%s/pueue" % VARS["wk_pueue_version"]: "x", HOME + "/cache/agents/pi/%s/node_modules/pi" % VARS["wk_pi_version"]: "x"})
        r = self.w.wk("gc", "--yes", on="desk")
        self.assertEqual(r.effects, ["[desk] remove %s/cache/agents/pi" % HOME, "[desk] remove %s/cache/pueue-%s" % (HOME, VARS["wk_pueue_version"])])

    def test_the_dry_run_is_the_plan_and_a_killed_run_converges(self):
        def make():
            w = World(confs=SMALL)
            w.machines["desk"].on(("du", "-sk"), lambda c: "1024\t%s\n" % c.argv[2])
            w.machines["desk"].files.update(dict(self.kept, **{HOME + "/cache/samply-0.12.0/samply": "x", HOME + "/cache/samply.stage/x": "x"}))
            return w
        dry_run_is_the_plan(self, make, "gc", "--yes")
        converges(self, make, "gc", "--yes")
