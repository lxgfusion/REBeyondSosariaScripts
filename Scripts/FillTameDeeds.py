"""
FillTameDeeds - recall round the taming spots and fill every deed you carry.
===========================================================================

For Razor Enhanced (IronPython 3.4). Target: RunUO/ServUO-derived freeshard.

Built from TameAndFill.py, keeping its deed reading, species matching, taming,
peacemaking and deed filling unchanged. The cow/goat butchering round is gone.

The round
---------
    open the Account Runebook ([ar) and go into the RUNEBOOK_FOLDER folder
    for every rune in it, on every page:
        recall, and check we landed on the rune's own coordinates
        kill anything hostile that is not a species you hold a deed for
        tame every deed species in range and put it in its deed
        move on once the spot has been quiet for SPOT_IDLE_MS
    wait LAP_PAUSE_MS for the spawn to come back, and go round again
    stop once there is no unfilled deed left in the pack

What gets killed
----------------
A creature is attacked only when ALL of these hold:

  * it is hostile by the tables below: HOSTILE_HITS / HOSTILE_BODIES came out
    of ServUO's own FightMode (tools/extract_hostiles.py), and
    OFFICIAL_HOSTILE_NAMES adds UOGuide's monster list for anything ServUO
    does not ship
  * its notoriety is attackable (grey, criminal, orange or red) - never blue
    or green, which is how players and other people's pets are kept out
  * it is not a species you hold an unfilled deed for - that is quarry
  * its tooltip does not say tame, bonded or summoned

Everything gets Magic Arrow (the spell UO players call "magic missile") -
SINGLE_SPELL_ONLY. It is faster than Energy Bolt and kills anything this
character goes near. Two or more attackers at once get one Wildfire instead
of one fight each. The sizing tables are still read and still say which
creatures are big; they just no longer pick the spell.

Something the server will not let us target - a hill or a mountain between us
and it - is answered by MOVING, not by casting again. See LOS_RECOVER.

If your hit points drop below ESCAPE_HITS_PCT the script leaves through
ESCAPE_COMMAND, waits to heal, and carries on from the next rune.

How it decides what to tame
---------------------------
It reads the taming order deeds in your backpack, works out which species each
one is for, and hunts ONLY those. No deed for unicorns means unicorns are never
approached, never targeted, never tamed.

1. Scan the pack. For each deed, match its name/tooltip against a catalogue of
   112 tameable species (body values pulled from ServUO source).
2. Build the search filter from just those species' body values.
3. Chase the nearest match, tame it, and put it in that species' deed.
4. Rescan the pack after every success and every DEED_RESCAN_MS, so a deed that
   fills up drops out of the hunt list and a newly added one joins it.

Some bodies are shared by two species - a nightmare and a dread warhorse are
both body 0x74. For those the script also checks the creature's name before
touching it, and walks away if it cannot tell them apart. See AMBIGUOUS_BODIES.

Setup
-----
Put your taming order deeds in your backpack and run it. There are no prompts.

If nothing is found, the likely cause is DEED_NAME_HINTS: an item only counts as
a deed if its name or tooltip contains one of those words. Run
Scripts/diag_deeds.py to see exactly what the script reads from your pack.

Notes
-----
- Journal.Clear() runs before each taming attempt so stale messages cannot be
  read as the current result. Your journal gets wiped repeatedly.
- Creatures ruled out (already tame, owner cap, gender lock, unidentifiable) go
  on Razor's global ignore list. Misc.ClearIgnore() or a restart resets it.

TameAndFill.py stays as it is; this is a separate script, not a replacement.
"""

import re
import time


# Printed as the first line at startup. Bump it with every change that goes
# out, so the journal says which copy Razor actually loaded - Razor caches the
# loaded script even after the file on disk changes, and two debugging rounds
# have already been spent on a bug that was fixed on disk but not in the folder
# Razor reads. If this line does not say what you expect, hit Reload.
SCRIPT_VERSION = "2026-11-02.1"


# =============================================================================
# CONFIG - THE ACCOUNT RUNEBOOK  (the part you set)
# =============================================================================

# The [ar folder holding the taming spots, outermost first. Every rune inside
# is visited, on every page. Matched case-insensitively.
#
# The root listing captured 2026-07 had a folder called "TamingDeed"; you said
# FillTameDeeds, so that is what this looks for. If it is not found, every
# folder name in the book is printed so the real spelling is one glance away.
RUNEBOOK_FOLDER = ["FillTameDeeds"]

# Only visit runes whose name contains one of these. [] = every rune.
RUNE_MUST_MATCH = []

# How long to stay at one spot, at most, and how long it must have been quiet
# - nothing to tame, nothing to kill - before moving on early.
SPOT_MAX_MS = 5 * 60 * 1000
SPOT_IDLE_MS = 20000

# Between laps of the whole folder, for the spawn to come back. Waited where
# the last rune left you, in slices so Stop is noticed.
LAP_PAUSE_MS = 60000

# 0 = keep going until every deed is full or you stop it.
MAX_LAPS = 0

# NO-RECALL ZONES - places the server will not let you recall from, with a
# spot just outside to walk to first. Checked before EVERY recall, the
# escape included: standing inside one, the script walks to "walk_to" and
# recalls from there.
#
#   near / radius   the zone: within `radius` tiles of `near`
#   walk_to         where recalling works again
#   map             Player.Map number, or None for any facet
#
# Champion spawns are the usual cause. If a recall fails somewhere not
# listed here, the log prints where you were standing so a row can be added.
NO_RECALL_ZONES = [
    # Reported 2026-10-25: the third rune in the folder, by the Lord Oaks
    # champion spawn. No recall at 1646,1152; it works from 1634,1164 on.
    # Radius 11, not 12: walk_to must lie OUTSIDE its own zone, and
    # 1634,1164 is exactly 12 tiles out. Preflight checks every row.
    {"label": "Lord Oaks champion spawn", "near": (1646, 1152), "radius": 11,
     "walk_to": (1634, 1164), "map": None},
]

# Walk to "walk_to" itself, not merely near it - near it can still be in.
ZONE_EXIT_TOLERANCE = 0
ZONE_EXIT_TIMEOUT_MS = 30000


# =============================================================================
# CONFIG - DEED DISCOVERY
# =============================================================================

# An item only counts as a deed if its name or tooltip contains one of these.
# Set to [] to accept ANY item that names a species (riskier - a unicorn
# statuette would register as a unicorn deed).
DEED_NAME_HINTS = ["order", "deed", "contract"]

# Tooltip fields that state which species the deed is for, most specific first.
# A real deed reads "Level: 2Creature Type: KirinFilled: 24/60Gold: 100%", so
# reading the field is far safer than scanning the whole tooltip for a name.
DEED_SPECIES_FIELDS = ["creature type", "animal type", "species", "type"]

# Tooltip fields holding "24/60" style progress.
DEED_PROGRESS_FIELDS = ["filled", "progress", "amount"]

# Ignore deeds that are already full - they cannot take another animal.
SKIP_FULL_DEEDS = True

# -----------------------------------------------------------------------------
# CASHING A FULL ORDER
#
# A full order is double-clicked. Inspected 2026-10-30:
#
#     Name: A Taming Order   ItemID 0x2258   hue 0x0783   1 stone, Amount 1
#     Tooltip: A Taming Order / Weight: 1 Stone
#              / "Level: 2Creature Type: White WolfFilled: 4..."
#
# Note the tooltip arrives RUN TOGETHER, which is what split_runtogether is
# for - "Filled: 4/4" is read out of it by deed_progress, the same reader the
# hunt list already uses to drop full deeds. Nothing new parses this.
#
# WHAT THE DOUBLE-CLICK DOES IS THE SERVER'S BUSINESS. This presses it and
# says so; it does not assume a gump opens, a reward lands or the deed
# vanishes. A deed still in the pack afterwards is not clicked again - see
# _cashed - so an order that needs something else done to it costs one click,
# not one per pass for the rest of the run.
CASH_FULL_DEEDS = True

# ms to wait after each double-click, for whatever it opens or hands over.
CASH_PAUSE_MS = 1200

# Most to click in one pass. 0 = no limit.
CASH_MAX_PER_PASS = 0

# How far up the container chain to look when deciding if an item is yours.
MAX_CONTAINER_DEPTH = 6

# Restrict the pack scan to these item graphics. Leave empty to scan everything
# once; the graphics of whatever matches are learned and reused after that.
DEED_GRAPHICS = []

# Re-read the pack this often (ms), so filled deeds drop out of the hunt list.
DEED_RESCAN_MS = 60000

# After the first successful scan, only re-check items whose graphic already
# matched. Much faster. Turn off if you swap in deeds of a different graphic
# mid-run without restarting.
NARROW_RESCAN = True

# Safety net for very full packs - stop reading tooltips after this many items.
MAX_PACK_SCAN = 300


# =============================================================================
# CONFIG - WHAT TO HUNT
# =============================================================================

# Restrict to these species even if you hold other deeds. Empty = every deed
# found is honoured. Names must match the catalogue below.
ONLY_ANIMALS = []

# Never hunt these, even holding a deed.
NEVER_ANIMALS = []

# Species your shard added that are not in the catalogue.
# Format: ("name", [body, ...], min_tame_skill)
EXTRA_ANIMALS = []

# Skip species whose minimum taming skill you do not have.
SKIP_ABOVE_SKILL = True


# =============================================================================
# CONFIG - SAFETY
# =============================================================================
# Body values are only a cheap pre-filter for the scan. Before anything is
# targeted, the creature's NAME must match the species we hold a deed for.
#
# This exists because body values are not trustworthy on their own: two species
# share one, shards reuse them, and a wrong catalogue entry invents one. A stray
# 0x3 in the sheep entry - which is the ZOMBIE body - is how this script came to
# target zombies while hunting.
#
# Leave this True. Setting it False falls back to trusting the body when a name
# will not load, which is what caused that bug.
REQUIRE_NAME_MATCH = True

# Never approach anything whose name contains one of these, whatever its body
# says. A backstop, not the main guard.
NEVER_TAME_WORDS = [
    "zombie", "skeleton", "skeletal", "lich", "wraith", "spectre", "specter",
    "ghoul", "mummy", "bone ", "corpser", "revenant", "shade",
    "golem", "elemental", "daemon", "demon", "gargoyle warrior",
    "ogre", "troll", "ettin", "orc", "ratman", "lizardman", "harpy",
    "titan", "cyclops", "juka", "meer", "solen", "terathan", "ophidian",
]


# =============================================================================
# CONFIG - THREATS
# =============================================================================
#
# HOW A THREAT IS RECOGNISED. UO has no "who is targeting me" - nothing in the
# protocol says it - so it is inferred from the two things that are visible: a
# creature that has locked on turns GREY and MOVES TOWARDS YOU.
#
# Grey on its own is not enough, and this is the part that matters: the animal
# you are TAMING is grey too, and so is every other harmless wild animal
# standing around. Acting on colour alone would have the script attack the very
# creature it is trying to tame.
#
# So a threat has to be BOTH:
#
#   * a hostile notoriety (below), and
#   * getting CLOSER across successive checks - it has to actually be coming
#     for you, not just standing there being grey.
#
# and it is never the creature currently being tamed, whatever it looks like.
THREAT_DETECTION = True

# SELF-DEFENCE. Anything that is closing on you and is NOT a species you hold
# a taming deed for gets fought off, then the tame resumes.
#
# The gate is deliberately narrow, and it is the detection above that makes it
# so: a hostile notoriety AND closing distance. This is not "clear the zoo" -
# it is answering something that has locked on and is walking at you. Quarry
# is never attacked however grey it looks, and neither is anything named in
# THREAT_NEVER_WORDS.
THREAT_ATTACK = True

# MID-TAME, anything on the kill list this close is fought as well, closing or
# not - a monster standing three tiles off is not one to tame beside. Further
# out it is left until the tame finishes and the spot is cleared properly.
#
# The fight itself is kill(): the same spells, limits and escape as clearing
# a spot (see CONFIG - KILLING). The old DEFEND_* spell picker, which chose
# from the resistance table, is not used here - you asked for Magic Arrow and
# Energy Bolt.
DEFEND_RANGE = 10                 # = SPELL_RANGE: shoot it before it arrives

# Notorieties that can count as a threat.
#   3 attackable/grey   4 criminal   5 enemy/orange   6 murderer/red
# Wild animals sit at 3, which is exactly why "closing in" is required as well.
THREAT_NOTORIETY = [3, 4, 5, 6]

# How close something has to be before it is worth caring about.
THREAT_RANGE = 10

# It must have closed by at least this many tiles since the last check to count
# as coming for you. 1 is enough; wandering animals drift both ways.
THREAT_CLOSING_TILES = 1

# Names that are NEVER treated as a threat, however they behave - your own
# pets, summons, and anything else you would rather not shoot at.
THREAT_NEVER_WORDS = []


# =============================================================================
# CONFIG - BEHAVIOUR
# =============================================================================

SCAN_RANGE = 18          # tiles; how far out to look for candidates

# -----------------------------------------------------------------------------
# REACHING FOR SOMETHING AT THE EDGE OF THE SCREEN
#
# You can see a name on screen and the script ignores it, because SCAN_RANGE
# is narrower than what the client actually knows about.
#
# THERE IS NO GUESSING AT SCREEN POSITIONS HERE, and none is needed. If the
# client is drawing the name, the server has sent that mobile and Razor holds
# it with an exact Position - so widening the filter hands us real
# coordinates to walk to, which is strictly better than working back from
# where a label appeared.
#
# Used ONLY when nothing is in SCAN_RANGE. Close work is unchanged: the near
# list is still built first and still taken nearest-first, so a far creature
# can never pull the script away from one at its feet.
FAR_SCAN_ENABLED = True

# Deliberately generous, and that costs nothing. Razor can only return what
# the server has already sent the client, so asking for 30 does not invent
# creatures at 30 - it just stops us capping below whatever this shard's
# update range turns out to be. The walk is bounded by APPROACH_TIMEOUT.
FAR_SCAN_RANGE = 30

# -----------------------------------------------------------------------------
# A CREATURE THAT BLINKS OUT OF THE LIST
#
# At the edge of what the client knows, a creature drops out of Razor's list
# for a step or two - behind a rise, or one tile past the update range. That
# is exactly where the far scan finds things, so without this the feature
# above would be maddening: spot it at 22 tiles, take three steps, lose it.
#
# So when it vanishes mid-walk, go to where it WAS and look again, instead of
# giving up the moment it blinks.
LOST_WALK_ENABLED = True

# Legs of walking allowed per approach before it really is gone.
LOST_WALK_TRIES = 3

# Once this close to the last place it was seen and it is still not there, it
# has genuinely moved on - walking further is chasing a ghost.
LOST_WALK_CLOSE = 3

# Stay glued to the target. The server re-checks range on every taming tick and
# also wants line of sight, so being adjacent is the only reliably safe distance
# - trailing at 3-4 tiles loses attempts to terrain and to the creature bolting.
STAY_DIST = 1            # distance to hold while taming (1 = adjacent)
TAME_START_DIST = 2      # open/continue an attempt from here without
                         # re-approaching (the server itself allows 3)
LEASH_DIST = 7           # server aborts the attempt past this (502795)

PATHFIND_MIN_DIST = 8    # A* beyond this, single-steps inside it

MAX_TAME_ATTEMPTS = 25   # attempts per creature before giving up on it

# "You do not have a clear path to the animal you are taming" this many times
# and the creature is left. ServUO's taming cursor does NOT check line of
# sight, so a pet standing just inside a house wall is accepted as a target
# from outside; the server only stops the tame a few seconds in. Walking
# closer cannot fix a wall - before this, the script tried 25 times.
TAME_MAX_BLOCKED = 2

# A creature the script never actually CAST at is written off for the rest of
# the run, not just for this spot.
#
# The case is housing. A creature inside a house is in line of sight, so it is
# a perfectly good candidate - but no walk reaches it, so the script spends an
# approach on it, concludes "unreachable", and never issues a single
# "Animal Taming" at it. Razor's ignore list covers that until the next lap
# clears it (see one_lap), and then the same animals are walked at again, and
# again, every lap, for as long as the run lasts.
#
# So "we never got as far as trying" is kept separately from Razor's list and
# survives Misc.ClearIgnore(). A creature that WAS cast at is not on it: being
# blocked, contested or out of time are all things that change, and those stay
# on the per-lap list exactly as before.
#
# False puts the old behaviour back - every creature reconsidered each lap.
DROP_NEVER_ATTEMPTED = True

# Hard ceiling on one creature, whatever else happens.
TAME_CREATURE_MAX_MS = 180000

# ms from FINDING a creature to the first tame actually going at it.
#
# This is a watchdog, and it deliberately does not care WHY. Every other guard
# here bounds one named failure - the walk (APPROACH_TIMEOUT), the blocked
# replies (TAME_MAX_BLOCKED), the attempts (MAX_TAME_ATTEMPTS), the whole
# creature (TAME_CREATURE_MAX_MS, three minutes) - and housing kept finding
# ways between them. Peacemaking retries, a walk that ends "close enough"
# through a wall, a target cursor that never arrives: each is bounded on its
# own and they add up to minutes on an animal that is never cast at once.
#
# So the rule is the simple one: if no tame has been cast at a creature within
# this long of picking it, it is written off and the next one is taken. The
# clock covers the walk and the calming, because those are where the time goes.
#
# 0 disables it and leaves the per-failure guards as the only bounds.
TAME_FIRST_ATTEMPT_MS = 30000

# Say "ignore" in game and whatever is being worked right now is written off
# for the rest of the run, and the next animal is taken.
#
# The watchdog above catches the case nobody is watching. This is for the one
# you ARE watching - you can see it is never going to work before thirty
# seconds have proved it.
#
# It goes on the same run-long list as a creature that was never cast at
# (DROP_NEVER_ATTEMPTED), so Misc.ClearIgnore() at the top of the next lap
# does not bring it back.
IGNORE_ENABLED = True

# -----------------------------------------------------------------------------
# LEAVE OTHER TAMERS' WORK ALONE
#
# A creature with a player standing over it is almost certainly being tamed by
# them. Taking it is both rude and wasted effort - whoever lands the last
# attempt gets it, and the other one spent minutes for nothing.
#
# A PLAYER IS TOLD BY ITS TOOLTIP. Every player on this shard carries a
# "PvM Rank:" line - confirmed from the Mobile Inspector, 2026-10-30:
#
#     Name: Lord Fred Kruger [MYND]   MobileID 0x025D   Notoriety 2
#     Tooltip: PvM Rank: Overlord / Weight: 14 / Stat Cap: 325 / ...
#
# Body alone is not enough: plenty of NPCs wear the same bodies, and notoriety
# does not separate them either - that player is blue, like most townsfolk.
# The rank line is the one thing only a player has.
AVOID_OTHER_TAMERS = True

# Matched lowercased against the name-plus-tooltip that mobile_tooltip builds.
PLAYER_TOOLTIP_MARK = "pvm rank:"

# Tiles between a player and a creature for the creature to count as theirs.
#
# The server lets a tame be opened from 3 tiles, so anyone inside that could
# be working it; 4 allows for one of them having just stepped. Larger means
# walking past animals because somebody is in the area, which is not the same
# thing as them taming it.
AVOID_PLAYER_TILES = 4

# Player bodies, so a tooltip is only loaded for mobiles that could BE one -
# reading one for every rat in range would cost a round trip each.
#
#     0x0190/0x0191  human male / female
#     0x025D/0x025E  elf male / female   (0x025D is the inspected player above)
#     0x029A/0x029B  gargoyle male / female
PLAYER_BODIES = [0x0190, 0x0191, 0x025D, 0x025E, 0x029A, 0x029B]

# Matched on the WHOLE spoken line, never as a substring. "ignore" is an
# ordinary word and a passer-by using it must not throw away the creature you
# are halfway through taming. Case and trailing punctuation are ignored.
IGNORE_PHRASES = ["ignore"]

# Only the character running THIS copy may say it, confirmed on the journal
# entry's Serial - names are not unique, and global chat puts "System" in the
# Name field with the real speaker buried in the text.
IGNORE_SELF_ONLY = True

# Log any line that LOOKED like the word but was refused, and say which test
# refused it. Without this a listener that is not matching is indentical, from
# the outside, to one that is never polled - and both look like "I said it and
# nothing happened".
IGNORE_EXPLAIN = True

# -----------------------------------------------------------------------------
# "SKIP" - leave this whole rune and recall to the next
#
# The same word harvest_runner takes, doing the same job: a spot that has
# nothing left on it, or that you are only passing through while testing,
# does not have to be waited out. SPOT_IDLE_MS is a quiet timer and it does
# not know an area is empty - you do.
#
# IGNORE drops ONE ANIMAL and carries on here. SKIP leaves the whole rune.
SKIP_ENABLED = True
SKIP_PHRASES = ["skip"]
SKIP_SELF_ONLY = True

# -----------------------------------------------------------------------
# CONFIG - THE WATCH WINDOW
# -----------------------------------------------------------------------
# A small window in the corner showing what the script has hold of right
# now and exactly where it is:
#
#     FillTameDeeds - what it has hold of
#     working  a white wolf  0x000886C6  body 0x0025  at 4035,543,0
#              me at 4040,548,10  flat 5  dZ -10  land 10
#     unreachable - on a house  a hind  0x00112233  at 4203,677,7 ...
#
# WHY IT EXISTS. "It is not registering that the animal is unreachable" is a
# question about what the script THINKS it is working, and a journal that
# scrolls past is a poor place to answer it. The newest line is at the top
# and stays there until the next detection.
#
# WHAT TO LOOK FOR. A serial of 0x40000000 or higher is an ITEM - a rug, a
# decoration, something lying on the ground - not a creature, and the line
# says so in as many words. dZ is the height difference, which is the half
# of "distance" that Player.DistanceTo does not measure.
#
# It is read-only: no buttons, nothing waits on it, and right-clicking it
# closes it. Drag it where you want it - it is only moved back to WATCH_X /
# WATCH_Y when its contents change, which is when it redraws.
WATCH_GUMP = True
WATCH_GUMP_ID = 0x46544457      # "FTDW" - its own, shared with nothing
WATCH_X = 20                    # where it first appears, in screen pixels
WATCH_Y = 40
WATCH_WIDTH = 440
WATCH_ROWS = 4                  # how many DETECTIONS stay on screen
# A detection is longer than one line at that width, so it wraps onto a
# second, indented. This is how many characters fit on a line - the label
# font is not fixed-width, so it is a conservative guess rather than a
# measurement, and a line that overruns is cropped rather than spilling.
WATCH_CHARS = 72

# WHO IS SOMEBODY'S PET - the TOOLTIP decides, not the colour.
#
# ServUO BaseCreature.GetProperties tags every controlled creature "(tame)",
# "(bonded)" or "(summoned)", without exception, and identify() refuses any
# of those. Colour cannot do that job on its own: a pet takes its owner's
# notoriety (blue for most players), but so do two WILD species -
#
#   ServUO marks ki-rin and unicorn InitialInnocent (Kirin.cs, Unicorn.cs;
#   the only two tameables that are), which makes them BLUE while wild.
#   2026-10-25.4 used colour alone and refused every wild unicorn and
#   ki-rin as "somebody's pet".
#
# So colour is only a cheap first cut and a fallback:
#
#   TAME_NEVER_NOTORIETY   never quarry, whatever the tooltip says:
#                          2 ally (a guildmate's pet), 7 invulnerable
#                          (vendors, mannequins)
#   TAME_NOTORIETY         what an ordinary wild creature is: 3 grey, or 6
#                          red for a murderer type (ServUO Notoriety.cs)
#   INNOCENT_WILD_SPECIES  species that are wild AND blue
#
# A creature outside TAME_NOTORIETY is quarry only when it is one of the
# INNOCENT_WILD_SPECIES and its tooltip carries no pet tag. A blue horse is
# somebody's horse.
TAME_NEVER_NOTORIETY = [2, 7]
TAME_NOTORIETY = [3, 6]
INNOCENT_WILD_SPECIES = ["ki-rin", "unicorn"]
TAME_ATTEMPT_TIMEOUT = 30000   # ms for one attempt to resolve
TARGET_CURSOR_TIMEOUT = 3000   # ms to wait for the taming target cursor
APPROACH_TIMEOUT = 30000       # ms to spend walking to a creature
DEED_TARGET_TIMEOUT = 4000     # ms to wait for the deed's target cursor
DEED_SETTLE_MS = 400           # ms after the cursor opens before answering it
DEED_RESULT_MS = 1500          # ms to wait for the deed to react
DEED_RETRIES = 3               # deed double-click + target attempts
PROPS_TIMEOUT = 1500           # ms to wait for a tooltip

POLL_MS = 150            # journal / position poll interval; also how often we
                         # re-close on the target during an attempt
MOVE_PAUSE = 250         # pause between movement steps
IDLE_PAUSE = 1000        # pause when there is nothing to do
STUCK_LIMIT = 8          # identical-position steps before declaring unreachable
SETTLE_STEPS = 6         # steps at the fallback distance before accepting it
STALL_STEPS = 40         # steps without getting any closer before giving up

# GIVE UP ON ANYTHING THAT HAS NOT TAKEN US ANYWHERE IN THIS LONG.
#
# Every other guard here counts STEPS, and they all quietly assume the steps
# keep coming. This one watches the only thing you can actually see on
# screen: where the character is standing.
#
# GROUND COVERED, NOT "DID THE TILE CHANGE". The first version of this reset
# its clock whenever the position differed from the step before, which is
# why it never once fired on the roof corner: the pathfinder shuffles a tile
# back and forth for ever, so the position differs EVERY step and the clock
# is reset every step. It looked, from inside the script, exactly like
# walking. The anchor below only moves when the character gets
# STILL_MOVED_TILES away from it, so pacing two tiles now reads as what it
# looks like from outside - standing still (seen 2026-10-31).
STILL_GIVE_UP_MS = 30000
STILL_MOVED_TILES = 3    # net tiles from the anchor that count as going somewhere

# A PATHFINDER THAT DOES NOT COME BACK.
#
# PathFinding.Go walks the WHOLE route before it returns, and on ground it
# cannot work with - a house roof, a tile the server keeps refusing - it
# retries and resyncs rather than failing. No line of this script runs while
# it is in there. That is why "skip" and "ignore" did nothing on that roof
# corner: the words were sitting in the journal the whole time, but no poll
# was running to read them, and neither was the clock above.
#
# So every call is timed. One that burns real time and leaves the character
# exactly where it found them is counted as a refusal, and after
# PATHFIND_REFUSALS in a row the pathfinder is not asked again for this
# creature - single steps are used instead, which cannot block. Any call
# that actually moves us clears the count.
# SECONDS PathFinding.Go IS ALLOWED FOR ONE LEG.
#
# This is the proper cap, and harvest_runner has had it since the same bug
# was chased there through three rounds of "add a timeout" that were all on
# the wrong side of the blocking call. Route.Timeout left unset means -1 in
# Razor: no limit. Setting it is what makes every guard in this file able to
# run at all.
#
# One LEG, not the journey - approach() calls this repeatedly and keeps its
# own budget between legs.
#
# THIS NUMBER IS THE ANSWER TO "why did skip take a moment to land". Nothing
# in this script runs while Go is inside a leg, so the longest a spoken word
# can sit unheard is one leg. Everything else that could swallow one has been
# closed; this is the floor. Lower it and walking gets choppier on long open
# runs, because a leg that WAS going to finish gets cut off.
PATH_LEG_TIMEOUT_S = 3.0

# And the backstop, for a build whose Route has no usable Timeout - which is
# why the warning below is worth printing rather than swallowing.
PATHFIND_SLOW_MS = 3000      # a Go longer than this that moved us nowhere
PATHFIND_REFUSALS = 2        # of those in a row before the pathfinder is dropped

# PACING ON THE SPOT COUNTS AS STUCK.
#
# STUCK_LIMIT only catches a character that does not move AT ALL. On the
# corner of a house with the animal inside it, the pathfinder shuffles one
# tile back and forth for ever: the position changes every step, so `stuck`
# resets every step and never trips, and the walk runs until STALL_STEPS or
# the 30s watchdog - a full half-minute per animal, which is what standing
# on a roof corner looks like (seen 2026-10-30).
#
# So tiles already stood on during THIS walk are counted. A genuine detour
# round an obstacle visits NEW ground and is not punished by this; pacing
# the same two tiles is not a detour.
OSCILLATE_ENABLED = True
OSCILLATE_LIMIT = 6      # revisits of already-trodden tiles before giving up

# -----------------------------------------------------------------------------
# UNDER THE MAP
#
# A creature can sit at the same X,Y as you and be nowhere near you, because
# its Z puts it under the world. The scan finds it, Player.DistanceTo says
# "adjacent" - it measures X and Y ONLY - and the script then spends its
# whole budget walking at something it can never stand next to.
#
# THE MAP IS ASKED, NOT GUESSED AT. Statics.GetLandZ gives the real height of
# the land at any tile, out of the client's own map files, and nothing stands
# below the land it is on. So the test is simply:
#
#     the creature's Z is below the ground at the creature's OWN tile
#
# This replaces a guess that compared the creature's Z against the
# CHARACTER'S, with tolerances either way and a hard floor at 0. That was
# wrong in two directions at once: it skipped animals on hills, and in an
# area whose ground is genuinely below 0 it refused perfectly reachable ones.
# Asking the map needs no tolerance for terrain, works at any ground height
# including negative, and does not care where the character is standing.
#
# STATICS ARE NOT CONSULTED, and do not need to be: a house floor or a bridge
# only ever RAISES the walkable surface above the land, never lowers it, so
# the land is the correct floor for "you cannot be below this". A creature on
# an upper storey is ABOVE the land, not below it, and is left to the
# ordinary walk guards.
UNDER_MAP_ENABLED = True

# Slack below the land height before a creature counts as under the map.
# A tile's corners sit at different heights and the server reports a Z
# somewhere in that range, so a few units of give stops a creature on sloped
# ground reading as buried.
UNDER_LAND_TOLERANCE = 4

# -----------------------------------------------------------------------------
# HOUSES
#
# A creature inside a house, under its floor or up on its steps is not
# reachable from the street, and the script has no way of knowing that from
# distance alone: Player.DistanceTo measures X and Y and knows nothing about
# walls. So the scan finds it a few tiles away, the walk sets off, and the
# character rubber-bands off somebody's front steps at an animal that is not
# even drawn on screen.
#
# THE CLIENT IS ASKED, NOT GUESSED AT. Statics.CheckDeedHouse(x, y) says
# whether a tile is covered by a house, read out of the multis the client has
# already loaded. No house signs to find, no bounding boxes to build, no
# radius to tune - and it covers the whole plot, not just the walls, which is
# what the steps and the porch are.
#
# The same lookup is applied to the KILL scan. A monster inside a house
# cannot reach you either, and chasing one wastes the whole spot in exactly
# the same way.
HOUSE_SKIP_ENABLED = True

