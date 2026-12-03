"""`wk machine install` is a front to Ansible too: its refusals, the one question, and the `ansible-playbook` line that
runs ansible/install.yml. The playbook itself is parsed by a real Ansible where there is one, and its autoinstall
template rendered by it; neither reaches a machine."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from tests import REAL_PATH, ROOT
from tests.credsworld import Http
from tests.provision import checkout, controller
from tests.world import World
from wk.core import conf
from wk.core.machine import Result
from wk.core.vars import VARS
from wk.creds import net

BMC = "bmc=10.0.0.2\narch=arm64\nos=24.04"
CONFS = {"desk": "kind=workstation", "lin": "kind=linux\nuser=jm\nwifi=wlp1s0\nconsole=ttyAMA0,115200\n" + BMC, "bare": "kind=linux",
         "mac": "kind=mac\nuser=jm\n" + BMC, "vault": "kind=controller\n" + BMC}
PLAYBOOK = ["ansible-playbook", "-i", ROOT + "/ansible/inventory.py", "--limit", "lin"]
INSTALL = [ROOT + "/ansible/install.yml"]
ASKED = "ERASE lin's disk and install Ubuntu on it, through its BMC at 10.0.0.2? [y/N]"
NEXT = "==> lin is installed and on the tailnet; converge it next: wk machine setup lin\n"
HELD = ("error: lin holds x, y, and its disk is erased: remove each with `wk rm <ws>`; forced, the names are released\n"
        "    --force crosses this\n")


def make():
    w = World(here="vault", confs=CONFS)
    checkout(w.machines["vault"])
    controller(w.machines["vault"])
    w.machines["vault"].on(("ansible-playbook", "-i"), "")
    return w


def played(run):
    return [line[len("[vault] "):].split() for line in run.calls if line.startswith("[vault] ansible-playbook -i")]


class TestMachineInstall(unittest.TestCase):
    def setUp(self):
        self.w = make()

    def test_it_is_one_ansible_playbook_of_install_yml_limited_to_the_server_then_names_setup(self):
        r = self.w.wk("machine", "install", "lin", "--yes")
        self.assertEqual((r.code, played(r), r.effects), (0, [PLAYBOOK + INSTALL], ["[vault] write /home/u/wk/logs/install-lin.log", "[vault] " + " ".join(PLAYBOOK + INSTALL)]))
        self.assertTrue(r.err.endswith(NEXT), r.err)

    def test_its_exit_code_is_ansibles_and_a_failed_install_names_no_next_step(self):
        self.w.machines["vault"].on(("ansible-playbook", "-i"), Result(2))
        r = self.w.wk("machine", "install", "lin", "--yes")
        self.assertEqual((r.code, NEXT in r.err), (2, False))

    def test_it_asks_once_naming_the_machine_and_its_erased_disk(self):
        yes = self.w.wk("machine", "install", "lin", stdin="y\n", tty=True)
        self.assertEqual((yes.code, len(played(yes)), yes.err.count(ASKED)), (0, 1, 1))
        no = self.w.wk("machine", "install", "lin", stdin="\n", tty=True)
        self.assertEqual((no.code, no.effects), (1, []))
        self.assertIn("error: declined: nothing is changed\n", no.err)
        unasked = self.w.wk("machine", "install", "lin")
        self.assertEqual((unasked.code, unasked.effects), (4, []))

    def test_a_dry_run_is_ansibles_check_mode_and_is_run(self):
        r = self.w.wk("machine", "install", "lin", "--dry-run")
        self.assertEqual((r.code, played(r), r.effects), (0, [PLAYBOOK + ["--check", "--diff"] + INSTALL], []))
        self.assertIn("would ask: " + ASKED, r.err)
        self.assertNotIn(NEXT, r.err)

    def test_a_rehearsal_skips_what_is_tagged_wipe_and_asks_a_question_of_its_own(self):
        r = self.w.wk("machine", "install", "lin", "--rehearse", stdin="y\n", tty=True)
        self.assertEqual((r.code, played(r)), (0, [PLAYBOOK + ["--skip-tags", "wipe"] + INSTALL]))
        self.assertIn("attach the install image to lin through its BMC at 10.0.0.2, in place of one an earlier run left? nothing boots [y/N]", r.err)
        self.assertNotIn(NEXT, r.err)

    def test_a_rehearsal_erases_nothing_so_it_meets_no_barrier_and_releases_no_name(self):
        self.w.reserve("x", "lin")
        held = self.w.wk("machine", "install", "lin", "--rehearse", "--yes")
        self.assertEqual((held.code, played(held)), (0, [PLAYBOOK + ["--skip-tags", "wipe"] + INSTALL]))
        self.assertEqual(self.w.machines["vault"].files["/home/u/wk/ws/x"], "lin")

    def test_a_server_that_holds_workspace_names_is_a_barrier_and_forced_its_names_are_released(self):
        self.w.reserve("x", "lin")
        self.w.reserve("y", "lin")
        self.w.reserve("z", "bare")
        r = self.w.wk("machine", "install", "lin", "--yes")
        self.assertEqual((r.code, r.err, r.effects), (1, HELD, []))
        forced = self.w.wk("machine", "install", "lin", "--yes", "--force")
        self.assertEqual((forced.code, played(forced)), (0, [PLAYBOOK + INSTALL]))
        self.assertEqual(forced.effects[:2], ["[vault] remove /home/u/wk/ws/x", "[vault] remove /home/u/wk/ws/y"])
        self.assertIn("warning: this command was forced past: lin holds x, y", forced.err)
        self.assertEqual(self.w.machines["vault"].listdir("/home/u/wk/ws"), ["z"])

    def test_no_server_is_asked_what_it_holds(self):
        self.w.machines["lin"].down = self.w.machines["bare"].down = True
        r = self.w.wk("machine", "install", "lin", "--yes")
        self.assertEqual((r.code, played(r)), (0, [PLAYBOOK + INSTALL]))
        self.assertEqual([line for line in r.calls if not line.startswith("[vault]")], [])

    def test_a_machine_with_no_bmc_is_refused_naming_the_key(self):
        r = self.w.wk("machine", "install", "bare", "--yes", "--force")
        self.assertEqual((r.code, r.calls), (1, []))
        self.assertEqual(r.err, "error: bare has no BMC to be installed through: set bmc=<its BMC's address> in machines/bare.conf "
                                "(`wk machine install -h` lists the other keys)\n")

    def test_a_workstation_and_the_controller_are_refused_whatever_is_forced(self):
        for name, what in (("desk", "a workstation"), ("vault", "the controller, which runs the install")):
            r = self.w.wk("machine", "install", name, "--yes", "--force")
            self.assertEqual((r.code, r.err, r.calls), (1, "error: %s is %s, and install puts an operating system on a server of yours\n" % (name, what), []))

    def test_it_is_typed_on_the_controller_and_an_unknown_machine_is_refused(self):
        self.assertIn("error: wk machine install runs on the controller (vault)", self.w.wk("machine", "install", "lin", "--yes", on="lin").err)
        self.assertIn("error: no machine named nope", self.w.wk("machine", "install", "nope", "--yes").err)

    def test_a_controller_without_ansible_is_refused_after_the_question(self):
        self.w.machines["vault"].on(("ansible-playbook", "--version"), Result(127, "", "not found\n"))
        r = self.w.wk("machine", "install", "lin", "--yes")
        self.assertEqual((r.code, r.effects), (4, []))

    def test_the_confs_install_keys_are_the_hosts_variables(self):
        hostvars = json.loads(self.w.wk("machine", "inventory").out)["_meta"]["hostvars"]
        self.assertEqual(hostvars["lin"], {
            "wk_kind": "linux", "wk_user": "jm", "ansible_user": "jm", "wk_wifi": "wlp1s0", "wk_console": "ttyAMA0,115200",
            "wk_bmc": "10.0.0.2", "wk_arch": "arm64", "wk_os": "24.04"})


KEYS = ("POST", VARS["wk_tailnet_api"] + "/tailnet/-/keys")
AUTH_KEY = "tskey-auth-k1-SECRET"
JOINS = ('test "$(id -un)" = jm && f=$(mktemp) && echo \'jm ALL=(ALL) NOPASSWD: ALL\' > "$f" && visudo -cf "$f" '
         '&& sudo install -o root -g wheel -m 0440 "$f" /etc/sudoers.d/wk && rm "$f" && sudo pmset -a disablesleep 1 '
         '&& NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL %s)" && eval "$(/opt/homebrew/bin/brew shellenv)" '
         '&& brew install tailscale && sudo "$(brew --prefix)/bin/tailscaled" install-system-daemon '
         '&& sudo "$(brew --prefix)/bin/tailscale" up --ssh --auth-key=%s --hostname=mac\n' % (VARS["wk_homebrew_install"], AUTH_KEY))


DEVICES = ("GET", VARS["wk_tailnet_api"] + "/tailnet/-/devices")
GONE = ("DELETE", VARS["wk_tailnet_api"] + "/device/nOLD")
XIP = "/home/u/wk/cache/" + VARS["wk_xcode_xip"]
# The tailnet with the erased Mac's node on it, beside two of other names that are never touched.
OLD = {"devices": [{"name": "mac.tail1.ts.net", "nodeId": "nOLD", "connectedToControl": False},
                   {"name": "mac-bench.tail1.ts.net", "nodeId": "nBENCH", "connectedToControl": False},
                   {"name": "lin.tail1.ts.net", "nodeId": "nLIN", "connectedToControl": True}]}
STEPS = """==> installing mac, in order (the line's key is good once, for 24 hours; this again makes another):
    1. On mac: Erase All Content and Settings (or a recovery reinstall).
    2. Setup Assistant: the account jm, an administrator, its password the one given to `wk key set mac/mac/password`;
       no Apple Account, FileVault off; Siri, analytics, Screen Time and Location Services declined.
    3. System Settings, Lock Screen: never require a password, never start the screen saver.
       System Settings, Battery, Charging: Charge Limit 80%% (it is on its charger for good; macOS has no command for it).
    4. On its charger, lid open.
    5. In Terminal there: the line below (it asks for the password once).
    6. Here, twice (the second changes nothing): wk machine setup mac
    7. At mac's screen: answer the panel pueued raised during the setup, Open System Settings, and switch pueued on in
       Privacy & Security, Screen & System Audio Recording (run-benchmark screenshots each run). With no panel there: +,
       shift-command-G /Users/jm/wk/cache/pueue-%s/pueued, Open, and pueued switched on.
    8. Here: wk machine check mac, and again with --from <a workstation>; on mac: wk doctor
""" % VARS["wk_pueue_version"]
LACKS = ("tailnet-api-key (the old node is retired and the join key made with it): `wk key set tailnet-api-key`",
         "mac/mac/password (the account's password, which the setup switches automatic login on with): `wk key set mac/mac/password`",
         "%s (the setup installs Xcode from it): download it from https://developer.apple.com/download/all/ into /home/u/wk/cache/"
         % VARS["wk_xcode_xip"])


def mac_world():
    """The controller holding all a Mac's install needs: the tailnet's API key, the account's password, Xcode's xip."""
    w = make()
    w.secrets.values.update({"tailnet-api-key": "tskey-api-k2-API", "mac/mac/password": "hunter2"})
    w.machines["vault"].files[XIP] = "xip"
    return w


class TestMacInstall(unittest.TestCase):
    def setUp(self):
        self.w = mac_world()
        self.http = Http({KEYS: (200, {"id": "k1", "key": AUTH_KEY}), DEVICES: (200, {"devices": []}), GONE: (200, {})})
        patch = self.http.patch()
        patch.start()
        self.addCleanup(patch.stop)

    def asked(self):
        return [(method, url) for method, url, _, _ in self.http.asked]

    def test_it_prints_what_a_person_does_then_alone_on_stdout_the_line_with_a_one_off_pre_approved_tagged_key(self):
        r = self.w.wk("machine", "install", "mac", "--yes")
        self.assertEqual((r.code, r.out, r.err, played(r), self.asked()), (0, JOINS, STEPS, [], [DEVICES, KEYS]))
        method, url, headers, body = self.http.asked[1]
        self.assertEqual(headers["Authorization"], "Bearer tskey-api-k2-API")
        self.assertEqual(json.loads(body), {"capabilities": {"devices": {"create": {"reusable": False, "ephemeral": False, "preauthorized": True,
                                                                                    "tags": VARS["wk_server_tags"]}}},
                                            "expirySeconds": 86400, "description": "wk install mac"})

    def test_it_asks_before_it_makes_a_key(self):
        r = self.w.wk("machine", "install", "mac", stdin="n\n", tty=True)
        self.assertEqual((r.code, r.out, self.asked()), (1, "", [DEVICES]))
        self.assertIn("make a one-off key that joins mac to the tailnet once a person has erased it? [y/N]", r.err)

    def test_a_dry_run_makes_no_key_and_prints_no_line(self):
        r = self.w.wk("machine", "install", "mac", "--dry-run")
        self.assertEqual((r.code, r.out, self.asked()), (0, "", [DEVICES]))
        self.assertIn("would: [tailscale] POST /tailnet/-/keys for mac\n", r.err)

    def test_the_erased_macs_node_is_retired_before_the_key_is_made_and_no_node_of_another_name_is(self):
        self.http.answers[DEVICES] = (200, OLD)
        declined = self.w.wk("machine", "install", "mac", stdin="n\n", tty=True)
        self.assertEqual((declined.code, self.asked()), (1, [DEVICES]))
        self.assertIn("retire the tailnet's node of mac as it was, and make a one-off key that joins mac to the tailnet once a person "
                      "has erased it? [y/N]", declined.err)
        del self.http.asked[:]
        r = self.w.wk("machine", "install", "mac", "--yes")
        self.assertEqual((r.code, r.out, r.err, self.asked()), (0, JOINS, STEPS, [DEVICES, GONE, KEYS]))
        self.assertEqual(self.http.asked[1][2]["Authorization"], "Bearer tskey-api-k2-API")

    def test_a_dry_run_names_the_node_it_would_retire_and_retires_nothing(self):
        self.http.answers[DEVICES] = (200, OLD)
        r = self.w.wk("machine", "install", "mac", "--dry-run")
        self.assertEqual((r.code, r.out, self.asked()), (0, "", [DEVICES]))
        self.assertIn("would: [tailscale] DELETE /device/nOLD, the node of mac as it was\nwould: [tailscale] POST /tailnet/-/keys for mac\n", r.err)

    def test_a_mac_on_the_tailnet_now_is_a_barrier_since_it_is_not_erased_and_forced_its_node_is_retired(self):
        """So is one whose node does not say: an answer without the field retires nothing."""
        for node in ({"connectedToControl": True}, {}):
            self.http.answers[DEVICES] = (200, {"devices": [dict(node, name="mac.tail1.ts.net", nodeId="nOLD")]})
            del self.http.asked[:]
            r = self.w.wk("machine", "install", "mac", "--yes")
            self.assertEqual((r.code, r.out, self.asked()), (1, "", [DEVICES]))
            self.assertEqual(r.err, "error: mac is on the tailnet now, so it is not erased, or it has joined already: erase it and type "
                                    "this again, or go on with `wk machine setup mac`; forced, its node is retired\n    --force crosses this\n")
        del self.http.asked[:]
        forced = self.w.wk("machine", "install", "mac", "--yes", "--force")
        self.assertEqual((forced.code, forced.out, self.asked()), (0, JOINS, [DEVICES, GONE, KEYS]))

    def test_a_tailnet_that_lists_no_devices_or_retires_no_node_needs_a_person_and_no_key_is_made(self):
        self.http.answers[DEVICES] = (403, {"message": "no"})
        r = self.w.wk("machine", "install", "mac", "--yes")
        self.assertEqual((r.code, r.out, self.asked()), (4, "", [DEVICES]))
        self.assertIn("error: the tailnet's API listed no devices: it answered HTTP 403: no\n    tailnet-api-key must be allowed to read "
                      "devices: `wk key check`\n", r.err)
        self.http.answers.update({DEVICES: (200, OLD), GONE: net.NoAnswer("timed out")})
        del self.http.asked[:]
        r = self.w.wk("machine", "install", "mac", "--yes")
        self.assertEqual((r.code, r.out, self.asked()), (4, "", [DEVICES, GONE]))
        self.assertIn("error: the tailnet's API retired no node of mac: it did not answer (timed out)\n    tailnet-api-key must be allowed "
                      "to delete devices, or delete mac at https://login.tailscale.com/admin/machines; then this again\n", r.err)

    def test_each_thing_the_controller_must_hold_is_named_with_what_mends_it_and_all_at_once_before_anything_is_asked(self):
        def without(*lacks):
            w = mac_world()
            for lack in lacks:
                if lack == 2:
                    del w.machines["vault"].files[XIP]
                else:
                    del w.secrets.values[("tailnet-api-key", "mac/mac/password")[lack]]
            return w.wk("machine", "install", "mac", "--yes", "--force")
        for lacks in ((0,), (1,), (2,), (0, 1, 2)):
            r = without(*lacks)
            self.assertEqual((r.code, r.out, self.http.asked), (1, "", []))
            self.assertEqual(r.err, "error: the controller does not hold what installing mac needs:\n%s"
                             % "".join("    %s\n" % LACKS[lack] for lack in lacks))

    def test_names_the_mac_holds_are_a_barrier_and_forced_they_are_released(self):
        self.w.reserve("x", "mac")
        r = self.w.wk("machine", "install", "mac", "--yes")
        self.assertEqual((r.code, r.out, self.http.asked), (1, "", []))
        self.assertIn("error: mac holds x, and its disk is erased", r.err)
        forced = self.w.wk("machine", "install", "mac", "--yes", "--force")
        self.assertEqual((forced.code, forced.out, forced.effects), (0, JOINS, ["[vault] remove /home/u/wk/ws/x"]))

    def test_a_key_the_api_does_not_make_needs_a_person_naming_the_tags(self):
        for answer, said in (((403, {"message": "tags not permitted"}), "answered HTTP 403: tags not permitted"),
                             ((200, {"key": "nope"}), "answered HTTP 200: "), (net.NoAnswer("timed out"), "did not answer (timed out)")):
            self.http.answers[KEYS] = answer
            r = self.w.wk("machine", "install", "mac", "--yes")
            self.assertEqual((r.code, r.out), (4, ""))
            self.assertIn("error: the tailnet's API made no auth key: it %s\n    tailnet-api-key must be allowed to make keys tagged %s"
                          % (said, ", ".join(VARS["wk_server_tags"])), r.err)

    def test_a_conf_with_no_user_is_refused_naming_the_key_before_a_key_is_made(self):
        self.w = World(here="vault", confs=dict(CONFS, mac="kind=mac"))
        r = self.w.wk("machine", "install", "mac", "--yes")
        self.assertEqual((r.code, r.out, self.http.asked), (1, "", []))
        self.assertEqual(r.err, "error: mac's conf names no user for the line to give sudo to: set user=<the Mac's account> in machines/mac.conf\n")

    def test_the_lines_start_typed_into_bash_and_zsh_checks_the_sudoers_file_then_has_root_install_it(self):
        """The line as far as Homebrew, by the real shells of this machine: visudo, sudo and install are the test's."""
        start, cut, _ = self.w.wk("machine", "install", "mac", "--yes").out.partition(" && NONINTERACTIVE=1 ")
        self.assertTrue(cut)
        shells = [s for s in (shutil.which("bash", path=REAL_PATH), shutil.which("zsh", path=REAL_PATH)) if s]
        for shell in shells:
            for account, parses, said in (("jm", 0, ["visudo -cf: jm ALL=(ALL) NOPASSWD: ALL", "sudo install -o root -g wheel -m 0440 /etc/sudoers.d/wk",
                                                     "sudo pmset -a disablesleep 1"]),
                                          ("jm", 1, ["visudo -cf: jm ALL=(ALL) NOPASSWD: ALL"]),
                                          ("other", 1, ["id -un"])):
                with tempfile.TemporaryDirectory() as tmp:
                    for name, script in (("visudo", 'echo "visudo $1: $(cat "$2")" >> "$LOG"; exit %d' % parses),
                                         ("id", 'echo "id $*" >> "$LOG"; echo %s' % account),
                                         ("sudo", 'echo "sudo $(echo "$*" | sed "s| $TMPDIR/[^ ]*||")" >> "$LOG"')):
                        with open(os.path.join(tmp, name), "w") as f:
                            f.write("#!/bin/sh\n%s\n" % script)
                        os.chmod(os.path.join(tmp, name), 0o755)
                    os.mkdir(tmp + "/tmp")
                    r = subprocess.run([shell, "-c", start + ' && test ! -e "$f"'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       env={"PATH": tmp + ":/usr/bin:/bin", "LOG": tmp + "/log", "TMPDIR": tmp + "/tmp", "HOME": tmp})
                    with open(tmp + "/log") as f:
                        self.assertEqual((r.returncode, [l for l in f.read().splitlines() if l != "id -un" or account != "jm"]),
                                         (parses, said), (shell, r.stdout))

    def test_there_is_nothing_to_rehearse(self):
        r = self.w.wk("machine", "install", "mac", "--rehearse", "--yes")
        self.assertEqual((r.code, r.calls), (1, []))
        self.assertIn("a Mac is installed by a person, so there is nothing to rehearse", r.err)


def tasks():
    """The text of ansible/install.yml and of every file under ansible/install/."""
    text = {}
    for directory, name in [(ROOT + "/ansible", "install.yml")] + [(ROOT + "/ansible/install", n) for n in sorted(os.listdir(ROOT + "/ansible/install"))]:
        with open(os.path.join(directory, name)) as f:
            text[name] = f.read()
    return text


class TestThePlaybook(unittest.TestCase):
    def test_every_pinned_image_has_a_url_of_its_release_and_a_digest(self):
        for release, pins in VARS["wk_ubuntu"].items():
            self.assertRegex(pins["codename"], "^[a-z]+$")
            for arch in ("arm64", "amd64"):
                self.assertRegex(pins[arch]["url"], r"^https://(cdimage|releases)\.ubuntu\.com/.*/ubuntu-%s(\.\d+)?-live-server-%s\.iso$"
                                 % (re.escape(release), arch))
                self.assertRegex(pins[arch]["sha256"], "^[0-9a-f]{64}$")

    def test_what_boots_erases_or_retires_is_tagged_wipe_and_what_a_rehearsal_runs_is_not(self):
        text = tasks()
        self.assertIn("          ansible.builtin.import_tasks: install/boot.yml\n          tags: [wipe]\n", text["install.yml"])
        self.assertRegex(text["install.yml"], r"BootSourceOverrideEnabled: Disabled\n +status_code: \[200, 204\]\n +tags: \[wipe\]\n")
        for word in ("BootSourceOverrideEnabled: Once", "shutdown", "wk_install_reset", "method: DELETE", "method: POST"):
            self.assertIn(word, text["boot.yml"], word)
            for name in set(text) - {"boot.yml", "autoinstall.yaml.j2"}:
                self.assertNotIn(word, text[name], "%s: %s" % (name, word))
        self.assertEqual(re.findall(r"redfish_command", text["media.yml"] + text["image.yml"] + text["preflight.yml"] + text["detach.yml"]), [])

    def test_no_known_hosts_is_edited_since_the_new_systems_host_keys_come_from_the_tailnet(self):
        for name, text in tasks().items():
            self.assertNotIn("ansible.builtin.known_hosts", text, name)
            self.assertNotIn("ssh-keygen", text, name)

    def test_the_old_tailnet_node_is_retired_only_once_the_new_one_has_joined(self):
        boot = tasks()["boot.yml"]
        joined, retired, named = (boot.index("- name: " + name) for name in (
            "Wait for the installed system to join the tailnet", "Retire the old system's tailnet node", "Give the new node the server's name"))
        self.assertLess(joined, retired)
        self.assertLess(retired, named)
        self.assertIn("selectattr('created', 'ge', wk_install_began)", boot[joined:retired])
        self.assertIn("selectattr('created', 'lt', wk_install_began)", boot[retired:named])

    def test_the_image_is_detached_and_removed_however_the_run_ends(self):
        play = tasks()["install.yml"]
        cleanup = play[play.index("      always:\n"):]
        self.assertEqual(re.findall(r"import_tasks: install/(\S+)", cleanup), ["detach.yml"])
        self.assertEqual(re.findall(r'path: "{{ (\w+) }}"\n +state: absent', cleanup), ["wk_install_build"])
        self.assertIn('argv: [pkill, -f, "{{ wk_install_socket }}"]', tasks()["detach.yml"])
        for made in ("wk_install_iso", "wk_install_socket"):
            self.assertRegex(play, r'%s: "{{ wk_install_build }}/' % made)
        self.assertIn('dest: "{{ wk_install_build }}/', tasks()["media.yml"])

    def test_the_bridge_is_the_pinned_websocat_the_controller_role_fetched(self):
        self.assertIn('"$0" --binary --insecure --basic-auth-file "$1" "$2" "unix:$3"; sleep 5; done\',\n               "{{ wk_websocat }}",', tasks()["media.yml"])
        self.assertIn('{tool: "{{ wk_websocat }}", asks: --version', tasks()["install.yml"])

    def test_the_bmcs_password_reaches_the_bridge_in_a_file_and_no_command_line(self):
        media = tasks()["media.yml"]
        self.assertIn("--basic-auth-file", media)
        for line in media.splitlines():
            if "argv" in line:
                self.assertNotIn("secret", line)

    def test_the_boot_menus_kernel_lines_gain_autoinstall_and_the_consoles(self):
        image = tasks()["image.yml"]
        regexp, replace = re.search(r"regexp: '(.*)'\n +replace: '(.*)'", image).groups()
        replace = replace.replace("{{ wk_install_consoles }}", "console=ttyAMA0,115200 console=tty0")
        for line in ("\tlinux\t/casper/vmlinuz  --- console=tty0", "\tlinux\t/casper/vmlinuz  ---", "\tlinux\t/casper/hwe-vmlinuz  --- quiet"):
            self.assertEqual(re.sub(regexp, replace, line, flags=re.M),
                             "\tlinux\t%s autoinstall fsck.mode=skip --- console=ttyAMA0,115200 console=tty0" % line.split()[1])
        self.assertEqual(re.sub(regexp, replace, "\tinitrd\t/casper/initrd", flags=re.M), "\tinitrd\t/casper/initrd")

    def test_a_task_that_carries_a_secret_logs_nothing(self):
        for name, text in tasks().items():
            for task in re.split(r"\n(?= *- name: )", text):
                if re.search(r"file', wk_store ~|Authorization|autoinstall\.yaml\.j2|content: .*password", task):
                    self.assertIn("no_log: true", task, "%s: %s" % (name, task.strip().splitlines()[0]))

    def test_no_secret_is_written_in_the_playbook(self):
        for name, text in tasks().items():
            self.assertIsNone(re.search(r"tskey-|password: [^{\s]", text.replace('password: "{{', "password: {{")), name)

    def test_the_real_confs_parse_and_name_only_pinned_releases(self):
        for machine in conf.load(os.path.join(ROOT, "machines")).values():
            if machine.get("bmc"):
                self.assertIn(machine.get("arch"), VARS["wk_ubuntu"][machine.get("os")], machine.name)


VARIABLES = dict(VARS, wk_user="jm", wk_install_codename="noble",
                 wk_install_tailscale_key="-----BEGIN PGP PUBLIC KEY BLOCK-----\n\nmQIN\n-----END PGP PUBLIC KEY BLOCK-----\n",
                 wk_install_secret={"ssid": 'Café "5G": #1', "psk": "pass: 'word' \\ {x}", "auth_key": "tskey-auth-k1"})
RENDER = "content={{ lookup('ansible.builtin.template', src) | from_yaml | to_json }} dest={{ dest }}"


class TestLive(unittest.TestCase):
    """A real Ansible, on this machine alone: it parses the playbook and renders the template. Skipped where there is none."""

    def setUp(self):
        self.ansible = shutil.which("ansible", path=REAL_PATH)
        if not (self.ansible and shutil.which("ansible-playbook", path=REAL_PATH)):
            self.skipTest("live: ansible is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def run_ansible(self, argv):
        r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=REAL_PATH, ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        self.assertEqual(r.returncode, 0, r.stdout.decode())

    def render(self, **more):
        """The autoinstall file as Ansible renders it and as Ansible's own YAML reads it back."""
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump(dict(VARIABLES, src=ROOT + "/ansible/install/autoinstall.yaml.j2", dest=self.tmp + "/out.json", **more), f)
        self.run_ansible([self.ansible, "lin", "-i", "lin,", "-c", "local", "-m", "ansible.builtin.copy", "-a", RENDER,
                          "-e", "@" + self.tmp + "/vars.json", "-e", "ansible_python_interpreter={{ ansible_playbook_python }}"])
        with open(self.tmp + "/out.json") as f:
            return json.load(f)["autoinstall"]

    def test_live_ansible_accepts_the_playbooks_syntax(self):
        with open(self.tmp + "/inventory.json", "w") as f:
            json.dump({"all": {"hosts": {"lin": {}}}}, f)
        self.run_ansible([shutil.which("ansible-playbook", path=REAL_PATH), "-i", self.tmp + "/inventory.json", "--syntax-check"] + INSTALL)

    def test_live_the_autoinstall_file_installs_unasked_onto_the_whole_largest_disk_and_restarts(self):
        auto = self.render()
        self.assertEqual((auto["version"], auto["interactive-sections"], auto["shutdown"]), (1, [], "reboot"))
        self.assertEqual(auto["storage"], {"layout": {"name": "lvm", "sizing-policy": "all", "match": {"size": "largest"}}})
        self.assertEqual(auto["ssh"], {"install-server": False})
        self.assertEqual((auto["locale"], auto["keyboard"], auto["timezone"], auto["apt"]),
                         ("en_US.UTF-8", {"layout": "us"}, "Etc/UTC", {"fallback": "offline-install"}))
        self.assertNotIn("identity", auto)

    def test_live_a_server_without_wifi_gets_wired_dhcp_alone(self):
        auto = self.render()
        self.assertEqual(auto["network"], {"version": 2, "ethernets": {"wired": {"match": {"name": "e*"}, "dhcp4": True, "optional": True}}})
        self.assertNotIn("packages", auto)

    def test_live_a_server_with_wifi_joins_the_stores_network_on_the_confs_interface(self):
        auto = self.render(wk_wifi="wlp1s0")
        self.assertEqual(auto["network"]["wifis"], {"wlp1s0": {"dhcp4": True, "access-points": {'Café "5G": #1': {"password": "pass: 'word' \\ {x}"}}}})
        self.assertEqual(auto["packages"], ["wpasupplicant", "iw"])

    def test_live_the_first_boot_makes_the_user_installs_the_packages_and_joins_the_tailnet(self):
        first = self.render()["user-data"]
        self.assertEqual((first["hostname"], first["package_update"]), ("lin", True))
        self.assertEqual(first["users"], [{"name": "jm", "gecos": "jm", "shell": "/bin/bash", "groups": ["adm", "sudo"], "sudo": "ALL=(ALL) NOPASSWD:ALL",
                                           "lock_passwd": True}])
        self.assertEqual(first["apt"]["sources"]["tailscale.list"], {
            "source": "deb [signed-by=$KEY_FILE] https://pkgs.tailscale.com/stable/ubuntu noble main", "key": VARIABLES["wk_install_tailscale_key"]})
        self.assertLessEqual({"git", "podman", "uidmap", "python3", "curl", "openssl", "tar", "tailscale"}, set(first["packages"]))
        self.assertEqual(first["write_files"], [{"path": "/etc/wk-tailnet-auth-key", "permissions": "0600", "content": "tskey-auth-k1"}])
        self.assertEqual(first["runcmd"], [
            ["loginctl", "enable-linger", "jm"],
            ["sh", "-c", "grep -q '^jm:' /etc/subuid /etc/subgid || usermod --add-subuids 100000-165535 --add-subgids 100000-165535 jm"],
            ["tailscale", "up", "--auth-key=file:/etc/wk-tailnet-auth-key", "--ssh", "--hostname=lin"],
            ["rm", "-f", "/etc/wk-tailnet-auth-key"]])
