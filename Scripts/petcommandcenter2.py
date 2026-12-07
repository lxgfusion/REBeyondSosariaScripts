"""
Pet Command Center 2 - deploy and shrink your pets by speaking a phrase.
========================================================================

For Razor Enhanced (IronPython 3.4). Target: RunUO/ServUO-derived freeshard.

Say one phrase and every pet statue in your pack is released and told to guard.
Say another and the pets around you are shrunk back into your pack.

    #########################################################################
    ##  NEW HERE? SET  SETUP_MODE = True  BELOW AND RUN THE SCRIPT ONCE.   ##
    ##                                                                    ##
    ##  It looks in your backpack and LISTS what looks like a pet, so you  ##
    ##  can see your own pets before clicking anything. Then either click  ##
    ##  the ones you want or press ESC to take the lot, click your shrink  ##
    ##  tool, and it writes them to a file beside this script:             ##
    ##                                                                    ##
    ##      petcommandcenter2.pets.txt                                    ##
    ##                                                                    ##
    ##  THERE IS NOTHING TO PASTE. The only thing left to do by hand is    ##
    ##  set SETUP_MODE back to False. It checks its own work first, by     ##
    ##  searching your pack with the list it just built and telling you,   ##
    ##  entry by entry, whether it finds anything.                         ##
    #########################################################################

Everything you need to change is in the CONFIG block below, ordered by how
likely you are to change it. Nothing below "END OF CONFIG" needs editing.

What it does
------------
* DEPLOY phrase  - releases each configured pet statue from your backpack,
                   optionally saying something before each one, then issues a
                   single "all guard me" style command.
* RECALL phrase  - finds your tamed/bonded pets nearby and shrinks them with
                   your shrink tool, closest first.

Notes
-----
* Your journal is NOT wiped. This watches for new lines using a timestamp
  cursor, so it reacts once per phrase, ignores anything said before it
  started, and leaves other scripts' journal state alone.
* By default only YOUR OWN speech triggers it, so a passer-by cannot deploy
  your pets by repeating the phrase.
* Shrinking is done with a proper target cursor handshake. A leaked cursor
  silently eats the next target, which is why the tool is re-found and the
  cursor cleared before every single shrink.
* DYEING A PET DYES ITS STATUE, and a statue is found by its ItemID, not its
  colour. A hue written down in the config or the pet file is treated as a
  HINT - it can narrow a choice between two items that share an ItemID, but it
  can never hide one. This is why: the hue used to be passed to Razor as a
  search term, so the first time somebody re-dyed their animals every statue
  they owned was reported "not in your pack" while sitting right there in it.
  Set HUE_MUST_MATCH = True for the old strict behaviour.
* Your pets live in petcommandcenter2.pets.txt next to this script, written by
  SETUP_MODE and readable by you. It wins over the PET_STATUES list below
  whenever it is there. A bad line in it is reported by line number and
  skipped; if the whole file is unreadable the list in here still runs. The
  script never rewrites itself - Razor has it compiled and in memory, and a
  half-finished self-edit would leave no working copy of anything.
"""

import math
import re


SCRIPT_VERSION = "2.1.0"


# #############################################################################
# ##                                                                         ##
# ##                            C O N F I G                                  ##
# ##                                                                         ##
# ##  Section 1 is the only part most people need to touch.                  ##
# ##                                                                         ##
# #############################################################################

# =============================================================================
# 1. FIRST-TIME SETUP  -  turn this on, run once, paste what it prints.
# =============================================================================
#
# With this True the script does NOT listen for commands. Instead it asks you
# to target each pet statue in turn (and then your shrink tool), reads the ID
# and hue off them for you, and prints a ready-made PET_STATUES block.
#
# Copy that block over the one in section 3, set this back to False, and you
# are done. It also writes the same text to a file so you can copy-paste it.

SETUP_MODE = False


# =============================================================================
# 2. YOUR TRIGGER PHRASES  -  what you type in game to set things off.
# =============================================================================
#
# Matching is case-insensitive and matches anywhere in the line, so "Pets Go!"
# and "pets go!" both work. Pick something you will not say by accident.

DEPLOY_PHRASE = "anal demons unite!"     # release the statues, then guard
RECALL_PHRASE = "anal demons return!"    # shrink the pets back into the pack

# Only react to phrases YOU say. Leave True unless you want a guildmate to be
# able to trigger your pets - anyone repeating your phrase would set them off.
ONLY_MY_OWN_SPEECH = True


# =============================================================================
# 3. YOUR PET STATUES
# =============================================================================
#
# YOU PROBABLY DO NOT NEED TO EDIT THIS LIST. Run SETUP_MODE once and it
# writes your pets to a file that sits next to this script:
#
#     petcommandcenter2.pets.txt
#
# That file wins over the list below whenever it exists, so setting your pets
# up never means editing this script at all. Delete the file to come back to
# the list below. Open it in Notepad to rename, reorder or park a pet - it
# explains its own format at the top.
#
# Set PET_FILE to "" if you would rather keep everything in this file.

PET_FILE = "petcommandcenter2.pets.txt"

# ---------------------------------------------------------------------------
# The fallback list, used when there is no pet file.
# ---------------------------------------------------------------------------
#
#   label     Anything you like. It is what shows in the log, so make it
#             recognisable - it is what you see when a pet is missing.
#   id        The item's Item ID.
#   hue       The item's hue, or None for "any hue". Use None if you are not
#             sure: it still matches, it is just less specific. Only set a hue
#             when you carry two different items that share an ID.
#   name      OPTIONAL. Only release items whose tooltip contains this text,
#             matched case-insensitively. SEE THE NOTE ON SHRUNKEN PETS BELOW.
#   count     OPTIONAL. Release at most this many. Default: release EVERY
#             matching item, which is what you normally want.
#   enabled   False parks an entry without deleting it.
#
# Add as many as you like - there is no five-pet limit.
#
# ---------------------------------------------------------------------------
# SHRUNKEN PETS ARE ALL THE SAME ITEM
# ---------------------------------------------------------------------------
# A pet statue has its own ID and hue, so one entry finds one statue. A
# SHRUNKEN pet does not: every shrunken pet on this shard is ItemID 0x2107,
# hue 0x0000, named "a shrunken pet". Ten of them are ten identical items.
#
# So for shrunken pets you do NOT write one entry per pet. Write ONE entry and
# it releases all of them:
#
#     {"enabled": True, "label": "All shrunken pets", "id": 0x2107},
#
# If you only want SOME of them out, tell them apart by the pet's own name,
# which is in the tooltip ("Name: Mike Hawk Breed: TownInvader"):
#
#     {"enabled": True, "label": "Mike Hawk", "id": 0x2107,
#      "name": "Mike Hawk"},
#
# SETUP_MODE writes the right form for you automatically.