# Skip it even when the character is standing on a house as well - which is
# what has happened whenever you land on a roof or a porch.
#
# True is the deliberate default. Inside your own walls everything IS
# reachable, so there is a real case for False; but the reports that led
# here were all of a character ON the house geometry reaching at something
# inside it, and that case is far more common than taming indoors.
HOUSE_SKIP_SHARED = True

# -----------------------------------------------------------------------------
# SOMETHING IT CANNOT SEE
#
# The general form of the same complaint, and the honest one: the script
# picks a creature that is not drawn on screen, and spends its budget
# reaching at it. A house is one cause; a floor, a cliff shelf or a cellar
# are others, and guessing at WHICH from a Z coordinate was exactly the
# mistake that cost the last two rounds.
#
# So the client is asked the question directly - the same line-of-sight
# check the kill side already uses.
#
# ONLY FROM CLOSE UP. At fifteen tiles "no line" is just as likely to be a
# hill the walk would happily go round, and refusing those would throw away
# perfectly good animals. From four tiles it means something solid is
# between you and it, which is what an animal inside a house looks like
# from the street - and is precisely the case where no amount of further
# walking helps.
TAME_SIGHT_ENABLED = True
TAME_SIGHT_RANGE = 4     # only ask once we are this close
TAME_SIGHT_TRIES = 2     # no-line answers in a row before writing it off

# -----------------------------------------------------------------------------
# WALK ROUND A PLOT, NOT ONTO IT
#
# WHAT THIS CAN AND CANNOT DO. Razor's pathfinder picks its own route and
# takes no exclusions, so the only lever a script has is WHERE IT AIMS. That
# turns out to be the lever that matters: steps, porches and plot tiles are
# walkable, so a destination on the near side of a house is an invitation to
# stand on the steps and rubber-band at a door that will not open.
#
# So no walk is ever aimed at a tile within HOUSE_CLEARANCE of a plot. When
# the tile we wanted is inside that cordon, the nearest tile outside it is
# used instead - which puts the character beside the house rather than on
# it, and leaves the pathfinder free to find its own way round.
HOUSE_WALK_AROUND = True
HOUSE_CLEARANCE = 2      # tiles of clear ground to keep between us and a plot

# How far from the wanted tile to look for one outside the cordon before
# giving up and aiming where we meant to. Rings are searched outwards, so
# the first answer found is the closest one.
HOUSE_DETOUR_RANGE = 6

CONTESTED_BACKOFF = 5000 # ms to wait when another tamer has the same beast

# Print what the pack scan sees and every journal line the deed produces.
DEBUG = True

# Optional shard-specific confirmations for the deed step. Leave empty and
# success is judged by the pet disappearing.
MSG_DEED_SUCCESS = []
MSG_DEED_REJECT = []

HUE_INFO = 0x03B2        # pale grey
HUE_GOOD = 0x0044        # green
HUE_WARN = 0x0035        # orange
HUE_BAD = 0x0021         # red


# =============================================================================
# CONFIG - PEACEMAKING
# =============================================================================
#
# Aggressive animals fight back while you tame them. Peacemaking calms one for
# 10-120 seconds (ServUO scales it by the creature's difficulty), which is
# usually long enough to get the tame in.
#
# YOU NEED AN INSTRUMENT IN YOUR PACK. Without one the skill fails SILENTLY -
# ServUO sends no message at all - so the script checks for one up front and
# says so rather than letting you wonder why nothing happens.
#
# WHEN to play it:
#   "aggressive"  only at species named in PEACE_AGGRESSIVE_WORDS below. This
#                 is the default: unicorns and ki-rin are peaceful and calming
#                 them is wasted time, while a dragon will chew on you for the
#                 whole tame.
#   "always"      before every taming attempt, whatever it is. Simplest, and
#                 wasted on a chicken - a failed peace on a passive animal
#                 costs a few seconds and nothing else.
#   "fighting"    only when the creature is already in war mode. Faster, but an
#                 aggressive that has not closed on you YET is not in war mode,
#                 so the first taming attempt is still taken unprotected.
#   "never"       off. Same behaviour as before this existed.
PEACE_ENABLED = True
PEACE_WHEN = "fighting"

# Which species count as naturally aggressive. Matched case-insensitively as a
# SUBSTRING of the creature's name, so "dragon" covers the greater, frost,
# serpentine, swamp and dragon wolf variants in one word.
#
# Err towards including things. A peace played at something docile costs a few
# seconds; one NOT played at something aggressive costs the tame and some hit
# points. Nothing here is ever refused a tame - the word list only decides
# whether music gets played first.
#
# "wyvern" is listed for shards that have a tameable one; ServUO does not, so
# it simply never matches there.
# ---------------------------------------------------------------------------
# WHICH SPECIES ARE HOSTILE
#
# EXTRACTED FROM SERVUO, not written from memory - tools/extract_aggressive.py
# rebuilds it. The signal is the FightMode each creature passes to its base
# constructor, which is the game's own answer to "does this attack me":
#
#     FightMode.Aggressor   fights back only once attacked   -> passive
#     FightMode.Closest     attacks whatever is nearest      -> HOSTILE
#     FightMode.Evil/Good   attacks by the PLAYER's karma    -> conditional
#
# Looked up BY SPECIES, not by substring. That matters: "dragon" is a substring
# of "swamp dragon", and the swamp dragon is FightMode.Aggressor - passive. The
# old five-word list said otherwise in its own comment. Names go through
# match_species first, which resolves longest-first with word boundaries, so a
# swamp dragon resolves to "swamp dragon" and is left alone.
#
# 54 of the catalogue's 112 species. The old list had five words, so around
# forty hostile species were being tamed with no peace played at all.
AGGRESSIVE_SPECIES = [
    "alligator", "bake kitsune", "blood fox", "cold drake",
    "corrosive slime", "crimson drake", "dire wolf", "dragon",
    "dragon wolf", "drake", "dread spider", "dread warhorse", "fire beetle",
    "fire steed", "frenzied ostard", "frost dragon", "frost mite",
    "frost spider", "gargoyle pet", "giant ice worm", "giant rat",
    "giant spider", "giant toad", "greater dragon", "greater mongbat",
    "hell cat", "hell hound", "hiryu", "ice hound", "imp", "iron beetle",
    "lava lizard", "lion", "mongbat", "nightmare", "ossein ram",
    "platinum drake", "predator hellcat", "reptalon", "rune beetle",
    "scorpion", "sewer rat", "shadow wyrm", "skree", "slime", "slith",
    "snake", "stone slith", "stygian drake", "triceratops", "tsuki wolf",
    "white wyrm", "wild tiger", "wolf spider",
]

# FightMode.Evil - these attack players of EVIL karma and ignore everyone else.
# For a good or neutral character they never open hostilities, which is why the
# old comment called unicorns and ki-rin peaceful; that was right for most
# people and wrong for some.
#
# Peaced anyway by default. The config's own rule applies: a peace played at
# something docile costs a few seconds, one NOT played at something hostile
# costs the tame and some hit points. Set this False if your karma is good and
# you would rather save the time.
PEACE_KARMA_AGGRESSIVE = False
KARMA_AGGRESSIVE_SPECIES = [
    "ki-rin", "serpentine dragon", "unicorn",
]

# EXTRA names, yours to add, matched as a plain substring the way the old list
# was. The species table above is the authority; this is for anything it does
# not know about - a shard's own creature, or something renamed.
#
# Left EMPTY on purpose. It used to hold "dragon"/"drake"/"wyvern"/"wyrm"/
# "hiryu", every one of which the species table now covers properly, and
# "dragon" was actively wrong: it caught the passive swamp dragon too.
PEACE_AGGRESSIVE_WORDS = []

# ---------------------------------------------------------------------------
# KILL ON SIGHT
#
# Species with no taming order to fill, which are worth clearing out of the way
# rather than walking around. Matched as a substring, like the list above.
#
# "lesser hiryu" is the case this exists for: there is no taming order for one,
# only for the full hiryu, and the catalogue confirms it - `hiryu` is in it and
# `lesser hiryu` is not.
#
# STILL NOT ACTED ON. THREAT_ATTACK now defends you against things that close
# on you, but that is self-defence and it is gated on a creature actually
# coming for you - it is not a hunting list. Nothing seeks these out.
KILL_ON_SIGHT_WORDS = [
    "lesser hiryu",
]

# Tries per creature before taming is attempted anyway. A failed peace is not
# fatal - it just means the tame happens the hard way.
PEACE_ATTEMPTS = 2

# Re-play if a tame is still running after this long, since the calm wears off.
# 0 disables re-playing.
PEACE_REFRESH_MS = 45000

PEACE_RESULT_MS = 3000            # how long to wait for the result message
PEACE_RETRY_MS = 1200             # between attempts
PEACE_SETTLE_MS = 600

# Instrument graphics, from ServUO Scripts/Items/Equipment/Instruments. Any one
# of these in the pack is enough. The server remembers which instrument you
# used and only asks again if it leaves your backpack.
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
# KILLING - what stands between you and the quarry
#
# Anything hostile at a spot that is NOT a species you hold a deed for is
# killed before taming starts, and again whenever it shows up mid-tame. See
# "What gets killed" at the top for the full gate.
KILL_ENABLED = True

# How far to LOOK for things to kill - further than the spell reaches, so
# something walking in is seen before it is in range and is shot the moment
# it crosses SPELL_RANGE, not when it is already swinging at you.
KILL_RANGE = 14

# How far the spells reach. ServUO: Magic Arrow and Energy Bolt both target
# at 10 tiles (Core.ML ? 10 : 12 in MagicArrow.cs / EnergyBolt.cs). Casting
# happens from here and NEVER closer by choice: the old version walked in to
# 8 tiles first, which is how monsters got close enough to hit you and break
# the cast.
SPELL_RANGE = 10

# Something hostile outside SPELL_RANGE that is COMING is waited for rather
# than walked to - it does the closing and you get the first shot. Up to this
# long; after that it is approached, a step at a time, only to KITE_HOLD.
KILL_WAIT_FOR_MS = 4000

# ---------------------------------------------------------------------------
# NO LINE OF SIGHT - a hill or a mountain in the way
#
# "That target cannot be seen." Terrain, not distance: the creature is eight
# tiles off across a mountain shoulder, the scan finds it (the scan does not
# care about terrain) and every cast is refused.
#
# STEPPING TOWARDS IT IS THE WRONG ANSWER, and that is what this used to do.
# A mountain face is not walkable, so the step does not happen at all - the
# character stands on the spot, three casts are refused, the fight is given
# up, and then the next lap's Misc.ClearIgnore() puts the creature back in
# the scan and the whole thing runs again. That is what held the script up.
#
# So: GO ROUND. Sidestep along the face first - that is what clears a
# shoulder of rock, and it keeps the distance that was walked to get to spell
# range - then try in and out along the line, asking the client after each
# move whether it can see the creature from there.
#
# The move is the PATHFINDER, not a single step. Only the pathfinder walks
# AROUND an obstacle. The standing objection to it here (PathFinding.Go walks
# to the tile beside the creature and does not stop on the way) does not
# apply, because it is being sent to a tile WE picked, at a distance we
# picked - never to the creature.
LOS_RECOVER = True

# Refused casts per fight before the creature is written off for this spot.
LOS_GIVE_UP = 3

# Tiles to try per refusal, and the longest to spend walking between them.
LOS_MOVE_TRIES = 4
LOS_MOVE_MS = 12000

# How far to step sideways, in order. Small first: a corner usually only
# needs a tile or two, and a short walk is cheap to be wrong about.
LOS_SIDE_STEPS = [2, 4, 6]

# And in / out along the line to it - over the rise, or back for a flatter
# angle. Bounded by SPELL_RANGE and KITE_MIN like everything else, so "in"
# can never become walking into its reach.
LOS_LINE_STEPS = [2, 3]

# RangeMax for the one-serial sight probe. Never leave a filter's range unset
# (CLAUDE.md); this only has to cover anything we might be shooting at.
LOS_PROBE_RANGE = 20

# ---------------------------------------------------------------------------
# KEEPING YOUR DISTANCE - the band COVFarm holds, at spell range
#
# The same scheme as COVFarm.py's POSITIONING section, with the band moved
# out to where these spells reach:
#
#   closer than KITE_MIN  -> step AWAY before anything else, no casting
#   further than KITE_HOLD -> step TOWARD it, one step at a time
#   KITE_HOLD is where you STAND: the far edge, one tile inside SPELL_RANGE
#
# Holding the far edge rather than reacting at the floor is COVFarm's lesson:
# against something as fast as you, waiting until the floor is breached
# leaves the gap a tile inside it for the whole fight. And it is held all the
# time - while the cast's cursor is coming, during the settle, between casts,
# waiting for mana - in KITE_TICK_MS slices, never one long blocking wait.
#
# NEVER the pathfinder. PathFinding.Go walks to the tile NEXT TO the creature
# and does not stop on the way; that is what ran the tamer straight into
# whatever it was meant to be shooting (2026-10-25.5 and before).
KITE_HOLD = 9
KITE_MIN = 6
KITE_TICK_MS = 150

# The two spells. Magic Arrow is what UO calls "magic missile".
SPELL_SMALL = "Magic Arrow"
SPELL_SMALL_MANA = 4
SPELL_BIG = "Energy Bolt"
SPELL_BIG_MANA = 20
SPELL_SCHOOL = "magery"

# The line between the two, in hit points from the tables below.
#
# 500 ON THIS SHARD, not the 150 a stock server would want. The shard is
# customised and this character carries 3,467 Spell Damage Increase, so a
# Magic Arrow kills anything under 500 safely (your call, 2026-10-25). That
# puts dragons (486), drakes, daemons, trolls and elementals under it, and
# ogre lords (514), balrons (651), ancient wyrms (684) and the champion-sized
# things over it. A stock 150 would be Energy Bolting things an arrow kills.
SPELL_BIG_HITS = 500

# For a creature that is hostile but whose hit points are not known (the
# UOGuide-only names). Unknown is treated as big: an Energy Bolt too many
# costs mana, a Magic Arrow fight against something large costs the tamer.
SPELL_UNKNOWN_IS_BIG = True

# If this many Magic Arrows have landed and it is still above this much
# health, it was bigger than the table said - switch to Energy Bolt.
SPELL_UPGRADE_AFTER = 4

# Cast SPELL_SMALL at a single creature and nothing else, ever.
#
# Magic Arrow is faster to cast than Energy Bolt and 4 mana against 20, and on
# this shard's Spell Damage Increase it kills anything you are likely to be
# standing next to (user, 2026-10-30). A bolt is slower, costs five times as
# much and buys nothing.
#
# This overrides BOTH routes to the big spell, which is the point - setting
# SPELL_BIG_HITS high only closes one of them:
#
#   pick_spell()  sizing a creature by hit points, or by SPELL_UNKNOWN_IS_BIG
#                 when the table does not know it
#   the upgrade   four arrows in and still above SPELL_UPGRADE_HEALTH_PCT
#
# The machinery for both is left in place and switched off here, rather than
# deleted: the sizing table is what tells you a creature is big, which is
# worth keeping even when the answer no longer changes the spell.
#
# A CROWD IS A DIFFERENT QUESTION and is not affected - see WILDFIRE_ENABLED.
# That is chosen because there is more than one of them, not because any one
# of them is large.
SINGLE_SPELL_ONLY = True
SPELL_UPGRADE_HEALTH_PCT = 60

KILL_MAX_CASTS = 20               # per creature

# After a spell is aimed, how long to let it land before deciding whether a
# second is needed. The cast itself is already over by then - cast_at waits
# for the target cursor - so this is only travel and damage. Short on
# purpose: if the first arrow did not kill it, the second goes straight out.
KILL_LAND_MS = 700

# A cast BROKEN by a hit ("Your concentration is disturbed") is recast at
# once and does not count as a failure. This many in a row and the creature
# is left - something is beating on you and the escape is the better answer.
KILL_MAX_INTERRUPTS = 6

# "You have not yet recovered from casting a spell" - wait this long, recast.
KILL_RECOVER_MS = 400
KILL_TIMEOUT_MS = 60000           # give up on one creature after this long
KILL_MANA_WAIT_MS = 30000         # longest to stand waiting for mana

# Notorieties that may be attacked:
#   3 attackable/grey   4 criminal   5 enemy/orange   6 murderer/red
# 1 (innocent, blue) and 2 (ally, green) are never on this list. That is the
# guard that keeps players and other people's pets out of it.
KILL_NOTORIETY = [3, 4, 5, 6]

# Bodies matched through HOSTILE_BODIES (random-named monsters - orcs,
# lizardmen, daemons) are acted on only at these notorieties. Their name
# cannot be checked, so the red flag has to agree with the body.
KILL_BODY_NOTORIETY = [6]

# A RED NAME IS AN ENEMY - killed whatever it is called. Your rule,
# 2026-10-25: savages showed red names and were left alone, because they
# are human-bodied with random personal names ("Kuruk"), so neither the name
# tables nor the body table can place them.
#
# "Red" is the NAME colour - notoriety 6, murderer - not the creature's hue.
# Still spared: a species you hold an unfilled deed for (a wild dragon is red
# too, and it is quarry), anything tagged tame/bonded/summoned, and
# KILL_NEVER_WORDS. NOTE this includes red PLAYERS - murderers - who are
# fair game under the rules; set False if you would rather they were not.
KILL_ALL_RED = True

# PARAGONS ARE NEVER TAMED - they cannot be. Some spawns roll one now and
# then; recognised by "(Paragon)" in the tooltip or the paragon hue.
#
# A paragon of a HOSTILE species is killed like any other hostile, with its
# hit points counted x PARAGON_HITS_MULT - ServUO's own multiplier - before
# the spell is picked. Against the 500 line that keeps a harpy paragon (325)
# on Magic Arrow and puts a dragon paragon (2430) on Energy Bolt. A paragon
# of anything NOT on the hostile list - a paragon hind, say - is ignored.
PARAGON_IGNORE = True
PARAGON_HUE = 0x0501              # ServUO Scripts/Mobiles/Special/Paragon.cs
PARAGON_HITS_MULT = 5             # Paragon.HitsBuff in the same file

# Never attacked, whatever the tables say. Matched in the name and tooltip.
KILL_NEVER_WORDS = ["(tame)", "(bonded)", "(summoned)", "guard", "vendor",
                    "healer", "town crier"]

# ---------------------------------------------------------------------------
# ESCAPE - when the fight is going badly
#
# "[ar RO RO" opens the Account Runebook already inside the RO folder, and any
# rune in it is somewhere safe (confirmed for ReagentBuyer, 2026-10-24). The
# first entry is pressed; the next ones are tried if it does not land.
ESCAPE_ENABLED = True
ESCAPE_HITS_PCT = 35              # leave below this much of your own health
ESCAPE_COMMAND = "[ar RO RO"
ESCAPE_MAX_TRIES = 3
ESCAPE_SETTLE_MS = 2500

# After escaping, wait here until health is back to this before carrying on
# with the next rune - going straight back is how a tamer dies twice.
RESUME_HITS_PCT = 90
RESUME_WAIT_MS = 120000


# =============================================================================
# ANIMAL CATALOGUE
# =============================================================================
# Name, body values, minimum taming skill. Extracted from ServUO
# Scripts/Mobiles (every class with Tamable = true). Bodies come from both
# `Body = ...` assignments and BaseMount `base(name, body, mount, ...)` args.
# See docs/tameable-animals.md.

ANIMAL_CATALOGUE = [
    # name                   bodies                    min tame
    ("alligator",             [0xCA],                   47.1),
    ("bake kitsune",          [0xF6],                   80.7),
    ("battle chicken lizard", [0x2CC],                   0.0),
    ("bird",                  [0x6],                     0.0),
    ("black bear",            [0xD3],                   35.1),
    ("blood fox",             [0x58F],                  72.0),
    ("boar",                  [0x122],                  29.1),
    ("brown bear",            [0xA7],                   41.1),
    ("bull",                  [0xE8, 0xE9],             71.1),
    ("bull frog",             [0x51],                   23.1),
    ("cat",                   [0xC9],                    0.0),
    ("chicken",               [0xD0],                    0.0),
    ("chicken lizard",        [0x2CC],                   0.0),
    ("cold drake",            [0x3C, 0x3D],             96.0),
    ("corrosive slime",       [0x33],                   23.1),
    ("cougar",                [0x3F],                   41.1),
    ("cow",                   [0xD8, 0xE7],             11.1),
    ("crimson drake",         [0x58B, 0x58C],           85.0),
    ("cu sidhe",              [0x115],                 101.1),
    ("deathwatch beetle",     [0xF2],                   41.1),
    ("desert ostard",         [0xD2],                   29.1),
    ("dire wolf",             [0x17],                   83.1),
    ("dog",                   [0xD9],                    0.0),
    ("dragon",                [0xC, 0x3B],              93.9),
    ("dragon wolf",           [0x2CF],                 102.0),
    ("drake",                 [0x3C, 0x3D],             84.3),
    ("dread spider",          [0xB],                    96.0),
    ("dread warhorse",        [0x74],                  108.0),
    ("eagle",                 [0x5],                    17.1),
    ("ferret",                [0x117],                   0.0),
    ("fire beetle",           [0xA9],                   93.9),
    ("fire steed",            [0xBE],                  106.0),
    ("forest ostard",         [0xDB],                   29.1),
    ("frenzied ostard",       [0xDA],                   77.1),
    ("frost dragon",          [0xC, 0x3B],             105.0),
    ("frost mite",            [0x590],                 102.0),
    ("frost spider",          [0x14],                   74.7),
    ("gaman",                 [0xF8],                   68.7),
    ("gargoyle pet",          [0x2DA],                  65.1),
    ("giant beetle",          [0x317],                  29.1),
    ("giant ice worm",        [0x59],                   71.1),
    ("giant rat",             [0xD7],                   29.1),
    ("giant spider",          [0x1C],                   59.1),
    ("giant toad",            [0x50],                   77.1),
    ("goat",                  [0xD1],                   11.1),
    ("gorilla",               [0x1D],                    0.0),
    ("great hart",            [0xEA],                   59.1),
    ("greater dragon",        [0xC, 0x3B],             104.7),
    ("greater mongbat",       [0x27],                   71.1),
    ("grey wolf",             [0x19, 0x1B],             53.1),
    ("grizzly bear",          [0xD4],                   59.1),
    ("hell cat",              [0xC9],                   71.1),
    ("hell hound",            [0x62],                   85.5),
    ("high plains boura",     [0x2CB],                  47.1),
    ("hind",                  [0xED],                   23.1),
    ("hiryu",                 [0xF3],                   98.7),
    ("horse",                 [0x2, 0xE2, 0x580],       29.1),
    ("ice hound",             [0x62],                   85.5),
    ("imp",                   [0x4A],                   83.1),
    ("iron beetle",           [0x2CA],                  71.1),
    ("jack rabbit",           [0xCD],                    0.0),
    ("ki-rin",                [0x84],                   95.1),
    ("lava lizard",           [0xCE],                   80.7),
    ("lion",                  [0x592],                  96.0),
    ("llama",                 [0xDC],                   35.1),
    ("lowland boura",         [0x2CB],                  19.1),
    ("mongbat",               [0x27],                   71.1),
    ("mountain goat",         [0x58],                    0.0),
    ("nightmare",             [0x74, 0xB1, 0xB2, 0xB3],  95.1),
    ("ossein ram",            [0x591],                  72.0),
    ("pack horse",            [0x123],                  29.1),
    ("pack llama",            [0x124],                  29.1),
    ("panther",               [0xD6],                   53.1),
    ("parrot",                [0x33F],                   0.0),
    ("phoenix",               [0x340],                 102.0),
    ("pig",                   [0xCB],                   11.1),
    ("platinum drake",        [0x589, 0x58A],           85.0),
    ("polar bear",            [0xD5],                   35.1),
    ("predator hellcat",      [0x7F],                   90.0),
    ("rabbit",                [0xCD],                    0.0),
    ("rat",                   [0xEE],                    0.0),
    ("reptalon",              [0x114],                 101.1),
    ("ridable llama",         [0xDC],                   29.1),
    ("ridgeback",             [0xBB],                   83.1),
    ("ruddy boura",           [0x2CB],                  19.1),
    ("rune beetle",           [0xF4],                   93.9),
    ("saber-toothed tiger",   [0x588],                 102.0),
    ("savage ridgeback",      [0xBC],                   83.1),
    ("scorpion",              [0x30],                   47.1),
    ("serpentine dragon",     [0x67],                  108.0),
    ("sewer rat",             [0xEE],                    0.0),
    ("shadow wyrm",           [0x6A],                  105.0),
    # 0x3 was here and is WRONG - it is the zombie body. It came from a bad
    # extraction: ServUO's Sheep.cs has `return (Body == 0xCF ? 3 : 0);` and the
    # regex read the `==` comparison as an assignment, harvesting the 3.
    ("sheep",                 [0xCF, 0xDF],             11.1),
    ("skittering hopper",     [0x12E],                   0.0),
    ("skree",                 [0x2DD],                  95.1),
    ("slime",                 [0x33],                   23.1),
    ("slith",                 [0x2DE],                  80.7),
    ("snake",                 [0x34],                   59.1),
    ("snow leopard",          [0x40, 0x41],             53.1),
    ("squirrel",              [0x116],                   0.0),
    ("stone slith",           [0x2DE],                  65.1),
    ("stygian drake",         [0x58E],                  85.0),
    ("swamp dragon",          [0x31A, 0x31F],           93.9),
    ("timber wolf",           [0xE1],                   23.1),
    ("triceratops",           [0x587],                 102.0),
    ("tsuki wolf",            [0xFA],                   96.0),
    ("unicorn",               [0x7A],                   95.1),
    ("walrus",                [0xDD],                   35.1),
    ("white wolf",            [0x22, 0x25],             65.1),
    ("white wyrm",            [0x31, 0xB4],             96.3),
    # base(name, Utility.RandomBool() ? 1254 : 1255, ...) - both, not just one.
    ("wild tiger",            [0x4E6, 0x4E7],           95.1),
    ("wolf spider",           [0x2E0],                  59.1),
]

# Bodies shared by more than one species. Seeing one of these is not enough to
# identify the animal - the creature's name has to be checked too.
AMBIGUOUS_BODIES = {
    0xC:   ["dragon", "frost dragon", "greater dragon"],
    0x27:  ["greater mongbat", "mongbat"],
    0x33:  ["corrosive slime", "slime"],
    0x3B:  ["dragon", "frost dragon", "greater dragon"],
    0x3C:  ["cold drake", "drake"],
    0x3D:  ["cold drake", "drake"],
    0x62:  ["hell hound", "ice hound"],
    0x74:  ["dread warhorse", "nightmare"],
    0xC9:  ["cat", "hell cat"],
    0xCD:  ["jack rabbit", "rabbit"],
    0xDC:  ["llama", "ridable llama"],
    0xEE:  ["rat", "sewer rat"],
    0x2CB: ["high plains boura", "lowland boura", "ruddy boura"],
    0x2CC: ["battle chicken lizard", "chicken lizard"],
    0x2DE: ["slith", "stone slith"],
}


