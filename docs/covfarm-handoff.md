# COVFarm handoff

## 1.9.0 - the song, the eight lines, and not walking into walls

Three things, all asked for together and all about the same fight.

## Nether Blast fires along EIGHT lines, not at a point

> "The nether blast can only hit in 8 directions, like an old nintendo D pad
> that can only do 8 directions."

The blast goes out from the caster on one of eight headings - N, S, E, W and
the four diagonals. Anything not standing on the chosen line is not touched,
however close it is and however well the cast goes. So "five tiles away" was
never enough: of all the tiles five away, only **eight** can hit.

### The condition reads the same from either end

This is what makes it cheap, and it is worth saying because the first
instinct is to reason about where the caster is pointing. If the monster is
on one of our eight lines, then we are on one of its eight lines. Either way
the test is

    dx == 0         same column, so straight up or down
    dy == 0         same row, so straight left or right
    |dx| == |dy|    one of the four diagonals

so no facing has to be tracked and no spell direction has to be guessed.

### Distance is CHEBYSHEV, and that is not a detail

Five east and five south is **five** tiles away in UO, not seven. That is
exactly where this spell's diagonals put the character, so a Euclidean
measure would read every diagonal standoff as outside the 4-5 band and the
script would walk out of a perfectly good firing position. `distance_to`'s
own fallback still uses the hypotenuse - it is only reached when
`Player.DistanceTo` throws - but every decision about the band and the line
now goes through `chebyshev`.

### Both goals are chosen by ONE step

`best_step_offset` scores the nine options - eight headings and staying put -
in one place, in priority order:

1. inside the band, because outside it nothing can be cast at all;
2. on one of the eight lines, because inside the band but off the line the
   cast is mana spent on nothing;
3. out at `prefer`, when a caller wants a particular distance in the band;
4. not moving, so it settles instead of drifting.

**Correcting the two in turn is what would make the character shuffle for
ever**: a step that fixes the distance and ruins the line, then a step back
that fixes the line and ruins the distance. One scorer cannot do that to
itself.

`prefer` is what keeps `hold_distance` and `enforce_distance` different, and
they are different on purpose: `hold_distance` is happy anywhere in the band,
while `enforce_distance` parks at the far edge so there is a tile of slack
for the monster to eat before the floor is touched. Both behaviours are the
ones that were already there and already tested.

### It gives up after ALIGN_TIMEOUT_MS

Covetous has walls, so a tile that would be on the line is not always one
that can be stood on. A fight that never casts is worse than a cast that
misses: without the timeout the character would shuffle against a wall until
`FIGHT_TIMEOUT_MS` ran out. It says so once per fight when it happens.

**Per spell, not globally.** `"line": True` is on Nether Blast. Wildfire lays
a field - an area, not a line - so it has `"line": False` and is cast from
anywhere in the band. If it turns out to care, that is one word.

## Discordance, played when it spawns

> "I would like to discord the slasher when spawned, and then continue with
> normal operation."

Modelled on `FillTameDeeds.py`'s Peacemaking, which is confirmed working on
this shard, and that brought two facts with it:

* **Without an instrument the skill fails SILENTLY** - no message of any
  kind. So the pack is checked before the skill is ever used, or the script
  would play, wait, see nothing and report a plain failure for ever.
* **Two cursors are possible.** The server remembers which instrument you
  play and only asks "What instrument shall you play?" when that one is not
  in your pack, so the picker is answered if it appears and ignored when it
  does not.

**It never gates the kill.** Whatever the song answers - including never
working at all - the opener and the attack follow exactly as before. Up to
`DISCORD_ATTEMPTS` (3), then it gets on with the fight and says so.

### The message wording is UNCONFIRMED, and the script says so out loud

These are stock ServUO Discordance strings. The Peacemaking ones next door
were taken from source and then confirmed in game; these have not been. They
are matched as **case-insensitive fragments** rather than whole lines, so a
shard that words one differently still matches on the distinctive part.

And when nothing matches, the script **prints what the server actually said**
and names the setting to put it in. That turns a wrong guess into a one-run
fix instead of a song that silently never works. If the first run prints
that, paste the lines back.

## Not getting stuck against walls

> "Let's make sure we are not getting stuck against walls when engaging, I
> noticed he can pin us and we try to walk to a wall and get stuck."