PET_STATUES = [
    {"enabled": True, "label": "Pet 1", "id": 0x25AD, "hue": 0x0AB0},
    {"enabled": True, "label": "Pet 2", "id": 0x984A, "hue": 0x0776},
    {"enabled": True, "label": "Pet 3", "id": 0x25A5, "hue": 0x0481},
    {"enabled": True, "label": "Pet 4", "id": 0x429E, "hue": 0x0480},
    {"enabled": True, "label": "Pet 5", "id": 0x25B7, "hue": 0x0AB0},

    # Every shrunken pet in the pack, however many there are.
    {"enabled": True, "label": "Shrunken pets", "id": 0x2107},
]

# ---------------------------------------------------------------------------
# IF YOU RE-DYE A PET, ITS STATUE CHANGES COLOUR TOO
# ---------------------------------------------------------------------------
# Leave this False. With it False a "hue" above is a HINT, not a requirement:
# the ItemID finds your statue, and the hue is only used to choose between two
# items that share an ID. If nothing in your pack carries the hue you wrote
# down, the script tells you the hue it found and uses the statue anyway.
#
# THIS IS WHY: re-hueing a pet re-hues its statue. With the hue treated as a
# requirement, every statue you had dyed went missing at once - reported "not
# in your pack" while sitting right there in it - and the only clue was that
# the script had been fine the day before.
#
# True restores the strict behaviour: a hue that does not match is a miss.
# You want that only if you carry two items of the same ID that must never be
# confused AND you are sure you will never dye either of them.
HUE_MUST_MATCH = False


# =============================================================================
# 4. YOUR SHRINK TOOL
# =============================================================================

SHRINK_TOOL_ID = 0x1374
SHRINK_TOOL_HUE = None       # None = any hue. Set one only if you carry two.

# How many pets to shrink per command, and how far to look for them.
SHRINK_MAX_PETS = 5
SHRINK_RANGE = 15            # tiles

# Optional safety net. Leave EMPTY to shrink any tamed/bonded pet nearby.
# Put names in it - matched case-insensitively, as substrings - and ONLY those
# are shrunk. Useful in a crowd, where the closest tamed creature may well be
# somebody else's pet standing between you and yours.
SHRINK_ONLY_THESE_NAMES = []

# Include pets that use a HUMAN body. Leave True.
#
# Bioengineered / humanoid pets have a human MobileID (0x0190, 0x0191), so
# filtering humans out drops them before anything else is even checked - that
# is how a bonded pet standing right next to you gets skipped in silence. Real
# players and NPCs are still excluded, because the bonded/tamed test below has
# to pass as well.
SHRINK_INCLUDE_HUMAN_BODIES = True

# How a pet is recognised, beyond the numeric "bonded"/"tamed" properties.
# Some pets report their status as a bare tooltip line with no number at all -
# a Bioengineered pet just says "(bonded)" - and GetPropValue cannot see those,
# so the tooltip is checked for these markers too.
PET_TOOLTIP_MARKERS = ["(bonded)", "(tame)", "(tamed)"]


# =============================================================================
# 5. WHAT TO SAY  -  shard-specific commands. Set to "" to say nothing.
# =============================================================================

# Said once before EACH statue is used. On this shard "[e fart" is an emote;
# on yours it may be nothing at all. Blank it out if you do not want it.
SAY_BEFORE_EACH_RELEASE = "[e fart"

# Said once after every statue has been released.
SAY_AFTER_DEPLOY = "all guard me"

SPEECH_HUE = 33              # colour of the above, and of on-screen messages

# Tooltip fields that hold the PET'S OWN name, most specific first. A shrunken
# pet reads "Name: Mike Hawk Breed: TownInvader Gender: Male", so "name" pulls
# out "Mike Hawk". Used for the log, and for the optional "name" filter.
PET_NAME_FIELDS = ["pet name", "name"]


# =============================================================================
# 6. TIMING  -  raise these if your shard lags. All values are milliseconds.
# =============================================================================

PROPS_TIMEOUT = 1500         # how long to wait for an item's tooltip
LISTEN_POLL_MS = 200         # how often to check for your phrase
RELEASE_PAUSE_MS = 800       # after using a statue, before the next
SHRINK_CURSOR_TIMEOUT = 3000 # how long to wait for the shrink target cursor
SHRINK_SETTLE_MS = 400       # after the cursor opens, before answering it
SHRINK_RESULT_MS = 1200      # after answering, before the next pet
PACK_REFRESH_MS = 1000       # how long to wait for backpack contents to reload

# Print extra detail about what is being found and skipped.
DEBUG = True


# #############################################################################
# ##                          END OF CONFIG                                  ##
# ##            Nothing below here needs editing to use the script.          ##
# #############################################################################

import os

HUE_INFO = 0x03B2
HUE_GOOD = 0x0044
HUE_WARN = 0x0035
HUE_BAD = 0x0021
HUE_STEP = 0x0480

# ItemIDs already reported as having drifted away from their configured hue,
# so the warning is said once a run rather than once a lookup.
_hue_drift = {}

_journal_cursor = 0.0

# What SETUP_MODE printed, what it chose, and the tool it was given. Kept so
# the paste-it-by-hand fallback has something to print and so the tests can
# assert on the real thing rather than on a copy of its logic.
_setup_lines = []
_setup_pets = []
_setup_tool = []


# =============================================================================
# LOGGING
# =============================================================================

def log(text, hue=HUE_INFO):
    Misc.SendMessage("[Pets] " + text, hue, False)


def debug(text, hue=HUE_INFO):
    if DEBUG:
        log(text, hue)


def notify(text, hue=None):
    """On-screen message over the character, plus the journal."""
    try:
        Player.HeadMessage(SPEECH_HUE if hue is None else hue, text)
    except Exception:
        pass
    log(text, HUE_INFO)


def say(text):
    if not text:
        return
    try:
        Player.ChatSay(SPEECH_HUE, text)
    except TypeError:
        # Older builds only take ChatSay(msg).
        Player.ChatSay(text)


# =============================================================================
# CONFIG VALIDATION - a bad entry is named and skipped LOUDLY, never silently.
# =============================================================================

