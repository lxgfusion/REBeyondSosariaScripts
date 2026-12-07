"""
Offline tests for petcommandcenter2.py.

    python tests/test_petcommandcenter2.py

Execs the REAL script with stub Razor globals and calls the real functions, so
there is no copied logic to drift. No Razor runtime needed.

Carries a regression case for each thing that was wrong in the v1 script:
  * config validation NAMES and skips a bad entry instead of dropping it
  * the journal timestamp cursor fires once per phrase, ignores pre-startup
    lines, is case-insensitive, and refuses another player's speech
  * deploy only issues the guard command when something was actually released
  * shrink survives a leaked target cursor, and leaves the cursor clean when
    the tool never opens one
  * SETUP_MODE emits a block that is valid Python AND passes the real validator
"""
import ast
import io
import re
import sys
import tempfile

import os
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "Scripts",
                      "petcommandcenter2.py")
NL = chr(10)

FAILURES = []
MSGS = []
SAID = []
USED = []
TARGETED = []


def check(label, got, want):
    ok = got == want
    if not ok:
        FAILURES.append(label)
    print("%-4s %-52s got=%-30r want=%r"
          % ("ok" if ok else "FAIL", label, got, want))


def at(items, index, field=None):
    """items[index][field], or a sentinel - NEVER an IndexError.

    A test that indexes straight into a list it did not get turns a FAIL into
    a traceback, and the traceback stops the rest of the suite. The mutation
    that shortened the list is then recorded as "errored", which proves
    nothing, in place of "caught", which is what it was.
    """
    try:
        value = items[index]
    except Exception:
        return "<nothing at index %d of %d>" % (index, len(items or []))
    if field is None:
        return value
    try:
        return value[field]
    except Exception:
        return "<index %d has no %r>" % (index, field)


def file_text(path):
    """A file's contents, or a sentinel. Never raises."""
    try:
        return io.open(path, encoding="utf-8").read()
    except Exception as exc:
        return "<%s could not be read: %s>" % (os.path.basename(path), exc)


class Entry(object):
    def __init__(self, text, name, ts):
        self.Text = text
        self.Name = name
        self.Timestamp = ts
        self.Type = "Regular"


class StubJournal(object):
    def __init__(self):
        self.entries = []

    def GetJournalEntry(self, after):
        return [e for e in self.entries if e.Timestamp > after]


SCRIPT_DIR = [""]          # where the stub says the script lives


class StubMisc(object):
    def SendMessage(self, msg, color=0, wait=False):
        MSGS.append(msg)

    def Pause(self, ms):
        pass

    def CurrentScriptDirectory(self):
        # The real Razor call. "" means "I do not know", which is what the
        # script has to cope with when it is run from somewhere unexpected.
        return SCRIPT_DIR[0]


class Item(object):
    def __init__(self, serial, item_id, hue, name="", props=None):
        self.Serial = serial
        self.ItemID = item_id
        self.Hue = hue
        self.Name = name
        self._props = props or []


class Backpack(object):
    Serial = 0x41D40F58

    @property
    def Contains(self):
        # Razor hands back a snapshot of the container's contents. The scan in
        # SETUP_MODE walks this.
        return list(PACK)


class StubPlayer(object):
    Name = "Testchar"
    Serial = 0x0001A2B3
    Backpack = Backpack()

    class Position(object):
        X = 100
        Y = 100

    def ChatSay(self, a, b=None):
        SAID.append(b if b is not None else a)

    def HeadMessage(self, hue, msg):
        MSGS.append("HEAD:" + msg)


PACK = []


class StubItems(object):
    def FindByID(self, item_id, hue, container):
        for it in PACK:
            if it.ItemID == item_id and (hue == -1 or it.Hue == hue):
                return it
        return None

    def FindBySerial(self, s):
        for it in PACK:
            if it.Serial == s:
                return it
        return None

    def FindAllByID(self, item_id, hue, container, range=0):
        return [it for it in PACK
                if it.ItemID == item_id and (hue == -1 or it.Hue == hue)]

    def WaitForProps(self, item, delay):
        pass

    def GetPropStringList(self, item):
        return list(item._props)

    def UseItem(self, serial):
        USED.append(serial)

    def WaitForContents(self, bag, delay):
        return True


class Mob(object):
    def __init__(self, serial, name, x, y, tamed=1, bonded=0, body=0xC9,
                 props=None):
        self.Serial = serial
        self.Name = name
        self.tamed = tamed
        self.bonded = bonded
        self.Body = body
        self._props = props or []

        class P(object):
            pass
        self.Position = P()
        self.Position.X = x
        self.Position.Y = y


MOBS = []


class StubMobiles(object):
    class Filter(object):
        def __init__(self):
            self.Enabled = False
            self.RangeMax = None
            self.IsHuman = None
            self.IsGhost = None
            self.CheckIgnoreObject = None

    def ApplyFilter(self, f):
        assert f.RangeMax is not None, "RangeMax must always be set"
        out = list(MOBS)
        # Razor drops human-bodied mobiles when IsHuman is False.
        if getattr(f, "IsHuman", None) is False:
            out = [m for m in out if m.Body not in (0x190, 0x191)]
        return out

    def GetPropValue(self, mob, name):
        return getattr(mob, name, 0)

    def WaitForProps(self, mob, delay):
        pass

    def GetPropStringList(self, mob):
        return list(mob._props)


