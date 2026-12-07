"""
Resource order filler, with the status window.
==============================================

THIS IS THE FORK WITH THE WINDOW IN IT. `resource_order_runner.py` beside it
is frozen at 2026-11-13.1 - the finished-order sweep and nothing newer - and
is the copy to fall back to if this one misbehaves. Everything from here goes
in THIS file.

What this one has that the frozen copy does not:

  * THE STATUS WINDOW. One gump, redrawn in place, carrying the lap, what the
    run is doing, the finished orders taken and still listed, the deed counts
    and what is in the chest. See the CONFIG - THE STATUS WINDOW band.
  * A QUIET MESSAGE AREA. Routine lines go to that window's ticker instead of
    down the left of the screen; warnings and errors still print. Say
    "status off" to put them all back without stopping the run.
  * THE HAND-IN READS THE PACK PER DEED. A hand-in puts a reward and a
    replacement order in, and a pack at its item limit does not refuse that -
    it drops the reward on the ground. When there is no room this now empties
    the carried storage, and if that is not enough recalls to the deposit
    stops and comes back to carry on. See HANDIN_ROOM_PER_DEED.

The frozen copy keeps the overflow bug. That is what being frozen means: it
is what was running, and it is there to go back to, not to live in.

Everything below is the same script.

Runs the whole resource-order circuit unattended:

    Start Fill  ->  RO  ->  Deposit items  ->  Deposit PS  ->  Start Fill

repeated until a lap can fill nothing, or MAX_CYCLES laps have run. All four
runes live in the RO folder of the account runebook.

Works everything the book asks for, pooled across every chest in CHESTS.
RESOURCES holds all 79 names the book uses, harvested from all 540 pages by
diag_order_names.py and ordered by how many orders each has.

Reserves are per resource: peerless ingredients keep nothing, because the
obelisks refill them, and everything else keeps KEEP_PER_TYPE back.

    0. Bin last lap's reward forges: anything in TRASH_ITEM_IDS goes from the
       pack into the trash bag. An allowlist - that bag deletes what it holds.
    1. Tidy EVERY chest in CHESTS, then census them as one pool. Ingots and
       gems are identified by ItemID + hue, never by name - an ingot stack is
       called "<amount> ingots" and says nothing about the metal. Peerless
       ingredients are the other way round: they carry their own name and their
       graphics are unknown, so they match by name.
    2. Work out a budget per resource. Ingots and gems leave KEEP_PER_TYPE
       behind; peerless ingredients carry "keep": 0 and are spendable to the
       last one, because the obelisks refill them.
    3. For each resource, filter the order book to its exact name and pick an
       order that fits the budget. Resources are worked round-robin, and each
       lap RESUMES where the last stopped - the cap is on withdrawals, so
       without that rotation nothing past position MAX_ORDERS_PER_RUN would
       ever get a turn.
    4. Withdraw it, then fill it by targeting the stack WHERE IT SITS IN THE
       CHEST - nothing is carried - and verify the deed reads as fulfilled.
    5. Recall to RO, find the Resource Gatherer, drag the deeds onto them, then
       sweep the pack for any FULFILLED deed that got missed and hand that in
       too. Unfilled deeds are named and left alone.
    6. Empty the rewards: the carried Runecrafting Storage, then Deposit items
       (the Armory) and Deposit PS (the Ultimate Power Scroll Book), each
       single-clicked and answered with "Refill From Stock".
    7. Back to Start Fill and round again.

The order list's columns are Name | Amt To Gather | Amt Gathered | Value Per |
Completed.

Start it anywhere - the first thing it does is recall to Start Fill.

Confirmed working in game on 2026-07-27: one order withdrawn, filled, handed to
the Resource Gatherer, and back home. `MAX_ORDERS_PER_RUN` now defaults to 5 -
all of them are filled at the chest and carried on a single recall trip.

WHAT IS VERIFIED RATHER THAN ASSUMED
------------------------------------
Both of these were guesses before the first live run, and both are still checked
against game state rather than trusted, because a wrong assumption here costs
spent ingots:

    withdrawing   pressing an order's row button puts a deed in the pack. The
                  pack is diffed before and after; no new deed, no progress.
    filling       double-clicking the deed and targeting the ingots raises its
                  progress. The tooltip is re-read after every attempt, and if
                  targeting does nothing the drag method is tried instead.

The book's list is LIVE. Rather than build a shortlist and work through it, the
book is re-scanned for every single order - a row remembered from an earlier
scan can be a different order by the time it is pressed.

WHAT IT NEVER TOUCHES
---------------------
The book's `Withdrawal Amount` box and its button 3, plus `Add`, `Purge` and
`Rename Book`. Orders come out through the row buttons only.

The order data is LIVE - other players fill the same orders, and amounts were
seen changing between two reads seconds apart. Every deed's real requirement is
read from the deed itself after withdrawal, never from the row that named it.

Journal note: this clears the journal around the fill step, because it reads the
result of an action from it.

See docs/resource-order-book-gump.md for the gump map this is built on.
"""

import re
import time


# Printed at startup. Bump it with every change that goes out, so the first
# line in the journal says which copy is actually loaded - two separate
# debugging rounds were spent on a bug that was already fixed on disk but not
# in the Scripts folder.
SCRIPT_VERSION = "2026-11-26.2-gumped"


# =============================================================================
# CONFIG - SHARD TABLE. Fill this in first.
# =============================================================================
# Both containers are locked down on the ground at the house - Container and
# RootContainer are None, Ground is Yes - so they are found with a WORLD search.
# The exact serial is tried first; id+hue is the fallback for the day one of
# them is replaced.

# "Resource Order Book", ItemID 0x2259, hue 0x04F7, at (1282, 1192, -85).
BOOK_SERIAL = 0x404AC332
BOOK_ID = 0x2259
BOOK_HUE = 0x04F7

# ---------------------------------------------------------------------------
# THE CHESTS. Every enabled entry is searched, so stock can be spread over as
# many containers as you like.
#
#   label    Name used in the log.
#   enabled  False keeps the entry without using it - fill the serial in later.
#   serial   Exact serial, tried first. Most reliable when it never moves.
#   id/hue   Fallback lookup if the serial is gone (hue -1 = any).
#
# All of these are locked down on the ground, so they are found with a WORLD
# search and never a backpack search.
CHESTS = [
    {
        # "a glimmering chest of belongings", at (1281, 1192, -88).
        "label": "ingots and gems",
        "enabled": True,
        "serial": 0x400CEF90,
        "id": 0x0E41,
        "hue": 0x089F,
    },
    {
        # "a glimmering chest of belongings", at (1280, 1192, -88) - right
        # beside the first one, so both are inside WORLD_RANGE from the book.
        # Same graphic as the other chest but a different hue, which is what
        # keeps the id/hue fallback able to tell them apart.
        "label": "peerless ingredients",
        "enabled": True,
        "serial": 0x400463FB,
        "id": 0x0E41,
        "hue": 0x047E,
    },
]

WORLD_RANGE = 4

# ---------------------------------------------------------------------------
# THE HAND-IN
#
# Inspected: "Davin the Resource Gatherer", serial 0x00002A74, body 0x0190,
# hue 0x8419, at (1413, 1720, 20), notoriety 7 (invulnerable).
#
# Matched on the NAME because this shard puts the title in the name field
# rather than the tooltip - the Attributes panel was empty on inspection. The
# serial is kept as a fast path but is not relied on: NPC serials change if the
# shard respawns them.
HANDIN_NPC_SERIAL = 0x00002A74
HANDIN_NPC_WORDS = ["resource gatherer"]
HANDIN_NPC_RANGE = 12

# `[AR` path to the hand-in: folder "RO", rune "RO".
HANDIN_FOLDER = ["RO"]
HANDIN_POINT = "RO"

# ---------------------------------------------------------------------------
# THE CIRCUIT
#
#     Start Fill  ->  RO  ->  Deposit items  ->  Deposit PS  ->  Start Fill
#
# repeated until no more orders can be filled. All four runes live in the RO
# folder of the account runebook.
#
# Start Fill is where the book and the chests are; the hand-in is at RO; the
# two deposit stops empty the rewards.
START_FOLDER = ["RO"]
START_POINT = "Start Fill"

# Ceiling on laps. Each one is a full circuit of four recalls.
#
# 0 = UNLIMITED: run until a full pass over every resource fills nothing, then
# stop. That is the normal setting - the barren-lap check below is the real
# terminator, not a lap count. Set a number only to bound a test run.
MAX_CYCLES = 0

# Barren laps required before calling the run done.
#
# The sweep below is derived from MAX_ORDERS_PER_RUN, and once that is in the
# hundreds it collapses to 1 - so a single unlucky lap would end the run. This
# is the floor under it, and 2 is what the old 60-order setting worked out to
# ((81 resources + 59) // 60), so this keeps the stopping behaviour unchanged
# rather than making it hair-trigger. One extra circuit at the very end.
MIN_BARREN_LAPS = 2

# Deposit stops, visited in this order after every hand-in. Each is a recall
# followed by a single-click and one context entry.
#
#   serial   Exact serial, tried first.
#   id/hue   Fallback if the serial is gone (hue -1 = any).
#   context  Menu entries to look for, best first. Exact match is preferred;
#            the substring fallback still refuses CONTEXT_NEVER.
STATIONS = [
    {
        # Inspected: "Armory", 0x4024AAE8, ItemID 0x151A, hue 0x0000,
        # locked down at (1274, 1164, -83). Takes the order rewards.
        "label": "Deposit items",
        "enabled": True,
        "folder": ["RO"],
        "point": "Deposit items",
        "serial": 0x4024AAE8,
        "id": 0x151A,
        "hue": 0x0000,
        "context": ["Refill From Stock"],
        # Which server fill timer this spends. "master" is the safe default:
        # over-waiting costs two seconds, under-waiting costs the whole
        # deposit, silently. Change to "key" if this is an ordinary storage
        # key rather than one of the Master Keys.
        "timer": "master",
    },
    {
        # Inspected: "Ultimate Power Scroll Book", 0x4093D482, ItemID 0x2259,
        # hue 0x0481, locked down at (1265, 1167, -75). Takes power scrolls.
        #
        # NOTE the graphic clash: 0x2259 is also the Resource Order Book's, and
        # harvest_runner.py's BOD book. The serial is what tells them apart, so
        # the id/hue fallback is only safe because the hue differs (0x0481 here
        # against the order book's 0x04F7).
        "label": "Deposit PS",
        "enabled": True,
        "folder": ["RO"],
        "point": "Deposit PS",
        "serial": 0x4093D482,
        "id": 0x2259,
        "hue": 0x0481,
        "context": ["Refill From Stock"],
        "timer": "master",
    },
]

# Where to go when the whole run ends. Empty = stay at Start Fill.
#
# Set to the hand-in rune so the run finishes standing at the Resource Gatherer
# rather than out at the chests.
RETURN_FOLDER = ["RO"]
RETURN_POINT = "RO"

# ---------------------------------------------------------------------------
# RUNECRAFTING STORAGE - emptied once the hand-in is done.
#
# Inspected: "Runecrafting Storage", serial 0x411CCD22, ItemID 0x2254, Blessed,
# 1 stone. Container 1093902999 with Root Container 1104416600 (the backpack),
# so it is CARRIED inside a bag in the pack, not on the ground.
#
# It is single-clicked and answered with "Refill from stock" - the same entry
# harvest_runner.py uses on the house order books.
# After handing in the deeds it carried, the pack is re-read and any FULFILLED
# deed still in it is handed in too - deeds do get missed when a snapshot is
# stale or a drag is refused. Repeated while it makes progress, up to this many
# passes.
HANDIN_SWEEP_PASSES = 3

# ---------------------------------------------------------------------------
# ROUGH STONES - counted, never moved.
#
# Every hand-in pays rough stones plus usually an item (see HANDIN_EXPANSION),
# and the window keeps a running total of the stones for the run. The count is
# a PACK READING taken as they arrive, not a journal line: the reward message
# is not one this script has captured, and a stack that merges with one
# already held would make a message count wrong anyway.
#
# Matched on the item's own Name, the way RuneCraftAndStore.py does it, so no
# graphic has to be confirmed first. Set ROUGH_STONE_ID to the graphic as well
# if a shard rename ever breaks the name match; 0 means name only.
ROUGH_STONE_NAME = "rough stone"
ROUGH_STONE_ID = 0

# The total is PER RUN. It starts at 0 in main(), because Razor keeps a script
# loaded between runs and a counter left at 4,000 from the last one would be
# read as this one's.

# ---------------------------------------------------------------------------
# TRASH - run at the START of every lap, before any order is filled.
#
# Inspected:
#   "Portable Forge", ItemID 0x0FB1, hue 0x0000, 1 stone, in the backpack.
#   "Trash Bag (Deletes Items In 30 Seconds)", 0x4226C3E4, ItemID 0x09B2,
#   hue 0x07EA, in the backpack, 0/125 items.
#
# TRASH_ITEM_IDS is an ALLOWLIST and nothing else is ever moved. The bag deletes
# what goes in after 30 seconds, so a graphic must not be added here without
# being certain - a mistake here is not recoverable.
#
# Matched by GRAPHIC, not serial: every reward forge is a new item, so the
# serial in the inspector is only ever one of them.
TRASH_ENABLED = True

TRASH_BAG_SERIAL = 0x4226C3E4
TRASH_BAG_ID = 0x09B2
TRASH_BAG_HUE = 0x07EA

TRASH_ITEM_IDS = [
    0x0FB1,     # Portable Forge
]

# Ceiling per lap, so a move that never takes effect cannot spin.
TRASH_MAX_PER_LAP = 25

# Passes of that ceiling one BINNING may make. Gump version only.
#
# TRASH_MAX_PER_LAP is a per-CALL bound and it is shared with the frozen copy,
# so it stays at 25. A hand-in pays out an item per deed and a lap hands in up
# to MAX_ORDERS_PER_RUN of them, so 25 does not clear one trip's rewards -
# which is how the forges came to pile up. bin_the_junk() makes up to this
# many passes and stops the moment a pass finds fewer than the ceiling, so an
# ordinary lap still costs exactly one pass.
#
# 12 x 25 = 300 items a stop, comfortably over the 200-deed lap cap.
TRASH_PASSES = 12

RUNECRAFT_ENABLED = True
RUNECRAFT_SERIAL = 0x411CCD22
RUNECRAFT_ID = 0x2254
RUNECRAFT_CONTEXT = ["Refill from stock"]

# The Runecrafting Storage is an ordinary storage key, not one of the Master
# Keys, so it spends the one-second timer. See FILL_RATE_LIMITED.
RUNECRAFT_TIMER = "key"

# Context entries that must NEVER be chosen by a loose substring match. A
# storage item's menu can carry something that spends or destroys stock right
# next to the entry wanted, so an exact label is tried first and a substring
# fallback refuses anything on this list.
CONTEXT_NEVER = ["buy", "sell", "bribe", "open bankbox", "train ", "empty",
                 "destroy", "delete", "discard", "drop", "release"]

CONTEXT_TIMEOUT_MS = 3000


# =============================================================================
# CONFIG - WHAT TO FILL
# =============================================================================

# Left in the chest for every resource, gems as well as ingots. Only the
# surplus above this is spendable.
#
# Per-resource override: give a RESOURCES entry its own "keep". The peerless
# ingredients all use "keep": 0 - see the PEERLESS block.
KEEP_PER_TYPE = 0

# Orders filled before the run recalls to hand them in. One trip covers all of
# them, so raising this costs little beyond time at the chest.
#
# Was 1 while the withdraw and fill mechanics were unproven. Confirmed working
# in game on 2026-07-27 - one order withdrawn, filled, handed in, returned home.
#
# THIS IS NO LONGER THE ONLY CEILING. Pack space is checked too, and whichever
# is smaller wins - see PACK_ITEM_LIMIT. Raising this alone will not overfill
# the pack.
#
# 200 as of 2026-10-29. Whether a lap actually reaches it depends on the pack:
# the effective cap is min(pack room, this), where
#
#     pack room = (pack limit from the tooltip) - (items carried) - SAFETY
#
# and that room is then divided by the growth each hand-in causes - see
# HANDIN_EXPANSION. A 500-slot pack carrying 63 items holds 216 deeds through
# a hand-in, so at 200 THIS is the binder and the pack has room to spare. That
# is deliberate: every hand-in now asks for a replacement order, so the deeds
# come back as fast as they go in, and a smaller lap that always refills beats
# one that runs the pack to its edge.
#
# Setting this above pack room is harmless: it just means pack space always
# wins. It is NOT a reason to shrink it.
MAX_ORDERS_PER_RUN = 200

# Orders to fill for ONE resource before moving on to the next.
#
# Every order costs a Name-filter submit, a rewind and a page scan before it
# can be withdrawn - and each of those is a gump round trip with a SETTLE_MS
# pause behind it. Filling several orders for a resource while its filter is
# ALREADY APPLIED skips that setup for all but the first.
#
# 1 restores strict round-robin, which is what this did before.
#
# DO NOT set this to a huge number hoping for "just exhaust everything". That
# was version .20 and it was reverted: with a cap on withdrawals per lap, the
# first few resources ate the entire lap and Iron Ingots - position 9 - was
# never reached, every lap, with 60,000 iron in the chest. The burst is capped
# precisely so that cannot happen again. The outer loop still round-robins, so
# a resource with 400 fillable orders gets 8 a lap, not all of them.
MAX_ORDERS_PER_RESOURCE = 15

# ---------------------------------------------------------------------------
# PACK SPACE
# ---------------------------------------------------------------------------
# A withdrawn deed is an ITEM in the pack and it stays there until the hand-in.
# Run out of room and the book simply refuses to hand over the next one, which
# reads in game as "it stopped filling for no reason".
#
# The limit is read from the backpack's OWN tooltip where it reports one, so
# this is correct for whoever runs it without anybody editing a number. ServUO
# puts it there: Container.GetProperties adds
#
#     list.Add(1073841, "{0}\t{1}\t{2}", TotalItems, MaxItems, TotalWeight)
#
# (Server/Items/Container.cs). The value below is only the FALLBACK, for a
# tooltip that will not load.
#
# THE COUNT IS RECURSIVE. Container.UpdateTotals does
# `m_TotalItems += item.TotalItems + 1`, so everything inside the order bag and
# every other sub-bag counts against the same limit - which is why this is read
# off the tooltip rather than counted by walking the pack one level deep.
PACK_ITEM_LIMIT = 375

# Item slots never used, so a hand-in cannot fail on a pack that is exactly
# full. Deeds are withdrawn one at a time and each takes one slot.
PACK_ITEM_SAFETY = 5

# EXTRA pack slots each handed-in deed leaves behind.
#
# The pack does not empty as deeds are handed in - it GROWS. Handing one in
# returns a replacement deed (which merely takes the slot the old one freed,
# so it is not counted here) PLUS the reward: rough stones and usually an item.
# Confirmed in game 2026-10-29 - roughly 400 deeds in, roughly 400 items back.
#
# So the peak is NOT "carried + deeds withdrawn", it is
#
#     carried + deeds + deeds * HANDIN_EXPANSION
#
# With a 500-slot pack and 63 carried that is 63 + 2N <= 495, so N <= 216.
# Withdrawing 400 would overflow somewhere around the 216th hand-in, and the
# book simply stops handing deeds over - which in game looks like it quietly
# stopped working for no reason.
#
# 1.0 = one extra slot per hand-in. Lower it only with evidence: watch the
# "hand-in used N slot(s) for M deed(s)" line the run prints and use the real
# ratio. Raising it is always safe, it just fills fewer per lap.
HANDIN_EXPANSION = 1.0

# ---------------------------------------------------------------------------
# PACK SPACE DURING THE HAND-IN
# ---------------------------------------------------------------------------
# Slots that must be FREE before a deed is handed over.
#
# Reported from a live run: "my pack was being overfilled and i am dropping
# things". A hand-in takes one deed out and puts up to two things in - the
# reward, which the NPC drops into the pack, and the replacement order. A pack
# at its item limit does not refuse that drop; it puts the reward ON THE
# GROUND, and from this script's side that looks exactly like a hand-in that
# worked.
#
# 2 = the reward and the replacement. PACK_ITEM_SAFETY sits underneath this
# (pack_headroom already subtracts it), so the real cushion is 2 + 5.
#
# This is checked BEFORE EVERY DEED, not once a lap. orders_this_lap() is
# computed before the lap from one reading of the tooltip against an assumed
# growth, and a reward that will not stack, an order bag that fills, or a
# station that refused its fill last lap all move the real number.
HANDIN_ROOM_PER_DEED = 2

# Trips one hand-in may make to empty the pack before it gives up and carries
# the rest home.
#
# Each trip is: the carried Runecrafting Storage first, which needs no travel
# at all and is often the whole answer; then the deposit stops; then back to
# the Resource Gatherer to carry on where it left off. A deed left behind is
# not lost - it rides home and the next lap's hand-in takes it.
HANDIN_DEPOSIT_TRIPS = 4


# Pages of the filtered list to search per resource before giving up. Each page
# is 15 rows.
MAX_PAGES_PER_METAL = 4

# Pages to search when the resource's name is a SUBSTRING of another one.
#
# The book's Name filter is a substring match, so searching "Copper Ingots" also
# returns every "Dull Copper Ingots" row. Those are rejected correctly by the
# exact check - but they fill the pages, so a short scan can walk four pages of
# somebody else's orders and report "no Copper Ingots orders" with plenty of
# them waiting further in. Known collisions: Copper/Dull Copper,
# Leather/Barbed+Horned+Spined, Taint/Tainted Blade, Blight/Blighted Cotton.
MAX_PAGES_WHEN_DILUTED = 20

# Presses of Previous Page allowed when rewinding a filtered list back to page
# 1. Past this it is cheaper to reopen the book, which lands on page 1 anyway.
#
# See rewind_to_first_page: submitting a new Name filter does NOT reset the page
# position, so every resource after the first would otherwise start its scan
# wherever the previous one stopped.
MAX_REWIND_PRESSES = 4

# Refuse an order asking for more than this, whatever the budget says.
#
# Raised from 5000 after seeing the real book: Shadow Ingots orders run
# 5478-6540 each, so 5000 rejected almost every one of them and the resource
# looked skipped. This is only a sanity ceiling - the per-resource budget
# (stock minus KEEP_PER_TYPE) is what actually protects the chest.
MAX_ORDER_SIZE = 80000

# ---------------------------------------------------------------------------
# WHICH of a resource's orders to take
# ---------------------------------------------------------------------------
# Taking the SMALLEST first fills more orders from the same stock: an order
# counts the same whether it wanted 1,460 or 24,000, so spending the cheap ones
# first is strictly more orders per ingot. That is the whole point when the
# score is a count of orders handed in.
#
#   "smallest"  sort the list by Amt To Gather and take the first row. The
#               SERVER does the sorting - see ORDERS_SORT_ENABLED - so
#               this costs one button press, not a second pass over the pages.
#               If the sort is unavailable it degrades to the smallest on the
#               page in hand rather than failing.
#   "page"      the smallest that fits on the first page that has any, with no
#               sorting at all.
#   "first"     the first that fits, in list order. What this did before.
ORDER_PICK = "smallest"

# Fill passes per deed, as a FLOOR. One target usually does the whole amount;
# the extra passes cover a shard that consumes one stack at a time.
#
# The real allowance is worked out per deed from how many stacks are actually
# in the chest, because a flat number is a single-stack assumption in disguise:
# an order of 25,000 is one target against a 56,750 stack, but nine against
# stacks of 3,000, and at 6 it would give up with plenty of metal left and
# report the deed as unfillable.
#
# Raising this is nearly free. A deed that is NOT progressing exits on the
# first pass that moves nothing - it never spends the allowance - so this only
# ever buys passes that are actually filling the order.
MAX_FILL_ATTEMPTS = 6

# Hard ceiling on those passes, so a pathological chest cannot loop forever.
# 25,000 (MAX_ORDER_SIZE) can need at most this many stacks unless they are
# tiny, and consolidation normally collapses them first.
MAX_FILL_ATTEMPTS_CEILING = 40


# =============================================================================
# CONFIG - THE BOOK'S GUMPS
# =============================================================================
# Mapped from live dumps - see docs/resource-order-book-gump.md.

BOOK_GUMP = 0x06ABCE12
BOOK_ORDERS_BUTTON = 1          # "Resource Orders..." -> opens the list
BOOK_FILL_BUTTON = 5            # "Fill from backpack" -> deposits deeds held

# Which server fill timer that button spends - see FILL_RATE_LIMITED. The
# patch notes rate "the Fill from backpack button in a key, stash or list
# window" at about once a second, and the order book is a list window, so
# "key" is the reading. If deeds still go missing on the first press, try
# "master": the retry will cover either way, this only decides how long the
# script waits BEFORE finding out.
BOOK_FILL_TIMER = "key"


# =============================================================================
# CONFIG - COLLECTING A NEW ORDER AT THE HAND-IN
#
# Handing a filled order in CLEARS THE COOLDOWN on taking a new one, so the
# moment after a hand-in is the one moment a replacement is free. One new order
# is collected per deed handed in.
# =============================================================================

NEW_ORDER_ENABLED = True

# Single-click the Resource Gatherer and answer this entry. EXACT match first,
# then a guarded substring - CONTEXT_NEVER refuses anything that spends gold,
# because an NPC menu carries Buy, Sell, Bribe and Train beside the real entry.
NEW_ORDER_CONTEXT = ["Talk"]

# How long to wait for the new deed to land in the pack after answering.
NEW_ORDER_SETTLE_MS = 1200

# Put the newly collected orders into the book at the END of the lap, after
# the deposit stops, instead of leaving them for the top of the next one.
#
# "it never deposits new order deeds we get from handing in the completed
# deeds ... we can do that so it clears space in the backpack."
#
# Every hand-in earns a replacement and there is no ceiling on them (see
# NEW_ORDER_MAX_PER_TRIP), so a lap that hands in two hundred deeds ends
# carrying two hundred new ones. They are not free weight either: the room
# check reads the backpack's RECURSIVE item count, so a deed in the order bag
# costs a pack slot exactly like a loose one.
#
# THE BOOK IS AT START_POINT, not at the deposit stops, so this recalls back
# to it first. That is where the next lap starts anyway.
#
# The deposit at the top of the lap stays either way: it costs nothing when
# there is nothing to put away, and it catches a lap that ended badly.
DEPOSIT_ORDERS_AT_END = True

# Ceiling on how many replacements one trip may collect.
#
# 0 = NO CEILING: ask after every single hand-in. That is the setting you
# want - the new deed replaces the one just given up, so it costs no net pack
# slot, and those deeds are what the next lap fills.
#
# This was 60, and the comment here said it "only bites if MAX_ORDERS_PER_RUN
# is raised". It was raised, and it bit: a lap handed in far more than 60 and
# came home with 60 orders, so each lap returned fewer deeds than it spent and
# the supply ran down.
#
# The spin this used to guard against is now caught by NEW_ORDER_MAX_MISSES,
# which is the better test anyway: it stops on the NPC refusing, not on a
# number of successes.
NEW_ORDER_MAX_PER_TRIP = 0

# Consecutive hand-ins that may earn NO order before the trip stops asking.
#
# This is the real spin guard. A menu that answers without ever producing a
# deed costs a context round trip and NEW_ORDER_SETTLE_MS every time, so
# asking 200 times for nothing is minutes of nothing. A genuine refusal - the
# NPC is out, or there is a daily limit - looks exactly like that, and this
# catches it within three.
#
# The counter resets on every order that DOES come back, so an odd miss in the
# middle of a good trip costs nothing. Hand-ins carry on either way; only the
# asking stops.
NEW_ORDER_MAX_MISSES = 3

# Where new orders are parked for the trip home.
#
# Kept out of the top level of the pack on purpose: an unfilled deed sitting
# loose there is indistinguishable from one the run failed to fill, so it would
# be reported as a leftover every lap and re-examined by the filler.
#
# "a loot bag", inspected 2026-08-11: ItemID 0x0E76, hue 0x04F2, in the pack.
ORDER_BAG_SERIAL = 0x42385515
ORDER_BAG_ID = 0x0E76
ORDER_BAG_HUE = 0x04F2

# Before the first lap, hand in any FILLED deed already sitting in the pack -
# and take the replacement each one earns, the same as during a run.
#
# A run that was stopped part way, or one that ended holding deeds it could not
# hand in, leaves them there. They are worth gold and they earn a free order,
# so the run starts by cashing them rather than carrying them round all night.
#
# Only FILLED deeds go. A part-filled one is left alone: handing it in spends
# it for nothing.
STARTUP_HANDIN = True

# After that startup hand-in, run the deposit stops the way the end of a lap
# does, so the rewards it just earned do not sit in the pack for the whole run.
#
# They cost deed slots if left, and pack space is what caps orders per lap, so
# leaving them directly reduces the fill rate. Only runs when the startup
# hand-in actually cashed something, so a clean start costs no extra travel.
STARTUP_DEPOSIT = True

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
ORDERS_NEXT_BUTTON = 5          # "Next Page" - NOT drawn on the last page
ORDERS_PREV_BUTTON = 4          # NOT drawn on page 0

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

# type codes, from the same list
ORDERS_TYPE_SORT_DESC = 0       # the arrow that SAYS "asc"
ORDERS_TYPE_SORT_ASC = 1        # the arrow that SAYS "desc" - the arrows lie
ORDERS_TYPE_FILTER = 2
ORDERS_TYPE_SHIFT_LEFT = 3
ORDERS_TYPE_SHIFT_RIGHT = 4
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

# Global buttons on this gump, from the same list. Only the ones this script
# has any business with are named.
ORDERS_ADD_BUTTON = 1           # targets an item to add it
ORDERS_FILL_BUTTON = 2          # "Fill from backpack"
ORDERS_ADD_COLUMN_BUTTON = 9    # re-adds a removed column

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

# Turn server-side sorting off - the runner then takes the smallest order it
# can see on one page. Left on: sorting smallest-first is what maximises the
# number of orders a lap can fill.
ORDERS_SORT_ENABLED = True

