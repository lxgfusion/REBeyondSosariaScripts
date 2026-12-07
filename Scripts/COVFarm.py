"""
COVFarm - camp the Slasher of Veils and kill it from range.
===========================================================

For Razor Enhanced (IronPython 3.4). Target: RunUO/ServUO-derived freeshard.

What it does
------------
1. Sits and waits for the monster to spawn.
2. Opens with WILDFIRE on it.
3. Holds 4-5 tiles while spamming NETHER BLAST, stepping back whenever the
   monster closes and following when it drifts off.

   The standoff is enforced CONTINUOUSLY, not once per cast. Every wait in the
   fight - the targeting cursor, the settle, the recovery between casts, even
   waiting for mana - is broken into short slices with a distance correction
   between each. A single cast blocks for several seconds, and the monster
   walks for all of them, so checking only at the top of the loop lets it
   reach melee range unanswered.
4. Confirms the kill by finding its CORPSE.

   Death is never inferred from the monster disappearing. It disappears from
   Razor's mobile list whenever it leaves range or line of sight, so treating
   that as a kill ended fights with the boss still alive. Only a corpse that
   was not already on the ground counts.
5. Walks onto the corpse and says the shard's grab command ([grab) to take the
   loot you have configured in game. The corpse vanishing is how it knows the
   grab worked.
6. Deals with the reward chests. The shard drops "a glimmering chest of
   belongings" (levels 1-5) straight into your pack on the kill, so after every
   kill the pack is swept.

   WHAT HAPPENS TO THEM IS YOUR CHOICE, set by CHEST_ACTION in section 6:
   "trash" moves them to the trash bag, which DELETES them; "key" hands them
   to your master key, which destroys nothing; "keep" leaves them alone. The
   choice is printed at startup so it is never a surprise.

   It goes by NAME, whatever the graphic: anything called "a glimmering chest
   of belongings" in the backpack is dealt with. Neither graphic nor hue is
   pinned, because they vary per drop - Level 1 alone appeared as three
   graphics in three hues, and Level 5 in a fourth - so anything narrower than
   the name has already been wrong once and left chests sitting in the pack.

   THE LEVEL DECIDES WHETHER THE MASTER KEY GETS FIRST REFUSAL.
   KEY_CHEST_LEVELS is [4, 5]: a chest of one of those has the key pressed on
   it - storing what the key takes - and then goes in the bag like any other.
   CONFIRMED IN GAME on a Level 5, 2026-10-05: keyed, then binned. Level 4
   takes the identical branch.
   Levels 1-3 go straight in. The key does not empty a level 4/5 chest
   completely; the handful of things it does not store are destroyed with it,
   which is expected.

   A chest whose "Level N" line will not load is LEFT IN THE PACK and tried
   again on the next sweep. It is never binned on a guess - that is how a
   level 5 chest would be destroyed with its contents because a tooltip was
   slow.

   The sweep runs after every kill AND on a timer while waiting for the next
   spawn, so a chest goes as soon as it turns up. The pack is RE-OPENED before
   each sweep: Contains is a snapshot taken when the container was opened, and
   reading it without re-opening returns the contents from before the kill.

   That bag DELETES what it holds, so the guards are: the item must be
   directly in the BACKPACK, and its serial must not be on
   TRASH_NEVER_SERIALS. The graphic guard was removed once a reward chest
   turned up wearing 0x0E41 - the same graphic as the order runner's storage
   chests, which also share the name and the hues. Those chests are locked
   down on the ground, so they are never in the pack at all, and both serials
   are refused outright. See section 6.
7. Walks back to the camp - a FIXED spot set by CAMP_POINT, not wherever
   the script happened to be started - and waits for the next spawn.

Inspected target (Enhanced Mobile Inspector):

    Name:      The Slasher of Veils
    MobileID:  0x02E5
    Serial:    0x0003FE1B      (changes every spawn - NOT used)
    Notoriety: 6

The serial is deliberately not configured: it is different for every spawn.
The script matches on NAME, using the body only as a cheap pre-filter, which is
the rule this project learned the hard way - a body value alone is not proof of
what something is.

BEFORE YOU RUN IT
-----------------
Check SPELL_ATTACK / SPELL_OPENER in section 2. "Wildfire" is a Spellweaving
spell and "Nether Blast" is not one of the stock Mysticism names, so it is
probably custom to this shard. If a cast does nothing, set that spell's
"school" explicitly - the script prints what it tried and what the server said.

The camp is CAMP_POINT in section 5, currently (750, 475). The script holds it
while waiting and walks back to it after every kill, so it does not creep away
over a night of spawns. Set CAMP_POINT to None to use whatever spot the script
was started from instead.

Safety
------
* A kill needs a corpse. Corpses lie around for minutes, so the corpses already
  present when the fight starts are recorded and never counted - otherwise the
  previous kill's corpse would mark the next spawn dead the instant it engaged.
* It never attacks anything whose name does not match. A wrong body is not
  enough to make it swing.
* It stops and says so if your health drops below FLEE_AT_HITS_PERCENT, if you
  die, or if you run out of the reagents/mana to keep casting.
* Your journal is not wiped - it reads new lines through a timestamp cursor.
"""

import math
import re
import time


SCRIPT_VERSION = "1.9.0"


# #############################################################################
# ##                                                                         ##
# ##                         C O N F I G U R A T I O N                       ##
# ##                                                                         ##
# ##  EVERYTHING you need to set is in this block. Nothing below it needs    ##
# ##  editing to run the script.                                            ##
# ##                                                                         ##
# ##    1. THE MONSTER ......... what to hunt and how far to look            ##
# ##    2. THE SPELLS .......... opener, attack, and which school they are   ##
# ##   2B. DISCORDANCE ........ the song played on it before the spells      ##
# ##    3. POSITIONING ......... the range band AND the eight firing lines   ##
# ##    4. DEATH CONFIRMATION .. how a kill is proven                        ##
# ##    5. LOOTING ............. the grab command, and the camp to return to ##
# ##    6. CHESTS .............. what happens to the reward chests           ##
# ##    7. SAFETY .............. when to break off or stop                   ##
# ##    8. TIMING .............. every wait, in milliseconds                 ##
# ##                                                                         ##
# ##  THE TWO MOST LIKELY TO NEED CHANGING:                                  ##
# ##                                                                         ##
# ##    SPELL_ATTACK / SPELL_OPENER - "Nether Blast" is not a stock spell    ##
# ##      name, so if nothing casts, set "school" explicitly. The script     ##
# ##      prints what it tried and what the server said.                     ##
# ##                                                                         ##
# ##    CHEST_ACTION - "trash" DELETES the reward chests, "key" hands them   ##
# ##      to your master key, "keep" leaves them alone. It is printed at     ##
# ##      startup so you always know which one is in force.                  ##
# ##                                                                         ##
# #############################################################################



# =============================================================================
# 1. THE MONSTER
# =============================================================================
#
#   name       Matched case-insensitively as a SUBSTRING of the creature's
#              name. Mobiles.Filter().Name is an EXACT match and fails silently
#              when a shard renames something, so matching is done here instead.
#   bodies     Cheap pre-filter for the scan. Leave the list EMPTY to scan on
#              name alone, which is slower but survives a body change.
#   notoriety  Optional extra check. 6 is "murderer" (red). None to skip.

TARGET_NAME = "Slasher of Veils"
TARGET_BODIES = [0x02E5]
TARGET_NOTORIETY = 6

# How far out to look for it. Bounded on purpose - an unset RangeMax means
# everything the client knows about.
SCAN_RANGE = 20


# =============================================================================
# 2. THE SPELLS
# =============================================================================
#
#   name    Exactly as the shard names the spell.
#   school  Which Spells.Cast* function to use. "auto" lets Razor work it out
#           from the name, which is right most of the time. If a spell will not
#           fire, set this: "magery", "necro", "chivalry", "bushido",
#           "ninjitsu", "spellweaving", "mysticism", "mastery", "cleric",
#           "druid".
#   target  "mobile"   - target the monster itself.
#           "location" - target the ground under it. Field spells usually want
#                        this. If a cast is refused, try the other one.
#   mana    Do not start the cast below this much mana. 0 to ignore.
#   line    True if the spell only fires along the EIGHT headings - see
#           section 3. The character lines itself up before casting one of
#           these, and does not bother for the others.
#
# Wildfire is a SPELLWEAVING spell in stock UO and lays a field on the ground,
# so it targets a location. Nether Blast is not a stock spell name at all, so
# "auto" is a guess - if it does not fire, that is the first thing to change.

SPELL_OPENER = {
    "name":   "Wildfire",
    "school": "auto",
    "target": "location",
    "mana":   40,
    # Wildfire lays a FIELD on the ground - an area, not a line - so there
    # is nothing to line up with. If it turns out to care, set this True and
    # the opener gets the same treatment as the attack.
    "line":   False,
}

SPELL_ATTACK = {
    "name":   "Nether Blast",
    "school": "mastery",          # confirmed: it is in the Book of Masteries
    "target": "mobile",
    "mana":   30,
    # THE ONE THAT MATTERS. See section 3: this spell fires on eight
    # headings and nothing off them is touched.
    "line":   True,
}

# Recast the opener every this many ms during the fight. Fields expire, so a
# long fight may want it refreshed. 0 = cast it ONCE per spawn, which is what
# was asked for.
OPENER_RECAST_MS = 0


# =============================================================================
# 2B. DISCORDANCE  -  played on it when it spawns, then the fight as normal
# =============================================================================
#
# Discordance is a BARD SKILL, not a spell: it needs an instrument in your
# pack and it goes through Player.UseSkill rather than Spells.Cast. The song
# weakens the monster for the rest of the fight, so it is worth the few
# seconds it costs before the first spell goes out.
#
# IT NEVER STOPS THE FIGHT. "Discord the slasher when spawned, and then
# continue with normal operation" - so whatever the song answers, including
# never working at all, the opener and the attack follow exactly as before. A
# bard skill is an advantage to take, not a gate to put the kill behind.
#
# WITHOUT AN INSTRUMENT THE SKILL FAILS SILENTLY - no message of any kind.
# That is why the pack is checked before the skill is ever used, and it is the
# same lesson FillTameDeeds.py's Peacemaking learned; this is modelled on that
# function, which is confirmed working on this shard.

DISCORD_ENABLED = True
DISCORD_SKILL = "Discordance"

# Tries per spawn before giving up on the song and just killing it.
DISCORD_ATTEMPTS = 3

# Play it again this often during a long fight. Discordance wears off, but 0
# is "once per spawn", which is what was asked for.
DISCORD_RECAST_MS = 0

# How long to wait for the server to say what happened, and the gap between
# answering the instrument picker and the cursor that follows it.
DISCORD_RESULT_MS = 4000
DISCORD_SETTLE_MS = 600

# Instrument graphics, copied from FillTameDeeds.py - one of these in the pack
# is all it takes. A test pins the two lists together: there are no imports in
# Razor Enhanced, so nothing else can keep them in step.
INSTRUMENT_IDS = [
    0x0E9C,     # drums
    0x0E9D,     # tambourine
    0x0EB1,     # harp
    0x0EB2,     # lap harp
    0x0EB3,     # lute
    0x2805,     # bamboo flute
    0x403B,     # aud char
    0x4C3E,     # cello
    0x4C5A,     # cowbell
]

# ---------------------------------------------------------------------------
# WHAT THE SERVER SAYS. Matched as CASE-INSENSITIVE FRAGMENTS, not whole
# lines, so a shard that words one of these differently still matches on the
# distinctive part of it.
#
# THE WORDING IS UNCONFIRMED ON THIS SHARD. These are stock ServUO
# Discordance strings, and the Peacemaking ones next door in FillTameDeeds
# were taken from source and then confirmed in game - these have not been.
# So when none of them matches, the script PRINTS WHAT THE SERVER ACTUALLY
# SAID and tells you which list to put it in. That turns a wrong guess here
# into a one-run fix instead of a song that silently never works.
# ---------------------------------------------------------------------------