class StubTarget(object):
    def __init__(self):
        self.has = False
        self.prompt_queue = []
        self.cursor_opens = True

    def ClearQueue(self):
        pass

    def HasTarget(self, flag="Any"):
        return self.has

    def Cancel(self):
        self.has = False

    def WaitForTarget(self, delay, noshow=False):
        if self.cursor_opens:
            self.has = True
        return self.has

    def TargetExecute(self, serial):
        TARGETED.append(serial)
        self.has = False

    def PromptTarget(self, msg="", color=0):
        if not self.prompt_queue:
            return 0
        return self.prompt_queue.pop(0)


JOURNAL = StubJournal()
TARGET = StubTarget()


def load(**overrides):
    src = open(SCRIPT, encoding="utf-8").read()
    src = re.sub(r"^main\(\)\s*$", "", src, flags=re.M)
    env = {"__name__": "pcc_under_test", "Misc": StubMisc(),
           "Player": StubPlayer(), "Items": StubItems(),
           "Mobiles": StubMobiles(), "Journal": JOURNAL, "Target": TARGET,
           "PathFinding": None, "Gumps": None, "Timer": None}
    exec(compile(src, SCRIPT, "exec"), env)
    env.update(overrides)
    return env


print("=" * 100)
print("1. CONFIG VALIDATION - bad entries must be named and skipped, not "
      "silently dropped")
print("=" * 100)
m = load()
m["PET_STATUES"] = [
    {"enabled": True,  "label": "Good",      "id": 0x25AD, "hue": 0x0AB0},
    {"enabled": True,  "label": "No id"},
    {"enabled": False, "label": "Parked",    "id": 0x1111, "hue": None},
    {"enabled": True,  "label": "Dupe",      "id": 0x25AD, "hue": 0x0AB0},
    {"enabled": True,  "label": "Any hue",   "id": 0x4242, "hue": None},
    {"enabled": True,  "label": "Bad id",    "id": "0x99", "hue": None},
]
del MSGS[:]
got = m["valid_statues"]()
check("only usable entries survive", [e["label"] for e in got],
      ["Good", "Any hue"])
check("missing id reported", any("No id" in x and "no \"id\"" in x
                                 for x in MSGS), True)
check("identical entry explained, not silently dropped",
      any("Dupe" in x and "identical to" in x for x in MSGS), True)
check("bad id type reported", any("Bad id" in x for x in MSGS), True)
check("hue None means any hue", m["describe_hue"](None), "any hue")
# A BARE "hue 0x0AB0" reads as a requirement, and after a re-dye it would have
# the player believing their config still matched.
check("a hue says it is only a hint", m["describe_hue"](0x0AB0),
      "hue 0x0AB0 (a hint)")
m2 = load()
m2["HUE_MUST_MATCH"] = True
check("unless it really is required", m2["describe_hue"](0x0AB0),
      "hue 0x0AB0 (required)")

print()
print("=" * 100)
print("2. JOURNAL CURSOR - fire once, ignore history, case-insensitive, "
      "own speech only")
print("=" * 100)
m = load()
JOURNAL.entries = [Entry("anal demons unite!", "Testchar", 10.0)]
m["start_listening"]()
check("pre-existing line is NOT replayed", m["poll_phrases"](), [])

JOURNAL.entries.append(Entry("ANAL Demons Unite!", "Testchar", 20.0))
check("new line fires (case-insensitive)", m["poll_phrases"](), ["deploy"])
check("same line does not fire twice", m["poll_phrases"](), [])

JOURNAL.entries.append(Entry("anal demons return!", "Someone Else", 30.0))
check("other player's speech ignored", m["poll_phrases"](), [])

JOURNAL.entries.append(Entry("hey anal demons return! now", "Testchar", 40.0))
check("recall matches mid-sentence", m["poll_phrases"](), ["recall"])

m2 = load()
m2["ONLY_MY_OWN_SPEECH"] = False
JOURNAL.entries = [Entry("anal demons unite!", "Someone Else", 50.0)]
m2["start_listening"]()
JOURNAL.entries.append(Entry("anal demons unite!", "Someone Else", 60.0))
check("ONLY_MY_OWN_SPEECH=False lets others trigger",
      m2["poll_phrases"](), ["deploy"])

print()
print("=" * 100)
print("3. DEPLOY")
print("=" * 100)
m = load()
del PACK[:]
PACK.extend([Item(0x900, 0x25AD, 0x0AB0, "Statue A"),
             Item(0x901, 0x984A, 0x0776, "Statue B")])
