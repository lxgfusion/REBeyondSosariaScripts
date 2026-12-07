"""
Combine resource order books.
=============================

    #########################################################################
    ##  NEW HERE? SET  SETUP_MODE = True  BELOW AND RUN THE SCRIPT ONCE.   ##
    ##  It asks you to click your deposit book and each book you want      ##
    ##  emptied, reads your backpack's own limits, lists the runes in       ##
    ##  your runebook, and prints a finished config block to paste in.     ##
    ##  You never have to read a serial out of the inspector by hand.      ##
    #########################################################################

Empties several resource order books into one, unattended:

    Pull Books 1  ->  Deposit Book  ->  Pull Books 1  ->  ...  (per book)
    Pull Books 2  ->  Deposit Book  ->  Pull Books 2  ->  ...

One source book is emptied completely before the next one is touched.

ONE DEED PER PRESS. Resource orders do not stack, so the book hands over
exactly one deed per row press - the loop IS the mechanism, not a slow version
of one. A 450-deed trip is 450 presses, about seven or eight minutes, then a
recall each way. A book with a few thousand orders in it is an evening.


SETUP
-----
Everything you have to change is in the numbered CONFIG sections below. The
short way is to let the script write them for you:

    1. Open the Scripting tab in Razor, load this file, and set

           SETUP_MODE = True

    2. Stand next to the book you want everything deposited INTO and run it.
       It asks you to click that book first, then each book you want emptied.
       Press ESC when you have clicked them all.
    3. It prints a config block. Paste it over the matching sections, set
       SETUP_MODE = False, and Reload.
    4. Run setup again at your other stop if your source books are in more
       than one place, and merge the PULL_STOPS lines by hand - it can only
       see the books in front of you.

The long way, if you would rather do it yourself:

    * Serials. Right-click an item -> Inspect Item in Razor, or use the
      Enhanced Item Inspector. The serial is the `0x4...` number. Put the
      deposit book's in DEPOSIT_BOOK_SERIAL and the rest in PULL_STOPS.
      THERE IS NO FALLBACK BY GRAPHIC - see find_book for why - so a wrong
      serial means that book is skipped and said so, never a guess.
    * The runebook. This uses the account runebook, the one `[ar` opens. Make
      a folder in it, put one rune in it for each place you have books, and
      put the folder's name in COMBINE_FOLDER and the rune names in
      DEPOSIT_POINT and each PULL_STOPS entry's "point". Names are matched
      exactly first and as a substring second, so "Pull Books 1" finds the
      entry the book draws as "2. Pull Books 1". Capitals do not matter.
    * Nothing else is required. How much to carry is worked out live from your
      own backpack and your own carry weight.

The run checks all of that BEFORE it recalls anywhere, lists what is really in
your runebook folder if a rune name does not match, and stops. A mistyped rune
should not be something you find out an hour in with a full pack.


USE
---
Start it anywhere; the first thing it does is recall. Then leave it alone.

What the journal should show, in order:

    combine resource order books <version>      the copy that is loaded
    runes                                       each rune name, resolved
    'Deposit Book' -> 'Deposit Book' (page 1)
    Pull Books 1 - book 0x4000ABCD (1 of 2)     your own serial here
    book 0x4000ABCD holds 2184 order(s)         read from the book itself
    pack 14 of 500 item(s) used ... stone(s) carried ... takes 430
    100 / 430                                   progress, every 50 deeds
    depositing 430 deed(s) from book 0x...
    430 in on press 1
    430 deed(s) banked

`takes N` is the number that matters. It is the SMALLEST of PULL_BATCH, the
free slots in your pack, and what your carry weight allows - a deed is a stone
each, so weight usually runs out before slots do. The line says which.

STOPPING IT is safe at any point: press Stop in Razor. Whatever is in your
pack is deposited at the start of the next run, before any book is opened, so
nothing is stranded and no deed is ever thrown away.

TROUBLESHOOTING

    "serial 0x... did not resolve"
        You are not standing near that book, or its serial has changed. Run
        SETUP_MODE again to re-read it.
    "rune '...' not found"
        The rune name in the config is not what the runebook calls it. The
        line after it lists every rune the folder really has - copy from
        there.
    "N press(es) in a row took nothing out"
        Almost always a full pack rather than an empty book. Check the
        pack/weight line above it; lower PULL_BATCH if your pack is smaller
        than this expects.
    "deed(s) would not go in ... the deposit book is full"
        It holds 100,000. Point DEPOSIT_BOOK_SERIAL at another one.
    "none of them is a resource order"
        Something else deed-shaped is in your pack - a taming order, say.
        Harmless; it is named and left alone.
    The version line is not the one you just saved
        Razor caches the script. Reload in the Scripting tab.


WHAT IS VERIFIED RATHER THAN ASSUMED
------------------------------------
    withdrawing   the pack is diffed around every press. No new deed means
                  that button does not withdraw an order, and the run stops
                  pressing rather than carrying on through an empty loop.
    depositing    "Fill from backpack" is rate-limited on this shard and a
                  refused press is SILENT - the button takes the click, the
                  window behaves, and nothing moves. Every press is checked by
                  counting what is left in the pack, and the server's own
                  "wait N seconds" is obeyed when it says one.
    the books     addressed by SERIAL and only by serial. See find_book: there
                  is deliberately no nearest-match-by-graphic fallback.
    the runes     read out of the runebook before the first recall.

WHAT IT NEVER TOUCHES
---------------------
Nothing below the order list's withdraw base is ever pressed. The docs
disagree about the low footer buttons on that gump - one mapping has 3 as
"Fill from backpack", the confirmed one has it as PURGE, a bulk delete - so
the id range is the guard rather than a comment asking the next person to be
careful. The book's own `Withdrawal Amount` box, `Add`, `Purge` and `Rename
Book` are all left alone; orders come out through the row buttons only.

CARRIED CODE
------------
Everything from "CONFIG - CARRIED" down to "THE JOB" is lifted verbatim from
Scripts/resource_order_runner.py 2026-11-02.1 - the runebook navigation, the
gump reading, the order-list id derivation, the fill rate limit and the
journal reader. Verbatim on purpose: those bodies carry fixes that cost live
debugging rounds, and retyping them is how a script ends up running the
version of a function nobody remembers changing. Re-sync them with a diff,
never by hand - tests/test_combine_ro_books.py fails if they drift.

See docs/resource-order-book-gump.md for the gump map this is built on,
docs/account-runebook-gump.md for the runebook, and
docs/combine-ro-books-handoff.md for the design notes.
"""

import re
import time


# Printed at startup. Bump it with every change that goes out, so the first
# line in the journal says which copy is actually loaded - Razor caches the
# script, so a Reload in the Scripting tab is needed even after the file
# changes on disk.
SCRIPT_VERSION = "2026-11-02.2"


# =============================================================================
# 1. SETUP MODE  -  turn this on once and it writes the rest for you.
# =============================================================================
# True  = move nothing. Ask you to click your books, read your pack's limits,
#         list your runebook, and print a config block to paste in.
# False = do the job.
SETUP_MODE = False


# =============================================================================
# 2. YOUR BOOKS  -  the serials SETUP_MODE reads for you.
# =============================================================================
# THE SHARED COPY OF THIS SCRIPT HAS EXAMPLES HERE, NOT REAL SERIALS. A serial
# is specific to one shard and one item; nobody else's would work, and leaving
# somebody's real ones in a file that gets passed around only makes it look
# configured when it is not. 0x00000000 means "not set yet", and the run
# refuses to start and tells you to use SETUP_MODE.
#
# Everything between the SERIALS markers is per-machine. tools/sync_serials.py
# swaps this block for the copy kept outside the repo when it deploys, so your
# own serials survive an update and never travel with the script. Keep your
# edits INSIDE the markers.

# >>> SERIALS
# The one book everything ends up IN.
DEPOSIT_BOOK_SERIAL = 0x00000000

# The books to empty, grouped by the rune that gets you to them.
#
#   point   the rune name, exactly as section 3 explains
#   books   every book at that stop, in the order you want them done
#
# Books at the same stop share a recall: the trip happens once per load, not
# once per book. Each book is emptied completely before the next is touched,
# so a run you stop part way leaves one book half done rather than five.
#
# Add or remove stops freely - two is not special. One stop with one book is a
# perfectly good configuration.
PULL_STOPS = [
    {"point": "Pull Books 1", "books": [0x00000000, 0x00000000]},
    {"point": "Pull Books 2", "books": [0x00000000]},
]
# <<< SERIALS

# What a resource order book looks like. Used only by SETUP_MODE, to warn you
# that you clicked something else - the job itself goes by serial alone.
BOOK_ID = 0x2259


# =============================================================================
# 3. YOUR RUNEBOOK  -  where the runes live.
# =============================================================================
# The ACCOUNT runebook, the one `[ar` opens - not a runebook in your pack.
#
# Make a folder in it, put one rune in it for each place you keep books, and
# name them here. A name is matched exactly first and as a substring second,
# so "Pull Books 1" finds the entry the book draws as "2. Pull Books 1", and
# capitals do not matter.
#
# COMBINE_FOLDER is a list because folders nest: ["RO", "Combine"] means the
# Combine folder inside the RO folder.
COMBINE_FOLDER = ["CombineRO"]

# The rune that gets you to DEPOSIT_BOOK_SERIAL.
DEPOSIT_POINT = "Deposit Book"

# "Resource Orders..." on the book's own window - the button that opens the
# order list. The list's own ids are NOT fixed and are worked out live; this
# one is on the book window, which nobody reorders.
BOOK_ORDERS_BUTTON = 1


# =============================================================================
# 4. HOW MUCH TO CARRY  -  usually safe to leave alone.
# =============================================================================
# Deeds to aim for per trip. The real ceiling is worked out live from your
# backpack and your carry weight and the SMALLEST of the three wins, so this
# is a target rather than a promise. Lower it if your pack is small.
PULL_BATCH = 450

# Used only when your backpack's own tooltip will not load. The live figure is
# read out of it ("Contents: 12/500"), so a character with a different pack
# gets their own number without this being touched.
PACK_LIMIT_FALLBACK = 500

# Item slots kept free. The deposit press itself needs none; this is headroom
# for anything else that lands in the pack mid-trip, because a full pack stops
# the book handing deeds over and from in game that looks exactly like the
# script having quietly stopped.
PACK_SLOT_SAFETY = 20

# A resource order deed weighs 1 stone - confirmed from a live deed, see
# docs/resource-order-book-gump.md. 450 of them is 450 stones against a limit
# that is 530 on a 140-strength character, so WEIGHT is usually what binds
# first, not the item slots. SETUP_MODE prints your own two numbers.
DEED_STONES = 1
WEIGHT_SAFETY = 30


# =============================================================================
# 5. PACE AND PATIENCE  -  leave these unless something is timing out.
# =============================================================================
# How long to wait for the backpack to report its new contents after a press.
# The deed arrives late enough that the container snapshot lies about it, so
# this wait is what the pack diff is measured after. Same figure the filler
# uses; it lives here because none of the carried helpers reads it.
CONTENTS_TIMEOUT_MS = 4000

# Settle after each row press. Paid 450 times a trip, so the general SETTLE_MS
# would add minutes per load for no benefit: one withdrawal is one press and
# one item arriving, not the three-press round trip the filler's pulls make.
PULL_SETTLE_MS = 500

# Presses of "Fill from backpack" per deposit stop. More than one is normal -
# the button is rate-limited and the retry is what makes the cooldown numbers
# safe to be wrong about.
DEPOSIT_RETRIES = 8

# Row presses in a row that take nothing out of the book before this gives up
# on it. One is not enough: a single press can be lost to lag. Three in a row
# means the book is not handing deeds over, and the usual reason is a full
# pack rather than an empty book.
PULL_STALL_LIMIT = 3

# Trips per book before moving on. 0 = until the book reports empty, which is
# what this is for.
#
# SET THIS TO 1 FOR YOUR FIRST RUN. It stops after one trip per book, which
# exercises the whole circuit - pull, recall, deposit, recall - without
# committing your evening to it.
MAX_LOADS_PER_BOOK = 0

