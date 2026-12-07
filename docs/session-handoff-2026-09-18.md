# Session handoff — 2026-09-18

Everything touched between 2026-08-29 and 2026-09-18, 22 commits. Per-task
detail lives in the handoffs named below; this file is the map and the state.

`CLAUDE.md` carries the conventions and loads automatically. Read it first.

## State of every script

| Script | Version | Live | Status |
|---|---|---|---|
| `harvest_runner.py` | `2026-09-14.1` | 4 copies, all in step | **untested** — stall watchdog is new |
| `TameAndFill.py` | `2026-09-04.1` | in step | working; Leatherman merged in |
| `Leatherman.py` | `2026-09-04.1` | in step | **superseded** — retire once the merge is confirmed |
| `resource_order_runner.py` | `2026-09-13.5` | in step | partly tested; see below |
| `Sandmaker.py` | `2026-09-30.4` | in step | **working** — 186 stones converted and stored 2026-09-30. Drag retries added after one refusal ended that run; those are untested |
| `diag_storage_gump.py` | — | deployed 2026-09-18 | **the live copy was stale** — see below |
| `COVFarm.py` | `1.7.0` | code in step, **two tuned values differ** | Level 4/5 chests get the master key before the bag. **Confirmed in game 2026-10-05**: keyed, then binned |
| `diag_gump_watch.py` | — | deployed 2026-09-30 | waiting on a run; see the order-runner note |
| `diag_taming_levels.py` | — | n/a | never run |

All ten test suites pass. Live and repo are byte-identical everywhere except
the deliberate serial scrubbing in published copies.

**Correction:** that claim was false for `diag_storage_gump.py`. The live
folder held only `diag_storage_gump,py.py`, the first version, which printed
the buttons first so they scrolled away — why the dump never arrived. The
current one is now live under the right name; the comma-named copy is still
there and should be deleted.

## AFK Fisher — one key or two

`masterKey` (2026-10-12) decides whether the storage key is pressed once or
twice. A Master Key takes everything in one press, so the second one was a
wasted context menu on every trip.

It is also worked out on its own when `storage` and `treasure` hold the SAME
serial — pressing one container twice cannot store what the first press did
not — so the user's live copy was already a one-press setup before the flag
existed. The flag covers a master key whose serial is only in `storage`.
`masterKey` ships **False**: the published copy is the two-key Haul/Treasure
setup, and a flag that shipped on would quietly stop storing nets and maps
for anyone cloning it with two keys.

**The live copy is config-only different** from the repo — `player`,
`storage`, `treasure`, `trash`, `dagger` and `masterKey = True`. Deploy by
writing the repo file to live with those lines carried over, the way
`2026-10-12` did it.

**History worth keeping:** that deploy also carried across a `refreshPack()`
fix that had been committed to the repo and never reached the live folder, so
the running copy still had the stale-snapshot ordering bug. The usual warning
in `CLAUDE.md` is about editing only the repo copy; this is what it looks like
when it happens.

## AFK Fisher — looting the corpses (2026-11-15)

A sea serpent killed off the boat leaves a corpse at your feet, and it used to
sit there while the boat sailed away from it.

`grabCorpses()` runs on every cast and once more before the boat moves. It
looks for corpses on the ground within `GRAB_RANGE`, and if there are any it
says the shard's own `[grab` in chat - the same way `moveBoat()` steers.

**Nothing here was derived from memory.** The corpse is the one `COVFarm.py`
has been looting for months, and its Item Inspector dump is recorded there:

    Name:   a slasher of veils corpse
    ItemID: 0x2006      Corpse: Yes      Ground: Yes
    Amount: 741         <- the creature's BODY value, not a quantity

0x2006 is every creature's corpse graphic; what died is in `Amount`.

**The one number that is not carried over is the reach.** `GRAB_RANGE = 5`,
because that is what the user gives for the command. COVFarm's own comment
says *"about 2.5 tiles on this shard"*, which was an estimate from watching it
work rather than anything the server said. Searching further than the command
reaches is the safe direction to be wrong: the cost is one line of speech, and
the corpse is dropped after `GRAB_TRIES`. Searching less far loses loot
silently, which is the failure you never see.

### What stops it nagging

`[grab` reports nothing back, so **the corpse going away is the only signal
there is**. A corpse that does *not* go away is usually not a fault at all -
it means what is left in it is not on your grab list - so after `GRAB_TRIES`
(2) it goes on Razor's ignore list and is never looked at again that run.
Without that, the script would say `[grab` at the same empty corpse on every
cast for the rest of the night. The search passes `considerIgnoreList=True`,
which is what makes the ignore actually do anything.