m["PET_STATUES"] = [
    {"enabled": True, "label": "A", "id": 0x25AD, "hue": 0x0AB0},
    {"enabled": True, "label": "B", "id": 0x984A, "hue": 0x0776},
    {"enabled": True, "label": "Missing", "id": 0xDEAD, "hue": None},
]
del MSGS[:]; del SAID[:]; del USED[:]
n = m["deploy"](m["valid_statues"]())
check("released the two present statues", n, 2)
check("used both serials", USED, [0x900, 0x901])
check("emote said once per statue", SAID.count("[e fart"), 2)
check("guard command said once", SAID.count("all guard me"), 1)
check("missing statue named in log",
      any("Missing" in x and "Not in your pack" in x for x in MSGS), True)

print()
print("   -- no statues at all --")
del PACK[:]
del MSGS[:]; del SAID[:]; del USED[:]
n = m["deploy"](m["valid_statues"]())
check("nothing released", n, 0)
check("does NOT issue guard command", SAID.count("all guard me"), 0)
check("tells the user how to fix it",
      any("SETUP_MODE" in x for x in MSGS), True)

print()
print("=" * 100)
print("4. RECALL / SHRINK")
print("=" * 100)
m = load()
del PACK[:]
PACK.append(Item(0x950, 0x1374, 0x0000, "shrink tool"))
del MOBS[:]
MOBS.extend([Mob(0xB01, "Rex", 110, 100),          # 10 away
             Mob(0xB02, "Fluffy", 102, 100),       # 2 away  - closest
             Mob(0xB03, "Spot", 105, 100)])        # 5 away
del MSGS[:]; del TARGETED[:]
TARGET.has = False
n = m["recall"]()
check("shrank all three", n, 3)
check("closest first", TARGETED, [0xB02, 0xB03, 0xB01])

print()
print("   -- SHRINK_MAX_PETS caps it --")
m["SHRINK_MAX_PETS"] = 2
del TARGETED[:]
m["recall"]()
check("respects the cap", TARGETED, [0xB02, 0xB03])

print()
print("   -- name allowlist --")
m["SHRINK_MAX_PETS"] = 5
m["SHRINK_ONLY_THESE_NAMES"] = ["fluffy"]
del TARGETED[:]
m["recall"]()
check("only the named pet is shrunk", TARGETED, [0xB02])

print()
print("   -- no shrink tool --")
m["SHRINK_ONLY_THESE_NAMES"] = []
del PACK[:]
del MSGS[:]; del TARGETED[:]
n = m["recall"]()
check("shrinks nothing", n, 0)
check("nothing targeted", TARGETED, [])
check("says the tool is missing",
      any("Shrink tool not found" in x for x in MSGS), True)

print()
print("   -- a leaked cursor must not eat the target --")
m = load()
del PACK[:]
PACK.append(Item(0x950, 0x1374, 0x0000, "shrink tool"))
del MOBS[:]
MOBS.append(Mob(0xB01, "Rex", 101, 100))
del TARGETED[:]
TARGET.has = True                     # stale cursor left open by something else
m["recall"]()
check("stale cursor cleared, shrink still lands", TARGETED, [0xB01])

print()
print("   -- tool never opens a cursor --")
del TARGETED[:]; del MSGS[:]
TARGET.cursor_opens = False
TARGET.has = False
n = m["recall"]()
check("nothing targeted when no cursor", TARGETED, [])
check("reports the missing cursor",
      any("did not ask for a target" in x for x in MSGS), True)
check("cursor left clean for the next action", TARGET.HasTarget(), False)
TARGET.cursor_opens = True

print()
print("=" * 100)
print("5. SETUP MODE - the generated block must be valid, re-loadable config")
print("=" * 100)
# DELIBERATELY SOMEWHERE THE PET FILE CANNOT BE WRITTEN, so setup falls back
# to printing Python for the player to paste. That fallback is the thing under
# test here; the pet file itself is tested in section 10.
#
# A DIRECTORY standing where the file should go, rather than SCRIPT_DIR = "".
# "" only blocks the write while pet_file_path refuses an empty folder, so a
# bug or a mutation in that one line used to stop the fallback firing, collapse
# every verdict below into one KeyError, AND write a pets file into the repo.
# open() cannot write over a directory whatever the path logic decides.
BLOCKED_DIR = tempfile.mkdtemp(prefix="pcc_nofile_")
os.mkdir(os.path.join(BLOCKED_DIR, "petcommandcenter2.pets.txt"))
SCRIPT_DIR[0] = BLOCKED_DIR
m = load()
del PACK[:]
PACK.extend([Item(0x900, 0x25AD, 0x0AB0, "Fire Steed Statue"),
             Item(0x901, 0x984A, 0x0776, 'A "Quoted" Statue'),
             Item(0x950, 0x1374, 0x0000, "shrink tool")])
TARGET.prompt_queue = [0x900, 0x901, 0, 0x950]   # two statues, ESC, then tool
del MSGS[:]
m["run_setup"]()
block = "\n".join(m["_setup_lines"])
print(block)

code = "\n".join(l for l in m["_setup_lines"]
                 if l.startswith(("PET_STATUES", "    {", "]",
                                  "SHRINK_TOOL_ID", "SHRINK_TOOL_HUE")))
ns = {}
try:
    exec(compile(code, "<generated>", "exec"), ns)
    ok = True
except Exception as exc:
    ok = False
    print("EXEC FAILED: %s" % exc)