# Hue of the targeting prompt SETUP_MODE puts on screen.
SETUP_PROMPT_HUE = 0x0480


# =============================================================================
# CONFIG - CARRIED, and the helpers that read it
# =============================================================================
# Everything from here to "THE JOB" is lifted VERBATIM from
# resource_order_runner.py 2026-11-02.1. Do not edit it by hand: diff it
# against that file instead, so a fix made there can be carried here whole -
# tests/test_combine_ro_books.py fails if any of it drifts.
#
# Some of these values are tuned for the filler's job rather than this one,
# SETTLE_MS in particular, and are left alone on purpose so the diff stays
# clean. The settings you would actually change are all above.

# =============================================================================
# CONFIG - THE BOOK'S GUMPS
# =============================================================================
# Mapped from live dumps - see docs/resource-order-book-gump.md.

BOOK_GUMP = 0x06ABCE12


BOOK_FILL_BUTTON = 5            # "Fill from backpack" -> deposits deeds held


# Which server fill timer that button spends - see FILL_RATE_LIMITED. The
# patch notes rate "the Fill from backpack button in a key, stash or list
# window" at about once a second, and the order book is a list window, so
# "key" is the reading. If deeds still go missing on the first press, try
# "master": the retry will cover either way, this only decides how long the
# script waits BEFORE finding out.
BOOK_FILL_TIMER = "key"


# The order list's gump id. A HINT, not a fact - see orders_gump().
#
# It was 0xB2F21F1A and is 0xC5F60B43 as of 2026-09-13. Razor derives this id
# from the gump the server sends, so CHANGING THE COLUMNS CHANGES IT. The book
# window's id has not moved because its layout has not; the list's has, twice.
#
# When it is wrong nothing says so usefully: WaitForGump waits out its timeout
# on a window that is not coming, the script reports "The order list never
# opened", and tidy_gumps then closes the real list as a stray window. That is
# exactly what the 2026-09-13 journal showed, with the real id printed in the
# "closed 2 stray window(s)" line.
ORDERS_GUMP_HINT = 0xC5F60B43


# What the order list says that nothing else does. Matched case-insensitively
# against the gump's text, and BOTH are required: the book's own window also
# carries the words "Resource Orders", on the button that opens the list.
ORDERS_SIGNATURE = ["Displayed:", "Contents:"]


# ---------------------------------------------------------------------------
# THE IDS ON THIS GUMP ARE NOT FIXED. From the server admin's button list,
# verified live 2026-09-14 (StashEntryGump, item 0x2259 hue 1271):
#
#     control button  = ORDERS_CONTROL_BASE + ORDERS_COLUMN_STRIDE*col + type
#     filter field id = col
#     withdraw base   = ORDERS_CONTROL_BASE + ORDERS_COLUMN_STRIDE*col_count
#     row i           = withdraw base + i        (15 rows per page)
#     row i details   = withdraw base + 100000 + i
#
# Anyone can reorder or remove a column, and doing either RENUMBERS EVERY ID
# AFTER IT. So the ids are computed from the live column order by orders_ids()
# and these are only the arithmetic plus the fallback - see that function.
#
# What this replaced, and why it mattered:
#
#   ORDERS_SORT_AMOUNT_BUTTON was 21, captured from the Gump Inspector on
#   2026-08-22 when the columns were laid out differently and the stride was
#   10. Under the current layout 21 is 10 + 6*1 + 5 - the REMOVE button on the
#   Completed column. The admin's note calls this out by name: "Button 21 was
#   the old ListEntryGump sort id - stale scripts strip the book one pass at a
#   time." This script was one of them.
#
#   ORDERS_COMPLETED_SUBMIT was 52, which is now 40 + 12 - WITHDRAW ROW 12.
#   Every attempt to filter for finished orders was pulling whichever deed
#   happened to be twelfth out of the book instead.
#
# Neither failed loudly. That is the whole problem with a hardcoded button id.
ORDERS_CONTROL_BASE = 10


ORDERS_COLUMN_STRIDE = 6


ORDERS_DETAILS_OFFSET = 100000


ORDERS_TYPE_SORT_ASC = 1        # the arrow that SAYS "desc" - the arrows lie


ORDERS_TYPE_FILTER = 2


ORDERS_TYPE_REMOVE = 5


# The column order of THIS book, used when the live header row cannot be read
# whole. CONFIRMED BY A LIVE BUTTON CAPTURE, 2026-09-13: pressing 17 sorted
# Amt To Gather lowest-first, and 17 = 10 + 6*1 + 1, which puts Amt To Gather
# at column index 1.
#
# NOT the admin's published order. Theirs reads Item / Completed / Amt To
# Gather / Amt Gathered / Value Per, which would make that sort 23 - and the
# capture says otherwise. They said as much in the note: "CURRENT COLUMN ORDER
# (not the declared order - anyone can reorder it)". It was their book.
#
# This order is the one the 2026-07-27 dump recorded, so this book has never
# been reordered; only the ids under it changed, when the stride went 10 -> 6.
ORDERS_COLUMNS_EXPECTED = ["Item", "Amt To Gather", "Amt Gathered",
                           "Value Per", "Completed"]


# Buttons and fields whose meaning has been CONFIRMED IN GAME, from the Gump
# Inspector on gump 0xC5F60B43, 2026-09-13. Checked at startup against what the
# column order derives - they are the only cross-check there is on the whole
# derivation, and a silent disagreement means pressing the wrong thing.
#
#   ("what", expected value, how it was confirmed)
ORDERS_CONFIRMED = [
    ("amount_sort", 17,
     "pressing 17 sorted Amt To Gather lowest-first"),
    ("withdraw_base", 40,
     "pressing 40 withdrew the top row"),
    ("item_field", 0,
     'the Item filter "Bloodwood Boards" came back in Text ID 0'),
    ("column_count", 5,
     "the response carried Text IDs 0-4, one per column"),
]


# What a header cell may read for each column. "Item" was called "Name" in the
# 2026-07-27 dump, and a rename must not read as "the column is gone".
ORDERS_HEADER_ALIASES = [
    ("Item", ["Item", "Name"]),
    ("Completed", ["Completed", "Complete", "Done"]),
    ("Amt To Gather", ["Amt To Gather", "Amount To Gather", "To Gather"]),
    ("Amt Gathered", ["Amt Gathered", "Amount Gathered", "Gathered"]),
    ("Value Per", ["Value Per", "Value", "Value Each"]),
]


# NEVER pressed, whatever else happens. 3 is Purge, which opens a BULK DELETE
# gump - there is no version of this script's job that wants it. The per-column
# REMOVE buttons are refused too, but those are computed rather than listed
# because their ids move with the layout.
ORDERS_NEVER_PRESS = [3]


# Check a button was actually DRAWN before pressing it. The admin's list says
# pressing one the server did not draw disconnects you, and two of the buttons
# this script uses are conditionally drawn: Previous Page is absent on page 0
# and Next Page on the last page.
ORDERS_VERIFY_DRAWN = True


# =============================================================================
# CONFIG - THE ACCOUNT RUNEBOOK
# =============================================================================
# Same values harvest_runner.py and diag_bods.py use. Server-side paging.

AR_COMMAND = "[ar"


AR_GUMPID = 0xC395ADB4


AR_NEXT_PAGE_BUTTON = 504


AR_PREV_PAGE_BUTTON = 503


AR_ROOT_BUTTON = 5


AR_CONTROL_BUTTONS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 500, 503, 504]


AR_ENTRY_BUTTON_MIN = 10


AR_ENTRY_BUTTON_MAX = 499


AR_GATE_OFFSET = 30000


AR_MAX_PAGES = 20


MIN_MANA_TO_TRAVEL = 20


# =============================================================================
# CONFIG - TIMINGS (ms unless named otherwise)
# =============================================================================

# =============================================================================
# CONFIG - WORLD SAVE, AND STRAY WINDOWS
# =============================================================================

# Stop working while the shard saves. Everything freezes during a save, so an
# action sent into one is simply lost - the gump never answers, the target
# never lands, and the step is scored as a failure it did not deserve.
WORLD_SAVE_PAUSE = True


# Matched case-insensitively against NEW journal lines only, via a timestamp
# cursor - never Search, which scans the whole buffer and would re-fire on the
# same warning every time it was called.
#
#     System: The world will save in 30 seconds
WORLD_SAVE_PHRASES = [
    "the world will save in",
    "world save in",
]


# How long to sit still, measured from WHEN THE WARNING WAS SEEN - not from
# when the pause starts. The warning gives 30 seconds' notice, so 45 covers the
# countdown plus the save itself. If the warning is noticed late the remaining
# wait shrinks to match, which is correct: that time has already passed.
WORLD_SAVE_PAUSE_MS = 45000


# How often to look at the journal while waiting one out.
WORLD_SAVE_POLL_MS = 500


# Close windows the script is finished with, instead of leaving them stacked up
# on screen. A lap opens the book, the order list, two chests, the runecrafting
# storage and one gump per deposit stop; before this, only the book and the
# order list were ever closed, and only when the lap had filled something.
CLOSE_STRAY_GUMPS = True


GUMP_TIMEOUT_MS = 10000


PROPS_TIMEOUT_MS = 1500


SETTLE_MS = 600


RECALL_SETTLE_MS = 2500


MEDITATE_TIMEOUT_S = 90


# ---------------------------------------------------------------------------
# FILL RATE LIMITS - shard change announced 2026-09-11
#
# From the patch notes, which are the source for these two numbers:
#
#   "Fill from backpack on a storage key (the Refill from stock menu entry, or
#    the Fill from backpack button in a key, stash or list window) now works
#    about once per second. Refill from stock on your Master Keys runs about
#    once every 3 seconds. Clicking again sooner does nothing extra and tells
#    you how long to wait."
#
# "Does nothing extra" is the dangerous half. A refused fill is not an error -
# the click goes out, the window behaves, and the stock simply does not move -
# so without a gate the script presses, sees nothing happen, and carries on as
# though it had worked.
#
# TWO timers, not one: the notes describe them separately, and say the Auto
# Looter's overweight filling shares the Master Keys one. So each fill declares
# which it spends.
FILL_RATE_LIMITED = True


# A little over the stated rates. The margin is deliberate - "about" once per
# second is not a promise, and being 200ms early costs the whole fill while
# being 200ms late costs 200ms.
FILL_KEY_COOLDOWN_MS = 1200         # storage keys, stashes, list windows


FILL_MASTER_COOLDOWN_MS = 3300      # Master Keys


# THE SERVER'S REFUSAL, read off the journal 2026-09-12:
#
#     "You must wait 0.4 more seconds before you can fill from backpack"
#
# What is stored here is the part that DOES NOT CHANGE. The full line was
# pasted in first and it carried the 0.4 with it - which matches a 0.4-second
# refusal and nothing else, so a two-second one would have sailed straight
# past unrecognised. The number is read separately by seconds_in().
#
# Matched as a substring, case-insensitively.
FILL_WAIT_MESSAGES = [
    "before you can fill from backpack",     # confirmed, the order book
]


# The same refusal by SHAPE, for the wordings that have not been seen yet - the
# Master Keys and the storage keys presumably say something similar about
# "refill from stock", but nobody has read those lines, so they are not typed
# in here as though they had been.
#
# Note the gap in the middle: the real message reads "wait 0.4 MORE
# seconds", and the first version of this pattern required the number to butt
# straight up against "second". It therefore failed to match the one line it
# was written for. Checked against the real text now, and against the
# near-misses that must NOT match.
#
# Set to "" to turn it off and rely on FILL_WAIT_MESSAGES alone.
FILL_WAIT_PATTERN = r"wait\s+(\d+(?:\.\d+)?)[^.\d]{0,24}?second"


# An extra cushion on top of whatever wait is worked out, requested 2026-09-12
# after the book kept being refused by 0.4 seconds.
#
# It exists because the script CANNOT see every fill that spends a timer. The
# patch notes are explicit: "The Auto Looter's overweight key filling shares
# the Master Keys timer, so a manual refill right after an automatic one may
# tell you to wait." An automatic fill happens with no journal line the script
# is watching and no call it makes - so no amount of tracking its own presses
# will predict it, and the only defences are a cushion and a retry.
#
# Set to 0 to get the time back once the refusals stop; the retry still covers
# it.
FILL_EXTRA_PAUSE_MS = 700


