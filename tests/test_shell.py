"""The shell's startup files (ansible/roles/wk/files/shell), run by the real shells of this machine from a home of the
test's whose dotfiles are the links the wk role makes: wk runs every remote command in a login shell, so a profile that
prints, fails or changes a status breaks wk. A shell this machine lacks is skipped."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import REAL_PATH, ROOT
from wk.workspace import drivers

FILES = os.path.join(ROOT, "ansible", "roles", "wk", "files", "shell")
LINKS = {".profile": "profile", ".bash_profile": "profile", ".zprofile": "profile", ".bashrc": "rc", ".zshrc": "rc"}
SYSTEM = "/usr/bin:/bin"
BASHES = sorted({os.path.realpath(p) for p in ("/bin/bash", shutil.which("bash", path=REAL_PATH)) if p and os.access(p, os.X_OK)})
# zsh as the rc looks for it: on PATH, then where a Mac and a Linux keep one.
ZSH = next((p for p in (shutil.which("zsh", path=SYSTEM), "/opt/homebrew/bin/zsh", "/usr/local/bin/zsh", "/usr/bin/zsh", "/bin/zsh")
            if p and os.access(p, os.X_OK)), None)
POSIX = sorted({p for p in ("/bin/sh", shutil.which("dash", path=REAL_PATH)) if p and os.access(p, os.X_OK)})
SHELLS = BASHES + ([ZSH] if ZSH else [])
SAYS = 'echo "S=${ZSH_VERSION:+zsh}${BASH_VERSION:+bash} G=${BASH_TO_ZSH_GUARD-} E=${WK_T_ENV-}"; exit 7'
SAID = re.compile(r"S=(zsh|bash) G=(1?) E=(\w*)\r\n")


def rc_of(shell):
    return "~/.zshrc" if shell == ZSH else "~/.bashrc"


# A process of its own forks the terminal: the suite's has threads, where Python refuses forkpty.
TERMINAL = """
import json, os, pty, select, sys, time
argv, env, typed = json.load(sys.stdin)
pid, fd = pty.fork()
if pid == 0:
    try:
        os.execve(argv[0], argv, env)
    finally:
        os._exit(127)
out, deadline = b"", time.time() + 60
while time.time() < deadline:
    if not select.select([fd], [], [], 0.2)[0]:
        continue
    try:
        data = os.read(fd, 65536)
    except OSError:     # Linux: the terminal's other end is closed
        break
    if not data:
        break
    out += data
    if typed:
        os.write(fd, typed.encode() + b"\\n")
        typed = None