check("generated block is valid Python", ok, True)
check("two statues captured", len(ns.get("PET_STATUES", [])), 2)
check("ids read off the items",
      [e["id"] for e in ns.get("PET_STATUES", [])], [0x25AD, 0x984A])
# THE INVERTED TEST. This used to assert [0x0AB0, 0x0776] - that setup wrote
# the hue of every statue into its entry. That is the bug the player hit: they
# dyed their animals, every statue changed colour with them, and all five
# entries stopped matching at once. Two unique ItemIDs need no hue to tell them
# apart, so setup must not write one.
check("NO hue is written when the ItemID is already unique",
      ["hue" in e for e in ns.get("PET_STATUES", [])], [False, False])
check("shrink tool captured", ns.get("SHRINK_TOOL_ID"), 0x1374)
check("and no hue is written for the tool either",
      ns.get("SHRINK_TOOL_HUE"), None)
check("quotes in a pet name do not break the block",
      at(ns.get("PET_STATUES", []), 1, "label"), "A 'Quoted' Statue")

# The generated block must survive being fed back into the real validator.
m3 = load()
m3["PET_STATUES"] = ns.get("PET_STATUES", [])
check("generated block passes the real validator",
      [e["label"] for e in m3["valid_statues"]()],
      ["Fire Steed Statue", "A 'Quoted' Statue"])


print()
print("=" * 100)
print("6. SHRUNKEN PETS - all share ItemID 0x2107 hue 0x0000 (from a real")
print("   Enhanced Item Inspector dump). Regression: one went missing.")
print("=" * 100)

# Verbatim shape of the real tooltip, fields concatenated as they arrive.
def shrunk(serial, pet_name, breed="TownInvader"):
    return Item(serial, 0x2107, 0x0000, "a shrunken pet", [
        "A Shrunken Pet", "Blessed", "Weight: 10 Stones",
        "Name: %sBreed: %sGender: Male" % (pet_name, breed),
        "Owner: Fred Kruger",
    ])

m = load()
del PACK[:]
PACK.extend([shrunk(0x1, "Mike Hawk"), shrunk(0x2, "Rex"), shrunk(0x3, "Spot")])

check("pet name parsed out of concatenated tooltip, casing kept",
      m["pet_label"](PACK[0]), "Mike Hawk")
check("breed does not bleed into the name",
      m["tooltip_field"](m["item_tooltip_raw"](PACK[0]), "breed"),
      "Town Invader")

m["PET_STATUES"] = [{"enabled": True, "label": "Shrunken pets", "id": 0x2107}]
entries = m["valid_statues"]()
del USED[:]
n = m["deploy"](entries)
check("ONE entry releases ALL identical shrunken pets", n, 3)
check("every serial used", sorted(USED), [0x1, 0x2, 0x3])

print()
print("   -- identical entries are no longer dropped as duplicates --")
m["PET_STATUES"] = [
    {"enabled": True, "label": "Mike Hawk", "id": 0x2107, "name": "Mike Hawk"},
    {"enabled": True, "label": "Rex", "id": 0x2107, "name": "Rex"},
]
del MSGS[:]
kept = m["valid_statues"]()
check("name-qualified entries both survive",
      [e["label"] for e in kept], ["Mike Hawk", "Rex"])
del USED[:]
n = m["deploy"](kept)
check("each releases only its own pet", n, 2)
check("correct serials, not the same one twice", sorted(USED), [0x1, 0x2])

print()
print("   -- a pet is never released twice by two entries --")
m["PET_STATUES"] = [
    {"enabled": True, "label": "Mike Hawk", "id": 0x2107, "name": "Mike Hawk"},
    {"enabled": True, "label": "All the rest", "id": 0x2107},
]
del USED[:]
n = m["deploy"](m["valid_statues"]())
check("three pets, three releases, no double-use", n, 3)
check("no serial used twice", len(set(USED)), 3)

print()
print("   -- count caps an entry --")
m["PET_STATUES"] = [{"enabled": True, "label": "Two only", "id": 0x2107,
                     "count": 2}]
del USED[:]
n = m["deploy"](m["valid_statues"]())
check("count respected", n, 2)

print()
print("   -- statues and shrunken pets together --")
del PACK[:]
PACK.extend([Item(0x900, 0x25AD, 0x0AB0, "Statue A"),
             shrunk(0x1, "Mike Hawk"), shrunk(0x2, "Rex")])
m["PET_STATUES"] = [
    {"enabled": True, "label": "Pet 1", "id": 0x25AD, "hue": 0x0AB0},
    {"enabled": True, "label": "Shrunken pets", "id": 0x2107},
]
del USED[:]
n = m["deploy"](m["valid_statues"]())
check("mixed pack fully deployed", n, 3)
check("statue and both shrunken pets", sorted(USED), [0x1, 0x2, 0x900])

print()
print("   -- SETUP_MODE emits the name-qualified form for identical items --")
SCRIPT_DIR[0] = BLOCKED_DIR     # the paste fallback again - see section 5
m = load()
del PACK[:]
PACK.extend([shrunk(0x1, "Mike Hawk"), shrunk(0x2, "Rex"),
             Item(0x950, 0x1374, 0x0000, "shrink tool")])
