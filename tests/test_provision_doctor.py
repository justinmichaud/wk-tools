import unittest

from tests import ROOT
from tests.provision import CHARGING, DF, HOME, METAL, PMSET, QUIET, LOCK_STATUS, SCREEN_LOCK, SHA, SLEEP_DISABLED, TOOLS, charging, controller, lanes, mac, provisioned, server, spotlight
from tests.world import World
from wk.agent import session
from wk.core.machine import Result
from wk.core.vars import VARS
from wk.provision import ansible
from wk import webkit

SMALL = {"desk": "kind=workstation", "lin": "kind=linux", "mac": "kind=mac", "vault": "kind=controller"}
CONTROLLER = ("vault\n  ok       ssh            OpenSSH_9.6\n"
              "  ok       host keys      from the tailnet: %s/lib/wk/core/known_hosts.py %%H\n  ok       git            git version 2.43.0\n"
              "  ok       tailscale      100.64.0.1 vault\n  ok       ansible        ansible-playbook [core 2.19.3]\n"
              "  ok       xorriso        xorriso 1.5.6\n  ok       qemu-nbd       qemu-nbd 8.2.2\n"
              "  ok       websocat       %s\n  ok       claude code    2.1.308, for `wk key login`\n" % (ROOT, ansible.websocat(HOME)))
SETUP = "wk machine setup lin, typed on vault"
MAC_SETUP = "wk machine setup mac, typed on vault"


def rows(out):
    """{name: (status, detail, remedy)} of `wk doctor`'s text: one line per row, a `fix:` line under one that is not ok."""
    found, last = {}, None
    for line in out.splitlines():
        if line[11:].startswith("fix: "):
            found[last] = found[last][:2] + (line[16:],)
        elif line.startswith("  "):
            last = line[11:25].strip()
            found[last] = (line[2:10].strip().lower(), line[26:], "")
    return found


class Toy(unittest.TestCase):
    def setUp(self):
        lanes(self, "tests.provision.toy")
        self.w = World(confs=SMALL, here="lin")
        self.lin = self.w.machines["lin"]

    def doctor(self, *words, **how):
        return self.w.wk("doctor", *words, **how)


class TestDoctor(Toy):
    def test_on_a_server_it_reports_that_server_alone_and_asks_no_other(self):
        self.lin.files["/rows/mirror"] = "ok|fetched today|"
        r = self.doctor()
        self.assertEqual((r.code, r.out, [c for c in r.calls if not c.startswith("[lin]")]), (0, "lin\n  ok       mirror         fetched today\n", []))

    def test_it_changes_nothing(self):
        self.assertEqual(self.doctor().effects, [])

    def test_a_missing_row_is_shouted_with_its_remedy_and_the_exit_code_is_1(self):
        self.lin.files.update({"/rows/pueue": "missing|no pueue|wk machine setup lin --stage pueue", "/rows/sdk": "unknown|podman died|"})
        r = self.doctor()
        self.assertEqual((r.code, r.out), (1, "lin\n  MISSING  pueue          no pueue\n           fix: wk machine setup lin --stage pueue\n"
                                              "  unknown  sdk            podman died\n"))

    def test_an_unknown_row_with_nothing_missing_needs_a_person(self):
        self.lin.files["/rows/sdk"] = "unknown|podman died|wk machine setup lin"
        r = self.doctor()
        self.assertEqual(r.code, 4)
        self.assertIn("  unknown  sdk            podman died\n           fix: wk machine setup lin\n", r.out)

    def test_on_the_controller_it_reports_the_controller(self):
        self.w.machines["vault"].files["/rows/injector"] = "ok|login held|"
        self.assertEqual(self.doctor(on="vault").out, "vault\n  ok       injector       login held\n")

    def test_typed_on_a_workstation_it_reports_the_workstations_own_rows(self):
        """2026-12-08: the ssh key the git hosts accept is the workstation's, so its doctor runs there (wk.creds.hooks)."""
        self.w.machines["desk"].on(("ssh",), Result(255, "", "git@github.com: Permission denied (publickey).\n"))
        r = self.doctor(on="desk")
        self.assertNotIn("wk doctor runs on", r.err)
        self.assertEqual((r.code, r.out.splitlines()[0]), (0, "desk"))     # its rows are the credentials' (tests/test_creds_hooks.py)