DISCORD_PICK_INSTRUMENT = "What instrument shall you play?"    # 500617

DISCORD_MSG_SUCCESS = [
    "suppressing your target",
    "play jarring music",
]
DISCORD_MSG_ALREADY = [
    "already in discord",
]
DISCORD_MSG_HOPELESS = [
    "song of discord would have no effect",
    "no chance of discording",
]
DISCORD_MSG_FAILED = [
    "fail to disrupt",
    "failed to disrupt",
    "play poorly",
]
DISCORD_MSG_NO_INSTRUMENT = [
    "no longer in your backpack",
]


# =============================================================================
# 3. POSITIONING  -  the band is held at ALL times, including mid-cast
# =============================================================================
#
# Written as an explicit band rather than "5 tiles give or take", because
# "within 5 tiles" has to mean never further than 5:
#
#   closer than DISTANCE_MIN  -> step AWAY   (it is getting into melee)
#   further than DISTANCE_MAX -> step TOWARD (you are drifting out of range)
#   in between                -> stand and cast
#
# Keep MIN below MAX by at least one tile. With MIN == MAX the character has
# no band to sit in and jitters back and forth on the spot forever.

DISTANCE_MIN = 4                # never let it get closer than this
DISTANCE_MAX = 5                # never drift further than this

# Absolute ceiling for casting at all. If something drags you past this the
# script closes the gap before it tries to cast again.
MAX_CAST_DISTANCE = 10

# How often the distance is re-checked WHILE waiting - between casts, while
# waiting for the targeting cursor, and while waiting for mana.
#
# This is the setting that makes the standoff hold. Checking distance once per
# cast is not enough: a single cast blocks for the cursor wait plus the settle
# plus the recovery pause, and the monster walks the whole time. Every one of
# those waits is now broken into KITE_TICK_MS slices with a distance
# correction between each, so nothing can close on you unanswered.
KITE_TICK_MS = 150


# -----------------------------------------------------------------------------
# NETHER BLAST ONLY FIRES ALONG EIGHT LINES
#
# The blast goes out from the caster on one of eight headings - N, S, E, W and
# the four diagonals, the way an old D-pad only knows eight directions.
# Anything not standing on the chosen line is not touched, however close it is
# and however well the cast goes.
#
# So "five tiles away" is not enough on its own. Of all the tiles five away,
# only EIGHT can hit (M is the monster, X is a tile that can hit it):
#
#         X . . . X . . . X
#         . . . . . . . . .
#         . . X . X . X . .
#         . . . . . . . . .
#         X . . . M . . . X          (four tiles trimmed off each arm
#         . . . . . . . . .           to keep this readable)
#         . . X . X . X . .
#         . . . . . . . . .
#         X . . . X . . . X
#
# THE CONDITION READS THE SAME FROM EITHER END, which is what makes it cheap:
# if the monster is on one of our eight lines then we are on one of its eight
# lines. Either way it is
#
#     dx == 0         same column, so straight up or down
#     dy == 0         same row, so straight left or right
#     |dx| == |dy|    one of the four diagonals
#
# HELD CONTINUOUSLY, like the distance band and for exactly the same reason: a
# cast takes seconds and the monster walks for all of them, so a line checked
# once at the top of the loop is gone by the time the spell goes off. Both are
# corrected by the SAME single step, chosen together rather than in turn - see
# best_step_offset for why that matters.
KEEP_ALIGNED = True

# How long to spend lining up before giving up and casting anyway.
#
# Covetous has walls. A tile that would be on the line is not always one that
# can be stood on, and a fight that never casts is worse than a cast that
# misses: without this the character would shuffle against a wall until
# FIGHT_TIMEOUT_MS ran out. The log says when it happens, once per fight, so
# a standoff spot that never lines up is visible rather than silent.
ALIGN_TIMEOUT_MS = 4000


# -----------------------------------------------------------------------------
# WALLS  -  how long a heading that did not work is avoided
#
# Covetous is a dungeon and the monster is faster than a careful script. It
# pins the character against a wall, the correction says "step away", away is
# into the wall - and Player.Run REPORTS SUCCESS while the character does not
# move an inch. Left alone that is a loop: the same blocked heading chosen
# again every KITE_TICK_MS for the rest of the fight, with the boss in melee
# range the whole time. "He can pin us and we try to walk to a wall and get
# stuck."
#
# So a step that did not move us is remembered and left out of the next
# choice, which makes the scorer take its next best option - usually sliding
# ALONG the wall, which is how you get out from behind a pin. NO MAP DATA IS
# NEEDED for this: the position either changed or it did not, and that is a
# more honest answer about this tile than any tile table would give.
#
# JUDGED ON THE NEXT TICK, not straight after the step. The position comes
# back from the server, so reading it immediately would mark perfectly good
# steps as walls and the character would talk itself into standing still.
#
# REMEMBERED BRIEFLY. The monster moves, so the step we want changes with it,
# and a wall learned ten seconds ago may have nothing to do with where we are
# standing now. Long enough not to re-try the same wall on every tick; short
# enough that nothing is ruled out for long.
WALL_MEMORY_MS = 1500


# =============================================================================
# 4. DEATH CONFIRMATION  -  nothing counts as a kill without a corpse
# =============================================================================
#
# The monster vanishing from Razor's mobile list is NOT proof it died. It also
# vanishes when it walks out of range, breaks line of sight, or the client
# de-syncs for a moment - and calling that a kill ends the fight while the boss
# is still alive and coming for you.
#
# So a corpse has to appear. Inspected (Enhanced Item Inspector):
#
#     Name:   a slasher of veils corpse
#     ItemID: 0x2006      Corpse: Yes      Ground: Yes
#     Amount: 741         <- 0x2E5, the creature's BODY value
#
# Two ways to recognise it, either is enough: the name, or that Amount field,
# which carries the body of whatever died. The body check keeps working if the
# shard renames the creature.

CORPSE_IDS = [0x2006]

# Matched case-insensitively against the corpse's name. Leave empty to rely on
# the body value alone.
CORPSE_NAME_HINT = "slasher of veils"

# Also accept a corpse whose Amount equals the monster's body value.
CORPSE_MATCH_BODY = True

# How far from us to look for it.
CORPSE_SEARCH_RANGE = 8

# CRITICAL: corpses lie around for minutes, so a corpse that was ALREADY on the
# ground when the fight started is not proof of anything - it is last spawn's.
# The script records the corpses present at engage and only accepts a NEW one.
# There is no setting for that; it is not optional.

# If the monster disappears and no corpse shows up within this long, it did not
# die - it went out of sight. The script says so and goes back to waiting
# rather than claiming a kill it did not make.
CORPSE_GRACE_MS = 8000


# =============================================================================
# 5. LOOTING  -  walk to the corpse and let the shard's grab command empty it
# =============================================================================

LOOT_CORPSE = True

# Said once standing over the corpse. This is a SHARD command, not a spell -
# it picks up whatever you have configured in game. Change it if your shard
# uses a different word.
LOOT_COMMAND = "[grab"

# Colour of what the character says.
SPEECH_HUE = 33

# How close to stand before saying it. The grab command reaches about 2.5
# tiles on this shard, so 2 is plenty and saves walking onto the corpse tile -
# which is often occupied and can leave the character shuffling.
#
# Falling short is not fatal: the command is said from wherever we got to.
LOOT_DISTANCE = 2

# The corpse vanishing is how we know the grab worked. If it is still there
# after LOOT_RESULT_MS the command is said again, up to LOOT_RETRIES times.
#
# A corpse that never disappears is NOT necessarily a failure - it just means
# something in it was not on your grab list. The script says so and carries on
# rather than standing there forever.
LOOT_RETRIES = 3
LOOT_RESULT_MS = 2500

# Give up walking to the corpse after this long.
LOOT_APPROACH_TIMEOUT = 15000

# After looting, walk back to the camp.
#
# Worth leaving on. Kiting moves you around during the fight and the corpse is
# somewhere else again, so without this the camp drifts a little further every
# spawn until it is nowhere near where you meant to stand.
RETURN_TO_CAMP = True

# WHERE the camp is, as (X, Y). Fixed rather than "wherever the script was
# started", so it is the same spot every night and does not depend on where the
# character happened to be standing when it was set going.
#
# Set to None to go back to using the start position instead.
#
# The Z of that spot is -17; only X and Y are used, because the walk is 2D and
# the server settles the height.
CAMP_POINT = (752, 475)
CAMP_TOLERANCE = 2              # close enough to the start, do not fuss
CAMP_RETURN_TIMEOUT = 20000


# =============================================================================
# 6. CHESTS  -  what happens to the ones the kill drops in your pack
#
# The shard puts these in the backpack ON THE KILL - they are not picked up by
# the grab command - so the sweep runs after every kill, corpse or no corpse.
#
# THE BAG DELETES WHAT IT HOLDS, thirty seconds after it goes in. So this is an
# ALLOWLIST: only graphics listed in TRASH_ITEMS are ever moved, and each entry
# must match on BOTH its graphic and its name before anything is touched.
# =============================================================================

# WHAT TO DO WITH A CHEST WHEN ONE LANDS IN YOUR PACK. Your choice:
#
#   "trash"  move it to the trash bag, which deletes it after 30 seconds.
#            This is what the script did before the option existed.
#   "key"    hand it to the MASTER KEY instead, which swallows it into
#            storage. Nothing is destroyed. See MASTER_KEY_* below.
#   "keep"   do nothing at all. The chests pile up in your pack, and looting
#            stops once it is full - fine for a short session where you want
#            to open them yourself.
#
# Anything else is treated as "keep" and said so at startup, rather than being
# guessed at - the wrong guess here deletes things.
CHEST_ACTION = "trash"

# Derived. Kept as its own name because a lot of code below asks the simple
# question "is the script handling chests at all?".
TRASH_ENABLED = CHEST_ACTION in ("trash", "key")

# ---------------------------------------------------------------------------
# WHICH LEVELS GET THE MASTER KEY BEFORE THE BAG  -  CHEST_ACTION "trash" only
#
# A chest of one of these levels has the master key pressed on it first, so
# whatever the key stores is kept, and THEN it goes in the trash bag like any
# other. Levels not listed here go straight in, as they always did.
#
# The key does NOT empty a level 4/5 chest completely - two or three items it
# does not store stay inside and are destroyed with the chest. That is known
# and accepted (2026-10-05).
#
# [] restores the old behaviour: everything straight to the bag.
KEY_CHEST_LEVELS = [4, 5]

# What to do when the key CANNOT be pressed - no key in the pack, no context
# menu, or none of MASTER_KEY_CONTEXT on it.
#
# True leaves the chest in the pack and tries again next sweep. Binning it
# would destroy the contents the key was supposed to store first, which is the
# whole point of the step. False bins it anyway.
KEY_REQUIRED_BEFORE_TRASH = True

# ---------------------------------------------------------------------------
# THE MASTER KEY  -  only used when CHEST_ACTION is "key"
#
# The same key harvest_runner.py restocks into: a carried item whose right-click
# menu has an entry that takes things out of your pack. On the keys inspected
# so far that menu reads  Open | Add | Refill from stock.
#
# Serial is 0 on purpose. Each character carries their own key, so a serial
# here would be right for exactly one person; the graphic and hue find whoever
# is holding one. Fill the serial in only if you have several and want a
# specific one.
MASTER_KEY_SERIAL = 0
MASTER_KEY_ID = 0x176B
MASTER_KEY_HUE = 0x0481

# Menu entries meaning "take what is in my pack", tried in this order. An
# EXACT match is taken first and always honoured; only then is a substring
# tried, and that one refuses anything on CONTEXT_NEVER.
#
# If none of these is on the menu the script presses NOTHING and prints what
# the menu actually offered, so you can add the right wording here. It will
# not press a likely-looking entry on a guess.
MASTER_KEY_CONTEXT = [
    "Fill from backpack",
    "Refill from stock",
]

