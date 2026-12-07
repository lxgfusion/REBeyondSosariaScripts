# Resource order handoff

## `2026-11-26.2-gumped` — the forges are binned where they arrive

Reported: *"when it comes back to pull new finished deeds and put old ones
away, it's not throwing out the portable forges in the main backpack, we need
to make sure that happens or they pile up."*

Two faults, and the second is the one that would have kept biting.

**`trash_junk()` only ever ran at the top of a lap.** The rewards arrive at
the *Gatherer*, and a lap now makes a trip there for every pack of finished
orders — so a backlog lap collected several packs of forges and carried
every one of them through every remaining trip, the census and the fill
phase. It is called at the hand-in itself now, where the rewards land and
where the trash bag is already in the pack, so it costs no travel at all.

**One call bins 25.** `TRASH_MAX_PER_LAP = 25` is a per-CALL bound, and a
hand-in pays out an item per deed against `MAX_ORDERS_PER_RUN = 200`. Even
the one call it did make could not clear a single trip.

`trash_junk()` is **shared with the frozen fallback copy** and
`test_the_frozen_fallback_has_not_drifted` pins every shared definition
byte-identical, so the ceiling is not raised there. `bin_the_junk()` calls it
until it stops finding any: up to `TRASH_PASSES = 12` passes, 300 items a
stop, and it stops the moment a pass finds fewer than the ceiling — so an
ordinary lap with nothing to bin still costs exactly one pass. The real bound
is still `trash_junk`'s own: a move that will not go through stops it.

Three places call it now:

* **the hand-in**, once the deeds are across — *after* the growth report,
  never before it, because that measurement is what `HANDIN_EXPANSION` is set
  from and binning first would read as a hand-in that cost no slots;
* **the mid-hand-in full-pack trip**, as the FIRST and cheapest step, before
  the carried storage and well before any travel. On a hand-in that has paid
  out a forge per deed that is most of the missing room, and the log says
  which of the two freed it;
* **the top of the lap**, as before, for anything a bad lap left behind.

### Proved by mutation

9 breaks, all 9 named, 0 survived, 0 errored. One SURVIVED first time round
and it was a vacuous test of my own: "it bins before measuring the growth"
compared against the first `pack_item_count()` call, which is the BASELINE
taken before a deed changes hands, so it passed however early the binning was
moved. It looks for the assignment to `grew` now. Three more ERRORED on
`list.index` of a step the mutation removes — the same lesson as the last
two entries, and all three go through a sentinel.

**Not yet run in game.**


## `2026-11-26.1-gumped` — the lap in the order it was asked for, and the rough stones counted

Specified: *"fill all completed first / hand in and get new ones / come back
and store all powerscrolls, equipment and new deeds / do not pick up any more
deeds or try to fill more deeds when there are still deeds in the pack / in
the gump I would like it to count the amount of rough stones received, and the
count would reset naturally each time I stop or restart the script."*

Three of those five the lap already did. Two it did not, and they are the
same hole seen from two sides.

### Every batch is cashed now, the last one included

`clear_the_finished_orders()` looped *sweep → cash → come back* while the
book still listed more — but the **last** batch it handed back to the lap,
for the lap's own hand-in to carry at the end. So the fill phase ran with a
pack full of finished deeds, which is exactly what was not wanted. In the
ordinary case (the book running out before the pack does) that was EVERY lap
that found a finished order at all.

It now cashes every batch. The return leg is one function, `cash_and_return()`,
and it is the whole thing the owner listed:

    hand in (a replacement order per deed) -> empty the carried storage ->
    every deposit stop -> recall back to the book -> deposit the new deeds ->
    re-find the chests

`test_one_pack_of_finished_orders_makes_no_extra_trip` pinned the OLD
behaviour and said in its own name that the trip was unnecessary. It is
replaced by `test_one_pack_of_finished_orders_is_cashed_before_any_filling`,
which says why the trip is the point now. The cost is one recall per lap, and
only on a lap that found a finished order: an empty book still makes no trip
at all, which is the steady state once a backlog is clear.

### Nothing is filled while a deed is in the pack

The old gate was `if pulled and room_left < 1` — *is the pack FULL*. With
`HANDIN_EXPANSION = 1.0` a pull takes `room / 2` deeds, so half the room is
still free afterwards and the lap filled on top of the backlog every time.
That is the reported fault, and the number says so: a 120-slot pack pulls 60
finished deeds and then has room for 30 new fills.

`deeds_still_held()` reads the pack AND the order bag — the new orders are
parked in the bag and count against the same recursive `TotalItems` — and
splits them into finished and unfilled, because the two have different
answers:

* unfilled → the book. `deposit_new_orders()`, then look again.
* finished → the Gatherer, through `cash_and_return()`. In **fill only** they
  go to the book instead with `store_filled_orders()`: handing them in is the
  one thing that mode must never do.

If either is still there afterwards the lap fills **nothing** and says what is
left: `5 deed(s) are still in your pack (2 finished, 3 unfilled) - filling
nothing new this lap.` That is not a reason to stop the run — the next lap
tries again — and a pack that genuinely cannot be emptied ends the run
through the barren-lap count, loudly.

### Rough stones, for the run

A new window line: `Rough stones   this run 18,450   in the pack 2,400`.

It is a PACK READING, not a journal count. The reward message has never been
captured, and a stack that merges with one already held would make a message
count wrong anyway. `rough_note()` credits the INCREASE since the last look
and re-bases, so a stack going to the Armory is not counted as negative and
the next lot is not counted twice. It is called after every single deed of a
hand-in and, crucially, **before** anything empties the pack — the mid-
hand-in deposit trip would otherwise take a pack's worth of stones out of the
total.

Matched on `Item.Name`, the way `RuneCraftAndStore.py` does it, so no graphic
had to be confirmed first; `ROUGH_STONE_ID` is there if a rename ever breaks
the name match. No tooltip is loaded — this runs per deed, and a `props()`
read per deed would cost more than the rest of the hand-in.

The total is per RUN and is zeroed in `main()`, beside `_fill_only`, because
Razor keeps a script loaded between runs: a module-level `0` would be last
run's 4,000 read as this one's.

The window grew a row, so `status_height()` is 154 + rows rather than 134, and
the test that walks every element against the window's own background is what
holds the two together.

### Proved by mutation

22 breaks, all 22 named, 0 survived, 0 errored, the file restored
byte-for-byte. The ones that mattered: the gate removed; the pack looked at
only once, so a cleared pack still blocked; the order bag not read; fill-only
handing its deeds to the Gatherer; the last batch riding along again; the
return leg skipping the stops, the deposit, or the chest re-find; the stones
counted after the pack was emptied rather than before; a merged stack counted
from zero; and the window kept at its old height.

