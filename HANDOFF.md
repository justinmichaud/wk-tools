# Handoff, 2026-12-09 17:3x UTC (updated by the session that followed the 01:5x one)

Since the 01:5x handoff, all published (HEAD on alce's origin, moose deployed): country=ES in the fleet's Wi-Fi block;
a reboot seen by the kernel's boot id (run.rebooted), not by the board going silent; the images' dhcpcd without its
IPv4LL fallback (image-rpi5-64 rebuilt, 7b0cbcf5); `wk status --wait` exits with the tasks it waited on (proven live);
the Mac samply gap explained (MiniBrowser's App Sandbox). STATUS.md's last four entries say what was measured.

Open now, in order:
1. **The Pi 5 waits on the person's hand**: its stream over 2.4 GHz died again after 28 min (task 82; slot a's boot
   partition written, the root not). With country=ES seven of nine boots joined 5 GHz at once; two fell to 2.4 GHz
   and stayed. The person's choices: Ethernet, the SSD on a USB 2 port or away from the antenna, the AP's 5 GHz on
   channel 36 to 48. Do not flash it again before one is done. Then slot a held, then `wk ab` on three boards.
2. **Done (evening):** `wk samply` records a Mac's MiniBrowser through the samply role's sandbox interposer (the
   person's idea); STATUS.md's last entry. Open there: the app's start under 1000 Hz sampling is sometimes 46 s.
   The person also asked why a new repo's ssh push URL on tolken became https: nothing in tolken's git config, env or
   wk rewrites one; the repo's path was asked for.
3. Unchanged: `wk stop`, `wk status --clear` (unconfirmed); PLAN.md K21b-14b, K21b-20, K14.
4. Seen, not chased: a flash typed inside an unheld board's ten-minute self-reboot takes it for absent (task 79).

The 01:5x handoff follows, for its procedure and the boards' facts; its "first step" is done.

# Handoff, 2026-12-09 01:5x (written by the previous agent's session, for the next)

You are continuing work on `wk` (`/home/jmichaud/wk/tools`, branch `rewrite`, on ante). Read this file, then
`STATUS.md` from the heading "The boards, 2026-12-08 evening" to its end, and `MEMORY.md`'s notes (they are rules,
not suggestions: nothing by hand on a machine, one mechanism per thing, no speculative pre-checks, favour upstream,
selftest with stdin closed). The user's words are quoted where they decide something.

## The tree right now

- HEAD is 42f1461a, published and deployed to moose. tolken/alce/ante run dbe30e97 or later (the samply code);
  ante's own checkout is this one.
- **Uncommitted** (three files, and this HANDOFF.md, which goes in the same commit): the boards' Wi-Fi config now
  begins with `country=ES`:
  `ansible/group_vars/all.json` gains `"wk_wifi_country": "ES"`, `lib/wk/cmd/board_flash.py` `network()` writes it
  first, `tests/test_board_flash.py` `WIFI` expects it. The user asked: "Make sure the region in the pi is set to
  Spain, not Canada". Nothing in wk or on the boards ever named Canada; the images start in the world domain ("00")
  and take ES from the AP's country IE only after joining on 2.4 GHz. `python3 -m unittest tests.test_board_flash`
  passes, and the full `./wk selftest </dev/null` over this tree passed (1272 tests, 2 skipped, 2026-12-09 02:0x).
  **Your first step:** commit these files, publish, deploy moose, flash the Pi 5 (below).
- Possibly a `rpi5-rescue` (the Ubuntu on the Pi 5's NVMe) has a Canadian country in its own Wi-Fi config; it was
  not reachable to check (the Pi 5 boots its SSD). It is the old rescue's, not wk's; mention it to the user if it
  matters, change nothing there by hand.

## The procedure for every change

1. Edit, with tests (fake-world tests in `tests/`, `tests/world.py`; real-process tests where a script runs).
2. `timeout 900 ./wk selftest </dev/null` in the background (never without `</dev/null`: a fake-ssh stub hangs).
3. Commit with the attribution lines of your session; then publish through alce:
   `ssh alce 'cd ~/wk/tools && git fetch -q jmichaud@ante:wk/tools rewrite && git merge -q --ff-only FETCH_HEAD && git push -q origin rewrite'`
4. Deploy: `ssh alce 'wk machine setup <machine>'` (moose for board work; tolken, alce as needed; ante last, and
   after `setup ante` the checkout here is detached: `git switch rewrite`).
5. Board commands are typed on moose: `ssh moose '~/wk/tools/wk board flash <board> img --detach'`;
   `ssh alce 'wk status --on moose'`, `wk doctor --on <board>` from alce. Task logs: moose `~/wk/pueue/task_logs/<n>.log`.
6. Record what happened in `STATUS.md` (dated, honest, what was measured and what was not), commit, publish.

## The boards

- **Pi 4 (rpi4):** held in slot a on image 450d7713, all doctor rows ok, on 5 GHz. Its wkdata holds the old one-block
  Wi-Fi config; the next flash gives it the current config (country + 5 GHz preference + fallback) with one forced
  plain boot, then writes slot b with whatever image `img` has built. Nothing pending.
- **Pi 3 (rpi3, a 3 Model B Plus):** on its bench image 5b500012 in slot a, held, all doctor rows ok, joined the AP's
  5 GHz radio. Its first install took five runs; the four faults found were all wk's and are fixed (STATUS.md).
  Nothing pending.
- **Pi 5 (rpi5):** runs slot r (the first image 79af9654) on its USB SSD; EEPROM has BOOT_ORDER=0xf614,
  BOOT_WATCHDOG_TIMEOUT=60, PSU_MAX_CURRENT=5000; wkdata holds the two-block config without the country line. **Every
  slot write dies because its 2.4 GHz link drops under the USB 3 SSD's stream** (wpa_supplicant "locally_generated=1",
  6 to 20 Mbit/s, -66 dBm). It is rejected on the AP's 5 GHz radio (5580 MHz, channel 116, DFS; ASSOC-REJECT status
  16) while the Pi 3 B+ and the Pi 4 join it. The country line is the one thing left to try from wk's side: with ES
  set before scanning, the DFS channel may take the association. After the deploy: `wk board flash rpi5 img` on
  moose; it writes the config, boots the board once (forced), then streams. If it still ends "the write did not
  answer", read on the board `journalctl -b 0 | grep wpa_supplicant` and `iw dev wlan0 link`, record it, and tell the
  user the two remaining fixes are theirs: the AP's 5 GHz radio on a non-DFS channel (36 to 48), or Ethernet to the
  Pi 5. Do not blame the supply: the journals showed it was never at fault. The user power-cycles boards when asked;
  ask only when a board answers nothing at all for more than fifteen minutes.