# =============================================================================
# RESISTANCES
# =============================================================================
#
# Extracted from ServUO Scripts/Mobiles by tools/extract_resistances.py - the
# same source the animal catalogue came from, and authoritative for a
# ServUO-derived shard in a way an OSI wiki is not.
#
# Order is (PHYSICAL, FIRE, COLD, POISON, ENERGY).
#
# ServUO declares each as a RANGE - SetResistance(Type, min, max) - because
# every creature rolls its own within it. These are the MIDPOINTS, which is
# what an average specimen has.
#
# A resistance ServUO never sets is 0, and that is real rather than missing:
# a chicken declares Physical and nothing else. An early version of the
# extractor required all five and silently dropped every low-level animal.
#
# The table is NOT limited to tameable species. What gets shot at is by
# definition the stuff you are NOT taming - "lesser hiryu" is here for exactly
# that reason - so anything worth attacking needs a row whether or not it can
# be tamed. Add more with the extractor.
#
# 109 of the 112 catalogue species are here. Bird, parrot and giant beetle are
# absent - bird declares no resistances at all and randomises its name into
# crow/raven/magpie, and the other two are not in Scripts/Mobiles in this
# ServUO version. All three are harmless, and weakest_damage_type() returns
# None for anything it does not know rather than guessing.
SPECIES_RESISTANCES = {
    "alligator":             ( 30,   7,   0,   7,   0),
    "bake kitsune":          ( 50,  80,  50,  50,  50),
    "battle chicken lizard": ( 17,  10,   0,   0,   0),
    "black bear":            ( 22,   0,  12,   7,   0),
    "blood fox":             ( 55,  25,  60,  30,  35),
    "boar":                  ( 12,   7,   0,   7,   0),
    "brown bear":            ( 25,   0,  17,  12,   0),
    "bull":                  ( 27,   0,  12,   0,   0),
    "bull frog":             (  7,   0,   0,   0,   0),
    "cat":                   (  7,   0,   0,   0,   0),
    "chicken":               (  3,   0,   0,   0,   0),
    "chicken lizard":        ( 17,  10,   0,   0,   0),
    "cold drake":            ( 57,  35,  82,  45,  45),
    "corrosive slime":       (  7,   0,   0,  17,   0),
    "cougar":                ( 22,   7,  12,   7,   0),
    "cow":                   ( 10,   0,   0,   0,   0),
    "crimson drake":         ( 40,  35,  35,  45,  40),
    "cu sidhe":              ( 57,  35,  77,  40,  77),
    "deathwatch beetle":     ( 37,  22,  22,  65,  27),
    "desert ostard":         ( 17,  10,   0,   0,   0),
    "dire wolf":             ( 22,  15,   7,   7,  12),
    "dog":                   ( 12,   0,   0,   0,   0),
    "dragon":                ( 60,  65,  35,  30,  40),
    "dragon wolf":           ( 50,  35,  35,  45,  45),
    "drake":                 ( 47,  55,  45,  25,  35),
    "dread spider":          ( 45,  25,  25, 100,  25),
    "dread warhorse":        ( 70,  30,  30,  55,  45),
    "eagle":                 ( 22,  12,  22,   7,   7),
    "ferret":                ( 47,  12,  35,  23,  22),
    "fire beetle":           ( 40,  72,  10,  30,  30),
    "fire steed":            ( 35,  75,  25,  35,  35),
    "forest ostard":         ( 17,   0,   0,   0,   0),
    "frenzied ostard":       ( 27,  12,   0,  22,  22),
    "frost dragon":          ( 88,  62,  90,  67,  70),
    "frost mite":            ( 65,  20,  95,  60,  42),
    "frost spider":          ( 27,   7,  45,  25,  15),
    "gaman":                 ( 60,  40,  40,  50,  40),
    "gargoyle pet":          ( 60,  40,  40,  40,  40),
    "giant ice worm":        ( 32,   0,  85,  20,  15),
    "giant rat":             ( 17,   7,   0,  30,   0),
    "giant spider":          ( 17,   0,   0,  30,   0),
    "giant toad":            ( 22,   7,   0,   0,   7),
    "goat":                  ( 10,   0,   0,   0,   0),
    "gorilla":               ( 22,   7,  12,   0,   0),
    "great hart":            ( 22,   0,   7,   0,   0),
    "greater dragon":        ( 72,  77,  47,  50,  62),
    "greater mongbat":       ( 20,   0,   0,   0,   0),
    "grey wolf":             ( 17,  12,  22,  12,  12),
    "grizzly bear":          ( 30,   0,  20,   7,   7),
    "hell cat":              ( 30,  85,   0,   0,  17),
    "hell hound":            ( 28,  35,   0,  15,  15),
    "high plains boura":     ( 55,  37,  15,  35,  35),
    "hind":                  ( 10,   0,   5,   0,   0),
    "hiryu":                 ( 62,  80,  20,  45,  45),
    "horse":                 ( 17,   0,   0,   0,   0),
    "ice hound":             ( 30,   0,  45,  15,  15),
    "imp":                   ( 30,  45,  25,  35,  35),
    "iron beetle":           ( 57,  25,  25,  35,  50),
    "jack rabbit":           (  3,   0,   0,   0,   0),
    "ki-rin":                ( 60,  40,  30,  30,  30),
    "lesser hiryu":          ( 57,  70,  10,  35,  35),   # kill on sight - not tameable
    "lava lizard":           ( 40,  37,   0,  30,  30),
    "lion":                  ( 45,  40,  35,  35,  30),
    "llama":                 ( 17,   0,   0,   0,   0),
    "lowland boura":         ( 55,  37,  15,  35,  35),
    "mongbat":               (  7,   0,   0,   0,   0),
    "mountain goat":         ( 15,   7,  15,  12,  12),
    "nightmare":             ( 60,  35,  35,  35,  25),
    "ossein ram":            ( 55,  15,  45,  35,  45),
    "pack horse":            ( 22,  12,  22,  12,  12),
    "pack llama":            ( 30,  12,  12,  12,  12),
    "panther":               ( 22,   7,  12,   7,   0),
    "phoenix":               ( 50,  65,   0,  30,  45),
    "pig":                   ( 12,   0,   0,   0,   0),
    "platinum drake":        ( 40,  40,  40,  45,  40),
    "polar bear":            ( 30,   0,  70,  20,  12),
    "predator hellcat":      ( 30,  35,   0,   0,  10),
    "rabbit":                (  7,   0,   0,   0,   0),
    "rat":                   (  7,   0,   0,   7,   0),
    "reptalon":              ( 58,  40,  40,  57,  77),
    "ridable llama":         ( 12,   7,   7,   7,   7),
    "ridgeback":             ( 20,   7,   7,   7,   7),
    "ruddy boura":           ( 55,  37,  15,  35,  35),
    "rune beetle":           ( 52,  42,  42,  85,  50),
    "saber-toothed tiger":   ( 45,  35,  55,  35,  45),
    "savage ridgeback":      ( 17,  12,  17,  12,  12),
    "scorpion":              ( 22,  12,  22,  45,  12),
    "serpentine dragon":     ( 37,  30,  30,  30,  30),
    "sewer rat":             (  7,   0,   0,  20,   7),
    "shadow wyrm":           ( 70,  55,  50,  25,  55),
    "sheep":                 (  7,   0,   0,   0,   0),
    "skittering hopper":     (  7,   0,  15,   0,   7),
    "skree":                 ( 60,  50,  32,  60,  32),
    "slime":                 (  7,   0,   0,  15,   0),
    "slith":                 ( 37,  40,   0,  30,  27),
    "snake":                 ( 17,   0,   0,  25,   0),
    "snow leopard":          ( 22,   7,  35,  15,  25),
    "squirrel":              ( 32,  12,  32,  22,  22),
    "stone slith":           ( 52,  25,  15,  35,  35),
    "stygian drake":         ( 60,  65,  35,  35,  65),
    "swamp dragon":          ( 37,  25,  30,  25,  35),
    "timber wolf":           ( 17,   7,  12,   7,   7),
    "triceratops":           ( 75,  45,  45,  35,  45),
    "tsuki wolf":            ( 50,  60,  60,  60,  60),
    "unicorn":               ( 60,  32,  32,  60,  32),
    "walrus":                ( 22,   7,  22,   7,   7),
    "white wolf":            ( 17,  12,  22,  12,  12),
    "white wyrm":            ( 62,  20,  85,  45,  45),
    "wild tiger":            ( 65,  30,  59,  35,  30),
    "wolf spider":           ( 32,  25,  30, 100,  30),
}

# =============================================================================
# HOSTILE CREATURES
# =============================================================================
#
# HOSTILE_HITS and HOSTILE_BODIES are EXTRACTED FROM SERVUO by
# tools/extract_hostiles.py - every creature whose FightMode is anything but
# Aggressor or None, i.e. that attacks without being attacked first. The
# number is the midpoint of its SetHits(min, max), and it is what picks the
# spell: the client only sees other mobiles' health as a percentage, so a
# monster's real size has to come from the source.
#
# HOSTILE_BODIES is for monsters ServUO gives a RANDOM PERSONAL NAME - an orc
# is "Grak", a lizardman "Sssik", a daemon "Zorlak" - which no name table can
# match. Those are acted on by body, and only when notoriety is red as well
# (KILL_BODY_NOTORIETY). Human, elf and gargoyle bodies are kept out: those
# are what players wear.
#
# OFFICIAL_HOSTILE_NAMES is the cross-reference: UOGuide's Category:Monsters
# (565 names, 2026-10-25) less everything already above, less the tameable
# catalogue, less pages that are not a creature at all ("Goblins",
# "Champion", "Wandering Healer"). Their hit points are not known, so they are
# sized by SPELL_UNKNOWN_IS_BIG.
#
# Tameable species appear here too where ServUO makes them hostile - a dire
# wolf is quarry when you hold a dire wolf deed and a threat when you do not.
# A species you hold an unfilled deed for is NEVER attacked.

HOSTILE_HITS = {
    "abscess":                        7505,
    "abyssal abomination":             675,
    "abyssmal horror":                6000,
    "acid elemental":                  204,
    "acid slug":                       351,
    "adrian":                        60000,
    "agapite elemental":               144,
    "air elemental":                   150,
    "alligator":                        53,
    "ancient wyrm":                    684,
    "andros":                        60000,
    "anlorlem":                        575,
    "anlorvaglem":                    3205,
    "anlorzen":                        350,
    "ant lion":                        156,
    "anzuanord":                       180,
    "arcane daemon":                   108,
    "arch deamon":                     651,
    "arctic ogre lord":                514,
    "ballem":                          550,
    "betballem":                        95,
    "betrayer":                        270,
    "black order assassin":            470,
    "black order mage":                607,
    "black order thief":               807,
    "black solen infiltrator":         156,
    "black solen queen":               156,
    "black solen warrior":             101,
    "black solen worker":               65,
    "blackthorn juggernaut":           210,
    "blood elemental":                 342,
    "blood fox":                       195,
    "bloodworm":                       398,
    "bog thing":                       510,
    "bogle":                            53,
    "bogling":                          65,
    "bone demon":                     3600,
    "bone knight":                     134,
    "bone mage":                        53,
    "bronze elemental":                144,
    "bulbous putrification":          1221,
    "chaos daemon":                    100,
    "chaos dragoon":                   200,
    "chaos dragoon elite":             313,
    "chief paroxysmus":              50000,
    "clan chitter assistant":          132,
    "clan ribbon courtier":           2077,
    "clan ribbon plague rat":           92,
    "clan ribbon supplicant":          127,
    "clan scratch henchrat":          2065,
    "clan scratch savage wolf":         65,
    "clan scratch scrounger":          135,
    "clan scratch tinkerer":          2046,
    "clockwork scorpion":              180,
    "cold drake":                      475,
    "copper elemental":                144,
    "coral snake":                     166,
    "corporeal brume":                1200,
    "corpser":                         101,
    "corrosive slime":                  17,
    "corrupted soul":                   65,
    "crimson dragon":                25000,
    "crimson drake":                   249,
    "crystal daemon":                  210,
    "crystal elemental":               150,
    "crystal hydra":                  1475,
    "crystal lattice seeker":          450,
    "crystal vortex":                  375,
    "cyclopean warrior":               216,
    "dark guardian":                   165,
    "deep sea serpent":                203,
    "devourer of souls":               650,
    "dire wolf":                        65,
    "doppleganger":                    110,
    "dragon":                          486,
    "dragon wolf":                     830,
    "drake":                           249,
    "dread horn":                    50000,
    "dread spider":                    125,
    "dream wraith":                    600,
    "drelgor the impaler":             133,
    "dryad":                           312,
    "dull copper elemental":           144,
    "earth elemental":                 180,
    "effete putrid gargoyle":          110,
    "effete undead gargoyle":           67,
    "efreet":                          204,
    "elder gazer":                     186,
    "elite ninja":                     300,
    "enraged earth elemental":         525,
    "enslaved gargoyle":               199,
    "enslaved goblin keeper":          174,
    "enslaved goblin mage":            174,
    "enslaved goblin scout":           182,
    "enslaved gray goblin":            179,
    "enslaved green goblin":           184,
    "ettin":                            90,
    "exodus minion":                   540,
    "exodus overseer":                 360,
    "fairy dragon":                    400,
    "fan dancer":                      390,
    "fetid essence":                   600,
    "fire ant":                        299,
    "fire beetle":                     200,
    "fire daemon":                    1100,
    "fire elemental":                   84,
    "flesh golem":                     113,
    "fleshrenderer":                  4500,
    "flurry":                          475,
    "frost dragon":                   2150,
    "frost mite":                      900,
    "frost ooze":                       15,
    "frost spider":                     53,
    "frost troll":                     148,
    "gargoyle":                         96,
    "gargoyle destroyer":              483,
    "gargoyle enforcer":               483,
    "gargoyle pet":                    306,
    "gargoyle shade":                   62,
    "gazer":                            66,
    "gazer larva":                      41,
    "ghoul":                            53,
    "giant black widow":                53,
    "giant ice serpent":               138,
    "giant ice worm":                  138,
    "giant rat":                        32,
    "giant serpent":                   120,
    "giant spider":                     53,
    "giant toad":                       53,
    "gibberling":                       92,
    "golden elemental":                144,
    "golem":                           180,
    "gore fiend":                      104,
    "gray goblin":                     176,
    "gray goblin keeper":              186,
    "gray goblin mage":                140,
    "greater dragon":                 1500,
    "greater mongbat":                  41,
    "greater poison elemental":        676,
    "green goblin":                    185,
    "green goblin alchemist":          196,
    "green goblin scout":              186,
    "gremlin":                          70,
    "grimmoch drummel":                193,
    "grobu":                          1267,
    "harpy":                            65,
    "headless one":                     23,
    "hell cat":                         57,
    "hell hound":                      215,
    "hiryu":                          1000,
    "horde minion":                     17,
    "hungry coconut crab":              12,
    "hydra":                          1492,
    "ice elemental":                   102,
    "ice fiend":                       234,
    "ice hound":                        95,
    "imp":                              62,
    "interred grizzle":               1500,
    "iron beetle":                     796,
    "juka lord":                       270,
    "juka mage":                       150,
    "juka warrior":                    180,
    "kappa":                           165,
    "kaze kemono":                     290,
    "kepetch":                         350,
    "kepetch ambusher":                538,
    "killer pumpkin":                  500,
    "korpre":                           55,
    "kraken":                          461,
    "lady melisande":                100000,
    "lady of the snow":                610,
    "lava elemental":                  280,
    "lava lizard":                      83,
    "lava serpent":                    240,
    "lava snake":                       30,
    "leather wolf":                     95,
    "lesser hiryu":                    500,
    "leviathan":                      1500,
    "lich":                            111,
    "lich lord":                       276,
    "lifestealer":                    4625,
    "lion":                            360,
    "lord oaks":                     12000,
    "lysander gathenwale":             193,
    "maddening horror":                660,
    "mantra effervescence":            200,
    "medusa":                        60000,
    "meer captain":                     62,
    "mimic":                           543,
    "minion of scelestus":           30000,
    "minotaur":                        320,
    "minotaur captain":                420,
    "minotaur scout":                  368,
    "mistral":                         497,
    "moloch":                          185,
    "mongbat":                           5,
    "monstrous interred grizzle":    50000,
    "morg bergen":                     193,
    "mummy":                           215,
    "navrey night-eyes":             32500,
    "night terror":                  50000,
    "niporailem":                    10250,
    "ogre":                            108,
    "ogre lord":                       514,
    "oni":                             465,
    "ophidian matriarch":              276,
    "orc bomber":                      109,
    "orc brute":                       514,
    "orc chopper":                     118,
    "orc scout":                        65,
    "orcish lord":                     109,
    "orcish mage":                      80,
    "ortanord":                        100,
    "ossein ram":                      500,
    "patchwork skeleton":               65,
    "pestilent bandage":               430,
    "pit fiend":                       234,
    "plague beast":                    361,
    "plague beast lord":              1800,
    "plague spawn":                    150,
    "platinum drake":                  249,
    "poison elemental":                282,
    "predator hellcat":                114,
    "primeval lich":                 30000,
    "protector":                       400,
    "putrid undead gargoyle":          662,
    "putrid undead guardian":          553,
    "pyre":                           1861,
    "quagmire":                         98,
    "rai-ju":                          240,
    "raptor":                          371,
    "ravager":                         168,
    "reaper":                           84,
    "red death":                      1572,
    "red solen infiltrator":           156,
    "red solen queen":                 156,
    "red solen warrior":               101,
    "red solen worker":                 65,
    "relanord":                        450,
    "reptalon":                        882,
    "restless soul":                    20,
    "revenant":                        270,
    "revenant lion":                   265,
    "ronin":                           350,
    "rotting corpse":                 1200,
    "rotworm":                         225,
    "rune beetle":                     330,
    "sand vortex":                      56,
    "scorpion":                         56,
    "sea serpent":                     118,
    "sentinel spider":                 262,
    "serpentine dragon":               480,
    "sewer rat":                         6,
    "shade":                            53,
    "shadow dweller":                  111,
    "shadow iron elemental":           144,
    "shadow wyrm":                     578,
    "shimmering effusion":           20000,
    "silvani":                         600,
    "silver serpent":                  156,
    "skeletal dragon":                 578,
    "skeletal drake":                  350,
    "skeletal knight":                 134,
    "skeletal lich":                  1200,
    "skeletal mage":                    53,
    "skeleton":                         41,
    "skree":                           252,
    "slasher of veils":              57500,
    "slime":                            17,
    "slith":                            84,
    "snake":                            17,
    "snow elemental":                  204,
    "spectral armour":                 189,
    "spectre":                          53,
    "stone gargoyle":                  156,
    "stone harpy":                     185,
    "stone monster":                   141,
    "stone slith":                     160,
    "stygian dragon":                30000,
    "stygian drake":                   495,
    "succubus":                        332,
    "swamp tentacle":                   65,
    "tangling root":                   238,
    "tavara sewel":                    193,
    "tempest":                         602,
    "tentacles of the harrower":       570,
    "terathan avenger":                334,
    "terathan drone":                   30,
    "terathan matriarch":              216,
    "terathan warrior":                114,
    "thrasher":                        622,
    "titan":                           336,
    "tormented minotaur":             4100,
    "toxic slith":                     206,
    "trapdoor spider":                 134,
    "travesty":                      35000,
    "treefellow":                      125,
    "treefellow guardian":             812,
    "triceratops":                    1150,
    "triton":                          675,
    "troglodyte":                      321,
    "troll":                           114,
    "tsuki wolf":                      413,
    "twaulo":                         7500,
    "undead gargoyle":                 250,
    "undead guardian":                 138,
    "unfrozen mummy":                 1500,
    "usagrallem ballem":              2100,
    "valorite elemental":              144,
    "vampire bat":                      60,
    "vasanord":                       5100,
    "verite elemental":                144,
    "vicious macaw":                   750,
    "virulent":                        678,
    "viscera":                         215,
    "void manifestation":             2400,
    "vollem":                          307,
    "wailing banshee":                  83,
    "wanderer of the void":            375,
    "water elemental":                 165,
    "white wyrm":                      444,
    "wight":                           200,
    "wisp":                            126,
    "wolf spider":                     155,
    "wraith":                           53,
    "wyvern":                          133,
    "yamandon":                       1700,
    "yomotsu elder":                   850,
    "yomotsu priest":                  508,
    "yomotsu warrior":                 508,
    "zealot of khaldun":               459,
    "zombie":                           35,
}

HOSTILE_BODIES = {
    0x7:    ("orc", 77),
    0x9:    ("daemon", 294),
    0x11:   ("orc", 65),
    0x23:   ("lizardman", 65),
    0x24:   ("lizardman", 65),
    0x28:   ("balron", 651),
    0x2A:   ("ratman", 65),
    0x4E:   ("ancient lich", 577),
    0x7B:   ("ethereal warrior", 411),
    0x7C:   ("evil mage", 56),
    0x7D:   ("evil mage lord", 56),
    0x7E:   ("evil mage lord", 56),
    0x80:   ("pixie", 15),
    0x82:   ("fire gargoyle", 225),
    0x8E:   ("ratman", 98),
    0x8F:   ("ratman", 98),
    0x132:  ("impaler", 5000),
    0x137:  ("shadow knight", 5000),
    0x139:  ("darknight creeper", 4000),
    0x13E:  ("demon knight", 30000),
}

OFFICIAL_HOSTILE_NAMES = [
    "abyssal infernal", "acid slime", "adrian the glorious lord",
    "allosaurus", "anchisaur", "ancient hellhound", "andros the dread lord",
    "angered spirit", "archaeosaurus", "archmage", "bane chosen dragon rider",
    "bane chosen guard", "bane chosen hound master", "bane chosen recruit",
    "barracoon the piper", "birling blades", "black order grand mage",
    "black order high executioner", "black order master thief",
    "blackrock elemental", "blackrock golem", "blightborn slime",
    "blood witch", "bone daemon", "bone magi", "bone swordslinger",
    "boneweaver", "bound soul", "brigand", "cave troll", "centaur",
    "chaos vortex", "charybdis", "chest guardian", "chiikkaha the toothed",
    "chikkaha the toothed", "clan chitter tinkerer", "clay golem", "coil",
    "controller", "corgul the soulbinder", "corrupted wisp",
    "corrupted wyvern", "covetous revenant", "covetous wyrm",
    "crystal sea serpent", "crystal wisp", "daemon berserker",
    "daemon mongbat", "dark father", "dark knight", "dark wisp", "darkmane",
    "dazzled harpy", "deathwatch beetle hatchling", "dendrite",
    "diabolical seaweed", "dimetrosaur", "diseased blood elemental",
    "diseased lich", "dragon turtle", "dread pirate", "echidnite",
    "enraged colossus", "enslaved goblin alchemist", "ensorcled wisp",
    "eternal gazer", "executioner", "exodus drone", "exodus juggernaut",
    "exodus minion lord", "exodus sentinel", "exodus zealot",
    "fallen warrior", "feral treefellow", "fezzik the ogre cook",
    "flame elemental", "gallusaurus", "gargoyle assassin", "giant tentacle",
    "gnaw", "greater earth elemental", "greater phoenix", "grim reaper",
    "grizzled mare", "grubber", "guile", "harbinger", "headless miner",
    "hellion", "hellsteed", "hungry ogre", "hydros", "ilhenir the stained",
    "infernus", "insane dryad", "irk", "khal ankur", "lady jennifyr",
    "lady lissith", "lady marai", "lady sabrix", "large ogre lord",
    "lesser oni", "light daemon", "lithos", "lizardman defender",
    "lizardman squatter", "lizardman witchdoctor", "lurg", "magma lizard",
    "malefic", "master jonath", "master mikael", "master theophilus",
    "meer eternal", "meer mage", "meer warrior", "mephitis", "miasma",
    "minotaur general", "molten earth elemental", "moug-guur",
    "mud elemental", "myrmidex drone", "myrmidex larvae", "myxkion", "naba",
    "najasaurus", "neira the necromancer", "nether vortex",
    "ogre bonecrusher", "ophidian apprentice mage", "ophidian avenger",
    "ophidian berserker", "ophidian brood queen", "ophidian enforcer",
    "ophidian healer", "ophidian justicar", "ophidian knight-errant",
    "ophidian shaman", "ophidian warrior", "ophidian zealot",
    "orc footsoldier", "osiredon the scalis enforcer", "paralithode",
    "parasitic eel", "paroxysmus' swamp dragon", "pestilent bandages",
    "phantom", "pirate", "plague beast spawn", "priest of mondain",
    "prometheoid", "purifying blood elemental", "putrefier",
    "putrid swamp bog", "pyros", "quartz elemental", "rakktavi",
    "ratman archer", "ratman assassin", "ratman mage", "rend",
    "renegade changeling", "rift guardian", "rikktor", "rock mite",
    "sagittarri", "saliva", "satyr", "saurosaurus", "savage (female)",
    "savage (male)", "savage rider", "savage shaman",
    "savage warrior (female)", "savage warrior (male)", "searing elemental",
    "semidar", "shadow fiend", "shadow hound", "shadow wisp", "silenii",
    "silver serpent (small)", "silverback gorilla", "sir patrick",
    "skeletal mare", "skeletal steed", "skeletrex",
    "solen infiltrator (queen)", "solen infiltrator (warrior)", "solen queen",
    "solen warrior", "solen worker", "soulbound apprentice mage",
    "soulbound battle mage", "soulbound pirate captain",
    "soulbound pirate raider", "soulbound spell slinger",
    "soulbound swashbuckler", "speckled scorpion", "spectral armor",
    "spectral spellbinder", "sphynx", "spite", "stone elemental",
    "strange gazer", "stratos", "sudiva", "swoop", "szavetra", "tangle",
    "tangling roots", "the harrower", "tikitavi", "titan rockhurler",
    "toxic ooze", "twaulo of the glade", "tyball's shadow",
    "unbound energy vortex", "ursadane", "usagralem ballem",
    "vampire mongbat", "venom elemental", "vicious drake", "vile cadaver",
    "vitavi", "void daemon", "void shadow", "vortex elemental",
    "war alligator", "whipping vine", "wind elemental", "winter reaper",
    "yukki onna", "zealot of khaldun knight", "zealot of khaldun summoner",
    "zipactriotl", "zombie skeleton",
]


# ---------------------------------------------------------------------------
# SPELLS
#
# Which schools you actually have. A spell from a school not listed here is
# never chosen, so trimming this is how you stop it reaching for something you
# cannot cast.
#
# Note WILDFIRE IS SPELLWEAVING, not Mysticism - checked in ServUO, it lives in
# Scripts/Spells/Spellweaving/Wildfire.cs. Casting it as the wrong school just
# fails.
AVAILABLE_SCHOOLS = ["magery", "necromancy", "spellweaving", "mysticism"]

# Damage spells, from ServUO Scripts/Spells. `base` is the first argument to
# GetNewAosDamage, which is the spell's base damage before resistances.
#
#     (name, school, damage type, base damage, is area)
#
# Area spells are listed for completeness but are excluded from single-target
# choices by ALLOW_AREA_SPELLS below - they hit everything nearby, including
# the animal you are trying to tame.
#
# Spells whose damage is not a simple GetNewAosDamage call are deliberately
# absent rather than guessed at: Poison Strike and Wither (Necromancy),
# Wildfire, Thunderstorm and Essence of Wind (Spellweaving), and Earthquake
# (Magery) all compute damage differently. They can be added once measured.
SPELL_TABLE = [
    ("Bombard",            "mysticism",     "physical", 40, False),
    ("Chain Lightning",    "magery",        "energy", 51, True ),
    ("Eagle Strike",       "mysticism",     "energy", 19, False),
    ("Energy Bolt",        "magery",        "energy", 40, False),
    ("Explosion",          "magery",        "fire", 40, False),
    ("Fireball",           "magery",        "fire", 19, False),
    ("Flame Strike",       "magery",        "fire", 48, False),
    ("Hail Storm",         "mysticism",     "cold", 51, True ),
    ("Harm",               "magery",        "cold", 17, False),
    ("Lightning",          "magery",        "energy", 23, False),
    ("Magic Arrow",        "magery",        "fire", 10, False),
    ("Meteor Swarm",       "magery",        "fire", 51, True ),
]

# Area spells hit everything around them, which during a tame includes your own
# target. Off by default for that reason.
#
# This governs the DAMAGE TABLE only - which spell is picked to kill one
# creature. Wildfire below is a separate thing: a deliberate answer to a crowd,
# chosen because it is a crowd, not because the table rated it highest.
ALLOW_AREA_SPELLS = False

# -----------------------------------------------------------------------------
# WILDFIRE - the answer to being swarmed
#
# Fighting a pack one at a time means every one of them is hitting you for the
# whole fight. Wildfire is a field: it burns everything standing in it, so a
# crowd costs one cast instead of one fight each.
#
# IT WILL ALSO BURN THE ANIMAL YOU ARE TAMING. That is not a bug and it is the
# same reason ALLOW_AREA_SPELLS is False - you stand adjacent to your quarry to
# tame it, so anything that reaches the things attacking you reaches it too.
# The trade is deliberate: losing one animal beats being killed by five, and a
# dead quarry is re-tamed next lap. Set WILDFIRE_SPARE_QUARRY = True to refuse
# the cast whenever the quarry is inside the blast instead, which in practice
# means it almost never fires.
#
# Wildfire is SPELLWEAVING - checked in ServUO, Scripts/Spells/Spellweaving/
# Wildfire.cs - and spellweaving needs an arcane focus in the pack. Without
# one the cast simply fails; cast_at reports it and the ordinary fight carries
# on, so a character without a focus loses nothing but the attempt.
WILDFIRE_ENABLED = True

# How many attackers it takes to be worth a field. 2 is "more than one".
WILDFIRE_MIN_ENEMIES = 2

# Mana to keep back for it. ServUO prices Wildfire at 50.
WILDFIRE_MANA = 50

# ms between casts. The field lasts a while and stacking them on one spot adds
# nothing - this stops a swarm that keeps arriving draining you dry.
WILDFIRE_COOLDOWN_MS = 15000

# Tiles the field is assumed to cover, used only to decide whether the quarry
# is inside it when WILDFIRE_SPARE_QUARRY is on.
WILDFIRE_BLAST_TILES = 3

# Refuse to cast when the creature being tamed is inside the blast. Off,
# because standing next to the quarry is what taming IS - see the note above.
WILDFIRE_SPARE_QUARRY = False

WILDFIRE_SPELL = "Wildfire"
WILDFIRE_SCHOOL = "spellweaving"

_RESIST_ORDER = ["physical", "fire", "cold", "poison", "energy"]


def species_resistances(name):
    """{type: value} for a species, or None if it is not in the table."""
    low = (name or "").strip().lower()
    row = SPECIES_RESISTANCES.get(low)
    if row is None:
        # The catalogue name and the creature's own name can differ in
        # punctuation - "ki-rin" against "ki rin" - so try it loosely too.
        squashed = re.sub(r"[^a-z0-9]+", "", low)
        for key, value in SPECIES_RESISTANCES.items():
            if re.sub(r"[^a-z0-9]+", "", key) == squashed:
                row = value
                break
    if row is None:
        return None
    return dict(zip(_RESIST_ORDER, row))


def usable_spells(allow_area=None):
    """The spells you can actually cast, as (name, school, type, base)."""
    if allow_area is None:
        allow_area = ALLOW_AREA_SPELLS
    out = []
    for name, school, kind, base, area in SPELL_TABLE:
        if school not in AVAILABLE_SCHOOLS:
            continue
        if area and not allow_area:
            continue
        out.append((name, school, kind, base))
    return out


def expected_damage(base, resistance):
    """What a spell of `base` damage lands after `resistance` per cent."""
    return base * max(0, 100 - int(resistance)) / 100.0


def best_spell_against(name, allow_area=None):
    """The spell that lands hardest on this species, or None if unknown.

    NOT simply "lowest resistance". Base damage matters just as much, and the
    two disagree often enough to matter:

        a hiryu resists cold 20 and energy 45, so the lowest resistance says
        Harm - but Harm is base 17 against Energy Bolt's 40, so the bolt lands
        22 where Harm lands 13.6. Energy Bolt wins, which is what actually
        happens in game.

    Returns (spell, school, type, expected damage), or None for a creature not
    in the table - an unknown one should be fought with whatever you would
    normally use rather than a choice made from no information.
    """
    resistances = species_resistances(name)
    if not resistances:
        return None

    best = None
    for spell, school, kind, base in usable_spells(allow_area):
        if kind not in resistances:
            continue
        landed = expected_damage(base, resistances[kind])
        if best is None or landed > best[3]:
            best = (spell, school, kind, landed)
    return best


def weakest_damage_type(name, among=None):
    """The damage type this species resists least, or None if unknown.

    Kept for reporting - it answers "what is it soft against", which is not
    the same question as "what should I cast". Use best_spell_against for that.
    """
    resistances = species_resistances(name)
    if not resistances:
        return None
    if among is None:
        among = sorted(set(kind for _n, _s, kind, _b in usable_spells()))
    usable = dict((t, resistances[t]) for t in among if t in resistances)
    if not usable:
        return None
    return min(usable, key=lambda t: usable[t])


# =============================================================================
# SERVER MESSAGES  (ServUO/RunUO Scripts/Skills/AnimalTaming.cs)
# =============================================================================

MSG_SUCCESS = [
    "It seems to accept you as master.",              # 502799
    # ALSO A SUCCESS. ServUO AnimalTaming.cs sends this INSTEAD of 502799
    # when you have owned the creature before - and then makes it your pet
    # exactly the same. It used to sit in MSG_SKIP, so a re-tamed creature
    # was written off as "cannot be tamed by you", ignored, and left
    # following you with no deed. Confirmed in source 2026-10-25.
    "That wasn't even challenging.",                  # 502797
]

MSG_RETRY = [
    "You fail to tame the creature.",                 # 502798
    "You seem to anger the beast!",                   # 502805
    "The animal is too angry to continue taming.",    # 502794
    "You must wait a few moments to use another skill.",
]

MSG_REPOSITION = [
    "You are too far away to continue taming.",       # 502795
    "That is too far away.",
]

# Its own outcome now, not a reposition: getting closer does not get you
# round a wall. Counted against TAME_MAX_BLOCKED.
MSG_BLOCKED = [
    "You do not have a clear path to the animal you are taming",  # 1049654
]

