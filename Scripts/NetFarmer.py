"""NetFarmer - throws special fishing nets and burns what surfaces.

    throw a volley, each net at a different spot  ->  wait for something
    to come up  ->  Wildfire until it is dead  ->  repeat until the pack is
    empty

NETS_PER_VOLLEY nets go out before it waits. Where they land is NET_AIM_MODE's
business, below.

The same shape as the AFK fisher with the pole taken out: nothing is fished,
nothing is looted, nothing walks. It stands still, throws a volley of nets,
watches for what the nets raise - sea serpents, krakens, whatever else - and
drops Wildfire on it.

WHAT IT DOES NOT DO. It does not move your character, open a corpse, loot,
recall, or go to a bank. If what comes up is more than you can handle, this
script will not save you: it ends the run at STOP_AT_HEALTH_PCT rather than
running away, because it cannot run.

-----------------------------------------------------------------------------
SETUP - read this once, it is short
-----------------------------------------------------------------------------

1.  STAND WHERE YOU CAN THROW A NET, WITH OPEN WATER AROUND YOU. On a boat,
    or on a dock. Every net is aimed at one of the distances in NET_OFFSETS,
    and NET_AIM_MODE decides from where:

        "around"  (the default) in FRONT of you and BEHIND you, by
                  coordinate - twice the water for the same standing spot, so
                  the water BEHIND you has to be open too.
        "ahead"   straight out along your facing only, with
                  TargetExecuteRelative - exactly the way the fishing script
                  casts a line. Under this one, face the water and the whole
                  volley lands on water.

2.  PUT THE NETS IN YOUR BACKPACK. Nothing else is needed. They are found by
    graphic and name, never by serial: every net is its own item with its own
    serial and each is consumed as it is thrown, so a serial here would be
    stale after the first throw. There is nothing in this file to fill in.

3.  RUN IT ONCE WITH SETUP_MODE = True. It throws nothing. It prints every
    item in your pack that could be a net, with graphic, hue and name, and a
    paste-ready NET_NAME_WORDS line if what it finds does not match what is
    configured here. Then set SETUP_MODE back to False.

4.  WILDFIRE IS SPELLWEAVING on this shard, and it is CENTRED ON YOU - the
    spell asks for a target and the answer is your own character, not the
    monster. You need the skill, the mana and an arcane focus. To fight some
    other way, change FIGHT_SPELL and FIGHT_SCHOOL together.

-----------------------------------------------------------------------------
HOW "A DIFFERENT VALID LOCATION" IS FOUND
-----------------------------------------------------------------------------

It is not guessed. A net thrown at a spot the server will not accept is NOT
consumed - it stays in your pack - and that is the signal this uses.

Each net in a volley starts at a different place, so the volley lands on that
many different tiles. Under "around" the NET_OFFSETS distances are used in
front and then behind, so six distances carry twelve tiles and a volley of ten
has two spare for refusals; under "ahead" they are forward only, and there
must be at least NETS_PER_VOLLEY of them or the volley comes up short.

If a spot is refused, the net is still in the pack, so that tile is written
off for the rest of the volley and the next one is tried - a refusal costs a
double-click, not a net. A net that is refused at EVERY place means there is
nowhere valid around you, and the run stops rather than clicking the same net
for ever.

-----------------------------------------------------------------------------
USE
-----------------------------------------------------------------------------

Start it and leave it. It stops by itself when:

  * there are no nets left in your pack            (the point of the script)
  * your health falls below STOP_AT_HEALTH_PCT
  * you die
  * a net will not throw at any offset

Press Razor's Stop button at any time; that is not a crash and is not
reported as one.

NOTE: this script does NOT call Journal.Clear(). Your journal is left alone.
"""

import time


SCRIPT_VERSION = "2026-11-12.2"


# =============================================================================
# CONFIG - SETUP
# =============================================================================

# True prints what it can see and throws NOTHING. Use it once, read the
# report, then set this back to False.
SETUP_MODE = False


# =============================================================================
# CONFIG - THE NET
#
# Read off the Enhanced Item Inspector, 2026-11-12:
#
#     Name       a special fishing net
#     ItemID     0x0DCA
#     Color      0x08A0
#     Weight     15 Stones
#     Attributes A Special Fishing Net
#
# THE NAME CHECK IS THE REAL FILTER. An ordinary fishing net may well share
# graphic 0x0DCA, and throwing the wrong one cannot be undone. A net has to
# match the graphic AND carry one of NET_NAME_WORDS before it is touched.
# Set NET_NAME_WORDS = [] to accept any net on that graphic.
# =============================================================================

NET_ID = 0x0DCA
NET_HUE = -1                       # -1 = any colour. The name is the filter.
NET_NAME_WORDS = ["special fishing net"]


