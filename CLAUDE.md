# Razor Enhanced Scripts

Scripts for the Razor Enhanced assistant for Ultima Online.

## Environment

- **Runtime:** Razor Enhanced's embedded IronPython **3.4** (Python 3.4 syntax +
  f-strings backported from 3.6). No pip, no CPython C extensions.
- **Available stdlib:** the IronPython 3.4 stdlib (`time`, `math`, `re`, `json`,
  `random`, ...). `.NET` types are reachable via `from System... import ...`.
- **Shard target:** a RunUO/ServUO-derived freeshard. Server message strings in
  scripts are taken from ServUO `Scripts/Skills/*.cs` — see `docs/`.
- **API reference:** https://razorenhanced.readthedocs.io/api/index.html

## Current state — read this first

[`docs/session-handoff-2026-09-18.md`](docs/session-handoff-2026-09-18.md) is
the map: every script's version, what is deployed, what is untested, and the
three things still outstanding. The per-task handoffs it names carry the detail.

**Untested fix:** `Sandmaker.py` disconnected the client on 2026-09-18 by
sending a text entry to a window that draws none. Cause confirmed from a live
dump; `2026-09-18.3` fixes it but has not run in game — see
[`docs/sandmaker-handoff.md`](docs/sandmaker-handoff.md).

## Resource order runner — current state

`combine_ro_books.py` is a separate script that empties several order books
into the deposit book. It carries half its code verbatim from the filler and a
test fails if the two drift, so read [`docs/combine-ro-books-handoff.md`](docs/combine-ro-books-handoff.md)
before touching either of them.

Read [`docs/resource-order-handoff.md`](docs/resource-order-handoff.md) before
touching `resource_order_runner.py`. It carries the version history, what is in
`.snapshots/`, the open Copper Ingots issue and its one-line fix, and the config
values the user tunes and that must not be overwritten.

## Serials: the live copy keeps them, the shared copy does not

A serial belongs to one item on one shard. Nobody else's would work, and a
real one left in a file that gets passed around is worse than a blank: it
makes the script *look* configured, so the new user's first experience is it
skipping books that were never theirs.

So for any script that has adopted the split:

| copy | holds |
|---|---|
| `Scripts/<name>.py` — the shared one, the one that goes to GitHub | `0x00000000` placeholders |
| `E:\uoclients\...\Scripts\<name>.py` — live | the real serials |
| `.local/<name>.serials.py` — gitignored, never leaves this machine | the real serials, as a block |

A script opts in by putting `# >>> SERIALS` and `# <<< SERIALS` **at column 0**
around its serial assignments. Everything between them is swapped wholesale,
so the block can hold comments and multi-line structures.

```bash
python tools/sync_serials.py --check                      # verify the split
python tools/sync_serials.py --deploy combine_ro_books.py # repo code + local serials -> live
python tools/sync_serials.py --capture <script>.py        # adopt the split for a script
```

**Do not `cp` in either direction for a script that has adopted this.**
Repo → live would overwrite the user's serials with zeros; live → repo would
publish them. The old rule in "Where the scripts actually run" — diff first,
mirror live → repo if only config differs — still holds for every script that
has *not* adopted the split.

`--check` also fails on a real serial written into a worked example, which is
how it earned its keep: the first version of `combine_ro_books.py` had one in
its docstring's sample journal output. Placeholders used in documentation go
in `EXAMPLE_SERIALS` in the tool.

### When the markers do not fit: scrub in place

`Sandmaker.py` and `ReagentBuyer.py` are split the other way, and will stay
that way. Their serials are not together: each sits under its own paragraph of
Item Inspector evidence, a hundred lines from the next, inside a config band
the owner reads top to bottom. One marker block would have moved six
explanations away from the things they explain, in a 61 KB script that works.

So those two are scrubbed **where the constants stand** — comments
untouched — and `.local/<name>.serials.py` holds the real values by name,
to be pasted back rather than deployed. `tools/sync_serials.py` does not know
about them and should not be pointed at them: it would report the missing
markers as a failure.

**A number quoted as evidence is not configuration.** An Item Inspector dump
in a comment, or a row in a handoff table, is the record of why a constant
holds what it holds, and scrubbing it breaks the record for nothing once the
number is public. A serial in an *assignment* is what must not travel. Where
the serials in a file were scrubbed, the file says so once, near the first
dump, so the project is not left quoting a reading nobody took.

### Before a push: `tools/check_serials.py`

```bash
python tools/check_serials.py        # would a push publish a NEW serial?
python tools/check_serials.py --all  # every one in the repo, published or not
```

It parses every tracked file and reports module-level constants whose value
looks like a serial, which is what tells configuration from evidence. **Run it
before pushing.** On 2026-11-08 it caught four serials heading for GitHub for
the first time — the Master Keys among them — in two scripts nobody
had thought about, with thirty-three unpushed commits behind them.

`--all` currently fails on **26 files** and that is not a bug. The repo has
carried real serials since before the split existed: `.snapshots/`, the test
fixtures built from live dumps, `resource_order_runner.py`,
`harvest_runner.py`, `COVFarm.py`, `mining_runner.py`. All of them are already
public, so that list is the retrofit worklist, not a gate.

**Where each script stands:** `combine_ro_books.py` has the markers.
`Sandmaker.py` and `ReagentBuyer.py` are scrubbed in place.
`RuneCraftAndStore.py` needs neither — it has no serial config at all and
resolves its keys by name. Everything else still carries real serials in its
repo copy, and they are already published.

## Every script with serials needs a setup section

Standing requirement, 2026-11-02. Any script that hardcodes serials, item IDs,
hues or runebook names carries, at the top of the file:

- a banded, numbered **CONFIG** section holding every value another player
  would have to change, with each one explained;
- a **SETUP** walkthrough — how to find each value, how to build the runebook
  folder, what the fast path is;
- a **USE** section — how to run it, what the journal should say, and a
  troubleshooting list keyed on the actual messages it prints.

Where it is practical, also a `SETUP_MODE` that targets the items in turn and
prints a paste-ready config block, so nobody has to read hex out of the
inspector. `petcommandcenter2.py` set that pattern and `combine_ro_books.py`
follows it.

The instructions belong **in the script**, not only in `docs/` — the file is
what gets shared.

## Where the scripts actually run