# What to do when a page parses fewer rows than it has row buttons.
#
# It happens, and it is not the gump's fault: Razor drops EMPTY strings out of
# a gump's string table without leaving a gap, so one blank cell costs a row
# and shifts everything after it. A live page of 15 Ecru Citrine orders came
# back as 14 rows against 15 buttons.
#
#   "skip"   leave the page alone. Safe, and fills nothing - which on a book
#            where every page does it means the run does nothing at all.
#   "first"  consider ONLY the first row, paired with the first button.
#
# "first" is the default, and it is safe for a specific reason rather than an
# optimistic one: a dropped string can only shift the rows AFTER it, so the
# first row and the first button still belong together. Everything downstream
# is verified against the deed itself - work_one_order reads the deed's own
# resource and amount and DECLINES it, leaving it in the pack, if either is
# not what the row promised. The cost of being wrong is one wasted withdrawal
# that announces itself; the cost of "skip" is the whole run.
#
# It also costs nothing in efficiency when the list is sorted smallest-first,
# because the first row IS the one this script wants.
ORDERS_ON_MISMATCH = "first"

# =============================================================================
# CONFIG - PULLING FINISHED ORDERS OUT OF THE BOOK
#
# An order can complete inside the book, and it then sits there earning
# nothing. Each lap starts by taking those out and carrying them to the same
# hand-in the filled deeds go to - no extra trip, and each one earns a
# replacement order like any other hand-in.
# =============================================================================

# =============================================================================
# CONFIG - FILL ONLY
# =============================================================================
# Say "fill only" and the run stops handing anything in. Orders are filled as
# usual and the finished deeds go straight back INTO the book, where they sit
# marked Completed until a later run cashes them - a stock of finished orders
# built up ready for a tournament, instead of being spent as fast as it is made.
#
# NOTHING IS LOST. The deeds are deposited, not thrown away, and an ordinary
# run pulls them straight back out: pull_completed_orders takes everything the
# book shows as Completed, which is the same mechanism that clears a backlog.
#
# The mode FILLS AND STORES, nothing else. While it is on, the Completed side
# of the book is left alone entirely - no pull and no filter press - because
# emptying it only to bank the same deeds again in the same lap is a round trip
# that ends where it started, and the pull would spend the pack budget that the
# filling needs. "normal fill" is what cashes the stock in.
#
# "normal fill" puts it back. So does restarting the script - Razor keeps a
# script loaded between runs, and a mode left on from a previous one is exactly
# the kind of thing nobody thinks to check.
FILL_ONLY_ENABLED = True

# Matched on the WHOLE spoken line, not as a substring. Both words are ordinary
# enough that a substring test would fire on half of what is said near a bank.
FILL_ONLY_PHRASES = ["fill only", "only fill"]
FILL_NORMAL_PHRASES = ["normal fill", "fill normal", "fill all"]

# Only the character running THIS copy may say it, confirmed on the journal
# entry's Serial - names are not unique and global chat puts "System" in Name.
FILL_ONLY_SELF_ONLY = True

# ms spent listening at startup, BEFORE the first hand-in.
#
# "fill only" is said at the START of a run, and the startup hand-in is the
# very first thing that happens - so without a pause there is nothing to say it
# to, and a run meant to bank its deeds would cash the pack before hearing a
# word. This is that pause, and it is the only reason it exists.
#
# 0 skips the wait, which means the mode can only be set after the startup
# hand-in has already run.
FILL_ONLY_LISTEN_MS = 12000

# WHAT THE COMPLETED COLUMN READS FOR AN ORDER THAT IS NOT FINISHED.
#
# Typed into the book's own Completed filter box alongside the resource name
# on EVERY fill scan, so a finished order never appears on a page the filler
# reads in the first place.
#
# WAS FILL-ONLY, AND IS NOT ANY MORE. Reported with a capture: the book
# filtered to "Frostwo", 99 rows, Completed reading Yes down most of them -
# "when it's doing the completed orders, it's still going through different
# resources ... this just wastes time". The Name filter brings a resource's
# COMPLETED orders back along with everything else, and find_first_order picks
# on name and amount without ever reading the Completed cell, so a finished
# order matches like any other and the fill phase was collecting them one
# resource at a time.
#
# That used to be worth something, when the finished-order pull was rationed
# and a lap could only clear a few. It is worth nothing now: the sweep takes
# EVERY row the Completed = Yes filter shows, in one filtered pass, until none
# are listed. A finished order picked up by the fill phase costs a name-filter
# submit, a rewind and a page scan to collect what the sweep takes in one
# press - and spends a slot of the lap's deed cap doing it.
#
# WHY THE BOOK IS ASKED RATHER THAN THE ROWS. Filtering in the script would
# mean trusting the Completed cell, and that cell is the one Razor's string
# table drops when it is empty (see string_shift_note). The server has no such
# problem.
#
# Matched the same way COMPLETED_FILTER_TEXT is - a substring, case-insensitive
# - and "No" is not a substring of "Yes", so the two cannot overlap.
#
# Set "" to switch this off and go back to filtering on the name alone.
UNFINISHED_FILTER_TEXT = "No"

# =============================================================================
# CONFIG - FINISHED ORDERS
# =============================================================================
# Take the deeds the book already shows as Completed out of it, for the
# hand-in. Ignored while "fill only" is on, which banks deeds rather than
# cashing them.
PULL_COMPLETED = True

# What the Completed column reads for a finished order. Matched by the book's
# own filter, which is a substring match like the Name one.
COMPLETED_FILTER_TEXT = "Yes"

# Extra ceiling per lap on finished orders, ON TOP of pack space.
#
# 0 = no extra ceiling: take finished orders until the pack budget is spent or
# none show Yes any more. That is the setting you want. Completed orders are
# ALREADY paid for - the resources are spent and the deed is sitting in the
# book doing nothing - so clearing them always beats filling a new one.
#
# This was 15, which meant a backlog cleared 15 a lap. With thousands of
# finished orders in the book that is hundreds of laps of travel to collect
# what was already earned.
#
# ONE filter press per sweep, not one per deed. A row press restates the filter
# in its own box, so the Completed filter survives every withdrawal - and
# withdrawing a row takes it OFF the list, so the next one rises to the top.
#
# Pack space is the ONLY bound: the budget comes from pull_ceiling(), which
# allows for the growth each hand-in causes. MAX_ORDERS_PER_RUN and
# MAX_ORDERS_PER_RESOURCE are rules about FILLING and do not apply - a finished
# order spends nothing, so there is no reason to ration it by type or by lap. A
# lap that spends its whole pack on finished orders fills nothing new, which is
# the intent: the next lap takes the next batch, until no order shows Yes.
COMPLETED_MAX_PULL = 0

# Pages of the filtered result to look through per pull. A sweep normally never
# leaves page 1 - the list shrinks from the top as rows come off it - so this
# only bites on a page whose rows and buttons disagree.
COMPLETED_MAX_PAGES = 40

# Finished deeds whose OWN tooltip is read as a check on the filter.
#
# THE FILTER IS THE AUTHORITY. Every row on a list filtered to Completed = Yes
# is a finished order, so the pull takes the top row without reading each row's
# Completed cell first. That cell is parsed out of the gump's strings, and a
# parse that read it blank made the row read as "not finished" and SKIPPED it -
# a book full of finished orders handing over nothing and reporting none left.
#
# What is still read is the deed itself, because it is the only thing that can
# prove the filter was honoured: the FIRST deed of every sweep, always, plus
# one in every N after it. A deed that comes out unfinished means the list is
# not the list we think it is, and the sweep stops there.
#
#     0 = the first deed of each sweep only
#     1 = every deed, which is what this used to do
#
# Nothing is risked by trusting the filter in between: hand_in gives up a deed
# only if deed_is_complete says so, so an unfinished one taken by mistake rides
# home, is named in the "NOT handed in" list, and goes back into the book on
# the next lap's deposit_new_orders.
COMPLETED_VERIFY_EVERY = 25

# Settle after each press on the order list WHILE finished orders are being
# pulled. Everything else keeps SETTLE_MS.
#
# One deed is three presses deep, not one: apply the Completed filter, press
# the row button, then wait for the deed to land in the pack. At SETTLE_MS
# that is 1.8s of pausing per deed before any server latency, and a lap can
# pull a couple of hundred - so this is the number that decides whether
# clearing the backlog costs five minutes a lap or fifteen.
#
# 500 as of 2026-10-29. Set 0 to fall back to SETTLE_MS.
#
# If this is too low the symptom is specific and safe: withdraw() diffs the
# pack and says "Row button N put nothing in the pack", then the pull stops.
# It does not press on regardless.
COMPLETED_PULL_SETTLE_MS = 500

# Rounds of "sweep the book, cash the pack, come back" one lap may make before
# it gives up and gets on with filling.
#
# "no matter how many times it has to go back and forth to hand them in" - so
# this is deliberately high. It is not a ration; it is the bound that stops a
# book which cannot be emptied from travelling for ever, and a lap that hits
# it says so.
#
# Each round is a pack's worth: at 200 deeds a round, 20 rounds is 4,000
# finished orders in one lap.
COMPLETED_HANDIN_ROUNDS = 20


# Row buttons run continuously across pages, 15 to a page:
#     first row button of page N = ROW_BUTTON_BASE + (N - 1) * ROWS_PER_PAGE
# Confirmed against live pages 1-4. Derived from the layout at runtime anyway;
# these are only the sanity check.
# The first withdraw button, = ORDERS_CONTROL_BASE + ORDERS_COLUMN_STRIDE*5.
# Derived at runtime by orders_ids(); this is the expected value only, and it
# moves the moment a column is added or removed.
ROW_BUTTON_BASE = 40
ROWS_PER_PAGE = 15

# The Name filter is a SUBSTRING match, so the term is the resource's full name
# and every row is still checked EXACTLY afterwards. Filtering "Valorite"
# returns "Valorite Granite"; filtering "Iron Ingots" also returns
# "Shadow Iron Ingots".


# =============================================================================
# CONFIG - RESOURCES. The table the book's orders are matched against.
# =============================================================================
# `name` is EXACTLY what the ORDER BOOK calls it, because that string does three
# jobs: it is typed into the Name filter, matched against the row, and matched
# against the withdrawn deed.
#
# THE BOOK'S NAME IS NOT ALWAYS THE METAL'S NAME. Shadow Iron is listed as
# "Shadow Ingots". A name that does not match returns an empty filter, and the
# resource silently looks skipped rather than reporting an error - so take these
# from the book itself, never from ServUO or from the item's own tooltip.
# `diag_resource_orders.py` prints the book's real vocabulary; run it after any
# change here.
#
# `id` + `hue` identify the stack in the chest.
#
#   Ingots  all nine share ItemID 0x1BF2 and are told apart ONLY by hue - every
#           stack is named "<amount> ingots", so the name carries the count and
#           not the metal. Hues verified against ServUO
#           Scripts/Misc/ResourceInfo.cs.
#   Gems    each has its own graphic and no meaningful hue, so hue is -1 (any).
#
# Anything not listed here is ignored, whatever the book asks for.

# EVERY NAME HERE CAME FROM THE BOOK ITSELF, harvested by diag_order_names.py
# across all 540 pages on 2026-07-28. Do not edit them from memory, from ServUO
# or from an item's own tooltip - a name that is not the book's returns an empty
# filter, and the resource looks skipped rather than erroring.
#
# The previous table was largely wrong: 38 entries the book never asks for
# (transcribed from a screenshot of the CHEST, not the book) and 48 the book
# wants that had no entry at all.
#
# Note the book's own typo: "Star Saphhire" has 144 orders against 15 for the
# correct spelling, so both are listed. `item_name` is what to look for in the
# chest when it differs from the book's spelling.
#
# Two book spellings, ONE gem - and resource_of can only name a stack once, so
# the first of the two took every stack and the second was skipped every lap
# as "not in the chest census at all". `shares_stock_with` is what fixes that:
# the entry carrying it finds nothing of its own and draws on the named
# entry's stacks instead. See all_resource_stacks.
#
# `id`/`hue` are for identifying the STACK, and are only filled in where they
# have been verified. `id: 0` with `"by": "name"` matches the item by its own
# name instead, which is right for anything that carries its name (Taint, Bone)
# and wrong for anything that does not (an ingot stack is "<amount> ingots").
#
# The comment on each line is how many orders the book held for it.

RESOURCES = [
    {"name": "Agapite Granite",            "id": 0, "hue": -1, "by": "name",}, # 179 orders
    {"name": "Magewood Boards",            "id": 0, "hue": -1, "by": "name",}, # 169 orders
    {"name": "Amber",                      "id": 0, "hue": -1, "by": "name",}, # 167 orders
    {"name": "Muculent",                   "id": 0, "hue": -1, "by": "name",}, # 165 orders
    {"name": "Frostwood Boards",           "id": 0, "hue": -1, "by": "name",}, # 162 orders
    {"name": "Bloodwood Boards",           "id": 0, "hue": -1, "by": "name",}, # 161 orders
    {"name": "Taint",                      "id": 0, "hue": -1, "by": "name",}, # 160 orders
    {"name": "Darkwood Boards",            "id": 0, "hue": -1, "by": "name",}, # 159 orders
    {"name": "Regular Leather",            "id": 0x1081, "hue": 0x0000},  # 159 orders
    # 624 Amethyst, Item Inspector 2026-10-29, hue 0x0000
    {"name": "Amethyst",                   "id": 0x0F16, "hue": -1,}, # 155 orders
    {"name": "Dark Medusa Scales",         "id": 0, "hue": -1, "by": "name",}, # 154 orders
    {"name": "Bone",                       "id": 0, "hue": -1, "by": "name",}, # 153 orders
    {"name": "Corruption",                 "id": 0, "hue": -1, "by": "name",}, # 152 orders
    {"name": "Bronze Granite",             "id": 0, "hue": -1, "by": "name",}, # 150 orders
    {"name": "Barbed Leather",             "id": 0x1081, "hue": [0x0851, 0x01C1]}, # 149 orders
    {"name": "Sand",                       "id": 0, "hue": -1, "by": "name",}, # 149 orders
    {"name": "Verite Granite",             "id": 0, "hue": -1, "by": "name",}, # 149 orders
    {"name": "Brilliant Amber",            "id": 0x3199, "hue": -1},      # 148 orders
    {"name": "Copper Granite",             "id": 0, "hue": -1, "by": "name",}, # 148 orders
    {"name": "Light Medusa Scales",        "id": 0, "hue": -1, "by": "name",}, # 148 orders
    # Mythril is this shard's OWN metal - it is in no ServUO table, like the
    # Magewood and Darkwood boards. Confirmed by Item Inspector 2026-08-18:
    # ItemID 0x1BF2, hue 0x0057, stack named "293 ingots", tooltip line 3
    # "Mythril". It shipped as {"id": 0, "hue": -1, "by": "name"}, which could
    # never match - an ingot stack is called "<amount> ingots" and names no
    # metal - so all 146 of its orders were unfillable.
    {"name": "Mythril Ingots",             "id": 0x1BF2, "hue": 0x0057}, # 146 orders
    # 281 Ruby, Item Inspector 2026-10-29, hue 0x0000
    {"name": "Ruby",                       "id": 0x0F13, "hue": -1,}, # 145 orders
    {"name": "Spined Leather",             "id": 0x1081, "hue": [0x08AC, 0x0283]}, # 145 orders
    {"name": "Fertile Dirt",               "id": 0, "hue": -1, "by": "name",}, # 144 orders
    # Item Inspector, 2026-10-29: serial 0x41204919, ItemID 0x0F0F, hue
    # 0x0000, Name "37770 Star Sapphire". Matching by GRAPHIC instead of
    # by name is what stops the whole pile going invisible whenever the
    # stack's Name has not arrived yet - the Mythril lesson above, again.
    # hue -1 because the graphic alone is the gem, which is how gems work.
    {"name": "Star Saphhire",              "id": 0x0F0F, "hue": -1, "item_name": "Star Sapphire",}, # 144 orders
    {"name": "Valorite Granite",           "id": 0, "hue": -1, "by": "name",}, # 144 orders
    {"name": "White Pearl",                "id": 0x3196, "hue": -1},      # 143 orders
    {"name": "Dread Horn Mane",            "id": 0, "hue": -1, "by": "name",}, # 142 orders
    {"name": "Citrine",                    "id": 0, "hue": -1, "by": "name",}, # 141 orders
    {"name": "Diamond",                    "id": 0, "hue": -1, "by": "name",}, # 138 orders
    {"name": "Emerald",                    "id": 0, "hue": -1, "by": "name",}, # 137 orders
    {"name": "Lard of Paroxysmus",         "id": 0, "hue": -1, "by": "name",}, # 136 orders
    {"name": "Scourge",                    "id": 0, "hue": -1, "by": "name",}, # 135 orders
    {"name": "Yew Boards",                 "id": 0, "hue": -1, "by": "name",}, # 134 orders
    {"name": "Blight",                     "id": 0, "hue": -1, "by": "name",}, # 132 orders
    {"name": "Gold Granite",               "id": 0, "hue": -1, "by": "name",}, # 132 orders
    {"name": "Grizzled Bones",             "id": 0, "hue": -1, "by": "name",}, # 126 orders
    {"name": "Horned Leather",             "id": 0x1081, "hue": [0x0845, 0x0227]}, # 126 orders
    {"name": "Putrefaction",               "id": 0, "hue": -1, "by": "name",}, # 126 orders
    {"name": "Dull Copper Granite",        "id": 0, "hue": -1, "by": "name",}, # 123 orders
    {"name": "Sapphire",                   "id": 0, "hue": -1, "by": "name",}, # 122 orders
    {"name": "Heartwood Boards",           "id": 0, "hue": -1, "by": "name",}, # 120 orders
    {"name": "Tourmaline",                 "id": 0, "hue": -1, "by": "name",}, # 120 orders
    {"name": "Captured Essence",           "id": 0, "hue": -1, "by": "name",}, # 116 orders
    {"name": "Eye of the Travesty",        "id": 0, "hue": -1, "by": "name",}, # 116 orders
    {"name": "Shadow Granite",             "id": 0, "hue": -1, "by": "name",}, # 115 orders
    {"name": "Dull Copper Ingots",         "id": 0x1BF2, "hue": 0x0973},  # 101 orders
    {"name": "Shadow Ingots",              "id": 0x1BF2, "hue": 0x0966},  # 84 orders
    {"name": "Ash Boards",                 "id": 0, "hue": -1, "by": "name",}, # 77 orders
    {"name": "Diseased Bark",              "id": 0x318B, "hue": -1},      # 71 orders
    {"name": "Valorite Ingots",            "id": 0x1BF2, "hue": 0x08AB},  # 66 orders
    {"name": "High Quality Granite",       "id": 0, "hue": -1, "by": "name",}, # 62 orders
    {"name": "Agapite Ingots",             "id": 0x1BF2, "hue": 0x0979},  # 61 orders
    {"name": "Bronze Ingots",              "id": 0x1BF2, "hue": 0x0972},  # 60 orders
    {"name": "Oak Boards",                 "id": 0, "hue": -1, "by": "name",}, # 38 orders
    {"name": "Verite Ingots",              "id": 0x1BF2, "hue": 0x089F},  # 37 orders
    {"name": "Copper Ingots",              "id": 0x1BF2, "hue": 0x096D},  # 31 orders
    {"name": "Gold Ingots",                "id": 0x1BF2, "hue": 0x08A5},  # 29 orders
    {"name": "Regular Boards",             "id": 0, "hue": -1, "by": "name",}, # 25 orders
    {"name": "Luminescent Fungi",          "id": 0x3191, "hue": -1},      # 21 orders
    {"name": "Black Scales",               "id": 0, "hue": -1, "by": "name",}, # 19 orders
    {"name": "Switch",                     "id": 0, "hue": -1, "by": "name",}, # 19 orders
    {"name": "Delicate Scales",            "id": 0, "hue": -1, "by": "name",}, # 17 orders
    {"name": "Small Piece of Blackrock",   "id": 0x0F28, "hue": -1},      # 17 orders
    {"name": "Yellow Scales",              "id": 0, "hue": -1, "by": "name",}, # 17 orders
    {"name": "Green Scales",               "id": 0, "hue": -1, "by": "name",}, # 16 orders
    {"name": "Parasitic Plant",            "id": 0, "hue": -1, "by": "name",}, # 16 orders
    # The correctly spelled half of the book's two Star Sapphire order
    # types. Same gem, so it has no graphic of its own and mirrors the
    # stacks of the typo entry rather than competing with it.
    {"name": "Star Sapphire",              "id": 0, "hue": -1, "by": "name",
     "shares_stock_with": "Star Saphhire",}, # 15 orders
    {"name": "Bark Fragment",              "id": 0x318F, "hue": -1},      # 14 orders
    {"name": "Raw Fish Steak",             "id": 0, "hue": -1, "by": "name",}, # 13 orders
    {"name": "Blue Scales",                "id": 0, "hue": -1, "by": "name",}, # 12 orders
    {"name": "Red Scales",                 "id": 0, "hue": -1, "by": "name",}, # 11 orders
    {"name": "White Scales",               "id": 0, "hue": -1, "by": "name",}, # 8 orders
    {"name": "Blue Diamond",               "id": 0x3198, "hue": -1},      # 1 orders
    {"name": "Dark Sapphire",              "id": 0x3192, "hue": -1},      # 1 orders
    {"name": "Ecru Citrine",               "id": 0x3195, "hue": -1},      # 1 orders
    # The one gap in an otherwise complete 0x3192-0x3199 run, and the only gem
    # of that block missing from RESOURCES entirely - so its stock was
    # invisible and no order for it could ever be filled. Confirmed by Item
    # Inspector 2026-08-18: ItemID 0x3194, hue 0x0000, 6517 in the chest.
    #
    # It is matched by GRAPHIC like the rest of the block, not by name. Name
    # matching is what makes "Perfect Emerald" and "Emerald" dangerous
    # neighbours - see deed_matches_resource, which already calls that out.
    {"name": "Perfect Emerald",            "id": 0x3194, "hue": -1},      # not in the harvested book
    {"name": "Fire Ruby",                  "id": 0x3197, "hue": -1},      # 1 orders
    {"name": "Iron Ingots",                "id": 0x1BF2, "hue": 0x0000},  # 1 orders
    {"name": "Turquoise",                  "id": 0x3193, "hue": -1},      # 1 orders
    {"name": "Raw Ribs",                   "id": 0x09F1, "hue": -1},      # 1 orders
]

# Peerless ingredients are spendable to the last one - the obelisks refill them
# and more can be added by hand. Everything else keeps KEEP_PER_TYPE back.
#
# Only the ingredients from the peerless chest are listed. General resources the
# book also asks for (Bone, Sand, Fertile Dirt, Switch, Raw Fish Steak,
# Parasitic Plant, blackrock, scales, granite, boards) keep their reserve.
KEEP_NOTHING = [
    "Taint", "Blight", "Corruption", "Scourge", "Putrefaction", "Muculent",
    "Dread Horn Mane", "Captured Essence", "Eye of the Travesty",
    "Grizzled Bones", "Lard of Paroxysmus", "Diseased Bark",
    "Luminescent Fungi", "Bark Fragment",
]

for _entry in RESOURCES:
    if _entry["name"] in KEEP_NOTHING:
        _entry["keep"] = 0


# =============================================================================
# CONFIG - WOOD BOARDS
#
# Boards go loose in one of the CHESTS above, the same as the ingots, so the
# census finds them with no extra plumbing. The ONLY thing that has to work is
# telling one wood from another.
# =============================================================================

# The board graphic. 0x1BD9 is deliberately NOT here: that is the Wood Storage
# key's own graphic (harvest_runner's WOOD_STORAGE_ID), and including it would
# have the runner count the key itself as a stack of boards.
BOARD_IDS = [0x1BD7]

# hue -> the name the BOOK uses for it. EMPTY until filled from a real stack.
#
# Boards are told apart by HUE, not by name, for the same reason ingots are: a
# stack is called "<amount> boards" and says nothing about the wood. Until a
# hue is listed here the runner cannot tell one wood from another, and it will
# NOT guess - pouring Oak into a Magewood order cannot be undone.
#
# HOW TO FILL THIS IN: put a stack of each wood in the chest and run the script
# once. The stock report names every board stack whose hue it does not know,
# with the exact line to paste in here. Nothing else is needed.
#
# Note the vocabularies differ, exactly as they do for ingots ("golden" on the
# stack, "Gold" in the book): the storage window says "Plain", the book calls
# the same wood "Regular Boards". The name on the LEFT here must be the book's.
# Confirmed from a live chest dump on 2026-08-03 by diag_chest_contents.py.
# Eight of the nine name their wood on the stack's third tooltip line, exactly
# as ingots name their metal:
#
#     20060 board / Weight: 20060 stones / ash
#
# Note "Magewood" and "Darkwood" arrive capitalised where the other six are
# lower case - they are this shard's own woods and are in no ServUO table, so
# the dump is the ONLY source for them.
BOARD_HUES = {
    # Hue 0x0000 carries NO wood line at all, which is how the default wood
    # renders - the same way plain iron is the one ingot with no third line
    # (see docs/resource-order-book-gump.md). Nothing else in the chest uses
    # 0x1BD7, so there is no other candidate. The book calls it "Regular
    # Boards"; the wood storage window calls the same wood "Plain".
    "Regular Boards":   0x0000,      # 91,715 on hand
    "Oak Boards":       0x07DA,      # 189,690
    "Ash Boards":       0x04A7,      # 20,060
    "Yew Boards":       0x04A8,      # 8,400
    "Heartwood Boards": 0x04A9,      # 5,460
    "Bloodwood Boards": 0x04AA,      # 3,085
    "Frostwood Boards": 0x047F,      # 1,840
    "Magewood Boards":  0x0AAC,      # 90
    "Darkwood Boards":  0x078C,      # 80
}

# =============================================================================
# CONFIG - DRAGON SCALES
#
# The same trap as the boards, and for the same reason: every colour of scale
# is a stack called "<amount> dragon scales". The colour is in the HUE only -
# unlike the ingots, the tooltip does not even name it.
#
# So the seven scale entries in RESOURCES, all shipped as
# {"id": 0, "hue": -1, "by": "name"}, could never match anything: nothing is
# ever literally named "green scales".
# =============================================================================

SCALE_IDS = [0x26B4]

# hue -> the name the BOOK uses. Only Green is confirmed.
#
# Green Scales is from the Item Inspector, 2026-08-13: ItemID 0x26B4,
# hue 0x0851, in the peerless chest. The rest are NOT guessed - run once and
# the stock report prints every scale hue it does not recognise, with the line
# to paste. You can read the colours off the stacks in game.
#
# Hues seen in the chest dump of 2026-08-03 that still need a colour against
# them: 0x0455, 0x066D, 0x08A8, 0x08FD. All are mapped now, as is 0x08B0
# ("sea serpent scales"), which the shard accepts for BLUE orders.
#
# 0x08AF ("Medusa scales") is NOT mapped and must not be: Medusa has its own
# book entries, Dark Medusa Scales and Light Medusa Scales.
#
# Delicate Scales is NOT here on purpose: that stack really is named "delicate
# scales" (ItemID 0x573A), so the plain name match already works for it.
# EVERY hue in the chest, from Item Inspector dumps on 2026-08-18. All are
# ItemID 0x26B4 and all are named "<amount> dragon scales" with NO third
# tooltip line - so unlike the ingots, boards and granite, the stack itself
# cannot be made to say which colour it is. The hue is the only signal, and
# only a person looking at it in game can map hue -> colour.
#
#   hue      amount   serial        colour
#   0x0851        7   0x409083A4    Green
#   0x0455     1353   0x40908214    Black
#   0x066D     5388   0x40908071    Red
#   0x08A8     4854   0x40908143    Yellow
#   0x08FD     2657   0x40908376    White
#   0x08B0        ?        ?         Blue - these are SEA SERPENT scales, and
#                                    the shard accepts them for blue orders
#
# All five read off the stacks in game, 2026-08-18. Nothing here is guessed and
# nothing came from ServUO - this shard has already turned out to have
# resources ServUO does not (Magewood and Darkwood boards, Mythril ingots), and
# pouring red scales into a green order cannot be undone.
#
# BLUE SCALES is 0x08B0, the SEA SERPENT scales - confirmed in game 2026-08-20.
# The shard accepts them for a Blue Scales order even though the stack comes
# off a different creature, so the note that used to sit here ("their own
# creatures rather than dragon colours - do not map them") was wrong about
# this one. It is still right about Medusa: 0x08AF has its own book entries
# (Dark Medusa Scales, Light Medusa Scales) and must NOT be mapped to blue.
SCALE_HUES = {
    "Green Scales":  0x0851,
    "Black Scales":  0x0455,
    "Red Scales":    0x066D,
    "Yellow Scales": 0x08A8,
    "White Scales":  0x08FD,
    "Blue Scales":   0x08B0,     # sea serpent scales - the shard takes these
}

# =============================================================================
# GRANITE - the same trap a third time.
# =============================================================================
# A granite stack is called "<amount> granite" and says nothing about which
# metal it is, so all nine entries shipped as {"id": 0, "hue": -1, "by": "name"}
# could never match anything. Exactly the ingot trap and the board trap.
#
# 0x1779 is the graphic the harvest runner already treats as granite in its
# PURGE_ID list. If nothing in the chest matches it, the "not identified at
# all" report below prints every graphic it found instead, which is how to
# correct this without guessing.
GRANITE_IDS = [0x1779]

