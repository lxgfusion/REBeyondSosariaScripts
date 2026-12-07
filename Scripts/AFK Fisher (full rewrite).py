"""AFK Fisher - fishes from a boat and empties the catch into storage keys.

Based on "Eclipse Fishing Tourney Fisher" by Hand. Rewritten to store into two
keys instead of one, and to answer their context menus by LABEL rather than by
a hardcoded position.

    Fisherman's Haul       takes the fish
    Treasure Hunter's Storage   takes fishing nets and treasure maps

Both work the same way: single-click the key, then pick the entry that pulls
everything it accepts out of your backpack. That entry reads "Refill from
stock" on this shard - confirmed against the three storage keys harvest_runner
already drives - so ONE click empties the pack of everything that key wants.
The original stored fish by opening the context menu once PER FISH, which is
the same deposit repeated N times.

NOTE: this script calls Journal.Clear(). It wipes your journal.

Run it from a boat with a fishing pole equipped, standing still.
"""

from System.Collections.Generic import List

import time


SCRIPT_VERSION = "2026-08-22.1"


# =============================================================================
# CONFIG - SHARD-SPECIFIC. Fill this in first; nothing below usually changes.
# =============================================================================

# Your character's serial. The fishing cast is aimed relative to it.
PLAYER_SERIAL = 0x003A0836

# ---------------------------------------------------------------------------
# STORAGE KEYS
#
# Single-clicked and answered with CONTEXT. Each one takes everything it
# accepts out of the pack in a single reply, so it is clicked ONCE per store,
# not once per item.
#
#   serial   Exact serial. Used first - these never move, so it is the reliable
#            way to find them.
#   id/hue   Fallback if the key is ever replaced. hue -1 accepts any colour.
#   names    Name check on the id/hue fallback, so two keys sharing a graphic
#            do not get confused for one another.
#   context  Menu entries to try, in order, BEFORE the shared CONTEXT below.
#            Leave empty unless this key words its entry differently.
#   ids      Pack graphics that belong in this key. EMPTY MEANS "always offer",
#            which is the safe default - the key decides what it takes, so an
#            incomplete list here would strand items rather than mis-file them.
#            Fill it only to skip pointless clicks; see report_pack_ids().
# ---------------------------------------------------------------------------
STORAGE_KEYS = [
    {
        "label": "Fisherman's Haul",
        "enabled": True,
        "serial": 0x41130E20,
        "id": 0,                 # not inspected yet - serial is what finds it
        "hue": -1,
        "names": ["fisherman", "haul", "storage", "key"],
        "context": [],
        # The fish the original script listed. Used to decide whether the key
        # is worth clicking, and - importantly - to protect them from the trash.
        "ids": [0x09CC, 0x4306, 0x4303, 0x4307, 0x44C5, 0x44C6, 0x44C3],
    },
    {
        # Enhanced Item Inspector, 2026-08-22:
        #   Name        Treasure Hunter's Storage
        #   Serial      0x416AF4DF
        #   ItemID      0xA321
        #   Color       0x0000
        #   Container   0x4133A297   (a bag inside the pack)
        #   Root        0x41D40F58   (the backpack itself - see CLAUDE.md, this
        #                             shard returns the BACKPACK's serial here,
        #                             not the player's)
        #   Movable Yes, Ground No, Blessed, Weight 1 Stone
        "label": "Treasure Hunter's Storage",
        "enabled": True,
        "serial": 0x416AF4DF,
        "id": 0xA321,
        "hue": 0x0000,
        "names": ["treasure hunter", "treasure", "storage", "key"],
        "context": [],
        # LEFT EMPTY DELIBERATELY. Net and map graphics have not been inspected
        # on this shard, and guessing them is the one mistake that costs
        # something: a net whose id is not listed would never be offered to the
        # key, and would then be indistinguishable from one the key refused.
        # Empty means the key is offered every store, which is correct and
        # costs one extra click. Run with REPORT_PACK_IDS on once and paste the
        # real graphics here if you want to save that click.
        "ids": [],
    },
]

# The menu entry that pushes the pack into the key. Tried after any per-key
# "context" list above. Exact match first, then a guarded substring.
CONTEXT = ["Refill from stock", "Fill from backpack"]