# =============================================================================
# CONFIG - THE VOLLEY
# =============================================================================

# How many nets go out before waiting for something to surface.
NETS_PER_VOLLEY = 10

# Distances ahead of your facing, one per net, so a volley lands on that many
# DIFFERENT tiles. Each net starts at the next one along and works down the
# list if a spot is refused, so a bad tile costs a retry rather than the net.
#
# HOW A NET IS AIMED.
#
#   "around"  in FRONT of you and BEHIND you, by coordinate. Twice the water
#             for the same walk, which is why it is the default.
#   "ahead"   straight out along your facing only, with
#             TargetExecuteRelative - the exact call the AFK fisher has
#             always used. Fall back to this if the coordinate aim
#             misbehaves here.
NET_AIM_MODE = "around"

# Distances from you, used in FRONT and then BEHIND when NET_AIM_MODE is
# "around" - so six distances give twelve tiles, which is where a volley of
# ten fits with two spare for refusals.
#
# Under "ahead" these are forward only and there must be at least
# NETS_PER_VOLLEY of them, or the volley comes up short.
#
# A REFUSED TILE COSTS A DOUBLE-CLICK, NOT A NET: it is written off for the
# rest of the volley and the next one is tried. If the far ones keep being
# refused, move somewhere more open or drop NETS_PER_VOLLEY.
NET_OFFSETS = [2, 3, 4, 5, 6, 7]

# The eight headings and what each does to the position. X grows EAST, Y
# grows SOUTH. "Right", "Down", "Left" and "Up" are Razor's own names for the
# four DIAGONALS, which is why they do not read like compass points - "Down"
# is south-east, not south. The same table COVFarm.py steers with.
DIRECTION_DELTA = {
    "North": (0, -1), "Right": (1, -1), "East": (1, 0), "Down": (1, 1),
    "South": (0, 1), "Left": (-1, 1), "West": (-1, 0), "Up": (-1, -1),
}

NET_SETTLE_MS = 400                # after the double-click, before the cursor
NET_TARGET_MS = 2500               # how long to wait for that cursor
NET_GONE_MS = 1200                 # grace before checking the net really left
NET_THROW_PAUSE_MS = 700           # between nets in one volley

# SOME NETS ASK FOR A TARGET AND SOME DO NOT, and which this shard does has
# not been watched from here, so neither is assumed. The script waits
# NET_TARGET_MS for a cursor; if one appears it is answered, and if none does
# the net is taken to have gone in where you stand. Both are reported once.


# =============================================================================
# CONFIG - WHAT COMES UP
#
# After a volley it watches for something hostile to surface, then fights it.
#
# NOTORIETY, NOT NAME, is the default test. 3 grey / 4 criminal / 5 enemy /
# 6 murderer are attackable; 1 (innocent, blue) and 2 (ally, green) are never
# on the list, which is what keeps players and other people's pets out of it.
# The same list FillTameDeeds.py uses.
#
# MONSTER_WORDS narrows it further if you want only certain things fought -
# ["sea serpent", "kraken"] for instance. Empty means "anything hostile",
# which is the safe default: a net can raise more than two kinds of thing and
# a name this file has not heard of would otherwise be ignored while it ate
# you.
# =============================================================================

MONSTER_NOTORIETY = [3, 4, 5, 6]
MONSTER_WORDS = []
MONSTER_RANGE = 12                 # tiles. Never leave a filter's range unset.

# How long to keep fighting after the nets run out, before giving up and
# ending the run. Nothing is thrown during this - it is there so the script
# does not walk away from a sea serpent it has just annoyed.
WATCH_MS = 20000
WATCH_POLL_MS = 500


# =============================================================================
# CONFIG - THE FIGHT
#
# WILDFIRE IS SPELLWEAVING, not Mysticism - confirmed in this repo's notes and
# in AFK Fisher, which casts it the same way. It is CENTRED ON THE CASTER: the
# spell opens a target cursor and the answer is your own character.
# =============================================================================

FIGHT_ENABLED = True
FIGHT_SPELL = "Wildfire"
FIGHT_SCHOOL = "spellweaving"      # spellweaving | magery | mysticism
FIGHT_TARGET_MS = 10000            # waiting for the spell's cursor
FIGHT_MAX_CASTS = 8                # per volley, so one unkillable thing
                                   # cannot hold the run for ever

# HOW LONG THE FIRE BURNS. A second cast inside this window lands on ground
# that is already alight, which is mana for nothing - "it lasts 10 seconds we
# do not need to cast it all the time". Counted in game at ten seconds; this
# sits at EIGHT on purpose, so the next cast overlaps the tail of the last
# one and nothing gets a gap to live in. After a cast the script waits this
# long before considering another, and leaves that wait the moment nothing
# hostile is left, so a quick kill is not punished with a ten second pause.
# Set it to 0 to go back to casting as fast as the cursor allows.
FIGHT_SPELL_LASTS_MS = 8000
CAST_SETTLE_MS = 2500              # after a cast, before anything else
AFTER_FIGHT_MS = 2000              # after the last cast, before the next volley