- A board unheld reboots itself every ten minutes (its watchdog); a flash holds it now. `wk board boot` holds too.
- The board's root login over the LAN: `ssh root@192.168.1.45` (Pi 5), `root@rpi4.local`, `root@rpi3.local`; the
  Pi 3's rescue `root@rpi3-rescue` (tailnet name). Reading is fine (journals on wkdata are persistent); fixing by
  hand is not.

## What was done 2026-12-08 (all published)

- `wk samply` records MiniBrowser on Linux and on a Mac (the app's own binary with run-minibrowser's environment,
  the web processes through samply's `__XPC_` copies). Known gap: on a Mac the UI process itself is absent from the
  profile; cause not found. Proven live on tolken (jspi-mac, mac-release) and moose (k20, wpe-release, `-- --headless`).
- The flash: an EEPROM step (the image's config vs `vcgencmd bootloader_config`, staged on the medium's first
  partition, forced plain boot), a Wi-Fi step (the fleet's config on wkdata when it differs, forced plain boot), the
  hold through the write, and for a rescue on the medium itself the entries before the stream and `partx` after it.
- Private GitHub repositories: one rule, the address as given; the one ssh key lives on the controller, reaches
  humans on servers, never agents, backup on ante. `wk key set ssh-key --new`, register the public key at GitHub with
  SSO. Proven: `full-ui` cloned on tolken.

## Open items, in the user's order of interest

1. The Pi 5's link (above). Then its slot a written and held, and `wk ab` across the three boards (PLAN.md K21b).
2. The Mac samply profile's missing UI process (samply's sampler never receives the app's task registration though
   its library loads; see STATUS.md "wk samply with MiniBrowser").
3. Offered, not confirmed by the user: `wk stop <ws>` (a workspace's task killed), `wk status --clear`.
4. PLAN.md K21b-14b (Buildroot images, last), K21b-20 (buildbox4), K14 loose ends.
5. `wk status img --wait` exited 1 after a build that ended well (a failed flash task of the same workspace was in
   its view): look at what `--wait` waits on.

## Do not

- Run a flash of the Pi 5 in a loop: each failure costs the user's attention and proves nothing new.
- Change a machine by hand to make a step pass; fix the step and rerun the same command.
- Add a second way of doing a thing (cloning, flashing, booting, holding) beside the one there.
- Ask the user questions you can answer by reading a journal or a log.