class TestDoctorWorkspace(Toy):
    def test_a_workspace_is_reported_by_the_server_that_holds_it_whose_hooks_get_the_workspace(self):
        self.w.workspace("x", on="lin")
        r = self.doctor("x")
        self.assertEqual((r.code, r.out), (0, "x (workspace on lin)\n  ok       checkout       /home/u/wk/ws/x\n"))

    def test_on_the_controller_a_workspace_is_reported_by_the_server_that_holds_it_and_all_is_refused(self):
        self.w.workspace("x", on="lin")
        r = self.doctor("x", on="vault")
        self.assertEqual((r.code, r.calls[:3]), (0, ["[vault] tailscale ip -4 vault", "[vault] GET /ws", "[lin] wk doctor x"]))
        r = self.doctor("--all", on="vault")
        self.assertEqual((r.code, r.err), (1, "error: vault holds no workspace: `wk doctor --all` is typed on the server that holds it\n"
                                              "usage: wk doctor [--all] [<ws>]\n"))

    def test_on_a_server_a_workspace_it_does_not_hold_is_refused(self):
        self.w.workspace("x", on="mac")
        r = self.doctor("x")
        self.assertEqual((r.code, r.err), (1, "error: no workspace named x on lin: `wk ls` lists them, `wk new x` makes it\n"))

    def test_on_a_server_all_adds_its_own_workspaces(self):
        self.w.workspace("y", on="lin")
        self.assertEqual(self.doctor("--all").out, "lin\ny (workspace on lin)\n  ok       checkout       /home/u/wk/ws/y\n")


class Own(unittest.TestCase):
    def setUp(self):
        lanes(self, "tests.provision.own")
        self.w = World(confs=SMALL, here="lin")
        server(self.w.machines["lin"])
        self.lin = self.w.machines["lin"]

    def rows(self, **how):
        r = self.w.wk("doctor", **how)
        return r.code, rows(r.out)