TARGET.prompt_queue = [0x1, 0x2, 0, 0x950]
m["run_setup"]()
block = NL.join(m["_setup_lines"])
print(block)
code = NL.join(l for l in m["_setup_lines"]
                 if l.startswith(("PET_STATUES", "    {", "]",
                                  "SHRINK_TOOL_ID", "SHRINK_TOOL_HUE")))
ns = {}
exec(compile(code, "<generated>", "exec"), ns)
PS = ns.get("PET_STATUES", [])
check("setup emitted two distinct entries", len(PS), 2)
check("labels keep their capitalisation",
      [e["label"] for e in PS], ["Mike Hawk", "Rex"])
check("both carry a name filter", bool(PS) and all(e.get("name")
                                                   for e in PS), True)
# The name is what tells two shrunken pets apart, so the hue is still not
# needed even here - and a name survives a dye tub, which is the point.
check("the name does the work, so still no hue",
      any("hue" in e for e in PS), False)

m4 = load()
m4["PET_STATUES"] = ns.get("PET_STATUES", [])
del PACK[:]
PACK.extend([shrunk(0x1, "Mike Hawk"), shrunk(0x2, "Rex")])
del USED[:]
n = m4["deploy"](m4["valid_statues"]())
check("generated config deploys BOTH pets", n, 2)
check("no pet missed", sorted(USED), [0x1, 0x2])


print()
print("=" * 100)
print("7. HUMAN-BODIED PETS - Bioengineered pet, body 0x0191, status is the")
print("   bare tooltip line \"(bonded)\" (real Enhanced Mobile Inspector dump)")
print("=" * 100)

# Verbatim from the dump: no numeric bonded/tamed, human body.
MIKE = Mob(0x0001A75A, "Mike Hawk", 101, 100, tamed=0, bonded=0, body=0x0191,
           props=["Undead Town Invader",
                  "Bioengineered PetGeneration: 1Level: 81Gender: MalePow",
                  "guarding", "(bonded)"])
DOG = Mob(0xB01, "Rex", 103, 100, tamed=1, bonded=0, body=0xD9)
STRANGER = Mob(0xC01, "Random Player", 102, 100, tamed=0, bonded=0, body=0x190,
               props=["a wandering healer"])

m = load()
check("bare '(bonded)' tooltip is recognised", m["looks_like_pet"](MIKE), True)
check("numeric tamed still recognised", m["looks_like_pet"](DOG), True)
check("a plain human is NOT a pet", m["looks_like_pet"](STRANGER), False)

del MOBS[:]
MOBS.extend([MIKE, DOG, STRANGER])
del PACK[:]
PACK.append(Item(0x950, 0x1374, 0x0000, "shrink tool"))
del TARGETED[:]
TARGET.has = False
n = m["recall"]()
check("human-bodied pet IS shrunk", 0x0001A75A in TARGETED, True)
check("shrank both pets, not the stranger", n, 2)
check("stranger never targeted", 0xC01 in TARGETED, False)

print()
print("   -- regression: the old IsHuman=False filter dropped it --")
m2 = load()
m2["SHRINK_INCLUDE_HUMAN_BODIES"] = False
del TARGETED[:]
m2["recall"]()
check("with human bodies excluded, Mike Hawk is missed (the old bug)",
      0x0001A75A in TARGETED, False)

print()
print("   -- the player is never targeted --")
m3 = load()
ME = Mob(StubPlayer.Serial if hasattr(StubPlayer, "Serial") else 0xDEAD,
         "Testchar", 100, 100, tamed=0, bonded=1, body=0x190)
del MOBS[:]
MOBS.extend([ME, DOG])
del TARGETED[:]
m3["recall"]()
check("self excluded from shrink", ME.Serial in TARGETED, False)

print()
print("=" * 100)
print("9. THE REPORTED BUG - dyeing a pet dyes its STATUE, and the statue")
print("   must still be found. (2026-12-01)")
print("=" * 100)

# The five statues from the shipped config, each with its own ItemID, and the
# hue the player had written down before they re-dyed their animals.
SHIPPED = [
    {"enabled": True, "label": "Pet 1", "id": 0x25AD, "hue": 0x0AB0},
    {"enabled": True, "label": "Pet 2", "id": 0x984A, "hue": 0x0776},
    {"enabled": True, "label": "Pet 3", "id": 0x25A5, "hue": 0x0481},
]

m = load()
m["PET_STATUES"] = SHIPPED
del PACK[:]
# Same statues, EVERY ONE RE-DYED. Not one hue matches the config any more.
PACK.extend([Item(0x900, 0x25AD, 0x0333, "statue one"),
             Item(0x901, 0x984A, 0x0444, "statue two"),
             Item(0x902, 0x25A5, 0x0555, "statue three")])
del USED[:]
del MSGS[:]
m["deploy"](m["valid_statues"]())
check("all three re-dyed statues are still released",
      sorted(USED), [0x900, 0x901, 0x902])
check("nothing is reported missing",
      any("Not in your pack" in x for x in MSGS), False)
