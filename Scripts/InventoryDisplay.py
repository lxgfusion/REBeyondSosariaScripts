"""
InventoryDisplay - count what is in a container and show it in a gump.
=====================================================================

For Razor Enhanced (IronPython 3.4). Target: RunUO/ServUO-derived freeshard.

What it does
------------
    asks you to target a container
    opens it and waits for the server to send the contents
    walks it, and every bag inside it, to the depth in MAX_DEPTH
    adds up every stack of the same thing into ONE line
    shows the result in a gump you can page through

ONE LINE PER ITEM, WITH THE FULL TOTAL. A stack holds at most 60,000 on this
shard, so anything you own a lot of is spread over several stacks. Those are
added together: the line says 184,000 even though no single stack can. The
stack count is shown beside it so the split is still visible.

WHAT COUNTS AS "the same thing"
-------------------------------
Graphic plus hue, not the name. Hue is what separates iron from valorite
ingots - they share a graphic and their names differ only by a word the
server does not always send. Grouping by name would also split "iron ingot"
from "iron ingots", which is the same thing said twice.

The name shown is read from the TOOLTIP, not Item.Name, which is blank for a
great many items. Any leading count is stripped, so "60000 iron ingots"
becomes "iron ingots".

NAMING THE MATERIAL
-------------------
A stack of ingots is called "<amount> ingots" and a stack of boards "<amount>
board" - neither names the metal or the wood, so five rows all read "ingots"
and only the icon told them apart. Three things are tried, in order:

1. THE TOOLTIP'S OWN MATERIAL LINE. Confirmed by Item Inspector 2026-08-18 in
   resource_order_runner.py: a Mythril ingot stack carries "Mythril" on
   tooltip line 3. Plain iron has no such line at all, which is how the
   default renders.
2. A HUE TABLE, per graphic. Boards name their wood nowhere but the hue, and
   dragon scales do not even do that much. Both tables below are lifted from
   resource_order_runner.py, where they were confirmed against this shard's
   own order book.
3. THE HUE ITSELF, as a suffix. A material this does not know still gets a
   line you can tell from its neighbours, rather than a second row that
   reads the same as the first.

Paging
------
One page is drawn at a time and Prev/Next redraw it. UO gumps can page
client-side, with every page built into one window, but that path is not
exercised anywhere else in this project and cannot be tested offline; this
way uses only what omnirunecraft.py already proves on this shard - a reply
button, read back through Gumps.GetGumpData().buttonid.

TAKING THINGS OUT (treasure hunting)
------------------------------------
The window also loots, once you give it somewhere to put things. Nothing
moves until you do.

SETUP
    1. Run it and target the chest. There is nothing to configure first.
    2. Press "Set bag" and target the bag you want things put INTO -
       usually one in your own backpack.
    3. The title bar then reads "-> <your bag>". Until it does, every
       button that moves something says so and does nothing.

    THAT IS A ONE-TIME SETUP. The bag is remembered per character and
    picked up again on the next run, so step 2 is only for the first run
    or when you want a different bag - press "Set bag" again any time and
    it changes. REMEMBER_BAG turns that off; BAG_FILE is where it is kept.

USE
    Take          the button on each row pulls that row - every stack of
                  it - into your bag.
    Gold +        ONE PRESS FOR EVERYTHING WORTH KEEPING THAT IS NOT
    supplies      GEAR: the gold, the gems, the reagents and the scrolls.
                  It replaces the four separate buttons those used to be.

                  THE GOLD IS CLAIMED FIRST, by double-click, which is how
                  gold is claimed on this shard - it is never dragged into
                  the bag. Claiming weighs nothing, so it happens while the
                  pack is still empty enough to take it; a pack stopped at
                  its weight limit stops every drag below it.

                  Gems are every row whose name is a gem, plus rough stone
                  and every "Essence Of ..." - GEM_NAMES matches the WHOLE
                  name, so "fire ruby" is a gem and "ruby ring" is not.
                  Reagents are the magery and necromancy ones,
                  REAGENT_NAMES, matched the same way: "mandrake root"
                  goes, "mandrake root box" stays. Scrolls are told by
                  their GRAPHIC - see "All but scrolls" below.
    All but       THE ONE-PRESS TREASURE BUTTON: claims the gold, then
    scrolls       pulls everything that is not a spell scroll - gems,
                  reagents and whatever else is in there.

                  A SPELL SCROLL IS TOLD BY ITS GRAPHIC, not its name: it
                  is called after its spell and nothing else here, so
                  "Gate Travel" and "Telekinesis" have no "scroll" in them
                  to find. SCROLL_ID_RANGES holds the blocks. A name that
                  ends in "scroll" or reads "scroll of something" is left
                  as well, and SCROLL_KEEP lists the ones taken anyway.

                  Every press SAYS WHAT IT LEFT, with the graphic beside
                  each name, so a wrong call can be pasted into
                  SCROLL_IDS or SCROLL_KEEP.
    Take all      pulls every row, scrolls included - and CLAIMS THE
                  GOLD on the way, by double-click, exactly as
                  "Gold + supplies" does. Gold is too heavy for a bag
                  here, so a
                  press that dragged it moved nothing and left the piles
                  sitting in the chest. MAX_PULL caps one press.

    A row's Take  the same: a gold row claims its piles, everything else
                  is dragged.
    Set trash     target the container to BIN things into. Remembered per
                  character beside the loot bag, and re-checked before it
                  is used.
    Trash gear    sends the leftover armour, clothing, weapons and shields
                  in the chest to that container - the stuff that is not
                  worth carrying home.

                  GEAR IS TOLD BY ITS TOOLTIP: a durability line, a
                  strength requirement, a weapon or shield marker -
                  GEAR_MARKERS, measured on this shard.

                  A KEEPER IS NEVER BINNED. Anything carrying a grade in
                  the Keep column - Blessed, Relic, Epic, Artifact and the
                  rest - is skipped and named, whatever else it is.
    Recount       re-reads the chest. The list is a snapshot, so press it
                  after looting elsewhere.

    TWO MODES, and the button on the sort line swaps them.

    Inventory     one line per kind of thing, stacks folded and totalled.
                  What a storage chest wants: "60,000 iron ingots", not
                  60,000 lines. This is the mode it has always had.
    Treasure      every weapon, armour, clothing and jewellery piece gets a
                  LINE OF ITS OWN, so each can be hovered, read and taken
                  by itself. Two kryss of the same graphic are not the same
                  item - one may be a relic - and a folded line can only
                  show one of them.

                  Everything else still folds in both modes. A treasure
                  chest would otherwise open as three hundred lines of
                  scroll.

    START_MODE is the one a run begins in.

    HOVER A ROW'S NAME and the item's own tooltip appears - every property
    line the server sent, which is where the grade in the Keep column was
    read from in the first place. It costs no extra reading: the tooltip was
    already fetched to name the row. TOOLTIP_ON_HOVER turns it off.

    Each of these stops early if you go overweight, and says what it moved
    and what it left. The window recounts itself afterwards.

Notes
-----
- READING is all it did before 2026-11-25, and all it does until you press
  one of the buttons above. Counting never moves anything.
- Opening a container the server has not sent yet takes a moment; that is
  CONTENTS_WAIT_MS, and a container that stays empty for that long is
  reported as empty rather than silently skipped.
- The rows are a snapshot. Anything moved out from under the script is
  skipped with a note rather than treated as a failure.
"""

import os
import re
import time


# Printed as the first line at startup. Bump it with every change that goes
# out, so the journal says which copy Razor actually loaded - Razor caches the
# loaded script even after the file on disk changes.
SCRIPT_VERSION = "2026-11-30.2-gump"


# =============================================================================
# CONFIG
# =============================================================================

# How deep to follow bags inside bags. 1 is "the container you targeted and
# nothing else"; a pack of pouches needs 2 or more.
#
# A container is only entered when it is NOT itself worth counting as an item
# on its own - see COUNT_CONTAINERS.
RECURSE_INTO_BAGS = True
MAX_DEPTH = 5

# List the bags themselves as lines too, as well as counting what is in them.
# Off by default: a line saying "a bag x12" is noise when the point is what is
# inside them. Turn it on to audit the bags.
COUNT_CONTAINERS = False

# ms to wait for the server to send a container's contents after opening it.
CONTENTS_WAIT_MS = 2500

# ms to wait for an item's tooltip, which is where the name comes from.
PROPS_WAIT_MS = 800

# ms between opening one sub-container and the next. The server will not be
# hurried, and a burst of opens gets some of them dropped.
OPEN_PAUSE_MS = 400

# -----------------------------------------------------------------------------
# MATERIALS
#
# Both tables are lifted from resource_order_runner.py, where they were
# confirmed against this shard's own order book. Keyed BY GRAPHIC as well as
# hue on purpose: a robe dyed 0x0973 is not "Dull Copper", and a flat
# hue-to-name map would call it that.
#
# Hue 0x0000 is deliberately absent from both. It is the default - plain iron,
# regular boards - and carries no material line either, so there is nothing to
# add to the name.
INGOT_HUES = {
    0x0973: "Dull Copper",
    0x0966: "Shadow",
    0x096D: "Copper",
    0x0972: "Bronze",
    0x08A5: "Gold",
    0x0979: "Agapite",
    0x089F: "Verite",
    0x08AB: "Valorite",
    0x0057: "Mythril",        # this shard's own metal, in no ServUO table
}

WOOD_HUES = {
    0x07DA: "Oak",
    0x04A7: "Ash",
    0x04A8: "Yew",
    0x04A9: "Heartwood",
    0x04AA: "Bloodwood",
    0x047F: "Frostwood",
    0x0AAC: "Magewood",       # this shard's own woods, as above
    0x078C: "Darkwood",
}

# graphic -> the hue table that applies to it.
MATERIAL_HUES = {
    0x1BF2: INGOT_HUES,       # ingots
    0x1BD7: WOOD_HUES,        # boards
    0x1BDD: WOOD_HUES,        # logs
}

# Short tooltip lines that look like a material and are not. "Blessed" and
# "Exceptional" are one alphabetic word, exactly like "Mythril", so the shape
# rules alone cannot tell them apart - only knowing them can.
NOT_MATERIALS = set([
    "blessed", "cursed", "insured", "exceptional", "newbie", "antique",
    "brittle", "unwieldy", "prized", "artifact", "quest item", "no-trade",
])

# WHAT AN ITEM IS WORTH, AND HOW LOUDLY TO SAY SO.
#
# The power of a generated item is written on A TOOLTIP LINE OF ITS OWN -
# UOGuide's page on the Random Magic Item Generation System puts it plainly,
# "item generated by this system have an additional line denoting its power"
# - so all of this is matched against the tooltip and never against the name.
#
# THREE BANDS, because "carries a grade" and "is worth keeping" stopped being
# the same question once the bottom of the ladder was named too:
#
#   "prize"  shouted about. Counted in the window's own header, listed by
#            itself in the journal, drawn in HUE_PRIZE, and sorted to the top
#            of the first page - a relic on page 4 of a sixty-line chest is
#            not what anybody means by "listed".
#   "keep"   green, and NEVER binned by Trash gear.
#   "note"   named in the Keep column so the line says what it is, drawn in
#            HUE_TRASH, and binned like the junk it is. A Minor Magic Item is
#            still worth telling apart from a plain kryss, and still trash.
#
# Matched as WHOLE WORDS, anywhere on the tooltip and in any case, so a line
# reading "Epic Artifact" and one reading "an epic artifact" both land.
GRADE_BANDS = (
    # -- PRIZES. Exactly the things that are worth stopping for. -----------
    #
    # The shard's relic tiers, spelled as its own wiki spells them: the title
    # tag is "Relic", prefixed "Quality " at medium and "Superior " at high.
    # THE BARE WORD HAS TO BE MATCHED TOO, and not only as a fallback: a
    # talisman relic is named "Old Duelist Relic", carries no relic flag at
    # all, and would be missed by anything keyed on the flag or the prefixes.
    ("Superior Relic", "prize"),
    ("Quality Relic", "prize"),
    ("Relic", "prize"),
    # The shard's epic tags. The wiki says epic gear "shares the relic flag
    # but is produced by a separate generator and uses a different title
    # tag", and never says what that tag is; these are the ones seen in game.
    # The bare word is last so a named epic reports its own name.
    ("Demonic Epic", "prize"),
    ("Nefarious Epic", "prize"),
    ("Sinister Epic", "prize"),
    ("Epic Artifact", "prize"),
    ("Epic", "prize"),
    # The robes.
    ("Treasure Hunter", "prize"),
    # The top of the standard ladder.
    ("Legendary Artifact", "prize"),
    ("Legendary", "prize"),

    # -- KEEPERS. Not trash, not worth interrupting a dig for. -------------
    ("Major Artifact", "keep"),
    ("Greater Artifact", "keep"),
    ("Lesser Artifact", "keep"),
    ("Minor Artifact", "keep"),
    ("Artifact", "keep"),
    ("Blessed", "keep"),

    # -- WORTH NAMING, NOT WORTH KEEPING. ----------------------------------
    # The bottom four rungs of the standard ladder. These are the "alot of
    # trash items": the column says which rung so a line can be dismissed at
    # a glance instead of hovered, and the colour still says trash.
    ("Major Magic Item", "note"),
    ("Greater Magic Item", "note"),
    ("Lesser Magic Item", "note"),
    ("Minor Magic Item", "note"),
    ("Magic Item", "note"),
)