One mutation ERRORED first time round and it was the same lesson again:
`list.index` RAISES on a missing value, and the mutation being proved is the
one that *removes* the step. Mine is `_step_at()`, which answers -1 — and
renaming it taught a second lesson, since `_at(seen, -1, [0])` was already
there with three arguments and a blind rename of `_at(seen, ` took it too.

**Not yet run in game.**


## `2026-11-19.1-gumped` — the new orders go in the book before the lap ends

Reported: *"when handing in completed orders from the book, it never deposits
new order deeds we get from handing in the completed deeds, if we get too
full ... After depositing our items and scrolls, we can go ahead and deposit
the new orders collected too."*

The arithmetic is unkind. Every hand-in earns a replacement order and there is
deliberately **no ceiling** on them (`NEW_ORDER_MAX_PER_TRIP = 0`, so the
supply cannot run down), and each one is parked in the order bag. A lap that
hands in two hundred deeds therefore ends carrying two hundred new ones —
and `deposit_new_orders()` was only called at the TOP of the next lap, so that
pack rode through the deposit stops, the recall home, the trash and the whole
of the next census before anything was put away.

**They are not free weight.** `pack_item_count()` reads the backpack's
RECURSIVE `TotalItems`, so a deed in the order bag costs a pack slot exactly
like a loose one. They were squeezing the very thing `pull_ceiling()` and the
hand-in's room check are protecting.

So the lap now ends:

    hand in -> refill_runecraft -> the deposit stops -> BACK TO THE BOOK ->
    deposit_new_orders()

**The book is at `START_POINT`, not at the stops**, which is why this cannot
simply be appended to the stations loop — it recalls back first, the same
way `clear_the_finished_orders()` does when it returns for another sweep. That
is where the next lap begins anyway.

The deposit at the TOP of the lap stays. It costs nothing when there is
nothing to put away (`deposit_new_orders()` returns before opening anything)
and it is the catch-all for a lap that ended badly — a failed recall home
says so and leaves the deeds for it:

    Could not get back to the book to deposit the new orders (...) - they go
    in at the top of the next lap.

`DEPOSIT_ORDERS_AT_END = True` turns it off.

### Proved by mutation

6 breaks, all 6 named, 0 survived, 0 errored. Two errored first time round and
it was the same lesson as every other time: `max()` on an empty sequence and
`list.index` on a missing value both RAISE, and both mutations *remove* the
step being located — so the ordering checks collect positions into lists and
guard on whether they are there at all. "The stops never happened" and "they
happened in the wrong order" are different failures and say so separately now.

The lap is driven end to end for this, with every step stubbed to record its
own name, because what is being tested is an ORDER rather than the presence of
a call.

**Not yet run in game.**

## `2026-11-13.2-gumped` — every finished order first, and the fill scan stops seeing them

Reported with a capture: the book filtered to `Frostwo`, 99 rows, Completed
reading **Yes** down most of them.

> *"When it's doing the completed orders, it's still going through different
> resources, the column being set to yes should be more than enough to find
> all completed orders. This just wastes time."*

> *"The last column should be set to yes, the first column blank for those
> text entries, and it should not stop doing the completed order UNTILL ALL
> COMPLETED ORDERS ARE HANDED IN!"*

> *"And that means all completed orders in the pack and in the book, no matter
> how many times it has to go back and forth to hand them in, after that it
> can work on filling new ones."*

### The fill scan was collecting them one resource at a time

`unfinished_filter()` puts `No` in the book's own Completed box beside the
resource name, so a finished order never reaches a page the filler reads. It
was gated on `fill_only()`, for this reason:

> not in fill only - your rule, and a normal run **wants** the finished ones
> (`pull_completed_orders` goes looking for them)

True when the pull was rationed. It stopped being true when the sweep started
taking every row the `Completed = Yes` filter shows. The Name filter brings a
resource's finished orders back with everything else and `find_first_order`
chooses on name and amount **without ever reading the Completed cell**, so the
fill phase was picking them up, one resource at a time, at a name submit, a
rewind and a page scan each - to collect what the sweep takes in one press,
and spending the lap's deed cap doing it.

Now it applies to **every** fill scan. One refusal is left, and it is the real
one: with `PULL_COMPLETED` off and not in fill only, *nothing* would go
looking for finished orders, so hiding them from the fill scan too would leave
them in the book for ever. `filter_button()` follows `unfinished_filter()`
rather than the mode, so the captured-working sequence - both boxes set, both
submitted, button 36 pressed - cannot come apart.

`FILL_ONLY_UNFINISHED_TEXT` is renamed `UNFINISHED_FILTER_TEXT` with it. It is
not fill-only any more.

### The sweep is a loop now, not a pass

`clear_the_finished_orders()` runs before anything is filled:

1. sweep the book until the pack will hold no more;
2. if the book still lists more, cash that pack - `hand_in` sweeps the pack
   itself, so a finished deed already in there goes across too;
3. empty the rewards into both deposit stops;
4. recall back, re-find the chests, and go again.

It returns only when the book lists none, and what it hands back is the last
batch for the lap's own hand-in to carry. **Nothing is filled while one
finished order is left.** `_more_finished` - set from `hit_ceiling` in the
sweep - is what tells the lap to go round again.

Three ways it stops instead of travelling for ever: no `START_POINT` means no
way back, so it does one pass and lets the lap carry on as it always did; a
recall that fails leaves the deeds already cashed and reports it;
`COMPLETED_HANDIN_ROUNDS = 20` bounds a book that cannot be emptied, which at
a pack a round is 4,000 finished orders in one lap.

What was cashed mid-lap counts towards the lap's total at **every** exit, so a
lap that banked four hundred finished orders and filled nothing is not counted
as barren - that count is what ends the run.

### Proved by mutation

9 breaks, all 9 named, 0 survived, 0 errored - plus the earlier 10 and 16 re-
run against this copy, so 35 in all. Two errored first time round and it was
the same lesson again: a check that reads `.Serial` off what the mutation
hands back raises instead of failing, so it goes through `getattr` now.

**Not yet run in game.**

## `2026-11-13.1-gumped` — a status window, a quiet screen, and the pack that was dropping loot

Three things, and a fork.

### The fork

*"give it a new name so we can fall back to the working one and adjust the
second file if needed. Resource_Runner_Gumped would be a good name for the new
gump version."*

| file | what it is |
|---|---|
| `Scripts/Resource_Runner_Gumped.py` | `2026-11-13.1-gumped`. The copy that is run, and where everything from here goes. |
| `Scripts/resource_order_runner.py` | **FROZEN** at `2026-11-13.1` — the finished-order sweep and nothing newer. Byte for byte what was deployed and running. |

Nine definitions differ and 321 are shared;
`test_the_frozen_fallback_has_not_drifted` insists the shared ones are
byte-identical and that the allowlist names a reason for each of the nine. It
is the same mechanism `test_combine_ro_books.py` uses on the combiner's
carried half, for the same reason: two copies of a script are only worth
having if they can be diffed.

