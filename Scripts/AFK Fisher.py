###################################################
#          Eclipse Fishing Tourney Fisher         #
#                    By: Hand                     #
#                                                 #
#                  AFK Fisher                     #
###################################################

##################################
# • Runs for 46 minutes          #
# • Returns you to you homerune  #
# • Activates TourneyWait script #
##################################

# CHANGES FROM THE ORIGINAL - there are only three, all in storeFish():
#
#   1. Treasure Hunter's Storage added, for fishing nets and treasure maps.
#      Inspected 2026-08-22: ItemID 0xA321, hue 0x0000, Blessed, 1 stone,
#      sitting in a bag in the pack.
#
#   2. The key is answered by the NAME of its menu entry rather than by
#      position. The original sent ContextReply(storage, 2) - whatever happens
#      to be third on that menu. That is fine for the haul key, which you have
#      tested, but the Treasure Hunter's Storage menu has never been read, so
#      guessing that its third entry is the right one is a coin flip on a menu
#      that may also carry Empty or Destroy. It falls back to index 2 if it
#      cannot find a name it recognises, so the haul key behaves exactly as it
#      did before. The menu is printed the first time each key is used - if the
#      entry is worded differently on your shard, add it to FILL_ENTRIES.
#
#   3. One click per key instead of one per item. "Refill from stock" empties
#      the pack of everything that key accepts in a single action, so the
#      original's loop over every fish sent the same deposit N times.
#
# Everything else - the cast, the boat, the fight, the junk sweep, the timer,
# the journal handling - is untouched.

from System.Collections.Generic import List
from System import Byte, Int32 as int
import re
import time

# ---------------------------------------------------------------------------
# THE SERIALS BELOW ARE ZEROED ON PURPOSE.
#
# This repo is public, so the published copy carries nobody's live serials.
# Fill in your own with Razor's Enhanced Item Inspector - single-click the
# item and read the "Serial" line. The script says at startup which ones are
# still unset.
#
# Graphics (ItemID) and hues are NOT zeroed: those are shard data, the same for
# everyone, and they are what make this usable without inspecting every item.
# ---------------------------------------------------------------------------
delay = 1000
player = 0                #YOUR character serial - Item Inspector, or
                          #  Razor's Player tab. Nothing casts until set.
# homerune = 0            #Enter home rune/runebook
storage = 0               #Fisherman's Haul or Master Key - takes the fish
treasure = 0              #Treasure Hunter's Storage - nets and maps.
                          #  Its graphic is 0xA321 if you need to find it.

# ONE KEY OR TWO.
#
# A MASTER KEY takes everything in a single press, so asking it a second time
# for the nets and maps is a wasted context menu and a wasted second on every
# single trip. Set this True when the key in `storage` is one.
#
# False is the two-key setup this started as: the Fisherman's Haul takes the
# fish, and the Treasure Hunter's Storage takes the nets and maps, which needs
# both presses.
#
# You do NOT have to set it if both serials above are the same key - that is
# detected on its own, because pressing one container twice cannot do anything
# the first press did not. The flag is for a master key whose serial you have
# only put in `storage`.
masterKey = False
fish = [0x09CC,0x4306,0x4303,0x4307,0x44C5,0x44C6,0x44C3]
lootBag = 0               # the bag the [grab loot lands in. Bottles are
                          #   opened INSIDE it, so they never have to be
                          #   moved out first.
                          #
                          #   SET THIS IF YOU CARRY TWO BAGS ON THE SAME
                          #   GRAPHIC, and you probably do. Reported
                          #   2026-11-15: "i see it opening the other loot
                          #   bag with my master key in it" - the graphic and
                          #   hue did not tell them apart, so the fallback
                          #   was a coin flip and it came up wrong. Bottles
                          #   in the real bag were never opened at all.
                          #
                          #   At 0 the graphic and hue below are used, and
                          #   finding MORE THAN ONE is refused rather than
                          #   guessed - it says the serials it found so one
                          #   can be pasted in here.
                          #
                          #   Inspected 2026-11-15: "a loot bag", ItemID
                          #   0x0E76, hue 0x04F2, in the backpack,
                          #   Contents: 0/125 Items. Its serial is in
                          #   your live copy and nowhere else - this
                          #   file ships none, comments included.
LOOT_BAG_ID = 0x0E76
LOOT_BAG_HUE = 0x04F2
chef = 0                  # the Chef's key, which takes the ordinary fish
                          #   steaks. 0 if you do not have one - the steaks
                          #   then go to whichever other key will take them,
                          #   and the Keepsakes key does take Fishsteak and
                          #   Raw Fishsteak.
trash = 0                 # your trash bag. 0 disables binning entirely.
# 0x44C4 - the great barracuda - USED TO BE ON THIS LIST and is not any more.
# It is cut now (see `cuttable`) and whatever the key will not take of what it
# leaves goes in the bin by the rule below, so leaving it here as well meant
# checkPack() dragging it off whole before the dagger ever got to it.
junk = [0x1711,0x170B,0x0DD6,0x44C3,0x170D]

# ---------------------------------------------------------------------------
# CUTTING UP THE BIG FISH
#
# Inspected 2026-08-22:
#
#   dagger        ItemID 0x0F52, in the backpack. Durability 34/34 - it
#                 wears out, so the graphic is the fallback for the
#                 replacement.
#   a big fish    ItemID 0x09CC, hue 0x0847 ON THE GROUND but
#                 hue 0x058C in the pack - the colour varies, the name does
#                 not. Container None, Ground YES, 155 stones. It lands at
#                 your feet, not in the pack, which is why the haul key never
#                 sees one.
#   blue marlin   ItemID 0x4305, hue 0x0000, IN THE BACKPACK (Ground No),
#                 154 stones.
#   raw fish steak  ItemID 0x097A. What the cutting leaves behind.
#
# 0x09CC is already in `fish` above, but that list only ever described things
# IN THE PACK. A big fish on the ground is a different problem and needs a
# different search - see cutFish().
# ---------------------------------------------------------------------------
dagger = 0                # your dagger. Optional - daggerID below finds
                          #   one in your pack if this is 0, or if the
                          #   blade breaks and gets replaced.
daggerID = 0x0F52
# "raw fish steak". CONFIRMED IN GAME 2026-08-22: the Fisherman's Haul accepts
# these, so storeFish() puts them away with everything else and they need no
# handling of their own. Do not "fix" this by routing them somewhere.
steak = 0x097A

# Everything the dagger is allowed to cut. ADD NEW FISH HERE - it is the only
# place that needs changing.
#
#   names    THE THING THAT DECIDES. Matched inside the item's name, lower
#            case. A fish whose name will not load is NOT cut - see nameOf().
#   id       Graphic. A cheap pre-filter for the search, never the authority.
#   hue      -1 for any, which is the right answer for almost everything.
#   where    "ground" | "pack" | "both". A big fish lands at your feet and a
#            blue marlin goes into the pack, and a backpack search can no more
#            see the one than a world search can see the other.
#
# WHY NAMES AND NOT HUES. This first shipped keyed on hue, because the big fish
# that was inspected on the ground was 0x0847. The ones in the pack turned out
# to be 0x058C - same graphic, different colour - so they were skipped and it
# looked like the pack was not being searched at all. Two hues on one graphic
# means the hue is a VARIETY marker, not a big-versus-ordinary marker, and
# chasing it would mean adding a new number every time a new colour turns up.
#
# The name does not drift: "a big fish" is a big fish whatever colour it is,
# and an ordinary fish is not called that. Same lesson as the creature bodies
# in CLAUDE.md - the cheap numeric key finds candidates, the NAME decides.
# EVERY FISH IS CUT except the ones named here.
#
# "would be easier to cut all fish except bone fish, then attempt to store,
# anything remaining would be thrown away as far as fish or fish steaks."
#
# That is the whole rule, and it replaced a list of four fish that had to be
# kept up to date by hand. What counts as a fish is every graphic in `fish`
# plus every graphic in cutGraphics() below; the dagger is pointed at all of
# them and the server refuses the ones that cannot be cut, which costs a
# target cursor and nothing else.
#
# KEEPWHOLE IS SPARED THE BIN TOO, not just the knife. These are excepted
# because they are worth keeping - if the key does not happen to take one,
# "anything remaining" would delete the very thing the exception exists to
# protect.
#
# Matched inside the lower-cased name, so "a bone fish" and "3 Bone Fish"
# both count. Anything that will not give its name is left alone either way.
# NOTE that this is now belt and braces rather than the main defence. The
# keys are offered everything BEFORE anything is cut - see storeFish() - so a
# fish a quest wants is already in the key by the time the dagger comes out,
# whether or not it is named here. This list is for a fish you want kept whole
# that NO key will take.
keepWhole = ["bone fish"]