# Print every journal line that arrives in the FILL_REPLY_WINDOW_MS after a
# fill. That is how the line above gets read off the game. Turn it off once
# FILL_WAIT_MESSAGES is filled in.
FILL_REPORT_REPLY = True


FILL_REPLY_WINDOW_MS = 1500


# How many journal lines to keep for that report. Held in a ring buffer that
# anything may read WITHOUT consuming - the cursor can only be read once, and
# a second reader would steal lines from the world-save watcher.
JOURNAL_KEEP_LINES = 40


# =============================================================================
# SERVER MESSAGES
# =============================================================================
# Checked against the shard as they are confirmed. Annotate with the cliloc
# number once known.

MSG_NO_MANA = ["you don't have enough mana", "insufficient mana"]


# =============================================================================

HUE_INFO = 0x03B2


HUE_GOOD = 0x0044


HUE_WARN = 0x0035


HUE_BAD = 0x0021


HUE_STEP = 0x0480


def log(text, hue=HUE_INFO):
    Misc.SendMessage("[RO] " + str(text), hue, False)


def rule(text):
    log("==== %s ====" % text, HUE_STEP)


# ---------------------------------------------------------------------------
# Compatibility shims - these signatures have changed between builds.
# ---------------------------------------------------------------------------

def chat_say(text):
    try:
        Player.ChatSay(0, text)
    except TypeError:
        Player.ChatSay(text)


def gump_lines(gump_id, data_only=False):
    """The gump's strings, in layout order. [] when there is no gump.

    The two-argument form is tried first and the one-argument form is the
    fallback - the signature has had `dataOnly` throughout, but a TypeError
    shim costs nothing and Razor has moved signatures between builds before.

    A NULL return is treated as "no gump", not as an error. GetLineList returns
    null for a gump id the client does not have open, and `list(None)` raises
    TypeError deep inside whatever was asking - which is a traceback about
    iteration rather than a message about a window that is not there.
    """
    try:
        raw = Gumps.GetLineList(gump_id, data_only)
    except TypeError:
        try:
            raw = Gumps.GetLineList(gump_id)
        except Exception:
            return []
    except Exception:
        return []
    return list(raw or [])


def has_gump(gump_id):
    try:
        return bool(Gumps.HasGump(gump_id))
    except TypeError:
        return bool(Gumps.HasGump()) and Gumps.CurrentGump() == gump_id


def raw_layout(gump_id):
    try:
        return Gumps.GetGumpRawLayout(gump_id) or ""
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Stray windows
# ---------------------------------------------------------------------------

def tidy_gumps(keep=(), why=""):
    """Close every open gump except the ids in `keep`. Returns how many.

    A lap opens the book, the order list, both chests, the runecrafting storage
    and one gump per deposit stop. Only the book and the order list were ever
    closed, and only on the path where the lap had filled something - so an
    unattended run came back to a screen stacked with windows, and every one of
    them is a chance for Gumps.WaitForGump to answer the wrong one, since it
    returns True for a gump that is ALREADY open.
    """
    if not CLOSE_STRAY_GUMPS:
        return 0
    keep_ids = set(int(k) for k in keep)
    try:
        open_ids = [int(g) for g in (Gumps.AllGumpIDs() or [])]
    except Exception as err:
        log("could not list open gumps: %s" % err, HUE_WARN)
        return 0

    closed = []
    for gump_id in open_ids:
        if gump_id in keep_ids:
            continue
        try:
            Gumps.CloseGump(gump_id)
            closed.append(gump_id)
        except Exception:
            pass

    if closed:
        Misc.Pause(SETTLE_MS)
        log("closed %d stray window(s)%s: %s"
            % (len(closed), " (%s)" % why if why else "",
               ", ".join("0x%X" % g for g in closed[:8])))
    return len(closed)


# ---------------------------------------------------------------------------
# World save
#
# A timestamp cursor, not Search + Clear. Search scans the whole buffer, so one
# warning would re-fire on every call for the rest of the run; and travel_to
# calls Journal.Clear() for its own mana check, which would throw the warning
# away before it was ever seen.
# ---------------------------------------------------------------------------

_journal_cursor = [0.0]


_save_seen_at = [0.0]


# Every journal line scan_journal has seen lately, as (when, text). Read freely
# - reading this consumes nothing, which is the point: the cursor itself can
# only be read once and belongs to scan_journal alone.
_recent_lines = []


# The last "you must wait" the server sent, if FILL_WAIT_MESSAGES knows the
# wording yet. "seconds" is whatever number was in the line.
_fill_wait = {"at": 0.0, "text": "", "seconds": 0.0}


# When each server-side fill timer was last spent. The shard runs two - one for
# storage keys and one for Master Keys - so the script tracks two.
_last_fill = {"key": 0.0, "master": 0.0}


def prime_journal_cursor():
    """Start the cursor at NOW, so lines from before the run are ignored."""
    try:
        for entry in Journal.GetJournalEntry(0.0) or []:
            stamp = float(getattr(entry, "Timestamp", 0.0) or 0.0)
            if stamp > _journal_cursor[0]:
                _journal_cursor[0] = stamp
    except Exception:
        _journal_cursor[0] = 0.0


def new_journal_entries():
    """Journal lines that have appeared since the last call."""
    try:
        entries = Journal.GetJournalEntry(_journal_cursor[0])
    except Exception:
        return []
    fresh = []
    for entry in entries or []:
        stamp = float(getattr(entry, "Timestamp", 0.0) or 0.0)
        if stamp > _journal_cursor[0]:
            _journal_cursor[0] = stamp
        fresh.append(entry)
    return fresh


def scan_journal():
    """One pass over the new journal lines, feeding EVERY passive reader.

    Reading the journal CONSUMES it - new_journal_entries advances the cursor -
    so there can only ever be one reader. Two would steal lines from each other
    and both would miss things at random, which is the sort of fault that shows
    up once a week and cannot be reproduced.

    Every line is also kept in a small ring buffer that anything may read
    WITHOUT consuming, which is how the fill reply gets reported without
    becoming a second reader.

    Returns True if a NEW world-save warning was seen in THIS pass. That is an
    edge, not a level, and the distinction is load-bearing: poll_world_save is
    an edge trigger, and returning "a warning is outstanding" instead would
    have it re-fire on every call for the rest of the run - which is the exact
    fault the timestamp cursor exists to avoid.
    """
    saw_save = False
    for entry in new_journal_entries():
        text = str(getattr(entry, "Text", "") or "").strip()
        if not text:
            continue

        _recent_lines.append((time.time(), text))
        if len(_recent_lines) > JOURNAL_KEEP_LINES:
            del _recent_lines[:-JOURNAL_KEEP_LINES]

        low = text.lower()

        if WORLD_SAVE_PAUSE:
            for phrase in WORLD_SAVE_PHRASES:
                if phrase.strip().lower() in low:
                    _save_seen_at[0] = time.time()
                    log("world save announced: %s" % text[:60], HUE_WARN)
                    saw_save = True
                    break

        if fill_refusal(text):
            _fill_wait["at"] = time.time()
            _fill_wait["text"] = text
            _fill_wait["seconds"] = seconds_in(text)
            log("fill refused: %s" % text[:80], HUE_WARN)

    return saw_save


def fill_refusal(text):
    """Is this the server refusing a fill and saying how long to wait?

    Two ways of recognising it, and neither invents a shard string:

      * FILL_WAIT_MESSAGES - the exact line, once somebody has transcribed it
      * FILL_WAIT_PATTERN  - its SHAPE, which was reported from the game: a
                             number of seconds after the word "wait"

    The pattern exists because the wording is still unconfirmed but the
    structure is not, and waiting on the server's own number is worth far more
    than waiting on this script's guess at the rate.
    """
    low = (text or "").strip().lower()
    if not low:
        return False
    for phrase in FILL_WAIT_MESSAGES:
        phrase = phrase.strip().lower()
        if phrase and phrase in low:
            return True
    if FILL_WAIT_PATTERN:
        try:
            return bool(re.search(FILL_WAIT_PATTERN, low, re.I))
        except Exception:
            return False
    return False


def seconds_in(text):
    """The first number in a line, as seconds. 0.0 if there is none.

    The server's refusal says how long to wait. Reading the number out of it
    beats any fixed cooldown, because it is the server's own answer rather
    than this script's guess at one.
    """
    try:
        found = re.search(r"(\d+(?:\.\d+)?)", text or "")
        return float(found.group(1)) if found else 0.0
    except Exception:
        return 0.0


def recent_lines_since(when):
    """Journal lines seen since `when`. Does not consume anything."""
    return [text for stamp, text in _recent_lines if stamp >= when]


def poll_world_save():
    """Note a world-save warning. Safe to call anywhere, including in waits.

    Detection only - it never sleeps. Acting on it from inside a wait would
    recurse through whatever was already waiting; the caller decides when it is
    safe to stand still. Returns True if a NEW warning was seen.
    """
    saw = scan_journal()
    if not WORLD_SAVE_PAUSE:
        return False
    return saw


def wait_out_world_save():
    """Sit still if a save was announced. True if it actually waited.

    Called at SAFE POINTS only - between orders, between stops, before a
    recall - never in the middle of one. The deadline is measured from when the
    warning was seen, so noticing it late shortens the wait instead of adding
    to it.
    """
    poll_world_save()
    if not _save_seen_at[0]:
        return False

    deadline = _save_seen_at[0] + (WORLD_SAVE_PAUSE_MS / 1000.0)
    _save_seen_at[0] = 0.0
    if time.time() >= deadline:
        return False        # the warning was old news; nothing left to wait

    log("pausing %.0fs for the world save" % (deadline - time.time()),
        HUE_WARN)
    while time.time() < deadline:
        Misc.Pause(WORLD_SAVE_POLL_MS)
        if poll_world_save():
            # A second warning during the pause - push the deadline out rather
            # than resuming into the save it is announcing.
            deadline = _save_seen_at[0] + (WORLD_SAVE_PAUSE_MS / 1000.0)
            _save_seen_at[0] = 0.0
    log("world save over - resuming", HUE_GOOD)
    return True


def fill_cooldown_ms(timer):
    """How long that server timer wants between fills."""
    return (FILL_MASTER_COOLDOWN_MS if timer == "master"
            else FILL_KEY_COOLDOWN_MS)


def fill_gate(timer, label):
    """Wait until `timer` will accept another fill. Returns what it waited.

    The whole reason this exists: a refused fill is NOT an error. The click
    goes out, the window behaves, and the stock simply does not move - so
    without this the script presses, sees nothing happen, and carries on as
    though it had worked.

    If the server has told us how long to wait, that wins over the configured
    cooldown. It is the server's own answer rather than this script's guess at
    one, and it is right even when the shard retunes the rate again.

    THE CUSHION IS A FLOOR MEASURED FROM NOW, not an addition to the ready
    time. That distinction is the whole of a bug: the first press of a lap is
    minutes after the last fill this script made, so `ready` sits far in the
    past and `ready + cushion` is still in the past - the cushion never
    happened, and the journal showed the book being refused with no wait
    before it at all.

    It has to be unconditional because the timer is spent by things the script
    cannot see. The patch notes are explicit that the Auto Looter's overweight
    key filling shares the Master Keys timer, and the character arrives at
    Start Fill with a full pack every lap - so "nothing I did was recent" is
    no evidence at all that the server is ready.
    """
    if not FILL_RATE_LIMITED:
        return 0.0

    now = time.time()
    ready = _last_fill.get(timer, 0.0) + fill_cooldown_ms(timer) / 1000.0

    # A refusal the server actually sent beats the configured guess.
    if _fill_wait["at"] and _fill_wait["seconds"] > 0:
        told = _fill_wait["at"] + _fill_wait["seconds"]
        if told > ready:
            log("  server said to wait %gs - honouring that over the %gs "
                "cooldown" % (_fill_wait["seconds"],
                              fill_cooldown_ms(timer) / 1000.0), HUE_WARN)
            ready = told

    # The floor. Always at least this long before a fill, however quiet the
    # script's own timers look.
    floor = now + FILL_EXTRA_PAUSE_MS / 1000.0
    if floor > ready:
        ready = floor

    waited = ready - now
    if waited <= 0:
        return 0.0
    log("  waiting %.1fs for the %s fill timer (%s)"
        % (waited, timer, label))
    # Sliced, so the world-save watcher keeps reading while we stand here.
    deadline = time.time() + waited
    while time.time() < deadline:
        Misc.Pause(min(250, max(50, int((deadline - time.time()) * 1000))))
        scan_journal()
    return waited