def valid_statues(entries=None):
    """The usable entries. Anything wrong is reported by name.

    Takes the list as an argument so the same validation runs over the pet
    file, over section 3, and over what SETUP_MODE is about to write - one
    validator, three callers, no second opinion to drift out of step.
    """
    out = []
    seen = {}
    for index, entry in enumerate(PET_STATUES if entries is None
                                  else entries):
        where = entry.get("label") or "entry %d" % (index + 1)

        if not entry.get("enabled", True):
            debug("%s: disabled, skipping." % where, HUE_WARN)
            continue

        item_id = entry.get("id")
        if item_id is None:
            log("%s has no \"id\" - skipping it. Run SETUP_MODE to get one."
                % where, HUE_BAD)
            continue
        if not isinstance(item_id, int) or item_id <= 0:
            log("%s has a bad \"id\" (%r) - skipping it." % (where, item_id),
                HUE_BAD)
            continue

        hue = entry.get("hue")
        name = (entry.get("name") or "").strip()
        count = entry.get("count")

        # Two entries that are identical in every respect are redundant, NOT a
        # second pet: one entry already releases every matching item. This is
        # what shrunken pets look like - they all share id 0x2107 and hue
        # 0x0000 - and an earlier version dropped them as "duplicates", which
        # is exactly how a pet went missing. Distinguish them by "name".
        key = (item_id, hue, name.lower())
        if key in seen:
            log("%s is identical to %s, so it adds nothing - one entry already "
                "releases every matching item." % (where, seen[key]), HUE_WARN)
            if not name:
                log("   To release only certain ones, give each a \"name\" "
                    "from its tooltip.", HUE_INFO)
            continue
        seen[key] = where

        # TOLD APART BY COLOUR ALONE IS A TRAP, because dyeing the pet changes
        # it. This is the only shape of config the hue fix cannot rescue on
        # its own: if both hues drift, both entries widen to the same items
        # and the first one claims them all. The pet's name survives a dye
        # tub, so say so while the config is being read rather than after a
        # pet fails to come out.
        if hue is not None and not name:
            for other in out:
                if other["id"] == item_id and not other["name"] \
                        and other["hue"] != hue:
                    log("%s and %s are told apart by hue alone, which dyeing "
                        "the pet changes." % (other["label"], where),
                        HUE_WARN)
                    log("   Give each one a \"name\" from its tooltip - that "
                        "cannot be dyed.", HUE_INFO)
                    break

        out.append({"label": where, "id": item_id, "hue": hue,
                    "name": name, "count": count})
    return out


def describe_hue(hue):
    """How a configured hue is described in the log.

    A BARE "hue 0x0AB0" READS AS A REQUIREMENT, which it is not unless
    HUE_MUST_MATCH is on. Saying so here is the difference between a player
    seeing "id 0x25AD, hue 0x0AB0" after their statue was re-dyed and thinking
    the config is still correct, and seeing that the hue is advisory.
    """
    if hue is None:
        return "any hue"
    if HUE_MUST_MATCH:
        return "hue 0x%04X (required)" % hue
    return "hue 0x%04X (a hint)" % hue


def describe_entry(entry):
    bits = ["id 0x%04X" % entry["id"], describe_hue(entry["hue"])]
    if entry.get("name"):
        bits.append("named %r" % entry["name"])
    if entry.get("count"):
        bits.append("max %d" % entry["count"])
    return ", ".join(bits)


# =============================================================================
# THE PET FILE
#
# A text file beside the script holding the player's pets, so SETUP_MODE never
# has to ask anybody to paste Python into section 3 - and so this script is
# never rewritten while Razor has it loaded.
#
# Hand-editable on purpose. Every parse problem is reported BY LINE NUMBER and
# that line alone is skipped: one bad line must not cost somebody their whole
# list of pets, and a file that silently loses a pet is worse than one that
# refuses to load.
# =============================================================================

PET_FILE_HEADER = """\
# Pet Command Center %s - your pets.
#
# WRITTEN BY SETUP_MODE. Safe to edit by hand, and safe to delete: with this
# file gone the script falls back to the PET_STATUES list inside itself.
#
# One pet per line. Only the id is required:
#
#     pet: whatever you want to call it | id=0x25AD
#
# Optional extras, in any order, separated by | :
#
#     hue=0x0AB0    Only needed to tell apart two items with the SAME id.
#                   Leave it off. Dyeing a pet changes its statue's hue, and
#                   a hue written down here is treated as a hint, not a rule.
#     name=Fluffy   Only release items whose tooltip contains this text. This
#                   is how you pick out one shrunken pet from ten, since they
#                   all share id 0x2107.
#     count=1       Release at most this many. Default: every one that matches.
#
# Park a pet without deleting the line by writing "pet off:" instead of "pet:".
# Anything after a # is a comment. Blank lines are fine.
#
# Your shrink tool goes on its own line:
#
#     tool: id=0x1374
"""


def script_folder():
    """The folder this script is in, or "".

    Misc.CurrentScriptDirectory() FIRST. It is the only thing that is right
    when Razor execs the script: Razor's working directory is the CLIENT ROOT,
    not the Scripts folder, so a bare relative path reads and writes somewhere
    else entirely. __file__ is the fallback for running this outside Razor.
    """
    try:
        base = Misc.CurrentScriptDirectory() or ""
    except Exception:
        base = ""
    if base:
        return base
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except Exception:
        return ""


def pet_file_path():
    """Where the pet file lives, or "" when it cannot be placed."""
    if not PET_FILE:
        return ""
    folder = script_folder()
    if not folder:
        return ""
    return os.path.join(folder, PET_FILE)


def parse_number(raw):
    """0x25AD or 9645 -> int. None for blank/any/none. Raises on nonsense."""
    text = (raw or "").strip().lower()
    if text in ("", "any", "none", "-"):
        return None
    return int(text, 16) if text.startswith("0x") else int(text, 10)


def parse_pet_fields(rest):
    """The "| k=v | k=v" tail of a line -> dict. Raises ValueError on a typo.

    An UNKNOWN KEY IS AN ERROR, not something to ignore. "nmae=Fluffy" quietly
    ignored is a pet that comes out when it should not have, and the player has
    no way to tell that from a filter that simply did not match.
    """
    out = {}
    for chunk in rest:
        chunk = chunk.strip()
        if not chunk:
            continue
        if "=" not in chunk:
            raise ValueError("%r is not key=value" % chunk[:30])
        key, _, value = chunk.partition("=")
        key = key.strip().lower()
        value = value.strip()
        if key in ("id", "hue", "count"):
            try:
                out[key] = parse_number(value)
            except Exception:
                raise ValueError("%s=%r is not a number" % (key, value[:20]))
        elif key == "name":
            out["name"] = value
        else:
            raise ValueError("there is no %r setting (try id, hue, name or "
                             "count)" % key[:20])
    return out


def parse_pet_line(line):
    """One line -> ("pet"|"tool"|"", entry_or_None, "problem").

    Returns a kind of "" for a line that is not addressed to us at all
    (comment, blank, version), which is not a problem.
    """
    text = line.split("#")[0].strip()
    if not text:
        return "", None, ""
    if ":" not in text:
        return "", None, ("%r is not a setting - lines look like "
                          "\"pet: name | id=0x25AD\"" % text[:40])

    head, _, tail = text.partition(":")
    head = head.strip().lower()
    parts = [p for p in tail.split("|")]

    if head == "version":
        return "", None, ""

    if head == "tool":
        try:
            fields = parse_pet_fields(parts)
        except ValueError as err:
            return "tool", None, str(err)
        if fields.get("id") is None:
            return "tool", None, "the tool line has no id"
        return "tool", {"id": fields["id"], "hue": fields.get("hue")}, ""

    if head not in ("pet", "pet off"):
        return "", None, "%r is not something this file understands" % head[:20]

    label = (parts[0] if parts else "").strip()
    try:
        fields = parse_pet_fields(parts[1:])
    except ValueError as err:
        return "pet", None, str(err)
    if fields.get("id") is None:
        return "pet", None, "%s has no id" % (label or "this pet")

    return "pet", {"enabled": head == "pet",
                   "label": label or "0x%04X" % fields["id"],
                   "id": fields["id"], "hue": fields.get("hue"),
                   "name": fields.get("name", ""),
                   "count": fields.get("count")}, ""