# Graphics the dagger is pointed at. Everything the key stores, everything
# that has ever needed cutting, and nothing else - the steak is excluded
# because cutting a steak is not a thing.
#
# Inspected 2026-11-15, the two that prompted all this:
#     2 great barracuda   ItemID 0x44C4   hue 0x0A13
#     2 black marlin      ItemID 0x4305   hue 0x09C4   (0x4305 is also the
#                                                       BLUE marlin's)
# and from 2026-08-22:
#     a big fish          ItemID 0x09CC   on the ground
#     blue marlin         ItemID 0x4305   in the pack
CUTTABLE_IDS = [0x09CC, 0x4305, 0x44C4]

# Do not re-open a container again within this long.
#
# WHY THIS EXISTS: "bags get closed by the script". Re-opening the backpack is
# how a stale Contains snapshot is defeated - see refreshPack() - and the
# client drops the child container windows every time the parent is re-opened,
# so a bag you had open is shut. openBottles() alone reaches refreshPack()
# four times per bottle, counting before and after.
#
# This does not weaken the protection for anything that happens more than
# this far apart, which is everything the run loop does. It collapses the
# repeats WITHIN one burst of work, where the snapshot cannot have gone stale
# anyway because nothing else has happened.
#
# 0 turns it off and goes back to re-opening on every single look.
CONTAINER_REFRESH_MS = 2000

CUT_RANGE = 3           # tiles - how far to look for fish and steaks
CUT_TIMEOUT = 3000      # ms to wait for the dagger's target cursor
CUT_SETTLE = 400        # ms between cursor and target. REQUIRED on this shard
CUT_PAUSE = 800         # ms after a cut, for the steaks to appear
GRAB_PAUSE = 700        # ms between pickups - the drag rate limit
MAX_CUTS = 12           # ceiling per pass, so a fish that will not cut cannot
                        # spin the script forever

# ---------------------------------------------------------------------------
# WHAT THE KEY WOULD NOT TAKE
#
# "any fish or fish steaks that do not go into the key, will be trashed."
#
# THE KEY DECIDES, which is why nothing here is matched by name. It takes what
# is worth keeping - raw fish steak included, confirmed in game 2026-08-22 -
# so a fish or a steak still in the pack after it has been pressed is one it
# refused. That covers the great barracuda steak dumped on 2026-11-15
# (ItemID 0x097A, hue 0x0A13: THE SAME GRAPHIC as the good ones, which is
# exactly why neither a name nor a graphic was the right thing to key on), and
# it covers whatever junk fish turns up next without anyone inspecting it.
#
# WHAT IS LOOKED AT: every graphic in `fish`, the `steak`, and every graphic
# in `cuttable` - all of it worked out at runtime, so adding a fish anywhere
# above is enough and there is no second list to keep in step.
#
# WHAT IS NEVER BINNED: anything `cuttable` still wants. The key is never
# offered a big fish, so "it did not take it" is true of every one of them.
binRefusedEnabled = True

# Time for the server to actually move things into the key before the pack is
# counted. Too short and a slow move reads as a refusal - which is the one way
# this rule can destroy something worth keeping.
STEAK_SETTLE_MS = 1200

# WHAT REPLACED THE SECOND PRESS: a thing has to survive TWO trips' presses
# before it is binned.
#
# The old version pressed the key again when something was left, to tell "the
# key was slow" from "the key does not want it". That cost a press - and the
# shard rate-limits them: "You must wait 1.9 more seconds before you can fill
# all keys."
#
# Across two trips, minutes apart, a slow move cannot look like a refusal. So
# nothing is binned on its first trip; the steaks the cutting makes sit in the
# pack, next trip's single press takes the ones worth keeping, and only what
# is STILL there afterwards goes in the bag.
#
# Remembered by serial, which is why a growing pile of junk steaks does not
# get a fresh reprieve every time another is added to it: a stack that merges
# into an existing one keeps that stack's serial.
_offered_before = [set()]



# ---------------------------------------------------------------------------
# THE 45-MINUTE MIB RUN
#
# Fish for MIB_CYCLE_MINUTES, then stop and deal with the Messages in a
# Bottle that have piled up, then go back to fishing. Repeats for as long as
# the script runs.
#
# Each cycle, in this order and for these reasons:
#
#   1. Store the catch. The opener needs room in the pack for what comes out
#      of the bottles, and the pack is at its fullest right now.
#   2. Run the Organizer agent, which moves the looted bottles into the main
#      backpack. The opener only looks at the top level of the pack -
#      SEARCH_BAGS is off in it, deliberately - so a bottle still sitting in
#      a loot bag is invisible to it.
#   3. Hand over to the MIB opener and WAIT for it to finish.
#
# THE WAIT MATTERS. Misc.ScriptRun starts the other script ALONGSIDE this
# one, and both of them drive the target cursor and the backpack. Fishing
# through a bottle-opening run would have the two answering each other's
# target prompts.
# ---------------------------------------------------------------------------
mibCycleEnabled = True

# Minutes of fishing between MIB runs. The clock starts when the script does,
# so the first run is 45 minutes in, not immediately.
MIB_CYCLE_MINUTES = 45

# OPENING THE BOTTLES AS THEY ARE FISHED UP
#
# A Message in a Bottle is opened between casts, a few at a time, instead of a
# hundred of them at once every 45 minutes.
#
# THIS IS WHAT THE 2026-11-15 RUN TAUGHT. It opened NONE of 109 bottles: a
# hundred UseItems back to back landed in the server's action cooldown - "You
# must wait to perform another action" - on top of a hundred organizer drags
# that had not finished arriving. The count did not move, and the opener
# concluded, correctly by its own rules, that a bottle would not open.
#
# One or two per cast cannot do that. The fishing paces it - eight and a half
# seconds a cast, longer than any cooldown - and it costs nothing on a cast
# with no bottle in the pack.
openBottlesEnabled = True

# Bottles to open per cast. 1 is the safe pace; 2 drains a backlog faster and
# is still nowhere near the cooldown.
MIB_PER_CAST = 1

# After using one, for the SOS to land and the count to move.
MIB_OPEN_PAUSE_MS = 1200

# What a bottle leaves behind. Confirmed in game 2026-10-12 and recorded in
# MIBOpener.py: "a waterstained SOS", ItemID 0x14EE, 1 stone. There is also an
# Ancient SOS whose graphic nobody has inspected.
#
# Nothing is done with them here beyond letting storeFish() offer them to the
# keys with everything else - which is better than the batch ever was, because
# they are banked as they come rather than a hundred at a time.
SOS_GRAPHIC = 0x14EE

# The standalone opener, BY THE NAME RAZOR'S SCRIPTING TAB LISTS IT BY.
#
# EMPTY ON PURPOSE. The per-cast opener above does this job now, and the
# hand-over is the thing that failed: Misc.ScriptRun starts the other script
# ALONGSIDE this one, both drive the backpack, and the batch it ran is exactly
# what the cooldown refused. Put "newmibopener.py" back here to turn it on.
MIB_SCRIPT = ""

# The Razor Organizer agent that moves looted bottles into the main backpack,
# by the name it has in the Agents tab. "" skips this step.
ORGANIZER_AGENT = "mib 2 backpack"

# How long to let the organizer run before going on without it.
ORGANIZER_TIMEOUT_MS = 60000

# The Message in a Bottle. 0x099F on this shard, and the journal says so
# itself: "109 bottle(s) found (graphic 0x099F, backpack only)".
#
# This is here so the wait below can COUNT them. Organizer.Status() going
# False only means the agent's queue is empty; the server is still moving
# things, and the live run of 2026-11-15 proves it - the opener counted 109
# bottles and gave up with 111 left.
MIB_GRAPHIC = 0x099F

# How often to re-count the bottles while waiting for the moving to stop.
ORGANIZER_POLL_MS = 700