def note_fill(timer):
    """Record that a fill just spent that timer."""
    _last_fill[timer] = time.time()
    # The refusal we were honouring, if any, is spent with it.
    _fill_wait["at"] = 0.0
    _fill_wait["seconds"] = 0.0


def report_fill_reply(label, since):
    """Listen for the server's reply to a fill, and optionally print it.

    THE LISTENING IS NOT OPTIONAL. Only the printing is. An earlier version
    returned early when FILL_REPORT_REPLY was off, which also skipped the scan
    - so turning the diagnostic off would have turned off the refusal detection
    with it, and the retry would have had nothing to react to. A switch labelled
    "print this" must not quietly decide whether the script can see.

    The printing is how FILL_WAIT_MESSAGES gets filled in: the exact wording is
    not known here, and a guessed server string is worse than none because it
    would match nothing and look like the message never appeared. Same shape as
    the granite hue report - the diagnostic writes its own table entry.
    """
    deadline = time.time() + FILL_REPLY_WINDOW_MS / 1000.0
    while time.time() < deadline:
        Misc.Pause(250)
        scan_journal()
    if not FILL_REPORT_REPLY:
        return []
    said = recent_lines_since(since)
    if said:
        log("  %s said:" % label)
        for text in said[-6:]:
            log("      %s" % text[:100])
        if not FILL_WAIT_MESSAGES:
            log("  ^ if one of those is the wait message, put it in "
                "FILL_WAIT_MESSAGES and the script will obey it exactly.",
                HUE_WARN)
    return said


def checkpoint(keep=(), why=""):
    """A safe point: wait out any save, then clear stray windows.

    In that order. Closing windows first would just have the save freeze the
    close packets.
    """
    waited = wait_out_world_save()
    tidy_gumps(keep, why)
    return waited


def props(item):
    try:
        Items.WaitForProps(item, PROPS_TIMEOUT_MS)
        return [str(p) for p in Items.GetPropStringList(item)]
    except Exception:
        return []


def spaced(raw):
    """Insert a space at each lower/digit -> upper seam.

    Tooltip properties arrive concatenated - "Level: 2Resource Type: Iron
    IngotsFilled: 24/500" - so lowercasing gives "ingotsfilled" and any regex
    ending in \\b silently fails to match.
    """
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", raw or "")


# ---------------------------------------------------------------------------
# Order deeds
# ---------------------------------------------------------------------------

# A real deed, from the Item Inspector on 2026-07-27:
#
#   Name:   A Resource Order Deed      ItemID: 0x14F0    Blessed, 1 stone
#   Container / Root Container: 1104416600 (= 0x41D40F58, the backpack)
#   Tooltip:
#       A Resource Order Deed
#       Blessed
#       Weight: 1 Stone
#       0 / 132 Valorite Granite ObtainedValued At: 400 Gold Each
#
# It carries NO "Resource Type:" or "Filled:" labels - those belong to taming
# orders. An earlier version of this parser looked for them, inferred from a
# comment in harvest_runner.py, and would have failed to read a single deed.
#
# Note the "ObtainedValued" seam: tooltip properties arrive concatenated, so
# spaced() has to run before any of this matches.
# A COMPLETED deed reads differently again - inspected 2026-07-27, serial
# 0x40565AF7, still ItemID 0x14F0 and still in the backpack (it is NOT consumed
# on completion, so it can be carried to the hand-in):
#
#       A Resource Order Deed
#       Blessed
#       Weight: 1 Stone
#       Order Fulfilled [1038 Copper Ingots]Valued At: 25 Gold Each
#
# So there are two shapes, and neither shares a single label with the other.
DEED_ID = 0x14F0


DEED_PROGRESS_RE = re.compile(r"(\d+)\s*/\s*(\d+)\s+(.+?)\s+Obtained\b", re.I)


DEED_DONE_RE = re.compile(
    r"Order\s+Fulfilled\s*\[\s*([\d,]+)\s+([^\]]+?)\s*\]", re.I)


def is_order_deed(item):
    """Recognised by its text, not its graphic.

    0x14F0 is the generic deed/writ graphic and other deeds share it, so the
    ItemID alone would sweep up anything else in the pack.
    """
    blob = " ".join([item.Name or ""] + props(item))
    if "resource order" in blob.lower():
        return True
    text = spaced(blob)
    return bool(DEED_PROGRESS_RE.search(text) or DEED_DONE_RE.search(text))


def pack_item_count():
    """(items, max_items) from the backpack's "Contents" line, or (0, 0).

    ServUO's Container.GetProperties puts both numbers in the container's own
    tooltip (cliloc 1073841 / 1072241 / 1050044, Server/Items/Container.cs), so
    the limit does not have to be configured to be right - a character with a
    different pack gets their own number.

    The count is TotalItems, which is RECURSIVE: UpdateTotals does
    `m_TotalItems += item.TotalItems + 1`. Everything in the order bag counts.
    That is exactly why this reads the tooltip instead of walking Contents,
    which only ever sees one level.

    The properties are ASKED FOR first. Read cold they come back empty whenever
    the client has not fetched them, which is what makes this unreadable
    mid-run. (0, 0) means "could not tell" - never "the pack is empty".
    """
    backpack = Player.Backpack
    if backpack is None:
        return 0, 0
    for _ in range(3):
        try:
            Items.WaitForProps(backpack, PROPS_TIMEOUT_MS)
            props = Items.GetPropStringList(backpack)
        except Exception:
            props = []
        for prop in props or []:
            if "Contents" in prop:
                nums = [int(x) for x in re.findall(r"\d+", prop)]
                if len(nums) >= 2:
                    return nums[0], nums[1]
        Misc.Pause(200)
    return 0, 0


def pack_serials():
    """Serials in the backpack, for diffing across a withdrawal.

    Backpack.Contains is a snapshot with the same staleness as any container's,
    so it is unioned with a direct query for the deed graphic. Without that, a
    freshly withdrawn deed could be missing from the diff and the withdrawal
    would look like it had failed - which is what stopped the run after its
    first order.
    """
    backpack = Player.Backpack
    if backpack is None:
        return set()
    seen = set()
    for item in list(getattr(backpack, "Contains", None) or []):
        seen.add(int(item.Serial))
    try:
        found = Items.FindAllByID(DEED_ID, -1, int(backpack.Serial), -1, False)
        for item in list(found or []):
            seen.add(int(item.Serial))
    except Exception:
        pass
    return seen


def layout_elements(layout):
    out = []
    for piece in re.findall(r"\{([^{}]*)\}", layout or ""):
        piece = piece.strip()
        if not piece:
            continue
        out.append({"kind": piece.split()[0].lower(),
                    "nums": [int(n) for n in re.findall(r"-?\d+", piece)]})
    return out


def parse_header(strings):
    """Counters from the top of the order list.

    "Contents: 8191/100000" is what the book holds; "Displayed: 125" is how many
    rows the current filter matched. Displayed == 0 means the filter term is not
    a name the book uses.
    """
    info = {}
    for line in strings:
        match = re.search(r"Contents:\s*(\d+)\s*/\s*(\d+)", line or "")
        if match:
            info["stored"] = int(match.group(1))
            info["capacity"] = int(match.group(2))
        match = re.search(r"Displayed:\s*(\d+)", line or "")
        if match:
            info["displayed"] = int(match.group(1))
    return info


# The order list's id, once it has been found. Below the config on purpose:
# this is runtime state, not a setting.
_orders_gump = [0]


def gump_carries(gump_id, phrases):
    """Does this gump's text contain every one of `phrases`?

    Every one, not any: the book's own window and the order list both say
    "Resource Orders", and telling them apart is the entire job.
    """
    if not gump_id:
        return False
    try:
        text = " | ".join(str(line or "") for line in gump_lines(gump_id))
    except Exception:
        return False
    low = text.lower()
    for phrase in phrases:
        phrase = str(phrase or "").strip().lower()
        if not phrase or phrase not in low:
            return False
    return True


def find_orders_gump():
    """The order list's gump id, found by WHAT IS ON IT. 0 if it is not open.

    Razor derives a gump's id from what the server sent, so changing the book's
    columns changes the id - it has moved twice now. A hardcoded one fails in
    the least helpful way available: WaitForGump waits out its full timeout on
    a window that is never coming, the caller reports "the order list never
    opened", and tidy_gumps then closes the real list as a stray.

    Looked for in the order that costs least: the one already found, then the
    configured hint, then every open gump.
    """
    for known in (_orders_gump[0], ORDERS_GUMP_HINT):
        if known and has_gump(known) and gump_carries(known, ORDERS_SIGNATURE):
            _orders_gump[0] = known
            return known

    try:
        open_ids = [int(g) for g in (Gumps.AllGumpIDs() or [])]
    except Exception as err:
        log("could not list open gumps while looking for the order list: %s"
            % err, HUE_WARN)
        return 0

    for gump_id in open_ids:
        if not gump_carries(gump_id, ORDERS_SIGNATURE):
            continue
        if gump_id != _orders_gump[0]:
            log("the order list is gump 0x%X (the hint says 0x%X). Found it by "
                "its contents; update ORDERS_GUMP_HINT to save the search."
                % (gump_id, ORDERS_GUMP_HINT), HUE_WARN)
        _orders_gump[0] = gump_id
        return gump_id
    return 0


def wait_for_orders_gump(timeout_ms):
    """Wait for the order list, WHATEVER id it comes back under.

    WaitForGump can only wait on one id, and the id is the thing that moved -
    so the cheap wait on the hint goes first (it does all the waiting when
    nothing has changed) and the poll behind it covers the case where it has.
    """
    Gumps.WaitForGump(ORDERS_GUMP_HINT, min(1500, int(timeout_ms)))
    deadline = time.time() + int(timeout_ms) / 1000.0
    while time.time() < deadline:
        if find_orders_gump():
            return True
        Misc.Pause(250)
    return bool(find_orders_gump())


def orders_gump():
    """The order list's id. Never 0 - callers pass it straight to has_gump.

    Cached while the window stays open, because the search reads every open
    gump's text and this is asked for on nearly every line of the order work.
    """
    cached = _orders_gump[0]
    if cached and has_gump(cached):
        return cached
    return find_orders_gump() or ORDERS_GUMP_HINT


def report_open_gumps(why):
    """Name every open gump and its first line. The diagnostic for "the window
    I wanted is not the window that opened", which otherwise costs a round trip
    with the user to answer."""
    try:
        open_ids = [int(g) for g in (Gumps.AllGumpIDs() or [])]
    except Exception:
        open_ids = []
    if not open_ids:
        log("  %s: no gumps are open at all." % why, HUE_WARN)
        return
    log("  %s: %d gump(s) open -" % (why, len(open_ids)), HUE_WARN)
    for gump_id in open_ids[:8]:
        lines = [str(l or "").strip() for l in gump_lines(gump_id)]
        lines = [l for l in lines if l][:3]
        log("    0x%X  %s" % (gump_id, " | ".join(lines) or "(no text)"),
            HUE_WARN)