# A PRIZE THAT IS A NUMBER, NOT A WORD.
#
# One clothing piece on this shard carries 500% Spell Damage Increase. No tag
# marks it - the property value IS the thing - and it may well be wearing a
# "Minor Magic Item" line, so a word test alone would file it as trash.
#
# MEASURED: the "Priest Shroud", ItemID 0x7816, hue 0x0787. Its tooltip is
# "Spell Damage Increase 500%" on a line of its own, and carries "Blessed"
# three lines above it - a KEEPER word, which is why the value rule has to
# run ahead of the non-prize bands and not after them. The whole tooltip is
# in tests/test_inventory_display.py as PRIEST_SHROUD. NEITHER THE GRAPHIC
# NOR THE NAME IS PART OF THE TEST: the number is, so another piece with
# the same property is caught without being listed here.
#
# (property name, the floor, what the column calls it)
#
# THE FLOOR IS SET WELL UNDER 500 ON PURPOSE. The standard generator's Spell
# Damage Increase tops out around 15%, so anything in three figures is
# already a shard item of its own, and a floor of exactly 500 would walk
# straight past a 400% one.
VALUE_PRIZES = (
    ("Spell Damage Increase", 100, "Spell Damage"),
)

_BAND_RANK = {"prize": 0, "keep": 1, "note": 2}

GRADE_BAND = dict((grade, band) for grade, band in GRADE_BANDS)
GRADE_BAND.update((label, "prize") for _name, _floor, label in VALUE_PRIZES)

# THE SEARCH ORDER IS DERIVED, NOT WRITTEN DOWN.
#
# It used to be the order of the list, held in place by a comment saying
# "longest first" and by nobody ever breaking it. One grade typed into the
# wrong row of that list and every legendary in the chest would have reported
# as a plain artifact. Sorted by band and then by length, the rule is
# structural instead: the most important band answers first, and within a
# band the most specific phrase wins, whatever order the table is written in.
GRADE_SEARCH = tuple(sorted(
    [grade for grade, _band in GRADE_BANDS],
    key=lambda grade: (_BAND_RANK.get(GRADE_BAND.get(grade), 9),
                       -len(grade), grade.lower())))

PRIZE_GRADES = tuple(g for g in GRADE_SEARCH if GRADE_BAND.get(g) == "prize")
OTHER_GRADES = tuple(g for g in GRADE_SEARCH if GRADE_BAND.get(g) != "prize")

# Everything a row may carry that is not junk, prizes included - what the bin
# refuses to throw away.
KEEP_GRADES = tuple(g for g in GRADE_SEARCH
                    if GRADE_BAND.get(g) in ("prize", "keep"))

# A GRADE IS NOT A MATERIAL. "Relic" is one alphabetic word, which is exactly
# the shape material_from_tooltip() looks for, so without this a relic kryss
# would read "Relic a kryss" and carry its grade in two places at once.
NOT_MATERIALS.update(grade.lower() for grade, _band in GRADE_BANDS)
NOT_MATERIALS.update(label.lower() for _n, _f, label in VALUE_PRIZES)

# Colour the rows by grade at all. Off draws every row in HUE_ROW, the way it
# was before, and leaves the Keep column in place.
COLOUR_BY_GRADE = True

# Sort every prize to the top of the first page, ahead of both sort orders.
# Off leaves the order alone and relies on the colour and the header alone.
PRIZES_FIRST = True

# THE TWO MODES. START_MODE is the one a run begins in; the button on the
# sort line swaps them and recounts, because the rows are BUILT differently
# and there is no way to re-fold them after the fact.
#
#   inventory  one line per kind of thing, folded and totalled.
#   treasure   one line per PIECE OF KIT - weapon, armour, clothing,
#              jewellery - and everything else folded as before.
START_MODE = "inventory"
MODES = ("inventory", "treasure")


# -----------------------------------------------------------------------------
# CORPSES
#
# A CORPSE IS A CONTAINER, so everything past the counting already works on
# one with no changes at all: the bands and the Keep column, the hover text,
# every Take button, Trash gear, the gold claim. What a corpse needs is a way
# to be FOUND - after a fight there are six of them underfoot and targeting
# each one in turn is the whole of the slow part.

# How far a corpse may be and still be opened. The server will not open one
# out of reach, so looking further than this only turns up corpses that then
# refuse to answer.
CORPSE_RANGE = 3

# A corpse is told by the client's own IsCorpse flag FIRST and by graphic
# second - the same belt-and-braces as SCROLL_IDS, and for the same reason:
# a shard that does not set the flag would leave the button silently finding
# nothing at all, with no way to tell that from an empty floor.
CORPSE_IDS = frozenset([0x2006])

# The mode a corpse is counted in. A monster corpse drops INDIVIDUAL pieces
# of kit, every one of which wants a line of its own for exactly the reason a
# treasure chest does - so targeting or stepping to a corpse switches to
# treasure mode. "" leaves whatever mode you are in alone.
CORPSE_MODE = "treasure"

# Open the nearest corpse at startup instead of asking you to target one.
# OFF by default, so starting the script on a chest behaves as it always has;
# on, it is one keypress from a finished fight to a counted corpse.
START_ON_CORPSE = False

# JEWELLERY, BY GRAPHIC. It carries no durability line and no strength
# requirement, so GEAR_MARKERS cannot see it - and must not, because
# GEAR_MARKERS is what the Trash button bins by and a ring is not something
# to throw away.
#
# Two blocks of six, gold and silver: necklace, bracelet, earrings,
# necklace, beads, ring. SETUP: if a piece of jewellery does not get its own
# line in treasure mode, hover it in game, read the graphic off the Item
# Inspector and paste it into JEWELRY_IDS below.
JEWELRY_ID_RANGES = (
    (0x1085, 0x108A, "gold"),
    (0x1F05, 0x1F0A, "silver"),
)

# Single graphics on top of the ranges, same as SCROLL_IDS.
JEWELRY_IDS = frozenset([])

# HOVER A ROW'S NAME TO SEE ITS PROPERTIES. The lines are the ones already
# read to name the row, so showing them costs nothing to gather.
TOOLTIP_ON_HOVER = True

# ...but it is not free to SEND. Every tooltip is text inside the gump's
# layout string and there are ROWS_PER_PAGE of them on screen at once, so
# both ends are capped: lines first, then the whole thing.
# MEASURED, not picked: a magic item on this shard carries about a dozen
# property lines, and its name makes thirteen. At 16 and 500 the whole of
# one fits with room to spare - the longest of a sampled fourteen came to
# 301 characters - and a full page of them is still under 5k of layout.
TOOLTIP_MAX_LINES = 16
TOOLTIP_MAX_CHARS = 500

# CHARACTERS THE GUMP LAYOUT USES ITSELF, which cannot appear inside a
# tooltip's text: @ closes a cliloc argument, { } and | separate layout
# entries, and ~ opens a placeholder. Any of them ends the tooltip early or
# breaks the packet outright, and the text here is whatever the SERVER chose
# to put on an item - not something this script gets to vet.
TOOLTIP_UNSAFE = "@|~{}"

# WHAT "Trash gear" SENDS AWAY: armour, clothing, weapons and shields - the
# equipment left in a chest once the worthwhile things are out of it.
#
# READ OFF THE TOOLTIP, and these markers are MEASURED ON THIS SHARD, not
# guessed: they are RuneCraftAndStore.py's own, taken from real items on
# 2026-09-11 and in use there since.
#
#   durability             every durable weapon, armour and shield carries
#                          it. It is what separates a packed shield from a
#                          fishing pole, which share a layer and a name
#                          shape and nothing else.
#   strength requirement   armour and clothing. Cloth is 10, leather 20,
#                          chain 60 - the number is not read, only the line.
#   the weapon lines       a weapon says so outright.
#   last parry chance      a shield, including one with no "shield" in its
#                          name - the owner found that counterexample.
#
# MATCHED AS A SUBSTRING OF A TOOLTIP LINE, lower-cased, so "Strength
# Requirement 20" and "strength requirement: 20" both land.
GEAR_MARKERS = (
    "durability",
    "strength requirement",
    "weapon damage",
    "weapon speed",
    "one-handed weapon",
    "two-handed weapon",
    "last parry chance",
)

# Show "(hue 0x08AB)" on a line whose material could not be named any other
# way. Without it two rows of the same graphic read identically and the only
# difference is the icon colour.
SHOW_UNKNOWN_HUE = True

# -----------------------------------------------------------------------------
# THE WINDOW

# An arbitrary unique tag, the same ASCII convention the other custom gumps in
# this project use: "INVD".
GUMP_ID = 0x494E5644

GUMP_X = 200
GUMP_Y = 150

ROWS_PER_PAGE = 14
ROW_HEIGHT = 22

# Column positions inside the window, in pixels from its left edge.
#
# EVERYTHING IS MEASURED FROM GUMP_WIDTH, never written as a number that
# happens to fit. The first version placed the Close label at COL_STACKS +
# 112 = 542 in a 520-wide window, so it hung off the right-hand edge; a test
# now walks every drawn element and fails if any of it lands outside.
# 760, not the 600 it was: the Keep column has to come from somewhere, and
# taking it out of the name column would have cropped "Valorite plate chest"
# down to nothing. Every position below is measured from this, so the one
# number is the only thing that changed.
GUMP_WIDTH = 760
COL_ICON = 20
COL_NAME = 56
COL_TOTAL = GUMP_WIDTH - 220      # 540
COL_STACKS = GUMP_WIDTH - 150     # 610

# The per-row Take button lives right of the Stacks column. Measured from the
# right edge like everything else here, so the test that walks every drawn
# element and fails on anything past GUMP_WIDTH keeps its meaning.
COL_TAKE = GUMP_WIDTH - 56        # 544

# Roughly how wide a character of gump label text is. Only used to keep
# things from overlapping, so it is a slight over-estimate on purpose.
CHAR_WIDTH = 9

# THE KEEP COLUMN, sized for the longest grade there is. Derived from the
# grades themselves, so adding a longer one widens the column instead of
# cropping it - and it sits left of Total, which pins the name column's width
# to whatever is left.
GRADE_CHARS = max([len(text) for text in
                   [grade for grade, _band in GRADE_BANDS]
                   + [label for _n, _f, label in VALUE_PRIZES]] or [1])
GRADE_WIDTH = GRADE_CHARS * CHAR_WIDTH
COL_GRADE = COL_TOTAL - GRADE_WIDTH - 10
NAME_WIDTH = COL_GRADE - COL_NAME - 10

# A standard gump button is this wide, and its label sits just past it.
BUTTON_WIDTH = 31
LABEL_GAP = 5

# THE ART THE WINDOW IS DRAWN OUT OF, named rather than typed at each call.
#
# BG_ART is the panel. BG_MARGIN is how far inside it the dimming starts:
# AddAlphaRegion over the WHOLE gump darkens the background art's own border
# along with the page, which is what made the frame look washed out. Inset
# by the frame's width and the border stays solid while the rows still sit
# on something dark. 10 is what Mystic Llama's Gump Studio uses for the
# classic 9200 frame. SETUP: if a pale ring shows inside the border, this is
# bigger than the frame - drop it a few pixels; 0 puts back the old
# everything-dimmed look.
BG_ART = 30546
BG_MARGIN = 10

# The thin rule under the column headings and above the footer.
RULE_ART = 9304
RULE_THICKNESS = 1

# BUTTON ART COMES IN THREES, AND THE MIDDLE ONE IS NOT THE PRESSED FRAME.
#
# A classic set runs `n` normal, `n+1` released/checked, `n+2` pressed.
# Recount and Prev were drawn as (4011, 4012) and (4014, 4015) - the CHECKED
# frame in the pressed slot - so they showed a checkmark state on click
# instead of depressing. Nothing in game says so out loud; it was found by
# reading Mystic Llama's Gump Studio, which catalogues the families and
# whose own chrome draws (4014, 4016) and (4017, 4019).
#
# THE PRESSED FRAME IS DERIVED, NOT TYPED. Written out, the table would be
# eight pairs with two of them wrong and no way to see which; worked out
# from the rule, a pair cannot disagree with itself. test_inventory_display
# then checks every button the window actually draws against it, so a ninth
# button added later cannot reintroduce this.
def pressed_art(normal):
    """The pressed frame of a classic three-art button set."""
    return int(normal) + 2


def art_pair(normal):
    """(normal, pressed) for one set."""
    return (int(normal), pressed_art(normal))


ART_GO = art_pair(4005)         # round right arrow - Take, Next, Sort,
                                # Mode, Next corpse, every looting press
ART_REFRESH = art_pair(4011)    # circling arrows - Recount
ART_PREV = art_pair(4014)       # round left arrow - Prev
ART_CLOSE = art_pair(4017)      # the X - Close

BUTTON_ARTS = (ART_GO, ART_REFRESH, ART_PREV, ART_CLOSE)

# Gap between one button's label and the next button on the same line.
BUTTON_SPACING = 16

# THE VERTICAL LAYOUT, and the reason the bottom of the window used to hang
# off the bottom of its own background. The height was a sum of constants
# written when the footer had one line fewer than it has now, so the looting
# row was drawn below the panel it was supposed to sit in.
#
# window_height() works the height out from footer_top() and FOOTER_PITCH -
# the same two things draw() uses to decide where to put that row - so a
# footer line added later cannot be forgotten in the height again.
ROW_TOP = 92            # y of the first item row
LABEL_HEIGHT = 20       # how tall a line of gump label text is
FOOTER_PITCH = 26       # from one footer line to the next
BOTTOM_MARGIN = 12      # panel left under the last line

# Draw each item's own graphic beside its name. Costs nothing and makes a long
# list far quicker to read.
SHOW_ITEM_ICONS = True

# "total" (most of a thing first) or "name" (alphabetical).
SORT_BY = "total"

# ms to wait for a button press before giving up and closing the window. The
# script holds the window open and redraws it, so this is how long it will sit
# waiting for you.
BUTTON_WAIT_MS = 120000

# -----------------------------------------------------------------------------
# TAKING THINGS OUT
#
# Off turns the looting half off completely: no Set bag, no Take buttons, and
# the window is the read-only counter it was before 2026-11-25.
MOVE_ENABLED = True

# ms between drags. The server drops some of a burst, and a dropped drag looks
# exactly like an item that was not there - so this is deliberately generous.
MOVE_PAUSE_MS = 700

# ms after double-clicking a gold pile.
CLAIM_PAUSE_MS = 600