# Never answered, whatever it matches. These menus sit next to entries that
# destroy or spend things.
CONTEXT_NEVER = ["buy", "sell", "bribe", "empty", "destroy", "delete",
                 "release", "dye", "rename"]

# ---------------------------------------------------------------------------
# TRASH
# ---------------------------------------------------------------------------
# Bag that junk is dragged into. Set to 0 to never trash anything.
TRASH_SERIAL = 0x4226C3E4

# Graphics binned on sight.
#
# ANYTHING ALSO LISTED IN A KEY'S "ids" IS REFUSED - see junk_ids(). The
# original lists 0x44C3 in BOTH the fish list and the junk list, so a fish the
# haul key had not yet taken was dragged to the trash. That is a real loss and
# it is silent.
TRASH_IDS = [0x1711, 0x170B, 0x0DD6, 0x44C4, 0x44C3, 0x170D]

# ---------------------------------------------------------------------------
# HOW LONG TO RUN
# ---------------------------------------------------------------------------
# 0 means run until you stop it, which is what "AFK" usually wants.
#
# The original read Timer.Create("Fish", 92760000, ...) under a comment saying
# "Runs for 46 minutes". 92,760,000 ms is 25.8 HOURS; 46 minutes is 2,760,000.
# The two never agreed, so neither number is repeated here - set what you mean.
RUN_MINUTES = 0

# ---------------------------------------------------------------------------
# TIMINGS (milliseconds)
# ---------------------------------------------------------------------------
CAST_SETTLE_MS = 400        # after using the pole, before the target cursor
CAST_WAIT_MS = 8500         # how long a cast takes to resolve
TARGET_TIMEOUT_MS = 2000
CAST_DISTANCE = 3           # tiles ahead of the character
CONTEXT_TIMEOUT_MS = 10000
CONTEXT_SETTLE_MS = 600
STORE_SETTLE_MS = 1200      # after a key takes the load
MOVE_PAUSE_MS = 1000        # drag rate limit
STEP_PAUSE_MS = 500
POLL_MS = 500

# Tiles the boat moves when the fish stop biting.
BOAT_STEPS = 8
BOAT_COMMAND = "Forward one"
BOAT_SAY_HUE = 37

# ---------------------------------------------------------------------------
# COMBAT
# ---------------------------------------------------------------------------
# Wildfire is centred on you, so it targets the player. Set False to ignore
# whatever surfaces instead of fighting it.
FIGHT_ENABLED = True
FIGHT_SPELL = "Wildfire"
FIGHT_TIMEOUT_MS = 10000

# Print every unrecognised graphic in the pack at startup and at each store, so
# the net and map ids can be read off the game rather than guessed.
REPORT_PACK_IDS = True

# ---------------------------------------------------------------------------
# SERVER MESSAGES
#
# Substrings, matched case-insensitively against new journal lines only.
# ---------------------------------------------------------------------------
MSG_NOT_BITING = "biting here"      # "There are no fish biting here."
MSG_TROUBLE = "uh oh"               # "Uh oh! That doesn't look like a fish!"

HUE_INFO = 90
HUE_GOOD = 68
HUE_WARN = 43
HUE_BAD = 33


# =============================================================================
# HELPERS
# =============================================================================

def log(message, hue=HUE_INFO):
    Misc.SendMessage("[Fish] %s" % message, hue, True)


def as_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def junk_ids():
    """Trash graphics, minus anything a storage key wants.

    A graphic in both lists is a graphic that gets thrown away whenever the key
    has not already taken it. 0x44C3 ships in both, so this is not theoretical.
    """
    keep = set()
    for key in STORAGE_KEYS:
        for graphic in key.get("ids") or []:
            keep.add(as_int(graphic))
    return [g for g in (as_int(x) for x in TRASH_IDS) if g not in keep]


def pack_contents():
    """The backpack's contents, re-read rather than trusted.

    Contains is a snapshot taken when the container was opened, so once items
    are spent, merged or restacked it goes stale and things drop out of it -
    which reads as "the pack is empty" and stops the script storing anything.
    """
    backpack = Player.Backpack
    if backpack is None:
        return []
    for _ in range(3):
        try:
            Items.WaitForContents(backpack, 2000)
        except Exception:
            pass
        contents = list(getattr(backpack, "Contains", None) or [])
        if contents:
            return contents
        Misc.Pause(200)
    return []