check("the drift is explained, with the hue that is actually there",
      any("hue has changed" in x and "0x0333" in x for x in MSGS), True)
check("and it says why, so it does not read as a fault",
      any("Re-dyeing a pet re-dyes its statue" in x for x in MSGS), True)

print()
print("   -- said ONCE a run, not once a lookup --")
m = load()
m["PET_STATUES"] = SHIPPED[:1]
del PACK[:]
PACK.append(Item(0x900, 0x25AD, 0x0333, "statue one"))
del MSGS[:]
m["find_all_in_pack"](0x25AD, 0x0AB0)
m["find_all_in_pack"](0x25AD, 0x0AB0)
m["find_all_in_pack"](0x25AD, 0x0AB0)
check("three lookups, one warning",
      len([x for x in MSGS if "hue has changed" in x]), 1)

print()
print("   -- a hue that still matches NARROWS, it does not widen --")
m = load()
del PACK[:]
PACK.extend([Item(0x910, 0x2107, 0x0001, "a shrunken pet"),
             Item(0x911, 0x2107, 0x0002, "a shrunken pet")])
got = m["find_all_in_pack"](0x2107, 0x0002)
check("the matching hue picks exactly one of the two",
      [i.Serial for i in got], [0x911])

print()
print("   -- HUE_MUST_MATCH = True restores the strict behaviour --")
m = load()
m["HUE_MUST_MATCH"] = True
del PACK[:]
PACK.append(Item(0x900, 0x25AD, 0x0333, "re-dyed"))
del MSGS[:]
check("a drifted hue is a miss again", m["find_all_in_pack"](0x25AD, 0x0AB0),
      [])
check("and it says HUE_MUST_MATCH is why",
      any("HUE_MUST_MATCH is True" in x for x in MSGS), True)

print()
print("   -- told apart by hue ALONE is called out while reading the config --")
m = load()
del MSGS[:]
m["valid_statues"]([
    {"enabled": True, "label": "Red one", "id": 0x25AD, "hue": 0x0021},
    {"enabled": True, "label": "Blue one", "id": 0x25AD, "hue": 0x0003},
])
check("the dye-tub trap is named",
      any("told apart by hue alone" in x for x in MSGS), True)
check("and the fix is given", any('"name"' in x and "dyed" in x
                                  for x in MSGS), True)

print()
print("   -- an entry with NO hue was never affected, and says nothing --")
m = load()
del PACK[:]
PACK.append(Item(0x900, 0x25AD, 0x0333, "any colour"))
del MSGS[:]
check("no hue, no problem", [i.Serial for i in
                             m["find_all_in_pack"](0x25AD, None)], [0x900])
# THE PART THAT WAS NEVER ASSERTED. "No hue" must not quietly come to mean
# "hue 0" - the item comes back either way, so the only visible difference is
# a drift warning about a hue the player never wrote down.
check("and not one word about drift",
      any("hue has changed" in x for x in MSGS), False)
check("an item whose hue IS 0 is no different",
      [i.Serial for i in m["find_all_in_pack"](0x25AD, None)], [0x900])


print()
print("=" * 100)
print("10. THE PET FILE - setup writes it, the script reads it, and a bad")
print("    line costs that line only.")
print("=" * 100)

SCRIPT_DIR[0] = tempfile.mkdtemp(prefix="pcc_pets_")
PET_PATH = os.path.join(SCRIPT_DIR[0], "petcommandcenter2.pets.txt")

m = load()
check("the file is placed beside the script", m["pet_file_path"](), PET_PATH)

print()
print("   -- round trip: written, read back, and it validates --")
ok, where = m["write_pet_file"]([
    {"enabled": True, "label": "Mike Hawk", "id": 0x2107, "hue": None,
     "name": "Mike Hawk", "count": None},
    {"enabled": True, "label": "Fire Steed", "id": 0x25AD, "hue": None,
     "name": "", "count": 2},
    {"enabled": False, "label": "Retired", "id": 0x25B7, "hue": 0x0AB0,
     "name": "", "count": None},
], {"id": 0x1374, "hue": None})
check("it writes", ok, True)
check("to the right place", where, PET_PATH)

pets, tool, problems = m["read_pet_file"](PET_PATH)
check("no parse problems", problems, [])
check("all three pets come back", len(pets), 3)
check("labels survive", [p["label"] for p in pets],
      ["Mike Hawk", "Fire Steed", "Retired"])
check("the name filter survives", at(pets, 0, "name"), "Mike Hawk")
check("count survives", at(pets, 1, "count"), 2)
check("a parked pet comes back parked", at(pets, 2, "enabled"), False)
check("a hue written by hand still round-trips",
      at(pets, 2, "hue"), 0x0AB0)
check("the tool comes back", tool, {"id": 0x1374, "hue": None})
check("and the whole lot passes the real validator",
      [e["label"] for e in m["valid_statues"](pets)],
      ["Mike Hawk", "Fire Steed"])

print()
print("   -- the file WINS over the list in the script --")
m2 = load()
m2["PET_STATUES"] = [{"enabled": True, "label": "From the script",
                      "id": 0x1111}]