MSG_SKIP = [
    # Not always a skip: if the tame landed while its message was missed,
    # the creature IS ours. tame() checks is_our_pet before writing it off.
    "That animal looks tame already.",                # 502804
    "That creature cannot be tamed.",                 # 1049655
    "You can't tame that!",                           # 502801
    "You have no chance of taming this creature.",    # 502806
    "This animal has had too many owners and is too upset for you to tame.",
    "That creature can only be tamed by males.",      # 1049653
    "That creature can only be tamed by females.",    # 1049652
    "You must subdue this creature before you can tame it!",  # 1054025
]

MSG_CONTESTED = [
    "Someone else is already taming this.",           # 502802
]

MSG_ABORT = [
    "You have too many followers to tame that creature.",  # 1049611
    "You are dead, and cannot continue taming.",           # 502796
]


# ---------------------------------------------------------------------------
# Casting - ServUO Scripts/Spells/Base/Spell.cs and the two spells, verbatim.
#
# Read with a journal TIMESTAMP, never after Journal.Clear(): a cast happens
# in the middle of a taming attempt, and clearing the journal there is
# exactly how a tame's success message got thrown away.
# ---------------------------------------------------------------------------

SPELL_DISTURBED = ("Your concentration is disturbed, thus ruining thy "
                   "spell.")                                   # 500641
SPELL_NOT_RECOVERED = "You have not yet recovered from casting a spell."  # 502644
SPELL_ALREADY_CASTING = "You are already casting a spell."    # 502642
SPELL_NO_REAGENTS = "More reagents are needed for this spell."  # 502630
SPELL_NO_MANA = "Insufficient mana"                           # 502625, prefix
SPELL_NOT_SEEN = "Target can not be seen."                    # 500237
SPELL_TOO_FAR = "That is too far away."                       # 500446


# ---------------------------------------------------------------------------
# Peacemaking - ServUO Scripts/Skills/Peacemaking.cs, verbatim.
#
# Note there is NO message for "you have no instrument": the skill simply does
# nothing. That silence is why find_instrument() is checked first.
# ---------------------------------------------------------------------------

PEACE_PROMPT = "Whom do you wish to calm?"
PEACE_PICK_INSTRUMENT = "What instrument shall you play?"      # 500617

PEACE_SUCCESS = "You play hypnotic music, calming your target."
PEACE_ALREADY = "That creature is already being calmed."
PEACE_HOPELESS = "You have no chance of calming that creature."
PEACE_FAILED = "You attempt to calm your target, but fail."
PEACE_PLAYED_POORLY = "You play poorly, and there is no effect."
PEACE_NO_INSTRUMENT = ("The instrument you are trying to play is no longer in "
                       "your backpack!")

PEACE_ALL = [PEACE_SUCCESS, PEACE_ALREADY, PEACE_HOPELESS, PEACE_FAILED,
             PEACE_PLAYED_POORLY, PEACE_NO_INSTRUMENT]


# =============================================================================
# RUNTIME STATE
# =============================================================================

_species = {}            # name -> {"name", "bodies", "min_tame"}
_patterns = []           # [(species, compiled regex)] longest name first
_active = {}             # name -> {"species", "deed": serial}
_body_owners = {}        # body -> [species name, ...] for active species only
_deed_graphics = list(DEED_GRAPHICS)
_scanned_once = False
_last_scan = 0.0


# =============================================================================
# HELPERS
# =============================================================================

def log(text, hue=HUE_INFO):
    Misc.SendMessage("[FillDeeds] " + text, hue, False)


def debug(text, hue=HUE_INFO):
    if DEBUG:
        log(text, hue)


def journal_hit(messages):
    for text in messages:
        if Journal.Search(text):
            return True
    return False


def journal_lines():
    try:
        return [e.Text for e in Journal.GetJournalEntry(0.0)]
    except Exception:
        return []


def dump_journal(prefix):
    if not DEBUG:
        return
    lines = journal_lines()
    if not lines:
        log("%s: journal was silent." % prefix, HUE_WARN)
        return
    for line in lines:
        log("%s: %s" % (prefix, line), HUE_INFO)


def clear_cursor():
    """Drop any stale target cursor.

    Target.WaitForTarget returns True for a cursor that is already open, so a
    leftover one silently swallows the next TargetExecute - including the
    deed's.
    """
    Target.ClearQueue()
    if Target.HasTarget():
        Target.Cancel()
        Misc.Pause(200)
        Target.ClearQueue()
    return not Target.HasTarget()


def move(direction):
    """Run one step. Tolerates both the 1-arg and 2-arg Player.Run signatures."""
    try:
        return Player.Run(direction, True)
    except TypeError:
        return Player.Run(direction)


def direction_to(dx, dy):
    """UO Direction names. X grows east, Y grows south."""
    if dx > 0 and dy < 0:
        return "Right"      # NE
    if dx > 0 and dy > 0:
        return "Down"       # SE
    if dx < 0 and dy > 0:
        return "Left"       # SW
    if dx < 0 and dy < 0:
        return "Up"         # NW
    if dx > 0:
        return "East"
    if dx < 0:
        return "West"
    if dy > 0:
        return "South"
    return "North"


def step_toward(mob):
    dx = mob.Position.X - Player.Position.X
    dy = mob.Position.Y - Player.Position.Y
    if dx == 0 and dy == 0:
        return False
    return move(direction_to(dx, dy))


def approach_tile(mob):
    """A tile one step short of the creature - its own tile is occupied."""
    dx = mob.Position.X - Player.Position.X
    dy = mob.Position.Y - Player.Position.Y
    ox = 0 if dx == 0 else (-1 if dx > 0 else 1)
    oy = 0 if dy == 0 else (-1 if dy > 0 else 1)
    return (mob.Position.X + ox, mob.Position.Y + oy)


# How many timed-out-and-went-nowhere calls in a row. See PATHFIND_REFUSALS.
_pathfind_refused = [0]

# Said once, not once per leg.
_timeout_warned = [False]


def reset_pathfinder():
    """Trust the pathfinder again. Called when a new creature is picked up."""
    _pathfind_refused[0] = 0


def pathfinder_usable():
    """False once the pathfinder has proved it only blocks here."""
    return _pathfind_refused[0] < PATHFIND_REFUSALS


def pathfind_to(x, y):
    """One pathfinder call, timed.

    The timing is the point. PathFinding.Go is the one call in this script
    that can hold the whole thing for minutes, and while it does, nothing
    hears "skip", nothing hears "ignore", and no clock runs.
    """
    before = here()
    started = time.time()
    route = PathFinding.Route()
    route.X = x
    route.Y = y
    route.MaxRetry = 2
    route.StopIfStuck = True
    route.IgnoreMobile = True
    route.UseResync = True
    route.DebugMessage = False

    # Setting an attribute Razor's Route does not have raises, and a
    # .NET-backed object rejects a value of the wrong type outright. Neither
    # is worth taking the script down for - without the timeout the guards
    # below are weaker, not gone.
    try:
        route.Timeout = PATH_LEG_TIMEOUT_S
    except Exception as err:
        if not _timeout_warned[0]:
            _timeout_warned[0] = True
            log("PathFinding.Route has no usable Timeout on this build (%s). "
                "Walking still works, but a blocked walk now relies on the "
                "slow-call count rather than the leg timeout." % err, HUE_WARN)

    try:
        result = PathFinding.Go(route)
    except Exception as err:
        # A pathfinder that throws must not end the run. It happens against
        # bad destinations, and every caller already treats "did not get
        # there" as an ordinary outcome.
        debug("PathFinding.Go failed for %d,%d: %r" % (x, y, err), HUE_WARN)
        result = False
    spent = (time.time() - started) * 1000.0

    after = here()
    if after is not None and before is not None and after != before:
        _pathfind_refused[0] = 0
    elif spent >= PATHFIND_SLOW_MS:
        _pathfind_refused[0] += 1
        debug("The pathfinder spent %.1fs and moved us nowhere (%d in a row)."
              % (spent / 1000.0, _pathfind_refused[0]), HUE_WARN)
        if not pathfinder_usable():
            log("The pathfinder is only blocking here - walking by hand "
                "instead so the script keeps listening.", HUE_WARN)
    return result


# =============================================================================
# SPECIES NAME MATCHING
# =============================================================================

def build_species():
    """Load the catalogue, apply the overrides, compile the name patterns."""
    _species.clear()
    del _patterns[:]

    rows = list(ANIMAL_CATALOGUE) + list(EXTRA_ANIMALS)
    only = set(n.strip().lower() for n in ONLY_ANIMALS if n.strip())
    never = set(n.strip().lower() for n in NEVER_ANIMALS if n.strip())

    for name, bodies, min_tame in rows:
        key = name.strip().lower()
        if not key or not bodies:
            continue
        if only and key not in only:
            continue
        if key in never:
            continue
        _species[key] = {"name": key, "bodies": list(bodies),
                         "min_tame": float(min_tame)}

    for key, species in _species.items():
        # "ki-rin" also matches "ki rin" and "kirin"; \b stops "rat" matching
        # inside a longer word.
        parts = [p for p in re.split(r"[^a-z0-9]+", key) if p]
        if not parts:
            continue
        pattern = r"\b" + r"[^a-z0-9]*".join(re.escape(p) for p in parts) + r"\b"
        _patterns.append((species, re.compile(pattern)))

    # Longest name first so "hell cat" wins over "cat" and
    # "dread warhorse" over "horse".
    _patterns.sort(key=lambda pair: -len(pair[0]["name"]))

    # The hostility tables are keyed on the same species names, so they are
    # built here - after ONLY_ANIMALS/NEVER_ANIMALS have decided what exists.
    build_aggression()

    # Anything EXTRA_ANIMALS adds may collide with a catalogue body. Fold those
    # collisions into AMBIGUOUS_BODIES so they get name-verified too. The
    # hardcoded entries stay regardless of what ONLY_ANIMALS filtered out.
    owners = {}
    for key, species in _species.items():
        for body in species["bodies"]:
            owners.setdefault(body, []).append(key)
    for body, names in owners.items():
        if len(names) > 1:
            merged = set(AMBIGUOUS_BODIES.get(body, [])) | set(names)
            AMBIGUOUS_BODIES[body] = sorted(merged)

    if only:
        missing = only - set(_species)
        if missing:
            log("ONLY_ANIMALS names not in the catalogue: %s"
                % ", ".join(sorted(missing)), HUE_WARN)

    return len(_species) > 0


def match_species(text):
    """First (longest) catalogue species named in `text`, or None."""
    if not text:
        return None
    low = text.lower()
    for species, pattern in _patterns:
        if pattern.search(low):
            return species
    return None


# =============================================================================
# DEED SCANNING
# =============================================================================

def split_runtogether(raw):
    """Separate tooltip properties that arrive concatenated.

    Real deed text: "Level: 2Creature Type: KirinFilled: 24/60Gold: 100%".
    Lowercasing that gives "kirinfilled", where the trailing \\b in a species
    pattern can never match. Inserting a space at each lower/digit -> upper seam
    turns it into "kirin filled".
    """
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", raw)


def item_text(item):
    """Name + tooltip of an item: de-concatenated and lowercased."""
    Items.WaitForProps(item, PROPS_TIMEOUT)
    parts = []
    if item.Name:
        parts.append(item.Name)
    try:
        parts.extend(Items.GetPropStringList(item))
    except Exception:
        pass
    return split_runtogether(" ".join(parts)).lower()


def field_value(text, label):
    """Value of a "label: value" tooltip field, or None.

    Fields run into each other, so the value ends at the next field's label:
    "creature type: kirin filled: 24/60" -> "kirin".
    """
    marker = label + ":"
    idx = text.find(marker)
    if idx < 0:
        return None
    rest = text[idx + len(marker):]
    colon = rest.find(":")
    if colon < 0:
        return rest.strip()
    words = rest[:colon].split()
    if len(words) > 1:
        words = words[:-1]        # the trailing word is the next field's label
    return " ".join(words).strip()


def species_from_deed(text):
    """Which species a deed is for. Explicit type field wins over free text."""
    for label in DEED_SPECIES_FIELDS:
        value = field_value(text, label.strip().lower())
        if value:
            species = match_species(value)
            if species is not None:
                return species
    return match_species(text)


def deed_progress(text):
    """(filled, capacity) from a progress field, or None if not stated."""
    for label in DEED_PROGRESS_FIELDS:
        value = field_value(text, label.strip().lower())
        if not value:
            continue
        found = re.search(r"(\d+)\s*/\s*(\d+)", value)
        if found:
            return (int(found.group(1)), int(found.group(2)))
    return None


def is_held(item):
    """Is this item inside the player's own containers?

    Do NOT compare RootContainer to Player.Serial: on this shard RootContainer
    reports the backpack's *item* serial (0x41D40F58), not the player's mobile
    serial, so that test rejects every deed you own.
    """
    roots = [Player.Serial]
    backpack = Player.Backpack
    if backpack is not None:
        roots.append(backpack.Serial)

    if item.RootContainer in roots:
        return True

    # RootContainer may have stopped at a sub-bag; walk up the chain.
    parent = item.Container
    for _ in range(MAX_CONTAINER_DEPTH):
        if parent in roots:
            return True
        if not parent or parent <= 0:
            return False
        holder = Items.FindBySerial(parent)
        if holder is None:
            return False
        parent = holder.Container
    return False


def looks_like_deed(text):
    if not DEED_NAME_HINTS:
        return True
    for hint in DEED_NAME_HINTS:
        if hint.strip().lower() in text:
            return True
    return False


def pack_items(graphics):
    """Items held by the player, optionally narrowed to certain graphics."""
    f = Items.Filter()
    f.Enabled = True
    f.OnGround = 0
    for graphic in graphics or []:
        f.Graphics.Add(graphic)
    found = Items.ApplyFilter(f)
    if not found:
        return []
    return [i for i in found if is_held(i)]


def scan_deeds(full=False):
    """Rebuild the hunt list from the deeds in the pack. Returns species count."""
    global _scanned_once

    graphics = None if full or not NARROW_RESCAN else _deed_graphics
    items = pack_items(graphics if graphics else None)

    if len(items) > MAX_PACK_SCAN:
        log("Pack has %d items; only reading the first %d."
            % (len(items), MAX_PACK_SCAN), HUE_WARN)
        items = items[:MAX_PACK_SCAN]

    skill = Player.GetSkillValue("Animal Taming")
    found = {}
    skipped_skill = []

    for item in items:
        # Hear only - never break. A half-read pack would leave the hunt
        # list wrong, and the flags are sticky, so the word is spent by
        # whoever can act on it the moment this returns. A full scan is
        # one tooltip per item and there can be hundreds.
        hear_commands()
        text = item_text(item)
        if not looks_like_deed(text):
            continue
        species = species_from_deed(text)
        if species is None:
            debug("Deed-like item names no known species: %s"
                  % (item.Name or "0x%X" % item.ItemID), HUE_WARN)
            continue

        progress = deed_progress(text)
        if progress and SKIP_FULL_DEEDS and progress[0] >= progress[1]:
            debug("%s deed is full (%d/%d) - skipping it."
                  % (species["name"], progress[0], progress[1]), HUE_WARN)
            continue

        if SKIP_ABOVE_SKILL and species["min_tame"] > skill:
            if species["name"] not in skipped_skill:
                skipped_skill.append(species["name"])
            continue
        if species["name"] in found:
            continue        # already have a deed for it; this one is a spare

        found[species["name"]] = {"species": species, "deed": item.Serial}
        if item.ItemID not in _deed_graphics:
            _deed_graphics.append(item.ItemID)
        where = "" if not progress else " [%d/%d]" % (progress[0], progress[1])
        debug("Deed: %s -> %s%s" % (item.Name or "0x%X" % item.ItemID,
                                    species["name"], where), HUE_GOOD)

    if not found and not full and NARROW_RESCAN and _scanned_once:
        # Narrow scan came up empty - the deeds may have a new graphic.
        return scan_deeds(full=True)

    _active.clear()
    _active.update(found)

    _body_owners.clear()
    for entry in _active.values():
        for body in entry["species"]["bodies"]:
            _body_owners.setdefault(body, []).append(entry["species"]["name"])

    if skipped_skill:
        log("Skipping (taming %.1f too low): %s"
            % (skill, ", ".join(sorted(skipped_skill))), HUE_WARN)

    _scanned_once = True
    return len(_active)


# Serials already double-clicked this run. A deed that survives the click is
# not clicked again: whatever it wanted, clicking it harder is not the answer.
_cashed = set()


def forget_cashed():
    """Only a run start calls this."""
    _cashed.clear()


def full_deeds_in_pack():
    """Every completed order in the pack, as (item, species name, filled, cap).

    Read with the SAME helpers the hunt list uses - item_text, looks_like_deed
    and deed_progress - so a deed this can see is a deed scan_deeds can see,
    and the two can never disagree about what "full" means.
    """
    out = []
    graphics = _deed_graphics if (NARROW_RESCAN and _deed_graphics) else None
    for item in pack_items(graphics):
        hear_commands()         # a tooltip each; hear, do not abandon
        try:
            if int(item.Serial) in _cashed:
                continue
        except Exception:
            continue
        text = item_text(item)
        if not looks_like_deed(text):
            continue
        progress = deed_progress(text)
        if not progress or progress[0] < progress[1]:
            continue
        species = species_from_deed(text)
        out.append((item, species["name"] if species else "unknown",
                    progress[0], progress[1]))
    return out


def cash_full_deeds():
    """Double-click every completed order in the pack. How many were clicked."""
    if not CASH_FULL_DEEDS:
        return 0
    try:
        full = full_deeds_in_pack()
    except Exception as err:
        debug("could not look for full orders: %r" % (err,), HUE_WARN)
        return 0
    if not full:
        return 0

    used = 0
    for item, name, filled, capacity in full:
        if CASH_MAX_PER_PASS and used >= CASH_MAX_PER_PASS:
            break
        try:
            serial = int(item.Serial)
        except Exception:
            continue
        # Recorded BEFORE the click, not after. If the click throws, or the
        # client dies between the two, the alternative is a deed clicked
        # again on every pass for the rest of the run.
        _cashed.add(serial)
        log("Taming order for %s is full (%d/%d) - opening it."
            % (name, filled, capacity), HUE_GOOD)
        try:
            Items.UseItem(serial)
        except Exception as err:
            log("  could not open it: %r" % (err,), HUE_WARN)
            continue
        used += 1
        sleep_ms(CASH_PAUSE_MS)
    return used


def rescan(reason):
    global _last_scan
    _last_scan = time.time()
    before = sorted(_active)
    # Before the list is rebuilt, so an order that just filled is opened and
    # then is not listed as a deed with no room left in it.
    cash_full_deeds()
    count = scan_deeds()
    after = sorted(_active)
    if after != before:
        if after:
            log("Hunting (%s): %s" % (reason, ", ".join(after)), HUE_GOOD)
        else:
            log("No usable taming order deeds in your pack (%s)." % reason, HUE_WARN)
    return count


# =============================================================================
# IDENTIFYING A CREATURE
# =============================================================================

def mob_name(mob):
    """The creature's name, asking the server for it if Razor has not got it."""
    if mob.Name:
        return mob.Name
    Mobiles.WaitForProps(mob, PROPS_TIMEOUT)
    fresh = Mobiles.FindBySerial(mob.Serial)
    if fresh is not None and fresh.Name:
        return fresh.Name
    Mobiles.SingleClick(mob)
    Misc.Pause(600)
    fresh = Mobiles.FindBySerial(mob.Serial)
    if fresh is not None and fresh.Name:
        return fresh.Name
    return None


def is_never_tameable(name):
    """Obviously untameable things, matched on the creature's own name.

    A backstop for when a body value is wrong or a shard reuses one. The name
    check below is the real guard; this catches the case where something scores
    a species match it should not.
    """
    low = (name or "").lower()
    for word in NEVER_TAME_WORDS:
        word = word.strip().lower()
        if word and word in low:
            return word
    return None


def identify(mob):
    """Which species with a deed is this? None means do not touch it.

    THE CREATURE'S NAME DECIDES, not its body.

    Body is only a cheap pre-filter for the scan. It is not proof: two species
    can share one, a shard can reuse one, and a bad catalogue entry can invent
    one - a stray 0x3 in the sheep entry, which is the ZOMBIE body, is exactly
    how this script came to target zombies. So every candidate has its name read
    and matched before anything is targeted, and anything whose name cannot be
    read is left alone. A missed tame costs nothing; taming the wrong thing, or
    swinging at an untameable monster, costs a lot.
    """
    owners = _body_owners.get(mob.Body)
    contenders = AMBIGUOUS_BODIES.get(mob.Body)
    if not owners and not contenders:
        return None

    # A guildmate's pet, or a vendor or mannequin. Checked before the name -
    # it costs nothing. Everything else goes on to the tooltip check at the
    # end; see TAME_NEVER_NOTORIETY for why colour alone is not enough.
    try:
        notoriety = int(mob.Notoriety)
    except Exception:
        notoriety = 0
    if notoriety in TAME_NEVER_NOTORIETY:
        debug("Body 0x%X at notoriety %d is a guildmate's pet or "
              "invulnerable - not quarry." % (mob.Body, notoriety))
        return None

    name = mob_name(mob)
    if not name:
        if REQUIRE_NAME_MATCH:
            debug("Body 0x%X: name will not load - leaving it alone."
                  % mob.Body, HUE_WARN)
            return None
        # Opt-out path: trust the body, but only when it is unambiguous.
        if contenders:
            return None
        return _active[owners[0]]["species"]

    banned = is_never_tameable(name)
    if banned:
        debug("'%s' matches NEVER_TAME_WORDS (%r) - ignoring." % (name, banned),
              HUE_WARN)
        return None

    species = match_species(name)
    if species is None:
        debug("'%s' (body 0x%X) is not a species in the catalogue - ignoring."
              % (name, mob.Body), HUE_WARN)
        return None
    if species["name"] not in _active:
        debug("'%s' is a %s - no deed for that." % (name, species["name"]),
              HUE_INFO)
        return None

    # The name says one thing and the body another: distrust it.
    if mob.Body not in species["bodies"]:
        debug("'%s' reads as %s but its body 0x%X is not one of that species' "
              "bodies %s - ignoring."
              % (name, species["name"], mob.Body,
                 ["0x%X" % b for b in species["bodies"]]), HUE_WARN)
        return None

    # Checked LAST, because it costs a tooltip read and only matters for a
    # creature that is otherwise exactly what we are after.
    text = mobile_tooltip(mob)
    for word in ("(tame)", "(bonded)", "(summoned)"):
        if word in text:
            debug("'%s' is %s - somebody's already." % (name, word), HUE_INFO)
            return None
    # Blue (or orange, criminal) with no pet tag: wild only for the species
    # that are blue in the wild. Anything else at that colour is a pet whose
    # tooltip has not loaded - left alone rather than walked to.
    innocent_wild = set(n.strip().lower() for n in INNOCENT_WILD_SPECIES)
    if notoriety not in TAME_NOTORIETY             and species["name"] not in innocent_wild:
        debug("'%s' is notoriety %d with no pet tag - a %s is never that "
              "colour wild, so it is somebody's." % (name, notoriety,
                                                    species["name"]))
        return None
    if is_paragon(mob, text):
        log("'%s' is a PARAGON - it cannot be tamed. Leaving it." % name,
            HUE_WARN)
        return None

    return species


def is_paragon(mob, text=None):
    """Whether this creature spawned as a paragon. `text`: its tooltip, if
    already read.

    ServUO (Scripts/Mobiles/Special/Paragon.cs) marks one twice: its tooltip
    carries "(Paragon)" (cliloc 1049646) and it is hued PARAGON_HUE. Either
    is enough. A paragon cannot be tamed, and it has several times the
    normal hit points, so it is neither quarry nor something to stand and
    trade Magic Arrows with.
    """
    if not PARAGON_IGNORE:
        return False
    try:
        if int(mob.Color) == PARAGON_HUE:
            return True
    except Exception:
        pass
    if text is None:
        text = mobile_tooltip(mob)
    return "paragon" in text


# =============================================================================
# SEARCH
# =============================================================================

# Serials the script walked at and never managed to cast at. NOT Razor's
# ignore list: that one is cleared at the top of every lap on purpose, and
# this is the thing that must outlive the clearing.
_never_attempted = set()


def forget_never_attempted():
    """Drop the memory. Only the start of a run calls this - a lap must not,
    or the whole point of keeping it apart from Razor's list is lost."""
    _never_attempted.clear()


def never_attempted(serial):
    """Was this creature already walked at without a single cast?"""
    if not DROP_NEVER_ATTEMPTED:
        return False
    try:
        return int(serial) in _never_attempted
    except Exception:
        return False


def drop_never_attempted(serial, label):
    """Write a creature off for the run: we never got as far as trying."""
    if not DROP_NEVER_ATTEMPTED:
        return
    try:
        _never_attempted.add(int(serial))
    except Exception:
        return
    log("%s was never reachable enough to try - not looking at it again this "
        "run." % label, HUE_WARN)


def z_of(thing):
    """A mobile's Z, or None if it cannot be read."""
    try:
        return int(thing.Position.Z)
    except Exception:
        return None


def land_z(x, y):
    """The real height of the land at a tile, or None if it cannot be read.

    Out of the client's own map files, so it is right wherever the character
    happens to be standing - including ground that sits below 0.
    """
    try:
        return int(Statics.GetLandZ(int(x), int(y), int(Player.Map)))
    except Exception as err:
        debug("could not read the land height at %s,%s: %r" % (x, y, err))
        return None


def below_the_map(mob):
    """Is this creature under the ground at its own tile?

    Nothing stands below the land it is on, so a creature reading lower than
    the land beneath it is not somewhere that can be walked to.

    A map that cannot be read answers False. Refusing creatures because a
    lookup failed would do more harm than the thing this guards against.
    """
    if not UNDER_MAP_ENABLED:
        return False
    theirs = z_of(mob)
    if theirs is None:
        return False
    try:
        x, y = int(mob.Position.X), int(mob.Position.Y)
    except Exception:
        return False
    ground = land_z(x, y)
    if ground is None:
        return False
    return theirs < ground - UNDER_LAND_TOLERANCE


# Answers already had from the client. Houses do not move, and the cordon
# below asks about the same tiles over and over - 25 lookups per candidate
# tile, several candidates per leg - so without this the walk would spend
# more time asking than walking. Dropped when the spot is left.
_house_tiles = {}
HOUSE_CACHE_MAX = 20000


def where(thing):
    """Serial, body and POSITION of whatever is being worked, as one line.

    Printed beside every "found" and every giving-up line, because the one
    question a log cannot answer after the fact is WHICH thing on screen the
    script had hold of. Read it against Razor's inspector:

        found  a white wolf  0x000886C6 body 0x0025  at 4035,543,0
               me at 4040,548,10  flat 5  dZ -10

    A serial of 0x40000000 or higher is an ITEM, not a creature - a rug, a
    decoration, something lying on the ground - and nothing in this script
    should ever have been walking at one. dZ is the height difference, which
    is the half of "distance" that Player.DistanceTo does not measure and
    that cost a whole round of chasing animals under the world.

    Never raises: a diagnostic that can end the run is worse than no
    diagnostic.
    """
    try:
        serial = int(getattr(thing, "Serial", 0) or 0)
    except Exception:
        serial = 0
    body = getattr(thing, "Body", None)
    if body is None:
        body = getattr(thing, "ItemID", None)
    try:
        tx = int(thing.Position.X)
        ty = int(thing.Position.Y)
        tz = int(z_of(thing) or 0)
    except Exception:
        return "0x%X (position unreadable)" % serial

    parts = ["0x%08X" % serial]
    if serial >= 0x40000000:
        parts.append("** AN ITEM, NOT A CREATURE **")
    if body is not None:
        try:
            parts.append("body 0x%04X" % int(body))
        except Exception:
            pass
    parts.append("at %d,%d,%d" % (tx, ty, tz))

    try:
        px = int(Player.Position.X)
        py = int(Player.Position.Y)
        pz = int(z_of(Player) or 0)
        parts.append("me at %d,%d,%d" % (px, py, pz))
        parts.append("flat %d" % max(abs(tx - px), abs(ty - py)))
        parts.append("dZ %+d" % (tz - pz))
    except Exception:
        pass

    try:
        ground = land_z(tx, ty)
        if ground is not None:
            parts.append("land %s" % ground)
    except Exception:
        pass
    return "  ".join(parts)


# Newest first. Kept apart from the log on purpose: the log is a history
# and this is a state, and the two want different shapes.
_watch_rows = []

# The last layout sent. An unchanged window is not re-sent, because sending
# it again snaps it back to WATCH_X / WATCH_Y and undoes a drag.
_watch_last = [""]


def watch(verdict, thing=None, note=""):
    """Say what the script has hold of - in the journal AND on screen.

    One call site per detection, so the two can never drift apart. The
    window is a convenience; the journal line is the record.

    NEVER RAISES AND NEVER WAITS. A diagnostic that can end the run, or
    that blocks on a gump answer, is worse than no diagnostic - and this
    one is called from inside the walk, which is the last place in this
    file that can afford to stop listening.
    """
    line = verdict if thing is None else "%s  %s" % (verdict, where(thing))
    if note:
        line = "%s  (%s)" % (line, note)
    log("  " + line, HUE_INFO)
    if not WATCH_GUMP:
        return
    try:
        # The same detection twice over is one detection. A walk reports
        # the creature it is working every lap, and without this the window
        # fills with four copies of the same line and loses the history
        # that makes it worth having.
        if not _watch_rows or _watch_rows[0] != line:
            _watch_rows.insert(0, line)
        del _watch_rows[max(1, int(WATCH_ROWS)):]
        draw_watch()
    except Exception:
        pass


def wrap_watch(text):
    """One detection as the one or two lines it takes up on screen."""
    words = str(text).split()
    out = []
    line = ""
    for word in words:
        nxt = word if not line else line + " " + word
        if len(nxt) > WATCH_CHARS and line:
            out.append(line)
            line = "    " + word         # continuations are indented
        else:
            line = nxt
    if line:
        out.append(line)
    return out or [""]


def draw_watch():
    """Redraw the window, if there is anything new to show."""
    rows = []
    for index, text in enumerate(_watch_rows):
        for line in wrap_watch(text):
            rows.append((index, line))
    body = "|".join(line for _i, line in rows)
    if body == _watch_last[0]:
        return
    _watch_last[0] = body

    height = 38 + 18 * max(1, len(rows))
    gd = Gumps.CreateGump(movable=True)
    Gumps.AddBackground(gd, 0, 0, WATCH_WIDTH, height, 30546)
    Gumps.AddAlphaRegion(gd, 0, 0, WATCH_WIDTH, height)
    Gumps.AddLabel(gd, 10, 8, HUE_GOOD, "FillTameDeeds - what it has hold of")
    y = 30
    for index, text in rows:
        Gumps.AddLabelCropped(gd, 10, y, WATCH_WIDTH - 20, 18,
                              HUE_GOOD if index == 0 else HUE_INFO, text)
        y += 18
    Gumps.SendGump(WATCH_GUMP_ID, Player.Serial, WATCH_X, WATCH_Y,
                   gd.gumpDefinition, gd.gumpStrings)