def read_pet_file(path):
    """(pets, tool_or_None, [(line number, problem)]) from `path`."""
    pets = []
    tool = None
    problems = []
    try:
        with open(path, "r") as handle:
            lines = handle.read().split(chr(10))
    except Exception as exc:
        return [], None, [(0, "could not be read (%s)" % exc)]

    for number, line in enumerate(lines, 1):
        kind, entry, problem = parse_pet_line(line)
        if problem:
            problems.append((number, problem))
            continue
        if kind == "pet":
            pets.append(entry)
        elif kind == "tool":
            tool = entry
    return pets, tool, problems


def file_safe(text):
    """Text that cannot break a line of the pet file.

    | SEPARATES FIELDS AND # STARTS A COMMENT, so a pet called "Mike | Hawk"
    would write a line that reads back as a parse error - and the player would
    lose that pet from a file with nothing visibly wrong with it. Pet names are
    player-chosen on this shard, so this is reachable, not theoretical.

    A space in place of the character is the right trade: the label is only a
    human-readable tag, and the "name" filter is matched as a SUBSTRING of the
    tooltip, so the field it is compared against is cut the same way.
    """
    out = text or ""
    for bad in ("|", "#", chr(10), chr(13), chr(9)):
        out = out.replace(bad, " ")
    return " ".join(out.split())


def format_pet_line(entry):
    """One entry back out as a line this file can read again."""
    bits = ["pet%s: %s" % ("" if entry.get("enabled", True) else " off",
                           file_safe(entry.get("label"))),
            "id=0x%04X" % entry["id"]]
    if entry.get("hue") is not None:
        bits.append("hue=0x%04X" % entry["hue"])
    if entry.get("name"):
        bits.append("name=%s" % file_safe(entry["name"]))
    if entry.get("count"):
        bits.append("count=%d" % entry["count"])
    return " | ".join(bits)


def write_pet_file(pets, tool):
    """Write the pet file. (True, path) or (False, why not).

    THE OLD FILE IS READ BACK AND COMPARED before this reports success. A
    half-written file is a file that loads some of somebody's pets, which is
    the failure that looks most like working.
    """
    path = pet_file_path()
    if not path:
        return False, ("the script's own folder could not be found, so there "
                       "is nowhere to put it")

    # PET_FILE_HEADER already ends in a newline, so it is joined WITHOUT a
    # blank line after it - otherwise the file opens with a gap in it.
    body = [PET_FILE_HEADER % SCRIPT_VERSION, "version: 1", ""]
    for entry in pets:
        body.append(format_pet_line(entry))
    if tool:
        body.append("")
        body.append("tool: id=0x%04X%s"
                    % (tool["id"],
                       "" if tool.get("hue") is None
                       else " | hue=0x%04X" % tool["hue"]))
    body.append("")

    try:
        with open(path, "w") as handle:
            handle.write(chr(10).join(body))
    except Exception as exc:
        return False, "could not be written (%s)" % exc

    # READ IT BACK. This guards the DISK, not the formatter - file_safe is
    # what stops a pet's name breaking a line, and it has its own test. What
    # is left for this to catch is a short write, an encoding surprise, or
    # something else holding the file open, and on Windows all three happen.
    back, back_tool, problems = read_pet_file(path)
    if problems or len(back) != len(pets) or (tool and not back_tool):
        return False, ("it was written but does not read back correctly - "
                       "%d of %d pet(s), %d problem(s)"
                       % (len(back), len(pets), len(problems)))
    return True, path


def configured_statues():
    """(raw entries, where they came from). The pet file wins when it exists.

    Falls back to PET_STATUES rather than to nothing: a player who has been
    editing section 3 by hand since before the pet file existed must not lose
    their list to a typo in a file they have never heard of.
    """
    path = pet_file_path()
    if path and os.path.exists(path):
        pets, tool, problems = read_pet_file(path)
        for number, problem in problems:
            where = "line %d" % number if number else "the file"
            log("%s, %s: %s" % (PET_FILE, where, problem), HUE_BAD)
        if problems:
            log("   Those line(s) were skipped. Everything else was read.",
                HUE_INFO)
        if pets:
            if tool:
                adopt_tool(tool)
            return pets, path
        log("%s has no usable pet lines, so the list inside the script is "
            "being used instead." % PET_FILE, HUE_WARN)
        log("   Set SETUP_MODE = True and run this again to rebuild it.",
            HUE_INFO)
    return list(PET_STATUES), ""


def adopt_tool(tool):
    """Let the pet file's tool line stand in for section 4.

    THE CONFIG CONSTANTS ARE DELIBERATELY OVERWRITTEN, and the swap is logged
    with both values. The alternative - reading the tool from the file and
    then ignoring it - is the worst of the three options, because SETUP_MODE
    would be writing down something that never takes effect.
    """
    global SHRINK_TOOL_ID, SHRINK_TOOL_HUE
    if int(tool["id"]) == int(SHRINK_TOOL_ID) \
            and tool.get("hue") == SHRINK_TOOL_HUE:
        return
    log("Shrink tool from %s: id 0x%04X, %s   (section 4 says id 0x%04X, %s)"
        % (PET_FILE, tool["id"], describe_hue(tool.get("hue")),
           SHRINK_TOOL_ID, describe_hue(SHRINK_TOOL_HUE)), HUE_INFO)
    SHRINK_TOOL_ID = int(tool["id"])
    SHRINK_TOOL_HUE = tool.get("hue")


def preflight():
    log("Pet Command Center v%s" % SCRIPT_VERSION, HUE_STEP)

    if Player.Backpack is None:
        log("No backpack found - cannot do anything.", HUE_BAD)
        return None

    raw, source = configured_statues()
    statues = valid_statues(raw)
    if not statues:
        log("No usable pet statues configured.", HUE_BAD)
        log("Set SETUP_MODE = True and run this again to build the list.",
            HUE_WARN)
        return None

    if source:
        log("Pets read from %s" % source, HUE_GOOD)
    elif PET_FILE:
        log("No %s yet - using the list inside the script. Run SETUP_MODE to "
            "write one." % PET_FILE, HUE_INFO)

    log("%d pet statue(s) configured:" % len(statues), HUE_GOOD)
    for entry in statues:
        log("   %-18s %s" % (entry["label"], describe_entry(entry)))
    if HUE_MUST_MATCH:
        log("HUE_MUST_MATCH is on: a statue whose colour has changed will NOT "
            "be found. Dyeing a pet dyes its statue.", HUE_WARN)
    elif any(e["hue"] is not None for e in statues):
        log("Hues above are hints, not requirements - dyeing a pet cannot "
            "hide its statue.", HUE_INFO)

    log("Shrink tool: id 0x%04X, %s   (up to %d pet(s) within %d tiles)"
        % (SHRINK_TOOL_ID, describe_hue(SHRINK_TOOL_HUE),
           SHRINK_MAX_PETS, SHRINK_RANGE))
    if SHRINK_ONLY_THESE_NAMES:
        log("Only shrinking pets named: %s"
            % ", ".join(SHRINK_ONLY_THESE_NAMES), HUE_INFO)

    log("Say \"%s\" to deploy, \"%s\" to recall."
        % (DEPLOY_PHRASE, RECALL_PHRASE), HUE_GOOD)
    if ONLY_MY_OWN_SPEECH:
        log("Only your own speech will trigger this.", HUE_INFO)
    else:
        log("ONLY_MY_OWN_SPEECH is off - anyone saying the phrase can trigger "
            "your pets.", HUE_WARN)
    return statues