# Identical counts in a row before the moving is believed to have finished.
#
# One is not enough: the drags arrive in bursts and two reads can land in the
# same gap. Three is cheap - it costs about two seconds on a quiet pack.
ORGANIZER_STEADY_READS = 3

# Give up watching the count after this long and hand over anyway.
ORGANIZER_SETTLE_TIMEOUT_MS = 60000

# Sat out AFTER the count goes steady, before the opener is started.
#
# "You must wait to perform another action." A hundred drags leave the
# server's action cooldown running, and the opener's first UseItem lands in
# it - which is exactly how a bottle "would not open" and the whole run gave
# up in four seconds.
MIB_COOLDOWN_MS = 3000

# How long to wait after starting the opener before asking whether it is
# running. Too short and a slow start reads as a failure.
MIB_START_WAIT_MS = 2000

# How long to let the opener run before giving up on it and fishing again.
#
# Generous on purpose: a pack full of bottles takes a while, and the failure
# mode of being too SHORT is both scripts driving the target cursor at once.
MIB_RUN_TIMEOUT_MS = 600000

# How often to ask whether it has finished.
MIB_POLL_MS = 2000

# ---------------------------------------------------------------------------
# LOOTING THE CORPSES  -  the shard's own [grab command
#
# A sea serpent killed off the boat leaves a corpse at your feet, and until now
# it just sat there while the boat sailed away from it.
#
# [grab is a SHARD COMMAND, not a spell and not a Razor feature: it is said in
# chat and the server picks up whatever you have configured in game. That also
# means this script cannot know what it took - only that the corpse went away.
#
# The corpse is the same one COVFarm.py loots, inspected with Razor's Enhanced
# Item Inspector and recorded there:
#
#     Name:   a slasher of veils corpse
#     ItemID: 0x2006      Corpse: Yes      Ground: Yes
#     Amount: 741         <- the creature's BODY value, not a quantity
#
# 0x2006 is the corpse graphic for every creature; what died is in the Amount.
# ---------------------------------------------------------------------------
grabCorpsesEnabled = True

# What to say. Change it if your shard words its grab command differently.
GRAB_COMMAND = "[grab"

# HOW FAR TO LOOK, in tiles.
#
# Five, because that is the reach you gave for the command. Worth knowing:
# COVFarm.py's own note puts it at "about 2.5 tiles on this shard", which was
# an estimate from watching it work rather than anything the server said.
#
# Searching further than the command reaches is the SAFE direction to be
# wrong: the worst case is one wasted line of speech and the corpse is dropped
# after GRAB_TRIES. Searching less far than it reaches would silently leave
# loot behind, which is the failure you would never see.
GRAB_RANGE = 5

# Corpse graphics. 0x2006 is every creature's; the list is here so a shard
# with something else can have it added rather than edited in.
GRAB_CORPSE_IDS = [0x2006]

# Hue of what your character says. 37 is what the boat commands already use.
GRAB_SAY_HUE = 37

# How long to wait after saying it before looking to see whether the corpse
# went away. The server has to move the items and the client has to be told.
GRAB_RESULT_MS = 1500

# Times to say it for the same corpse before giving up on it.
#
# A corpse that does NOT disappear is not necessarily a failure - it means
# something still in it is not on your grab list, which is completely normal.
# So a corpse that survives this many tries is put on Razor's ignore list and
# never looked at again this run, which is what stops the script saying [grab
# on every single cast for the rest of the night.
GRAB_TRIES = 2

# Corpses to deal with in one pass, so a beach full of them cannot stall the
# fishing.
GRAB_MAX_PER_PASS = 6


# Menu entries that push the pack into a storage key, tried in this order.
# Add yours here if your shard words it differently - the menu is printed the
# first time each key is used so you can read the exact wording.
FILL_ENTRIES = ["Refill from stock", "Fill from backpack", "Refill From Stock"]

# Never answered, however well it matches. These sit on the same menus and
# they do not put things away.
NEVER_ENTRIES = ["empty", "destroy", "delete", "release", "rename", "dye"]

# Entry the original always used, kept as the fallback so the haul key keeps
# behaving exactly as it has been.
FALLBACK_INDEX = 2

# ---------------------------------------------------------------------------
# THE SHARD'S FILL COOLDOWN
#
#     System: You must wait 1.9 more seconds before you can fill all keys.
#
# Caught in the journal 2026-11-15. The fill is rate-limited, and the message
# says ALL KEYS - one timer shared across every key, not one per key. So this
# is a single clock, not a clock each; gating per key would let the second
# press of a two-key setup walk straight into the refusal.
#
# It matters more now than it used to, because a trip presses three times:
# once before the cutting, once after it for the steaks, and once more inside
# binRefused() when something is left over.
#
# A REFUSED FILL IS NOT AN ERROR. The click goes out, the menu behaves, and
# the stock simply does not move - so nothing notices unless it is waited for.
# resource_order_runner.py carries the full version of this for the same
# reason.
#
# 2000 is what the message implies. 0 turns the gate off.
#
# IT IS ONLY THE OPENING GUESS. When the server refuses anyway it says how
# long it wants, to a tenth of a second, and that number is used instead -
# see FILL_WAIT_RE. This one just keeps the refusal from being provoked.
KEY_FILL_COOLDOWN_MS = 2000

# "You must wait 1.9 more seconds before you can fill all keys."
#
# THE SERVER KNOWS AND WILL TELL YOU. Read out of the journal after the
# press, so a shard that retunes the rate needs no edit here, and a refusal
# costs exactly the wait rather than a guess at it.
FILL_WAIT_RE = re.compile(r"You must wait ([\d.]+) more seconds?", re.I)

# Added to whatever the server asks for, so the retry lands after the gate
# rather than on it.
FILL_WAIT_PAD_MS = 250

# Presses for ONE fill before giving up on it. A refusal is not an error -
# the click goes out, the menu behaves, and nothing moves - so this is the
# only thing that turns one into a result.
FILL_TRIES = 2

_menu_shown = []

#######################
#  Functions portion  #
#######################

# Uses equipped fishing pole and casts 3 tiles from the direction you are facing
def useFishing():
    Items.UseItem(Player.GetItemOnLayer('RightHand'))
    Misc.Pause(400)
    Target.WaitForTarget( 2000, True )
    Target.TargetExecuteRelative(player,3)
    Misc.Pause(8500)
    Target.Cancel()

# Moves boat 8 tiles forward after fish are not biting
def moveBoat():
    for i in range(8):
        Player.ChatSay(37, "Forward one")
        Misc.Pause(500)

# When a key was last filled. ONE clock for every key - the server says "all
# keys", not "this key".
_last_fill = [0.0]


# Waits out whatever is left of the fill cooldown. Returns what it waited.
def fillGate():
    if not KEY_FILL_COOLDOWN_MS or not _last_fill[0]:
        return 0
    since = (time.time() - _last_fill[0]) * 1000.0
    left = KEY_FILL_COOLDOWN_MS - since
    if left <= 0:
        return 0
    Misc.Pause(int(left))
    return int(left)


# The newest journal stamp, taken BEFORE an action so the lines that action
# produces can be told from the ones already there.
#
# NOT A CONSUMING READ. Journal.GetJournalEntry(stamp) hands back the lines
# after `stamp` and leaves them where they are, so this needs no cursor of
# its own and cannot steal a line from anything else reading the journal.
# Omni_Panning.py's pattern, and it is better than a cursor for exactly this:
# "did the thing I just did get refused?" is a local question.
def newestJournalStamp():
    try:
        stamps = [getattr(e, "Timestamp", None)
                  for e in (Journal.GetJournalEntry(None) or [])]
        stamps = [s for s in stamps if s is not None]
        return max(stamps) if stamps else 0.0
    except Exception:
        return 0.0


def journalTextsAfter(stamp):
    out = []
    try:
        for e in (Journal.GetJournalEntry(stamp) or []):
            if (getattr(e, "Timestamp", 0.0) or 0.0) > stamp:
                out.append((getattr(e, "Text", "") or "").strip())
    except Exception:
        pass
    return out


# Seconds the server asked us to wait, or None when it did not refuse.
#
# NONE IS THE SUCCESS SIGNAL. Nothing has to be counted: the server says when
# it refused a fill, and silence means it took it.
def refusedWait(stamp):
    for text in journalTextsAfter(stamp):
        found = FILL_WAIT_RE.search(text or "")
        if found:
            try:
                return float(found.group(1))
            except Exception:
                return 0.0
    return None