os.close(fd)
json.dump([os.waitpid(pid, 0)[1] >> 8, out.decode(errors="replace")], sys.stdout)
"""


def terminal(argv, env, typed=None):
    """`argv` on a terminal of its own, with `typed` typed once it has printed something: its status and all it printed."""
    r = subprocess.run([sys.executable, "-c", TERMINAL], input=json.dumps([argv, env, typed]), capture_output=True, text=True, timeout=120)
    return tuple(json.loads(r.stdout))


class TestTheShellsStartupFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # A home with a space in its name, and a bare one beside it: what a shell prints with no file of wk's.
        self.home, self.bare = tmp.name + "/a home", tmp.name + "/bare"
        self.bin = self.home + "/wk/bin"
        os.makedirs(self.bin)
        os.makedirs(self.bare)
        for name in LINKS:      # empty, not absent: a zsh with no startup file at all asks a new user what they want
            open(os.path.join(self.bare, name), "w").close()
        for name, file in LINKS.items():
            os.symlink(os.path.join(FILES, file), os.path.join(self.home, name))
        # Ubuntu's /etc/bash.bashrc tells an interactive shell of a new home about sudo, until this file is there.
        for home in (self.home, self.bare):
            open(os.path.join(home, ".sudo_as_admin_successful"), "w").close()

    def env(self, home=None, **more):
        return dict({"HOME": home or self.home, "PATH": SYSTEM, "TERM": "xterm-256color"}, **more)

    def run_(self, argv, home=None, **more):
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=self.env(home, **more), timeout=60)
        return r.returncode, r.stdout, r.stderr

    def env_sh(self, home=None):
        os.makedirs((home or self.home + "/wk") + "/secrets")
        with open((home or self.home + "/wk") + "/secrets/env.sh", "w") as f:
            f.write("export WK_T_ENV=sourced\n")

    def test_a_login_shell_has_wks_bin_first_on_its_path_once_says_nothing_and_keeps_the_commands_status(self):
        for shell in SHELLS + POSIX:
            with self.subTest(shell=shell):
                code, out, err = self.run_([shell, "-lc", 'printf %s "$PATH"; exit 7'])
                self.assertEqual((code, err, out.split(":")[0], out.split(":").count(self.bin)), (7, "", self.bin, 1))

    def test_a_login_shell_started_by_a_login_shell_or_sourcing_the_files_again_still_has_it_once_and_first(self):
        again = '. ~/.profile; . ~/.profile; %s printf %%s "$PATH"; exit 7'
        for shell in SHELLS + POSIX:
            for script in ('"$0" -lc \'printf %s "$PATH"\'; exit 7', again % (". %s; . %s;" % (rc_of(shell), rc_of(shell)) if shell in SHELLS else "")):
                with self.subTest(shell=shell, script=script):
                    code, out, err = self.run_([shell, "-lc", script, shell])
                    self.assertEqual((code, err, out.split(":")[0], out.split(":").count(self.bin)), (7, "", self.bin, 1))

    def test_the_path_is_wks_bin_then_local_bin_then_what_it_was_and_a_directory_that_is_not_there_is_left_out(self):
        def path(shell, **more):
            code, out, err = self.run_([shell, "-c", '. "$0"; printf %s "$PATH"', FILES + "/profile"], **more)
            self.assertEqual((code, err), (0, ""))
            return out.split(":")
        for shell in POSIX:
            with self.subTest(shell=shell):
                self.assertEqual([p for p in path(shell) if p.startswith(self.home)], [self.bin])
        local = self.home + "/.local/bin"
        os.makedirs(local)
        for shell in POSIX:
            with self.subTest(shell=shell, local=True):
                got = path(shell, PATH="/usr/bin:%s:/bin" % local)
                self.assertEqual((got[:2], got[-2:], got.count(local)), ([self.bin, local], ["/usr/bin", "/bin"], 1))

    def test_wk_home_names_the_bin(self):
        os.makedirs(self.home + "/elsewhere/bin")
        for shell in SHELLS + POSIX:
            with self.subTest(shell=shell):
                code, out, err = self.run_([shell, "-lc", 'printf %s "$PATH"'], WK_HOME=self.home + "/elsewhere")
                self.assertEqual((code, err, out.split(":")[0], self.bin in out.split(":")), (0, "", self.home + "/elsewhere/bin", False))

    def test_sh_in_a_login_shell_finds_wk_as_the_check_types_it(self):
        with open(self.bin + "/wk", "w") as f:
            f.write('#!/bin/sh\necho "wk $*"\n')
        os.chmod(self.bin + "/wk", 0o755)
        for shell in POSIX:
            with self.subTest(shell=shell):
                self.assertEqual(self.run_([shell, "-lc", 'exec wk "$@"', "wk", "ls"]), (0, "wk ls\n", ""))

    def test_a_shell_that_is_not_interactive_says_what_it_says_with_no_file_of_wks_and_sources_no_env_sh(self):
        """Login or not, with the rc sourced as sshd's bash sources ~/.bashrc for `ssh host command`, scp and rsync."""
        self.env_sh()
        for shell in SHELLS:
            for flags, script in ((["-lc"], "%s"), (["-c"], ". %s; %%s" % rc_of(shell)),
                                  (["-lc"], "set -eu; . ~/.profile; . %s; %%s" % rc_of(shell)),
                                  (["-eu", "-c"], ". ~/.profile; . %s; %%s" % rc_of(shell))):
                with self.subTest(shell=shell, flags=flags, script=script):
                    script %= 'echo "S=${ZSH_VERSION:+zsh}${BASH_VERSION:+bash} E=${WK_T_ENV-}"; exit 7'
                    name = "zsh" if shell == ZSH else "bash"
                    self.assertEqual(self.run_([shell] + flags + [script]), (7, "S=%s E=\n" % name, ""))
                    self.assertEqual(self.run_([shell] + flags + [script], WK_HOME="/nowhere"), (7, "S=%s E=\n" % name, ""))

    def test_the_profile_alone_is_safe_with_no_home_and_under_set_eu_in_a_posix_shell(self):
        for shell in POSIX:
            with self.subTest(shell=shell):
                r = subprocess.run([shell, "-euc", '. "$0"; exit 7', FILES + "/profile"], capture_output=True, text=True, env={"PATH": SYSTEM})
                self.assertEqual((r.returncode, r.stdout, r.stderr), (7, "", ""))

    def test_an_interactive_shell_given_a_command_runs_it_in_that_shell_sources_env_sh_and_prints_nothing_of_its_own(self):
        """`bash -ic <command>` and `bash -lic <command>`: no exec of zsh, which would drop the command."""
        self.env_sh()
        for shell in SHELLS:
            for flags in (["-i", "-c"], ["-l", "-i", "-c"]) + ((["-eu", "-i", "-c"],) if shell != ZSH else ()):     # a Mac's /etc/zshrc fails under -u
                for more in ({}, {"TERM": "dumb"}, {"TERM": "unknown-terminal"}):
                    with self.subTest(shell=shell, flags=flags, more=more):
                        code, out = terminal([shell] + flags + [SAYS], self.env(**more))
                        self.assertEqual((code, SAID.findall(out)), (7, [("zsh" if shell == ZSH else "bash", "", "sourced")]), out)
                        self.assertEqual(terminal([shell] + flags + ["echo said; exit 7"], self.env(**more)),
                                         terminal([shell] + flags + ["echo said; exit 7"], self.env(self.bare, **more)))

    def test_an_interactive_shell_with_no_terminal_keeps_the_commands_status_and_says_nothing_of_its_own(self):
        for shell in SHELLS:
            for flags in (["-i", "-c"], ["-l", "-i", "-c"]):
                with self.subTest(shell=shell, flags=flags):
                    self.assertEqual(self.run_([shell] + flags + ["echo said; exit 7"]), self.run_([shell] + flags + ["echo said; exit 7"], self.bare))
                    self.assertEqual(self.run_([shell] + flags + ["echo said; exit 7"])[:2], (7, "said\n"))

    def test_an_interactive_bash_becomes_zsh_where_there_is_one_and_stays_bash_when_told_to_or_on_a_dumb_terminal(self):
        self.env_sh()
        for shell in BASHES:
            for flags in ([], ["-l"]):
                for more, becomes in (({}, bool(ZSH)), ({"NO_ZSH": "1"}, False), ({"TERM": "dumb"}, False), ({"INSIDE_EMACS": "1"}, False)):
                    with self.subTest(shell=shell, flags=flags, more=more):
                        code, out = terminal([shell] + flags, self.env(**more), SAYS)
                        self.assertEqual((code, SAID.findall(out)), (7, [("zsh", "1", "sourced") if becomes else ("bash", "", "sourced")]), out)

    def test_an_interactive_zsh_stays_zsh_and_sources_env_sh_only_where_there_is_one(self):
        if not ZSH:
            self.skipTest("this machine has no zsh")
        for flags in ([], ["-l"]):
            with self.subTest(flags=flags):
                code, out = terminal([ZSH] + flags, self.env(), SAYS)
                self.assertEqual((code, SAID.findall(out)), (7, [("zsh", "", "")]), out)
                self.assertNotIn("env.sh", out)
        self.env_sh()
        code, out = terminal([ZSH, "-l"], self.env(), SAYS)
        self.assertEqual((code, SAID.findall(out)), (7, [("zsh", "", "sourced")]), out)

    def zed(self, shell, cwd, flags=("-l",), typed=None, code=0, **more):
        """Zed's terminal as its remote server starts one (`cd <dir> && exec env ... ZED_TERM=true ... <shell> -l`), with
        a wk that writes down its words and ends with `code`: (the status, what was printed, wk's words)."""
        log = self.home + "/wk.log"
        if os.path.exists(log):
            os.remove(log)
        with open(self.bin + "/wk", "w") as f:
            f.write('#!/bin/sh\necho "$*" >> "$HOME/wk.log"\necho "IN=$PWD"\nexit %d\n' % code)
        os.chmod(self.bin + "/wk", 0o755)
        os.makedirs(cwd, exist_ok=True)
        env = self.env(**dict({"ZED_TERM": "true", "TERM_PROGRAM": "zed", "ZED_ENVIRONMENT": "worktree-shell"}, **more))
        status, out = terminal(["/bin/sh", "-c", 'cd "$0" && exec "$@"', cwd, shell] + list(flags), env, typed)
        if not os.path.exists(log):
            return status, out, ""
        with open(log) as f:
            return status, out, f.read()

    def test_zeds_terminal_in_a_workspaces_checkout_is_wk_enters_shell_and_ends_with_it(self):
        self.env_sh()
        src = self.home + "/wk/ws/x/src"
        for shell in SHELLS:
            for cwd in (src, src + "/Source/JavaScriptCore"):
                with self.subTest(shell=shell, cwd=cwd):
                    status, out, words = self.zed(shell, cwd)
                    self.assertEqual((status, words), (0, "enter x\n"), out)
                    self.assertIn("IN=" + cwd, out)
                    self.assertNotIn("wk:", out)
        elsewhere = self.home + "/elsewhere"
        os.makedirs(elsewhere)
        os.symlink(self.bin, elsewhere + "/bin")
        status, out, words = self.zed(SHELLS[0], elsewhere + "/ws/y/src", WK_HOME=elsewhere)
        self.assertEqual((status, words), (0, "enter y\n"), out)

    def test_a_wk_enter_that_fails_is_said_and_leaves_the_servers_own_shell(self):
        self.env_sh()
        for shell in SHELLS:
            with self.subTest(shell=shell):
                status, out, words = self.zed(shell, self.home + "/wk/ws/x/src", typed=SAYS, code=3)
                self.assertEqual((status, words), (7, "enter x\n"), out)
                self.assertIn("wk: `wk enter x` ended with exit 3, so this is the shell of the server itself, which holds no login", out)
                self.assertEqual(len(SAID.findall(out)), 1, out)

    def test_a_container_session_of_zeds_marked_with_the_workspace_and_not_entered_is_entered(self):
        """Zed in a workspace's container (`wk sshd`): its session has WK_WORKSPACE and no login, and its terminal is
        `wk enter`'s shell as on a server; the shell `wk enter` opens is marked WK_ENTERED (drivers.ENTER), not again."""
        self.env_sh()
        src = self.home + "/wk/ws/x/src"
        for shell in SHELLS:
            with self.subTest(shell=shell):
                status, out, words = self.zed(shell, src, WK_WORKSPACE="x")
                self.assertEqual((status, words), (0, "enter x\n"), out)
        self.assertIn("WK_ENTERED=1 && export WK_ENTERED", drivers.ENTER)

    def test_only_a_persons_terminal_of_zeds_in_a_checkout_is_entered(self):
        """Not a shell outside a checkout or outside Zed, not one already entered (a loop), not an agent's, and not a
        shell given a command: Zed's tasks (`-i -c`, on a terminal, marked ZED_TERM) and its reading of the environment
        for its language servers and git (`-l -i -c`, no terminal)."""
        self.env_sh()
        src = self.home + "/wk/ws/x/src"
        for shell in SHELLS:
            for cwd, more in ((self.home, {}), (self.home + "/wk/ws", {}), (self.home + "/wk/ws/x", {}), (self.home + "/wk/ws/x/build", {}),
                              (src, {"ZED_TERM": ""}), (src, {"WK_ENTERED": "1"}), (src, {"WK_WORKSPACE": "x", "WK_ENTERED": "1"}),
                              (src, {"WK_AGENT": "claude"})):
                with self.subTest(shell=shell, cwd=cwd, more=more):
                    status, out, words = self.zed(shell, cwd, typed=SAYS, **more)
                    self.assertEqual((status, words, len(SAID.findall(out))), (7, "", 1), out)
            for flags in (["-i", "-c", SAYS], ["-l", "-i", "-c", SAYS]):
                with self.subTest(shell=shell, flags=flags):
                    status, out, words = self.zed(shell, src, flags)
                    self.assertEqual((status, words, len(SAID.findall(out))), (7, "", 1), out)
                    r = subprocess.run([shell] + flags, stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=src,
                                       env=self.env(ZED_TERM="true"), timeout=60)
                    self.assertEqual((r.returncode, os.path.exists(self.home + "/wk.log")), (7, False), r.stderr)

    def test_zeds_terminal_edits_in_zed_where_its_command_is_on_the_path_and_another_terminal_as_before(self):
        # The person, 2026-12-16: "vi doesn't work in zed terminal, should open zed". Outside a checkout, so the shell stays.
        zed = self.home + "/zed"
        with open(zed, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(zed, 0o755)
        for shell in SHELLS:
            with self.subTest(shell=shell):
                status, out, err = self.run_([shell, "-i", "-c", 'printf "%s\\n" "$EDITOR"'], PATH=SYSTEM + ":" + self.home, ZED_TERM="true", EDITOR="")
                self.assertEqual((status, out), (0, "zed --wait\n"), err)
                status, out, err = self.run_([shell, "-i", "-c", 'printf "%s\\n" "$EDITOR"'], PATH=SYSTEM + ":" + self.home, EDITOR="")
                self.assertNotEqual(out, "zed --wait\n", err)
                status, out, err = self.run_([shell, "-i", "-c", 'printf "%s\\n" "$EDITOR"'], ZED_TERM="true", EDITOR="")
                self.assertNotEqual(out, "zed --wait\n", "no zed on the path: " + err)

    def test_zsh_sources_both_files_whole_under_set_eu(self):
        if not ZSH:
            self.skipTest("this machine has no zsh")
        code, out = terminal([ZSH, "-f", "-eu", "-i", "-c", ". ~/.zprofile; . ~/.zshrc; echo said; exit 7"], self.env())
        self.assertEqual((code, out), (7, "said\r\n"))

    def test_links_into_a_checkout_that_is_gone_leave_every_shell_starting_and_silent(self):
        """A machine whose checkout is briefly missing is still logged into, and set up: Ansible reads a login shell's PATH."""
        gone = self.home + "/gone"
        os.makedirs(gone)
        for name, file in LINKS.items():
            os.symlink("/nowhere/tools/" + file, os.path.join(gone, name))
        for shell in SHELLS + POSIX:
            with self.subTest(shell=shell):
                self.assertEqual(self.run_([shell, "-lc", 'printf %s "$PATH"; exit 7'], gone), self.run_([shell, "-lc", 'printf %s "$PATH"; exit 7'], self.bare))
        for shell in BASHES:
            with self.subTest(shell=shell, interactive=True):
                code, out = terminal([shell, "-l"], self.env(gone), SAYS)
                self.assertEqual((code, SAID.findall(out)), (7, [("bash", "", "")]), out)
                self.assertNotIn("No such file", out)


class TestTheLinks(unittest.TestCase):
    """The wk role's shell.yml, run alone by a real Ansible on this machine with HOME a scratch directory."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook", path=REAL_PATH)
        if not self.ansible:
            self.skipTest("live: ansible-playbook is not installed on this machine")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.home = tmp.name, tmp.name + "/home"
        os.makedirs(self.home)

    def setup_(self, group, **variables):
        with open(self.tmp + "/inventory.json", "w") as f:
            json.dump({"all": {"hosts": {"here": {"ansible_connection": "local"}}}, group: {"hosts": {"here": {}}}}, f)
        with open(self.tmp + "/play.yml", "w") as f:
            f.write("- hosts: here\n  gather_facts: true\n  gather_subset: [min]\n  tasks:\n"
                    "    - ansible.builtin.import_role:\n        name: wk\n        tasks_from: shell\n")
        with open(self.tmp + "/vars.json", "w") as f:
            json.dump(variables, f)
        r = subprocess.run([self.ansible, "-i", self.tmp + "/inventory.json", self.tmp + "/play.yml", "-e", "@" + self.tmp + "/vars.json",
                            "-e", "ansible_python_interpreter={{ ansible_playbook_python }}"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                           env=dict(os.environ, PATH=REAL_PATH, HOME=self.home, ANSIBLE_ROLES_PATH=ROOT + "/ansible/roles",
                                    ANSIBLE_LOCAL_TEMP=self.tmp + "/local", ANSIBLE_REMOTE_TEMP=self.tmp + "/remote"))
        self.assertEqual(r.returncode, 0, r.stdout.decode())
        return r.stdout.decode()

    def test_live_a_setups_path_is_declared_per_kind_whatever_a_login_shell_has_or_ansible_runs_under(self):
        """site.yml itself, with no role's tag, so only what every setup runs does: the facts, and at the end `wk gc`,
        here a script of the test's in the wk home's bin that prints the PATH it was run under. HOME is the test's,
        whose profiles add a directory, and Ansible itself runs under this login's PATH."""
        for name in (".profile", ".bash_profile", ".zprofile"):
            with open(os.path.join(self.home, name), "w") as f:
                f.write("PATH=/only/a/login/shell/has/this:$PATH\nexport PATH\n")
        os.makedirs(self.home + "/wk/bin")
        with open(self.home + "/wk/bin/wk", "w") as f:
            f.write('#!/bin/sh\nprintf %s "$PATH"\n')
        os.chmod(self.home + "/wk/bin/wk", 0o755)
        system = ":/usr/bin:/bin:/usr/sbin:/sbin"
        for kind, path in (("linux", self.home + "/wk/bin" + system), ("mac", self.home + "/wk/bin" + system),
                           ("workstation", self.home + "/wk/bin:" + self.home + "/.local/bin" + system)):
            with self.subTest(kind=kind):
                with open(self.tmp + "/inventory.json", "w") as f:
                    json.dump({"all": {"hosts": {"here": {"ansible_connection": "local"}}}, kind: {"hosts": {"here": {}}}}, f)
                r = subprocess.run([self.ansible, "-i", self.tmp + "/inventory.json", "--tags", "no-role",
                                    "-e", "ansible_python_interpreter={{ ansible_playbook_python }}", ROOT + "/ansible/site.yml"],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.tmp,
                                   env=dict(os.environ, PATH=REAL_PATH, HOME=self.home, ANSIBLE_LOCAL_TEMP=self.tmp + "/local",
                                            ANSIBLE_REMOTE_TEMP=self.tmp + "/remote", ANSIBLE_STDOUT_CALLBACK="json"))
                out = r.stdout.decode()
                self.assertEqual(r.returncode, 0, out)
                ran = [task["hosts"]["here"]["stdout"] for play in json.loads(out[out.index("{"):])["plays"] for task in play["tasks"]
                       if task["task"]["name"] == "Reclaim what loses no work"]
                self.assertEqual(ran, [path])

    def links(self):
        return {name: os.readlink(os.path.join(self.home, name)) for name in os.listdir(self.home) if os.path.islink(os.path.join(self.home, name))}

    def test_live_every_startup_file_is_a_link_into_the_checkout_a_file_there_is_replaced_and_a_second_run_changes_nothing(self):
        for name in (".bashrc", ".zprofile"):
            with open(os.path.join(self.home, name), "w") as f:
                f.write("export PATH=/somebody/appended/this:$PATH\n")
        os.symlink("/an/earlier/tree/shell/bashrc", self.home + "/.zshrc")
        wk = self.tmp + "/a wk"
        self.assertIn("changed=1 ", self.setup_("linux", wk_home=wk))
        self.assertEqual(self.links(), {name: "%s/tools/ansible/roles/wk/files/shell/%s" % (wk, file) for name, file in LINKS.items()})
        self.assertIn("changed=0 ", self.setup_("linux", wk_home=wk))

    def test_live_the_controllers_are_links_into_the_checkout_that_provisions(self):
        self.setup_("controller", wk_home=self.tmp + "/wk", wk_root=ROOT)
        self.assertEqual(self.links(), {name: os.path.join(FILES, file) for name, file in LINKS.items()})
        self.assertIn("changed=0 ", self.setup_("controller", wk_home=self.tmp + "/wk", wk_root=ROOT))
        # What the links give a login shell there: the files themselves, run.
        os.makedirs(self.home + "/wk/bin")
        r = subprocess.run(["/bin/sh", "-lc", 'printf %s "$PATH"'], capture_output=True, text=True, env={"HOME": self.home, "PATH": SYSTEM})
        self.assertEqual((r.returncode, r.stderr, r.stdout.split(":")[0]), (0, "", self.home + "/wk/bin"))