# Never chosen by the substring fallback, whatever else matches. A key's menu
# can carry entries that empty or destroy its contents right beside the one you
# want.
CONTEXT_NEVER = [
    "empty", "destroy", "delete", "discard", "drop", "release", "purge",
    "sell", "bribe", "open bankbox", "train ",
]

CONTEXT_TIMEOUT_MS = 3000

# The trash bag, from the Enhanced Item Inspector on 2026-08-11:
#
#     Trash Bag (Deletes Items In 30 Seconds)
#     Serial 0x4226C3E4   ItemID 0x09B2   Hue 0x07EA
#     Carried in the backpack (Container = the pack).
#
# Same bag resource_order_runner.py bins its reward forges into.
TRASH_BAG_SERIAL = 0x4226C3E4
TRASH_BAG_ID = 0x09B2
TRASH_BAG_HUE = 0x07EA

# What to bin.
#
#   id     REQUIRED, and it is what does the real work - see the warning below.
#   name   REQUIRED, matched case-insensitively as a substring of the item's
#          name. A second, independent check: an entry needs both.
#   hue    -1 means any. Do NOT key the chests on hue: only Level 1 has been
#          inspected (0x047E) and levels 2-5 may well be tinted differently,
#          which would silently skip them.
#
# ---------------------------------------------------------------------------
# WARNING - "a glimmering chest of belongings" is TWO DIFFERENT THINGS.
#
# The lootable chest that drops here:      ItemID 0x09AB, hue 0x047E, in the pack
# resource_order_runner.py's STORAGE:      ItemID 0x0E41, hues 0x089F / 0x047E,
#                                          locked down on the ground
#
# Identical names, and the peerless-ingredients chest is the SAME HUE. The only
# thing telling them apart is the graphic, which is why `id` is required, why
# `hue` must stay -1 rather than being "tightened" to 0x047E, and why nothing
# outside the backpack is ever considered. Getting this wrong deletes a chest
# holding hundreds of thousands of ingots and boards.
# ---------------------------------------------------------------------------
TRASH_ITEMS = [
    {
        "label": "glimmering chest of belongings",

        # Matched case-insensitively as a substring of the item's name.
        "name": "glimmering chest of belongings",

        # ANY graphic. Three different ones turned up for Level 1 alone:
        #
        #     0x09AB hue 0x047E   5 stones, empty
        #     0x0E7C hue 0x089F   18 stones, Contents 5/125
        #     0x0E40 hue 0x0979   20 stones, Contents 5/125
        #
        # The first version of this listed 0x09AB only, so that one was binned
        # and the other two sat in the pack. Levels 2-5 will almost certainly
        # bring more graphics again, so listing them is a losing game - the
        # guards below do the work instead. Put ids here only to NARROW it.
        "ids": [],
        "hue": -1,

        # THE LEVEL IS NOW REQUIRED, because it decides what happens to the
        # chest: KEY_CHEST_LEVELS gets the master key first, everything else
        # goes straight in the bag. A chest whose level cannot be read is left
        # in the pack and tried again on the next sweep, as asked on
        # 2026-10-05 - binning it on a guess is how a level 5 chest gets
        # destroyed with its contents because a tooltip was slow.
        #
        # It is still the NAME that identifies a chest; the graphic and hue
        # stay unpinned, because Level 1 alone appeared as 0x09AB/0x047E,
        # 0x0E7C/0x089F and 0x0E40/0x0979, and Level 5 as 0x0E40/0x04F2.
        #
        # Set False with KEY_CHEST_LEVELS = [] to go back to binning anything
        # wearing the name, level or no level.
        "require_level": True,
    },
]

# Graphics that are NEVER binned, whatever else matches.
#
# EMPTY, and it has to stay that way. 0x0E41 was listed here to protect the
# order runner's storage chests - until a reward chest turned up wearing that
# exact graphic (serial 0x4031D6E1, hue 0x08A5, Level 1, inspected
# 2026-08-11). The graphic is shared, so excluding it only blocked chests that
# were meant to go.
#
# The storage chests are protected by the two guards that actually hold:
#
#   * BACKPACK ONLY. They are locked down on the ground - Container: None,
#     Ground: Yes - so they are never in Player.Backpack.Contains at all.
#   * TRASH_NEVER_SERIALS below, which names both of them outright.
TRASH_NEVER_IDS = []

# Serials that must never be moved, whatever else matches. The two storage
# chests, named explicitly. They are on the ground and so are already out of
# reach of a backpack-only sweep - this is the second lock on the same door.
TRASH_NEVER_SERIALS = [
    0x400CEF90,     # "ingots and gems"
    0x400463FB,     # "peerless ingredients"
]

# Ceiling per sweep, so a move that never takes effect cannot spin forever.
TRASH_MAX_PER_SWEEP = 25

# Between a move and checking whether it landed.
TRASH_MOVE_PAUSE_MS = 700

# How often to sweep the pack while waiting for the next spawn, so a chest goes
# as soon as it turns up rather than sitting there until the next kill.
TRASH_POLL_MS = 5000

# How long to wait for the backpack to report its contents after re-opening it.
CONTENTS_TIMEOUT_MS = 3000
PACK_SETTLE_MS = 400

# How long to wait for an item's tooltip. The "Level N" line is read from it,
# and that is a condition for binning, so this must not be stingy.
PROPS_TIMEOUT_MS = 1500


# =============================================================================
# 7. SAFETY
# =============================================================================

# Break off if your health drops below this percentage. 0 disables it.
FLEE_AT_HITS_PERCENT = 40

# Where to run when breaking off: how many tiles to put between you and it.
FLEE_DISTANCE = 15

# Stop the whole script after breaking off, rather than waiting for the next
# spawn. Leave True until you trust it.
STOP_AFTER_FLEE = True

# Wait for mana rather than spamming failed casts. The script pauses until it
# has enough for the next spell.
WAIT_FOR_MANA = True
MANA_WAIT_TIMEOUT_MS = 60000


# =============================================================================
# 8. TIMING  -  all values in milliseconds
# =============================================================================

SPAWN_POLL_MS = 1500            # how often to look for the monster
FIGHT_POLL_MS = 200             # the main fight tick
MOVE_PAUSE_MS = 250             # between movement steps
CAST_TIMEOUT_MS = 5000          # how long to wait for the targeting cursor
CAST_SETTLE_MS = 400            # after the cursor opens, before answering it
AFTER_CAST_MS = 1500            # recovery between casts
TARGET_PROPS_MS = 1000          # how long to wait for a creature's tooltip

# Walking. Beyond PATHFIND_MIN_DIST tiles the pathfinder is used; inside it the
# script single-steps, because PathFinding refuses a tile something is standing
# on - and a corpse tile very often has something on it.
PATHFIND_MIN_DIST = 8           # tiles
STUCK_LIMIT = 8                 # identical positions before calling it stuck

# Give up on a single fight after this long and go back to waiting.
FIGHT_TIMEOUT_MS = 10 * 60 * 1000

# Give up on a FLEE after this long. It was a bare 20.0 inside flee_from -
# the one timing number in this file that was not here with the others, and
# the one that decides how long a cornered character keeps trying to run.
FLEE_TIMEOUT_MS = 20 * 1000

DEBUG = True


# #############################################################################
# ##                          END OF CONFIG                                  ##
# #############################################################################

HUE_INFO = 0x03B2
HUE_GOOD = 0x0044
HUE_WARN = 0x0035
HUE_BAD = 0x0021
HUE_STEP = 0x0480

# Server replies worth reacting to. Annotated with the cliloc they came from so
# they can be checked against shard source.
MSG_OUT_OF_RANGE = [
    "That is too far away",                       # 500237
    "Target is not in line of sight",             # 500237 / 501943
    "You cannot see that",
]
MSG_NO_MANA = [
    "You do not have enough mana",                # 502625
    "Insufficient mana",
]
MSG_FIZZLE = [
    "The spell fizzles",                          # 502632
    "You have not yet recovered",                 # 502644
]

_journal_cursor = 0.0
_camp = None            # where the script was started
_last_corpse = None     # the corpse that confirmed the kill

SCHOOLS = {
    "magery":       "CastMagery",
    "necro":        "CastNecro",
    "chivalry":     "CastChivalry",
    "bushido":      "CastBushido",
    "ninjitsu":     "CastNinjitsu",
    "spellweaving": "CastSpellweaving",
    "mysticism":    "CastMysticism",
    "mastery":      "CastMastery",
    "cleric":       "CastCleric",
    "druid":        "CastDruid",
}


# =============================================================================
# LOGGING
# =============================================================================

def log(text, hue=HUE_INFO):
    Misc.SendMessage("[COV] " + text, hue, False)


def debug(text, hue=HUE_INFO):
    if DEBUG:
        log(text, hue)


def say(text):
    """Speak in game - used for the shard's loot command, not for spells."""
    if not text:
        return
    try:
        Player.ChatSay(SPEECH_HUE, text)
    except TypeError:
        # Older builds only accept ChatSay(msg).
        Player.ChatSay(text)
    except Exception as exc:
        log("Could not say %r (%s)." % (text, exc), HUE_BAD)


# =============================================================================
# JOURNAL  -  timestamp cursor, so the journal is never wiped
# =============================================================================

def reset_journal():
    global _journal_cursor
    newest = 0.0
    try:
        for entry in Journal.GetJournalEntry(0.0) or []:
            if entry.Timestamp > newest:
                newest = entry.Timestamp
    except Exception:
        pass
    _journal_cursor = newest


def new_lines():
    """Journal lines since the last call, lowercased."""
    global _journal_cursor
    out = []
    try:
        entries = Journal.GetJournalEntry(_journal_cursor) or []
    except Exception:
        return out
    for entry in entries:
        try:
            stamp = entry.Timestamp
        except Exception:
            continue
        if stamp <= _journal_cursor:
            continue
        _journal_cursor = max(_journal_cursor, stamp)
        if entry.Text:
            out.append(entry.Text.lower())
    return out


def lines_match(lines, phrases):
    for line in lines:
        for phrase in phrases:
            if phrase.strip().lower() in line:
                return phrase
    return None


# =============================================================================
# GEOMETRY AND MOVEMENT
# =============================================================================

def distance_to(mob):
    if not mob:
        return float("inf")
    try:
        return Player.DistanceTo(mob)
    except Exception:
        dx = Player.Position.X - mob.Position.X
        dy = Player.Position.Y - mob.Position.Y
        return math.sqrt(dx * dx + dy * dy)


# The eight headings Player.Run accepts, and what each one does to the
# position. X grows EAST, Y grows SOUTH. "Right", "Down", "Left" and "Up" are
# Razor's own names for the four DIAGONALS, which is why they do not read like
# compass points - "Down" is south-east, not south.
DIRECTION_DELTA = {
    "North": (0, -1), "Right": (1, -1), "East": (1, 0), "Down": (1, 1),
    "South": (0, 1), "Left": (-1, 1), "West": (-1, 0), "Up": (-1, -1),
}

# Built from the table above rather than written out beside it, so there is
# one table to keep right instead of two that can quietly disagree.
DELTA_DIRECTION = dict((delta, name)
                       for name, delta in DIRECTION_DELTA.items())

# The eight steps in a FIXED order, so a tie between two equally good ones
# breaks the same way every time. Arbitrary but stable settles on a tile;
# a tie broken differently each tick makes the character shuffle between two.
STEP_DELTAS = sorted(DIRECTION_DELTA.values())


def direction_name(dx, dy):
    """The heading that moves us in the direction of (dx, dy).

    X grows EAST, Y grows SOUTH. (0, 0) has no heading at all; "North" comes
    back for it because every caller has already decided it is moving.
    """
    sign_x = (dx > 0) - (dx < 0)
    sign_y = (dy > 0) - (dy < 0)
    return DELTA_DIRECTION.get((sign_x, sign_y), "North")


def step(direction):
    """One step. Player.Run takes one argument on current builds; older ones
    took two, so tolerate both rather than picking a side."""
    try:
        return Player.Run(direction)
    except TypeError:
        return Player.Run(direction, True)
    except Exception:
        return False