# Answers a key's menu entry, waiting out the cooldown first and again for
# exactly as long as the server asks if it refuses anyway.
#
# `which` is whatever Misc.ContextReply takes - the entry's name, or its
# index for the fallback.
def fillReply(serial, which):
    for attempt in range(1, max(1, FILL_TRIES) + 1):
        fillGate()
        stamp = newestJournalStamp()
        Misc.ContextReply(serial, which)
        _last_fill[0] = time.time()
        Misc.Pause(600)

        wait = refusedWait(stamp)
        if wait is None:
            return True             # no refusal line - it took it

        if attempt >= max(1, FILL_TRIES):
            Misc.SendMessage("The key refused the fill %d time(s) - it is "
                             "rate-limited harder than %dms. Whatever did not "
                             "go in rides to the next trip."
                             % (attempt, KEY_FILL_COOLDOWN_MS), 43, True)
            return False

        Misc.SendMessage("The key wants %.1fs more - waiting exactly that, "
                         "then pressing again." % wait, 68, True)
        Misc.Pause(int(wait * 1000) + FILL_WAIT_PAD_MS)
        # The server's number beats the configured one: start the gate's
        # clock from now so it does not add its own wait on top.
        _last_fill[0] = time.time()
    return False


# Single-clicks a storage key and picks the entry that empties the pack into it.
# ONE reply - it takes everything it accepts in one go.
def storeKey(serial, label):
    Misc.Pause(100)
    entries = Misc.WaitForContext(serial, 10000)
    if not entries:
        Misc.SendMessage("%s: no context menu - is it in your pack?" % label,
                         33, True)
        return False
    Misc.Pause(100)

    names = []
    for entry in entries:
        text = getattr(entry, "Entry", None)
        names.append(text if text is not None else str(entry))

    # Print each menu once, so the real wording is on record rather than guessed.
    if label not in _menu_shown:
        _menu_shown.append(label)
        Misc.SendMessage("%s menu: %s" % (label, " | ".join(names)), 90, True)

    # By name first.
    for want in FILL_ENTRIES:
        for name in names:
            if (name or "").strip().lower() == want.strip().lower():
                return fillReply(serial, name)
    for want in FILL_ENTRIES:
        for name in names:
            lowered = (name or "").lower()
            if want.strip().lower() in lowered:
                if any(bad in lowered for bad in NEVER_ENTRIES):
                    continue
                return fillReply(serial, name)

    # Nothing recognised - fall back to what the original always sent, but only
    # if that entry is not one of the dangerous ones.
    if len(names) > FALLBACK_INDEX:
        chosen = names[FALLBACK_INDEX]
        if any(bad in (chosen or "").lower() for bad in NEVER_ENTRIES):
            Misc.SendMessage("%s: entry %d is '%s' - REFUSING to click it. Add "
                             "the right wording to FILL_ENTRIES."
                             % (label, FALLBACK_INDEX, chosen), 33, True)
            return False
        return fillReply(serial, FALLBACK_INDEX)

    Misc.SendMessage("%s: no entry matched and there is no #%d - it offers: %s"
                     % (label, FALLBACK_INDEX, " | ".join(names)), 33, True)
    return False

# True when one key takes the lot, so the second press is pointless.
#
# Either you said so with masterKey, or both serials are the SAME container -
# and pressing one container twice cannot store anything the first press did
# not. `storage` must be set for this to mean anything; with it at 0 there is
# no key to press once or twice.
def usingOneKey():
    if not storage:
        return False
    return bool(masterKey) or storage == treasure


# What to call the key in the log, so a master key is not reported as a
# Fisherman's Haul it is not.
def storageLabel():
    return "Master Key" if usingOneKey() else "Fisherman's Haul"


# Stores fish in your storage key, and nets/maps in the treasure storage.
#
# ONE press with a master key, two with the Haul/Treasure pair.
# Presses every storage key you have, in order.
#
# Returns whether the FIRST one worked, because that is the press the bin
# reads: a key that never opened its menu stored nothing, and every fish in
# the pack would then look like something it had refused.
def pressTheKeys():
    stored = storeKey(storage, storageLabel())
    Misc.Pause(300)
    if not usingOneKey():
        storeKey(treasure, "Treasure Hunter's Storage")
        Misc.Pause(300)
    if chef and chef != storage:
        storeKey(chef, "Chef's key")
        Misc.Pause(300)
    return stored


# Store what the keys want, cut what they refuse, store again, bin the rest.
#
# THE KEYS ARE THE AUTHORITY AND THE ORDER IS THE WHOLE DESIGN. The fishing
# quests count what is STORED, and the Keepsakes key holds its fish WHOLE -
# Bonefish 478, Haddock 347, Cape Cod 365, six pages of them - so cutting
# before storing turns quest stock into steaks. NOTHING IS CUT UNTIL EVERY
# KEY HAS PASSED ON IT.
#
# No list of quest fish is written down here and none needs to be: the key
# already knows, which is the same reason the bin asks the key instead of a
# name list.
def storeFish():
    """One press, then the bin, then the knife. In that order and once each.

    "reduced to 1 time ... storing the fish, nets, and mibs at the same time,
    then cutting the fish, leaving the fish steaks there until next store
    attempt, if fish steaks remain after next storage, they get thrown away."

    That ordering is what makes the shard's fill cooldown a non-issue - one
    press cannot walk into it - and it is also what keeps the quest fish safe,
    because nothing in the pack is cut until the keys have been offered it.
    """
    # 1. ONE press. Everything the keys want - fish, nets, MIBs, steaks -
    #    goes in together.
    stored = pressTheKeys()

    # 2. The bin, BEFORE the knife, so the steaks this trip is about to make
    #    are not even candidates. Only what the key has now refused TWICE
    #    goes, which is what replaced the second press.
    if stored:
        binRefused()

    # 3. Cut what the key would not take. The steaks stay in the pack: next
    #    trip's press takes the ones worth keeping and the rest are binned
    #    the trip after.
    #
    #    UNLESS THE PRESS FAILED. A key whose menu did not open was offered
    #    nothing, so nothing has been passed on and the pack must not be cut:
    #    that would turn quest fish into steaks, which is the one thing this
    #    whole ordering exists to prevent. The ground is cut either way - it
    #    cannot wait for the boat, and no key ever sees it.
    if not stored:
        Misc.SendMessage("The key did not take anything - leaving the pack "
                         "uncut this trip rather than risking the quest fish.",
                         43, True)
    cutFish("both" if stored else "ground")

# Finds your dagger - by serial first, then by graphic if it has been replaced.
# Daggers have durability, so the serial will not last forever.
def findDagger():
    blade = Items.FindBySerial(dagger)
    if blade is not None:
        return blade
    pack = Player.Backpack
    if pack is None:
        return None
    found = Items.FindAllByID(daggerID, -1, pack.Serial, -1, False)
    for blade in list(found or []):
        return blade
    return None