raw, source = m2["configured_statues"]()
check("the pet file is what gets used", [p["label"] for p in raw],
      ["Mike Hawk", "Fire Steed", "Retired"])
check("and it says where from", source, PET_PATH)

print()
print("   -- the tool line stands in for section 4, and says so --")
m2 = load()
m2["SHRINK_TOOL_ID"] = 0x9999
del MSGS[:]
m2["configured_statues"]()
check("the file's tool is adopted", m2["SHRINK_TOOL_ID"], 0x1374)
check("with both values logged, so it is traceable",
      any("0x1374" in x and "0x9999" in x for x in MSGS), True)

print()
print("   -- a pet called \"Mike | Hawk\" does not corrupt the file --")
# | separates fields and # starts a comment. Player-chosen names reach this.
m4 = load()
ok, where = m4["write_pet_file"]([
    {"enabled": True, "label": "Mike | Hawk", "id": 0x2107,
     "name": "Mike # Hawk", "count": None},
], None)
check("it still writes", ok, True)
pets, _, problems = m4["read_pet_file"](PET_PATH)
check("and reads back clean", problems, [])
check("one pet, not a parse error", len(pets), 1)
check("the pipe became a space", at(pets, 0, "label"), "Mike Hawk")
check("so did the hash, and the filter still matches the tooltip",
      at(pets, 0, "name"), "Mike Hawk")
check("file_safe flattens a newline too",
      m4["file_safe"]("a" + NL + "b"), "a b")

print()
print("   -- a write that cannot happen is reported, not assumed --")
# A DIRECTORY where the file should go: open() for writing raises, and
# write_pet_file has to say so rather than report a success.
BLOCKED = tempfile.mkdtemp(prefix="pcc_blocked_")
os.mkdir(os.path.join(BLOCKED, "petcommandcenter2.pets.txt"))
SCRIPT_DIR[0] = BLOCKED
m4 = load()
ok, why = m4["write_pet_file"]([{"enabled": True, "label": "X",
                                 "id": 0x25AD}], None)
check("it refuses", ok, False)
check("and says it could not be written", "could not be written" in why, True)
SCRIPT_DIR[0] = os.path.dirname(PET_PATH)

print()
print("   -- ONE bad line costs that line, not the file --")
with io.open(PET_PATH, "w", newline="") as fh:
    fh.write(NL.join([
        "# a comment",
        "",
        "pet: Good one | id=0x25AD",
        "pet: Typo | id=notanumber",
        "pet: No id at all",
        "pet: Bad key | id=0x25B7 | nmae=Fluffy",
        "pet off: Parked | id=0x429E",
        "pet: Second good | id=0x984A",
        "",
    ]))
m3 = load()
pets, tool, problems = m3["read_pet_file"](PET_PATH)
check("the three good lines survive", [p["label"] for p in pets],
      ["Good one", "Parked", "Second good"])
check("three problems reported", len(problems), 3)
check("each by line number", [n for n, _ in problems], [4, 5, 6])
check("the typo names the field", "id=" in str(at(problems, 0, 1)), True)
check("a missing id says so", "no id" in str(at(problems, 1, 1)), True)
check("a misspelt key is an error, NOT ignored",
      "there is no" in str(at(problems, 2, 1)), True)

print()
print("   -- a pet file that cannot be READ is reported, not treated as "
      "empty --")
# A DIRECTORY where the file should be: open() for reading raises. Treating
# that as "no pets" would quietly fall back to the script's own list and give
# the player no idea their file is unreachable.
UNREADABLE = tempfile.mkdtemp(prefix="pcc_unreadable_")
os.mkdir(os.path.join(UNREADABLE, "petcommandcenter2.pets.txt"))
SCRIPT_DIR[0] = UNREADABLE
m3 = load()
pets, tool, problems = m3["read_pet_file"](m3["pet_file_path"]())
check("no pets come back", pets, [])
check("one problem, not silence", len(problems), 1)
check("reported against the file, not a line", at(problems, 0, 0), 0)
check("and it says it could not be read",
      "could not be read" in str(at(problems, 0, 1)), True)
del MSGS[:]
m3["PET_STATUES"] = [{"enabled": True, "label": "From the script",
                      "id": 0x1111}]
raw, source = m3["configured_statues"]()
check("the player is told", any("could not be read" in x for x in MSGS), True)
check("and the script's list keeps them running",
      [p["label"] for p in raw], ["From the script"])
SCRIPT_DIR[0] = os.path.dirname(PET_PATH)

print()
print("   -- an empty file falls back to the script, loudly --")
with io.open(PET_PATH, "w", newline="") as fh:
    fh.write("# nothing here" + NL)
m3 = load()
m3["PET_STATUES"] = [{"enabled": True, "label": "From the script",
                      "id": 0x1111}]
del MSGS[:]
raw, source = m3["configured_statues"]()
check("the script's own list is used", [p["label"] for p in raw],
      ["From the script"])
check("source is blank, so preflight can say so", source, "")
check("and the fallback is announced",
      any("no usable pet lines" in x for x in MSGS), True)