Looting adds weight, so `grabCorpses()` empties the pack into the key first if
the character is already at its limit - the same guard `grabSteaks()` uses,
for the same reason: an overweight character cannot pick anything up and the
loot just stays where it is.

### Order in the loop

Before `moveBoat()`, deliberately. The boat goes eight tiles and the command
reaches five, so a corpse not looted before "Forward one" is gone for good -
the same reasoning that already had the big fish cut before the boat moves.

### Deploying it

**Not by copying the repo file over.** The repo ships zeroed serials and the
live copy carries `player`, `storage`, `treasure`, `trash`, `dagger` and
`masterKey = True`; a straight copy wipes all six. The change is an insertion
plus two edits in the run loop, none of them anywhere near the config band, so
the same patch script was pointed at the live file instead and the diff
afterwards is the same six config lines it was before - and nothing else.

Proved by mutation: 11 breaks, all 11 named by the suite, 0 survived, 0
errored. Two needed sharpening first - one check read `player.said[0]`, which
raises on the very mutation it was there to catch, and the off-switch test ran
against an empty world so it passed whether the flag was honoured or not.

**Not yet run in game.**

## AFK Fisher — the keys decide, and the MIB run waits (2026-11-15)

Three passes over this in one session, and the last two were driven by
evidence rather than by taste. What shipped:

### The keys decide what is kept, and they are asked ONCE

> *"so any fish or fish steaks that do not go into the key, will be trashed."*

> *"i would like it to be reduced to 1 time ... storing the fish, nets, and
> mibs at the same time, then cutting the fish, leaving the fish steaks there
> until next store attempt, if fish steaks remain after next storage, they get
> thrown away."*

The Fisherman's Keepsakes key holds six pages of named fish and the fishing
quests count what is **stored**:

    Bonefish 478   Haddock 347   Cape Cod 365   Black Seabass 385
    Tarpon 364     RedSnook 374  Gray Snapper 402   Cobia 363 ...

So no list of what to keep is written down anywhere, and none should be - the
key already knows. A trip is three steps, each once:

    1. press the keys ONCE       everything wanted goes in together
    2. bin what is left          only what the LAST press also left behind
    3. cut what the key refused  the steaks stay for next trip's press

**A middle version cut first and would have destroyed quest stock** - "cut all
fish except bone fish" spared Bonefish and shredded Haddock, Cape Cod and
forty others. It never reached the live folder; the screenshots of the key
caught it.

### Why once, and what replaced the second press

    System: You must wait 1.9 more seconds before you can fill all keys.

The shard rate-limits the fill, and the message says **all keys** - one timer
shared across every key, not one per key. The trip used to press three times
(before the cutting, after it for the steaks, and once more inside the bin to
tell a slow move from a refusal), so it was walking into that on purpose.

What the third press was for is now done by time: **a thing has to survive two
trips' presses before it is binned.** Within one trip a slow server move looks
exactly like a refusal; across two, minutes apart, it cannot. It is remembered
by serial, so a pile of junk steaks does not get a fresh reprieve every time
another merges into it.

`fillGate()` still exists for the multi-key setups - `KEY_FILL_COOLDOWN_MS`,
one clock for all keys - but with one press a trip it should never have to
wait for anything.

Three things the ordering needs, each of which destroys something otherwise:

  * **the floor cannot wait, the pack can.** `cutFish()` also runs from the
    run loop after every cast, so "keys first" alone was not enough. The loop
    cuts `"ground"` only - a big fish at your feet is gone when the boat moves
    eight tiles, and no key ever sees one. The pack waits;
  * **no press, no knife.** If the key's menu does not open, nothing was
    offered, so nothing has been passed on and the pack must not be cut. The
    bin already refused on a failed press; the knife did not, and that was
    worse - the bin throws away what the key would not take, the knife
    destroys what it would;
  * **a ground pass takes only the ground.** Restored from the old code once
    the split made it load-bearing again.

`keepWhole = ["bone fish"]` is belt and braces: never cut, never binned.

### The bottles are opened where they land

The 45-minute batch is gone. A Message in a Bottle is opened BETWEEN CASTS, a
couple at a time, from wherever it is sitting - the top level of the pack, or
inside the loot bag.

> *"would it be easier if we just opened the bottle as soon as we fished it
> up"* ... *"and if we leave the following bag open, we can see when they
> appear here as well, and open them directly in the bag, so we would not
> even have to run the newmibopener script."*

