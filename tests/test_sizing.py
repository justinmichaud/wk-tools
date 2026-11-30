import unittest

from wk.core.errors import Refused
from wk.core.fakes import Fake
from wk.core.machine import Result
from wk.tasks.sizing import PROBE, Reading, jobs, measure, parse

GB = 1024


class TestParse(unittest.TestCase):
    def test_a_linux_reading_is_cores_and_available_memory(self):
        self.assertEqual(parse("cores 16\navailable_kb 33554432\n", "lin"), Reading(16, 32 * GB))

    def test_a_cgroups_memory_and_cpu_ceilings_are_read_and_max_is_none(self):
        text = "cores 64\navailable_kb 268435456\n"
        self.assertEqual(parse(text + "memory.max 17179869184\ncpu.max 800000 100000\n", "lin"), Reading(64, 256 * GB, 16 * GB, 8))
        self.assertEqual(parse(text + "memory.max max\ncpu.max max 100000\n", "lin"), Reading(64, 256 * GB))

    def test_a_cpu_ceiling_under_one_core_is_one(self):
        self.assertEqual(parse("cores 4\navailable_kb 8388608\ncpu.max 50000 100000\n", "lin").ceiling_cores, 1)

    def test_a_mac_reading_is_total_memory(self):
        self.assertEqual(parse("cores 10\ntotal_bytes 34359738368\n", "mac"), Reading(10, 32 * GB))

    def test_each_reading_that_cannot_be_taken_is_fatal(self):
        whole = {"cores": "cores 16", "available_kb": "available_kb 33554432", "memory.max": "memory.max max",
                 "cpu.max": "cpu.max max 100000"}
        for key, bad in (("cores", "cores"), ("cores", ""), ("available_kb", "available_kb "), ("memory.max", "memory.max "),
                         ("memory.max", "memory.max lots"), ("cpu.max", "cpu.max 100000"), ("cpu.max", "cpu.max ")):
            text = "\n".join(dict(whole, **{key: bad}).values())
            with self.assertRaisesRegex(Refused, "cannot read %s on lin .*nothing is built from a guess\n    the probe is PROBE" % key, msg=bad):
                parse(text, "lin")


class TestMeasure(unittest.TestCase):
    def test_the_probe_runs_once_where_it_is_told_to(self):
        m = Fake("lin")
        m.on(["in-ws"], "cores 8\navailable_kb 16777216\n")
        self.assertEqual((measure(m, ["in-ws"] + PROBE), [c.argv[:3] for c in m.calls]), (Reading(8, 16 * GB), [("in-ws", "sh", "-c")]))

    def test_a_probe_that_fails_is_fatal(self):
        m = Fake("lin")
        m.on(["sh"], Result(126, "", "container is not running"))
        self.assertRaisesRegex(Refused, r"cannot measure lin \(the sizing probe exited 126: container is not running\): nothing is built from a guess",
                               measure, m, PROBE)


class TestJobs(unittest.TestCase):
    def test_the_table(self):
        for why, want, reading, mb in (
                ("cores bind", 16, Reading(16, 64 * GB), 1536),
                ("memory binds: (32768 - 2048) // 4608", 6, Reading(16, 32 * GB), 4608),
                ("never fewer than one", 1, Reading(16, 3 * GB), 4608),
                ("the cgroup's cpu.max is the ceiling", 8, Reading(32, 256 * GB, None, 8), 1536),
                ("the cgroup's memory.max, not the machine's memory", 9, Reading(64, 256 * GB, 16 * GB), 1536),
                ("a ceiling above what is available changes nothing", 20, Reading(64, 32 * GB, 256 * GB), 1536),
                ("a Mac: (total - reserve) // 3072", 4, Reading(10, 16 * GB), 3072)):
            self.assertEqual(jobs(reading, mb), want, why)