def close_watch():
    """Take the window away when the run ends."""
    if not WATCH_GUMP:
        return
    try:
        Gumps.CloseGump(WATCH_GUMP_ID)
    except Exception:
        pass


def forget_houses():
    """A new spot is a different neighbourhood. Only work_spot calls this."""
    _house_tiles.clear()


def tile_is_house(x, y):
    """Is this tile covered by a house? None when the client will not say.

    None and False are kept apart on purpose. False means the client looked
    and there is no house; None means the lookup is not available on this
    build, and the callers treat that as "no house" rather than refusing
    every creature on the map.
    """
    try:
        key = (int(x), int(y))
    except Exception:
        return None
    if key in _house_tiles:
        return _house_tiles[key]

    if not hasattr(Statics, "CheckDeedHouse"):
        answer = None
    else:
        try:
            answer = bool(Statics.CheckDeedHouse(key[0], key[1]))
        except Exception as err:
            debug("could not ask about a house at %s,%s: %r" % (x, y, err))
            answer = None

    if len(_house_tiles) >= HOUSE_CACHE_MAX:
        _house_tiles.clear()
    _house_tiles[key] = answer
    return answer


def on_a_house(mob):
    """Is this creature standing on house ground - inside, under or on it?"""
    if not HOUSE_SKIP_ENABLED:
        return False
    try:
        x, y = int(mob.Position.X), int(mob.Position.Y)
    except Exception:
        return False
    if tile_is_house(x, y) is not True:
        return False
    if HOUSE_SKIP_SHARED:
        return True
    # Configured to allow taming indoors: only refuse it when WE are not on
    # house ground, because then there are walls between us.
    try:
        ours = tile_is_house(int(Player.Position.X), int(Player.Position.Y))
    except Exception:
        ours = None
    return ours is not True


def near_a_house(x, y, clearance=None):
    """Is this tile a plot tile, or within `clearance` tiles of one?"""
    if not HOUSE_WALK_AROUND:
        return False
    if clearance is None:
        clearance = HOUSE_CLEARANCE
    for dx in range(-clearance, clearance + 1):
        for dy in range(-clearance, clearance + 1):
            if tile_is_house(x + dx, y + dy) is True:
                return True
    return False


def ring_tiles(cx, cy, radius):
    """The tiles exactly `radius` away from (cx, cy), as a square ring."""
    out = []
    for dx in range(-radius, radius + 1):
        for dy in range(-radius, radius + 1):
            if max(abs(dx), abs(dy)) == radius:
                out.append((cx + dx, cy + dy))
    return out


def clear_walk_tile(tx, ty):
    """Where to actually aim, given we want to end up at (tx, ty).

    Unchanged when the tile is already clear of every plot. Otherwise the
    closest tile outside the cordon, searched in rings so the first one
    found is the nearest, and tie-broken towards where we stand so the
    detour is one we can actually walk.

    If nothing within HOUSE_DETOUR_RANGE is clear - a rune inside a village,
    say - the original tile is returned. Refusing to walk at all would be
    worse than walking where we meant to.
    """
    if not HOUSE_WALK_AROUND:
        return (int(tx), int(ty))
    try:
        tx, ty = int(tx), int(ty)
    except Exception:
        return (tx, ty)
    if not near_a_house(tx, ty):
        return (tx, ty)

    try:
        px, py = int(Player.Position.X), int(Player.Position.Y)
    except Exception:
        px, py = tx, ty

    for radius in range(1, HOUSE_DETOUR_RANGE + 1):
        clear = [(x, y) for x, y in ring_tiles(tx, ty, radius)
                 if not near_a_house(x, y)]
        if clear:
            clear.sort(key=lambda t: (max(abs(t[0] - px), abs(t[1] - py)),
                                      t[1], t[0]))
            spot = clear[0]
            debug("%d,%d is inside a house cordon - aiming at %d,%d instead."
                  % (tx, ty, spot[0], spot[1]))
            return spot
    debug("No clear ground within %d tiles of %d,%d - aiming there anyway."
          % (HOUSE_DETOUR_RANGE, tx, ty), HUE_WARN)
    return (tx, ty)

def mobile_distance(one, other):
    """Tiles between two mobiles - Chebyshev, which is what the server uses.

    Player.DistanceTo measures from YOUR character, and the question here is
    how far a player is from a CREATURE, which is a different pair entirely.
    """
    try:
        return max(abs(int(one.Position.X) - int(other.Position.X)),
                   abs(int(one.Position.Y) - int(other.Position.Y)))
    except Exception:
        return 9999


def is_other_player(mob):
    """A player, and not the one running this script.

    The tooltip is what decides. Body alone is not enough - NPCs wear the same
    ones - and neither is notoriety, since most players are blue like most
    townsfolk. Only a player carries the rank line.
    """
    try:
        if int(mob.Serial) == int(Player.Serial):
            return False
    except Exception:
        return False
    try:
        if int(mob.Body) not in PLAYER_BODIES:
            return False
    except Exception:
        return False
    # BOTH SIDES SQUASHED, and that is not belt-and-braces. mobile_tooltip
    # runs split_runtogether, which inserts a space at every lower-to-upper
    # seam - so "PvM Rank:" arrives as "pv m rank:" and a literal match on
    # "pvm rank:" can never succeed. Dropping everything that is not a letter
    # or a digit from both sides makes the test immune to that, and to
    # whatever spacing the shard uses.
    squashed = re.sub(r"[^a-z0-9]+", "", mobile_tooltip(mob))
    mark = re.sub(r"[^a-z0-9]+", "", (PLAYER_TOOLTIP_MARK or "").lower())
    return bool(mark) and mark in squashed


def nearby_players(range_tiles=None):
    """Every other player in scan range. [] when the check is switched off.

    `range_tiles` is the scan this is serving, so a creature found by the far
    scan is still checked for someone standing over it - which it would not
    be if this always looked only as far as SCAN_RANGE.
    """
    if not AVOID_OTHER_TAMERS:
        return []
    if range_tiles is None:
        range_tiles = SCAN_RANGE
    try:
        f = Mobiles.Filter()
        f.Enabled = True
        f.RangeMax = range_tiles + AVOID_PLAYER_TILES
        for body in PLAYER_BODIES:
            f.Bodies.Add(body)
        found = list(Mobiles.ApplyFilter(f) or [])
    except Exception as err:
        debug("player scan failed: %r" % (err,), HUE_WARN)
        return []
    return [mob for mob in found if is_other_player(mob)]


def claimed_by_another(mob, players):
    """Is a player standing close enough to this creature to be taming it?"""
    if not AVOID_OTHER_TAMERS or not players:
        return False
    for person in players:
        if mobile_distance(mob, person) <= AVOID_PLAYER_TILES:
            return True
    return False


def scan_candidates(range_tiles):
    """Deed-backed species within `range_tiles`, nearest first, filtered."""
    if not _body_owners:
        return []

    f = Mobiles.Filter()
    f.Enabled = True
    f.RangeMax = range_tiles
    f.CheckIgnoreObject = True
    for body in _body_owners:
        f.Bodies.Add(body)

    found = Mobiles.ApplyFilter(f)
    if not found:
        return []

    nearest = [m for m in found if not never_attempted(m.Serial)]

    # Under the world, under a floor, or a storey up. Dropped before anything
    # walks at it - this is the one that had the script pinned on a spot
    # trying to reach an animal below the map.
    grounded = []
    buried = 0
    housed = 0
    for mob in nearest:
        if below_the_map(mob):
            buried += 1
            Misc.IgnoreObject(mob.Serial)
            continue
        # Inside a house, under its floor, or on its steps. Same reasoning as
        # above and the same treatment: never walked at in the first place.
        if on_a_house(mob):
            housed += 1
            Misc.IgnoreObject(mob.Serial)
            continue
        grounded.append(mob)
    if buried:
        debug("Skipping %d creature(s) under the map - below the land at "
              "their own tile." % buried)
    if housed:
        debug("Skipping %d creature(s) standing on a house." % housed)
    nearest = grounded

    # Anything a player is standing over is theirs. NOT written off - they
    # will move on, and the creature is fair game again the moment they do -
    # so this is a filter on every scan rather than a memory.
    players = nearby_players(range_tiles)
    if players:
        kept = []
        taken = 0
        for mob in nearest:
            if claimed_by_another(mob, players):
                taken += 1
                continue
            kept.append(mob)
        if taken:
            debug("Leaving %d creature(s) alone - a player is standing with "
                  "them." % taken)
        nearest = kept

    nearest.sort(key=lambda m: Player.DistanceTo(m))
    return nearest


def find_candidates():
    """Deed-backed species to hunt, nearest first.

    SCAN_RANGE first, and only if that finds nothing does it reach out to
    FAR_SCAN_RANGE. Close work is therefore unchanged - a creature at the
    edge of the screen can never pull the script away from one at its feet -
    and the reach only costs a second filter call when the script would
    otherwise be standing still with nothing to do.
    """
    near = scan_candidates(SCAN_RANGE)
    if near or not FAR_SCAN_ENABLED or FAR_SCAN_RANGE <= SCAN_RANGE:
        return near

    far = scan_candidates(FAR_SCAN_RANGE)
    if far:
        debug("Nothing within %d tiles; %d further out, nearest %s at %d."
              % (SCAN_RANGE, len(far), mob_name(far[0]) or "?",
                 Player.DistanceTo(far[0])))
    return far


# =============================================================================
# MOVEMENT
# =============================================================================

def tile_distance(x, y):
    """Tiles from here to a coordinate - Chebyshev, as the server measures.

    Player.DistanceTo takes a mobile, and the whole point here is a place
    where a mobile is NOT any more.
    """
    try:
        return max(abs(int(Player.Position.X) - int(x)),
                   abs(int(Player.Position.Y) - int(y)))
    except Exception:
        return 9999


# THE FEET.
#
# One anchor and one clock, kept at module level so the answer can be read
# after the walk that earned it has already returned - approach() says only
# True or False, and "it never went anywhere" has to be told apart from the
# ordinary failures to be worth a different verdict.
_feet = {"at": None, "since": 0.0}


def here():
    """Where the character is standing, or None if it cannot be read."""
    try:
        return (int(Player.Position.X), int(Player.Position.Y))
    except Exception:
        return None


def reset_feet():
    """Start the clock again.

    MUST be called wherever standing still is the JOB rather than a failure -
    the top of a taming attempt, the top of a lap of a fight - or the watch
    below accuses a character who is doing exactly what it was told to.
    """
    _feet["at"] = here()
    _feet["since"] = time.time()


def feet_moved():
    """Have we covered real ground since the anchor? Moves it if so."""
    spot = here()
    if spot is None:
        return True              # cannot read the position - never accuse it
    if _feet["at"] is None:
        _feet["at"] = spot
        _feet["since"] = time.time()
        return True
    ox, oy = _feet["at"]
    if max(abs(spot[0] - ox), abs(spot[1] - oy)) >= STILL_MOVED_TILES:
        _feet["at"] = spot
        _feet["since"] = time.time()
        return True
    return False


def feet_stuck():
    """True once STILL_GIVE_UP_MS has gone by without the character going
    anywhere. Sticky while they stand there, so the walk can answer False and
    the caller can still find out WHY afterwards."""
    if not STILL_GIVE_UP_MS:
        return False
    if feet_moved():
        return False
    return (time.time() - _feet["since"]) * 1000.0 >= STILL_GIVE_UP_MS


def walk_to_last_seen(serial, spot, tries, deadline):
    """One leg towards where a creature was last seen. True to keep trying.

    False means stop: switched off, nowhere to go, out of legs, out of time,
    or we are standing where it was and it is plainly not there.
    """
    if not LOST_WALK_ENABLED or not spot:
        return False
    if tries >= LOST_WALK_TRIES or time.time() >= deadline:
        return False
    # Before the walk, not after. This path `continue`s straight back to the
    # top of approach()'s loop without reaching its poll, so without this the
    # word goes unheard for up to LOST_WALK_TRIES legs of pathfinding.
    if poll_ignore():
        return False
    if tile_distance(spot[0], spot[1]) <= LOST_WALK_CLOSE:
        # Standing where it was. It has moved on, not blinked.
        return False
    before = (Player.Position.X, Player.Position.Y)
    debug("Lost sight of 0x%X - going to where it was, %d,%d."
          % (serial, spot[0], spot[1]))
    pathfind_to(*clear_walk_tile(spot[0], spot[1]))
    Misc.Pause(MOVE_PAUSE)
    # No movement means no path to it, and another leg would do the same.
    return (Player.Position.X, Player.Position.Y) != before


def approach(serial, goal=None, accept=None, deadline=None):
    """Walk to within `goal` tiles of a mobile.

    `accept` is the fallback distance: if we get that close but cannot improve
    on it (a tree between us, a doorway, the creature circling), settle there
    rather than burning the whole timeout trying to touch it. Defaults to `goal`,
    i.e. no compromise.

    `deadline` is an absolute time this walk may not run past, whatever
    APPROACH_TIMEOUT says. The first-attempt watchdog passes its own, because
    a walk that owns the clock for 30 seconds is exactly how a creature went
    that long without being cast at.
    """
    if goal is None:
        goal = STAY_DIST
    if accept is None:
        accept = goal

    limit = time.time() + APPROACH_TIMEOUT / 1000.0
    deadline = limit if deadline is None else min(limit, deadline)
    last_pos = None
    stuck = 0
    best = None
    stalled = 0
    last_seen = None
    lost = 0
    trodden = set()
    revisits = 0

    while time.time() < deadline:
        mob = Mobiles.FindBySerial(serial)
        if mob is None:
            # Gone from the list. At the edge of what the client knows that
            # happens for a step or two, which is exactly where the far scan
            # finds things - so go to where it was before writing it off.
            if not walk_to_last_seen(serial, last_seen, lost, deadline):
                return False
            lost += 1
            continue

        try:
            last_seen = (int(mob.Position.X), int(mob.Position.Y))
        except Exception:
            pass

        gap = Player.DistanceTo(mob)
        if gap <= goal:
            return True

        if best is None or gap < best:
            best = gap
            stalled = 0
        else:
            stalled += 1
            if gap <= accept and stalled >= SETTLE_STEPS:
                return True          # close enough, and not getting closer
            if stalled >= STALL_STEPS:
                return False

        # BEFORE the leg as well as after it. PathFinding.Go walks a whole
        # route before it returns, so a word said just as a leg started used
        # to wait out the entire leg before anything noticed.
        if poll_ignore():
            return False

        if gap > PATHFIND_MIN_DIST and pathfinder_usable():
            tx, ty = clear_walk_tile(*approach_tile(mob))
            pathfind_to(tx, ty)
        else:
            # Single steps - slower over open ground, but they return, which
            # is what lets the polls below and the clock run at all.
            step_toward(mob)

        # Heard mid-walk. The walk is where the time goes on a creature in
        # a house, so waiting until it finishes would make either word feel
        # like it did nothing for up to APPROACH_TIMEOUT.
        if poll_ignore() or poll_skip():
            return False

        pos = (Player.Position.X, Player.Position.Y)

        # THE FEET, not the step count. The guards below assume the steps
        # keep coming AND that a changed tile is progress; this one asks the
        # coordinates whether the character has actually gone anywhere, which
        # is the question pacing a corner answers "no" to.
        if feet_stuck():
            log("Not moved in %gs trying to reach 0x%X - leaving it for the "
                "next animal." % (STILL_GIVE_UP_MS / 1000.0, serial), HUE_WARN)
            watch("not moved in %gs walking at it"
                  % (STILL_GIVE_UP_MS / 1000.0), mob)
            return False

        if pos == last_pos:
            stuck += 1
            if stuck >= STUCK_LIMIT:
                return gap <= accept
        else:
            stuck = 0
            last_pos = pos
            # Moved - but onto ground already walked this trip? Only counted
            # while the gap is not improving: retreading tiles on the way to
            # something you ARE reaching is just how walking works.
            #
            # `stalled` is the no-improvement signal and is already reset to
            # 0 above on any step that beat the best gap. Testing "gap worse
            # than best" instead would never fire, because pacing a corner
            # holds the distance EQUAL rather than making it worse.
            if OSCILLATE_ENABLED and stalled > 0:
                if pos in trodden:
                    revisits += 1
                    if revisits >= OSCILLATE_LIMIT:
                        debug("Pacing the same ground and no closer to "
                              "0x%X - giving up on it." % serial, HUE_WARN)
                        return gap <= accept
                else:
                    trodden.add(pos)
            elif OSCILLATE_ENABLED:
                trodden.add(pos)

        Misc.Pause(MOVE_PAUSE)

    return False


# =============================================================================
# THREATS
# =============================================================================

# serial -> distance at the previous check. How "is it getting closer?" is
# answered without the protocol telling us anything.
_threat_distance = {}


# Creatures there is no line to from this spot, with the label they were
# fought under. SPOT-SCOPED, not run-scoped: a rock does not move, so there
# is no point asking again while we stand here, but the next rune is a
# different piece of ground and a fresh question. work_spot clears it.
#
# This is kept APART from Razor's ignore list on purpose. one_lap calls
# Misc.ClearIgnore() every lap - deliberately, because what was out-fought
# last lap may not be this one - and that would hand the creature straight
# back to the scan, which is the loop this exists to break.
#
# The trade: a creature that wanders out from behind the rock is not shot at
# again until we move on. It also cannot reach us from there - if it could
# see us to hit us, we could see it to cast - and too_hurt() still covers the
# case where something manages it anyway.
_unsightable = {}


def forget_unsightable():
    """A new spot is a new question. Only work_spot calls this."""
    _unsightable.clear()


def remember_unsightable(serial, label):
    try:
        _unsightable[int(serial)] = label
    except Exception:
        pass


def is_unsightable(serial):
    try:
        return int(serial) in _unsightable
    except Exception:
        return False


def forget_threats():
    """Drop the distance history. Call when a tame ends or the target changes."""
    _threat_distance.clear()


def threat_candidates(exclude_serial=None):
    """Hostile-looking mobiles in range, nearest first.

    `exclude_serial` is the creature being tamed. It is grey and it is right
    next to you, so without this it would look exactly like something attacking
    you - and it is the one thing that must never be treated as a threat.
    """
    try:
        scan = Mobiles.Filter()
        scan.Enabled = True
        scan.RangeMax = THREAT_RANGE      # never leave this unset
        found = list(Mobiles.ApplyFilter(scan) or [])
    except Exception as err:
        log("threat scan failed: %s" % err, HUE_WARN)
        return []

    out = []
    for mob in found:
        try:
            serial = int(mob.Serial)
        except Exception:
            continue
        if serial == int(Player.Serial):
            continue
        if exclude_serial is not None and serial == int(exclude_serial):
            continue                       # the creature being tamed
        if is_unsightable(serial):
            continue                       # no line to it from this spot
        try:
            if int(mob.Notoriety) not in THREAT_NOTORIETY:
                continue
        except Exception:
            continue

        name = (mob_name(mob) or "").lower()
        if any(word.strip().lower() in name
               for word in THREAT_NEVER_WORDS if word.strip()):
            continue
        out.append(mob)

    out.sort(key=lambda m: Player.DistanceTo(m))
    return out


def closing_threats(exclude_serial=None):
    """Those that have moved TOWARDS you since the last check.

    Grey alone means nothing - every wild animal is grey. Closing distance is
    what separates something that has locked on from scenery.

    The first sighting of a mobile only records its distance; it can only be
    judged once there are two readings to compare. That is deliberate - it
    costs one poll and avoids calling every animal that wanders into range an
    attacker.
    """
    coming = []
    seen = set()
    for mob in threat_candidates(exclude_serial):
        try:
            serial = int(mob.Serial)
            distance = Player.DistanceTo(mob)
        except Exception:
            continue
        seen.add(serial)

        previous = _threat_distance.get(serial)
        _threat_distance[serial] = distance
        if previous is None:
            continue                      # first sighting - nothing to compare
        if previous - distance >= THREAT_CLOSING_TILES:
            coming.append((mob, previous, distance))

    for serial in list(_threat_distance):
        if serial not in seen:
            del _threat_distance[serial]  # out of range; forget it
    return coming


def report_threats(exclude_serial=None):
    """Name anything closing on you. Returns how many.

    Detection only. Nothing is attacked - THREAT_ATTACK is not implemented -
    so this is here to be checked against what you can see on screen before it
    is trusted to pick targets.
    """
    if not THREAT_DETECTION:
        return 0
    coming = closing_threats(exclude_serial)
    for mob, previous, distance in coming:
        try:
            log("  THREAT: %s (notoriety %s) closed %d -> %d tiles"
                % (mob_name(mob) or "0x%X" % int(mob.Serial),
                   mob.Notoriety, previous, distance), HUE_WARN)
        except Exception:
            continue
    return len(coming)


def worth_defending_against(mob):
    """Whether this is something to fight rather than walk away from.

    "Anything not on my list" - the list being the species you hold taming
    deeds for. Those are the whole point of the run and are never attacked,
    however grey they look.

    The gate is deliberately narrow. threat_candidates has already required a
    hostile notoriety AND closing distance, so this is not "clear the zoo": it
    is something that has locked on and is walking at you.
    """
    name = mob_name(mob)
    if not name:
        # Refusing to act on a creature that will not name itself is the same
        # rule the taming half uses. A missed defence costs hit points; the
        # wrong target costs a pet or a murder count.
        debug("A threat would not name itself - not attacking it.", HUE_WARN)
        return False

    if is_never_threat(name):
        return False

    species = match_species(name)
    if species is not None and species["name"] in _active             and not is_paragon(mob):
        # We hold a deed for it. It is quarry, not a threat.
        debug("%s is on the deed list - not attacking it." % name)
        return False

    # A paragon is fought only when it is on the hostile list. A paragon of
    # something passive is left alone even if it wanders closer.
    if is_paragon(mob) and hostile_verdict(mob) is None:
        debug("%s is a paragon of a passive species - ignoring it." % name)
        return False

    return True


def is_never_threat(name):
    low = (name or "").strip().lower()
    if not low:
        return False
    for word in THREAT_NEVER_WORDS:
        word = word.strip().lower()
        if word and word in low:
            return True
    return False


# A SPOKEN COMMAND, as its own little listener.
#
# Each has its OWN cursor, which is what lets several of them read the same
# journal without stealing lines from one another - and without touching the
# taming-reply reader, which keeps a mark of its own.
#
#   mark  - timestamp read up to
#   said  - heard, and nothing has acted on it yet
#   told  - the acknowledgement has already been printed for that one
def new_command(name, phrases, self_only):
    return {"name": name, "phrases": phrases, "self_only": self_only,
            "mark": 0.0, "said": False, "told": False}


# Kept as one-element lists for the ignore pair so the existing readers of
# _ignore_mark / _ignore_said go on working unchanged.
_ignore_mark = [0.0]
_ignore_said = [False]

CHAT_LINE = re.compile(
    r"^\s*(?:System\s*:\s*)?"
    r"(?:[<\[](?P<channel>[^>\]]+)[>\]]\s*)?"
    r"(?:(?P<caller>[^:]{1,40})\s*:\s*)?"
    r"(?P<said>.*)$")


def said_by_me(entry, said):
    """Did the character running THIS copy say it?

    The journal entry's Serial is the speaker's mobile, which is the only
    reliable answer: names are not unique, and global chat arrives with
    "System" in the Name field and the real speaker buried in the text.
    """
    try:
        if int(getattr(entry, "Serial", 0) or 0) == int(Player.Serial):
            return True
    except Exception:
        pass
    spoke = str(getattr(entry, "Name", "") or "").strip()
    found = CHAT_LINE.match(str(getattr(entry, "Text", "") or ""))
    caller = ((found.group("caller") if found else None) or "").strip()

    # NOBODY IS NAMED ON THIS LINE AT ALL - no serial we recognise, no Name,
    # no "someone:" in the text. Dropping it means the command silently never
    # works on a client that reports speech that way, which is worse than the
    # risk of acting on it: the phrase has to be the WHOLE line, so a
    # passer-by has to say exactly "ignore" and nothing else to misfire.
    #
    # TESTED BEFORE our own name is read, not after. Behind that read it was
    # unreachable whenever Player.Name could not be got at - which is exactly
    # the sort of client quirk this fallback exists for.
    if not spoke and not caller:
        return True

    me = ""
    try:
        if isinstance(Player.Name, str):
            me = Player.Name.strip().lower()
    except Exception:
        me = ""
    if not me:
        return False
    if spoke.lower() == me:
        return True
    return bool(caller) and me in caller.lower()


def is_ignore_line(entry):
    """Is this whole line the word "ignore", from whoever may say it?"""
    raw = str(getattr(entry, "Text", "") or "")
    found = CHAT_LINE.match(raw)
    said = (found.group("said") if found else raw) or raw
    spoken = said.strip().strip(".,!?;:'\"").lower()
    wanted = [p.strip().lower() for p in IGNORE_PHRASES if p.strip()]
    if spoken not in wanted:
        # Only worth a word when the line plainly MEANT to be the command -
        # otherwise this would narrate the whole journal.
        if IGNORE_EXPLAIN and any(w in raw.lower() for w in wanted):
            log("Heard %r but the command has to be the whole line, nothing "
                "else. Read as %r." % (raw, spoken), HUE_WARN)
        return False
    if IGNORE_SELF_ONLY and not said_by_me(entry, said):
        if IGNORE_EXPLAIN:
            log("Heard %r but could not tell it was this character saying it "
                "(speaker serial %r, name %r). Set IGNORE_SELF_ONLY = False "
                "if that keeps happening."
                % (raw, getattr(entry, "Serial", None),
                   getattr(entry, "Name", None)), HUE_WARN)
        return False
    return True


def prime_ignore_listener():
    """Start the cursor at NOW, so a word said before the run is not a command."""
    _ignore_mark[0] = journal_mark()
    _ignore_said[0] = False
    _ignore_told[0] = False


# Whether the acknowledgement has already been said for the word currently
# pending, so a poll in a tight loop does not repeat it.
_ignore_told = [False]


def poll_ignore():
    """Look for "ignore" and remember it. Safe to call from anywhere.

    MUST be called before any Journal.Clear(), because that wipes the buffer
    outright and a word said in the window before it would simply be gone.
    The flag is sticky so the caller that can act on it does not have to be
    the one that happened to hear it.
    """
    if not IGNORE_ENABLED:
        return False
    try:
        entries = list(Journal.GetJournalEntry(_ignore_mark[0]) or [])
    except Exception:
        return _ignore_said[0]
    for entry in entries:
        stamp = getattr(entry, "Timestamp", 0.0) or 0.0
        if stamp <= _ignore_mark[0]:
            continue
        if stamp > _ignore_mark[0]:
            _ignore_mark[0] = stamp
        if is_ignore_line(entry):
            _ignore_said[0] = True

    # SAID THE MOMENT IT IS HEARD, not when it is finally acted on. Acting on
    # it waits for the current walk leg to finish, and in that gap the only
    # evidence it registered at all was the script carrying on - which reads
    # exactly like the word being ignored.
    if _ignore_said[0] and not _ignore_told[0]:
        _ignore_told[0] = True
        log("IGNORE heard - dropping this one as soon as the current step "
            "finishes.", HUE_GOOD)
        try:
            Player.HeadMessage(HUE_GOOD, "Ignoring...")
        except Exception:
            pass
    return _ignore_said[0]


_skip = new_command("SKIP", SKIP_PHRASES, SKIP_SELF_ONLY)


def is_command_line(entry, command):
    """Is this whole line one of `command`'s phrases, from someone allowed?

    Whole-line matching, the same rule "ignore" uses: these are ordinary
    words and a substring test would fire on somebody saying "skip it" in
    chat halfway through a tame.
    """
    raw = str(getattr(entry, "Text", "") or "")
    found = CHAT_LINE.match(raw)
    said = (found.group("said") if found else raw) or raw
    spoken = said.strip().strip(".,!?;:'\"").lower()
    wanted = [p.strip().lower() for p in command["phrases"] if p.strip()]
    if spoken not in wanted:
        if IGNORE_EXPLAIN and any(w in raw.lower() for w in wanted):
            log("Heard %r but %s has to be the whole line, nothing else. "
                "Read as %r." % (raw, command["name"], spoken), HUE_WARN)
        return False
    if command["self_only"] and not said_by_me(entry, said):
        if IGNORE_EXPLAIN:
            log("Heard %r but could not tell it was this character saying it "
                "(speaker serial %r, name %r)."
                % (raw, getattr(entry, "Serial", None),
                   getattr(entry, "Name", None)), HUE_WARN)
        return False
    return True


def prime_command(command):
    """Start the cursor at NOW - a word said before the run is not an order."""
    command["mark"] = journal_mark()
    command["said"] = False
    command["told"] = False


def poll_command(command, enabled, note):
    """Look for the word and remember it. Safe to call from anywhere."""
    if not enabled:
        return False
    try:
        entries = list(Journal.GetJournalEntry(command["mark"]) or [])
    except Exception:
        return command["said"]
    for entry in entries:
        stamp = getattr(entry, "Timestamp", 0.0) or 0.0
        if stamp <= command["mark"]:
            continue
        command["mark"] = stamp
        if is_command_line(entry, command):
            command["said"] = True
    if command["said"] and not command["told"]:
        command["told"] = True
        log(note, HUE_GOOD)
        try:
            Player.HeadMessage(HUE_GOOD, command["name"].title() + "...")
        except Exception:
            pass
    return command["said"]


def take_command(command, enabled, note):
    """Consume the flag. True once per time the word was said."""
    if not poll_command(command, enabled, note):
        return False
    command["said"] = False
    command["told"] = False
    return True


def poll_skip():
    return poll_command(_skip, SKIP_ENABLED,
                        "SKIP heard - leaving this rune as soon as the "
                        "current step finishes.")


def take_skip():
    return take_command(_skip, SKIP_ENABLED,
                        "SKIP heard - leaving this rune as soon as the "
                        "current step finishes.")


def prime_skip_listener():
    prime_command(_skip)


def take_ignore():
    """Consume the flag. True once per time "ignore" was said."""
    if not poll_ignore():
        return False
    _ignore_said[0] = False
    _ignore_told[0] = False
    return True


