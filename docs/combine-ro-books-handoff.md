# Combine RO books handoff

`Scripts/combine_ro_books.py` — **untested in game as of 2026-11-02.1.**

Empties several resource order books into one. Asked for on 2026-11-02:

> Books to empty and deposit resource order deeds into the Deposit book which
> is the first rune location in the runebook under `[AR` CombineRO, which is
> number 2 labelled Pull Books 1 [...] complete one book then move on to the
> next book. Backpack space must be calculated which i have a backpack space
> of 500, so we could pull 450 at a time to deposit.

And, shortly after:

> for the resource order books and things that do not stack, only 1 can be
> pulled out at a time.

That second message is the whole shape of the script. There is no bulk
withdrawal to be had, so a 450-deed trip is 450 row presses, and the design
question is only how to make 450 presses cheap and how not to press the wrong
thing.

## Setup mode, and the two copies

`SETUP_MODE = True` moves nothing. It asks you to click the deposit book and
then each source book, reports your pack's own item limit and your carry
weight with the batch they imply, lists the runes in your runebook folder, and
prints a `# >>> SERIALS` block to paste over section 2. It refuses the deposit
book as a source, ignores a repeat click, and flags that the rune name in its
output is a guess.

Three tests hold that down: the block it writes is pasteable and marked,
`run_setup` and its helpers call nothing that travels or presses (checked by
AST, over `travel_to`, `press_orders`, `press_book_fill`, `pull_one`,
`pull_batch`, `deposit_load`, `empty_book`, `SendAction`), and `main()` reaches
the branch before the journal cursor, the validation and every recall.

**The serials are per-machine.** `Scripts/combine_ro_books.py` carries
`0x00000000` placeholders; the live copy carries the real ones; they live in
the gitignored `.local/combine_ro_books.serials.py`. Deploy with
`tools/sync_serials.py --deploy combine_ro_books.py`, never `cp` — see
CLAUDE.md. `serials_are_unset()` recognises an untouched copy and `validate()`
refuses it with "set SETUP_MODE = True", rather than the literally-true but
useless "0x0 is listed twice".

That check caught a real leak on its first run: the sample journal output in
this script's own docstring had a real book serial in it. Worked examples use
`0x4000ABCD` now, which is listed in the tool's `EXAMPLE_SERIALS`.

## The books and the runes

| | |
|---|---|
| Deposit book | `0x404AC332` — the same book `resource_order_runner.py` fills from, so the serial is already known-good |
| Runebook folder | `CombineRO` |
| Rune 1 | `Deposit Book` |
| Rune 2 | `Pull Books 1` → `0x40859020`, `0x40FA8F7C` |
| Rune 3 | `Pull Books 2` → `0x4BFB0B46`, `0x402798C4`, `0x400C0957` |

Rune names are matched the way every other script here matches them — exact
first, substring second — so `Pull Books 1` finds the entry the book draws as
`2. Pull Books 1`. **They have not been read off the live runebook.** If a
name is wrong, `validate()` says so before the first recall and lists what the
folder actually holds, which is the cheapest way to find out.

## Why the pull method was chosen rather than assumed

The user was offered three options and picked row buttons only. The reason the
question was worth asking: `docs/resource-order-book-gump.md` maps the book
window's `Withdrawal Amount` box to button **3**, and its newer *confirmed*
section maps button **3** on the order **list** to **Purge — a bulk delete**.
Different gumps, same number, and a mis-press would destroy thousands of
orders with no undo. `resource_order_runner.py`'s header already says it
deliberately never touches that box.

With orders not stacking, the box could not have helped anyway.

## The two guards on the row button, and why there are two

`row_buttons()` in the filler selects by **id range** — `base <= id < base +
100000`. That is right for the filler, which matches each button to a parsed
row before pressing it. Pressing `rows[0]` directly, as this script does,
turned up a hazard in testing:

> A book with **more** columns than the header row reports puts the extra
> columns' controls inside that id range. `10 + 6*5 + 1 = 41` is the sixth
> column's sort button and `10 + 6*5 + 5 = 45` is its **REMOVE COLUMN**.

The header row genuinely does come back short — two live dumps of this book
returned three of five names — so this is a reachable state, not a theoretical
one. Removing a column also renumbers every id after it, and the filler's own
history includes being one of the "stale scripts stripping the book one pass
at a time" the admin complained about.

So:

1. **`row_base()` counts columns from the filter boxes, not the header
   names.** There is exactly one text entry per column and they are layout
   *elements*, so unlike the strings they cannot come back half-read. The
   filler derives from the names because it needs to know *which* column is
   which, to filter and to sort; this script needs neither.