# =============================================================================
# CONFIG - LOOTING
#
# The shard's own grab command, said out loud BEFORE each new volley so what
# the last one killed is picked up first. Nothing is said before the first
# volley of a run: nothing has died yet.
#
# It is the shard that does the work here - this script never opens a corpse,
# never walks to one, and never decides what is worth taking. It says a word
# and the shard's own grab list does the rest.
# =============================================================================

LOOT_ENABLED = True
LOOT_COMMAND = "[grab"
SPEECH_HUE = 33
LOOT_PAUSE_MS = 1500               # after saying it, before throwing again

# TWO NUMBERS, DOING DIFFERENT JOBS.
#
#   GRAB_MIN_GAP_MS  what the SHARD allows - "grab can be used every 3
#                    seconds". A FLOOR. Nothing says the command faster
#                    than this whatever its reason, because the shard
#                    would only refuse it.
#   GRAB_EVERY_MS    how often we want it anyway - "we can wait every 21
#                    seconds". The cadence, so resources that surface with
#                    nothing hostile attached still get collected.
#
# A single number could not do both: the water clearing is a good reason to
# grab early, and without the floor two kills close together would say it
# twice in a second and have the second thrown away.
GRAB_MIN_GAP_MS = 3000
GRAB_EVERY_MS = 21000


# =============================================================================
# CONFIG - WHAT RUNS WHEN THE NETS ARE GONE
# =============================================================================

# Say the word and the run ends by starting another script (2026-11-12), per
# the user: "could we have it to where it runs out of nets, it automatically
# runs the newmibopener.py script?"
#
# The nets raise more than monsters, and what '[grab' sweeps up includes
# messages in bottles. Opening those is its own script, so this hands over to
# it the moment there is nothing left to throw.
#
# IT MUST BE IN RAZOR'S SCRIPTING TAB LIST. Misc.ScriptRun() finds a script by
# the filename shown on that tab; a file that merely sits in the Scripts folder
# is not found and the call does nothing whatsoever. hand_over() checks
# afterwards rather than ending on a claim it has not tested.
#
# WHEN IT FIRES: the nets ran out, after the last fight and the last grab.
# Not when a net cannot be thrown anywhere (there are nets left), not when the
# health floor stops the run, and never on a run that began with no nets -
# preflight refuses that one before anything is thrown.
#
# "" switches the hand-over off and the run just ends.
AFTER_NETS_SCRIPT = "newmibopener.py"

# How long to give it to appear as running before saying it cannot be
# confirmed. Not a timeout on the script itself - nothing here waits for it to
# finish.
AFTER_NETS_WAIT_MS = 1500


# =============================================================================
# CONFIG - SAFETY
# =============================================================================

# Ends the run. This script cannot run away - it does not move - so this is a
# stop, not a retreat.
STOP_AT_HEALTH_PCT = 40

HUE_INFO = 90
HUE_GOOD = 68
HUE_WARN = 43
HUE_BAD = 33
HUE_ALERT = 0x0026                 # the same bright red the other scripts use


# =============================================================================
# HELPERS
# =============================================================================

def log(text, hue=HUE_INFO):
    Misc.SendMessage("[NetFarmer] %s" % text, hue, False)


def alert(text):
    """A thing you have to act on: ding, then say it.

    The same shape HouseSignWatch.py and ManualTameAndFill.py use, so the
    alerts across these scripts read alike. The beep is in its own
    try/except: a client that cannot sound one must still print the line.
    """
    log("*** %s ***" % text, HUE_ALERT)
    try:
        Misc.Beep()
    except Exception:
        pass


def say(text):
    """Speak in game - used for the shard's grab command, nothing else.

    THE FALLBACK IS NOT DECORATION. Older Razor builds only accept the
    one-argument ChatSay, and the TypeError from the two-argument form
    would otherwise end the run in the middle of a loot. Lifted from
    COVFarm.py, which says the same command the same way.
    """
    if not text:
        return False
    try:
        Player.ChatSay(SPEECH_HUE, text)
        return True
    except TypeError:
        try:
            Player.ChatSay(text)
            return True
        except Exception as err:
            log("Could not say %r (%r)." % (text, err), HUE_BAD)
            return False
    except Exception as err:
        log("Could not say %r (%r)." % (text, err), HUE_BAD)
        return False


# STARTED AT LOAD, not at the epoch. Left at 0.0 the very first check
# reads as decades overdue and grabs before anything has happened.
_last_grab = [time.time()]         # when the grab command last went out