# =============================================================================
# BACKPACK LOOKUPS
#
# Item.Contains is a snapshot taken when the container was opened, and a
# container-scoped Items.FindByID walks that same snapshot. Once a statue is
# consumed the snapshot is stale, so the next lookup can miss an item that is
# genuinely there. Re-opening the pack and re-reading is the fix.
# =============================================================================

def refresh_pack():
    backpack = Player.Backpack
    if backpack is None:
        return None
    try:
        Items.WaitForContents(backpack, PACK_REFRESH_MS)
    except Exception:
        pass
    return backpack


def items_by_id(item_id, retry=True):
    """Every backpack item with this ItemID, WHATEVER ITS HUE.

    The hue is deliberately not passed to Razor. See narrow_by_hue.
    """
    backpack = Player.Backpack
    if backpack is None:
        return []

    found = None
    try:
        found = Items.FindAllByID(item_id, -1, backpack.Serial, 0)
    except Exception as exc:
        debug("FindAllByID(0x%04X) failed: %s" % (item_id, exc), HUE_WARN)

    items = list(found or [])
    if not items and retry:
        # Could be a stale Contains snapshot rather than a missing item.
        refresh_pack()
        return items_by_id(item_id, retry=False)

    if not items:
        # Last resort: some builds are fussy about FindAllByID's arguments, so
        # fall back to the single-item call rather than reporting nothing.
        single = None
        try:
            single = Items.FindByID(item_id, -1, backpack.Serial)
        except Exception as exc:
            debug("FindByID(0x%04X) failed: %s" % (item_id, exc), HUE_WARN)
        if single is not None:
            items = [single]
    return items


def hue_of(item):
    try:
        return int(item.Hue)
    except Exception:
        return None


def hues_present(items):
    """"0x0AB0, 0x0776" for what is actually in the pack."""
    seen = []
    for item in items:
        hue = hue_of(item)
        if hue is not None and hue not in seen:
            seen.append(hue)
    return ", ".join("0x%04X" % h for h in sorted(seen)) or "no hue at all"


def narrow_by_hue(item_id, items, hue):
    """Apply a configured hue as a HINT, not as a filter.

    THE BUG THIS FIXES (2026-12-01): re-hueing a pet re-hues its STATUE. With
    the hue passed to Razor as a search term, every statue the player had dyed
    went missing at once - each one reported "not in your pack" while sitting
    right there in it.

    A pet is identified by its ItemID. A hue is only ever useful for telling
    apart two items that SHARE an ID, and even then the pet's name is the
    better splitter, because a dye tub cannot change it. So a hue that matches
    nothing is treated as out of date rather than as a reason to give up - and
    it is said out loud, with the hue that is actually there, so the player can
    fix the config if they want to rather than wondering what broke.
    """
    if hue is None or not items:
        return items

    same = [item for item in items if hue_of(item) == hue]
    if same:
        return same

    if HUE_MUST_MATCH:
        log("0x%04X: nothing of hue 0x%04X in your pack (it has %s). "
            "HUE_MUST_MATCH is True, so this is being skipped."
            % (item_id, hue, hues_present(items)), HUE_BAD)
        return []

    # ONCE PER RUN, not once per lookup: deploy calls this for every entry and
    # the shrink loop calls it for every pet, and ten copies of the same
    # warning buries the one line that says a pet could not be released.
    if item_id not in _hue_drift:
        _hue_drift[item_id] = True
        log("0x%04X: hue has changed - config says 0x%04X, your pack has %s. "
            "Using it anyway." % (item_id, hue, hues_present(items)),
            HUE_WARN)
        log("   Re-dyeing a pet re-dyes its statue. Nothing is broken. Set "
            "that hue to None to silence this.", HUE_INFO)
    return items


def find_all_in_pack(item_id, hue, retry=True):
    """EVERY matching item in the backpack, not just the first.

    Items.FindByID returns a single item. That is fine for statues, which each
    have their own id, but every shrunken pet is id 0x2107 - so asking for one
    and stopping released one pet and quietly left the rest in the pack.
    """
    return narrow_by_hue(item_id, items_by_id(item_id, retry), hue)


def find_in_pack(item_id, hue, retry=True):
    """One item from the backpack by id, hue permitting."""
    items = find_all_in_pack(item_id, hue, retry)
    return items[0] if items else None


def split_runtogether(raw):
    """Tooltip fields arrive concatenated: "Mike HawkBreed:" -> "Mike Hawk"."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", raw)


def item_tooltip_raw(item):
    """Name plus tooltip of an item, de-concatenated, ORIGINAL case.

    Kept unlowercased so a pet's name comes back out as "Mike Hawk" rather than
    "mike hawk" - it ends up in the config block SETUP_MODE writes, and in the
    log, where the player's own capitalisation is what they expect to see.
    """
    try:
        Items.WaitForProps(item, PROPS_TIMEOUT)
    except Exception:
        pass
    parts = []
    if item.Name:
        parts.append(item.Name)
    try:
        parts.extend(Items.GetPropStringList(item))
    except Exception:
        pass
    return split_runtogether(" ".join(parts))


def item_tooltip(item):
    """The same thing lowercased, for matching."""
    return item_tooltip_raw(item).lower()


def tooltip_field(text, label):
    """Value of a "label: value" tooltip field, or "".

    Fields run into each other, so the value ends where the next label starts:
    "Name: Mike Hawk Breed: Town Invader" -> "Mike Hawk". The search is
    case-insensitive but the value keeps the casing it had.
    """
    marker = label.lower() + ":"
    idx = text.lower().find(marker)
    if idx < 0:
        return ""
    rest = text[idx + len(marker):]
    colon = rest.find(":")
    if colon < 0:
        return rest.strip()
    words = rest[:colon].split()
    if len(words) > 1:
        words = words[:-1]        # the last word is the next field's label
    return " ".join(words).strip()


def pet_label(item):
    """The pet's own name if the item carries one, else the item's name."""
    try:
        text = item_tooltip_raw(item)
    except Exception:
        return item.Name or "0x%X" % item.Serial
    for field in PET_NAME_FIELDS:
        value = tooltip_field(text, field)
        if value:
            return value
    return item.Name or "0x%X" % item.Serial


# =============================================================================
# PET DISCOVERY
# =============================================================================

def distance_to(mobile):
    if not mobile:
        return float("inf")
    dx = Player.Position.X - mobile.Position.X
    dy = Player.Position.Y - mobile.Position.Y
    return math.sqrt(dx * dx + dy * dy)


def is_wanted_name(name):
    if not SHRINK_ONLY_THESE_NAMES:
        return True
    low = (name or "").lower()
    for wanted in SHRINK_ONLY_THESE_NAMES:
        wanted = wanted.strip().lower()
        if wanted and wanted in low:
            return True
    return False


def mob_tooltip(mob):
    """A mobile's tooltip, de-concatenated and lowercased."""
    try:
        Mobiles.WaitForProps(mob, PROPS_TIMEOUT)
    except Exception:
        pass
    parts = []
    if mob.Name:
        parts.append(mob.Name)
    try:
        parts.extend(Mobiles.GetPropStringList(mob))
    except Exception:
        pass
    return split_runtogether(" ".join(parts)).lower()