class TestServerRows(Own):
    def test_a_server_that_was_set_up_is_all_ok(self):
        provisioned(self.lin)
        r = self.w.wk("doctor")
        self.assertEqual((r.code, r.out), (0, "lin\n  ok       load           0.20, below 1.6\n  ok       rest           no build or test has ended\n"
                                              "  ok       other tasks    none\n  ok       cpu            no process above 10%% of a core\n"
                                              "  ok       python3        3.11\n  ok       git            git version 2.43.0\n"
                                              "  ok       wk commit      %s\n  ok       wk on PATH     %s/bin/wk\n  ok       layout\n"
                                              "  ok       host keys      from the tailnet: %s/lib/wk/core/known_hosts.py %%H\n"
                                              "  ok       disk           100 GB free in %s, and the floor is 20\n"
                                              "  ok       clock          0 s from this machine's, and the bound is 30\n" % (SHA, HOME, TOOLS, HOME)))

    def test_a_bare_server_lacks_the_checkout_the_path_and_the_layout_and_setup_on_the_controller_is_the_remedy(self):
        code, found = self.rows()
        self.assertEqual(code, 1)
        self.assertEqual((found["wk commit"], found["wk on PATH"]), (("missing", "%s has no checkout of wk" % HOME, SETUP),
                                                                    ("missing", "the login shell finds no wk", SETUP)))
        self.assertEqual(found["layout"], ("missing", "absent or wrongly moded: %s" % ", ".join(
            "%s/%s" % (HOME, name) for name in ("bin", "cache", "git", "ws", "secrets")), SETUP))

    def test_ssh_that_asks_no_tailnet_for_host_keys_is_missing_and_setup_writes_its_config(self):
        code, found = self.rows()
        self.assertEqual(found["host keys"], ("missing", "ssh asks no KnownHostsCommand for lin's host keys, not the tailnet: "
                                              "a reinstalled machine's new key is refused", SETUP))
        provisioned(self.lin)
        self.lin.on(("ssh", "-G"), "knownhostscommand /elsewhere/keys %H\n")
        self.assertEqual(self.rows()[1]["host keys"][:2], ("missing", "ssh asks `/elsewhere/keys %H` for lin's host keys, not the tailnet: "
                                                           "a reinstalled machine's new key is refused"))
        self.assertEqual([c.argv for c in self.lin.calls if c.argv[:2] == ("ssh", "-G")][-1], ("ssh", "-G", "lin"))

    def test_an_openssh_older_than_known_hosts_command_is_missing(self):
        provisioned(self.lin)
        self.lin.on(("ssh", "-V"), Result(0, "", "OpenSSH_8.4p1 Debian-5+deb11u3, OpenSSL 1.1.1w  11 Sep 2023\n"))
        self.assertEqual(self.rows()[1]["host keys"], (
            "missing", "OpenSSH_8.4p1 Debian-5+deb11u3, OpenSSL 1.1.1w  11 Sep 2023 is older than 8.5, the first with KnownHostsCommand: "
                       "no host key comes from the tailnet", "install OpenSSH 8.5 or newer on lin"))
        self.lin.on(("ssh", "-V"), Result(0, "", "Sun_SSH_1.1\n"))
        self.assertEqual(self.rows()[1]["host keys"][:2], ("unknown", "Sun_SSH_1.1"))

    def test_a_shared_machine_off_the_tailnet_has_no_host_keys_row(self):
        w = World(confs=dict(SMALL, box="kind=linux\ngateway=gw.example:2222"), here="box")
        server(w.machines["box"])
        provisioned(w.machines["box"])
        self.assertNotIn("host keys", rows(w.wk("doctor").out))
        self.assertEqual([c for c in w.machines["box"].calls if c.argv[0] == "ssh"], [])

    def test_a_server_on_wifi_keeps_its_power_saving_off_and_one_without_wifi_has_no_row(self):
        self.assertNotIn("wifi", self.rows()[1])
        w = World(confs=dict(SMALL, air="kind=linux\nwifi=wlo1"), here="air")
        air = w.machines["air"]
        server(air)
        provisioned(air)
        setup, get = "wk machine setup air, typed on vault", ("/usr/sbin/iw", "dev", "wlo1", "get", "power_save")
        for said, row in (("Power save: off\n", ("ok", "wlo1: power saving off", "")),
                          ("Power save: on\n", ("missing", "wlo1: Power save: on", setup)),
                          (Result(127, "", "sh: /usr/sbin/iw: not found\n"), ("unknown", "`iw dev wlo1 get power_save`: sh: /usr/sbin/iw: not found", setup))):
            air.on(get, said)
            self.assertEqual(rows(w.wk("doctor").out)["wifi"], row)

    def test_an_edited_tree_is_missing(self):
        provisioned(self.lin)
        self.lin.files[TOOLS + "/edited"] = "x"
        self.assertEqual(self.rows()[1]["wk commit"], ("missing", "%s with changes: it runs what the controller did not give it" % SHA, SETUP))

    def test_a_python_that_is_absent_is_missing_and_one_that_does_not_answer_is_unknown(self):
        self.lin.on(("python3",), Result(127, "", "sh: python3: command not found\n"))
        self.assertEqual(self.rows()[1]["python3"], ("missing", "sh: python3: command not found", "install it on lin with the system's package manager"))
        self.lin.on(("python3",), Result(124, "", "timed out after 30s"))
        self.assertEqual(self.rows()[1]["python3"][:2], ("unknown", "`python3 -c 'import sys; print('\"'\"'%d.%d'\"'\"' % sys.version_info[:2])'` did not answer in 30s"))

    def test_a_python_older_than_wk_runs_on_is_missing(self):
        self.lin.on(("python3",), "3.8\n")
        self.assertEqual(self.rows()[1]["python3"], ("missing", "3.8 is older than 3.9", "install it on lin with the system's package manager"))

    def test_free_disk_under_the_floor_is_missing_and_gc_is_the_remedy(self):
        self.lin.on(("df", "-Pk"), DF % (19 * 2 ** 20))
        self.assertEqual(self.rows()[1]["disk"], ("missing", "19 GB free in %s, and the floor is 20" % HOME, "wk gc"))

    def test_a_disk_that_cannot_be_read_is_unknown(self):
        self.lin.on(("df", "-Pk"), Result(1, "", "df: %s: No such file or directory\n" % HOME))
        self.assertEqual(self.rows()[1]["disk"][:2], ("unknown", "df %s: df: %s: No such file or directory" % (HOME, HOME)))

    def test_a_clock_beyond_the_bound_is_missing_either_way(self):
        for far, off in (("1031", 31), ("968", 31)):
            self.lin.on(("date", "+%s"), far + "\n")
            self.assertEqual(self.rows()[1]["clock"], ("missing", "%d s from this machine's, and the bound is 30" % off, "turn on time synchronisation on lin"))

    def test_a_clock_that_does_not_answer_a_number_is_unknown(self):
        self.lin.on(("date", "+%s"), Result(1))
        self.assertEqual(self.rows()[1]["clock"][:2], ("unknown", "`date +%s` on lin answered nothing"))

    def test_on_a_server_wk_home_is_the_environments(self):
        server(self.lin, home="/srv/wk")
        self.assertEqual(self.rows(env={"WK_HOME": "/srv/wk"})[1]["disk"][1], "100 GB free in /srv/wk, and the floor is 20")

    def test_a_workspace_has_no_row_of_this_lanes(self):
        self.w.workspace("x", on="lin")
        self.assertEqual(self.w.wk("doctor", "x").out, "x (workspace on lin)\n")