def item_name(item):
    try:
        return (getattr(item, "Name", "") or "").strip()
    except Exception:
        return ""


def find_key(key):
    """The key's item, by serial first and graphic second, or None."""
    serial = as_int(key.get("serial"))
    if serial:
        item = Items.FindBySerial(serial)
        if item is not None:
            return item

    graphic = as_int(key.get("id"))
    if not graphic:
        return None
    hue = as_int(key.get("hue", -1), -1)
    backpack = Player.Backpack
    if backpack is None:
        return None
    try:
        found = Items.FindAllByID(graphic, hue, backpack.Serial, -1, False)
    except Exception:
        found = []

    # The graphic alone is not enough - two keys can share one. The name is
    # what tells them apart, exactly as it does in harvest_runner.
    names = [n.lower() for n in (key.get("names") or [])]
    for item in list(found or []):
        if not names:
            return item
        lowered = item_name(item).lower()
        if any(n in lowered for n in names):
            return item
    return None


def context_is_blocked(label):
    lowered = (label or "").strip().lower()
    return any(bad in lowered for bad in CONTEXT_NEVER)


def context_select(entity, wanted, label_for_log):
    """Open a context menu and pick the first configured entry.

    EXACT match first and always honoured - it was configured deliberately.
    Only then a substring match, which refuses anything on CONTEXT_NEVER.

    The real label is what goes back to ContextReply, never the search string,
    and never a position: the original sent index 2, which is whatever happens
    to be third on the menu that day.
    """
    try:
        entries = Misc.WaitForContext(entity, CONTEXT_TIMEOUT_MS, False)
    except Exception as err:
        log("%s: context menu raised %r." % (label_for_log, err), HUE_WARN)
        return False
    if not entries:
        log("%s gave no context menu." % label_for_log, HUE_WARN)
        return False

    labels = []
    for entry in entries:
        text = getattr(entry, "Entry", None)
        labels.append(text if text is not None else str(entry))
    log("%s menu: %s" % (label_for_log, " | ".join(labels)))

    def reply(label):
        Misc.Pause(100)
        Misc.ContextReply(entity, label)
        Misc.Pause(CONTEXT_SETTLE_MS)
        return True

    for want in wanted:
        target = want.strip().lower()
        for label in labels:
            if (label or "").strip().lower() == target:
                return reply(label)

    for want in wanted:
        target = want.strip().lower()
        if not target:
            continue
        for label in labels:
            if target in (label or "").lower():
                if context_is_blocked(label):
                    log("Refusing '%s' - it is on CONTEXT_NEVER." % label,
                        HUE_WARN)
                    continue
                return reply(label)

    log("%s has no entry matching %s - it offers: %s"
        % (label_for_log, wanted, " | ".join(labels)), HUE_BAD)
    return False


def count_in_pack(graphics, contents=None):
    """How many items in the pack carry one of these graphics."""
    if not graphics:
        return 0
    wanted = set(as_int(g) for g in graphics)
    if contents is None:
        contents = pack_contents()
    return sum(1 for item in contents if as_int(item.ItemID) in wanted)


def store_all(contents=None):
    """Offer the pack to every enabled key. Returns how many keys took a load.

    ONE reply per key. "Refill from stock" empties the pack of everything that
    key accepts in a single action, so clicking once per item - which is what
    the original did for fish - is the same deposit repeated.
    """
    if contents is None:
        contents = pack_contents()

    used = 0
    for key in STORAGE_KEYS:
        if not key.get("enabled", True):
            continue
        label = key.get("label", "key")

        graphics = key.get("ids") or []
        if graphics and not count_in_pack(graphics, contents):
            continue          # nothing of its own in the pack; do not click it

        item = find_key(key)
        if item is None:
            log("%s NOT FOUND (serial 0x%X, id 0x%04X). Nothing of its will be "
                "stored." % (label, as_int(key.get("serial")),
                             as_int(key.get("id"))), HUE_WARN)
            continue

        wanted = list(key.get("context") or []) + list(CONTEXT)
        if context_select(item, wanted, label):
            used += 1
            Misc.Pause(STORE_SETTLE_MS)
            left = count_in_pack(graphics) if graphics else 0
            if graphics and left:
                log("%s still has %d of its own in the pack - check its menu "
                    "entry (%s)." % (label, left, "/".join(wanted)), HUE_WARN)
            else:
                log("%s took the load." % label, HUE_GOOD)

    if not used:
        log("No storage key took anything. Tried: %s."
            % ", ".join(k.get("label", "?") for k in STORAGE_KEYS
                        if k.get("enabled", True)), HUE_WARN)
    return used