def step_away_from(mob):
    dx = Player.Position.X - mob.Position.X
    dy = Player.Position.Y - mob.Position.Y
    if dx == 0 and dy == 0:
        return step("North")        # standing on it; any direction will do
    return step(direction_name(dx, dy))


def step_toward(mob):
    dx = mob.Position.X - Player.Position.X
    dy = mob.Position.Y - Player.Position.Y
    if dx == 0 and dy == 0:
        return False
    return step(direction_name(dx, dy))


def offset_to(mob):
    """(dx, dy) from where we are standing to the monster."""
    return (mob.Position.X - Player.Position.X,
            mob.Position.Y - Player.Position.Y)


def chebyshev(dx, dy):
    """The distance UO itself uses for range: the longer leg, not the
    hypotenuse.

    Five east and five south is FIVE tiles away in UO, not seven. That is
    exactly where this spell's diagonals put the character, so measuring it
    any other way would read every diagonal standoff as outside the band.
    """
    return max(abs(dx), abs(dy))


def misalignment(dx, dy):
    """Tiles off the nearest of the eight lines. 0 means it can be hit.

    There are only three ways to be on a line - share the column, share the
    row, or sit on a diagonal - so the answer is whichever of those three is
    nearest, which is also the one the fewest steps will reach.
    """
    return min(abs(dx), abs(dy), abs(abs(dx) - abs(dy)))


def aligned(dx, dy):
    """Is the monster on one of our eight firing lines?"""
    if dx == 0 and dy == 0:
        return False          # standing on it: there is no heading to fire
    return misalignment(dx, dy) == 0


def band_penalty(gap):
    """How far outside the standoff band a distance is. 0 = inside it."""
    if gap < DISTANCE_MIN:
        return DISTANCE_MIN - gap
    if gap > DISTANCE_MAX:
        return gap - DISTANCE_MAX
    return 0


def best_step_offset(dx, dy, blocked=None, prefer=None):
    """The single step that best serves EVERY goal, or None to stand still.

    Nine candidates - the eight headings and staying put - scored in ONE
    place, because the band and the firing line have to be chosen together.
    Correcting them in turn is what makes a character shuffle for ever: a
    step that fixes the distance and ruins the line, then a step back that
    fixes the line and ruins the distance.

    The score IS the priorities, in order:

      1. inside the band       - outside it nothing can be cast at all;
      2. on one of the eight   - inside the band but off the line, the cast
         lines                   is mana spent on nothing;
      3. out at `prefer`       - when a caller asks for a particular
                                 distance within the band;
      4. not moving            - with all of the above equal, standing still
                                 beats stepping, so it settles rather than
                                 drifting around the band.

    `prefer` is what keeps hold_distance and enforce_distance different, and
    they are different on purpose: hold_distance is happy anywhere in the
    band, while enforce_distance parks at the FAR edge so there is a tile of
    slack for the monster to eat before the floor is touched.
    """
    blocked = set(blocked or ())
    best = None
    # Staying put goes LAST on purpose. It used to go first, where ties
    # fell to it by accident of order and the explicit tiebreak below was
    # dead weight that no test could reach. One mechanism, and it is tested.
    for delta in [d for d in STEP_DELTAS if d not in blocked] + [(0, 0)]:
        # The step moves US, so the offset TO the monster shrinks by it.
        new_dx, new_dy = dx - delta[0], dy - delta[1]
        gap = chebyshev(new_dx, new_dy)
        score = (band_penalty(gap),
                 misalignment(new_dx, new_dy) if KEEP_ALIGNED else 0,
                 0 if prefer is None else abs(gap - prefer),
                 0 if delta == (0, 0) else 1)
        if best is None or score < best[0]:
            best = (score, delta)
    return None if best[1] == (0, 0) else best[1]


# The step being watched, and the headings that have just failed.
_align = {"tried": None, "from": None, "pinned": False}
_walls = {}              # step delta -> time.time() when it last failed


def forget_walls():
    """Start a fight with no opinion about where the walls are."""
    _walls.clear()
    _align["tried"] = None
    _align["from"] = None
    _align["pinned"] = False


def blocked_now():
    """Headings that failed recently enough to still be worth avoiding.

    Expiring them here rather than on a timer means the clock is read at the
    only moment it matters, and the set can never hold something stale.
    """
    cutoff = time.time() - WALL_MEMORY_MS / 1000.0
    for delta in [d for d, when in list(_walls.items()) if when < cutoff]:
        del _walls[delta]
    return set(_walls)


def settle_last_step():
    """Judge the previous step, now the server has had a tick to answer.

    It did not move us, so it is a wall. That is the only thing recorded
    here: a heading is never CHOSEN while it is remembered, so a step that
    works can only ever be one this function has no opinion about, and
    "clear it on success" would be a line that can never run. Forgetting is
    WALL_MEMORY_MS's job and nothing else's.
    """
    delta = _align["tried"]
    if delta is None:
        return
    _align["tried"] = None
    if (Player.Position.X, Player.Position.Y) == _align["from"]:
        _walls[delta] = time.time()


def take_step(delta):
    """One step, remembered so a wall can be noticed on the NEXT call."""
    _align["from"] = (Player.Position.X, Player.Position.Y)
    _align["tried"] = delta
    return step(DELTA_DIRECTION[delta])


def best_flee_offset(dx, dy, blocked=None):
    """The step that gains the most ground, ignoring the band and the line.

    Fleeing wants every tile it can get, and at low health the worst thing
    available is to spend the whole twenty seconds walking into one wall.
    """
    blocked = set(blocked or ())
    best = None
    for delta in [d for d in STEP_DELTAS if d not in blocked]:
        score = (-chebyshev(dx - delta[0], dy - delta[1]), delta)
        if best is None or score < best[0]:
            best = (score, delta)
    return None if best is None else best[1]


def correct_position(mob, prefer=None):
    """Take at most ONE step towards somewhere we can cast from.

    True once there is nothing left to correct - which includes being boxed
    in, because flailing at a wall is not a correction. One step per call is
    what makes this safe to run from inside a cast: it never blocks, and the
    caller comes back in KITE_TICK_MS.
    """
    settle_last_step()

    dx, dy = offset_to(mob)
    blocked = blocked_now()
    delta = best_step_offset(dx, dy, blocked=blocked, prefer=prefer)

    if delta is None:
        # Boxed in and still not where we want to be: every heading worth
        # taking has just failed. Say it ONCE - this is the "we get stuck
        # against a wall" case, and it should be visible rather than silent -
        # then cast from here until something moves.
        if blocked and not _align["pinned"] and position_status(mob) != "ready":
            _align["pinned"] = True
            log("Pinned against something - every way out of this tile is "
                "blocked. Casting from here until it moves.", HUE_WARN)
        return True

    _align["pinned"] = False
    take_step(delta)
    return False


def position_status(mob, needs_line=True):
    """What, if anything, is wrong with where we are standing.

        "ready"   cast away
        "band"    wrong distance - a cast from here is refused or wasted
        "line"    right distance, wrong line - the cast would simply miss

    The two faults are kept apart because they are not equally bad, and the
    fight treats them differently: it will never cast from outside the band,
    but after ALIGN_TIMEOUT_MS it WILL cast from off the line, because a
    wasted cast beats a fight that stands still until it times out.
    """
    dx, dy = offset_to(mob)
    gap = chebyshev(dx, dy)
    if band_penalty(gap) or gap > MAX_CAST_DISTANCE:
        return "band"
    if KEEP_ALIGNED and needs_line and not aligned(dx, dy):
        return "line"
    return "ready"


def spell_needs_line(spell):
    """Does this spell only fire along the eight headings?"""
    return bool(spell.get("line")) if spell else False


def hold_distance(mob):
    """One correction step. True if we are standing somewhere we can cast.

    "Somewhere we can cast" is two things now rather than one - inside the
    band AND on one of Nether Blast's eight lines - and both are corrected
    by the same single step. See best_step_offset.
    """
    if not correct_position(mob):
        Misc.Pause(MOVE_PAUSE_MS)
        return False
    return chebyshev(*offset_to(mob)) <= MAX_CAST_DISTANCE


def enforce_distance(serial):
    """Correct the standoff once, wherever we are called from.

    This parks you at DISTANCE_MAX - the FAR edge of the band - rather than
    anywhere inside it, and that matters against something that moves as fast
    as you do. Reacting only once the floor is already breached means the
    monster takes a tile, you take it back, it takes it again: the gap ends up
    sitting a tile INSIDE the floor permanently. Holding the far edge instead
    leaves a full tile of slack for it to eat before DISTANCE_MIN is touched.

    Safe to call in the middle of anything - it only ever takes a single step,
    and it settles once the gap is right rather than jittering. Returns False
    when the monster is gone or we are dead.
    """
    if Player.IsGhost:
        return False
    mob = Mobiles.FindBySerial(serial)
    if mob is None:
        return False
    correct_position(mob, prefer=DISTANCE_MAX)
    return True


def kite_pause(serial, milliseconds):
    """Wait, but keep holding the standoff the whole time.

    Every long pause in the fight goes through this. A plain Misc.Pause means
    the monster is free to walk into melee range while the script sits there
    doing nothing about it, which is exactly what "stay 5 tiles away at all
    times" rules out.
    """
    deadline = time.time() + max(0, milliseconds) / 1000.0
    while time.time() < deadline:
        if not enforce_distance(serial):
            return False
        Misc.Pause(KITE_TICK_MS)
    return True


def wait_for_cursor(serial, timeout_ms):
    """Wait for the targeting cursor WITHOUT standing still for it.

    Target.WaitForTarget blocks, so asking it for the whole timeout in one go
    would leave the standoff unmanaged for up to CAST_TIMEOUT_MS. Ask in short
    slices instead and correct the distance between each one.
    """
    deadline = time.time() + max(0, timeout_ms) / 1000.0
    while time.time() < deadline:
        if Target.WaitForTarget(KITE_TICK_MS, False):
            return True
        if not enforce_distance(serial):
            return False
    return Target.HasTarget()


def flee_from(mob):
    """Put real distance between us and it."""
    log("Breaking off - running to %d tiles." % FLEE_DISTANCE, HUE_BAD)
    deadline = time.time() + FLEE_TIMEOUT_MS / 1000.0
    while time.time() < deadline:
        fresh = Mobiles.FindBySerial(mob.Serial)
        if fresh is None:
            return True
        if distance_to(fresh) >= FLEE_DISTANCE:
            return True
        # Wall-aware, because this runs at low health and a flee that spends
        # its whole FLEE_TIMEOUT_MS pushing into one wall is how a character
        # dies.
        settle_last_step()
        delta = best_flee_offset(*offset_to(fresh), blocked=blocked_now())
        if delta is None:
            step_away_from(fresh)     # boxed in; try anything at all
        else:
            take_step(delta)
        Misc.Pause(MOVE_PAUSE_MS)
    return False


def distance_to_point(x, y):
    return max(abs(Player.Position.X - x), abs(Player.Position.Y - y))


def step_toward_point(x, y):
    dx = x - Player.Position.X
    dy = y - Player.Position.Y
    if dx == 0 and dy == 0:
        return False
    return step(direction_name(dx, dy))


def pathfind_to(x, y):
    try:
        route = PathFinding.Route()
        route.X = x
        route.Y = y
        route.MaxRetry = 2
        route.StopIfStuck = True
        route.IgnoreMobile = True
        route.UseResync = True
        route.DebugMessage = False
        return PathFinding.Go(route)
    except Exception as exc:
        debug("Pathfinding failed: %s" % exc, HUE_WARN)
        return False