class TestMacRows(unittest.TestCase):
    def setUp(self):
        lanes(self, "tests.provision.own")
        self.w = World(confs=SMALL, here="mac")
        self.mac = self.w.machines["mac"]
        server(self.mac)
        provisioned(self.mac)
        mac(self.mac)

    def rows(self):
        r = self.w.wk("doctor")
        return r.code, rows(r.out)

    def test_a_mac_has_its_own_rows_after_python_and_git_and_its_benchmark_guards_before(self):
        r = self.w.wk("doctor")
        self.assertEqual(r.code, 0)
        self.assertIn("mac\n  ok       lid            open\n  ok       session        u, unlocked\n  ok       screen capture pueued may record the screen\n  ok       accessibility  pueued may use the Accessibility API\n  ok       panels         no notification or panel on screen\n  ok       charger        on AC power\n"
                      "  ok       thermal        Nominal\n  ok       display        brightness 0.0, automatic brightness off\n"
                      "  ok       time machine   no destination\n"
                      "  ok       spotlight      indexing is off for /, /System/Volumes/Data\n"
                      "  ok       updates        automatic updates are off\n  ok       uptime         up 16 min\n"
                      "  ok       load           1.27, below 4.0\n  ok       rest           no build or test has ended\n"
                      "  ok       other tasks    none\n  ok       cpu            no process above 10% of a core\n"
                      "  ok       python3        3.11\n", r.out)
        self.assertIn("  ok       git            git version 2.43.0\n  ok       sudo           without a password\n  ok       macos          27.2.1\n"
                      "  ok       xcode          /Applications/Xcode.app/Contents/Developer\n  ok       cmake          cmake version 4.1.6\n"
                      "  ok       ninja          1.13.2\n  ok       ccache         ccache version 4.12.3\n"
                      "  ok       sleep          disabled\n  ok       automatic login u\n"
                      "  ok       screen lock    no screen saver, no password to wake it\n  ok       charge limit   80%\n  ok       wk commit ", r.out)

    def test_a_sudo_that_asks_for_a_password_is_missing_and_the_join_line_is_what_ends_it(self):
        self.mac.on(("sudo", "-n", "true"), Result(1, "", "sudo: a password is required\n"))
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], sudo=("missing", "sudo: a password is required",
                                                                     "the line `wk machine install mac` prints, typed on mac"))))

    def test_a_macos_of_another_version_is_missing_naming_both_and_setup_updates_it(self):
        self.mac.on(("sw_vers", "-productVersion"), "26.7.3\n")
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], macos=("missing", "26.7.3 is not the pinned 27.2.1", MAC_SETUP))))
        self.assertEqual(self.w.wk("doctor").effects, [])
        self.mac.on(("sw_vers", "-productVersion"), Result(127, "", "sh: sw_vers: command not found\n"))
        self.assertEqual(self.rows()[1]["macos"], ("missing", "sh: sw_vers: command not found", MAC_SETUP))

    def test_an_xcode_that_is_not_selected_or_not_launched_is_missing_and_setup_does_both(self):
        self.mac.on(("xcodebuild", "-checkFirstLaunchStatus"), Result(69))
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], xcode=("missing", "its first launch has not run", MAC_SETUP))))
        for selected, said in (("/Library/Developer/CommandLineTools\n", "/Library/Developer/CommandLineTools"),
                               (Result(2, "", "xcode-select: error: unable to get active developer directory\n"), "not selected")):
            self.mac.on(("xcode-select", "--print-path"), selected)
            self.assertEqual(self.rows()[1]["xcode"], ("missing", "the developer directory is %s, not /Applications/Xcode.app/Contents/Developer"
                                                       % said, MAC_SETUP))

    def test_an_xcode_without_the_pinned_metal_toolchain_is_missing_and_one_that_does_not_say_is_unknown(self):
        self.mac.on(METAL, '{\n  "buildVersion" : "27B47",\n  "status" : "uninstalled"\n}')
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], xcode=("missing", "its Metal toolchain 27B47 is uninstalled", MAC_SETUP))))
        self.mac.on(METAL, Result(64, "", "xcodebuild: error: invalid option '-showComponent'\n"))
        self.assertEqual(self.rows()[1]["xcode"][:2], ("unknown", "xcodebuild: error: invalid option '-showComponent'"))

    def test_each_build_tool_is_asked_where_a_build_looks_and_one_absent_or_of_another_version_is_missing_and_setup_installs_it(self):
        self.w.wk("doctor")
        self.assertEqual([c.argv[0] for c in self.mac.calls if c.argv[1:] == ("--version",) and c.argv[0] != "git"],
                         [HOME + "/cache/cmake-4.1.6/CMake.app/Contents/bin/cmake", HOME + "/cache/ninja-1.13.2/ninja", HOME + "/cache/ccache-4.12.3/ccache"])
        for tool, program in webkit.mac_tools(HOME).items():
            self.mac.on((program, "--version"), Result(127, "", "sh: %s: No such file or directory\n" % program))
            code, found = self.rows()
            self.assertEqual((code, found[tool]), (1, ("missing", "sh: %s: No such file or directory" % program, MAC_SETUP)))
        self.mac.on((HOME + "/cache/ninja-1.13.2/ninja", "--version"), "1.13.20\n")
        self.assertEqual(self.rows()[1]["ninja"], ("missing", "1.13.20 is not the pinned 1.13.2", MAC_SETUP))

    def test_spotlight_indexing_a_volume_is_missing_naming_it_and_setup_turns_it_off(self):
        spotlight(self.mac, **{"/System/Volumes/Data": "Indexing enabled. "})
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], spotlight=("missing", "indexing is on for /System/Volumes/Data", MAC_SETUP))))
        self.assertEqual(self.w.wk("doctor").effects, [])

    def test_spotlight_is_asked_of_the_two_volumes_the_setup_switches_each_by_itself(self):
        self.w.wk("doctor")
        self.assertEqual([c.argv for c in self.mac.calls if c.argv[0] == "mdutil"],
                         [("mdutil", "-s", "/"), ("mdutil", "-s", "/System/Volumes/Data")])

    def test_spotlight_that_does_not_say_is_unknown(self):
        spotlight(self.mac, **{"/": "Error: unknown indexing state."})
        self.assertEqual(self.rows()[1]["spotlight"],
                         ("unknown", "/: Error: unknown indexing state. /System/Volumes/Data: Indexing disabled.", ""))
        self.mac.on(("mdutil", "-s"), Result(127, "", "sh: mdutil: command not found\n"))
        self.assertEqual(self.rows()[1]["spotlight"], ("unknown", "sh: mdutil: command not found sh: mdutil: command not found", ""))
        self.mac.on(("mdutil", "-s"), "")
        self.assertEqual(self.rows()[1]["spotlight"][:2], ("unknown", "`mdutil -s` named no volume"))

    def test_a_power_setting_with_another_value_is_missing_naming_it_and_one_this_mac_does_not_list_is_not_asked_for(self):
        self.mac.on(("pmset", "-g", "custom"), PMSET % dict(QUIET, sleep=1, displaysleep=10))
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], sleep=("missing", "sleep 1, displaysleep 10", MAC_SETUP))))
        self.mac.on(("pmset", "-g", "custom"), PMSET % QUIET)
        self.mac.on(("pmset", "-g"), SLEEP_DISABLED % 0)
        self.assertEqual(self.rows()[1]["sleep"], ("missing", "sleep is not disabled", MAC_SETUP))
        self.mac.on(("pmset", "-g"), Result(127, "", "sh: pmset: command not found\n"))
        self.assertEqual(self.rows()[1]["sleep"][:2], ("unknown", "sh: pmset: command not found"))

    def test_an_update_preference_that_is_on_or_unset_is_missing_naming_it_and_setup_turns_it_off(self):
        self.mac.on(("defaults", "read", "/Library/Preferences/com.apple.SoftwareUpdate", "AutomaticDownload"), "1\n")
        self.mac.on(("defaults", "read", "/Library/Preferences/com.apple.commerce", "AutoUpdate"), Result(1, "", "does not exist\n"))
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], updates=("missing", "not off: AutomaticDownload, AutoUpdate", MAC_SETUP))))
        asked = [(domain, key) for domain, keys in VARS["wk_updates_off"].items() for key in keys]
        self.assertEqual([c.argv[2:] for c in self.mac.calls if c.argv[:2] == ("defaults", "read")][:len(asked)], asked)

    def test_a_mac_that_logs_nobody_or_somebody_else_in_is_missing_and_setup_switches_it_on_once_the_controller_holds_the_password(self):
        fix = "`wk key set mac/mac/password`, then " + MAC_SETUP
        for said, detail in ((Result(1, "", "The domain/default pair does not exist\n"), "nobody is logged in automatically"), ("guest\n", "guest")):
            self.mac.on(("defaults", "read", "/Library/Preferences/com.apple.loginwindow", "autoLoginUser"), said)
            r = self.w.wk("doctor")
            self.assertEqual(r.code, 1)
            self.assertIn("  MISSING  automatic login %s\n           fix: %s\n" % (detail, fix), r.out)

    def test_a_mac_with_filevault_on_logs_nobody_in_whatever_the_setup_wrote_and_turning_it_off_is_a_persons(self):
        self.mac.on(("fdesetup", "status"), "FileVault is On.\n")
        r = self.w.wk("doctor")
        self.assertEqual(r.code, 1)
        self.assertIn("  MISSING  automatic login FileVault is on, and a Mac with it logs nobody in by itself\n"
                      "           fix: System Settings on mac: Privacy & Security, FileVault, Turn Off\n", r.out)

    def test_a_screen_saver_that_starts_or_a_password_to_wake_the_screen_is_missing_and_setup_with_the_password_ends_both(self):
        fix = "`wk key set mac/mac/password`, then " + MAC_SETUP
        self.mac.on(("defaults", "-currentHost", "read", "com.apple.screensaver", "idleTime"),
                    Result(1, "", "The domain/default pair of (com.apple.screensaver, idleTime) does not exist\n"))
        self.mac.on(LOCK_STATUS, Result(0, "", SCREEN_LOCK % "delay is immediate"))
        self.assertEqual(self.rows(), (1, dict(self.rows()[1], **{"screen lock": (
            "missing", "the screen saver starts after 1200 s, screenLock delay is immediate", fix)})))
        self.mac.on(("defaults", "-currentHost", "read", "com.apple.screensaver", "idleTime"), "300\n")
        self.mac.on(LOCK_STATUS, Result(0, "", SCREEN_LOCK % "is off"))
        self.assertEqual(self.rows()[1]["screen lock"][:2], ("missing", "the screen saver starts after 300 s"))
        self.mac.on(LOCK_STATUS, Result(127, "", "sh: sysadminctl: command not found\n"))
        self.assertEqual(self.rows()[1]["screen lock"][:2], ("unknown", "sh: sysadminctl: command not found"))
        self.assertEqual(self.w.wk("doctor").effects, [])

    def test_a_macs_battery_held_at_another_limit_or_none_is_missing_and_the_limit_is_a_persons_in_system_settings(self):
        fix = "System Settings on mac: Battery, Charging, Charge Limit 80%"
        for said, detail in ((charging(("manualChargeLimit", 90)), "90%, not 80%"), (charging(("optimizedCharging", 80)), "no limit is set, not 80%"),
                             (charging(), "no limit is set, not 80%"),
                             (Result(1, "", "Could not extract value\n"), "powerd holds no charging policy: the battery is held at 100%")):
            self.mac.on(CHARGING, said)
            r = self.w.wk("doctor")
            self.assertEqual(r.code, 1)
            self.assertIn("  MISSING  charge limit   %s\n           fix: %s\n" % (detail, fix), r.out)

    def test_a_remedy_names_the_machine_by_its_conf_not_as_the_machine_wk_runs_on_calls_itself(self):
        self.mac.name = "here"      # as wk.core.machine.Local names it
        self.w.seams["tasks"] = lambda inv, machine: self.w.tasks("mac")
        self.mac.on(("sudo", "-n", "true"), Result(1, "", "sudo: a password is required\n"))
        self.mac.on(("defaults", "read", "/Library/Preferences/com.apple.loginwindow", "autoLoginUser"), "")
        self.mac.on(("defaults", "-currentHost", "read", "com.apple.screensaver", "idleTime"), "300\n")
        self.mac.on(CHARGING, Result(1, "", "Could not extract value\n"))
        self.mac.on(("python3",), Result(127, "", "sh: python3: command not found\n"))
        self.mac.on(("date", "+%s"), "never\n")
        out = self.w.wk("doctor").out
        for fix in ("the line `wk machine install mac` prints, typed on mac", "`wk key set mac/mac/password`, then " + MAC_SETUP,
                    "System Settings on mac: Battery, Charging, Charge Limit 80%", "install it on mac with the system's package manager"):
            self.assertIn("fix: %s\n" % fix, out)
        self.assertEqual(out.count("`wk key set mac/mac/password`"), 2)    # automatic login and the screen lock
        self.assertIn("`date +%s` on mac answered never", out)
        self.assertNotIn("here", out)
        self.mac.on(("fdesetup", "status"), "FileVault is On.\n")
        self.assertIn("fix: System Settings on mac: Privacy & Security, FileVault, Turn Off\n", self.w.wk("doctor").out)

    def test_a_charging_policy_that_is_not_the_archive_it_was_is_unknown_and_a_mac_with_no_battery_has_no_row(self):
        self.mac.on(CHARGING, "bm90IGEgcGxpc3Q=\n")
        self.assertEqual(self.rows()[1]["charge limit"][0], "unknown")
        self.mac.on(("pmset", "-g", "batt"), "Now drawing from 'AC Power'\n")
        self.assertNotIn("charge limit", self.rows()[1])

    def test_a_linux_server_is_asked_about_none_of_them(self):
        w = World(confs=SMALL, here="lin")
        server(w.machines["lin"])
        w.wk("doctor")
        self.assertEqual([c.argv[0] for c in w.machines["lin"].calls
                          if c.argv[0].endswith(("/cmake", "/ninja", "/ccache")) or c.argv[0] in ("mdutil", "sudo", "sw_vers", "xcode-select", "xcodebuild", "pmset", "defaults", "fdesetup", "sysadminctl", "ioreg")], [])