def report_pack_ids(contents=None):
    """Name every pack graphic no key claims and nothing trashes.

    This is how the net and map ids get filled in - read off the game rather
    than guessed. A guessed graphic that is wrong strands the item silently.
    """
    if not REPORT_PACK_IDS:
        return
    if contents is None:
        contents = pack_contents()

    claimed = set()
    for key in STORAGE_KEYS:
        for graphic in key.get("ids") or []:
            claimed.add(as_int(graphic))
    for graphic in TRASH_IDS:
        claimed.add(as_int(graphic))
    for key in STORAGE_KEYS:
        claimed.add(as_int(key.get("serial")))

    unknown = {}
    for item in contents:
        graphic = as_int(item.ItemID)
        if graphic in claimed or as_int(item.Serial) in claimed:
            continue
        entry = unknown.setdefault(graphic, {"count": 0, "name": ""})
        entry["count"] += 1
        if not entry["name"]:
            entry["name"] = item_name(item)

    if not unknown:
        return
    log("Pack graphics no key claims (paste the ones you want into a key's "
        "\"ids\"):", HUE_INFO)
    for graphic in sorted(unknown):
        info = unknown[graphic]
        log("    0x%04X  x%-3d  %s" % (graphic, info["count"],
                                       info["name"] or "(no name)"), HUE_INFO)


def trash_junk():
    """Drag junk into the trash bag. Never touches anything a key wants."""
    if not TRASH_SERIAL:
        return 0
    graphics = set(junk_ids())
    if not graphics:
        return 0
    binned = 0
    for item in pack_contents():
        if as_int(item.ItemID) not in graphics:
            continue
        try:
            Items.Move(item, TRASH_SERIAL, -1)
        except Exception as err:
            log("Could not bin 0x%04X: %r" % (as_int(item.ItemID), err),
                HUE_WARN)
            continue
        binned += 1
        Misc.Pause(MOVE_PAUSE_MS)
    if binned:
        log("binned %d junk item(s)" % binned)
    return binned


def cast_line():
    """Use the equipped pole and cast CAST_DISTANCE tiles ahead."""
    pole = Player.GetItemOnLayer("RightHand")
    if pole is None:
        log("Nothing in your right hand - equip a fishing pole.", HUE_BAD)
        return False

    # Every cursor goes through a cancel first. A leaked cursor is answered by
    # the NEXT TargetExecute, so the cast silently goes nowhere.
    Target.Cancel()
    Misc.Pause(100)

    Items.UseItem(pole)
    Misc.Pause(CAST_SETTLE_MS)
    if not Target.WaitForTarget(TARGET_TIMEOUT_MS, True):
        log("No target cursor for the cast.", HUE_WARN)
        Target.Cancel()
        return False
    Target.TargetExecuteRelative(PLAYER_SERIAL, CAST_DISTANCE)
    return True


def move_boat():
    log("no fish here - moving %d tile(s)" % BOAT_STEPS)
    for _ in range(BOAT_STEPS):
        Player.ChatSay(BOAT_SAY_HUE, BOAT_COMMAND)
        Misc.Pause(STEP_PAUSE_MS)


def fight():
    if not FIGHT_ENABLED:
        return
    log("something surfaced - casting %s" % FIGHT_SPELL, HUE_WARN)
    Target.Cancel()
    Misc.Pause(100)
    Spells.CastSpellweaving(FIGHT_SPELL)
    if Target.WaitForTarget(FIGHT_TIMEOUT_MS, False):
        Target.TargetExecute(PLAYER_SERIAL)
    else:
        log("No cursor for %s." % FIGHT_SPELL, HUE_WARN)
    Misc.Pause(CAST_SETTLE_MS)


