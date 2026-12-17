"""What `wk status` reports: one row per task that is live or is the last under its label, and one exit code.

Silence is the time since a running task's log last grew, read when asked: nothing watches in the background. A task
silent for STALL seconds is stalled only where the machine is idle: a process that gained WORKING percent of a core over
the second the reading takes is work the log does not show (moose, 2026-12-17: a PGO build's measured phase, a full
LTO link by ld.lld at one core and 54 GB for over an hour, printed nothing; `wk status` called it stalled, exit 3,
and `--wait` would have returned on it)."""

from wk.core import seams
from wk.core.errors import BUSY, FAILED, OK, STALLED

WARN, STALL = 300, 1800
WORKING = 50   # percent of a core a process gained over the reading's second: the machine is working, not stalled
STALLED_STATE = "stalled"
LIVE = (seams.QUEUED, seams.RUNNING, STALLED_STATE)
CODES = {seams.QUEUED: BUSY, seams.RUNNING: BUSY, STALLED_STATE: STALLED, seams.FAILED: FAILED, seams.KILLED: FAILED,
         seams.DONE: OK}


def rows(tasks, quiet, now, busy=lambda: None):
    """`quiet` is {id: seconds since its log grew}, asked for only when a task is running; `busy` the process that gained
    the most cpu over a second, (name, percent) or None, asked for once and only when a task is silent for STALL."""
    last = {t.label: t.id for t in tasks}
    labels = {t.id: t.label for t in tasks}
    out, working = [], []
    for t in tasks:
        if t.ended and last[t.label] != t.id:
            continue
        silent = int(quiet()[t.id]) if t.state == seams.RUNNING else None
        state, at_work = t.state, None
        if silent is not None and silent >= STALL:
            if not working:
                working.append(busy())
            at_work = working[0] if working[0] and working[0][1] >= WORKING else None
            state = t.state if at_work else STALLED_STATE
        out.append({"id": t.id, "label": t.label, "group": t.group, "state": state, "rc": t.rc, "age": int(now - t.at), "silent": silent,
                    "busy": at_work, "after": [labels.get(i, str(i)) for i in t.after]})
    return out


def seconds(text):
    """ps's TIME as seconds: `[dd-]hh:mm:ss`, a Mac's `mm:ss.ss`."""
    days, rest = text.split("-") if "-" in text else ("0", text)
    total = 0.0
    for part in rest.split(":"):
        total = total * 60 + float(part)
    return int(days) * 86400 + total


def cpu_times(text):
    """{pid: (the program's name, its cpu seconds so far)} from `ps -A -o pid,time,comm`'s output, or None where a line is
    not that."""
    found = {}
    for line in text.splitlines()[1:]:
        words = line.split(None, 2)
        try:
            found[int(words[0])] = (words[2].rsplit("/", 1)[-1], seconds(words[1]))
        except (IndexError, ValueError):
            return None
    return found


def gained(before, after, over):
    """The process that gained the most cpu between two listings `over` seconds apart: (name, percent of a core), or
    None where either is not read or nothing gained."""
    first, second = cpu_times(before), cpu_times(after)
    if first is None or second is None or over <= 0:
        return None
    best = max(((second[pid][1] - first[pid][1], name) for pid, (name, _) in second.items() if pid in first), default=(0, ""))
    return (best[1], int(round(best[0] * 100 / over))) if best[0] > 0 else None


def code(rows):
    """3 stalled, 2 busy, 1 failed, 0. With nothing live, each workspace's outcome is its latest task's, so a build that
    ends well reads 0 after an earlier build of another preset was killed (measured: `wk status <ws> --wait` exited 1
    for a jsc-debug that had built, as a jsc-release had been killed before it). Rows are in the order tasks were added."""
    live = [CODES[row["state"]] for row in rows if row["state"] in LIVE]
    latest = {row["label"].split(":")[0]: CODES[row["state"]] for row in rows}
    return max(live or list(latest.values()) or [OK])


def span(seconds):
    return "%dh%02dm" % (seconds // 3600, seconds % 3600 // 60) if seconds >= 3600 else "%dm%02ds" % (seconds // 60, seconds % 60)


def line(row):
    """`<label> <state> [after <label>, ...,] <age>[, exit <rc>][, silent for <s>]`: what a task waits for (the person,
    2026-12-06: "How can I see in wk status what depends on what?"), so a PGO build's chain reads gen, collect after gen,
    use after collect, and a bench after the builds. A failed task with no exit code never ran: one it waited for did
    not succeed (moose, 2026-12-16: a bench "failed" with no summary and no log, TOOLING-ISSUES.md 13)."""
    words = ["after " + ", ".join(row["after"])] if row.get("after") else []
    words.append(span(row["age"]) + ("" if row["state"] in LIVE else " ago"))
    if row["rc"]:
        words.append("exit %d" % row["rc"])
    elif row["state"] == seams.FAILED:
        words.append("not run: a task it waited for did not succeed")
    if row["silent"] is not None and row["silent"] >= WARN:
        words.append("silent for %ds" % row["silent"] + (", %s at %d%%" % row["busy"] if row.get("busy") else ""))
    return ("%-30s %-8s %s" % (row["label"], row["state"], ", ".join(words))).rstrip()
