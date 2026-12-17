"""Type a command on a bench board, from its builder.

`wk board run <board> -- <argv>` is `wk --on <machine> -- <argv>` for a bench board, which runs its image and no wk, so
`--on <board>` is refused (lib/wk/core/dispatch.py). It runs on the board's builder (typed anywhere, it is typed there),
which reaches the board as its tasks do: over the LAN, as root at `<board>.local` by password, its host key never
saved (lib/wk/core/machine.py, LAN). The board is the command's positional, as `wk board boot`'s is. The argv is typed
on the board on this terminal when there is one, its output is this command's, and its exit code is this command's.

Anything can be typed, so it is a state change: under --dry-run it is printed and not typed. A board that does not
answer is refused as any machine that does not answer is: nothing probes it first (`wk board boot <board>` waits for
one). While a benchmark owns the board (its task runs in the board's group) it is refused, as `wk doctor --on <board>`
is: whatever is typed runs beside the leg, in its numbers; `--force` crosses that. A collection owns nothing: it is a
build's phase, not a measurement. What it is for (TOOLING-ISSUES.md 15, the Pi 5 session of 2026-12-16): a look at a board with wk and no password
typed by hand: whether its image holds `chronyc` (`wk board run rpi5 -- which chronyc`), a slot's `df`, `wk-ab slot`.

Exit code: the command's."""

from wk.core.decl import Command
from wk.core.errors import Usage

COMMAND = Command(on=("linux",), takes=("board",), board=True, tail=True, runs=True)


def main(args, inv):
    if not args.tail:
        raise Usage("wk board run <board> -- needs a command after `--`")
    return inv.machine(args.board.name).act(args.tail, stream=True, tty=inv.terminal()).rc