def walk_to_point(x, y, tolerance, timeout_ms, label="destination"):
    """Walk to a tile. True if we got within `tolerance`.

    Pathfinds while far away and single-steps once close, because PathFinding
    refuses a tile that something is standing on - and a corpse tile very often
    has something on it.
    """
    deadline = time.time() + timeout_ms / 1000.0
    last = None
    stuck = 0

    while time.time() < deadline:
        if Player.IsGhost:
            return False
        gap = distance_to_point(x, y)
        if gap <= tolerance:
            return True

        if gap > PATHFIND_MIN_DIST:
            pathfind_to(x, y)
        else:
            step_toward_point(x, y)

        here = (Player.Position.X, Player.Position.Y)
        if here == last:
            stuck += 1
            if stuck >= STUCK_LIMIT:
                debug("Stuck walking to %s at %d tiles." % (label, gap),
                      HUE_WARN)
                return gap <= tolerance + 1
        else:
            stuck = 0
            last = here
        Misc.Pause(MOVE_PAUSE_MS)

    debug("Timed out walking to %s." % label, HUE_WARN)
    return distance_to_point(x, y) <= tolerance


# =============================================================================
# LOOTING
# =============================================================================

def corpse_still_there(serial):
    """Is that corpse still on the ground?

    Asked through the same corpse scan that FOUND it, not through
    Items.FindBySerial. A serial lookup on a ground item comes back empty often
    enough that trusting it meant the script decided the corpse was already
    looted and returned without ever saying the grab command.
    """
    for corpse in corpses_in_range():
        if corpse.Serial == serial:
            return True
    try:
        return Items.FindBySerial(serial) is not None
    except Exception:
        return False


def loot_corpse(corpse):
    """Get to the corpse and say the shard's grab command over it.

    THE COMMAND IS ALWAYS SAID AT LEAST ONCE. An earlier version checked
    whether the corpse was still there first and skipped the command when the
    lookup came back empty - which is how it ended up never saying [grab at
    all. A failed lookup is not proof the corpse is gone, the same trap as
    treating a vanished mobile as a dead one.

    The corpse disappearing afterwards is the success signal.
    """
    if not LOOT_CORPSE:
        return False

    serial = corpse.Serial
    x, y = corpse.Position.X, corpse.Position.Y
    log("Looting the corpse at %d, %d." % (x, y), HUE_INFO)

    if not walk_to_point(x, y, LOOT_DISTANCE, LOOT_APPROACH_TIMEOUT, "corpse"):
        # Not fatal. The grab command has reach, so say it anyway from
        # wherever we got to rather than walking away from the loot.
        log("Could not get within %d tiles of the corpse - trying the grab "
            "from %d tiles anyway." % (LOOT_DISTANCE, distance_to_point(x, y)),
            HUE_WARN)

    for attempt in range(1, LOOT_RETRIES + 1):
        say(LOOT_COMMAND)
        debug("Said %r (%d/%d)." % (LOOT_COMMAND, attempt, LOOT_RETRIES))
        Misc.Pause(LOOT_RESULT_MS)

        if not corpse_still_there(serial):
            log("Corpse is gone - loot taken.", HUE_GOOD)
            return True

    log("Said %r %d times and the corpse is still there. Whatever is left is "
        "not on your grab list - carrying on."
        % (LOOT_COMMAND, LOOT_RETRIES), HUE_WARN)
    return False


def strip_amount(name):
    """"3 chests" -> "chests". A stack's name carries its count."""
    return re.sub(r"^\s*[\d,]+\s+", "", name or "").strip()


def spaced(text):
    """Split the lower/digit -> upper seam in a concatenated tooltip.

    Tooltip properties arrive with no separator between one value and the next
    label, so "BelongingsWeight: 8 Stones" needs breaking apart before any
    word-boundary match will see "Belongings".
    """
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text or "")


def item_text(item, want_tooltip=True):
    """Everything readable about an item, lowercased: its Name AND its tooltip.

    THE NAME ALONE IS NOT ENOUGH, and this is what kept the chests in the pack.
    Item.Name is frequently EMPTY for something that has just arrived - the
    client has not asked for its properties yet - so a name-only match silently
    skipped exactly the chest that had only just dropped. The Item Inspector
    shows a name because opening it requests the properties; the script has to
    ask for them itself.

    The tooltip's first line carries the real name:

        A Glimmering Chest Of Belongings
        Weight: 8 Stones
        Contents: 5/125 Items, 7 Stones
        Level 1
    """
    parts = []
    try:
        parts.append(str(getattr(item, "Name", "") or ""))
    except Exception:
        pass

    if want_tooltip:
        try:
            Items.WaitForProps(item, PROPS_TIMEOUT_MS)
            for line in (Items.GetPropStringList(item) or []):
                parts.append(str(line or ""))
        except Exception:
            pass

    return spaced(" | ".join(p for p in parts if p)).lower()


def refresh_backpack(tries=3):
    """Re-OPEN the backpack so its Contains list is current. The Item, or None.

    This is the difference between seeing a chest that just arrived and not
    seeing it. Player.Backpack.Contains is a SNAPSHOT taken when the container
    was opened - it does not update as things drop into the pack, so waiting on
    it alone kept returning the pre-kill contents and the sweep found nothing
    to do. Re-opening is the only real refresh; asking a different way returns
    the same stale opinion.
    """
    backpack = Player.Backpack
    if backpack is None:
        return None
    serial = int(backpack.Serial)
    for _ in range(max(1, tries)):
        try:
            Items.UseItem(serial)
            Items.WaitForContents(serial, CONTENTS_TIMEOUT_MS)
        except Exception:
            pass
        Misc.Pause(PACK_SETTLE_MS)
        fresh = Items.FindBySerial(serial)
        if fresh is not None and list(getattr(fresh, "Contains", None) or []):
            return fresh
    return Items.FindBySerial(serial) or backpack


def pack_items(refresh=False):
    """Everything directly in the backpack. [] if it cannot be read.

    `refresh=True` re-opens the pack first. Done ONCE per sweep rather than per
    item: re-opening pops the container window each time.
    """
    backpack = refresh_backpack() if refresh else Player.Backpack
    if backpack is None:
        return []
    return list(getattr(backpack, "Contains", None) or [])


def find_trash_bag():
    """The trash bag, by serial first then by graphic and hue."""
    if TRASH_BAG_SERIAL:
        bag = Items.FindBySerial(TRASH_BAG_SERIAL)
        if bag is not None:
            return bag
        log("Trash bag serial 0x%X did not resolve - looking by graphic."
            % TRASH_BAG_SERIAL, HUE_WARN)
    for item in pack_items():
        try:
            if int(item.ItemID) != TRASH_BAG_ID:
                continue
            if TRASH_BAG_HUE >= 0 and int(item.Hue) != TRASH_BAG_HUE:
                continue
        except Exception:
            continue
        return item
    return None


def item_level(item, tries=3):
    """The "Level N" line from the tooltip, or None.

    Retried, because this is now a CONDITION for binning rather than just
    something for the log: with the graphic no longer pinned, "Level N" is one
    of the checks separating a reward chest from anything else that happens to
    share the name. A tooltip that has not arrived yet would otherwise read as
    "not a reward chest" and the chest would be skipped for good.

    A skip is still the safe direction to fail in, and trash_junk says so out
    loud when it happens.
    """
    for attempt in range(max(1, tries)):
        try:
            Items.WaitForProps(item, PROPS_TIMEOUT_MS)
            blob = " ".join(str(l or "") for l in
                            (Items.GetPropStringList(item) or []))
        except Exception:
            blob = ""
        # TOOLTIP PROPERTIES ARRIVE CONCATENATED - "...7 StonesLevel 1" -
        # and \b finds no boundary between "s" and "L", so the level was
        # invisible on exactly the lines that carry it. A space at each
        # lower/digit -> upper seam first. See CLAUDE.md.
        blob = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", blob)
        match = re.search(r"\blevel\s*:?\s*(\d+)", blob, re.I)
        if match:
            return int(match.group(1))
        if blob and attempt + 1 < tries:
            Misc.Pause(200)         # it loaded, but without a Level line yet
    return None


def trash_entry_for(item, bag_serial):
    """The TRASH_ITEMS entry this item matches, or None.

    BOTH the graphic and the name have to match. The graphic is what actually
    separates the lootable chest (0x09AB) from the order runner's storage
    chests (0x0E41) - they share a name, and one of them shares a hue too.
    """
    try:
        serial = int(item.Serial)
        item_id = int(item.ItemID)
        hue = int(item.Hue)
    except Exception:
        return None

    if serial == bag_serial:
        return None                     # never bin the bag itself
    if serial in TRASH_NEVER_SERIALS:
        log("refusing to touch 0x%X - it is on TRASH_NEVER_SERIALS" % serial,
            HUE_WARN)
        return None

    if item_id in TRASH_NEVER_IDS:
        return None                     # the storage chest graphic

    # The cheap look first: Name only, no property request. Most of a 69-item
    # pack is ordinary loot and can be rejected on that alone.
    cheap = item_text(item, want_tooltip=False)

    # Then the real look, but only where it can pay off - an item whose Name
    # has not loaded yet, or a container, which is what these chests are. That
    # keeps the sweep from asking the server for 69 tooltips every few seconds.
    blob = None

    for entry in TRASH_ITEMS:
        wanted_ids = [int(i) for i in entry.get("ids", []) or []]
        if wanted_ids and item_id not in wanted_ids:
            continue
        wanted_hue = int(entry.get("hue", -1))
        if wanted_hue >= 0 and hue != wanted_hue:
            continue

        wanted_name = str(entry.get("name", "")).strip().lower()
        if not wanted_name:
            continue                    # the name is never optional

        if wanted_name in cheap:
            return entry

        unnamed = not strip_amount(getattr(item, "Name", "") or "").strip()
        is_container = bool(getattr(item, "IsContainer", False))
        if not (unnamed or is_container):
            continue

        if blob is None:
            blob = item_text(item)      # asks for the properties, once
        if wanted_name in blob:
            return entry
    return None


def context_labels(item):
    """The item's right-click menu as a list of labels, or []."""
    try:
        entries = Misc.WaitForContext(item, CONTEXT_TIMEOUT_MS, False)
    except TypeError:
        entries = Misc.WaitForContext(item, CONTEXT_TIMEOUT_MS)
    except Exception as err:
        log("could not read the context menu: %s" % err, HUE_WARN)
        return []
    out = []
    for entry in list(entries or []):
        text = str(getattr(entry, "Entry", entry) or "").strip()
        if text:
            out.append(text)
    return out


def context_is_blocked(label):
    low = (label or "").lower()
    for banned in CONTEXT_NEVER:
        if banned.strip().lower() in low:
            return True
    return False


def pick_context(labels, wanted):
    """Choose a menu label. EXACT match first, guarded substring second.

    An exact hit is always honoured - it was configured deliberately. The
    substring fallback exists because shards reword entries, but it refuses
    anything on CONTEXT_NEVER: a key's menu can carry something that empties
    or destroys its contents right beside the entry you want.
    """
    for want in wanted:
        target = (want or "").strip().lower()
        for label in labels:
            if (label or "").strip().lower() == target:
                return label
    for want in wanted:
        target = (want or "").strip().lower()
        if not target:
            continue
        for label in labels:
            if target in (label or "").lower():
                if context_is_blocked(label):
                    log("  refusing %r - it matches CONTEXT_NEVER." % label,
                        HUE_WARN)
                    continue
                return label
    return None


def find_master_key():
    """The master key, by serial if one is set, else by graphic and hue."""
    if MASTER_KEY_SERIAL:
        key = Items.FindBySerial(MASTER_KEY_SERIAL)
        if key is not None:
            return key
        log("master key serial 0x%X did not resolve - looking by graphic."
            % MASTER_KEY_SERIAL, HUE_WARN)
    for item in pack_items():
        try:
            if int(item.ItemID) != MASTER_KEY_ID:
                continue
            if MASTER_KEY_HUE >= 0 and int(item.Hue) != MASTER_KEY_HUE:
                continue
        except Exception:
            continue
        return item
    return None