**The frozen copy still has the pack-overflow bug below.** That is what being
frozen means - it is what was running, kept to go back to, not to live in.

### The status window

*"maybe we could include a status gump for it to count the completed orders,
each resource in the chest and show a count of the deeds it's filling, just a
status so we can clear up all the spam on the left of the screen."*

257 `log()` calls, most of them once per resource per lap, all of them down
the left of the screen. One window now carries the lap and the elapsed time,
what the run is doing, the finished orders taken and how many the book still
lists, the deeds filled and withdrawn against the lap's ceiling, the chest
biggest-holding-first with `have` / `spend` / stacks, and the last five lines
the run said. `JOURNAL_QUIET` keeps routine lines out of the message area;
warnings and errors print whatever it says.

**It is passive.** No buttons, nothing read back, nothing in the run waits on
it, and every draw is wrapped: a draw that throws turns the window off, says
so once, and `status_on()` going False is what puts every routine line back in
the message area. A quiet run can never be a silent one. `status off` spoken
does the same thing deliberately, and `status on` brings it back.

Two things the bounds test caught that are worth keeping in mind for any other
window in this project: positions are measured from `STATUS_GUMP_WIDTH` and
never written as a number that happens to fit (`"out 2,000 of 2,000"` is 18
characters, and at a fixed column that is 2px off the edge, so both stat lines
are placed by where they must END); and the height is computed by
`status_height()` beside the layout that must agree with it, because the
background is drawn first and a background shorter than its contents is text
hanging out of the bottom.

### The pack that was dropping loot

*"my pack was being overfilled and i am dropping things ... if we get to full,
we need to recall back and store the armor and powerscrolls, then return to
continue handing in those deeds."*

A hand-in takes one deed OUT and puts up to two things IN: the reward, which
the NPC drops into the pack, and the replacement order. **A pack at its item
limit does not refuse that drop - it puts the reward on the ground**, and from
this script's side a drag that worked and a reward that fell on the floor look
exactly the same.

`orders_this_lap()` cannot prevent it. It is computed before the lap, from one
reading of the tooltip, against an assumed growth per hand-in - and a reward
that will not stack, an order bag that fills, or a station that refused its
fill last lap all move the real number.

So `handin_pass()` reads the pack before **every** deed (`HANDIN_ROOM_PER_DEED
= 2`, on top of `PACK_ITEM_SAFETY`), and when there is no room
`handin_deposit_trip()` runs in two stages, cheapest first: the carried
Runecrafting Storage, which needs no travel and is often the whole answer;
then both deposit stops; then back to the Resource Gatherer to carry on with
the deeds that are left. It returns the NPC it finds rather than reusing the
one it was handed, because travelling invalidates that reference and dragging
a deed at a dead one is how a deed goes nowhere while the script counts it as
handed in.

Three ways it stops rather than travelling for ever:

  * a deposit that frees **nothing** means something in the pack is not a
    reward either stop will take, so it does not try again;
  * `HANDIN_DEPOSIT_TRIPS = 4` bounds the case where each trip frees a little
    but not enough;
  * a trip that cannot get back hands `None` to the caller.

Deeds left behind are not lost: they ride home and the next lap's hand-in
takes them.

`HANDIN_EXPANSION` is untouched. The per-deed reading is the fix; the
pre-lap estimate is only an estimate and now has a floor under it.

### Proved by mutation

16 breaks across the window and the pack check, all 16 named by the suite, 0
survived, 0 errored. Four needed the tests sharpening first, and all four
lessons were the same one: **an errored mutation proves nothing.**

  * three draws in the never-break test were called bare, so breaking
    `status_draw`'s `except` raised through the suite instead of failing the
    test written for it - they go through `_tried()` now;
  * every test in the file depended on that same catch by accident, because
    the harness's `Gumps` stub answers `CreateGump` with `None`. `load()` and
    `_restore()` leave the window OFF now, so only tests about the window
    draw one;
  * `seen["travelled"][-1]` raised on an empty list - `_at()` handles negative
    indexes now;
  * `StubMe` had no `Backpack`, so a mutation that reached the pack by
    accident raised instead of failing by name.

**Not yet run in game.** Neither the window nor the pack check has been
exercised live. `Resource_Runner_Gumped.py` must be added to Razor's Scripting
tab before it can be run at all - `Misc.ScriptRun`-style lookups and the Play
button both go by that list, not by what is in the folder.

## `2026-11-13.1` — the finished orders come out in one sweep

Asked for, in the user's words: *"it should not go through each item to check
for completed, on the main page with the completed marked as yes, it should
pull no matter how many of each type until it exhausts the completed orders,
those should not follow the 60 of each type rule, and not needed to search
through all types, just pull until completed shows no more"*, then *"basically
we change completed to yes only, and then pull until exhausted, and respect
the backpack capacity as normal"* and *"it needs to sweep until no more are
listed, not just once"*.

So: open the book, put `Yes` in the **Completed** box, press the filter, and
empty the list until nothing is listed. Three things were in the way.

**1. Each row's Completed cell was read on top of the filter.** The old pull
walked the page looking for a row whose cell said `yes` and skipped every row
that did not. That cell is the LAST string in the row, and Razor drops empty
strings from a gump's table without leaving a gap — the one documented
hazard of this whole gump, see `docs/resource-order-book-gump.md` — so a
row can arrive with no flag at all, read as `None`, and `is not True` threw it
away. A book full of finished orders then handed over nothing and reported
none left.

The list is filtered to `Yes`. Every row on it is finished. The top row is
taken on sight.

**2. The filter was re-applied for every single deed.** A filter submit and a
`rewind_to_first_page` per deed, which is two round trips and two settles
before the row button is even pressed. Both were unnecessary: a row press
restates the filter in its own box — that is what the `entry` argument on
`withdraw` is for, added in `2026-11-05.1` — so the filter *survives* the
withdrawal, and withdrawing a row takes it OFF the list, so page 1 is already
the right page with the next finished order now at the top.
`take_one_completed(filtered=True)` presses nothing but the row button.

**3. The ceiling was `orders_this_lap()`,** which is
`min(pack room, MAX_ORDERS_PER_RUN)`. That second term is a rule about
*filling*: a fill spends resources out of the chest and costs a withdraw, a
fill and a verify each, so a lap is capped to keep the rotation moving across
all 79 resources. A finished order spends nothing — it is already paid for
and sitting in the book earning nothing — so at 200 a lap a backlog of
thousands needed a lap of travel per 200 to collect money already earned. The
new `pull_ceiling()` asks the backpack and nothing else, falling back to
`MAX_ORDERS_PER_RUN` only when the pack's tooltip will not load.

### What still checks the work