class TestControllerRows(Own):
    def setUp(self):
        super().setUp()
        self.vault = self.w.machines["vault"]
        controller(self.vault)

    def rows(self):
        return rows(self.w.wk("doctor", on="vault").out)

    def test_a_controller_with_its_tools_and_the_pinned_websocat_is_all_ok(self):
        r = self.w.wk("doctor", on="vault")
        self.assertEqual((r.code, r.out), (0, CONTROLLER))

    def test_ansible_is_asked_in_the_locale_its_playbooks_run_in(self):
        self.w.wk("doctor", on="vault")
        self.assertEqual([c.env for c in self.vault.calls if c.argv[0] == "ansible-playbook"], [ansible.LOCALE])

    def test_each_tool_that_is_absent_names_its_package(self):
        for tool, argv, package in (("ansible", ("ansible-playbook", "--version"), "ansible"), ("xorriso", ("xorriso", "-version"), "xorriso"),
                                    ("qemu-nbd", ("qemu-nbd", "--version"), "qemu-utils"), ("ssh", ("ssh", "-V"), "openssh-client"),
                                    ("git", ("git", "--version"), "git")):
            self.vault.on(argv, Result(127, "", "sh: %s: command not found\n" % argv[0]))
            self.assertEqual(self.rows()[tool], ("missing", "sh: %s: command not found" % argv[0], "sudo apt install " + package))

    def test_the_controllers_ssh_asking_no_tailnet_for_host_keys_is_missing_and_its_stage_writes_the_config(self):
        self.vault.on(("ssh", "-G"), "user u\n")
        self.assertEqual(self.rows()["host keys"], ("missing", "ssh asks no KnownHostsCommand for vault's host keys, not the tailnet: "
                                                    "a reinstalled machine's new key is refused", "wk machine setup vault --stage controller"))

    def test_a_websocat_not_fetched_is_missing_and_the_controller_stage_fetches_it(self):
        del self.vault.files[ansible.websocat(HOME)]
        self.assertEqual(self.rows()["websocat"], ("missing", ansible.websocat(HOME), "wk machine setup vault --stage controller"))

    def test_a_claude_code_not_installed_is_missing_and_the_controller_stage_installs_it_for_wk_key_login(self):
        del self.vault.files[session.claude_bin(HOME)]
        self.assertEqual(self.rows()["claude code"], ("missing", "2.1.308, for `wk key login`", "wk machine setup vault --stage controller"))

    def test_a_tailscale_that_is_stopped_is_missing_and_one_that_hangs_is_unknown(self):
        self.vault.on(("tailscale", "status"), Result(1, "", "Tailscale is stopped.\n"))
        self.assertEqual(self.rows()["tailscale"], ("missing", "Tailscale is stopped.", "install Tailscale, then `tailscale up`"))
        self.vault.on(("tailscale", "status"), Result(124, "", "timed out after 4s"))
        self.assertEqual(self.rows()["tailscale"][:2], ("unknown", "`tailscale status --peers=false` did not answer in 4s"))