def master_key_take(what):
    """Press the master key's "take what is in my pack" entry once.

    True only if a reply was actually SENT. No key, no menu, or none of
    MASTER_KEY_CONTEXT on it are all False - and nothing is pressed on a
    guess, because a key's menu carries entries that empty or destroy its
    contents right beside the one wanted.

    Whether anything moved is not checked here: the caller is about to bin the
    chest either way, and the key is known not to empty one completely.
    """
    key = find_master_key()
    if key is None:
        log("Master key not found (id 0x%04X, hue 0x%04X) - nothing stored "
            "from %s." % (MASTER_KEY_ID, MASTER_KEY_HUE, what), HUE_WARN)
        return False

    labels = context_labels(key)
    if not labels:
        log("The master key showed no context menu - nothing stored from %s."
            % what, HUE_WARN)
        return False

    choice = pick_context(labels, MASTER_KEY_CONTEXT)
    if choice is None:
        log("None of %s is on the master key's menu, so NOTHING was pressed. "
            "Add the right wording to MASTER_KEY_CONTEXT - the menu offers: %s"
            % (MASTER_KEY_CONTEXT, " | ".join(labels)), HUE_BAD)
        return False

    log("  master key: %r, for %s" % (choice, what))
    Misc.ContextReply(key, choice)      # the real label, not the search string
    Misc.Pause(TRASH_MOVE_PAUSE_MS)
    return True


def give_to_master_key(announce=True):
    """Let the master key take the chests out of the pack. How many went.

    Nothing is destroyed here - this is the alternative to the trash bag.

    The count is taken before and after and diffed, because the menu entry can
    be answered and do nothing at all; "the reply was sent" is not evidence
    that anything moved.
    """
    key = find_master_key()
    if key is None:
        if announce:
            log("Master key not found (id 0x%04X, hue 0x%04X) - nothing "
                "handed over. Set MASTER_KEY_SERIAL if it is not in your pack."
                % (MASTER_KEY_ID, MASTER_KEY_HUE), HUE_WARN)
        return 0

    before = len(find_chests())
    if not before:
        return 0

    labels = context_labels(key)
    if not labels:
        log("The master key showed no context menu.", HUE_WARN)
        return 0
    log("  master key menu: %s" % " | ".join(labels))

    choice = pick_context(labels, MASTER_KEY_CONTEXT)
    if choice is None:
        log("None of %s is on the master key's menu, so NOTHING was pressed. "
            "Add the right wording to MASTER_KEY_CONTEXT - the menu offers: %s"
            % (MASTER_KEY_CONTEXT, " | ".join(labels)), HUE_BAD)
        return 0

    log("  handing %d chest(s) to the master key with %r" % (before, choice))
    Misc.ContextReply(key, choice)      # the real label, not the search string
    Misc.Pause(TRASH_MOVE_PAUSE_MS)
    refresh_backpack()

    after = len(find_chests())
    taken = max(0, before - after)
    if taken:
        log("  the master key took %d chest(s)." % taken, HUE_GOOD)
    else:
        log("  the master key took nothing - %d chest(s) still in the pack."
            % after, HUE_WARN)
    return taken


def find_chests():
    """Every chest in the pack that the configured entries match."""
    bag = find_trash_bag()
    bag_serial = int(bag.Serial) if bag is not None else 0
    found = []
    for item in pack_items():
        if trash_entry_for(item, bag_serial) is not None:
            found.append(item)
    return found


def handle_chests(announce=True):
    """Deal with any chests in the pack, however CHEST_ACTION says to.

    One entry point so the caller never has to know which mode is set.
    """
    if CHEST_ACTION == "trash":
        return trash_junk(announce=announce)
    if CHEST_ACTION == "key":
        refresh_backpack()
        return give_to_master_key(announce=announce)
    return 0


def trash_junk(announce=True):
    """Move the configured junk out of the pack and into the trash bag.

    `announce` False keeps a routine polled sweep quiet when there is nothing
    to do - it still reports anything it actually bins.

    An ALLOWLIST. The bag deletes what it holds after thirty seconds, so
    nothing is moved on a guess: an item has to match a TRASH_ITEMS entry on
    both graphic and name, be sitting in the BACKPACK, and not be on
    TRASH_NEVER_SERIALS.

    Every move is verified. An item that did not actually change container
    stops the sweep rather than being counted - otherwise a move the server
    refused would loop on the same item until the cap ran out.
    """
    if not TRASH_ENABLED or not TRASH_ITEMS:
        return 0

    # Re-open the pack ONCE up front. Without this the sweep reads the
    # snapshot from before the kill and reports nothing to do.
    refresh_backpack()

    bag = find_trash_bag()
    if bag is None:
        if announce:
            log("Trash bag not found (serial 0x%X, id 0x%04X) - nothing "
                "binned." % (TRASH_BAG_SERIAL, TRASH_BAG_ID), HUE_WARN)
        return 0
    bag_serial = int(bag.Serial)

    binned = 0
    skipped = set()         # ruled out this sweep; do not re-examine them
    for _ in range(TRASH_MAX_PER_SWEEP):
        junk = None
        entry = None
        level = None
        for item in pack_items():
            try:
                if int(getattr(item, "Container", 0) or 0) == bag_serial:
                    continue            # already inside it
                serial = int(item.Serial)
            except Exception:
                continue
            if serial in skipped:
                continue                # already ruled out this sweep

            found = trash_entry_for(item, bag_serial)
            if found is None:
                continue

            if found.get("require_level"):
                found_level = item_level(item)
                if found_level is None:
                    # Named right but no "Level N" in the tooltip. Said out
                    # loud rather than passed over: either the tooltip never
                    # arrived, or this is something else wearing the name -
                    # and both are worth knowing about.
                    log("  %s 0x%X has no 'Level N' in its tooltip - LEFT "
                        "ALONE. Set require_level False to bin it anyway."
                        % (found.get("label", "item"), serial), HUE_WARN)
                    skipped.add(serial)
                    continue
                level = found_level
            else:
                # One cheap look, for the log only. Nothing hangs on it, so a
                # tooltip that has not arrived costs a nicer message and
                # nothing more.
                level = item_level(item, tries=1)

            junk, entry = item, found
            break
        if junk is None:
            break

        serial = int(junk.Serial)
        label = entry.get("label", "item")
        if level is not None:
            label = "%s (Level %d)" % (label, level)

        # THE MASTER KEY GETS FIRST REFUSAL on the levels that are worth
        # keeping. It stores what it stores; the chest is binned afterwards
        # either way, with whatever the key left inside it.
        if level is not None and level in KEY_CHEST_LEVELS:
            if not master_key_take(label):
                if KEY_REQUIRED_BEFORE_TRASH:
                    log("  %s LEFT IN THE PACK - the key could not be "
                        "pressed, and binning it now would destroy what the "
                        "key was meant to store. Trying again next sweep."
                        % label, HUE_BAD)
                    skipped.add(serial)
                    continue
                log("  the key could not be pressed for %s - binning it "
                    "anyway, because KEY_REQUIRED_BEFORE_TRASH is False."
                    % label, HUE_WARN)
            else:
                # The pack changed under us, and some keys swallow the chest
                # itself rather than its contents - in which case there is
                # nothing left to bin.
                refresh_backpack()
                still_here = None
                for item in pack_items():
                    try:
                        if int(item.Serial) == serial:
                            still_here = item
                            break
                    except Exception:
                        continue
                if still_here is None:
                    log("  the master key took %s outright - nothing left for "
                        "the bag." % label, HUE_GOOD)
                    binned += 1
                    continue
                junk = still_here

        Items.Move(junk, bag, -1)
        Misc.Pause(TRASH_MOVE_PAUSE_MS)

        moved = Items.FindBySerial(serial)
        still_out = (moved is not None and
                     int(getattr(moved, "Container", 0) or 0) != bag_serial)
        if still_out:
            log("  %s would not go into the trash bag - stopping." % label,
                HUE_WARN)
            break

        binned += 1
        log("  binned %s (0x%X)" % (label, serial), HUE_GOOD)
        refresh_backpack()      # the pack changed; the old snapshot is stale

    if binned:
        log("%d item(s) sent to the trash bag" % binned, HUE_GOOD)
    elif announce:
        # Nothing went. Say what IS in the pack rather than nothing at all - a
        # sweep that reports only "0 binned" costs a whole round trip to
        # diagnose, and this has already cost several.
        held = pack_items()
        log("nothing binned - %d item(s) in the pack" % len(held))
        for item in held[:12]:
            try:
                name = strip_amount(getattr(item, "Name", "") or "")
                log("    0x%08X id 0x%04X hue 0x%04X %s"
                    % (int(item.Serial), int(item.ItemID), int(item.Hue),
                       name or "(no name loaded)"))
            except Exception:
                continue
        if len(held) > 12:
            log("    ... and %d more" % (len(held) - 12))
    return binned


_last_trash_sweep = [0.0]


def maybe_trash():
    """Sweep on a timer. Returns how many were binned.

    The post-kill sweep is not enough on its own: a chest can turn up while
    standing about waiting for the next spawn, and it would then sit in the
    pack until something else died. This is what makes "it goes as soon as it
    arrives" true.

    Quiet when there is nothing to do, or an idle night would be a wall of
    "nothing to bin".
    """
    if not TRASH_ENABLED:
        return 0
    now = time.time()
    if now - _last_trash_sweep[0] < (TRASH_POLL_MS / 1000.0):
        return 0
    _last_trash_sweep[0] = now
    return handle_chests(announce=False)


def return_to_camp():
    """Walk back to where the script was started.

    Kiting moves us during the fight and the corpse is somewhere else again,
    so without this the camp creeps away from the spot the player chose.
    """
    if not RETURN_TO_CAMP or _camp is None:
        return True
    x, y = _camp
    if distance_to_point(x, y) <= CAMP_TOLERANCE:
        return True
    log("Returning to camp at %d, %d." % (x, y), HUE_INFO)
    ok = walk_to_point(x, y, CAMP_TOLERANCE, CAMP_RETURN_TIMEOUT, "camp")
    if not ok:
        log("Could not get back to camp - carrying on from here.", HUE_WARN)
    return ok


# =============================================================================
# FINDING THE MONSTER
# =============================================================================

def name_matches(mob):
    """The NAME decides. A matching body is not enough to act on."""
    name = mob.Name
    if not name:
        try:
            Mobiles.WaitForProps(mob, TARGET_PROPS_MS)
            fresh = Mobiles.FindBySerial(mob.Serial)
            if fresh is not None:
                name = fresh.Name
        except Exception:
            pass
    if not name:
        return False
    return TARGET_NAME.strip().lower() in name.lower()


def find_target():
    """The monster, or None. Nearest first if several are up."""
    f = Mobiles.Filter()
    f.Enabled = True
    f.RangeMax = SCAN_RANGE          # never leave this unset
    f.CheckIgnoreObject = False
    for body in TARGET_BODIES:
        f.Bodies.Add(body)

    try:
        found = Mobiles.ApplyFilter(f) or []
    except Exception as exc:
        debug("Scan failed: %s" % exc, HUE_WARN)
        return None

    candidates = []
    for mob in found:
        if TARGET_NOTORIETY is not None:
            try:
                if mob.Notoriety != TARGET_NOTORIETY:
                    continue
            except Exception:
                pass
        if not name_matches(mob):
            continue
        candidates.append(mob)

    if not candidates:
        return None
    candidates.sort(key=distance_to)
    return candidates[0]


def mobile_present(serial):
    """Is the monster still in Razor's mobile list?

    NOT the same question as "is it alive". It also goes missing when it walks
    out of range or line of sight, which is why this is only ever one half of
    the death check.
    """
    return Mobiles.FindBySerial(serial) is not None


def corpses_in_range():
    """Every corpse on the ground near us."""
    out = []
    try:
        f = Items.Filter()
        f.Enabled = True
        f.RangeMax = CORPSE_SEARCH_RANGE      # never leave this unset
        f.OnGround = 1
        found = Items.ApplyFilter(f) or []
    except Exception as exc:
        debug("Corpse scan failed: %s" % exc, HUE_WARN)
        return out

    for item in found:
        try:
            is_corpse = item.ItemID in CORPSE_IDS
            if not is_corpse:
                is_corpse = bool(getattr(item, "IsCorpse", False))
            if is_corpse:
                out.append(item)
        except Exception:
            continue
    return out