def grab_the_loot(reason):
    """Say the grab command, if the shard will have heard the last one.

    True if anything was said.

    THE FLOOR IS NOT POLITENESS. The shard takes this every 3 seconds and
    throws away anything faster, so a second grab inside that window is a
    command that does nothing - and the loot it was for stays on the floor
    until something else asks again.
    """
    if not LOOT_ENABLED or not LOOT_COMMAND:
        return False
    if (time.time() - _last_grab[0]) * 1000.0 < GRAB_MIN_GAP_MS:
        return False
    if not say(LOOT_COMMAND):
        return False
    _last_grab[0] = time.time()
    log("Said %r (%s)." % (LOOT_COMMAND, reason))
    Misc.Pause(LOOT_PAUSE_MS)
    return True


def grab_is_due():
    """Has GRAB_EVERY_MS passed since the last one?"""
    if GRAB_EVERY_MS <= 0:
        return False
    return (time.time() - _last_grab[0]) * 1000.0 >= GRAB_EVERY_MS


def item_name(item):
    try:
        return (getattr(item, "Name", "") or "").strip()
    except Exception:
        return ""


def item_text(item):
    """The tooltip as one lowercase string, or "" if it will not load."""
    try:
        Items.WaitForProps(item, 1000)
        lines = Items.GetPropStringList(item) or []
    except Exception:
        return ""
    return " ".join(str(line) for line in lines).lower()


def describes_a_net(item):
    """Does this item's name or tooltip mark it as the net we want?

    BOTH are checked because the Item Inspector showed the words in both
    places - Name "a special fishing net" and the first Attributes line "A
    Special Fishing Net" - and a shard that drops one of them should not
    quietly stop this working.
    """
    if not NET_NAME_WORDS:
        return True
    name = item_name(item).lower()
    text = item_text(item)
    for word in NET_NAME_WORDS:
        needle = word.strip().lower()
        if needle and (needle in name or needle in text):
            return True
    return False


def pack_items():
    pack = Player.Backpack
    if pack is None:
        return []
    try:
        return list(Items.FindAllByID(NET_ID, NET_HUE, pack.Serial,
                                      False, False) or [])
    except Exception:
        return []


def find_nets():
    """Every net in the pack that passes the name check."""
    return [i for i in pack_items() if describes_a_net(i)]


def still_held(serial):
    """Is that exact item still in the pack?

    THIS IS THE WHOLE OF HOW A BAD SPOT IS FOUND. A net the server refuses is
    not consumed, so it is still here afterwards.
    """
    pack = Player.Backpack
    if pack is None:
        return False
    try:
        item = Items.FindBySerial(serial)
    except Exception:
        return False
    if item is None:
        return False
    try:
        return int(item.RootContainer) == int(pack.Serial)
    except Exception:
        # No RootContainer on this build: fall back to "does it still exist".
        return True


def health_pct():
    try:
        most = int(Player.HitsMax) or 1
        return int(Player.Hits) * 100 // most
    except Exception:
        return 100


def should_stop():
    """A reason to end the run, or "" to carry on."""
    try:
        if Player.IsGhost:
            return "You are dead."
    except Exception:
        pass
    pct = health_pct()
    if pct < STOP_AT_HEALTH_PCT:
        return ("Health is %d%%, below STOP_AT_HEALTH_PCT (%d) - and this "
                "script does not run away." % (pct, STOP_AT_HEALTH_PCT))
    return ""


# =============================================================================
# SETUP MODE
# =============================================================================

def report_pack():
    """Everything on the net graphic, whether or not it passes the filter.

    This is the whole of setup. It throws nothing and clicks nothing.
    """
    log("SETUP_MODE - nothing will be thrown.", HUE_WARN)
    log("Looking for graphic 0x%04X in your backpack." % NET_ID)

    found = pack_items()
    if not found:
        log("Nothing on that graphic is in your pack. Either the nets are "
            "somewhere else, or 0x%04X is not their graphic - open one with "
            "the Enhanced Item Inspector and read ItemID off it." % NET_ID,
            HUE_BAD)
        return

    matched = 0
    for item in found:
        ok = describes_a_net(item)
        matched += 1 if ok else 0
        log("  0x%08X  id 0x%04X  hue 0x%04X  %-28s %s"
            % (item.Serial, int(item.ItemID), int(item.Hue),
               item_name(item) or "(no name)",
               "WOULD THROW" if ok else "skipped - name does not match"),
            HUE_GOOD if ok else HUE_WARN)

    log("%d of %d would be thrown, %d per volley."
        % (matched, len(found), NETS_PER_VOLLEY),
        HUE_GOOD if matched else HUE_BAD)
    if not matched:
        log("None of them passed the name check. Either widen it or clear "
            "it. Paste-ready, using what is actually in your pack:", HUE_WARN)
        names = sorted(set(item_name(i).lower() for i in found if item_name(i)))
        if names:
            log("    NET_NAME_WORDS = [%s]"
                % ", ".join('"%s"' % n for n in names), HUE_WARN)
        log("    NET_NAME_WORDS = []        # or accept any net on 0x%04X"
            % NET_ID, HUE_WARN)