Both right, and the second one is the interesting half. MIBOpener.py leaves
bags shut and its reason is the COST of searching them: *"a container's
contents are only current just after it is opened, so searching bags means
re-opening every one of them on every count - and the count runs twice per
bottle."* Once per cast is not a hundred times. The bag is re-opened the way
`refreshPack()` already re-opens the backpack, and then a bottle in it is
just an item in your pack - `UseItem` does not care which container it is in.

That deletes the live bug of 15:10 rather than working around it. It opened
NONE of 109 bottles because a hundred `UseItem`s went out back to back into
the server's action cooldown, on top of a hundred organizer drags still
landing. One per cast cannot do that: the fishing paces it at eight and a
half seconds.

    openBottlesEnabled  on
    MIB_PER_CAST        1       (2 drains a backlog and is still safe)
    lootBag             0       found by graphic 0x0E76 + hue 0x04F2
    MIB_SCRIPT          ""      the hand-over is OFF; it was what failed

`newmibopener.py` is not run at all now. The code that hands over is still
there - put a name back in `MIB_SCRIPT` - and the "mib 2 backpack" agent
still runs on the 45-minute timer, but with bottles opened inside the bag it
is belt and braces. Set `ORGANIZER_AGENT = ""` and nothing is lost.

THE COUNT IS THE PROOF. The bottle is consumed when it opens, so the number
falling is the only thing that says it worked. A count that does not move
means the server refused - almost always the cooldown - and it stops rather
than hammering: the next cast is seconds away.

### Which loot bag - by serial, or not at all

> *"lets make sure it's looking in the right bag for the mib's, as i see it
> opening the other loot bag with my master key in it."*

Two bags on graphic `0x0E76`, and the hue did not separate them - so the
fallback was a coin flip and it lost. **The way it loses is silent**: the
wrong bag simply has no bottles in it, so nothing looks broken and the real
ones are never opened.

`findLootBag()` gives three answers and guesses at nothing:

  * `lootBag` set → that bag, with no graphic search at all;
  * not set, ONE match → that one, and it says which, once, so a wrong
    guess is visible;
  * not set, MORE THAN ONE → **refused**, naming every serial it found so
    one can be pasted into the setting.

The same rule `combine_ro_books.py` lives by for its books, for the same
reason: both mistakes it can make are quiet ones.

### A bare `except` hid a real breakage

The live copy had been edited to use the serial - the right instinct - and
the call came out as:

    Items.FindAllByID(LOOT_BAG_SERIAL, LOOT_BAG_ID, LOOT_BAG_HUE,
                      pack.Serial, -1, False)

`FindAllByID` takes **five** arguments: `(itemid, color, container, range,
considerIgnoreList)`. So every one is shifted - the serial passed as an item
id, the item id as a hue, the hue as a container - and there is one too many,
which raises `TypeError` **before any search happens**.

And this swallowed it:

    except Exception:
        found = []

So `refreshBag()` returned `None`, no bag was looked in, and **it read as
fixed**: it had stopped opening the wrong bag by opening none at all.
Verified against the live file in the test harness - `refreshBag()` returned
`None` with *zero searches made*.

"Nothing was found" and "it threw" are different answers and must not look
the same. The exception is reported now, once, saying it is a broken call
rather than an empty pack.

### The script is what was closing your bags

> *"bags get closed by the script for some reason, something to do with it
> scanning things i think?"*

It is `refreshPack()`. It does `Items.UseItem(backpack)` to force a fresh
snapshot - the only cure for `Item.Contains` being a snapshot, which is the
bug that made cutting look broken - and the client drops the child container
windows every time the parent is re-opened. Seven call sites, and the bottle
counting reached it four times per bottle.

`CONTAINER_REFRESH_MS` (2000) stops a container being re-opened again within
two seconds. **It is for LOOKING, never for looking after doing**: anything
that has just changed a container asks for a forced read, and the suite made
that distinction the hard way - the first version throttled the read inside
`cutFish()` and a cut fish, still present in the snapshot from before the
cut, was knifed twelve more times.

    cutFish       forced   it just knifed something
    binRefused    forced   the key press just emptied the pack
    openBottles   forced   on the count AFTER the use, not the one before

### Deploying

`chef` is a NEW setting and the live copy had none, so it ships 0. At 0 the
ordinary steaks go to whichever other key will take them, and the Keepsakes
key does list Fishsteak and Raw Fishsteak.