def snapshot_corpses():
    """Serials of the corpses already lying here BEFORE the fight starts.

    Without this the script would read the previous kill's corpse - they last
    for minutes - and declare the fresh spawn dead the instant it engaged.
    """
    known = {}
    for corpse in corpses_in_range():
        known[corpse.Serial] = True
    if known:
        debug("%d corpse(s) already here; they will not count as a kill."
              % len(known))
    return known


def corpse_matches(item, body):
    """Is this corpse the monster's? Name or body value, either will do."""
    try:
        name = (item.Name or "").lower()
    except Exception:
        name = ""

    if CORPSE_NAME_HINT and CORPSE_NAME_HINT.strip().lower() in name:
        return True

    # A corpse's Amount carries the body of whatever died - 741 is 0x2E5.
    if CORPSE_MATCH_BODY and body:
        try:
            if item.Amount == body:
                return True
        except Exception:
            pass
    return False


def find_new_corpse(known, body):
    """A corpse that was NOT here when the fight began. The proof of a kill."""
    for corpse in corpses_in_range():
        if corpse.Serial in known:
            continue
        if corpse_matches(corpse, body):
            return corpse
    return None


# =============================================================================
# CASTING
# =============================================================================

def clear_cursor():
    """Drop a stale cursor before every cast.

    Target.WaitForTarget returns True for a cursor that is ALREADY open, so a
    leaked one silently swallows the next TargetExecute and the cast looks like
    it simply did nothing.
    """
    try:
        Target.ClearQueue()
        if Target.HasTarget():
            Target.Cancel()
            Misc.Pause(200)
            Target.ClearQueue()
        return not Target.HasTarget()
    except Exception:
        return False


def start_cast(spell):
    """Begin the cast, no target attached. Returns False if it could not."""
    name = spell["name"]
    school = (spell.get("school") or "auto").strip().lower()

    try:
        if school in SCHOOLS:
            getattr(Spells, SCHOOLS[school])(name)
        else:
            Spells.Cast(name)
        return True
    except Exception as exc:
        log("Could not cast %r (%s)." % (name, exc), HUE_BAD)
        log("Check the spell name and its \"school\" in section 2.", HUE_WARN)
        return False


def cast_at(spell, mob):
    """Cast one spell at the monster. Returns "ok", "range", "mana" or "fail".

    Deliberately casts WITHOUT a target and answers the cursor by hand. The
    built-in one-shot target form is documented as unreliable on free shards,
    and the manual sequence - clear the cursor, cast, wait, settle, answer - is
    the one confirmed working on this shard.
    """
    if spell.get("mana") and Player.Mana < spell["mana"]:
        return "mana"

    if not clear_cursor():
        log("A target cursor is stuck open; cannot cast cleanly.", HUE_BAD)
        return "fail"

    new_lines()                       # start this cast with a clean read
    if not start_cast(spell):
        return "fail"

    # Kites while it waits - the monster keeps walking during the cast.
    if not wait_for_cursor(mob.Serial, CAST_TIMEOUT_MS):
        said = lines_match(new_lines(), MSG_NO_MANA)
        clear_cursor()                # or it survives into the next cast
        if said:
            return "mana"
        debug("%s: no target cursor appeared." % spell["name"], HUE_WARN)
        return "fail"

    kite_pause(mob.Serial, CAST_SETTLE_MS)

    mode = (spell.get("target") or "mobile").strip().lower()
    fresh = Mobiles.FindBySerial(mob.Serial)
    if fresh is None:
        clear_cursor()
        return "ok"                   # it died mid-cast; nothing to aim at

    try:
        if mode == "location":
            Target.TargetExecute(fresh.Position.X, fresh.Position.Y,
                                 fresh.Position.Z)
        else:
            Target.TargetExecute(fresh.Serial)
    except Exception as exc:
        log("Targeting failed (%s)." % exc, HUE_BAD)
        clear_cursor()
        return "fail"

    # Recovery between casts is the longest window of the lot, so it kites too.
    kite_pause(mob.Serial, AFTER_CAST_MS)

    lines = new_lines()
    if lines_match(lines, MSG_OUT_OF_RANGE):
        return "range"
    if lines_match(lines, MSG_NO_MANA):
        return "mana"
    if lines_match(lines, MSG_FIZZLE):
        return "fail"
    return "ok"


def wait_for_mana(spell, mob):
    """Hold position and distance until there is mana for the next cast."""
    need = spell.get("mana") or 0
    if not WAIT_FOR_MANA or Player.Mana >= need:
        return Player.Mana >= need

    log("Out of mana - holding at range until it comes back.", HUE_WARN)
    deadline = time.time() + MANA_WAIT_TIMEOUT_MS / 1000.0
    while time.time() < deadline:
        if Player.IsGhost:
            return False
        fresh = Mobiles.FindBySerial(mob.Serial)
        if fresh is None:
            return False
        hold_distance(fresh)          # keep kiting rather than standing still
        if Player.Mana >= need:
            return True
        Misc.Pause(FIGHT_POLL_MS)
    log("Still no mana after %d seconds." % (MANA_WAIT_TIMEOUT_MS / 1000),
        HUE_BAD)
    return False


# =============================================================================
# DISCORDANCE  -  modelled on FillTameDeeds.py's Peacemaking, which works
# =============================================================================

def find_instrument():
    """An instrument in the pack, or None.

    Checked BEFORE the skill is used, because without one Discordance fails
    with no message whatsoever: the script would play, wait, see nothing and
    report a plain failure for ever. That silence is the whole reason this
    function exists.
    """
    backpack = Player.Backpack
    if backpack is None:
        return None
    for item in list(getattr(backpack, "Contains", None) or []):
        try:
            if int(item.ItemID) in INSTRUMENT_IDS:
                return item
        except Exception:
            continue
    return None


def discord_unknown(seen):
    """Say what the server said when none of the fragments matched it.

    The wording in section 2B is UNCONFIRMED, so the failure that matters is
    not "the song failed" but "this script cannot tell what happened". One
    run with this in the journal is enough to fix it.
    """
    lines = [line for line in seen if line.strip()]
    if not lines:
        return
    log("Discordance: none of the DISCORD_MSG_* fragments matched. The "
        "server said:", HUE_WARN)
    for line in lines[-6:]:
        log("    %s" % line, HUE_WARN)
    log("  Put a distinctive piece of the right line into the matching "
        "DISCORD_MSG_* list in section 2B and it will be understood.",
        HUE_WARN)


def discord_target(serial):
    """Play Discordance at the monster. What happened, as a word.

        "discorded"     it worked, or it was already in discord
        "hopeless"      it can never be discorded - stop trying
        "failed"        this attempt failed; another may work
        "noinstrument"  nothing in the pack to play
        "lost"          the monster is gone

    TWO CURSORS ARE POSSIBLE. The server remembers which instrument you play
    and only asks "What instrument shall you play?" when that one is not in
    your pack, so the picker is answered if it appears and ignored when it
    does not. Straight from FillTameDeeds.py, where both paths are confirmed.

    KITES THROUGHOUT, like every other wait in this fight. Playing takes a
    couple of seconds and the monster walks for all of them, so standing
    still for the song would hand it the melee range the whole script exists
    to deny it.
    """
    if find_instrument() is None:
        return "noinstrument"
    if Mobiles.FindBySerial(serial) is None:
        return "lost"
    if not clear_cursor():
        log("A target cursor is stuck open; cannot play cleanly.", HUE_BAD)
        return "failed"

    new_lines()                       # drop stale lines; read from here on
    seen = []

    try:
        Player.UseSkill(DISCORD_SKILL)
    except Exception as exc:
        log("Could not use %r (%s). Check DISCORD_SKILL, or set "
            "DISCORD_ENABLED = False." % (DISCORD_SKILL, exc), HUE_BAD)
        return "failed"

    if not wait_for_cursor(serial, CAST_TIMEOUT_MS):
        clear_cursor()
        return "lost" if Mobiles.FindBySerial(serial) is None else "failed"

    # If THIS cursor is the instrument picker, answer it with the instrument
    # and wait for the second one - the cursor that asks who to play at.
    seen.extend(new_lines())
    if lines_match(seen, [DISCORD_PICK_INSTRUMENT]):
        instrument = find_instrument()
        if instrument is None:
            clear_cursor()
            return "noinstrument"
        Target.TargetExecute(int(instrument.Serial))
        kite_pause(serial, DISCORD_SETTLE_MS)
        if not wait_for_cursor(serial, CAST_TIMEOUT_MS):
            clear_cursor()
            return "failed"

    if Mobiles.FindBySerial(serial) is None:
        clear_cursor()
        return "lost"
    try:
        Target.TargetExecute(serial)
    except Exception as exc:
        log("Could not aim the song (%s)." % exc, HUE_BAD)
        clear_cursor()
        return "failed"

    deadline = time.time() + DISCORD_RESULT_MS / 1000.0
    while time.time() < deadline:
        if not enforce_distance(serial):
            return "lost"
        seen.extend(new_lines())
        if (lines_match(seen, DISCORD_MSG_SUCCESS)
                or lines_match(seen, DISCORD_MSG_ALREADY)):
            return "discorded"
        if lines_match(seen, DISCORD_MSG_HOPELESS):
            return "hopeless"
        if lines_match(seen, DISCORD_MSG_NO_INSTRUMENT):
            return "noinstrument"
        if lines_match(seen, DISCORD_MSG_FAILED):
            return "failed"
        Misc.Pause(KITE_TICK_MS)

    clear_cursor()
    discord_unknown(seen)
    return "failed"


def discord_due(state):
    """Is it time to play Discordance? `state` is the fight's own record."""
    if not DISCORD_ENABLED or state["done"]:
        return False
    if not state["landed"]:
        return state["tries"] < max(1, DISCORD_ATTEMPTS)
    if DISCORD_RECAST_MS <= 0:
        return False
    return (time.time() - state["at"]) * 1000.0 >= DISCORD_RECAST_MS


def play_discord(state, serial):
    """One attempt, and what it means for the rest of the fight.

    Answers the word discord_target gave, which the fight does NOT act on:
    the song is an advantage to take, never a gate to put the kill behind,
    and a monster that went away is caught at the top of the fight loop like
    any other - the only place in this script that decides it is gone. The
    word is here to be read in a test and in the log.
    """
    state["tries"] += 1
    result = discord_target(serial)
    state["at"] = time.time()

    if result == "discorded":
        state["landed"] = True
        state["tries"] = 0            # so a recast gets its own attempts
        log("%s is discorded." % TARGET_NAME, HUE_GOOD)
    elif result == "hopeless":
        state["done"] = True
        log("It cannot be discorded - fighting it as it is.", HUE_WARN)
    elif result == "noinstrument":
        state["done"] = True
        log("No instrument in your pack, so Discordance does nothing - it "
            "fails silently without one. Carry a lute or drums, or set "
            "DISCORD_ENABLED = False.", HUE_WARN)
    elif result == "failed":
        debug("Discordance attempt %d of %d failed."
              % (state["tries"], max(1, DISCORD_ATTEMPTS)), HUE_WARN)
        if state["tries"] >= max(1, DISCORD_ATTEMPTS):
            state["done"] = True
            log("Discordance did not take in %d attempts - getting on with "
                "the fight." % state["tries"], HUE_WARN)
    return result


# =============================================================================
# THE FIGHT
# =============================================================================

def hits_percent():
    try:
        if Player.HitsMax > 0:
            return 100.0 * Player.Hits / Player.HitsMax
    except Exception:
        pass
    return 100.0


def should_flee():
    return FLEE_AT_HITS_PERCENT > 0 and hits_percent() < FLEE_AT_HITS_PERCENT