def hear_commands():
    """Listen for every spoken word. True if one is waiting to be acted on.

    NON-CONSUMING on purpose. The words are read BETWEEN calls, so any loop
    that does not call this is a window in which neither word exists - a
    fight, a deed, a recall, a long pause - and that window is where they
    kept going missing.

    Hearing and acting are deliberately different jobs. A deep loop hears
    the word, stops what it is doing and hands back; the one place that
    knows what "the current creature" and "this rune" mean is the one that
    consumes it. Letting a fight consume "ignore" would spend it on the
    monster and leave the animal you meant still being walked at.
    """
    heard = False
    if poll_ignore():
        heard = True
    if poll_skip():
        heard = True
    return heard


def listening_pause(milliseconds):
    """Misc.Pause that hears the words, and stops waiting once one is said.

    True if a word is waiting. A long sleep used to swallow both of them
    whole - which, from outside, is indistinguishable from the script
    ignoring you.
    """
    if milliseconds <= 0:
        return hear_commands()
    end = time.time() + milliseconds / 1000.0
    while True:
        left = (end - time.time()) * 1000.0
        if left <= 0:
            return hear_commands()
        Misc.Pause(int(max(1, min(POLL_MS, left))))
        if hear_commands():
            return True


def clear_journal():
    """Journal.Clear(), with both words taken out of the buffer first.

    THIS IS THE ONE NO WATCHDOG CAN COVER. Journal.Clear() does not move a
    cursor past the lines, it DELETES them. A word spoken in the window
    between the last poll and the clear is not merely heard late - as far as
    this script is concerned it was never said, and no amount of polling
    afterwards finds it. Every other way of missing a word is a delay; this
    one is silence, for ever, and it is exactly the shape of the complaint
    "I said skip and nothing happened at all".

    There were four clears in this file. One drained "ignore" and not
    "skip"; the other three drained nothing. A tame clears the journal once
    per attempt and a fight clears it again afterwards, so the windows came
    round every few seconds for as long as a creature was being worked -
    which is precisely when the word gets said.

    Every Journal.Clear() now goes through here, and the suite fails if a
    bare one is ever added back.
    """
    hear_commands()
    Journal.Clear()


def journal_mark():
    """The newest journal timestamp now. Lines after it are "new"."""
    newest = 0.0
    try:
        for entry in Journal.GetJournalEntry(0.0) or []:
            if entry.Timestamp > newest:
                newest = entry.Timestamp
    except Exception:
        pass
    return newest


def journal_since(mark):
    """Text of every journal line newer than `mark`. Does not clear."""
    try:
        return [str(e.Text or "") for e in (Journal.GetJournalEntry(mark) or [])
                if e.Timestamp > mark]
    except Exception:
        return []


def _said(lines, message):
    low = message.lower()
    return any(low in (line or "").lower() for line in lines)


def cast_at(serial, spell, school):
    """One cast at one creature. What happened, as a word:

        "cast"         aimed and sent
        "interrupted"  a hit broke it before the cursor came - recast now
        "recovering"   too soon after the last spell - recast in a moment
        "reagents" / "mana"   cannot cast it at all
        "unseen" / "far"      aimed, refused: no line of sight / out of range
        "nocursor"     no cursor and no reason given

    THE one cast helper - defending and clearing a spot both come through
    here. TameAndFill once had two copies and only one got the cursor fix.

    The manual sequence, and the cursor is cleared first: a leaked cursor is
    silently answered by the next TargetExecute. The result is read from the
    journal by TIMESTAMP - this runs mid-tame, and clearing the journal here
    would throw away the tame's own success message.
    """
    if not clear_cursor():
        debug("Target cursor would not clear before casting.", HUE_WARN)
    mark = journal_mark()
    try:
        if school == "magery":
            Spells.CastMagery(spell)
        elif school == "necromancy":
            Spells.CastNecro(spell)
        elif school == "spellweaving":
            Spells.CastSpellweaving(spell)
        elif school == "mysticism":
            Spells.CastMysticism(spell)
        else:
            log("Unknown spell school %r - not casting." % school, HUE_BAD)
            return "nocursor"
    except Exception as err:
        log("Casting %s failed: %r" % (spell, err), HUE_BAD)
        return "nocursor"

    # noshow is FALSE deliberately. True hides the cursor from the client, so
    # a cursor the server refuses stays open where the player cannot see it,
    # and every target they click afterwards is silently eaten by it.
    # Sliced, holding the distance between slices - the creature keeps
    # walking while the spell is being cast.
    if not wait_for_cursor(serial, 3000):
        Target.Cancel()
        said = journal_since(mark)
        if _said(said, SPELL_DISTURBED):
            return "interrupted"
        if _said(said, SPELL_NOT_RECOVERED) or _said(said, SPELL_ALREADY_CASTING):
            return "recovering"
        if _said(said, SPELL_NO_REAGENTS):
            return "reagents"
        if _said(said, SPELL_NO_MANA):
            return "mana"
        return "nocursor"
    # The settle the deed and cast sequences both need (CLAUDE.md), kept -
    # but held at distance rather than stood still for.
    kite_pause(serial, 400)
    Target.TargetExecute(serial)

    # The creature can die between the cursor arriving and this landing, in
    # which case the server refuses the target and the cursor stays open.
    Misc.Pause(150)
    if Target.HasTarget():
        debug("Cast cursor was not consumed - cancelling it.", HUE_WARN)
        Target.Cancel()
        Target.ClearQueue()
    said = journal_since(mark)
    if _said(said, SPELL_NOT_SEEN):
        return "unseen"
    if _said(said, SPELL_TOO_FAR):
        return "far"
    return "cast"


def threat_is_dead(mob):
    """Whether a threat we can still see is actually dead.

    Hits alone is NOT the test. A mobile the client has never queried reports
    Hits = 0 AND HitsMax = 0, and 0 there means "nobody asked", not "no health
    left" - reading that as death makes the fight end before it starts.
    """
    try:
        if bool(getattr(mob, "IsGhost", False)):
            return True
    except Exception:
        pass
    try:
        hits = int(getattr(mob, "Hits", 0) or 0)
        hits_max = int(getattr(mob, "HitsMax", 0) or 0)
    except Exception:
        return False
    if hits_max <= 0:
        return False        # status unknown - NOT a death
    return hits <= 0


# When Wildfire last went out, for the cooldown.
_wildfire_at = [0.0]


def wildfire_ready():
    """Can a Wildfire go out right now? Cooldown, mana and config."""
    if not WILDFIRE_ENABLED or WILDFIRE_SCHOOL not in AVAILABLE_SCHOOLS:
        return False
    if WILDFIRE_COOLDOWN_MS and _wildfire_at[0]:
        if (time.time() - _wildfire_at[0]) * 1000.0 < WILDFIRE_COOLDOWN_MS:
            return False
    try:
        if int(Player.Mana) < WILDFIRE_MANA:
            return False
    except Exception:
        pass
    return True


def attacking_crowd(exclude_serial=None):
    """Everything that looks like it is on you, nearest first, deduped.

    Both of defend()'s triggers feed this - something closing on you, and
    anything on the kill list standing in DEFEND_RANGE. A creature can answer
    to both, which is why it is deduped by serial rather than concatenated:
    counting one attacker twice would call a single wolf a crowd.
    """
    crowd = {}
    for mob, _previous, _now in closing_threats(exclude_serial):
        if not worth_defending_against(mob):
            continue
        try:
            crowd[int(mob.Serial)] = mob
        except Exception:
            continue
    for mob, _label, _hits in hostiles_near(DEFEND_RANGE, exclude_serial):
        try:
            crowd[int(mob.Serial)] = mob
        except Exception:
            continue
    out = list(crowd.values())
    out.sort(key=lambda mob: Player.DistanceTo(mob))
    return out


def wildfire_the_crowd(crowd, quarry_serial=None):
    """One Wildfire at the nearest attacker. True if it went out.

    Aimed at the NEAREST rather than the biggest: it is a field, so what
    matters is where it lands, and the nearest is the one standing closest to
    the rest of them and to you.
    """
    if len(crowd) < max(2, WILDFIRE_MIN_ENEMIES) or not wildfire_ready():
        return False

    nearest = crowd[0]
    try:
        serial = int(nearest.Serial)
    except Exception:
        return False

    if WILDFIRE_SPARE_QUARRY and quarry_serial is not None:
        quarry = Mobiles.FindBySerial(quarry_serial)
        if quarry is not None and Player.DistanceTo(quarry) <= WILDFIRE_BLAST_TILES:
            log("%d attacker(s), but the quarry is inside the blast and "
                "WILDFIRE_SPARE_QUARRY is on - fighting them one at a time."
                % len(crowd), HUE_WARN)
            return False

    label = mob_name(nearest) or "0x%X" % serial
    log("%d attackers - WILDFIRE on %s (it will burn anything else standing "
        "there, your quarry included)." % (len(crowd), label), HUE_WARN)

    result = cast_at(serial, WILDFIRE_SPELL, WILDFIRE_SCHOOL)
    if result == "cast":
        _wildfire_at[0] = time.time()
        return True

    # Not fatal, ever. Whatever stopped it, the ordinary fight is still there
    # and is what the caller does next.
    if result in ("reagents", "mana"):
        log("Wildfire would not cast (%s) - spellweaving needs an arcane "
            "focus in your pack. Fighting them one at a time." % result,
            HUE_WARN)
    else:
        log("Wildfire did not go out (%s) - fighting them one at a time."
            % result, HUE_WARN)
    # Held off for the cooldown either way, so a missing focus does not mean
    # a failed cast attempt before every single fight.
    _wildfire_at[0] = time.time()
    return False


def defend(exclude_serial=None):
    """Fight off a threat while taming. True if it fought.

    Two triggers, either is enough:
      * something closing on you that is not quarry (the original rule), or
      * anything on the kill list within DEFEND_RANGE, closing or not.

    The fight is kill() - Magic Arrow or Energy Bolt by size, bounded by
    casts and clock, and it hands back "escape" when your health is low.
    """
    if not THREAT_ATTACK:
        return False

    # A crowd is answered with a field before anything is fought one at a
    # time. It does not replace the fight: whatever survives is still killed
    # below, and a Wildfire that will not cast changes nothing.
    crowd = attacking_crowd(exclude_serial)
    if len(crowd) >= max(2, WILDFIRE_MIN_ENEMIES):
        wildfire_the_crowd(crowd, exclude_serial)

    target = None
    coming = closing_threats(exclude_serial)
    for mob, _p, _d in coming:
        if worth_defending_against(mob):
            verdict = hostile_verdict(mob)
            target = (mob, verdict[0] if verdict else None,
                      verdict[1] if verdict else None)
            break
    if target is None:
        near = hostiles_near(DEFEND_RANGE, exclude_serial)
        if near:
            target = near[0]
    if target is None:
        return False

    mob, label, hits = target
    serial = int(mob.Serial)
    if not label:
        label = mob_name(mob) or "0x%X" % serial
    log("DEFENDING against %s." % label, HUE_WARN)
    kill(serial, label, hits)
    clear_cursor()
    return True


# =============================================================================
# PEACEMAKING
# =============================================================================

def find_instrument():
    """An instrument in the pack, or None.

    Checked BEFORE the skill is used, because a missing instrument makes
    Peacemaking fail with no message whatsoever - the script would otherwise
    play, wait, see nothing, and report a plain failure forever.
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


def is_kill_on_sight(name):
    """Whether this species is one to clear rather than tame.

    Careful with ordering: "lesser hiryu" contains "hiryu", so anything asking
    both questions has to ask THIS one first, or a lesser hiryu reads as a
    tameable hiryu.
    """
    low = (name or "").strip().lower()
    if not low:
        return False
    for word in KILL_ON_SIGHT_WORDS:
        word = word.strip().lower()
        if word and word in low:
            return True
    return False


# Built once by build_species(), so the lookup is a set test rather than a
# scan of 57 names on every creature.
_aggressive = set()
_karma_aggressive = set()


def build_aggression():
    """Load the hostility tables. Called from build_species()."""
    _aggressive.clear()
    _karma_aggressive.clear()
    for n in AGGRESSIVE_SPECIES:
        key = (n or "").strip().lower()
        if key:
            _aggressive.add(key)
    for n in KARMA_AGGRESSIVE_SPECIES:
        key = (n or "").strip().lower()
        if key:
            _karma_aggressive.add(key)

    # A name here that is not a real catalogue species would never match, and
    # would do it silently - which is how a peace list quietly covers nothing.
    unknown = sorted((_aggressive | _karma_aggressive) - set(_species))
    if unknown:
        log("Hostility list names %d species not in the catalogue, which will "
            "never match: %s" % (len(unknown), ", ".join(unknown)), HUE_WARN)


def is_aggressive_species(name):
    """Whether this creature attacks without being provoked.

    BY SPECIES, not by substring. match_species resolves longest-first with
    word boundaries, so "swamp dragon" resolves to the swamp dragon - which is
    FightMode.Aggressor, passive - instead of being caught by a bare "dragon".
    The old word list did exactly that, and said so in its own comment.

    PEACE_AGGRESSIVE_WORDS is still honoured afterwards, for anything the
    catalogue does not know about.
    """
    low = (name or "").strip().lower()
    if not low:
        return False

    species = match_species(low)
    if species is not None:
        key = species["name"]
        if key in _aggressive:
            return True
        if key in _karma_aggressive:
            # FightMode.Evil - hostile only to players of evil karma.
            return bool(PEACE_KARMA_AGGRESSIVE)
        # A species the catalogue KNOWS and did not list is passive. Do not
        # fall through to the substring list and let "dragon" claim it.
        return _substring_aggressive(low)

    return _substring_aggressive(low)


def _substring_aggressive(low):
    """The old behaviour, for names the catalogue cannot resolve."""
    for word in PEACE_AGGRESSIVE_WORDS:
        word = word.strip().lower()
        if word and word in low:
            return True
    return False


def should_peace(mob, name=None):
    """Whether to play at this creature before taming it."""
    if not PEACE_ENABLED or PEACE_WHEN == "never":
        return False
    if PEACE_WHEN == "always":
        return True
    if PEACE_WHEN == "fighting":
        try:
            return bool(mob.WarMode)
        except Exception:
            return False
    if PEACE_WHEN == "aggressive":
        if name is None:
            name = mob_name(mob)
        # A creature already swinging gets calmed whatever it is called - the
        # word list is about temperament, not about what is happening now.
        try:
            if bool(mob.WarMode):
                return True
        except Exception:
            pass
        return is_aggressive_species(name)
    return False


def peacemake(serial, label):
    """Play Peacemaking at one creature. What happened, as a word.

        "calmed"      it worked, or it was already calm
        "hopeless"    it can never be calmed - do not try again
        "failed"      the attempt failed; trying again may work
        "noinstrument" nothing to play
        "lost"        the creature is gone

    Two target cursors are possible. The server remembers your instrument and
    only asks "What instrument shall you play?" when it is not in your pack, so
    that prompt is answered if it appears and ignored when it does not.
    """
    if find_instrument() is None:
        return "noinstrument"

    mob = Mobiles.FindBySerial(serial)
    if mob is None:
        return "lost"

    clear_journal()
    clear_cursor()
    Player.UseSkill("Peacemaking")

    # noshow is FALSE everywhere in this script now. True hides the cursor
    # from the client, so one the server never consumes sits there unseen
    # and eats whatever the player clicks next. Nothing is gained by
    # hiding it, and an invisible leak cannot be diagnosed from in game.
    if not Target.WaitForTarget(TARGET_CURSOR_TIMEOUT, False):
        Misc.Pause(300)
        clear_cursor()
        return "failed"

    # If this cursor is the instrument picker, answer it with the instrument
    # and wait for the SECOND cursor - the one that asks who to calm.
    if Journal.Search(PEACE_PICK_INSTRUMENT):
        instrument = find_instrument()
        if instrument is None:
            clear_cursor()
            return "noinstrument"
        Target.TargetExecute(int(instrument.Serial))
        Misc.Pause(PEACE_SETTLE_MS)
        if not Target.WaitForTarget(TARGET_CURSOR_TIMEOUT, False):
            clear_cursor()
            return "failed"

    Target.TargetExecute(serial)

    deadline = time.time() + (PEACE_RESULT_MS / 1000.0)
    while time.time() < deadline:
        if listening_pause(200):
            return "skipped"
        if Journal.Search(PEACE_SUCCESS):
            return "calmed"
        if Journal.Search(PEACE_ALREADY):
            return "calmed"
        if Journal.Search(PEACE_HOPELESS):
            return "hopeless"
        if Journal.Search(PEACE_NO_INSTRUMENT):
            return "noinstrument"
        if Journal.Search(PEACE_FAILED) or Journal.Search(PEACE_PLAYED_POORLY):
            return "failed"
        if Mobiles.FindBySerial(serial) is None:
            return "lost"

    clear_cursor()
    return "failed"


def calm_before_taming(serial, label):
    """Try to calm a creature before taming it. True if it is calm.

    A failure is NOT fatal - taming goes ahead anyway, just the hard way. The
    point is to improve the odds on an aggressive, not to gate the whole run
    behind a bard skill.
    """
    mob = Mobiles.FindBySerial(serial)
    if mob is None or not should_peace(mob, label):
        return False

    for attempt in range(1, max(1, PEACE_ATTEMPTS) + 1):
        # Calming is a courtesy, not the job. Told to move on, drop it -
        # the caller treats a failed calm as ordinary and tames anyway.
        if hear_commands():
            return False
        result = peacemake(serial, label)

        if result == "calmed":
            log("  %s is calm." % label, HUE_GOOD)
            return True
        if result == "hopeless":
            log("  %s can never be calmed - taming it as it is." % label,
                HUE_WARN)
            return False
        if result == "noinstrument":
            log("  No instrument in your pack, so Peacemaking does nothing - "
                "it fails silently without one. Carry a lute or drums, or set "
                "PEACE_ENABLED = False.", HUE_BAD)
            return False
        if result == "lost":
            return False

        if attempt < PEACE_ATTEMPTS:
            listening_pause(PEACE_RETRY_MS)

    log("  Could not calm %s - taming it anyway." % label, HUE_WARN)
    return False


# =============================================================================
# TAMING
# =============================================================================

def watch_attempt(serial):
    """Poll the journal until this taming attempt resolves.

    Stays glued to the creature the whole time - it wanders while being tamed,
    and drifting costs the attempt to either the range re-check or the line of
    sight check. Caller must Journal.Clear() first.
    """
    deadline = time.time() + TAME_ATTEMPT_TIMEOUT / 1000.0
    next_threat_check = 0.0

    while time.time() < deadline:
        # Heard mid-tame. Standing there watching a 15-second attempt was
        # the longest window of all, and the word simply vanished into it.
        # Answered with "timeout", the neutral word: tame()'s own loop top
        # is what consumes it and decides what it meant.
        if hear_commands():
            return "timeout"

        # While standing still taming is exactly when something gets to walk
        # up on you unnoticed. The creature being tamed is excluded by serial:
        # it is grey and adjacent, so it would otherwise look like the threat.
        if THREAT_DETECTION and time.time() >= next_threat_check:
            next_threat_check = time.time() + 1.0
            report_threats(exclude_serial=serial)
            # Fighting back RESETS the taming clock: the time spent defending
            # is not time the tame was failing, and charging it against the
            # attempt would abandon a tame that was going fine.
            if defend(exclude_serial=serial):
                # The tame keeps running on the server while we fight, so
                # its result may be sitting in the journal right now. Read it
                # BEFORE clearing - clearing first is how a finished tame
                # was lost and the pet left following you with no deed.
                if journal_hit(MSG_SUCCESS):
                    return "success"
                deadline = time.time() + TAME_ATTEMPT_TIMEOUT / 1000.0
                clear_journal()

        if too_hurt():
            return "flee"

        if journal_hit(MSG_SUCCESS):
            return "success"
        if journal_hit(MSG_ABORT):
            return "abort"
        if journal_hit(MSG_SKIP):
            return "skip"
        if journal_hit(MSG_CONTESTED):
            return "contested"
        if journal_hit(MSG_BLOCKED):
            return "blocked"
        if journal_hit(MSG_REPOSITION):
            return "reposition"
        if journal_hit(MSG_RETRY):
            return "retry"

        mob = Mobiles.FindBySerial(serial)
        if mob is None:
            return "lost"

        gap = Player.DistanceTo(mob)
        if gap > LEASH_DIST:
            # Already past the server's cutoff - stop flailing and let the
            # caller do a proper pathfound approach.
            return "reposition"
        if gap > STAY_DIST:
            step_toward(mob)

        Misc.Pause(POLL_MS)

    return "timeout"


def tame(serial, label, tried=None):
    """Work one creature until tamed or ruled out.

    Returns "success", "skip", "lost", "unreachable", "stuck", "exhausted",
    "abort" or "flee" (your health is low - leave).

    "stuck" is its own word on purpose: it means the character stood still
    the whole time it was trying to get there, which is a different thing
    from a walk that ran out of steps, and is always written off.

    `tried` is a one-element list the caller passes in to learn whether a cast
    was ever ISSUED, which is a different question from how this ended. A
    creature in a house ends "noattempt" or "unreachable" with nothing ever
    cast at it, and that is the one the caller writes off for the whole run.
    """
    attempts = 0
    blocked = 0
    started = time.time()

    def out_of_time():
        """Has this creature had its 30 seconds without a tame going at it?

        Read in three places - the top of the loop, before the calming and as
        the cap on the first walk - because those are the three things that
        can each hold the clock on their own.
        """
        if not TAME_FIRST_ATTEMPT_MS or (tried is not None and tried[0]):
            return False
        return (time.time() - started) * 1000.0 >= TAME_FIRST_ATTEMPT_MS

    def first_attempt_deadline():
        """When the walk has to be back, or None once a tame has been cast."""
        if not TAME_FIRST_ATTEMPT_MS or (tried is not None and tried[0]):
            return None
        return started + TAME_FIRST_ATTEMPT_MS / 1000.0

    calmed_at = [0.0]
    blind = [0]           # no-line answers in a row from close up
    forget_threats()      # distances from the last creature mean nothing here
    reset_pathfinder()    # a new creature gets the pathfinder back

    while attempts < MAX_TAME_ATTEMPTS:
        # The clock covers this lap's walk and nothing else. Standing still
        # to actually tame something is the job, not a fault, and the reset
        # here is what keeps the two apart.
        reset_feet()
        if (time.time() - started) * 1000.0 >= TAME_CREATURE_MAX_MS:
            log("%s: %d minute(s) on one creature - leaving it."
                % (label, TAME_CREATURE_MAX_MS / 60000), HUE_WARN)
            return "exhausted"
        if take_ignore():
            log("IGNORE heard - writing %s off for this run." % label,
                HUE_GOOD)
            return "ignored"
        # The rune is being left, so this creature is not worth another
        # attempt - but it is not written off, because the rune may be
        # worked again next lap and the animal is blameless.
        if poll_skip():
            return "skip"

        if out_of_time():
            log("%s: %gs and not one tame cast at it - leaving it for the "
                "next animal." % (label, TAME_FIRST_ATTEMPT_MS / 1000.0),
                HUE_WARN)
            return "noattempt"

        mob = Mobiles.FindBySerial(serial)
        if mob is None:
            return "lost"

        # Checked here too, not only in the scan: a creature can drop through
        # the floor after it was picked, and no number of attempts will ever
        # reach it.
        if below_the_map(mob):
            log("%s is at Z %s with the land at %s - under the map, not "
                "reachable. Leaving it."
                % (label, z_of(mob),
                   land_z(mob.Position.X, mob.Position.Y)), HUE_WARN)
            watch("unreachable - under the map - %s" % label, mob)
            return "unreachable"

        # And again for houses: one can walk indoors after it was picked,
        # and from that moment no number of attempts will reach it.
        if on_a_house(mob):
            log("%s is on house ground at %s,%s - not reachable from out "
                "here. Leaving it."
                % (label, mob.Position.X, mob.Position.Y), HUE_WARN)
            watch("unreachable - on a house - %s" % label, mob)
            return "unreachable"

        # THE GENERAL CASE: it is right there and still cannot be seen.
        # Asked only from close up - see TAME_SIGHT_RANGE - and only a
        # straight False counts, because can_see answers None on a build
        # that cannot run the check at all and that must refuse nothing.
        gap_now = Player.DistanceTo(mob)
        if TAME_SIGHT_ENABLED and gap_now <= TAME_SIGHT_RANGE:
            if can_see(serial) is False:
                blind[0] += 1
                if blind[0] >= TAME_SIGHT_TRIES:
                    log("%s is %d tile(s) away and the client still cannot "
                        "see it - something solid is in the way. Leaving it."
                        % (label, gap_now), HUE_WARN)
                    watch("unreachable - nothing can see it - %s" % label, mob)
                    return "unreachable"
                debug("%s is close but out of sight (%d/%d)."
                      % (label, blind[0], TAME_SIGHT_TRIES), HUE_WARN)
            else:
                blind[0] = 0

        # Calm it before the first attempt, and again once the calm has had
        # time to wear off - ServUO gives 10-120 seconds depending on how hard
        # the creature is, so a long tame outlives it.
        stale = (PEACE_REFRESH_MS > 0 and calmed_at[0] > 0 and
                 (time.time() - calmed_at[0]) * 1000 >= PEACE_REFRESH_MS)
        if (calmed_at[0] == 0.0 or stale) and not out_of_time():
            if calm_before_taming(serial, label):
                calmed_at[0] = time.time()
            else:
                # Do not re-play at something that cannot be calmed, or with no
                # instrument - it would retry every single attempt.
                calmed_at[0] = time.time() if PEACE_ENABLED else 0.0

        if Player.DistanceTo(mob) > STAY_DIST:
            # Aim for adjacent, settle for TAME_START_DIST if terrain will not
            # let us touch it - the server allows 3 to start an attempt.
            #
            # THE WALK'S OWN VERDICT IS READ, not just the distance it left us
            # at. approach() answers False when it genuinely failed - the
            # timeout ran out, or STALL_STEPS passed with no ground gained -
            # and that is the earliest moment anything knows this creature is
            # not going to be reached.
            walked = approach(serial, STAY_DIST, TAME_START_DIST,
                              first_attempt_deadline())
            mob = Mobiles.FindBySerial(serial)
            if mob is None:
                return "lost"
            if take_ignore():
                log("IGNORE heard - writing %s off for this run." % label,
                    HUE_GOOD)
                return "ignored"
            if out_of_time():
                log("%s: %gs walking and still nothing cast at it - leaving "
                    "it for the next animal."
                    % (label, TAME_FIRST_ATTEMPT_MS / 1000.0), HUE_WARN)
                return "noattempt"
            if feet_stuck():
                log("%s: not moved a step in %gs trying to get to it - "
                    "writing it off and going to the next animal."
                    % (label, STILL_GIVE_UP_MS / 1000.0), HUE_WARN)
                watch("stuck - %s" % label, mob)
                return "stuck"
            if not walked or Player.DistanceTo(mob) > TAME_START_DIST:
                # SAID OUT LOUD. This was the silent one: the walk came
                # back short and the only thing that ever reached the
                # journal was the caller's "Giving up on X (unreachable)",
                # which does not say whether the walk refused, ran out of
                # legs, or simply left us a tile too far.
                watch("unreachable - the walk %s and left us %d tiles off "
                      "(need %d) - %s"
                      % ("gave up" if not walked else "finished",
                         Player.DistanceTo(mob), TAME_START_DIST, label),
                      mob)
                return "unreachable"

        attempts += 1
        log("Taming %s (attempt %d/%d)" % (label, attempts, MAX_TAME_ATTEMPTS))

        # DRAINED FIRST - see clear_journal(). This runs once per attempt,
        # so it was the most frequent of the four windows, and it drained
        # "ignore" only: a "skip" said in the moment before it was deleted
        # outright and never heard at all.
        clear_journal()
        clear_cursor()
        Player.UseSkill("Animal Taming")

        if not Target.WaitForTarget(TARGET_CURSOR_TIMEOUT, False):
            # Cancel a cursor that shows up late, or it survives into the next
            # iteration and swallows a later TargetExecute - including the deed's.
            Misc.Pause(500)
            clear_cursor()
            continue

        Target.TargetExecute(serial)
        # HERE, not at attempts += 1. A cursor that never arrives is not an
        # attempt at the creature - the skill was used and nothing went at it -
        # and counting it as one is what would let the watchdog be satisfied
        # by a loop that never touches the animal.
        if tried is not None:
            tried[0] = True
        result = watch_attempt(serial)

        if result == "success":
            log("%s tamed." % label, HUE_GOOD)
            return "success"
        if result == "skip":
            # "Looks tame already" is also what you hear when the tame went
            # through and its own message was missed. If it is OURS, it is a
            # success, and it must go in the deed before we move on.
            if is_our_pet(serial):
                log("%s is already your pet - counting it as tamed." % label,
                    HUE_GOOD)
                return "success"
            log("%s cannot be tamed by you - ignoring." % label, HUE_WARN)
            return "skip"
        if result == "abort":
            return "abort"
        if result == "flee":
            return "flee"
        if result == "lost":
            return "lost"
        if result == "contested":
            log("%s is being tamed by someone else - backing off." % label, HUE_WARN)
            Misc.Pause(CONTESTED_BACKOFF)
        elif result == "blocked":
            blocked += 1
            if blocked >= TAME_MAX_BLOCKED:
                log("%s: no clear path, %d times - it is behind a wall or in "
                    "a house. Leaving it." % (label, blocked), HUE_WARN)
                watch("unreachable - the server says no clear path - %s"
                      % label, mob)
                return "unreachable"
            approach(serial, STAY_DIST, TAME_START_DIST)
        elif result == "reposition":
            before = Player.DistanceTo(mob)
            approach(serial, STAY_DIST, TAME_START_DIST)
            mob = Mobiles.FindBySerial(serial)
            # Told to get closer while already as close as walking gets us:
            # that is a wall too, just reported differently.
            if mob is not None and Player.DistanceTo(mob) >= before \
                    and before <= TAME_START_DIST:
                blocked += 1
                if blocked >= TAME_MAX_BLOCKED:
                    log("%s: cannot get any closer - leaving it." % label,
                        HUE_WARN)
                    watch("unreachable - cannot get any closer - %s" % label,
                          mob)
                    return "unreachable"
        elif result == "timeout":
            log("Attempt timed out, retrying.", HUE_WARN)

        Misc.Pause(500)

    return "exhausted"


# =============================================================================
# DEED USE
# =============================================================================

def pet_is_gone(pet_serial):
    return Mobiles.FindBySerial(pet_serial) is None


def deed_attempt(deed_serial, pet_serial):
    """One double-click + target cycle. "ok", "nocursor" or "rejected".

    This exact sequence - drop stale cursor, double-click, wait for a fresh
    cursor, settle, TargetExecute(serial) - is confirmed working in-game
    (diag_deed_target.py sequence 1). Do not "simplify" the clear_cursor call or
    the settle pause away; both are load-bearing. See docs.
    """
    if not clear_cursor():
        log("A target cursor is stuck open; cannot use the deed cleanly.", HUE_BAD)
        return "nocursor"

    clear_journal()
    Items.UseItem(deed_serial)

    if not Target.WaitForTarget(DEED_TARGET_TIMEOUT, False):
        log("Deed did not ask for a target.", HUE_BAD)
        dump_journal("deed")
        return "nocursor"

    Misc.Pause(DEED_SETTLE_MS)
    Target.TargetExecute(pet_serial)
    Misc.Pause(DEED_RESULT_MS)

    dump_journal("deed")

    if pet_is_gone(pet_serial):
        return "ok"
    if MSG_DEED_SUCCESS and journal_hit(MSG_DEED_SUCCESS):
        return "ok"
    if MSG_DEED_REJECT and journal_hit(MSG_DEED_REJECT):
        return "rejected"

    if Target.HasTarget():
        log("Target cursor still open after answering it.", HUE_WARN)
        Target.Cancel()

    return "rejected"


def add_to_deed(species_name, pet_serial):
    """Put the freshly tamed pet into that species' deed."""
    entry = _active.get(species_name)
    if entry is None:
        log("No deed registered for %s any more." % species_name, HUE_BAD)
        return False

    deed = Items.FindBySerial(entry["deed"])
    if deed is None or not is_held(deed):
        log("The %s deed left your pack - rescanning." % species_name, HUE_WARN)
        rescan("deed vanished")
        entry = _active.get(species_name)
        if entry is None:
            return False
        deed = Items.FindBySerial(entry["deed"])
        if deed is None:
            return False

    # Final guard: the deed must still name this species.
    text = item_text(deed)
    matched = species_from_deed(text)
    if matched is None or matched["name"] != species_name:
        log("Refusing to use %s for %s - it reads as %s."
            % (deed.Name or "deed", species_name,
               matched["name"] if matched else "no known species"), HUE_BAD)
        return False

    debug("Deed 0x%X (%s) <- pet 0x%X"
          % (deed.Serial, deed.Name or "?", pet_serial))

    for attempt in range(1, DEED_RETRIES + 1):
        # Hear only. A pet that is not in its deed does not recall with you,
        # so this is the one loop where being told to move on must not stop
        # the work - it finishes, and the word is spent straight after.
        hear_commands()
        if pet_is_gone(pet_serial):
            log("%s added to its taming order." % species_name, HUE_GOOD)
            return True

        result = deed_attempt(deed.Serial, pet_serial)
        if result == "ok":
            log("%s added to its taming order." % species_name, HUE_GOOD)
            return True

        log("Deed attempt %d/%d did not take (%s)."
            % (attempt, DEED_RETRIES, result), HUE_WARN)
        listening_pause(800)

        # The deed may have completed and been consumed.
        rescan("mid-deed retry")
        entry = _active.get(species_name)
        if entry is None:
            log("No %s deed left to retry with." % species_name, HUE_BAD)
            return False
        fresh = Items.FindBySerial(entry["deed"])
        if fresh is not None:
            deed = fresh

    log("Could not add %s to a deed after %d attempts. Run "
        "Scripts/diag_deed_target.py to find the working sequence."
        % (species_name, DEED_RETRIES), HUE_BAD)
    return False