**Live folder: `E:\uoclients\RazorEnhanced\Scripts\`** — that is what Razor
loads. `Scripts/` in this repo is the source of truth for history and tests; the
two must be kept in step.

- **Edit the live file, then mirror it back here.** Editing only the repo copy
  cost two full debugging rounds on a bug that was already fixed on disk but not
  in the folder Razor reads.
- **Never blind-copy repo → live.** The live copy carries the user's own tuning
  (`MAX_ORDERS_PER_RUN` was 15 there against 5 here). Diff first; if the only
  differences are config values, mirror live → repo instead.
- **Every script prints a `SCRIPT_VERSION` banner on its first log line.** Bump
  it with each change that goes out. If the journal does not show the expected
  version, Razor is running an old copy — Reload in the Scripting tab, since it
  caches the loaded script even after the file changes.
- The path has moved before (it was `G:\uoclients\...`). If it is missing,
  find it from the title bar of the Razor script window rather than guessing.

### There are TWO script roots

| Script | Live location |
|---|---|
| `Resource_Runner_Gumped.py` (the copy that is run), `resource_order_runner.py` (the frozen fallback), `diag_resource_orders.py` | `E:\uoclients\RazorEnhanced\Scripts\` |
| `combine_ro_books.py` (empties several resource order books into one — **untested in game**, see `docs/combine-ro-books-handoff.md`) | `E:\uoclients\RazorEnhanced\Scripts\` |
| `harvest_runner.py` | `E:\uoclients\UOAlive_Package\razor\Scripts\` |
| `TameAndFill.py` | `E:\uoclients\RazorEnhanced\Scripts\` |
| `FillTameDeeds.py` (TameAndFill minus harvest, plus `[ar` round and kill list — **untested in game**, see `docs/fill-tame-deeds-handoff.md`) | `E:\uoclients\RazorEnhanced\Scripts\` |
| `HouseSignWatch.py` (alerts on slightly/somewhat/greatly worn and IDOC house signs in range; writes and re-reads `HouseAlerts/house_alerts.txt` beside itself, so a logged house only alerts again for a new owner — **untested in game**) | `E:\uoclients\RazorEnhanced\Scripts\` |
| `Leatherman.py` | `E:\uoclients\RazorEnhanced\Scripts\` |
| `sandmaker.py` (lower-case live, `Sandmaker.py` in the repo) | `E:\uoclients\RazorEnhanced\Scripts\` |
| `RuneCraftAndStore.py` (crafts rune-crafting runes and stores them, applies nothing — a GPL-3.0 fork of Omniwrath's Omni Runecrafting, **in the repo**) | `E:\uoclients\RazorEnhanced\Scripts\` |
| `OmniRuneCraftFork.py` (the apply half of the same lineage — **not in the repo**) | `E:\uoclients\RazorEnhanced\Scripts\` |
| `omnirunecraft.py` (upstream's own file, left alone as the reference copy) | `E:\uoclients\RazorEnhanced\Scripts\` |

So "the live folder" depends on which script is being edited.

**`harvest_runner.py` is user-managed — do not sync or edit it unasked.** It
exists in five copies (four live, one in the repo). As of **2026-08-21** all
five carry the **same code**; they differ only in the CONFIG block, and those
differences are deliberate:

There are **five** copies, not four — `Hanzo\` is easy to miss, and it is
`harvest_runner.py` like all the others (there is no `resource_runner.py`).

Values below are read off disk with `ast.literal_eval`, not from the text —
confirmed 2026-08-21. **Re-read them rather than trusting this table**; it has
been wrong before.

| Copy | Actually run? | Code as of 2026-11-07 |
|---|---|---|
| `…\razor\Scripts\` (`SCRIPT_TAG = "main"`) | **no — idle** | `2026-09-14.1`, **27 functions behind** — no find mode at all, no bad-spot file |
| `…\Scripts\Hanzo\` | yes | `2026-11-07.1` |
| `…\Scripts\MrGatherer\` | yes | `2026-11-07.1` |
| `…\Scripts\Mystic Gatherer\` | yes | `2026-11-07.1` |
| repo `Scripts/harvest_runner.py` | n/a | `2026-11-07.1` |

**Deploy with `tools/deploy_harvest.py`, not by copying and not by patching
each copy by hand.** It takes the repo file as the code, carries across
verbatim every UPPERCASE top-level setting whose VALUE differs in the live
copy (comments and all), and then proves three things by re-parsing the
result: the code matches the repo exactly, no setting was lost, and nothing
changed value but `SCRIPT_VERSION`. `--check` reports and writes nothing. A
setting that is new in this version takes the repo default and is listed by
name, so it can be reviewed rather than arriving silently.

**The "all five carry the same code" claim below was true on 2026-08-21 and
is not true now** — re-read the copies rather than trusting any table here,
including this one. Compare them by definition, not by diff: config lines
differ on purpose and drown a diff.

```bash
python - <<'EOF'
import ast, io
def defs(p):
    src = io.open(p, encoding='utf-8', errors='replace').read()
    lines = src.splitlines()
    return {n.name: "\n".join(lines[n.lineno-1:n.end_lineno])
            for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
EOF
```

| Copy | Actually run? | Jobs enabled | `WOOD_STORAGE_SERIAL` | `STONE_STORAGE_SERIAL` | `WOOD_CHEST_SERIAL` | `CHEST_TOPUP_ENABLED` | `BOD_ENABLED` |
|---|---|---|---|---|---|---|---|
| `…\razor\Scripts\` (`SCRIPT_TAG = "main"`) | **no — idle** | mining only | `(live)` | `0` | `0` | *(absent)* | `True` |
| `…\Scripts\Hanzo\` | yes | mining only | `(live)` | `(live)` | `0` | `True` | `False` |
| `…\Scripts\MrGatherer\` | yes | mining only | `(live)` | `(live)` | `0` | `True` | `False` |
| `…\Scripts\Mystic Gatherer\` | yes | **lumberjacking only** | `(live)` | `0` | `0x400CEF90` | `True` | `False` |
| repo `Scripts/harvest_runner.py` | n/a | both (generic template) | `0` | `0` | `0` | `False` | `True` |

**`WOOD_CHEST_SERIAL` is the whole of the wood switch.** It is `0x400CEF90`
— the ingot chest, where the boards already are — on the lumberjack and `0`
everywhere else. The ingot and granite plans are gated by their KEY serial
instead, which works for them because a character without a stone key has
`STONE_STORAGE_SERIAL = 0`; it could not work for wood, because all three
carry a wood key.

**The chest top-up is on for all three** — Hanzo and MrGatherer since
`2026-11-06.1` for ingots and granite, Mystic Gatherer since `2026-11-09.1`
for wood. **The wood plan is gated on `WOOD_CHEST_SERIAL`, not on the key**,
because every character carries a Wood Storage key and only the lumberjack
collects wood ("that is only for Mystic Gatherer, no others collect wood").
It ships `0`. Its button map is the owner's own recording of 2026-11-09: ten
rows a side, so the woods are 1‑9 and the right column starts at **11**,
not 10 — the third window to confirm column-major numbering. A live dump of
that window the same day confirmed the map a second time and independently:
the gump lists its strings in LAYOUT order, so the Nth label is the Nth
button, and all fourteen agreed with the recording.

**The key going empty is intended, not a shortfall to design around.** That
dump showed ten of the fourteen rows holding less than `CHEST_TOPUP_TARGET`
— Magewood 1,560, Darkwood 5,040, Parasitic Plant 9,220 — so the first
trip home empties the key for each of them and the log says so once per
row. Asked and answered: *"it's fine if they are emptied out, i dont expect
them to always have them full."* **Do not add a per-row reserve**; the
chest is where the order runner spends from, and `KEEP_INGOTS` exists for
a different reason (leaving iron to hand for a tinker repair).
`WOOD_TOPUP_ROWS` and `CHEST_TOPUP_PLANS` are in `ALWAYS_FROM_REPO`;
`WOOD_CHEST_SERIAL` is not. **`CHEST_TOPUP_PLANS` had to be added the day a
third plan appeared**: the deploy tool compares values as a parsed tree,
three dicts differ from two, so every live copy kept its own two-plan table
and the wood plan would have reached nobody — while the deploy reported
"code identical to the repo" and "settings changed : none but
SCRIPT_VERSION", both true. The shape check cannot catch that one either:
the rows' keys are identical, there is simply one row fewer.

Hanzo and MrGatherer both run
`GRANITE_CHEST_SERIAL = 0x400463FB`: the house has **one set of chests and
three sets of keys**, which is why `DROP_CHEST_SERIAL` is `0x400CEF90` on
all three copies while each ingot key and Stone Storage serial differs.
MrGatherer's granite chest is inferred from that and not from a recording,
so if his granite turns up in the wrong place it is one config line. The ingot key's button map was
settled by applying the Stone Storage's confirmed column-major numbering to
its 10+9 rows and checking the result against the recorded macro: it pressed
1–16 and 19, and the two it skipped are exactly the two the order book does
not ask for. **Never press the Add/amount control.**

**The Withdrawal Amount stopped being fixed on 2026-11-09** — "i have
unlocked the amounts to where they can be changed on each of the 3 resource
gatherers", with 60000 the max. Each plan therefore carries a RANGE
(`amount_max`, and `amount_min` on the stone plan alone) and computes its
press count from whatever it reads. The one reserved value is **`1` on the
Stone Storage**, which `Sandmaker.py` sets *while it runs*: not a dial, but
another script mid-operation. **Reading the amount is safe; writing it is
not established** — unlocking is a permission, whereas whether a window
*draws* a `textentry` is a property of the gump, and sending one to a window
that draws none is the disconnect that dropped Sandmaker. The Stone Storage
provably draws none; the Wood Storage probably does, since the owner's
recording carries `SendAdvancedAction(..., [0], ["1"])`. Run
`Scripts/diag_storage_gump.py` and read its TEXT ENTRIES line before sending
any press that carries text.
**Granite is told apart by HUE, never by name**: every stack is called
"<amount> high quality granite" whatever the metal, which is on tooltip line
3 only. The nine hues are identical to `ORE_HUES`, and a test pins them to
`resource_order_runner.py`'s `GRANITE_HUES` — the two scripts cannot import
each other, so nothing else keeps them in step, and a mismatch is silent on
both sides.

**`tools/deploy_harvest.py` decides which side owns each setting, and it
got that wrong once.** Every UPPERCASE top-level name is config and the live
copy's value wins — which meant `STONE_TOPUP_ROWS` kept each copy's stale
`by: "name"` granite rows and **`2026-11-05.9`'s fix reached none of the
three characters**, while the report said "code identical to the repo : yes,
settings changed : none but SCRIPT_VERSION". Both were true: the fix was
entirely inside a name the tool would not touch, and the tool's verification
checks that live settings *survive*, which was the bug. The rule is what the
name answers — "what IS agapite granite" belongs to the repo
(`ALWAYS_FROM_REPO`), "which serial is his key" belongs to the character — and
a carried-over table whose rows carry different KEYS from the repo's now
refuses the deploy (`--accept-shape-change` overrides). `tests/test_deploy_harvest.py`
covers it; there was no test before.

**Two chat commands belong to one person, and one of them fails closed.**
`FIND_CREW_CALLERS = ["Fred Kruger"]` is what makes `Boys find me gold` set
the find on every gatherer at once, and **empty means NOBODY** — the
opposite of `GREYSKULL_ALLOWED_CALLERS`, because this one redirects the
whole crew for 45 minutes on a name read off a chat line. The bare `find
gold` stays self-only: `find` is an ordinary word. **The Greyskull call-out
is declined while a find is running** (`GREYSKULL_DURING_FIND = False`), and
declined rather than queued; MrGatherer alone answers it out loud via
`GREYSKULL_BUSY_SAY`, which is sent **exactly as typed** so the shard's `[c `
channel prefix lives in the string. A test feeds that line back through
`scan_journal` to prove the character cannot trigger itself with its own
reply.

**Find mode and the perk, as deployed 2026-11-05.7.** `FIND_ORE_ENABLED` is on
for Hanzo and MrGatherer and **off for Mystic Gatherer**, who is a lumberjack
and has no ore to hunt - the user's own call, and the reason find mode has no
wood equivalent yet. `FIND_SKIP_MYTHRIL` is on everywhere but only bites on
MrGatherer, the only copy with `MYTHRIL_WAYPOINTS` (143-168). `IBW_ENABLED` is
**False on all three live copies**: the perk machinery has never run in the
field, so it stays off until it has been watched once on Hanzo.

**The three find faults fixed in `2026-11-07.1`, all read off one trace file**
— and the lesson is that `find_trace.txt` answers these in one pass, so read
it before theorising. All three were reported together as "it moved away from
a found ore, slipped back to normal mining, and went to do an RO":

1. **`WAYPOINT_HARD_CAP_MS` (3 min) kicked the character off a rune that was
   actively producing the hunted metal** — six times in 27 minutes, one second
   after a `You dig some dull copper ore` line, on runes that went on to give
   42 and 76. It contradicted `FIND_MINE_OUT_MS` (10 min) outright and won
   every time. Now `waypoint_overdue()` runs the clock from the last yield of
   the hunted metal (`FIND_HOLD_WAYPOINT`, `FIND_YIELD_GRACE_MS`), **extend
   only** — `max()`, because a yield just after arrival must not make the
   watchdog *quicker* — under a `FIND_WAYPOINT_CEILING_MS` measured from
   arrival that nothing extends.
2. **A mine-out never gave up.** One confirming hit bought the spot 400 swings
   or ten minutes whatever the vein then did; at 1125,186 that was 35 swings
   of iron, ten gems and no dull copper, ended only by a spoken `skip`. Now
   `FIND_MINE_OUT_DRY_SWINGS` (12) counts consecutive swings that gave none of
   it. Twelve is **measured**: the longest gap on a vein that still had the
   metal was 8; the two that had stopped ran 35 and 72.
3. **The vendor round interrupted the hunt** one minute in.
   `FIND_SUSPEND_DEPOSITS` only ever held the order *books* back on a trip
   home; `run_job` returning `"vendors"` was never gated. Now
   `FIND_SUSPEND_VENDORS` holds the round, and nothing resets the timer while
   it is held, so the round goes the moment the mode ends.

**And `Misc.CurrentScriptDirectory()` answers the Razor Scripts ROOT, not the
folder the running copy sits in.** So every gatherer resolved one
`find_trace.txt` and `trace_start()` truncated it — the 2026-11-07 file has
two characters interleaved in it. `FIND_TRACE_PER_CHARACTER` now puts the name
in the filename. `BAD_SPOT_FILE` shares one file for the same reason and is
left that way deliberately: an unreachable tile is a fact about the world.

**Only three of the five are ever run** (confirmed by the user, 2026-08-21):
Hanzo and MrGatherer mine, Mystic Gatherer lumberjacks. The `main` copy is the
user's own played account and sits idle — which is why its `INGOT_KEY_SERIAL =
0` and its lone `BOD_ENABLED = True` are **not** bugs to chase. A previous
handoff listed that zeroed key as an open issue; it is not one.

So expect **three** `harvest_runner v<version> [<tag>]` banners per session, not
five, and do not go hunting for a missing fourth.

### Reaching a mining spot: three separate questions, 2026-11-23

"A lot of areas the miner cannot go to, and it seems to skip good mining
locations" was **not** the pathfinder being poor. It was three things, and all
three are in `2026-11-23.1-reach`:

1. **`land_is_walkable()` never looked at the statics.** `mineable_tile()` has
   always said it in as many words — "mountains are land tiles on the overworld
   and statics inside dungeons" — but the walkability check asked the land tile
   alone, and the floor *underneath* a dungeon wall is ordinary walkable
   ground. So a spot buried in rock reported **walkable**, we spent a
   `GetPath` on it, and that either failed or came back round the outside of
   the mountain and lost the whole area to the detour cap. It now walks the
   statics and refuses any impassable one within `STATIC_WALL_Z = 16` of the
   land z. **The z window is what tells a wall from a ceiling** — a static 20 z
   above your head is a roof. `Omni_Panning.py`'s `standable()` draws the line
   in the same place, which is where this came from.

2. **The detour cap had no floor.** `AREA_MAX_DETOUR = 3.0` is a ratio, and a
   ratio is meaningless at short range: a spot 2 tiles off was allowed 6 steps,
   and walking round any real obstruction costs more than that. So spots that
   were never a problem were refused as "round the mountain".
   `AREA_MIN_DETOUR_STEPS = 12` is now a floor under it — that is what 3.0
   already allowed at 4 tiles, so it loosens only the short range and leaves
   the 8-tiles-through-rock / 80-tiles-round-the-outside case refused exactly
   as before.

3. **One number was answering two questions.** `reachable_spot()` took
   `accept` and used it as the radius to hunt for a usable tile, while
   `walk_to()` used the same `LUMBER_AREA_ARRIVE_ACCEPT = 1` as the arrive
   tolerance. Those are not the same question. As a radius, 1 is a 3×3 box,
   which underground is frequently solid rock in every direction — the spot
   then went down as unreachable with open floor two tiles away. The radius is
   now `AREA_SPOT_SEARCH = 2`, its own setting, and the parameter is called
   `search`. **2 is the harvest range and that is the real bound**: standing
   further off than that reaches none of the ore the spot was chosen for.

Fixes 1 and 3 pay for each other — the wider search costs up to 25 candidates
instead of 9, but fix 1 refuses the rock ones *before* any `GetPath` call, and
candidates are still tried nearest-first, so only a genuinely walled-in spot
pays for the wider look.

Pinned by nine mutations in `tests/test_harvest_runner.py`, including the two
that look like tidying: dropping the z window (a ceiling becomes a wall) and
returning `False` when the statics API cannot answer — **which would refuse
every tile on the map** on a Razor build without `GetLandZ` or `GetTileFlag`.
"Unknown counts as walkable" is load-bearing, not politeness.

One existing assertion changed with these, and deliberately:
`test_unreachable_spot_is_never_walked_at` used to require that a tile inside a
wall was walked at **nothing**. `walk_to` now finds open floor two tiles out
and goes there, so the assertion is "not one step went into the rock" — which
is the bug that test actually guards.

### The Hanzo test copy, and the one place it ignores this file

`Hanzo\harvest_runner_reachtest.py` is these three fixes on Hanzo's
`2026-11-07.1` base, deployed **beside** `harvest_runner.py` and not in place
of it, so the fallback is the file that is already working. Its banner says
`[Hanzo-reach]` so there is no guessing which copy is running.

It also **does not share `BAD_SPOT_FILE`**, which contradicts the paragraph
above — and that is on purpose, not a disagreement. That note is right while
every copy judges reachability the same way. These three fixes *change the
definition of unreachable*, so for as long as two definitions are in play the
learned lists cannot be pooled in either direction: a tile the new logic writes
off was judged by rules the live script does not have, and a tile the live
script already wrote off may now be perfectly reachable. So the test copy gets
`bad_spots_reach.txt`, **seeded from `bad_spots.txt` at deploy time** so it
starts out knowing the same 3,050 spots. `FIND_TRACE_FILE` is split for the
opposite reason — so a run of each can be read side by side instead of one
truncating the other. The perk file is left shared on purpose: it is keyed on
the character name and records when Infinite Backpack Weight expires, which is
a fact about Hattori Hanzo and not about which script is running.

When the test graduates, drop those two overrides and the shared files resume.

**Watch out for mixed line endings in the live copies.** Hanzo's holds 8,900
LF lines and 38 CRLF ones. "Does the file contain `\r\n`" therefore picks
CRLF and then matches nothing, which is the `ANCHOR MISS (0)` on text that is
plainly there — one level deeper than the usual CRLF trap. Match anchors
ending-agnostically (`\r?\n` between the lines) and write new lines with the
*dominant* ending; everything outside the edit then keeps its bytes.

**Mystic Gatherer is the only lumberjack.** That means the lumber sweep is
exercised on exactly one character and the mining sweep on **two** — worth
knowing when deciding where a change gets tested.

The jobs column is the user's to set and it moves — **read it, do not assume
it.** Every one of these characters shares the same house chest
(`(live)`), BOD book and runebook folders, so the JOBS flags and the wood
key serial are the *only* per-character values there are.

`0` is the correct value for a copy whose character does not own that serial —
the graphic plus any hue plus the name check finds whichever key is in their
own pack, the same way `INGOT_KEY_SERIAL` has always worked. The repo copy also
carries a configuration index in its CONFIG block that the live copies do not;
that is repo-only by request.

**The file splits cleanly at the `# HELPERS` banner** — everything above it is
config, everything below is code, and the header says so. That is what makes a
merge safe: replace the code half wholesale, carry the config half forward.
Run `tools/check_undefined_names.py` over every copy afterwards; it catches a
helper that landed in one copy but is called from another, which is exactly
what piecemeal patching produces and which Python will not report until that
line runs in game.

History worth keeping: main's live copy was found **reverted** on 2026-08-18 —
777 lines short, missing `KEY_BACKED_IDS` / `keys_in_reach` / `chest_sweep_ids`
(the guard that keeps resources out of the ONE-WAY chest when their key is in
the pack), and with the `SCRIPT_VERSION` added two days earlier gone. It was
rebuilt from Mystic Gatherer, which was the most current copy. **Compare
`SCRIPT_VERSION` and the md5 of the code half across all five before assuming
they agree** — mtime is not a guide, the reverted copy had the newest timestamp
of the three, and file size alone will not tell two config blocks apart.

## The rune-crafting fork: three files, somebody else's code

`RuneCraftAndStore.py` is **published in this repo**. The other two are local
only.

| File | What it is |
|---|---|
| `omnirunecraft.py` | Upstream's own, untouched. The reference copy — diff against it to see what the forks changed. |
| `OmniRuneCraftFork.py` | The apply half plus local changes (Master Key perk deed, all pages of the `[AR` book, updater off, and a **Spellbook** slot cell — 2026-12-04; upstream and the 2026-09-11 fork both refused spellbooks outright). Not published. |
| `Omni_Panning.py` | The gold panner. Live-only, no repo copy. Per-character settings in `Omni_Panning/<Char>_<serial>/Setup.txt` — read it before blaming the code for a disabled feature. |
| `RuneCraftAndStore.py` | Make-and-store only, sized off a typed count of assumed items (`stock_item_count()`, 50 by default). **Published**, with the GPL notice in its header. |

All three share roughly 11,000 lines of Omniwrath's work
(github.com/Omniwrath/beyond-sosaria-runecrafting).

**It is GPL-3.0, and the published file says so.** Upstream is GPL v3, so the
fork is too. The header carries the licence notice and the modification
statement GPL section 5(a) asks for. The repo deliberately carries **no copy
of the licence text** — the user's call, asked and answered on
2026-11-08 — so that is a known, deliberate gap in a full section 4/5
conveyance, not an oversight to "fix" unasked. Nothing else in this repo is
GPL; the other scripts are separate works sharing a folder.

**Keeping the two forks in step is manual.** A fix made in one does not reach
the other. `tests/test_runecraftandstore.py` is the guard: three of its
checks diff every shared definition against `OmniRuneCraftFork.py` and fail
on drift. Those three announce themselves as **skipped** when the fork file
is absent, which is what happens on a clone — so a green run elsewhere
does not mean the forks agree.

**The item count is typed, and nothing reads the backpack.**
`stock_item_count()` is the single place that number comes from: the slot
picker's *"Stocking for \_\_ of every piece above"* field, kept in
`Setup.txt`, falling back to `ASSUMED_ITEM_COUNT = 50`. **Four** functions
are deliberately re-defined *after* their originals to make that true
(`find_slot_items`, `partition_slot_items`, `snapshot_property_values`,
`ensure_slot_source`). Shadowing is the mechanism, so **the order of
definition is the behaviour**: an override moved above its original is simply
dead code. The test checks the order, not just the presence.

`partition_slot_items` is the fourth and newest. It returns what upstream's
vote would return for property-less stand-ins — all of them, nothing
excluded, no category — without paying `Items.WaitForProps(it, 1000)`
per item to find that out. The slot picker calls it once per cell and
`PAPERDOLL_LAYOUT` has 18, so the futile sweep was 900 server questions per
draw at fifty pieces, and would have been 3,600 at two hundred.

**The updater must stay off.** Upstream signs its releases and the script can
replace itself; letting it would overwrite the fork with upstream's file.
`update_offer_at_start()` returns immediately, and the test asserts that its
first real statement is a `return`.

**The apply progress screen is shared, and must stay dark in the published
file.** It counts breaks and items remaining during an apply run, and the
figure it exists for is the projection: the measured break rate turns "runes
left" into "items this supply will still eat", which is the answer to whether
fifty items is the right number to bring. The arming call sits in
`run_application_flow()`, which **both** forks run — so arming is deliberately
*not* drawing. The screen goes live only in `apply_progress_pass()`, called
from `run_slot_application()` alone, which `RuneCraftAndStore.py` never
reaches. **Do not "fix" the arming call to draw on arrival**: that is the bug
this shape was written to avoid, and it would give the published script a
window reading "Applying to Shoes — Items: 0 in the pack" for the length of a
craft that applies nothing to anything. Section 1 of
`tests/test_runecraftandstore.py` proves the chain by reachability.

**No serial in the published file.** It has no serial config at all — it
resolves the keys by name — so it is not registered in
`tools/sync_serials.py`. One real Master Keys serial did travel in a comment
and was replaced with the example `0x4000ABCD` on 2026-11-08, **in the live
copy as well as the repo one**, so `diff --strip-trailing-cr` between them
still means something.

**Report faults here, not upstream.** A bug in this file is the fork's until
it is shown to be in a part neither fork touched.

## Conventions

- **One file per script, self-contained.** Razor Enhanced runs each `.py` from
  its Scripts folder; cross-file imports need `sys.path` surgery and break when
  users move files. Duplicate a helper rather than build a shared package.
- **Don't delete unreferenced config as "dead".** `TAMING_BOOK` and `RO_BOOK`
  were unused constants in the original mining script and were removed during a
  merge; they turned out to be the serials for the order-book deposits added
  later. Unreferenced shard-specific serials are usually notes-to-self, not
  cruft. Move them to a clearly-marked "not wired up yet" section instead.
- **Put all tunables in a `CONFIG` block at the top**, with units in the name or
  comment (`_MS` suffix for milliseconds). Order the block by how likely the user
  is to edit it — the shard-specific table they must fill in goes **first**, under
  a banner, not buried under timings. Keep such entries self-contained (inline
  the folder/name strings) rather than referencing constants declared elsewhere.
- **Validate user-supplied config at startup and print what was loaded.** A table
  entry missing a required field should be named and skipped loudly. Silent
  no-ops in a config-driven loop are near-impossible to diagnose from in-game.
- **Server message strings live in their own block**, annotated with the cliloc
  number they came from, so they can be checked against shard source.
- **`Journal.Clear()` before any action whose result you read from the journal.**
  `Journal.Search` scans the whole buffer, so stale lines cause false positives.
  Say so in the script docstring — it wipes the user's journal.
- **For passive triggers, use a timestamp cursor, not `Search` + `Clear`.**
  `Journal.GetJournalEntry(cursor)` returns only new lines: one event fires once,
  pre-startup lines are ignored, matching can be case-insensitive, and other
  features' journal state is left alone. Reserve `Search`/`Clear` for
  "I just did X, what happened".
- **A name that arrives clean is matched IN FULL; only buried text gets a
  substring.** "a lesser hiryu" CONTAINS "hiryu", so a substring match read the
  animal as a hiryu — *and* registered the lesser hiryu DEED, whose field says
  `Creature Type: Lesser Hiryu`, as a hiryu deed, which then hid the real hiryu
  deed as "a spare". Sorting the patterns longest-first does not save this: it
  only picks the best of the names the table HAS, and the problem is a species
  it has not got. Nor can a body value — a live lesser hiryu reads `0x00F3`, the
  same as a hiryu. A creature's `Name` and a tooltip FIELD value are clean, so
  anchor the pattern (`\A...\Z`) and refuse anything that does not match in
  full; a whole tooltip is not clean, so it keeps the substring. When the strict
  match fails, report what the loose one WOULD have said and print a
  paste-ready table row with the body read off the live creature: a refusal that
  names the species it was nearly mistaken for is the difference between a fix
  and a mystery. Add the shard's own species to the EXTRA list, never to a table
  that says it was extracted from source.
- **What you CARRY and what you COUNT are different questions, and a
  withdrawal can arrive as a graphic you do not count.** The Wood Storage is
  deposited into with boards AND logs, and nobody has seen which of the two a
  press hands back. A row that searched only for the graphic it counts would
  have found nothing at the character's feet, said "the key has none left",
  and walked away from 60000 logs lying on the floor to decay. So the carry
  search takes a LIST (`carry_ids`, defaulting to the row's own graphic) and
  the census stays narrow. Write that list out on every row rather than
  hoisting it into a constant: a table that names anything is no longer
  readable by `ast.literal_eval`, and that is how half this repo inspects
  these tables — the deploy tool's shape check, the cross-script agreement
  test, every config dump. Found by trying to PRINT the table, not by
  reading it; the raise was in a diagnostic, so nothing would have failed
  loudly. The wrong thing then arrives somewhere
  recoverable and trips the existing "moved something, still counts zero"
  guard, which switches the row off after one press and logs what the stack
  really was. Widen the rescue, never the ledger: a census that accepted
  logs as boards would report stock the order runner can never spend.
- **A run-scoped "already proved" cache is test-invisible state, and the
  harness has to clear it beside every other register.** `_topup_proved`
  makes a row skip its own verification for the rest of the run, which in a
  test process means for the rest of the SUITE. `_topup_setup` cleared
  `_topup_off` next to it and not this one, so the first wood test proved a
  row and the next test — the one written to exercise that very guard —
  silently skipped it and still passed. Found only because the new test
  failed for the wrong reason. Any register that makes a check skippable
  belongs in the teardown, and the row id it keys on (`"label|name"`) means
  the fixture has to let the caller name its own key, or two different keys
  share one row's identity.
- **A mutation that CRASHES the suite has not been caught.** Deleting a `%s`
  from a format string while leaving its argument raises TypeError, every
  test downstream blows up, the exit code goes nonzero — and the check
  meant to catch the change never ran. It also exposed a weak assertion:
  "said what to set it to" was satisfied by `"60000"` appearing anywhere, and
  the message being replaced contained it too, in "reads 1, not 60000". Mutate
  to the thing a reader would actually revert to — the real previous text —
  and require a named FAIL, never an exit code.
- **A "manual" fork's reach may only ever grow ON PURPOSE, and the test
  that says so is the one that must be widened by hand.** Adding the deed
  claim to ManualTameAndFill broke two guardrails at once: `Misc.Beep` was
  not on the API allowlist, and the fork promised EXACTLY ONE double-click.
  Both were right to fail. The beep was allowed because a sound cannot move
  the character or touch anything in the world; the click count went to two
  because both are deeds in the player's own pack. But a count is the weak
  half of that check — a third could arrive anywhere — so it is now
  backed by naming the only two functions permitted to contain a `UseItem`
  at all. Widen the specific permission, then pin the shape that made the
  count meaningful in the first place.
- **A display dial is only safe if nothing printed is load-bearing — and
  that is proved by running both ends, not by reading the code.** Quieting a
  script means moving most of its lines behind a level, which is safe here
  only because every one of them goes through a single `Misc.SendMessage` and
  no decision reads back something that was printed. Do not assert that: run
  the same path at TALK 0 and TALK 2 and compare what HAPPENED — the item
  used, the target answered, the credit spent, the count — and require the
  tuples to be identical while only the line count differs. Then mutate the
  dial in BOTH directions, because a level that silences the explanations
  along with the noise is a worse script rather than a quieter one and passes
  every test that only checks for silence. Keep at every level the one line
  that says the script did nothing when it was expected to do something: a
  quiet script that is silent after you have asked it for work reads as a
  broken one. And give a quiet script a way to be asked — in a Razor
  script with no gump that means a spoken word, and the listener for it
  belongs INSIDE the one function that drains the journal, never beside it,
  or a word said in the window before a `Journal.Clear()` is gone.
- **A field that every button submits must stay silent when nothing
  changed.** A gump text entry is read back from the *response*, so it
  arrives on every press that screen has — in `RuneCraftAndStore.py`'s
  slot picker that is eighteen slot cells, Settings and Close. Confirming
  the value each time is a line per click, and a line that appears on every
  click is scrolled past, which is the same as not saying it (the same defect
  as the unknown-deed warning in `ManualTameAndFill.py`). So compare against
  what is already in force and return early: write nothing, say nothing. Do
  still read it on every press — a number typed and then clicked away
  would otherwise be thrown out — and refuse a bad value *loudly*, since
  that is the one case the player has to act on.
- **A gump's panel height must be worked out from the same helper that
  places the last thing in it.** `InventoryDisplay.py` sent
  `92 + rows + 56 (+26 when looting is on)` — a sum written when the
  footer had one line fewer than it grew to have. The buttons were drawn 34
  pixels below the panel they were meant to sit in, so on screen the bottom
  row floated outside the window. Both numbers were right when they were
  written and neither mentions the other, which is why nothing caught it.
  `window_height()` now asks `footer_top()` and counts
  `pack_buttons()`'s lines — the two things `draw()` uses to decide
  where those lines go — so a footer line added later cannot be left
  out of the height. And the test that walks every drawn element for the
  right-hand edge **walks the bottom edge too**: a horizontal-only bounds
  test passes a window whose contents hang off the bottom. A row of buttons
  that outgrows the width **wraps**, with the height following the wrap, so
  one more button costs a line of window rather than hanging off the edge.
- **To act on something the PLAYER did, require the server's word for it, and
  spend it.** Client state alone is not evidence: `Player.Pets` says an animal
  is yours, not that you have just tamed it, so a script that fills taming deeds
  off that list will eventually eat the pet which was out of range at startup
  and wandered back. `ManualTameAndFill.py` banks one **credit** per
  taming-success line in the journal and spends it on one fill — so a pet
  whose message was spoken and spent long ago cannot be touched, and a snapshot
  of what was already yours at startup is the belt to that braces. Spend the
  credit **after** the action succeeds, never before, or a retry is stranded.
- **Player-typed trigger phrases must match case-insensitively.** A phrase a human
  types into chat will vary in capitalisation and punctuation every time.
- **Chat lines carry the speaker inside the text.** Global chat arrives as
  `System: <Public> Fred Kruger: ...` — `entry.Name` is `System`, not the caller.
  Parse channel and speaker out of the text; never filter callers on `entry.Name`.
- **Split detection from response for anything triggered mid-loop.** A responder
  that travels cannot be called from inside travel waits. Have a `poll_*` that
  only raises a flag (safe anywhere, including long pauses) and act on the flag
  at a safe point. Any pause longer than ~1s in a script with passive triggers
  should be an interruptible pause that polls, or the trigger is simply missed.
- **Never busy-wait.** Every polling loop gets a `Misc.Pause` and a wall-clock
  deadline via `time.time()`.
- **Prompt for item serials, don't hardcode item IDs.** Custom shard items vary;
  `Target.PromptTarget` once at startup is more portable than a graphic ID.
- **Use `Misc.IgnoreObject`** to blacklist mobiles/items already ruled out, and
  document that `Misc.ClearIgnore()` resets it.
- **A predicate that stands in for a set goes wrong the moment the set
  grows, and no call site changes.** `InventoryDisplay.py` asked
  `is_keeper(row)` as `bool(row["grade"])`, which was exactly right while
  every grade it knew meant "worth keeping". Naming the bottom four rungs of
  the magic-item ladder so the **Keep** column could show them would have
  made that same line answer "yes" for a Minor Magic Item — and *Trash gear*
  asks it before binning, so the button would have quietly refused to bin the
  trash it exists for. Nothing at the call sites would have looked different.
  The fix is to answer the question that was actually being asked: the grades
  carry a **band** (`prize`/`keep`/`note`) and the predicate reads the band,
  so a grade added later has to say which band it is in and cannot default
  into "keep" by merely existing. **When a cheap test is standing in for
  "is it in this set", adding to the set is the moment to replace the test —
  look for every predicate shaped like `bool(x)` or `if x:` before widening
  what `x` can be.**

- **Before comparing a number the client gives you with a number you
  counted, say out loud what each one counts.** `InventoryDisplay.py`
  cross-checks a corpse against `Item.CorpseNumberItems` so that contents
  still arriving cannot be reported as a confident, wrong total. The first
  version compared it with `stats["items"]` — which is the **sum of
  the amounts**, not the number of objects, so one pile of 900 gold reads
  900 there and 1 in the client's field. The warning would have fired on
  nearly every corpse in the game, and a warning that always fires is worse
  than no warning at all. `stats["stacks"]` is the object count and the one
  to compare. **The test could not tell the difference**: it used a single
  dagger, where both numbers are 1, so either reading passed — a
  cross-check between two counts needs a case where the two **disagree for
  a legitimate reason** (a stack, a nested bag), or it only ever proves that
  1 equals 1.

## Verified API gotchas

- **Check a signature against the generated reference before writing the call.**
  [`docs/api-reference-generated.md`](docs/api-reference-generated.md) is the
  complete API surface extracted from the Razor Enhanced C# source at tag
  `v1.0.0.14`, by `tools/extract_re_api.py`. That is ground truth. The
  hand-written [`docs/razor-enhanced-api-cheatsheet.md`](docs/razor-enhanced-api-cheatsheet.md)
  covers what these scripts use, with the shard-specific caveats.
- **The build that matters here is 1.0.0.12** (installed under
  `%LOCALAPPDATA%\www.razorenhanced.net\RazorEnhanced.exe_Url_*\`). Its API is
  byte-identical to 1.0.0.11, 1.0.0.13 and 1.0.0.14 — verified by generating the
  reference at each tag and diffing. Regenerate when the user updates.
- **Razor Enhanced changes signatures between builds, and a working script just
  stops.** When a previously working script breaks with no edits, **check
  signatures first**, and prefer a `try/except TypeError` shim over picking one
  form. But verify which form is current before assuming: `Player.Run` takes
  **one** argument (`Run(direction)`) on every build from `0.8.2.245` to
  `1.0.0.14` — the two-argument `Run(direction, checkPosition)` is the *old*
  form, not the new one, and an earlier version of this file had that backwards.
  `Player.ChatSay` accepts both `(msg)` and `(colour, msg)` on all those builds;
  `Gumps.GetLineList(gumpId, dataOnly=False)` has had the second argument
  throughout.
- **`readthedocs.io` is stale** — it is missing `GetGumpRawLayout`,
  `GetLineList`, `HasGump(gumpid)` and others. Don't use it.
  `https://razorenhanced.github.io/doc/api/` is built from 1.0.0.11 and so lags
  the current release, but nothing in the API has moved since, so it is accurate;
  use it for the prose descriptions the generated reference doesn't carry.
- **Always set `RangeMax` on a `Mobiles.Filter`.** Unset means everything the
  client knows about, roughly 18-25 tiles. A "is anything hostile near me" check
  without it is permanently true wherever spawns wander, and whatever it guards
  never runs. Same for any filter used as a yes/no condition.
- `Mobiles.Filter().Name` is an **exact** match, not a substring. Any script that
  finds NPCs by name breaks the moment the shard renames one, and it fails
  silently — the filter just returns an empty list. Match names yourself,
  case-insensitively, and log misses.
- **An NPC's title lives in its tooltip, not its name.** `Mobiles.GetPropStringList`
  on the NPC named `Sherri` returns `Animal Trainer`; `Edie` returns `Scribe`.
  Match vendors on the **title**, not the given name — names get changed by the
  shard, titles rarely do. Check `Name` first (cheap) and fall back to
  `WaitForProps` + `GetPropStringList`. Same shape as the deed-tooltip lesson:
  **whenever a lookup by name fails, check the tooltip before anything else.**
  **The title carries no article, and it is one word.** Inspected 2026-10-24:
  `Arlinda` → `Alchemist`, `Shanata` → `Mage` — not "the alchemist". A script
  looking for `"the mage"` found no vendors anywhere and said nothing. Match
  the bare title as **whole words** (`\bmage\b`), so it cannot also claim
  `Magery` or a `Mageblade`, and run the tooltip through the concatenation
  seam fix first — `ArlindaAlchemist` has no word boundary in it.
- When an entity lookup fails, dump every candidate in range *with its tooltip*
  into the log. A failure that says only "not found" costs a whole extra
  test-and-report round trip with the user.
- **Context menus are dangerous to substring-match.** A vendor's menu carries
  `Buy`, `Sell`, `Bribe`, `Open Bankbox` and `Train <skill>` right next to the
  entry you want, and every one of those spends gold. Try an **exact** label
  match first (always honour it — it was configured deliberately), then fall
  back to substring while refusing a `CONTEXT_NEVER` blocklist. Send the real
  label back to `ContextReply`, never the search string.
- **Never guess a button id in a runebook or other consequential gump.** Clicking
  an unknown button can recall the character or spend a charge. Leave such config
  empty by default, ship a diagnostic that reads the layout instead, and make any
  click-probe opt-in. The right source of truth is Razor's **Enhanced Gump
  Inspector** — its response log shows the exact button id for each click the
  user makes, which beats probing entirely. Ask for that before writing a probe.
- **What gets a client disconnected over a gump reply** — ServUO
  `PacketHandlers.DisplayGumpResponse`, the only four: a button id not drawn
  on that gump instance (0 always passes); more **switches** than it drew;
  more **text entries** than it drew; text over 239 chars. A reply to a gump
  the server no longer holds is **ignored**, not a drop.
  **"The button was drawn" is not enough — count the text entries too.**
  Sandmaker pressed a drawn button with `SendAdvancedAction(..., [0], ["1"])`
  on the storage-key window, which draws **no** `textentry` — the "1" beside
  `Withdrawal Amount:` is plain `text` — and was dropped. A recorded macro did
  the same. Something that looks like an input box may not be one: check the
  raw layout for `textentry` before sending text, and use `SendAction` when
  there is none. `diag_storage_gump.py` reports the count.
- **Button ids are the 7th number** of both `{ button ... }` and
  `{ buttontileart ... }` (ServUO `GumpButton.cs` / `GumpImageTileButton.cs`).
  The last number of a `buttontileart` is its height.
- **On the storage-key window (`0x06ABCE12`) a button sits LEFT of its
  label**, and the Stone Storage draws its rows in two columns. A search that
  looks right of a label takes the next column's button — that is how Plain
  (1) became Gold (6). Confirmed from a live dump, 2026-09-18.
- **`Gumps.HasGump` / `AllGumpIDs` mean "Razor has SEEN this id", not "the
  window is on screen."** Both just test a key in `m_incomingData`
  (`Razor/RazorEnhanced/Gumps.cs`). A key is removed when a script presses
  that gump and when the client sends a response (a right-click close) — but
  **not** when the SERVER closes or replaces one: `ExtendedPacket` in
  `Razor/Network/Handlers.cs` reads the close packet's dialog id with
  `ReadUInt16()` where the packet carries two 32-bit fields, so it deletes a
  garbage key and the real entry survives the session. Verified at `v1.0.0.12`.
  Consequences: a cache guarded by `has_gump(cached)` can never expire, a
  `WaitForGump` on a ghost returns True at once, and `GetLineList` happily
  returns the ghost's stored text. Re-find a window by its CONTENT rather than
  trusting the id, and when several candidates carry the same signature, say so
  rather than picking one. Under investigation for the order runner's stacked
  windows — `Scripts/diag_gump_watch.py` records what appears and never goes.
- **An item in a container has no position of its own.** `item.Position` on
  something in a bag reads as the player's own map coordinate, so a distance
  computed from it is meaningless — Sandmaker told the user a stone in his
  pack was "2394 tiles away". Check `Container` first and only measure tiles
  for something on the ground.
- **Gump paging may be server-side.** A gump whose pages arrive as fresh gumps
  (same gump id, new sequence) has to be walked with real clicks; only
  `{ page N }` markers in the raw layout mean the pages are already in hand. Any
  parser that reads "the gump" sees one page, so lookups silently miss anything
  further in. See `docs/account-runebook-gump.md`.
- **Read a gump label's value from ONE string, never by searching forward.**
  The storage-key window draws `Withdrawal Amount: ` / `<value>` / `Add` /
  `Maximum Storage: ` / `999999`. A read that walked forward from the label
  over three strings taking the first all-digit one worked perfectly until the
  value string was absent, and then returned **999999** — the Maximum Storage
  — which is over every key's ceiling, so every top-up row was refused and
  the journal filled with red while the chest stayed empty. Live Wood Storage,
  2026-11-12. Take the number from the label's own string
  (`Withdrawal Amount: 60000`) or the very next one and nowhere else, so a
  string that is not a number ENDS the read instead of being stepped over.
  Widening the window is not a fix: with the `Maximum Storage: ` label itself
  empty (and dropped from the table, see below) its value sits one string
  closer, so any read that steps over what it does not understand finds it
  again.
- **CONFIRMED 2026-11-13: the Wood Storage's Withdrawal Amount IS a
  `textentry`, so it is sent, not read.** The dump:
  `{ textentry 152 357 66 16 1153 0 42 }` — one entry, id 0 — and **46 text
  elements against 46 strings**, which is how you prove `GetLineList` returns
  one entry per `text` element and nothing for a `textentry`. The layout's
  text ids run `0…41` then jump to `43`, so the server's `43` (`'Add'`) sits
  at table index 42, one past the label: that one-place shift is the whole
  of the "it reads 999999" fault. Sending the amount with the press is safe
  *on a window that drew a box for it* — `DisplayGumpResponse` kills a client
  for **more** text entries than were drawn — so read the entry id from the
  layout of the window actually open, every time.
- **On a storage key, the second button of each row extracts COMMODITY
  DEEDS.** Rows draw two buttons (`1…20` and `21…40`; Kindling draws only
  its first), and `42`/`43` are Add and Fill from backpack. None of
  `21…43` is a withdrawal, and a commodity deed is not boards — the chest
  census counts graphics and would read one as nothing having arrived. See
  `TOPUP_NEVER_PRESS`.
- **A BANK CHECK CANNOT GO INTO A KEY, and cashing one auto-deposits the
  gold to the bank account.** Double-click it in the backpack and the money
  is banked with no travel, no container and nothing that can be refused for
  being full — so cashing is how a script gets rid of checks, not a storage
  key and not a trip to a bank box. Found the hard way on 2026-12-05: a
  Master Key was given Harry's checks on the reasoning that the Master Key
  option promises "never the bank", and it would have stored nothing while
  the log claimed otherwise. The gold never touches the pack, so cashing adds
  no weight either. See `Omni_Panning.py`'s `bank_checks()`.
- **An UNLOCKED amount on a storage key may be a `textentry`, and then the
  number is not readable at all.** `GetLineList` returns one entry per
  `text`/`croppedtext` element and never a `textentry`'s contents. The three
  gatherers' amounts were unlocked on 2026-11-09 ("i have unlocked the amounts
  to where they can be changed"); if that turned the plain `text` into a field
  you can type into, nothing a script reads will contain it. Refuse and say
  so — `Scripts/diag_storage_gump.py` reports the TEXT ENTRIES line that
  settles which it is, and that same line is still the prerequisite for ever
  SENDING text to that window.
- **Never index `Gumps.GetLineList` by the text id in the raw layout.** Razor
  Enhanced drops empty strings out of a gump's string table *without leaving a
  gap*, so one blank cell shifts every later index down by one. Confirmed in
  `Razor/Network/Handlers.cs` at `v1.0.0.14`: the read loop only does `x1++`
  when `len > 0`, so the empty slot it just wrote is overwritten by the next
  string. `GetResolvedStringPieces` indexes the same table and inherits the
  fault. Pair by **element order** instead — `GetLineList` returns one entry per
  `text`/`croppedtext` element in layout order (not `textentry`, whose initial
  value is usually the blank that got eaten). Symptom: text from the end of one
  row appears at the start of the next, and ids past the end show as missing.
  The Resource Order Book loses nine strings a page — see
  `docs/resource-order-book-gump.md`.
- **Don't pair gump text to buttons by counting lines.** Match entries by their
  own pattern (`N. Name`) and zip them with the page's sorted entry buttons. That
  survives both per-page and continuous button numbering, and ignores
  non-entry lines like headers and action links.
- **`Gumps.WaitForGump` returns `True` for a gump that is already open** — the
  same trap as `Target.WaitForTarget`. Close or reset any expected gump id
  before the action that should open it, or a leftover window from the previous
  interaction gets answered instead. Symptom: an interaction that works most of
  the time and fails "randomly".
- **Re-sending a gump puts it back where `SendGump` says, not where the player
  dragged it.** So a window that redraws to show live figures fights whoever
  tries to move it, and the redraw interval *is* the usability of the thing: at
  one redraw per event an apply run (roughly one every 400 ms) makes its own
  progress screen impossible to pick up. Throttle to about a second, redraw
  immediately only for the events worth interrupting that for, and keep the
  position in a constant. `Gumps.GetGumpData(id).x`/`.y` *may* report where it
  was moved to — **unverified**, so read it defensively and fall back to the
  constant (`_apply_progress_where()` in the rune fork is the pattern: missing
  data, a build without the fields, and a meaningless `0` all land on the
  default).
- **No two gump ids may hold the same number.** Sending a button to the wrong
  window disconnects the client, and closing the wrong one takes down a screen
  the player is using — both start as two constants sharing a value.
  `OmniRuneCraftFork.py` has already shipped that bug once: `PREFLIGHT_GUMP_ID`
  was `0x52554E50`, the same as `APPLY_PREVIEW_GUMP_ID`. Section 5 of
  `tests/test_omnirunecraftfork.py` now parses every `*GUMP_ID = 0x…` in the
  file and fails on a repeat, so a new screen cannot reintroduce it.
- **An interruption that the caller resumes from must not reset the callee's
  progress.** `run_job()` reset its waypoint on entry so a fresh lap started
  clean — but the main loop re-enters it after a vendor round or a Greyskull
  call, so every interruption sent the route back to rune 1. Take an explicit
  `resume` flag; do not infer "new run" from "function was called".
- **Shared resources hand over between phases.** Mining finished its route with
  225 of 297 usable stones still in the pack, and the wood storage only accepts
  wood — so lumberjacking started with two chops of headroom and spent its whole
  route in a full/unload cycle. When phases share a resource pool, reset it at
  the hand-off.
- **A rotation or hand-off condition must not be a side effect of resource
  limits.** Rotating jobs "after each drop-off" silently broke heavy-resource
  routes: wood filled the pack in one waypoint, so the job rotated away having
  visited one spot. Tie hand-off to *work completed* (a full lap of the route),
  and treat unloading as an interruption the job resumes from, not an exit.
- **Target cursors leak, and a leaked one silently eats the next
  `TargetExecute`.** `Target.WaitForTarget` returns `True` immediately for a
  cursor that is *already* open, so any code path that requests a target and
  then bails on timeout must `Target.Cancel()` before moving on. Symptom: a
  later, unrelated `UseItem` + `WaitForTarget` + `TargetExecute` appears to run
  correctly but the server never receives the target. Always route cursor setup
  through one helper that cancels, clears the queue, and asserts
  `not Target.HasTarget()`.
- `Items.UseItem(item, target)` — the docs explicitly warn the built-in target
  "may not work on some free shards." Prefer `UseItem` then `WaitForTarget` then
  `TargetExecute`. **Confirmed in-game** on this shard: the manual sequence works
  (cancel stale cursor → `UseItem` → `WaitForTarget` → ~400 ms settle →
  `TargetExecute(serial)`); the settle pause and the cursor cancel are both
  required. Don't refactor either away.

- `Player.Run(direction, checkPosition)` is the current signature; older builds
  only have `Player.Run(direction)`. Wrap in `try/except TypeError`.
- **`Player.Run` answers `True` for a step the server then refuses**, so its
  return value does not tell you whether the character moved — only whether
  the client accepted the request. The one honest test is whether
  `Player.Position` changed, and it has to be read on a LATER tick, because
  the position comes back from the server. Trusting the return value is how
  `COVFarm.py` pushed into the same wall every 150ms for a whole fight when
  the Slasher pinned it; `1.9.0` treats a step that did not move the
  character as a wall and leaves that heading out of the next ~1.5s of
  choices. The same trap applies anywhere a single step is taken and assumed
  to have happened — `walk_to_point` in both scripts already compares
  positions across iterations for this reason.
- `PathFinding.Go` fails against a tile occupied by a mobile — path to an
  adjacent tile instead.
- **Skill-on-creature loops must stay adjacent, not merely in range.** The
  server's stated range limit (7 tiles for taming) is a hard cutoff, not a safe
  working distance — the same tick usually also checks line of sight, which a
  moving creature breaks first. Hold 1 tile and re-close on a short poll
  (~150 ms). Give the approach helper an `accept` fallback distance so it settles
  when terrain stops it a tile short instead of burning its whole timeout.
- UO directions: X grows **east**, Y grows **south**. `North`=(0,-1),
  `Right`=(+1,-1), `East`=(+1,0), `Down`=(+1,+1), `South`=(0,+1),
  `Left`=(-1,+1), `West`=(-1,0), `Up`=(-1,-1).
- `Misc.SendMessage(msg, color, wait)` is the safest overload — the two-arg form
  is ambiguous across numeric overloads.
- `Mobiles.Filter().Bodies` is a `List[Int32]`; use `.Add()` / `.AddRange()`.
- **`Item.Contains` is a snapshot, and it is the ONLY window into a container.**
  It is taken when the container is opened, so once items are spent, merged or
  restacked it goes stale and a changed item can drop out of the list — a
  container holding many stacks of one thing gets under-counted and any budget
  built from it is too low.
  **Asking a different way does not help.** `Items.FindAllByID(id, hue,
  container_serial, ...)` does *not* query the item index — it calls
  `FindBySerial(container)` and iterates that same `Contains` list
  (`Razor/RazorEnhanced/Item.cs`, `v1.0.0.14`). Unioning the two gives you the
  same opinion twice; an earlier version of this note wrongly recommended
  exactly that. Only `container == -1` goes through `ApplyFilter` over the world.
  **The fix is to re-open the container** (`UseItem` + `WaitForContents`) and
  re-read, retrying until `Contains` is non-empty.
  **This applies to `Player.Backpack.Contains` too**, and it is nastier there:
  a before/after diff of the pack is the usual way to prove an action produced
  an item, so a stale snapshot reads as "the action did nothing". That aborted
  the resource-order runner after exactly one order, every time.
- **Cap a loop on the action, not on the success.** The order runner capped on
  orders *completed*, so every deed that was declined or failed to fill cost
  nothing against the limit and it kept pulling — far past the configured
  maximum. Count the irreversible step.
- **Reopen a gump at the TOP of a loop, not the bottom.** Reopening at the
  bottom means one failed reopen ends the loop silently and whatever came
  before gets treated as the whole result. Check `has_gump` at the top, reopen
  if needed, and give every loop exit its own log line — a loop that ends for
  an unlogged reason is indistinguishable from one that finished its work.
- **Check `Container` / `Ground` before assuming where an item lives.** House
  storage is *locked down on the ground* — `Container: None`,
  `RootContainer: None`, `Ground: Yes` — so a backpack search never finds it.
  `Items.FindAllByID(id, hue, -1, range, False)` searches the world; passing
  `Player.Backpack.Serial` searches the pack. Prefer an exact serial when the
  thing never moves, with id/hue as a fallback for when it is replaced.
- `Items.Filter` has **no `Container` field**. Scope a search to the backpack
  with `OnGround = 0` plus an `is_held()` style check — **not**
  `item.RootContainer == Player.Serial`. On this shard `RootContainer` returns
  the *backpack's item serial* (`0x41D40F58`), not the player's mobile serial, so
  that comparison rejects everything you own. Accept either `Player.Serial` or
  `Player.Backpack.Serial`, and walk `item.Container` upward as a fallback for
  items in sub-bags. Verified against a live Item Inspector dump.
- **Tooltip properties arrive concatenated.** A real deed reads
  `Level: 2Creature Type: KirinFilled: 24/60Gold: 100%Runics:` — no separator
  between one property's value and the next property's label. Lowercasing that
  gives `kirinfilled`, so any regex ending in `\b` silently fails to match the
  species. Insert a space at each lower/digit → upper seam
  (`re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", raw)`) before matching. Prefer reading
  a named field (`Creature Type:`) over scanning the whole tooltip; the value
  ends where the next field's label begins.
- **Notoriety does not tell a pet from a wild creature — the tooltip does.**
  A pet takes its owner's colour (blue for most players), but ki-rin and
  unicorn are `InitialInnocent` in ServUO and are blue while **wild** too.
  FillTameDeeds `.4` refused every wild unicorn on colour alone. ServUO tags
  every controlled creature `(tame)`, `(bonded)` or `(summoned)` in its
  tooltip; test for those. Use colour only to rule out 2 (ally) and 7
  (invulnerable: vendors, mannequins).
- **A hue is not an identity. Dyeing a pet dyes its statue, its shrunken
  form, and anything else that carries its colour.** petcommandcenter2 had
  SETUP_MODE write each statue's hue into the config and passed it to
  `Items.FindAllByID(id, hue, ...)` as a search term. It worked for weeks,
  then the player re-dyed their animals and all five statues were reported
  "not in your pack" while sitting right there in it - with nothing to connect
  the failure to the dyeing, days later. **Search on the ItemID; treat a hue
  as a hint that can narrow a choice but never hide the only candidate**, and
  say so out loud when it no longer matches, naming the hue that is there.
  Where two items genuinely share an ItemID, split them on the pet's NAME from
  the tooltip - a dye tub cannot change that - and never on colour alone.
- **A test that supplies the value it is checking is a test of itself.**
  `tests/test_omni_panning.py` lifts functions out of the live script and
  execs them against a stub environment — and that environment handed them
  its own typed-out copy of `MASTER_FILL_LABELS`. Reverting the script's real
  tuple to the single wording, *the exact bug the suite exists for*, changed
  nothing any of its 39 checks could see, and the mutation survived all of
  them. **When a stub env feeds lifted code its constants, lift those too**,
  and fail loudly when one is missing — a table that did not build must show
  up as an absent name, never as a quietly empty one.
- **A fall-through whose safety comes from "X is never a target" inverts the
  moment X becomes one.** `classify_item()` answered `(SPELLBOOK,)` for an
  unreadable item on the weapon layer, and `item_categories()` did the same
  when a tooltip never arrived. Both were *correct and documented as the safe
  choice* - a spellbook was excluded from crafting, so "call it a book" meant
  "never touch it". Adding a Spellbook cell turned both lines into "an item
  nothing could read is a rune target", and a failed rune application
  **destroys the target item**. The fix was a third category, `UNKNOWN`, that
  is in no rune's target list and satisfies no slot's `requires`, so it is
  refused by every cell including the new one. **When you make something
  craftable, grep for the places that used to name it as the inert answer** -
  they are where the harm now lives, not in the feature you just added.
- **A guard that every current config makes redundant is not dead code if it
  protects the next one - but it needs a synthetic test, or it is
  indistinguishable from dead code.** `find_slot_items()` strips spellbooks
  from any weapon-layer pool, and separately filters on the slot's `requires`.
  Every slot that exists has a `requires`, so deleting the strip changed no
  answer and the mutation SURVIVED 175 passing checks. It is still the lock
  that protects a slot added to that layer later without one. The test is a
  made-up `{"label": "Some Future Cell", "layer": "FirstValid"}` - the one
  shape that asks that lock alone.
- **A SURVIVED mutation may be a mis-aimed mutation, not a test gap.** A
  locator regex for `if <name>.isdigit()` did not match
  `if len(parts) == 2 and parts[0].isdigit() and ...`, found an unrelated
  `if tok.isdigit():` 135 lines away, mutated that, and reported SURVIVED -
  which reads as "nothing tests the 0-spell book" when the truth was
  "nothing tests the number parser I actually broke". **Before believing a
  survivor, check what the mutation changed.** A locator must assert its match
  falls inside the function it names; prefer a full unique line to a pattern.
- **A deletion's probe must assert ABSENCE.** A patch script that removes a
  function and then checks for a probe *in* the result reports "WROTE THE
  WRONG THING" over an edit that landed perfectly - the text it looks for is
  the text it just deleted. Same family as the other probe traps: the probe
  has to be a statement about the file *after* the edit.
- **A script Razor has loaded must not rewrite itself; put player data in a
  file beside it.** SETUP_MODE used to print a block of Python for the player
  to paste over its own config: five hand edits to a 900-line file, and a
  paste that lands slightly wrong leaves a script that will not load at all.
  A sidecar text file removes every step, and it cannot take the script down
  with it - a bad line in it is reported by line number and skipped, and an
  unreadable file still falls back to the list inside the script. Resolve its
  folder with `Misc.CurrentScriptDirectory()` (Razor's working directory is
  the CLIENT ROOT, so a bare relative path writes somewhere else entirely),
  make it hand-editable with `#` comments explaining its own format, and read
  it back after writing before reporting success.
- **A setup mode should check its own work.** It used to hand over text and
  stop; a wrong entry surfaced later, in a fight, when a pet did not come out.
  Searching the pack with the list it just built and reporting it entry by
  entry - OK, finds 1 / MISS, finds NOTHING - moves that discovery into setup,
  where the player is already looking at it. Scanning the pack FIRST and
  listing what looks like a pet is worth as much again: it lets ESC mean "take
  the lot", so the common case is one keypress rather than ten clicks.
- Colour is `Item.Hue` but `Mobile.Color`. War mode is `Mobile.WarMode`,
  `Player.WarMode`, and `Mobiles.Filter.Warmode` (lowercase m).

## Identifying creatures

**A body value must never be the sole authority for acting on a creature.** Use
it as a cheap pre-filter for `Mobiles.Filter`, then confirm with the creature's
**name** before targeting anything. Bodies are shared between species, reused by
shards, and — as happened here — can be plain wrong in extracted data. A stray
`0x3` in the sheep entry is the zombie body, and the script duly walked up to
zombies and tried to tame them.

If the name will not load, do nothing. A missed tame costs nothing.

## Shard data

Creature body values, taming skill requirements and server message strings come
from **ServUO source, not memory**. To regenerate or extend:

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/ServUO/ServUO.git
git -C ServUO sparse-checkout set Scripts/Mobiles
```

Then grep for `Tamable = true` and pull the body from either a `Body = ...`
assignment or a `BaseMount` `base(name, body, mountItemID, AIType...)` argument.
Watch for `Body = Utility.RandomList(12, 59)` and ternaries — several species
have more than one body. Results live in `docs/tameable-animals.md`.

**Exclude `==` when matching assignments.** `Body\s*=\s*` also matches
`Body == 0xCF ? 3 : 0`, which injected body `3` (a zombie) into the sheep entry.
Use `(?<![=!<>])=(?!=)`. Likewise a ternary in a `base(...)` argument —
`base(name, RandomBool() ? 1254 : 1255, ...)` — is not a bare number and gets
missed; wild tiger lost body `0x4E6` that way.

After regenerating, sanity-check the result before trusting it: no two species
sharing a body unless declared, and no body below ~0x10 (those are humans and
undead, never tameable animals).

Note `Scripts/Services/Revamped Dungeons/...` has paths too long for Windows
checkout; sparse-checkout `Scripts/Mobiles` only.

## Matching shard text to game data

Deed tooltips and creature names are free text, so matching needs care:

- Build a regex per species where separators are flexible:
  `\bki[^a-z0-9]*rin\b` matches `ki-rin`, `ki rin` and `kirin`.
- **Sort candidates longest-name-first.** Otherwise `cat` claims `hell cat` and
  `horse` claims `dread warhorse`.
- Keep the `\b` anchors — without them `rat` matches inside `decorative`.
- Body values are **not unique**. 15 catalogue bodies are shared by two or more
  species (`0x74` is both nightmare and dread warhorse). Anything that acts on a
  species identity must name-verify those, and refuse to act when the name will
  not load.

## Merging scripts

When folding one script into another (they mostly come from the same author and
share infrastructure):

- **Keep the working detection logic of whatever already works.** Mining's
  journal matching is crude but proven; it was left untouched while
  lumberjacking got proper cliloc-verified messages. Record the verified strings
  in a comment for later rather than rewriting a working path.
- Make per-activity state (routes, waypoints) a dict keyed by job name. A single
  global works until there are two folders to walk.
- Where the two scripts solved the same problem differently, take the better one
  and keep the other as a fallback — e.g. find the "Contents" tooltip line by
  name, falling back to indexing line 2.
- Leave the superseded script in place until the merged one is confirmed
  in-game, and say so in the README.

## Testing

```bash
python tests/test_tame_animals.py
```

```bash
python tests/test_harvest_runner.py
```

```bash
python tests/test_find_watchdog.py
```

```bash
python tests/test_extract_re_api.py
```

```bash
python tests/test_fill_tame_deeds.py
```

```bash
python tests/test_house_sign_watch.py
```

```bash
python tests/test_runecraftandstore.py
```

```bash
python tests/test_omnirunecraftfork.py
```

```bash
python tests/test_omni_panning.py
```

No Razor runtime needed. `tests/test_tame_animals.py` reads the script, strips
the trailing `main()` call, `exec`s it with stub `Misc`/`Player`/`Items` objects,
and calls the **real** functions — so there is no copied logic to drift. Add
coverage there rather than reimplementing parsing in the test.

Keep a regression assertion for every bug found in-game (e.g. "concatenated
tooltip text does not match", "old `RootContainer == Player.Serial` test fails").
Those two were silent failures — the script reported no deeds and looked healthy.

Where a script's promise is that it does **not** do something, test the absence
rather than the presence. `tests/test_manualtameandfill.py` holds
`ManualTameAndFill.py` to an **allowlist of Razor API calls** read off the
shipped source: it may say `Items.UseItem` exactly once and
`Target.TargetExecute` exactly once, both inside `deed_attempt`, and anything
outside the list fails the suite by name. The parent's hunting and combat
functions are checked **absent**, not merely unreachable — a fork that keeps
a dead `approach()` is one edit from calling it — and a reachability sweep
from `main()` fails on any function nothing calls, so dead code cannot sit there
waiting to be revived.

**Two well-tested halves prove nothing about the seam between them.**
`InventoryDisplay.py` shipped a *Final trash run* button that did nothing.
`trash_everything()` had sixteen mutations against it and the button's place
on the looting row had its own test — and **nothing said that pressing
the button ran the function**. The id had been added to the tuple of presses
that loot (so the loop would recount afterwards) and never given an `elif`
branch, so it fell through the chain to the row-button handler, computed
`17 - 100 = -83`, failed the range check and printed "that row is not on
this page any more". Every test passed. It took a screenshot from the client
to find it. **When a dispatch table and its handlers are separate, test the
mapping itself and test it for every entry**, not for the one just added:
`test_every_looting_button_has_a_branch_in_the_loop` walks `LOOT_BUTTONS`,
resolves each id back to its `BTN_` name and fails on any the loop does not
branch on, in either `button == X` or `button in (X, ...)` form — so the
next button added without a branch fails in the suite instead of in game.
A corollary: **a test that reads source text must itself be able to fail.**
That one checks a made-up button name comes back unhandled, or a helper that
answered "yes" to everything would hide exactly the bug it exists for.

**A guard no mutation can kill is dead code — and a dead guard can hide
a live one.** `trash_everything()` in `InventoryDisplay.py` opened with
`if not MOVE_ENABLED`, then `if not trash_ready()`, then
`if bin_ is None`. The prover could not kill the first or the third:
`trash_ready()` → `slot_ready()` already refuses when moving is off,
when nothing was ever chosen **and** when the remembered container has gone,
saying the same sentences about each — so nothing could reach either of
mine. `take_rows()` had grown the identical dead pair earlier and already
carries a comment about it. The third was worse than merely useless: deleting
`trash_ready()` was "caught" **only** because `bin_ is None` stopped the run
afterwards, so a dead line was standing in for a live one and the mutation
that mattered proved nothing. **Three survivors in a prover run are a reason
to read the function, not to write more tests** — two were dead code and
the third was a no-op mutation of mine (`while not move(...): break` calls
move exactly once).

**A test that reads what a control IS will not notice how it is DRAWN.**
Every window test in `test_inventory_display.py` read button ids and
captions — "Recount is on the window", "and labelled" — and not one
read the two art numbers in the same call. So `(4011, 4012)` and
`(4014, 4015)` shipped, which is the *checked* frame where the *pressed*
frame goes, and two buttons sat there not depressing while 155 tests went
green. The id is the behaviour and the art is the appearance, and a suite
that only ever asserts the first will hold a visibly broken control up as
working. Where a draw call carries appearance as well as identity, assert
both — and assert the appearance against the **rule** that generates it
(`pressed_art(n) == n + 2`), never against a second hand-written list, which
can only ever prove that two lists agree. The same reading found the
dimming laid over the window frame rather than inside it. **Neither was
found by testing: both came from reading someone else's tool** —
@MysticLlama's Gump Studio — which is worth remembering the next time
a thing looks finished because it is green.

**Before calling a survivor a test gap, check that the mutation changed any
answer at all.** Two mutations against `value_prize()` in
`InventoryDisplay.py` survived: one made the property-name search whole-word,
the other swapped the two ends of the line it reads the number off. Neither
was a test gap and neither was dead code — both were *no-op mutations*. The
Priest Shroud's tooltip line is `Spell Damage Increase 500%`, where the name
starts at index 0 and is spelled exactly as the script looks for it, so a
whole-word match finds the same name and "the text in front of the name"
is the empty string either way. The mutated script read 500 back because
there was nothing else it could read. **A no-op mutation and a missing test
look identical in the tally**, and the difference is found by reading the
mutation against the fixture, not by writing more tests. Both pointed at
something real once rewritten: the case-blind search and the
number-after-the-name rule each had no case in 155 tests, and the `or` that
falls back to the text *before* the name could be deleted outright without
failing anything. The rule: **a mutation that cannot change an answer is not
evidence either way** — rewrite it until it can, and if the only fixture
that would make it real does not exist yet, that absence *is* the finding.

**A source-reading test that slices out one branch must end the slice at the
next branch, not at another branch's name.** `test_inventory_display.py` read
the mode branch as everything between `if button == BTN_MODE:` and
`if button == BTN_REFRESH:`. A corpse branch was later inserted between the
two, so that slice silently grew to include it — and "switching the mode
recounts" went on passing on the strength of the `count_container` call in the
branch **below** the one being tested. The mutation that deletes the recount
stopped being caught, the suite stayed green, and only re-running every older
prover against the new file turned it up. A slice whose end is a name grows
the day anything is inserted before that name; end it at the next `if`/`elif`
at the same indentation instead (`branch_of()`), so inserting a branch cannot
widen it. **The general form: re-run every mutation prover after a change,
not only the new one** — a change does not have to touch a test to stop
it testing anything.

Prove the suite bites before trusting it: break each claim in turn, run the
tests, restore the file and compare its SHA-256. **And wrap each test so one
exception cannot abort the run.** A mutation that put a `Player.Run` into
`ManualTameAndFill.py` was "caught" only because an unrelated stub raised first
and killed the suite before the allowlist check ran. The exit code was 1 either
way, which is exactly how that goes unnoticed.

The tests do not replace running it. Nothing here drives a Razor client, so a
script is only ever confirmed in-client; before handing one over, re-read it
for: unbounded loops, missing `Misc.Pause`, journal reads without a preceding
`Journal.Clear()`, and any hardcoded serial or item ID.
