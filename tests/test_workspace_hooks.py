import unittest
from unittest import mock

from tests.world import World
from tests.ws import WIPE, inv, server
from wk.core import seams
from wk.core.hooks import MISSING, OK, UNKNOWN, DoctorRow
from wk.core.machine import Result
from wk.creds import net
from wk.workspace import hooks as mine

IMAGE = __import__("wk.webkit", fromlist=["PROJECT"]).PROJECT["sdk_image"]     # the pin, wherever it moves
SDK = "/home/u/wk/cache/webkit-container-sdk-" + IMAGE.rsplit(":", 1)[1]
USERMOD = "on lin: sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 u"


def linux(w, image=0):
    """Script lin as a server with podman, subordinate ids and (image=0) the SDK image."""
    m = server(w)
    m.on(("podman", "--version"), "podman version 5.4.0\n")
    m.on(("id", "-un"), "u\n")
    m.files["/etc/subuid"] = m.files["/etc/subgid"] = "other:100000:65536\nu:165536:65536\n"
    m.on(("podman", "image", "exists"), Result(image, "", "Error: storage is corrupt\n" if image > 1 else ""))
    m.files[SDK + "/.wkdev-sdk-root"] = ""
    return m


class TestDoctor(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.inv = inv(self.w)

    def rows(self, name, ws=None):
        return mine.doctor(self.inv, self.w.confs[name], ws)

    def test_a_provisioned_linux_server_is_all_ok(self):
        linux(self.w)
        self.assertEqual([(r.name, r.status) for r in self.rows("lin")], [("podman", OK), ("subordinate ids", OK), ("sdk image", OK),
                                                                       ("sdk checkout", OK)])

    def test_each_missing_thing_is_a_row_with_its_remedy(self):
        m = linux(self.w, image=1)
        del m.files["/etc/subuid"]
        m.on(("podman", "--version"), Result(127))
        del m.files[SDK + "/.wkdev-sdk-root"]
        self.assertEqual(self.rows("lin"), [
            DoctorRow("podman", MISSING, "", "install podman on lin"),
            DoctorRow("subordinate ids", MISSING, "no range for u in /etc/subuid", USERMOD),
            DoctorRow("sdk image", MISSING, IMAGE, "wk machine setup lin"),
            DoctorRow("sdk checkout", MISSING, "no " + SDK, "wk machine setup lin")])

    def test_the_sdk_checkout_is_a_container_servers_pin_alone(self):
        self.assertEqual((mine.pins(self.inv, self.w.confs["lin"]), mine.pins(self.inv, self.w.confs["mac"])),
                         ([SDK.rsplit("/", 1)[1]], []))

    def test_an_image_podman_cannot_look_for_is_unknown(self):
        linux(self.w, image=125)
        self.assertEqual(self.rows("lin")[2], DoctorRow("sdk image", UNKNOWN, "podman failed (exit 125): Error: storage is corrupt", "wk machine setup lin"))

    def test_a_plain_server_has_no_build_environment_of_the_drivers(self):
        server(self.w, "mac")
        self.assertEqual(self.rows("mac"), [])

    def test_a_workspace_of_any_repository_is_its_state(self):
        for origin in ("https://github.com/WebKit/WebKit.git", "https://github.com/justinmichaud/jspi-tests.git"):
            self.assertEqual(self.rows("lin", self.w.workspace("x", origin=origin)), [DoctorRow("workspace", OK, "ready", "`wk enter x` starts its container")])
        self.assertEqual([(r.name, r.status, r.detail) for r in self.rows("lin", self.w.workspace("y", state=seams.BROKEN))],
                         [("workspace", MISSING, "broken")])


class TestGc(unittest.TestCase):
    def setUp(self):
        self.w = World()
        self.inv = inv(self.w)

    def rows(self, name="lin"):
        return mine.gc(self.inv, self.w.confs[name])

    def test_a_half_made_workspace_nothing_is_making_is_reclaimed_by_a_plain_run(self):
        self.w.workspace("x", state=seams.BROKEN)
        row, = self.rows()
        self.assertEqual((row.name, row.detail), ("workspace x", "half-made on lin: no .ready, and no `wk new` is making it"))
        with mock.patch.object(net, "request", self.w._api("lin")):
            row.reclaim()
        self.assertEqual((self.w.journal.effects(), self.w.machines["lin"].files), (WIPE + ["[vault] DELETE /ws/x"], {}))
        self.assertNotIn("/home/u/wk/ws/x", self.w.machines["vault"].files)

    def test_one_being_made_a_ready_one_and_one_whose_container_is_down_are_not_rows(self):
        self.w.workspace("ready")
        self.w.workspace("down")
        self.w.made.discard(("lin", "down"))
        self.assertEqual(self.rows(), [])
        self.w.workspace("x", state=seams.BROKEN)
        self.w.machines["lin"].lock("/home/u/wk/ws/x/.making")
        self.assertEqual(self.rows(), [])