# =============================================================================
# THROWING
# =============================================================================

_cursor_seen = [None]              # None until the first throw tells us


def aim_points():
    """Every tile a net may be thrown at, nearest first, front then back.

    [(label, x, y, z), ...] - or [] when the aim mode is "ahead", where the
    tiles are never named because TargetExecuteRelative works them out on
    the server's side.

    FRONT IS position + delta * n AND BACK IS position - delta * n. That is
    the whole trick: the heading gives a unit step, so walking it backwards
    is a minus sign rather than a second table to keep right.
    """
    if NET_AIM_MODE != "around":
        return []
    try:
        here = Player.Position
        x, y, z = int(here.X), int(here.Y), int(here.Z)
        facing = str(Player.Direction)
    except Exception as err:
        log("Cannot read your position or facing (%r) - falling back to "
            "throwing straight ahead." % err, HUE_WARN)
        return []

    delta = DIRECTION_DELTA.get(facing)
    if delta is None:
        log("Razor calls your facing %r, which is not one of the eight this "
            "script knows - throwing straight ahead instead." % facing,
            HUE_WARN)
        return []

    dx, dy = delta
    points = []
    for step in NET_OFFSETS:
        points.append(("%d ahead" % step, x + dx * step, y + dy * step, z))
    for step in NET_OFFSETS:
        points.append(("%d behind" % step, x - dx * step, y - dy * step, z))
    return points


def throw_net(net, place):
    """Double-click one net and aim it at `place`.

    `place` is an int under "ahead" - tiles along your facing - or an
    (label, x, y, z) tuple under "around".

    True once the net has left the pack, which is the only proof the server
    accepted the spot.

    EVERY CURSOR GOES THROUGH A CANCEL FIRST. A cursor left over from
    something else is answered by the next TargetExecute, which would send
    this net somewhere nobody asked for.
    """
    serial = int(net.Serial)
    try:
        Target.Cancel()
    except Exception:
        pass
    Misc.Pause(100)

    Items.UseItem(serial)
    Misc.Pause(NET_SETTLE_MS)

    if Target.WaitForTarget(NET_TARGET_MS, True):
        if _cursor_seen[0] is None:
            log("The net asks for a target - aiming it at tiles around you. "
                "Stand where there is open water.", HUE_GOOD)
            _cursor_seen[0] = True
        if isinstance(place, tuple):
            _label, x, y, z = place
            Target.TargetExecute(x, y, z)
        else:
            Target.TargetExecuteRelative(Player.Serial, place)
    else:
        if _cursor_seen[0] is None:
            log("The net opens no target cursor on this shard - it goes in "
                "where you stand, so NET_OFFSETS is not used.", HUE_GOOD)
            _cursor_seen[0] = False

    Misc.Pause(NET_GONE_MS)
    return not still_held(serial)


def place_name(place):
    """"3 ahead" / "4 behind", or "3 tiles out" under the simple mode."""
    if isinstance(place, tuple):
        return place[0]
    return "%s tiles out" % place


def throw_volley(start):
    """Throw up to NETS_PER_VOLLEY nets, each at a different offset.

    Answers (how many went out, the offset to start the next volley from,
    whether a net was refused everywhere).

    `start` rotates so consecutive volleys do not all begin on the same tile.
    """
    # UNDER "around" THESE ARE TILES, front then back; under "ahead" they
    # are plain distances. Everything below treats them as opaque places,
    # so the two modes share one loop.
    offsets = aim_points() or (list(NET_OFFSETS) or [3])
    thrown = 0
    stuck = False

    # TWO NETS MUST NOT LAND ON ONE TILE, which is the whole of "different
    # valid locations". Rotating the start is not enough on its own: the
    # moment a spot is refused, the next net walks onto a tile an earlier
    # one already took. Found by rendering a run with two bad offsets -
    # three of the four nets went to the same place.
    used = set()
    # AND A TILE REFUSED ONCE IS REFUSED FOR THE WHOLE VOLLEY. Land does not
    # become water between throws, so re-trying it costs a wasted
    # double-click and a NET_GONE_MS wait per net.
    refused = set()

    for n in range(NETS_PER_VOLLEY):
        if should_stop():
            break
        nets = find_nets()
        if not nets:
            break

        # BETWEEN EVERY NET, which is what "continue throwing nets" means.
        # The first sighting casts here, and the throwing carries straight
        # on afterwards.
        fight_tick()

        net = nets[0]
        placed = False
        for step in range(len(offsets)):
            offset = offsets[(start + n + step) % len(offsets)]
            if offset in used or offset in refused:
                continue
            if throw_net(net, offset):
                thrown += 1
                placed = True
                used.add(offset)
                log("net %d/%d away, %s - %d left in the pack."
                    % (n + 1, NETS_PER_VOLLEY, place_name(offset),
                       len(nets) - 1))
                break
            refused.add(offset)
            log("%s was refused - trying another spot." % place_name(offset),
                HUE_WARN)

        if not placed:
            # Nowhere left this volley. If EVERY offset was refused there is
            # nowhere valid at all and the run should stop; if the good ones
            # are simply all taken, the volley is just short and the next one
            # starts over with a clean slate.
            if len(refused) >= len(offsets):
                stuck = True
            elif used:
                log("No unused spot left - %d net(s) this volley." % thrown,
                    HUE_WARN)
            else:
                stuck = True
            break
        Misc.Pause(NET_THROW_PAUSE_MS)

    return thrown, (start + max(1, thrown)) % max(1, len(offsets)), stuck


