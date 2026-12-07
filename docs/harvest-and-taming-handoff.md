# Harvest runner & animal tamer — handoff

## 2026-11-06.1 - one call-out for the whole crew, and one that keeps quiet

### "Boys find me gold"

`find bronze` is self-only (`FIND_SELF_ONLY`) - heard by the character that
said it and by nobody else - so putting two gatherers onto one metal meant
two client windows and the same line typed twice. The crew form is said
once, by you, in global chat:

    <Public> Fred Kruger: Boys find me gold

and every gatherer that hears it with `FIND_ORE_ENABLED` on starts hunting
gold. `Boys find me all` clears it on all of them. Everything downstream is
the ordinary find - the probe, the mythril step-over, `FIND_MINUTES`, the
trace file.

**`FIND_CREW_CALLERS` IS FAIL-CLOSED**, and that is the one thing to
remember about it. Empty means **nobody**, which is the opposite of
`GREYSKULL_ALLOWED_CALLERS`, where empty means anyone. The difference is
what the command costs: the call-out is twenty seconds at a circle, while
this redirects the whole crew's mining for the next 45 minutes. The startup
banner says `Crew call "..." is DEAD` rather than letting an empty list look
alive.

**The name is read off the chat line**, because that is all there is: global
chat arrives with `System` in the Name field and the speaker inside the
text, so there is no Serial for `said_by_me` to check. Anyone who can get
the journal to print `Fred Kruger:` can therefore set a find, and what that
costs is 45 minutes of mining the wrong metal. That is why a name is enough
here, and why nothing that spends gold or moves an item will be wired to
it. Matching is on WHOLE WORDS, so `Fred Krugerson` does not pass while
`[UOA] Fred Kruger` does.

**The bare `find gold` stays self-only**, deliberately. `find` is an
ordinary word, and somebody saying "find gold on the second floor" in chat
would otherwise send the whole crew after gold.

### Two phrases, and why the order of the list must not matter

`"boys find me"` and `"boys find"` are both call-outs, and testing the short
one first against "boys find me gold" hands back `"me gold"` as the metal -
a find that refuses itself while complaining about the wrong thing.
`find_line_rest` sorts by length descending rather than trusting whoever
edits the list to keep it in order.

Which turned up a second case, caught by the test rather than in game:
"boys find me" with nothing after it fell *past* the long phrase (no
trailing space to match) to the short one, and came back with `"me"`. So
`find_line_rest` now answers three ways - `None` for "not a call-out", `""`
for "the words with no metal after them", and the metal otherwise - and
`is_find_line` turns that `""` into `None`.

**The two empty strings are different answers.** The one `find_line_rest`
returns means "nothing was named"; the one `is_find_line` returns means
"stop hunting". Conflating them is how a bare `find` would have cleared the
mode.

### The call-out declines itself during a find

`GREYSKULL_DURING_FIND = False`. A find is a budget aimed at one metal, and
answering the call spends a recall out of the route, the walk to the circle,
`GREYSKULL_HOLD_MS` standing still and a recall back.

**DECLINED, NOT QUEUED.** The flag is spent either way. Holding it until the
find ended would have the character wander off to the circle half an hour
after anyone asked, which is worse than a refusal - a summons nobody is
waiting for any more.