The deploy is the documented one: the repo file written to live with the
config lines carried across, checked afterwards so the only differences are
those settings. `tools/`-less, in the scratchpad, and it verifies rather than
trusts.

### Proved by mutation

11 breaks across the ordering and the bottle wait, all named, 0 survived, 0
errored. Three needed the tests sharpening first, and every one of them was
the same lesson: `list.index` RAISES when the value is absent, and absent is
exactly what the mutation produces — so an errored mutation proves nothing.

**The cut/bin half has not been run in game.** The MIB half has, which is how
the bottle bug was found.

## COVFarm — the live copy carries two tuned values

`Scripts/COVFarm.py` and the live copy differ in **config only**, and both
live values are the user's. **Never blind-copy repo → live here.**

| | repo | live |
|---|---|---|
| `CAMP_POINT` | `(752, 475)` | `(752, 475)` — mirrored into the repo 2026-10-05 |
| `MASTER_KEY_SERIAL` | `0` | `0x4000ABCD` |

The `0` in the repo is deliberate: with no serial the key is found by graphic
and hue, so the script works for whoever is carrying one. The live copy names
the user's Master Keys outright. To ship a code change, write the repo file to
live with that one line carried over — the way `2026-10-05` did it.

## The three things that still need doing

1. **Sandmaker disconnected the client.** Cause found from the dump; the fix is untested.
   → `docs/sandmaker-handoff.md`
2. **`harvest_runner`'s stall watchdog is unproven.** It exists because
   Mr Gatherer sat on one tile for over an hour with every other guard armed;
   nobody has seen it fire.
3. **`resource_order_runner` short-page salvage is unproven.** It takes the
   first row of a page that parses short. Watch for it taking a wrong order.

---

## harvest_runner

Five copies, one code half. Live at `E:\uoclients\UOAlive_Package\razor\Scripts\`
(`main`, `Hanzo\`, `MrGatherer\`, `Mystic Gatherer\`). Only three are ever run:
Hanzo and MrGatherer mine, Mystic Gatherer lumberjacks.

### What changed

**`move` had never worked.** `_move_pending` was declared **above** the
`# HELPERS` seam. The config half is carried forward per copy and the code half
is replaced, so the splice delivered `take_move()` and never delivered the line
that creates the name it reads. It raised `NameError` in every live copy from
the day it shipped, and tested perfectly in the repo. **14 other pieces of
runtime state were in the same position** and only worked because they predated
the convention. All 15 are below the seam now, and a test asserts no private
name sits above it.

> This is the single most important lesson in the file. Anything the code half
> uses belongs in the code half.

**`stuck` added** — a stronger `move`. It writes the spot off rather than
merely leaving it, so the route does not walk back into it. Honoured mid-walk;
the worst case between saying it and acting is one pathfinding leg
(`PATH_LEG_TIMEOUT_S`, 5s), because `PathFinding.Go` blocks and nothing in
Python runs while it does.

**The no-progress watchdog** (`AREA_NO_PROGRESS_MS = 30000`) writes a spot off
after 30s with nothing to show. The clock spans **walking to** the spot as well
as working it, and is reset by a yield and nothing else — which is what the
three guards beside it do not do.

**The stall watchdog** (`STALL_STUCK_MS` 5 min, `STALL_RECALL_MS` 10 min) is
the backstop, and the reason it exists is worth keeping:

> Every other guard is a Python check **between** calls — the waypoint cap
> between `task()` calls, the spot cap between swings, the idle clock at the top
> of a sweep. A stall **inside** any of them is invisible to all of them.
> `interruptible_pause` is the exception: nearly every wait goes through it, so
> it keeps ticking while something else is stuck.

Progress is **moving or harvesting** — neither alone, because mining stands
still and produces while walking moves and produces nothing.

**"You can't mine there" is now told apart from "You have moved too far away".**
They shared an outcome, so the permanent one was only remembered when it landed
on the first swing.

### Unknown

What was actually blocking for an hour at 1185,460. Every recall path, wait and
loop checked is bounded, and there is no unbounded loop in the file. The stall
watchdog names the phase when it fires — **that line is the evidence to catch.**

---

## TameAndFill + Leatherman

**Leatherman was folded into TameAndFill.** Taming has first refusal every lap;
the harvest fallback is reached from all three idle branches (nothing tameable
in range, no deed to fill, no free follower slot).

**A species on both lists is KILLED, not tamed**, and preflight says so at
startup. Of the two ways to be wrong, taming something you meant to butcher
costs a deed slot; butchering something you meant to tame cannot be undone.