# The most stacks one press of a button will move. A treasure chest is not
# large, but "Take all" on something that is would otherwise run for minutes
# with no way to stop it but closing Razor.
MAX_PULL = 200

# -----------------------------------------------------------------------------
# THE FINAL TRASH RUN
#
# The last press of a dig: every stack still in the container into the bin,
# WHATEVER IT IS. No gear test, no grade spared, no prize protected - this is
# the one button in the window that ignores every other rule in it, because
# by the time it is pressed what is left is what you have decided not to
# keep.
#
# ONE ATTEMPT PER ITEM AND NEVER A SECOND. A "Trash - Keep Britannia Clean"
# barrel takes only what has a clean-up value and leaves the rest exactly
# where it was. A second drag cannot change that answer, so a retry is pure
# delay - and a loop that retries until the container is empty never ends.
# What would not go is named afterwards and left alone.

# A cap on one press, so a runaway cannot drag for an hour. Higher than
# MAX_PULL because this is meant to clear a whole chest in one go.
TRASH_ALL_MAX = 300

# LEAVE THE GOLD. "Whatever it is" means no grade is spared - it was never
# meant to include the gold, which is claimed by double-click here rather
# than dragged, and which a barrel either refuses (a wasted drag per pile)
# or, far worse, accepts. Set this False to bin the piles too; either way
# the press says what it left.
TRASH_ALL_SKIP_GOLD = True

# ARM THE BUTTON WHEN IT WOULD DESTROY SOMETHING GRADED: the first press
# says what it is about to throw away and the second one does it. It is only
# ever in the way when a keeper or a prize is sitting in the container, which
# is the one case in this whole window worth being in the way for - and the
# only press here that cannot be undone. False goes on the first press every
# time.
TRASH_ALL_ARM_ON_PRIZE = True

# Stop a pull when the pack is this close to full, in stones. Dragging past
# your limit drops things on the floor, which during a treasure hunt means
# losing them to whatever is still attacking.
WEIGHT_MARGIN = 20

# Gold is CLAIMED BY DOUBLE-CLICKING the pile, not dragged - that is how this
# shard pays it in. 0x0EED is the gold pile graphic.
GOLD_ID = 0x0EED

# Remember the chosen bag, so the next run starts where this one left off.
# Off makes it ask every time.
REMEMBER_BAG = True

# Where that is kept. Misc.CurrentScriptDirectory() answers the Razor SCRIPTS
# ROOT, not the folder this copy sits in, so one file serves every copy - and
# every line in it is keyed on the CHARACTER, because a bag serial means
# nothing on anyone else.
BAG_FILE = "InventoryDisplay.bag.txt"

# What "Reagents" takes: the thirteen from the owner's 2026-11-25 screenshot,
# eight magery and five necromancy. Spelling varies by shard and by who is
# writing it down, so the common variants are all here - a name that is not
# in this set is simply not taken, which is the safe way round.
#
# Matched like GEM_NAMES: THE WHOLE NAME, singular or plural, apostrophes
# normalised away.
REAGENT_NAMES = frozenset([
    # magery
    "black pearl", "blood moss", "bloodmoss", "garlic", "ginseng",
    "mandrake root", "mandrake", "nightshade", "spiders silk",
    "spider silk", "sulfurous ash", "sulphurous ash",
    # necromancy
    "batwing", "bat wing", "daemon blood", "demon blood", "grave dust",
    "nox crystal", "pig iron",
])

# What "Gems" takes. MATCHED AGAINST THE WHOLE NAME, singular or plural, so
# "fire ruby" is a gem and "ruby ring" is not - a substring test would empty
# your jewellery into the bag.
#
# The first nine are the plain gems; the rest are the ones that turn up in
# treasure on this shard - all four in the owner's own 2026-11-23 screenshot
# (Fire Ruby, Perfect Emerald, White Pearl, Brilliant Amber) are here.
GEM_NAMES = frozenset([
    "amber", "amethyst", "citrine", "diamond", "emerald", "ruby",
    "sapphire", "star sapphire", "tourmaline",
    "blue diamond", "brilliant amber", "dark sapphire", "ecru citrine",
    "fire ruby", "perfect emerald", "turquoise", "white pearl",
])

# -----------------------------------------------------------------------------
# WHAT ELSE THE GEMS BUTTON TAKES
#
# Rough stone and essence are crafting and imbuing stock rather than gems,
# and they are wanted on the same press - there is no sense in a button each
# for two things that always come out together.

# ROUGH STONE. Graphic 0x1726, hue 0x0000, measured off the shard. It comes
# in every stack size there is, 1 to 60,000, and the name carries the count
# in front of it - which plain_name() has already taken off by the time this
# is asked. It stays SINGULAR at every size ("60000 Rough Stone"), so the
# name is matched as it is written and singular() is left to do the rest.
#
# A FULL STACK WEIGHS 60,000 STONES. Nothing here can change that: the press
# will stop on the weight guard and say so, which is the honest answer.
ROUGH_STONE_IDS = frozenset([0x1726])
ROUGH_STONE_NAMES = frozenset(["rough stone"])

# ESSENCE. ONE GRAPHIC IN MANY HUES - 0x571C, with Essence Of Order at hue
# 0x0481 - so the hue can be no part of the test, and the graphic alone
# cannot say which essence it is (it does not need to: they are all wanted).
#
# THE NAME IS MATCHED AS A PREFIX, which is the only test here that is not a
# whole name. Every other one matches the whole thing so that "ruby ring" is
# not a ruby - but the essences are an OPEN set, always "Essence Of
# <something>", and a list cannot hold a something that has not been seen
# yet. The prefix catches a twelfth essence on the day it appears.
ESSENCE_IDS = frozenset([0x571C])
ESSENCE_PREFIX = "essence of"

# The eleven this shard uses, from the owner's own key. THESE ARE NOT THE
# TEST - the prefix above is, and adding them to it would be a branch no
# mutation could kill. They are here so the prefix can be proven against
# real names, and so the list is written down somewhere.
ESSENCE_NAMES = frozenset([
    "essence of achievement", "essence of balance", "essence of control",
    "essence of diligence", "essence of direction", "essence of feeling",
    "essence of order", "essence of passion", "essence of persistence",
    "essence of precision", "essence of singularity",
])

# WHAT "All but scrolls" LEAVES BEHIND. A treasure chest on this shard is
# mostly spell scrolls, and they are what fills a pack before the gems are
# reached.
#
# THE GRAPHIC IS THE TEST, BECAUSE THE NAME IS NO USE. A spell scroll here is
# called after its spell and nothing else - "Gate Travel", "Poison Field",
# "Telekinesis", "Summon Creature". None of those has the word "scroll" in it
# anywhere, which is why the button used to take the whole chest.
#
# MAGERY is the 64 spells in casting order, Clumsy (0x1F2D) through Summon
# Water Elemental (0x1F6C). Checked against four the shard actually handed
# over: Telekinesis 0x1F41, Poison Field 0x1F53, Summon Creature 0x1F54 and
# Gate Travel 0x1F60 - spells 21, 39, 40 and 52 of that run, exactly.
#
# NECROMANCY is the 17-spell block that follows the same pattern.
#
# SETUP - if a press leaves something it should take, or takes a scroll it
# should leave: every press LISTS WHAT IT LEFT with the graphic beside the
# name ("Gate Travel 0x1F60"). Read it off the journal and either paste the
# graphic into SCROLL_IDS below, or put its whole name in SCROLL_KEEP. Other
# schools (spellweaving, mysticism) are not listed here because none were
# seen; one press in a chest holding them tells you their graphics.
SCROLL_ID_RANGES = (
    (0x1F2D, 0x1F6C, "magery"),
    (0x2260, 0x2270, "necromancy"),
)

# Single graphics on top of the ranges, for whatever a press reports that the
# blocks above do not cover. 0x1F60-style literals, comma separated.
SCROLL_IDS = frozenset([])

# How many of the left-behind rows one press names before it stops counting.
SCROLL_REPORT_MAX = 8

# THE SECOND NET, for anything the server does call a scroll. A name is a
# scroll when its LAST WORD is one of these, or when one of them is followed
# by "of" - so "magic arrow scroll" and "a scroll of recall" both stay, while
# a "scroll case", which is a container and not a scroll, matches neither and
# is taken with everything else.
SCROLL_WORDS = frozenset(["scroll", "scrolls"])

# ...except these, which OVERRIDE BOTH TESTS - the graphic as well as the
# name. They end in "scroll" but are not spell scrolls: blank scrolls are
# inscription stock and worth carrying out. Matched whole, like every other
# list here, so this is also where a power scroll's name goes if you would
# rather the button dragged those out too.
SCROLL_KEEP = frozenset(["blank scroll"])

# -----------------------------------------------------------------------------
# HUES

HUE_INFO = 68
HUE_GOOD = 68
HUE_WARN = 33
HUE_BAD = 33
HUE_TITLE = 1153
HUE_ROW = 1153

# GREEN FOR A KEEPER, RED FOR THE REST - the whole point of the window once a
# chest is mostly trash. The same two hues the log lines use.
HUE_KEEP = 68
HUE_TRASH = 33

# A THIRD COLOUR FOR THE THINGS WORTH STOPPING FOR. Green is already most of
# a good chest, so a relic drawn green is a relic hidden among keepers; this
# is the one hue in the window that means "look at this line now".
HUE_PRIZE = 53

# The largest a single stack can be on this shard. NOT a cap on anything this
# script reports - it is why the totals are summed across stacks in the first
# place, and it is shown in the footer so a total above it does not look wrong.
MAX_STACK = 60000

# Button ids.
#
# 0 IS NOT OURS TO USE: the client reports 0 for a window dismissed with the
# right mouse button, and Gumps.GetGumpData also reports 0 for a window that
# never got an answer at all. A Close button numbered 0 could not be told
# from either, so it has an id of its own and both are handled.
BTN_DISMISSED = 0
BTN_PREV = 1
BTN_NEXT = 2
BTN_REFRESH = 3
BTN_SORT = 4
BTN_CLOSE = 5
BTN_SETBAG = 6
BTN_PULLALL = 9
BTN_NOSCROLLS = 11
BTN_SETTRASH = 12
BTN_TRASH = 14
BTN_MODE = 15
BTN_CORPSE = 16
BTN_TRASHALL = 17
BTN_HAUL = 18

# 7, 8, 10 and 13 WERE Gems, Gold, Reagents and Scrolls, which are one
# button now. THEY ARE NOT REUSED: a window left open from an older run
# still sends the id it was drawn with, and a reused id would quietly make
# that press do something else entirely. The gaps are the cheapest possible
# way to make a stale press do nothing.

# The row buttons are numbered from here, one per row ON THE PAGE - so the
# first row of page 2 is BTN_ROW_BASE again, not BTN_ROW_BASE + 14. The press
# is read against the page that was on screen, which is the page still in
# `page` when the answer comes back.
#
# 100 leaves room for ninety more fixed buttons before they could ever collide.
BTN_ROW_BASE = 100

# THE LOOTING ROW, in the order it is drawn, and WRAPPED ONTO AS MANY LINES
# AS IT TAKES. Five of these fitted across a 600-wide window and the sixth
# did not; drawn as one line regardless, it hung off the right-hand edge.
# pack_buttons() lays them out instead, so one more button added here costs a
# line of window and nothing else.
LOOT_BUTTONS = (
    (BTN_SETBAG, "Set bag"),
    (BTN_SETTRASH, "Set trash"),
    (BTN_HAUL, "Gold + supplies"),
    (BTN_NOSCROLLS, "All but scrolls"),
    (BTN_PULLALL, "Take all"),
    (BTN_TRASH, "Trash gear"),
    (BTN_TRASHALL, "Final trash run"),
)


# =============================================================================
# HELPERS
# =============================================================================

def log(text, hue=HUE_INFO):
    Misc.SendMessage("[Inventory] %s" % text, hue)


def commas(number):
    """1234567 -> "1,234,567". Long totals are unreadable without this."""
    try:
        return "{:,}".format(int(number))
    except Exception:
        return str(number)


# A leading count on a tooltip line: "60000 iron ingots", "1,250 arrows".
_LEADING_COUNT = re.compile(r"^\s*\d[\d,]*\s+")


def strip_count(text):
    return _LEADING_COUNT.sub("", (text or "").strip()).strip()


def material_from_tooltip(lines):
    """A material named on its own tooltip line, or None.

    Confirmed shape (Item Inspector, 2026-08-18): a Mythril ingot stack reads
    "<amount> ingots" on line 1 and "Mythril" on line 3. Plain iron has no
    such line.

    A HEURISTIC, and bounded like one. Every clause below earns its place:

      * one or two words - "an ancient and storied relic" is prose
      * every word purely alphabetic - which is what rules out property
        lines: "Weight:" and "12" both fail it, so "Weight: 12 Stones" and
        "Charges 3" never get this far
      * not in NOT_MATERIALS - "Blessed" is one alphabetic word and passes
        everything above, so the only way to know it is not a metal is to
        know it is not a metal
    """
    for line in (lines or [])[1:]:
        text = (line or "").strip()
        if not text:
            continue
        words = text.split()
        if not 1 <= len(words) <= 2:
            continue
        if not all(word.isalpha() for word in words):
            continue
        if text.lower() in NOT_MATERIALS:
            continue
        return text
    return None


def material_from_hue(item_id, hue):
    """A material from the hue table for this graphic, or None."""
    table = MATERIAL_HUES.get(item_id)
    if not table:
        return None
    return table.get(hue)


# Set the first time AddTooltip refuses, so the warning is said once a run
# and not once a row.
_said_no_tooltips = [False]

# WHICH MODE IS ON. A dict rather than a bare name so the button can change
# it from inside the loop, the same way BAG and TRASH are held.
_mode = {"now": START_MODE}


def mode_now():
    """The mode in force. A START_MODE that is not one of MODES reads as the
    first - a typo in the config must not make the window undrawable."""
    return _mode["now"] if _mode["now"] in MODES else MODES[0]