# Cuts up every big fish lying at your feet and picks up the steaks.
#
# The big fish is ON THE GROUND (Container None, Ground Yes), so a backpack
# search never sees one - it has to be a world search, which is what the -1
# container argument does.
def cutFish(where="both"):
    # NOTE: this uses Razor's ignore list (Misc.IgnoreObject) to drop fish that
    # refuse to cut. Misc.ClearIgnore() resets it if something gets stuck on it.
    # The pack snapshot goes stale as the run goes on, and a stale one hides
    # things that are really in there. Re-read it BEFORE anything looks in the
    # pack - and that includes finding the dagger. When `dagger` is 0 the blade
    # is looked up by graphic, which is a pack search, so doing this after
    # findDagger meant a stale snapshot reported "no dagger" and cutting
    # silently never happened at all.
    # FORCED. This is the read the whole function depends on - a stale
    # snapshot hides fish that really are in the pack, and it hides the
    # DAGGER too when `dagger` is 0 and the blade is looked up by
    # graphic. The throttle that stops the script shutting your bags is
    # for looking around, not for the read a job starts with.
    refreshPack(True)

    blade = findDagger()
    if blade is None:
        Misc.SendMessage("No dagger found (serial 0x%X / id 0x%04X) - cannot "
                         "cut the big fish." % (dagger, daggerID), 33, True)
        return 0

    reportUncut()

    cuts = 0
    for _ in range(MAX_CUTS):
        target = findCuttable(where)
        if target is None:
            # One more look at a freshly re-read pack before believing there is
            # nothing left - this is exactly where the stale snapshot bit.
            refreshPack(True)
            target = findCuttable(where)
        if target is None:
            break

        # A leaked cursor is answered by the NEXT TargetExecute, so the cut
        # silently goes nowhere. Cancel first, every time.
        Target.Cancel()
        Misc.Pause(100)
        Items.UseItem(blade)
        if not Target.WaitForTarget(CUT_TIMEOUT, True):
            Misc.SendMessage("The dagger gave no target cursor.", 43, True)
            Target.Cancel()
            break
        Misc.Pause(CUT_SETTLE)
        Target.TargetExecute(target.Serial)
        Misc.Pause(CUT_PAUSE)

        # A cut fish is GONE - that is the only reliable signal, and it is the
        # same whether it was on the floor or in the pack. Testing "is it still
        # on the ground" would call every uncut backpack fish a success and
        # then loop on it forever.
        # Cutting changed the pack, so the snapshot is stale again - and the
        # "did it work" test below reads it.
        # FORCED. The pack just changed - that is the whole point of
        # the cut - and reading the snapshot from before it would find the
        # fish still there and knife it again, up to MAX_CUTS.
        refreshPack(True)
        if Items.FindBySerial(target.Serial) is not None:
            Misc.SendMessage("0x%X would not cut - ignoring it." % target.Serial,
                             43, True)
            Misc.IgnoreObject(target.Serial)
            continue
        cuts += 1

    if cuts:
        Misc.SendMessage("cut up %d fish" % cuts, 68, True)
    grabSteaks()
    return cuts

# Re-opens the backpack so its contents are not a stale snapshot.
#
# THIS IS WHY ONLY SOME OF THE BIG FISH WERE CUT. Item.Contains is a snapshot
# taken when the container was opened, and Items.FindAllByID with a CONTAINER
# serial does not query the item index - it resolves the container and walks
# that same snapshot (Razor/RazorEnhanced/Item.cs, v1.0.0.14). Only
# container -1 goes through a real world filter. So during a long run - fish
# caught, steaks added, the haul key emptying the pack - the snapshot drifts
# and fish that really are in the pack are simply invisible to the search.
#
# Asking a different way does not help. The only fix is to re-open it.
# When each container was last re-opened, so one is not re-opened again
# within CONTAINER_REFRESH_MS. See the setting for why that matters.
_opened_at = {}


def openedRecently(serial):
    if not CONTAINER_REFRESH_MS:
        return False
    was = _opened_at.get(int(serial))
    if was is None:
        return False
    return (time.time() - was) * 1000.0 < CONTAINER_REFRESH_MS


def noteOpened(serial):
    _opened_at[int(serial)] = time.time()


def refreshPack(force=False):
    pack = Player.Backpack
    if pack is None:
        return None
    if not force and openedRecently(pack.Serial):
        # Re-opened moments ago and nothing has happened since, so the
        # snapshot cannot have gone stale - and every one of these shuts any
        # bag you had open.
        return pack
    for _ in range(3):
        try:
            Items.UseItem(pack)
            Items.WaitForContents(pack, 2000)
        except Exception:
            pass
        if list(getattr(pack, "Contains", None) or []):
            noteOpened(pack.Serial)
            return pack
        Misc.Pause(200)
    noteOpened(pack.Serial)
    return pack

# An item's name, from the tooltip if the Name field has not loaded.
#
# Returns "" when it cannot be read, and the caller treats that as "do not
# touch it". A missed fish costs nothing; knifing something because its name
# would not load is not recoverable.
def nameOf(item):
    try:
        name = (item.Name or "").strip()
    except Exception:
        name = ""
    if name:
        return name.lower()
    try:
        Items.WaitForProps(item, 1000)
        props = Items.GetPropStringList(item)
    except Exception:
        props = []
    for line in list(props or []):
        text = (line or "").strip()
        if text:
            return text.lower()
    return ""

# Says once - not once per cast - when something on a cuttable graphic is being
# passed over. That is how the hue problem was found, and the next surprise
# will look the same.
# Says ONCE which fish are being kept whole, so a keepWhole entry that
# matches nothing - or matches more than you meant - is visible rather than
# silent. This replaced a report about fish that were not being cut: with
# everything cut but keepWhole, the thing worth naming is the exception.
_odd_seen = []


def reportUncut():
    pack = Player.Backpack
    if pack is None:
        return
    graphics = cutGraphics()
    for item in list(getattr(pack, "Contains", None) or []):
        if int(item.ItemID) not in graphics:
            continue
        name = nameOf(item)
        key = "%04X:%04X:%s" % (item.ItemID, item.Hue, name)
        if key in _odd_seen:
            continue

        if not name:
            # THE LINE THAT WAS EARNED IN GAME. A fish nobody can name is
            # skipped by the cutter AND by the bin, both silently, so without
            # this it just accumulates and nothing ever says why.
            _odd_seen.append(key)
            Misc.SendMessage("0x%04X hue 0x%04X in your pack has no readable "
                             "name - it will not be cut and it will not be "
                             "binned." % (item.ItemID, item.Hue), 43, True)
            continue

        if keptWhole(name):
            _odd_seen.append(key)
            Misc.SendMessage("%r is on keepWhole - not cut, and never binned."
                             % name, 90, True)


# The next fish the dagger is allowed to cut, or None. Searches the ground and
# the pack separately - a world search does not see inside your backpack, and a
# backpack search does not see the floor.
# True when this is one of the fish that must never be cut or binned.
#
# Matched inside the lower-cased name, so "a bone fish" and "3 Bone Fish"
# both count.
def keptWhole(name):
    if not name:
        return False
    # BOTH sides lower-cased. nameOf() already returns lower case, so in this
    # script it never showed - but a function that only works when its caller
    # has already done half the job is a trap for the next caller.
    low = str(name).strip().lower()
    return any(word.strip().lower() in low
               for word in keepWhole if word.strip())


# Every graphic the dagger is pointed at: what the key stores plus what has
# ever needed cutting, and NOT the steak - cutting a steak is not a thing.
def cutGraphics():
    graphics = set(int(g) for g in fish)
    graphics.update(int(g) for g in CUTTABLE_IDS)
    graphics.discard(int(steak))
    return graphics


# The next fish the dagger is allowed to cut, or None. Searches the ground and
# the pack separately - a world search does not see inside your backpack, and
# a backpack search does not see the floor.
#
# EVERY FISH, except keepWhole. The server refuses what cannot be cut and
# cutFish() puts that on the ignore list, so an uncuttable fish costs one
# target cursor once and is never offered again.
def findCuttable(where="both"):
    pack = Player.Backpack
    for graphic in sorted(cutGraphics()):
        # considerIgnoreList TRUE, deliberately: it is what makes
        # Misc.IgnoreObject in cutFish() actually do anything. With False the
        # blacklisted fish comes straight back on the next pass and the
        # script retries it for the rest of the run.
        places = []
        if where in ("ground", "both"):
            places.append((-1, CUT_RANGE, True))
        if where in ("pack", "both") and pack is not None:
            places.append((pack.Serial, -1, False))
        for container, rng, on_ground in places:
            try:
                found = Items.FindAllByID(graphic, -1, container, rng, True)
            except Exception:
                found = []
            for item in list(found or []):
                # WHERE IT IS DECIDES WHETHER THIS PASS MAY HAVE IT. A ground
                # pass takes only what is on the ground; a pack pass only
                # what is not. Without this the ground pass takes pack fish
                # and "the pack waits for the keys" means nothing.
                if bool(getattr(item, "OnGround", False)) != on_ground:
                    continue
                name = nameOf(item)
                if not name:
                    continue      # will not name itself, so leave it alone
                if keptWhole(name):
                    continue      # spared the knife, and the bin
                return item
    return None