def looks_like_pet(mob):
    """Is this one of your pets?

    The numeric properties are checked first because they are cheap. They are
    not enough on their own: a Bioengineered pet reports its status as the bare
    tooltip line "(bonded)", with no number for GetPropValue to return, so it
    scored zero on both and was skipped.
    """
    try:
        if Mobiles.GetPropValue(mob, "bonded"):
            return True
        if Mobiles.GetPropValue(mob, "tamed"):
            return True
    except Exception:
        pass

    text = mob_tooltip(mob)
    if not text:
        return False
    for marker in PET_TOOLTIP_MARKERS:
        marker = marker.strip().lower()
        if marker and marker in text:
            return True
    return False


def nearby_pets():
    """Tamed/bonded creatures in range, closest first."""
    found = []
    f = Mobiles.Filter()
    f.Enabled = True
    f.RangeMax = SHRINK_RANGE        # never leave this unset
    f.IsGhost = False
    f.CheckIgnoreObject = False
    if not SHRINK_INCLUDE_HUMAN_BODIES:
        # Only set this when asked. Leaving it False by default silently drops
        # every humanoid pet, whatever its tooltip says.
        f.IsHuman = False

    for mob in Mobiles.ApplyFilter(f) or []:
        if mob.Serial == Player.Serial:
            continue                 # never target yourself
        if not looks_like_pet(mob):
            continue
        if not is_wanted_name(mob.Name):
            debug("Skipping %s - not in SHRINK_ONLY_THESE_NAMES."
                  % (mob.Name or "0x%X" % mob.Serial), HUE_WARN)
            continue
        found.append(mob)

    found.sort(key=distance_to)
    return found


# =============================================================================
# TARGET CURSOR
# =============================================================================