def treasure_mode():
    return mode_now() == "treasure"


def set_mode(name):
    """Switch modes. Returns the mode actually in force afterwards."""
    if name in MODES:
        _mode["now"] = name
    return mode_now()


def other_mode():
    """The one the button would switch to."""
    return MODES[1] if mode_now() == MODES[0] else MODES[0]


def tooltip_safe(text):
    """One tooltip line with the layout's own separators taken out.

    A NEWLINE GOES TOO, and is the reason this is not optional: the gump
    layout is a single line, so a newline inside it does not shorten the
    tooltip, it corrupts the packet. str.split() with no argument eats every
    kind of whitespace, which is what collapses them here.
    """
    out = str(text or "")
    for bad in TOOLTIP_UNSAFE:
        out = out.replace(bad, " ")
    return " ".join(out.split())


def tooltip_for(row):
    """The hover text for one row - the item's own tooltip, as sent.

    THE LARGEST STACK'S, the same rule the name follows. A line is a sum
    over stacks that may not be identical, so when it folds more than one
    the tooltip says so rather than quietly speaking for all of them.
    """
    if not TOOLTIP_ON_HOVER:
        return ""
    lines = [tooltip_safe(line) for line in (row or {}).get("props") or []]
    lines = [line for line in lines if line]
    if not lines:
        return ""
    if len(lines) > TOOLTIP_MAX_LINES:
        left = len(lines) - TOOLTIP_MAX_LINES
        lines = lines[:TOOLTIP_MAX_LINES] + ["...and %d more line(s)" % left]
    try:
        stacks = int(row.get("stacks") or 1)
    except Exception:
        stacks = 1
    if stacks > 1:
        lines.append("(the largest of %d stacks on this line)" % stacks)
    text = "<br>".join(lines)
    if len(text) > TOOLTIP_MAX_CHARS:
        text = text[:max(1, TOOLTIP_MAX_CHARS - 3)] + "..."
    return text


def jewelry_graphic(item_id):
    """Is this graphic a ring, bracelet, earring, necklace or set of beads?

    BY GRAPHIC, because jewellery's tooltip carries none of the markers that
    identify the rest of the kit - no durability, no strength requirement.
    """
    try:
        item_id = int(item_id or 0)
    except Exception:
        return False
    if not item_id:
        return False
    if item_id in JEWELRY_IDS:
        return True
    return any(first <= item_id <= last
               for first, last, _metal in JEWELRY_ID_RANGES)


def piece_of_kit(item_id, lines):
    """Is this a single piece to be examined on its own - a weapon, armour,
    clothing or jewellery - rather than one of a heap of identical things?

    WIDER THAN is_gear_tooltip ON PURPOSE. That one answers "may this be
    thrown away", and jewellery is not in it. This one answers "would two of
    these be different items", and jewellery certainly is.
    """
    return is_gear_tooltip(lines) or jewelry_graphic(item_id)


def is_gear_tooltip(lines):
    """Is this tooltip an armour, clothing, weapon or shield tooltip?

    A SUBSTRING TEST ON PURPOSE, unlike the grades: these markers are
    property LABELS, always followed by their value ("Durability 255 / 255"),
    so a whole-word test on the marker alone would have to know the shape of
    every value as well.
    """
    low = [str(line or "").lower() for line in (lines or [])]
    return any(marker in line for line in low for marker in GEAR_MARKERS)


def grade_named(text, grade):
    """Is `grade` named in `text` as a whole phrase?

    WHOLE WORDS, so "Blessed" is found in "Blessed Insured" and nothing is
    found in a word that merely contains one - "an epicurean feast" is not an
    epic, and "blessedness" is not Blessed.
    """
    return bool(re.search(r"\b%s\b" % re.escape(grade), text, re.I))


def value_prize(lines):
    """(label, value) for the first absurd property value here, or ("", 0).

    A VALUE, NOT A WORD: the 500% spell damage piece announces itself only by
    how big its number is, so there is nothing to match on but the number.
    """
    for raw in (lines or []):
        line = str(raw or "")
        low = line.lower()
        for name, floor, label in VALUE_PRIZES:
            at = low.find(str(name).lower())
            if at < 0:
                continue
            # THE NUMBER AFTER THE NAME, not the first number on the line.
            # A tooltip puts one property on a line and the value after its
            # name; reading the line as a whole would let a weight or a
            # resist that happened to share the line answer for it. If there
            # is nothing after the name, what is in front of it will do -
            # better a reversed line read than a prize walked past.
            rest = line[at + len(str(name)):]
            found = (re.search(r"(\d+)", rest)
                     or re.search(r"(\d+)", line[:at]))
            if not found:
                continue
            try:
                value = int(found.group(1))
            except Exception:
                continue
            if value >= int(floor):
                return label, value
    return "", 0


def grade_and_value(lines):
    """(grade, value) - the most important thing this tooltip says about
    itself, and the number behind it when the grade came from one.

    PRIZE WORDS, THEN THE VALUE RULE, THEN EVERYTHING ELSE. The value rule
    sits inside the prize band rather than after the whole list on purpose:
    the 500% piece may well be wearing a "Minor Magic Item" line, and a note
    word answering first would file the best thing in the chest as trash.

    The lines are joined with a separator rather than run together, so a
    phrase cannot be assembled across the join from two lines that each hold
    half of it.
    """
    text = " | ".join((line or "") for line in (lines or []))
    for grade in PRIZE_GRADES:
        if grade_named(text, grade):
            return grade, 0
    label, value = value_prize(lines)
    if label:
        return label, value
    for grade in OTHER_GRADES:
        if grade_named(text, grade):
            return grade, 0
    return "", 0


def grade_of(lines):
    """The grade alone, for everything that does not care about the number."""
    return grade_and_value(lines)[0]


def band_of(grade):
    """"prize", "keep", "note" - or "" for a grade this build does not know."""
    return GRADE_BAND.get(str(grade or ""), "")


def describe(item):
    """(name, material, lines) for one item - material may be None.

    THE TOOLTIP ITSELF COMES BACK, not each thing read from it. The grade and
    the gear test are both pure functions of these lines, and there will be
    more; handing back the lines means the next one costs a call at the
    caller rather than another value on this signature.

    ONE TOOLTIP READ per item, whatever is asked of it afterwards - a second
    WaitForProps would double what a big chest costs for nothing.
    """
    lines = []
    try:
        Items.WaitForProps(item, PROPS_WAIT_MS)
        lines = list(Items.GetPropStringList(item) or [])
    except Exception:
        lines = []

    name = ""
    for line in lines:
        name = strip_count(line)
        if name:
            break
    if not name:
        try:
            name = strip_count(item.Name or "")
        except Exception:
            name = ""
    if not name:
        try:
            name = "unknown (0x%04X)" % int(item.ItemID)
        except Exception:
            name = "unknown"

    try:
        item_id, hue = int(item.ItemID), int(item.Hue)
    except Exception:
        item_id, hue = 0, 0

    material = material_from_tooltip(lines) or material_from_hue(item_id, hue)
    return name, material, lines


def label_for(name, material, hue):
    """What the row actually says.

    A material already present in the name is not said twice - some shards do
    put it in line 1, and "Valorite valorite ingots" helps nobody.
    """
    if material and material.lower() not in (name or "").lower():
        return "%s %s" % (material, name)
    if material:
        return name
    if SHOW_UNKNOWN_HUE and hue:
        # Nothing could name it, so at least make the row distinguishable
        # from the one above it.
        return "%s (hue 0x%04X)" % (name, hue)
    return name


def item_name(item):
    """What to call this item, read from its tooltip.

    Item.Name is blank for a great many items, so the tooltip's first line is
    the only reliable display name. The leading count is stripped because it
    belongs to one stack and the line being built is the total of all of them.
    """
    try:
        Items.WaitForProps(item, PROPS_WAIT_MS)
        for line in Items.GetPropStringList(item) or []:
            name = strip_count(line)
            if name:
                return name
    except Exception:
        pass
    try:
        name = (item.Name or "").strip()
        if name:
            return strip_count(name)
    except Exception:
        pass
    try:
        return "unknown (0x%04X)" % int(item.ItemID)
    except Exception:
        return "unknown"


def amount_of(item):
    """How many this stack holds. Anything unreadable counts as one."""
    try:
        return max(1, int(item.Amount or 1))
    except Exception:
        return 1


def is_container(item):
    try:
        if bool(item.IsContainer):
            return True
    except Exception:
        pass
    # A CORPSE IS A CONTAINER WHATEVER THE FLAG SAYS. If IsContainer came
    # back false for one, ask_for_container() would refuse a targeted corpse
    # outright with "that is not a container" - and refusing the corpse is
    # the one thing this must not do.
    return is_corpse(item)


def is_corpse(item):
    """A corpse, by the client's flag first and by graphic second."""
    try:
        if bool(item.IsCorpse):
            return True
    except Exception:
        pass
    try:
        return int(item.ItemID) in CORPSE_IDS
    except Exception:
        return False


def lootable(item):
    """False only when the client says so outright.

    A WARNING AND NEVER A REFUSAL. Looting rights on a freeshard are the
    server's business and this flag is only the client's guess at them; a
    wrong False that stopped the script would be far worse than opening a
    corpse the server then declines to send.
    """
    try:
        return bool(item.IsLootable)
    except Exception:
        return True


def corpse_item_count(item):
    """What the CLIENT thinks is in this corpse, or -1 if it will not say."""
    try:
        return int(item.CorpseNumberItems)
    except Exception:
        return -1


def distance_to(item):
    """Tiles away, or a big number when the client will not say.

    SORTED ON, NEVER FILTERED ON. The filter's RangeMax has already done the
    filtering, so a client that will not answer this can push a corpse to the
    back of the queue but can never hide one that is lying right there.
    """
    try:
        return int(Player.DistanceTo(item))
    except Exception:
        return 999


def find_corpses(within=None):
    """Every corpse on the ground within reach, nearest first.

    THE FILTER IS NOT ASKED FOR CORPSES. Items.Filter has an IsCorpse field
    of its own, and setting it would throw away the graphic fallback above:
    on a shard that does not set the flag the filter would answer nothing and
    there would be no second chance. Within a few tiles the unfiltered ground
    is a handful of items, so it is cheaper to ask for all of it and sort it
    out here than to lose half the detection.
    """
    within = CORPSE_RANGE if within is None else int(within)
    try:
        f = Items.Filter()
        f.Enabled = True
        f.OnGround = 1
        f.RangeMax = float(within)
        found = list(Items.ApplyFilter(f) or [])
    except Exception as err:
        log("Could not look for corpses (%r)." % (err,), HUE_WARN)
        return []
    corpses = [item for item in found if is_corpse(item)]
    corpses.sort(key=distance_to)
    return corpses


# The corpses this run has already put on screen, so Next corpse moves past
# them instead of handing back the nearest one for ever.
_seen_corpses = set()


def corpse_queue():
    """The corpses in reach this run has not shown yet, nearest first."""
    return [c for c in find_corpses() if serial_of(c) not in _seen_corpses]


def mark_corpse_seen(item):
    serial = serial_of(item)
    if serial:
        _seen_corpses.add(serial)
    return item


def next_corpse():
    """(corpse, note) - the next one to show, and anything worth saying.

    WHEN EVERY CORPSE IN REACH HAS BEEN SHOWN it starts the round again
    rather than going quiet: a corpse you looked at and walked away from is
    one you may want back, and a button that does nothing with four corpses
    underfoot reads as broken rather than as finished.
    """
    waiting = corpse_queue()
    if waiting:
        return mark_corpse_seen(waiting[0]), ""
    here = find_corpses()
    if not here:
        return None, "No corpse within %d tile(s)." % CORPSE_RANGE
    _seen_corpses.clear()
    return mark_corpse_seen(here[0]), (
        "All %d corpse(s) in reach have been shown - starting again."
        % len(here))


def announce_corpses():
    """Say how many corpses are underfoot, so the button is known to be worth
    pressing - and so a run that finds none says so, rather than leaving you
    pressing a button that looks broken."""
    here = find_corpses()
    if here:
        log("%d corpse(s) within %d tile(s) - press Next corpse."
            % (len(here), CORPSE_RANGE), HUE_INFO)
    return here


def check_corpse_count(container, stats):
    """Warn when the client's own item count disagrees with ours.

    A CORPSE STREAMS ITS CONTENTS, so a count taken a moment too early is
    short without anything going wrong on the way - the one failure this
    window could otherwise report as a confident, wrong answer.

    COMPARED AGAINST THE STACK COUNT, NOT THE ITEM TOTAL. CorpseNumberItems
    counts item OBJECTS; stats["items"] is the sum of their amounts, so one
    pile of 900 gold is 900 there and 1 here. Comparing against that would
    have fired this warning on nearly every corpse in the game, and a
    warning that always fires is worse than none at all.

    ONLY WHEN THERE WERE NO BAGS INSIDE, for the same reason the other way
    round: CorpseNumberItems counts what is directly in the corpse and this
    walk counts into bags as well, so a corpse holding a pack would disagree
    every time.
    """
    if not is_corpse(container) or stats.get("bags"):
        return True
    said = corpse_item_count(container)
    if said < 0 or said == stats.get("stacks"):
        return True
    log("The corpse says it holds %d item(s) and %d were counted - its "
        "contents may still be arriving. Press Recount."
        % (said, stats.get("stacks")), HUE_WARN)
    return False


def open_container(item):
    """Open it and wait for the contents. True if the server answered.

    A container whose contents never arrive is reported, not skipped quietly:
    an empty-looking bag that was simply never sent is the one result that
    would make the whole count wrong without saying so.
    """
    try:
        Items.UseItem(item)
    except Exception as err:
        log("Could not open 0x%X: %r" % (serial_of(item), err), HUE_WARN)
        return False
    try:
        return bool(Items.WaitForContents(item, CONTENTS_WAIT_MS))
    except Exception:
        return False