# Picks the raw fish steaks up off the ground. They are left where the fish was.
def grabSteaks():
    pack = Player.Backpack
    if pack is None:
        return 0
    taken = 0
    for _ in range(MAX_CUTS):
        found = Items.FindAllByID(steak, -1, -1, CUT_RANGE, True)
        loose = None
        for item in list(found or []):
            if getattr(item, "OnGround", False):
                loose = item
                break
        if loose is None:
            break

        # Stop before the pack refuses the pickup - a steak dropped because you
        # were overweight just stays on the floor and sails away with the boat.
        if Player.Weight >= Player.MaxWeight:
            Misc.SendMessage("Too heavy to pick up steaks (%d/%d) - storing "
                             "first." % (Player.Weight, Player.MaxWeight),
                             43, True)
            storeFish()
            if Player.Weight >= Player.MaxWeight:
                break

        Items.Move(loose, pack, 0)      # 0 means the whole stack
        Misc.Pause(GRAB_PAUSE)
        if Items.FindBySerial(loose.Serial) is not None and \
                getattr(Items.FindBySerial(loose.Serial), "OnGround", False):
            Misc.IgnoreObject(loose.Serial)
            continue
        taken += 1
    if taken:
        Misc.SendMessage("picked up %d stack(s) of raw fish steak" % taken,
                         68, True)
    return taken

# Says the shard's grab command when there is a corpse within reach.
#
# Returns how many corpses went away. The corpse vanishing is the ONLY signal
# there is - [grab is the server's command and it reports nothing back - so
# that is what is measured.
def grabCorpses():
    if not grabCorpsesEnabled:
        return 0

    corpses = findCorpses()
    if not corpses:
        return 0

    # Looting adds weight, and an overweight character simply cannot pick
    # anything up - the loot stays in the corpse and the boat sails off it.
    # Same guard grabSteaks() uses, for the same reason.
    if Player.Weight >= Player.MaxWeight:
        Misc.SendMessage("Too heavy to loot (%d/%d) - storing first."
                         % (Player.Weight, Player.MaxWeight), 43, True)
        storeFish()

    taken = 0
    for corpse in corpses[:GRAB_MAX_PER_PASS]:
        serial = int(corpse.Serial)
        gone = False
        for _ in range(max(1, GRAB_TRIES)):
            sayGrab()
            Misc.Pause(GRAB_RESULT_MS)
            if not corpseStillThere(serial):
                gone = True
                break
        if gone:
            taken += 1
            continue

        # Still there after its tries. Almost always this means what is left
        # in it is not on your grab list - not a fault - so it goes on the
        # ignore list rather than being said at on every cast from now on.
        Misc.IgnoreObject(serial)
        Misc.SendMessage("0x%X still has something not on your grab list - "
                         "leaving it." % serial, 43, True)

    if taken:
        Misc.SendMessage("looted %d corpse(s) with %s" % (taken, GRAB_COMMAND),
                         68, True)
    return taken


# Says one line in game. The shard reads [grab out of ordinary speech, which
# is also how the boat is steered - see moveBoat().
def sayGrab():
    try:
        Player.ChatSay(GRAB_SAY_HUE, GRAB_COMMAND)
    except TypeError:
        # Older Razor builds only accept ChatSay(msg).
        Player.ChatSay(GRAB_COMMAND)
    except Exception as exc:
        Misc.SendMessage("Could not say %s (%s)." % (GRAB_COMMAND, exc),
                         33, True)


# Corpses on the ground within GRAB_RANGE, nearest-ish first.
#
# A WORLD search - container -1 - because a corpse is on the floor and a
# backpack search cannot see the floor. considerIgnoreList is TRUE so that the
# IgnoreObject above actually does something; with False a corpse that will
# not empty comes straight back on the next pass for the rest of the run.
def findCorpses():
    out = []
    for graphic in GRAB_CORPSE_IDS:
        try:
            found = Items.FindAllByID(graphic, -1, -1, GRAB_RANGE, True)
        except Exception:
            found = []
        for item in list(found or []):
            if getattr(item, "OnGround", False):
                out.append(item)
    return out


# Is that corpse still lying there? The test for "did the grab work".
#
# Gone from the world is gone. A corpse that is still resolvable but no longer
# on the ground has not been looted - it has been picked up whole, which some
# shards allow - and either way there is nothing left to grab from it.
def corpseStillThere(serial):
    item = Items.FindBySerial(serial)
    if item is None:
        return False
    return bool(getattr(item, "OnGround", False))


# Every graphic that counts as a fish or a fish steak, worked out from the
# lists above so there is no second one to keep in step.
def fishGraphics():
    graphics = cutGraphics()
    graphics.add(int(steak))
    return graphics


# Fish and fish steaks still in the pack after the key has been pressed.
#
# The pack is re-read first: the snapshot drifts as the run goes on and a
# stale one hides what is really in there - the same reason cutFish() does it.
def refusedByTheKey():
    # FORCED: the key press immediately before this is what emptied the pack,
    # and the whole question is what it left behind.
    pack = refreshPack(True)
    if pack is None:
        return []
    # No OnGround test here, deliberately: the search is scoped to the
    # BACKPACK, which walks the container's own snapshot and cannot see the
    # floor. A filter nothing can trip is a line that reads as a safeguard
    # and is not one.
    out = []
    for graphic in sorted(fishGraphics()):
        try:
            # considerIgnoreList FALSE here, and that is the difference
            # between this and the cutter's search. The ignore list is the
            # CUTTER's memory of what would not cut - and a fish that refused
            # the knife is exactly what should be offered to the key and then
            # binned. Hiding it would leave it in the pack for the whole run.
            found = Items.FindAllByID(graphic, -1, pack.Serial, -1, False)
        except Exception:
            found = []
        out.extend(list(found or []))
    return out


# Bins whatever the storage key would not take. Returns how many went in.
#
# CALLED ONLY AFTER A PRESS THAT WORKED - see storeFish(). A failed press
# stores nothing and makes the whole catch look refused, and the trash bag
# deletes what it holds.
def binRefused():
    if not binRefusedEnabled:
        return 0
    if not trash:
        return 0

    # Let the server finish moving things. Reading too early turns a slow
    # move into a refusal, and a refusal into a deletion.
    Misc.Pause(STEAK_SETTLE_MS)

    left = refusedByTheKey()
    here = set(int(item.Serial) for item in left)
    # REFUSED TWICE. Anything that was left after the previous trip's press
    # and is still left after this one has been offered to the key twice,
    # minutes apart - which no slow move survives. Everything else is given
    # another trip, and that is what replaced the second press.
    doomed = _offered_before[0] & here
    _offered_before[0] = here
    if not doomed:
        if left:
            Misc.SendMessage("%d item(s) the key would not take - giving them "
                             "one more trip before the bin." % len(left),
                             68, True)
        return 0

    binned = 0
    for item in left:
        if int(item.Serial) not in doomed:
            continue
        name = nameOf(item)
        if not name:
            # WILL NOT SAY WHAT IT IS, so there is no way to know the dagger
            # does not want it - and a big fish whose name has not loaded
            # looks exactly like rubbish from here. The file's own rule, from
            # nameOf(): a missed fish costs nothing, and the bin is worse than
            # the knife.
            Misc.SendMessage("0x%04X hue 0x%04X will not give its name - "
                             "leaving it rather than binning it."
                             % (item.ItemID, item.Hue), 43, True)
            continue
        if keptWhole(name):
            # Spared the knife AND the bin. It is excepted because it is
            # worth keeping, so "the key did not take it" must not delete it.
            continue
        label = name
        Items.Move(item, trash, 0)          # 0 means the whole stack
        Misc.Pause(GRAB_PAUSE)
        binned += 1
        _offered_before[0].discard(int(item.Serial))
        Misc.SendMessage("binned %s - the key refused it twice" % label,
                         68, True)
    return binned

# The loot bag, re-opened so its contents are current. None if there is none.
#
# RE-OPENED EVERY LOOK, the way refreshPack() re-opens the backpack and for
# exactly the same reason: Item.Contains is filled in when the container is
# opened and does not update on its own, so a bottle that arrived since the
# last look is invisible until it is opened again.
#
# MIBOpener.py leaves bags shut and its reason is the COST of that - it counts
# twice per bottle, so a hundred bottles is a bag window flapping two hundred
# times. Once per cast is not that.
# Said once each, so a wrong bag is visible without filling the journal.
_bag_said = []