# =============================================================================
# HOSTILE IDENTIFICATION
# =============================================================================

# [(name, hits or None, is_hostile, compiled regex)], longest name first.
#
# The TAMEABLE CATALOGUE goes in too, tagged by whether it is hostile, and
# that is the point: "dragon" is hostile and "swamp dragon" is not, and with
# both in one longest-first list a swamp dragon resolves to the swamp dragon
# and is left alone - the same trap AGGRESSIVE_SPECIES documents.
_hostile_patterns = []

# serial -> (label, hits) or None. A verdict costs a tooltip read, so it is
# made once per creature per spot. Cleared on every recall.
_hostile_verdict = {}


def name_pattern(name):
    """Regex for a creature name: flexible separators, whole words."""
    parts = [p for p in re.split(r"[^a-z0-9]+", name) if p]
    if not parts:
        return None
    return re.compile(r"\b" + r"[^a-z0-9]*".join(re.escape(p) for p in parts)
                      + r"\b")


def build_hostiles():
    """Compile the hostile tables. Returns how many hostile names there are."""
    del _hostile_patterns[:]
    rows = {}
    for name, hits in HOSTILE_HITS.items():
        rows[name.strip().lower()] = (int(hits), True)

    def add(name, hostile):
        # "Savage (Female)" is a UOGuide page title; in game it is "a savage".
        key = re.sub(r"\s*\([^)]*\)", "", (name or "")).strip().lower()
        if key and key not in rows:
            rows[key] = (None, hostile)

    for name in OFFICIAL_HOSTILE_NAMES:
        add(name, True)
    for name in AGGRESSIVE_SPECIES:
        add(name, True)
    for name in KILL_ON_SIGHT_WORDS:
        add(name, True)
    # Every catalogue species not already tagged hostile is PASSIVE - it is
    # in the list only so that it wins the longest-match against a shorter
    # hostile name it contains.
    for name, _bodies, _skill in list(ANIMAL_CATALOGUE) + list(EXTRA_ANIMALS):
        add(name, False)

    for key, (hits, hostile) in rows.items():
        pattern = name_pattern(key)
        if pattern is not None:
            _hostile_patterns.append((key, hits, hostile, pattern))
    _hostile_patterns.sort(key=lambda row: -len(row[0]))
    return sum(1 for row in _hostile_patterns if row[2])


def hostile_by_name(name):
    """(label, hits) when this name is a hostile creature, else None.

    The LONGEST matching name decides, hostile or not. A first hit that is a
    passive species ends the search - that is what keeps "dragon" from
    claiming a swamp dragon.
    """
    low = split_runtogether(name or "").lower()
    if not low:
        return None
    for key, hits, hostile, pattern in _hostile_patterns:
        if pattern.search(low):
            return (key, hits) if hostile else None
    return None


def mobile_tooltip(mob):
    """Name and tooltip of a mobile, lowercased. "" if it will not load."""
    try:
        Mobiles.WaitForProps(mob, PROPS_TIMEOUT)
        lines = list(Mobiles.GetPropStringList(mob) or [])
    except Exception:
        lines = []
    name = ""
    try:
        name = mob.Name or ""
    except Exception:
        pass
    return split_runtogether(name + " " + " ".join(str(l or "") for l in lines)
                             ).lower()


def is_quarry(name):
    """Is this a species we hold an unfilled deed for? Never attacked."""
    species = match_species(name or "")
    return species is not None and species["name"] in _active


def hostile_verdict(mob):
    """(label, hits) when this mobile is to be killed, else None.

    The gate, every part of which has to pass:
      notoriety attackable  ->  not a player-shaped innocent  ->  not quarry
      ->  hostile by name, or by body AND red  ->  tooltip not tame/summoned
    """
    try:
        serial = int(mob.Serial)
    except Exception:
        return None
    if serial in _hostile_verdict:
        return _hostile_verdict[serial]

    verdict = None
    try:
        notoriety = int(mob.Notoriety)
    except Exception:
        notoriety = 0

    if notoriety in KILL_NOTORIETY and not bool(getattr(mob, "IsGhost", False)):
        # A human body is what every player wears. Only a red one is fair
        # game, and only when its name says it is a brigand or the like.
        human = bool(getattr(mob, "IsHuman", False))
        if not human or notoriety == 6:
            name = mob_name(mob) or ""
            # Quarry is never attacked - UNLESS it is a paragon, which cannot
            # be tamed and so is not quarry at all. A dire wolf paragon is a
            # hostile dire wolf with five times the hit points.
            if not is_quarry(name) or is_paragon(mob):
                verdict = hostile_by_name(name)
                if verdict is None and not human:
                    entry = HOSTILE_BODIES.get(int(mob.Body))
                    if entry is not None and notoriety in KILL_BODY_NOTORIETY:
                        verdict = (entry[0], entry[1])
                if verdict is None and KILL_ALL_RED and notoriety == 6:
                    # Red name, nothing else known about it. Size unknown,
                    # so SPELL_UNKNOWN_IS_BIG picks the spell.
                    verdict = (name or "red 0x%X" % int(mob.Body), None)
                if verdict is not None and is_paragon(mob):
                    # Hostile AND a paragon: still killed, but sized up first
                    # so the spell is picked for what it really is.
                    hits = verdict[1]
                    verdict = ("%s (paragon)" % verdict[0],
                               SPELL_BIG_HITS if hits is None
                               else int(hits) * PARAGON_HITS_MULT)
                if verdict is not None:
                    text = mobile_tooltip(mob)
                    for word in KILL_NEVER_WORDS:
                        if word.strip().lower() in text:
                            debug("%s matches KILL_NEVER_WORDS (%r) - leaving "
                                  "it." % (name or verdict[0], word), HUE_INFO)
                            verdict = None
                            break
                if verdict is not None and is_never_threat(name):
                    verdict = None

    _hostile_verdict[serial] = verdict
    return verdict


def hostiles_near(range_tiles, exclude_serial=None):
    """[(mob, label, hits)] to be killed, nearest first."""
    if not KILL_ENABLED:
        return []
    try:
        f = Mobiles.Filter()
        f.Enabled = True
        f.RangeMax = range_tiles          # never leave this unset
        f.CheckIgnoreObject = True
        f.IgnorePets = True
        found = list(Mobiles.ApplyFilter(f) or [])
    except Exception as err:
        log("hostile scan failed: %r" % (err,), HUE_WARN)
        return []

    out = []
    for mob in found:
        try:
            serial = int(mob.Serial)
        except Exception:
            continue
        if serial == int(Player.Serial):
            continue
        if exclude_serial is not None and serial == int(exclude_serial):
            continue
        if is_unsightable(serial):
            continue                       # no line to it from this spot
        if on_a_house(mob):
            # It cannot reach us through the walls either, so there is
            # nothing to defend against - and walking at it costs the spot.
            Misc.IgnoreObject(serial)
            continue
        verdict = hostile_verdict(mob)
        if verdict is not None:
            out.append((mob, verdict[0], verdict[1]))
    out.sort(key=lambda row: Player.DistanceTo(row[0]))
    return out


# =============================================================================
# KILLING
# =============================================================================

def is_big(hits):
    """Whether a creature of this many hit points gets the big spell."""
    if SINGLE_SPELL_ONLY:
        return False
    if hits is None:
        return bool(SPELL_UNKNOWN_IS_BIG)
    return int(hits) >= SPELL_BIG_HITS


def pick_spell(hits):
    """(spell, mana) for a creature of `hits` hit points."""
    if is_big(hits):
        return SPELL_BIG, SPELL_BIG_MANA
    return SPELL_SMALL, SPELL_SMALL_MANA


def health_pct(mob):
    """Health as a percentage, or None when the client does not know it.

    Other mobiles' health arrives as a fraction (out of 25 on most shards),
    which is exactly enough for this. HitsMax 0 means nobody asked - see
    threat_is_dead.
    """
    try:
        hits = int(mob.Hits or 0)
        hits_max = int(mob.HitsMax or 0)
    except Exception:
        return None
    if hits_max <= 0:
        return None
    return hits * 100.0 / hits_max


def player_health_pct():
    try:
        hits_max = int(Player.HitsMax or 0)
        if hits_max <= 0:
            return 100.0
        return int(Player.Hits or 0) * 100.0 / hits_max
    except Exception:
        return 100.0


def too_hurt():
    """True when it is time to leave."""
    return ESCAPE_ENABLED and player_health_pct() < ESCAPE_HITS_PCT


_DIRECTIONS = ["North", "Right", "East", "Down", "South", "Left", "West",
               "Up"]


def step_away_from(mob):
    """One step directly away from it - or, if that is blocked, either side of
    directly away. True if we moved.

    The side steps matter: backing straight into a wall or a tree is the
    usual way a kite stops working, and the tile at 45 degrees is nearly as
    good for distance.
    """
    dx = Player.Position.X - mob.Position.X
    dy = Player.Position.Y - mob.Position.Y
    if dx == 0 and dy == 0:
        dx = 1                          # standing on it; any way out will do
    first = direction_to(dx, dy)
    i = _DIRECTIONS.index(first)
    for direction in (first, _DIRECTIONS[(i + 1) % 8],
                      _DIRECTIONS[(i - 1) % 8]):
        # TWO tries per direction. A move you are not FACING only turns you
        # - the step needs a second one. One try each turned the character
        # three ways on the spot, read every turn as a wall, and then cast
        # with the monster still beside you (2026-10-25.6).
        for _ in range(2):
            before = (Player.Position.X, Player.Position.Y)
            move(direction)
            if (Player.Position.X, Player.Position.Y) != before:
                return True
            Misc.Pause(100)         # the position can trail the move
            if (Player.Position.X, Player.Position.Y) != before:
                return True
    return False


def enforce_distance(serial):
    """One correction step towards KITE_HOLD. False if it is gone or we died.

    COVFarm's enforce_distance: safe to call in the middle of anything - it
    only ever takes a single step, and does nothing once the gap is right.
    """
    if Player.IsGhost:
        return False
    mob = Mobiles.FindBySerial(serial)
    if mob is None:
        return False
    gap = Player.DistanceTo(mob)
    if gap < KITE_HOLD:
        step_away_from(mob)
    elif gap > KITE_HOLD:
        step_toward(mob)
    return True


def kite_pause(serial, milliseconds):
    """Wait, holding the distance the whole time. False if it is gone."""
    deadline = time.time() + max(0, milliseconds) / 1000.0
    while time.time() < deadline:
        if not enforce_distance(serial):
            return False
        if listening_pause(KITE_TICK_MS):
            return True
    return True


def wait_for_cursor(serial, timeout_ms):
    """Wait for the target cursor WITHOUT standing still for it.

    Target.WaitForTarget blocks, so asking it for the whole timeout at once
    leaves the distance unmanaged for seconds. Short slices, a correction
    between each - straight from COVFarm.
    """
    deadline = time.time() + max(0, timeout_ms) / 1000.0
    while time.time() < deadline:
        if Target.WaitForTarget(KITE_TICK_MS, False):
            return True
        if hear_commands():
            return bool(Target.HasTarget())
        enforce_distance(serial)
    return bool(Target.HasTarget())


def close_in(serial, timeout_ms=None):
    """Step towards it until it is within KITE_HOLD. One step at a time, so
    it stops the moment it is close enough - never the pathfinder."""
    if timeout_ms is None:
        timeout_ms = APPROACH_TIMEOUT
    deadline = time.time() + timeout_ms / 1000.0
    stuck = 0
    while time.time() < deadline:
        if hear_commands():
            return False
        mob = Mobiles.FindBySerial(serial)
        if mob is None:
            return False
        if Player.DistanceTo(mob) <= KITE_HOLD:
            return True
        before = (Player.Position.X, Player.Position.Y)
        step_toward(mob)
        Misc.Pause(MOVE_PAUSE)
        if (Player.Position.X, Player.Position.Y) == before:
            stuck += 1
            if stuck >= STUCK_LIMIT:
                return False
        else:
            stuck = 0
    return False


def wait_for_mana(need, timeout_ms=None, serial=None):
    """Wait until there is mana for one cast. False if it never comes.

    With `serial`, the distance to that creature is held while waiting -
    standing still for mana is exactly when something walks up and hits you.
    """
    if timeout_ms is None:
        timeout_ms = KILL_MANA_WAIT_MS
    deadline = time.time() + timeout_ms / 1000.0
    said = False
    while time.time() < deadline:
        try:
            if int(Player.Mana or 0) >= int(need):
                return True
        except Exception:
            return True         # cannot read it - do not block on that
        # Waiting on mana is one of the longest holds there is, and being
        # told to move on during it has to end the wait, not queue behind it.
        if hear_commands():
            return False
        if too_hurt():
            return False
        if not said:
            said = True
            log("Waiting for mana (%s of %s needed)." % (Player.Mana, need))
        if serial is not None:
            kite_pause(serial, 500)
        else:
            Misc.Pause(500)
    log("Still no mana after %ds." % (timeout_ms / 1000), HUE_WARN)
    return False


def get_in_range(serial, label):
    """Be within SPELL_RANGE of it, without walking in further. True if so.

    Something coming at you is WAITED FOR - it closes the gap and you get the
    first shot. Only something that is staying put is walked to, a step at a
    time and only to KITE_HOLD (close_in). This used to call approach(),
    whose pathfinder walks to the tile beside the creature: the tamer ran
    straight into what it was meant to shoot.
    """
    mob = Mobiles.FindBySerial(serial)
    if mob is None:
        return False
    gap = Player.DistanceTo(mob)
    if gap <= SPELL_RANGE:
        return True

    deadline = time.time() + KILL_WAIT_FOR_MS / 1000.0
    last = gap
    while time.time() < deadline:
        if listening_pause(POLL_MS):
            return False
        mob = Mobiles.FindBySerial(serial)
        if mob is None:
            return False
        gap = Player.DistanceTo(mob)
        if gap <= SPELL_RANGE:
            return True
        if gap >= last:
            break                   # not coming - go to it
        last = gap

    close_in(serial)
    mob = Mobiles.FindBySerial(serial)
    return mob is not None and Player.DistanceTo(mob) <= SPELL_RANGE


def can_see(serial):
    """Does the CLIENT think there is a clear line to this creature?

    True / False, or None when the question cannot be asked at all. This is
    Razor's own line-of-sight check, run through a one-serial filter - the
    same check the client uses, which is as close to the server's answer as
    anything available from a script.

    IT IS NOT THE FINAL WORD; the cast is. When the server has just said
    "cannot be seen", the server is right and this is only used to order and
    short-circuit the walk. A None answer means the search falls back to
    moving and letting the next cast judge.
    """
    try:
        f = Mobiles.Filter()
        f.Enabled = True
        f.RangeMax = LOS_PROBE_RANGE       # never leave this unset
        f.Serials.Add(int(serial))
        # Razor carries BOTH spellings of this property - "CheckLineOfSite"
        # is the older typo and on some builds it is the one that is read.
        # Set whichever are there; if neither is, say so rather than
        # reporting every creature as visible.
        asked = False
        for field in ("CheckLineOfSight", "CheckLineOfSite"):
            if hasattr(f, field):
                setattr(f, field, True)
                asked = True
        if not asked:
            return None
        return bool(Mobiles.ApplyFilter(f))
    except Exception as err:
        debug("line-of-sight check failed: %r" % (err,), HUE_WARN)
        return None


def sight_candidates(mob):
    """Tiles that might have a clear line to it, best first.

    Sideways first, because a shoulder of rock is cleared sideways and a
    sidestep costs no distance. Then in and out along the line.

    Every tile is checked against the same band the fight holds anyway:
    never further than SPELL_RANGE (the cast would be refused for range
    instead) and never inside KITE_MIN, because walking into its reach is the
    one thing this script will not do to solve a targeting problem.
    """
    try:
        px, py = int(Player.Position.X), int(Player.Position.Y)
        mx, my = int(mob.Position.X), int(mob.Position.Y)
    except Exception:
        return []
    dx, dy = mx - px, my - py
    sx = 0 if dx == 0 else (1 if dx > 0 else -1)
    sy = 0 if dy == 0 else (1 if dy > 0 else -1)
    if sx == 0 and sy == 0:
        return []

    out = []
    seen = set()

    def offer(x, y):
        if (x, y) in seen or (x, y) == (px, py):
            return
        seen.add((x, y))
        gap = max(abs(mx - x), abs(my - y))
        if gap > SPELL_RANGE or gap < KITE_MIN:
            return
        out.append((x, y))

    # Sideways means perpendicular to the DOMINANT axis, not to the sign
    # vector. For something seven tiles east and three south the bearing is
    # mostly east, so the step that swings it most is due north or south;
    # stepping north-west instead would be 45 degrees off, move a third as
    # far across the face, and change the distance while it was at it.
    ox, oy = (0, 1) if abs(dx) >= abs(dy) else (1, 0)
    for step in LOS_SIDE_STEPS:
        offer(px + ox * step, py + oy * step)       # one way along the face
        offer(px - ox * step, py - oy * step)       # and the other
    for step in LOS_LINE_STEPS:
        offer(px + sx * step, py + sy * step)       # in, over the rise
        offer(px - sx * step, py - sy * step)       # out, for a flatter line
    return out


def reposition_for_sight(serial, label):
    """Walk somewhere with a clear line to it. True if we moved somewhere
    worth casting from.

    A tile that cannot be walked to is behind the same rock as far as this is
    concerned, so it costs one pathfinder call and is dropped.
    """
    if not LOS_RECOVER:
        return False
    mob = Mobiles.FindBySerial(serial)
    if mob is None:
        return False

    deadline = time.time() + LOS_MOVE_MS / 1000.0
    tried = 0
    for x, y in sight_candidates(mob):
        # LOS_MOVE_TRIES pathfinder legs, and this loop heard nothing: it
        # was the longest deaf stretch left in the file after the fight
        # loops were fixed.
        if hear_commands():
            return False
        if tried >= LOS_MOVE_TRIES or time.time() >= deadline:
            break
        if too_hurt():
            return False
        if near_a_house(x, y):
            continue        # a sidestep onto someone's porch is not a fix
        tried += 1
        before = (int(Player.Position.X), int(Player.Position.Y))
        debug("No line to %s - trying %d,%d." % (label, x, y), HUE_WARN)
        try:
            pathfind_to(x, y)
        except Exception as err:
            debug("could not walk to %d,%d: %r" % (x, y, err), HUE_WARN)
            continue
        if (int(Player.Position.X), int(Player.Position.Y)) == before:
            continue                # never got there - same rock, next tile
        if Mobiles.FindBySerial(serial) is None:
            return False            # it is gone; nothing left to see
        if can_see(serial) is not False:
            # Either the client says the line is clear, or it cannot say. We
            # moved either way, so the next cast is worth trying.
            log("Moved to %d,%d for a clear line to %s."
                % (Player.Position.X, Player.Position.Y, label), HUE_WARN)
            return True
    return False


def kill(serial, label, hits):
    """Cast at one creature until it dies. What happened, as a word.

        "dead"     it died or vanished
        "escape"   your own health went under ESCAPE_HITS_PCT - leave now
        "gone"     it ran off out of reach
        "gave up"  out of casts, time, mana, or casts that would not go out

    FROM FULL SPELL RANGE. get_in_range never walks in past SPELL_RANGE.

    TWICE IF NEEDED, AND STRAIGHT AWAY. After a cast lands there is only
    KILL_LAND_MS before the next decision, so a creature the first arrow did
    not finish gets the second at once. A cast BROKEN by a hit is recast
    immediately and is not counted against the creature - before this, three
    broken casts read as "check your reagents" and the monster hitting you
    was given up on and ignored.
    """
    spell, mana = pick_spell(hits)
    log("Killing %s (%s hits) with %s."
        % (label, "?" if hits is None else hits, spell), HUE_WARN)

    # Ask for the status before reading it - see threat_is_dead.
    try:
        Mobiles.WaitForStats(serial, 1500)
    except Exception:
        pass

    deadline = time.time() + KILL_TIMEOUT_MS / 1000.0
    casts = 0
    small_casts = 0
    misses = 0
    unseen = 0          # kept apart from misses: the two have different cures
    interrupts = 0
    while casts < KILL_MAX_CASTS and time.time() < deadline:
        # Told to move on mid-fight. The monster is let go of so the next
        # scan does not walk straight back into it, and the word is left
        # standing for the caller - see hear_commands.
        if hear_commands():
            log("Told to move on - leaving %s." % label, HUE_WARN)
            Misc.IgnoreObject(serial)
            return "interrupted"
        if too_hurt():
            return "escape"
        mob = Mobiles.FindBySerial(serial)
        if mob is None:
            log("%s is gone after %d cast(s)." % (label, casts), HUE_GOOD)
            return "dead"
        if threat_is_dead(mob):
            log("%s is down after %d cast(s)." % (label, casts), HUE_GOOD)
            return "dead"

        # TOO CLOSE: back off before anything else. A cast started with it
        # beside you is a cast its first swing breaks.
        if Player.DistanceTo(mob) < KITE_MIN:
            if not step_away_from(mob):
                debug("%s is close and there is nowhere to back off to - "
                      "casting anyway." % label, HUE_WARN)
            else:
                Misc.Pause(MOVE_PAUSE)
                continue

        if Player.DistanceTo(mob) > SPELL_RANGE:
            if not get_in_range(serial, label):
                if Mobiles.FindBySerial(serial) is None:
                    return "dead"
                log("%s is out of reach - leaving it." % label, HUE_WARN)
                Misc.IgnoreObject(serial)
                return "gone"
            mob = Mobiles.FindBySerial(serial)
            if mob is None:
                return "dead"

        # It was bigger than the table said: four arrows in and still mostly
        # healthy. Up to the bolt for the rest of the fight.
        if (not SINGLE_SPELL_ONLY and spell == SPELL_SMALL
                and small_casts >= SPELL_UPGRADE_AFTER):
            pct = health_pct(mob)
            if pct is not None and pct >= SPELL_UPGRADE_HEALTH_PCT:
                log("%s is still at %d%% after %d %s - switching to %s."
                    % (label, pct, small_casts, SPELL_SMALL, SPELL_BIG),
                    HUE_WARN)
                spell, mana = SPELL_BIG, SPELL_BIG_MANA

        if not wait_for_mana(mana, serial=serial):
            if too_hurt():
                return "escape"
            Misc.IgnoreObject(serial)
            return "gave up"

        outcome = cast_at(serial, spell, SPELL_SCHOOL)
        if outcome == "cast":
            casts += 1
            misses = 0
            interrupts = 0
            if spell == SPELL_SMALL:
                small_casts += 1
            kite_pause(serial, KILL_LAND_MS)
            continue
        if outcome == "interrupted":
            interrupts += 1
            debug("%s: cast broken by a hit (%d) - again." % (label, interrupts),
                  HUE_WARN)
            if interrupts >= KILL_MAX_INTERRUPTS:
                log("%d casts in a row broken by hits - leaving %s."
                    % (interrupts, label), HUE_BAD)
                return "gave up"
            continue                        # no pause: recast now
        if outcome == "recovering":
            kite_pause(serial, KILL_RECOVER_MS)
            continue
        if outcome == "unseen":
            # TERRAIN, NOT DISTANCE - so do not step at it. A mountain face
            # is not walkable: the step never happens, and this used to burn
            # three casts standing still and then drop the fight. Go round.
            unseen += 1
            moved = (unseen < LOS_GIVE_UP
                     and reposition_for_sight(serial, label))
            if not moved:
                log("No line of sight to %s from anywhere nearby - leaving "
                    "it while we are at this spot." % label, HUE_WARN)
                remember_unsightable(serial, label)
                Misc.IgnoreObject(serial)
                return "gave up"
            continue                    # new ground - the cast is the judge
        if outcome == "far":
            # Out of range, which a step DOES fix - but no closer than the
            # spell needs, so this cannot become walking into its reach.
            debug("%s: out of range - closing a little." % label, HUE_WARN)
            misses += 1
            if misses >= 3:
                log("%s cannot be hit from here - leaving it." % label,
                    HUE_WARN)
                Misc.IgnoreObject(serial)
                return "gave up"
            mob = Mobiles.FindBySerial(serial)
            if mob is not None:
                for _ in range(2):
                    step_toward(mob)
                    Misc.Pause(MOVE_PAUSE)
            continue
        if outcome == "reagents":
            log("Out of reagents for %s - stopping the fight." % spell,
                HUE_BAD)
            return "gave up"
        if outcome == "mana":
            continue                        # wait_for_mana handles it

        misses += 1
        if misses >= 3:
            log("Three casts in a row did not go out and the server said "
                "nothing - leaving %s." % label, HUE_BAD)
            Misc.IgnoreObject(serial)
            return "gave up"
        Misc.Pause(KILL_RECOVER_MS)

    if Mobiles.FindBySerial(serial) is None:
        return "dead"
    log("%s is still up after %d cast(s) - leaving it." % (label, casts),
        HUE_WARN)
    Misc.IgnoreObject(serial)
    return "gave up"


def clear_hostiles(exclude_serial=None, range_tiles=None):
    """Kill the nearest hostile in range. Its outcome, or None if none."""
    if range_tiles is None:
        range_tiles = KILL_RANGE
    found = hostiles_near(range_tiles, exclude_serial)
    if not found:
        return None

    # A CROWD GETS A FIELD BEFORE ANYTHING IS FOUGHT ONE AT A TIME.
    #
    # defend() has done this since it was written, but defend() only runs
    # while a tame is in progress. THIS is the path that runs between tames,
    # which is where a pack actually walks up on you - and it went straight
    # to killing them one at a time, which is what you saw with the red
    # savages. The Wildfire does not replace the fight: whatever survives it
    # is still killed below, and one that will not cast changes nothing.
    crowd = [row[0] for row in found]
    if len(crowd) >= max(2, WILDFIRE_MIN_ENEMIES):
        wildfire_the_crowd(crowd, exclude_serial)

    mob, label, hits = found[0]
    outcome = kill(int(mob.Serial), label, hits)
    clear_cursor()

    # The fight was called off by a spoken word. "ignore" was about the
    # thing being fought, and that is what was just let go of, so it is
    # spent here. "skip" is about the rune and is left standing for
    # work_spot, which is the only place that can leave one.
    if outcome == "interrupted":
        take_ignore()
    return outcome


# =============================================================================
# THE ACCOUNT RUNEBOOK
#
# Lifted from ReagentBuyer.py, which walks this book for its vendor round.
# Button numbers were read off the Gump Inspector - see
# docs/account-runebook-gump.md. They are not tunables.
# =============================================================================

AR_COMMAND = "[ar"
AR_GUMPID = 0xC395ADB4
AR_NEXT_PAGE_BUTTON = 504
AR_PREV_PAGE_BUTTON = 503
AR_ROOT_BUTTON = 5
AR_ENTRY_BUTTON_MIN = 10
AR_ENTRY_BUTTON_MAX = 499
AR_GATE_OFFSET = 30000
# THE THIRD BUTTON ON EVERY RUNE ROW IS DELETE (entry + 60000). The entry
# range above is what keeps it out of the pairing. Nothing here presses one.
AR_DELETE_OFFSET = 60000
AR_CONTROL_BUTTONS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 500, 503, 504]
AR_MAX_PAGES = 20
AR_GUMP_TIMEOUT_MS = 10000
RECALL_SETTLE_MS = 2500
ARRIVE_TOLERANCE = 3
RUNE_MATCH_MIN_PREFIX = 4
SLEEP_SLICE_MS = 1000


def has_gump(gump_id):
    try:
        return bool(Gumps.HasGump(gump_id))
    except Exception:
        return False


def gump_lines(gump_id):
    try:
        raw = Gumps.GetLineList(gump_id, False)
    except TypeError:
        try:
            raw = Gumps.GetLineList(gump_id)
        except Exception:
            return []
    except Exception:
        return []
    return list(raw or [])