def serial_of(thing):
    try:
        return int(thing.Serial)
    except Exception:
        return 0


def contents_of(item):
    """The items directly inside this one."""
    try:
        return list(item.Contains or [])
    except Exception:
        return []


# =============================================================================
# COUNTING
# =============================================================================

def walk(container, depth, seen, rows, stats):
    """Add everything in `container` to `rows`, recursing into bags.

    `rows` is keyed on (ItemID, Hue) - see the module docstring for why that
    and not the name.

    `seen` holds serials already visited, so a bag that somehow contains
    itself, or two containers that reference one another, cannot spin here.
    """
    for item in contents_of(container):
        serial = serial_of(item)
        if serial and serial in seen:
            continue
        if serial:
            seen.add(serial)

        nested = is_container(item)
        if not nested or COUNT_CONTAINERS:
            add_row(rows, item)
            stats["items"] += amount_of(item)
            stats["stacks"] += 1

        if nested and RECURSE_INTO_BAGS and depth < MAX_DEPTH:
            stats["bags"] += 1
            if open_container(item):
                sleep_ms(OPEN_PAUSE_MS)
                walk(item, depth + 1, seen, rows, stats)
            else:
                stats["unread"] += 1
                log("%s would not open - what is inside it is NOT counted."
                    % item_name(item), HUE_WARN)


def add_row(rows, item):
    """Fold one stack into its line.

    THE GRADE IS PART OF THE KEY. A relic kryss and a plain kryss share both
    graphic and hue, so on graphic and hue alone they fold into one line and
    whichever was read second vanishes - with the line claiming the grade of
    whichever was read first. That is the one thing this window must not do.

    It costs a tooltip read before the key is known, which is why describe()
    is called up here rather than only on the first stack of a line.
    """
    name, material, lines = describe(item)
    grade, grade_value = grade_and_value(lines)
    gear = is_gear_tooltip(lines)
    try:
        item_id, hue = int(item.ItemID), int(item.Hue)
    except Exception:
        item_id, hue = 0, 0
    piece = piece_of_kit(item_id, lines)
    amount = amount_of(item)

    # TREASURE MODE KEYS A PIECE ON ITS SERIAL, so no two of them can ever
    # fold together however alike they look. Everything else keys the way it
    # always has, in both modes - a chest of three hundred scrolls is not
    # improved by three hundred lines.
    if treasure_mode() and piece:
        key = ("piece", serial_of(item))
    else:
        key = (item_id, hue, grade, grade_value)

    row = rows.get(key)
    if row is None:
        rows[key] = {"name": label_for(name, material, hue),
                     "total": amount, "stacks": 1, "item_id": item_id,
                     "hue": hue, "grade": grade, "gear": gear,
                     # THE NUMBER BEHIND A VALUE GRADE. 500 here means the
                     # grade was won by how big the property was, not by any
                     # word, and the journal says so.
                     "grade_value": grade_value,
                     "piece": piece, "biggest": amount,
                     # THE TOOLTIP ITSELF, for the hover text. Already in
                     # hand - describe() read it to name this row - so
                     # keeping it costs a reference, not a lookup.
                     "props": list(lines),
                     # EVERY STACK BEHIND THE LINE. The line is a sum over
                     # stacks that may sit in different bags, so taking it
                     # means taking all of them - and a row that only knew
                     # its total could not say which.
                     "serials": [serial_of(item)]}
        return
    row["total"] += amount
    row["stacks"] += 1
    row["serials"].append(serial_of(item))
    # The name is taken from the BIGGEST stack. A stack of one reads "iron
    # ingot" and a stack of many reads "iron ingots"; the line is a total, so
    # the plural is the right one to show.
    if amount > row["biggest"]:
        row["biggest"] = amount
        row["name"] = label_for(name, material, hue)
        # The hover text follows the name: both speak for the biggest stack,
        # and a row whose name came from one stack and whose properties came
        # from another would be worse than either.
        row["props"] = list(lines)


def count_container(container):
    """(rows, stats) for everything in `container`."""
    rows = {}
    stats = {"items": 0, "stacks": 0, "bags": 0, "unread": 0}
    walk(container, 1, set([serial_of(container)]), rows, stats)
    return rows, stats


def prize_rank(row):
    """0 for a prize, 1 for everything else - the sort key that comes before
    whichever sort you picked.

    ONLY TWO BANDS HERE, not three. Making the sort follow the whole ladder
    would mean "sort by total" no longer sorted by total, which is not what
    the button says; pushing the prizes up is the whole of what is needed,
    because the colour already finds the keepers once they are on screen.
    """
    if not PRIZES_FIRST:
        return 0
    return 0 if is_prize(row) else 1


def sort_rows(rows, how=None):
    """The lines in display order, prizes first."""
    if how is None:
        how = SORT_BY
    out = list(rows.values())
    if how == "name":
        out.sort(key=lambda r: (prize_rank(r), r["name"].lower(), -r["total"]))
    else:
        out.sort(key=lambda r: (prize_rank(r), -r["total"], r["name"].lower()))
    return out