def layout_text_cells(gump_id):
    """(x, y, text) for every text cell on a gump, paired BY ORDER.

    NOT by the text id in the layout. Razor drops empty strings out of a gump's
    string table without leaving a gap, so one blank cell shifts every later id
    down by one - see CLAUDE.md and docs/resource-order-book-gump.md. Pairing by
    element order is the only safe reading, and GetLineList returns exactly one
    entry per text/croppedtext element in layout order.
    """
    lines = gump_lines(gump_id)
    cells = []
    index = 0
    for el in layout_elements(raw_layout(gump_id)):
        if el["kind"] not in ("text", "croppedtext"):
            continue
        text = lines[index] if index < len(lines) else ""
        index += 1
        if len(el["nums"]) >= 2:
            cells.append((el["nums"][0], el["nums"][1],
                          str(text or "").strip()))
    return cells


def header_alias(text):
    """Which column a header cell names, or None.

    Aliased because the book has renamed this column already: the 2026-07-27
    dump called it "Name" and the 2026-09-14 layout calls it "Item". A rename
    must not read as "the column is gone".
    """
    low = (text or "").strip().lower()
    for canon, names in ORDERS_HEADER_ALIASES:
        for name in names:
            if low == name.strip().lower():
                return canon
    return None


def orders_column_order():
    """The column names in X order, read off the live gump.

    THE IDS ARE NOT FIXED - they come from the column layout, and anyone can
    reorder or remove a column, which renumbers every id after it. The server
    admin's instruction is explicit: read the header row, sort by X, recompute.
    Do not guess.

    Returns [] when the gump cannot be read, which every caller treats as
    "fall back to the published layout" rather than as an empty book.
    """
    cells = layout_text_cells(orders_gump())
    if not cells:
        return []

    # Group the header cells by row, then take the row that names the most
    # columns. Anchoring on one particular label does not work: the cell
    # contents are order data too, and "Completed" appears in every row of the
    # Completed column.
    rows = {}
    for x, y, text in cells:
        canon = header_alias(text)
        if canon is None:
            continue
        rows.setdefault(y, []).append((x, canon))
    if not rows:
        return []

    best = max(rows.values(), key=len)
    seen, order = set(), []
    for _x, canon in sorted(best):
        if canon not in seen:
            seen.add(canon)
            order.append(canon)

    # A PARTIAL READ IS REFUSED. GetLineList does not always hand back every
    # header cell - a live dump of this book returned "Item, 1v, Amt Gathered,
    # Completed" for a window whose header plainly reads Item / Amt To Gather /
    # Amt Gathered / Value Per / Completed.
    #
    # Trusting three of five names is not a smaller answer, it is a WRONG one:
    # Completed would come out as column 2 instead of 4, so the finished-order
    # filter would be pressed on Amt Gathered, return nothing, and read as "no
    # finished orders" rather than as a mistake. Unidentified must mean
    # invisible, never mistaken for something else.
    #
    # The filter boxes are the count that cannot be partial - there is exactly
    # one per column, and they are layout elements rather than strings.
    boxes = orders_column_count()
    if boxes and len(order) != boxes:
        say_once("header-short-%d-%d" % (len(order), boxes),
                 "read %d column header(s) off a list with %d filter box(es) - "
                 "the header row did not come back whole, so the confirmed "
                 "order is used instead. Read: %s. This is expected and "
                 "harmless: every button is checked against ORDERS_CONFIRMED "
                 "at startup." % (len(order), boxes, order or "nothing"),
                 HUE_WARN)
        return []
    return order


def orders_column_count():
    """How many columns the list has, counted from its filter boxes.

    One text entry per column, and they are layout ELEMENTS rather than
    strings - so unlike the header labels they cannot come back half-read.
    That makes this the cross-check on everything derived from the headers.

    0 means the layout could not be read, which every caller treats as "no
    opinion" rather than as "no columns".
    """
    return len([el for el in layout_elements(raw_layout(orders_gump()))
                if el["kind"] == "textentry"])


def orders_drawn_buttons():
    """Every button id the server actually drew on the order list.

    PRESSING A BUTTON THE SERVER DID NOT DRAW DISCONNECTS YOU. That is the
    admin's wording, and it is why this exists rather than a comment saying to
    be careful. Previous Page is not drawn on page 0 and Next Page is not drawn
    on the last page, so both are a real hazard on a list the script pages
    through.

    An empty set means the layout could not be read, and press_orders treats
    that as "cannot verify" rather than "nothing is drawn".
    """
    out = set()
    for el in layout_elements(raw_layout(orders_gump())):
        if el["kind"] == "button" and len(el["nums"]) >= 3:
            out.add(el["nums"][-1])
    return out


def orders_ids():
    """Every button and field id this script needs on the order list.

        control button  = ORDERS_CONTROL_BASE + stride*column + type
        filter field id = column index
        withdraw base   = ORDERS_CONTROL_BASE + stride*column_count

    Resolved from the LIVE column order when the gump can be read, and from
    ORDERS_COLUMNS_EXPECTED when it cannot. The fallback is the layout the
    admin published on 2026-09-14; it is right until somebody reorders a
    column, which is exactly the case the live read covers.
    """
    order = orders_column_order()
    source = "live"
    if not order:
        order = list(ORDERS_COLUMNS_EXPECTED)
        source = "published layout"

    def control(columns, name, kind):
        """The button for one column's control, or 0 if it has no such column.

        `columns` is passed in rather than closed over: the project's own
        unassigned-local check reads each function on its own, and a closure
        looks to it exactly like a name used before it is set. Being explicit
        costs one argument and keeps that check honest.
        """
        if name not in columns:
            return 0
        return (ORDERS_CONTROL_BASE
                + ORDERS_COLUMN_STRIDE * columns.index(name) + kind)

    base = ORDERS_CONTROL_BASE + ORDERS_COLUMN_STRIDE * len(order)
    ids = {
        "source": source,
        "columns": list(order),
        "item_field": order.index("Item") if "Item" in order else 0,
        "item_filter": control(order, "Item", ORDERS_TYPE_FILTER),
        "completed_field": (order.index("Completed")
                            if "Completed" in order else 0),
        "completed_filter": control(order, "Completed", ORDERS_TYPE_FILTER),
        # SORT ASC IS THE SMALLEST FIRST ONE, and the arrow lies about it: the
        # admin's note says the arrow that reads "desc" is the one that sorts
        # ascending. Smallest first is what maximises orders filled per lap.
        "amount_sort": control(order, "Amt To Gather", ORDERS_TYPE_SORT_ASC),
        "withdraw_base": base,
        "details_base": base + ORDERS_DETAILS_OFFSET,
        # Every column's REMOVE button, so none of them can ever be pressed by
        # accident. 21 was the old sort id and it removes the Completed column.
        "remove": set(ORDERS_CONTROL_BASE + ORDERS_COLUMN_STRIDE * i
                      + ORDERS_TYPE_REMOVE for i in range(len(order))),
        "field_ids": list(range(len(order))),
    }
    return ids


def confirmed_disagreements(ids):
    """Which confirmed captures the derived ids do NOT match.

    [] means everything lines up. Each entry is (what, wanted, got, how), so
    the caller can say what was expected and on whose authority.
    """
    out = []
    for what, want, how in ORDERS_CONFIRMED:
        if what == "column_count":
            got = len(ids["columns"])
        else:
            got = ids.get(what)
        if got != want:
            out.append((what, want, got, how))
    return out


def string_shift_note():
    """Whether the gump's string table came back short, and by how much.

    THE ROOT CAUSE of a page parsing fewer rows than it has buttons. Razor
    drops EMPTY strings out of the table without leaving a gap - confirmed in
    Razor/Network/Handlers.cs, where the read loop only advances its index when
    the string has length - so one blank cell costs a row and shifts every cell
    after it.

    Counting the text elements in the layout against the strings returned says
    so plainly, instead of leaving it to be inferred from a row count.
    """
    try:
        cells = len([el for el in layout_elements(raw_layout(orders_gump()))
                     if el["kind"] in ("text", "croppedtext")])
        strings = len(gump_lines(orders_gump()))
    except Exception:
        return "could not compare the layout with the string table."
    if not cells:
        return "the layout could not be read."
    if strings == cells:
        return ("%d text cell(s), %d string(s) - the table is whole, so the "
                "row count is short for some other reason." % (cells, strings))
    return ("%d text cell(s) but only %d string(s): the table is %d short, so "
            "every cell after the gap is paired with the wrong text. Razor "
            "drops empty strings without leaving a gap."
            % (cells, strings, cells - strings))


# Said once, not once per call. orders_ids() is asked on nearly every line of
# the order work, and a refused header read was filling the journal with the
# same sentence.
_said_once = set()


def say_once(key, text, hue=None):
    """Log `text` the first time `key` comes up, and never again."""
    if key in _said_once:
        return False
    _said_once.add(key)
    log(text, hue if hue is not None else HUE_INFO)
    return True


# Set while ONE finished order is being pulled. The pull is three presses
# deep through press_orders -> orders_action -> withdraw, and threading a
# settle down all of them would put a parameter on four signatures that only
# one caller ever sets. Scoped by a finally in pull_one_completed, so a pull
# that stops early cannot leave the rest of the lap running on the pull's
# faster settle.
_pull_settle = [None]


def settle_now():
    """Milliseconds to wait after a press on the order list."""
    return _pull_settle[0] or SETTLE_MS


