"""What `wk status` reports: one row per task that is live or is the last under its label, and one exit code.

Silence is the time since a running task's log last grew, read when asked: nothing watches in the background."""

from wk.core import seams
from wk.core.errors import BUSY, FAILED, OK, STALLED

WARN, STALL = 300, 1800
STALLED_STATE = "stalled"
LIVE = (seams.QUEUED, seams.RUNNING, STALLED_STATE)
CODES = {seams.QUEUED: BUSY, seams.RUNNING: BUSY, STALLED_STATE: STALLED, seams.FAILED: FAILED, seams.KILLED: FAILED,
         seams.DONE: OK}


def rows(tasks, quiet, now):
    """`quiet` is {id: seconds since its log grew}, asked for only when a task is running."""
    last = {t.label: t.id for t in tasks}
    labels = {t.id: t.label for t in tasks}
    out = []
    for t in tasks:
        if t.ended and last[t.label] != t.id:
            continue
        silent = int(quiet()[t.id]) if t.state == seams.RUNNING else None
        state = STALLED_STATE if silent is not None and silent >= STALL else t.state
        out.append({"id": t.id, "label": t.label, "group": t.group, "state": state, "rc": t.rc, "age": int(now - t.at), "silent": silent,
                    "after": [labels.get(i, str(i)) for i in t.after]})
    return out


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
        words.append("silent for %ds" % row["silent"])
    return ("%-30s %-8s %s" % (row["label"], row["state"], ", ".join(words))).rstrip()