Trusting the filter leaves exactly one thing worth proving: that the filter
was honoured. The deed's own tooltip is the only thing that can say so, and
the FIRST deed of every sweep says it as well as the fortieth — so that one
is always read, plus one in every `COMPLETED_VERIFY_EVERY` (25) after it. A
deed that comes out unfinished stops the sweep rather than emptying the book.
Nothing is risked in between: `hand_in` gives up a deed only if
`deed_is_complete` says so, so an unfinished one taken by mistake rides home,
is named in the "NOT handed in" list, and goes back into the book on the next
lap's `deposit_new_orders`.

The **rows-to-buttons count check** is now load-bearing in a way it was not
before. With no row's cell being read, it is the single thing standing between
`rows[0]` and `buttons[0]` belonging to two different orders, so it has its
own test: three buttons against two parsed rows and the page is thrown away,
not pressed.

An **empty read is never believed on its own.** A page whose rows and buttons
disagree is skipped *forward*, so the sweep can be sitting past page 1 with
rows still behind it. One filter press puts the list back at the top, and only
an empty list read from there ends the sweep — and every deed restores that
look, which is the difference between "sweep until no more are listed" and
stopping the second time the list reads empty.

Proved by mutation: 10 breaks, all 10 named by the suite, 0 survived, 0
errored. Two of them errored on the first run — both shorten the sweep, and
the test indexed `calls[2]` directly — so the recorded indexes now go
through `_at()` and fail with their own sentence instead of raising.

**Not yet run in game.** The sweep has never been exercised live.

## `2026-11-05.1` — "fill only" stops taking the finished orders out too

Reported with a capture, which is why this was a short round: told to fill
only, the run was still withdrawing **completed** Iron Ingots orders.

`2026-11-02.1` stopped the deliberate pull — `pull_completed_orders()` is
gated off in the mode. This was the other way in. `find_first_order` filters
the book by name and then picks by name and amount; **it never reads the
Completed cell**, so a finished order for the resource is an ordinary
candidate. It gets withdrawn, read, found to need nothing, and carried.

### The book is asked, not the rows

The obvious fix is to read `row["completed"]` in the scan and skip it.
`parse_rows_detailed` already does exactly that for the finished pull, so the
machinery is there — and it is the wrong machinery for this, because that
cell is the one Razor's string table drops when it is empty. A dropped string
shifts every later cell, which is the whole reason `string_shift_note()` and
`ORDERS_ON_MISMATCH` exist in this file. Trusting that cell to decide what
NOT to withdraw puts a known-unreliable read on the safety side of the
decision.

The server has no such problem. So the book's own Completed box is set to
`No`, and it never offers a finished row in the first place.

The capture settled the sequence rather than leaving it derived:

    Gump ID: 0xc5f60b43   Gump Button: 36
    Text ID: 0  String: Iron Ingots
    Text ID: 4  String: No

Button 36 is `10 + 6*4 + 2` — the **Completed** column's filter button — and
the submit carried both boxes. `filter_button()` presses that one while fill
only is on. Either apply button would do, since any press submits every field
and the server reads them all; this is the one with evidence behind it, and on
a gump whose ids have already moved twice that is worth more than the
arithmetic.

### It has to be restated on every press, which is why it lives in `orders_action`

This is the half that is easy to get wrong. A field left out of a response is
a filter **cleared** — the same rule that makes every press restate the Name
filter. So applying `No` once and moving on would lose it at the next Next
Page, the next sort, or the next row withdrawal, and the page after would be
unfiltered again.

`unfinished_filter()` therefore sits inside `orders_action()`, the one choke
point every press goes through, and refuses in three cases:

| refusal | because |
|---|---|
| not in fill only | your rule; a normal run **wants** the finished ones, and `pull_completed_orders` goes looking for them |
| no Completed column | `orders_ids()` answers `0` for a missing column's field, and `0` is the **Item** box — writing `No` there would filter the resource name away and report every resource as having no orders |
| the caller already owns that box | that is the finished pull, which filters it to `Yes`; two values for one box is one value too many |

The last two cover each other on the only entry any caller passes today, so a
mutation of either alone survives the behavioural tests. Each is asserted as a
unit, with a comment saying not to simplify one away.

`FILL_ONLY_UNFINISHED_TEXT = "No"` is the config — renamed `UNFINISHED_FILTER_TEXT` in
`Resource_Runner_Gumped.py`, where it is no longer fill-only; see the
`2026-11-13.2-gumped` section. It is a substring match like
every other filter in this book, and `No` is not a substring of `Yes`, so the
two cannot overlap. Set it to `""` to go back to filtering on the name alone.

### Tests

1313 checks, up from 1277. 12 of 12 mutants caught, after five walked through
the first round:

- an empty config setting had to be asserted on the **refusal**, not on the
  submitted value — an empty string in the box looks identical to no value;
- the two column guards needed asserting as units;
- the finished pull's button had to be checked with fill only **off**, since
  with it on the next branch answers the same way;
- and both filter submit sites — `find_first_order` and
  `rewind_to_first_page` — are pinned by AST to *ask* `filter_button()`
  rather than reach for `item_filter` themselves, because deleting either
  call changed nothing the behavioural tests could see.

`combine_ro_books.py` carries `orders_action` verbatim and its drift test
caught this immediately. It has no fill-only mode, so the difference is
allowlisted with its reason, the way `scan_journal` already is.

## `2026-11-02.1` — "fill only" no longer empties the book it is filling

Reported from a live run: *"I said fill only and it started pulling completed
orders from the book. I want to fill and store only."*

It did, on every lap. `fill_only()` gated the hand-in and the startup hand-in,
and `store_filled_orders` put each lap's finished deeds into the book — but
nothing gated `pull_completed_orders()`, which runs at the top of every lap.
So the lap took the finished deeds **out** of the book and then banked the same
deeds straight back **into** it. A round trip that ends where it started.

Not merely wasted motion. Two things made it expensive:

- the pull's ceiling is the **pack budget** (`COMPLETED_MAX_PULL = 0`, so pack
  space is the only bound), and
- finished orders **outrank** filling: `run_lap` logs *"pack full of finished
  orders - filling nothing new this lap"* and skips `fill_orders` outright.

With a backlog in the book, a fill-only lap therefore spent its whole budget
pulling deeds it was about to re-deposit, and **filled nothing at all** — the
one thing the mode exists to do.

**Fixed two ways.**

1. A gate at the top of `pull_completed_orders()`. While the mode is on, the
   Completed side of the book is not touched *at all* — no pull and not even
   the filter press that reads it.
2. The pull now reads the journal once per deed. It was the only long phase
   that never did: the filling drains the buffer per deed, and the startup
   window exists so the mode can be set before the first hand-in, but a pull
   with a backlog behind it runs for a whole pack of withdrawals and a
   `fill only` said into the middle of that went unheard until it had finished.
   Saying it mid-pull now stops the pull on the spot; whatever already came out
   is kept and goes into the book with the rest of the lap.