MrGatherer says so out loud:

    [c Sorry this is currently disabled as we are competing in the tournament

`GREYSKULL_BUSY_SAY` is empty on the other two copies **on purpose**: one
character answers for the house, or the channel gets the same refusal three
times. It is sent exactly as typed, channel prefix included, so the shard's
channel command lives in the string rather than in this file's assumptions.
Rate-limited to one per `GREYSKULL_BUSY_SAY_MS` (60s), because the trigger
is a phrase a human types - and it gets typed again when nothing seems to
happen.

**A test feeds that line back through `scan_journal`** as if the character
had heard itself say it, and checks that it fires no find, no call-out, no
skip, no move and no stuck. Nothing in the shipped wording does - but it is
a config string somebody will reword one day, and "the character answered
its own refusal" is not a bug anyone would go looking for.

### MrGatherer joins the chest top-up

`CHEST_TOPUP_ENABLED = True` there now, with
`GRANITE_CHEST_SERIAL = 0x400463FB` - **the same chest as Hanzo's, inferred
rather than recorded.** The evidence is `DROP_CHEST_SERIAL`: all three
copies already share `0x400CEF90` for ingots, so the house has one set of
chests and three sets of keys, each character holding his own (MrGatherer's
ingot key is `0x405B2105` and his Stone Storage `0x4170F5D6`). If his
granite belongs somewhere else it is one config line - and a serial that is
not in reach says so and skips the plan rather than doing something
unintended.

### The deploy tool had kept the stale granite table, and `.9` reached nobody

Found while deploying this version, and it is the most important thing in
it. **`2026-11-05.9`'s granite fix was never running on any character.**

`STONE_TOPUP_ROWS` is UPPERCASE and top-level, so `deploy_harvest.py`
classified it as config, so each live copy's own value won - and the value
each one held was the `by: "name"` matching that `.9` replaced, Mythril
granite row and all. All three copies were deployed and reported clean:

    code identical to the repo : yes
    settings changed : none but SCRIPT_VERSION

Both statements were true. The fix lived *entirely* inside a name the tool
had decided not to touch, so there was no code to differ and no setting to
change. **The tool's own verification cannot catch this by construction**:
what it checks is that every live setting survived the deploy, which is
precisely the behaviour that was wrong.

#### What decides who owns a name

The question to ask is what the name *answers*:

* **"Which graphic and hue IS agapite granite?"** is the same on every
  character. The repo owns it.
* **"Which serial is his key?", "which runes are on his route?", "does he do
  this job at all?"** are properties of a character. The live copy owns it.

`ALWAYS_FROM_REPO` now holds `SCRIPT_VERSION`, `INGOT_TOPUP_ROWS` and
`STONE_TOPUP_ROWS`.

#### And a backstop for the next one

A whitelist only works while somebody remembers to ask the question, so the
tool now also compares **structure**: a carried-over table whose rows carry
different KEYS from the repo's is not a setting with another value, it is
last version's table. The deploy is refused, the report names the table and
both key sets, and `--accept-shape-change` is there for when the live copy
really is right.

Shapes are read **off the syntax, not the value**. The first cut called
`ast.literal_eval` and asked the result for its keys, which quietly gave up
on much of the file - `VENDORS` carries `"window_ms": 30 * 60 * 1000`, and
`literal_eval` refuses arithmetic, so the whole table answered "no structure
to judge" and was never checked. Keys are string constants whatever the
values do.

#### `tests/test_deploy_harvest.py` is new, and there was nothing before

Six end-to-end tests against the real tool and a real file on disk: a
character's settings survive, the version always comes from the repo, **a
stale granite table is replaced rather than kept** (the bug above, reproduced
from Hanzo's actual file), the two identity tables are repo-owned while seven
named per-character settings are not, a shape change refuses the deploy and
`--accept-shape-change` overrides it, and a setting this version dropped
refuses the deploy.

### 13 of 14 mutants caught

The survivor is equivalent and worth writing down rather than papering over:
removing `greyskull_say_busy`'s own empty-line check changes nothing a caller
can observe, because `say_in_game` refuses an empty line too. The guard that
does the work is the one at the bottom, and
`test_nothing_is_ever_said_from_an_empty_setting` pins that one.

The other thirteen: an empty allowlist meaning anyone, a loose substring in
place of whole words, shortest-phrase-first, the bare call-out treated as a
command, an empty remainder clearing the find, the crew path skipping the
allowlist, the bare `find` becoming a crew command, `FIND_CREW_ENABLED`
ignored, the call-out answered during a find, declined-but-queued, the
refusal unthrottled, a cooldown that never lets go, and the refusal branch
removed outright.

## 2026-11-05.9 - granite is told apart by HUE, never by name

`.8` shipped the granite rows matching on the stack's own name. That was
wrong, and the Item Inspector shows why in three lines:

    22751 High Quality Granite
    Weight: 22751 Stones
    Dull Copper

**Every granite stack is called "<amount> high quality granite"** whatever
the metal is. The metal is on the THIRD line of the tooltip and nowhere in
the Name. A name match would therefore have claimed every stack of every
metal for the one row called "High Quality Granite", and the other eight
would never have matched anything at all - the same shape as the Mythril
Ingots bug, where an ingot stack is called "<amount> ingots" and names no
metal either.

The nine hues, read off the live stacks one at a time on 2026-11-05, are
**identical to ORE_HUES** - this shard hues granite exactly as it hues ore:

| | hue | | hue |
|---|---|---|---|
| High Quality (plain) | `0x0000` | Gold / "Golden" | `0x08A5` |
| Dull Copper | `0x0973` | Agapite | `0x0979` |
| Shadow / "Shadow Iron" | `0x0966` | Verite | `0x089F` |
| Copper | `0x096D` | Valorite | `0x08AB` |
| Bronze | `0x0972` | | |

**There is no mythril stone on this shard** - "Mythril stone will not be
mined until or if it's implemented, as the ingots work, but the stone does
not for it" - so button 10 is not a disabled row, it is not a row.

### resource_order_runner.py already knew all of this

Worth saying plainly, because it was nearly duplicated badly: that script has
had `GRANITE_HUES` with these same nine values since 2026-08-18, plus the
whole `HUE_FAMILIES` import that writes them into RESOURCES and DISARMS the
"High Quality Granite" entry when a hue is missing. Its comment describes the
exact failure above, found the hard way: "A Valorite stack was then offered
to fill a High Quality order, the server refused it, and the deed sat at
0/429."

Checked against the live module rather than assumed - all nine resolve
correctly over there today.

### So the two scripts are now pinned to each other

`test_the_two_scripts_agree_on_what_each_resource_is` reads
`resource_order_runner.py`'s **source** (its RESOURCES table is rewritten at
import time by the hue-family loop, so the literal tables are what a human
actually edits) and checks every row this script stocks:

1. the name is one the order book asks for;
2. the graphic and hue match what the order runner identifies it by;
3. it is not one the order runner has marked unmatchable.

Razor Enhanced has no imports, so the two tables can only ever be kept in
step by a test. A disagreement is silent on both sides - the gatherer fills
the chest and the order runner reports no stock - which is the worst kind.

6 of 6 mutants caught: a hue one digit out, a name the book does not know, a
gem graphic wrong, two granites sharing a hue, and granite reverting to a
name match.

## 2026-11-05.8 - topping the stock chests up from the keys

The keys hold the harvest; the CHESTS are what `resource_order_runner.py`
fills orders out of. 200,000 iron in a key does nothing for an order if the
chest is empty. So after every trip home, and at startup if a chest is
already in reach, each chest is brought back up to `CHEST_TOPUP_TARGET`
(120000) of every resource it is meant to stock.

**On for Hattori Hanzo only.** `CHEST_TOPUP_ENABLED = False` everywhere else,
and the wood storage is not wired up at all yet - it needs a different
character to test on.

### The button map, and how it was settled

Button ids are **column-major**: all the way down the left column, then all
the way down the right. Confirmed by the live Stone Storage dump of
2026-09-18 (1 Plain .. 5 Bronze on the left, 6 Gold .. 10 Mythril on the
right) and applied to the Ingot Storage's ten left rows and nine right rows:

| | 1-10 (left) | 11-19 (right) |
|---|---|---|
| Ingot key | Iron, Dull, Shadow, Copper, Bronze, Gold, Agapite, Verite, Valorite, Mythril | Blue Diamond, Dark Sapphire, Ecru Citrine, Fire Ruby, Perfect Emerald, Turquoise, Obsidian, Crystalline Blackrock, A Small Piece of Blackrock |
| Stone Storage | Plain, Dull, Shadow, Copper, Bronze, Gold, Agapite, Verite, Valorite, Mythril | - |

**The recorded macro corroborates it exactly.** It pressed 1-16 and 19, and
the two it skipped are **17 Obsidian** and **18 Crystalline Blackrock** -
neither of which appears in `resource_order_runner.py`'s 79-name RESOURCES
table. That is a content check, not a positional guess, and it is why the
map can be trusted without a second dump.

Not listed, so there is no button to press by accident: 17, 18 and 19.
Mythril is listed but `"enabled": False` on both keys - "i dont have him
setup for it right now" - so switching it on is one word rather than a button
number to work out again.

### What the recordings could not give us

* **The pile serials are one-shot.** Every press mints a new item, so
  `Items.Move(0x411BCAEE, ...)` cannot be replayed. The pile is found by
  diffing this row's graphic on the floor and in the pack either side of the
  press.
* **60000 ingots is ~6000 stones**, so it lands on the GROUND. If it is light
  enough it goes to the pack instead - and there it **merges with a stack
  already held**, minting no new serial at all. `KEEP_INGOTS` deliberately
  leaves iron in the pack, so for iron that is the normal case, not a corner.
  A merge is seen as an Amount that grew, and only the grown part is moved.
* **The recorded `Items.Move(..., 1)` moves one ingot.** `-1` is used here,
  as everywhere else in this file.
* **One press is 60000, so 120k is TWO presses.** Both recordings pressed
  each button once.

### The two guards that matter

**The Withdrawal Amount is read, never written.** It is plain `text` on that
window, not a `textentry` - a press carrying text is what dropped Sandmaker -
and 60000 is the resting value other things depend on, with `Sandmaker.py`
needing the Stone Storage on **1**. So the press count is worked out from
what the window says, and an amount that is not `CHEST_TOPUP_EXPECT_AMOUNT`
stops the pass rather than withdrawing 120000 one at a time. No Add button is
ever sent.

**A row that does not count is switched off for the run.** (Granite was the
worry here and is settled - see `.9` above, which replaced the name match
with the confirmed hues. The guard stays, and is what would have caught it.)
A row whose name, graphic or hue is
wrong reads 0 in the chest for ever and would be withdrawn again on every
trip home until the key was empty. So the FIRST press of a row has to be seen
landing in the chest census before a second is spent; if it is not, the row
says what the stack really was - graphic, hue and name - and stops. **That
log line is how the granite names get confirmed**, and it is the first thing
to read after the first run.

### `Contains` is a snapshot, and that caused a real bug

Caught by the test's fake chest, not in game. Every decision - what is short,
how many presses - is made from the chest census, and `Contains` is stale the
moment anything moves. `dropoff()` sweeps the pack into the chest and THEN
calls the top-up, so on a plain read the new stock is invisible and the pass
withdraws a surplus 60000 of everything, every trip. The planning read and
the verification read are both `force=True`; the between-rows re-read is too,
but only happens when the previous row actually moved something.

11 of 11 mutants caught, including the bug above and the early-return one.

### Still open

* `GRANITE_CHEST_SERIAL` is `0x400463FB` on Hanzo and `0` elsewhere.
* Wood: not wired up, needs another character.
* ~~Whether "Plain" really is "High Quality Granite"~~ - yes, and it is
  hue `0x0000`. Settled in `.9`.

## 2026-11-05.7 - every smelt is a store, granite included

**The report.** "On the storage of ingots and stone, when ingots are smelted
and eventually stored, we need to make sure we're storing the granite as
frequently."

`unload_in_place()` was:

```python
smelt()
if pack_has_room(threshold):
    return True            # <- almost always taken
refill_keys(on_player_only=True)
return pack_has_room(threshold)
```

Ore becomes ingots and the pack gets much lighter, so that early return fires
on nearly every cycle and **the keys were never offered**. Granite is what
made it visible, because a smelt does nothing for granite - it just sits there
until some later cycle where smelting alone is not enough - but the ingots
were being left behind on exactly the same cycles.

The early return is gone. `refill_keys(on_player_only=True)` now runs after
every smelt, and the single remaining `pack_has_room` is the return value,
after the keys have had their turn. It is not expensive: `refill_keys` answers
immediately when `any_key_has_work()` is False, so a pack with nothing
key-backed in it costs one list walk and no clicks.

`STONE_STORAGE_ENABLED` is already `True` on both miners and `False` on Mystic
Gatherer, who has no granite - that part was right.

Three existing assertions counted `pack_has_room` calls and had to be
re-pointed at the ORDERING instead, which is what they were really protecting:
the room check comes after the smelt AND after the keys. Counting calls would
now pass for a version that skipped the keys again. 5 of 5 mutants caught,
including the early return restored verbatim.

### Still to build: topping the chests up from the keys

Recordings received for the ingot key and the stone key (see
`project_storage_key_withdrawal_rules` in memory for the serials and the
rules). Not started - three things are still unknown:

1. **The ingot key's button -> metal map.** The recording uses buttons 1-16
   and 19, skipping 17 and 18, and nothing says which metal is which. The
   stone key was dumped on 2026-09-18 and its map is known (1 Plain .. 10
   Mythril, 21/22 amount, 23 Fill from backpack). Run
   `diag_storage_gump.py` against the ingot key.
2. **How the Withdrawal Amount is SET.** It is plain `text`, not a
   `textentry`, so it cannot be typed into directly - buttons 21/22 sit beside
   it on the stone key and what they do is unconfirmed. 60000 is the resting
   value; the Stone Storage is deliberately at **1** for `Sandmaker.py` and
   must be put back.
3. **The wood storage recording**, and which gems and other RO items to hold.

When it is built: at the start of a run and on every recall home, **except
during a find**, where the keys are only deposited into. 120k is a floor, so
at 60000 a press that is two presses from empty.

## 2026-11-05.6 - a smelt where it stands is not a new visit

**The report.** "When it smelts the ore it resets the find to finding ore 1/6
swings ... if it finds the resource it works fine, but then resets to the
finding 1/6 just after it smelts the ingots." Screenshotted: two `You smelt
the ore removing the impurities` lines, and straight after them

    [Harvest] FIND gold (hue 0x0088): up to 6 swing(s) at spot 3/23 to see
    if it has any.

on a spot already proved. That run got lucky - gold came back up on swing 1 -
but the user named the real cost themselves: "if it digs iron in 6 swings even
though the resource i want is there, it will skip it." A spot mined out on a
confirmed hit has nothing left to give, so the fresh probe gets six swings of
iron, records a miss, and with `proved` wiped too it RECALLS OFF A PROVED RUNE.

**Cause, and it was `.4`'s fix being too broad.** `.4` forgot the probe's
verdicts on every re-entry of `mine_sweep`. Both ways back come through that
same branch:

| what happened | did the character move? | should the probe ask again? |
|---|---|---|
| pack full -> `dropoff()` -> `goCurrent` | yes, recalled away and back | **yes** |
| pack full -> `unload_in_place()` | **no** - smelted where it stood | **no** |

From inside `mine_sweep` those are identical. `.4` treated both as a new
visit.

**Fix.** `_rune_visit` counts recalls, bumped in `arrived()` - the one
function every path out of a recall that actually travelled goes through.
`visit_changed(state)` compares the state's stamp against it, consuming the
answer, and the re-entry branch only forgets the verdicts when it says yes.
The freshly built state is stamped too, which matters more than it looks:
without that the very FIRST in-place smelt at a rune sees `None` against the
counter and re-probes, which is the common case and the one in the
screenshot. That was the only mutant to survive the first pass.

6 of 6 mutants caught, including the bug restored verbatim.

## 2026-11-05.5 - the find steps over the mythril runes

**The ask.** "If we do the find on Mr Gatherer or anyone who has mythril spots
defined, during the find it must not go to the mythril spots ... once we're
done with find it can go back and do a mythril run."

`FIND_SKIP_MYTHRIL = True`. During a find on the Mining job, `goNext` steps
straight over every rune in `MYTHRIL_WAYPOINTS`: no recall, no probe, no
swing. Nothing is disabled - `MYTHRIL_ENABLED` and the mythril timeouts are
untouched, and the next lap after the find ends works them exactly as before.

Why it is worth a feature. A mythril swing is ~8s against ~5s for rock, the
probe takes six of them, and MrGatherer has **26** mythril runes (143-168).
That is the worst rate on the route spent ruling out runes whose answer is
already known, out of a 45-minute budget.

`next_waypoint_index(job, index, total)` holds the wrap and the step-over as
one decision, which is the whole reason it is a function:

- **the wrap is not optional.** MrGatherer's block is the TAIL of the book, so
  the skip walks the index off the end and `routes[total]` is an IndexError.
- **bounded by the route length.** An all-mythril folder would otherwise spin
  inside `goNext` with nothing logged - the failure that looks like the script
  stopping. It says so once per find instead and works them normally.
- **1-based.** `MYTHRIL_WAYPOINTS` holds the N from `Mining waypoint N/M`, so
  the test pins rune 1 = waypoint 1, not waypoint 0.

`goCurrent` is deliberately left alone: a find that started while standing on
a mythril rune lets the probe settle that one rather than abandoning a
pack-full trip home.

9 of 9 mutants caught, the unbounded skip as a hang.

**Mystic Gatherer gets everything except find mode**, by the user's call:
`FIND_ORE_ENABLED = False` there because he is a lumberjack only. Find has no
wood equivalent yet; that is the open door if it is ever wanted.

**All three live copies went to `2026-11-06.1`**, deployed with the new
`tools/deploy_harvest.py` (see CLAUDE.md) - code identical to the repo, no
setting lost, nothing changed but `SCRIPT_VERSION`. `IBW_ENABLED = False` on
all three: the perk machinery has still never run in the field. The idle
`main` copy is untouched and remains 27 functions behind.

## 2026-11-05.4 - the verdict was outliving the visit

**Reported:** *"He did fail and continued to mine normally before the skip at
the end of the logging file."* Right, and the trace named the rune.

Three visits to waypoint 57 in one 44-minute run:

| time | state | probe |
|---|---|---|
| 17:31 | fresh ("Mining area: 18 spot(s)...") | probed, six swings of iron, recalled |
| 17:42 | fresh | probed, **verite on swing 1**, worked the spot until the pack filled |
| 18:06 | **reused - no "Mining area:" line** | **none at all** |

The second visit is the one that did it. `mine_sweep` returns `"full"`
**without** calling `end_sweep` - deliberately, so the area can be resumed
after the trip home - so `origin` stayed set, the state was never rebuilt, and
the hit recorded at 17:42 short-circuited the probe on every visit afterwards.
Two minutes of ordinary iron and shadow iron before the word was said.

**This is the original report, not a new fault.** The per-RUNE verdict that
the per-spot map replaced had exactly the same hole: from the second lap
onwards the mode stopped asking anything and replayed the first lap's answers.
"Sometimes it will just go back to normal operation" was that, every time.

`forget_find_verdicts(state)` drops `judged` and `proved`, and is called from
**both** places a visit can begin - `end_sweep`, and the re-entry branch in
`mine_sweep` that the pack-full trip home comes back through. One alone is not
enough, which is why it is its own function with its own test; a mutation
removing either call is caught.

`dead` is deliberately NOT cleared. Ground with no rock on it stays that way;
a bank refills, and that is the difference between the two.

5 of 5 mutants caught.

### Deployment

(Superseded by `.6` above: this fix was too broad and an in-place smelt was
being read as a new visit.) Hanzo is on `2026-11-05.4` - all of it, with
**`IBW_ENABLED = False`** on that
copy so the perk machinery is inert and nothing but the find changes between
runs. Flip it to True when the find is settled. MrGatherer and Mystic Gatherer
are still on `2026-10-30.4`.

## 2026-11-05.2/.3 - Infinite Backpack Weight, and mythril found its voice

### The perk

Read ONCE a run, at startup, before anything else has a window open. The
machinery is ported from `omnirunecraft.py`, which had already paid for it:
`[perks` used to broadcast to the journal and the shard made it a **gump** on
2026-09-08, and that file records the week every read came back empty while a
real perk was live.

So the window is found **by content** - first line contains "active perks" -
and `PERKS_GUMP_ID` is a fast first guess only. Rows are read by anchoring on
the UTC stamp and walking **backwards** to the first line that is not a
duration, another stamp or a header, which survives a perk with no Time Left
cell (Infinite Backpack Weight is exactly that one) and a changed header count.

`None` and `{}` are kept apart: no window at all means retry, a window with
nothing in it means believe it.

**The label is matched whole and lowercased, never as a substring.** The same
window lists "Better Loot" and "Better Gameplay Rewards", and the test serves a
decoy called "Greater Infinite Backpack Weight" with an expiry ten hours out -
a `contains` test takes whichever it reaches first and lifts the weight limit
on a time belonging to a different perk.

### Written down

`<CHARACTERNAME>PERKS.TXT` beside the script - one folder holds every
character's copy, which is the same lesson the find trace taught. A readable
window always wins; the file is the fallback for the case the gump change
created, and it says "NOT active" in as many words rather than merely lacking
the line, because a half-written file reads identically otherwise.

### What it changes

While the perk is up, `pack_has_room()` skips the weight rules entirely - they
are answering a question that does not apply, and storing at 90% of a limit
nobody is enforcing is a trip to the forge for nothing.

**The hazard that shaped the replacement.** Weight is the only stop this script
has that cannot fail to read. The item count comes off the backpack's tooltip,
and an unloaded tooltip deliberately reads as "could not tell" rather than
"full". Remove the weight rule and leave only that, and a tooltip that does not
load means **no stop at all** - mining until the server refuses the ore, which
is then lost. So two rules replace it and neither touches the tooltip:

| | |
|---|---|
| `IBW_SMELT_AT_ORE = 200` | smelt and store every 200 ore held; `unload_in_place()` sends ingots and granite to their keys in the same pass |
| `IBW_SLOT_STOP = 120` | top-level items off `Player.Backpack.Contains`, the client's own child list. A backstop that should never fire |

**It lands before the perk lapses, not after.** `ibw_active()` is False inside
`IBW_LAND_MARGIN_MS` (2 minutes) of the expiry, so the ordinary weight rules
resume and the next check smelts and stores a pack that is about to be far too
heavy - while it can still be carried.

A time left over in memory with nobody having looked this run does not count as
a reading: Razor keeps a script loaded across a Reload, and that state outlives
a run.

### Mythril speaks now

Your screenshot: "You dig some mythril ore and put it in your backpack." This
file said for two months that a successful mythril swing is silent.

**It needed no new string.** `MINE_SUCCESS` already carries "You dig some", and
`dig_once` tests the mythril failure and depletion lines before it, so the new
line lands on "ok" exactly like iron.

**What it changes is find mode.** `_DIG_METAL` reads the metal's name straight
out of that line, so until now a mythril swing told the probe nothing: hunting
mythril leant entirely on the pack-hue fallback, and a mythril rune could never
rule itself out when hunting something else - it burned all six swings in
silence, every time. Both work off the journal now.

The weight-arriving fallback is kept. It costs one subtraction, it is the only
cover if the shard reverts, and this file has now been wrong about mythril's
silence in both directions.

### Deployment

Repo only, deliberately. Hanzo is held at `2026-11-05.1` so the find test
reads clean - a perk change in the middle of it would muddy the trace.

## 2026-11-05.1 — the find trace, and the order books waiting their turn

**Reported:** *"When I am using the find command, sometimes it will just go
back to normal operation."* Plus: say `skip` and it moves on and carries on
finding, so the command itself is landing.

Nothing here diagnoses that yet. What it does is make the next occurrence
answerable, and take one known interruption out of the way.

### Why the journal could not answer it

Three things are true at once: the journal scrolls, this script clears
Razor's buffer at startup, and `scan_journal` **consumes** what it reads. By
the time the behaviour is noticed, the line that explains it is gone and
there is nowhere to go back to.

So while a find is running, three streams go to a file:

| | |
|---|---|
| what the script said | every `log()` line, taken **before** the duplicate suppression — "the same thing, forty times" is the shape a stuck probe makes |
| what it was doing | every `phase()` breadcrumb; `probing for bronze` / `trip home to unload` / `probing for bronze` is a round trip a journal full of mining lines does not make obvious |
| what the server said | every journal line, marked `|`, taken in `scan_journal` before any trigger looks at it |

**Every line carries the character's position.** That is what turns a log
into a record of movement, which is what the report is actually about: a
probe that walked three spots reads as three positions and a jump, one that
never moved reads as one position repeated, and those are different faults
with different fixes.

    14:02:11 (1118,1464,-95) PHASE: probing for bronze
    14:02:12 (1118,1464,-95) | You dig some iron ore and put it in your backpack.
    14:02:18 (1122,1456,-95) FIND bronze: no bronze in 6 swing(s) - next rune.

`FIND_TRACE_FILE = "find_trace.txt"`, written beside that copy of the script
the way `BAD_SPOT_FILE` is.

**That last clause used to say "so the three characters keep their own", and
it was wrong.** `Misc.CurrentScriptDirectory()` answers the Razor **Scripts
root**, not the folder the running copy sits in, so Hanzo at
`…\Scripts\Hanzo\` and MrGatherer at `…\Scripts\MrGatherer\` both
resolved `…\razor\Scripts\find_trace.txt` — and `trace_start()` truncates.
The 2026-11-07 file has two characters interleaved in it line by line,
readable only because their coordinates differ, and whichever said `find`
second had already wiped the other's.

Since `2026-11-07.1`, `FIND_TRACE_PER_CHARACTER` (default on) puts the name in
the filename: `find_trace_HattoriHanzo.txt`. That is also what makes "which
character did that" answerable without reading positions.

`BAD_SPOT_FILE` shares one file for the same reason and is **left that way on
purpose**: an unreachable tile is a fact about the world, not about the
character, so all three learning from one list is the behaviour you want. The
trace is the opposite — it is a record of one character's run.

**One file, one find run.** Saying `find bronze` again replaces the last
one, so the file is always the run being asked about rather than a pile of
them. Opened and closed per line, because the whole point is to survive
whatever ends the find — the Stop button most of all.

And the line that answers the report directly: whatever ends the mode writes
`=== FIND ENDED: ... ===` as the last line, with the clock on it. The most
likely culprit is `FIND_MINUTES = 45` quietly expiring.

It is a diagnostic, so it may never be what ends a find. A write that fails
latches `_trace["broken"]`, says so **once**, and the run carries on — and
the latch is set *before* the log call, because `log()` is the function that
feeds the trace and without that ordering the failure path re-enters itself.

### The order books wait

`HOUSE_DEPOSITS` empties the Taming and Resource order books on every trip
home. During a find that is a detour in the middle of the one thing you
asked for. `deposits_on_hold()` holds them back while a find is running;
they go in on the first drop-off after it ends, which needs no bookkeeping
because the deposits are part of every drop-off anyway.

**Only the books.** The rest of the trip is untouched — the pack still has
to empty, and a find that cannot mine has ended.

**One consequence worth naming.** The comment above `file_bulk_orders()` said
the order books had already taken theirs, so what is left on `0x2258` is a
genuine bulk order deed. With the books held back that is no longer true, and
`0x2258` is the graphic a **taming order** uses as well. `BOD_EXCLUDE_TEXT`
is what keeps them out of the BOD book — it was described as a noise-reducer
and it is now load-bearing. If it is ever emptied, the filing is skipped for
that trip rather than risking the wrong book. (Moot on Hanzo and MrGatherer,
which have `BOD_ENABLED = False`.)

### The trace earned its keep immediately: the verdict was the wrong size

**Reported from the first run:** *"Once it was wandering in an area it stopped
doing 6 swings to detect ore — it appears it thinks just moving keeps the same
ore type when walking."*

It did, and `find_trace.txt` settled it in one pass. From a 17-minute find for
verite:

| rune | spot | yield |
|---|---|---|
| wp 31 | 1 at 5141,3836 | iron ×60, **verite ×58** |
| wp 31 | 12 at 5141,3844 | iron ×4, no verite |
| wp 74 | 1 at 660,3853 | iron ×36, **verite ×24** |
| wp 74 | 9 at 668,3845 | iron ×4, **shadow iron ×6** |

Eight tiles from confirmed verite, wp 74 was digging **shadow iron** — a
different non-iron metal inside the same "verite rune". So *"a rune carries
ONE metal besides iron"*, which this whole feature was built on and which the
config comment states as fact, **is not true at the spot level**.

One verdict per rune meant a confirmed rune was mined out across all fifteen
spots on the strength of the first one. From outside that is iron and shadow
iron coming up for minutes on end — indistinguishable from the mode having
switched itself off, which is exactly what was reported in the first place.

(The run itself was otherwise clean: 74 waypoints reached, **none** worked
without a probe, three confirmed, two of those ended on the server's own
"no metal here to mine". So the mode was not switching off — it was working
the wrong thing for two to three minutes at a time.)

### Judged per spot

`state["probed_for"]` (one metal for the area) becomes `state["judged"]`, a
spot index → `(metal, hit)` map, plus `state["proved"]`, the metal the rune
has been shown to carry *somewhere*. Every spot gets its own six swings,
whether it was reached by walking within the area or by recalling to it.

**A spot that misses is not a rune that misses.** Once any spot here has
turned the metal up, the rune carries it somewhere, so a miss walks to the
next spot. Until then a miss recalls onwards — six swings to leave a rune is
the whole mode, and ninety would not be.

A spot already judged is not re-judged, so the cost is one probe per spot
actually visited, not one per visit. The memo stores the *verdict*, not just
the fact of having one: a mutation that read every remembered spot back as a
hit survived until a test asked about a remembered **miss**.

### A silent indentation bug on the way

Re-indenting the probe's bail-out body one level to fit the new outer loop
left one block behind, and `if outcome in ("ok", "miss", "silent")` ended up
nested inside `if held < before:` — so swings would only have been counted
when ore left the pack mid-probe. It compiled, passed the undefined-name
check, and would have been a slow, baffling fault in game. Found by reading
the patched function rather than by trusting that it compiled.

7 of 7 mutants caught. Deployed to Hanzo, verified identical to the repo by
definition with no config key lost or changed.

### Still to do

- **Run another find and read the trace again.** It should now show
  six swings at every spot of a confirmed rune, and spots like wp 74
  spot 9 being left rather than mined out.
- The per-spot verdict is most of what wandering needed: a new
  position is now a new question, so moving around a rune can no
  longer inherit a stale answer.
- MrGatherer and Mystic Gatherer are still on `2026-10-30.4`.
- `FIND_MINUTES = 45` is the first suspect.
- Wandering during a find is the thing this was built to make safe, and it
  is NOT in yet — by your sequencing: trace first, confirm the find holds
  together, then let it move around a rune before recalling on.

### Where it is deployed

Patched into **Hanzo only**, at your direction. The patch is surgical — six
functions and two new config blocks — so every other value in that copy is
preserved by construction, and that was verified rather than assumed: no
config key lost, none changed, `SCRIPT_TAG = "Hanzo"` and
`BOD_ENABLED = False` intact. MrGatherer and Mystic Gatherer are still on
`2026-10-30.4`; the same patch dry-runs clean against both.

Current state is **2026-09-18** and lives in
[`docs/session-handoff-2026-09-18.md`](session-handoff-2026-09-18.md). Read that
first; this file is the older, deeper background it does not repeat.

`CLAUDE.md` carries the project conventions and the Razor Enhanced API gotchas
and loads automatically.

## What changed since this document was written (2026-08-06)

| | Then | Now |
|---|---|---|
| `harvest_runner.py` | 2026-08 | **`2026-10-30.1`**. Four copies: repo, `Hanzo\`, `MrGatherer\`, `Mystic Gatherer\`. Code bodies IDENTICAL — every remaining difference is config (serials, enabled flags, `MYTHRIL_*`, `FIND_ORE_ENABLED`), so a feature is patched into all four with the same anchors rather than copied |
| `TameAndFill.py` | tamer only | **`2026-09-04.1`** — `Leatherman.py` merged in, kills and butchers when there is nothing to tame |
| `Leatherman.py` | did not exist | **`2026-09-04.1`**, superseded by the merge, kept until it is confirmed |

### The three things to know before touching either script

**1. Runtime state belongs BELOW the `# HELPERS` seam.** The config half is
carried forward from each live copy and the code half is replaced wholesale, so
a name the code uses that is declared above the seam **never travels**.
`_move_pending` was declared above it, and the `move` command therefore raised
`NameError` in every live copy from the day it shipped while testing perfectly
in the repo. Fourteen other pieces of state were in the same position. A test
now asserts no private name sits above the seam; `tools/check_undefined_names.py`
is the other half of that guard and must be run over **every copy** after a
splice.

**2. Guards that run between calls cannot catch a stall inside one.** The
waypoint cap is checked between `task()` calls, the spot cap between swings, the
idle clock at the top of a sweep — and a character sat on one tile for over an
hour with all of them armed. The stall watchdog runs from `interruptible_pause`,
which nearly every wait goes through, and is the only guard that keeps ticking
while another is stuck. It is **untested**; the phase name it prints when it
fires is the evidence to catch.

**3. A corpse's serial has nothing to do with the mobile's.** Confirmed from a
live recording — the cow was `0x004556D6`, its corpse `0x43EC7D6D`. Leatherman
filed the creature's serial as the corpse to look for and matched none, ever.
And `noshow=True` on a target cursor hides it from the client, so a cursor the
server refuses sits there invisibly eating every subsequent click. Both are
fixed; both are the kind of thing that reads as "the script does nothing".

### Commands the harvest runner now answers

| Word | Effect |
|---|---|
| `skip` | abandon this rune, recall onwards |
| `move` | leave this spot, take the next one in the area |
| `stuck` | **write this spot off** so the route never returns to it |

All three are matched on the whole spoken line, self-only. `stuck` is honoured
mid-walk; worst case between saying it and acting is one pathfinding leg,
because `PathFinding.Go` blocks and no Python runs while it does.

---

Everything below is from **2026-08-06** and has not been revised. The layout
facts, gump maps and hard-won API notes still hold; the version numbers and
"what is open" sections do not.

---

## 1. Where everything lives

There are **two separate Razor installs**, and scripts are split across them.
This has already bitten once: a fix was made in the repo, the user asked "was
that my `TameAndFill.py`?", and the answer was no — the tester had been running
the unfixed copy for days.

| Install | Deployed scripts |
|---|---|
| `E:\uoclients\RazorEnhanced\Scripts\` | `TameAndFill.py`, `resource_order_runner.py`, `COVFarm.py`, most `diag_*.py` |
| `E:\uoclients\UOAlive_Package\razor\Scripts\` | `harvest_runner.py`, `diag_ar_gump.py`, `diag_vendors.py` |
| `E:\uoclients\UOAlive_Package\razor\Scripts\Mystic Gatherer\` | `harvest_runner.py`, `diag_bods.py` |

Repo is `G:\programming projects\Razor Enhanced Scripts\`.

**The `diag_*.py` diagnostics are no longer in the repo** (removed
2026-08-06 to keep it to the scripts people actually run). They still exist
in the live Razor folders above, and every version of them is recoverable
from git history — `git log --diff-filter=D --name-only` finds them.

**Always check drift before claiming a fix is live:**

```bash
diff --strip-trailing-cr Scripts/harvest_runner.py \
  "E:/uoclients/UOAlive_Package/razor/Scripts/Mystic Gatherer/harvest_runner.py"
```

Deployed copies use **CRLF**; the repo uses LF, so always pass
`--strip-trailing-cr` or the whole file reads as changed.

### Sync status at handoff

| Repo file | Deployed | Drift |
|---|---|---|
| `TameAndFill.py` | `RazorEnhanced\TameAndFill.py` | **in sync** (synced 2026-08-06, `.bak-before-zombie-fix` kept) |
| `resource_order_runner.py` | `RazorEnhanced\` | in sync |
| `diag_bods.py` | `Mystic Gatherer\` | in sync |
| `harvest_runner.py` | `Mystic Gatherer\` | **repo is now AHEAD — live lacks the §2c/§2d fixes.** Also `WOOD_STORAGE_SERIAL`, which is per character and correct (§2e) |
| `harvest_runner.py` | `razor\Scripts\` | **repo is now AHEAD — live lacks the §2c/§2d fixes** |

As of 2026-08-06 the two deployed copies are identical to each other except for
`WOOD_STORAGE_SERIAL`. The `Mystic Gatherer` copy no longer has Lumberjacking
disabled — `CLAUDE.md` still says it does, which is now stale.

---

## 2. Live config — MERGED 2026-08-06

**Done.** The repo copy now carries everything below, with §2c and §2d fixed.
The sections are kept because they record *why* the config looks as it does.

**The deployed copies still carry the two bugs** — the merge went live → repo
only, which is the direction `CLAUDE.md` mandates. Deploying repo → live is a
separate, deliberate step and has not been taken. Until it is, the deployed
carpenter rune is still dead and still duplicated.

The user hand-edits the deployed `harvest_runner.py`. Both deployed copies carry
config the repo does **not**, and one contains a bug. **Pull these into the repo
before doing anything else, or the next sync will destroy them.**

### 2a. A confirmed Carpenter NPC the repo lacks

```python
# Inspected: name "Mallory", tooltip "Carpenter" / "Quest Giver".
{
    "enabled": True,
    "label":   "Carpenter",
    "folder":  ['BOD'],
    "point":   'carpenter',          # rune at 1479, 1790
    "names":   ["Carpenter"],
    "context": ["Bulk Order Info"],  # note: no "Talk" fallback
    "gump":    None,                 # note: opens NO gump
},
```

Two things worth keeping: the context list is `["Bulk Order Info"]` only, and
`gump` is `None` — so this NPC does **not** open a bulk order window, unlike the
smith and scribe. Verify that is intentional before "fixing" it.

### 2b. New runes, enabled live

```python
{"enabled": True, "label": "Tailor rune",    "point": 'Tailor',    "who": ["tailor"]},
{"enabled": True, "label": "Tinker rune",    "point": 'tinker',    "who": ["tinker"]},     # 1434, 1659
{"enabled": True, "label": "Carpenter rune", "point": 'carpenter', "who": ["Carpenter"]},  # BUG
```

### 2c. BUG in the live config — `"who": ["Carpenter"]`

`BOD_PROFESSIONS` keys are **lowercase**: `blacksmith, carpenter, scribe,
tailor, tinker`. The live entry uses `"Carpenter"` with a capital C, so
`expand_bod_locations()` will log *"lists unknown profession 'Carpenter'"* and
that location will do nothing. Fix to `["carpenter"]`.

Either fix the lookup to be case-insensitive, or fix the config — but do one.

**Fixed in the repo** — the `BOD_LOCATIONS` entry now reads `["carpenter"]`.
Reproduced first, to be sure the diagnosis was right: with the live entry
restored, `expand_bod_locations()` logs

```
BOD location Carpenter rune lists unknown profession 'Carpenter'.
Known: blacksmith, carpenter, scribe, tailor, tinker
```

and yields **zero** entries for that rune. The lookup was left case-sensitive;
only the config was changed, per the "do one" note above.

### 2d. Duplicate carpenter

Carpenter now appears **twice**: once as a `VENDORS` entry (2a) and once as a
`BOD_LOCATIONS` entry (2b). Both point at rune `carpenter`. They will be grouped
into one stop by `vendor_stops()` so the travel is not doubled, but the NPC will
be asked twice per round. Decide which one to keep — the `VENDORS` entry is the
one with inspected data.

**Resolved in the repo: the `VENDORS` entry won.** The `BOD_LOCATIONS`
"Carpenter rune" entry is kept but `"enabled": False`, per the convention of
parking config rather than deleting it, and its casing is already corrected so
it works if flipped on.

**The two bugs were interlocked, which matters.** The capital-C bug was *masking*
the duplicate: because `"Carpenter"` resolved to nothing, the rune produced no
vendor entry, so Mallory was only ever asked once. Fixing the casing **alone**
would have activated the duplicate and started asking Mallory twice per round
against a single 3-per-6-hours budget — turning a dead stop into a wasted one.
They had to be fixed together.

Verified after the merge, by running the real `all_vendors()` / `vendor_stops()`:
no unknown-profession log, carpenter appears exactly once, and no stop asks one
profession twice. Six stops, one travel each.

### 2f. Open question on the carpenter — needs an in-game check

The merged `VENDORS` entry keeps the live `"gump": None`, meaning the carpenter
opens no window at all. That is **not verified**, and it is the asymmetric one:

- If `None` is wrong, `answer_vendor_gump()` returns `True` without answering,
  so the round is logged as **"collected"** when nothing was collected — and the
  window is left open for the next vendor to trip over, since `gump_ids()`
  returns `[]` so `clear_stale_gumps()` has nothing to close.
- If a gump list is wrong, the script merely waits, logs loudly, and retries.

So the failure mode of `None` is silent and the failure mode of a list is noisy.
Confirm with the Enhanced Gump Inspector on Mallory: if a bulk order window does
open, change it to `[(0x9BADE6EA, 1), (0xBE0DAD1E, 1)]`.

### 2e. `WOOD_STORAGE_SERIAL` differs per character

- repo: `0x4290200A`
- `Mystic Gatherer`: `0x4247B87B`

This is **correct** — each character carries their own wood storage. Do not
"unify" it. Better fix: make it auto-detect by graphic the way the Bulk Order
Book already does (`BOD_BOOK_SERIAL = 0` + `BOD_BOOK_ID`), which removes the
per-character edit entirely. **Not yet done.**

---

## 3. `harvest_runner.py` — mining + lumberjacking

Merged from two Cral scripts (mining, lumberjacking) that the user had modified.
2995 lines. Runs both jobs from one script.

### Structure

- `JOBS` — a job is a runebook folder + a task (`"mine"` / `"lumber"`).
- `run_job(job, resume=False)` works a job's **entire rune route**; unloading
  happens *inside* it, so a trip home does not end the job.
- `JOB_ROTATION = "route"` — hand over only when the whole route is done.
- `vendor_stops()` groups vendors by rune so a location is travelled to **once**.
- `BOD_PROFESSIONS` × `BOD_LOCATIONS` expands into vendor entries; `"who": "*"`
  means "ask whoever is at this rune", absent professions skipped quietly.
- Per-vendor request budgets so the 30-minute round does not hammer NPCs that
  refresh every 6 hours.

### Confirmed shard facts (do not re-derive)

**Account runebook `[ar`** — gump `0xc395adb4`, server-side paging:

| Button | Action |
|---|---|
| `504` | next page |
| `503` | previous page |
| `5` | back to root |
| `0` | close (what a right-click sends — never send it) |

Nine entries per page, `Page X/Y` in the last text line. Entry buttons start at
`10`. A **rune is followed by a coordinate line; a folder is not** — that is the
discriminator. Full protocol in `docs/account-runebook-gump.md`.

**Vendors** — the title is in the **tooltip**, not the name:

| NPC | Name | Tooltip | Rune | Coords |
|---|---|---|---|---|
| Resource Gatherer | `Davin the Resource Gatherer` | *(none)* | `RO` / `RO` | 1413, 1720 |
| Animal Trainer | `Sherri` | `Animal Trainer`, `Quest Giver` | `BOD` / `tameinscribe` | 1481, 1789 |
| Scribe | `Edie` | `Scribe` | `BOD` / `tameinscribe` | 1477, 1792 |
| Blacksmith | `Cara` (0x00099CA5) | `Blacksmith` | `BOD` / `Blacksmith` | 1417, 1549 |
| Carpenter | `Mallory` | `Carpenter`, `Quest Giver` | `BOD` / `carpenter` | 1479, 1790 |

`BOD` folder runes seen in `[ar`: `Tailor` (1470, 1688), `Blacksmith`
(1418, 1548), `tameinscribe` (1479, 1790), plus `tinker` (1434, 1659) and
`carpenter` added live.

**Bulk order gumps** — small `0x9BADE6EA`, large `0xBE0DAD1E`, both button `1`.
That is why `gump` is a *list*.

**Rate limits (Beyond Sosaria)** — 3 orders per profession per 360 min;
resource gatherer 1 per 30 min. The NPC states the wait
(`An offer may be available in about N minutes`) and `parse_reported_wait()`
believes it in preference to the hardcoded default.

**Order books** — taming `0x4057CC3A`, resource `0x404AC332`. Emptied with the
same `Refill from stock` context entry every key uses; both open gump
`0x06ABCE12`. **No amount is ever sent** — the recorded macro ended with
`SendAdvancedAction(..., ["100"])` but that field is for *withdrawing*.

**Bulk Order Book** — graphic `0x2259`, auto-detected in the pack. Deeds are
graphic `0x2258` — **the same graphic as "A Taming Order"**, so filing runs after
`HOUSE_DEPOSITS` has taken the taming/resource orders out.

**Wood storage** — graphic `0x1BD9` hue `0x0058`. A carried one empties on the
spot with no trip home.

**Lumberjacking** — server `MaxRange` is **2 tiles**, so a rune must land within
2 of a tree. Success line on this shard is
`You chop some ordinary logs and put them into your backpack.`

### Diagnostics

- `DIAGNOSTIC_MODE = True` in `harvest_runner.py` — walks every job's whole
  route, one swing per rune, prints what the server replied, writes
  `%TEMP%\harvest_diag.txt`. **Set back to `False` after.**
- `diag_bods.py` — travels every BOD stop, lists NPCs with titles and distances,
  reports which gump opened. `ANSWER_GUMP = False` costs nothing from the
  3-per-6-hours budget.
- `diag_ar_gump.py`, `diag_vendors.py`, `diag_journal.py`.

---

## 4. `TameAndFill.py` (deployed as `TameAndFill.py`)

Reads taming order deeds in the pack, hunts **only** those species, tames them,
puts each in its deed.

### The zombie bug — fixed 2026-08-06, verify it holds

Reported: hunting boars, the script targeted **zombies**. Root cause was mine —
the ServUO extractor's regex `Body\s*=\s*([^;]+);` also matched a **comparison**:

```csharp
return (Body == 0xCF ? 3 : 0);     // Sheep.cs
```

so body `3` — **the zombie** — was recorded as a sheep body. Two entries were
corrupted; both fixed:

| Species | Was | Now |
|---|---|---|
| sheep | `[0x3, 0xCF, 0xDF]` | `[0xCF, 0xDF]` |
| wild tiger | `[0x4E7]` | `[0x4E6, 0x4E7]` (a ternary in `base(...)` hid one) |

**The structural fix matters more than the data fix.** Body values are now a
*pre-filter only* — `identify()` reads the creature's **name** and requires it to
match the species before targeting anything, and refuses when the name will not
load (`REQUIRE_NAME_MATCH = True`). Plus a `NEVER_TAME_WORDS` backstop.

If regenerating the catalogue, use `(?<![=!<>])=(?!=)` and sanity-check: no
undeclared shared bodies, nothing below ~`0x10`.

### "It ignores cats and chickens" — UNREPRODUCED, 2026-08-06

Reported, then withdrawn ("mine seems to be working fine as is right now").
`diag_tame_candidates.py` dumps taken beside a cat and a chicken show the path
is **healthy**, so there is nothing outstanding here:

| Checked | Result |
|---|---|
| Bodies | cat `0xC9`, chicken `0xD0` — **match the catalogue** |
| Deeds | `A Taming Order -> cat [0/30]`, `-> chicken [0/40]` — both parse |
| Ignore list | hiding nothing |
| Skill / followers | 148.0, 0/5 |
| Verdict | **"WOULD BE TAMED. Nothing in the config blocks this one."** |

Do not go looking for a body-value fix here — the bodies were verified correct
in game. If it recurs, section 5 of the diagnostic is the next cut: it runs the
real `Mobiles.Filter` with `Bodies` set, which is the only structural difference
between the diagnostic and `find_candidates()`.

### `NEVER_TAME_WORDS` matches inside words — real, latent

The same dumps caught `Vela the sorceress -> IGNORED: matched 'orc'`, because
`is_never_tameable()` used a bare substring test and "orc" sits inside
"s-orc-eress". Fixed in `diag_tame_candidates.py` by anchoring only the START of
the word (`\borc` still blocks "orcish" and "orcs").

**`TameAndFill.py` / `TameAndFill.py` still carry the substring version.** Left
alone deliberately: the guard only ever runs on creatures already matching a
catalogue body, and no catalogue species name contains a NEVER word mid-word —
verified by script over all 112 — so the practical impact today is zero. Worth
folding in next time that file is opened for another reason.

### Deed format (from Item Inspector)

```
Name: A Taming Order   ItemID: 0x2258   Root Container: 0x41D40F58 (the backpack)
Level: 2Creature Type: KirinFilled: 24/60Gold: 100%Runics:
```

Two traps, both handled: **properties arrive concatenated** (`KirinFilled`), so
text is de-camelCased before matching; and **`RootContainer` reports the
backpack's item serial**, not `Player.Serial`, so `is_held()` accepts either and
walks the chain.

---

## 5. Testing

```bash
cd "G:\programming projects\Razor Enhanced Scripts"
python tests/test_harvest_runner.py      # 229 checks
python tests/test_tame_animals.py        #  68 checks
python tests/sim_harvest_runner.py       #  65 checks, -v for full log
```

All suites green at handoff, including the other tasks'
(`test_resource_order_runner.py`, `test_covfarm.py`,
`test_petcommandcenter2.py`, `test_extract_re_api.py`).

The suites for the `diag_*` scripts went with those scripts when the repo
was pruned on 2026-08-06.

Tests `exec` the **real script** with stub Razor globals, so there is no copied
logic to drift. `sim_harvest_runner.py` is a full-loop simulation — fake paged
runebook, a pack that fills, trees that run out — and runs the real `run_job()`
end to end. **It proved the job logic correct while the bug was elsewhere**,
which is exactly what it is for.

---

## 6. Open items

1. ~~Merge §2~~ — **done 2026-08-06.**
2. ~~Fix `"who": ["Carpenter"]`~~ — **done**, see §2c.
3. ~~Resolve the duplicate carpenter~~ — **done**, see §2d.
3a. **Deploy the merged repo copy back to the two live folders.** Not done —
   live still has both bugs. Diff first (`--strip-trailing-cr`); the only
   intended difference is `WOOD_STORAGE_SERIAL`, which is per character (§2e).
3b. **Confirm whether the carpenter opens a gump** (§2f) — the one merged value
   that is unverified, and the one whose wrong answer fails silently.
4. **Auto-detect `WOOD_STORAGE_SERIAL`** by graphic, as the BOD book already
   does — removes the last per-character edit.
5. **Unverified profession titles**: `tailor`, `tinker` are guesses;
   `carpenter` is now confirmed as `Mallory` / `Carpenter`. Mobile-Inspect the
   tailor (1470, 1688) and tinker (1434, 1659), or let `diag_bods.py` report.
6. **Never confirmed in-game**: the Greyskull → Arcane Circle path. `Arcane` is
   entry 10 on **root page 2**, so it was unreachable before paging was fixed.
7. **Other scripts may carry the same animal catalogue** — `resource_order_runner.py`
   and others were never checked for the stray `0x3`. Worth a grep.
8. **`mining_runner.py` is the superseded fallback.** Delete once
   `harvest_runner.py` is trusted; it still has the old, buggy vendor matching.
9. **Optional**: cross-check the 112-species catalogue against
    <https://uo.com/wiki/ultima-online-wiki/skills/animal-taming/tameable-creatures/>
    (user supplied). ServUO source is authoritative for a freeshard, but the
    wiki may catch a divergence.

---

## 7. How this project works best

The pattern that has actually found bugs, repeatedly:

1. The user reports a symptom in plain terms.
2. **Ask for the Razor inspector dump** — Enhanced Item / Mobile / Gump
   Inspector. Every real root cause this session came from one, and several of
   my confident hypotheses were wrong until the dump arrived.
3. Reproduce offline in the sim or a unit test.
4. Fix, add a regression test naming the symptom.
5. **Deploy and verify the deployed file**, not the repo one.

Guesses that were wrong and cost a round trip: "the deed step is broken" (it was
a leaked target cursor), "no axe" (it was an unbounded hostile filter), "the
route logic is broken" (the sim proved it correct; it was a pack-weight
hand-off). Ask for the dump early.