**`Player.Run` answers True for a step the server then refuses.** That is the
whole bug. The monster pins the character against a wall, the correction says
"step away", away is into the wall, `Run` reports success, and the position
does not change - so the same blocked heading is chosen again every
`KITE_TICK_MS` for the rest of the fight, with the boss in melee range the
whole time.

So a step that did not move us is remembered and left out of the next choice,
which makes the scorer take its next best option - usually sliding **along**
the wall, which is how you get out from behind a pin.

* **No map data is needed.** The position either changed or it did not, and
  that is a more honest answer about this tile than any tile table would
  give.
* **Judged on the NEXT tick**, not straight after the step. The position
  comes back from the server, so reading it immediately would mark good steps
  as walls and the character would talk itself into standing still.
* **Remembered briefly** (`WALL_MEMORY_MS`, 1.5s). The monster moves, so the
  step we want changes with it, and a wall learned ten seconds ago may have
  nothing to do with where we are standing now.
* **Truly boxed in, it says so once** and casts from where it is. Flailing at
  a wall is not a correction, and this is the case that was invisible before.
* **Fleeing is wall-aware too.** It runs at 40% health, and a flee that
  spends its twenty seconds pushing into one wall is how a character dies.
* **Closing from out of range** goes through the same scorer, so it avoids
  known walls and lines up on the way in rather than arriving and shuffling.
* **Forgotten between fights** - last fight's walls were somewhere else.

## What the mutation runs found

**32 mutants over two harnesses: 29 of the 30 that still apply were caught,
and the two survivors are equivalent.** (One anchor went stale when the wall
work replaced the one-shot blocked-step logic it was aimed at; the wall
harness covers that ground properly.)

They split evenly between real gaps and redundancy worth writing down rather
than chasing:

**Real gaps, now closed:**

* `find_instrument` was only ever tested with a lute alone in the pack, so
  "take any item in the pack" passed. It is now tested against a pack with a
  chest and a stack of ingots in it.
* Giving up after `DISCORD_ATTEMPTS` was bounded by `discord_due`'s own
  count, so removing the `done` flag changed nothing observable - except the
  log line that says it gave up, which is what a person reads. That line is
  what the test now checks.
* `flee_from` was never driven against a wall. The first attempt at that test
  blocked due east, but with the monster due west, stepping away north-east
  gains the same six tiles - so the preferred step was never blocked and the
  memory never had to work. It now blocks the heading `best_flee_offset`
  actually reaches for first.
* Nothing checked that a fight starts with a clean slate. `fight()` is a
  ten-minute loop with no honest way to run it offline, so that one is
  checked from the source: the call either happens or it does not.

**Equivalent, and said rather than papered over:**

* "A step that worked is still held against us" could not be caught, because
  a heading is never *chosen* while it is remembered - so "clear it on
  success" was a line that could never run. The dead branch is gone and
  forgetting is `WALL_MEMORY_MS`'s job alone.
* "Staying put wins ties by list order" cannot be caught either way round.
  Ties fall to the first candidate AND the explicit tiebreak favours staying
  still, so either mechanism alone is enough. Staying put was moved to the
  END of the candidate list so the tiebreak is the one doing the work and a
  test can reach it; the list order is now redundant rather than load-bearing.
  That reorder paid for itself immediately: "standing still loses its
  tiebreak" had SURVIVED the first run and is caught now.

## One number that was hiding

`flee_from` had a bare `20.0` in it - the only timing value in the file that
was not in section 8, and the one that decides how long a cornered character
keeps trying to run. It is `FLEE_TIMEOUT_MS` now. The boxed-in flee test was
the thing that found it: `Misc.Pause` is a no-op offline, so the real clock
was the only bound on that loop and the suite sat there for twenty seconds,
twenty-two times over, on every mutation run. The suite is 15s now.

## Still open

* **Every Discordance message is unconfirmed.** The first run answers it.
* **`ALIGN_TIMEOUT_MS` is a guess at 4s.** If the log says it gave up on the
  line often, the camp spot may be somewhere the eight tiles cannot be
  reached, which is a `CAMP_POINT` question rather than a code one.
* **The live copy carries `MASTER_KEY_SERIAL = 0x4335A205`** and the repo
  ships `0` on purpose - with no serial the key is found by graphic and hue.
  Never blind-copy repo over live.