Covered by two behavioural tests (`test_fill_only_leaves_the_finished_orders_in_the_book`,
`test_a_word_said_during_the_pull_stops_it`) that call the real function with
the book stubbed to record whether it was asked at all. Seven mutants of the
two guards, all caught.

## `.2026-09-13.5` — a short page no longer means a wasted page

```
Citrine page 1: 14 rows but 15 buttons - skipping this page ...
  rows:    Ecru Citrine x11, Ecru Citrine x14, Ecru Citrine x16, ...
  buttons: 40, 41, 42, 43, 44, 45, 46, 47
```

The buttons are right — 40..54, details excluded. The page really does parse
one row short.

**Why:** Razor drops EMPTY strings out of a gump's string table *without
leaving a gap* — confirmed in `Razor/Network/Handlers.cs`, where the read loop
only advances its index when the string has length. One blank cell costs a row
and shifts every cell after it. It is the same fault that makes the header row
come back as three names out of five.

Skipping is safe and fills nothing. On a book where every page does it, that is
the whole run — which is what "there are enough resources but it isn't pulling"
was.

`ORDERS_ON_MISMATCH = "first"` takes the **first row only**. Safe for a reason
rather than out of optimism:

- a dropped string shifts the rows **after** it, never the one before, so
  `rows[0]` and `buttons[0]` still belong together;
- the list is sorted smallest-first, so the first row is the one we want anyway;
- and nothing downstream trusts the row. `work_one_order` reads the deed's own
  resource and its own size, and **declines** it — leaving it in the pack with
  a message — if either is not what the row promised.

Set it to `"skip"` for the old behaviour.

`string_shift_note()` now prints the layout's text-cell count against the
strings returned, so the shortfall is stated rather than inferred.

The repeated "read 3 column headers off a list with 5 filter boxes" is said
**once** now. It was logged on every `orders_ids()` call. It is expected and
harmless — every button is checked against `ORDERS_CONFIRMED` at startup.

## Fill rate limits

See `docs/resource-order-book-gump.md` for the button map. The refusal message
is:

```
You must wait 0.4 more seconds before you can fill from backpack
```

`FILL_WAIT_MESSAGES` stores the part **without** the number —
`"before you can fill from backpack"` — because the full line matches a
0.4-second refusal and nothing else. `seconds_in()` reads the number.

`FILL_EXTRA_PAUSE_MS` is a **floor measured from now**, not an addition to the
ready time: the first press of a lap is minutes after the last fill the script
made, so a ready time in the past plus a cushion is still in the past. The
timer is spent by things the script cannot see — the Auto Looter's overweight
key filling shares it — so a quiet tracked timer proves nothing.

## Still unconfirmed

- Which timer the book's Fill-from-backpack button spends
  (`BOOK_FILL_TIMER = "key"` is a reading of the patch notes, not a
  measurement).
- Whether the string-table shortfall has a pattern worth exploiting — if a
  future dump shows *which* cell goes blank, rows could be paired by Y instead
  of by index and the whole page salvaged rather than one row.

---

## Granite — DONE in `.33`, and it was the 0/429 bug

All nine granite hues are confirmed from live Item Inspector dumps
(2026-08-18). `GRANITE_IDS = [0x1779]`.

| Hue | Book name | Stack tooltip says |
|---|---|---|
| `0x0000` | `High Quality Granite` | *(no third line at all)* |
| `0x0973` | `Dull Copper Granite` | Dull Copper |
| `0x0966` | `Shadow Granite` | **Shadow Iron** |
| `0x096D` | `Copper Granite` | Copper |
| `0x0972` | `Bronze Granite` | Bronze |
| `0x08A5` | `Gold Granite` | **Golden** |
| `0x0979` | `Agapite Granite` | Agapite |
| `0x089F` | `Verite Granite` | Verite |
| `0x08AB` | `Valorite Granite` | Valorite |

Three are worded differently by the stack and the book, exactly like the ingots
(`golden` on the stack, `Gold` in the book). The left-hand name must be the
BOOK's or the entry matches no order.

### Why orders sat at 0/429

**Every granite stack is named `<amount> high quality granite`**, whatever metal
it is — the metal is only on the third tooltip line. And there is a resource
called *High Quality Granite*. So the `by: "name"` fallback did not fail
harmlessly the way it does for boards: it claimed **every** granite stack of
every metal as High Quality Granite. A Valorite stack was then offered to fill a
High Quality order, the server refused it, and the deed never moved.

The code comment had asserted the opposite — *"an entry with no hue keeps its
`by: name` match, which is harmless"*. True of boards and scales, false here.

Two guards came out of it:

- A family member with no hue listed is marked `UNMATCHABLE` rather than left
  matching by name. **Unidentified must mean invisible, never mistaken for
  something else** — invisible costs a skipped order, mistaken pours the wrong
  metal into a deed and cannot be undone. The disarming is surgical: only the
  entry whose name the generic stack name would claim. A blunter "anything
  ending in Scales" rule broke `Delicate Scales`, which is a genuinely
  differently-named item (`0x573A`).
- Hue uniqueness is validated **per family, not globally**. Matching is graphic
  AND hue, so `0x0000` is legitimately both `Regular Boards` (`0x1BD7`) and
  `High Quality Granite` (`0x1779`) — "no hue" is how every family spells its
  plain member. The global check called that a clash and **refused to start**.

### Reading a hue table off the game

`report_unknown_families` now prints each unknown hue **with the material from
the stack's tooltip**, so the table fills itself:

```
    hue 0x0979  874 granite(s) in 1 stack(s)   tooltip says: Agapite
      "Agapite": 0x0979,
```

Change the left-hand name to the book's wording before pasting.

`report_unidentified_stacks` is the wider net: every stack in the chests that
`resource_of()` cannot name at all, grouped by graphic and hue. That is the one
that catches a family whose GRAPHIC is wrong, which no per-family report can.

### Still open

`SCALE_HUES` — five of six still unknown (`Yellow`, `Blue`, `Red`, `White`,
`Black`). Only `Green Scales` (`0x0851`) is confirmed. The same report prints
them; note scale stacks may carry no material line, in which case they still
need matching by eye.

---

State as of 2026-07-30. `CLAUDE.md` carries the conventions and the API gotchas
and loads automatically; this file is only the state of *this* task.

## Wood boards — DONE in `.26`

`BOARD_HUES` is filled from a live chest dump (`diag_chest_contents.py`,
2026-08-03). All nine woods identify; 320,420 boards came into stock at once:

| Hue | Book name | On hand |
|---|---|---:|
| `0x0000` | `Regular Boards` | 91,715 |
| `0x07DA` | `Oak Boards` | 189,690 |
| `0x04A7` | `Ash Boards` | 20,060 |
| `0x04A8` | `Yew Boards` | 8,400 |
| `0x04A9` | `Heartwood Boards` | 5,460 |
| `0x04AA` | `Bloodwood Boards` | 3,085 |
| `0x047F` | `Frostwood Boards` | 1,840 |
| `0x0AAC` | `Magewood Boards` | 90 |
| `0x078C` | `Darkwood Boards` | 80 |