**Goats**: body `0xD1`. `"goat"` is a substring of `"mountain goat"` — the
`cat`/`hell cat` trap — so `HARVEST_NEVER_WORDS` is checked first and `0x58` is
kept out of `HARVEST_BODIES`. Excluded twice.

### The two Leatherman bugs, both worth remembering

**A corpse's serial has nothing to do with the mobile's.** The script filed the
creature's serial (and that serial with the high bit cleared) as the corpse to
look for, so it matched none, ever. Confirmed from a live recording: the cow was
`0x004556D6` and its corpse `0x43EC7D6D`. A corpse is now claimed when it was
**not in sight before the kill** AND lies within 4 tiles of where the creature
was last seen alive.

**`noshow=True` hides the target cursor from the client.** When the last cast
lands as the creature dies, the server refuses the target and the cursor stays
open — invisibly — and eats every subsequent click. That was "after I run the
script I can no longer target anything". All cursors are visible now, an
unconsumed one is cancelled, and `main()` releases it in a `finally`.

`Scripts/Leatherman.py` stays in place until the merge is confirmed in game.
**Do not edit both.**

---

## resource_order_runner

→ `docs/resource-order-handoff.md` and `docs/resource-order-book-gump.md`.

Four separate shard changes landed on this script in a fortnight.

**Fill rate limits.** `Fill from backpack` is ~1/second, Master Keys ~1/3s, and
*"clicking again sooner does nothing extra"* — a refused fill is **not an
error**. The real message is now known:

```
You must wait 0.4 more seconds before you can fill from backpack
```

`FILL_WAIT_MESSAGES` stores the part **without the number**; the full line
matches a 0.4-second refusal and nothing else. `FILL_EXTRA_PAUSE_MS` is a
**floor measured from now** — added to the ready time it did nothing at all,
because the first press of a lap is minutes after the last fill the script made.

**The order list's gump id moves.** `0xB2F21F1A` → `0xC5F60B43`. Razor derives
it from what the server sent, so changing the columns changes it. Found by
content now: `["Displayed:", "Contents:"]`, **both** required.

**The button ids are computed, not remembered.** `10 + 6*column + type`. Two
hardcoded ids had become something else and neither failed loudly: the sort
button 21 had become **remove the Completed column**, and the Completed filter
52 had become **withdraw row 12**.

**Four live captures pin this book's layout** (`ORDERS_CONFIRMED`), and they do
**not** match the admin's published order — theirs was their own copy.

**Every row has two buttons** — withdraw at `base + i`, details at
`base + 100000 + i`. Selecting by geometry counted both.

**A short page takes its first row** rather than nothing. Razor drops empty
strings from a gump's table without leaving a gap, so a 15-row page parses as
14. Safe because a dropped string shifts the rows *after* it, and the deed
itself is checked afterwards.

---

## Sandmaker

→ `docs/sandmaker-handoff.md`. **It disconnected the client.** Read that first.

---

## New reference material

| File | What |
|---|---|
| `docs/taming-order-levels.md` | all 112 tameable species ranked by ServUO min taming skill. **The level column is a guess** — the skill ladder is evenly spaced 6.0 apart with no natural bands. |
| `Scripts/diag_taming_levels.py` | reads the real `Level:` off deeds in the pack. **Never run.** |
| `tools/rank_tameables.py` | regenerates the ranking |
| `Scripts/diag_storage_gump.py` | dumps a stash window's drawn buttons, entries and strings |

---

## Patterns worth carrying forward

**Tests that raise instead of reporting hide every check after them.** This bit
four separate times this session — a `body.index(...)` on a string a mutation
had removed. Guard with `x in body and body.index(x) ...`.

**Mutation-test every new guard.** Several "passing" tests turned out to prove
nothing; three mutations survived a first pass in one round alone, and two of
those were real coverage gaps.

**A fallback must not outlive the thing it was a fallback for.** Two bugs of
exactly this shape in Sandmaker: the lone-candidate and name paths both kept
firing after the graphic was known.

**Diagnostics that fill in their own table.** The granite hue table, the fill
refusal message, the sand graphic and the order-list columns were all found
this way. When something is unknown, print what the game says and leave the
config empty — a guessed shard string is worse than none, because it matches
nothing and looks exactly like the message never appeared.

**Print the important part LAST.** The journal scrolls. `diag_storage_gump`
printed its buttons first and they were off the top of the screen by the time
the report finished.