# hue -> the name the BOOK uses. EMPTY ON PURPOSE.
#
# Nothing here is guessed. Run once with granite in the chest and the stock
# report prints every granite hue it finds with the exact line to paste, the
# same way BOARD_HUES was filled. Pouring Verite into a Valorite order cannot
# be undone, and the shard's hues are not necessarily ServUO's - two of the
# nine woods turned out to be this shard's own inventions.
#
# The nine the book asks for, from the order counts in RESOURCES:
# EVERY granite stack is NAMED "<amount> high quality granite", whatever metal
# it actually is. The metal is on the stack's THIRD tooltip line, exactly as
# ingots and boards name theirs:
#
#     402 High Quality Granite
#     Weight: 402 Stones
#     Valorite                      <- the metal, and the only thing that says it
#
# Confirmed by Item Inspector 2026-08-18: ItemID 0x1779, hue 0x08AB, named
# "402 high quality granite", tooltip line 3 "Valorite".
#
# That naming is why granite could not simply be left unlisted the way boards
# and scales were - see the note in the family import below. It is also why the
# unknown-hue report prints each stack's metal line: you do not have to match
# colours by eye, the stack says what it is.
# All nine confirmed by Item Inspector, 2026-08-18. The left-hand name is the
# BOOK's; the comment is what the STACK's tooltip says, and the two differ for
# three of them - the same trap as the ingots, where the stack says "golden"
# and the book says "Gold".
GRANITE_HUES = {
    "High Quality Granite": 0x0000,   # no third line at all - the plain one
    "Dull Copper Granite":  0x0973,   # tooltip: Dull Copper
    "Shadow Granite":       0x0966,   # tooltip: Shadow Iron
    "Copper Granite":       0x096D,   # tooltip: Copper
    "Bronze Granite":       0x0972,   # tooltip: Bronze
    "Gold Granite":         0x08A5,   # tooltip: Golden
    "Agapite Granite":      0x0979,   # tooltip: Agapite
    "Verite Granite":       0x089F,   # tooltip: Verite
    "Valorite Granite":     0x08AB,   # tooltip: Valorite
}

# Every family of "one graphic, the hue is the resource". Boards, scales and
# granite behave identically, so they are driven from one table rather than
# three copies of the same loop - the ingots are already handled entry by entry.
# "generic" is the bare name EVERY stack in the family carries, when that name
# happens to collide with one of the resource names. Only granite has this
# problem: every stack is "<amount> high quality granite", and there is a
# resource called High Quality Granite. Boards are "<amount> boards" and scales
# are "<amount> dragon scales", which collide with nothing.
HUE_FAMILIES = [
    {"label": "board", "ids": BOARD_IDS, "hues": BOARD_HUES},
    {"label": "scale", "ids": SCALE_IDS, "hues": SCALE_HUES},
    {"label": "granite", "ids": GRANITE_IDS, "hues": GRANITE_HUES,
     "generic": "High Quality Granite"},
]

# Give those entries a graphic to match on, and DISARM the ones still without a
# hue.
#
# The old note here said an entry with no hue "keeps its 'by': 'name' match,
# which is harmless - it simply will not match a stack called '<amount> boards'".
# That was true of boards and scales and is FALSE of granite, because every
# granite stack is literally named "<amount> high quality granite" and there is
# an entry called "High Quality Granite". So the name match did not fail
# harmlessly - it claimed EVERY granite stack, of every metal, as High Quality
# Granite. A Valorite stack was then offered to fill a High Quality order, the
# server refused it, and the deed sat at 0/429 while the runner reported that
# neither targeting nor dragging worked.
#
# An unidentified stack must be INVISIBLE, never mistaken for something else:
# invisible costs a skipped order, mistaken pours the wrong metal into a deed
# and cannot be undone. So a family member without a hue is marked unmatchable
# and the stock report names it.
# Disarming is SURGICAL - only the one entry whose name the generic stack name
# would claim. A blunter rule ("anything ending in Scales") breaks Delicate
# Scales, which is a genuinely differently-named item (0x573A) that the plain
# name match identifies correctly and always has.
UNMATCHABLE = "__no_hue_listed__"

for _family in HUE_FAMILIES:
    _generic = _family.get("generic")
    for _entry in RESOURCES:
        _hue = _family["hues"].get(_entry["name"])
        if _hue is not None:
            _entry["id"] = _family["ids"][0]
            _entry["hue"] = _hue
            _entry.pop("by", None)
        elif _generic and _entry["name"] == _generic:
            _entry["by"] = UNMATCHABLE


# Which of the above to work, in order. Empty = every entry in RESOURCES.
WORK_RESOURCES = []

# Worked FIRST every lap, before anything else, in the order given here.
#
# RESOURCES is sorted by how many orders the BOOK held when it was harvested,
# which has nothing to do with how much of each is in the chest. Iron Ingots
# sits at #78 of 79 because the book wanted one of them that day - so with
# MAX_ORDERS_PER_RUN withdrawals a lap, the lap ended tens of resources before
# its turn, every lap, while 60,000 iron sat in the chest.
#
# Put whatever you have deep stock of here. These names must match RESOURCES
# exactly; startup says so if one does not. Everything not listed still gets
# its turn through the usual rotation, which resumes where it left off.
PRIORITY_RESOURCES = [
    "Iron Ingots",
    "Regular Boards",
]

# Merge a metal's stacks into one when the biggest cannot cover what an order
# still needs. The chest holds a dozen iron stacks and several of most other
# metals; without this, a nearly-spent metal ends up spread across scraps that
# no single target can satisfy.
CONSOLIDATE_STACKS = True

# Tidy the chest before doing anything else: every metal merged down to one
# stack. Costs one drag per surplus stack (about a second each), once per run,
# and after the first pass there is usually nothing left to do.
#
# Worth it beyond neatness - the chest is capped at 125 items, and one stack per
# metal means one target fills any order.
ORGANIZE_CHEST = True

# A DEEPER tidy, run at the moment a lap can no longer fill anything.
#
# The lap-start tidy above only ever makes moves that absorb a whole stack,
# because those are the only ones guaranteed to reduce the stack count. That
# leaves real work undone: three 40,000 stacks under a 60,000 cap fit into
# nowhere, so absorb-only walks away from 120,000 ingots sitting in three
# stacks that should be two. Confirmed against the real function offline -
# it made ZERO moves on that layout.
#
# This pass also pours partial stacks together to make FULL ones, so a
# resource ends as N stacks of MAX_STACK plus at most one remainder. It runs
# once, when nothing is left to fill, with both chest windows already open -
# so it costs no travel and delays no filling.
ORGANIZE_WHEN_DONE = True

# Most a single stack can hold. Iron runs to 840,000, so it can never be one
# stack - consolidation fills stacks to this and leaves at most one partial.
MAX_STACK = 60000

# Ceiling on merge moves per resource. Iron across a dozen stacks needs about
# that many; the bound is only there so a merge that never takes effect cannot
# spin.
MAX_MERGE_MOVES = 40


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
CONTENTS_TIMEOUT_MS = 4000
PROPS_TIMEOUT_MS = 1500
TARGET_TIMEOUT_MS = 4000
TARGET_SETTLE_MS = 400          # confirmed necessary on this shard
SETTLE_MS = 600
MOVE_PAUSE_MS = 900             # drag rate limit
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

# A fill is verified by RESULT - did the deeds or the stock actually move -
# and pressed again if it did not. This is what makes the two numbers above
# safe to be wrong about: if the gate lets a press through too early, the
# retry catches it.
FILL_RETRIES = 5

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
MSG_CANNOT_SEE = ["you cannot see", "that is too far away"]
MSG_ORDER_FULL = ["the order is complete", "order has been filled"]


# =============================================================================

# =============================================================================
# CONFIG - THE STATUS WINDOW
# =============================================================================
# One window that says what the run is doing, instead of a few hundred messages
# a lap scrolling up the left of the screen.
#
# It is PASSIVE: no buttons, nothing to answer, and nothing in the run waits on
# it. Say "status off" to put the messages back mid-run.
STATUS_GUMP_ENABLED = True

# An arbitrary unique tag, the same ASCII convention the other custom windows
# in this project use: "ROST". It must not collide with the book's gump ids -
# those are read from the server and are nothing like this.
STATUS_GUMP_ID = 0x524F5354

STATUS_GUMP_X = 20
STATUS_GUMP_Y = 40

# Everything inside is measured from these, never written as a number that
# happens to fit. A test walks every element and fails if any of it lands
# outside the window or below it.
STATUS_GUMP_WIDTH = 540
STATUS_COL_LEFT = 20
STATUS_COL_A = 280              # "have", and the left-hand stat
STATUS_COL_B = 380              # "spend", and the right-hand stat
STATUS_COL_STACKS = 470
STATUS_ROW_HEIGHT = 20

# Roughly how wide a character of gump label text is. Only used to keep things
# from overlapping, so it is a slight over-estimate on purpose.
STATUS_CHAR_WIDTH = 9

# Resource rows the window shows, biggest holding first. The chest can hold 79
# different things and a window that tall would cover the game, so the rest
# are counted on a "+ N more" line.
STATUS_MAX_RESOURCES = 14

# Lines of the run's own log kept at the foot of the window. THIS is where the
# quietened messages go, and it is the difference between "it went quiet" and
# "it is still telling me what it is doing".
STATUS_TICKER_LINES = 5

# Never redraw more often than this. Re-sending a gump replaces it, which
# flickers and - the real cost - puts it back at STATUS_GUMP_X/Y, so a window
# you have dragged somewhere snaps home. A phase change always redraws.
STATUS_REDRAW_MS = 900

# Routine lines stay in the window and OUT of the game's message area.
#
# Warnings and errors print whatever this says - a quiet run must still shout
# when something is wrong - and so does everything, if the window is not there.
# See status_on().
JOURNAL_QUIET = True

# Spoken, like "fill only": said by you, on a line of its own. "status off"
# gives the message area back without stopping the run.
STATUS_OFF_PHRASES = ["status off", "hide status"]
STATUS_ON_PHRASES = ["status on", "show status"]

# Gump label hues, which are NOT the message hues below - a gump label takes a
# client colour id instead. These three are the values the other windows in
# this project already use, so they are known to render.
SHUE_TITLE = 1153
SHUE_ROW = 1153
SHUE_INFO = 68
SHUE_WARN = 33


HUE_INFO = 0x03B2
HUE_GOOD = 0x0044
HUE_WARN = 0x0035
HUE_BAD = 0x0021
HUE_STEP = 0x0480


def log(text, hue=HUE_INFO):
    """Say something, to the window or to the message area.

    EVERY line is kept for the window's ticker, printed or not, so turning the
    window off mid-run does not lose what it was saying. Warnings and errors
    always print: quiet is about the running commentary, not about the parts
    that need an answer.
    """
    line = str(text)
    keep = max(1, STATUS_TICKER_LINES)
    _ticker.append((line, hue))
    if len(_ticker) > keep:
        del _ticker[:-keep]
    if hue in (HUE_WARN, HUE_BAD) or not JOURNAL_QUIET or not status_on():
        Misc.SendMessage("[RO] " + line, hue, False)


def rule(text):
    log("==== %s ====" % text, HUE_STEP)


# ---------------------------------------------------------------------------
# The status window
# ---------------------------------------------------------------------------
# NOTHING IN THE RUN WAITS ON THIS WINDOW. It has no buttons and nothing reads
# it back, every draw is wrapped, and a draw that throws turns the window off
# and gives the message area back - so the worst a broken window can do is
# make the run noisy again.

_status = {
    "on": True,
    "lap": 0,
    "phase": "starting",
    "detail": "",
    "pulled": 0,            # finished orders taken out of the book this lap
    "listed": None,         # rows still showing COMPLETED_FILTER_TEXT
    "filled": 0,            # orders filled this lap
    "withdrawn": 0,         # deeds taken out of the book this lap
    "cap": 0,               # this lap's deed ceiling
    "handed": 0,
    "rough": 0,             # rough stones paid out this RUN, not this lap
    "rough_pack": 0,        # and how many are in the pack right now
    "stock": [],            # [{"name", "have", "spend", "stacks"}], biggest first
    "started": 0.0,
}

# ROUGH STONES THIS RUN, and what the pack held when they were last
# counted. "run" only ever goes up: rough_note() credits an INCREASE and then
# re-bases, so the stones leaving for the Armory are not counted as negative
# and the next lot is not counted twice.
_rough = {"run": 0, "pack": 0, "seen": 0}

# The last few log lines - where the quietened ones go.
_ticker = []

# When the window was last sent, for the redraw throttle.
_status_drawn = [0.0]


def status_on():
    """True when the window is where the routine lines belong.

    BOTH halves matter: the setting, and whether a draw has already failed. A
    quiet run with no window would say nothing at all, which is worse than the
    spam.
    """
    return bool(STATUS_GUMP_ENABLED and _status["on"])


def commas(number):
    """1234567 -> "1,234,567". Long numbers are the whole point of the table."""
    try:
        return "{:,}".format(int(number))
    except Exception:
        return str(number)


def status_set(**fields):
    """Update the window's numbers, then redraw if the throttle allows.

    Returns whether the window actually went, because that is the question
    the throttle and the never-break guard both turn on.
    """
    _status.update(fields)
    return status_draw()


def status_phase(phase, detail=""):
    """Say what the run is doing now. ALWAYS redraws.

    A phase change is the one thing the window exists to show, so the throttle
    never swallows it.
    """
    _status["phase"] = str(phase)
    _status["detail"] = str(detail or "")
    return status_draw(force=True)


def status_draw(force=False):
    """Send the window. True if it went. NEVER raises and never waits."""
    if not status_on():
        return False
    now = time.time()
    if not force and (now - _status_drawn[0]) * 1000.0 < STATUS_REDRAW_MS:
        return False
    try:
        status_send()
    except Exception as err:
        _status["on"] = False
        say_once("status-window",
                 "The status window could not be drawn (%r). It is off for "
                 "the rest of this run, and the messages are back." % (err,),
                 HUE_WARN)
        return False
    _status_drawn[0] = now
    return True


def status_close():
    try:
        Gumps.CloseGump(STATUS_GUMP_ID)
    except Exception:
        pass


def rough_stones_held():
    """Rough stones in the top level of the pack, right now.

    Item.Name ONLY - no tooltip is loaded. This is called after every single
    deed of a hand-in, and a props() read per deed would cost more than the
    rest of the hand-in put together.
    """
    backpack = Player.Backpack
    if backpack is None:
        return 0
    total = 0
    for item in list(getattr(backpack, "Contains", None) or []):
        try:
            name = (item.Name or "").strip().lower()
        except Exception:
            continue
        if ROUGH_STONE_NAME in name or (
                ROUGH_STONE_ID and int(getattr(item, "ItemID", 0))
                == int(ROUGH_STONE_ID)):
            try:
                total += max(1, int(item.Amount or 1))
            except Exception:
                total += 1
    return total


def rough_note():
    """Credit however many rough stones have arrived since the last look.

    CALLED BEFORE ANYTHING EMPTIES THE PACK as well as after each deed, so a
    stack that goes to the Armory is counted before it leaves. Only increases
    are credited and the baseline is reset every time, so it cannot double-
    count a stack that merged with one already held.
    """
    now = rough_stones_held()
    if now > _rough["seen"]:
        _rough["run"] += now - _rough["seen"]
    _rough["seen"] = now
    _rough["pack"] = now
    _status["rough"] = _rough["run"]
    _status["rough_pack"] = now
    return _rough["run"]


def status_right(text):
    """x for a label whose text should END on the right-hand margin."""
    return int(STATUS_GUMP_WIDTH - STATUS_COL_LEFT
               - len(str(text)) * STATUS_CHAR_WIDTH)


