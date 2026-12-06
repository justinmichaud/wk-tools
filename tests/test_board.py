"""A bench board (PLAN.md K21b-1): a Raspberry Pi in the fleet, which its image alone sets up and its builder reaches."""

import json
import os
import tempfile
import unittest

from tests.provision import checkout, controller
from tests.world import World
from wk.api import server
from wk.core import conf

PI = "kind=board\nbuilder=lin\nimage=image-rpi5-64\narch=arm64"
CONFS = {"desk": "kind=workstation", "lin": "kind=linux\nuser=jm", "mac": "kind=mac", "vault": "kind=controller", "pi": PI}
IMAGED = ("pi is a bench board, set up by its image alone: `wk build <ws> image-rpi5-64` on lin builds the image, and a person "
          "flashes it onto the board's medium (`wk build --help` says how)")


def make(here="vault"):
    w = World(here=here, confs=CONFS)
    checkout(w.machines[here])
    controller(w.machines[here])
    return w


class TestConf(unittest.TestCase):
    def test_it_holds_no_workspace_names_its_builder_and_image_and_is_reached_as_root(self):
        c = conf.parse("pi", PI)
        self.assertEqual((c.kind, c.holds_workspaces, c.gateway, c.values),
                         ("board", False, None, {"builder": "lin", "image": "image-rpi5-64", "arch": "arm64", "user": "root"}))
        self.assertEqual(conf.parse("pi", PI + "\nuser=pi").get("user"), "pi")

    def refused(self, text, why):
        with self.assertRaises(conf.ConfError) as caught:
            conf.parse("pi", text, "machines/pi.conf")
        self.assertEqual(str(caught.exception), why)

    def test_one_without_a_builder_or_an_image_is_refused_naming_the_key(self):
        self.refused("kind=board\nimage=image-rpi5-64", "machines/pi.conf: kind=board needs builder=, the Linux server its images and builds are made on")
        self.refused("kind=board\nbuilder=lin", "machines/pi.conf: kind=board needs image=, the image preset it runs")

    def test_an_arch_that_is_not_a_boards_is_refused(self):
        self.refused(PI.replace("arm64", "x86_64"), "machines/pi.conf: arch=x86_64 is not a board's: set arch= to one of arm64, armhf")


class TestLoad(unittest.TestCase):
    def load(self, **confs):
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in confs.items():
                with open(os.path.join(tmp, name + ".conf"), "w") as f:
                    f.write(text)
            return conf.load(tmp), tmp

    def test_its_builder_must_be_a_linux_server_of_the_fleet(self):
        self.assertEqual(self.load(lin="kind=linux", pi=PI)[0]["pi"].get("builder"), "lin")
        for others in ({"lin": "kind=mac"}, {"lin": "kind=workstation"}, {"lin": "kind=remote\nuser=u"}, {"box": "kind=linux"}):
            with self.assertRaises(conf.ConfError) as caught:
                self.load(pi=PI, **others)
            self.assertRegex(str(caught.exception), r"^.*/pi\.conf: builder=lin is not a Linux server: set builder= to one of (box|none)$")

    def test_the_trees_boards_are_built_on_moose(self):
        from tests import ROOT
        boards = {c.name: (c.get("builder"), c.get("image"), c.get("arch"), c.get("user"))
                  for c in conf.load(os.path.join(ROOT, "machines")).values() if c.kind == "board"}
        self.assertEqual(boards, {"rpi3": ("moose", "image-rpi3-32", "armhf", "root"), "rpi4": ("moose", "image-rpi4-64", "arm64", "root"),
                                  "rpi5": ("moose", "image-rpi5-64", "arm64", "root")})


class TestCommands(unittest.TestCase):
    def refused(self, *words, on="vault"):
        r = make().wk(*words, on=on)
        self.assertEqual((r.code, r.out, r.effects), (1, "", []), words)
        self.assertEqual([line for line in r.calls if "ansible-playbook" in line or "[pi]" in line], [], "nothing runs, and nothing on the board")
        return r.err

    def test_it_is_listed_with_its_builder_and_image(self):
        self.assertEqual(make().wk("machine", "ls").out.splitlines(),
                         ["desk                 workstation", "lin                  linux", "mac                  mac",
                          "pi                   board  builder lin, image image-rpi5-64", "vault                controller"])

    def test_setup_and_install_are_refused_naming_the_image_build_and_the_flash(self):
        self.assertEqual(self.refused("machine", "setup", "pi"), "error: %s\n" % IMAGED)
        self.assertEqual(self.refused("machine", "install", "pi"), "error: %s\n" % IMAGED)

    def test_a_check_is_refused_as_it_holds_no_workspace(self):
        self.assertEqual(self.refused("machine", "check", "pi"), "error: pi holds no workspace: it is a bench board\n    servers: lin, mac\n")

    def test_no_wk_is_typed_there(self):
        for words in (("status", "--on", "pi"), ("--on", "pi", "--", "true")):
            self.assertEqual(self.refused(*words, on="desk"), "error: pi is a bench board, which runs its image and no wk: its builder, lin, reaches it\n")

    def test_it_is_no_host_of_ansibles(self):
        inventory = json.loads(make().wk("machine", "inventory").out)
        self.assertEqual(sorted(inventory["_meta"]["hostvars"]), ["desk", "lin", "mac", "vault"])
        self.assertNotIn("pi", json.dumps({key: value for key, value in inventory.items() if key != "all"}))
        self.assertNotIn("pi", inventory["all"]["vars"]["wk_users"])

    def test_the_api_answers_it_nothing(self):
        w = make()
        for method, path in (("GET", "/ws"), ("PUT", "/ws/x")):
            self.assertEqual(server.answer(w.inv("vault"), method, path, "pi"),
                             (403, {"message": "pi is a bench board, which runs its image and no wk: it asks the controller nothing"}))
