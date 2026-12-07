# FillTameDeeds — handoff

`Scripts/FillTameDeeds.py`, live at `E:\uoclients\RazorEnhanced\Scripts\`.
Current version `2026-11-02.1`.

## What it is

`TameAndFill.py` (live `2026-09-04.1`) with the whole cow/goat harvest
removed: config, corpse claiming, dagger, `[grab`, storage keys. Deed
scanning, species matching, `identify`, `tame`, peacemaking and `add_to_deed`
are TameAndFill's code unchanged. TameAndFill itself was not touched.

Added:

- **`[ar` round**: walks into `RUNEBOOK_FOLDER = ["FillTameDeeds"]` and visits
  every rune on every page. The book code is lifted from `ReagentBuyer.py`
  (recalls checked against the rune's coordinates, button checked against the
  rune name before pressing, delete buttons never paired). The 2026-07 root
  capture shows a folder called `TamingDeed`. The user named it
  `FillTameDeeds`, so if it is missing the log lists every folder it saw.
- **Kill list**: `HOSTILE_HITS` (332 names) and `HOSTILE_BODIES` (20 bodies
  for random-named monsters like orcs, lizardmen and daemons) come from
  `tools/extract_hostiles.py` over ServUO `Scripts/Mobiles`, using FightMode
  not being Aggressor/None. `OFFICIAL_HOSTILE_NAMES` (240) is UOGuide
  `Category:Monsters` (565 names, fetched 2026-10-25) minus what ServUO
  already has, minus tameables and non-creature pages.
- **Spells**: Magic Arrow, always — `SINGLE_SPELL_ONLY = True` since
  `2026-10-30.3` (your call: it is faster and kills anything this character
  goes near). The sizing below `SPELL_BIG_HITS = 500` still runs and still
  says which creatures are big; it no longer picks the spell, and neither
  does the 4-arrow upgrade. Two or more attackers at once get one Wildfire
  instead of one fight each. The dated sections further down describe the
  two-spell rule that was in force when they were written.
- **No line of sight**: something the server will not let us target — a hill
  or a mountain in the way — is answered by walking round it, not by casting
  again. `LOS_RECOVER`, added `2026-10-30.4`.
- **Gate**: notoriety 3–6 only (never blue or green). Human bodies only when
  red. A species with an unfilled deed is never attacked. Tooltip
  `(tame)`/`(bonded)`/`(summoned)` is skipped. Body matches need red.
- **Paragons** (tooltip `(Paragon)` or hue `0x501`): never tamed. If the
  species is hostile it is killed with its hits counted ×5, which decides
  the spell (a harpy paragon at 325 is still Magic Arrow, a dragon paragon is
  Energy Bolt). A paragon of a
  passive species is ignored. A paragon of a deed species is not quarry.
- **Escape** below 35% health through `[ar RO RO`, then wait to heal to 90%.

## 2026-10-25.3: fixes from the first runs

**Tamed pets left following you instead of going into their deed.** There
were two causes, both confirmed in ServUO source:

- `"That wasn't even challenging."` (502797) is a **success** message. It
  replaces 502799 when you have owned the creature before. It was in
  `MSG_SKIP`, so the tame was written off. TameAndFill had the same bug, and
  the post-fight journal clear below. Both are fixed there in `2026-10-25.1`,
  with no stray sweep, live and repo.
- `watch_attempt` ran `Journal.Clear()` after every `defend()`. The tame
  keeps running on the server during the fight, so a success that landed
  mid-fight was cleared away. It now checks for success before clearing,
  and `cast_at` reads its own results by journal timestamp, never by
  clearing.
- Backstop: every creature the run tries to tame is remembered
  (`_our_tames`). Any of those still following as a pet (`Player.Pets` or
  `(tame)` in its tooltip) is deeded by `sweep_strays()`, which runs every
  loop and always before leaving a spot, because pets do not recall with
  you. Pets you brought are never touched.

**Monsters got close enough to break casts.** `kill()` used to walk in to 8
tiles before casting. Now:

- It casts from `SPELL_RANGE = 10`, the ServUO range of both spells.
- It looks out to `KILL_RANGE = 14`.
- It waits for something walking in rather than walking to it.
- It only approaches to 10.
- Mid-tame defence range is 10, up from 6.
- A cast broken by a hit (500641) is recast at once. That used to read as "no
  cursor, check reagents", and three of them meant giving up on, and
  ignoring, the monster hitting you.
- After a landed cast it waits 700 ms (`KILL_LAND_MS`, was 2200) and sends
  the second if the first did not kill.

## 2026-10-25.4: stuck at a house

The run sat outside a house with mannequins. The mannequins were not the
target: they are notoriety 7 on a human body, and nothing in the script
looks at either. The likely cause, from ServUO source:

- The taming cursor (`AnimalTaming.InternalTarget`, range 3, `checkLOS
  false`) accepts a creature through a wall. The tick then stops it with
  1049654 "no clear path". That was in `MSG_REPOSITION`, so the script
  walked closer (already within 2), retried, and repeated up to 25 times.
  It is now `MSG_BLOCKED`, and two of those (`TAME_MAX_BLOCKED`), or a
  reposition that walking cannot improve, ends it as `unreachable`.
  `TAME_CREATURE_MAX_MS` (3 min) is the backstop.
- The creature in there was most likely somebody's pet, and `identify()`
  never checked. Now quarry must be notoriety 3 or 6 (`TAME_NOTORIETY`).
  ServUO `Notoriety.cs` makes a wild creature 3, or 6 if a murderer type, and
  a pet takes its owner's colour. Quarry also must not show `(tame)`,
  `(bonded)` or `(summoned)` in its tooltip.

Not confirmed from a log. If it sticks again, the `Found X at N tiles` /
`Taming X (attempt n)` lines will say what it was after.

## 2026-10-25.5: wild unicorns and ki-rin are blue

`.4` refused every wild unicorn and ki-rin. Your journal showed `Body 0x84`
and `0x7A at notoriety 1 is somebody's pet or protected`. ServUO marks
exactly two tameables `InitialInnocent`, `Kirin.cs` and `Unicorn.cs`, which
makes them blue (1) while wild. Colour cannot tell a pet from those.

- **The tooltip decides.** `BaseCreature.GetProperties` tags every
  controlled creature `(tame)`, `(bonded)` or `(summoned)`. `identify()`
  refuses those at any colour.
- **Colour is a first cut only.** `TAME_NEVER_NOTORIETY = [2, 7]` (ally,
  invulnerable) is refused before the name is read.
- **Outside 3/6 with no pet tag** a creature is quarry only if it is in
  `INNOCENT_WILD_SPECIES = ["ki-rin", "unicorn"]`. A blue horse whose tooltip
  has not loaded is still left alone.

## 2026-10-25.6: keep distance, and red names are enemies

**It ran straight into what it meant to shoot.** `get_in_range()` called
`approach()`, whose pathfinder (`PathFinding.Go` to `approach_tile`) walks
to the tile beside the creature and does not stop on the way. Now it uses
COVFarm's positioning, moved out to spell range:

- `KITE_HOLD = 9`, one tile inside `SPELL_RANGE`, is where it stands.
  `enforce_distance` steps away when closer and toward when further.
- Under `KITE_MIN = 6` it backs off before casting anything.
  `step_away_from` tries straight back, then either side, so a wall behind
  you does not end the kite.
- The distance is held in `KITE_TICK_MS = 150` slices while the cursor is
  coming (`wait_for_cursor`), during the 400 ms settle, after a cast lands,
  while recovering, and while waiting for mana.
- Closing in on something standing still is `close_in()`, one step at a
  time, stopping at `KITE_HOLD`. The pathfinder is never used on a hostile.

**Red-named savages were ignored.** They are human-bodied with random names,
so no table could place them. `KILL_ALL_RED = True` makes any red name
(notoriety 6, the name colour, not the creature's hue) an enemy. Spared: deed
species (a wild dragon is red and is quarry), tame/bonded/summoned tags and
`KILL_NEVER_WORDS`. This includes red players (murderers). Size is unknown,
so they get Energy Bolt.

## 2026-10-25.7: no-recall zones, and backing off that spun in place

**Recall refused by the Lord Oaks champion spawn** (third rune). Recall does
not work at 1646,1152 but does from 1634,1164.

- `NO_RECALL_ZONES` rows hold `near`, `radius`, `walk_to` and optional `map`.
- Before every recall, the escape included, `leave_no_recall_zone()` walks to
  `walk_to` if you are inside one.
- Radius is 11, because the exit is exactly 12 out and must lie outside its
  own zone. Preflight warns about any row where it does not.
- A recall that fails outside any listed zone logs the position and map so a
  row can be added.

**"Moved in place" instead of backing off.** A move in a direction you are not
facing only turns you. `step_away_from` tried straight back once (a turn),
read that as blocked, and turned to both sides. Now it tries twice per
direction. The test walker models turning, which the old one did not, and
that is how this got through.

## 2026-10-30.4: an enemy seen through a mountain

**It saw an enemy across a hill, could not target it, and the fight held the
script up.** The server answers "that target cannot be seen" — terrain, not
distance. The scan does not care about terrain, so the creature was a
legitimate target eight tiles away that no cast could reach.

- The old code treated `"unseen"` and `"far"` as the same refusal and
  **stepped towards** the creature. A mountain face is not walkable, so the
  step never happened: the character stood still, three casts were refused,
  and the fight was dropped. Then `one_lap`'s `Misc.ClearIgnore()` handed the
  creature back to the scan and the whole thing ran again — refuse, give up,
  clear, refuse. That is what the hold-up actually was.
- The two refusals are now separate branches. `"far"` still steps in (a step
  does fix range). `"unseen"` calls `reposition_for_sight`, which walks to a
  tile chosen by `sight_candidates`: six sidesteps along the face first
  (perpendicular to the **dominant** axis, so the strafe holds distance and
  swings the bearing as far as possible), then in and out along the line.
  Every candidate is inside `SPELL_RANGE` and outside `KITE_MIN`, so this can
  never become walking into its reach.
- Movement here is the **pathfinder**, which is the one place in this script
  it is used on a hostile. Only the pathfinder walks *around* an obstacle,
  and the standing objection to it (`PathFinding.Go` walks to the tile beside
  the creature) does not apply: it is sent to a tile we picked. A tile it
  cannot reach is behind the same rock, so it costs one call and is dropped.
- `can_see` asks Razor's own LOS check through a one-serial filter. Razor
  carries **both** spellings, `CheckLineOfSight` and the older typo
  `CheckLineOfSite`; both are set, and if neither property exists the answer
  is `None`, not `True` — answering `True` would report everything as visible
  and put the standing-still bug straight back. The cast is still the judge;
  the probe only orders and short-circuits the walk.
- A creature with no line from anywhere nearby goes in `_unsightable`, which
  is **spot-scoped** and cleared by `work_spot`, not by the lap. It is kept
  apart from Razor's ignore list precisely because the lap clears that one.
  Both scans (`hostiles_near` and `threat_candidates`) honour it.
- The trade: a creature that wanders out from behind the rock is not shot at
  again until we move on. It also cannot reach us from there — if it could
  see us to hit us, we could see it to cast — and `too_hurt()` still covers
  anything that manages it anyway.

## 2026-10-30.5: a name on screen that the script would not look at

**"It's off the screen outside of the scan range, but I can see the name."**
`SCAN_RANGE = 18` was narrower than what the client knows, so creatures whose
names were plainly visible were never candidates.

- No screen positions are involved and **none are needed**. If the client is
  drawing the name, the server has already sent that mobile and Razor holds
  it with an exact `Position` - so widening the filter hands back real
  coordinates, which beats working back from where a label appeared.
- `FAR_SCAN_ENABLED` / `FAR_SCAN_RANGE` (30). Used **only when SCAN_RANGE
  finds nothing**, so close work is unchanged: the near list is still built
  first and still taken nearest-first, and a creature at the edge can never
  pull the script off one at its feet.
- 30 is deliberately generous and costs nothing. Razor can only return what
  the server has sent, so asking for 30 does not invent a creature at 30 - it
  just stops us capping below whatever this shard's update range turns out to
  be. A test proves it: a client that only knows 18 tiles returns nothing for
  a creature at 22, however wide the filter is set.
- The scan and its filters moved into `scan_candidates(range_tiles)`, called
  twice, so the far scan cannot quietly skip the ignore list, the
  never-attempted memory or the other-tamer check. `nearby_players` now takes
  the range it is serving - pinned at `SCAN_RANGE` it would never have seen
  somebody standing over a creature found at 22 tiles.
- `LOST_WALK_*`: at the edge of the client's reach a creature drops out of
  the list for a step or two, and `approach()` used to return False the
  instant `FindBySerial` came back None. It now walks to where it last stood
  and looks again, up to `LOST_WALK_TRIES` (3) legs, never past the approach
  deadline, and never from on top of the spot itself - standing there with
  nothing in sight means it moved on, not that it blinked.

## 2026-10-30.6: "ignore" that lands, and pacing a house corner

**Reported: still walking at an animal it cannot reach, and `ignore` not
stopping it.** The word was already implemented; what was wrong was where it
was listened for and how silent it was.

- `poll_ignore()` was called in four places, all inside `approach()` and
  `tame()`, and `approach()` polled **after** its leg. `PathFinding.Go`
  walks a whole route before returning, so a word said just as a leg started
  waited out the entire leg. It now polls before the leg as well.
- `walk_to_last_seen` (added in `.5`) `continue`s straight back to the top of
  the loop without reaching that poll, so up to `LOST_WALK_TRIES` legs of
  pathfinding were deaf. It polls for itself now.
- **It says so the moment it hears it** - log plus a head message - instead
  of only when the word is finally consumed. In the gap between the two the
  only evidence it had registered was the script carrying on, which reads
  exactly like the word being ignored.
- The hunt loop consumes a pending `ignore` before starting on the next
  creature. Said while the last one was being walked at or fought, the word
  used to be carried into the next animal and write off the wrong one.

**Pacing a corner is being stuck.** Seen on screen: stood on the corner of a
house roof with the animal inside, shuffling one tile back and forth.

- `STUCK_LIMIT` only catches a character that does not move **at all**. The
  position changed every step, so it reset every step and never tripped; the
  walk ran to `STALL_STEPS` (40 legs) or the 30s watchdog, per animal, per
  lap.
- `OSCILLATE_ENABLED` / `OSCILLATE_LIMIT` (6): tiles already trodden during
  **this** walk are counted, but only while the gap is not improving. A real
  detour round an obstacle covers new ground and is not punished; pacing the
  same two tiles is not a detour.
- The guard keys on `stalled > 0`, not on the gap getting worse. Pacing a
  corner holds the distance **equal**, so a "worse than best" test would
  never have fired - a mutation to exactly that is in the tests.

**A test-harness fault found on the way.** Three tests replaced script
functions (`approach` among them) with stubs and never put them back, so
every test after them ran against a lambda. One was still "passing" against
`lambda *a, **k: True`. `main()` now restores the module's functions and
scalar config before each test, and the leaking tests are fixed.

## 2026-10-31.1: animals under the world

**The root cause behind "stuck on something it cannot get to".** From the
Mobile Inspector:

    Name: a white wolf   Serial 0x000886C6   MobileID 0x0025
    Position: (4035, 543, 0)          <- Z ZERO
    Hits / Mana / Stam: 0 / 0

Z 0 with the character standing on terrain well above it. `Player.DistanceTo`
measures **X and Y only**, so this read as "right here", every guard that
keys on distance was satisfied, and the script walked at it until the 30s
watchdog gave up - then did it again the next lap.

- `on_another_level()`: the animal's Z must **match the character's or be
  higher** (your rule). `Z_BELOW_TOLERANCE = 0`, `Z_ABOVE_TOLERANCE = 10` -
  a step or a kerb above is ordinary, below is not.
- **The flat-distance qualifier is the safety net.** Stand on a hilltop and
  an animal in the valley is far below and perfectly reachable - you walk
  down and the Z closes. What cannot happen is the Z gap surviving while the
  flat distance goes to nothing, so the rule only fires within
  `Z_CLOSE_TILES` (6). Without this the script would stop chasing anything
  downhill; a mutation removing it is in the tests.
- Applied in `scan_candidates` (so nothing ever walks at one, and it goes on
  Razor's ignore list) and again in `tame()` (a creature can drop through
  the floor after it was picked).
- If it ever skips an animal it could have reached on sloping ground,
  `Z_BELOW_TOLERANCE` is the one line to raise - 5 allows one step down.

**Why "ignore" appeared to do nothing.** `said_by_me` returned False early
whenever `Player.Name` could not be read as a string, and the fallback for a
line that names nobody at all sat *after* that return, so it was unreachable
on exactly the clients it existed for. Reordered: a line with no serial we
recognise, no `Name` and no `someone:` in the text is now accepted before our
own name is ever consulted. The phrase still has to be the whole line, so a
passer-by must say exactly "ignore" and nothing else to misfire.

`IGNORE_EXPLAIN` logs any line that plainly meant to be the command but was
refused, and says which test refused it - a listener that is not matching
looks identical, from the outside, to one that is never polled.

## 2026-10-31.3: the Z band, and "skip"

**The level rule, as you settled it.** A band of 30 either way around the
character's own height (`Z_BELOW_TOLERANCE` / `Z_ABOVE_TOLERANCE`), because
a tighter ceiling was skipping animals on small climbable hills in one area.
Outside the band it is only refused when the creature is also within
`Z_CLOSE_TILES` (6) on the flat - a hilltop-to-valley animal is far in Z and
far on the ground, and walking does close both.

`Z_ABSOLUTE_FLOOR = 0` is the "unless lower Z coordinate is 0, then no
lower" half, and it is deliberately **stronger** than clamping the band
would be: it refuses at ANY distance, because a negative Z is not reachable
from anywhere.

I first wrote the floor as a clamp on the band's bottom *as well*. A mutation
proved the clamp was dead code - the unconditional floor has already refused
everything below it by that point - so it is gone rather than left looking
load-bearing.

The wolf from `.1` (Z 0, character at Z 40) is still refused, and by the
**band**, not the floor: Z 0 is not below the floor. The two rules do
different jobs and neither replaces the other; a test pins exactly that.

**`skip`, the same word harvest_runner takes.** Say it and the whole rune is
left for the next one.

- `IGNORE` drops one animal and carries on at this rune. `SKIP` leaves the
  rune. Keeping the two apart is the point of having both.
- Heard where the time actually goes: the spot loop, the walk (`approach`)
  and a tame in progress. A word that only landed between animals would feel
  dead, because the time at a rune goes into walking and into one long tame.
- A skip writes **nothing** off. The rune is being left, not the animal: it
  is blameless and the rune may be worked again next lap, so writing it off
  would make every skip quietly cost an animal for the rest of the run.
- Pets tamed but not yet deeded are swept up before leaving - they do not
  come with you.
- The two listeners keep separate journal cursors, so neither eats the
  other's word. The shared machinery is `new_command` / `poll_command` /
  `take_command`.

## 2026-10-31.4: ask the map, do not guess at it

**The Z heuristic is gone.** You hit ground below 0 and it refused reachable
animals there; a tighter version had been skipping animals on hills. Both
failures came from the same mistake: comparing the creature's Z against the
**character's**, which says nothing about whether the creature is standing on
anything.

`Statics.GetLandZ(x, y, map)` gives the real land height at any tile, out of
the client's own map files, and harvest_runner already uses `Statics`
successfully on this shard - so this was readable the whole time and the
band never needed to exist. The test is now just:

    the creature's Z is below the ground at the creature's OWN tile

No tolerance for terrain, no floor at 0, no distance qualifier, and the
character's own height is irrelevant - a test pins that last point by running
the same check from Z -100, 0, 40 and 500 and demanding the same answer.

- `UNDER_LAND_TOLERANCE = 4` is the only slack, because a tile's corners sit
  at different heights and the server reports a Z somewhere in that range.
- **Statics are deliberately not consulted.** A house floor or bridge only
  ever RAISES the walkable surface above the land, never lowers it, so the
  land is the right floor for "you cannot be below this". A creature on an
  upper storey is above the land and is left to the ordinary walk guards.
- A map that will not answer refuses nothing. Refusing creatures because a
  lookup failed would do more harm than the thing this guards against.

Removed with the old block: `UNREACHABLE_Z_ENABLED`, `Z_BELOW_TOLERANCE`,
`Z_ABOVE_TOLERANCE`, `Z_ABSOLUTE_FLOOR`, `Z_CLOSE_TILES`, and
`on_another_level()`. The serial guard flagged two constants as dropped -
`0x000886C6` and `0x0025`, the wolf from the `.1` report. Both were in that
block's comment and never in code; the capture is kept here instead:

    Name: a white wolf   Serial 0x000886C6   MobileID 0x0025
    Position: (4035, 543, 0)

**`STILL_GIVE_UP_MS = 30000`.** "When it tries to reach something and I am
not moving, it should ignore it after 30 seconds and move on." Every other
guard in `approach()` counts STEPS and quietly assumes the steps keep
coming; a pathfinder that refuses outright leaves the character standing
while those counters crawl. This is a plain clock on the last time the feet
actually moved - the thing visible on screen - and it hands back False, so
the creature goes on the never-attempted list and the hunt moves to the next
animal.

The first test for it could not tell the clock from the step guards, because
both end the walk the same way; a mutation proved it. It now makes each
refused leg cost real time and asserts the clock gets there first.

## 2026-10-31.5: the pathfinder was holding the whole script

**The report:** stuck on a house roof corner, the journal's last word `Found
snow leopard at 20 tiles.`, the character not moving - and `skip` and
`ignore` doing nothing at all.

That last detail is the one that mattered. Both words are read by polls, and
the polls only run between calls. If neither word registers, no poll is
running, which means one call is not coming back.

**`PathFinding.Go` is that call.** It walks the WHOLE route before it
returns, and on ground it cannot work with - a roof, a tile the server keeps
refusing - it retries and resyncs instead of failing. While it is in there
nothing else in this script exists: not the journal polls, not the
30-second clock added in `.4`, not the stall counters. The words were
sitting in the journal the entire time with nothing running to read them.

So every call is now timed, in `pathfind_to()`, which is the single place
they all go through:

- a call that takes longer than `PATHFIND_SLOW_MS = 3000` **and** leaves the
  character exactly where it found them counts as a refusal;
- `PATHFIND_REFUSALS = 2` of those in a row and the pathfinder is not asked
  again for this creature - `approach()` falls back to single steps, which
  cannot block, so the polls and the clock run again;
- any call that actually moves us clears the count, and each new creature
  gets the pathfinder back.

A call that refuses *quickly* is deliberately not counted. It returns, so
everything downstream still runs; it is not the failure being guarded
against, and counting it would throw the pathfinder away on ordinary
"no path there" answers.

**The clock from `.4` never fired, and here is why.** It reset whenever the
position differed from the step before. On that corner the pathfinder
shuffles one tile back and forth for ever, so the position differed EVERY
step and the clock was reset EVERY step. From inside the script it looked
exactly like walking - which is precisely what you described.

It now measures **ground covered**, against an anchor:

    reset_feet()   drop an anchor where we stand, start the clock
    feet_stuck()   30s gone and still within STILL_MOVED_TILES of it?

`STILL_MOVED_TILES = 3`, so pacing two tiles reads as what it looks like from
outside - standing still. The anchor only moves when real ground is covered,
and moving it restarts the clock.

`reset_feet()` is called at the top of each lap of `tame()`, and that
placement is load-bearing: standing still to actually tame something is the
JOB, not a fault. Only standing still trying to *get* there counts. A test
pins the ordering.

**"stuck" is its own verdict**, not another "unreachable", and it is written
off for the whole run alongside "ignored" - `Misc.IgnoreObject` plus the
never-attempted list. Razor's ignore list is wiped at the top of every lap,
so without the run-long write-off the script would walk at the same animal
from the same corner and stand there for the same thirty seconds, every lap,
all run.

Twelve mutations were run against this; see the test file for what each one
pins.

## 2026-11-01.1: cap the pathfinder at the source

harvest_runner had already solved this and written down why, in a comment
headed "THIS IS THE ONE THAT MATTERED": Razor's `Route.Timeout` left unset
means `-1`, no limit, so `PathFinding.Go` blocks for as long as it likes.
That file chased the same bug through three rounds of "add a timeout", all
of which were on the wrong side of the blocking call.

`pathfind_to()` here now sets `PATH_LEG_TIMEOUT_S = 5.0` on the route, in a
try/except because a build whose Route has no such field must not take the
run down - and it SAYS so once when that happens, because the slow-call
count from `.5` is then the only thing carrying you. `PathFinding.Go` is
also wrapped: a pathfinder that throws is an ordinary "did not get there".

## 2026-11-01.2: houses, and the honest version of the rule

**You were right that "below the map" was a guess.** The Z rule is still
there and still correct - nothing stands below the land it is on - but it
was never what was firing. The real observation was yours: *it finds
something it cannot see.*

**`Statics.CheckDeedHouse(x, y)`** answers whether a tile is covered by a
house, out of the multis the client has already loaded. No house signs to
find, no bounding boxes, no radius to tune, and it covers the whole plot -
which is what the steps and the porch are. Creatures standing on one are
dropped in three places: the scan (so nothing is ever walked at), the tamer
(one can wander indoors after it was picked) and the KILL scan (a monster
behind walls cannot reach you either, and chasing it costs the spot).

`HOUSE_SKIP_SHARED = True` means it is skipped even when the character is
standing on a house too - which is what has happened every time you landed
on a roof or a porch. Set it False to tame indoors.

**The cordon.** "It should attempt to navigate around the house at a two
tile distance from the property." Razor's pathfinder picks its own route and
takes no exclusions, so the only lever a script has is WHERE IT AIMS - and
that turns out to be the lever that matters, because steps and porches are
walkable and a destination on the near side of a house is an invitation to
stand on them. `HOUSE_CLEARANCE = 2`: no walk is ever aimed within two tiles
of a plot, and when the tile we wanted is inside the cordon the nearest tile
outside it is used instead. Applies to the approach, the walk to where a
creature was last seen, and the line-of-sight sidestep. Boxed in with
nothing clear within `HOUSE_DETOUR_RANGE = 6`, it aims where it meant to -
refusing to walk at all would be worse.

`Statics.CheckDeedHouse` is asked about 25 tiles per candidate, so answers
are cached for the spot and dropped by `forget_houses()` when the rune
changes.

**And the general rule.** `TAME_SIGHT_RANGE = 4`: once we are that close and
the client still cannot draw a line to it, something solid is in the way and
no amount of further walking helps. Only from close up - at fifteen tiles
"no line" is just as likely to be a hill the walk would go round, and
refusing those would throw away good animals. `can_see` answering None means
the build cannot run the check, and refuses nothing.

## 2026-11-01.3: the words, everywhere - and a field for a crowd

**"If I say skip or ignore at any time, it triggers and moves on, no matter
what."** The words are read BETWEEN calls, so every loop that did not poll
was a window in which neither of them existed. There were a lot of those:
the fight, the tame being watched, waiting on mana, waiting on the targeting
cursor, calming, closing in, getting in range, walking to a map point, and
every long sleep.

Two new pieces:

- `hear_commands()` - polls both, **without consuming**. Hearing and acting
  are deliberately different jobs: a deep loop hears the word, stops what it
  is doing and hands back, and the one place that knows what "the current
  creature" and "this rune" mean is the one that spends it. A fight that
  consumed "ignore" would spend it on the monster and leave the animal you
  meant still being walked at.
- `listening_pause(ms)` - `Misc.Pause` that hears the words and stops
  waiting once one is said.

Fourteen loops now listen. A test walks the AST of each one and fails if the
call is missing **or dead** - `if False and hear_commands()` reads identically
in the source and four mutations walked straight through the first version
of that test.

`escape_and_recover` is the one deliberate exception: it hears the word (so
it is not lost) but does not break out. That loop is about staying alive
rather than which animal to work, and the flags are sticky, so whichever was
said is acted on the moment the recovery is over.

**The two words, by your rule of 2026-11-01:**

    skip   > ignore current creature > move on   (and leave the rune)
    ignore > ignore current creature if there is one > move on

This file used to argue the opposite for `skip` - the rune is being left,
not the animal, so the animal is blameless. That was wrong in practice: the
word gets said BECAUSE the creature in hand is going nowhere, and sparing it
meant the next lap walked at the same one again. They now differ only in
scope.

**Wildfire on a crowd, between tames.** "More than one red savage came at me
and it killed them one at a time." It did. `defend()` has thrown a field at
a crowd since it was written - but `defend()` only runs while a tame is in
progress. `clear_hostiles()` is the path that runs BETWEEN tames, which is
where a pack actually walks up on you, and it went straight to `kill()` on
the nearest. It now casts Wildfire first whenever `WILDFIRE_MIN_ENEMIES = 2`
or more are in range, then fights whatever survived. One enemy still gets no
field: it costs 50 mana and a 15-second cooldown, and spending it on a single
wolf is how you have none when the pack arrives.

## 2026-11-02.1: the wipe that was deleting the words

**Reported again, and the third time for this symptom:** stuck walking at
something it cannot reach, `skip` and `ignore` doing nothing, and no sign
that the animal had been written off as unreachable.

`.3` put `hear_commands()` into fourteen loops and that was the right fix
for the loops it covered. It was not the whole story, because every one of
those loops reads the journal - and something else in this file was
**deleting the journal**.

### Journal.Clear() does not move a cursor. It deletes the lines.

Everything else in this file that can miss a word makes it LATE: the poll
comes round after the walk leg, the fight finishes first, and the word is
still sitting in the buffer when it does. `Journal.Clear()` is a different
kind of failure. A word spoken in the window before one was never said as
far as this script is concerned, and no amount of polling afterwards finds
it - which is the only mechanism here that matches the report exactly:
*nothing happened at all*.

There were four clears, and the script's own `poll_ignore()` docstring says
in as many words that a drain has to come before each one:

| where | drained |
|---|---|
| `tame`, once per attempt | `poll_ignore` only - **not** `poll_skip` |
| `peacemake`, at the top | nothing |
| `watch_attempt`, after each fight | nothing |
| `deed_attempt`, before the click | nothing |

A tame clears the journal once per attempt and up to `MAX_TAME_ATTEMPTS`
(25) of them run per creature, with a fight clearing it again in between.
The windows came round every few seconds for as long as a creature was
being worked - which is precisely when the word gets said.

All four now go through `clear_journal()`, which drains both words first.
`test_no_journal_clear_can_eat_a_word` fails the suite if a bare
`Journal.Clear()` is ever added back, if the drain moves after the wipe, or
- behaviourally, because the first two are satisfied by a wrapper nobody
calls - if a word spoken before a wipe does not survive it.

### The named-list test is why the holes survived three rounds

`test_every_long_loop_hears_the_words` checked fourteen functions **by
name**. Every round the same report came back, and every round the deaf
loop was one nobody had thought to name. A sweep of every loop in the file
found eleven more, and between them they can hold the script for most of a
minute:

- `reposition_for_sight` - up to `LOS_MOVE_TRIES` pathfinder legs, listening
  for nothing at all. The longest deaf stretch left after `.3`.
- `work_spot`'s candidate loop - `identify()` is a tooltip read per
  candidate and there can be a screenful.
- `scan_deeds` and `full_deeds_in_pack` - a tooltip each, up to
  `MAX_PACK_SCAN` (300) of them.
- `calm_before_taming`, `add_to_deed`, `sweep_strays`, `one_lap`, the three
  runebook page walks, `emergency_escape`.

`test_no_loop_anywhere_is_deaf` now walks **every** loop and makes the
exceptions name themselves. Three are allowed - `step_away_from`, the
two-step close-up inside `kill`, and the button scan inside
`ar_enter_folder` - each under a second at its worst, where a poll would be
journal churn for no gain. The allowlist is checked in both directions: an
entry that no longer matches a deaf loop fails too, because a renamed loop
would otherwise keep an exemption nobody has looked at.

Which loop may BREAK OUT and which may only HEAR is a judgement per loop,
and the comments say which and why. A pet that is not in its deed does not
recall with you, so `add_to_deed` finishes its work; calming is a courtesy,
so it is dropped the moment a word is said.

### The worst case is now one pathfinder leg, and it is 3 seconds

`PATH_LEG_TIMEOUT_S` went from 5.0 to 3.0. Nothing in this script runs
while `PathFinding.Go` is inside a leg, so with every other window closed
this number *is* the longest a spoken word can go unheard.

### Where it is, not just what it is

"It's not registering the animal is unreachable" is a question about what
the script thinks it has hold of, so every "found" and every giving-up line
now prints it:

    working a white wolf  0x000886C6  body 0x0025  at 4035,543,0
        me at 4040,548,10  flat 5  dZ -10  land 10

`dZ` is the height difference - the half of "distance" that
`Player.DistanceTo` does not measure, and the half that cost a whole round
of chasing animals under the world. **A serial of 0x40000000 or higher is
an item**, not a creature, and the line says so in as many words: the
question that prompted this was whether a bearskin rug on the ground
(`0x423B2905`, ItemID `0x1E57`, at 4203,677,7) was being picked up as
something to walk at. Nothing in this file reads ground items - the only
item scan is `pack_items`, which sets `f.OnGround = 0` and then filters on
`is_held` - but "nothing reads them" is an argument, and a line in the log
naming the serial is an answer.

### The watch window

Same line, in a small gump that stays put, because the journal scrolls and
the question is about a state rather than a history. `WATCH_GUMP = True`,
`WATCH_ROWS = 4` detections, newest at the top in green. No buttons and
nothing waits on it; right-click to dismiss. It is only re-sent when its
contents change, because re-sending snaps it back to `WATCH_X`/`WATCH_Y`
and undoes dragging it somewhere useful. It is deliberately left on screen
when the run stops - the last thing it had hold of is the thing worth
reading, and the Stop button is exactly when you want it.

Every call is wrapped: a build without the gump builder logs the same line
and carries on.

## To check on the first run

0. Say `skip` while it is walking at something it cannot reach. It should
   answer within one pathfinder leg - 3 seconds - with `SKIP heard` in the
   journal and `Skipping...` over your head, and then leave the rune. If it
   does not, the next thing to read is the watch window: what it has hold of
   and where that thing is.
1. Banner `FillTameDeeds v2026-11-02.1`, and the watch window in the top
   left corner.
2. `N spot(s) in FillTameDeeds: ...`. If not found, read the folder list.
3. First kill: Magic Arrow, every time - never Energy Bolt.
4. A hill between you and something hostile: it should say "Moved to X,Y for a
   clear line to ..." and then kill it, not stand still casting.
5. Whether `IsHuman` and `IgnorePets` behave on this shard (both are new
   here).