def clear_cursor():
    """Drop any stale target cursor.

    Target.WaitForTarget returns True for a cursor that is ALREADY open, so a
    leftover one silently swallows the next TargetExecute and the shrink looks
    like it simply did nothing.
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


# =============================================================================
# ACTIONS
# =============================================================================

def deploy(statues):
    """Release every configured statue, then issue the guard command."""
    notify("Deploying pets...")
    refresh_pack()

    released = 0
    missing = []
    used_serials = {}

    for entry in statues:
        # Collect every match up front. The pack's Contains snapshot goes stale
        # as items are consumed, so gather the serials first and then use them,
        # rather than re-querying between releases.
        matches = find_all_in_pack(entry["id"], entry["hue"])

        wanted = []
        for item in matches:
            if item.Serial in used_serials:
                continue                     # already released by an earlier entry
            if entry.get("name"):
                text = item_tooltip(item)
                if entry["name"].lower() not in text:
                    continue
            wanted.append(item)

        if entry.get("count"):
            wanted = wanted[:entry["count"]]

        if not wanted:
            missing.append(entry["label"])
            continue

        debug("%s: %d item(s) match (%s)."
              % (entry["label"], len(wanted), describe_entry(entry)))

        for item in wanted:
            label = pet_label(item)
            used_serials[item.Serial] = True

            say(SAY_BEFORE_EACH_RELEASE)
            try:
                Items.UseItem(item.Serial)
            except Exception as exc:
                log("%s: could not use it (%s)." % (label, exc), HUE_BAD)
                continue
            released += 1
            debug("Released %s." % label, HUE_GOOD)
            Misc.Pause(RELEASE_PAUSE_MS)

    if missing:
        log("Not in your pack: %s" % ", ".join(missing), HUE_WARN)

    if released:
        say(SAY_AFTER_DEPLOY)
        notify("Deployed %d pet(s)." % released, HUE_GOOD)
    else:
        notify("No pet statues found in your pack!", HUE_BAD)
        log("Check section 3, or set SETUP_MODE = True to rebuild the list.",
            HUE_WARN)
    return released


def shrink_one(pet):
    """One tool-use plus target handshake. True if it was sent."""
    tool = find_in_pack(SHRINK_TOOL_ID, SHRINK_TOOL_HUE)
    if tool is None:
        return None                  # caller reports the missing tool once

    if not clear_cursor():
        log("A target cursor is stuck open - cannot shrink cleanly.", HUE_BAD)
        return False

    try:
        Items.UseItem(tool.Serial)
    except Exception as exc:
        log("Could not use the shrink tool (%s)." % exc, HUE_BAD)
        return False

    if not Target.WaitForTarget(SHRINK_CURSOR_TIMEOUT, False):
        log("The shrink tool did not ask for a target.", HUE_WARN)
        clear_cursor()               # or it survives into the next attempt
        return False

    Misc.Pause(SHRINK_SETTLE_MS)
    Target.TargetExecute(pet.Serial)
    Misc.Pause(SHRINK_RESULT_MS)
    return True


def recall():
    """Shrink the nearest pets back into the pack."""
    notify("Recalling pets...")
    refresh_pack()

    if find_in_pack(SHRINK_TOOL_ID, SHRINK_TOOL_HUE) is None:
        notify("Shrink tool not found in your pack!", HUE_BAD)
        log("Expected id 0x%04X, %s. Set SETUP_MODE = True to re-read it."
            % (SHRINK_TOOL_ID, describe_hue(SHRINK_TOOL_HUE)), HUE_WARN)
        return 0

    pets = nearby_pets()
    if not pets:
        notify("No tamed pets found within %d tiles!" % SHRINK_RANGE, HUE_WARN)
        return 0

    debug("%d pet(s) in range; shrinking up to %d."
          % (len(pets), SHRINK_MAX_PETS))

    shrunk = 0
    for pet in pets[:SHRINK_MAX_PETS]:
        label = pet.Name or "0x%X" % pet.Serial
        result = shrink_one(pet)
        if result is None:
            log("Ran out of shrink tool after %d pet(s)." % shrunk, HUE_WARN)
            break
        if result:
            shrunk += 1
            debug("Shrank %s." % label, HUE_GOOD)
        else:
            log("Could not shrink %s." % label, HUE_WARN)

    notify("Shrunk %d pet(s)!" % shrunk, HUE_GOOD if shrunk else HUE_WARN)
    return shrunk


# =============================================================================
# SETUP MODE - builds the config for you so nobody has to read hex by hand.
# =============================================================================

def setup_line(text, hue=HUE_INFO):
    log(text, hue)
    _setup_lines.append(text)


def ask_for_item(prompt):
    """Prompt for one item. None if the user cancelled."""
    log(prompt, HUE_STEP)
    try:
        serial = Target.PromptTarget(prompt, SPEECH_HUE)
    except Exception as exc:
        log("Targeting failed: %s" % exc, HUE_BAD)
        return None
    if not serial or serial <= 0:
        return None
    item = Items.FindBySerial(serial)
    if item is None:
        log("That was not an item Razor can read - try again.", HUE_WARN)
        return None
    return item


def pack_items():
    """Everything in the backpack, or []."""
    backpack = Player.Backpack
    if backpack is None:
        return []
    refresh_pack()
    try:
        return list(backpack.Contains or [])
    except Exception:
        return []


def looks_like_a_pet_item(item):
    """Does this pack item carry a CREATURE'S name in its tooltip?

    That is what separates a statue or a shrunken pet from the rest of a
    backpack: it is named after an animal, "Name: Mike Hawk Breed:
    TownInvader". A pile of ingots has no such field.

    A HINT FOR THE SCAN ONLY. Nothing is ever released on the strength of it -
    the scan exists so a first-time player can see their own pets listed
    before being asked to click anything, not to decide anything for them.
    """
    try:
        text = item_tooltip_raw(item)
    except Exception:
        return False
    for field in PET_NAME_FIELDS:
        if tooltip_field(text, field):
            return True
    return False


def scan_pack_for_pets():
    """[(label, item)] for the pack items that look like pets."""
    out = []
    for item in pack_items():
        if looks_like_a_pet_item(item):
            out.append((pet_label(item), item))
    return out


def setup_banner():
    log("=" * 58, HUE_STEP)
    log("  FIRST-TIME SETUP.  Nothing will be deployed or shrunk.", HUE_STEP)
    log("=" * 58, HUE_STEP)
    log("Three steps and you are done:", HUE_INFO)
    log("   1. I look in your backpack and list anything that looks like "
        "a pet.")
    log("   2. You click the ones you want - or take the whole list.")
    log("   3. You click your shrink tool.")
    path = pet_file_path()
    if path:
        log("I then write them to a file next to this script, so you will "
            "NOT have to paste anything into it:", HUE_INFO)
        log("   %s" % path, HUE_INFO)
    else:
        log("I cannot work out which folder this script is in, so I will "
            "print the pets for you to paste in by hand instead.", HUE_WARN)


def setup_scan():
    """Step 1. What in the pack looks like a pet, listed for the player."""
    log("")
    log("STEP 1 of 3 - looking in your backpack...", HUE_STEP)
    found = scan_pack_for_pets()
    if not found:
        log("   Nothing in there carries a creature's name in its tooltip.",
            HUE_WARN)
        log("   No problem - just click your statues yourself in step 2.",
            HUE_INFO)
        return found
    log("   %d item(s) look like pets:" % len(found), HUE_GOOD)
    for number, pair in enumerate(found, 1):
        label, item = pair
        log("   %2d. %-24s id 0x%04X  hue 0x%04X"
            % (number, label[:24], item.ItemID, item.Hue or 0))
    return found


def setup_choose(found):
    """Step 2. What the player picked - or all of `found` if they pressed ESC.

    ESC MEANING "take the lot" is the whole point. The common case is a player
    whose pets are all in the one bag and who wants all of them, and for them
    setup is now one keypress.
    """
    log("")
    log("STEP 2 of 3 - which ones do you want?", HUE_STEP)
    if found:
        log("   Click each pet in your pack, one at a time.", HUE_INFO)
        log("   OR press ESC right now to take all %d of them." % len(found),
            HUE_GOOD)
    else:
        log("   Click each pet statue in your pack, one at a time.", HUE_INFO)
        log("   Press ESC when you have done them all.", HUE_INFO)

    picked = []
    seen = {}
    while True:
        item = ask_for_item("Click pet #%d   (ESC when you are done)"
                           % (len(picked) + 1))
        if item is None:
            break
        if item.Serial in seen:
            log("   That is the same item as #%d - not adding it twice."
                % seen[item.Serial], HUE_WARN)
            continue
        label = pet_label(item) or item.Name or "Pet %d" % (len(picked) + 1)
        seen[item.Serial] = len(picked) + 1
        picked.append((label, item))
        log("   %d. %-24s id 0x%04X  hue 0x%04X   <- got it"
            % (len(picked), label[:24], item.ItemID, item.Hue or 0), HUE_GOOD)

    if not picked and found:
        log("   ESC on an empty list, so I am taking all %d item(s) the scan "
            "found." % len(found), HUE_GOOD)
        return list(found)
    return picked


def setup_pick_tool():
    """Step 3. The shrink tool, or None to keep what section 4 already says."""
    log("")
    log("STEP 3 of 3 - your shrink tool", HUE_STEP)
    log("   Click it in your pack. ESC keeps the one already set "
        "(id 0x%04X)." % SHRINK_TOOL_ID, HUE_INFO)
    item = ask_for_item("Click your SHRINK TOOL   (ESC to skip)")
    if item is None:
        log("   Skipped - keeping id 0x%04X." % SHRINK_TOOL_ID, HUE_INFO)
        return None
    log("   Got it - id 0x%04X." % item.ItemID, HUE_GOOD)
    # NO HUE, deliberately. See setup_entries.
    return {"id": item.ItemID, "hue": None}


def setup_entries(picked):
    """[(label, item)] -> pet entries, carrying as little as will do the job.

    NO HUE UNLESS A HUE IS THE ONLY THING LEFT. Writing hues down is what
    broke this script for the player who reported it: they dyed their animals,
    every statue changed colour with them, and every entry stopped matching at
    once. The ItemID is what identifies a pet. A hue only earns its place when
    two CHOSEN items share an ItemID and carry no creature name to tell them
    apart, and even then the pet file says so in a comment.
    """
    by_id = {}
    for label, item in picked:
        by_id.setdefault(item.ItemID, []).append(item)

    entries = []
    for label, item in picked:
        group = by_id[item.ItemID]

        if len(group) == 1:
            entries.append({"enabled": True, "label": label,
                            "id": item.ItemID, "hue": None, "name": "",
                            "count": None})
            continue

        # Several of the same ItemID. Every shrunken pet on this shard is
        # 0x2107, so one entry per click would make all but the first
        # redundant - one entry already releases every item that matches it.
        name = pet_label(item)
        if name and name != (item.Name or ""):
            entries.append({"enabled": True, "label": label,
                            "id": item.ItemID, "hue": None, "name": name,
                            "count": None})
        elif len(set(i.Hue for i in group)) == len(group):
            # Last resort, and it will stop working if these get dyed.
            entries.append({"enabled": True, "label": label,
                            "id": item.ItemID, "hue": item.Hue, "name": "",
                            "count": None})
        elif not any(e["id"] == item.ItemID for e in entries):
            # Nothing tells them apart at all, so ONE catch-all releases the
            # whole lot - which is what was wanted anyway.
            entries.append({"enabled": True, "label": "All %s" % label,
                            "id": item.ItemID, "hue": None, "name": "",
                            "count": None})
    return entries


def setup_verify(entries):
    """Search the pack with the new list and report it entry by entry.

    THE POINT OF THIS STEP: setup used to hand over a block of text and stop.
    When it was wrong - a hue baked in, a name filter matching nothing - the
    player found out later, in a fight, when a pet did not come out.
    """
    log("")
    log("Checking that list against your backpack...", HUE_STEP)
    statues = valid_statues(entries)
    if not statues:
        log("   None of it survived validation, so nothing was written.",
            HUE_BAD)
        return []

    missing = []
    for entry in statues:
        matches = find_all_in_pack(entry["id"], entry["hue"])
        if entry.get("name"):
            matches = [item for item in matches
                       if entry["name"].lower() in item_tooltip(item)]
        if matches:
            log("   OK    %-22s finds %d item(s)"
                % (entry["label"][:22], len(matches)), HUE_GOOD)
        else:
            missing.append(entry["label"])
            log("   MISS  %-22s finds NOTHING  (%s)"
                % (entry["label"][:22], describe_entry(entry)), HUE_BAD)

    if missing:
        log("   %d of them find nothing: %s"
            % (len(missing), ", ".join(missing)), HUE_WARN)
        log("   They are still being written. Check those before you rely "
            "on them.", HUE_WARN)
    return statues


def python_entry(entry):
    """One entry as a line of Python, for the paste-it-by-hand fallback."""
    bits = ['"enabled": True',
            '"label": "%s"' % (entry["label"] or "").replace('"', "'"),
            '"id": 0x%04X' % entry["id"]]
    if entry.get("hue") is not None:
        bits.append('"hue": 0x%04X' % entry["hue"])
    if entry.get("name"):
        bits.append('"name": "%s"' % entry["name"].replace('"', "'"))
    if entry.get("count"):
        bits.append('"count": %d' % entry["count"])
    return "    {%s}," % ", ".join(bits)


def setup_paste_fallback(entries, tool):
    """Only reached when the pet file could not be placed or written."""
    setup_line("Paste these into section 3, then set SETUP_MODE = False:",
               HUE_WARN)
    setup_line("")
    setup_line("PET_STATUES = [")
    for entry in entries:
        setup_line(python_entry(entry))
    setup_line("]")
    if tool:
        setup_line("")
        setup_line("SHRINK_TOOL_ID = 0x%04X" % tool["id"])
        setup_line("SHRINK_TOOL_HUE = None")


def run_setup():
    """The whole of first-time setup. Returns the entries it settled on."""
    del _setup_lines[:]
    del _setup_pets[:]
    del _setup_tool[:]

    setup_banner()
    picked = setup_choose(setup_scan())

    if not picked:
        log("")
        log("Nothing was picked, so there is nothing to write.", HUE_WARN)
        log("Run this again and either click your statues, or press ESC at "
            "step 2 to take everything the scan found.", HUE_INFO)
        return []

    tool = setup_pick_tool()
    entries = setup_entries(picked)
    setup_verify(entries)

    _setup_pets.extend(entries)
    if tool:
        _setup_tool.append(tool)

    written, detail = write_pet_file(entries, tool)

    log("")
    log("=" * 58, HUE_STEP)
    if written:
        log("  DONE - %d pet(s) written to:" % len(entries), HUE_GOOD)
        log("  %s" % detail, HUE_GOOD)
        log("=" * 58, HUE_STEP)
        log("ONE THING LEFT: set SETUP_MODE = False at the top of this "
            "script, save it, and run it again.", HUE_STEP)
        log("Section 3 and section 4 do NOT need touching - the file above "
            "is what gets read from now on.", HUE_INFO)
        log("Open it in Notepad any time to rename a pet, reorder them, or "
            "park one. It explains its own format.", HUE_INFO)
        log("Then say \"%s\" in game." % DEPLOY_PHRASE, HUE_GOOD)
    else:
        log("  THE PET FILE COULD NOT BE WRITTEN: %s" % detail, HUE_BAD)
        log("=" * 58, HUE_STEP)
        setup_paste_fallback(entries, tool)
    return entries


# =============================================================================
# LISTENING
#
# A timestamp cursor, not Journal.Search + Journal.Clear. Search scans the whole
# buffer, so a phrase said an hour ago keeps matching until the journal is
# wiped - and wiping it breaks every other script the user is running. Reading
# only entries newer than a cursor fires once per phrase and touches nothing.
# =============================================================================

def start_listening():
    """Set the cursor past everything already in the journal."""
    global _journal_cursor
    newest = 0.0
    try:
        for entry in Journal.GetJournalEntry(0.0) or []:
            if entry.Timestamp > newest:
                newest = entry.Timestamp
    except Exception:
        pass
    _journal_cursor = newest


def spoken_by_me(entry):
    if not ONLY_MY_OWN_SPEECH:
        return True
    try:
        return (entry.Name or "").strip().lower() == \
               (Player.Name or "").strip().lower()
    except Exception:
        return False


def poll_phrases():
    """Which trigger phrases appeared since the last poll.

    Only raises flags - it never acts. Safe to call from anywhere, including
    inside a long pause.
    """
    global _journal_cursor
    hits = []
    try:
        entries = Journal.GetJournalEntry(_journal_cursor) or []
    except Exception:
        return hits

    for entry in entries:
        try:
            stamp = entry.Timestamp
        except Exception:
            continue
        if stamp <= _journal_cursor:
            continue
        _journal_cursor = max(_journal_cursor, stamp)

        text = (entry.Text or "").lower()
        if not text or not spoken_by_me(entry):
            continue

        # A human types a phrase differently every time, so match loosely.
        if DEPLOY_PHRASE and DEPLOY_PHRASE.strip().lower() in text:
            hits.append("deploy")
        elif RECALL_PHRASE and RECALL_PHRASE.strip().lower() in text:
            hits.append("recall")
    return hits


# =============================================================================
# MAIN
# =============================================================================

def main():
    if SETUP_MODE:
        log("Pet Command Center v%s" % SCRIPT_VERSION, HUE_STEP)
        run_setup()
        return

    statues = preflight()
    if statues is None:
        return

    start_listening()
    log("Listening. Say your phrase in game.", HUE_GOOD)

    while True:
        Misc.Pause(LISTEN_POLL_MS)      # never busy-wait

        if Player.Backpack is None:
            continue

        for hit in poll_phrases():
            if hit == "deploy":
                deploy(statues)
            elif hit == "recall":
                recall()


main()