# =============================================================================
# WHAT CAME UP, AND BURNING IT
# =============================================================================

def monsters_near():
    """Hostile mobiles in range. Pets and blues are never in this list."""
    try:
        scan = Mobiles.Filter()
        scan.Enabled = True
        scan.RangeMax = MONSTER_RANGE          # never leave this unset
        scan.IgnorePets = True
        for notoriety in MONSTER_NOTORIETY:
            scan.Notorieties.Add(notoriety)
        found = list(Mobiles.ApplyFilter(scan) or [])
    except Exception as err:
        log("monster scan failed: %r" % err, HUE_WARN)
        return []

    if not MONSTER_WORDS:
        return found

    wanted = []
    for mob in found:
        name = (getattr(mob, "Name", "") or "").lower()
        for word in MONSTER_WORDS:
            if word.strip().lower() in name:
                wanted.append(mob)
                break
    return wanted
def cast_fight_spell():
    """Wildfire, centred on the caster. True if a cursor was answered."""
    if not FIGHT_ENABLED:
        return False
    try:
        Target.Cancel()
    except Exception:
        pass
    Misc.Pause(100)

    school = (FIGHT_SCHOOL or "spellweaving").strip().lower()
    try:
        if school == "spellweaving":
            Spells.CastSpellweaving(FIGHT_SPELL)
        elif school == "mysticism":
            Spells.CastMysticism(FIGHT_SPELL)
        elif school == "magery":
            Spells.CastMagery(FIGHT_SPELL)
        else:
            log("FIGHT_SCHOOL %r is not one this script knows "
                "(spellweaving / magery / mysticism)." % FIGHT_SCHOOL,
                HUE_BAD)
            return False
    except Exception as err:
        log("Casting %s raised %r - is the skill and the focus there?"
            % (FIGHT_SPELL, err), HUE_BAD)
        return False

    # WaitForTargetOrFizzle, NOT WaitForTarget. The plain one sits out the
    # WHOLE delay when a spell fizzles - ten seconds of nothing, every time,
    # and Spellweaving fizzles plenty. This returns as soon as the fizzle is
    # seen. docs/razor-enhanced-api-cheatsheet.md says so in as many words.
    if not Target.WaitForTargetOrFizzle(FIGHT_TARGET_MS, False):
        log("No cursor for %s - out of mana, or it fizzled." % FIGHT_SPELL,
            HUE_WARN)
        try:
            Target.Cancel()
        except Exception:
            pass
        return False

    # CENTRED ON YOU. The spell wants your own character, not the monster.
    Target.TargetExecute(Player.Serial)
    Misc.Pause(CAST_SETTLE_MS)
    return True


_last_cast = [0.0]                 # when Wildfire last went off
_enemies_up = [False]              # was anything hostile there last tick


def fire_is_burning():
    """Is the last Wildfire still going?

    FIGHT_SPELL_LASTS_MS is deliberately SHORTER than the spell really
    lasts, so the next cast overlaps the tail of the last one and nothing
    gets a gap to live in.
    """
    if FIGHT_SPELL_LASTS_MS <= 0:
        return False
    return (time.time() - _last_cast[0]) * 1000.0 < FIGHT_SPELL_LASTS_MS