Eight name their wood on the stack's **third tooltip line**, exactly as ingots
name their metal (`20060 board / Weight: 20060 stones / ash`). `0x0000` carries
no wood line at all — which is how the default wood renders, the same way plain
iron is the one ingot with no third line. Nothing else in the chest uses
`0x1BD7`, so there was no other candidate.

**Magewood and Darkwood are this shard's own woods**, in no ServUO table, and
they arrive capitalised where the other six are lower case. The live dump is the
only source for them — do not "correct" these from ServUO.

Pinned by `LIVE_BOARD_HUES` in the test suite, with regressions for logs
(`0x1BDD` shares every wood hue and the book has **no** log orders) and for
ingots still identifying after the board entries are rewritten at import.

### The earlier state, for context

Boards go **loose in one of the two `CHESTS`**, same as the ingots — the user
confirmed that on 2026-07-31. So there is no wood-storage gump to read and
nothing to withdraw; the census finds them with no extra plumbing. The only
thing that has to work is telling one wood from another.

All nine woods were already in `RESOURCES`, but as
`{"id": 0, "hue": -1, "by": "name"}` — which matches nothing, because a board
stack is called `"<amount> boards"` and says nothing about the wood. Exactly the
ingot trap.

`.25` adds:

- `BOARD_IDS = [0x1BD7]`. **`0x1BD9` is deliberately excluded** — that is the
  Wood Storage key's own graphic (`harvest_runner`'s `WOOD_STORAGE_ID`), and
  including it would count the key itself as a stack of boards.
- `BOARD_HUES`, **empty**, with all nine names commented in. A hue pasted here
  converts that entry to graphic matching; anything unlisted stays
  unidentifiable rather than being guessed. Pouring Oak into a Magewood order
  cannot be undone.
- `report_unknown_boards()` in the stock report: it names every board hue in the
  chest it cannot identify and prints the exact line to paste. **This is how the
  table gets filled** — no separate diagnostic, no ServUO lookup. Darkwood and
  Magewood are custom to this shard and are not in ServUO at all, so there is no
  other source for them.
- `validate_board_hues()` at startup: refuses a name that is not in `RESOURCES`
  and refuses two woods sharing one hue.

**Next step:** put a stack of each wood in the chest, run once, paste the printed
lines into `BOARD_HUES`. Round trip verified offline — pasting a hue identifies
that wood and only that wood.

Note the vocabularies differ, as they do for ingots (`golden` on the stack,
`Gold` in the book): the storage window says **Plain**, the book says
**`Regular Boards`**. The left-hand name in `BOARD_HUES` must be the book's.

## Where things stand

`Scripts/resource_order_runner.py` is at **`2026-07-31.25`**, deployed and
byte-identical to the live copy. It is `.15r` plus the Copper Ingots fix
(`rewind_to_first_page`) and nothing else — none of `.16`–`.23` was pulled in,
and `MAX_ORDERS_PER_RUN` 15 / `MAX_CYCLES` 20 / `KEEP_PER_TYPE` 0 are untouched.

**Awaiting confirmation in game as of 2026-07-30.** If it works, Copper should
appear in the journal as a normal `taking Copper Ingots x<N>` line.

It runs the whole circuit unattended:

```
Start Fill → fill orders → RO (hand in) → Deposit items → Deposit PS → Start Fill
```

repeating until a lap fills nothing. Before each lap it bins Portable Forges
into the trash bag; after each hand-in it empties the Runecrafting Storage and
both deposit stops.

**The user reverted to `.15` deliberately** after a run of changes they felt had
made things worse. `.15r` is that snapshot plus one carried-forward instruction:
`KEEP_PER_TYPE = 0`, because they said explicitly that the reserve no longer
applies to anything.

## THE COPPER INGOTS BUG — found and fixed in `.24`

**Cause: submitting a new Name filter does not reset the page position.**

Confirmed in game 2026-07-30 by `diag_copper_pages.py` phase 3. The list was on
page 4 of the decoy's result, `Copper Ingots` was submitted, and the list came
back on **page 4 of that result** — the same page 4 phase 1 had already read,
byte for byte (fingerprint `02161` both times).

`work_one_order` only calls `open_book()` when the gump is **closed**, so every
resource after the first begins its scan wherever the last one stopped, and a
scan that finds nothing ends on the **last** page. Copper has all 26 of its
orders on **pages 1–2 of 10**, so unless the previous resource happened to stop
on page 1 or 2 it was never seen. Every other resource has orders spread through
its result, which is why Copper alone was affected.

**Fix (`.24`):** `rewind_to_first_page()` presses Previous Page (button 4, which
is absent on page 1) until the counter reads 1, bounded by `MAX_REWIND_PRESSES`,
falling back to reopening the book and re-applying the filter. Called from
`find_first_order` immediately after the filter submit, before the page loop.

Cost is near zero in the common case: the scan returns as soon as it finds an
order, so the list is usually already on page 1.

Guarded by `test_the_scan_rewinds_to_page_one_after_filtering`, which asserts
statically that the rewind exists, runs **before** the page loop, presses
`ORDERS_PREV_BUTTON`, and is bounded. Verified to fail when the call is removed.

### How three earlier diagnoses were wrong

Worth keeping, because each looked confirmed at the time:

1. **"The page cap is too low."** It was not: Copper collides, so the diluted
   branch already allowed 20 pages against a 9-page result.
2. **"The budget is too low."** It was not: `diag_copper_stock.py` returned
   `THE CENSUS SEES IT: 31487 Copper`, against orders of 1460–2402.