2. **`column_controls()` excludes every column control id**, all six types per
   column, whatever the base says.

**These are deliberately redundant and each is sufficient on its own.** A
mutation of either one alone survives the test suite, because the other
catches it — so the suite asserts each one's own contract as a unit, and
`test_only_a_row_button_is_ever_pressed` says in a comment not to "simplify"
one away on the grounds that no test fails. 18 of 20 mutants caught; those two
are the survivors, and they are expected.

## How much a trip carries

Three ceilings, smallest wins:

| | |
|---|---|
| `PULL_BATCH` | 450, the number asked for |
| item slots | read live from the backpack's own tooltip (`Contents: 12/500`), so a different pack gets its own number. `PACK_LIMIT_FALLBACK = 500` only applies when the tooltip will not load |
| carry weight | `(MaxWeight - Weight - 30) / 1 stone` |

**Carry weight is probably what binds, not the 500 slots.** A deed is 1 stone,
so 450 of them is 450 stones, and `harvest_runner.py` records a 140-strength
character at a 530-stone limit. Both failures look identical from in game —
the book simply stops handing deeds over — which is why `room_for_deeds()`
returns its reasoning and the run logs it every trip. An unreadable weight is
treated as *unknown*, never as zero.

## What is verified rather than believed

- **every withdrawal** — the pack is diffed around each press. No new deed and
  the run stops pressing rather than looping 450 times over nothing.
- **the first deed of each book** — tooltip-read to confirm it really is a
  resource order. Only the first: 450 `WaitForProps` a trip is minutes of
  waiting for an answer the first one gave, and the book cannot start handing
  out something else half way down. That decision lives in the argument
  `pull_batch` passes, which is where it is tested — a version that proved
  every deed passed every test written against `pull_one` alone.
- **every deposit** — by counting what is left in the pack. `Fill from
  backpack` is rate-limited and a refused press is *silent*: the button takes
  the click, the window behaves, nothing moves. The server's own "wait N
  seconds" is obeyed when it says one.
- **emptiness** — from the book's own `Contents: 8656/100000`, never from
  `Displayed: 980`. Rows are not orders; a live book showed exactly those two
  numbers together.

## Two properties worth not breaking

**Orders in a book are safe; orders in a pack are not.** If a load will not go
into the deposit book, `empty_book` stops that book rather than pulling the
next one — otherwise a disconnect tips the whole problem onto the floor.

**An interrupted run recovers by itself.** `main()` deposits whatever order
deeds are already in the pack *before* opening any book, so Razor's Stop
button mid-trip costs nothing but the trip. It is guarded on there actually
being deeds, so an ordinary start makes no wasted recall.

## The carried half

Everything between `CONFIG - CARRIED` and `THE JOB` is lifted **verbatim**
from `resource_order_runner.py` 2026-11-02.1 — runebook navigation, gump
reading, the order-list id derivation, the fill rate limit, the journal
reader. 119 definitions, and `test_the_carried_half_is_verbatim` diffs every
one against the filler and fails on drift.

Four differ on purpose and the allowlist in that test has to name them:
`main` and `validate` (this script's own), `scan_journal` (the filler's "fill
only" branch stripped — this script has no such mode), and
`BOOK_ORDERS_BUTTON` (same value, re-homed into this script's config because
the carried set does not define it).

**Do not hand-edit the carried half.** Re-extract it or diff it. Those bodies
carry fixes that cost live debugging rounds — the stale-gump wait, the
string-table shift, the header read that refuses a partial answer.

## Still to do

- **Run `SETUP_MODE = True` first** and check the serials it prints against
  section 2 of the live copy. It is also the cheapest confirmation that the
  rune names are right, since it lists them.
- **Then run it.** Nothing here has been near the game. Watch `validate()`'s
  rune report, then the first trip's `room_for_deeds()` line to see whether
  weight or slots binds, then that the first deed out of the first book is
  proved rather than refused.
- Set `MAX_LOADS_PER_BOOK = 1` for that first run. It stops after one trip per
  book, which exercises the whole circuit — pull, recall, deposit, recall —
  without committing hours to it.
- The other scripts have **not** adopted the serial split; their repo copies
  still carry real serials. `tools/sync_serials.py --capture` is written for
  that job when it is wanted.
- The deposit book held 8,656 of 100,000 as of the 2026-07-27 dump. Five
  source books of unknown size are going into it. If it fills, the deposit
  press stops moving deeds and the run says so after `DEPOSIT_RETRIES`
  presses; it does not currently read the capacity up front and stop early.