def fight_tick():
    """One look at the water, between nets. True if it cast.

    THE WHOLE OF THE FIGHT NOW. There is no fighting phase: this is called
    between every net, so the throwing never stops for it.

      first sighting      cast AT ONCE. Not on the next tick and not in
                          eight seconds - the thing has just surfaced on
                          top of you.
      still up            cast again once the fire has burnt down.
      gone                say the grab command. On the EDGE, so it is said
                          once per fight rather than once per lap, and only
                          when there is actually something to collect.
    """
    here = monsters_near()

    # THE CADENCE, whatever else is happening. Most of what a net raises is
    # not hostile and never triggers the edge below, and collecting that is
    # the whole point of the command.
    if grab_is_due():
        grab_the_loot("every %.0fs" % (GRAB_EVERY_MS / 1000.0))

    if not here:
        if _enemies_up[0]:
            _enemies_up[0] = False
            log("The water is clear.", HUE_GOOD)
            grab_the_loot("the water cleared")
        return False

    first = not _enemies_up[0]
    _enemies_up[0] = True
    if first:
        name = (getattr(here[0], "Name", "") or "something").strip()
        log("%s came up - casting %s." % (name or "something", FIGHT_SPELL),
            HUE_WARN)
    elif fire_is_burning():
        return False

    if cast_fight_spell():
        _last_cast[0] = time.time()
        return True
    # A fizzle must not count as a cast, or the clock would sit out the
    # whole burn window having put no fire down at all.
    return False


def finish_fight():
    """Hold the ground until the water is clear, after the nets run out.

    Without this the run ended the moment the pack emptied - walking away
    from whatever the last net raised, mid-fight.
    """
    waited = 0
    while waited < WATCH_MS:
        if should_stop():
            return
        if not monsters_near():
            if _enemies_up[0]:
                _enemies_up[0] = False
                log("The water is clear.", HUE_GOOD)
                grab_the_loot("the water cleared")
            return
        fight_tick()
        Misc.Pause(WATCH_POLL_MS)
        waited += WATCH_POLL_MS
    log("Still something up after %.0fs - leaving it."
        % (WATCH_MS / 1000.0), HUE_WARN)
# =============================================================================
# MAIN
# =============================================================================

def is_stop_request(err):
    """Did the user press Stop, rather than the script failing?

    Razor aborts the script's thread, and IronPython surfaces that .NET
    ThreadAbortException to Python as a plain SystemError. A blanket except
    catches it and would write a crash report for a completely normal stop.
    """
    text = "%r %s" % (err, err)
    return "Thread was being aborted" in text


def hand_over():
    """Start AFTER_NETS_SCRIPT. True only if it was seen running.

    FIRE AND FORGET - the same convention RuneCraftAndStore.py uses for its
    perk tracker. Razor runs it alongside, and this script is finished
    anyway, so nothing waits for it.

    THE SILENT NO-OP IS THE THING TO GUARD AGAINST. Misc.ScriptRun() takes
    the name as the Scripting tab lists it; a script that has never been
    added to that list is not found, the call returns, and the journal's
    last line would be a hand-over that did not happen.

    A QUIET RESULT IS NOT PROOF OF FAILURE, and is not reported as one: a
    short script can be finished inside the wait. It names the Scripting
    tab as the usual reason and leaves the conclusion to the reader.
    """
    name = (AFTER_NETS_SCRIPT or "").strip()
    if not name:
        return False

    try:
        if Misc.ScriptStatus(name):
            # ALREADY UP, so starting it again is at best a duplicate. The
            # perk tracker's convention, for the same reason.
            log("%s is already running - leaving it to it." % name, HUE_GOOD)
            return True
        log("Out of nets - handing over to %s." % name, HUE_GOOD)
        Misc.ScriptRun(name)
    except Exception as problem:
        log("Could not start %s: %r" % (name, problem), HUE_BAD)
        return False

    Misc.Pause(AFTER_NETS_WAIT_MS)
    try:
        running = Misc.ScriptStatus(name)
    except Exception:
        running = False
    if running:
        log("%s is running." % name, HUE_GOOD)
        return True
    log("%s does not show as running %.1fs after starting it. If it has "
        "finished already that is fine; if nothing happened, the usual "
        "reason is that it is not in Razor's Scripting tab list - "
        "Misc.ScriptRun finds a script by the name on that list, not by "
        "the file in the folder."
        % (name, AFTER_NETS_WAIT_MS / 1000.0), HUE_WARN)
    return False