def press_orders(button, filter_text=None, entry=None, what=""):
    """Press a button on the order list, with the two refusals that matter.

    A REMOVE COLUMN press is refused outright. Button 21 used to be the sort
    this script wanted and is now "remove the Completed column" - the admin's
    note says stale scripts strip the book one pass at a time, and this script
    was one of them. Removing a column also renumbers every id after it, so
    anything reading that column reads the wrong cell until it is put back.

    A button the server did not draw is refused too, because pressing one
    disconnects you. When the layout cannot be read at all the press goes ahead
    - refusing everything would be worse than the risk it guards against - but
    it says so.
    """
    button = int(button)
    if not button:
        log("refusing to press button 0 on the order list (%s) - that is "
            "close." % (what or "no reason given"), HUE_BAD)
        return False

    ids = orders_ids()
    if button in ids["remove"]:
        log("REFUSED: button %d removes the %s column from the book. %s"
            % (button,
               ids["columns"][(button - ORDERS_CONTROL_BASE)
                              // ORDERS_COLUMN_STRIDE],
               what or ""), HUE_BAD)
        return False
    if button in [int(b) for b in ORDERS_NEVER_PRESS]:
        log("REFUSED: button %d is on ORDERS_NEVER_PRESS. %s"
            % (button, what or ""), HUE_BAD)
        return False

    if ORDERS_VERIFY_DRAWN:
        drawn = orders_drawn_buttons()
        if drawn and button not in drawn:
            # Not a warning. The server drops the connection for this, and the
            # usual cause is real: Previous Page on page 0, Next Page on the
            # last page.
            log("REFUSED: the server did not draw button %d on this page, and "
                "pressing one it did not draw disconnects you. %s"
                % (button, what or ""), HUE_WARN)
            return False
        if not drawn:
            log("  could not read the order list's buttons - pressing %d "
                "unverified." % button, HUE_WARN)

    return orders_action(button, filter_text, entry)


def orders_action(button, filter_text=None, entry=None):
    """Press a button on the order list, restating the filter.

    A plain SendAction submits the gump's text entries EMPTY, which wipes the
    filter and silently throws you back to the unfiltered list.

    `entry` picks WHICH of the five column boxes the text belongs in - the Name
    box by default, or the Completed box when pulling finished orders. Every
    other box is submitted empty, which is what keeps two filters from stacking
    up by accident.
    """
    ids_map = orders_ids()
    if entry is None:
        entry = ids_map["item_field"]
    if filter_text is None:
        Gumps.SendAction(orders_gump(), button)
    else:
        # EVERY column's field, because any apply-filter press overwrites
        # every column's filter from the response - so a field left out of
        # the reply is a filter cleared, and one left in is a filter kept.
        # Sending all of them, with only `entry` populated, is what stops two
        # filters stacking up by accident.
        ids = list(ids_map["field_ids"])
        values = [filter_text if i == entry else "" for i in ids]
        try:
            Gumps.SendAdvancedAction(orders_gump(), button, [], ids, values)
        except Exception as err:
            log("SendAdvancedAction failed (%s); the filter will be lost." % err,
                HUE_WARN)
            Gumps.SendAction(orders_gump(), button)
    Gumps.WaitForGump(orders_gump(), GUMP_TIMEOUT_MS)
    Misc.Pause(settle_now())
    return has_gump(orders_gump())


# ---------------------------------------------------------------------------
# Account runebook. Duplicated from harvest_runner.py per the one-file rule.
# ---------------------------------------------------------------------------

def openAR():
    if has_gump(AR_GUMPID):
        Misc.Pause(250)
        return True
    chat_say(AR_COMMAND)
    ret = Gumps.WaitForGump(AR_GUMPID, GUMP_TIMEOUT_MS)
    Misc.Pause(250)
    return bool(ret) or has_gump(AR_GUMPID)


def getARButtons():
    if not openAR():
        return []
    out = []
    for el in layout_elements(raw_layout(AR_GUMPID)):
        if el["kind"] == "button" and el["nums"]:
            out.append(el["nums"][-1])
    return out


def ar_page_info():
    for line in reversed(list(gump_lines(AR_GUMPID) or [])):
        found = re.search(r"Page\s+(\d+)\s*/\s*(\d+)", line or "", re.I)
        if found:
            return int(found.group(1)), int(found.group(2))
    return (1, 1)


def parse_ar_page():
    """Folders and runes on the current page.

    Entries are matched by their own "N. Name" pattern and zipped with the
    page's sorted entry buttons - counting lines does not survive the headers
    and coordinate lines mixed in among them.
    """
    if not openAR():
        return {}, {}
    buttons = getARButtons()
    entry_buttons = sorted(b for b in buttons
                           if AR_ENTRY_BUTTON_MIN <= b <= AR_ENTRY_BUTTON_MAX
                           and b not in AR_CONTROL_BUTTONS)
    entries = []
    for line in gump_lines(AR_GUMPID) or []:
        text = (line or "").strip()
        if not text or text.startswith("<"):
            continue
        if re.match(r"^\(\s*[-+]?\d", text):
            if entries:
                entries[-1]["coord"] = [int(x) for x in
                                        re.findall(r"[-+]?\d+", text)]
            continue
        found = re.match(r"^(\d+)\.\s*(.+)$", text)
        if found:
            entries.append({"label": found.group(2).strip(), "coord": None})

    folders, destinations = {}, {}
    for entry, button in zip(entries, entry_buttons):
        if entry["coord"] is not None or (button + AR_GATE_OFFSET) in buttons:
            destinations[button] = {"name": entry["label"]}
        else:
            folders[button] = entry["label"]
    return folders, destinations


def ar_page_step(button):
    if button not in getARButtons():
        return False
    Gumps.SendAction(AR_GUMPID, button)
    Gumps.WaitForGump(AR_GUMPID, GUMP_TIMEOUT_MS)
    Misc.Pause(250)
    return True


def ar_goto_page(target):
    current, total = ar_page_info()
    target = max(1, min(target, total))
    for _ in range(AR_MAX_PAGES * 2):
        if current == target:
            return True
        if not ar_page_step(AR_NEXT_PAGE_BUTTON if current < target
                            else AR_PREV_PAGE_BUTTON):
            return False
        current, total = ar_page_info()
    return current == target


def iter_ar_pages():
    if not openAR():
        return
    ar_goto_page(1)
    for _ in range(AR_MAX_PAGES):
        current, total = ar_page_info()
        folders, destinations = parse_ar_page()
        yield current, folders, destinations
        if current >= total:
            return
        if not ar_page_step(AR_NEXT_PAGE_BUTTON):
            return
        moved, _t = ar_page_info()
        if moved <= current:
            return


def ar_find(target, want_dest):
    """An exact name beats a substring, and the whole book is searched first."""
    wanted = (target or "").strip().lower()
    if not wanted:
        return None
    exact = partial = None
    for page, folders, destinations in iter_ar_pages():
        pool = destinations if want_dest else folders
        for button in sorted(pool):
            name = pool[button]["name"] if want_dest else pool[button]
            low = (name or "").strip().lower()
            if low == wanted:
                exact = (page, button, name)
                break
            if partial is None and wanted in low:
                partial = (page, button, name)
        if exact:
            break
    return exact or partial


def goDir(folder=None):
    if folder is None:
        if AR_ROOT_BUTTON in getARButtons():
            Gumps.SendAction(AR_GUMPID, AR_ROOT_BUTTON)
            Gumps.WaitForGump(AR_GUMPID, GUMP_TIMEOUT_MS)
            Misc.Pause(250)
        return True
    if not openAR():
        return False
    hit = ar_find(folder, False)
    if hit is None:
        return False
    page, button, _name = hit
    if not ar_goto_page(page):
        return False
    Gumps.SendAction(AR_GUMPID, button)
    Gumps.WaitForGump(AR_GUMPID, GUMP_TIMEOUT_MS)
    Misc.Pause(250)
    return True


def ensure_mana():
    if Player.Mana >= MIN_MANA_TO_TRAVEL:
        return True
    log("Mana %d - meditating." % Player.Mana, HUE_WARN)
    deadline = time.time() + MEDITATE_TIMEOUT_S
    while time.time() < deadline and Player.Mana < MIN_MANA_TO_TRAVEL:
        Player.UseSkill("Meditation")
        Misc.Pause(3000)
    return Player.Mana >= MIN_MANA_TO_TRAVEL


def travel_to(folder_path, point):
    if not point:
        return True, "no destination configured"

    # BEFORE the recall, and before this function's own Journal.Clear() below,
    # which would otherwise throw an unseen save warning away. Every window is
    # closed here: recalling with them open is what left them stacked up, and
    # the runebook gump has to be the one this answers.
    checkpoint(why="before recalling")

    if not ensure_mana():
        return False, "not enough mana to recall"

    goDir()
    for folder in folder_path:
        if not goDir(folder):
            return False, "folder %r not found in the runebook" % folder

    hit = ar_find(point, True)
    if hit is None:
        return False, "rune %r not found in %s" % (point, "/".join(folder_path))
    page, button, name = hit
    if not ar_goto_page(page):
        return False, "could not get back to page %d" % page

    Journal.Clear()
    Gumps.SendAction(AR_GUMPID, button)
    Misc.Pause(RECALL_SETTLE_MS)
    if any(Journal.Search(m) for m in MSG_NO_MANA):
        return False, "the recall was refused for mana"
    return True, name


def press_book_fill(book_item):
    """Open the book and press "Fill from backpack". True if it was pressed.

    Shared by the two things that put deeds into the book, so a change to the
    rate limit or the window handling cannot apply to one and not the other.
    """
    # WaitForGump returns True for a gump that is already open, so any
    # leftover window has to go before this one is asked for.
    Gumps.CloseGump(BOOK_GUMP)
    Gumps.CloseGump(orders_gump())
    Misc.Pause(SETTLE_MS)
    Items.UseItem(book_item)
    Gumps.WaitForGump(BOOK_GUMP, GUMP_TIMEOUT_MS)
    Misc.Pause(SETTLE_MS)
    if not has_gump(BOOK_GUMP):
        log("The book's window never opened.", HUE_BAD)
        return False

    # THE RATE LIMIT. "Fill from backpack" is one of the two entries the shard
    # throttles, and a refused press is not an error - the button takes the
    # click, the window behaves, and the deeds simply stay where they are.
    fill_gate(BOOK_FILL_TIMER, "order book")
    since = time.time()
    Gumps.SendAction(BOOK_GUMP, BOOK_FILL_BUTTON)
    note_fill(BOOK_FILL_TIMER)
    Misc.Pause(SETTLE_MS)
    report_fill_reply("the book", since)
    return True


#  =============================================================================
# THE JOB
# =============================================================================

def find_book(serial, label):
    """THIS book or nothing. There is deliberately no graphic fallback.

    Every book in this job shares ItemID 0x2259, two of them sit at the same
    rune, and the deposit book is a third. A nearest-match-by-graphic fallback
    would be a coin flip between them, and both mistakes it can make are
    unrecoverable in practice: emptying the book that was meant to be filled,
    or filling one that was meant to be emptied. Afterwards every deed looks
    like every other deed and there is no way back.

    So an unresolved serial is reported and that book is skipped. The rest of
    the run carries on.
    """
    if not serial:
        return None
    item = Items.FindBySerial(int(serial))
    if item is None:
        log("%s: serial 0x%X did not resolve - it is out of range, or not "
            "this book any more. SKIPPED: nothing here is found by graphic, "
            "because the wrong book would be emptied." % (label, int(serial)),
            HUE_BAD)
    return item


def open_book_window(book, label):
    """The book's own window. True if it is on screen."""
    # WaitForGump returns True for a gump that is ALREADY open, so a leftover
    # window from the last book would read as this one's.
    Gumps.CloseGump(BOOK_GUMP)
    Gumps.CloseGump(orders_gump())
    Misc.Pause(SETTLE_MS)

    Items.UseItem(book)
    Gumps.WaitForGump(BOOK_GUMP, GUMP_TIMEOUT_MS)
    Misc.Pause(SETTLE_MS)
    if has_gump(BOOK_GUMP):
        return True
    log("%s: the book's own window never opened." % label, HUE_BAD)
    report_open_gumps("after double-clicking %s" % label)
    return False


def open_order_list(book, label):
    """The book's order list, by way of its own window.

    Opened fresh for every trip rather than kept across a recall. The recall
    closes it anyway, the list is live, and a window that somehow survived
    would be showing the previous book's orders under the same gump id - which
    is the one mistake here that empties the wrong book.
    """
    if not open_book_window(book, label):
        return False
    Gumps.SendAction(BOOK_GUMP, BOOK_ORDERS_BUTTON)
    if wait_for_orders_gump(GUMP_TIMEOUT_MS):
        return True
    log("%s: the order list never opened." % label, HUE_BAD)
    report_open_gumps("after pressing 'Resource Orders...'")
    log("  If one of those IS the list, its id has moved again - put it in "
        "ORDERS_GUMP_HINT, or check ORDERS_SIGNATURE still matches what it "
        "says.", HUE_WARN)
    return False


def book_stored(label):
    """How many orders the open list says this book holds. None = unreadable.

    "Contents: 8656/100000" is the book's own count, and the only honest
    answer to "is it empty yet".

    `Displayed` is NOT that answer and must not be used for it: it counts
    ROWS, and a live book showed 8656 contents against 980 displayed. Rows are
    not orders, so a book with rows left can hold many more orders than rows
    and a book down to its last few orders still shows rows.
    """
    header = parse_header(gump_lines(orders_gump()))
    stored = header.get("stored")
    if stored is None:
        log("%s: the list did not report a Contents line, so how full it is "
            "cannot be read. %s" % (label, string_shift_note()), HUE_WARN)
    return stored


def row_base(label):
    """Where this list's row buttons start, or 0 if it cannot be known.

    The admin's formula is `withdraw base = 10 + 6 * column_count`, so the
    whole question is how many columns there are.

    COUNTED FROM THE FILTER BOXES, not from the header names. There is exactly
    one text entry per column and they are layout ELEMENTS, so unlike the
    header row they cannot come back half-read - and the header row
    demonstrably can: two live dumps of this book returned three of five
    names. The filler derives the base from the names because it needs to know
    WHICH column is which, to filter and to sort. This script needs neither;
    it only ever presses the top row, so it can use the count that does not
    lie.

    That is not pedantry. A book with one more column than the names report
    puts the sixth column's controls - including REMOVE COLUMN - inside the id
    range that "row buttons" is selected by.
    """
    boxes = orders_column_count()
    derived = 0
    try:
        derived = int(orders_ids().get("withdraw_base") or 0)
    except Exception:
        derived = 0

    if not boxes:
        if derived < 1:
            log("%s: the list's layout could not be read at all, so where its "
                "row buttons start is unknown. Nothing is pressed."
                % label, HUE_BAD)
        return derived

    base = ORDERS_CONTROL_BASE + ORDERS_COLUMN_STRIDE * boxes
    if derived and derived != base:
        say_once("base-%d-%d" % (derived, base),
                 "the row buttons start at %d counting this list's %d filter "
                 "box(es), and at %d going by its header names. Using %d - "
                 "the boxes cannot come back half-read and the header row "
                 "can. A column has probably been added or removed."
                 % (base, boxes, derived, base), HUE_WARN)
    return base


def column_controls(boxes):
    """Every column control id on a list with `boxes` columns.

    All six types per column, REMOVE COLUMN among them. Excluded by id rather
    than by position, so none of them can be reached whatever the geometry
    turns out to be on a gump that has grown before and will again.
    """
    out = set()
    for col in range(max(0, int(boxes))):
        for kind in range(ORDERS_COLUMN_STRIDE):
            out.add(ORDERS_CONTROL_BASE + ORDERS_COLUMN_STRIDE * col + kind)
    return out


def first_row_button(label):
    """The TOP row's withdraw button on the page in hand, or 0.

    Always the top row, and the page is never turned. Emptying a book does not
    need any particular order, and the first row of page 1 is the one row that
    cannot have gone stale between being read and being pressed - other
    players fill these orders continuously.

    Three things are excluded, by id, and none of them by trusting geometry:

        below the base      the column controls and the footer, where the docs
                            disagree about the low ids - one mapping has 3 as
                            "Fill from backpack", the confirmed one has it as
                            PURGE, a bulk delete
        a column control    at any column index the list actually has, so a
                            book with more columns than expected cannot offer
                            its REMOVE COLUMN button up as a row
        base + 100000 up    the per-row DETAILS buttons, which sit on the same
                            row a few pixels away and which geometry cannot
                            tell apart from the withdraw ones
    """
    base = row_base(label)
    if base < 1:
        return 0
    controls = column_controls(orders_column_count())

    rows = []
    for el in layout_elements(raw_layout(orders_gump())):
        if el["kind"] != "button" or len(el["nums"]) < 3:
            continue
        y, button = el["nums"][1], el["nums"][-1]
        if button in controls:
            continue
        if base <= button < base + ORDERS_DETAILS_OFFSET:
            rows.append((y, button))
    if not rows:
        return 0
    return sorted(rows)[0][1]


def pull_one(book, label, prove):
    """Press the top row once. Returns the deed that appeared, or None.

    The row button is the only candidate for "take this order" and nothing in
    the gump proves it, so the pack is diffed rather than assumed.

    `prove` reads the new item's tooltip to confirm it really is a resource
    order deed. True for the FIRST withdrawal from each book - that is the one
    that proves the button does what this script thinks it does - and False
    after it, because 450 tooltip reads a trip is minutes of WaitForProps for
    an answer the first one already gave.
    """
    button = first_row_button(label)
    if not button:
        return None

    before = pack_serials()
    if not press_orders(button, what="withdraw the top order from %s" % label):
        return None

    # The deed arrives late enough that the snapshot lies about it.
    backpack = Player.Backpack
    if backpack is not None:
        Items.WaitForContents(backpack, CONTENTS_TIMEOUT_MS)
    Misc.Pause(settle_now())

    fresh = [s for s in pack_serials() if s not in before]
    for serial in fresh:
        item = Items.FindBySerial(serial)
        if item is None:
            continue
        if int(getattr(item, "ItemID", 0) or 0) != DEED_ID:
            continue
        if prove and not is_order_deed(item):
            log("%s: row button %d handed over a deed-shaped item that is NOT "
                "a resource order. Stopping before this book is pressed "
                "again." % (label, button), HUE_BAD)
            return None
        return item

    if fresh:
        log("%s: row button %d put %d new item(s) in the pack and none of them "
            "is a deed." % (label, button, len(fresh)), HUE_WARN)
    return None


def deed_items():
    """Deed-graphic items in the pack. Not one tooltip is read.

    Counting 450 deeds by tooltip is minutes of WaitForProps for an answer
    that changes nothing: whether a particular deed is a RESOURCE order is the
    book's business, and it simply will not take one that is not. Whatever is
    left over at the end gets identified properly, once, from the handful that
    did not go in.
    """
    backpack = Player.Backpack
    if backpack is None:
        return []
    try:
        return list(Items.FindAllByID(DEED_ID, -1, int(backpack.Serial),
                                      -1, False) or [])
    except Exception as err:
        log("could not count the deeds in the pack: %s" % err, HUE_WARN)
        return []


def room_for_deeds():
    """(room, why) - how many more deeds this pack can take, and the reasoning.

    THREE ceilings and the smallest wins. Item slots are the one that gets
    asked about; carry WEIGHT is the one that actually binds first. A deed is a
    stone each, so 450 of them is 450 stones against a limit that is 530 on a
    140-strength character.

    Both failures look identical from in game - the book just stops handing
    deeds over - which is why the numbers are logged rather than only used.
    """
    items, max_items = pack_item_count()
    limit = max_items or PACK_LIMIT_FALLBACK
    source = "its own tooltip" if max_items else "PACK_LIMIT_FALLBACK"
    slots = max(0, limit - items - PACK_SLOT_SAFETY)

    try:
        weight = int(Player.Weight)
        max_weight = int(Player.MaxWeight)
    except Exception:
        weight, max_weight = 0, 0

    stones = max(1, DEED_STONES)
    if max_weight > 0:
        carry = max(0, (max_weight - weight - WEIGHT_SAFETY) // stones)
        carry_note = ("%d of %d stone(s) carried, keeping %d back -> room for "
                      "%d deed(s) at %d stone each"
                      % (weight, max_weight, WEIGHT_SAFETY, carry, stones))
    else:
        # Unknown is NOT zero. A weight that will not read must not be what
        # stops a run with an empty pack and a full book.
        carry = slots
        carry_note = "carry weight UNKNOWN - item slots alone decide this trip"

    room = min(PULL_BATCH, slots, carry)
    return room, ("pack %d of %d item(s) used (%s), keeping %d back -> %d "
                  "slot(s); %s. Aiming for %d, so this trip takes %d."
                  % (items, limit, source, PACK_SLOT_SAFETY, slots,
                     carry_note, PULL_BATCH, room))


def pull_batch(book, label, want, first):
    """Take up to `want` deeds out of the open book. Returns how many came out.

    ONE AT A TIME is not a choice made here. Resource orders do not stack, so
    the book hands over exactly one deed per row press - the loop is the
    mechanism, not a slow version of one.
    """
    _pull_settle[0] = PULL_SETTLE_MS
    pulled = 0
    stalls = 0
    try:
        while pulled < want:
            deed = pull_one(book, label, prove=(first and pulled == 0))
            if deed is None:
                stalls += 1
                if stalls >= max(1, PULL_STALL_LIMIT):
                    log("%s: %d press(es) in a row took nothing out. Leaving "
                        "it here with %d pulled this trip - the usual reason "
                        "is a full pack rather than an empty book."
                        % (label, stalls, pulled), HUE_WARN)
                    return pulled
                # One lost press is lag; the list is reopened rather than
                # pressed again blind, because a closed list is the other
                # thing that looks like this.
                if not open_order_list(book, label):
                    return pulled
                continue

            stalls = 0
            pulled += 1
            if pulled % 50 == 0:
                log("  %d / %d" % (pulled, want))

            # A save during a 450-press loop is worth standing still for, and
            # the list is reopened after it: 45 seconds is long enough for the
            # window on screen to be stale.
            if poll_world_save():
                wait_out_world_save()
                if not open_order_list(book, label):
                    return pulled
    finally:
        _pull_settle[0] = None
    return pulled


def deposit_load(label):
    """Recall to the deposit book and put the pack into it. Returns how many
    deeds went in.

    Verified by COUNTING, never believed. "Fill from backpack" is rate-limited
    on this shard and a refused press is silent - the button takes the click,
    the window behaves, and the deeds simply stay where they are.
    """
    held = len(deed_items())
    if not held:
        return 0

    rule("depositing %d deed(s) from %s" % (held, label))
    ok, detail = travel_to(COMBINE_FOLDER, DEPOSIT_POINT)
    if not ok:
        log("could not reach the deposit book: %s. The deeds stay in the pack "
            "- nothing is lost, and the next run deposits them before it "
            "opens anything." % detail, HUE_BAD)
        return 0
    log("recalled to %s" % detail, HUE_GOOD)
    Misc.Pause(SETTLE_MS)

    book = find_book(DEPOSIT_BOOK_SERIAL, "the deposit book")
    if book is None:
        return 0

    left = held
    for attempt in range(1, max(1, DEPOSIT_RETRIES) + 1):
        # Remember when the last refusal was seen, so a NEW one can be told
        # from the stale one still sitting in _fill_wait.
        refused_before = _fill_wait["at"]

        if not press_book_fill(book):
            break
        now_left = len(deed_items())
        if now_left < left:
            log("  %d in on press %d" % (left - now_left, attempt))
        left = now_left
        if not left:
            break

        if _fill_wait["at"] > refused_before:
            owed = max(0.0, _fill_wait["seconds"])
            wait_s = owed + FILL_EXTRA_PAUSE_MS / 1000.0
            log("  refused - the server wants %gs. Waiting %.1fs and pressing "
                "again (attempt %d of %d)."
                % (owed, wait_s, attempt + 1, max(1, DEPOSIT_RETRIES)),
                HUE_WARN)
            deadline = time.time() + wait_s
            while time.time() < deadline:
                Misc.Pause(250)
                scan_journal()

    banked = held - left
    if left:
        # NOW the tooltips are worth reading: there are a handful left, and
        # the two reasons they are left need different answers.
        strays = [i for i in deed_items() if not is_order_deed(i)]
        if len(strays) >= left:
            log("%d deed(s) are still in the pack and none of them is a "
                "resource order - the book was right to refuse them. Left "
                "alone." % left, HUE_WARN)
        else:
            log("%d deed(s) would not go in after %d press(es). They stay in "
                "the pack and the next trip tries again. If this repeats, the "
                "deposit book is full." % (left, max(1, DEPOSIT_RETRIES)),
                HUE_WARN)
    log("%d deed(s) banked" % banked, HUE_GOOD if banked else HUE_WARN)
    return banked


def empty_book(point, serial, label):
    """Empty ONE book into the deposit book. Returns how many orders moved.

    One book start to finish before the next is touched, which is how it was
    asked for and also the easier thing to reason about afterwards: a run
    stopped part way leaves one book half done rather than five.
    """
    moved = 0
    trips = 0
    while True:
        trips += 1
        if MAX_LOADS_PER_BOOK and trips > MAX_LOADS_PER_BOOK:
            log("%s: stopping after %d trip(s) - MAX_LOADS_PER_BOOK."
                % (label, MAX_LOADS_PER_BOOK), HUE_WARN)
            return moved

        ok, detail = travel_to(COMBINE_FOLDER, point)
        if not ok:
            log("%s: could not reach %s: %s" % (label, point, detail), HUE_BAD)
            return moved
        Misc.Pause(SETTLE_MS)

        book = find_book(serial, label)
        if book is None:
            return moved
        if not open_order_list(book, label):
            return moved

        stored = book_stored(label)
        if stored == 0:
            tidy_gumps(why="book empty")
            log("%s is empty - %d order(s) moved out of it." % (label, moved),
                HUE_GOOD)
            return moved
        if stored is not None:
            log("%s holds %d order(s)." % (label, stored))

        room, why = room_for_deeds()
        log(why)
        want = room if stored is None else min(room, stored)

        if want < 1:
            # No room and something to put down: deposit, then come back. No
            # room and nothing to put down is a dead end worth saying so.
            tidy_gumps(why="no room")
            if not deed_items():
                log("%s: no room in the pack and nothing in it to deposit. "
                    "Stopping - the pack is full of something else."
                    % label, HUE_BAD)
                return moved
            deposit_load(label)
            continue

        pulled = pull_batch(book, label, want, first=(moved == 0))
        tidy_gumps(why="trip pulled")
        if not pulled:
            return moved

        banked = deposit_load(label)
        moved += banked
        if banked < pulled:
            log("%d of %d pulled from %s are still in the pack."
                % (pulled - banked, pulled, label), HUE_WARN)
        if banked < 1 and deed_items():
            # ORDERS IN A BOOK ARE SAFE. Pulling more out when there is
            # nowhere to put them would move the whole problem into a pack
            # that a disconnect empties onto the floor.
            log("%s: nothing would go into the deposit book, so there is "
                "nowhere for the next load. Stopping before more orders are "
                "taken out of a book they are safe in." % label, HUE_BAD)
            return moved


def list_the_folder():
    """Say what IS in the runebook folder. The answer to a mistyped rune."""
    for page, folders, destinations in iter_ar_pages():
        names = [destinations[b]["name"] for b in sorted(destinations)]
        subs = [folders[b] for b in sorted(folders)]
        log("  page %d: rune(s) %s%s"
            % (page, ", ".join(repr(n) for n in names) or "none",
               "; folder(s) %s" % ", ".join(repr(s) for s in subs)
               if subs else ""), HUE_WARN)


# =============================================================================
# SETUP MODE - writes the config for you, so nobody reads hex by hand.
# =============================================================================

_setup_lines = []


def setup_line(text, hue=HUE_INFO):
    log(text, hue)
    _setup_lines.append(text)


def ask_for_item(prompt):
    """Prompt for one item. None if it was cancelled or is unreadable."""
    log(prompt, HUE_STEP)
    try:
        serial = Target.PromptTarget(prompt, SETUP_PROMPT_HUE)
    except Exception as err:
        log("targeting failed: %s" % err, HUE_BAD)
        return None
    if not serial or int(serial) <= 0:
        return None
    item = Items.FindBySerial(int(serial))
    if item is None:
        log("that is not an item Razor can read - try again.", HUE_WARN)
        return None
    return item


def describe_book(item):
    """One line about a clicked item, and a warning if it is not a book.

    Warned about rather than refused: this shard renames and re-hues things,
    and being told "that is id 0x1BF2, which is not a book" is more use than
    being told no.
    """
    item_id = int(getattr(item, "ItemID", 0) or 0)
    name = str(getattr(item, "Name", "") or "").strip() or "(no name)"
    note = "%s - serial 0x%X, id 0x%04X" % (name, int(item.Serial), item_id)
    if item_id != BOOK_ID:
        note += ("  <- id is not 0x%04X, so this may not be a resource order "
                 "book" % BOOK_ID)
    return note


def setup_pack_report():
    """Your own two limits, and what they mean for PULL_BATCH.

    The whole reason this is in setup rather than only in the run: 450 is the
    number people reach for because the pack holds 500 items, and a deed is a
    stone each, so carry weight usually runs out first. Better to see both
    numbers before the first trip than to wonder why a load stopped at 400.
    """
    items, max_items = pack_item_count()
    room, why = room_for_deeds()
    setup_line("")
    setup_line("YOUR PACK AND YOUR CARRY WEIGHT", HUE_STEP)
    if max_items:
        setup_line("  the pack reports %d of %d item(s) used"
                   % (items, max_items))
    else:
        setup_line("  the pack's tooltip would not load, so "
                   "PACK_LIMIT_FALLBACK (%d) is what a run would use. Open "
                   "your backpack and try again if you want the real number."
                   % PACK_LIMIT_FALLBACK, HUE_WARN)
    setup_line("  %s" % why)
    if room < PULL_BATCH:
        setup_line("  so a trip would carry %d, not PULL_BATCH's %d. That is "
                   "normal and needs no change - the run works it out every "
                   "trip." % (room, PULL_BATCH), HUE_GOOD)


def setup_rune_report():
    """List the runebook so the rune names can be copied, not guessed."""
    setup_line("")
    setup_line("YOUR RUNEBOOK", HUE_STEP)
    if not openAR():
        setup_line("  `[ar` did not open, so the runes could not be read. "
                   "Fill in COMBINE_FOLDER and the point names by hand.",
                   HUE_WARN)
        return

    goDir()
    inside = True
    for folder in COMBINE_FOLDER:
        if not goDir(folder):
            inside = False
            break
    if inside:
        setup_line("  folder %s - its runes are:"
                   % "/".join(repr(f) for f in COMBINE_FOLDER))
    else:
        goDir()
        setup_line("  folder %s was not found. Showing the ROOT instead - "
                   "make a folder for this job, or point COMBINE_FOLDER at "
                   "one of these." % "/".join(repr(f) for f in COMBINE_FOLDER),
                   HUE_WARN)

    for page, folders, destinations in iter_ar_pages():
        for button in sorted(destinations):
            setup_line("    rune    %r" % destinations[button]["name"])
        for button in sorted(folders):
            setup_line("    folder  %r" % folders[button])
    setup_line("  copy those names into DEPOSIT_POINT and each stop's "
               '"point". Capitals do not matter.')


def run_setup():
    """Click the books, print the block. Nothing is moved, pulled or pressed."""
    rule("SETUP MODE - nothing will be pulled, deposited or pressed")
    log("Click the book you want everything deposited INTO first.", HUE_INFO)
    log("Then click each book you want EMPTIED, one at a time.", HUE_INFO)
    log("Press ESC (cancel the target cursor) when you have done them all.",
        HUE_INFO)

    deposit = ask_for_item("Target the DEPOSIT book - the one to fill")
    if deposit is None:
        log("Nothing was clicked, so there is nothing to write.", HUE_WARN)
        return
    log("  deposit book: %s" % describe_book(deposit), HUE_GOOD)

    sources = []
    while True:
        item = ask_for_item("Target source book #%d to EMPTY (ESC when done)"
                            % (len(sources) + 1))
        if item is None:
            break
        serial = int(item.Serial)
        if serial == int(deposit.Serial):
            log("  that is the deposit book - it cannot also be a source, or "
                "it would be emptied into itself. Skipped.", HUE_WARN)
            continue
        if serial in sources:
            log("  already have that one. Skipped.", HUE_WARN)
            continue
        sources.append(serial)
        log("  source %d: %s" % (len(sources), describe_book(item)), HUE_GOOD)

    setup_pack_report()
    setup_rune_report()

    del _setup_lines[:]
    setup_line("")
    setup_line("=" * 68, HUE_STEP)
    setup_line("COPY THE BLOCK BELOW OVER SECTION 2, THEN SET "
               "SETUP_MODE = False", HUE_STEP)
    setup_line("=" * 68, HUE_STEP)
    setup_line("")
    setup_line("# >>> SERIALS")
    setup_line("DEPOSIT_BOOK_SERIAL = 0x%08X" % int(deposit.Serial))
    setup_line("")
    setup_line("PULL_STOPS = [")
    if sources:
        where = PULL_STOPS[0]["point"] if PULL_STOPS else "Pull Books 1"
        setup_line('    {"point": %r, "books": [%s]},'
                   % (where, ", ".join("0x%08X" % s for s in sources)))
    else:
        setup_line("    # no source books were clicked")
    setup_line("]")
    setup_line("# <<< SERIALS")
    setup_line("")
    if sources:
        setup_line("The rune name above is a GUESS - put the real one in, "
                   "from the runebook list further up.", HUE_WARN)
    setup_line("Books somewhere else? Recall there, run setup again, and add "
               "the second stop to PULL_STOPS by hand. Setup can only see the "
               "books in front of you.", HUE_WARN)
    setup_line("=" * 68, HUE_STEP)


def serials_are_unset():
    """Is this still the shared copy, with examples in section 2?

    Asked on its own and answered in its own words, because "0x0 is listed
    twice" is a true but useless thing to tell somebody opening the script for
    the first time.
    """
    if not DEPOSIT_BOOK_SERIAL:
        return True
    for stop in PULL_STOPS:
        for serial in stop["books"]:
            if serial:
                return False
    return True


def validate():
    """Config and runebook checks, before anything at all is pressed.

    The runebook is read HERE rather than at the first recall. A mistyped rune
    name is the likeliest mistake in this config and the cheapest to catch,
    and finding it out at the first deposit means finding it out with 450
    deeds in the pack.
    """
    ok = True

    if serials_are_unset():
        rule("this copy has not been set up yet")
        log("Section 2 still holds the example serials, so there is nothing "
            "to empty and nowhere to put it.", HUE_BAD)
        log("Set SETUP_MODE = True at the top, stand next to your books, and "
            "run this once - it clicks through them and prints the block to "
            "paste in.", HUE_INFO)
        return False

    if not DEPOSIT_BOOK_SERIAL:
        log("DEPOSIT_BOOK_SERIAL is not set - the deeds would have nowhere to "
            "go.", HUE_BAD)
        ok = False

    seen = {}
    sources = 0
    for stop in PULL_STOPS:
        for serial in stop["books"]:
            sources += 1
            if serial == DEPOSIT_BOOK_SERIAL:
                log("0x%X is listed as a source AND as the deposit book - it "
                    "would be emptied into itself." % serial, HUE_BAD)
                ok = False
            if serial in seen:
                log("0x%X is listed twice, at %r and %r."
                    % (serial, seen[serial], stop["point"]), HUE_BAD)
                ok = False
            seen[serial] = stop["point"]
    if not sources:
        log("PULL_STOPS lists no books, so there is nothing to empty.",
            HUE_BAD)
        ok = False

    if PULL_BATCH < 1:
        log("PULL_BATCH is %d - no trip would carry anything." % PULL_BATCH,
            HUE_BAD)
        ok = False

    # The order list's ids are derived from the live columns, and the derived
    # answer is checked against what was confirmed in game. A disagreement
    # here means a column was reordered and the row buttons have moved.
    rule("runes")
    if not openAR():
        log("the account runebook ([ar) did not open, so the runes cannot be "
            "checked. The first recall will find out instead.", HUE_WARN)
        return ok

    goDir()
    for folder in COMBINE_FOLDER:
        if not goDir(folder):
            log("runebook folder %r not found." % folder, HUE_BAD)
            goDir()
            list_the_folder()
            return False

    for point in [DEPOSIT_POINT] + [s["point"] for s in PULL_STOPS]:
        hit = ar_find(point, True)
        if hit is None:
            log("rune %r not found in %s." % (point, "/".join(COMBINE_FOLDER)),
                HUE_BAD)
            ok = False
        else:
            log("  %r -> %r (page %d)" % (point, hit[2], hit[0]))
    if not ok:
        list_the_folder()
    return ok


def main():
    rule("combine resource order books %s" % SCRIPT_VERSION)

    # Before the journal cursor, the validation and every recall: setup mode
    # moves nothing and needs none of it.
    if SETUP_MODE:
        run_setup()
        return

    # Start the journal cursor at NOW. Without it the first poll reads the
    # whole existing buffer, and a save warning from before the run started
    # would stop it dead for a save that finished long ago.
    prime_journal_cursor()
    if WORLD_SAVE_PAUSE:
        log("world-save pause on: %ds from the warning"
            % (WORLD_SAVE_PAUSE_MS / 1000))

    if not validate():
        log("stopping - fix the config above.", HUE_BAD)
        return

    # Anything already in the pack goes in FIRST. That is what makes a run
    # that was stopped mid-trip recover by itself: the deeds it was carrying
    # are deposited before any book is opened, rather than being counted as
    # part of the next book's total.
    if deed_items():
        rule("clearing the pack before anything is opened")
        deposit_load("the pack")

    started = time.time()
    done = []
    for stop in PULL_STOPS:
        for index, serial in enumerate(stop["books"], 1):
            label = "book 0x%X" % serial
            rule("%s - %s (%d of %d here)"
                 % (stop["point"], label, index, len(stop["books"])))
            moved = empty_book(stop["point"], serial, label)
            done.append((label, stop["point"], moved))

    total = sum(row[2] for row in done)
    rule("%d order(s) moved into 0x%X over %.1f min"
         % (total, DEPOSIT_BOOK_SERIAL, (time.time() - started) / 60.0))
    for label, point, moved in done:
        log("  %-16s %-16s %d" % (label, point, moved),
            HUE_GOOD if moved else HUE_WARN)

    left = len(deed_items())
    if left:
        log("%d deed(s) are still in the pack. They go in at the start of the "
            "next run." % left, HUE_WARN)


main()