3. **"Copper never gets a turn."** It does: simulating the real rotation put
   Copper (#57 of 79) in reach by lap 4 at worst, every lap at best.

The lesson: each explained "Copper never fills", none was tested against the
live gump until a diagnostic did it, and the real cause was in how the runner
*arrives* at the filter — not in anything the scan itself does.

### What is ruled out: the page cap

`colliding_names("Copper Ingots")` returns `["Dull Copper Ingots"]`, so
[`resource_order_runner.py:1421`](../Scripts/resource_order_runner.py) already
takes the diluted branch and allows **20** pages, not 4. Copper's filtered
result is 31 + 101 = **132 rows ≈ 9 pages**. The cap is not the binding
constraint, and raising `MAX_PAGES_WHEN_DILUTED` changes nothing for Copper.

The page counter is trustworthy here: a captured Valorite page showed
`Displayed: 230` against `(1/16)`, so the footer reflects the *filtered*
result and the `current >= total` break works. (That capture lived in
`tests/test_resource_orders.py`, removed on 2026-08-06 with the `diag_*`
scripts it covered — it is still in git history.)

### What the collision table actually says

Order counts from the `RESOURCES` comments (harvested 2026-07-28):

| Searching | own | also returns | rows | pages | within cap 20? |
|---|---:|---|---:|---:|---|
| `Amber` | 167 | `Brilliant Amber` 148 | 315 | **21** | **no** |
| `Bone` | 153 | `Grizzled Bones` 126 | 279 | 19 | just |
| `Copper Granite` | 148 | `Dull Copper Granite` 123 | 271 | 19 | just |
| `Ruby` | 145 | `Fire Ruby` 1 | 146 | 10 | yes |
| `Citrine` | 141 | `Ecru Citrine` 1 | 142 | 10 | yes |
| `Diamond` | 138 | `Blue Diamond` 1 | 139 | 10 | yes |
| `Sapphire` | 122 | `Star Sapphire` 15, `Dark Sapphire` 1 | 138 | 10 | yes |
| `Copper Ingots` | **31** | `Dull Copper Ingots` **101** | 132 | 9 | yes |

Two things fall out. The cap binds for **Amber**, not Copper — so raising it is
still worth doing, just not as the Copper fix. And Copper is the only collision
where the intruder *outnumbers* the target, which is why it alone fails: every
other target is dense enough to put its own rows on page 1.

### The diagnostic, and what it returned

`diag_copper_pages.py` (deployed 2026-07-30) walks the filtered result
the way the runner does and names the cause. Read-only: it presses book button
1, list button 12 (filter) and 5 (Next) and nothing else, enforced by a
`PRESSABLE` allowlist — button 2 on that gump is **Purge** and 3 is **Fill from
backpack**. The parsers are copied from the runner and the `WaitForGump` +
600 ms wait is deliberately unchanged, so it sees what the runner sees. Full
output goes to `%TEMP%\ro_copper_pages.txt`.

**Run of 2026-07-30 19:09 — verdict C, the paging is fine.** 10 pages walked
cleanly to the last, no stale reads, rows and buttons agreed on every page:

```
displayed 137 over 10 page(s)
page 1/10  15 rows, 15 buttons   14 Copper Ingots orders
page 2/10  15 rows, 15 buttons   12 Copper Ingots orders, 2 Dull Copper
page 3..10                        Dull Copper Ingots only
26 'Copper Ingots' order(s) found, amounts 1460 - 2402
```

The Copper orders are on **pages 1 and 2**. The runner allows 20 pages, so it
sees all 26 of them. The dilution theory was wrong twice over: the collision
does not even push Copper off page 1.

### Eliminated

- **Scan depth / the page cap.** Orders are on pages 1–2 of 10.
- **Paging bugs (`.19`, `.21`).** Zero stale reads, zero row/button mismatches
  in a clean 10-page walk. Worth applying on their merits; not this bug.
- **Name matching.** The diag uses the runner's exact regex and matched 26.
- **Identification by hue.** Every ingot has its own hue in `RESOURCES`, no
  wildcard on `0x1BF2`, so `resource_of` cannot confuse Copper with Dull Copper.
- **`MAX_ORDER_SIZE`.** 2402 is well under 25,000.
- **Lap starvation.** Simulating `fill_orders`' real rotation over the 79-entry
  table at `MAX_ORDERS_PER_RUN = 15`: Copper (#57) gets a turn by lap 4 in the
  worst scenario and on **every lap** if only the nine ingot metals have stock.

### Ruled out: the census (2026-07-30)

`diag_copper_stock.py` returned **`THE CENSUS SEES IT: 31487 Copper`**. The
stack is at the top level of the chest, hue `0x096D`, counted correctly. Budget
is ~31,487 against orders of 1460–2402. So the budget is not it either, and the
elimination chain below has a hole in it.

### What is left: how the runner ARRIVES at the filter

`work_one_order` only calls `open_book()` when the gump is **closed**
([`:2297`](../Scripts/resource_order_runner.py)). Between resources the runner
therefore re-submits the Name filter on a list still sitting on page N of the
*previous* resource's result — it never returns to page 1.

`diag_copper_pages.py` phase 1 opened the book fresh and started on page 1,
which is why it found the orders and the runner does not. **If the page position
survives a new filter, the runner starts Copper's scan mid-list — and all 26
Copper orders are on pages 1–2 of 10.** That fits every observation, including
why Copper alone fails: it is the most page-position-sensitive resource in the
book.

`diag_copper_pages.py` **v2026-07-30.2** adds **phase 3** to test exactly this:
filter for a decoy (`Dull Copper Ingots`), page in three, then re-filter for
`Copper Ingots` without reopening, and report which page the list lands on.

- lands past page 1 → **verdict D**, confirmed; fix is to reset to page 1 after
  applying a filter, before scanning.
- lands on page 1 → verdict C, and nothing left in the gump explains it; capture
  the runner's journal around Copper's turn.

Both diags now print a `SCRIPT_VERSION` banner on their first log line — check
it, or Razor may be running a cached copy.

### The four census failure modes (kept for reference)

`amount > budget` is the only remaining rejection, so the budget for Copper
Ingots is under 1,460 — the smallest order in the book. But the user showed an
item tooltip on 2026-07-30 reading **`31487 Ingots / Weight: 3149 Stones /
Copper`**, one stack, sitting in the chest area. 31,487 against orders of
1460–2402.

So **`census()` is not counting the copper that is there.** That is the bug.

`census()` → `all_resource_stacks()` reads `chest.Contains` for each chest in
`CHESTS`, **one level deep**, and identifies a stack by ItemID + Hue. Four ways
to miss a stack, and they need different fixes:

1. **In a sub-bag.** A bag inside the chest is one entry in `Contains`; nothing
   walks into it. Everything in it is invisible.
2. **Wrong hue.** If this shard's copper is not `0x096D`, `resource_of` returns
   `None` and the stack is not copper as far as the runner is concerned.
3. **Outside the chests.** Locked down on the ground, or in a container not in
   `CHESTS`. House storage is locked down on the ground with `Container: None`,
   so a chest search never finds it.
4. **Stale snapshot.** `Contains` is taken when the container is opened.

`diag_copper_stock.py` (deployed 2026-07-30) tells them apart. It walks
both chests to depth 3, does a world search for every `0x1BF2` stack in range,
and prints one table:

```
  metal          runner       chests(all)  world
  Copper         0            31487        31487   <-- MISSED
```

The `runner` column is what `census()` counts (depth 1 only); the gap is the
bug. It then names the cause — `IN A SUB-BAG`, `WRONG HUE`, `OUTSIDE THE
CHESTS`, or `THE CENSUS SEES IT` — with the fix for each. Read-only apart from
opening containers: no gump button, no move, no target. Output also goes to
`%TEMP%\ro_copper_stock.txt`.

All four verdicts are covered by an offline simulation of the four chest
layouts; that harness is not in `tests/` because it drives a diag, not the
runner.

## Version history, and what is in the snapshots

`.snapshots/` holds `.15`, `.15r` (current) and `.23`, plus `.23`'s test file.
Anything below can be cherry-picked from the `.23` snapshot as a diff.

| Ver | Added | In `.15r`? |
|---|---|---|
| `.11` | The circuit: Start Fill / RO / Deposit items / Deposit PS | yes |
| `.12` | Portable Forge → trash bag at lap start | yes |
| `.13` | Lap rotation; census drops merged-away "ghost" stacks | yes |
| `.14` | Deeper scan on name collision; the name harvester | yes |
| `.15` | `RESOURCES` rebuilt from the 540-page book harvest | yes |
| `.16` | `UnboundLocalError` fix + the static guard test | n/a¹ |
| `.17` | `KEEP_PER_TYPE = 0`; lap order built from stocked resources only | partly² |
| `.18` | Final Deposit-items stop when the run ends | **no** |
| `.19` | Stale-gump fix — wait for content to change, not the gump id | **no** |
| `.20` | Depth-first per resource (later reverted) | no |
| `.21` | Atomic page read — rows and buttons from one snapshot | **no** |
| `.22` | Biggest order on the page; `MAX_CYCLES` 20 → 200 | **no** |
| `.23` | Round-robin restored; scan every page of a filtered result | **no** |

¹ The crash was introduced in `.14`'s edit and `.15` happens not to carry it —
verified by the static scan. The guard test itself is still in the suite.
² `KEEP_PER_TYPE = 0` carried forward; the stocked-only lap order was not.

### The three worth considering re-applying

- **`.19` stale-gump fix.** `Gumps.WaitForGump` returns `True` for a gump that
  is *already open*, and the server answers a button by replacing the list with
  a new gump under the **same id**. `.15r` waits on the id and a 600 ms pause,
  so under lag it can read the **previous** page. When that happened after a
  filter, rows and buttons disagreed and the page was skipped.
- **`.21` atomic page read.** Rows come from `GetLineList`, buttons from
  `GetGumpRawLayout` — two calls. A page arriving between them gives rows from
  one page and buttons from another, and since both carry 15 rows the count
  check *passes* and the wrong order gets pressed.
- **`.23` full page scan.** Scans to the last page the gump reports instead of a
  fixed cap. Worth having regardless — the cap genuinely binds for Amber — but
  it is *not* the Copper fix, whatever the earlier note here claimed.

## Config the user tunes — do not overwrite these

| Setting | Live value | Note |
|---|---|---|
| `MAX_ORDERS_PER_RUN` | 200 | 15 once, then 25, then reverted; 200 since `2026-10-29`, when pack space became the real binder. **Does not apply to finished orders** — see `pull_ceiling` |
| `MAX_CYCLES` | 0 | **0 = unlimited**, which is the normal setting: the barren-lap check is the real terminator, not a lap count. `.22` had 200 and the table said 20 |
| `KEEP_PER_TYPE` | 0 | they asked for this explicitly |
| `COMPLETED_MAX_PULL` | 0 | no ceiling on the finished-order sweep beyond the pack |
| `COMPLETED_VERIFY_EVERY` | 25 | deeds whose own tooltip is read as a check on the filter. The first of every sweep always, plus one in every 25. `0` = the first only, `1` = every one |
| `STATUS_GUMP_ENABLED` | True | gump version only. The window. `status off` spoken turns it off mid-run |
| `JOURNAL_QUIET` | True | gump version only. Routine lines go to the window, warnings and errors still print |
| `STATUS_MAX_RESOURCES` | 14 | rows of the chest the window draws; the rest are a "+ N more" line |
| `STATUS_TICKER_LINES` | 5 | lines of the run's own log kept at the foot of the window |
| `STATUS_REDRAW_MS` | 900 | a redraw replaces the window, which flickers and puts it back at STATUS_GUMP_X/Y - so a dragged window snaps home. A phase change always redraws |
| `HANDIN_ROOM_PER_DEED` | 2 | gump version only. Slots that must be free before a deed goes across: the reward and the replacement order |
| `HANDIN_DEPOSIT_TRIPS` | 4 | gump version only. Trips home one hand-in may make to empty the pack |
| `UNFINISHED_FILTER_TEXT` | "No" | gump version only (it is `FILL_ONLY_UNFINISHED_TEXT` in the frozen copy). Typed into the book's Completed box on EVERY fill scan, so the filler never sees a finished order |
| `COMPLETED_HANDIN_ROUNDS` | 20 | gump version only. Rounds of sweep-cash-return one lap may make. A pack a round, so 20 is ~4,000 finished orders in one lap |
| `TRASH_PASSES` | 12 | gump version only. Passes of `TRASH_MAX_PER_LAP` one binning may make. 12 x 25 = 300 items a stop, over the 200-deed lap cap |
| `ROUGH_STONE_NAME` | `rough stone` | gump version only. What the window counts, matched on the item's own name, case-insensitive |
| `ROUGH_STONE_ID` | 0 | gump version only. Graphic to count as well as the name. 0 = name only |

**Always diff live against the repo before deploying.** A blind repo → live copy
has already reset their `MAX_ORDERS_PER_RUN` once.

## Ground truth already established

- **Resource names come from the book**, harvested by `diag_order_names.py`
  across all 540 pages (8,085 deeds, 79 distinct names). Never from ServUO,
  never from the item's own tooltip. The book calls Shadow Iron
  **`Shadow Ingots`** and plain leather **`Regular Leather`**, and misspells
  **`Star Saphhire`** (144 orders, against 15 for the correct spelling).
- **Deeds have two tooltip shapes** sharing no label — see
  `docs/resource-order-book-gump.md`.
- The full gump map, the row-button numbering, the ore/leather hue tables and
  the Razor empty-string bug are all in `docs/resource-order-book-gump.md`.

## Verifying and deploying

```bash
cd "G:/programming projects/Razor Enhanced Scripts"
for t in tests/test_*.py; do printf "%-38s " "$t"; python "$t" 2>&1 | tail -1; done
```

All six suites must be green. Then, after diffing:

```bash
cp Scripts/resource_order_runner.py "/e/uoclients/RazorEnhanced/Scripts/"
```

Snapshot before overwriting:

```bash
cp Scripts/resource_order_runner.py ".snapshots/resource_order_runner_<version>.py"
```

Bump `SCRIPT_VERSION` on every change that ships — it is the first line in the
journal and the only way to tell which copy Razor actually loaded. Razor caches
the script, so **Reload** in the Scripting tab is required even after the file
changes on disk.

## Off limits

`harvest_runner.py` and its four diverging copies are the user's own work in
progress. Do not sync or edit them unasked — see `CLAUDE.md`.