print()
print("   -- with no folder to put it in, writing FAILS rather than lying --")
SCRIPT_DIR[0] = ""
m3 = load()
check("no path", m3["pet_file_path"](), "")
ok, why = m3["write_pet_file"]([{"enabled": True, "label": "X",
                                 "id": 0x25AD}], None)
check("it refuses", ok, False)
check("and says why", "nowhere to put it" in why, True)
SCRIPT_DIR[0] = os.path.dirname(PET_PATH)


print()
print("=" * 100)
print("11. SETUP_MODE FOR A FIRST-TIME USER - scan, one keypress, a check,")
print("    and a file it never has to paste.")
print("=" * 100)

PETS_IN_PACK = [shrunk(0x1, "Mike Hawk"), shrunk(0x2, "Rex"),
                Item(0x900, 0x25AD, 0x0AB0, "Fire Steed Statue",
                     ["Fire Steed Statue", "Name: BlazeBreed: Steed"]),
                Item(0x990, 0x1BF2, 0x0000, "iron ingots",
                     ["5000 iron ingots", "Weight: 500 Stones"])]

print("   -- the scan lists pets and leaves the ingots alone --")
m = load()
del PACK[:]
PACK.extend(PETS_IN_PACK)
found = m["scan_pack_for_pets"]()
check("three pets found, the ingots skipped",
      [label for label, _ in found], ["Mike Hawk", "Rex", "Blaze"])
check("ingots are not pet-like", m["looks_like_a_pet_item"](PACK[3]), False)

print()
print("   -- ESC at step 2 takes the whole scan: setup is ONE keypress --")
m = load()
del PACK[:]
PACK.extend(PETS_IN_PACK)
del MSGS[:]
os.remove(PET_PATH) if os.path.exists(PET_PATH) else None
TARGET.prompt_queue = [0, 0]              # ESC at step 2, ESC at step 3
entries = m["run_setup"]()
check("all three scanned pets were taken", len(entries), 3)
check("it says that is what it did",
      any("taking all 3" in x.lower() for x in MSGS), True)
check("the pet file was written", os.path.exists(PET_PATH), True)
check("it tells you the path", any(PET_PATH in x for x in MSGS), True)
check("and the one remaining manual step",
      any("SETUP_MODE = False" in x for x in MSGS), True)

pets, tool, problems = m["read_pet_file"](PET_PATH)
check("what it wrote reads straight back", len(pets), 3)
check("with no problems", problems, [])
check("and passes the real validator", len(m["valid_statues"](pets)), 3)
check("ESC on the tool leaves section 4 alone", tool, None)

print()
print("   -- the written file carries no hues, so dyeing cannot break it --")
body = file_text(PET_PATH)
lines = [l for l in body.split(NL) if l.startswith("pet")]
check("three pet lines", len(lines), 3)
check("not one of them pins a hue",
      any("hue=" in l for l in lines), False)
check("the file explains its own format",
      "pet: whatever you want to call it" in body, True)
check("and opens without a gap in it",
      ("tool: id=0x1374" + NL + NL + "version: 1") in body, True)

print()
print("   -- clicking the same item twice does not duplicate the pet --")
m = load()
del PACK[:]
PACK.extend(PETS_IN_PACK)
del MSGS[:]
TARGET.prompt_queue = [0x900, 0x900, 0, 0]
entries = m["run_setup"]()
check("one pet, not two", len(entries), 1)
check("the second click is called out",
      any("same item as #1" in x for x in MSGS), True)

print()
print("   -- the check step SEARCHES the pack and reports a miss --")
m = load()
del PACK[:]
PACK.append(Item(0x900, 0x25AD, 0x0AB0, "Fire Steed Statue"))
del MSGS[:]
m["setup_verify"]([
    {"enabled": True, "label": "Really there", "id": 0x25AD},
    {"enabled": True, "label": "Not there", "id": 0x7777},
    {"enabled": True, "label": "Name never matches", "id": 0x25AD,
     "name": "Nobody"},
])
check("the one that is there is OK",
      any("OK" in x and "Really there" in x for x in MSGS), True)
check("a missing ItemID is a MISS",
      any("MISS" in x and "Not there" in x for x in MSGS), True)
check("so is a name filter that matches nothing",
      any("MISS" in x and "Name never matches" in x for x in MSGS), True)
check("and the player is told to check them",
      any("find nothing" in x for x in MSGS), True)

print()
print("   -- an empty pack and ESC: explained, not a silent no-op --")
m = load()
del PACK[:]
del MSGS[:]
TARGET.prompt_queue = [0]
check("nothing written", m["run_setup"](), [])
check("and it says what to do instead",
      any("press ESC at step 2" in x for x in MSGS), True)

print()
print("   -- nothing is ever deployed or shrunk in setup --")
m = load()
del PACK[:]
PACK.extend(PETS_IN_PACK)
del USED[:]
del TARGETED[:]
TARGET.prompt_queue = [0, 0]
m["run_setup"]()
check("no item was used", USED, [])
check("no mobile was targeted", TARGETED, [])


print()
print("=" * 100)
if FAILURES:
    print("%d FAILURE(S): %s" % (len(FAILURES), ", ".join(FAILURES)))
    sys.exit(1)
print("all checks passed")