# ---------------------------------------------------------------------------
# Journal
#
# A timestamp cursor, not Search + Clear. Search scans the WHOLE buffer, so one
# "no fish biting here" keeps matching every pass until something clears it -
# which is why the original had to Clear() after each branch and still risked
# reacting twice to one line.
# ---------------------------------------------------------------------------
_cursor = [0.0]


def prime_journal():
    _cursor[0] = time.time()
    Journal.Clear()


def new_lines():
    try:
        entries = Journal.GetJournalEntry(_cursor[0])
    except Exception:
        return []
    out = []
    for entry in list(entries or []):
        stamp = getattr(entry, "Timestamp", None)
        if stamp is not None:
            try:
                if float(stamp) > _cursor[0]:
                    _cursor[0] = float(stamp)
            except Exception:
                pass
        text = getattr(entry, "Text", None)
        out.append((text if text is not None else str(entry)) or "")
    return out


def saw(lines, needle):
    target = needle.strip().lower()
    return any(target in (line or "").lower() for line in lines)


def validate():
    ok = True
    log("AFK Fisher %s" % SCRIPT_VERSION, HUE_GOOD)

    if Player.Backpack is None:
        log("No backpack - cannot run.", HUE_BAD)
        ok = False

    enabled = [k for k in STORAGE_KEYS if k.get("enabled", True)]
    if not enabled:
        log("Every storage key is disabled - the pack will just fill up.",
            HUE_WARN)
    for key in enabled:
        label = key.get("label", "?")
        item = find_key(key)
        if item is None:
            log("  %-26s NOT FOUND (serial 0x%X, id 0x%04X)"
                % (label, as_int(key.get("serial")), as_int(key.get("id"))),
                HUE_BAD)
            ok = False
            continue
        graphics = key.get("ids") or []
        log("  %-26s 0x%X, id 0x%04X hue 0x%04X, %s"
            % (label, as_int(item.Serial), as_int(item.ItemID),
               as_int(item.Hue),
               "%d graphic(s) listed" % len(graphics) if graphics
               else "offered every store (no ids listed)"), HUE_GOOD)

    log("menu entries tried, in order: %s" % ", ".join(CONTEXT))

    overlap = sorted(set(as_int(x) for x in TRASH_IDS)
                     - set(junk_ids()))
    if overlap:
        log("REFUSING to trash %s - %s also listed as belonging in a storage "
            "key. Without this they would be binned whenever the key had not "
            "already taken them."
            % (", ".join("0x%04X" % g for g in overlap),
               "it is" if len(overlap) == 1 else "they are"), HUE_WARN)

    if not TRASH_SERIAL:
        log("No trash bag set - junk will pile up in the pack.", HUE_WARN)

    log("running %s" % ("until you stop it" if RUN_MINUTES <= 0
                        else "for %d minute(s)" % RUN_MINUTES))
    return ok


def main():
    if not validate():
        log("Fix the above and run again.", HUE_BAD)
        return

    contents = pack_contents()
    report_pack_ids(contents)

    started = time.time()
    deadline = started + RUN_MINUTES * 60.0 if RUN_MINUTES > 0 else None
    casts = 0

    prime_journal()

    while not Player.IsGhost:
        if deadline is not None and time.time() >= deadline:
            log("time is up after %d cast(s)" % casts, HUE_GOOD)
            break

        lines = new_lines()

        if saw(lines, MSG_TROUBLE):
            fight()
            continue

        if saw(lines, MSG_NOT_BITING):
            move_boat()
            Misc.Pause(POLL_MS)
            contents = pack_contents()
            report_pack_ids(contents)
            store_all(contents)
            trash_junk()
            continue

        if cast_line():
            casts += 1
        Misc.Pause(CAST_WAIT_MS)

    if Player.IsGhost:
        log("You are dead. Stopping.", HUE_BAD)

    # Whatever ended the run, the catch goes into the keys before it stops.
    log("finishing up - storing the last of it")
    store_all()
    trash_junk()
    log("done: %d cast(s) in %.1f min" % (casts, (time.time() - started) / 60.0),
        HUE_GOOD)


main()