def status_elapsed():
    started = _status.get("started") or 0.0
    if not started:
        return ""
    minutes = (time.time() - started) / 60.0
    if minutes < 60:
        return "%dm" % int(minutes)
    return "%dh%02dm" % (int(minutes // 60), int(minutes % 60))


def status_height(shown, more, lines):
    """How tall the window has to be. The layout below MUST agree with this.

    Written as one expression beside the layout rather than a number guessed
    at the top, because a background drawn shorter than its contents is a
    window with text hanging out of the bottom of it - and the background has
    to be drawn first.
    """
    rows = max(1, len(shown)) + (1 if more > 0 else 0)
    tail = (14 + STATUS_ROW_HEIGHT * len(lines)) if lines else 0
    # 154, not 134: the rough-stone line was added under Deeds and everything
    # below it moved down a row. A height that disagrees with the layout is a
    # window with its own contents hanging out of the bottom.
    return 154 + STATUS_ROW_HEIGHT * rows + tail + 16


def status_send():
    """Build and send the window. Only ever called through status_draw."""
    # BIGGEST HOLDING FIRST, decided here rather than by the caller: it is
    # presentation, only the top STATUS_MAX_RESOURCES of it is shown, and a
    # window that sorts its own rows can be tested without a chest.
    rows = sorted(list(_status.get("stock") or []),
                  key=lambda r: (-int(r.get("have") or 0),
                                 str(r.get("name") or "")))
    shown = rows[:max(0, STATUS_MAX_RESOURCES)]
    more = len(rows) - len(shown)
    lines = _ticker[-STATUS_TICKER_LINES:] if STATUS_TICKER_LINES > 0 else []
    height = status_height(shown, more, lines)

    left = STATUS_COL_LEFT
    inner = STATUS_GUMP_WIDTH - left * 2

    gd = Gumps.CreateGump(movable=True)
    Gumps.AddPage(gd, 0)
    Gumps.AddBackground(gd, 0, 0, STATUS_GUMP_WIDTH, height, 30546)
    Gumps.AddAlphaRegion(gd, 0, 0, STATUS_GUMP_WIDTH, height)

    corner = "lap %d  %s" % (_status["lap"], status_elapsed())
    Gumps.AddLabelCropped(gd, left, 14, inner - 150, 20, SHUE_TITLE,
                          "Resource orders %s" % SCRIPT_VERSION)
    Gumps.AddLabel(gd, status_right(corner), 14, SHUE_INFO, corner)

    phase = _status["phase"]
    if _status["detail"]:
        phase = "%s - %s" % (phase, _status["detail"])
    banked = fill_only()
    if banked:
        phase = "FILL ONLY - " + phase
    Gumps.AddLabelCropped(gd, left, 36, inner, 20,
                          SHUE_WARN if banked else SHUE_INFO, phase)

    Gumps.AddImageTiled(gd, left, 58, inner, 1, 9304)

    # The right-hand stat on each line is placed by where it must END, not at
    # a column: "out 2,000 of 2,000" is 18 characters, and at a fixed x that
    # is 2px off the edge of the window. Digits must not be able to do that.
    listed = _status["listed"]
    counted = commas(listed) if listed is not None else "?"
    Gumps.AddLabel(gd, left, 66, SHUE_ROW, "Finished orders")
    Gumps.AddLabel(gd, STATUS_COL_A, 66, SHUE_ROW,
                   "taken %s" % commas(_status["pulled"]))
    still = "listed %s" % counted
    Gumps.AddLabel(gd, status_right(still), 66, SHUE_ROW, still)

    Gumps.AddLabel(gd, left, 86, SHUE_ROW, "Deeds")
    Gumps.AddLabel(gd, STATUS_COL_A, 86, SHUE_ROW,
                   "filled %s" % commas(_status["filled"]))
    out = "out %s of %s" % (commas(_status["withdrawn"]),
                            commas(_status["cap"]))
    Gumps.AddLabel(gd, status_right(out), 86, SHUE_ROW, out)

    # ROUGH STONES, for the whole run - it resets when the script is stopped
    # or started again, never per lap. The pack figure beside it is what is
    # still being carried, so a deposit stop that is not taking them shows up
    # as a number that only climbs.
    Gumps.AddLabel(gd, left, 106, SHUE_ROW, "Rough stones")
    Gumps.AddLabel(gd, STATUS_COL_A, 106, SHUE_ROW,
                   "this run %s" % commas(_status.get("rough") or 0))
    carried = "in the pack %s" % commas(_status.get("rough_pack") or 0)
    Gumps.AddLabel(gd, status_right(carried), 106, SHUE_ROW, carried)

    Gumps.AddImageTiled(gd, left, 126, inner, 1, 9304)

    Gumps.AddLabel(gd, left, 134, SHUE_INFO,
                   "In the chest (%d)" % len(rows))
    Gumps.AddLabel(gd, STATUS_COL_A, 134, SHUE_INFO, "have")
    Gumps.AddLabel(gd, STATUS_COL_B, 134, SHUE_INFO, "spend")
    Gumps.AddLabel(gd, STATUS_COL_STACKS, 134, SHUE_INFO, "in")

    y = 154
    if not shown:
        Gumps.AddLabel(gd, left, y, SHUE_WARN, "not counted yet")
        y += STATUS_ROW_HEIGHT
    for row in shown:
        Gumps.AddLabelCropped(gd, left, y, STATUS_COL_A - left - 10, 20,
                              SHUE_ROW, str(row.get("name", "?")))
        Gumps.AddLabel(gd, STATUS_COL_A, y, SHUE_ROW,
                       commas(row.get("have", 0)))
        Gumps.AddLabel(gd, STATUS_COL_B, y, SHUE_ROW,
                       commas(row.get("spend", 0)))
        Gumps.AddLabel(gd, STATUS_COL_STACKS, y, SHUE_ROW,
                       commas(row.get("stacks", 0)))
        y += STATUS_ROW_HEIGHT
    if more > 0:
        Gumps.AddLabel(gd, left, y, SHUE_INFO, "+ %d more" % more)
        y += STATUS_ROW_HEIGHT

    if lines:
        Gumps.AddImageTiled(gd, left, y + 6, inner, 1, 9304)
        y += 14
        for text, hue in lines:
            Gumps.AddLabelCropped(gd, left, y, inner, 20,
                                  SHUE_WARN if hue in (HUE_WARN, HUE_BAD)
                                  else SHUE_ROW, text)
            y += STATUS_ROW_HEIGHT

    Gumps.SendGump(STATUS_GUMP_ID, Player.Serial, STATUS_GUMP_X,
                   STATUS_GUMP_Y, gd.gumpDefinition, gd.gumpStrings)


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

        if FILL_ONLY_ENABLED:
            # Before the refusal test and on its own: a spoken command is
            # never a server message, and one that sets the mode is not also
            # something to parse for a wait time.
            if spoken_phrase(entry, text, FILL_ONLY_PHRASES):
                set_fill_only(True)
                continue
            if spoken_phrase(entry, text, FILL_NORMAL_PHRASES):
                set_fill_only(False)
                continue

        # The window, spoken. Not under FILL_ONLY_ENABLED: it has
        # nothing to do with that mode, and someone who has turned the mode
        # off still wants to be able to see what is happening.
        if spoken_phrase(entry, text, STATUS_OFF_PHRASES):
            _status["on"] = False
            status_close()
            log("status window off - the messages are back.", HUE_WARN)
            continue
        if spoken_phrase(entry, text, STATUS_ON_PHRASES):
            _status["on"] = True
            status_phase(_status["phase"], _status["detail"])
            log("status window on.", HUE_WARN)
            continue

        if fill_refusal(text):
            _fill_wait["at"] = time.time()
            _fill_wait["text"] = text
            _fill_wait["seconds"] = seconds_in(text)
            log("fill refused: %s" % text[:80], HUE_WARN)

    return saw_save


# ON when the run is banking deeds instead of handing them in. A list so the
# readers below can set it without a global declaration in each one, which is
# the same shape _save_seen_at and _fill_wait use above.
_fill_only = [False]

# What a spoken line is matched against. The channel and caller are stripped
# off first so a line said in a chat channel reads the same as one said aloud.
CHAT_LINE = re.compile(
    r"^\s*(?:System\s*:\s*)?"
    r"(?:[<\[](?P<channel>[^>\]]+)[>\]]\s*)?"
    r"(?:(?P<caller>[^:]{1,40})\s*:\s*)?"
    r"(?P<said>.*)$")


def parse_chat_line(text):
    """(channel, caller, said) off one journal line. Any part may be None."""
    if not text:
        return (None, None, "")
    found = CHAT_LINE.match(text)
    if not found:
        return (None, None, text)
    said = found.group("said") or ""
    if not said:
        return (found.group("channel"), None, text)
    caller = found.group("caller")
    return (found.group("channel"),
            caller.strip() if caller else None,
            said.strip())


def said_by_me(entry, said):
    """Did the character running THIS copy say it?

    The journal entry's Serial is the speaker's mobile, which is the only
    reliable answer: names are not unique, and global chat arrives with
    "System" in the Name field and the real speaker buried in the text. Name
    matching is kept as a fallback for shards that do not fill Serial in.
    """
    try:
        if int(getattr(entry, "Serial", 0) or 0) == int(Player.Serial):
            return True
    except Exception:
        pass
    # Type-checked, not just truthy. Player.Name is a string on a live client
    # but this file is full of shims for builds where an API is not what it
    # says, and an AttributeError here would take down the journal reader that
    # every passive trigger in the script hangs off.
    me = ""
    try:
        if isinstance(Player.Name, str):
            me = Player.Name.strip().lower()
    except Exception:
        me = ""
    if not me:
        return False
    spoke = getattr(entry, "Name", "") or ""
    if isinstance(spoke, str) and spoke.strip().lower() == me:
        return True
    _channel, caller, _said = parse_chat_line(
        getattr(entry, "Text", "") or "")
    return bool(caller) and me in caller.lower()


def spoken_phrase(entry, raw, phrases):
    """True when the WHOLE spoken line is one of `phrases`.

    Whole-line, never a substring: "fill only" and "fill all" are built from
    words that turn up constantly in ordinary talk around a bank, and the
    consequence of a false hit is a run that quietly stops cashing anything.
    Case and trailing punctuation are ignored, because a phrase a human types
    varies in both every time.
    """
    _channel, _caller, said = parse_chat_line(raw)
    spoken = (said or raw).strip().strip(".,!?;:'\"").lower()
    spoken = re.sub(r"\s+", " ", spoken)
    if spoken not in [p.strip().lower() for p in phrases if p.strip()]:
        return False
    if FILL_ONLY_SELF_ONLY and not said_by_me(entry, said):
        log("heard %r, but not from this character - ignored." % spoken,
            HUE_INFO)
        return False
    return True


def fill_only():
    """Is the run banking deeds rather than handing them in?"""
    return bool(FILL_ONLY_ENABLED and _fill_only[0])


def set_fill_only(on):
    """Switch the mode, saying so only when it actually changes."""
    if bool(on) == _fill_only[0]:
        return False
    _fill_only[0] = bool(on)
    if _fill_only[0]:
        log("FILL ONLY - nothing will be handed in. Finished deeds go back "
            "into the book and stay there until a normal run cashes them.",
            HUE_GOOD)
    else:
        log("NORMAL FILL - handing in again.", HUE_GOOD)
    return True


def listen_for_fill_only():
    """Give the start of the run a window to be told "fill only".

    The startup hand-in is the first thing main() does, so a mode set after it
    is already too late for the deeds in the pack. This is the only pause in
    the run that exists for a person rather than for the server.
    """
    if not FILL_ONLY_ENABLED or not FILL_ONLY_LISTEN_MS:
        return
    log("say %r in the next %gs to bank this run's deeds instead of handing "
        "them in (%r puts it back)."
        % (FILL_ONLY_PHRASES[0], FILL_ONLY_LISTEN_MS / 1000.0,
           FILL_NORMAL_PHRASES[0]), HUE_INFO)
    deadline = time.time() + FILL_ONLY_LISTEN_MS / 1000.0
    while time.time() < deadline:
        Misc.Pause(250)
        scan_journal()
        if fill_only():
            return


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


# ---------------------------------------------------------------------------
# Target cursor. Everything that needs a cursor goes through here.
#
# A leaked cursor silently eats the NEXT TargetExecute, and WaitForTarget
# returns True for a cursor that is already open, so the queue is cleared and
# the absence of a cursor asserted before every request.
# ---------------------------------------------------------------------------

def clear_cursor():
    try:
        Target.Cancel()
        Target.ClearQueue()
        Target.ClearLast()
    except Exception:
        pass
    Misc.Pause(120)
    return not Target.HasTarget()


def use_and_target(item, target_serial, what):
    """UseItem -> WaitForTarget -> settle -> TargetExecute.

    The docs warn the built-in Items.UseItem(item, target) "may not work on some
    free shards", and the manual sequence is what is confirmed working here.
    Both the settle pause and the cursor cancel are required; do not remove
    either.
    """
    if not clear_cursor():
        log("A target cursor is stuck open, cannot %s." % what, HUE_BAD)
        return False

    Items.UseItem(item)
    if not Target.WaitForTarget(TARGET_TIMEOUT_MS, False):
        log("No target cursor appeared for %s." % what, HUE_WARN)
        clear_cursor()
        return False

    Misc.Pause(TARGET_SETTLE_MS)
    Target.TargetExecute(target_serial)
    Misc.Pause(SETTLE_MS)
    return True


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------

def find_world_item(serial, item_id, hue, label):
    if serial:
        item = Items.FindBySerial(serial)
        if item is not None:
            return item
        log("%s: serial 0x%X did not resolve, falling back to id/hue."
            % (label, serial), HUE_WARN)
    try:
        found = list(Items.FindAllByID(item_id, hue, -1, WORLD_RANGE, False) or [])
    except Exception as err:
        log("%s: FindAllByID failed: %s" % (label, err), HUE_BAD)
        return None
    if not found:
        return None
    found.sort(key=lambda it: Player.DistanceTo(it))
    return found[0]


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


def open_container(item, label):
    try:
        Items.UseItem(item)
        ok = Items.WaitForContents(item, CONTENTS_TIMEOUT_MS)
    except Exception as err:
        log("%s: could not open: %s" % (label, err), HUE_WARN)
        return False
    Misc.Pause(SETTLE_MS)
    return bool(ok)


def worked_resources():
    """The RESOURCES entries to work, in order."""
    if not WORK_RESOURCES:
        return list(RESOURCES)
    by_name = dict((r["name"].lower(), r) for r in RESOURCES)
    out = []
    for name in WORK_RESOURCES:
        entry = by_name.get(name.strip().lower())
        if entry is None:
            log("WORK_RESOURCES names %r, which is not in RESOURCES - skipped."
                % name, HUE_BAD)
            continue
        out.append(entry)
    return out


def entry_hues(entry):
    """The hues a RESOURCES entry accepts, always as a list.

    Leather needs several: ServUO keeps two leather tables and chooses between
    them at runtime, so both hue sets are listed and either matches.
    """
    hue = entry.get("hue", -1)
    if isinstance(hue, (list, tuple)):
        return [int(h) for h in hue]
    return [int(hue)]


def strip_amount(name):
    """"60000 ingots" -> "ingots", "36 Taint" -> "Taint".

    A stack's name carries its own count, so the count has to come off before
    the name can be compared to anything.
    """
    return re.sub(r"^\s*[\d,]+\s+", "", name or "").strip()


def resource_of(item):
    """The resource name a stack is, or None.

    Two ways to identify one, because the two families of resource are not
    alike:

      by graphic  ingots and gems. ItemID plus hue, NEVER the item's own name -
                  an ingot stack is called "<amount> ingots" and says nothing
                  about the metal. hue -1 matches any, which is how gems work.
      by name     peerless ingredients. These carry their own name ("Taint") and
                  their graphics are unknown, so the name is all there is.

    Graphic entries are tried first: they are the stricter test, and a name
    comparison should never get the chance to claim an ingot stack.
    """
    try:
        item_id = int(item.ItemID)
        hue = int(item.Hue)
    except Exception:
        return None

    for entry in RESOURCES:
        # A mirror entry is a second BOOK spelling of something already in
        # the table. It owns no stack, and letting it match here would make
        # which of the two spellings wins depend on table order.
        if entry.get("shares_stock_with"):
            continue
        if entry.get("by") == "name":
            continue
        if entry["id"] != item_id:
            continue
        if -1 in entry_hues(entry) or hue in entry_hues(entry):
            return entry["name"]

    bare = strip_amount(getattr(item, "Name", "") or "").lower()
    if not bare:
        return None
    for entry in RESOURCES:
        # UNMATCHABLE entries are family members with no hue listed yet. They
        # must never match by name - see the family import for what that cost.
        if entry.get("by") != "name":
            continue
        if entry.get("shares_stock_with"):
            continue        # mirrors own nothing - see the loop above
        # `item_name` is what the ITEM is called when that differs from what
        # the BOOK calls it - the book has "Star Saphhire" where the gem is a
        # Star Sapphire.
        wanted = entry.get("item_name", entry["name"]).strip().lower()
        if bare == wanted:
            return entry["name"]
    return None


def as_list(value):
    """One chest or many - callers should not have to care."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [v for v in value if v is not None]
    return [value]


def find_chests():
    """Every enabled chest that could be found, as (item, label) pairs.

    A missing chest is reported and skipped rather than fatal: the peerless
    chest is expected to be absent until it has been placed.
    """
    found = []
    for entry in CHESTS:
        if not entry.get("enabled"):
            log("chest %r is disabled - skipped" % entry.get("label", "?"))
            continue
        item = find_world_item(entry.get("serial", 0), entry["id"],
                               entry.get("hue", -1), entry.get("label", "chest"))
        if item is None:
            log("chest %r not found within %d tiles - its resources will show "
                "no stock." % (entry.get("label", "?"), WORLD_RANGE), HUE_WARN)
            continue
        log("chest %r found, %d tiles away"
            % (entry.get("label", "?"), Player.DistanceTo(item)), HUE_GOOD)
        found.append(item)
    return found


def chest_of(stack, chests):
    """Which chest a stack sits in, for merges that must stay in one container."""
    serial = int(getattr(stack, "Container", 0) or 0)
    for chest in as_list(chests):
        if int(chest.Serial) == serial:
            return chest
    return None


def refresh_chest(chest, tries=3):
    """Re-open the chest so its Contains list is current. Returns the Item.

    `Contains` is the ONLY way to see inside a container, and it is a snapshot
    taken when the container was opened - so it goes stale as stacks are spent
    or merged.

    Asking a different way does NOT help: Items.FindAllByID with a container
    serial does not query the item index, it iterates that exact same Contains
    list. Confirmed in Razor/RazorEnhanced/Item.cs at v1.0.0.14:

        // else just search in container
        Item cont = FindBySerial(container);
        foreach (Item i in cont.Contains)

    An earlier version of this script unioned the two and believed it had a
    second opinion. It had the same one twice. Reopening the container is the
    only real refresh.
    """
    serial = int(chest.Serial)
    for _ in range(max(1, tries)):
        item = Items.FindBySerial(serial)
        if item is None:
            return None
        try:
            Items.UseItem(item)
            Items.WaitForContents(item, CONTENTS_TIMEOUT_MS)
        except Exception:
            pass
        Misc.Pause(SETTLE_MS)
        fresh = Items.FindBySerial(serial)
        if list(getattr(fresh, "Contains", None) or []):
            return fresh
    return Items.FindBySerial(serial)


def all_resource_stacks(chests):
    """{resource: [stacks, largest first]} across EVERY chest.

    Takes a list, so stock spread over several containers is one pool - the
    peerless ingredients live in their own chest and still have to be counted
    with the rest.

    Reads each `Contains`, which is a snapshot - see refresh_chest for why there
    is no second source and how to make it current.
    """
    seen = {}
    for chest in as_list(chests):
        for item in list(getattr(chest, "Contains", None) or []):
            seen[int(item.Serial)] = item

    out = {}
    for item in seen.values():
        resource = resource_of(item)
        if resource is None:
            continue
        out.setdefault(resource, []).append(item)

    # A second BOOK spelling of a resource already counted. The book lists
    # both "Star Saphhire" (its own typo, 144 orders) and "Star Sapphire" (15)
    # and they are the same gem, but resource_of can only name a stack once -
    # so without this the first entry takes every stack and the second is
    # skipped every lap as "not in the chest census at all".
    #
    # They share the SAME stack objects, so a pool shows up under both names.
    # That is the honest reading of it: there is one pile and either spelling
    # may spend it. Nothing over-spends on the strength of it - every fill
    # re-reads the live stacks through only_live() before it moves anything.
    for entry in RESOURCES:
        source = entry.get("shares_stock_with")
        if source and out.get(source):
            out[entry["name"]] = list(out[source])

    for resource in out:
        out[resource].sort(key=lambda s: -int(getattr(s, "Amount", 0) or 0))
    return out


def only_live(stacks):
    """Drop stacks that no longer exist, and refresh the Amount of those that do.

    `Contains` keeps listing a stack after it has been merged away or spent, so
    a census taken straight off it counts ghosts. Items.FindBySerial goes to the
    world list instead, which is what tells the two apart.
    """
    out = []
    for stack in stacks:
        fresh = Items.FindBySerial(int(stack.Serial))
        if fresh is None:
            continue
        if int(getattr(fresh, "Amount", 0) or 0) <= 0:
            continue
        out.append(fresh)
    out.sort(key=lambda s: -int(getattr(s, "Amount", 0) or 0))
    return out


def unknown_family_stacks(chests, family):
    """Stacks of one hue-family whose hue is not listed: {hue: {...}}.

    This is what makes the tables fillable without guessing. A stack is called
    "<amount> boards", "<amount> dragon scales" or "<amount> high quality
    granite" and says nothing useful about which one it is, so an unlisted hue
    is invisible to resource_of and that resource silently has no stock at all.

    The stack's tooltip is captured too. Ingots, boards and granite all name
    their material on the THIRD line - "402 High Quality Granite / Weight: 402
    Stones / Valorite" - so for those the report can say outright which one a
    hue is, instead of asking you to match colours by eye.
    """
    known = set(int(h) for h in family["hues"].values())
    ids = set(int(i) for i in family["ids"])
    out = {}
    for chest in as_list(chests):
        for item in list(getattr(chest, "Contains", None) or []):
            try:
                if int(item.ItemID) not in ids:
                    continue
                hue = int(item.Hue)
            except Exception:
                continue
            if hue in known:
                continue
            amount = int(getattr(item, "Amount", 0) or 0)
            record = out.setdefault(hue, {"amount": 0, "stacks": 0,
                                          "material": "", "serial": 0,
                                          "biggest": 0})
            record["amount"] += amount
            record["stacks"] += 1
            if not record["material"]:
                record["material"] = material_line(item)
            if amount >= record["biggest"]:
                record["biggest"] = amount
                record["serial"] = int(getattr(item, "Serial", 0) or 0)
    return out


def material_line(item):
    """The material named on a stack's tooltip, or "".

    Line 1 is "<amount> <generic name>", line 2 is the weight, and line 3 - if
    there is one - is the material. Plain iron and default-hue boards carry no
    third line at all, which is itself the identification: no line means the
    uncoloured default.
    """
    lines = [spaced(l).strip() for l in props(item) if str(l).strip()]
    for line in lines[2:]:
        low = line.lower()
        if "weight" in low or "stones" in low:
            continue
        return line
    return ""

def report_unknown_families(chests):
    """Name every hue the runner cannot identify, with the line to paste.

    Printed as part of the stock report rather than buried: a resource with no
    hue listed has NO stock as far as the budget is concerned, so its orders
    are passed over exactly as if the chest were empty. That is
    indistinguishable from "the book has no orders for it" unless it is said
    out loud.
    """
    for family in HUE_FAMILIES:
        unknown = unknown_family_stacks(chests, family)
        if not unknown:
            continue
        label = family["label"]
        log("%d %s hue(s) in the chest are not listed, so the runner cannot "
            "tell which one they are and will not spend them:"
            % (len(unknown), label), HUE_WARN)
        for hue, record in sorted(unknown.items(),
                                  key=lambda kv: -kv[1]["amount"]):
            if record.get("material"):
                # Ingots, boards and granite name their material on the
                # tooltip, so the answer is right there.
                log("    hue 0x%04X  %d %s(s) in %d stack(s)   tooltip says: %s"
                    % (hue, record["amount"], label, record["stacks"],
                       record["material"]), HUE_WARN)
            else:
                # Scales carry NO material line - the hue is the only signal,
                # and no amount of reading the item will say which colour it
                # is. So point at ONE specific stack instead: find that serial
                # in game, look at it, and that is the answer.
                log("    hue 0x%04X  %d %s(s) in %d stack(s)   no material on "
                    "the tooltip - look at stack 0x%X (the %d one) in game"
                    % (hue, record["amount"], label, record["stacks"],
                       record.get("serial", 0), record.get("biggest", 0)),
                    HUE_WARN)
        log("  Paste these into %s_HUES at the top of this script:"
            % label.upper(), HUE_WARN)
        for hue in sorted(unknown):
            said = unknown[hue].get("material") or ""
            log('      "%s": 0x%04X,%s'
                % (said or "<name>", hue,
                   "" if said else "   # no material on the tooltip"),
                HUE_WARN)
        log("  Use the BOOK's name on the left - the tooltip says the material "
            "but the book may word it differently (the stack says 'golden', "
            "the book says 'Gold').", HUE_WARN)


def report_unidentified_stacks(chests):
    """Every stack in the chests the runner cannot name AT ALL, by graphic.

    The hue-family reports only cover graphics already known to be a board, a
    scale or granite. This one asks the wider question - "what is in the chest
    that resource_of() cannot name?" - and so it also catches a family whose
    GRAPHIC is wrong, which no per-family report can.

    That matters because an unidentifiable stack is invisible to the budget:
    its orders are skipped exactly as if the chest were empty, and nothing says
    why. This is the report to read when an order will not fill despite the
    resource plainly sitting in the chest.
    """
    groups = {}
    for chest in as_list(chests):
        for item in list(getattr(chest, "Contains", None) or []):
            if resource_of(item) is not None:
                continue
            try:
                key = (int(item.ItemID), int(item.Hue))
            except Exception:
                continue
            record = groups.setdefault(key, {"amount": 0, "stacks": 0,
                                             "name": ""})
            record["amount"] += int(getattr(item, "Amount", 0) or 0)
            record["stacks"] += 1
            if not record["name"]:
                record["name"] = strip_amount(
                    getattr(item, "Name", "") or "").strip()

    if not groups:
        log("Every stack in the chests is identified.", HUE_GOOD)
        return

    log("%d kind(s) of stack in the chests cannot be identified, so they are "
        "invisible to the budget and their orders are skipped:"
        % len(groups), HUE_WARN)
    for (item_id, hue), record in sorted(groups.items(),
                                         key=lambda kv: -kv[1]["amount"]):
        log("    id 0x%04X hue 0x%04X  %d in %d stack(s)  %s"
            % (item_id, hue, record["amount"], record["stacks"],
               record["name"] or "(no name)"), HUE_WARN)
    log("  If one of those is a resource the book asks for, add its graphic to "
        "the matching *_IDS list and its hue to *_HUES.", HUE_WARN)


def unknown_board_stacks(chests):
    """Board stacks whose hue is not in BOARD_HUES: {hue: {amount, stacks}}.

    This is what makes BOARD_HUES fillable without guessing. A board stack is
    called "<amount> boards" and says nothing about the wood, so an unlisted
    hue is invisible to resource_of and the wood silently has no stock - the
    same silent failure the ingot hue table was written to end.
    """
    known = set(int(h) for h in BOARD_HUES.values())
    out = {}
    for chest in as_list(chests):
        for item in list(getattr(chest, "Contains", None) or []):
            try:
                if int(item.ItemID) not in BOARD_IDS:
                    continue
                hue = int(item.Hue)
            except Exception:
                continue
            if hue in known:
                continue
            record = out.setdefault(hue, {"amount": 0, "stacks": 0})
            record["amount"] += int(getattr(item, "Amount", 0) or 0)
            record["stacks"] += 1
    return out


def report_unknown_boards(chests):
    """Name every board hue the runner cannot identify, with the line to paste.

    Printed as part of the stock report rather than buried: a wood with no hue
    listed has NO stock as far as the budget is concerned, so its orders are
    passed over exactly as if the chest were empty. That is indistinguishable
    from "the book has no orders for it" unless it is said out loud.
    """
    unknown = unknown_board_stacks(chests)
    if not unknown:
        return

    log("%d board hue(s) in the chest are not in BOARD_HUES, so the runner "
        "cannot tell which wood they are and will not spend them:"
        % len(unknown), HUE_WARN)
    for hue, record in sorted(unknown.items(), key=lambda kv: -kv[1]["amount"]):
        log("    hue 0x%04X  %d board(s) in %d stack(s)"
            % (hue, record["amount"], record["stacks"]), HUE_WARN)
    log("  Match each hue to a wood in the storage window, then paste into "
        "BOARD_HUES at the top of this script:", HUE_WARN)
    for hue in sorted(unknown):
        log('      "<Wood> Boards": 0x%04X,' % hue, HUE_WARN)
    log("  Use the BOOK's name on the left - plain boards are "
        "\"Regular Boards\" there, not \"Plain\".", HUE_WARN)


def validate_board_hues():
    """Refuse a hue table that cannot work, loudly, at startup."""
    ok = True
    by_name = dict((r["name"].strip().lower(), r) for r in RESOURCES)

    pairs = []
    for family in HUE_FAMILIES:
        for name, hue in family["hues"].items():
            pairs.append((family["label"], name, hue))

    for label, name, hue in pairs:
        if name.strip().lower() not in by_name:
            log("%s_HUES names %r, which is not in RESOURCES - it will "
                "never match an order. Check the spelling against the book."
                % (label.upper(), name), HUE_BAD)
            ok = False

    # Uniqueness is PER FAMILY, not global. Matching is graphic AND hue, so two
    # families with different graphics may share a hue perfectly safely - and
    # they do: hue 0x0000 is both Regular Boards (0x1BD7) and High Quality
    # Granite (0x1779), because "no hue" is how every family spells its plain,
    # uncoloured member. Checking globally reported that as a clash and refused
    # to start.
    for family in HUE_FAMILIES:
        seen = {}
        for name, hue in family["hues"].items():
            if int(hue) in seen:
                log("%s_HUES gives hue 0x%04X to both %r and %r - one of them "
                    "would be filled with the other's."
                    % (family["label"].upper(), int(hue), seen[int(hue)], name),
                    HUE_BAD)
                ok = False
            seen[int(hue)] = name

    for family in HUE_FAMILIES:
        count = len(family["hues"])
        if count:
            log("%ss: %d identified by hue" % (family["label"], count),
                HUE_GOOD if ok else HUE_BAD)
        else:
            log("%ss: no hues listed yet, so none can be identified. Put a "
                "stack of each in the chest and the stock report below prints "
                "the table to paste in." % family["label"], HUE_WARN)
    return ok


def census(chests):
    """{resource: {"amount", "stacks"}} for everything workable, all chests.

    Counts only stacks that still exist. Organizing merges stacks away, so a
    census taken off the raw snapshot afterwards double-counts the ones that
    were poured out - and a resource can end up with a budget that does not
    match what is really there.
    """
    stock, lost = _census_pass(chests)
    if lost:
        # A resource whose every stack failed to resolve is the STALE SNAPSHOT
        # case, not an empty chest. chest_stacks has always reopened and
        # retried before believing an empty result; the census did not, so it
        # could drop a resource the filler would have found - and a resource
        # missing from the census gets a budget of 0 and is passed over in
        # silence.
        #
        # This bites resources held in MANY stacks hardest, which is exactly
        # where Contains is least trustworthy: iron and regular boards run to
        # tens of stacks.
        log("census: %s resolved no live stacks - reopening the chests and "
            "counting again." % ", ".join(sorted(lost)), HUE_WARN)
        fresh = [refresh_chest(c) for c in as_list(chests)]
        fresh = [c for c in fresh if c is not None]
        if fresh:
            retried, still_lost = _census_pass(fresh)
            for resource, data in retried.items():
                if resource not in stock:
                    log("census: the reopen found %d %s in %d stack(s) that "
                        "the first pass missed."
                        % (data["amount"], resource, len(data["stacks"])),
                        HUE_GOOD)
                stock[resource] = data
            if still_lost:
                log("census: %s still resolves nothing after a reopen - treat "
                    "it as genuinely gone." % ", ".join(sorted(still_lost)),
                    HUE_WARN)
    return stock


def _census_pass(chests):
    """One counting pass. Returns (stock, names whose stacks all went stale)."""
    stock = {}
    lost = set()
    for resource, stacks in all_resource_stacks(chests).items():
        live = only_live(stacks)
        if not live:
            # Something claimed to be there and then would not resolve. That is
            # the difference between "spent" and "the snapshot is old".
            lost.add(resource)
            continue
        stock[resource] = {
            "amount": sum(int(getattr(s, "Amount", 0) or 0) for s in live),
            "stacks": live,
        }
    return stock, lost


def keep_for(resource):
    """How much of `resource` stays in the chest.

    Per resource, not global: peerless ingredients carry "keep": 0 because the
    obelisks refill them, while ingots and gems hold KEEP_PER_TYPE back.
    """
    target = (resource or "").strip().lower()
    for entry in RESOURCES:
        if entry["name"].strip().lower() == target:
            return int(entry.get("keep", KEEP_PER_TYPE))
    return KEEP_PER_TYPE


def fill_budget(stock, keep=None):
    """Spendable amount per resource, reserve off the TOTAL not each stack.

    `keep=None` uses each resource's own reserve; pass a number to override the
    lot (the tests do).
    """
    out = {}
    for res, data in stock.items():
        reserve = keep_for(res) if keep is None else keep
        out[res] = max(0, data["amount"] - reserve)
    return out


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
DEED_VALUE_RE = re.compile(r"Valued\s+At:\s*([\d,]+)\s*Gold", re.I)


def parse_deed(raw):
    """{"filled", "needed", "resource", "gold_each", "complete"} from a tooltip.

    Handles both shapes. In progress, the resource is whatever sits between the
    "N / M" and the word "Obtained"; once fulfilled it is inside the brackets
    after the amount. Either way it comes out whole - "Shadow Iron Ingots" needs
    no catalogue to match against.

    A fulfilled deed reports filled == needed, so callers testing progress do
    not need to know about the second shape at all.
    """
    text = spaced(raw)
    found = {}

    done = DEED_DONE_RE.search(text)
    if done:
        amount = int(done.group(1).replace(",", ""))
        found["complete"] = True
        found["filled"] = amount
        found["needed"] = amount
        found["resource"] = re.sub(r"\s+", " ", done.group(2)).strip()
    else:
        match = DEED_PROGRESS_RE.search(text)
        if match:
            found["complete"] = False
            found["filled"] = int(match.group(1))
            found["needed"] = int(match.group(2))
            found["resource"] = re.sub(r"\s+", " ", match.group(3)).strip()

    value = DEED_VALUE_RE.search(text)
    if value:
        found["gold_each"] = int(value.group(1).replace(",", ""))
    return found


def deed_progress(fields):
    if "needed" not in fields:
        return None, None
    return fields.get("filled", 0), fields["needed"]


def read_deed(item):
    """(fields, filled, needed) for a deed, freshly re-read from the server."""
    tooltip = props(item)
    fields = parse_deed(" ".join(tooltip))
    filled, needed = deed_progress(fields)
    return fields, filled, needed


def reread_deed(serial, tries=3):
    """Re-read a deed by serial after it has changed.

    Returns (filled, needed, item, tooltip). `item` is None when the deed is no
    longer in the pack, which is how a completed order can disappear; `needed`
    is None when the tooltip is there but no longer carries a
    "N / M <resource> Obtained" line.

    The retry matters: a tooltip can come back empty for a moment right after
    the server updates the item, and a single read then parses to nothing. That
    is what crashed the first live run - the fill worked, the re-read returned
    None, and the progress line tried to format it with %d.
    """
    item = None
    tooltip = []
    for _ in range(max(1, tries)):
        item = Items.FindBySerial(int(serial))
        if item is None:
            return None, None, None, []
        tooltip = props(item)
        fields = parse_deed(" ".join(tooltip))
        filled, needed = deed_progress(fields)
        if needed is not None:
            return filled, needed, item, tooltip
        Misc.Pause(SETTLE_MS)
    return None, None, item, tooltip


def progress_text(filled, needed):
    """"24/500", or "?" - never a %d against None."""
    if filled is None or needed is None:
        return "?"
    return "%d/%d" % (filled, needed)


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


def deed_matches_resource(fields, resource):
    """True only if the deed asks for exactly `resource`.

    EXACT, because every looser test has already gone wrong here:

    The book carries granite and ore orders under the same metal names - a run
    after Valorite ingots came back with a Valorite GRANITE deed.

    And a substring test is no better: "Iron Ingots" is inside "Shadow Iron
    Ingots", so an Iron run would accept a Shadow Iron order and pour the wrong
    metal at it forever. Gems have the same shape of problem waiting in
    "Perfect Emerald" against any future "Emerald".
    """
    want = (fields.get("resource") or "").strip().lower()
    if not want:
        return False
    # Tolerate a trailing plural difference only ("Iron Ingot" / "Iron Ingots").
    target = resource.strip().lower()
    return want == target or want == target.rstrip("s") or want + "s" == target


def pack_items(also_id=-1):
    """Everything in the backpack, from a REFRESHED snapshot.

    The pack is reopened first. Contains is a snapshot and goes stale, and an
    item missing from it is exactly how a deed gets left behind at the hand-in.
    `also_id` adds a direct query for one graphic on top, for the same reason.
    """
    backpack = Player.Backpack
    if backpack is None:
        return []
    try:
        Items.UseItem(backpack)
        Items.WaitForContents(backpack, CONTENTS_TIMEOUT_MS)
    except Exception:
        pass
    Misc.Pause(SETTLE_MS)

    backpack = Player.Backpack
    if backpack is None:
        return []
    seen = {}
    for item in list(getattr(backpack, "Contains", None) or []):
        seen[int(item.Serial)] = item
    if also_id != -1:
        try:
            found = Items.FindAllByID(also_id, -1, int(backpack.Serial), -1,
                                      False)
            for item in list(found or []):
                seen[int(item.Serial)] = item
        except Exception:
            pass
    return list(seen.values())


def pack_deeds():
    """Every order deed in the pack."""
    return [i for i in pack_items(DEED_ID) if is_order_deed(i)]


def deed_is_complete(item):
    """True only if this deed is fulfilled and worth handing in.

    A deed that was declined, or filled part way before something stopped, must
    NOT be handed in - it would be spent for nothing.
    """
    fields, filled, needed = read_deed(item)
    if fields.get("complete"):
        return True
    return (filled is not None and needed is not None and filled >= needed)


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


def pack_headroom():
    """How many more deeds the pack can take. None means "could not tell".

    None is NOT zero and must not be treated as it: a tooltip that will not
    load would otherwise stop the run dead with a full chest and an empty pack.
    The caller falls back to MAX_ORDERS_PER_RUN and says so.
    """
    items, max_items = pack_item_count()
    if not max_items:
        # No maximum in the tooltip. If the used count came through it is still
        # worth something against the configured fallback.
        if items <= 0:
            return None
        max_items = PACK_ITEM_LIMIT
    return max(0, int(max_items) - int(items) - PACK_ITEM_SAFETY)


def orders_this_lap():
    """The real ceiling on withdrawals for one lap, and why.

    Returns (cap, explanation). Pack space and MAX_ORDERS_PER_RUN are BOTH
    ceilings and the smaller wins - a deed that cannot fit in the pack is not
    handed over by the book at all, and that failure looks nothing like a
    failure from in game.
    """
    items, max_items = pack_item_count()
    room = pack_headroom()
    if room is None:
        return MAX_ORDERS_PER_RUN, (
            "pack space UNKNOWN - the backpack tooltip would not load, so this "
            "lap is capped by MAX_ORDERS_PER_RUN (%d) alone. If the book stops "
            "handing over deeds, the pack is full." % MAX_ORDERS_PER_RUN)

    source = "tooltip" if max_items else "PACK_ITEM_LIMIT fallback"
    limit = max_items or PACK_ITEM_LIMIT

    # Room has to cover the deed AND what handing it in leaves behind, or the
    # pack overflows part-way through the hand-in and the book stops handing
    # deeds over. See HANDIN_EXPANSION.
    deeds = int(room / (1.0 + max(0.0, HANDIN_EXPANSION)))

    if deeds < MAX_ORDERS_PER_RUN:
        return deeds, (
            "pack %d of %d items used (%s), keeping %d free -> %d slot(s) "
            "spare. Each hand-in keeps %.2f extra slot(s), so that is room for "
            "%d deed(s), not %d. THAT is the cap this lap, under "
            "MAX_ORDERS_PER_RUN (%d)."
            % (items, limit, source, PACK_ITEM_SAFETY, room, HANDIN_EXPANSION,
               deeds, room, MAX_ORDERS_PER_RUN))
    return MAX_ORDERS_PER_RUN, (
        "pack %d of %d items used (%s), %d slot(s) spare -> room for %d "
        "deed(s) after hand-in growth - capped by MAX_ORDERS_PER_RUN (%d) "
        "instead." % (items, limit, source, room, deeds, MAX_ORDERS_PER_RUN))


def pull_ceiling():
    """How many finished deeds one trip may take, and why.

    NOT orders_this_lap(), which is min(pack room, MAX_ORDERS_PER_RUN).

    MAX_ORDERS_PER_RUN is a rule about FILLING. A fill spends resources out of
    the chest and costs a withdraw, a fill and a verify of its own, so a lap is
    capped to keep the rotation moving across all of RESOURCES. A finished
    order spends nothing: it is already paid for and sitting in the book
    earning nothing, so the only thing that may stop the pull is pack space.
    Capped at MAX_ORDERS_PER_RUN a backlog of thousands needed a lap of travel
    per 200 of them.

    COMPLETED_MAX_PULL can still put a ceiling on top. 0 means it does not.
    """
    room = pack_headroom()
    if room is None:
        return MAX_ORDERS_PER_RUN, (
            "pack space UNKNOWN - the backpack tooltip would not load, so the "
            "finished-order pull falls back to MAX_ORDERS_PER_RUN (%d). If "
            "the book stops handing deeds over, the pack is full."
            % MAX_ORDERS_PER_RUN)

    # Room has to cover the deed AND what handing it in leaves behind, the
    # same arithmetic orders_this_lap does - a finished order earns a
    # replacement at the hand-in like any other.
    deeds = int(room / (1.0 + max(0.0, HANDIN_EXPANSION)))
    return deeds, (
        "%d pack slot(s) spare, each hand-in keeping %.2f extra -> room for "
        "%d finished deed(s) this trip. MAX_ORDERS_PER_RUN (%d) does NOT bound "
        "finished orders - they are already paid for."
        % (room, HANDIN_EXPANSION, deeds, MAX_ORDERS_PER_RUN))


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


# ---------------------------------------------------------------------------
# The order list
# ---------------------------------------------------------------------------

ROW_FLAGS = ("yes", "no", "none", "")

# The header line, confirmed from the rendered gump:
#     Name | Amt To Gather | Amt Gathered | Value Per | Completed
# Rows start after whichever of these appears LAST in the string list, not after
# a single hard-coded label - "Value Per" is the fourth of five, so anchoring on
# it alone leaves "Completed" sitting in the row region.
HEADER_LABELS = ("name", "amt to gather", "amt gathered", "value per",
                 "completed")
FOOTER_FIRST = ("previous page", "next page")


def layout_elements(layout):
    out = []
    for piece in re.findall(r"\{([^{}]*)\}", layout or ""):
        piece = piece.strip()
        if not piece:
            continue
        out.append({"kind": piece.split()[0].lower(),
                    "nums": [int(n) for n in re.findall(r"-?\d+", piece)]})
    return out


def row_buttons(layout, x_max=60, y_min=80, y_max=400):
    """The per-row WITHDRAW buttons, top to bottom.

    Selected by ID RANGE, because that is what the admin's list actually
    defines - everything below the withdraw base is a column control, and
    every row carries TWO buttons:

        row i withdraw = withdraw_base + i
        row i details  = withdraw_base + 100000 + i

    Taking every button in the left margin counted both, which is why a
    fifteen-row page reported "14 rows but 30 buttons" and was skipped. The
    geometry could not tell them apart: they sit on the same row, a few pixels
    apart, and both are inside any band wide enough to hold the rows.

    The geometry arguments are the FALLBACK, for a layout whose ids cannot be
    worked out. They are also magic numbers tuned to a gump that has since
    grown wider and taller, which is its own reason to prefer the ids.
    """
    base = 0
    try:
        base = int(orders_ids()["withdraw_base"])
    except Exception:
        base = 0

    found = []
    for el in layout_elements(layout):
        if el["kind"] != "button" or len(el["nums"]) < 3:
            continue
        x, y, button = el["nums"][0], el["nums"][1], el["nums"][-1]
        if base:
            # Wide on purpose. Row buttons may run continuously across pages -
            # page 2 starting at base + 15 - so the range cannot be capped at
            # one page's worth. What it has to exclude is the controls below
            # it and the details buttons 100000 above it.
            if base <= button < base + ORDERS_DETAILS_OFFSET:
                found.append((y, button))
        elif x <= x_max and y_min <= y <= y_max:
            found.append((y, button))
    return [b for _y, b in sorted(found)]


def parse_order_rows(strings, anchor=None):
    """[{"name", "amount"}] per row, in display order.

    Matched by SHAPE, not position. Razor drops empty strings out of a gump's
    string table without leaving a gap, so layout text ids do not index the
    string list - and a fulfilled order renders three cells where a live one
    renders five, so counting cells walks off by one for the rest of the page.

    `anchor` is a lowercase substring every row's NAME cell must contain, and
    passing it is what makes this reliable on a filtered page. Without it a row
    starts at any cell with letters that is not a known flag - which counted a
    Runics column holding an actual runic name as an extra order (17 rows
    against 14 buttons), and on a page with no matches swept up the footer's
    "Add"/"Purge" labels (2 rows against 0 buttons). Either way the page was
    thrown out and its real orders went unfilled.

    The first numeric cell after a name is Amt To Gather.
    """
    lowered = [(s or "").strip().lower() for s in strings]
    start = 0
    for label in HEADER_LABELS:
        if label in lowered:
            start = max(start, lowered.index(label) + 1)
    end = len(strings)
    for footer in FOOTER_FIRST:
        if footer in lowered:
            end = min(end, lowered.index(footer))

    rows = []
    for value in strings[start:end]:
        text = (value or "").strip()
        low = text.lower()

        if anchor is not None:
            starts_row = anchor in low
        else:
            starts_row = (low not in ROW_FLAGS
                          and not re.match(r"^-?[\d,]+$", text)
                          and bool(re.search(r"[A-Za-z]", text)))

        if starts_row:
            rows.append({"name": re.sub(r"\s+", " ", text), "amount": None})
            continue
        if re.match(r"^-?[\d,]+$", text) and rows and rows[-1]["amount"] is None:
            rows[-1]["amount"] = int(text.replace(",", ""))
    return rows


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


def page_counter(strings):
    for value in strings:
        match = re.search(r"\((\d+)\s*/\s*(\d+)\)", value or "")
        if match:
            return int(match.group(1)), int(match.group(2))
    return None, None


def open_book():
    book = find_world_item(BOOK_SERIAL, BOOK_ID, BOOK_HUE, "book")
    if book is None:
        log("Resource Order Book not found within %d tiles." % WORLD_RANGE,
            HUE_BAD)
        return False

    # WaitForGump returns True for a gump that is already open, so any leftover
    # window has to go before the one we want is requested.
    Gumps.CloseGump(BOOK_GUMP)
    Gumps.CloseGump(orders_gump())
    Misc.Pause(SETTLE_MS)

    Items.UseItem(book)
    Gumps.WaitForGump(BOOK_GUMP, GUMP_TIMEOUT_MS)
    Misc.Pause(SETTLE_MS)
    if not has_gump(BOOK_GUMP):
        log("The book's window never opened.", HUE_BAD)
        return False

    Gumps.SendAction(BOOK_GUMP, BOOK_ORDERS_BUTTON)
    if not wait_for_orders_gump(GUMP_TIMEOUT_MS):
        # NOT just "it never opened". That message was true and useless: the
        # list HAD opened, under an id the script was not watching, and the
        # next tidy_gumps closed it as a stray. Say what is actually on screen.
        log("The order list never opened.", HUE_BAD)
        report_open_gumps("after pressing 'Resource Orders...'")
        log("  If one of those is the order list, put its id in "
            "ORDERS_GUMP_HINT - or check ORDERS_SIGNATURE still matches what "
            "it says.", HUE_WARN)
        return False
    Misc.Pause(SETTLE_MS)
    return True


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


def row_button_note(buttons):
    """What the row buttons actually were, for the mismatch message.

    A bare "14 rows but 30 buttons" says something is wrong and nothing about
    what - and 30 for a 15-row page has one obvious cause, which naming the
    ids makes plain: every row carries a withdraw button AND a details button
    100000 above it.
    """
    if not buttons:
        return "no row buttons were found at all."
    base = orders_ids()["withdraw_base"]
    details = [b for b in buttons if b >= base + ORDERS_DETAILS_OFFSET]
    low = [b for b in buttons if b < base]
    note = "base %d, ids %s" % (base, sorted(buttons)[:6])
    if details:
        note += "; %d of them are DETAILS buttons" % len(details)
    if low:
        note += "; %d are below the base and should be column controls" % len(low)
    return note + "."


# Set while ONE finished order is being pulled. The pull is three presses
# deep through press_orders -> orders_action -> withdraw, and threading a
# settle down all of them would put a parameter on four signatures that only
# one caller ever sets. Scoped by a finally in pull_one_completed, so a pull
# that stops early cannot leave the rest of the lap running on the pull's
# faster settle.
_pull_settle = [None]


# True when the last sweep stopped because the PACK filled and the book still
# lists finished orders - which is what tells the lap to cash this pack and
# come back for the rest, rather than getting on with filling.
_more_finished = [False]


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


def unfinished_filter(ids_map, entry):
    """(field id, text) that hides finished orders, or None if it does not apply.

    ON EVERY FILL SCAN, not just in fill only. The Name filter brings a
    resource's COMPLETED orders back along with everything else, and
    find_first_order chooses on name and amount without ever reading the
    Completed cell - so without this the fill phase collects finished orders
    one resource at a time, which is a name submit, a rewind and a page scan
    each to get what the sweep takes in one press.

    Captured working 2026-11-05: the book's Completed box set to "No" and its
    filter button pressed came back as button 36 carrying Text ID 0 "Iron
    Ingots" and Text ID 4 "No", and a list with no finished row on it.

    RESTATED ON EVERY PRESS, which is the whole reason this lives in
    orders_action rather than beside the one call that applies it. Any press
    submits every field and a field left out is a filter CLEARED, so a Next
    Page or a row withdrawal that did not carry this would drop it and the
    page after would be unfiltered again.

    THREE REFUSALS, each for its own reason:

      * nothing else would collect them - with PULL_COMPLETED off and not in
        fill only, NOTHING goes looking for finished orders, so hiding them
        from the fill scan too would leave them in the book for ever. That is
        the one case where the fill phase picking them up is worth its cost;
      * no Completed column - a removed column makes completed_field read 0,
        which is the ITEM box, and writing "No" into that would filter the
        resource name away and report every resource as having no orders;
      * the caller is already working the Completed box - that is the finished
        sweep, which filters it to "Yes", and two values for one box is one
        value too many.
    """
    if not UNFINISHED_FILTER_TEXT:
        return None
    if not PULL_COMPLETED and not fill_only():
        return None
    if "Completed" not in ids_map["columns"]:
        return None
    field = ids_map["completed_field"]
    if field == entry:
        return None
    return (field, UNFINISHED_FILTER_TEXT)


def filter_button(ids_map, entry=None):
    """The apply-filter button to press for a filter submit.

    WHENEVER BOTH BOXES ARE SET it is the COMPLETED column's, not the Item
    column's. Either would do by the rule above - any press submits every
    field and the server reads them all, which is exactly what keeps the Name
    filter alive across a Next Page - but this is the one that was CAPTURED
    working with both boxes set, and on a gump whose ids have already moved
    twice an evidenced sequence beats a derived one.

    It asks unfinished_filter rather than testing the mode, so the button
    cannot come apart from the thing it was captured with: both boxes set,
    both submitted, this button pressed.
    """
    if entry is None:
        entry = ids_map["item_field"]
    has_completed = "Completed" in ids_map["columns"]
    if has_completed and entry == ids_map["completed_field"]:
        return ids_map["completed_filter"]
    if (has_completed and ids_map["completed_filter"]
            and unfinished_filter(ids_map, entry) is not None):
        return ids_map["completed_filter"]
    return ids_map["item_filter"]


def orders_action(button, filter_text=None, entry=None):
    """Press a button on the order list, restating the filter.

    A plain SendAction submits the gump's text entries EMPTY, which wipes the
    filter and silently throws you back to the unfiltered list.

    `entry` picks WHICH of the five column boxes the text belongs in - the Name
    box by default, or the Completed box when pulling finished orders. Every
    other box is submitted empty, which is what keeps two filters from stacking
    up by accident - except the Completed box while "fill only" is on, which
    carries "No" so the list never shows a finished order. See
    unfinished_filter.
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
        # Sending all of them, with only the boxes we mean populated, is what
        # stops two filters stacking up by accident.
        ids = list(ids_map["field_ids"])
        wanted = {entry: filter_text}
        also = unfinished_filter(ids_map, entry)
        if also is not None:
            wanted[also[0]] = also[1]
        values = [wanted.get(i, "") for i in ids]
        try:
            Gumps.SendAdvancedAction(orders_gump(), button, [], ids, values)
        except Exception as err:
            log("SendAdvancedAction failed (%s); the filter will be lost." % err,
                HUE_WARN)
            Gumps.SendAction(orders_gump(), button)
    Gumps.WaitForGump(orders_gump(), GUMP_TIMEOUT_MS)
    Misc.Pause(settle_now())
    return has_gump(orders_gump())


def colliding_names(resource):
    """Other worked resources whose name CONTAINS this one.

    The book's Name filter is a substring match, so "Copper Ingots" also brings
    back every "Dull Copper Ingots" row. Those are rejected by the exact check,
    but they take up the pages - which is why a collision earns a deeper scan.
    """
    target = (resource or "").strip().lower()
    if not target:
        return []
    return [r["name"] for r in RESOURCES
            if r["name"].strip().lower() != target
            and target in r["name"].strip().lower()]


def rewind_to_first_page(filter_text, entry=None):
    """Put the filtered list back on page 1. False means it could not be done.

    A NEW FILTER DOES NOT RESET THE PAGE. Confirmed in game 2026-07-30 by
    diag_copper_pages.py: the list was on page 4 of the previous resource's
    result, "Copper Ingots" was submitted, and the list came back showing
    page 4 OF THAT result - the same page 4 the scan had already read, byte for
    byte.

    That is what hid Copper Ingots. work_one_order only calls open_book() when
    the gump is CLOSED, so every resource after the first begins its scan
    wherever the last one stopped, and a resource whose scan found nothing
    leaves the list on the LAST page. Copper has all 26 of its orders on pages
    1-2 of 10, so unless the previous resource happened to stop on page 1 or 2
    it was never seen - and it was reported, correctly by its own lights, as
    having no orders that fit.

    Previous Page is button 4 and is ABSENT on page 1 - a static gumppic sits
    there instead - so it is only ever pressed while the counter says the list
    is past page 1. If it will not converge, the book is reopened, which lands
    on page 1 and needs the filter applied again.
    """
    current, _total = page_counter(gump_lines(orders_gump()))
    if current is None:
        # No counter to trust. Reading what is there is no worse than the
        # behaviour this replaced.
        return True

    for _ in range(MAX_REWIND_PRESSES):
        if current <= 1:
            return True
        if not orders_action(ORDERS_PREV_BUTTON, filter_text, entry):
            log("The list closed while rewinding to page 1.", HUE_WARN)
            return False
        before = current
        current, _total = page_counter(gump_lines(orders_gump()))
        if current is None or current >= before:
            break               # not moving - stop pressing and reopen instead

    if current is not None and current <= 1:
        return True

    log("could not rewind to page 1 (stuck on page %s) - reopening the book."
        % current, HUE_WARN)
    if not open_book():
        return False
    ids = orders_ids()
    return press_orders(filter_button(ids, entry), filter_text, entry,
                        what="re-apply the filter")


def parse_rows_detailed(strings):
    """[{"name", "amount", "completed"}] per row, in display order.

    parse_order_rows only needs the name and the amount, and it anchors on the
    filter term to know where a row starts. Here there is no name to anchor on
    - the filter is on the Completed column - so a row starts at any cell with
    letters that is not a Yes/No flag, and everything after it belongs to that
    row until the next one starts.

    `completed` is the row's LAST cell when that cell is a flag. The row whose
    Amt To Gather is 0 renders only three cells, so it is read the same way
    rather than by counting positions.
    """
    lowered = [(s or "").strip().lower() for s in strings]
    start = 0
    for label in HEADER_LABELS:
        if label in lowered:
            start = max(start, lowered.index(label) + 1)
    end = len(strings)
    for footer in FOOTER_FIRST:
        if footer in lowered:
            end = min(end, lowered.index(footer))

    rows = []
    for value in strings[start:end]:
        text = (value or "").strip()
        if not text:
            continue
        low = text.lower()
        numeric = bool(re.match(r"^-?[\d,]+$", text))
        lettered = bool(re.search(r"[A-Za-z]", text))

        if lettered and low not in ROW_FLAGS:
            rows.append({"name": re.sub(r"\s+", " ", text), "amount": None,
                         "completed": None, "cells": []})
            continue
        if not rows:
            continue
        rows[-1]["cells"].append(text)
        if numeric and rows[-1]["amount"] is None:
            rows[-1]["amount"] = int(text.replace(",", ""))
        elif low in ("yes", "no"):
            rows[-1]["completed"] = (low == "yes")
    return rows


def pull_one_completed(filtered=False, verify=True):
    """Take ONE finished order out of the book, at the pull's own settle.

    The settle is set here and cleared in the finally, so every press this deed
    makes runs at COMPLETED_PULL_SETTLE_MS and nothing after it does.
    """
    _pull_settle[0] = COMPLETED_PULL_SETTLE_MS
    try:
        return take_one_completed(filtered=filtered, verify=verify)
    finally:
        _pull_settle[0] = None


def take_one_completed(filtered=False, verify=True):
    """Take the TOP row off the finished list. The deed, or None.

    ONE FILTER PER SWEEP, not one per deed. `filtered` says the Completed box
    already holds COMPLETED_FILTER_TEXT and the list is already on page 1. A
    row press restates the filter in its own box - see withdraw - so the filter
    SURVIVES every withdrawal, and re-applying it per deed was a filter submit
    and a rewind spent arriving back where the list already was.

    NO ROW IS CHECKED FOR "Completed". The list is filtered to Yes, so every
    row on it is a finished order: the top one is taken, withdrawing it takes
    it OFF the list, and the next rises to the top. "Pull until Completed shows
    no more" is then exactly what the loop does, and the header's own Displayed
    count - free, off the page already in hand - says when that is.

    That per-row read is also what broke this. parse_rows_detailed takes the
    Completed cell from the row's last string, and a row whose cell did not
    come through read as None, which `is not True` skipped - so a book full of
    finished orders could hand over nothing at all and report none left.

    The DEED is still read when `verify` says so, see COMPLETED_VERIFY_EVERY.
    It is the only thing that can prove the filter was honoured, and a deed
    that comes out unfinished stops the sweep rather than emptying the book.
    """
    ids = orders_ids()
    if not filtered:
        if not press_orders(ids["completed_filter"], COMPLETED_FILTER_TEXT,
                            ids["completed_field"],
                            what="filter for finished orders"):
            log("The list closed while filtering for finished orders.", HUE_BAD)
            return None, "stop"
        if not rewind_to_first_page(COMPLETED_FILTER_TEXT,
                                    ids["completed_field"]):
            return None, "stop"

    # No round trip: the strings of the page already in hand. THIS is the
    # "until Completed shows no more" test, and the number it reads is what
    # the status window counts down.
    listed = parse_header(gump_lines(orders_gump())).get("displayed")
    if listed is not None:
        status_set(listed=listed)
    if listed == 0:
        return None, "none"

    for page in range(1, COMPLETED_MAX_PAGES + 1):
        strings = gump_lines(orders_gump())
        rows = parse_rows_detailed(strings)
        buttons = row_buttons(raw_layout(orders_gump()))

        if len(rows) != len(buttons):
            log("finished orders page %d: %d rows but %d buttons - skipping "
                "rather than risk pressing the wrong one. %s"
                % (page, len(rows), len(buttons), row_button_note(buttons)),
                HUE_BAD)
        elif rows:
            row, button = rows[0], buttons[0]
            log("taking finished order %s (row button %d)"
                % (row["name"], button))
            deed = withdraw({"button": button, "name": row["name"],
                             "amount": row.get("amount") or 0,
                             "term": COMPLETED_FILTER_TEXT},
                            COMPLETED_FILTER_TEXT,
                            ids["completed_field"])
            if deed is None:
                return None, "stop"
            if verify and not deed_is_complete(deed):
                fields, filled, needed = read_deed(deed)
                log("That row came off a list filtered to %r and the deed says "
                    "%s. The Completed filter is not being honoured - stopping "
                    "before any more are taken. The deed is in your pack."
                    % (COMPLETED_FILTER_TEXT, progress_text(filled, needed)),
                    HUE_BAD)
                return None, "stop"
            return deed, "took"

        current, total = page_counter(strings)
        if total is None or current is None or current >= total:
            break
        if not press_orders(ORDERS_NEXT_BUTTON, COMPLETED_FILTER_TEXT,
                            ids["completed_field"], what="next page"):
            break
    return None, "none"


def pull_completed_orders():
    """Take every finished order out of the book. The deeds, for the hand-in.

    ONE filter press, then rows off the top until the list has none left. No
    resource name is ever submitted and no row's Completed cell is read: the
    book's own Completed filter decides what is on the list, and everything on
    it comes out, however many of one type that is. MAX_ORDERS_PER_RUN and
    MAX_ORDERS_PER_RESOURCE are rules about filling and do not apply here - see
    pull_ceiling.

    They are carried to the SAME hand-in the filled deeds go to, so this costs
    no extra trip - and each one earns a replacement order there like any other
    hand-in.
    """
    if not PULL_COMPLETED:
        return []

    # FILL ONLY does not touch the Completed side of the book AT ALL - not the
    # pull, not even the filter press that reads it. The mode exists to build a
    # stock of finished deeds, so taking them out and banking them straight
    # back in the same lap is a round trip that achieves nothing; worse, the
    # pull is bounded by pack space and finished orders outrank filling, so a
    # backlog spent the whole lap's budget and nothing new was filled either.
    if fill_only():
        log("fill only - the finished orders stay in the book.", HUE_INFO)
        return []

    if not has_gump(orders_gump()) and not open_book():
        log("Could not open the order list - no finished orders pulled.",
            HUE_WARN)
        return []

    unfiltered = parse_header(gump_lines(orders_gump())).get("displayed")
    status_phase("emptying the finished orders")

    # Bounded by what the pack can carry to the hand-in and by nothing else.
    budget, why = pull_ceiling()
    log(why, HUE_INFO)
    ceiling = budget if not COMPLETED_MAX_PULL else min(COMPLETED_MAX_PULL,
                                                        budget)
    if ceiling < 1:
        log("no pack room for finished orders this lap.", HUE_WARN)
        return []

    pulled = []
    hit_ceiling = True
    told_to_bank = False
    filtered = False            # the Completed filter is on the list already
    rechecked = False           # a look from page 1 is owed before believing
                                # an empty list. Restored by every deed, so
                                # "sweep until no more are listed" means
                                # exactly that - see the empty branch below.
    every = max(0, int(COMPLETED_VERIFY_EVERY))
    for _ in range(ceiling):
        # The pull was the one long phase that never read the journal, and with
        # no ceiling it runs for as many deeds as the pack holds - so a "fill
        # only" said during it went unheard until it was over, which is a lap's
        # worth of withdrawals the mode was meant to prevent. Once per deed is
        # the same window the filling allows itself.
        scan_journal()
        if fill_only():
            log("fill only - stopping the pull. The %d already taken go back "
                "into the book with the rest." % len(pulled), HUE_INFO)
            hit_ceiling = False
            told_to_bank = True
            break

        # A sweep carries its filter on the list itself, so a list that closed
        # has taken the filter with it. Re-open and re-filter rather than read
        # whatever comes back.
        if not has_gump(orders_gump()):
            if not open_book():
                log("The order list closed during the pull - the %d already "
                    "taken ride home." % len(pulled), HUE_WARN)
                hit_ceiling = False
                break
            filtered = False

        # The first deed of every sweep is always read, plus one in every
        # COMPLETED_VERIFY_EVERY after it. See the setting.
        verify = (not pulled) or bool(every and len(pulled) % every == 0)
        deed, outcome = pull_one_completed(filtered=filtered, verify=verify)
        if deed is not None:
            filtered = True
            rechecked = False       # the list moved; the next empty read gets
                                    # its own look from the top
            pulled.append(deed)
            # The WINDOW's count runs across the whole lap, not this round -
            # a lap can sweep several packs' worth. run_lap zeroes it.
            status_set(pulled=int(_status.get("pulled") or 0) + 1)
            if len(pulled) % 5 == 0:
                log("  %d finished order(s) so far..." % len(pulled))
            continue
        if outcome == "stop":
            hit_ceiling = False
            break

        # "none" off a sweep that has already taken deeds. NOT BELIEVED on
        # its own: a page whose rows and buttons disagreed sends the sweep
        # FORWARD, so the list may be sitting past page 1 with rows still
        # behind it. A filter press puts it back at the top, and only an empty
        # list read from THERE ends the sweep. Every deed restores this, so the
        # sweep keeps going for as long as the book keeps listing one - it is
        # the pack, and nothing else, that stops it.
        if filtered and not rechecked:
            rechecked = True
            filtered = False
            continue

        hit_ceiling = False
        # "none" - but on the FIRST pass check the filter actually did
        # something, rather than believing an empty result from a filter the
        # book ignored.
        if not pulled:
            after = parse_header(gump_lines(orders_gump())).get("displayed")
            if (unfiltered is not None and after is not None
                    and after >= unfiltered and after > 0):
                ids = orders_ids()
                log("The Completed filter (%r in filter box %d, column %d of "
                    "%s, read from the %s) did not narrow the list - %s rows "
                    "before, %s after. Nothing was pulled. If that column "
                    "reads something other than %r, set COMPLETED_FILTER_TEXT."
                    % (COMPLETED_FILTER_TEXT, ids["completed_field"],
                       ids["completed_field"], ids["columns"], ids["source"],
                       unfiltered, after, COMPLETED_FILTER_TEXT), HUE_WARN)
        break

    # What the lap reads to decide whether to cash this pack and come
    # back: the sweep stopped on the pack, and the book still lists more.
    _more_finished[0] = bool(hit_ceiling)

    if told_to_bank:
        pass                            # already said, and nothing below fits
    elif hit_ceiling:
        log("took %d finished order(s) - the pack is the limit, and MORE are "
            "still showing %r. Nothing new is filled this lap; the next one "
            "takes the next batch."
            % (len(pulled), COMPLETED_FILTER_TEXT), HUE_GOOD)
    elif pulled:
        log("%d finished order(s) taken - none left showing %r."
            % (len(pulled), COMPLETED_FILTER_TEXT), HUE_GOOD)
    if pulled and not told_to_bank:
        log("they go to the hand-in with the rest.")
    return pulled


def page_amounts(anchor, exact):
    """The amounts of this resource's rows on the page in hand, in order.

    Used to tell which way the list just sorted. Rows of other resources and
    the amt-0 header row are ignored - they would make an ascending list look
    unsorted.
    """
    out = []
    for row in parse_order_rows(gump_lines(orders_gump()), anchor):
        amount = row["amount"]
        if not amount:
            continue
        if not exact.match(row["name"].strip()):
            continue
        out.append(amount)
    return out


def sort_by_amount(term, anchor, exact):
    """Put the filtered list in ASCENDING Amt To Gather order. True if sorted.

    The column header sorts, and the button id came from Razor's Enhanced Gump
    Inspector rather than from probing - its response log shows the exact id
    for each click, which is the source of truth CLAUDE.md points at for
    exactly this. Captured 2026-08-22 on gump 0xB2F21F1A: pressing the arrow
    under "Amt To Gather" sends button 21, and the reply comes back as the same
    filtered list, so the Name filter SURVIVES the sort.

    THE DIRECTION IS NOT ASSUMED. One press may sort either way, and which one
    it lands on is not worth guessing when the list itself can be read: press,
    look at the amounts, and press again if they came back descending. If two
    presses cannot produce an ascending page, sorting is reported as
    unavailable and the caller falls back to picking the smallest it can see.
    """
    if not ORDERS_SORT_ENABLED:
        return False
    button = orders_ids()["amount_sort"]
    if not button:
        log("The book has no 'Amt To Gather' column to sort by - taking the "
            "smallest order on the page instead.", HUE_WARN)
        return False
    for _attempt in (1, 2):
        if not press_orders(button, term, what="sort smallest first"):
            log("The list closed while sorting %r by amount." % term, HUE_WARN)
            return False
        # Sorting may or may not reset the page; make sure of it either way,
        # or the first row read is not the smallest of the whole result.
        if not rewind_to_first_page(term):
            return False
        seen = page_amounts(anchor, exact)
        if len(seen) < 2:
            return True         # nothing on the page can contradict it
        if seen == sorted(seen):
            return True
    ids = orders_ids()
    log("%r would not sort ascending - taking the smallest in view instead. "
        "The sort button was %d, computed from the %s column order %s. If the "
        "book's columns have been reordered again, that is where to look."
        % (term, ids["amount_sort"], ids["source"], ids["columns"]), HUE_WARN)
    return False


def find_first_order(resource, budget, refilter=True):
    """The order for `resource` to take next, or None.

    Returns {"button", "name", "amount", "term"} and LEAVES THE GUMP ON THAT
    PAGE, so the caller presses the button straight away with no navigation in
    between.

    THAT IS THE RULE EVERYTHING HERE IS BUILT AROUND. An earlier version
    scanned every page, returned a shortlist tagged with page numbers, and
    walked back to each one with Previous/Next. The list is live - other
    players fill these orders while you read them - so by the time it navigated
    back the page had reflowed and the remembered button pressed a DIFFERENT
    order.

    SMALLEST FIRST fills more orders from the same stock, because an order
    counts the same whether it wanted 1,460 or 24,000. The list is SORTED by
    amount to get that (see sort_by_amount) rather than searched for it: once
    the server has put the smallest first, the ordinary first-fit scan below
    picks it up on page 1 and presses it there, obeying the rule above with no
    extra passes and no remembered buttons.

    The row's amount is still only a shortlist filter: the real requirement is
    read off the deed once it is out of the book.
    """
    term = resource

    # Rows are anchored on the filter term, which is what the book matched on,
    # so the count lines up with the buttons even when a page also holds
    # another resource's orders.
    anchor = term.strip().lower()

    # Selection is EXACT, because the filter is a substring match and
    # "Iron Ingots" is inside "Shadow Iron Ingots" - an Iron search was
    # accepting Shadow Iron rows, withdrawing one, and then throwing the deed
    # away at the deed_matches_resource check.
    exact = re.compile(r"^%ss?$" % re.escape(anchor.rstrip("s")), re.I)

    if refilter:
        # In fill only this is the COMPLETED column's filter button and the
        # submit carries "No" in its box as well as the name in the Item box -
        # the captured sequence. See unfinished_filter and filter_button.
        ids = orders_ids()
        submit = filter_button(ids)
        if not press_orders(submit, term,
                            what="filter by name"):
            log("The list closed while filtering for %r." % term, HUE_BAD)
            return None
        if submit == ids["completed_filter"]:
            say_once("unfinished-filter",
                     "finished orders are filtered out of every fill scan by "
                     "the book itself (Completed = %r) - the sweep is what "
                     "collects them." % UNFINISHED_FILTER_TEXT, HUE_INFO)

    # THE FILTER LEAVES THE LIST ON WHATEVER PAGE IT WAS ALREADY SHOWING, so
    # without this the scan starts wherever the previous resource stopped and
    # walks past everything before it. See rewind_to_first_page.
    #
    # Still done on a hot list: withdrawing a row reflows the pages under you,
    # and the rewind costs nothing when the list is already on page 1 - which,
    # mid-burst, it usually is.
    if not rewind_to_first_page(term):
        return None

    # A name that is not the book's own returns an empty list, which otherwise
    # looks exactly like "this resource has no orders right now". The book calls
    # Shadow Iron "Shadow Ingots"; that mismatch cost a debugging round.
    header = parse_header(gump_lines(orders_gump()))
    if header.get("displayed") == 0:
        log("%r matched NOTHING in the book. If you expect orders for it, the "
            "book's name is different - run diag_resource_orders.py, which "
            "prints the names it really uses." % term, HUE_WARN)
        return None

    # Smallest first. When this works the first acceptable row IS the smallest
    # in the whole result; when it does not, `sorted_ok` is False and the scan
    # below settles for the smallest on the page instead.
    sorted_ok = False
    if ORDER_PICK == "smallest":
        sorted_ok = sort_by_amount(term, anchor, exact)

    # A name that is a substring of another resource's brings that one back too
    # - "Copper Ingots" also matches every "Dull Copper Ingots" row. Those are
    # rejected below, but they fill the pages, so the search has to look
    # further before it can honestly say "none".
    collisions = colliding_names(resource)
    pages_to_scan = MAX_PAGES_WHEN_DILUTED if collisions else MAX_PAGES_PER_METAL
    if collisions:
        log("%r also matches %s - scanning up to %d pages"
            % (term, ", ".join(collisions), pages_to_scan))

    rejected = 0
    # Why matching rows were turned down. These used to be discarded in
    # COMPLETE SILENCE by a single `amount > budget or amount > MAX_ORDER_SIZE`
    # continue, so a resource whose every order is simply too big reported
    # "took nothing" with its full stock and spendable budget printed beside it
    # - which points squarely at the budget, the one thing that is fine. The
    # config comment on MAX_ORDER_SIZE records this happening once already:
    # at 5000 it "rejected almost every one of them and the resource looked
    # skipped". Silence is what made it cost a debugging round both times.
    too_big = []            # over MAX_ORDER_SIZE - raise the cap to take these
    over_budget = []        # more than the chest can spend right now
    matched = 0             # rows that really are this resource
    for page in range(1, pages_to_scan + 1):
        strings = gump_lines(orders_gump())
        rows = parse_order_rows(strings, anchor)
        buttons = row_buttons(raw_layout(orders_gump()))

        if len(rows) != len(buttons):
            log("%s page %d: %d rows but %d buttons. %s"
                % (resource, page, len(rows), len(buttons),
                   row_button_note(buttons)), HUE_WARN)
            log("  rows:    %s" % ", ".join(
                "%s x%s" % (r["name"][:18], r["amount"]) for r in rows[:8]))
            log("  buttons: %s" % ", ".join(str(b) for b in buttons[:8]))
            log("  %s" % string_shift_note(), HUE_WARN)

            if ORDERS_ON_MISMATCH == "first" and rows and buttons:
                # ONLY the first pair. A dropped string shifts the rows after
                # it, never the one before it, so rows[0] and buttons[0] still
                # belong together - and the deed itself is checked afterwards.
                log("  taking the FIRST row only (%s x%s on button %d); the "
                    "rest of this page is left alone."
                    % (rows[0]["name"][:18], rows[0]["amount"], buttons[0]),
                    HUE_WARN)
                rows, buttons = rows[:1], buttons[:1]
            else:
                log("  skipping this page rather than risk pressing the wrong "
                    "one.", HUE_BAD)
                rows, buttons = [], []


        page_pick = None
        for row, button in zip(rows, buttons):
            amount = row["amount"]
            if not amount:
                continue          # the amt-0 row every page opens with
            if not exact.match(row["name"].strip()):
                rejected += 1
                continue          # another resource the filter let in
            matched += 1
            # Split, because the two need OPPOSITE fixes: too big means
            # raise MAX_ORDER_SIZE, over budget means gather more stock.
            if amount > MAX_ORDER_SIZE:
                too_big.append(amount)
                continue
            if amount > budget:
                over_budget.append(amount)
                continue

            candidate = {"button": button, "name": row["name"],
                         "amount": amount, "term": term}
            if sorted_ok or ORDER_PICK == "first":
                # Sorted ascending, so the first acceptable row is the
                # smallest there is. Nothing later can beat it.
                return candidate
            if page_pick is None or amount < page_pick["amount"]:
                page_pick = candidate

        if page_pick is not None:
            # Unsorted: the best this page holds, pressed on this page.
            return page_pick

        current, total = page_counter(strings)
        if total is None or current is None or current >= total:
            break
        if page >= pages_to_scan:
            if total > pages_to_scan:
                log("gave up after %d of %d pages for %r%s"
                    % (pages_to_scan, total, term,
                       " (%d row(s) were another resource)" % rejected
                       if rejected else ""), HUE_WARN)
            break
        if not orders_action(ORDERS_NEXT_BUTTON, term):
            break

    if rejected:
        log("%r: %d row(s) belonged to another resource" % (term, rejected))

    # NAME THE REASON. "took nothing" on its own is indistinguishable between
    # "the book has no orders for this" and "every order it has is too big",
    # and those need completely different actions.
    if too_big or over_budget:
        bits = []
        if too_big:
            bits.append("%d over MAX_ORDER_SIZE (%d), smallest of them %d - "
                        "RAISE MAX_ORDER_SIZE to take these"
                        % (len(too_big), MAX_ORDER_SIZE, min(too_big)))
        if over_budget:
            bits.append("%d over the %d spendable, smallest of them %d"
                        % (len(over_budget), budget, min(over_budget)))
        log("%s: %d matching order(s) in the book, NONE takeable - %s."
            % (term, matched, "; ".join(bits)), HUE_WARN)
    elif matched == 0:
        log("%s: the filter returned %s but no row is named exactly %r."
            % (term, "%d row(s) of other resources" % rejected if rejected
               else "nothing", term), HUE_WARN)
    return None


def withdraw(order, filter_text, entry=None):
    """Press an order's row button and return the deed that appeared.

    The row button is the only candidate for "take this order" and nothing in
    the gump proves it, so the pack is diffed rather than assumed.

    `entry` is the column box the filter belongs in, because the row press
    restates it like every other press does. It defaulted to the Name box,
    which is right for the filler and wrong for the finished-order pull: that
    pull filters on the Completed column, so every withdrawal submitted "Yes"
    as a NAME filter and threw the Completed filter away. The pull then had to
    re-apply it, which is a whole extra round trip per deed.
    """
    before = pack_serials()
    if not orders_action(order["button"], filter_text, entry):
        log("The list closed when row button %d was pressed." % order["button"],
            HUE_WARN)

    backpack = Player.Backpack
    if backpack is not None:
        Items.WaitForContents(backpack, CONTENTS_TIMEOUT_MS)
    Misc.Pause(settle_now())

    new = [s for s in pack_serials() if s not in before]
    for serial in new:
        item = Items.FindBySerial(serial)
        if item is not None and is_order_deed(item):
            return item

    if new:
        log("Row button %d put %d new item(s) in the pack but none of them is "
            "an order deed." % (order["button"], len(new)), HUE_BAD)
    else:
        log("Row button %d put nothing in the pack. That button does not "
            "withdraw an order - stopping before anything else is pressed."
            % order["button"], HUE_BAD)
    return None


# ---------------------------------------------------------------------------
# Filling
# ---------------------------------------------------------------------------

def live_stacks(chests, resource):
    """Stacks of `resource` that still exist server-side, largest first.

    `Contains` keeps listing a stack after it has been merged away, and
    Items.Move resolves BOTH ends through Assistant.World by serial - so a
    move aimed at a stale entry fails with "Move: Source Item not found".
    That is exactly what a run of merges produced: the first move worked and
    every one after it fired at a dead serial.

    Items.FindBySerial goes to the world item list rather than the container
    snapshot, so anything it cannot resolve is gone. It also hands back a fresh
    object, which is where the current Amount comes from.
    """
    return only_live(all_resource_stacks(chests).get(resource, []))


def chest_stacks(chests, resource):
    """Stacks of `resource` across all chests, largest first.

    The deed targets a stack where it lies - nothing is carried. Largest first
    so a single target usually covers the whole order instead of walking
    several stacks.
    """
    stacks = live_stacks(chests, resource)
    if stacks:
        return stacks
    # Empty can mean "spent" or "the snapshot is stale". Reopen every chest once
    # before believing it - the difference decides whether the run stops.
    fresh = [refresh_chest(c) for c in as_list(chests)]
    fresh = [c for c in fresh if c is not None]
    if not fresh:
        return []
    return live_stacks(fresh, resource)


def consolidate_stacks(chests, resource, top_up=False):
    """Pack a resource into as few stacks as possible. Returns the new list.

    `top_up` also pours partial stacks together to make FULL ones, which the
    absorb-only rule cannot do - see PASS 2 below. It costs more moves, so it
    is off during a fill and on for the end-of-run tidy.

    ONE MOVE PER PASS, re-reading the chest each time. Batching the moves from a
    single snapshot does not work: Items.Move resolves both ends by serial
    through Assistant.World, and the first merge deletes the source server-side,
    so every later move in the batch fires at a dead serial and the client fills
    with "Move: Source Item not found".

    A stack cannot hold more than MAX_STACK either - iron runs to 840,000, which
    is fifteen full stacks and can never be one - so this fills the largest
    stack that still has room and leaves at most one partial behind.
    """
    stacks = chest_stacks(chests, resource)
    if len(stacks) < 2:
        return stacks

    def amount_of(stack):
        return int(getattr(stack, "Amount", 0) or 0)

    started = len(stacks)
    moves = 0
    for _ in range(MAX_MERGE_MOVES):
        stacks = chest_stacks(chests, resource)
        if len(stacks) < 2:
            break

        # PASS 1 - absorb. Only a move that ENTIRELY absorbs a stack reduces
        # the stack count, so those are made first and they are always safe.
        #
        # Smallest gives, and the largest target that can swallow it takes.
        target = None
        source = None
        move = 0
        for candidate in reversed(stacks):          # smallest first
            need = amount_of(candidate)
            if need <= 0:
                continue
            for holder in stacks:                   # largest first
                if int(holder.Serial) == int(candidate.Serial):
                    continue
                # Merge only WITHIN one container - moving between chests would
                # relocate stock the user deliberately filed somewhere.
                if int(getattr(holder, "Container", 0) or 0) !=                         int(getattr(candidate, "Container", 0) or 0):
                    continue
                if MAX_STACK - amount_of(holder) >= need:
                    source, target = candidate, holder
                    break
            if target is not None:
                break

        if target is not None:
            move = amount_of(source)
        elif top_up:
            # PASS 2 - top up. Nothing fits whole, which is not the same as
            # "nothing can be done": three 40,000 stacks under a 60,000 cap
            # absorb nowhere, yet they are two stacks' worth of ingots sitting
            # in three. Pass 1 alone leaves them exactly as it found them.
            #
            # An earlier comment here said a partial pour "shuffles ingots
            # between two stacks that both survive and the loop never ends".
            # That is true of an ARBITRARY partial pour, and it very nearly bit
            # again here: a first cut of this let a FULL stack be the source,
            # so [60000, 60000, 5] poured 59,995 out of a full stack into the
            # scrap and produced [60000, 60000, 5] all over again - forty moves
            # and no progress, caught offline before it ever ran in game.
            #
            # A full stack may therefore never be a SOURCE. With that, every
            # top-up fills its target to MAX_STACK and nothing ever un-fills a
            # stack, so the number of full stacks rises by one per move and is
            # bounded by total // MAX_STACK. It terminates, and pass 1 then
            # absorbs whatever remainder is left over.
            for holder in stacks:                       # largest first
                room = MAX_STACK - amount_of(holder)
                if room <= 0:
                    continue                            # already full
                for candidate in reversed(stacks):      # smallest first
                    if int(candidate.Serial) == int(holder.Serial):
                        continue
                    if int(getattr(holder, "Container", 0) or 0) != \
                            int(getattr(candidate, "Container", 0) or 0):
                        continue
                    if amount_of(candidate) <= 0:
                        continue
                    # NEVER drain a full stack - that is the non-terminating
                    # move, and it undoes work already done.
                    if amount_of(candidate) >= MAX_STACK:
                        continue
                    # More than fits, or pass 1 would already have taken it.
                    if amount_of(candidate) > room:
                        source, target, move = candidate, holder, room
                        break
                if target is not None:
                    break

        if target is None or move <= 0:
            break        # nothing left that fits anywhere

        before = (len(stacks), amount_of(target))
        Items.Move(source, target, move)
        Misc.Pause(MOVE_PAUSE_MS)

        after = chest_stacks(chests, resource)
        grew = False
        for stack in after:
            if int(stack.Serial) == int(target.Serial):
                grew = amount_of(stack) > before[1]
                break
        if len(after) >= before[0] and not grew:
            # Nothing changed - keep going and it loops forever moving a stack
            # onto itself.
            log("%s: merge had no effect, leaving it at %d stack(s)"
                % (resource, len(after)), HUE_WARN)
            break
        moves += 1

    final = chest_stacks(chests, resource)
    log("%s: %d move(s), %d stack(s) -> %d, largest now %d"
        % (resource, moves, started, len(final),
           amount_of(final[0]) if final else 0))
    return final


def organize_chests(chests, top_up=False):
    """Pack every resource into as few stacks as possible. Returns stacks saved.

    Run at the start of a lap. Keeps the chest's 125-item limit clear and leaves
    the largest stack of each resource as large as it can be, which is the one a
    fill then targets.

    `top_up` turns on the deeper pass that also builds FULL stacks rather than
    only absorbing whole ones - see consolidate_stacks. That is the end-of-run
    tidy; during a lap it would spend moves on neatness before any filling.
    """
    rule("packing the chest into full stacks" if top_up
         else "organizing the chest")

    # Re-open first. Contains is only populated once the server has sent the
    # container, and organizing used to run against an empty snapshot and
    # report nothing to do while the chest was full.
    refreshed = []
    for chest in as_list(chests):
        fresh = refresh_chest(chest)
        refreshed.append(fresh if fresh is not None else chest)
    chests = refreshed

    stacks_by_resource = all_resource_stacks(chests)
    if not stacks_by_resource:
        log("Found NOTHING workable in any chest. Either they are not open or "
            "nothing in them is listed in RESOURCES.", HUE_BAD)
        for chest in as_list(chests):
            contents = list(getattr(chest, "Contains", None) or [])
            log("chest 0x%X reports %d item(s)"
                % (int(chest.Serial), len(contents)), HUE_WARN)
            for item in contents[:12]:
                log("  id=0x%04X hue=0x%04X x%-6s %s"
                    % (int(item.ItemID), int(item.Hue),
                       getattr(item, "Amount", "?"),
                       strip_amount(getattr(item, "Name", "") or "")), HUE_WARN)
        return 0

    log("found %d resource(s): %s"
        % (len(stacks_by_resource),
           ", ".join("%s x%d" % (res, len(stacks))
                     for res, stacks in sorted(stacks_by_resource.items()))))

    untidy = dict((res, stacks) for res, stacks in stacks_by_resource.items()
                  if len(stacks) > 1)
    if not untidy:
        log("already one stack each - nothing to merge", HUE_GOOD)
        return 0

    merged = 0
    for res in sorted(untidy):
        before = len(untidy[res])
        after = consolidate_stacks(chests, res, top_up=top_up)
        merged += max(0, before - len(after))
    log("%d stack(s) merged away" % merged, HUE_GOOD)
    return merged


def fill_deed(deed, chests, resource):
    """Fill a deed by targeting the ingots in the chest. True only when done.

    The deed reaches into the chest, so nothing is moved to the backpack and
    back - confirmed in game. The drag fallback below stays as a hedge in case
    targeting is ever refused, and drags straight from the chest too.

    The deed's own tooltip decides whether it worked. Nothing is spent on faith:
    if the count does not move, the script stops and says so.
    """
    fields, filled, needed = read_deed(deed)
    if needed is None:
        log("Deed 0x%X has no 'N / M <resource> Obtained' - cannot tell when it "
            "is done." % deed.Serial, HUE_BAD)
        return False
    if not deed_matches_resource(fields, resource):
        log("Refusing to fill a %r order with %r."
            % (fields.get("resource"), resource), HUE_BAD)
        return False

    serial = int(deed.Serial)
    on_hand = chest_stacks(chests, resource)
    log("filling %s: %s - %d in %d stack(s), largest %d"
        % (resource, progress_text(filled, needed),
           sum(int(getattr(s, "Amount", 0) or 0) for s in on_hand),
           len(on_hand),
           int(getattr(on_hand[0], "Amount", 0) or 0) if on_hand else 0))

    # One pass per stack that might be needed, never fewer than the floor. The
    # deed is capped at MAX_ORDER_SIZE and a stack at MAX_STACK, so this is
    # generous by design - an unproductive pass ends the loop on its own.
    allowance = min(MAX_FILL_ATTEMPTS_CEILING,
                    max(MAX_FILL_ATTEMPTS, len(on_hand) + 2))
    if allowance > MAX_FILL_ATTEMPTS:
        log("  %d stack(s) of %s - allowing %d fill passes"
            % (len(on_hand), resource, allowance))

    for attempt in range(allowance):
        short = needed - filled
        if short <= 0:
            return True

        # Straight at the stack in the chest. Nothing is carried: the deed
        # reaches into the container, so the whole move-to-pack-and-back round
        # trip that used to sit here is gone, along with its drag pauses.
        stacks = chest_stacks(chests, resource)
        if not stacks:
            log("No %s left in the chests." % resource, HUE_BAD)
            return False

        # If the biggest stack cannot cover what is still short, merge them.
        # Filling from scraps otherwise burns one attempt per stack, and can
        # run out of attempts with plenty of the metal still in the chest.
        biggest = int(getattr(stacks[0], "Amount", 0) or 0)
        if CONSOLIDATE_STACKS and len(stacks) > 1 and biggest < short:
            total = sum(int(getattr(s, "Amount", 0) or 0) for s in stacks)
            log("%s: biggest stack %d < %d needed, across %d stacks (%d total) "
                "- merging" % (resource, biggest, short, len(stacks), total))
            stacks = consolidate_stacks(chests, resource)
            if not stacks:
                log("No %s left after merging." % resource, HUE_BAD)
                return False

        item = Items.FindBySerial(serial)
        if item is None:
            log("The deed left the pack before it could be filled.", HUE_WARN)
            return False

        # DRAINED FIRST. Journal.Clear() wipes the buffer outright, and
        # this runs once per deed - so a "fill only" said while the filling
        # is in progress would be erased before any reader saw it. Scanning
        # here leaves at most one deed's worth of window.
        scan_journal()
        Journal.Clear()
        before = filled

        if use_and_target(item, stacks[0].Serial, "fill the order"):
            filled, needed, item, tooltip = reread_deed(serial)

        if item is None:
            # A completed order can be consumed outright. It advanced, so this
            # is success, not a failure to read it.
            log("the deed left the pack after filling - order complete",
                HUE_GOOD)
            return True

        if needed is None:
            # It is still here but no longer reads as an order in progress.
            # Dump the tooltip: that IS the completed-deed format, and it is
            # worth capturing rather than guessing at.
            log("deed 0x%X no longer reads as in-progress. Tooltip now:"
                % serial, HUE_WARN)
            for line in tooltip:
                log("  | %s" % spaced(line))
            return True

        if filled == before:
            # Targeting did not move it; try dragging the ingots onto the deed.
            log("targeting did not register, trying the drag method", HUE_WARN)
            Items.Move(stacks[0], item, min(needed - filled,
                                            int(stacks[0].Amount)))
            Misc.Pause(MOVE_PAUSE_MS)
            filled, needed, item, tooltip = reread_deed(serial)
            if item is None:
                log("the deed left the pack after the drag - order complete",
                    HUE_GOOD)
                return True
            if needed is None:
                log("deed 0x%X stopped reading as in-progress after the drag."
                    % serial, HUE_WARN)
                for line in tooltip:
                    log("  | %s" % spaced(line))
                return True

        if filled == before:
            # Say WHAT was targeted, not just that it failed. "Neither
            # targeting nor dragging fills it" is true of two completely
            # different faults - a stack that is the wrong resource, and a
            # deed the server will not let this character fill - and the only
            # way to tell them apart is to name the stack that was offered.
            tried = stacks[0]
            log("Deed 0x%X did not advance past %s after attempt %d. Neither "
                "targeting nor dragging fills it - stopping."
                % (serial, progress_text(filled, needed), attempt + 1), HUE_BAD)
            log("  The deed wants: %r" % fields.get("resource"), HUE_BAD)
            log("  It was offered: 0x%X  id 0x%04X hue 0x%04X  amount %d  %r"
                % (int(tried.Serial), int(tried.ItemID), int(tried.Hue),
                   int(getattr(tried, "Amount", 0) or 0),
                   strip_amount(getattr(tried, "Name", "") or "").strip()),
                HUE_BAD)
            log("  If that stack is not %r, the resource table is matching the "
                "wrong graphic or hue - check the 'cannot be identified' lines "
                "in the stock report." % resource, HUE_BAD)
            for line in tooltip or []:
                log("  | %s" % spaced(line), HUE_INFO)
            return False

        log("  %s" % progress_text(filled, needed))

    if filled is not None and needed is not None and filled >= needed:
        return True
    left = chest_stacks(chests, resource)
    log("Deed 0x%X still at %s after %d pass(es), with %d stack(s) and %d %s "
        "still in the chest. Raise MAX_FILL_ATTEMPTS_CEILING if this is a "
        "deed that was steadily filling."
        % (serial, progress_text(filled, needed), allowance, len(left),
           sum(int(getattr(x, "Amount", 0) or 0) for x in left), resource),
        HUE_BAD)
    return False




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


# ---------------------------------------------------------------------------
# The hand-in
# ---------------------------------------------------------------------------

def context_labels(item):
    """The item's context menu as a list of labels, or []."""
    try:
        entries = Misc.WaitForContext(item, CONTEXT_TIMEOUT_MS, False)
    except Exception as err:
        log("context menu failed: %s" % err, HUE_WARN)
        return []
    out = []
    for entry in list(entries or []):
        text = str(getattr(entry, "Entry", entry) or "").strip()
        if text:
            out.append(text)
    return out


def pick_context(labels, wanted):
    """Choose a menu label. Exact match first, guarded substring second.

    An exact hit is always honoured - it was configured deliberately. A
    substring fallback exists because shards rename entries, but it refuses
    anything matching CONTEXT_NEVER: these menus put things that spend or
    destroy stock beside the entry you actually want.

    Returns the REAL label, never the search string - ContextReply has to be
    given what the menu says.
    """
    lowered = [(l, l.strip().lower()) for l in labels]

    for want in wanted:
        target = want.strip().lower()
        for real, low in lowered:
            if low == target:
                return real

    for want in wanted:
        target = want.strip().lower()
        for real, low in lowered:
            if target in low and not any(bad in low for bad in CONTEXT_NEVER):
                log("no exact %r - falling back to %r" % (want, real), HUE_WARN)
                return real
    return None


def refill_runecraft():
    """Single-click the Runecrafting Storage and answer "Refill from stock"."""
    if not RUNECRAFT_ENABLED:
        return False

    rule("runecrafting storage")

    item = Items.FindBySerial(RUNECRAFT_SERIAL) if RUNECRAFT_SERIAL else None
    if item is None:
        # Carried inside a bag in the pack, so a graphic search of the backpack
        # is the fallback when the serial has changed.
        backpack = Player.Backpack
        found = []
        if backpack is not None:
            try:
                found = list(Items.FindAllByID(RUNECRAFT_ID, -1,
                                               int(backpack.Serial), -1,
                                               False) or [])
            except Exception:
                found = []
        if not found:
            log("Runecrafting Storage not found (serial 0x%X, id 0x%04X). "
                "Nothing was clicked." % (RUNECRAFT_SERIAL, RUNECRAFT_ID),
                HUE_WARN)
            return False
        item = found[0]

    return use_context_item(item, RUNECRAFT_CONTEXT, "Runecrafting Storage",
                            timer=RUNECRAFT_TIMER)


def find_trash_bag():
    """The trash bag in the pack - serial first, then graphic + hue."""
    if TRASH_BAG_SERIAL:
        bag = Items.FindBySerial(TRASH_BAG_SERIAL)
        if bag is not None:
            return bag
        log("trash bag serial 0x%X did not resolve, falling back to id/hue."
            % TRASH_BAG_SERIAL, HUE_WARN)
    for item in pack_items(TRASH_BAG_ID):
        if int(item.ItemID) != TRASH_BAG_ID:
            continue
        if TRASH_BAG_HUE != -1 and int(item.Hue) != TRASH_BAG_HUE:
            continue
        return item
    return None


def trash_junk():
    """Move the configured junk out of the pack and into the trash bag.

    Only graphics in TRASH_ITEM_IDS are touched - the bag deletes its contents
    after 30 seconds, so this is an allowlist and never a "move everything that
    is not wanted" sweep.

    Matched by graphic because every reward forge is a new item with a new
    serial. Each move is verified: an item that did not actually change
    container stops the loop rather than being counted.
    """
    if not TRASH_ENABLED or not TRASH_ITEM_IDS:
        return 0

    bag = find_trash_bag()
    if bag is None:
        log("Trash bag not found (serial 0x%X, id 0x%04X) - nothing binned."
            % (TRASH_BAG_SERIAL, TRASH_BAG_ID), HUE_WARN)
        return 0
    bag_serial = int(bag.Serial)

    binned = 0
    for _ in range(TRASH_MAX_PER_LAP):
        junk = None
        for item in pack_items():
            if int(item.Serial) == bag_serial:
                continue                       # never bin the bag itself
            if int(item.ItemID) not in TRASH_ITEM_IDS:
                continue
            if int(getattr(item, "Container", 0) or 0) == bag_serial:
                continue                       # already inside it
            junk = item
            break
        if junk is None:
            break

        serial = int(junk.Serial)
        name = strip_amount(getattr(junk, "Name", "") or "") or "0x%04X" % junk.ItemID
        Items.Move(junk, bag, -1)
        Misc.Pause(MOVE_PAUSE_MS)

        moved = Items.FindBySerial(serial)
        still_out = (moved is not None and
                     int(getattr(moved, "Container", 0) or 0) != bag_serial)
        if still_out:
            log("  %s would not go into the trash bag - stopping." % name,
                HUE_WARN)
            break
        binned += 1
        log("  binned %s (0x%X)" % (name, serial), HUE_GOOD)

    if binned:
        log("%d item(s) sent to the trash bag" % binned, HUE_GOOD)
    return binned


def bin_the_junk(why=""):
    """Empty the pack of junk, however many passes of trash_junk() that takes.

    WHY A LOOP: trash_junk() stops at TRASH_MAX_PER_LAP (25) a call - a sane
    bound against a move that never takes effect - and it is SHARED with the
    frozen fallback copy, which a test pins byte-identical, so the ceiling is
    not raised there. One hand-in can pay out a forge per deed, so one call
    cannot clear one trip.

    The real bound is still trash_junk's own: a refused move stops it, and a
    pass that found fewer than its ceiling stops this - so the ordinary lap,
    with nothing to bin, costs one pass that opens the pack once.
    """
    if not TRASH_ENABLED or not TRASH_ITEM_IDS:
        return 0
    ceiling = max(1, TRASH_MAX_PER_LAP)
    total = 0
    for _ in range(max(1, TRASH_PASSES)):
        # int(... or 0): the count is what decides whether to make another
        # pass, and a trash_junk that answers nothing at all must leave the
        # loop rather than take the total with it.
        binned = int(trash_junk() or 0)
        total += binned
        if binned < ceiling:
            break                  # it ran out before its own ceiling
    if total:
        log("%d junk item(s) binned%s."
            % (total, " - %s" % why if why else ""), HUE_GOOD)
        status_set(detail="binned %d junk item(s)" % total)
    return total


def is_fill_entry(label):
    """Is this menu entry one the shard rate-limits?

    "Refill from stock" and "Fill from backpack" are the two the patch notes
    name. Matched loosely on purpose: the gate costs a second at worst if this
    is wrong in one direction, and a silently refused fill if it is wrong in
    the other.
    """
    low = (label or "").strip().lower()
    return "refill from stock" in low or "fill from backpack" in low


def use_context_item(item, wanted, label, timer="key"):
    """Single-click an item and answer one entry from its context menu.

    `timer` says which server fill timer the entry spends - "key" for an
    ordinary storage key, "master" for the Master Keys, which the shard rates
    three times slower. It is only consulted for entries is_fill_entry
    recognises; everything else on a menu is not rate-limited.
    """
    Items.SingleClick(item)
    Misc.Pause(SETTLE_MS)

    labels = context_labels(item)
    if not labels:
        log("%s showed no context menu." % label, HUE_WARN)
        return False
    log("  menu: %s" % " | ".join(labels))

    choice = pick_context(labels, wanted)
    if choice is None:
        log("None of %s is on %s's menu - nothing selected."
            % (wanted, label), HUE_WARN)
        return False

    fill = is_fill_entry(choice)
    if fill:
        fill_gate(timer, label)

    log("  selecting %r" % choice, HUE_GOOD)
    since = time.time()
    Misc.ContextReply(item, choice)
    Misc.Pause(SETTLE_MS)

    if fill:
        note_fill(timer)
        report_fill_reply(label, since)
        # A refused fill here is worth saying out loud too. Nothing retries a
        # station - it is one press per visit - so the only thing that makes
        # the failure visible is this line.
        if _fill_wait["at"] >= since:
            log("%s refused the fill - it will be short this trip: %s"
                % (label, _fill_wait["text"][:60]), HUE_BAD)
            return False
    return True


def use_context_mobile(mob, wanted, label):
    """Single-click an NPC and answer one entry from its context menu.

    The mobile twin of use_context_item, and it goes through the same
    pick_context - exact label first, then a substring that refuses anything on
    CONTEXT_NEVER. A Resource Gatherer's menu sits next to entries that spend
    gold, so the guarded path matters as much here as on a vendor.
    """
    try:
        Mobiles.SingleClick(mob)
    except Exception as err:
        log("could not click %s: %s" % (label, err), HUE_WARN)
        return False
    Misc.Pause(SETTLE_MS)

    labels = context_labels(mob)
    if not labels:
        log("%s showed no context menu." % label, HUE_WARN)
        return False
    log("  menu: %s" % " | ".join(labels))

    choice = pick_context(labels, wanted)
    if choice is None:
        log("None of %s is on %s's menu - nothing selected."
            % (wanted, label), HUE_WARN)
        return False

    log("  selecting %r" % choice, HUE_GOOD)
    Misc.ContextReply(mob, choice)      # the real label, not the search string
    Misc.Pause(SETTLE_MS)
    return True


def find_order_bag():
    """The bag new orders are parked in, by serial then by graphic and hue."""
    if ORDER_BAG_SERIAL:
        bag = Items.FindBySerial(ORDER_BAG_SERIAL)
        if bag is not None:
            return bag
        log("order bag serial 0x%X did not resolve - trying id/hue."
            % ORDER_BAG_SERIAL, HUE_WARN)
    backpack = Player.Backpack
    for item in list(getattr(backpack, "Contains", None) or []):
        try:
            if int(item.ItemID) != ORDER_BAG_ID:
                continue
            if ORDER_BAG_HUE >= 0 and int(item.Hue) != ORDER_BAG_HUE:
                continue
        except Exception:
            continue
        return item
    return None


def request_new_order(npc):
    """Ask for a replacement order. The new deed, or None.

    Which deed is new is decided by DIFFING THE PACK, never by assuming the
    menu worked: the entry can be answered and produce nothing at all, and a
    deed that is not really there would then be "stashed" into thin air.
    """
    before = pack_serials()
    if not use_context_mobile(npc, NEW_ORDER_CONTEXT, "the Resource Gatherer"):
        return None

    backpack = Player.Backpack
    if backpack is not None:
        try:
            Items.WaitForContents(backpack, CONTENTS_TIMEOUT_MS)
        except Exception:
            pass
    Misc.Pause(NEW_ORDER_SETTLE_MS)

    for serial in [s for s in pack_serials() if s not in before]:
        item = Items.FindBySerial(serial)
        if item is not None and is_order_deed(item):
            return item
    return None


def stash_order(deed, bag):
    """Move a new order into the order bag. True only if it really moved."""
    if bag is None:
        return False
    serial = int(deed.Serial)
    bag_serial = int(bag.Serial)
    Items.Move(deed, bag, -1)
    Misc.Pause(MOVE_PAUSE_MS)

    moved = Items.FindBySerial(serial)
    if moved is None:
        return False
    if int(getattr(moved, "Container", 0) or 0) != bag_serial:
        log("  new order 0x%X would not go into the order bag - it is loose "
            "in your pack." % serial, HUE_WARN)
        return False
    return True


def bag_deeds(bag, reopen=False):
    """Order deeds sitting inside the order bag.

    `reopen` re-opens the bag first, which is the ONLY real refresh of a
    Contains list - FindBySerial hands back the same stale snapshot, because
    Contains is taken when the container is opened and nothing else updates it.
    See refresh_chest for the chapter and verse.

    It matters here specifically AFTER a fill: the button empties the bag
    server-side, the snapshot still lists the deeds, and the caller concludes
    the fill did nothing. It then tips those deeds out into the pack and
    presses again - so a fill that WORKED ends with the orders loose in the
    backpack. The shard's new batched redraw makes the contents update land
    later than it used to, which turns that from occasional into reliable.

    Off by default because most callers are only asking "is there anything to
    do", where a stale answer costs nothing.
    """
    if bag is None:
        return []
    serial = int(bag.Serial)
    if reopen:
        try:
            Items.UseItem(bag)
            Items.WaitForContents(bag, CONTENTS_TIMEOUT_MS)
        except Exception:
            pass
        Misc.Pause(SETTLE_MS)
    fresh = Items.FindBySerial(serial) or bag
    return [i for i in list(getattr(fresh, "Contains", None) or [])
            if is_order_deed(i)]


def store_filled_orders(deeds):
    """Put FINISHED deeds back into the book instead of handing them in.

    The book takes a completed deed the same way it takes a fresh one - the
    "Fill from backpack" button does not care which - and it then shows up
    under Completed, which is exactly where pull_completed_orders finds it
    again when a normal run comes to cash it.

    Verified by counting, not assumed, for the same two reasons
    deposit_new_orders counts: the button is rate-limited and a refused press
    is silent, and the bag's contents arrive late enough that a snapshot lies.
    """
    if not deeds:
        return 0

    rule("banking %d finished order(s) in the book" % len(deeds))

    book = find_world_item(BOOK_SERIAL, BOOK_ID, BOOK_HUE, "book")
    if book is None:
        log("Resource Order Book not found - the finished deeds stay in your "
            "pack. Nothing is lost; they go in next lap.", HUE_WARN)
        return 0

    def still_held():
        """Finished deeds not yet in the book, bag and pack together."""
        in_bag = [d for d in bag_deeds(find_order_bag(), reopen=True)
                  if deed_is_complete(d)]
        return len(in_bag) + len([d for d in pack_deeds()
                                  if deed_is_complete(d)])

    before = still_held()
    if not before:
        log("none of them are in the pack any more - nothing to bank.",
            HUE_WARN)
        return 0

    left = before
    attempts = 0
    while attempts < max(1, FILL_RETRIES):
        attempts += 1
        refused_before = _fill_wait["at"]

        if not press_book_fill(book):
            break
        now_left = still_held()
        if now_left < left:
            log("  %d banked on press %d" % (left - now_left, attempts))
        left = now_left
        if not left:
            break

        if _fill_wait["at"] > refused_before:
            owed = max(0.0, _fill_wait["seconds"])
            wait_s = owed + FILL_EXTRA_PAUSE_MS / 1000.0
            log("  refused - the server wants %gs. Waiting %.1fs and pressing "
                "again (attempt %d of %d)."
                % (owed, wait_s, attempts + 1, max(1, FILL_RETRIES)), HUE_WARN)
            deadline = time.time() + wait_s
            while time.time() < deadline:
                Misc.Pause(250)
                scan_journal()
            continue

        in_bag = [d for d in bag_deeds(find_order_bag(), reopen=True)
                  if deed_is_complete(d)]
        if in_bag:
            log("%d finished order(s) are still in the bag - 'Fill from "
                "backpack' does not reach inside it. Tipping them out and "
                "pressing again." % len(in_bag), HUE_WARN)
            backpack = Player.Backpack
            for deed in in_bag:
                Items.Move(deed, backpack, -1)
                Misc.Pause(MOVE_PAUSE_MS)

    banked = before - left
    if banked > 0:
        log("%d finished order(s) banked in the book - they stay there until a "
            "normal run cashes them." % banked, HUE_GOOD)
    if left:
        # Worth saying plainly: this is the one way the mode can surprise you.
        log("%d finished order(s) would NOT go into the book and are still in "
            "your pack. They are not lost - a normal run hands them in, and "
            "the next lap tries again." % left, HUE_WARN)
    Gumps.CloseGump(BOOK_GUMP)
    return banked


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


def deposit_new_orders():
    """Open the book at the start and press "Fill from backpack".

    Called once the run is back at Start Fill, so the orders collected on the
    trip go into the book before the lap's filling begins.

    Whether "from backpack" reaches INTO a bag is not assumed. The button is
    pressed, the bag is re-counted, and only if deeds are still sitting in it
    are they tipped out into the top level of the pack and the button pressed
    again. That way the common case costs nothing and the other case still
    works.

    TWO shard changes land on this function (2026-09-11):

      * the button is rate-limited to about one press a second, and a refused
        press is NOT an error - it takes the click and moves nothing - so the
        press goes through fill_gate and the result is verified by counting
      * the key window redraws once at the end rather than per section, so the
        bag's contents update arrives later than it used to, which is why
        every count here re-opens the bag instead of trusting the snapshot
    """
    if not NEW_ORDER_ENABLED:
        return 0

    bag = find_order_bag()
    # Re-opened: this count is the baseline every later one is measured
    # against, so a stale one poisons the whole verification.
    held = bag_deeds(bag, reopen=True)
    loose = [d for d in pack_deeds() if not deed_is_complete(d)]
    if not held and not loose:
        return 0

    rule("depositing %d new order(s)" % (len(held) + len(loose)))

    book = find_world_item(BOOK_SERIAL, BOOK_ID, BOOK_HUE, "book")
    if book is None:
        log("Resource Order Book not found - the new orders stay in the bag.",
            HUE_WARN)
        return 0

    def still_held():
        """Deeds that have NOT gone into the book yet, bag and pack together.

        The bag is RE-OPENED for this. A fill empties it server-side and the
        old snapshot still lists every deed, so counting without the reopen
        reads a successful fill as a failed one - and the recovery for a failed
        one is to tip the bag out into the pack, which is how deeds that were
        already safely deposited ended up loose.
        """
        return (len(bag_deeds(find_order_bag(), reopen=True))
                + len([d for d in pack_deeds() if not deed_is_complete(d)]))

    # PRESS, THEN CHECK, THEN PRESS AGAIN. Verifying by RESULT is what makes
    # the cooldown numbers safe to be wrong about: if the gate lets a press
    # through too early the server refuses it, nothing moves, and this notices
    # and waits properly the second time.
    before = len(held) + len(loose)
    attempts = 0
    left = before
    while attempts < max(1, FILL_RETRIES):
        attempts += 1

        # Remember when the last refusal was seen, so a NEW one can be told
        # from the stale one still sitting in _fill_wait.
        refused_before = _fill_wait["at"]

        if not press_book_fill(book):
            break
        now_left = still_held()
        if now_left < left:
            log("  %d deposited on press %d" % (left - now_left, attempts))
            left = now_left
        else:
            left = now_left
        if not left:
            break

        # A REFUSAL IS NOT THE SAME PROBLEM AS AN OUT-OF-REACH BAG, and it has
        # the opposite fix. Tipping the deeds out of the bag does nothing for a
        # rate limit - the next press is refused just the same, and now the
        # orders are loose in the pack. So the refusal is checked FIRST and the
        # only answer to it is to wait, which fill_gate does at the top of the
        # next press using the server's own number.
        if _fill_wait["at"] > refused_before:
            # Waited HERE, explicitly, rather than left to the next press's
            # gate. press_fill spends over a second closing and reopening the
            # book before it reaches fill_gate, so leaving the wait to the gate
            # makes the actual delay an accident of how long the window took.
            # This way the retry is deterministic and the log says the number.
            owed = max(0.0, _fill_wait["seconds"])
            wait_s = owed + FILL_EXTRA_PAUSE_MS / 1000.0
            log("  refused - the server wants %gs. Waiting %.1fs and pressing "
                "again (attempt %d of %d)."
                % (owed, wait_s, attempts + 1, max(1, FILL_RETRIES)), HUE_WARN)
            deadline = time.time() + wait_s
            while time.time() < deadline:
                Misc.Pause(250)
                scan_journal()
            continue

        # Deeds inside the bag may simply be out of the button's reach, which
        # is a different problem from the rate limit and has its own fix.
        in_bag = bag_deeds(find_order_bag(), reopen=True)
        if in_bag:
            log("%d order(s) are still in the bag - 'Fill from backpack' does "
                "not reach inside it. Tipping them out and pressing it again."
                % len(in_bag), HUE_WARN)
            backpack = Player.Backpack
            for deed in in_bag:
                Items.Move(deed, backpack, -1)
                Misc.Pause(MOVE_PAUSE_MS)
        elif attempts < max(1, FILL_RETRIES):
            log("  %d order(s) did not go in and the server did not say why - "
                "waiting out the fill timer and pressing again (attempt %d of "
                "%d)." % (left, attempts + 1, max(1, FILL_RETRIES)), HUE_WARN)

    deposited = before - left
    if deposited > 0:
        log("%d new order(s) deposited into the book" % deposited, HUE_GOOD)
    if left:
        log("%d order(s) could not be deposited and are still held." % left,
            HUE_WARN)
    Gumps.CloseGump(BOOK_GUMP)
    return deposited


def visit_station(station):
    """Recall to a deposit stop and empty into it. True if the entry was sent."""
    if not station.get("enabled", True):
        return False

    label = station.get("label", "station")
    rule(label)

    ok, detail = travel_to(station.get("folder", []), station.get("point", ""))
    if not ok:
        log("Could not reach %s: %s" % (label, detail), HUE_BAD)
        return False
    log("recalled to %s" % detail, HUE_GOOD)
    Misc.Pause(SETTLE_MS)

    item = find_world_item(station.get("serial", 0), station["id"],
                           station.get("hue", -1), label)
    if item is None:
        log("%s not found within %d tiles - nothing deposited."
            % (label, WORLD_RANGE), HUE_WARN)
        return False

    sent = use_context_item(item, station.get("context", []), label,
                            timer=station.get("timer", "master"))

    # The deposit stop leaves its own window open. One per stop, every lap,
    # is most of what was piling up.
    tidy_gumps(why="after %s" % label)
    return sent


def find_gatherer():
    """The Resource Gatherer, by serial first then by name.

    This shard puts the title in the NAME - "Davin the Resource Gatherer" - and
    the tooltip was empty on inspection, so the name is what gets matched. NPC
    serials change when the shard respawns them, hence the fallback.
    """
    if HANDIN_NPC_SERIAL:
        mob = Mobiles.FindBySerial(HANDIN_NPC_SERIAL)
        if mob is not None and Player.DistanceTo(mob) <= HANDIN_NPC_RANGE:
            return mob

    scan = Mobiles.Filter()
    scan.Enabled = True
    scan.RangeMax = HANDIN_NPC_RANGE        # never leave this unset
    candidates = list(Mobiles.ApplyFilter(scan) or [])

    for mob in sorted(candidates, key=lambda m: Player.DistanceTo(m)):
        name = (mob.Name or "").lower()
        if any(word in name for word in HANDIN_NPC_WORDS):
            return mob

    log("No NPC matching %s within %d tiles. Saw:"
        % (HANDIN_NPC_WORDS, HANDIN_NPC_RANGE), HUE_BAD)
    for mob in candidates[:12]:
        log("  %-28s 0x%X %d tiles"
            % ((mob.Name or "?")[:28], mob.Serial, Player.DistanceTo(mob)))
    return None


def give_deed(npc, deed):
    """Drag one deed onto the NPC. True only if it actually left the pack."""
    serial = int(deed.Serial)
    item = Items.FindBySerial(serial)
    if item is None:
        return False
    Items.Move(item, npc, 1)
    Misc.Pause(MOVE_PAUSE_MS)
    if Items.FindBySerial(serial) is None:
        log("  handed in 0x%X" % serial, HUE_GOOD)
        return True
    log("  0x%X is still in the pack - the drag was refused." % serial,
        HUE_WARN)
    return False


def startup_handin():
    """Cash any filled deeds already in the pack, before the first lap.

    Each one earns a replacement order the same way it would mid-run, so this
    also seeds the order bag - and the first lap's "Fill from backpack" puts
    those into the book before it censuses.

    Returns how many were handed in.
    """
    if not STARTUP_HANDIN:
        return 0

    held = pack_deeds()
    ready = [d for d in held if deed_is_complete(d)]
    unfilled = [d for d in held if not deed_is_complete(d)]

    if not ready:
        log("no filled deeds in the pack - starting clean%s"
            % (", %d unfilled one(s) left alone" % len(unfilled)
               if unfilled else ""))
        return 0

    rule("startup: %d filled deed(s) already in the pack" % len(ready))
    for deed in ready:
        fields, filled, needed = read_deed(deed)
        log("  0x%X %s %s" % (int(deed.Serial), fields.get("resource", "?"),
                              progress_text(filled, needed)))
    if unfilled:
        log("%d part-filled deed(s) stay put - handing one in spends it for "
            "nothing." % len(unfilled), HUE_WARN)

    handed = hand_in(ready)
    log("startup hand-in: %d of %d cashed" % (handed, len(ready)),
        HUE_GOOD if handed == len(ready) else HUE_WARN)

    # Empty the rewards it just earned, exactly as the end of a lap does.
    #
    # Without this the startup hand-in paid out into the pack and the items
    # stayed there for the whole run, permanently costing deed slots - and pack
    # space is what caps orders per lap, so it came straight off the fill rate.
    if handed and STARTUP_DEPOSIT:
        rule("startup: emptying the rewards before lap 1")
        refill_runecraft()
        for station in STATIONS:
            visit_station(station)
    elif handed:
        log("STARTUP_DEPOSIT is off - those rewards stay in the pack and cost "
            "deed slots every lap.", HUE_WARN)

    return handed


def collect_replacement(npc, order_bag, tally):
    """Take the free order a hand-in just unlocked, and park it in the bag.

    Asked after EVERY hand-in. The replacement takes the slot the deed just
    handed over freed, so it costs nothing in pack space, and those deeds are
    what the next lap fills - a lap that hands in more than it collects runs
    the supply down.

    `tally` is a dict shared across the main pass and the sweep that follows
    it: "taken" is how many came back, "misses" how many hand-ins IN A ROW came
    back with nothing. Shared because the sweep's hand-ins earn replacements
    the same way the main pass's do.

    Module level rather than nested inside hand_in: a closure reads its
    enclosing scope, and the guard test in this suite - written after an
    UnboundLocalError reached a live run - cannot tell that apart from a name
    nothing ever set.
    """
    if not NEW_ORDER_ENABLED:
        return False
    if NEW_ORDER_MAX_PER_TRIP and tally["taken"] >= NEW_ORDER_MAX_PER_TRIP:
        log("  NEW_ORDER_MAX_PER_TRIP (%d) reached - not asking again."
            % NEW_ORDER_MAX_PER_TRIP, HUE_WARN)
        return False
    if NEW_ORDER_MAX_MISSES and tally["misses"] >= NEW_ORDER_MAX_MISSES:
        return False

    new_deed = request_new_order(npc)
    if new_deed is None:
        tally["misses"] += 1
        log("  no new order came back from that one.", HUE_WARN)
        if NEW_ORDER_MAX_MISSES and tally["misses"] >= NEW_ORDER_MAX_MISSES:
            log("  %d hand-in(s) in a row earned no order - not asking again "
                "this trip. The deeds are still handed in."
                % tally["misses"], HUE_WARN)
        return False

    tally["taken"] += 1
    tally["misses"] = 0
    fields, _filled, needed = read_deed(new_deed)
    log("  collected a new order: %s x%s"
        % (fields.get("resource", "?"), needed if needed else "?"), HUE_GOOD)
    stash_order(new_deed, order_bag)
    return True


def handin_room_needed():
    """Slots a single hand-in must have free. At least one, always."""
    return max(1, int(HANDIN_ROOM_PER_DEED))


def handin_has_room():
    """True when the pack can take what this hand-in will put in it.

    A tooltip that will not load answers True - NOT False. None is not zero
    (see pack_headroom), and a run that stopped handing in because it could
    not read a tooltip would be a worse fault than the one this prevents.
    """
    room = pack_headroom()
    if room is None:
        return True
    return room >= handin_room_needed()


def handin_deposit_trip(npc, left):
    """The pack filled mid-hand-in: empty it and come back. The NPC, or None.

    TWO STAGES, cheapest first. The Runecrafting Storage is CARRIED, so
    emptying it costs no travel and may be the whole answer; only if there is
    still no room does this recall to the deposit stops and back.

    The NPC is returned rather than reused: travelling invalidates the mobile
    in hand, and dragging a deed at a stale reference is how a deed goes
    nowhere while the script counts it as handed in.
    """
    log("the pack is full with %d deed(s) still to hand in - emptying it "
        "rather than dropping the rewards on the floor." % left, HUE_WARN)

    status_phase("pack full - binning the junk and emptying the storage",
                 "%d deed(s) left" % left)
    rough_note()                 # before anything leaves the pack

    # THE CHEAPEST SLOTS FIRST. The forges are reward junk and the bin is in
    # the pack, so this costs no travel - and on a hand-in that has paid out
    # a forge per deed it is most of the room that is missing.
    binned = bin_the_junk("the pack filled mid-hand-in")
    refill_runecraft()
    if handin_has_room():
        log("%s - no trip needed."
            % ("the bin and the carried storage were enough" if binned
               else "the carried storage was enough"), HUE_GOOD)
        status_phase("handing in", "%d deed(s) left" % left)
        return npc

    status_phase("pack full - depositing the rewards",
                 "%d deed(s) left" % left)
    for station in STATIONS:
        visit_station(station)

    ok, detail = travel_to(HANDIN_FOLDER, HANDIN_POINT)
    if not ok:
        log("Could not get back to the hand-in: %s. The %d deed(s) left ride "
            "home in your pack." % (detail, left), HUE_BAD)
        return None
    Misc.Pause(SETTLE_MS)

    again = find_gatherer()
    if again is None:
        log("Back at the hand-in, but the Resource Gatherer is not there. The "
            "%d deed(s) left ride home in your pack." % left, HUE_WARN)
        return None
    # ONE reading, used for both the decision and the sentence. Two readings
    # is two round trips, and they can disagree - which would have the log
    # report a number the decision was not made on.
    room = pack_headroom()
    if room is not None and room < handin_room_needed():
        log("Still no room after depositing - something in the pack is not a "
            "reward either stop will take. The %d deed(s) left ride home."
            % left, HUE_WARN)
        return None

    log("back at the hand-in with %d slot(s) free."
        % (room if room is not None else 0), HUE_GOOD)
    status_phase("handing in", "%d deed(s) left" % left)
    return again


def handin_pass(npc, deeds, given, tally, order_bag, trips):
    """Hand these deeds over, emptying the pack whenever it fills.

    Returns (handed, npc). The NPC comes back because a trip home replaces it
    and None means the hand-in cannot go on - the caller must stop rather than
    drag deeds at a dead reference.

    `trips` is a one-element list shared with the sweep that follows, so the
    ceiling is on the whole hand-in and not on each pass of it.
    """
    handed = 0
    queue = list(deeds)
    while queue:
        if npc is None:
            break
        if not handin_has_room():
            if trips[0] >= max(0, HANDIN_DEPOSIT_TRIPS):
                log("the pack is full and it has already been emptied %d "
                    "time(s) this hand-in - stopping with %d deed(s) still in "
                    "it. They ride home and the next lap takes them."
                    % (trips[0], len(queue)), HUE_BAD)
                break
            trips[0] += 1
            npc = handin_deposit_trip(npc, len(queue))
            continue

        deed = queue.pop(0)
        if give_deed(npc, deed):
            handed += 1
            given.add(int(deed.Serial))
            # The reward lands now. Counted now, because the next thing that
            # happens may be the trip that empties the pack into the Armory.
            rough_note()
            status_set(handed=int(_status.get("handed") or 0) + 1,
                       detail="%d deed(s) left" % len(queue))
            # Straight away, while the cooldown this hand-in just cleared is
            # the thing being spent.
            collect_replacement(npc, order_bag, tally)
    return handed, npc


def hand_in(deeds):
    """Drag each completed deed onto the Resource Gatherer."""
    if not deeds:
        return 0

    ok, detail = travel_to(HANDIN_FOLDER, HANDIN_POINT)
    if not ok:
        log("Could not reach the hand-in: %s" % detail, HUE_BAD)
        return 0
    log("recalled to %s" % detail, HUE_GOOD)
    Misc.Pause(SETTLE_MS)

    npc = find_gatherer()
    if npc is None:
        log("The deeds are still in your pack - nothing was lost.", HUE_WARN)
        return 0
    log("handing in to %s (0x%X)" % (npc.Name, npc.Serial), HUE_GOOD)

    handed = 0
    given = set()
    tally = {"taken": 0, "misses": 0}
    # Pack size before any deed changes hands, so the growth the hand-in causes
    # can be measured against HANDIN_EXPANSION rather than assumed.
    pack_before = pack_item_count()[0]
    # The baseline for the stones. Whatever is already in the pack is NOT
    # credited to this hand-in - only what arrives during it.
    rough_note()
    order_bag = find_order_bag() if NEW_ORDER_ENABLED else None
    if NEW_ORDER_ENABLED and order_bag is None:
        log("Order bag not found (serial 0x%X, id 0x%04X) - new orders will "
            "be left loose in the pack." % (ORDER_BAG_SERIAL, ORDER_BAG_ID),
            HUE_WARN)

    # One ceiling on trips home for the whole hand-in, main pass and sweep
    # together - a shared list rather than a number, so the sweep cannot start
    # the count again and travel for ever.
    trips = [0]
    gave, npc = handin_pass(npc, deeds, given, tally, order_bag, trips)
    handed += gave

    # SWEEP. Deeds do get missed - a stale pack snapshot, a refused drag - so
    # the pack is re-read and any FULFILLED deed still in it is handed in too.
    # Repeated while it makes progress, because each pass re-reads the pack and
    # a drag that was refused once may go through next time.
    for _pass in range(1, HANDIN_SWEEP_PASSES + 1):
        if npc is None:
            break               # a trip home could not get back; say nothing
        leftovers = [d for d in pack_deeds()
                     if int(d.Serial) not in given and deed_is_complete(d)]
        if not leftovers:
            break
        log("sweep %d: %d completed deed(s) still in the pack"
            % (_pass, len(leftovers)), HUE_WARN)
        gave, npc = handin_pass(npc, leftovers, given, tally, order_bag, trips)
        handed += gave
        if not gave:
            log("none of them would go across - leaving them alone.", HUE_WARN)
            break

    if NEW_ORDER_ENABLED:
        # Short of the hand-in count means the supply is running down: those
        # deeds are what the next lap fills.
        log("%d new order(s) collected against %d hand-in(s)"
            % (tally["taken"], handed),
            HUE_GOOD if tally["taken"] >= handed else HUE_WARN)

    # Anything unfilled stays, and is named so it is not a mystery later.
    # A new order that would not go into the bag shows up here, which is
    # correct - it really is loose in the pack.
    unfilled = [d for d in pack_deeds() if not deed_is_complete(d)]
    if unfilled:
        log("%d unfilled deed(s) left in your pack, NOT handed in:"
            % len(unfilled), HUE_WARN)
        for deed in unfilled:
            fields, filled, needed = read_deed(deed)
            log("  0x%X %s %s" % (deed.Serial, fields.get("resource", "?"),
                                  progress_text(filled, needed)), HUE_WARN)

    # What the hand-in actually cost in pack slots. HANDIN_EXPANSION is set
    # from this - if the measured ratio is reliably lower, lower the setting and
    # more deeds fit per lap; if it is higher, the cap is too generous and a
    # long lap risks overflowing mid-hand-in.
    if handed:
        rough_note()
        log("%s rough stone(s) this run (%s in the pack)"
            % (commas(_rough["run"]), commas(_rough["pack"])), HUE_GOOD)
        grew = pack_item_count()[0] - pack_before
        log("hand-in used %+d slot(s) for %d deed(s) = %.2f per deed "
            "(HANDIN_EXPANSION is %.2f)"
            % (grew, handed, grew / float(handed), HANDIN_EXPANSION),
            HUE_WARN if grew / float(handed) > HANDIN_EXPANSION else HUE_INFO)

    # THE REWARDS THIS HAND-IN JUST PAID OUT. Binned HERE, at the Gatherer,
    # because this is where they arrive and the trash bag is carried - it
    # costs no travel at all. It used to wait for the top of the next lap,
    # which on a lap that makes several trips is a pack of forges carried
    # through every one of them.
    #
    # AFTER the growth report above, never before it: that measurement is
    # what HANDIN_EXPANSION is set from, and binning first would make the
    # pack look as though a hand-in cost nothing.
    if handed:
        bin_the_junk("the hand-in's own rewards")
    return handed


# ---------------------------------------------------------------------------
# Startup validation
# ---------------------------------------------------------------------------

def work_one_order(resource, chests, budget, completed, withdrawn, hot=False):
    """Take and fill ONE order for `resource`. Returns why it stopped.

        "filled"    an order was completed and is held for the hand-in
        "declined"  a deed came out but was not filled - it is in the pack
        "none"      no order for this resource fits; do not ask again
        "stop"      something is wrong; the caller must end the run

    Pulled out of main so the outer loop can round-robin across resources
    instead of working one to exhaustion and starving the rest.

    `hot` says the list is ALREADY filtered to this resource because the
    previous call left it that way - every button press restates the filter
    (see orders_action), so a withdrawal does not clear it. The filter submit
    is then skipped. If that assumption is ever wrong the scan simply fails to
    find a matching row and the resource reports "none", because selection is
    an exact match on the name either way; it cannot pull the wrong order.
    """
    if not has_gump(orders_gump()):
        if not open_book():
            log("Could not reopen the order list - stopping %s." % resource,
                HUE_WARN)
            return "none"
        # A reopened book lost the filter, whatever the caller believed.
        hot = False

    # Between orders is a safe point: nothing is half-withdrawn here. The book
    # and the order list stay open - the scan is about to use them.
    wait_out_world_save()

    order = find_first_order(resource, budget.get(resource, 0), refilter=not hot)
    if order is None:
        return "none"
    term = order["term"]

    log("taking %s x%d (row button %d)"
        % (order["name"], order["amount"], order["button"]))
    deed = withdraw(order, term)
    if deed is None:
        return "stop"               # withdraw() has already said why
    withdrawn[0] += 1

    fields, filled, needed = read_deed(deed)
    if needed is None:
        log("Cannot read deed 0x%X - no 'N / M <resource> Obtained' in its "
            "tooltip. It is in your pack; stopping." % deed.Serial, HUE_BAD)
        return "stop"
    log("deed 0x%X: %s %s at %s gold each"
        % (deed.Serial, progress_text(filled, needed),
           fields.get("resource", "?"), fields.get("gold_each", "?")))

    if not deed_matches_resource(fields, resource):
        # Should not happen once the Name filter is doing its job, but the book
        # mixes granite and ore orders under the same resource names, so this
        # is the last line of defence.
        #
        # The deed is left in the pack rather than returned: the only bulk way
        # back is the book's "Fill from backpack", which would swallow any
        # COMPLETED deeds being carried to the hand-in.
        log("That deed wants %r, not %r. Left in your pack - return it with "
            "the book's 'Fill from backpack' once you are not carrying "
            "completed orders." % (fields.get("resource"), resource), HUE_WARN)
        return "declined"

    short = needed - (filled or 0)
    if short > budget.get(resource, 0):
        log("The deed wants %d but only %d is spendable - it stays in your "
            "pack unfilled." % (short, budget.get(resource, 0)), HUE_WARN)
        return "declined"

    if not fill_deed(deed, chests, resource):
        return "stop"               # fill_deed has already said why

    budget[resource] = budget.get(resource, 0) - short
    # A completed order may be consumed on the spot rather than left to carry,
    # so only keep the ones still in the pack - otherwise the hand-in reports a
    # failure for a deed that was never there to hand in.
    if Items.FindBySerial(int(deed.Serial)) is not None:
        completed.append(deed)
        log("order complete, deed held for hand-in", HUE_GOOD)
    else:
        log("order complete, the deed was consumed on filling - nothing to "
            "hand in for it", HUE_GOOD)
    return "filled"


def validate():
    """Check the config and print what loaded. A silent no-op is undiagnosable
    from in game, so every rejected entry is named."""
    ok = True
    rule("resource order filler %s" % SCRIPT_VERSION)

    if not RESOURCES:
        log("RESOURCES is empty - nothing to do.", HUE_BAD)
        ok = False

    seen = {}
    for entry in RESOURCES:
        for field in ("name", "id", "hue"):
            if field not in entry:
                log("RESOURCES entry %r has no %r - it will be skipped."
                    % (entry.get("name", entry), field), HUE_BAD)
                ok = False
        key = str(entry.get("name", "")).strip().lower()
        if not key:
            log("A RESOURCES entry has a blank name.", HUE_BAD)
            ok = False
        elif key in seen:
            log("RESOURCES lists %r twice - the second is unreachable."
                % entry["name"], HUE_WARN)
        seen[key] = True

    work = worked_resources()
    if not work:
        log("Nothing to work - RESOURCES and WORK_RESOURCES do not overlap.",
            HUE_BAD)
        ok = False

    if MAX_ORDERS_PER_RUN < 1:
        log("MAX_ORDERS_PER_RUN is %d - nothing to do." % MAX_ORDERS_PER_RUN,
            HUE_BAD)
        ok = False

    if not HANDIN_POINT:
        log("HANDIN_POINT is empty - orders will be filled but not handed in.",
            HUE_WARN)

    log("working %d resource(s): %s"
        % (len(work), ", ".join(r["name"] for r in work)))
    zero_keep = [r["name"] for r in RESOURCES if int(r.get("keep",
                 KEEP_PER_TYPE)) == 0]
    log("keep %d of each (except %d spendable to zero), at most %d order(s) "
        "this run, up to %d per order"
        % (KEEP_PER_TYPE, len(zero_keep), MAX_ORDERS_PER_RUN, MAX_ORDER_SIZE))
    log("filling %d order(s) per resource before moving on%s"
        % (max(1, MAX_ORDERS_PER_RESOURCE),
           " (1 = strict round-robin)"
           if max(1, MAX_ORDERS_PER_RESOURCE) == 1 else ""))

    # Pack space, said out loud at startup rather than discovered mid-lap. A
    # pack that is already nearly full is the difference between a run that
    # fills 40 orders and one that fills two, and nothing else reports it.
    _items, _max = pack_item_count()
    if _max:
        log("pack: %d of %d items used (from the backpack tooltip), keeping %d "
            "free -> room for %d deed(s) right now"
            % (_items, _max, PACK_ITEM_SAFETY,
               max(0, _max - _items - PACK_ITEM_SAFETY)),
            HUE_GOOD if _max - _items - PACK_ITEM_SAFETY > 0 else HUE_BAD)
    else:
        log("pack: the backpack tooltip did not report a Contents line, so "
            "PACK_ITEM_LIMIT (%d) is the assumed maximum. If deeds stop coming "
            "out of the book, that number is wrong for this character."
            % PACK_ITEM_LIMIT, HUE_WARN)
    if not validate_board_hues():
        ok = False
    log("hand-in: %s > %s, drag to %s"
        % ("/".join(HANDIN_FOLDER) or "(root)", HANDIN_POINT,
           " or ".join(HANDIN_NPC_WORDS)))

    circuit = [START_POINT or "(here)", HANDIN_POINT]
    for station in STATIONS:
        if station.get("enabled", True):
            circuit.append(station.get("point", "?"))
    circuit.append(START_POINT or "(here)")
    log("circuit: %s, %s" % (" > ".join(circuit),
                             "unlimited laps - runs until nothing is fillable"
                             if not MAX_CYCLES else "up to %d lap(s)" % MAX_CYCLES))
    if TRASH_ENABLED:
        log("binning at the start of each lap: %s"
            % ", ".join("0x%04X" % i for i in TRASH_ITEM_IDS))

    for station in STATIONS:
        if not station.get("enabled", True):
            log("station %r is disabled" % station.get("label", "?"), HUE_WARN)
            continue
        if not station.get("point"):
            log("station %r has no rune - it will be skipped."
                % station.get("label", "?"), HUE_BAD)
            ok = False

    # The order list's ids, and the one button whose meaning is confirmed.
    ids = orders_ids()
    log("order list columns (%s): %s" % (ids["source"], ", ".join(ids["columns"])))
    log("  filters: Item=%d Completed=%d  sort smallest-first=%s  rows %d-%d"
        % (ids["item_filter"], ids["completed_filter"],
           ids["amount_sort"] or "unavailable",
           ids["withdraw_base"], ids["withdraw_base"] + ROWS_PER_PAGE - 1))
    disagreed = confirmed_disagreements(ids)
    for what, want, got, how in disagreed:
        # Not fatal - the live read may be right and the note stale - but a
        # silent disagreement means pressing the wrong thing, so it is said in
        # red and it names the evidence.
        log("  CHECK THIS: %s should be %s - %s. Derived: %s. Confirm it in "
            "the Gump Inspector before trusting the run."
            % (what, want, how, got), HUE_BAD)
    if not disagreed:
        log("  all %d confirmed capture(s) agree with the derived columns."
            % len(ORDERS_CONFIRMED), HUE_GOOD)

    # The fill rate limits, said out loud. A silently refused fill is the
    # failure mode here, so the settings that guard against it are worth a line
    # rather than being something to go and read in the file.
    if FILL_RATE_LIMITED:
        log("fill timers: %gs storage keys, %gs Master Keys, %d attempt(s) "
            "each, verified by result"
            % (FILL_KEY_COOLDOWN_MS / 1000.0,
               FILL_MASTER_COOLDOWN_MS / 1000.0, max(1, FILL_RETRIES)))
        log("  order book uses the %r timer; %s"
            % (BOOK_FILL_TIMER,
               ", ".join("%s=%s" % (s.get("label", "?"),
                                    s.get("timer", "master"))
                         for s in STATIONS if s.get("enabled", True))))
        if FILL_WAIT_MESSAGES:
            log("  and it obeys the server's own wait message: %s"
                % ", ".join(repr(m) for m in FILL_WAIT_MESSAGES), HUE_GOOD)
        else:
            log("  FILL_WAIT_MESSAGES is empty - the fixed cooldowns above are "
                "all there is. Watch the journal for the shard's \"wait N "
                "seconds\" line and paste it in; the script will then obey it "
                "exactly instead of guessing.", HUE_WARN)
    else:
        log("FILL_RATE_LIMITED is OFF - fills will be sent as fast as the "
            "script can press, and the shard now refuses the extra ones "
            "silently.", HUE_BAD)
    return ok


# ---------------------------------------------------------------------------

def split_priorities(work):
    """(priority entries, everything else) from PRIORITY_RESOURCES.

    Order within the priority list is the order given in the config, not the
    order of RESOURCES - the point is to override that ordering.

    A name that is not in RESOURCES is named and skipped rather than silently
    dropped: a typo here would look exactly like the resource still being
    ignored, which is the very complaint this exists to answer.
    """
    by_name = dict((r["name"].strip().lower(), r) for r in work)
    priority = []
    chosen = set()
    for name in PRIORITY_RESOURCES:
        key = (name or "").strip().lower()
        entry = by_name.get(key)
        if entry is None:
            log("PRIORITY_RESOURCES names %r, which is not in the worked "
                "resources - skipped. Check it against RESOURCES." % name,
                HUE_BAD)
            continue
        if key in chosen:
            continue
        priority.append(entry)
        chosen.add(key)

    rest = [r for r in work if r["name"].strip().lower() not in chosen]
    return priority, rest


def rotated(items, offset):
    """`items` rotated so it starts at `offset`."""
    if not items:
        return []
    cut = offset % len(items)
    return list(items[cut:]) + list(items[:cut])


def fill_orders(chests, offset=0):
    """Withdraw and fill what the budget and the cap allow.

    Returns (completed, stop, next_offset). `stop` means something is wrong
    enough that the whole run should end rather than move to the next lap.

    `offset` rotates the resource order, and the returned one resumes after
    whatever this lap got through. WITHOUT IT nothing past position
    MAX_ORDERS_PER_RUN is ever worked: the cap is on withdrawals, the order is
    fixed, so the same leading resources win every lap forever. With 69
    resources and a cap of 15, Copper Ingots at position 16 was never once
    reached - a chest holding 30,654 of them, and orders waiting for them.
    """
    stock = census(chests)
    budget = fill_budget(stock)

    rule("stock")
    rows = []
    for entry_def in worked_resources():
        listed = entry_def["name"]
        entry = stock.get(listed, {"amount": 0, "stacks": []})
        stacks = entry["stacks"]
        biggest = max([int(getattr(s, "Amount", 0) or 0) for s in stacks] or [0])
        if not entry["amount"] and budget.get(listed, 0) <= 0:
            continue          # nothing of it anywhere; keep the report readable
        rows.append({"name": listed, "have": entry["amount"],
                     "spend": budget.get(listed, 0), "stacks": len(stacks)})
        log("  %-28s have %-8d keep %-5d spend %-8d in %d stack(s), biggest %d"
            % (listed, entry["amount"], keep_for(listed),
               budget.get(listed, 0), len(stacks), biggest),
            HUE_GOOD if budget.get(listed, 0) > 0 else HUE_WARN)

    # In the book's own order. The window sorts them biggest-first itself
    # and shows the top STATUS_MAX_RESOURCES.
    status_set(stock=rows)

    # Boards the runner can SEE but cannot name. Reported here, beside the
    # stock it did recognise, because an unidentified wood looks exactly like
    # an empty chest from every other angle.
    report_unknown_families(chests)
    report_unidentified_stacks(chests)

    if not any(budget.get(r["name"], 0) > 0 for r in worked_resources()):
        log("Nothing above the reserves. Nothing to fill.", HUE_WARN)
        return [], False, offset

    if not open_book():
        return [], True, offset

    completed = []
    withdrawn = [0]        # deeds taken out of the book, filled or not
    exhausted = set()      # resources with nothing left to take
    examined = []          # resources this lap got as far as considering

    # PACK SPACE IS A CEILING TOO. A deed is an item; the book will not hand
    # over one that does not fit, and that refusal is indistinguishable from
    # "there were no more orders" unless it is checked for up front.
    cap, why = orders_this_lap()
    log(why, HUE_WARN if cap < MAX_ORDERS_PER_RUN else HUE_INFO)
    status_set(cap=cap)
    if cap < 1:
        log("No room in the pack for even one more deed. Hand in what you are "
            "carrying, or empty it, before running again.", HUE_BAD)
        return [], False, offset

    priority, rest = split_priorities(worked_resources())
    order = priority + rotated(rest, offset)
    priority_names = set(r["name"] for r in priority)
    if priority:
        log("priority first: %s" % ", ".join(r["name"] for r in priority))
    if offset and rest:
        log("then resuming at %s (offset %d)"
            % (rotated(rest, offset)[0]["name"], offset))

    # ROUND ROBIN: one order per resource per pass.
    #
    # Working each resource to exhaustion before moving on meant the first few
    # ate the whole lap. With gems listed first and a cap of 15, Iron Ingots
    # sits at position 9 and was never reached - the lap simply ended before its
    # turn, which reads in game as "it skips iron".
    for _round in range(1, cap + 1):
        if withdrawn[0] >= cap:
            break

        took_any = False
        for entry_def in order:
            resource = entry_def["name"]

            if withdrawn[0] >= cap:
                break
            if resource not in examined:
                examined.append(resource)
            if resource in exhausted:
                continue
            if budget.get(resource, 0) <= 0:
                # This used to skip in COMPLETE SILENCE, which is exactly what
                # "it just passes them over" looks like from the outside - the
                # resource never appears in the log at all, so it is
                # indistinguishable from one that was worked and found nothing.
                #
                # The three causes need telling apart and only the numbers can
                # do it: not in the census at all (identification, or a stale
                # chest snapshot), in the census but held back by the reserve,
                # or genuinely spent.
                entry = stock.get(resource)
                if entry is None:
                    log("%s: SKIPPED - not in the chest census at all. Either "
                        "no stack of it is identifiable, or the chest snapshot "
                        "went stale. See the 'cannot be identified' lines in "
                        "the stock report." % resource, HUE_WARN)
                else:
                    log("%s: SKIPPED - %d on hand in %d stack(s) but %d "
                        "spendable (keep %d)."
                        % (resource, entry["amount"], len(entry["stacks"]),
                           budget.get(resource, 0), keep_for(resource)),
                        HUE_WARN)
                exhausted.add(resource)
                continue

            # BURST: keep filling this resource while its filter is already
            # applied. Every order after the first skips the filter submit,
            # the rewind and the page scan - the three gump round trips that
            # dominate the cost of an order. Bounded by MAX_ORDERS_PER_RESOURCE
            # so one resource cannot eat the lap, which is what sank .20.
            outcome = None
            burst = 0
            status_phase("filling", resource)
            while burst < max(1, MAX_ORDERS_PER_RESOURCE):
                if withdrawn[0] >= cap:
                    break
                outcome = work_one_order(resource, chests, budget, completed,
                                         withdrawn, hot=burst > 0)
                burst += 1
                status_set(filled=len(completed), withdrawn=withdrawn[0])
                if outcome != "filled":
                    break
                if budget.get(resource, 0) <= 0:
                    # Spent. Say so with the number, so this is never confused
                    # with "the book had no order".
                    log("%s: budget spent after %d order(s) this turn."
                        % (resource, burst))
                    exhausted.add(resource)
                    break
            if burst > 1 and outcome == "filled":
                log("%s: filled %d order(s) in one turn." % (resource, burst),
                    HUE_GOOD)

            if outcome == "stop":
                return completed, True, offset      # the helper has said why
            if outcome == "declined":
                # The deed is in the pack and it is not coming back out this
                # lap. It still costs a pack slot, which the cap already counts
                # through `withdrawn`.
                took_any = True
                continue
            if outcome == "none":
                # A PRIORITY resource coming back empty is worth saying out
                # loud with its numbers. It is pinned precisely because there
                # is deep stock of it, so "nothing to do" is surprising and
                # needs to distinguish "the book has no orders" from "the
                # orders are all too big for the budget".
                entry = stock.get(resource, {"amount": 0, "stacks": []})
                if resource in priority_names:
                    log("PRIORITY %s took nothing: %d on hand, %d spendable, "
                        "in %d stack(s)."
                        % (resource, entry["amount"],
                           budget.get(resource, 0), len(entry["stacks"])),
                        HUE_WARN)
                else:
                    # Every resource says something now. A pass-over with no
                    # line at all is what made this impossible to diagnose from
                    # in game - the resource simply never appeared in the log.
                    log("%s took nothing: %d on hand in %d stack(s), %d "
                        "spendable - the book had no order it could fill."
                        % (resource, entry["amount"], len(entry["stacks"]),
                           budget.get(resource, 0)))
                exhausted.add(resource)
                continue
            took_any = True

        if not took_any:
            log("nothing left to take from any resource")
            break

    if withdrawn[0] >= cap:
        log("stopped at the lap cap (%d): %d withdrawn, %d filled. %s"
            % (cap, withdrawn[0], len(completed),
               "Pack space was the binding limit."
               if cap < MAX_ORDERS_PER_RUN else
               "MAX_ORDERS_PER_RUN was the binding limit."))

    missed = [r["name"] for r in order if r["name"] not in examined]
    if missed:
        log("%d resource(s) got no turn this lap - the next one starts with "
            "%s" % (len(missed), missed[0]), HUE_WARN)

    # The rotation advances by how much of the ROTATED part was examined. The
    # priority entries sit outside it and are worked every lap, so counting
    # them here would push the offset along by their number each time and skip
    # that many resources in the rest - the opposite of what the rotation is
    # for.
    stepped = len([n for n in examined if n not in priority_names])
    return completed, False, offset + stepped


def cash_and_return(deeds, chests, why=""):
    """Hand these in, store everything the trip earns, come back to the book.

    (handed, chests, ok). THE WHOLE RETURN LEG, in the order the owner asked
    for it (2026-11-26): "hand in and get new ones / come back and store all
    powerscrolls, equipment and new deeds".

      * hand in, collecting a replacement order per deed (hand_in does that)
      * empty the carried Runecrafting Storage
      * every deposit stop in turn - the Armory takes the rewards, the book
        at Deposit PS takes the power scrolls
      * recall back to the order book and put the NEW deeds in it, so the
        pack is clear of deeds before anything is filled
      * re-find the chests, because the trip makes every snapshot stale

    `ok` false means the recall home failed: the deeds were still cashed, but
    the caller must not carry on filling from wherever it is standing.
    """
    tidy_gumps(why="off to hand in%s" % (" - %s" % why if why else ""))
    handed = hand_in(deeds)
    rough_note()
    refill_runecraft()

    status_phase("depositing the rewards",
                 "%d deed(s) handed in" % handed)
    for station in STATIONS:
        visit_station(station)

    ok, detail = travel_to(START_FOLDER, START_POINT)
    if not ok:
        log("Could not get back to the book: %s. %d deed(s) cashed; the next "
            "lap takes the rest." % (detail, handed), HUE_BAD)
        return handed, chests, False
    Misc.Pause(SETTLE_MS)

    # THE NEW DEEDS GO IN HERE, not at the top of the next lap. They are the
    # replacement orders the hand-in just earned and they sit in the order
    # bag, where they count against the pack limit exactly like loose deeds -
    # and a pack with deeds in it is a pack this script will not fill from.
    if NEW_ORDER_ENABLED:
        status_phase("putting the new orders in the book")
        deposit_new_orders()

    found = find_chests()
    if found:
        chests = found
        for chest in chests:
            open_container(chest, "chest 0x%X" % int(chest.Serial))
    return handed, chests, True


def deeds_still_held():
    """Every deed still in the pack. (completed, unfilled).

    THE PACK MUST BE CLEAR OF DEEDS BEFORE ANYTHING IS FILLED (owner,
    2026-11-26: "do not pick up any more deeds or try to fill more deeds when
    there are still deeds in the pack"). A deed left in the pack is a pack
    slot gone, and the book simply stops handing deeds over when the pack
    fills - which from in game looks like the filling quietly stopping.

    The ORDER BAG is read as well as the top level. The new orders are parked
    in it, they count against the same recursive pack limit (see
    pack_item_count), and they are deeds by any reading of the instruction.
    """
    held = list(pack_deeds())
    if NEW_ORDER_ENABLED:
        held += list(bag_deeds(find_order_bag(), reopen=True))
    done, waiting = [], []
    for deed in held:
        if deed_is_complete(deed):
            done.append(deed)
        else:
            waiting.append(deed)
    return done, waiting


def clear_the_finished_orders(chests):
    """Empty the book AND the pack of finished orders. (leftover, handed, chests)

    "it should not stop doing the completed orders UNTIL ALL COMPLETED ORDERS
    ARE HANDED IN ... all completed orders in the pack and in the book, no
    matter how many times it has to go back and forth to hand them in, after
    that it can work on filling new ones."

    So this is a LOOP, not a pass. Each round sweeps the book until the pack
    will hold no more, cashes that pack - hand_in sweeps the pack itself, so a
    finished deed already sitting in there goes across with them - empties the
    rewards into the deposit stops, and recalls back for the rest. It returns
    when the book lists none.

    `leftover` is the last batch, still in the pack, for the lap's own hand-in
    to carry. It is only non-empty when the BOOK ran out before the pack did,
    which is the ordinary case once a backlog is clear.

    `chests` comes back because the round trip invalidates the snapshots the
    fill phase would otherwise work from.
    """
    handed = 0
    if not START_POINT:
        # Nothing to recall back to, so a mid-lap hand-in would strand the
        # run at the Gatherer. One pass, and the deeds ride to the lap's own
        # hand-in - the pre-fill gate still refuses to fill while they are in
        # the pack, so the order the owner asked for holds either way.
        return pull_completed_orders(), handed, chests

    for round_no in range(1, max(1, COMPLETED_HANDIN_ROUNDS) + 1):
        batch = pull_completed_orders()
        if not batch:
            return [], handed, chests
        more = bool(_more_finished[0])

        # EVERY BATCH IS CASHED, THE LAST ONE INCLUDED (owner, 2026-11-26).
        # It used to hand the last batch back for the lap's own hand-in, which
        # meant the fill phase ran with a pack full of finished deeds - "do
        # not pick up any more deeds or try to fill more deeds when there are
        # still deeds in the pack". The lap now cashes them, comes back, puts
        # the new orders in the book and fills with an empty pack.
        rule("round %d: cashing %d finished order(s)" % (round_no, len(batch)))
        log("%d finished order(s) in hand%s - they go in before anything is "
            "filled." % (len(batch),
                         " and the book lists more" if more else ""),
            HUE_GOOD)
        status_phase("cashing a pack of finished orders",
                     "round %d" % round_no)

        gave, chests, ok = cash_and_return(batch, chests,
                                           why="finished orders")
        handed += gave
        if not ok:
            return [], handed, chests
        if not more:
            return [], handed, chests           # the book is clear

    log("stopped after %d round(s) of finished orders with more still "
        "listed - %d cashed. The next lap carries on where this left off."
        % (COMPLETED_HANDIN_ROUNDS, handed), HUE_WARN)
    return [], handed, chests


def run_lap(lap, offset=0):
    """One circuit: Start Fill -> fill -> RO -> Deposit items -> Deposit PS.

    Returns (handed, stop, next_offset). `handed` of 0 with stop False means
    there was nothing left to fill.
    """
    rule("lap %d%s" % (lap, "" if not MAX_CYCLES else " of %d" % MAX_CYCLES))

    # Start every lap on a clean screen and on the far side of any save. Not
    # left to travel_to's checkpoint: that one is skipped when START_POINT is
    # empty, which is exactly the setup that ran unattended for hours.
    checkpoint(why="lap start")

    _status.update(lap=lap, pulled=0, filled=0, withdrawn=0, handed=0)
    status_phase("recalling to the start")

    if START_POINT:
        ok, detail = travel_to(START_FOLDER, START_POINT)
        if not ok:
            log("Could not reach the start: %s" % detail, HUE_BAD)
            return 0, True, offset
        log("recalled to %s" % detail, HUE_GOOD)
        Misc.Pause(SETTLE_MS)

    # Clear last lap's junk out of the pack BEFORE anything is filled, so the
    # rewards from the previous circuit do not sit there taking up space.
    if TRASH_ENABLED:
        rule("trash")
        status_phase("binning last lap's rewards")
        bin_the_junk("left over from last lap")

    # Put last trip's collected orders into the book before the census, so this
    # lap can fill them rather than carrying them round again.
    status_phase("putting last trip's orders in the book")
    deposit_new_orders()

    status_phase("counting the chest")
    rule("chests")
    chests = find_chests()
    if not chests:
        log("No chest found within %d tiles of the start." % WORLD_RANGE,
            HUE_BAD)
        return 0, True, offset
    for chest in chests:
        if not open_container(chest, "chest 0x%X" % int(chest.Serial)):
            log("chest 0x%X did not report its contents." % int(chest.Serial),
                HUE_WARN)

    # Tidy first, so the census counts merged stacks rather than the scraps.
    if ORGANIZE_CHEST:
        organize_chests(chests)

    # EVERY FINISHED ORDER FIRST, however many trips that takes. They are
    # already paid for - the resources are spent and the deed is sitting in
    # the book earning nothing - so nothing new is filled while one is left.
    # See clear_the_finished_orders: it sweeps, cashes the pack, comes back,
    # and only returns when the book lists none.
    pulled, handed_early, chests = clear_the_finished_orders(chests)

    # NOTHING IS FILLED WHILE A DEED IS IN THE PACK (owner, 2026-11-26: "do
    # not pick up any more deeds or try to fill more deeds when there are
    # still deeds in the pack").
    #
    # Two kinds end up there and they have different answers: an unfilled one
    # belongs in the book, and a finished one belongs at the Gatherer. Both
    # are dealt with HERE, before the fill phase, and if either is still in
    # the pack afterwards the lap fills nothing and says which.
    status_phase("checking the pack is clear of deeds")
    ready, waiting = deeds_still_held()
    if waiting:
        log("%d unfilled deed(s) in the pack - they go in the book before "
            "anything is filled." % len(waiting), HUE_WARN)
        status_phase("putting the deeds in the pack back in the book",
                     "%d deed(s)" % len(waiting))
        deposit_new_orders()
        ready, waiting = deeds_still_held()
    if ready:
        if fill_only():
            # No hand-in in this mode - the book is where they go.
            log("%d finished deed(s) in the pack - banking them before "
                "anything is filled." % len(ready), HUE_GOOD)
            store_filled_orders(ready)
        else:
            log("%d finished deed(s) in the pack - handing them in before "
                "anything is filled." % len(ready), HUE_GOOD)
            gave, chests, ok = cash_and_return(ready, chests,
                                               why="deeds in the pack")
            handed_early += gave
            if not ok:
                # `offset`, NOT next_offset: the fill phase is what assigns
                # that and it has not run - reading it here raised. The lap
                # worked no resources, so the rotation it started with is
                # what the next lap must start with.
                return handed_early, True, offset
        ready, waiting = deeds_still_held()

    if ready or waiting:
        log("%d deed(s) are still in your pack (%d finished, %d unfilled) - "
            "filling nothing new this lap. They have to be gone first."
            % (len(ready) + len(waiting), len(ready), len(waiting)), HUE_WARN)
        completed, stop, next_offset = [], False, offset
    else:
        completed, stop, next_offset = fill_orders(chests, offset)

    # NOTHING FILLED - the moment the chests stop being spent out of. They are
    # as fragmented as they are going to get, both windows are still open, and
    # no travel is needed, so this is where the deep tidy belongs. Doing it at
    # the START of a lap instead would leave the mess made by that lap's own
    # fills sitting there whenever the run ends.
    if ORGANIZE_WHEN_DONE and not stop and not completed:
        log("Nothing left to fill - packing the chests into full stacks.")
        organize_chests(chests, top_up=True)

    completed = list(completed) + pulled

    # The fill phase is finished with the book, the order list and both chest
    # windows whatever happened next - so close them on EVERY exit, not just
    # the one where something was filled. That asymmetry is what left a lap's
    # worth of windows on screen each time a lap filled nothing.
    tidy_gumps(why="fill done")

    if stop:
        return handed_early, True, next_offset

    rule("%d order(s) to %s (%d filled, %d taken finished from the book)"
         % (len(completed), "bank in the book" if fill_only() else "hand in",
            len(completed) - len(pulled), len(pulled)))
    if not completed:
        # NOT barren if finished orders were cashed on the way - a lap that
        # banked a pack of them did work, and the barren count is what ends
        # the run.
        return handed_early, False, next_offset

    if fill_only():
        # No hand-in, so no reward to carry and no deposit stop to make - the
        # deeds go into the book and the lap is over. The count is returned as
        # if they had been handed in, because what it feeds is the barren-lap
        # check, and "this lap finished some orders" is true either way.
        status_phase("banking the deeds in the book",
                     "%d deed(s)" % len(completed))
        banked = store_filled_orders(completed)
        refill_runecraft()
        return banked + handed_early, False, next_offset

    status_phase("handing in", "%d deed(s)" % len(completed))
    handed = hand_in(completed)
    status_set(handed=handed)
    log("%d of %d handed in" % (handed, len(completed)),
        HUE_GOOD if handed == len(completed) else HUE_WARN)

    # The storage is carried, so this needs no particular spot.
    refill_runecraft()

    # Then the deposit stops, in the order they are listed.
    status_phase("depositing the rewards")
    for station in STATIONS:
        visit_station(station)

    # AND THE NEW ORDERS, while we are still out. They were collected one per
    # hand-in and are sitting in the order bag, where they count against the
    # pack limit exactly like loose deeds - so carrying them through the next
    # lap's travel and census is a pack's worth of room given away.
    #
    # The book is at START_POINT rather than at the stops, so this recalls
    # back to it; that is where the next lap begins in any case.
    if NEW_ORDER_ENABLED and DEPOSIT_ORDERS_AT_END and START_POINT:
        ok, detail = travel_to(START_FOLDER, START_POINT)
        if ok:
            status_phase("putting the new orders in the book")
            deposit_new_orders()
        else:
            log("Could not get back to the book to deposit the new orders "
                "(%s) - they go in at the top of the next lap." % detail,
                HUE_WARN)

    return handed + handed_early, False, next_offset


def main():
    if not validate():
        return

    # Start the journal cursor at NOW. Without this the first poll would read
    # the whole existing buffer and a save warning from before the run started
    # would pause it immediately, for a save that finished long ago.
    prime_journal_cursor()
    status_set(started=time.time())
    status_phase("starting up")
    if WORLD_SAVE_PAUSE:
        log("world-save pause on: %ds from the warning"
            % (WORLD_SAVE_PAUSE_MS / 1000))

    # Razor keeps a script loaded between runs, so a mode left on from the
    # last one would still be on with nobody aware of it. The rough-stone
    # count goes with it: it is a count for THIS run, and the owner asked for
    # it to "reset naturally each time i stop or restart the script".
    _fill_only[0] = False
    _rough.update(run=0, pack=0, seen=0)
    status_set(rough=0, rough_pack=0)

    # The window to say "fill only" BEFORE the startup hand-in cashes whatever
    # is in the pack - which is the whole reason it is here and not later.
    listen_for_fill_only()

    # Before anything else: cash whatever a previous run left behind, and take
    # the replacement orders they earn. Lap 1 deposits those into the book on
    # arrival at Start Fill, so they are fillable straight away.
    #
    # Skipped outright in fill-only: those deeds are exactly the stock the mode
    # exists to build, and handing them in is the one thing it must not do.
    total = 0
    if fill_only():
        log("fill only - leaving whatever is in the pack for the book.",
            HUE_INFO)
    else:
        total = startup_handin()

    started = time.time()
    laps = 0
    offset = 0
    barren = 0
    resources = max(1, len(worked_resources()))
    # Laps needed to walk the whole table once at MAX_ORDERS_PER_RUN a lap.
    sweep = max(MIN_BARREN_LAPS,
                (resources + MAX_ORDERS_PER_RUN - 1) // MAX_ORDERS_PER_RUN)

    lap = 0
    while True:
        lap += 1
        # MAX_CYCLES = 0 means unlimited; the barren-lap check below ends the
        # run instead.
        if MAX_CYCLES and lap > MAX_CYCLES:
            log("reached MAX_CYCLES (%d)." % MAX_CYCLES, HUE_WARN)
            break

        laps = lap
        handed, stop, offset = run_lap(lap, offset)
        total += handed
        if stop:
            log("stopping - see the message above.", HUE_BAD)
            break

        if handed:
            barren = 0
            continue

        # A lap that fills nothing is NOT the end - the rotation may simply have
        # been on a stretch of resources with no orders. Only stop once a full
        # sweep of the table has come back empty.
        barren += 1
        log("lap %d filled nothing (%d in a row, need %d to stop)"
            % (lap, barren, sweep), HUE_WARN)
        if barren >= sweep:
            log("a full pass over every resource filled nothing - done.",
                HUE_GOOD)
            break

    rule("%d order(s) handed in over %d lap(s) in %.1f min"
         % (total, laps, (time.time() - started) / 60.0))
    # Left on screen deliberately: the totals are the thing you come back to
    # look at. "status off" closes it.
    status_phase("done", "%d order(s) over %d lap(s)" % (total, laps))

    if RETURN_POINT:
        ok, detail = travel_to(RETURN_FOLDER, RETURN_POINT)
        log("return trip: %s" % detail, HUE_GOOD if ok else HUE_WARN)


main()