def preflight():
    log("NetFarmer %s - nets in, Wildfire out." % SCRIPT_VERSION, HUE_GOOD)

    if Player.Backpack is None:
        log("No backpack - nothing to do.", HUE_BAD)
        return False

    # COUNT THE TILES, NOT THE DISTANCES. Under "around" each distance is
    # two tiles - one in front, one behind - so six distances carry a
    # volley of ten. Comparing distances to nets warned about a problem
    # that was not there.
    places = (2 * len(NET_OFFSETS) if NET_AIM_MODE == "around"
              else len(NET_OFFSETS))
    if places < NETS_PER_VOLLEY:
        log("There are %d tile(s) to throw at but a volley is %d nets, so "
            "it will come up short. Add more to NET_OFFSETS, or lower "
            "NETS_PER_VOLLEY." % (places, NETS_PER_VOLLEY), HUE_WARN)

    nets = find_nets()
    if not nets:
        log("No special fishing nets in your pack. Put some in and run it "
            "again, or run once with SETUP_MODE = True to see what IS "
            "there.", HUE_BAD)
        return False

    log("%d net(s) in the pack, %d per volley."
        % (len(nets), NETS_PER_VOLLEY), HUE_GOOD)
    if FIGHT_ENABLED:
        log("Throwing %d at a time and checking the water between each "
            "one. %s goes off the moment something surfaces, then every "
            "%.0fs while it is still up."
            % (NETS_PER_VOLLEY, FIGHT_SPELL,
               FIGHT_SPELL_LASTS_MS / 1000.0))
    else:
        # ITS OWN else NOW. This line was hanging off LOOT_ENABLED, so
        # switching the GRAB off announced that no fire would be cast and
        # switching the FIRE off said nothing at all - which is the one
        # that matters, since what Wildfire does to what surfaces is the
        # whole point of throwing the nets.
        log("FIGHT_ENABLED is off - nets only, nothing will be cast.",
            HUE_WARN)
    if LOOT_ENABLED:
        log("%r every %.0fs, and whenever the water clears - never closer "
            "together than %.0fs, which is all the shard will take."
            % (LOOT_COMMAND, GRAB_EVERY_MS / 1000.0,
               GRAB_MIN_GAP_MS / 1000.0))
    else:
        log("LOOT_ENABLED is off - nothing will be said, so whatever comes "
            "up stays where it falls.", HUE_WARN)
    if (AFTER_NETS_SCRIPT or "").strip():
        log("When the nets run out it will start %s."
            % AFTER_NETS_SCRIPT.strip())
    return True


def run():
    thrown = 0
    volleys = 0
    start = 0
    quiet = 0
    # Restarted, so the cadence counts from this run rather than from
    # whenever the module happened to load.
    _last_grab[0] = time.time()

    while True:
        stop = should_stop()
        if stop:
            alert("%s Stopping after %d net(s)." % (stop, thrown))
            return

        if not find_nets():
            log("No nets left. %d thrown over %d volley(s)."
                % (thrown, volleys), HUE_GOOD)
            # DO NOT WALK AWAY MID-FIGHT. The last net may have raised
            # something that is still on you.
            finish_fight()
            # AND ONE LAST GRAB, because the cadence will not come round
            # again and whatever the last volley raised is still lying
            # there. Forced past the cadence, not past the shard's floor.
            _last_grab[0] = 0.0
            grab_the_loot("last one")
            # LAST OF ALL, and only here. The grab above is what puts the
            # bottles in the pack, so handing over before it would start
            # the opener on a pack that is still missing the last volley's
            # worth.
            hand_over()
            return

        went, start, stuck = throw_volley(start)
        thrown += went
        if went:
            volleys += 1

        if stuck:
            where = ("in front of or behind you" if NET_AIM_MODE == "around"
                     else "in front of you")
            alert("A net would not throw at any of the %d tile(s) it tried. "
                  "There is nowhere valid %s - move to open water and start "
                  "it again. %d net(s) thrown."
                  % (len(aim_points()) or len(NET_OFFSETS), where, thrown))
            return

        if not went:
            # Nothing went out and nothing refused: the pack emptied mid
            # volley, or a stop condition landed. Either is handled at the
            # top of the loop.
            #
            # BELT AND BRACES. Every path that reaches here should have set
            # `stuck` or emptied the pack, so this counter should never run
            # out - but this loop is unattended and the one thing it must
            # never do is spin for ever. A mutation run proved that is
            # reachable the moment the "did the net actually leave?" check
            # stops being believed.
            quiet += 1
            if quiet >= 3:
                alert("Three volleys in a row threw nothing and nothing was "
                      "refused. Something is wrong that this script cannot "
                      "name - stopping rather than looping. %d net(s) "
                      "thrown." % thrown)
                return
            continue
        quiet = 0

        # NO WATCHING PHASE. fight_tick() runs between every net, so the
        # fire and the throwing happen together instead of taking turns.
        # The loop goes straight round to the next volley.


def main():
    """The whole run, with Stop told apart from a real failure.

    The try/except lives IN HERE rather than wrapped around the call at the
    bottom of the file, so the offline tests can exec this module, strip the
    one bare `main()` line, and call the real functions without the script
    starting itself.
    """
    try:
        if SETUP_MODE:
            report_pack()
            return
        if not preflight():
            return
        run()
    except Exception as problem:
        if is_stop_request(problem):
            log("Stopped.", HUE_WARN)
            return
        log("CRASHED: %r" % problem, HUE_BAD)
        raise


main()