def findLootBag():
    """The loot bag, or None. By SERIAL first, and it refuses to guess.

    Two bags on one graphic is the normal case - reported 2026-11-15, with
    the script opening the one the master key lives in - and a coin flip
    between them is silent when it loses: the wrong bag has no bottles in it,
    so nothing looks wrong, and the real ones are never opened.
    """
    if lootBag:
        bag = Items.FindBySerial(lootBag)
        if bag is None and "missing" not in _bag_said:
            _bag_said.append("missing")
            Misc.SendMessage("lootBag 0x%X is not in your pack - no bottles "
                             "will be opened out of a bag." % lootBag,
                             43, True)
        return bag

    pack = Player.Backpack
    if pack is None:
        return None
    try:
        found = list(Items.FindAllByID(LOOT_BAG_ID, LOOT_BAG_HUE,
                                       pack.Serial, -1, False) or [])
    except Exception as exc:
        # SAID, NOT SWALLOWED. A bare except here once turned a broken call
        # into "no bag found", which looks exactly like "there is no bag" -
        # so the script read as fixed while it searched for nothing at all.
        found = []
        if "threw" not in _bag_said:
            _bag_said.append("threw")
            Misc.SendMessage("the bag search threw (%s) - no bottles will be "
                             "opened out of a bag. That is a broken call, not "
                             "an empty pack." % exc, 33, True)

    if not found:
        return None
    if len(found) > 1:
        # REFUSED. This is the bug: one of these is the loot bag and one is
        # where the master key lives, and picking wrong is silent.
        if "many" not in _bag_said:
            _bag_said.append("many")
            Misc.SendMessage("%d bags match 0x%04X hue 0x%04X - REFUSING to "
                             "guess which is the loot bag. Put one of these "
                             "in lootBag: %s"
                             % (len(found), LOOT_BAG_ID, LOOT_BAG_HUE,
                                ", ".join("0x%X" % int(b.Serial)
                                          for b in found)), 43, True)
        return None

    if "one" not in _bag_said:
        _bag_said.append("one")
        Misc.SendMessage("looking for bottles in 0x%X (the only bag on "
                         "0x%04X hue 0x%04X). Set lootBag if that is the "
                         "wrong one."
                         % (int(found[0].Serial), LOOT_BAG_ID, LOOT_BAG_HUE),
                         90, True)
    return found[0]


def refreshBag(force=False):
    bag = findLootBag()
    if bag is None:
        return None
    if not force and openedRecently(bag.Serial):
        return bag
    try:
        Items.UseItem(bag)
        Items.WaitForContents(bag, 2000)
        noteOpened(bag.Serial)
    except Exception:
        pass
    return bag


# Everywhere a Message in a Bottle can be, in the order they are looked at:
# the top level of the pack, then inside the loot bag.
#
# The bag is where the [grab loot puts them, and opening them there is what
# makes the "mib 2 backpack" agent unnecessary - a bottle in a bag in your
# pack is still in your pack, and UseItem does not care which container it is
# sitting in.
def bottlePlaces(force=False):
    places = []
    pack = refreshPack(force)
    if pack is not None:
        places.append(pack)
    bag = refreshBag(force)
    if bag is not None:
        places.append(bag)
    return places


# The next Message in a Bottle, or None.
def findBottle():
    for where in bottlePlaces():
        try:
            found = Items.FindAllByID(MIB_GRAPHIC, -1, where.Serial, -1,
                                      False)
        except Exception:
            found = []
        for item in list(found or []):
            return item
    return None


# Opens a few bottles, between casts. Returns how many opened.
#
# THE COUNT IS THE PROOF. The bottle is CONSUMED when it opens - confirmed in
# game 2026-10-12 - so the number in the pack going down is the only thing
# that says it worked. A count that does not move means the server refused,
# almost always the action cooldown, and there is no point hammering it: it
# stops and tries again on the next cast, which is seconds away.
def openBottles():
    if not openBottlesEnabled:
        return 0

    opened = 0
    for _ in range(max(1, MIB_PER_CAST)):
        before = bottleCount()
        if before <= 0:
            break
        bottle = findBottle()
        if bottle is None:
            break

        Items.UseItem(bottle)
        Misc.Pause(MIB_OPEN_PAUSE_MS)

        # FORCED: the bottle was just consumed, and the count falling is
        # the only proof of that there is.
        if bottleCount(True) >= before:
            # Refused. Not an error and not worth a retry here - the next
            # cast is a few seconds away and the cooldown will have passed.
            Misc.SendMessage("a bottle would not open just now - %d left, "
                             "trying again next cast." % before, 43, True)
            break
        opened += 1

    if opened:
        Misc.SendMessage("opened %d message(s) in a bottle - %d left"
                         % (opened, bottleCount()), 68, True)
    return opened


# True once MIB_CYCLE_MINUTES have gone by since the last run.
#
# The clock starts when the script does, so the first run is a full cycle in
# rather than on the first cast.
_next_mib = [0.0]


def mibCycleDue():
    if not mibCycleEnabled:
        return False
    now = time.time()
    if not _next_mib[0]:
        _next_mib[0] = now + MIB_CYCLE_MINUTES * 60.0
        return False
    return now >= _next_mib[0]


# Runs the Razor Organizer agent that moves looted bottles into the main pack.
#
# The opener only reads the TOP LEVEL of the backpack, so a bottle still in a
# loot bag is invisible to it - this is what puts them where it can see them.
def runOrganizer():
    name = (ORGANIZER_AGENT or "").strip()
    if not name:
        return False
    try:
        Organizer.ChangeList(name)
        Organizer.FStart()
    except Exception as exc:
        Misc.SendMessage("Could not start the %r organizer (%s) - the MIBs in "
                         "your loot bags will not be opened." % (name, exc),
                         43, True)
        return False

    waited = 0
    while waited < ORGANIZER_TIMEOUT_MS:
        Misc.Pause(500)
        waited += 500
        try:
            running = Organizer.Status()
        except Exception:
            running = False
        if not running:
            Misc.SendMessage("%r says it is done - now waiting for the "
                             "bottles to stop arriving." % name, 68, True)
            waitForTheBottles()
            return True

    try:
        Organizer.FStop()
    except Exception:
        pass
    Misc.SendMessage("%r was still going after %ds - stopping it and opening "
                     "what did arrive." % (name, ORGANIZER_TIMEOUT_MS / 1000),
                     43, True)
    waitForTheBottles()
    return False


# How many Messages in a Bottle are in the top level of the pack.
#
# The same place the opener looks - it leaves bags shut, and says so - so this
# counts what it will count.
def bottleCount(force=False):
    total = 0
    for where in bottlePlaces(force):
        try:
            found = Items.FindAllByID(MIB_GRAPHIC, -1, where.Serial, -1,
                                      False)
        except Exception:
            found = []
        for item in list(found or []):
            total += int(getattr(item, "Amount", 1) or 1)
    return total


# Waits until the bottles stop arriving, then sits out the action cooldown.
#
# ORGANIZER.STATUS() IS NOT THE SIGNAL. It goes False when the agent's queue
# is empty, not when the server has finished moving things - the live run of
# 2026-11-15 had the opener count 109 bottles and give up with 111 left,
# because they were still landing in the pack underneath it.
#
# The count going steady is the only honest "it has actually finished", and
# the cooldown after it is what stops the opener's first UseItem landing in
# the "You must wait to perform another action" that a hundred drags leave
# behind.
def waitForTheBottles():
    last = -1
    steady = 0
    waited = 0
    while waited < ORGANIZER_SETTLE_TIMEOUT_MS:
        Misc.Pause(ORGANIZER_POLL_MS)
        waited += ORGANIZER_POLL_MS
        now = bottleCount()
        if now == last:
            steady += 1
            if steady >= max(1, ORGANIZER_STEADY_READS):
                Misc.SendMessage("%d bottle(s) in the pack and the count has "
                                 "held for %d read(s) - waiting out the "
                                 "action cooldown."
                                 % (now, steady), 68, True)
                Misc.Pause(MIB_COOLDOWN_MS)
                return now
        else:
            steady = 0
            last = now
    Misc.SendMessage("the bottle count was still moving after %ds - handing "
                     "over anyway with %d in the pack."
                     % (ORGANIZER_SETTLE_TIMEOUT_MS / 1000, last), 43, True)
    Misc.Pause(MIB_COOLDOWN_MS)
    return last