def fight(mob):
    """Work one monster until it dies, we break off, or time runs out."""
    serial = mob.Serial
    body = mob.Body
    log("Engaging %s at %d tiles." % (mob.Name or "target", distance_to(mob)),
        HUE_GOOD)

    # Anything already on the floor is last spawn's, and must never be read as
    # proof that THIS one died.
    known_corpses = snapshot_corpses()

    deadline = time.time() + FIGHT_TIMEOUT_MS / 1000.0
    opened = False
    last_opener = 0.0
    missing_since = None
    discord = {"tries": 0, "landed": False, "done": False, "at": 0.0}
    forget_walls()            # last fight's walls were somewhere else
    align_since = None
    align_said = False

    while time.time() < deadline:
        if Player.IsGhost:
            log("You are dead. Stopping.", HUE_BAD)
            return "dead"

        # A corpse is the ONLY thing that counts as a kill.
        corpse = find_new_corpse(known_corpses, body)
        if corpse is not None:
            global _last_corpse
            _last_corpse = corpse
            log("%s is dead - corpse confirmed (%s)."
                % (TARGET_NAME, corpse.Name or "0x%X" % corpse.Serial),
                HUE_GOOD)
            return "killed"

        current = Mobiles.FindBySerial(serial)
        if current is None:
            # Gone from the mobile list. That is NOT death - it also happens
            # when it steps out of range or behind something. Wait a moment for
            # a corpse to settle the question.
            if missing_since is None:
                missing_since = time.time()
                debug("Lost sight of it - waiting for a corpse to confirm.",
                      HUE_WARN)
            elif (time.time() - missing_since) * 1000.0 >= CORPSE_GRACE_MS:
                log("It vanished and left no corpse - not dead, just out of "
                    "sight. Going back to waiting.", HUE_WARN)
                return "lost"
            Misc.Pause(FIGHT_POLL_MS)
            continue

        missing_since = None

        if should_flee():
            log("Health %.0f%% - below FLEE_AT_HITS_PERCENT." % hits_percent(),
                HUE_BAD)
            flee_from(current)
            return "fled"

        # THE SONG FIRST, before a spell is ever cast at it. Whatever it
        # answers the fight carries straight on - see play_discord.
        if discord_due(discord):
            play_discord(discord, serial)
            continue

        # Which spell is next decides how fussy the positioning has to be,
        # so it is chosen BEFORE the position is judged rather than after.
        want_opener = not opened or (
            OPENER_RECAST_MS > 0 and
            (time.time() - last_opener) * 1000.0 >= OPENER_RECAST_MS)

        spell = SPELL_OPENER if want_opener else SPELL_ATTACK

        # Position: no point casting from the wrong range, and with a spell
        # that only fires on eight headings, no point casting off them.
        status = position_status(current, spell_needs_line(spell))
        if status == "band":
            align_since = None
            hold_distance(current)
            continue
        if status == "line":
            # Give it a bounded while to line up, then cast anyway. A cast
            # that misses costs mana; a fight that never casts costs the
            # whole FIGHT_TIMEOUT_MS, and walls are real in Covetous.
            if align_since is None:
                align_since = time.time()
            if (time.time() - align_since) * 1000.0 < ALIGN_TIMEOUT_MS:
                hold_distance(current)
                continue
            if not align_said:
                align_said = True
                log("Could not get onto one of %s's eight lines within "
                    "%.1fs - casting anyway. Either there are walls in the "
                    "way or it is moving faster than one step per "
                    "correction."
                    % (spell["name"], ALIGN_TIMEOUT_MS / 1000.0), HUE_WARN)
        else:
            align_since = None

        if spell.get("mana") and Player.Mana < spell["mana"]:
            if not wait_for_mana(spell, current):
                if Player.IsGhost or Mobiles.FindBySerial(serial) is None:
                    continue
                log("Cannot keep casting - stopping this fight.", HUE_BAD)
                return "nomana"
            continue

        result = cast_at(spell, current)

        if result == "ok":
            if want_opener:
                opened = True
                last_opener = time.time()
                debug("%s away." % spell["name"], HUE_GOOD)
        elif result == "range":
            debug("Out of range or line of sight - closing.", HUE_WARN)
            fresh = Mobiles.FindBySerial(serial)
            if fresh is not None:
                # Through the scorer rather than straight at it, so closing
                # the gap avoids the walls we already know about and lines
                # up on the way in instead of arriving and then shuffling.
                correct_position(fresh)
                Misc.Pause(MOVE_PAUSE_MS)
        elif result == "mana":
            if not wait_for_mana(spell, current):
                if Player.IsGhost or Mobiles.FindBySerial(serial) is None:
                    continue
                return "nomana"
        else:
            Misc.Pause(FIGHT_POLL_MS)

    log("Fight timed out after %d minutes." % (FIGHT_TIMEOUT_MS / 60000),
        HUE_WARN)
    return "timeout"


# =============================================================================
# MAIN
# =============================================================================

def preflight():
    log("COVFarm v%s" % SCRIPT_VERSION, HUE_STEP)

    if not TARGET_NAME.strip():
        log("TARGET_NAME is empty - nothing to hunt.", HUE_BAD)
        return False

    # Say what will happen to the chests, out loud, before anything dies. One
    # of these options DELETES them, so it should never be a surprise.
    if CHEST_ACTION == "trash":
        bag = find_trash_bag()
        log("Chests: TRASHED - moved to the trash bag, which deletes them "
            "after 30 seconds.%s"
            % ("" if bag is not None else "  WARNING: the bag was not found."),
            HUE_WARN if bag is None else HUE_INFO)
        if KEY_CHEST_LEVELS:
            key = find_master_key()
            log("  Level %s first go to the MASTER KEY, then in the bag.%s"
                % ("/".join(str(l) for l in sorted(KEY_CHEST_LEVELS)),
                   "" if key is not None
                   else "  WARNING: no master key in your pack, so those "
                        "chests will be LEFT ALONE."),
                HUE_WARN if key is None else HUE_INFO)
        log("  A chest whose 'Level N' will not load is left in the pack and "
            "tried again, never binned on a guess.", HUE_INFO)
    elif CHEST_ACTION == "key":
        key = find_master_key()
        log("Chests: handed to the MASTER KEY - nothing is destroyed.%s"
            % ("" if key is not None
               else "  WARNING: no master key in your pack."),
            HUE_WARN if key is None else HUE_INFO)
    elif CHEST_ACTION == "keep":
        log("Chests: LEFT ALONE. They will fill your pack and looting will "
            "stop once it is full.", HUE_INFO)
    else:
        log("CHEST_ACTION is %r, which is not one of \"trash\", \"key\" or "
            "\"keep\" - treating it as \"keep\" and touching nothing. Fix the "
            "spelling to get the behaviour you wanted." % CHEST_ACTION,
            HUE_BAD)

    log("Hunting: %r  bodies %s  notoriety %s"
        % (TARGET_NAME,
           ["0x%X" % b for b in TARGET_BODIES] or "(name only)",
           TARGET_NOTORIETY if TARGET_NOTORIETY is not None else "any"))
    log("Opener: %s (%s, %s)  Attack: %s (%s, %s)"
        % (SPELL_OPENER["name"], SPELL_OPENER["school"],
           SPELL_OPENER["target"],
           SPELL_ATTACK["name"], SPELL_ATTACK["school"],
           SPELL_ATTACK["target"]))
    if DISTANCE_MIN >= DISTANCE_MAX:
        log("DISTANCE_MIN (%d) must be BELOW DISTANCE_MAX (%d) - with no band "
            "to sit in the character jitters on the spot."
            % (DISTANCE_MIN, DISTANCE_MAX), HUE_BAD)
        return False

    log("Holding %d-%d tiles, re-checked every %dms including mid-cast."
        % (DISTANCE_MIN, DISTANCE_MAX, KITE_TICK_MS))
    if KEEP_ALIGNED:
        lined = [s["name"] for s in (SPELL_OPENER, SPELL_ATTACK)
                 if spell_needs_line(s)]
        if lined:
            log("  Also lining up on one of the EIGHT headings for %s - it "
                "fires on lines only, so anything off them is not hit. Gives "
                "up after %.1fs and casts anyway."
                % (" and ".join(lined), ALIGN_TIMEOUT_MS / 1000.0))
        else:
            log("  KEEP_ALIGNED is on but no spell has \"line\": True, so "
                "nothing lines up. Set it on the spell that needs it.",
                HUE_WARN)
    else:
        log("  KEEP_ALIGNED is OFF - casting from wherever the band allows, "
            "so Nether Blast will miss whenever it is off the line.",
            HUE_WARN)

    log("  A heading that does not move the character is treated as a wall "
        "and left out of the next %gs of choices, so a pin against a wall "
        "slides along it instead of pushing into it."
        % (WALL_MEMORY_MS / 1000.0))

    if DISCORD_ENABLED:
        instrument = find_instrument()
        log("Discordance: played on it when it spawns, up to %d attempt(s), "
            "then the fight goes on either way.%s"
            % (max(1, DISCORD_ATTEMPTS),
               "" if instrument is not None
               else "  WARNING: no instrument in your pack, and without one "
                    "the skill fails SILENTLY - carry a lute or drums."),
            HUE_WARN if instrument is None else HUE_INFO)
    else:
        log("Discordance: off.")
    if FLEE_AT_HITS_PERCENT > 0:
        log("Will break off below %d%% health." % FLEE_AT_HITS_PERCENT)
    else:
        log("FLEE_AT_HITS_PERCENT is 0 - it will NEVER break off.", HUE_WARN)

    if Player.IsGhost:
        log("You are dead. Resurrect first.", HUE_BAD)
        return False
    return True


def main():
    if not preflight():
        return

    reset_journal()

    # Clear anything left over from a previous run before the first spawn, so
    # the pack starts empty rather than carrying the last session's chests.
    if TRASH_ENABLED:
        binned = handle_chests()
        if not binned:
            log("nothing to bin at startup")

    global _camp
    if CAMP_POINT:
        _camp = (int(CAMP_POINT[0]), int(CAMP_POINT[1]))
        if RETURN_TO_CAMP:
            log("Camp is the configured %d, %d - will come back here after "
                "each kill." % _camp)
    else:
        _camp = (Player.Position.X, Player.Position.Y)
        if RETURN_TO_CAMP:
            log("Camp is where you started, %d, %d - will come back here "
                "after each kill." % _camp)

    log("Waiting for %s to spawn..." % TARGET_NAME, HUE_INFO)

    waiting_logged = True
    while True:
        Misc.Pause(SPAWN_POLL_MS)      # never busy-wait

        if Player.IsGhost:
            log("You are dead. Stopping.", HUE_BAD)
            return

        mob = find_target()
        if mob is None:
            # Nothing to fight, so this is the safest possible moment to bin
            # whatever has turned up in the pack.
            maybe_trash()
            if not waiting_logged:
                log("Waiting for %s to spawn..." % TARGET_NAME, HUE_INFO)
                waiting_logged = True
            continue

        waiting_logged = False
        outcome = fight(mob)

        if outcome == "killed":
            looted = _last_corpse is not None
            if looted:
                loot_corpse(_last_corpse)

            # The chests land in the pack on the KILL ITSELF - the shard puts
            # them there, they are not picked up by the grab command. So this
            # runs on every kill, including one where no corpse was found to
            # loot, and before walking back so the return is not made with a
            # pack full of them.
            handle_chests()

            # ALWAYS, not only when there was a corpse to loot. The camp is a
            # fixed spot now, and a kill that produced no corpse still leaves
            # the character wherever the kiting ended.
            return_to_camp()

        if outcome in ("dead",):
            return
        if outcome == "fled" and STOP_AFTER_FLEE:
            log("Stopped after breaking off. Set STOP_AFTER_FLEE = False to "
                "keep farming.", HUE_WARN)
            return
        if outcome == "nomana":
            log("Stopping - could not keep casting.", HUE_BAD)
            return
        if outcome == "lost":
            log("Re-acquiring - it may still be up.", HUE_WARN)
        elif outcome == "timeout":
            log("Giving up on that one and looking again.", HUE_WARN)

        Misc.Pause(2000)


main()