def chat_say(phrase):
    """ChatSay takes (msg) and (colour, msg) on every build. Both tried."""
    try:
        Player.ChatSay(phrase)
        return True
    except TypeError:
        pass
    except Exception as err:
        log("could not say %r: %r" % (phrase, err), HUE_BAD)
        return False
    try:
        Player.ChatSay(HUE_INFO, phrase)
        return True
    except Exception as err:
        log("could not say %r: %r" % (phrase, err), HUE_BAD)
        return False


def sleep_ms(total):
    """Pause in slices, so Stop and the spoken words are both noticed."""
    end = time.time() + max(0, int(total)) / 1000.0
    while time.time() < end:
        Misc.Pause(min(SLEEP_SLICE_MS, max(1, int((end - time.time()) * 1000))))
        if hear_commands():
            return


def openAR():
    if has_gump(AR_GUMPID):
        Misc.Pause(250)
        return True
    chat_say(AR_COMMAND)
    ret = Gumps.WaitForGump(AR_GUMPID, AR_GUMP_TIMEOUT_MS)
    Misc.Pause(250)
    return bool(ret) or has_gump(AR_GUMPID)


def ar_buttons(ensure_open=True):
    """Every button on the open runebook page (the 7th number of each)."""
    if ensure_open and not openAR():
        return []
    try:
        layout = Gumps.GetGumpRawLayout(AR_GUMPID) or ""
    except Exception:
        return []
    buttons = []
    for piece in re.split(r"\}\s*\{", layout):
        if "button" in piece.lower():
            data = re.findall(r"\d+", piece)
            if data:
                buttons.append(int(data[-1]))
    return buttons


def ar_page_info():
    """(current, total) from the "Page 1/3" footer. (1, 1) if there is none."""
    for line in reversed(list(gump_lines(AR_GUMPID))):
        found = re.search(r"Page\s+(\d+)\s*/\s*(\d+)", line or "", re.I)
        if found:
            return int(found.group(1)), int(found.group(2))
    return (1, 1)


def parse_ar_page(ensure_open=True):
    """({button: folder}, {button: {"name", "coord"}}) on the CURRENT page.

    Entries are picked out by their "N. Name" text and paired with the
    page's entry buttons IN DISPLAY ORDER - never by text id, which Razor's
    empty-string drop shifts. A rune is followed by a coordinate line; a
    folder is not.
    """
    if ensure_open and not openAR():
        return {}, {}

    lines = gump_lines(AR_GUMPID)
    buttons = ar_buttons(ensure_open=ensure_open)
    entry_buttons = sorted(b for b in buttons
                           if AR_ENTRY_BUTTON_MIN <= b <= AR_ENTRY_BUTTON_MAX
                           and b not in AR_CONTROL_BUTTONS)

    entries = []
    for line in lines:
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

    folders = {}
    runes = {}
    for entry, button in zip(entries, entry_buttons):
        if entry["coord"] is not None or (button + AR_GATE_OFFSET) in buttons:
            runes[button] = {"name": entry["label"], "coord": entry["coord"]}
        else:
            folders[button] = entry["label"]

    if len(entries) != len(entry_buttons):
        log("  AR page: %d entries but %d entry buttons - the pairing may be "
            "off." % (len(entries), len(entry_buttons)), HUE_WARN)
    return folders, runes


def ar_page_step(button):
    if button not in ar_buttons():
        return False
    Gumps.SendAction(AR_GUMPID, button)
    Gumps.WaitForGump(AR_GUMPID, AR_GUMP_TIMEOUT_MS)
    Misc.Pause(250)
    return True


def ar_goto_page(target):
    current, total = ar_page_info()
    target = max(1, min(int(target), total))
    for _ in range(AR_MAX_PAGES * 2):
        if current == target:
            return True
        step = AR_NEXT_PAGE_BUTTON if current < target else AR_PREV_PAGE_BUTTON
        if not ar_page_step(step):
            return False
        current, _total = ar_page_info()
    return current == target


def ar_root():
    if AR_ROOT_BUTTON in ar_buttons():
        Gumps.SendAction(AR_GUMPID, AR_ROOT_BUTTON)
        Gumps.WaitForGump(AR_GUMPID, AR_GUMP_TIMEOUT_MS)
        Misc.Pause(250)
    return True


def ar_enter_folder(name):
    """Step into a folder by name, looking on every page.

    On a miss every folder seen is listed, so a spelling difference is one
    glance away rather than another round trip.
    """
    if not openAR():
        log("The Account Runebook did not open (%r)." % AR_COMMAND, HUE_BAD)
        return False
    if not ar_goto_page(1):
        log("Could not rewind the runebook to page 1.", HUE_WARN)

    wanted = (name or "").strip().lower()
    seen = []
    for _ in range(AR_MAX_PAGES):
        hear_commands()         # a gump wait per page; hear, do not abandon
        current, total = ar_page_info()
        folders, _runes = parse_ar_page()
        for button in sorted(folders):
            label = (folders[button] or "").strip().lower()
            seen.append(folders[button])
            if label == wanted or wanted in label:
                Gumps.SendAction(AR_GUMPID, button)
                Gumps.WaitForGump(AR_GUMPID, AR_GUMP_TIMEOUT_MS)
                Misc.Pause(250)
                return True
        if current >= total or not ar_page_step(AR_NEXT_PAGE_BUTTON):
            break
    log("Folder %r is not in the runebook. Folders seen: %s"
        % (name, ", ".join(seen) or "none"), HUE_BAD)
    return False


def go_to_spot_folder():
    if not openAR():
        return False
    ar_root()
    for folder in RUNEBOOK_FOLDER:
        if folder and not ar_enter_folder(folder):
            return False
    return True


def wanted_rune(name, phrases=None):
    """Is this rune one to visit? RUNE_MUST_MATCH, or everything if empty.

    Truncation-tolerant: the gump cuts long names mid-word, so a phrase also
    matches when the name ENDS with the start of it. See ReagentBuyer.py.
    """
    wanted = RUNE_MUST_MATCH if phrases is None else phrases
    if not wanted:
        return True
    low = " ".join((name or "").split()).lower()
    visible = low.rstrip(" .")
    for want in wanted:
        target = " ".join((want or "").split()).lower()
        if not target:
            continue
        if target in low:
            return True
        longest = min(len(target) - 1, len(visible))
        for cut in range(longest, RUNE_MATCH_MIN_PREFIX - 1, -1):
            if visible.endswith(target[:cut]):
                return True
    return False


def collect_runes():
    """[(page, button, name, coord)] for every rune in the open folder.

    Collected in one sweep BEFORE recalling, because a recall closes the
    book and reopening it lands back at the root.
    """
    out = []
    if not ar_goto_page(1):
        log("Could not rewind to page 1 of the folder.", HUE_WARN)
    for _ in range(AR_MAX_PAGES):
        hear_commands()         # a gump wait per page; hear, do not abandon
        current, total = ar_page_info()
        _folders, runes = parse_ar_page()
        for button in sorted(runes):
            name = runes[button]["name"]
            if wanted_rune(name):
                out.append((current, button, name, runes[button]["coord"]))
        if current >= total or not ar_page_step(AR_NEXT_PAGE_BUTTON):
            break
        moved, _t = ar_page_info()
        if moved <= current:
            log("The runebook did not advance past page %d." % current,
                HUE_WARN)
            break
    return out


def arrived_at(coord):
    """Did the recall land where the rune says? None = cannot tell."""
    if not coord or len(coord) < 2:
        return None
    try:
        gap = max(abs(Player.Position.X - int(coord[0])),
                  abs(Player.Position.Y - int(coord[1])))
    except Exception:
        return None
    return gap <= ARRIVE_TOLERANCE


def same_rune(a, b):
    return " ".join(str(a or "").split()).lower() \
        == " ".join(str(b or "").split()).lower()


def find_rune(name):
    """(page, button, coord) for the rune called `name` in the open folder."""
    if not ar_goto_page(1):
        return None
    for _ in range(AR_MAX_PAGES):
        hear_commands()         # a gump wait per page; hear, do not abandon
        current, total = ar_page_info()
        _folders, runes = parse_ar_page(ensure_open=False)
        for button in sorted(runes):
            if same_rune(runes[button]["name"], name):
                return current, button, runes[button]["coord"]
        if current >= total or not ar_page_step(AR_NEXT_PAGE_BUTTON):
            return None
    return None


def no_recall_zone_here():
    """The NO_RECALL_ZONES row we are standing in, or None."""
    try:
        x, y = int(Player.Position.X), int(Player.Position.Y)
        facet = int(Player.Map)
    except Exception:
        return None
    for zone in NO_RECALL_ZONES:
        if zone.get("map") is not None and int(zone["map"]) != facet:
            continue
        nx, ny = zone["near"]
        if max(abs(x - nx), abs(y - ny)) <= int(zone.get("radius", 10)):
            return zone
    return None


def walk_to_point(x, y, tolerance, timeout_ms):
    """Walk to a map point. True once within `tolerance` tiles.

    Pathfinder first - this is open ground, not a creature, so walking
    right up to it is the point - then single steps for the last stretch
    or if the pathfinder gives up.
    """
    deadline = time.time() + timeout_ms / 1000.0
    pathfound = False
    stuck = 0
    while time.time() < deadline:
        if hear_commands():
            return False
        gap = max(abs(Player.Position.X - x), abs(Player.Position.Y - y))
        if gap <= tolerance:
            return True
        if not pathfound and gap > PATHFIND_MIN_DIST:
            pathfound = True
            pathfind_to(x, y)
            continue
        before = (Player.Position.X, Player.Position.Y)
        move(direction_to(x - Player.Position.X, y - Player.Position.Y))
        Misc.Pause(MOVE_PAUSE)
        if (Player.Position.X, Player.Position.Y) == before:
            stuck += 1
            if stuck >= STUCK_LIMIT * 2:      # a turn costs a move too
                return False
        else:
            stuck = 0
    return False


def leave_no_recall_zone():
    """If we are standing where recall is refused, walk out. True when it is
    safe to recall (we were never in one, or we got out)."""
    zone = no_recall_zone_here()
    if zone is None:
        return True
    wx, wy = zone["walk_to"]
    log("In a no-recall zone (%s) at %d,%d - walking to %d,%d first."
        % (zone.get("label", "?"), Player.Position.X, Player.Position.Y,
           wx, wy), HUE_WARN)
    walk_to_point(wx, wy, ZONE_EXIT_TOLERANCE, ZONE_EXIT_TIMEOUT_MS)
    # OUT is what matters, not the exact tile: terrain may stop us a step
    # short of walk_to but already past the edge.
    if no_recall_zone_here() is None:
        return True
    log("  could not get to %d,%d - still at %d,%d. Trying the recall anyway."
        % (wx, wy, Player.Position.X, Player.Position.Y), HUE_BAD)
    return False


def recall_to(page, button, name, coord):
    """Recall to one rune. True once standing there (or unverifiable).

    THE BUTTON IS CHECKED AGAINST THE NAME BEFORE IT IS PRESSED. Buttons are
    per page, and after an escape the book was last used in the RO folder,
    where the same number is a different rune.

    Walks out of a NO_RECALL_ZONES area first - pressing the rune from
    inside one does nothing but cost the attempt.
    """
    leave_no_recall_zone()
    if not openAR():
        return False
    if not ar_goto_page(page):
        log("Could not get back to page %d for %s." % (page, name), HUE_WARN)
        return False

    _folders, showing = parse_ar_page(ensure_open=False)
    here = showing.get(button)
    if here is None or not same_rune(here["name"], name):
        debug("  the book is not showing %s where it was - finding it again."
              % name, HUE_WARN)
        if not go_to_spot_folder():
            return False
        hit = find_rune(name)
        if hit is None:
            log("  %s is not in the folder any more - skipping it." % name,
                HUE_BAD)
            return False
        page, button, coord = hit
        if not ar_goto_page(page):
            return False

    Gumps.SendAction(AR_GUMPID, button)
    Misc.Pause(RECALL_SETTLE_MS)

    where = arrived_at(coord)
    if where is False:
        log("Recall to %s did not land - still at %d,%d (map %s), wanted "
            "%d,%d." % (name, Player.Position.X, Player.Position.Y,
                        getattr(Player, "Map", "?"), coord[0], coord[1]),
            HUE_WARN)
        if no_recall_zone_here() is None:
            log("  If recall is refused here, add this spot to "
                "NO_RECALL_ZONES with a walk_to point where it works.",
                HUE_WARN)
        return False
    if where is None:
        log("  %s has no coordinates in the book - cannot confirm the recall."
            % name, HUE_WARN)
    return True


def emergency_escape():
    """Get out NOW through ESCAPE_COMMAND. True if a recall landed.

    No searching: the command opens the book already in the escape folder,
    and the page is read WITHOUT reopening it - "[ar" would land back at the
    root and undo what the command did.
    """
    log("ESCAPE at %d%% health: %r" % (player_health_pct(), ESCAPE_COMMAND),
        HUE_BAD)
    clear_cursor()
    # Pressing a rune inside a no-recall zone does nothing, and doing nothing
    # is the worst thing to do here. Walking out is at least moving away.
    leave_no_recall_zone()
    if not chat_say(ESCAPE_COMMAND):
        return False
    Gumps.WaitForGump(AR_GUMPID, 5000)
    Misc.Pause(300)

    options = []
    _folders, runes = parse_ar_page(ensure_open=False)
    for button in sorted(runes):
        options.append((button, runes[button]["name"], runes[button]["coord"]))
    if not options:
        # The text may not have arrived; the buttons are enough to leave on.
        for button in sorted(b for b in ar_buttons(ensure_open=False)
                             if AR_ENTRY_BUTTON_MIN <= b <= AR_ENTRY_BUTTON_MAX
                             and b not in AR_CONTROL_BUTTONS):
            options.append((button, "rune %d" % button, None))
    if not options:
        log("  the escape book did not open - nothing pressed.", HUE_BAD)
        return False

    for button, name, coord in options[:max(1, int(ESCAPE_MAX_TRIES))]:
        # Heard, never obeyed here - the same rule escape_and_recover
        # follows. This loop is about not dying; the word keeps until the
        # character is somewhere safe to spend it.
        hear_commands()
        log("  recalling to %s." % name, HUE_WARN)
        Gumps.SendAction(AR_GUMPID, button)
        Misc.Pause(ESCAPE_SETTLE_MS)
        if arrived_at(coord) is not False:
            return True
        log("  %s did not land - trying the next one." % name, HUE_WARN)
        if not openAR():
            return False
    log("  could not get out through %s." % ESCAPE_COMMAND, HUE_BAD)
    return False


def escape_and_recover():
    """Leave, then wait to heal before the round carries on."""
    emergency_escape()
    deadline = time.time() + RESUME_WAIT_MS / 1000.0
    said = False
    while time.time() < deadline:
        # HEARD BUT NOT OBEYED HERE, deliberately. This is the one loop that
        # is about staying alive rather than about which animal to work, and
        # breaking out of it to go and tame something at low health would be
        # taking the words more literally than they were meant. The flags are
        # sticky, so whichever was said is acted on the moment the recovery
        # is over.
        hear_commands()
        if Player.IsGhost:
            return
        if player_health_pct() >= RESUME_HITS_PCT:
            log("Health back to %d%% - carrying on." % player_health_pct(),
                HUE_GOOD)
            return
        if not said:
            said = True
            log("Waiting to heal to %d%%." % RESUME_HITS_PCT)
        Misc.Pause(1000)
    log("Still at %d%% after %ds - carrying on anyway."
        % (player_health_pct(), RESUME_WAIT_MS / 1000), HUE_WARN)


# =============================================================================
# STRAY PETS - tamed, but not in a deed
# =============================================================================
#
# Every creature this run has tried to tame, by serial. A pet that is one of
# these and is still following you was tamed and NOT deeded - its success
# message was missed, or the deed would not take - and it is put in its deed
# before anything else happens. Before the spot is left above all: pets do
# not recall with you, so one left behind is a follower slot gone for good.
#
# ONLY these serials. A pet you brought with you is never touched, even if
# you hold a deed for its species.
_our_tames = {}          # serial -> {"species": name, "tries": int}

# Deed attempts per stray before it is reported and left alone.
STRAY_MAX_TRIES = 3


def is_our_pet(serial):
    """Is this creature our pet now? Player.Pets first, then the tooltip."""
    try:
        for pet in list(Player.Pets or []):
            if int(pet.Serial) == int(serial):
                return True
    except Exception:
        pass
    mob = Mobiles.FindBySerial(serial)
    if mob is None:
        return False
    # ServUO adds "(tame)" to a controlled creature's name properties. Only
    # trusted for creatures WE tried to tame - see _our_tames.
    return "(tame)" in mobile_tooltip(mob)


def remember_tame(serial, species_name):
    _our_tames.setdefault(int(serial), {"species": species_name, "tries": 0})


def sweep_strays():
    """Deed every pet we tamed that is still following. How many were deeded."""
    deeded = 0
    for serial, rec in list(_our_tames.items()):
        hear_commands()         # pets do not recall with you - hear, finish
        mob = Mobiles.FindBySerial(serial)
        if mob is None:
            # Gone: deeded, died, or out of sight. If it was ours and is out
            # of sight it is lost to this spot anyway.
            del _our_tames[serial]
            continue
        if rec["tries"] >= STRAY_MAX_TRIES:
            continue                # reported already; no tooltip churn
        if not is_our_pet(serial):
            continue
        if rec["species"] not in _active:
            rescan("stray %s" % rec["species"])
            if rec["species"] not in _active:
                continue            # no deed left for it - it stays a pet
        rec["tries"] += 1
        log("%s is following you but is NOT in its deed - adding it now "
            "(try %d/%d)." % (rec["species"], rec["tries"], STRAY_MAX_TRIES),
            HUE_WARN)
        if Player.DistanceTo(mob) > 2:
            approach(serial, 1, 2)
        if add_to_deed(rec["species"], serial):
            del _our_tames[serial]
            deeded += 1
        elif rec["tries"] >= STRAY_MAX_TRIES:
            log("Could not get %s into its deed after %d tries. It is still "
                "following you - deed it by hand." % (rec["species"],
                                                       STRAY_MAX_TRIES),
                HUE_BAD)
    return deeded


# =============================================================================
# ONE SPOT
# =============================================================================

def work_spot(rune_name):
    """Clear and tame at the spot we are standing on. What ended it:

        "quiet"     nothing to tame or kill for SPOT_IDLE_MS - move on
        "timeout"   SPOT_MAX_MS used up
        "fled"      health dropped, escaped - move on
        "nodeeds"   every deed is full
        "dead" / "abort"   stop the run
    """
    _hostile_verdict.clear()
    forget_threats()
    forget_unsightable()
    forget_houses()
    deadline = time.time() + SPOT_MAX_MS / 1000.0
    quiet_since = time.time()
    tamed = 0
    killed = 0

    while time.time() < deadline:
        if Player.IsGhost:
            return "dead"

        if take_skip():
            log("%s: skipped by hand - %d tamed, %d killed here."
                % (rune_name, tamed, killed), HUE_GOOD)
            sweep_strays()      # pets do not come with us
            return "skipped"
        if too_hurt():
            if _our_tames:
                log("Leaving with %d tamed pet(s) not yet deeded - they stay "
                    "here." % len(_our_tames), HUE_WARN)
            escape_and_recover()
            return "fled"

        if (time.time() - _last_scan) * 1000.0 >= DEED_RESCAN_MS:
            rescan("periodic")
        if not _active:
            return "nodeeds"

        # KILL FIRST. Taming is a long time standing still, and whatever is
        # hostile here gets that time to walk up on you.
        outcome = clear_hostiles()
        if outcome is not None:
            if outcome == "escape":
                escape_and_recover()
                return "fled"
            if outcome == "dead":
                killed += 1
            quiet_since = time.time()
            continue

        # A pet we tamed that never made it into its deed goes in now.
        if _our_tames and sweep_strays():
            rescan("stray deeded")
            quiet_since = time.time()
            continue

        if Player.Followers >= Player.FollowersMax:
            log("Follower slots are full (%d/%d) - nothing can be tamed. "
                "Stable or release a pet." % (Player.Followers,
                                              Player.FollowersMax), HUE_BAD)
            return "abort"

        species = None
        serial = None
        for mob in find_candidates():
            # identify() is a tooltip read per candidate and there can be a
            # screenful. Breaking out leaves species as None, which drops to
            # the idle branch below and straight back to take_skip() at the
            # top of this loop - which is the one place that knows what
            # leaving the rune means.
            if hear_commands():
                break
            species = identify(mob)
            if species is not None:
                serial = mob.Serial
                break
            # Not something we hold a deed for, or not identifiable. Ignored -
            # UNLESS it is on the kill list: the kill scan respects the
            # ignore list too, so ignoring a hostile still out of KILL_RANGE
            # here would mean it is never fought when it walks up.
            if hostile_verdict(mob) is None:
                Misc.IgnoreObject(mob.Serial)

        if species is None:
            if (time.time() - quiet_since) * 1000.0 >= SPOT_IDLE_MS:
                log("%s: quiet - %d tamed, %d killed here."
                    % (rune_name, tamed, killed), HUE_INFO)
                # Last look before recalling: pets do not come with you.
                sweep_strays()
                return "quiet"
            Misc.Pause(IDLE_PAUSE)
            continue

        label = species["name"]

        # Said while the last one was being walked at, identified or fought.
        # Without this the word is carried into the NEXT creature and writes
        # off the wrong one - or, if nothing consumes it, is lost entirely.
        if take_ignore():
            log("IGNORE heard - writing %s off for this run without "
                "starting on it." % label, HUE_GOOD)
            Misc.IgnoreObject(serial)
            drop_never_attempted(serial, label)
            Misc.Pause(500)
            continue

        log("Found %s at %d tiles." % (label, Player.DistanceTo(mob)))
        watch("working %s" % label, mob)
        remember_tame(serial, label)
        tried = [False]
        result = tame(serial, label, tried)
        quiet_since = time.time()

        # Whatever tame() concluded, if the creature is our pet now the tame
        # went through - its message was missed somewhere - and it is
        # handled as the success it is. Anything else is dropped from the
        # stray list, so sweep_strays never re-reads it.
        if result in ("skip", "unreachable", "stuck", "exhausted", "lost",
                      "noattempt", "ignored"):
            if Mobiles.FindBySerial(serial) is not None and is_our_pet(serial):
                log("%s turned out to be tamed after all." % label, HUE_GOOD)
                result = "success"
            else:
                _our_tames.pop(int(serial), None)

        if result == "success":
            if add_to_deed(label, serial):
                _our_tames.pop(int(serial), None)
            # If it did not take, it stays in _our_tames and sweep_strays
            # tries again before the spot is left.
            tamed += 1
            Misc.IgnoreObject(serial)
            rescan("after tame")
        elif result == "flee":
            escape_and_recover()
            return "fled"
        elif result == "abort":
            return "abort"
        elif result in ("skip", "unreachable", "stuck", "exhausted",
                        "noattempt", "ignored"):
            gone = Mobiles.FindBySerial(serial)
            log("Giving up on %s (%s)." % (label, result), HUE_WARN)
            if gone is not None:
                watch("gave up on %s - %s" % (label, result), gone)
            else:
                watch("gave up on %s - %s (gone from the list)"
                      % (label, result))
            Misc.IgnoreObject(serial)
            # Never cast at = never will be, from here. Razor's ignore list is
            # wiped at the top of every lap, so without this the same
            # house-bound animals are walked at again every single lap.
            #
            # "ignored" is written off whether or not a tame went at it: you
            # looked at it and said no, which the next lap must not overrule.
            #
            # "stuck" likewise: the character never went anywhere trying
            # to reach it, and next lap it would stand in the same place
            # for the same thirty seconds.
            #
            # "SKIP" IS WRITTEN OFF TOO, by your rule of 2026-11-01:
            #
            #     skip   > ignore current creature > move on
            #     ignore > ignore current creature if there is one > move on
            #
            # This file used to argue the opposite - that the rune is being
            # left, not the animal, so a skip should cost nothing. That was
            # wrong in practice: the word gets said BECAUSE the creature in
            # hand is going nowhere, and sparing it meant the next lap
            # walked at the same one again. The two words now differ only
            # in scope - skip leaves the rune as well.
            if result in ("ignored", "stuck", "skip") or not tried[0]:
                drop_never_attempted(serial, label)
        Misc.Pause(500)

    log("%s: %d minute(s) up - %d tamed, %d killed here."
        % (rune_name, SPOT_MAX_MS / 60000, tamed, killed), HUE_INFO)
    sweep_strays()
    return "timeout"


# =============================================================================
# MAIN
# =============================================================================

def preflight():
    log("FillTameDeeds v%s" % SCRIPT_VERSION, HUE_GOOD)

    if not build_species():
        log("No species available - check ONLY_ANIMALS / NEVER_ANIMALS.", HUE_BAD)
        return False
    hostile = build_hostiles()
    log("Kill list: %d hostile names, %d hostile bodies. %s under %d hits, "
        "%s at or over it%s."
        % (hostile, len(HOSTILE_BODIES), SPELL_SMALL, SPELL_BIG_HITS,
           SPELL_BIG, " or unknown" if SPELL_UNKNOWN_IS_BIG else ""),
        HUE_GOOD if KILL_ENABLED else HUE_WARN)
    if not KILL_ENABLED:
        log("  KILL_ENABLED is False - nothing will be attacked except in "
            "self-defence.", HUE_WARN)

    if Player.Backpack is None:
        log("No backpack found.", HUE_BAD)
        return False

    magery = Player.GetSkillValue("Magery")
    if magery < 60:
        log("  Magery is %.1f - Energy Bolt will fizzle a lot below about 70."
            % magery, HUE_WARN)

    if PEACE_ENABLED and PEACE_WHEN != "never":
        instrument = find_instrument()
        if instrument is None:
            log("Peacemaking is ON but there is NO INSTRUMENT in your pack. "
                "The skill fails silently without one - carry a lute, drums "
                "or a harp, or set PEACE_ENABLED = False.", HUE_BAD)
        else:
            log("Peacemaking: on (%s), playing 0x%04X"
                % (PEACE_WHEN, int(instrument.ItemID)), HUE_GOOD)
    else:
        log("Peacemaking: off")

    if ESCAPE_ENABLED:
        log("Escape below %d%% health through %r."
            % (ESCAPE_HITS_PCT, ESCAPE_COMMAND))

    for zone in NO_RECALL_ZONES:
        nx, ny = zone["near"]
        wx, wy = zone["walk_to"]
        if max(abs(wx - nx), abs(wy - ny)) <= int(zone.get("radius", 10)):
            log("NO_RECALL_ZONES %r: walk_to %d,%d is INSIDE its own radius "
                "%d - the walk-out would never count as out. Lower the "
                "radius or move walk_to." % (zone.get("label", "?"), wx, wy,
                                             zone.get("radius", 10)), HUE_BAD)
    if NO_RECALL_ZONES:
        log("No-recall zones: %s" % ", ".join(z.get("label", "?")
                                              for z in NO_RECALL_ZONES))

    if Player.WarMode:
        log("Dropping war mode.", HUE_WARN)
        Player.SetWarMode(False)

    log("Reading taming order deeds from your pack...", HUE_INFO)
    if rescan("startup") == 0:
        log("Found no unfilled taming order deeds - nothing to do. If you are "
            "holding deeds, DEED_NAME_HINTS is probably wrong; run "
            "Scripts/diag_deeds.py.", HUE_BAD)
        return False
    log("Taming: %s" % ", ".join(sorted(_active)), HUE_GOOD)

    if not go_to_spot_folder():
        return False
    runes = collect_runes()
    if not runes:
        log("No runes in %s." % " / ".join(RUNEBOOK_FOLDER), HUE_BAD)
        return False
    log("%d spot(s) in %s: %s"
        % (len(runes), " / ".join(RUNEBOOK_FOLDER),
           ", ".join(r[2] for r in runes[:6])
           + (" ..." if len(runes) > 6 else "")), HUE_GOOD)
    return True


def one_lap(lap):
    """Visit every spot once. "continue", or why the run should stop."""
    log("--- lap %d ---" % lap, HUE_GOOD)
    # A fresh look at every spot. What was unreachable or out-fought last lap
    # may not be this time. This resets Razor's whole ignore list.
    #
    # It does NOT clear _never_attempted. A creature we were never able to
    # cast at is behind a wall, and a wall is still there next lap - which is
    # the whole reason that memory is kept apart from this one.
    if lap > 1:
        Misc.ClearIgnore()
    if not go_to_spot_folder():
        return "nobook"
    runes = collect_runes()
    if not runes:
        log("No runes in %s this lap." % " / ".join(RUNEBOOK_FOLDER), HUE_BAD)
        return "nobook"

    for page, button, name, coord in runes:
        hear_commands()
        if Player.IsGhost:
            return "dead"
        log("recalling to %s" % name)
        if not recall_to(page, button, name, coord):
            continue
        result = work_spot(name)
        if result in ("dead", "abort", "nodeeds"):
            return result
    return "continue"


def main():
    if not preflight():
        return
    # Cursors start at NOW, so nothing said before the run counts as
    # a command, and nothing written off in a previous run carries in.
    prime_ignore_listener()
    prime_skip_listener()
    # A window left over from a previous run would sit there looking
    # current. Start it empty.
    close_watch()
    del _watch_rows[:]
    _watch_last[0] = ""
    forget_never_attempted()
    forget_cashed()
    # Anything already full when the run starts, before a single lap.
    cash_full_deeds()
    try:
        lap = 0
        while True:
            lap += 1
            if MAX_LAPS and lap > MAX_LAPS:
                log("%d lap(s) done, which is MAX_LAPS." % (lap - 1), HUE_GOOD)
                break
            result = one_lap(lap)
            if result == "nodeeds":
                log("Every deed is full - done.", HUE_GOOD)
                break
            if result == "dead":
                log("You are dead. Stopping.", HUE_BAD)
                break
            if result in ("abort", "nobook"):
                log("Stopping.", HUE_BAD)
                break
            log("Lap %d done. Waiting %ds for the spawn."
                % (lap, LAP_PAUSE_MS / 1000))
            sleep_ms(LAP_PAUSE_MS)
    finally:
        # However this ends - the Stop button, an exception, the player dying -
        # do not walk away holding a target cursor.
        try:
            Target.Cancel()
            Target.ClearQueue()
            Target.ClearLastandQueue()
        except Exception:
            pass
        log("Stopped. Target cursor released.", HUE_INFO)
        # The window is deliberately LEFT ON SCREEN. However this ended -
        # the Stop button most of all - the last thing it had hold of is
        # what is worth reading, and closing it takes that away at exactly
        # the moment it is wanted. Right-click it to dismiss it.
        watch("stopped - the line above is what it had hold of")


main()