# Hands over to the MIB opener and WAITS for it.
#
# Both scripts drive the target cursor and the backpack, so fishing through a
# bottle-opening run would have the two answering each other's prompts.
def runMibOpener():
    name = (MIB_SCRIPT or "").strip()
    if not name:
        return False

    try:
        if Misc.ScriptStatus(name):
            Misc.SendMessage("%s is already running - waiting for it." % name,
                             68, True)
        else:
            Misc.SendMessage("45 minutes up - opening the MIBs with %s."
                             % name, 68, True)
            Misc.ScriptRun(name)
    except Exception as exc:
        Misc.SendMessage("Could not start %s: %s" % (name, exc), 33, True)
        return False

    Misc.Pause(MIB_START_WAIT_MS)
    try:
        running = Misc.ScriptStatus(name)
    except Exception:
        running = False
    if not running:
        # THE SILENT NO-OP. Misc.ScriptRun takes the name as the Scripting tab
        # lists it; a script that was never added to that list is not found,
        # the call returns, and nothing happens at all.
        Misc.SendMessage("%s does not show as running. If it finished that "
                         "fast, fine - otherwise it is not in Razor's "
                         "Scripting tab list, which is what ScriptRun looks "
                         "in." % name, 43, True)
        return False

    waited = MIB_START_WAIT_MS
    while waited < MIB_RUN_TIMEOUT_MS:
        Misc.Pause(MIB_POLL_MS)
        waited += MIB_POLL_MS
        try:
            running = Misc.ScriptStatus(name)
        except Exception:
            running = False
        if not running:
            Misc.SendMessage("%s finished after %ds - back to fishing."
                             % (name, waited / 1000), 68, True)
            return True

    Misc.SendMessage("%s is still running after %d minutes. Fishing again "
                     "anyway - if the two fight over the target cursor, stop "
                     "one of them."
                     % (name, MIB_RUN_TIMEOUT_MS / 60000), 43, True)
    return False


# The whole 45-minute errand: store, organize, open, and reset the clock.
def mibCycle():
    # The clock is reset FIRST, so a run that goes wrong does not retry on
    # every cast for the rest of the night.
    _next_mib[0] = time.time() + MIB_CYCLE_MINUTES * 60.0

    # The opener needs room for what comes out of the bottles, and the pack is
    # at its fullest right now.
    storeFish()
    Misc.Pause(500)
    # The agent moves the LOOTED bottles out of the bags and into the top
    # level of the pack, which is the only place openBottles() can see them.
    # It waits for them to stop arriving - see waitForTheBottles() - though
    # that matters far less now that nothing opens a hundred of them at once.
    runOrganizer()

    # Does nothing while MIB_SCRIPT is "", which is how it ships: the per-cast
    # opener has the job. Put a name back in that setting to hand over again.
    runMibOpener()
    Misc.Pause(500)
    # Whatever the bottles produced that the opener did not put away.
    storeFish()

# Names every serial still left at 0, and refuses to start without the ones
# that matter. A published copy ships zeroed, so this is the first thing anyone
# cloning it will hit - and "it just does nothing" is a terrible first run.
def checkConfig():
    if not player:
        Misc.SendMessage("player is 0 - set it to YOUR character serial or the "
                         "cast has nothing to aim from. Nothing will run.",
                         33, True)
        return False

    checks = [(storage, "storage", "the fish will pile up in your pack"),
              (chef, "chef",
               "the ordinary fish steaks go to whichever other key takes "
               "them")]
    if not usingOneKey():
        checks.append((treasure, "treasure",
                       "nets and maps will not be stored"))
    checks.append((trash, "trash", "junk will not be binned"))
    checks.append((dagger, "dagger",
                   "a dagger is looked up by graphic instead"))
    for value, label, why in checks:
        if not value:
            Misc.SendMessage("%s is 0 - %s." % (label, why), 43, True)

    # Say which way it will store, out loud, before the first trip. One press
    # or two is the difference the user asked for, and a flag that quietly did
    # nothing would look exactly like a flag that worked.
    if usingOneKey():
        why = ("masterKey is on" if masterKey
               else "storage and treasure are the same key")
        Misc.SendMessage("Storing with ONE press of 0x%X (%s)."
                         % (storage, why), 90, True)
        if masterKey and treasure and treasure != storage:
            Misc.SendMessage("  NOTE: treasure 0x%X is a different container "
                             "and will NOT be used while masterKey is on - "
                             "nets and maps go into the master key instead."
                             % treasure, 43, True)
    else:
        Misc.SendMessage("Storing with TWO presses: the Haul 0x%X, then the "
                         "Treasure Storage 0x%X. Set masterKey = True if one "
                         "key takes the lot." % (storage, treasure), 90, True)
    return True

# Casts wildfire when a gray shows up (must set enemy in RE targeting tab)
def fight():
    Spells.CastSpellweaving("Wildfire")
    Target.WaitForTarget(10000, False)
    Target.TargetExecute(player)
    Misc.Pause(400)

# Checks pack for trash
def checkPack():
    for item in Player.Backpack.Contains:
        # 0x44C3 is in BOTH fish and junk. Without this test a fish the haul
        # key had not taken yet gets dragged into the trash bag.
        if item.ItemID in fish:
            continue
        if item.ItemID in junk:
            Items.Move(item, trash, -1)
            Misc.Pause(delay)
        else:
            Misc.Pause(1)
# Sends boat back for 2 minutes, recalls back to your homerune position, hides, and activates TourneyWait script
# def goHome():
#    Player.ChatSay(37, "Back")
#    Misc.Pause(120000)
#    Player.ChatSay(37, "Stop")
#    Misc.Pause(500)
#    Spells.CastMagery("Recall")
#    Target.WaitForTarget(10000, False)
#    Target.TargetExecute(homerune)
#    Misc.Pause(2000)
#    Player.UseSkill('Hiding')
#    Misc.Pause(500)
#    Journal.Clear()
#    Misc.ScriptRun('TourneyWait.py')
#    Misc.Pause(500)
#    Misc.ScriptStop('FishingEclipseTourney')


####################
#  Script portion  #
####################
        ###   Fishes until you stop the script   ###
#
# The timer is gone. It used to be Timer.Create("Fish", 92760000, ...) under a
# comment saying "Runs for 46 minutes" - 92,760,000 ms is 25.8 HOURS and 46
# minutes is 2,760,000, so the two never agreed. Now it simply runs until you
# press Stop, or until you die.
Misc.SendMessage("AFK Fisher running - press Stop to end it.", 68, True)

# Checked ONCE. Putting checkConfig() in the while test would re-print every
# warning on every lap.
_ready = checkConfig()

while _ready:
    if Player.IsGhost:
       break

    elif Journal.Search ("Uh oh!"):
        Misc.Pause(500)
        fight()
        Journal.Clear()

    elif Journal.Search ("biting here"):
        Misc.Pause(500)
        # THE GROUND ONLY. A big fish at your feet is gone the moment the
        # boat moves eight tiles, so it cannot wait - but a fish in the PACK
        # loses nothing by waiting, and waiting is what lets every key have
        # it first. See storeFish().
        cutFish("ground")
        Misc.Pause(500)
        # And the corpses, for the same reason: the boat goes eight tiles and
        # [grab reaches five, so anything not looted now is gone for good.
        grabCorpses()
        Misc.Pause(500)
        moveBoat()
        Misc.Pause(1000)
        storeFish()
        Misc.Pause(1000)
        checkPack()
        Misc.Pause(1000)
        Journal.Clear()
    useFishing()
    # A big fish lands at your feet on the cast that caught it, so deal with it
    # each time round rather than only when the fish stop biting. THE GROUND
    # ONLY - the pack waits for the keys, see storeFish().
    cutFish("ground")
    # Same for anything that died beside the boat. Costs nothing when there is
    # no corpse in range - findCorpses() comes back empty and nothing is said.
    grabCorpses()
    # A bottle or two, between casts. Costs nothing when there are none, and
    # the fishing itself is what keeps it under the action cooldown.
    openBottles()
    # And every 45 minutes, move the looted bottles out of the bags so the
    # line above can see them. Checked between casts, never during one.
    if mibCycleDue():
        mibCycle()

cutFish("ground")
storeFish()
Misc.Pause(1000)