def page_count(rows):
    """How many pages those lines need. Always at least one."""
    per = max(1, ROWS_PER_PAGE)
    return max(1, (len(rows) + per - 1) // per)


def page_slice(rows, page):
    """The lines on `page`, counting from 0."""
    per = max(1, ROWS_PER_PAGE)
    start = max(0, page) * per
    return rows[start:start + per]


# =============================================================================
# TAKING THINGS OUT
# =============================================================================

# Where things go. Empty until "Set bag" is pressed, and every mover checks it.
BAG = {"serial": 0, "name": ""}

# WHERE JUNK GOES. A second container, chosen and remembered exactly like the
# bag - the owner's is a "Trash - Keep Britannia Clean" barrel carried in the
# backpack. Targeted rather than configured, because a serial written into a
# script is a serial that will one day belong to something else.
TRASH = {"serial": 0, "name": ""}


def slot_item(slot):
    """A chosen container as a live item, or None if it is gone or unset."""
    if not slot["serial"]:
        return None
    try:
        return Items.FindBySerial(int(slot["serial"]))
    except Exception:
        return None


def slot_ready(slot, what, button):
    """True when there is somewhere to put things. Says why when there is not."""
    if not MOVE_ENABLED:
        log("Moving is switched off (MOVE_ENABLED).", HUE_WARN)
        return False
    if not slot["serial"]:
        log("No %s chosen yet - press %s and target one." % (what, button),
            HUE_WARN)
        return False
    if slot_item(slot) is None:
        log("%s is not somewhere this client can see any more - press %s "
            "again." % (slot["name"] or "That %s" % what, button), HUE_BAD)
        return False
    return True


def bag_item():
    """The chosen bag as a live item, or None if it is gone or never set."""
    return slot_item(BAG)


def bag_ready():
    return slot_ready(BAG, "bag", "Set bag")


def trash_item():
    return slot_item(TRASH)


def trash_ready():
    return slot_ready(TRASH, "trash container", "Set trash")


def bag_file_path():
    """Full path of the remembered-bag file, or "" when it cannot be placed."""
    if not REMEMBER_BAG or not BAG_FILE:
        return ""
    try:
        base = Misc.CurrentScriptDirectory() or ""
    except Exception:
        base = ""
    if not base:
        return ""
    return os.path.join(base, BAG_FILE)


def my_key():
    """This character, as the file writes it."""
    try:
        return "0x%X" % int(Player.Serial)
    except Exception:
        return "0x0"


def read_bag_file():
    """[(key, bag serial, bag name, trash serial, trash name)], one per
    character, this one included.

    THE TWO EXTRA FIELDS ARE OPTIONAL. A file written before the trash
    container existed has three columns and reads back with empty trash
    fields, rather than being thrown away and costing someone their bag.
    """
    path = bag_file_path()
    if not path:
        return []
    out = []
    try:
        with open(path, "r") as handle:
            for line in handle:
                if line.startswith("#"):
                    continue
                parts = [p.strip() for p in line.rstrip("\n").split("\t")]
                parts += [""] * (5 - len(parts))
                if len(parts) >= 2 and parts[0]:
                    out.append(tuple(parts[:5]))
    except Exception:
        pass
    return out


def save_bag():
    """Write this character's containers down, leaving everyone else's alone.

    BOTH ARE WRITTEN TOGETHER, because they share a line. Setting the trash
    container must not drop the bag off the end of it, and the other way
    round.
    """
    path = bag_file_path()
    if not path:
        return False
    mine = my_key()
    others = [row for row in read_bag_file() if row[0] != mine]
    try:
        with open(path, "w") as handle:
            handle.write("# InventoryDisplay - the bag each character loots "
                         "into, and the container it bins into. One line per "
                         "character.\n")
            handle.write("# <character serial>\t<bag serial>\t<bag name>"
                         "\t<trash serial>\t<trash name>\n")
            for row in others:
                handle.write("%s\n" % "\t".join(row))
            if BAG["serial"] or TRASH["serial"]:
                handle.write("%s\t%s\t%s\t%s\t%s\n"
                             % (mine,
                                "0x%X" % int(BAG["serial"])
                                if BAG["serial"] else "",
                                BAG["name"],
                                "0x%X" % int(TRASH["serial"])
                                if TRASH["serial"] else "",
                                TRASH["name"]))
        return True
    except Exception as err:
        log("Could not remember the containers (%r) - they will be asked for "
            "again next run." % (err,), HUE_WARN)
        return False


def load_slot(slot, which, what, button, verb):
    """Pick up where the last run left off. True when a usable one came back.

    THE REMEMBERED SERIAL IS RE-CHECKED, never trusted: the server reuses
    serials over time, and dropping a chest of loot into whatever inherited
    this one would be a bad way to find that out.
    """
    if not REMEMBER_BAG:
        return False
    mine = my_key()
    row = next((r for r in read_bag_file() if r[0] == mine), None)
    if row is None or not row[which]:
        return False
    try:
        serial = int(row[which], 16)
    except Exception:
        return False
    item = Items.FindBySerial(serial)
    if item is None:
        log("Last run's %s (%s) is not in range - press %s when you have it."
            % (what, row[which + 1] or "0x%X" % serial, button), HUE_WARN)
        return False
    if not is_container(item):
        log("Last run's %s is not a container any more - press %s."
            % (what, button), HUE_WARN)
        return False
    slot["serial"] = serial
    slot["name"] = item_name(item)
    log("%s %s, as last time." % (verb, slot["name"]), HUE_GOOD)
    return True


def load_bag():
    return load_slot(BAG, 1, "bag", "Set bag", "Loot goes into")


def load_trash():
    return load_slot(TRASH, 3, "trash container", "Set trash",
                     "Junk goes into")


def ask_for_slot(slot, what, prompt, verb):
    """Target a container. True when one was chosen."""
    log("Target the %s." % what, HUE_GOOD)
    try:
        serial = Target.PromptTarget(prompt, HUE_GOOD)
    except Exception as err:
        log("Targeting failed: %r" % (err,), HUE_BAD)
        return False
    if not serial or int(serial) <= 0:
        log("Nothing targeted - the %s is unchanged." % what, HUE_WARN)
        return False
    item = Items.FindBySerial(int(serial))
    if item is None:
        log("0x%X is not an item this client knows about." % int(serial),
            HUE_BAD)
        return False
    if not is_container(item):
        # Said plainly. Dropping a chest's worth of loot onto a sword would
        # scatter it on the floor.
        log("%s is not a container - pick a container."
            % item_name(item), HUE_BAD)
        return False
    # THE OTHER SLOT MUST NOT BE THIS ONE. Binning into the bag you are
    # looting into would put the whole chest in one place and call half of
    # it thrown away.
    other = TRASH if slot is BAG else BAG
    if other["serial"] and int(serial) == int(other["serial"]):
        log("That is already the other one (%s) - pick a different container."
            % other["name"], HUE_BAD)
        return False
    changed = int(serial) != int(slot["serial"] or 0)
    slot["serial"] = int(serial)
    slot["name"] = item_name(item)
    log("%s %s%s." % (verb, slot["name"], "" if changed else " (unchanged)"),
        HUE_GOOD)
    save_bag()
    return True


def ask_for_bag():
    return ask_for_slot(BAG, "bag to put things INTO",
                        "Select the bag to loot into", "Loot goes into")


def ask_for_trash():
    return ask_for_slot(TRASH, "container to BIN things into",
                        "Select the container to bin into", "Junk goes into")


def overweight():
    """True when another drag risks dropping things on the floor."""
    try:
        return int(Player.Weight) >= int(Player.MaxWeight) - WEIGHT_MARGIN
    except Exception:
        # A client that will not say is not a reason to refuse to work.
        return False


def move_stack(serial, bag):
    """One stack into `bag`. True when the drag was sent.

    THE AMOUNT IS EXPLICIT. Scripts in this repo pass both 0 and -1 for "all
    of it" and the generated API reference documents neither, so the real
    number is sent instead - it cannot be read two ways.
    """
    item = Items.FindBySerial(int(serial))
    if item is None:
        return False            # moved out from under us; not a failure
    try:
        Items.Move(item, bag, amount_of(item))
    except Exception as err:
        log("Could not move %s: %r" % (item_name(item), err), HUE_BAD)
        return False
    sleep_ms(MOVE_PAUSE_MS)
    return True


def take_rows(wanted, what, into=None):
    """Move every stack of every row in `wanted`. (stacks moved, rows touched).

    `into` is BAG unless a slot is named - TRASH is the other one. The weight
    and MAX_PULL guards apply either way: binning is still dragging, and a
    chest emptied into a barrel in your pack weighs exactly as much on the
    way there.
    """
    slot = BAG if into is None else into
    if slot is TRASH:
        if not trash_ready():
            return 0, 0
    elif not bag_ready():
        return 0, 0
    bag = slot_item(slot)
    moved = rows_done = 0
    stopped = ""
    for row in wanted:
        # NO ROW-LEVEL CHECKS. They were here as well and were dead: the two
        # inside the stack loop below run before every single drag, which is
        # strictly more often, so nothing could ever reach a row having
        # passed one pair and failed the other.
        before = moved
        for serial in list(row.get("serials") or []):
            if moved >= MAX_PULL:
                stopped = "MAX_PULL is %d" % MAX_PULL
                break
            if overweight():
                stopped = "you are too close to your weight limit"
                break
            if move_stack(serial, bag):
                moved += 1
        if moved > before:
            rows_done += 1
        if stopped:
            break
    if not moved:
        log("%s: nothing moved%s."
            % (what, " - %s" % stopped if stopped else ""), HUE_WARN)
    else:
        log("%s: %d stack(s) of %d thing(s) into %s%s."
            % (what, moved, rows_done, slot["name"],
               " - stopped, %s" % stopped if stopped else ""),
            HUE_WARN if stopped else HUE_GOOD)
    return moved, rows_done


# Set by a first press that would destroy something graded, and cleared by
# the second one - or by ANY other press, which is what the warning promises.
_trash_armed = [False]


def disarm_trash_all():
    """Call off an armed final run. Any other press does this."""
    was = _trash_armed[0]
    _trash_armed[0] = False
    return was


def trash_all_armed(rows):
    """Is the final run allowed to go on this press?

    ARMED ONLY WHEN IT WOULD DESTROY SOMETHING GRADED. With nothing graded
    in the container it goes on the first press, which is the case this
    button is actually for; with a keeper or a prize in there the first
    press names what it is about to throw away and the second one does it.
    """
    if not TRASH_ALL_ARM_ON_PRIZE:
        return True
    at_risk = keeper_rows(rows)
    if not at_risk:
        return True
    if _trash_armed[0]:
        _trash_armed[0] = False
        return True
    _trash_armed[0] = True
    log("Final trash run would DESTROY %d graded line(s): %s"
        % (len(at_risk), id_report(at_risk)), HUE_BAD)
    log("Press Final trash run again to go ahead, or any other button to "
        "call it off.", HUE_WARN)
    return False


def trash_all_serials(rows):
    """(serials to try, gold stacks left alone) for a final run."""
    serials, skipped = [], 0
    for row in rows:
        own = [int(s) for s in (row.get("serials") or []) if s]
        if TRASH_ALL_SKIP_GOLD and is_gold(row):
            skipped += len(own)
            continue
        serials.extend(own)
    return serials, skipped


def trash_everything(container, rows):
    """Every stack in `rows` into the bin, one attempt each.

    (serials tried, rows that refused).

    NOTHING IS FILTERED OUT but the gold, and that only because
    TRASH_ALL_SKIP_GOLD says so. The grade is not consulted; arming is the
    guard, and it has already had its say by the time this is called.

    WHAT IS STILL THERE AFTERWARDS REFUSED. There is no answer from the
    server to read - the barrel takes what it takes - so the only honest way
    to know what went is to look again.
    """
    # NO MOVE_ENABLED CHECK HERE, AND NO None CHECK ON THE BIN.
    # trash_ready() -> slot_ready() does both, and says the same sentences
    # about both, so a pair up here could never be reached - the same dead
    # pair take_rows() grew and had taken out again. The None check was
    # worse than merely dead: it was what caught the mutation that deleted
    # trash_ready(), so a dead line was hiding a live one.
    if not trash_ready():
        return [], []
    bin_ = trash_item()

    serials, skipped = trash_all_serials(rows)
    if not serials:
        log("Final trash run: nothing in there to bin.", HUE_WARN)
        if skipped:
            log("  %d gold pile(s) left alone - TRASH_ALL_SKIP_GOLD."
                % skipped, HUE_INFO)
        return [], []

    # SAID BEFORE IT STARTS. One attempt each at MOVE_PAUSE_MS apiece is
    # minutes on a full chest, and a window that goes quiet for three of
    # them looks hung rather than busy.
    going = min(len(serials), TRASH_ALL_MAX)
    log("Final trash run: %d stack(s), one attempt each - about %d second(s)."
        % (going, (going * MOVE_PAUSE_MS) // 1000), HUE_INFO)

    tried, stopped = [], ""
    for serial in serials:
        if len(tried) >= TRASH_ALL_MAX:
            stopped = "TRASH_ALL_MAX is %d" % TRASH_ALL_MAX
            break
        # COUNTED AS TRIED BEFORE THE DRAG, not after it. A drag that throws
        # is still this item's one attempt; counting only successes would
        # let a failing item be picked up again by a later pass.
        tried.append(int(serial))
        move_stack(serial, bin_)

    open_container(container)
    after, _stats = count_container(container)
    asked = set(tried)
    left = set()
    for row in after.values():
        for serial in row.get("serials") or []:
            left.add(int(serial))
    refused = [row for row in after.values()
               if any(int(s) in asked for s in (row.get("serials") or []))]
    gone = len([s for s in tried if s not in left])

    log("Final trash run: %d of %d stack(s) binned into %s%s."
        % (gone, len(tried), TRASH["name"],
           " - stopped, %s" % stopped if stopped else ""),
        HUE_GOOD if gone and not refused else HUE_WARN)
    if refused:
        log("  %d line(s) would not trash - no Clean Up Britannia value. "
            "Still in there, and NOT tried again: %s"
            % (len(refused), id_report(refused)), HUE_WARN)
    if skipped:
        log("  %d gold pile(s) left alone - set TRASH_ALL_SKIP_GOLD = False "
            "to bin those too." % skipped, HUE_INFO)
    return tried, refused


def singular(word):
    """"rubies" -> "ruby", "pearls" -> "pearl". Left alone when it does not end
    in one of the two endings that matter here."""
    low = (word or "").strip().lower()
    if low.endswith("ies") and len(low) > 3:
        return low[:-3] + "y"
    if low.endswith("s") and not low.endswith("ss"):
        return low[:-1]
    return low


def plain_name(row):
    """A row's name, reduced to something a word list can be matched against.

    APOSTROPHES GO. "spiders' silk" is written "spider's silk", "spiders silk"
    and with a typographic apostrophe depending on who is spelling it, and a
    list that has to carry all four spellings of everything is a list that
    will miss the fifth.
    """
    name = (row.get("name") or "").strip().lower()
    # label_for() may append "(hue 0x....)" to a material it could not name;
    # that is not part of what the thing is called.
    name = re.sub(r"\s*\(hue 0x[0-9a-f]+\)\s*$", "", name)
    name = name.replace("\u2019", "").replace("'", "")
    return re.sub(r"\s+", " ", name).strip()


def named_in(row, names):
    """Is this row one of `names`? THE WHOLE NAME IS MATCHED, so "ruby ring"
    is not a ruby and "mandrake root box" is not a mandrake root."""
    name = plain_name(row)
    return name in names or singular(name) in names


def graphic_in(row, ids):
    """Is this row's graphic one of `ids`?

    Shared by every test that cannot go by name, so a row with no graphic at
    all, or one the client sent as something that is not a number, answers
    no instead of raising in the middle of a press.
    """
    # NO `or {}` HERE. The except below already catches a row that is
    # None, or anything else without a .get, so a second guard in front of
    # it could never be reached. Other helpers in this file do carry it,
    # and are right to: they have no except.
    try:
        return int(row.get("item_id") or 0) in ids
    except Exception:
        return False


def is_gem(row):
    return named_in(row, GEM_NAMES)


def is_rough_stone(row):
    """Rough stone, by graphic OR by name.

    Either will do. The graphic is exact and the name survives the day the
    shard renumbers it - and neither can be hurt by the stack size, which
    runs from 1 to 60,000 and is stripped off the name before this is asked.
    """
    return (graphic_in(row, ROUGH_STONE_IDS)
            or named_in(row, ROUGH_STONE_NAMES))


def is_essence(row):
    """Any "Essence Of ...", by graphic OR by the name they all share.

    A PREFIX, NOT A WHOLE NAME, and the only one in this file. The essences
    are an open set - eleven of them today - so there is no list that can be
    relied on to hold the next one, and the two words in front are the whole
    of what they have in common.
    """
    if graphic_in(row, ESSENCE_IDS):
        return True
    return plain_name(row).startswith(ESSENCE_PREFIX + " ")


def is_gem_like(row):
    """What the Gems button pulls: gems, rough stone and essence.

    NOT FOLDED INTO is_gem(). That one answers "is this a gem", which the
    journal and the config comments both rely on staying true; this answers
    the different question of what one press takes.
    """
    return is_gem(row) or is_rough_stone(row) or is_essence(row)


def is_reagent(row):
    return named_in(row, REAGENT_NAMES)


def is_gold(row):
    """Gold is told by its GRAPHIC, not its name. "gold coins", "gold coin"
    and a pile the server never named are all 0x0EED."""
    try:
        return int(row.get("item_id") or 0) == GOLD_ID
    except Exception:
        return False


def scroll_graphic(row):
    """Is this row's GRAPHIC one of the spell-scroll blocks?

    THE RELIABLE TEST. A spell scroll is named after its spell and nothing
    else on this shard - "Gate Travel", "Telekinesis" - so there is no word
    in the name to find, and the name test said no to every one of them.
    """
    try:
        item_id = int(row.get("item_id") or 0)
    except Exception:
        return False
    if not item_id:
        return False                      # no graphic: nothing to go on
    if item_id in SCROLL_IDS:
        return True
    return any(first <= item_id <= last
               for first, last, _school in SCROLL_ID_RANGES)


def is_scroll(row):
    """A spell scroll, by its GRAPHIC first and its name second.

    The name test is the second net, for anything the server does call a
    scroll that is not one of the known graphics. It is not a substring
    test: a "scroll case" is a container, and a substring test would leave
    it in the chest along with everything inside it.
    """
    if named_in(row, SCROLL_KEEP):
        return False                      # overrides the graphic as well
    if scroll_graphic(row):
        return True
    name = plain_name(row)
    if not name:
        return False                      # unnamed: not known to be a scroll
    words = name.split()
    if words[-1] in SCROLL_WORDS:
        return True
    # "A scroll of recall" - the article in front of it is why a test on how
    # the name BEGINS is not enough; the word is looked for where it is.
    return any(word in SCROLL_WORDS and words[index + 1] == "of"
               for index, word in enumerate(words[:-1]))


def is_prize(row):
    """Is this one of the things worth stopping the dig for? A relic of any
    tier, an epic of any name, a Treasure Hunter robe, a legendary artifact,
    or the piece with 500% spell damage on it."""
    return band_of((row or {}).get("grade")) == "prize"


def is_keeper(row):
    """Is this row worth keeping - prize or keeper, but NOT a note?

    A GRADE IS NO LONGER ENOUGH. The bottom four rungs of the magic-item
    ladder carry a grade now so the column can name them, and they are
    exactly the trash the bin is for; asking "has a grade" here would make
    Trash gear refuse to bin a Minor Magic Item.
    """
    return band_of((row or {}).get("grade")) in ("prize", "keep")


def keeper_rows(rows):
    return [r for r in rows if is_keeper(r)]


def prize_rows(rows):
    return [r for r in rows if is_prize(r)]


def plain_keeper_rows(rows):
    """The keepers that are not prizes - so the journal can name the prizes
    by themselves and then the rest, without saying anything twice."""
    return [r for r in rows if is_keeper(r) and not is_prize(r)]


def grade_label(row):
    """"Spell Damage 500%" for the value rule, the grade itself otherwise.

    THE COLUMN SHOWS THE LABEL AND THIS SHOWS THE NUMBER. The column's width
    is derived from the labels, so a number in it would either crop or cost
    the name column nine pixels a digit for the rarest row in the window;
    the journal and the hover text have room for it and this is what they
    use.
    """
    row = row or {}
    grade = row.get("grade") or ""
    try:
        value = int(row.get("grade_value") or 0)
    except Exception:
        value = 0
    return "%s %d%%" % (grade, value) if value else grade


def prize_banner(rows):
    """"*** 2 PRIZE(S): Superior Relic, Demonic Epic ***", or "".

    THE GRADES ARE NAMED, NOT JUST COUNTED, and each one only once: "2
    PRIZE(S)" sends you hunting down the list, and the names tell you whether
    it is worth the hunt before you start.
    """
    prizes = prize_rows(rows or [])
    if not prizes:
        return ""
    seen = []
    for row in prizes:
        what = grade_label(row)
        if what and what not in seen:
            seen.append(what)
    return "*** %d PRIZE(S): %s ***" % (len(prizes), ", ".join(seen))


def is_piece(row):
    """A row that stands for ONE item, not a heap - what treasure mode
    splits out."""
    return bool((row or {}).get("piece"))


def is_gear(row):
    """Armour, clothing, a weapon or a shield - read from the tooltip when
    the row was built, so no second lookup is needed to press a button."""
    return bool((row or {}).get("gear"))


def junk_rows(rows):
    """What "Trash gear" sends away: gear that is NOT worth keeping.

    THE KEEPER TEST IS THE POINT OF THE WHOLE COLUMN. A relic breastplate is
    gear by every marker there is, and binning it is the one mistake this
    button could make that cannot be undone.
    """
    return [r for r in rows if is_gear(r) and not is_keeper(r)]


def kept_gear_rows(rows):
    """The gear this press is REFUSING to bin, so it can say so."""
    return [r for r in rows if is_gear(r) and is_keeper(r)]


def row_hue(row):
    """HUE_PRIZE for a prize, green for a keeper, red for the rest - or the
    old single hue when COLOUR_BY_GRADE is off.

    THE PRIZE IS TESTED FIRST. A prize is also a keeper, so asking the keeper
    question first would draw every relic the same green as a Blessed sash
    and lose the one distinction this change is for.
    """
    if not COLOUR_BY_GRADE:
        return HUE_ROW
    if is_prize(row):
        return HUE_PRIZE
    return HUE_KEEP if is_keeper(row) else HUE_TRASH


def haul_rows(rows):
    """Everything the one supply press DRAGS: gems, reagents and scrolls.

    THE GOLD IS NOT IN HERE, and not by omission. A pile is too heavy for a
    bag on this shard, so a drag on one moves nothing, counts as a row
    handled and leaves the gold sitting in the chest - the fault this window
    already had once. The press claims the gold by double-click first and
    then drags this.

    No gold test is needed to keep it out: gold is graphic 0x0EED, which is
    in none of the three sets below. The test that says so is in the suite,
    where it can fail, rather than here where it could not.
    """
    return [r for r in rows
            if is_gem_like(r) or is_reagent(r) or is_scroll(r)]


def gem_rows(rows):
    return [r for r in rows if is_gem_like(r)]


def reagent_rows(rows):
    return [r for r in rows if is_reagent(r)]


def scroll_rows(rows):
    """The rows "All but scrolls" walks past, so a press can say what it is
    leaving and you can see at a glance whether it got any of them wrong."""
    return [r for r in rows if is_scroll(r)]


def id_report(rows, cap=None):
    """"Gate Travel 0x1F60, Poison Field 0x1F53, and 4 more".

    THE GRAPHIC IS PRINTED BESIDE THE NAME on purpose: it is what the scroll
    test actually matched on, and it is what gets pasted into SCROLL_IDS when
    a press leaves something it should have taken.

    NOT ONLY FOR SCROLLS - the trash press names the graded gear it is
    refusing to bin with the same line, which is why it is not called
    scroll_report any more.
    """
    cap = SCROLL_REPORT_MAX if cap is None else int(cap)
    shown = list(rows)[:max(1, cap)]
    bits = []
    for row in shown:
        try:
            graphic = "0x%04X" % int(row.get("item_id") or 0)
        except Exception:
            graphic = "0x????"
        bits.append("%s %s" % (row.get("name") or "(unnamed)", graphic))
    if len(rows) > len(shown):
        bits.append("and %d more" % (len(rows) - len(shown)))
    return ", ".join(bits)


def dragged_rows(rows):
    """Every row that is moved BY DRAGGING, which gold is not.

    A pile is claimed with a double-click and never goes in the bag - on this
    shard it is too heavy to - so a row for it in a list that is about to be
    dragged is a drag that does nothing while the pile sits where it was.
    Both "Take all" and "All but scrolls" go through here.
    """
    return [r for r in rows if not is_gold(r)]


def loot_rows(rows):
    """Everything "All but scrolls" drags: not a scroll, and not gold."""
    return [r for r in dragged_rows(rows) if not is_scroll(r)]


def claim_gold_first(rows):
    """Claim the piles before any dragging starts, and say nothing when there
    are none to claim.

    FIRST, BECAUSE CLAIMING IS WEIGHTLESS. A pack stopped at its weight limit
    stops every drag below it, and it cannot stop a double-click - so the
    gold is in hand whatever else the press does or does not manage.
    """
    if not any(is_gold(row) for row in rows):
        return 0                          # no piles: claim_gold's "No gold
                                          # in it." would be noise here
    return claim_gold(rows)


def claim_gold(rows):
    """DOUBLE-CLICK every gold pile - that is how gold is claimed here, and it
    is why this one does not need a bag. Returns how many were clicked."""
    if not MOVE_ENABLED:
        log("Moving is switched off (MOVE_ENABLED).", HUE_WARN)
        return 0
    serials = []
    for row in rows:
        if is_gold(row):
            serials.extend(row.get("serials") or [])
    if not serials:
        log("No gold in it.", HUE_WARN)
        return 0
    clicked = 0
    for serial in serials:
        item = Items.FindBySerial(int(serial))
        if item is None:
            continue
        try:
            Items.UseItem(item)
        except Exception as err:
            log("Could not claim a gold pile: %r" % (err,), HUE_BAD)
            continue
        clicked += 1
        sleep_ms(CLAIM_PAUSE_MS)
    log("Claimed %d gold pile(s)." % clicked,
        HUE_GOOD if clicked else HUE_WARN)
    return clicked


# =============================================================================
# THE WINDOW
# =============================================================================

def sleep_ms(milliseconds):
    try:
        Misc.Pause(int(max(0, milliseconds)))
    except Exception:
        pass


def button_block(right_edge, label):
    """Where to put a button whose label should END at `right_edge`."""
    return int(right_edge - len(label) * CHAR_WIDTH - BUTTON_WIDTH - LABEL_GAP)


def button_width(caption):
    """How wide one button and its label are, together."""
    return BUTTON_WIDTH + LABEL_GAP + len(caption) * CHAR_WIDTH


def pack_buttons(buttons, left=None, right=None):
    """Lay buttons out left to right, WRAPPING when the next one would not
    fit. Returns a list of lines, each a list of (x, id, caption).

    This is the fix for the bottom of the window: the row was drawn as one
    line however long it got, so the sixth button and its label were off the
    right-hand edge and below the panel.
    """
    left = COL_ICON if left is None else int(left)
    right = (GUMP_WIDTH - COL_ICON) if right is None else int(right)
    lines, line, at = [], [], left
    for bid, caption in buttons:
        need = button_width(caption)
        if line and at + need > right:
            lines.append(line)
            line, at = [], left
        line.append((at, bid, caption))
        at += need + BUTTON_SPACING
    if line:
        lines.append(line)
    return lines


def loot_lines():
    """The looting row, wrapped - or nothing at all when moving is off."""
    return pack_buttons(LOOT_BUTTONS) if MOVE_ENABLED else []


def footer_top(shown_count):
    """y of the FIRST footer line: Close, Recount and the page number."""
    return int(ROW_TOP + ROW_HEIGHT * max(1, int(shown_count)) + 18)


def window_height(shown_count):
    """Tall enough for the last line the footer actually has.

    Worked out from footer_top() and FOOTER_PITCH, which is how draw() picks
    where to put those lines - so the two cannot disagree, which is exactly
    how the looting row came to be drawn outside the panel.
    """
    lines = 2 + len(loot_lines())          # nav, sort, then the looting rows
    last = footer_top(shown_count) + FOOTER_PITCH * (lines - 1)
    return int(last + LABEL_HEIGHT + BOTTOM_MARGIN)


def add_button(gd, x, y, art, bid):
    """One button, from a named (normal, pressed) pair.

    THE ARGUMENT ORDER LIVES HERE AND NOWHERE ELSE. AddButton takes the
    normal art, then the pressed art, then the id, then two numbers that are
    the same at every call site in this file; spelling that out nine times
    is nine chances to put the checked frame in the pressed slot, which is
    exactly what happened twice.
    """
    Gumps.AddButton(gd, x, y, art[0], art[1], bid, 1, 0)


def draw(rows, stats, page, how, title):
    """Send one page of the window."""
    shown = page_slice(rows, page)
    pages = page_count(rows)
    height = window_height(len(shown))

    gd = Gumps.CreateGump(movable=True)
    Gumps.AddPage(gd, 0)
    Gumps.AddBackground(gd, 0, 0, GUMP_WIDTH, height, BG_ART)
    # INSIDE THE FRAME, NOT OVER IT - see BG_MARGIN.
    Gumps.AddAlphaRegion(gd, BG_MARGIN, BG_MARGIN,
                         GUMP_WIDTH - BG_MARGIN * 2,
                         height - BG_MARGIN * 2)

    # The destination is in the TITLE, not tucked in a corner: every button
    # below moves things into it, and "which bag is this going to" must never
    # need looking for.
    heading = title
    if MOVE_ENABLED:
        heading = "%s  ->  %s   |   bin: %s" % (
            title, BAG["name"] or "no bag yet",
            TRASH["name"] or "not set")
    Gumps.AddLabelCropped(gd, COL_ICON, 14, GUMP_WIDTH - COL_ICON * 2, 20,
                          HUE_TITLE, heading)
    Gumps.AddLabel(gd, COL_ICON, 36, HUE_INFO,
                   "%s item(s) in %s stack(s), %s line(s) - %s mode"
                   % (commas(stats["items"]), commas(stats["stacks"]),
                      commas(len(rows)), mode_now()))

    # THE PRIZE COUNT WHERE THE EYE ALREADY IS. The journal says it too, but
    # the journal is read afterwards and this is read before the first Take.
    # Counted over the WHOLE chest and not the page, so page 1 can say that
    # there is something on page 4 - though PRIZES_FIRST means there is not.
    banner = prize_banner(rows)
    if banner:
        Gumps.AddLabelCropped(gd, COL_GRADE, 36,
                              GUMP_WIDTH - COL_GRADE - COL_ICON, 20,
                              HUE_PRIZE, banner)

    # Column headings, then a rule under them.
    Gumps.AddLabel(gd, COL_NAME, 62, HUE_INFO, "Item")
    Gumps.AddLabel(gd, COL_GRADE, 62, HUE_INFO, "Keep")
    Gumps.AddLabel(gd, COL_TOTAL, 62, HUE_INFO, "Total")
    Gumps.AddLabel(gd, COL_STACKS, 62, HUE_INFO, "Stacks")
    if MOVE_ENABLED:
        Gumps.AddLabel(gd, COL_TAKE, 62, HUE_INFO, "Take")
    Gumps.AddImageTiled(gd, COL_ICON, 82, GUMP_WIDTH - COL_ICON * 2,
                        RULE_THICKNESS, RULE_ART)

    y = ROW_TOP
    if not shown:
        Gumps.AddLabel(gd, COL_NAME, y, HUE_WARN, "Nothing in it.")
    for index, row in enumerate(shown):
        if MOVE_ENABLED:
            # Numbered by its place ON THIS PAGE. The loop reads the answer
            # against the page it drew, so row 0 is always the top line.
            add_button(gd, COL_TAKE, y - 2, ART_GO,
                       BTN_ROW_BASE + index)
        if SHOW_ITEM_ICONS:
            # The icon is drawn at its own hue so two metals do not look
            # alike. Hue 0 means "as the artwork is" and must not be sent as
            # a hue, or some clients draw it black.
            try:
                if row["hue"]:
                    Gumps.AddItem(gd, COL_ICON, y - 4, row["item_id"],
                                  row["hue"])
                else:
                    Gumps.AddItem(gd, COL_ICON, y - 4, row["item_id"])
            except Exception:
                pass
        # THE WHOLE LINE IS COLOURED, not just the grade: picking green
        # words out of a red list is the job, and a green grade beside a
        # grey name is harder to scan than a green line.
        hue = row_hue(row)
        Gumps.AddLabelCropped(gd, COL_NAME, y, NAME_WIDTH, 20,
                              hue, row["name"])
        # IMMEDIATELY AFTER THE NAME, because AddTooltip attaches to the
        # element added before it. Moved one line down and it would hang off
        # the grade instead, which is blank on most rows.
        tip = tooltip_for(row)
        if tip:
            try:
                Gumps.AddTooltip(gd, tip)
            except Exception as err:
                # SAID ONCE, NOT SWALLOWED. A client with no tooltip support
                # must still get its window - but a catch-all that says
                # nothing turns a wrong call into "your client cannot do
                # this", which is the kind of answer that is never chased.
                if not _said_no_tooltips[0]:
                    _said_no_tooltips[0] = True
                    log("This client would not take a hover tooltip (%r) - "
                        "the rest of the window is unaffected." % (err,),
                        HUE_WARN)
        if row.get("grade"):
            Gumps.AddLabelCropped(gd, COL_GRADE, y, GRADE_WIDTH, 20,
                                  hue, row["grade"])
        Gumps.AddLabel(gd, COL_TOTAL, y, hue, commas(row["total"]))
        Gumps.AddLabel(gd, COL_STACKS, y, hue, commas(row["stacks"]))
        y += ROW_HEIGHT

    # STRAIGHT TO WHERE THE FOOTER GOES, rather than adding gaps up as we
    # go: window_height() asks footer_top() the same question, so the panel
    # is tall enough for whatever is put here.
    y = footer_top(len(shown))
    Gumps.AddImageTiled(gd, COL_ICON, y - 8, GUMP_WIDTH - COL_ICON * 2,
                        RULE_THICKNESS, RULE_ART)

    # LAID OUT FROM THE RIGHT EDGE INWARDS. Close is placed so its label ends
    # on the margin, Recount is placed left of Close, and so on - so no label
    # can hang off the window the way the first version's did.
    close_at = button_block(GUMP_WIDTH - COL_ICON, "Close")
    recount_at = button_block(close_at - 12, "Recount")

    add_button(gd, close_at, y, ART_CLOSE, BTN_CLOSE)
    Gumps.AddLabel(gd, close_at + BUTTON_WIDTH + LABEL_GAP, y + 2, HUE_INFO,
                   "Close")
    add_button(gd, recount_at, y, ART_REFRESH, BTN_REFRESH)
    Gumps.AddLabel(gd, recount_at + BUTTON_WIDTH + LABEL_GAP, y + 2, HUE_INFO,
                   "Recount")

    # Prev / Next are only drawn when they would do something - a dead button
    # that looks live is worse than no button.
    if page > 0:
        add_button(gd, COL_ICON, y, ART_PREV, BTN_PREV)
        Gumps.AddLabel(gd, COL_ICON + BUTTON_WIDTH + LABEL_GAP, y + 2,
                       HUE_INFO, "Prev")
    if page < pages - 1:
        add_button(gd, COL_ICON + 90, y, ART_GO, BTN_NEXT)
        Gumps.AddLabel(gd, COL_ICON + 90 + BUTTON_WIDTH + LABEL_GAP, y + 2,
                       HUE_INFO, "Next")

    paging = "Page %d of %d" % (page + 1, pages)
    Gumps.AddLabel(gd, recount_at - 18 - len(paging) * CHAR_WIDTH, y + 2,
                   HUE_INFO, paging)

    # The sort button says what clicking it WILL do, not what the list is
    # already doing - a button labelled with the current state reads as a
    # thing that is already pressed.
    y += FOOTER_PITCH
    other = "name" if how != "name" else "total"
    sort_caption = "Sort by %s" % other
    add_button(gd, COL_ICON, y - 2, ART_GO, BTN_SORT)
    Gumps.AddLabel(gd, COL_ICON + BUTTON_WIDTH + LABEL_GAP, y, HUE_INFO,
                   sort_caption)

    # LABELLED WITH WHAT IT WILL DO, like the sort button beside it, and
    # placed from that button's own measured width so the two cannot
    # overlap when either caption changes.
    mode_at = COL_ICON + button_width(sort_caption) + BUTTON_SPACING
    add_button(gd, mode_at, y - 2, ART_GO, BTN_MODE)
    Gumps.AddLabel(gd, mode_at + BUTTON_WIDTH + LABEL_GAP, y, HUE_INFO,
                   "%s mode" % other_mode().capitalize())
    # THIRD ON THE SAME LINE, placed from the mode button's own measured
    # width for the same reason that one is placed from the sort button's.
    # Its caption never changes, so the line cannot shuffle under it - the
    # count of corpses in reach is said in the journal instead, where it
    # costs no world lookup per redraw and no jumping buttons.
    corpse_at = mode_at + button_width("%s mode"
                                       % other_mode().capitalize()) \
        + BUTTON_SPACING
    add_button(gd, corpse_at, y - 2, ART_GO, BTN_CORPSE)
    Gumps.AddLabel(gd, corpse_at + BUTTON_WIDTH + LABEL_GAP, y, HUE_INFO,
                   "Next corpse")

    footer = "Max stack %s" % commas(MAX_STACK)
    Gumps.AddLabel(gd, GUMP_WIDTH - COL_ICON - len(footer) * CHAR_WIDTH, y,
                   HUE_INFO, footer)

    # THE LOOTING ROW, on lines of its own under everything else so none of
    # it can be hit while reaching for Close. pack_buttons() decides how many
    # lines that takes and where each button goes; window_height() counts the
    # same lines, so they are inside the panel however many there are.
    for line in loot_lines():
        y += FOOTER_PITCH
        for at, bid, caption in line:
            add_button(gd, at, y - 2, ART_GO, bid)
            Gumps.AddLabel(gd, at + BUTTON_WIDTH + LABEL_GAP, y, HUE_INFO,
                           caption)

    Gumps.SendGump(GUMP_ID, Player.Serial, GUMP_X, GUMP_Y,
                   gd.gumpDefinition, gd.gumpStrings)


def pressed():
    """The button id this window came back with, or None if it timed out.

    0 is what the client reports for a window dismissed with the right mouse
    button, so the Close button carries an id of its own - otherwise the two
    could not be told apart, and neither could a window that never opened.
    """
    if not Gumps.WaitForGump(GUMP_ID, BUTTON_WAIT_MS):
        return None
    data = Gumps.GetGumpData(GUMP_ID)
    if data is None:
        return None
    try:
        return int(data.buttonid)
    except Exception:
        return None


def close_window():
    try:
        Gumps.CloseGump(GUMP_ID)
    except Exception:
        pass


# =============================================================================
# THE RUN
# =============================================================================

def ask_for_container():
    """Target a container and hand it back, or None."""
    log("Target the container to count.", HUE_GOOD)
    try:
        serial = Target.PromptTarget("Select a container to count", HUE_GOOD)
    except Exception as err:
        log("Targeting failed: %r" % (err,), HUE_BAD)
        return None
    if not serial or int(serial) <= 0:
        log("Nothing targeted.", HUE_WARN)
        return None

    item = Items.FindBySerial(int(serial))
    if item is None:
        log("0x%X is not an item this client knows about - a mobile, or out "
            "of range." % int(serial), HUE_BAD)
        return None
    if not is_container(item):
        # Said plainly rather than counted as empty: "0 items" for a sword
        # would look like a working script with a strange answer.
        log("%s is not a container." % item_name(item), HUE_BAD)
        return None
    return item


def report(rows, stats, container_name):
    """Say it in the journal too, so there is a record after the window goes."""
    log("%s: %s item(s) in %s stack(s), %s different thing(s)."
        % (container_name, commas(stats["items"]), commas(stats["stacks"]),
           commas(len(rows))), HUE_GOOD)
    if stats["bags"]:
        log("  looked inside %d bag(s)%s."
            % (stats["bags"],
               "" if not stats["unread"]
               else ", %d of which would not open" % stats["unread"]),
            HUE_INFO if not stats["unread"] else HUE_WARN)

    # THE KEEPERS, NAMED, because the window closes and the journal does not
    # - and because a chest of forty lines is read faster here than scrolled.
    lines = rows if isinstance(rows, list) else rows.values()
    lines = list(lines)

    # THE PRIZES BY THEMSELVES AND FIRST. Said in a chest of forty lines, "12
    # line(s) worth keeping" buries the one relic among eleven Blessed sashes.
    prizes = prize_rows(lines)
    if prizes:
        log("  *** %d PRIZE(S) IN THIS CHEST ***" % len(prizes), HUE_PRIZE)
        for row in prizes:
            log("    %s - %s" % (grade_label(row), row["name"]), HUE_PRIZE)

    # Then the rest of the keepers, each named once - the prizes have had
    # their turn and are not repeated here.
    keepers = plain_keeper_rows(lines)
    if keepers:
        log("  %d other line(s) worth keeping:" % len(keepers), HUE_KEEP)
        for row in keepers:
            log("    %s - %s" % (grade_label(row), row["name"]), HUE_KEEP)
    elif not prizes:
        log("  nothing in it carries a grade worth keeping.", HUE_WARN)


def main():
    log("InventoryDisplay v%s - %s mode" % (SCRIPT_VERSION, mode_now()),
        HUE_GOOD)

    # THE NEAREST CORPSE FIRST, when that is what was asked for - the one
    # keypress between a finished fight and a counted corpse. It falls back
    # to targeting rather than giving up, because "no corpse here" is not a
    # reason to refuse to count the chest in front of you.
    container = None
    if START_ON_CORPSE:
        container, note = next_corpse()
        if container is None:
            log("%s Target something instead." % note, HUE_WARN)
    if container is None:
        container = ask_for_container()
    if container is None:
        return

    # A CORPSE IS COUNTED IN TREASURE MODE however it was arrived at -
    # targeted, or stepped to with the button - because a corpse drops
    # individual pieces of kit and folding two of them loses one.
    if CORPSE_MODE and is_corpse(container):
        set_mode(CORPSE_MODE)
        if not lootable(container):
            log("The client says this corpse is not yours to loot - opening "
                "it anyway, since that is the server's call and not its.",
                HUE_WARN)

    # THE BAG FROM LAST TIME, before the window is drawn, so the title says
    # where things will go rather than "no bag yet" on a run that needs no
    # setting up at all. A remembered bag that is out of range or no longer a
    # container says so and leaves the bag unset.
    if MOVE_ENABLED:
        load_bag()
        load_trash()

    title = item_name(container)
    log("Opening %s..." % title)
    if not open_container(container):
        log("%s did not send its contents in %dms - counting what is already "
            "known about it." % (title, CONTENTS_WAIT_MS), HUE_WARN)

    counted, stats = count_container(container)
    rows = sort_rows(counted)
    report(rows, stats, title)
    check_corpse_count(container, stats)
    announce_corpses()

    how = SORT_BY
    page = 0
    while True:
        draw(rows, stats, page, how, title)
        button = pressed()

        if button is None:
            log("No answer in %ds - closing." % (BUTTON_WAIT_MS / 1000),
                HUE_INFO)
            break
        # ANY OTHER PRESS CALLS OFF AN ARMED FINAL RUN, which is exactly
        # what the warning promises. Without this the arming would outlive a
        # sort or a page turn and a later stray press would fire it.
        if button != BTN_TRASHALL and disarm_trash_all():
            log("Final trash run called off.", HUE_INFO)

        if button in (BTN_CLOSE, BTN_DISMISSED):
            break
        if button == BTN_PREV:
            page = max(0, page - 1)
            continue
        if button == BTN_NEXT:
            page = min(page_count(rows) - 1, page + 1)
            continue
        if button == BTN_SORT:
            how = "name" if how != "name" else "total"
            rows = sort_rows(counted, how)
            page = 0
            continue
        if button == BTN_MODE:
            # A RECOUNT, NOT A RE-SORT. The rows are built differently in
            # each mode and there is nothing to re-fold them from.
            set_mode(other_mode())
            log("%s mode - recounting %s..."
                % (mode_now().capitalize(), title), HUE_GOOD)
            open_container(container)
            counted, stats = count_container(container)
            rows = sort_rows(counted, how)
            report(rows, stats, title)
            page = 0
            continue
        if button == BTN_CORPSE:
            found, note = next_corpse()
            if note:
                log(note, HUE_INFO if found is not None else HUE_WARN)
            if found is None:
                continue
            container = found
            title = item_name(container)
            if not lootable(container):
                log("The client says %s is not yours to loot - opening it "
                    "anyway." % title, HUE_WARN)
            if CORPSE_MODE:
                set_mode(CORPSE_MODE)
            log("%s - counting %s..." % (mode_now().capitalize(), title),
                HUE_GOOD)
            open_container(container)
            counted, stats = count_container(container)
            rows = sort_rows(counted, how)
            report(rows, stats, title)
            check_corpse_count(container, stats)
            page = 0
            continue

        if button == BTN_REFRESH:
            log("Recounting %s..." % title)
            open_container(container)
            counted, stats = count_container(container)
            rows = sort_rows(counted, how)
            report(rows, stats, title)
            # THE PRESS THE WARNING ASKS FOR, so a corpse that was still
            # arriving is checked again rather than told about once.
            check_corpse_count(container, stats)
            page = 0
            continue

        if MOVE_ENABLED and button == BTN_SETBAG:
            ask_for_bag()
            continue

        if MOVE_ENABLED and button == BTN_SETTRASH:
            ask_for_trash()
            continue

        loots = (button in (BTN_HAUL, BTN_NOSCROLLS, BTN_PULLALL,
                            BTN_TRASH, BTN_TRASHALL)
                 or button >= BTN_ROW_BASE)
        if MOVE_ENABLED and loots:
            if button == BTN_HAUL:
                # GOLD FIRST AND BY DOUBLE-CLICK, while the pack is still
                # empty enough to take it: claiming weighs nothing, and a
                # pack stopped at its weight limit stops every drag below.
                claimed = claim_gold_first(rows)
                wanted = haul_rows(rows)
                if wanted:
                    take_rows(wanted, "Gold + supplies")
                elif not claimed:
                    # SAID ONLY WHEN THERE WAS NOTHING AT ALL. A chest of
                    # nothing but gold has just been emptied of it, and
                    # "no gold, gems, reagents or scrolls in it" after
                    # claiming four piles reads as a broken button.
                    log("No gold, gems, reagents or scrolls in it.",
                        HUE_WARN)
            elif button == BTN_TRASH:
                wanted = junk_rows(rows)
                # WHAT IT IS REFUSING TO BIN, named. A relic breastplate is
                # gear by every marker there is, and this is the press that
                # could throw one away.
                spared = kept_gear_rows(rows)
                if spared:
                    log("Keeping %d graded item(s) out of the bin: %s."
                        % (len(spared), id_report(spared)), HUE_KEEP)
                if not wanted:
                    log("No gear in it worth binning.", HUE_WARN)
                else:
                    take_rows(wanted, "Trash gear", into=TRASH)
            elif button == BTN_NOSCROLLS:
                # GOLD FIRST, while the pack is still empty enough to take
                # it: claiming is a double-click and weighs nothing, but a
                # pack stopped at its weight limit stops the drags below.
                claim_gold_first(rows)
                wanted = loot_rows(rows)
                # WHAT IT IS WALKING PAST, named, with the graphic that made
                # the call. Both ways of getting it wrong show up here: a
                # scroll missing from this list was dragged out, and
                # anything in it that is not a scroll was left behind.
                left = scroll_rows(rows)
                if left:
                    log("Leaving %d scroll row(s): %s."
                        % (len(left), id_report(left)), HUE_INFO)
                if not wanted:
                    log("Nothing in it but scrolls.", HUE_WARN)
                else:
                    take_rows(wanted, "All but scrolls")
            elif button == BTN_PULLALL:
                # GOLD FIRST AND BY DOUBLE-CLICK, the same as the Gold
                # button. It is too heavy for a bag here, so the drag this
                # used to spend on each pile moved nothing at all, counted
                # as a row handled, and left the gold in the chest.
                claim_gold_first(rows)
                wanted = dragged_rows(rows)
                if not wanted:
                    log("Nothing in it but gold.", HUE_WARN)
                else:
                    take_rows(wanted, "Take all")
            elif button == BTN_TRASHALL:
                if not trash_all_armed(rows):
                    # ARMED, NOT RUN. Nothing has moved, so there is nothing
                    # to recount - and recounting here would print the whole
                    # report in between the warning and the press that
                    # answers it, which is exactly where it would not be
                    # read.
                    continue
                trash_everything(container, rows)
            else:
                # A ROW BUTTON, read against the page that was on screen -
                # which is still `page`, and `shown` is rebuilt from it here
                # so the two cannot have drifted apart.
                shown = page_slice(rows, page)
                index = button - BTN_ROW_BASE
                if 0 <= index < len(shown):
                    row = shown[index]
                    # A GOLD ROW'S OWN BUTTON HAS THE SAME FAULT - dragging
                    # a pile does nothing here - so it claims instead.
                    if is_gold(row):
                        claim_gold([row])
                    else:
                        take_rows([row], row["name"])
                else:
                    log("That row is not on this page any more - recounting.",
                        HUE_WARN)

            # ALWAYS RECOUNT AFTER MOVING. The list is a snapshot and the
            # chest just changed; leaving stale rows up invites a second
            # press that moves nothing and reads as the button being broken.
            open_container(container)
            counted, stats = count_container(container)
            rows = sort_rows(counted, how)
            page = min(max(0, page), page_count(rows) - 1)
            continue

        # Anything else is a button this script did not draw.
        break

    close_window()
    log("Done.", HUE_GOOD)


main()
