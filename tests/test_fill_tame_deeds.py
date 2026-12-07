"""
Offline tests for FillTameDeeds.py.
==================================

Run with CPython 3 from the repo root:

    python tests/test_fill_tame_deeds.py

Same approach as test_tame_animals.py: the real script is exec'd with the
trailing main() stripped and stub Razor globals injected, and the real
functions are called. The taming half is TameAndFill's and is covered there;
this covers what is new - who gets killed, with what, paragons, and the
Account Runebook walk.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "Scripts", "FillTameDeeds.py")

FAILURES = []


def check(label, got, want):
    if got != want:
        FAILURES.append("%s: got %r, want %r" % (label, got, want))


# --------------------------------------------------------------------------
# Stubs
# --------------------------------------------------------------------------

class StubMisc(object):
    def __init__(self):
        self.ignored = []

    def SendMessage(self, *args):
        pass

    def Pause(self, ms):
        pass

    def ClearIgnore(self):
        self.ignored = []

    def IgnoreObject(self, serial):
        self.ignored.append(serial)


class Point(object):
    def __init__(self, x, y):
        self.X = x
        self.Y = y


class StubPlayer(object):
    Serial = 0x0001A2B3
    Backpack = None
    Hits = 100
    HitsMax = 100
    Mana = 100
    IsGhost = False
    Position = Point(100, 100)

    @staticmethod
    def DistanceTo(mob):
        """UO distance is Chebyshev - the diagonal costs the same as
        a straight step, which is what the server measures range by."""
        try:
            return max(abs(mob.Position.X - StubPlayer.Position.X),
                       abs(mob.Position.Y - StubPlayer.Position.Y))
        except Exception:
            return 0


class Mob(object):
    def __init__(self, serial, name, notoriety=3, body=0x17, props=None,
                 human=False, color=0, hits=25, hits_max=25):
        self.Serial = serial
        self.Name = name
        self.Notoriety = notoriety
        self.Body = body
        self.IsHuman = human
        self.IsGhost = False
        self.Color = color
        self.Hits = hits
        self.HitsMax = hits_max
        self.Position = Point(109, 100)
        self._props = props or []


class StubMobiles(object):
    def __init__(self):
        self.by_serial = {}

    def WaitForProps(self, mob, delay):
        pass

    def WaitForStats(self, serial, delay):
        pass

    def FindBySerial(self, serial):
        return self.by_serial.get(serial)

    def SingleClick(self, mob):
        pass

    def GetPropStringList(self, mob):
        return list(mob._props)


class StubStatics(object):
    """The client's map. `land` maps (x, y) -> height; anything not listed
    reads as 0, which is ordinary flat ground."""

    def __init__(self, land=None, broken=False, houses=None):
        self.land = dict(land or {})
        self.broken = broken
        self.asked = []
        self.houses = set(houses or ())
        self.house_asks = []

    def GetLandZ(self, x, y, facet):
        self.asked.append((x, y, facet))
        if self.broken:
            raise RuntimeError("no map loaded")
        return self.land.get((x, y), 0)

    def CheckDeedHouse(self, x, y):
        self.house_asks.append((x, y))
        if self.broken:
            raise RuntimeError("no multis loaded")
        return (x, y) in self.houses


class NoHouseStatics(object):
    """A Razor build whose Statics has no CheckDeedHouse."""

    def GetLandZ(self, x, y, facet):
        return 0


class DrawnGump(object):
    """What Gumps.CreateGump hands back: somewhere to collect the pieces."""

    def __init__(self):
        self.labels = []
        self.gumpDefinition = ""
        self.gumpStrings = []


class StubGumps(object):
    def __init__(self):
        self.lines = []
        self.layout = ""
        self.sent = []          # [(gumpid, [label text, ...])]
        self.closed = []
        self.explode = False    # make the whole builder throw

    # --- the builder half, for the watch window -------------------------
    def CreateGump(self, movable=False, closable=True, disposable=True,
                   resizeable=False):
        if self.explode:
            raise RuntimeError("no gumps on this build")
        return DrawnGump()

    def AddBackground(self, gd, x, y, w, h, gid):
        pass

    def AddAlphaRegion(self, gd, x, y, w, h):
        pass

    def AddLabel(self, gd, x, y, hue, text):
        gd.labels.append(text)

    def AddLabelCropped(self, gd, x, y, w, h, hue, text):
        gd.labels.append(text)
        self._last = gd

    def SendGump(self, gid, serial, x, y, definition, strings):
        self.sent.append((gid, list(getattr(self, "_last", DrawnGump()).labels)))

    def CloseGump(self, gid):
        self.closed.append(gid)

    # --- the reading half, which was already here -----------------------
    def HasGump(self, gid):
        return True

    def GetLineList(self, gid, data_only=False):
        return list(self.lines)

    def GetGumpRawLayout(self, gid):
        return self.layout


def load_script():
    with open(SCRIPT, encoding="utf-8") as fh:
        source = fh.read()
    source = re.sub(r"^main\(\)\s*$", "", source, flags=re.M)
    env = {
        "__name__": "fill_tame_deeds_under_test",
        "Misc": StubMisc(),
        "Player": StubPlayer(),
        "Items": None,
        "Mobiles": StubMobiles(),
        "Journal": None,
        "Target": None,
        "PathFinding": None,
        "Gumps": StubGumps(),
        "Statics": StubStatics(),
        "Spells": None,
    }
    exec(compile(source, SCRIPT, "exec"), env)
    return env


def hold_deeds(m, *names):
    """Pretend the pack holds unfilled deeds for these species."""
    m["_active"].clear()
    for name in names:
        m["_active"][name] = {"species": m["_species"][name], "deed": 1}
    m["_hostile_verdict"].clear()


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------

def test_no_harvest_left(m):
    with open(SCRIPT, encoding="utf-8") as fh:
        text = fh.read()
    check("no HARVEST_ config or code", "HARVEST_" in text, False)
    check("no dagger/carving", "find_dagger" in text, False)
    check("banner names this script", "FillTameDeeds v%s" in text, True)


def test_tables_are_sane(m):
    bodies = m["HOSTILE_BODIES"]
    for human in (0x190, 0x191, 0x25D, 0x25E, 0x29A, 0x29B):
        check("player body 0x%X is not a kill body" % human,
              human in bodies, False)
    check("orc body is there", bodies.get(0x11, ("", 0))[0], "orc")
    check("daemon body is there (below 0x10)", bodies.get(0x9, ("", 0))[0],
          "daemon")
    hits = m["HOSTILE_HITS"]
    for passive in ("swamp dragon", "grey wolf", "timber wolf", "cow",
                    "white wolf", "hind", "horse"):
        check("%s is not hostile" % passive, passive in hits, False)
    for hostile in ("harpy", "ettin", "lesser hiryu", "dire wolf", "troll"):
        check("%s is hostile" % hostile, hostile in hits, True)


def test_longest_name_decides(m):
    hold_deeds(m)
    hb = m["hostile_by_name"]
    check("a dragon is hostile", (hb("a dragon") or ("",))[0], "dragon")
    check("a swamp dragon is NOT claimed by 'dragon'", hb("a swamp dragon"),
          None)
    check("frost troll beats troll", (hb("a frost troll") or ("",))[0],
          "frost troll")
    check("lesser hiryu, not hiryu", (hb("a lesser hiryu") or ("",))[0],
          "lesser hiryu")
    check("a grey wolf is passive", hb("a grey wolf"), None)
    check("official-only name, no hits",
          hb("an ophidian warrior"), ("ophidian warrior", None))
    check("UOGuide parenthetical dropped", (hb("a savage") or ("",))[0],
          "savage")


def test_kill_gate(m):
    hold_deeds(m, "dire wolf")
    v = m["hostile_verdict"]
    check("harpy, grey -> killed",
          (v(Mob(1, "a harpy", 3, 0x1E)) or ("",))[0], "harpy")
    check("blue harpy (someone's pet) -> left", v(Mob(2, "a harpy", 1)), None)
    check("green -> left", v(Mob(3, "an ettin", 2)), None)
    check("dire wolf with a deed held -> quarry, left",
          v(Mob(4, "a dire wolf", 3, 0x17)), None)
    check("tooltip says tame -> left",
          v(Mob(5, "a harpy", 3, 0x1E, props=["a harpy", "(tame)"])), None)
    check("grey human player named Troll -> left",
          v(Mob(6, "Troll", 3, 0x190, human=True)), None)
    check("red brigand -> killed",
          (v(Mob(7, "a brigand", 6, 0x190, human=True)) or ("",))[0],
          "brigand")
    check("random-named orc, red, by body",
          (v(Mob(8, "Grak", 6, 0x11)) or ("",))[0], "orc")
    check("random-named orc body but grey -> left (body alone is not enough)",
          v(Mob(9, "Grak", 3, 0x11)), None)
    check("a passive hind -> left", v(Mob(10, "a hind", 3, 0xED)), None)


def test_paragons(m):
    hold_deeds(m, "dire wolf", "hind")
    v = m["hostile_verdict"]
    para = ["a harpy", "(Paragon)"]
    got = v(Mob(20, "a harpy", 3, 0x1E, props=para))
    check("hostile paragon is killed", got is not None, True)
    check("...and sized x5", got and got[1],
          m["HOSTILE_HITS"]["harpy"] * m["PARAGON_HITS_MULT"])
    # 65 x5 = 325 is still under the shard's 500, so an arrow does it.
    check("...a harpy paragon is still an arrow job",
          m["pick_spell"](got[1])[0], m["SPELL_SMALL"])
    big = v(Mob(26, "a dragon", 3, 0x3B, props=["a dragon", "(Paragon)"]))
    # Sized at 486 x5, which the table calls big - and it is still an arrow,
    # because SINGLE_SPELL_ONLY means size no longer picks the spell. The
    # SIZING is still asserted: it is what the hit-point table is for, and a
    # wrong one would be wrong again the moment the switch is turned off.
    check("a dragon paragon is sized x5", big and big[1],
          m["HOSTILE_HITS"]["dragon"] * m["PARAGON_HITS_MULT"])
    check("...and still gets an arrow",
          m["pick_spell"](big[1])[0], m["SPELL_SMALL"])
    saved_only = m["SINGLE_SPELL_ONLY"]
    try:
        m["SINGLE_SPELL_ONLY"] = False
        check("...which would have been the bolt before",
              m["pick_spell"](big[1])[0], m["SPELL_BIG"])
    finally:
        m["SINGLE_SPELL_ONLY"] = saved_only
    check("paragon by hue alone",
          v(Mob(21, "a harpy", 3, 0x1E, color=0x501)) is not None, True)
    check("paragon of a passive species -> ignored",
          v(Mob(22, "a hind", 3, 0xED, props=["a hind", "(Paragon)"])), None)
    check("paragon dire wolf (a deed species) is NOT quarry - killed",
          v(Mob(23, "a dire wolf", 3, 0x17,
                props=["a dire wolf", "(Paragon)"])) is not None, True)

    # identify() must never hand a paragon to the tamer.
    m["_body_owners"].clear()
    m["_body_owners"][0x17] = ["dire wolf"]
    check("normal dire wolf is tameable",
          (m["identify"](Mob(24, "a dire wolf", 3, 0x17)) or {}).get("name"),
          "dire wolf")
    check("paragon dire wolf is not",
          m["identify"](Mob(25, "a dire wolf", 3, 0x17,
                            props=["a dire wolf", "(Paragon)"])), None)


def test_spell_choice(m):
    """Magic Arrow and nothing else, at anything, ever.

    Faster to cast than Energy Bolt and 4 mana against 20, and on this shard's
    Spell Damage Increase it kills anything you are likely to be standing next
    to (user, 2026-10-30). The sizing table below is kept and switched off
    rather than deleted - it is still what TELLS you a creature is big, even
    when that no longer changes the spell.
    """
    ps = m["pick_spell"]
    check("single targets get one spell", m["SINGLE_SPELL_ONLY"], True)
    check("and it is Magic Arrow", m["SPELL_SMALL"], "Magic Arrow")

    for hits in (65, 486, 499, 500, 514, 5000, None):
        check("%s hit points -> Magic Arrow" % hits, ps(hits)[0],
              "Magic Arrow")
        check("  at the small mana cost", ps(hits)[1], m["SPELL_SMALL_MANA"])

    # Switched off, the old sizing is exactly as it was - the table still
    # works, so turning this off is a real way back rather than a dead flag.
    saved = m["SINGLE_SPELL_ONLY"]
    try:
        m["SINGLE_SPELL_ONLY"] = False
        # The line is 500 on this shard: 3,467 Spell Damage Increase makes a
        # Magic Arrow enough for anything under it (user, 2026-10-25).
        check("the shard's line is 500", m["SPELL_BIG_HITS"], 500)
        check("orc-sized -> Magic Arrow", ps(65)[0], "Magic Arrow")
        check("dragon (486) -> Magic Arrow on this shard", ps(486)[0],
              "Magic Arrow")
        check("one under the line -> Magic Arrow", ps(499)[0], "Magic Arrow")
        check("at the line -> Energy Bolt", ps(500)[0], "Energy Bolt")
        check("ogre lord (514) -> Energy Bolt", ps(514)[0], "Energy Bolt")
        check("unknown -> Energy Bolt", ps(None)[0], "Energy Bolt")
    finally:
        m["SINGLE_SPELL_ONLY"] = saved


def test_a_stubborn_fight_is_not_upgraded_either(m):
    """The OTHER route to a bolt, and the one a hit-point ceiling does not
    close: four arrows in and still mostly healthy used to switch to Energy
    Bolt for the rest of the fight. Both routes have to be shut or the bolt
    comes back on exactly the fights that take longest."""
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)

    guarded = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        dumped = ast.dump(node.test)
        if "SPELL_UPGRADE_AFTER" in dumped and "SINGLE_SPELL_ONLY" in dumped:
            guarded = True
    check("the upgrade is gated on the same switch", guarded, True)

    # And sizing is gated at its source, so nothing downstream can re-derive it.
    big = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "is_big":
            big = node
    check("sizing is gated too",
          "SINGLE_SPELL_ONLY" in ast.dump(big), True)


def test_rechallenge_is_a_success(m):
    """ServUO sends "That wasn't even challenging." INSTEAD of "It seems to
    accept you as master" when you have owned the creature before - and makes
    it your pet all the same. Filed under MSG_SKIP, the pet was written off
    and left following you with no deed."""
    check("502797 is a success", "That wasn't even challenging." in
          m["MSG_SUCCESS"], True)
    check("...and not a skip", "That wasn't even challenging." in
          m["MSG_SKIP"], False)


class JournalEntry(object):
    def __init__(self, text, stamp):
        self.Text = text
        self.Timestamp = stamp
        self.Serial = 0
        self.Name = ""


class StubJournal(object):
    """A journal that grows by hand and is read by TIMESTAMP.

    By timestamp because that is how the script reads it: journal_mark() then
    journal_since(mark). A stub that answered every query with everything
    would let a test pass on a line the script could never have seen.
    """

    def __init__(self):
        self.entries = []
        self._clock = [1.0]

    def add(self, text):
        self._clock[0] += 1.0
        self.entries.append(JournalEntry(text, self._clock[0]))

    def GetJournalEntry(self, mark):
        try:
            cut = float(mark or 0)
        except Exception:
            cut = 0.0
        return [e for e in self.entries if e.Timestamp > cut]

    def Clear(self):
        self.entries = []

    def Search(self, text):
        low = (text or "").lower()
        return any(low in (e.Text or "").lower() for e in self.entries)


class StubTarget(object):
    """A target cursor that is present unless a test says otherwise."""

    def __init__(self):
        self.cursor = True
        self.executed = []
        self.cancelled = 0

    def WaitForTarget(self, timeout, show=False):
        return bool(self.cursor)

    def TargetExecute(self, serial):
        self.executed.append(serial)

    def HasTarget(self):
        return False

    def Cancel(self):
        self.cancelled += 1

    def ClearQueue(self):
        pass


def test_tame_result_survives_a_fight(m):
    """The tame keeps running on the server while defend() fights. Its
    success message must be read BEFORE the journal is cleared."""
    j = StubJournal()
    m["Journal"] = j
    mob = Mob(40, "a dire wolf", 3, 0x17)
    m["Mobiles"].by_serial[40] = mob
    m["Player"].DistanceTo = staticmethod(lambda target: 1)
    saved = m["defend"]

    def fight_then_tamed(exclude_serial=None):
        j.add("It seems to accept you as master.")   # landed mid-fight
        return True
    m["defend"] = fight_then_tamed
    try:
        check("success not lost to the post-fight Clear",
              m["watch_attempt"](40), "success")
    finally:
        m["defend"] = saved


def test_interrupted_cast_is_recast_not_given_up(m):
    """Five casts broken by hits, then one lands. Before: three of those read
    as "check your reagents" and the creature hitting you was ignored."""
    j = StubJournal()
    t = StubTarget()
    m["Journal"] = j
    m["Target"] = t
    m["clear_cursor"] = lambda: True
    mob = Mob(41, "an ettin", 3, 0x12)
    m["Mobiles"].by_serial[41] = mob
    m["Player"].DistanceTo = staticmethod(lambda target: 9)
    approached = []
    m["approach"] = lambda *a, **k: approached.append(a) or True
    m["Misc"].ignored = []
    tries = [0]

    class Spells(object):
        def CastMagery(self, name):
            tries[0] += 1
            if tries[0] <= 5:
                t.cursor = False
                j.add("Your concentration is disturbed, thus ruining thy "
                      "spell.")
            else:
                t.cursor = True
                m["Mobiles"].by_serial.pop(41, None)   # the arrow kills it
    m["Spells"] = Spells()
    out = m["kill"](41, "ettin", 90)
    check("ends dead", out, "dead")
    check("six casts tried", tries[0], 6)
    check("never ignored", 41 in m["Misc"].ignored, False)
    check("cast from 9 tiles, never walked in", approached, [])
    t.cursor = True


def test_cast_at_reads_why(m):
    j = StubJournal()
    t = StubTarget()
    m["Journal"] = j
    m["Target"] = t
    m["clear_cursor"] = lambda: True

    def spells_saying(text, cursor):
        class S(object):
            def CastMagery(self, name):
                t.cursor = cursor
                if text:
                    j.add(text)
        return S()
    for text, cursor, want in (
            ("Your concentration is disturbed, thus ruining thy spell.",
             False, "interrupted"),
            ("You have not yet recovered from casting a spell.", False,
             "recovering"),
            ("More reagents are needed for this spell.", False, "reagents"),
            ("Target can not be seen.", True, "unseen"),
            (None, True, "cast"),
            (None, False, "nocursor")):
        m["Spells"] = spells_saying(text, cursor)
        check("cast_at reads %r" % (text,), m["cast_at"](50, "Magic Arrow",
                                                         "magery"), want)
    t.cursor = True


def test_spell_range_is_the_spells_own(m):
    check("ServUO: both spells reach 10", m["SPELL_RANGE"], 10)
    check("look further than you can shoot", m["KILL_RANGE"] > 10, True)
    check("defend at full range", m["DEFEND_RANGE"], m["SPELL_RANGE"])


def test_waits_for_something_coming(m):
    """13 -> 12 -> 11 -> 10: it is walking in, so it is waited for and shot
    at 10 - never walked to."""
    seq = [13, 12, 11, 10]
    m["Mobiles"].by_serial[42] = Mob(42, "a harpy", 3, 0x1E)

    def dist(target):
        return seq.pop(0) if len(seq) > 1 else seq[0]
    m["Player"].DistanceTo = staticmethod(dist)
    approached = []
    m["approach"] = lambda *a, **k: approached.append(a) or True
    check("in range", m["get_in_range"](42, "harpy"), True)
    check("never approached", approached, [])


def test_stray_pet_gets_deeded(m):
    hold_deeds(m, "dire wolf")
    m["_our_tames"].clear()
    pet = Mob(43, "a dire wolf", 1, 0x17, props=["a dire wolf", "(tame)"])
    own = Mob(44, "a dire wolf", 1, 0x17, props=["a dire wolf", "(tame)"])
    m["Mobiles"].by_serial[43] = pet
    m["Mobiles"].by_serial[44] = own                # brought from home
    m["Player"].Pets = [pet, own]
    m["Player"].DistanceTo = staticmethod(lambda target: 1)
    deeded = []
    m["add_to_deed"] = lambda species, serial: deeded.append(serial) or True
    m["remember_tame"](43, "dire wolf")
    check("one stray deeded", m["sweep_strays"](), 1)
    check("only the one we tamed", deeded, [43])
    check("off the stray list", 43 in m["_our_tames"], False)


def test_somebodys_pet_is_not_quarry(m):
    """A horse in someone's house is blue (its owner's colour, ServUO
    Notoriety.cs); a mannequin is yellow (7). Neither is ever walked to."""
    hold_deeds(m, "horse")
    m["_body_owners"].clear()
    m["_body_owners"][0xE2] = ["horse"]
    ident = m["identify"]
    check("wild grey horse is quarry",
          (ident(Mob(60, "a horse", 3, 0xE2)) or {}).get("name"), "horse")
    check("blue horse (an innocent's pet) is not",
          ident(Mob(61, "a horse", 1, 0xE2)), None)
    check("green (a guildmate's pet) is not",
          ident(Mob(62, "a horse", 2, 0xE2)), None)
    check("yellow (invulnerable) is not",
          ident(Mob(63, "a horse", 7, 0xE2)), None)
    check("red player's pet - red, but its tooltip says tame",
          ident(Mob(64, "a horse", 6, 0xE2, props=["a horse", "(tame)"])),
          None)


def test_wild_unicorn_and_kirin_are_blue_and_still_quarry(m):
    """ServUO marks ki-rin and unicorn InitialInnocent, so they are BLUE
    while wild. Inspected in game 2026-10-25: a unicorn 0x000E29FF and a
    ki-rin 0x000E2A06, both notoriety 1, both wild. 2026-10-25.4 refused
    them as "somebody's pet or protected"."""
    hold_deeds(m, "unicorn", "ki-rin")
    m["_body_owners"].clear()
    m["_body_owners"][0x7A] = ["unicorn"]
    m["_body_owners"][0x84] = ["ki-rin"]
    ident = m["identify"]
    check("wild blue unicorn is quarry",
          (ident(Mob(0x000E29FF, "a unicorn", 1, 0x7A)) or {}).get("name"),
          "unicorn")
    check("wild blue ki-rin is quarry",
          (ident(Mob(0x000E2A06, "a ki-rin", 1, 0x84)) or {}).get("name"),
          "ki-rin")
    check("somebody's unicorn - blue AND tagged tame - is not",
          ident(Mob(70, "a unicorn", 1, 0x7A, props=["a unicorn", "(tame)"])),
          None)
    check("bonded ki-rin is not",
          ident(Mob(71, "a ki-rin", 1, 0x84, props=["a ki-rin", "(bonded)"])),
          None)
    for name in m["INNOCENT_WILD_SPECIES"]:
        check("%s is a catalogue species" % name, name in m["_species"], True)


def test_red_name_is_an_enemy(m):
    """Savages are human-bodied with random names ("Kuruk") and showed red
    names in game, and were left alone - no table can place them. A red
    name (notoriety 6) is now an enemy whatever it is called."""
    hold_deeds(m, "dragon")
    v = m["hostile_verdict"]
    got = v(Mob(80, "Kuruk", 6, 0x190, human=True))
    check("red-named savage is killed", got is not None, True)
    # Size unknown, which used to mean the bolt. SINGLE_SPELL_ONLY
    # means it no longer does - the UNKNOWN part is still asserted,
    # because that is what the verdict got wrong before, not the spell.
    check("...and its size is unknown", got and got[1], None)
    check("...which is still an arrow",
          got and m["pick_spell"](got[1])[0], m["SPELL_SMALL"])
    check("same savage, blue -> left", v(Mob(81, "Kuruk", 1, 0x190,
                                             human=True)), None)
    check("red wild dragon we hold a deed for is quarry, not a kill",
          v(Mob(82, "a dragon", 6, 0x3B)), None)
    check("red but tagged tame (a murderer's pet) -> left",
          v(Mob(83, "a horse", 6, 0xE2, props=["a horse", "(tame)"])), None)
    check("the switch exists and is on", m["KILL_ALL_RED"], True)


class Walker(object):
    """A player who moves like the real client: a move in a direction you
    are not FACING only turns you; the next one steps. Walls refuse."""

    def __init__(self, m, x=100, y=100, blocked=(), facing=None):
        self.m = m
        self.pos = Point(x, y)
        self.blocked = set(blocked)
        self.steps = []
        self.facing = facing
        m["Player"].Position = self.pos

    DELTA = {"North": (0, -1), "Right": (1, -1), "East": (1, 0),
             "Down": (1, 1), "South": (0, 1), "Left": (-1, 1),
             "West": (-1, 0), "Up": (-1, -1)}

    def run(self, direction, *rest):
        dx, dy = self.DELTA[direction]
        nx, ny = self.pos.X + dx, self.pos.Y + dy
        self.steps.append(direction)
        if self.facing is not None and self.facing != direction:
            self.facing = direction         # a turn, not a step
            return True
        self.facing = direction
        if (nx, ny) in self.blocked:
            return False
        self.pos.X, self.pos.Y = nx, ny
        return True


def chebyshev(a, b):
    return max(abs(a.X - b.X), abs(a.Y - b.Y))


def test_never_pathfinds_into_a_hostile(m):
    """approach() pathfinds to the tile BESIDE the creature and does not stop
    on the way - that ran the tamer into what it meant to shoot. Closing in
    on something standing still now goes a step at a time and stops at
    KITE_HOLD."""
    w = Walker(m, 100, 100)
    mob = Mob(84, "an ettin", 3, 0x12)
    mob.Position = Point(114, 100)                # 14 tiles east, standing
    m["Mobiles"].by_serial[84] = mob
    m["Player"].Run = staticmethod(w.run)
    m["Player"].DistanceTo = staticmethod(
        lambda target: chebyshev(w.pos, target.Position))

    def no_pathfinder(*a, **k):
        raise AssertionError("pathfinder used to reach a hostile")
    # RESTORED afterwards. Leaving it in place poisoned every later test
    # that walks anywhere - they got this assertion instead of approach().
    real_approach = m["approach"]
    try:
        m["approach"] = no_pathfinder
        check("got into range", m["get_in_range"](84, "ettin"), True)
        check("stopped at KITE_HOLD, not beside it",
              chebyshev(w.pos, mob.Position), m["KITE_HOLD"])
    finally:
        m["approach"] = real_approach


def test_backs_off_when_too_close(m):
    """Something 3 tiles off: step away first, and if straight back is a
    wall, step to either side of straight back."""
    w = Walker(m, 100, 100, blocked=[(99, 100)])   # wall directly west
    mob = Mob(85, "an ettin", 3, 0x12)
    mob.Position = Point(103, 100)                 # 3 tiles east
    m["Player"].Run = staticmethod(w.run)
    check("found a way back", m["step_away_from"](mob), True)
    check("tried straight back first", w.steps[0], "West")
    check("...then a side step, still further away",
          chebyshev(w.pos, mob.Position) > 3, True)

    # enforce_distance holds the far edge: at 9 nothing moves.
    w2 = Walker(m, 100, 100)
    mob2 = Mob(86, "an ettin", 3, 0x12)
    mob2.Position = Point(109, 100)
    m["Mobiles"].by_serial[86] = mob2
    m["Player"].Run = staticmethod(w2.run)
    m["Player"].DistanceTo = staticmethod(
        lambda target: chebyshev(w2.pos, target.Position))
    m["enforce_distance"](86)
    check("at KITE_HOLD it stands still", w2.steps, [])
    mob2.Position = Point(105, 100)                # it closed to 5
    m["enforce_distance"](86)
    check("closer than KITE_HOLD -> one step away", w2.steps, ["West"])


def test_backing_off_survives_the_turn(m):
    """Facing the monster (east), a move west only TURNS you. 2026-10-25.6
    tried each of three directions once, so it turned three ways on the
    spot and never stepped: "moved in place" in game."""
    w = Walker(m, 100, 100, facing="East")
    mob = Mob(87, "an ettin", 3, 0x12)
    mob.Position = Point(103, 100)
    m["Player"].Run = staticmethod(w.run)
    check("it actually stepped back", m["step_away_from"](mob), True)
    check("straight back, after turning", (w.pos.X, w.pos.Y), (99, 100))
    check("turn then step - no side directions tried", w.steps,
          ["West", "West"])


def test_walks_out_of_a_no_recall_zone(m):
    """Lord Oaks champion spawn: no recall at 1646,1152, fine at 1634,1164.
    Standing inside, the script walks to the exit before pressing a rune."""
    zones = m["NO_RECALL_ZONES"]
    check("the reported zone is configured",
          [(z["near"], z["walk_to"]) for z in zones],
          [((1646, 1152), (1634, 1164))])
    w = Walker(m, 1646, 1152)
    m["Player"].Run = staticmethod(w.run)
    m["Player"].Map = 2
    m["pathfind_to"] = lambda x, y: False      # make it walk the steps
    check("inside the zone", (m["no_recall_zone_here"]() or {}).get("label"),
          "Lord Oaks champion spawn")
    check("walks out", m["leave_no_recall_zone"](), True)
    check("ends at the exit", max(abs(w.pos.X - 1634), abs(w.pos.Y - 1164))
          <= m["ZONE_EXIT_TOLERANCE"], True)
    check("now outside", m["no_recall_zone_here"](), None)
    for z in zones:
        gap = max(abs(z["walk_to"][0] - z["near"][0]),
                  abs(z["walk_to"][1] - z["near"][1]))
        check("%s: walk_to lies outside its own radius" % z["label"],
              gap > z["radius"], True)

    w2 = Walker(m, 1500, 1000)
    m["Player"].Run = staticmethod(w2.run)
    check("elsewhere: nothing to do", m["leave_no_recall_zone"](), True)
    check("...and no steps taken", w2.steps, [])


def test_house_wall_is_given_up_on(m):
    """ServUO's taming cursor accepts a target through a wall; the server
    stops the tame with "no clear path" a few seconds in. Walking closer
    cannot fix that. Before: 25 attempts on the same pet."""
    check("no-clear-path is not a reposition",
          any("clear path" in s for s in m["MSG_REPOSITION"]), False)
    check("...it is its own outcome",
          any("clear path" in s for s in m["MSG_BLOCKED"]), True)

    m["Mobiles"].by_serial[65] = Mob(65, "a horse", 3, 0xE2)
    m["Player"].DistanceTo = staticmethod(lambda target: 1)
    m["Player"].UseSkill = staticmethod(lambda name: None)
    m["Target"] = StubTarget()
    m["Journal"] = StubJournal()
    m["clear_cursor"] = lambda: True
    m["approach"] = lambda *a, **k: True
    m["calm_before_taming"] = lambda serial, label: False
    attempts = []
    saved = m["watch_attempt"]
    m["watch_attempt"] = lambda serial: attempts.append(1) or "blocked"
    try:
        check("left as unreachable", m["tame"](65, "horse"), "unreachable")
        check("after TAME_MAX_BLOCKED tries, not 25", len(attempts),
              m["TAME_MAX_BLOCKED"])
    finally:
        m["watch_attempt"] = saved


def test_kill_escapes_when_hurt(m):
    mob = Mob(31, "an ettin", 3, 0x12)
    m["Mobiles"].by_serial[31] = mob
    m["Player"].Hits = 20
    try:
        check("low health -> escape", m["kill"](31, "ettin", 90), "escape")
    finally:
        m["Player"].Hits = 100


def test_runebook_page_pairing(m):
    """Folder page with three buttons per rune - recall, gate, DELETE. The
    delete button (+60000) must never be paired as an entry."""
    g = m["Gumps"]
    g.lines = [
        "<CENTER>Account Runebook</CENTER>", "FillTameDeeds", "New Rune",
        "New Runebook", "Organize",
        "1. Dire Wolves (Felucca)", "(1200, 300, 0)",
        "2. Hiryu Spot", "(2300, 400, 5)",
        "<BASEFONT>Page 1/1",
    ]
    def b(i):
        return "{ button 10 10 1 2 1 0 %d }" % i
    g.layout = "".join(b(i) for i in (1, 2, 3, 5, 10, 11, 30010, 30011,
                                      60010, 60011))
    folders, runes = m["parse_ar_page"](ensure_open=False)
    check("no folders here", folders, {})
    check("two runes on 10 and 11", sorted(runes), [10, 11])
    check("names", runes[10]["name"], "Dire Wolves (Felucca)")
    check("coords", runes[11]["coord"], [2300, 400, 5])
    check("page footer", m["ar_page_info"](), (1, 1))


def test_root_folder_is_found_by_name(m):
    g = m["Gumps"]
    g.lines = ["1. Trammel", "2. FillTameDeeds", "<BASEFONT>Page 1/1"]
    g.layout = "{ button 1 1 1 1 1 0 10 }{ button 1 1 1 1 1 0 11 }"
    folders, runes = m["parse_ar_page"](ensure_open=False)
    check("both are folders", sorted(folders.values()),
          ["FillTameDeeds", "Trammel"])
    check("the config names it", m["RUNEBOOK_FOLDER"], ["FillTameDeeds"])


def test_every_rune_by_default(m):
    check("empty filter -> visit all", m["wanted_rune"]("Anything at all"),
          True)
    check("truncated name still matches",
          m["wanted_rune"]("Serpents Hold Dire Wo...", ["Dire Wolf"]), True)


def test_a_creature_never_cast_at_is_dropped_for_the_run(m):
    """Housing. A creature inside a house is in line of sight, so it is a
    perfectly good candidate - but no walk reaches it, so the script spends an
    approach on it and never issues a single "Animal Taming".

    Razor's ignore list covers that until one_lap clears it, and then the same
    animals are walked at again every lap for as long as the run lasts. This
    memory is the half that has to outlive the clearing.
    """
    m["forget_never_attempted"]()
    check("nothing written off to begin with",
          m["never_attempted"](0x1234), False)

    m["drop_never_attempted"](0x1234, "hind")
    check("and now it is", m["never_attempted"](0x1234), True)
    check("its neighbour is untouched", m["never_attempted"](0x1235), False)

    # The point of keeping it apart from Razor's list: a lap clears that one.
    m["Misc"].ClearIgnore()
    check("a lap clearing Razor's list does not clear this",
          m["never_attempted"](0x1234), True)

    # And a run start does clear it - a house can be demolished.
    m["forget_never_attempted"]()
    check("a fresh run reconsiders it", m["never_attempted"](0x1234), False)

    # Switched off, nothing is remembered.
    saved = m["DROP_NEVER_ATTEMPTED"]
    try:
        m["DROP_NEVER_ATTEMPTED"] = False
        m["drop_never_attempted"](0x9999, "hind")
        check("off by config, nothing is written off",
              m["never_attempted"](0x9999), False)
    finally:
        m["DROP_NEVER_ATTEMPTED"] = saved
        m["forget_never_attempted"]()


def test_a_dropped_creature_is_never_offered_again(m):
    """Remembering it achieves nothing unless the scan stops offering it."""
    class FakeMob(object):
        def __init__(self, serial, body):
            self.Serial = serial
            self.Body = body
            self.Position = type("P", (), {"X": 0, "Y": 0})()

    saved = {k: m[k] for k in ("Mobiles", "_body_owners")}
    try:
        body = 0x00A4
        m["_body_owners"] = {body: ["hind"]}
        pool = [FakeMob(0x1111, body), FakeMob(0x2222, body)]

        class Scan(object):
            def Filter(self):
                class Bodies(list):
                    Add = list.append

                class F(object):
                    Enabled = False
                    RangeMax = 0
                    CheckIgnoreObject = False

                    def __init__(self):
                        self.Bodies = Bodies()
                return F()

            def ApplyFilter(self, f):
                return list(pool)
        m["Mobiles"] = Scan()

        m["forget_never_attempted"]()
        check("both offered at first",
              sorted(x.Serial for x in m["find_candidates"]()),
              [0x1111, 0x2222])

        m["drop_never_attempted"](0x1111, "hind")
        check("the written-off one is gone",
              sorted(x.Serial for x in m["find_candidates"]()), [0x2222])
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_never_attempted"]()


def test_the_walks_own_verdict_decides_not_the_distance(m):
    """approach() answers False when the walk genuinely failed - the timeout
    ran out, or STALL_STEPS passed with no ground gained. That is the earliest
    moment anything knows the creature will not be reached, and reading only
    the distance it left us at threw that away.

    It matters for housing specifically: a creature two tiles off THROUGH A
    WALL measures as close enough, so the distance test alone passed it
    straight through to a cast that could never land.
    """
    src = open(SCRIPT, encoding="utf-8").read()
    body = src[src.index("def tame(serial, label"):]
    body = body[:body.index("def watch_attempt(")]         if "def watch_attempt(" in body else body

    check("the walk's answer is kept",
          body.count("walked = approach("), 1)
    check("and it decides, alongside the distance",
          "if not walked or Player.DistanceTo(mob) > TAME_START_DIST:"
          in body, True)
    check("tame still reports the old outcome for it",
          'return "unreachable"' in body, True)


def test_only_a_creature_never_cast_at_is_written_off(m):
    """Blocked, contested and out-of-time are things that CHANGE - they stay on
    the per-lap list exactly as before. Writing those off for the whole run
    would silently shrink the hunt every lap."""
    import ast
    tree = ast.parse(open(SCRIPT, encoding="utf-8").read())

    # tame() reports whether a cast was issued, and does it where the attempt
    # is counted - not on any of the ways it can end.
    tame = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "tame":
            tame = node
    check("tame takes the flag", tame is not None
          and any(a.arg == "tried" for a in tame.args.args), True)

    # The caller writes a creature off only under "not tried".
    callers = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for call in ast.walk(node):
            if (isinstance(call, ast.Call) and getattr(call.func, "id", None)
                    == "drop_never_attempted"):
                callers.append(node.name)
    # Both sites are in the hunt loop: the one that reads tame()'s verdict,
    # and the one that acts on an "ignore" heard before this creature was
    # ever started on. Anywhere else would be writing creatures off without
    # the "never cast at it" reasoning behind the list.
    check("written off from the hunt loop only", sorted(set(callers)),
          ["work_spot"])
    check("from two places there", len(callers), 2)

    # The verdict path is guarded on "nothing was ever cast at it". The
    # ignore path is not, and must not be: you looked at it and said no.
    guarded = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        dumped = ast.dump(node)
        if "drop_never_attempted" in dumped and "tried" in ast.dump(node.test):
            guarded = True
    check("and only when nothing was ever cast", guarded, True)

    ignore_site = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        if (getattr(getattr(node.test, "func", None), "id", None)
                == "take_ignore"
                and "drop_never_attempted" in ast.dump(node)):
            ignore_site = True
    check("an ignore writes it off without asking about casts",
          ignore_site, True)

    # The run start clears it; a lap must not.
    lap = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "one_lap":
            lap = node
    cleared_in_lap = [n for n in ast.walk(lap) if isinstance(n, ast.Call)
                      and getattr(n.func, "id", None)
                      == "forget_never_attempted"]
    check("a lap does not clear the memory", len(cleared_in_lap), 0)


def test_thirty_seconds_to_cast_or_the_animal_is_dropped(m):
    """The watchdog that does not care WHY.

    Every other guard bounds one named failure - the walk, the blocked
    replies, the attempts, the whole creature at three minutes - and housing
    kept finding the gaps between them: peacemaking retries, a walk that ends
    "close enough" through a wall, a target cursor that never arrives. Each is
    bounded on its own and together they held the script on one animal for
    minutes without a single tame going at it.
    """
    check("there is a first-attempt limit", m["TAME_FIRST_ATTEMPT_MS"] > 0,
          True)
    check("and it is the 30 seconds asked for",
          m["TAME_FIRST_ATTEMPT_MS"], 30000)
    # It has to be well short of the whole-creature cap or it changes nothing.
    check("far shorter than the per-creature cap",
          m["TAME_FIRST_ATTEMPT_MS"] < m["TAME_CREATURE_MAX_MS"], True)
    check("and shorter than one walk may take",
          m["TAME_FIRST_ATTEMPT_MS"] <= m["APPROACH_TIMEOUT"], True)


def test_the_clock_covers_the_walk_and_the_calming(m):
    """Those are the two things that can hold the whole 30s on their own, so a
    check only at the top of the loop would never be reached."""
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)

    tame = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "tame":
            tame = node
    check("tame exists", tame is not None, True)
    if tame is None:
        return

    body = ast.dump(tame)
    check("the walk is capped by the same clock",
          "first_attempt_deadline" in body, True)
    check("and approach accepts a deadline to cap it with",
          "def approach(serial, goal=None, accept=None, deadline=None):"
          in src, True)

    # The calming must be gated, not merely followed by a check.
    gated = False
    for node in ast.walk(tame):
        if (isinstance(node, ast.If) and "out_of_time" in ast.dump(node.test)
                and "calm_before_taming" in ast.dump(node)):
            gated = True
    check("the calming is skipped once the clock is out", gated, True)

    # And it has to be read more than once, or one of the three paths escapes.
    reads = [n for n in ast.walk(tame) if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "out_of_time"]
    check("the clock is read on every path that can hold it",
          len(reads) >= 3, True)


def test_a_cast_only_counts_once_it_goes_at_the_creature(m):
    """A target cursor that never arrives is not an attempt - the skill was
    used and nothing went at the animal. Counting it as one would let the
    watchdog be satisfied by a loop that never touches the creature."""
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)

    tame = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "tame":
            tame = node

    # The line that sets it must come AFTER the TargetExecute, not after the
    # attempt counter.
    executes = [n.lineno for n in ast.walk(tame) if isinstance(n, ast.Call)
                and "TargetExecute" in ast.dump(n)]
    marks = []
    for node in ast.walk(tame):
        if (isinstance(node, ast.Assign)
                and "tried" in ast.dump(node)
                and ast.dump(node.value) == ast.dump(ast.Constant(True))):
            marks.append(node.lineno)
    check("the cast is marked exactly once", len(marks), 1)
    check("and only after it goes at the creature",
          bool(executes) and bool(marks) and marks[0] > executes[0], True)


def test_the_new_outcome_is_handled_everywhere(m):
    """A result the caller does not know about is a result that silently falls
    through to "keep going" - which is the bug this is meant to end."""
    src = open(SCRIPT, encoding="utf-8").read()
    caller = src[src.index("        remember_tame(serial, label)"):]
    caller = caller[:caller.index("def ")]

    check("the stray list is cleaned up for it",
          caller.count('"noattempt"') >= 2, True)
    flat = " ".join(caller.split())
    check("and it is ignored like the other give-ups",
          'elif result in ("skip", "unreachable", "stuck", "exhausted", '
          '"noattempt", "ignored"):' in flat, True)
    # It never cast, so it must also go on the run-long list.
    check("and written off for the run",
          "drop_never_attempted(serial, label)" in caller, True)


class SpokenLine(object):
    """One journal line, with the speaker's mobile and a timestamp on it."""

    def __init__(self, text, serial=0, name="", stamp=1.0):
        self.Text = text
        self.Serial = serial
        self.Name = name
        self.Timestamp = stamp


class StubJournalLines(object):
    """A journal that serves a fixed list, the way Razor's reads by timestamp."""

    def __init__(self, entries=None):
        self.entries = list(entries or [])

    def GetJournalEntry(self, mark):
        try:
            return [e for e in self.entries if e.Timestamp > float(mark or 0)]
        except Exception:
            return list(self.entries)

    def Clear(self):
        self.entries = []

    def Search(self, text):
        return False


def test_ignore_is_matched_on_the_whole_line(m):
    """"ignore" is an ordinary word. A substring test would throw away the
    creature you are halfway through taming because somebody nearby used it in
    a sentence."""
    saved = {k: m[k] for k in ("Journal", "log")}
    try:
        m["log"] = lambda *a, **k: None
        me = m["Player"].Serial

        for text, want in (
                ("ignore", True),
                ("Ignore", True),
                ("ignore.", True),
                ("just ignore it", False),
                ("ignoring", False),
                ("", False),
        ):
            check("%r is the command" % text,
                  m["is_ignore_line"](SpokenLine(text, serial=me)), want)

        # Said in a chat channel by this character still counts.
        check("a chat line from this character counts",
              m["is_ignore_line"](SpokenLine("<Guild> Me: ignore", serial=me)),
              True)
        # Somebody else must not throw away your tame.
        check("another character is ignored",
              m["is_ignore_line"](SpokenLine("ignore", serial=0x0BADF00D,
                                             name="Someone")), False)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_ignore_fires_once_and_only_for_new_lines(m):
    """The cursor starts at NOW, so a word said before the run is not a
    command - and a word said once must not write off every creature after it
    as well."""
    saved = {k: m[k] for k in ("Journal", "log")}
    try:
        m["log"] = lambda *a, **k: None
        me = m["Player"].Serial

        # Said BEFORE the run starts: priming must step over it.
        m["Journal"] = StubJournalLines([SpokenLine("ignore", serial=me,
                                                    stamp=1.0)])
        m["prime_ignore_listener"]()
        check("a word said before the run is not a command",
              m["take_ignore"](), False)

        # Now said during the run.
        m["Journal"].entries.append(SpokenLine("ignore", serial=me, stamp=2.0))
        check("heard once", m["take_ignore"](), True)
        check("and consumed", m["take_ignore"](), False)

        # Switched off, nothing is heard.
        saved_cfg = m["IGNORE_ENABLED"]
        try:
            m["IGNORE_ENABLED"] = False
            m["Journal"].entries.append(SpokenLine("ignore", serial=me,
                                                   stamp=3.0))
            check("off by config, nothing is heard", m["take_ignore"](), False)
        finally:
            m["IGNORE_ENABLED"] = saved_cfg
            m["prime_ignore_listener"]()
    finally:
        for k, v in saved.items():
            m[k] = v
        m["prime_ignore_listener"]()


def test_an_ignored_creature_is_written_off_for_the_run(m):
    """Unlike the other give-ups, "ignored" goes on the run-long list even if a
    tame DID go at it: you looked at it and said no, and the next lap's
    ClearIgnore must not overrule that."""
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    caller = src[src.index("        remember_tame(serial, label)"):]
    caller = caller[:caller.index("def ")]
    flat = " ".join(caller.split())
    check("written off whether or not a tame went at it",
          'if result in ("ignored", "stuck", "skip") or not tried[0]:'
          in flat, True)

    # AND SO IS A SKIP, since 2026-11-01. This file used to argue the
    # opposite - the rune is being left, not the animal, so the animal is
    # blameless - and the user overruled it: the word gets said BECAUSE the
    # creature in hand is going nowhere, and sparing it meant the next lap
    # walked at the same one again.
    check("and a skip writes the creature off too",
          '"skip"' in flat and 'result != "skip" and' not in flat, True)

    # The journal wipe used to be checked here, per function. It is the
    # general rule now - see test_no_journal_clear_can_eat_a_word - because
    # checking it inside tame() is exactly what let the other three clears
    # in this file go on deleting words unexamined.
    tree = ast.parse(src)

    # The walk has to notice it too, or it feels like nothing happened for up
    # to APPROACH_TIMEOUT.
    walk = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "approach":
            walk = node
    heard = [n.lineno for n in ast.walk(walk) if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "poll_ignore"]
    check("the walk gives up when it hears it", len(heard) >= 1, True)

    # BEFORE a leg as well as after. PathFinding.Go walks a whole route
    # before returning, so polling only after it meant a word said just as a
    # leg started waited out the entire leg.
    legs = [n.lineno for n in ast.walk(walk) if isinstance(n, ast.Call)
            and getattr(n.func, "id", None) in ("pathfind_to", "step_toward")]
    check("it listens before it sets off",
          bool(heard) and bool(legs) and min(heard) < min(legs), True)

    # And the walk-to-where-it-was path has its own, because it `continue`s
    # back to the top without reaching the loop's poll.
    lost = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.FunctionDef)
                and node.name == "walk_to_last_seen"):
            lost = node
    lost_polls = [n for n in ast.walk(lost) if isinstance(n, ast.Call)
                  and getattr(n.func, "id", None) == "poll_ignore"]
    check("the lost-sight walk listens too", len(lost_polls), 1)


def test_wildfire_answers_a_crowd_not_a_single_enemy(m):
    """One cast instead of one fight each. It is chosen BECAUSE it is a crowd,
    which is a different question from which spell kills one thing best - that
    is the damage table, and area spells stay out of it."""
    check("it takes more than one attacker",
          m["WILDFIRE_MIN_ENEMIES"] >= 2, True)
    check("spellweaving, as ServUO has it", m["WILDFIRE_SCHOOL"],
          "spellweaving")
    check("and that school is available",
          m["WILDFIRE_SCHOOL"] in m["AVAILABLE_SCHOOLS"], True)
    check("the damage table still refuses area spells",
          m["ALLOW_AREA_SPELLS"], False)
    check("there is a cooldown", m["WILDFIRE_COOLDOWN_MS"] > 0, True)

    # Mana has to be checked, or a swarm empties you on failed casts.
    m["_wildfire_at"][0] = 0.0
    saved = m["Player"]
    try:
        class LowMana(object):
            Serial = saved.Serial
            Mana = 0
        m["Player"] = LowMana()
        check("no mana, no wildfire", m["wildfire_ready"](), False)

        class FullMana(object):
            Serial = saved.Serial
            Mana = 100
        m["Player"] = FullMana()
        check("with mana it is ready", m["wildfire_ready"](), True)

        # And the cooldown holds it back.
        m["_wildfire_at"][0] = __import__("time").time()
        check("just cast, so not again yet", m["wildfire_ready"](), False)
    finally:
        m["Player"] = saved
        m["_wildfire_at"][0] = 0.0


def test_the_crowd_is_counted_once_per_creature(m):
    """A creature can answer to both of defend()'s triggers - closing on you
    AND standing on the kill list in range. Counting it twice would call a
    single wolf a crowd and burn your quarry for nothing."""
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    body = src[src.index("def attacking_crowd("):src.index("def wildfire_the_crowd(")]
    check("deduped by serial", "crowd[int(mob.Serial)] = mob" in body, True)
    check("and both triggers feed it",
          "closing_threats(" in body and "hostiles_near(" in body, True)
    check("nearest first", "Player.DistanceTo(mob)" in body, True)

    # A failed cast must never stop the ordinary fight.
    tree = ast.parse(src)
    defend = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "defend":
            defend = node
    casts = [n for n in ast.walk(defend) if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "wildfire_the_crowd"]
    check("defend casts it", len(casts), 1)
    returns_on_it = [n for n in ast.walk(defend)
                     if isinstance(n, ast.Return)
                     and "wildfire_the_crowd" in ast.dump(n)]
    check("but never returns on it - the fight still happens",
          len(returns_on_it), 0)


class Standing(object):
    """A mobile at a spot, with a body and a tooltip."""

    def __init__(self, serial, x, y, body=0x025D, props=None):
        self.Serial = serial
        self.Body = body
        self.Name = "Someone"
        self.Position = type("P", (), {"X": x, "Y": y})()
        self._props = list(props or [])


def test_a_player_is_told_by_its_tooltip_not_its_body(m):
    """Plenty of NPCs wear a human body, and notoriety does not separate them
    either - the inspected player is blue, like most townsfolk. The rank line
    is the one thing only a player has."""
    saved = {k: m[k] for k in ("Mobiles", "Player")}
    try:
        class Props(object):
            def WaitForProps(self, mob, delay):
                pass

            def GetPropStringList(self, mob):
                return list(mob._props)

            def FindBySerial(self, serial):
                return None
        m["Mobiles"] = Props()

        class Me(object):
            Serial = 0x0001A2B3
        m["Player"] = Me()

        # Verbatim from the Mobile Inspector, 2026-10-30.
        player = Standing(0x003A0836, 10, 10, body=0x025D,
                          props=["PvM Rank: Overlord", "Weight: 14",
                                 "Stat Cap: 325"])
        check("the rank line makes it a player",
              m["is_other_player"](player), True)

        # Same body, no rank line: an NPC.
        npc = Standing(0x003A0837, 10, 10, body=0x025D,
                       props=["a provisioner"])
        check("the same body without it is not",
              m["is_other_player"](npc), False)

        # A creature body with the line somehow present is still not a player.
        beast = Standing(0x003A0838, 10, 10, body=0x00A4,
                         props=["PvM Rank: Overlord"])
        check("a creature body is never a player",
              m["is_other_player"](beast), False)

        # And never yourself - you carry a rank line too.
        myself = Standing(Me.Serial, 10, 10, body=0x025D,
                          props=["PvM Rank: Overlord"])
        check("you are not another player",
              m["is_other_player"](myself), False)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_distance_is_measured_between_the_two_of_them(m):
    """Player.DistanceTo measures from YOUR character. The question here is how
    far a player is from a CREATURE, which is a different pair entirely - and
    getting that wrong would skip animals based on where you happen to stand."""
    beast = Standing(0x11, 100, 100, body=0x00A4)
    close = Standing(0x22, 103, 100)
    far = Standing(0x33, 120, 100)

    check("three tiles apart", m["mobile_distance"](beast, close), 3)
    check("twenty apart", m["mobile_distance"](beast, far), 20)
    # Chebyshev: the diagonal costs the same as a straight step.
    diagonal = Standing(0x44, 104, 104)
    check("the diagonal is not pythagoras",
          m["mobile_distance"](beast, diagonal), 4)


def test_a_creature_a_player_stands_over_is_left_alone(m):
    """Whoever lands the last attempt gets it, so taking someone else's work
    costs them minutes and usually gains nothing."""
    check("the radius covers the server's taming range",
          m["AVOID_PLAYER_TILES"] >= 3, True)
    check("but is not the whole screen", m["AVOID_PLAYER_TILES"] <= 10, True)

    beast = Standing(0x11, 100, 100, body=0x00A4)
    on_it = Standing(0x22, 102, 100)
    elsewhere = Standing(0x33, 100 + m["AVOID_PLAYER_TILES"] + 1, 100)

    check("a player standing with it claims it",
          m["claimed_by_another"](beast, [on_it]), True)
    check("one further off does not",
          m["claimed_by_another"](beast, [elsewhere]), False)
    check("nobody about, nobody claims it",
          m["claimed_by_another"](beast, []), False)

    saved = m["AVOID_OTHER_TAMERS"]
    try:
        m["AVOID_OTHER_TAMERS"] = False
        check("switched off, nothing is claimed",
              m["claimed_by_another"](beast, [on_it]), False)
    finally:
        m["AVOID_OTHER_TAMERS"] = saved


def test_a_claimed_creature_is_skipped_but_not_written_off(m):
    """They will move on, and it is fair game again the moment they do. Writing
    it off for the run - the way an unreachable one is - would lose animals to
    somebody merely walking past."""
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    body = src[src.index("def scan_candidates("):]
    body = body[:body.index('\n' + '\n' + "def ")]

    check("the scan filters on it", "claimed_by_another(" in body, True)
    check("and it is a filter, not a memory",
          "drop_never_attempted" in body, False)
    check("the run-long list is still honoured too",
          "never_attempted(" in body, True)

    # Both scans go through it, so the far one cannot quietly skip the
    # filters the near one applies.
    finder = src[src.index("def find_candidates("):]
    finder = finder[:finder.index('\n' + '\n' + "def ")]
    check("the near scan goes through it",
          "scan_candidates(SCAN_RANGE)" in finder, True)
    check("and so does the far one",
          "scan_candidates(FAR_SCAN_RANGE)" in finder, True)
    check("find_candidates filters nothing of its own",
          "claimed_by_another(" in finder or "never_attempted(" in finder,
          False)

    # Tooltips are expensive, so only player-shaped bodies may be asked.
    scan = src[src.index("def nearby_players("):src.index("def claimed_by_another(")]
    check("only player bodies are scanned", "f.Bodies.Add(body)" in scan, True)


class OrderDeed(object):
    """A taming order, as the Item Inspector showed one on 2026-10-30."""

    def __init__(self, serial, tooltip, name="A Taming Order",
                 item_id=0x2258, hue=0x0783):
        self.Serial = serial
        self.Name = name
        self.ItemID = item_id
        self.Hue = hue
        self.tooltip = list(tooltip)


class StubItemsWithDeeds(object):
    """Items, serving a fixed pack and recording what was double-clicked."""

    def __init__(self, pack):
        self.pack = list(pack)
        self.used = []

    def Filter(self):
        class Graphics(list):
            Add = list.append

        class F(object):
            Enabled = False
            OnGround = 0

            def __init__(self):
                self.Graphics = Graphics()
        return F()

    def ApplyFilter(self, f):
        return list(self.pack)

    def WaitForProps(self, item, delay):
        pass

    def GetPropStringList(self, item):
        return list(item.tooltip)

    def UseItem(self, serial):
        self.used.append(serial)


# The real thing, run together exactly as the inspector showed it. Reading
# "Filled: 4/4" out of THAT is the test - a tidy "Filled: 4/4" would pass
# without split_runtogether ever being exercised.
FULL_ORDER = ["A Taming Order", "Weight: 1 Stone",
              "Level: 2Creature Type: White WolfFilled: 4/4Gold: 100%"]
PART_ORDER = ["A Taming Order", "Weight: 1 Stone",
              "Level: 2Creature Type: White WolfFilled: 1/4Gold: 100%"]


def _with_pack(m, items):
    """Point the pack scan at a fixed list of items.

    is_held walks the container chain to decide an item is yours, which has
    its own coverage - here it would be scaffolding, so it is answered yes.
    """
    stub = StubItemsWithDeeds(items)
    m["Items"] = stub
    m["is_held"] = lambda item: True
    m["forget_cashed"]()
    return stub


def test_a_full_order_is_recognised_in_a_run_together_tooltip(m):
    """The tooltip arrives concatenated - "White WolfFilled: 4/4" - which is
    what split_runtogether exists for. The same reader the hunt list already
    uses to drop full deeds answers this too, so the two cannot disagree about
    what "full" means."""
    saved = {k: m[k] for k in ("Items", "log", "debug", "is_held")}
    try:
        m["log"] = lambda *a, **k: None
        m["debug"] = lambda *a, **k: None

        _with_pack(m, [OrderDeed(0x40D02748, FULL_ORDER)])
        full = m["full_deeds_in_pack"]()
        check("the full one is found", len(full), 1)
        check("and it knows the species", full[0][1], "white wolf")
        check("and how full it is", (full[0][2], full[0][3]), (4, 4))

        _with_pack(m, [OrderDeed(0x40D02748, PART_ORDER)])
        check("a part-filled one is left alone",
              len(m["full_deeds_in_pack"]()), 0)

        # Something that is not an order at all.
        _with_pack(m, [OrderDeed(0x40D02749, ["a lute", "Weight: 1 Stone"],
                                 name="a lute")])
        check("a non-deed is not an order",
              len(m["full_deeds_in_pack"]()), 0)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_cashed"]()


def test_a_full_order_is_double_clicked_once(m):
    """Clicked once. A deed still in the pack afterwards wanted something else,
    and clicking it harder is not the answer - so it must not be clicked again
    on every pass for the rest of the run."""
    saved = {k: m[k] for k in ("Items", "log", "debug", "sleep_ms",
                               "is_held")}
    try:
        m["log"] = lambda *a, **k: None
        m["debug"] = lambda *a, **k: None
        m["sleep_ms"] = lambda ms: None

        stub = _with_pack(m, [OrderDeed(0x40D02748, FULL_ORDER),
                              OrderDeed(0x40D02750, FULL_ORDER),
                              OrderDeed(0x40D02751, PART_ORDER)])
        check("both full ones clicked", m["cash_full_deeds"](), 2)
        check("by serial", sorted(stub.used), [0x40D02748, 0x40D02750])

        # The deeds are STILL in the pack - the click did not consume them.
        check("a second pass clicks nothing", m["cash_full_deeds"](), 0)
        check("and nothing more was sent", len(stub.used), 2)

        # A fresh run reconsiders them.
        m["forget_cashed"]()
        check("a new run tries again", m["cash_full_deeds"](), 2)

        # Switched off, nothing is clicked.
        stub = _with_pack(m, [OrderDeed(0x40D02748, FULL_ORDER)])
        off = m["CASH_FULL_DEEDS"]
        try:
            m["CASH_FULL_DEEDS"] = False
            check("off by config, no clicks", m["cash_full_deeds"](), 0)
            check("really none", len(stub.used), 0)
        finally:
            m["CASH_FULL_DEEDS"] = off
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_cashed"]()


def test_a_click_that_throws_still_counts_as_tried(m):
    """Recorded BEFORE the click, not after. The alternative is a deed clicked
    again on every pass for the rest of the run."""
    saved = {k: m[k] for k in ("Items", "log", "debug", "sleep_ms",
                               "is_held")}
    try:
        m["log"] = lambda *a, **k: None
        m["debug"] = lambda *a, **k: None
        m["sleep_ms"] = lambda ms: None

        stub = _with_pack(m, [OrderDeed(0x40D02748, FULL_ORDER)])

        def boom(serial):
            raise RuntimeError("server said no")
        stub.UseItem = boom

        check("the throw is caught", m["cash_full_deeds"](), 0)
        check("but it is not retried for ever",
              len(m["full_deeds_in_pack"]()), 0)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_cashed"]()


def test_orders_are_cashed_before_the_hunt_list_is_rebuilt(m):
    """An order opened after the rebuild would be listed for one more pass as a
    deed with no room left in it."""
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)

    rescan = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "rescan":
            rescan = node
    cash = [n.lineno for n in ast.walk(rescan) if isinstance(n, ast.Call)
            and getattr(n.func, "id", None) == "cash_full_deeds"]
    scan = [n.lineno for n in ast.walk(rescan) if isinstance(n, ast.Call)
            and getattr(n.func, "id", None) == "scan_deeds"]
    check("rescan cashes them", len(cash), 1)
    check("before rebuilding the list",
          bool(cash) and bool(scan) and cash[0] < scan[0], True)

    # And anything already full at the start, before a single lap.
    main = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            main = node
    at_start = [n for n in ast.walk(main) if isinstance(n, ast.Call)
                and getattr(n.func, "id", None) == "cash_full_deeds"]
    check("the run start cashes them too", len(at_start), 1)


class AddList(list):
    """Razor's List<int> - set from a script with .Add, read like a list."""
    Add = list.append


class SightFilter(object):
    def __init__(self, spellings):
        self.Enabled = False
        self.RangeMax = None
        self.Serials = AddList()
        for name in spellings:
            setattr(self, name, False)


class StubSightMobiles(object):
    """Mobiles, answering a line-of-sight filter about a fixed set."""

    def __init__(self, mobs=None, visible=(),
                 spellings=("CheckLineOfSight", "CheckLineOfSite")):
        self.by_serial = dict(mobs or {})
        self.visible = set(visible)
        self.spellings = tuple(spellings)
        self.filters = []
        self.raise_on_filter = False

    def Filter(self):
        if self.raise_on_filter:
            raise RuntimeError("no filter today")
        f = SightFilter(self.spellings)
        self.filters.append(f)
        return f

    def ApplyFilter(self, f):
        asked = any(getattr(f, name, False)
                    for name in ("CheckLineOfSight", "CheckLineOfSite"))
        out = []
        for serial in list(f.Serials):
            mob = self.by_serial.get(serial)
            if mob is None:
                continue
            if asked and serial not in self.visible:
                continue
            out.append(mob)
        return out

    def FindBySerial(self, serial):
        return self.by_serial.get(serial)

    def WaitForStats(self, serial, delay):
        pass


class StubPathFinding(object):
    """A pathfinder that reaches the tiles in `walkable` and no others.

    Refusing is the case that matters: a tile behind the same rock cannot be
    walked to, and the search has to notice and try the next one.
    """

    def __init__(self, player, walkable=None):
        self.player = player
        self.walkable = set(walkable or [])
        self.asked = []

    def Route(self):
        return type("Route", (), {})()

    def Go(self, route):
        spot = (route.X, route.Y)
        self.asked.append(spot)
        if spot in self.walkable:
            self.player.Position = Point(route.X, route.Y)
            return True
        return False


def _quiet(m):
    """Silence the log and hand back what to put straight again."""
    saved = {k: m[k] for k in ("log", "debug")}
    m["log"] = lambda *a, **k: None
    m["debug"] = lambda *a, **k: None
    return saved


def test_the_sight_search_stays_in_the_kiting_band(m):
    """Every tile the search will walk to has to be somewhere the fight could
    actually be had from: inside SPELL_RANGE, or the cast is refused for range
    instead - and never inside KITE_MIN, because walking into its reach is the
    one thing this script will not do to fix a targeting problem."""
    saved_pos = m["Player"].Position
    try:
        m["Player"].Position = Point(100, 100)
        beast = Mob(0x0BAD, "a troll")
        beast.Position = Point(108, 100)       # 8 tiles due east

        tiles = m["sight_candidates"](beast)
        check("there is somewhere to try", len(tiles) > 0, True)
        check("never where we already stand", (100, 100) in tiles, False)
        check("no repeats", len(tiles), len(set(tiles)))

        for x, y in tiles:
            gap = max(abs(108 - x), abs(100 - y))
            check("%d,%d is inside spell range" % (x, y),
                  gap <= m["SPELL_RANGE"], True)
            check("%d,%d is outside its reach" % (x, y),
                  gap >= m["KITE_MIN"], True)

        # Sideways first. A shoulder of rock is cleared sideways, and a
        # sidestep costs no distance - so those are the cheap tries.
        first = tiles[0]
        check("the first try is a sidestep", first[0], 100)
        check("and it is a short one",
              abs(first[1] - 100), min(m["LOS_SIDE_STEPS"]))
        # Both ways along the face, not just one.
        check("it tries the other side too",
              (100, 100 - min(m["LOS_SIDE_STEPS"])) in tiles, True)

        # Standing on it, there is no line to work out.
        beast.Position = Point(100, 100)
        check("no direction, no tiles", m["sight_candidates"](beast), [])
    finally:
        m["Player"].Position = saved_pos


def test_a_clear_line_is_asked_of_the_client_not_guessed(m):
    """Razor's own check, through a one-serial filter. Guessing from the map
    would mean reimplementing UO's line of sight, and getting that subtly
    wrong looks exactly like this bug."""
    saved = _quiet(m)
    saved["Mobiles"] = m["Mobiles"]
    try:
        beast = Mob(0x0BAD, "a troll")

        m["Mobiles"] = StubSightMobiles({0x0BAD: beast}, visible=[0x0BAD])
        check("a clear line is seen", m["can_see"](0x0BAD), True)
        f = m["Mobiles"].filters[-1]
        check("the range was set, never left open",
              f.RangeMax, m["LOS_PROBE_RANGE"])
        check("and both spellings were set",
              (f.CheckLineOfSight, f.CheckLineOfSite), (True, True))
        check("asked about just the one creature", list(f.Serials), [0x0BAD])

        m["Mobiles"] = StubSightMobiles({0x0BAD: beast}, visible=[])
        check("a blocked line is reported", m["can_see"](0x0BAD), False)

        # Only the typo spelling - older builds read that one.
        m["Mobiles"] = StubSightMobiles({0x0BAD: beast}, visible=[0x0BAD],
                                        spellings=("CheckLineOfSite",))
        check("the typo alone still works", m["can_see"](0x0BAD), True)

        # NEITHER spelling: it must say "cannot tell", not "all clear".
        # Answering True there would report every creature as visible and put
        # the old standing-still bug straight back.
        m["Mobiles"] = StubSightMobiles({0x0BAD: beast}, visible=[0x0BAD],
                                        spellings=())
        check("no such property, no answer", m["can_see"](0x0BAD), None)

        broken = StubSightMobiles({0x0BAD: beast})
        broken.raise_on_filter = True
        m["Mobiles"] = broken
        check("a throw is not an answer either", m["can_see"](0x0BAD), None)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_tile_behind_the_same_rock_is_dropped_and_the_next_tried(m):
    """A tile that cannot be walked to is behind the same rock as far as this
    is concerned. It costs one pathfinder call, and then the search moves on
    rather than treating a failed walk as a new vantage point."""
    saved = _quiet(m)
    saved["Mobiles"] = m["Mobiles"]
    saved["PathFinding"] = m["PathFinding"]
    saved_pos = m["Player"].Position
    try:
        m["Player"].Position = Point(100, 100)
        beast = Mob(0x0BAD, "a troll")
        beast.Position = Point(108, 100)

        mobiles = StubSightMobiles({0x0BAD: beast}, visible=[0x0BAD])
        m["Mobiles"] = mobiles
        tiles = m["sight_candidates"](beast)
        # Only the SECOND candidate can be reached.
        walker = StubPathFinding(m["Player"], walkable=[tiles[1]])
        m["PathFinding"] = walker

        check("it found a vantage point",
              m["reposition_for_sight"](0x0BAD, "a troll"), True)
        check("it tried the blocked one first", walker.asked[0], tiles[0])
        check("and stopped at the one that worked", walker.asked[-1], tiles[1])
        check("we are standing there now",
              (m["Player"].Position.X, m["Player"].Position.Y), tiles[1])

        # Nowhere reachable at all: that is a False, and the fight ends.
        m["Player"].Position = Point(100, 100)
        walker = StubPathFinding(m["Player"], walkable=[])
        m["PathFinding"] = walker
        check("nowhere to go is not a move",
              m["reposition_for_sight"](0x0BAD, "a troll"), False)
        check("and it did not try for ever",
              len(walker.asked) <= m["LOS_MOVE_TRIES"], True)

        # Walked somewhere, and the client says the rock is still in the way:
        # not a vantage point, keep looking.
        m["Player"].Position = Point(100, 100)
        blind = StubSightMobiles({0x0BAD: beast}, visible=[])
        m["Mobiles"] = blind
        walker = StubPathFinding(m["Player"], walkable=tiles)
        m["PathFinding"] = walker
        check("a move that did not help is not accepted",
              m["reposition_for_sight"](0x0BAD, "a troll"), False)

        # The client cannot say. We moved, so the cast gets to judge - the
        # alternative is giving up on a creature over a missing property.
        m["Player"].Position = Point(100, 100)
        m["Mobiles"] = StubSightMobiles({0x0BAD: beast}, spellings=())
        walker = StubPathFinding(m["Player"], walkable=tiles)
        m["PathFinding"] = walker
        check("no answer means the cast decides",
              m["reposition_for_sight"](0x0BAD, "a troll"), True)

        # Switched off, it does not move at all.
        m["Player"].Position = Point(100, 100)
        walker = StubPathFinding(m["Player"], walkable=tiles)
        m["PathFinding"] = walker
        off = m["LOS_RECOVER"]
        try:
            m["LOS_RECOVER"] = False
            check("off by config, no walking",
                  m["reposition_for_sight"](0x0BAD, "a troll"), False)
            check("really none", walker.asked, [])
        finally:
            m["LOS_RECOVER"] = off
    finally:
        for k, v in saved.items():
            m[k] = v
        m["Player"].Position = saved_pos


def test_no_line_of_sight_is_answered_by_moving_not_by_stepping_at_it(m):
    """The two refusals have different cures and used to share a branch.

    "out of range" a step fixes. "cannot be seen" is terrain: a mountain face
    is not walkable, so the step never happened at all - the character stood
    still, three casts were refused, and the fight was dropped.
    """
    src = open(SCRIPT, encoding="utf-8").read()
    body = src[src.index("def kill(serial, label, hits):"):]
    body = body[:body.index('\n' + '\n' + "def ")]

    check("the two refusals are handled apart",
          'if outcome in ("unseen", "far"):' in body, False)

    unseen = body[body.index('if outcome == "unseen":'):
                  body.index('if outcome == "far":')]
    check("no sight means go round", "reposition_for_sight(" in unseen, True)
    check("and never step at the rock", "step_toward" in unseen, False)
    check("it is written off for the spot",
          "remember_unsightable(" in unseen, True)

    far = body[body.index('if outcome == "far":'):]
    far = far[:far.index('if outcome == "reagents":')]
    check("out of range still steps in", "step_toward" in far, True)
    check("and is not written off", "remember_unsightable(" in far, False)

    # Separate counters. Sharing one would let two silent misses eat the
    # whole sight budget, so the walk would never be tried.
    check("a counter of its own", "unseen = 0" in body, True)
    check("bounded", "unseen < LOS_GIVE_UP" in body, True)


def test_a_creature_with_no_line_is_not_handed_back_the_next_lap(m):
    """Misc.IgnoreObject alone is not enough: one_lap clears the whole ignore
    list every lap, on purpose, which hands the creature straight back to the
    scan. That is the loop - refuse, give up, clear, refuse - and it is what
    held the script up."""
    saved = _quiet(m)
    try:
        m["forget_unsightable"]()
        check("nothing written off yet", m["is_unsightable"](0x0BAD), False)
        m["remember_unsightable"](0x0BAD, "a troll")
        check("now it is", m["is_unsightable"](0x0BAD), True)
        check("and only it", m["is_unsightable"](0x0BAE), False)

        # Spot-scoped: a rock does not move while we stand here, but the next
        # rune is different ground and a fresh question.
        src = open(SCRIPT, encoding="utf-8").read()
        spot = src[src.index("def work_spot(rune_name):"):]
        spot = spot[:spot.index('\n' + '\n' + "def ")]
        check("a new spot asks again", "forget_unsightable()" in spot, True)

        lap = src[src.index("def one_lap(lap):"):]
        lap = lap[:lap.index('\n' + '\n' + "def ")]
        check("a lap does not reset it", "forget_unsightable" in lap, False)
        check("though it does reset Razor's list",
              "Misc.ClearIgnore()" in lap, True)

        # Both scans have to honour it, or the creature comes back through
        # whichever one was missed.
        hostiles = src[src.index("def hostiles_near("):]
        hostiles = hostiles[:hostiles.index('\n' + '\n' + "def ")]
        check("the kill scan skips it", "is_unsightable(" in hostiles, True)

        threats = src[src.index("def threat_candidates("):]
        threats = threats[:threats.index('\n' + '\n' + "def ")]
        check("the threat scan skips it too",
              "is_unsightable(" in threats, True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_unsightable"]()


class RangedMobiles(object):
    """Mobiles, serving only what is inside the filter's RangeMax.

    `reach` is what the client actually knows about. That is the point of
    the test: Razor cannot hand back a creature the server never sent, so a
    generous RangeMax invents nothing - it just stops us capping below what
    the client already has.
    """

    def __init__(self, mobs=(), reach=9999):
        self.mobs = list(mobs)
        self.reach = reach
        self.ranges = []

    def Filter(self):
        class Bodies(list):
            Add = list.append

        class F(object):
            Enabled = False
            RangeMax = 0
            CheckIgnoreObject = False

            def __init__(self):
                self.Bodies = Bodies()
        return F()

    def ApplyFilter(self, f):
        self.ranges.append(f.RangeMax)
        return [mob for mob in self.mobs
                if StubPlayer.DistanceTo(mob) <= min(f.RangeMax, self.reach)]

    def FindBySerial(self, serial):
        for mob in self.mobs:
            if mob.Serial == serial:
                return mob
        return None

    def WaitForProps(self, mob, delay):
        pass

    def GetPropStringList(self, mob):
        return list(getattr(mob, "_props", []))


def _at(serial, name, x, y, body=0x00D1):
    mob = Mob(serial, name, body=body)
    mob.Position = Point(x, y)
    return mob


def test_a_name_at_the_edge_of_the_screen_is_reached_for(m):
    """You can see the name on screen and the script ignored it, because
    SCAN_RANGE is narrower than what the client knows.

    No screen positions are involved and none are needed: if the client is
    drawing the name, Razor holds that mobile with a real Position.
    """
    saved = {k: m[k] for k in ("Mobiles", "debug", "AVOID_OTHER_TAMERS")}
    saved_pos = m["Player"].Position
    saved_bodies = dict(m["_body_owners"])
    try:
        m["debug"] = lambda *a, **k: None
        m["AVOID_OTHER_TAMERS"] = False
        m["Player"].Position = Point(100, 100)
        m["_body_owners"].clear()
        m["_body_owners"][0x00D1] = "white wolf"
        m["forget_never_attempted"]()

        far = _at(0x1111, "a white wolf", 122, 100)        # 22 tiles
        near = _at(0x2222, "a white wolf", 105, 100)       # 5 tiles

        # Only the far one exists: the near scan finds nothing, so the far
        # scan reaches out and gets it.
        mobiles = RangedMobiles([far])
        m["Mobiles"] = mobiles
        found = m["find_candidates"]()
        check("the far one is found", [x.Serial for x in found], [0x1111])
        check("the near scan was tried first",
              mobiles.ranges[0], m["SCAN_RANGE"])
        check("and only then the far one",
              mobiles.ranges[1], m["FAR_SCAN_RANGE"])

        # With something near, the far scan must not run at all - a creature
        # at the edge can never pull the script off one at its feet.
        mobiles = RangedMobiles([far, near])
        m["Mobiles"] = mobiles
        found = m["find_candidates"]()
        check("the near one wins", [x.Serial for x in found], [0x2222])
        check("and the far scan was never made", len(mobiles.ranges), 1)

        # A generous FAR_SCAN_RANGE cannot invent creatures: the client only
        # knows out to `reach`, and nothing past that comes back.
        mobiles = RangedMobiles([far], reach=18)
        m["Mobiles"] = mobiles
        check("asking for 30 does not conjure one at 22",
              m["find_candidates"](), [])
        check("but it did ask", max(mobiles.ranges), m["FAR_SCAN_RANGE"])

        # Switched off, the old behaviour exactly.
        mobiles = RangedMobiles([far])
        m["Mobiles"] = mobiles
        off = m["FAR_SCAN_ENABLED"]
        try:
            m["FAR_SCAN_ENABLED"] = False
            check("off by config, the edge is ignored again",
                  m["find_candidates"](), [])
            check("and only one scan is made", len(mobiles.ranges), 1)
        finally:
            m["FAR_SCAN_ENABLED"] = off
    finally:
        for k, v in saved.items():
            m[k] = v
        m["Player"].Position = saved_pos
        m["_body_owners"].clear()
        m["_body_owners"].update(saved_bodies)
        m["forget_never_attempted"]()


def test_the_far_scan_still_checks_for_other_tamers(m):
    """A creature found at 22 tiles has to be checked for somebody standing
    over it too. A player scan fixed at SCAN_RANGE would never see them."""
    src = open(SCRIPT, encoding="utf-8").read()
    body = src[src.index("def scan_candidates("):]
    body = body[:body.index('\n' + '\n' + "def ")]
    check("the player scan is told which range it serves",
          "nearby_players(range_tiles)" in body, True)

    players = src[src.index("def nearby_players("):]
    players = players[:players.index('\n' + '\n' + "def ")]
    check("and it uses it",
          "range_tiles + AVOID_PLAYER_TILES" in players, True)
    check("defaulting to the near range when not told",
          "range_tiles = SCAN_RANGE" in players, True)


def test_a_creature_that_blinks_out_is_followed_to_where_it_was(m):
    """At the edge of the client's reach a creature drops out of the list for
    a step or two - exactly where the far scan finds things. Giving up the
    moment it blinks would make the reach useless."""
    saved = {k: m[k] for k in ("debug", "pathfind_to", "Misc")}
    saved_pos = m["Player"].Position
    try:
        m["debug"] = lambda *a, **k: None

        walks = []

        def walk(x, y):
            walks.append((x, y))
            m["Player"].Position = Point(x, y)      # the pathfinder arrives
            return True
        m["pathfind_to"] = walk

        class Quiet(object):
            def Pause(self, ms):
                pass
        m["Misc"] = Quiet()

        import time as _t
        later = _t.time() + 60

        m["Player"].Position = Point(100, 100)
        check("it walks to where it was",
              m["walk_to_last_seen"](0x1111, (120, 100), 0, later), True)
        check("to that exact tile", walks, [(120, 100)])

        # Standing on the spot and it is not here: it moved on, not blinked.
        walks[:] = []
        m["Player"].Position = Point(120, 100)
        check("no ghost-chasing from the spot itself",
              m["walk_to_last_seen"](0x1111, (120, 100), 0, later), False)
        check("and no walk was made", walks, [])

        m["Player"].Position = Point(100, 100)
        check("out of legs",
              m["walk_to_last_seen"](0x1111, (120, 100),
                                     m["LOST_WALK_TRIES"], later), False)
        check("out of time",
              m["walk_to_last_seen"](0x1111, (120, 100), 0,
                                     _t.time() - 1), False)
        check("never seen anywhere",
              m["walk_to_last_seen"](0x1111, None, 0, later), False)

        # A pathfinder that cannot move us means there is no path, and
        # another leg would do exactly the same thing.
        m["pathfind_to"] = lambda x, y: walks.append((x, y)) or False
        m["Player"].Position = Point(100, 100)
        check("no movement means no path",
              m["walk_to_last_seen"](0x1111, (120, 100), 0, later), False)

        off = m["LOST_WALK_ENABLED"]
        try:
            m["LOST_WALK_ENABLED"] = False
            check("switched off, it gives up as before",
                  m["walk_to_last_seen"](0x1111, (120, 100), 0, later), False)
        finally:
            m["LOST_WALK_ENABLED"] = off

        # And approach() must actually use it rather than returning False.
        src = open(SCRIPT, encoding="utf-8").read()
        body = src[src.index("def approach(serial"):]
        body = body[:body.index('\n' + '\n' + "def ")]
        check("approach remembers where it last saw it",
              "last_seen = (int(mob.Position.X)" in body, True)
        check("and follows it when the mobile is gone",
              "walk_to_last_seen(" in body, True)
        gone = body[body.index("if mob is None:"):]
        check("instead of giving up at once",
              gone[:400].count("return False"), 1)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["Player"].Position = saved_pos


def test_pacing_a_house_corner_is_treated_as_stuck(m):
    """Seen on screen 2026-10-30: stood on the corner of a house roof with
    the animal inside, shuffling one tile back and forth.

    STUCK_LIMIT only catches a character that does not move AT ALL, and the
    position changed every single step, so it reset every step and never
    tripped. The walk then ran to STALL_STEPS or the 30s watchdog - half a
    minute per animal, per lap.
    """
    saved = {k: m[k] for k in ("Mobiles", "debug", "pathfind_to",
                               "step_toward", "Misc", "poll_ignore")}
    saved_pos = m["Player"].Position
    saved_dist = m["Player"].DistanceTo
    try:
        m["debug"] = lambda *a, **k: None
        m["poll_ignore"] = lambda: False
        # StubPlayer.DistanceTo reads the CLASS attribute, so moving the
        # instance would not change what it measures. Measure from wherever
        # the test has put the character instead.
        m["Player"].DistanceTo = staticmethod(
            lambda target: chebyshev(m["Player"].Position, target.Position))

        class Quiet(object):
            def Pause(self, ms):
                pass
        m["Misc"] = Quiet()

        # The animal is inside the house and never reachable.
        beast = Mob(0x7777, "a white wolf", body=0x00D1)
        beast.Position = Point(100, 100)

        class Only(object):
            def FindBySerial(self, serial):
                return beast if serial == 0x7777 else None

            def WaitForProps(self, mob, delay):
                pass

            def GetPropStringList(self, mob):
                return []
        m["Mobiles"] = Only()

        # The pathfinder paces between two tiles, both 5 away - the distance
        # never improves and never worsens, which is the case that slipped
        # through.
        legs = {"n": 0}

        def pace(x, y):
            legs["n"] += 1
            m["Player"].Position = Point(105, 100) if legs["n"] % 2 \
                else Point(100, 105)
            return False
        m["pathfind_to"] = pace
        m["step_toward"] = lambda mob: pace(0, 0)

        m["Player"].Position = Point(105, 100)
        start = __import__("time").time()
        got = m["approach"](0x7777, 1, 2)
        spent = __import__("time").time() - start

        check("it gives up", got, False)
        # The real assertion: it does NOT run to STALL_STEPS. Anything near
        # 40 legs means the oscillation guard did not fire.
        check("and does so in a handful of legs, not forty",
              legs["n"] <= m["OSCILLATE_LIMIT"] + 4, True)
        check("well inside the approach timeout",
              spent < m["APPROACH_TIMEOUT"] / 1000.0, True)

        # A walk that is genuinely making ground must NOT be cut off, even
        # though it retreads tiles - going round an obstacle does that.
        legs["n"] = 0
        closing = {"gap": 12}

        def closer(x, y):
            legs["n"] += 1
            closing["gap"] = max(1, closing["gap"] - 1)
            m["Player"].Position = Point(100 + closing["gap"], 100)
            return True
        m["pathfind_to"] = closer
        m["step_toward"] = lambda mob: closer(0, 0)
        m["Player"].Position = Point(112, 100)
        check("a walk that is closing still arrives",
              m["approach"](0x7777, 1, 2), True)
        check("and was not cut short", legs["n"] >= 10, True)

        # Switched off, the old behaviour: it paces until another guard ends
        # it, which is what the screenshot showed.
        legs["n"] = 0
        m["pathfind_to"] = pace
        m["step_toward"] = lambda mob: pace(0, 0)
        m["Player"].Position = Point(105, 100)
        off = m["OSCILLATE_ENABLED"]
        try:
            m["OSCILLATE_ENABLED"] = False
            m["approach"](0x7777, 1, 2)
            check("off by config, it paces on to STALL_STEPS",
                  legs["n"] >= m["STALL_STEPS"], True)
        finally:
            m["OSCILLATE_ENABLED"] = off
    finally:
        for k, v in saved.items():
            m[k] = v
        m["Player"].Position = saved_pos
        m["Player"].DistanceTo = saved_dist


class Point3(object):
    def __init__(self, x, y, z=0):
        self.X = x
        self.Y = y
        self.Z = z


def test_the_level_check_runs_in_both_places(m):
    """The scan drops them so nothing ever walks at one, and tame() checks
    again because a creature can drop through the floor after it was picked
    - and no number of attempts would reach it then."""
    src = open(SCRIPT, encoding="utf-8").read()

    scan = src[src.index("def scan_candidates("):]
    scan = scan[:scan.index('\n' + '\n' + "def ")]
    check("the scan drops them", "below_the_map(" in scan, True)

    tame = src[src.index("def tame(serial, label"):]
    tame = tame[:tame.index('\n' + '\n' + "def ")]
    check("and the tamer refuses them", "below_the_map(" in tame, True)
    check("as unreachable, not as a failed tame",
          'return "unreachable"' in tame, True)


def test_a_refused_ignore_says_why(m):
    """Twice now the report was "I said ignore and nothing happened", and a
    listener that is not matching looks exactly like one that is never
    polled. It has to say which test refused the line."""
    saved = {k: m[k] for k in ("log", "IGNORE_SELF_ONLY")}
    try:
        said = []
        m["log"] = lambda text, hue=None: said.append(text)

        # The whole line has to be the word. A sentence containing it is
        # refused - and now says so.
        class Line(object):
            def __init__(self, text, serial=0, name=""):
                self.Text = text
                self.Serial = serial
                self.Name = name
                self.Timestamp = 1.0

        me = m["Player"].Serial
        said[:] = []
        check("a sentence is not the command",
              m["is_ignore_line"](Line("just ignore it", serial=me)), False)
        check("and it explains itself",
              any("whole line" in t for t in said), True)

        # Said by somebody else, with SELF_ONLY on.
        said[:] = []
        m["IGNORE_SELF_ONLY"] = True
        check("another character is refused",
              m["is_ignore_line"](Line("ignore", serial=0x0BADF00D,
                                       name="Someone")), False)
        check("and says it could not tell it was us",
              any("could not tell" in t for t in said), True)
        check("and names the config to change",
              any("IGNORE_SELF_ONLY" in t for t in said), True)

        # A line with NO speaker at all is accepted rather than silently
        # dropped - that is the case that makes the command never work on a
        # client which reports speech without a name.
        said[:] = []
        check("an unattributed line still counts",
              m["is_ignore_line"](Line("ignore", serial=0, name="")), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def _standing_at(m, z):
    """Put the character at a known height with a flat-distance measure."""
    m["Player"].Position = Point3(1000, 1000, z)
    m["Player"].DistanceTo = staticmethod(
        lambda t: max(abs(m["Player"].Position.X - t.Position.X),
                      abs(m["Player"].Position.Y - t.Position.Y)))


def _beast(z, dx=1, serial=None):
    w = Mob(serial or (0x5000 + abs(z) * 8 + dx), "a white wolf", body=0x0025)
    w.Position = Point3(1000 + dx, 1000, z)
    return w


class Spoken(object):
    """One journal line, with a speaker and a timestamp."""

    def __init__(self, text, serial=0, name="", stamp=1.0):
        self.Text = text
        self.Serial = serial
        self.Name = name
        self.Timestamp = stamp


class SpeechJournal(object):
    """A journal that serves a fixed list, read by timestamp."""

    def __init__(self, entries=None):
        self.entries = list(entries or [])

    def say(self, text, serial=0, name="", stamp=None):
        if stamp is None:
            stamp = max([e.Timestamp for e in self.entries] or [0.0]) + 1.0
        self.entries.append(Spoken(text, serial, name, stamp))

    def GetJournalEntry(self, after):
        return [e for e in self.entries if e.Timestamp > float(after or 0)]

    def Clear(self, text=None):
        self.entries = []

    def Search(self, text):
        return False


def test_skip_leaves_the_rune_and_ignore_leaves_the_animal(m):
    """Two words, two scopes, and keeping them apart is the point: "ignore"
    drops ONE animal and carries on here, "skip" leaves the whole rune."""
    saved = {k: m[k] for k in ("Journal", "log", "SKIP_ENABLED")}
    try:
        m["log"] = lambda *a, **k: None
        me = m["Player"].Serial

        journal = SpeechJournal()
        m["Journal"] = journal
        m["prime_skip_listener"]()
        # BOTH listeners, not just skip. The last assertion here reads the
        # ignore cursor, and leaving it on whatever the previous test
        # happened to leave behind made this test pass or fail depending on
        # what ran before it - which is how a new test three places up the
        # alphabet broke it.
        m["prime_ignore_listener"]()

        check("nothing said yet", m["take_skip"](), False)

        journal.say("skip", serial=me)
        check("heard", m["take_skip"](), True)
        check("and consumed - one rune per word", m["take_skip"](), False)

        # Whole line only. "skip" is an ordinary word and a substring test
        # would abandon a rune because somebody typed "skip it" in chat.
        journal.say("skip the next one", serial=me)
        check("a sentence is not the command", m["take_skip"](), False)

        # Said before the run started is not an order.
        journal.say("skip", serial=me)
        m["prime_skip_listener"]()
        check("a word said before priming is not a command",
              m["take_skip"](), False)

        # Switched off, nothing is heard.
        journal.say("skip", serial=me)
        m["SKIP_ENABLED"] = False
        check("off by config", m["take_skip"](), False)
        m["SKIP_ENABLED"] = True
        check("and back on it is heard again", m["take_skip"](), True)

        # The two listeners have separate cursors, so neither eats the
        # other's line - which is the whole reason each carries its own mark.
        journal.say("ignore", serial=me)
        journal.say("skip", serial=me)
        check("skip still hears its own word", m["take_skip"](), True)
        check("and ignore still hears its own", m["take_ignore"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["prime_skip_listener"]()
        m["prime_ignore_listener"]()


def test_skip_is_acted_on_where_the_time_actually_goes(m):
    """A word that only lands between animals would feel dead: the time at a
    rune goes into walking and into one long tame."""
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)

    spot = src[src.index("def work_spot(rune_name):"):]
    spot = spot[:spot.index('\n' + '\n' + "def ")]
    check("the spot loop gives way to it", "take_skip()" in spot, True)
    check("and says which rune it left", 'return "skipped"' in spot, True)
    check("pets are swept up before leaving",
          spot.index("sweep_strays()") < spot.index('return "skipped"'), True)

    walk = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "approach":
            walk = node
    check("the walk gives way to it too",
          any(getattr(n.func, "id", None) == "poll_skip"
              for n in ast.walk(walk) if isinstance(n, ast.Call)), True)

    tame = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "tame":
            tame = node
    check("and so does a tame in progress",
          any(getattr(n.func, "id", None) == "poll_skip"
              for n in ast.walk(tame) if isinstance(n, ast.Call)), True)

    # The lap must treat "skipped" as "on to the next rune", not as a reason
    # to stop the run.
    lap = src[src.index("def one_lap(lap):"):]
    lap = lap[:lap.index('\n' + '\n' + "def ")]
    stops = lap[lap.index("result = work_spot(name)"):]
    check("a skipped rune does not end the run",
          '"skipped"' in stops.split("return")[0], False)

    # And it is primed at the run start, like the other listener.
    main = src[src.index("def main():"):]
    check("primed at the start", "prime_skip_listener()" in main, True)


def test_the_map_itself_says_what_is_under_it(m):
    """Earlier versions guessed, by comparing the creature's Z against the
    CHARACTER'S. That was wrong twice over: it skipped animals on hills, and
    where the ground is genuinely below 0 it refused reachable ones.

    Statics.GetLandZ gives the real land height at any tile out of the
    client's own map files, and nothing stands below the land it is on - so
    there is nothing left to guess at.
    """
    saved = {k: m[k] for k in ("Statics", "debug", "Player")}
    try:
        m["debug"] = lambda *a, **k: None

        class Me(object):
            Serial = 0x0001A2B3
            Map = 0
            Position = Point3(1000, 1000, 55)
        m["Player"] = Me()

        # Ground at the creature's tile is 40. It is standing on it.
        statics = StubStatics({(1001, 1000): 40})
        m["Statics"] = statics
        on_ground = Mob(0x7001, "a white wolf", body=0x0025)
        on_ground.Position = Point3(1001, 1000, 40)
        check("on the ground is fine", m["below_the_map"](on_ground), False)
        check("and the map was asked about the CREATURE's tile, not ours",
              statics.asked[-1][:2], (1001, 1000))

        # Under that ground.
        buried = Mob(0x7002, "a white wolf", body=0x0025)
        buried.Position = Point3(1001, 1000, 40 - m["UNDER_LAND_TOLERANCE"] - 1)
        check("below it is under the map", m["below_the_map"](buried), True)

        # Sloped ground: a little under is give, not burial.
        sloped = Mob(0x7003, "a white wolf", body=0x0025)
        sloped.Position = Point3(1001, 1000, 40 - m["UNDER_LAND_TOLERANCE"])
        check("a little under is slope, not burial",
              m["below_the_map"](sloped), False)

        # ON A HILL, far above us. The old rule skipped these.
        hill = Mob(0x7004, "a white wolf", body=0x0025)
        hill.Position = Point3(1002, 1000, 120)
        m["Statics"] = StubStatics({(1002, 1000): 120})
        check("an animal up a hill is chased",
              m["below_the_map"](hill), False)

        # GROUND BELOW ZERO. The old floor at 0 refused these outright.
        m["Statics"] = StubStatics({(1003, 1000): -40})
        low = Mob(0x7005, "a white wolf", body=0x0025)
        low.Position = Point3(1003, 1000, -40)
        check("ground below zero is still ground",
              m["below_the_map"](low), False)
        sunk = Mob(0x7006, "a white wolf", body=0x0025)
        sunk.Position = Point3(1003, 1000, -90)
        check("but under THAT ground is still under the map",
              m["below_the_map"](sunk), True)

        # Our own height is irrelevant - that was the whole bug.
        m["Statics"] = StubStatics({(1001, 1000): 40})
        for mine in (-100, 0, 40, 500):
            Me.Position = Point3(1000, 1000, mine)
            check("standing at %d does not change the answer" % mine,
                  m["below_the_map"](on_ground), False)

        # A map that will not answer must not refuse creatures.
        m["Statics"] = StubStatics(broken=True)
        check("an unreadable map refuses nothing",
              m["below_the_map"](buried), False)

        off = m["UNDER_MAP_ENABLED"]
        try:
            m["UNDER_MAP_ENABLED"] = False
            m["Statics"] = StubStatics({(1001, 1000): 40})
            check("off by config", m["below_the_map"](buried), False)
        finally:
            m["UNDER_MAP_ENABLED"] = off
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_walk_that_stops_moving_is_abandoned(m):
    """"When it tries to reach something and I am not moving, it should
    ignore it after 30 seconds and move on."

    Every other guard in the walk counts STEPS and assumes they keep coming.
    A pathfinder that refuses outright leaves the character standing while
    the counters crawl, so this one is a plain clock on the feet.
    """
    saved = {k: m[k] for k in ("Mobiles", "debug", "log", "pathfind_to",
                               "step_toward", "Misc", "poll_ignore",
                               "poll_skip", "STILL_GIVE_UP_MS")}
    saved_pos = m["Player"].Position
    saved_dist = m["Player"].DistanceTo
    try:
        m["debug"] = lambda *a, **k: None
        m["log"] = lambda *a, **k: None
        m["poll_ignore"] = lambda: False
        m["poll_skip"] = lambda: False

        class Quiet(object):
            def Pause(self, ms):
                pass
        m["Misc"] = Quiet()

        check("thirty seconds", m["STILL_GIVE_UP_MS"], 30000)

        beast = Mob(0x8001, "a white wolf", body=0x0025)
        beast.Position = Point3(1010, 1000, 0)

        class Only(object):
            def FindBySerial(self, serial):
                return beast if serial == 0x8001 else None

            def WaitForProps(self, mob, delay):
                pass

            def GetPropStringList(self, mob):
                return []
        m["Mobiles"] = Only()

        m["Player"].Position = Point3(1000, 1000, 0)
        m["Player"].DistanceTo = staticmethod(
            lambda t: max(abs(m["Player"].Position.X - t.Position.X),
                          abs(m["Player"].Position.Y - t.Position.Y)))

        # A pathfinder that never moves us an inch.
        legs = {"n": 0}

        # Each refused leg costs real time, so the clock below fires at a
        # predictable number of legs. Without this the loop spins so fast
        # that the step guards end it first and the two are indistinguishable
        # - which is exactly what a mutation showed.
        def refuse(x, y):
            legs["n"] += 1
            __import__("time").sleep(0.02)
            return False
        m["pathfind_to"] = refuse
        m["step_toward"] = lambda mob: refuse(0, 0)

        # Shrunk so the test does not sit here for half a minute - the point
        # is that the CLOCK ends it, well before the step counters would.
        m["STILL_GIVE_UP_MS"] = 60
        check("it gives up", m["approach"](0x8001, 1, 2), False)
        check("after trying to walk", legs["n"] >= 1, True)
        check("and the clock got there first, not the step guards",
              legs["n"] < m["STUCK_LIMIT"], True)

        # With the clock off, the step counters are what end it - and they
        # take a good deal longer.
        legs["n"] = 0
        m["Player"].Position = Point3(1000, 1000, 0)
        m["STILL_GIVE_UP_MS"] = 0
        m["approach"](0x8001, 1, 2)
        check("without the clock it runs on to the step guards",
              legs["n"] >= m["STUCK_LIMIT"], True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["Player"].Position = saved_pos
        m["Player"].DistanceTo = saved_dist


def test_pacing_two_tiles_is_standing_still(m):
    """"It appears to think it is moving when the character is standing
    still."

    It did. The first clock reset whenever the tile differed from the step
    before, and the pathfinder on a house corner shuffles one tile back and
    forth for ever - so the position differed EVERY step and the clock was
    reset every step. The anchor only moves when real ground is covered.
    """
    import time
    saved_pos = m["Player"].Position
    try:
        m["STILL_GIVE_UP_MS"] = 40
        m["Player"].Position = Point3(1000, 1000, 0)
        m["reset_feet"]()
        check("not stuck the moment it sets off", m["feet_stuck"](), False)

        # Shuffle between two tiles for longer than the clock. This is the
        # exact motion that used to read as walking.
        flip = 0
        end = time.time() + (m["STILL_GIVE_UP_MS"] + 60) / 1000.0
        while time.time() < end:
            flip = 1 - flip
            m["Player"].Position = Point3(1000 + flip, 1000, 0)
            m["feet_stuck"]()
        check("pacing one tile is not going anywhere",
              m["feet_stuck"](), True)

        # Covering ground clears it, and starts the clock again.
        m["Player"].Position = Point3(1000 + m["STILL_MOVED_TILES"], 1000, 0)
        check("real ground clears it", m["feet_stuck"](), False)

        # A position that cannot be read must never accuse the feet - a
        # creature is written off here, so the doubt goes its way.
        #
        # THE CLOCK IS RUN PAST ITS LIMIT FIRST. Without that this passes on
        # the elapsed time alone and proves nothing about the unreadable
        # position at all - a mutation that treated it as stuck survived
        # exactly that way.
        class Mute(object):
            class Position(object):
                pass
        m["Player"].Position = Point3(1000, 1000, 0)
        m["reset_feet"]()
        time.sleep((m["STILL_GIVE_UP_MS"] + 20) / 1000.0)
        check("the clock really is overdue by now", m["feet_stuck"](), True)
        saved_player = m["Player"]
        try:
            m["Player"] = Mute()
            check("an unreadable position accuses nothing",
                  m["feet_stuck"](), False)
        finally:
            m["Player"] = saved_player

        off = m["STILL_GIVE_UP_MS"]
        try:
            m["STILL_GIVE_UP_MS"] = 0
            m["Player"].Position = Point3(1000, 1000, 0)
            m["reset_feet"]()
            time.sleep(0.05)
            m["Player"].Position = Point3(1001, 1000, 0)
            check("off by config", m["feet_stuck"](), False)
        finally:
            m["STILL_GIVE_UP_MS"] = off
    finally:
        m["Player"].Position = saved_pos
        m["reset_feet"]()


class SlowPathFinding(object):
    """A pathfinder that takes `takes_ms` and then puts us at `lands`."""

    def __init__(self, takes_ms, lands=None):
        self.takes_ms = takes_ms
        self.lands = lands
        self.calls = 0
        self.player = None

    def Route(self):
        class Route(object):
            pass
        return Route()

    def Go(self, route):
        import time
        self.calls += 1
        time.sleep(self.takes_ms / 1000.0)
        if self.lands is not None and self.player is not None:
            self.player.Position = Point3(self.lands[0], self.lands[1], 0)
            return True
        return False


def test_a_pathfinder_that_only_blocks_is_dropped(m):
    """"Skip or ignore does not work" when this happens - and that is the
    tell. PathFinding.Go walks the WHOLE route before it returns, and on
    ground it cannot work with it retries and resyncs rather than failing.
    No line of the script runs while it is in there: not the journal polls,
    not the clock. The words were in the journal the whole time.

    So a call that burns real time and leaves the character exactly where it
    found them is counted, and after a couple in a row the pathfinder is not
    asked again - single steps cannot block.
    """
    saved = {k: m[k] for k in ("PathFinding", "debug", "log")}
    saved_pos = m["Player"].Position
    try:
        m["debug"] = lambda *a, **k: None
        m["log"] = lambda *a, **k: None
        m["PATHFIND_SLOW_MS"] = 20
        m["PATHFIND_REFUSALS"] = 2
        m["Player"].Position = Point3(1000, 1000, 0)
        m["reset_pathfinder"]()
        check("trusted to begin with", m["pathfinder_usable"](), True)

        blocks = SlowPathFinding(m["PATHFIND_SLOW_MS"] + 15)
        m["PathFinding"] = blocks
        for _ in range(m["PATHFIND_REFUSALS"]):
            m["pathfind_to"](1200, 1200)
        check("it is dropped once it has proved it only blocks",
              m["pathfinder_usable"](), False)

        # A QUICK refusal is a different animal: it returns, so everything
        # downstream still runs. It must not count towards this.
        m["reset_pathfinder"]()
        quick = SlowPathFinding(0)
        m["PathFinding"] = quick
        for _ in range(m["PATHFIND_REFUSALS"] + 3):
            m["pathfind_to"](1200, 1200)
        check("a quick refusal is not the blocking case",
              m["pathfinder_usable"](), True)

        # And a slow call that actually got us somewhere clears the count -
        # a long walk is a long walk.
        m["reset_pathfinder"]()
        walks = SlowPathFinding(m["PATHFIND_SLOW_MS"] + 15, lands=(1050, 1000))
        walks.player = m["Player"]
        m["PathFinding"] = walks
        for _ in range(m["PATHFIND_REFUSALS"] + 3):
            m["Player"].Position = Point3(1000, 1000, 0)
            m["pathfind_to"](1050, 1000)
        check("a slow walk that moved us is still trusted",
              m["pathfinder_usable"](), True)

        # The walk has to ask, or dropping it changes nothing.
        src = open(SCRIPT, encoding="utf-8").read()
        walk = src[src.index("def approach(serial"):]
        walk = walk[:walk.index("\n\ndef ")]
        check("the walk asks before reaching for it",
              "pathfinder_usable()" in walk, True)
        check("and falls back to single steps",
              "step_toward(mob)" in walk, True)

        # Trust is given back per creature, or one bad roof would cost the
        # pathfinder for the rest of the run.
        tamer = src[src.index("def tame(serial, label"):]
        tamer = tamer[:tamer.index("\n\ndef ")]
        check("a new creature gets the pathfinder back",
              "reset_pathfinder()" in tamer, True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["Player"].Position = saved_pos
        m["reset_pathfinder"]()


def test_standing_still_writes_the_animal_off(m):
    """"If the player is not moving then it needs to ignore and move on to
    the next animal, and ignore it."

    So it is its own verdict rather than another "unreachable": next lap
    Razor's ignore list is wiped, and without the run-long write-off the
    script would walk at the same animal from the same roof corner and stand
    there for the same thirty seconds, every lap, all run.
    """
    src = open(SCRIPT, encoding="utf-8").read()
    caller = src[src.index("        remember_tame(serial, label)"):]
    caller = caller[:caller.index("def ")]
    flat = " ".join(caller.split())

    check("the caller knows the word at all", '"stuck"' in caller, True)
    check("the stray list is cleaned up for it",
          caller.count('"stuck"') >= 3, True)
    check("it is ignored like the other give-ups",
          'elif result in ("skip", "unreachable", "stuck", "exhausted", '
          '"noattempt", "ignored"):' in flat, True)
    check("and written off for the run whatever else happened",
          'if result in ("ignored", "stuck", "skip") or not tried[0]:'
          in flat, True)

    tamer = src[src.index("def tame(serial, label"):]
    tamer = tamer[:tamer.index("\n\ndef ")]
    check("the walk's still feet become that word",
          'return "stuck"' in tamer, True)

    # ORDER MATTERS. Standing still to tame something is the JOB; only
    # standing still trying to GET there is a fault. The reset at the top of
    # the lap is what keeps the two apart, so it has to come first.
    check("the clock is restarted before the lap's walk",
          tamer.index("reset_feet()") < tamer.index('return "stuck"'), True)
    after_walk = tamer[tamer.index("walked = approach("):]
    check("and the still feet are read before the distance is",
          after_walk.index('return "stuck"')
          < after_walk.index("if not walked"), True)


def test_the_pathfinder_leg_is_capped_at_the_source(m):
    """The real cap. Razor's Route.Timeout left unset means -1 - no limit -
    so PathFinding.Go blocks for as long as it likes, and every guard in
    this file runs BETWEEN calls. harvest_runner chased the same bug through
    three rounds of "add a timeout" that were all on the wrong side of the
    blocking call; this is the same fix, with the slow-call count kept as
    the backstop for a build whose Route has no such field.
    """
    saved = {k: m[k] for k in ("PathFinding", "debug", "log")}
    saved_pos = m["Player"].Position
    said = []
    try:
        m["debug"] = lambda *a, **k: None
        m["log"] = lambda text, *a, **k: said.append(text)
        m["Player"].Position = Point3(1000, 1000, 0)

        # The ordinary case: the leg is capped.
        seen = {}

        class Capped(object):
            def Route(self):
                class Route(object):
                    pass
                return Route()

            def Go(self, route):
                seen.update(route.__dict__)
                return True
        m["PathFinding"] = Capped()
        m["pathfind_to"](1010, 1010)
        check("the leg carries a timeout", seen.get("Timeout"),
              m["PATH_LEG_TIMEOUT_S"])
        check("and it is seconds, kept short", 0 < m["PATH_LEG_TIMEOUT_S"] <= 10,
              True)

        # A build whose Route has no such field must not take the run down,
        # and must SAY so - the backstop is weaker and the user should know
        # which one is carrying them.
        del said[:]

        class NoTimeout(object):
            def Route(self):
                class Route(object):
                    __slots__ = ("X", "Y", "MaxRetry", "StopIfStuck",
                                 "IgnoreMobile", "UseResync", "DebugMessage")
                return Route()

            def Go(self, route):
                return True
        m["PathFinding"] = NoTimeout()
        m["_timeout_warned"][0] = False
        check("a Route without it still walks", m["pathfind_to"](1010, 1010),
              True)
        check("and says so once",
              len([t for t in said if "no usable Timeout" in t]), 1)
        m["pathfind_to"](1011, 1011)
        check("but only once",
              len([t for t in said if "no usable Timeout" in t]), 1)

        # And a pathfinder that throws is an ordinary "did not get there".
        class Throws(object):
            def Route(self):
                class Route(object):
                    pass
                return Route()

            def Go(self, route):
                raise RuntimeError("bad destination")
        m["PathFinding"] = Throws()
        check("a throwing pathfinder does not end the run",
              m["pathfind_to"](1010, 1010), False)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["Player"].Position = saved_pos
        m["_timeout_warned"][0] = False
        m["reset_pathfinder"]()


def test_a_creature_on_a_house_is_left_alone(m):
    """"Automatically ignore animals within housing boundaries."

    Statics.CheckDeedHouse answers it out of the multis the client has
    already loaded - no house signs to find and no bounding box to build,
    and it covers the whole plot, which is what the steps and the porch are.
    """
    saved = {k: m[k] for k in ("Statics", "debug", "log", "Player")}
    try:
        m["debug"] = lambda *a, **k: None
        m["log"] = lambda *a, **k: None

        class Me(object):
            Serial = 0x0001A2B3
            Map = 0
            Position = Point3(1000, 1000, 0)
        m["Player"] = Me()

        statics = StubStatics(houses={(1005, 1000), (1006, 1000)})
        m["Statics"] = statics
        m["forget_houses"]()

        inside = Mob(0x9001, "a white wolf", body=0x0025)
        inside.Position = Point3(1005, 1000, 0)
        check("on the plot, it is left alone", m["on_a_house"](inside), True)
        check("and the client was asked about ITS tile",
              statics.house_asks[-1], (1005, 1000))

        outside = Mob(0x9002, "a white wolf", body=0x0025)
        outside.Position = Point3(1020, 1000, 0)
        check("off the plot, it is fair game", m["on_a_house"](outside),
              False)

        # SHARED GROUND. Landing on a roof or a porch is how the reports
        # started, and by default that must not excuse the animal.
        Me.Position = Point3(1006, 1000, 0)
        check("on the house ourselves, it is still left alone",
              m["on_a_house"](inside), True)
        shared = m["HOUSE_SKIP_SHARED"]
        try:
            m["HOUSE_SKIP_SHARED"] = False
            check("unless taming indoors is allowed",
                  m["on_a_house"](inside), False)
            Me.Position = Point3(1000, 1000, 0)
            check("and then only while we are outside it",
                  m["on_a_house"](inside), True)
        finally:
            m["HOUSE_SKIP_SHARED"] = shared

        # A BUILD THAT CANNOT ANSWER REFUSES NOTHING. None is not False:
        # treating "I could not ask" as "it is a house" would empty the
        # whole map of animals on a client without the call.
        m["Statics"] = NoHouseStatics()
        m["forget_houses"]()
        check("no CheckDeedHouse means no answer",
              m["tile_is_house"](1005, 1000), None)
        check("and nothing is refused", m["on_a_house"](inside), False)

        m["Statics"] = StubStatics(houses={(1005, 1000)}, broken=True)
        m["forget_houses"]()
        check("a lookup that throws also refuses nothing",
              m["on_a_house"](inside), False)

        off = m["HOUSE_SKIP_ENABLED"]
        try:
            m["HOUSE_SKIP_ENABLED"] = False
            m["Statics"] = StubStatics(houses={(1005, 1000)})
            m["forget_houses"]()
            check("off by config", m["on_a_house"](inside), False)
        finally:
            m["HOUSE_SKIP_ENABLED"] = off
            m["forget_houses"]()
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_houses"]()


class QuietJournal(object):
    def Clear(self, *a):
        pass

    def GetJournalEntry(self, mark):
        return []


class NoCursor(object):
    """A server that never sends the targeting cursor."""

    def ClearQueue(self):
        pass

    def HasTarget(self):
        return False

    def Cancel(self):
        pass

    def WaitForTarget(self, delay, noshow):
        return False


class HouseScan(object):
    """A Mobiles that hands back a fixed pool to every filter."""

    def __init__(self, pool):
        self.pool = pool

    def Filter(self):
        class Bodies(list):
            Add = list.append

        class F(object):
            Enabled = False
            RangeMax = 0
            CheckIgnoreObject = False
            IgnorePets = False

            def __init__(self):
                self.Bodies = Bodies()
                self.Serials = Bodies()
        return F()

    def ApplyFilter(self, f):
        return list(self.pool)

    def WaitForProps(self, mob, delay):
        pass

    def WaitForStats(self, serial, delay):
        pass

    def GetPropStringList(self, mob):
        return []

    def FindBySerial(self, serial):
        for mob in self.pool:
            if mob.Serial == serial:
                return mob
        return None


def test_the_house_check_runs_everywhere_it_has_to(m):
    """Three places, for three different reasons: the scan so nothing is
    ever walked at, the tamer because one can wander indoors after it was
    picked, and the kill scan because a monster behind walls cannot reach
    us either and chasing it costs the whole spot.

    THESE ARE RUN, NOT GREPPED FOR. The first version of this test looked
    for "on_a_house(" in each function's source, and a mutation that wrote
    `if False and on_a_house(mob)` sailed past all three of them.
    """
    saved = {k: m[k] for k in ("Mobiles", "Statics", "Misc", "debug", "log",
                               "Player", "_body_owners", "hostile_verdict",
                               "nearby_players", "take_ignore", "poll_skip",
                               "calm_before_taming", "can_see")}
    try:
        m["debug"] = lambda *a, **k: None
        m["log"] = lambda *a, **k: None
        m["nearby_players"] = lambda *a, **k: []
        m["take_ignore"] = lambda: False
        m["poll_skip"] = lambda: False
        m["calm_before_taming"] = lambda *a, **k: True
        m["can_see"] = lambda serial: True
        misc = StubMisc()
        m["Misc"] = misc

        class Me(object):
            Serial = 0x0001A2B3
            Map = 0
            Position = Point3(1000, 1000, 0)

            @staticmethod
            def DistanceTo(mob):
                return max(abs(Me.Position.X - mob.Position.X),
                           abs(Me.Position.Y - mob.Position.Y))
        m["Player"] = Me()
        m["Statics"] = StubStatics(houses={(1005, 1000)})
        m["forget_houses"]()
        m["forget_never_attempted"]()

        body = 0x0025
        m["_body_owners"] = {body: ["white wolf"]}
        indoors = Mob(0xA001, "a white wolf", body=body)
        indoors.Position = Point3(1005, 1000, 0)
        outdoors = Mob(0xA002, "a white wolf", body=body)
        outdoors.Position = Point3(1002, 1000, 0)
        m["Mobiles"] = HouseScan([indoors, outdoors])

        # 1. THE SCAN never offers it, and writes it off with Razor's list
        #    so the rest of the lap does not keep re-finding it.
        offered = [x.Serial for x in m["scan_candidates"](20)]
        check("the scan drops the one on the plot", offered, [0xA002])
        check("and tells Razor to ignore it", 0xA001 in misc.ignored, True)

        # 2. THE TAMER refuses one that walked indoors after it was picked.
        #    It returns before any walking, so no walk stubs are needed.
        check("the tamer refuses it", m["tame"](0xA001, "a white wolf"),
              "unreachable")
        check("and the one outside is not refused for that reason",
              m["on_a_house"](outdoors), False)

        # 3. THE KILL SCAN leaves it behind the walls.
        m["hostile_verdict"] = lambda mob: ("a red savage", 100)
        hunted = [row[0].Serial for row in m["hostiles_near"](20)]
        check("the kill scan drops it too", hunted, [0xA002])
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_houses"]()
        m["forget_never_attempted"]()
        m["prime_ignore_listener"]()


def test_a_sidestep_never_lands_on_a_porch(m):
    """The line-of-sight recovery walks to a tile beside the obstacle. Left
    to itself it will happily pick a porch, which is how the character ends
    up on the steps - the thing all of this exists to stop."""
    saved = {k: m[k] for k in ("Statics", "debug", "log", "Player",
                               "Mobiles", "sight_candidates", "pathfind_to",
                               "can_see", "too_hurt")}
    try:
        m["debug"] = lambda *a, **k: None
        m["log"] = lambda *a, **k: None
        m["too_hurt"] = lambda: False
        m["can_see"] = lambda serial: True

        class Me(object):
            Serial = 0x0001A2B3
            Map = 0
            Position = Point3(1000, 1000, 0)
        m["Player"] = Me()
        m["Statics"] = StubStatics(houses={(1010, 1000)})
        m["forget_houses"]()

        beast = Mob(0xB001, "a red savage", body=0x0190)
        beast.Position = Point3(1004, 1000, 0)
        m["Mobiles"] = HouseScan([beast])

        porch = (1011, 1001)       # one tile off the plot - inside the cordon
        clear = (1002, 1004)       # well away from it
        m["sight_candidates"] = lambda mob: [porch, clear]

        walked = []

        def walk(x, y):
            walked.append((x, y))
            Me.Position = Point3(x, y, 0)
            return True
        m["pathfind_to"] = walk

        m["reposition_for_sight"](0xB001, "a red savage")
        check("the porch was never walked at", porch in walked, False)
        check("the clear tile was", clear in walked, True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_houses"]()


def test_sight_is_only_judged_from_close_up(m):
    """At fifteen tiles "no line" is just as likely to be a hill the walk
    would go round, and refusing those would throw away good animals. The
    gate has to be the DISTANCE, not just the presence of the check - a
    mutation that widened it to the whole screen passed the source-grep
    version of this test."""
    saved = {k: m[k] for k in ("Mobiles", "Statics", "Misc", "debug", "log",
                               "Player", "take_ignore", "poll_skip",
                               "calm_before_taming", "can_see", "approach",
                               "Journal", "Target")}
    try:
        m["debug"] = lambda *a, **k: None
        m["log"] = lambda *a, **k: None
        m["take_ignore"] = lambda: False
        m["poll_skip"] = lambda: False
        m["calm_before_taming"] = lambda *a, **k: True
        m["Misc"] = StubMisc()
        m["Statics"] = StubStatics()
        m["forget_houses"]()

        gap = {"tiles": 2}

        class Me(object):
            Serial = 0x0001A2B3
            Map = 0
            Position = Point3(1000, 1000, 0)

            @staticmethod
            def DistanceTo(mob):
                return gap["tiles"]

            @staticmethod
            def UseSkill(name):
                pass

            @staticmethod
            def Run(direction, force=True):
                return False
        m["Player"] = Me()
        m["Journal"] = QuietJournal()
        m["Target"] = NoCursor()

        beast = Mob(0xC001, "a white wolf", body=0x0025)
        beast.Position = Point3(1002, 1000, 0)
        m["Mobiles"] = HouseScan([beast])

        looks = {"n": 0}

        def blind(serial):
            looks["n"] += 1
            return False
        m["can_see"] = blind

        # The gate needs TAME_SIGHT_TRIES looks, so the first lap falls
        # through to the walk. Stubbed, because what is under test is the
        # eyes, not the feet.
        m["approach"] = lambda *a, **k: True

        # CLOSE and out of sight: written off, but not on the first look.
        check("walled in at two tiles is written off",
              m["tame"](0xC001, "a white wolf"), "unreachable")
        check("after TAME_SIGHT_TRIES looks, not one",
              looks["n"], m["TAME_SIGHT_TRIES"])

        # FAR and out of sight: the walk gets its chance. approach() is
        # stubbed to fail so the tame ends at once either way - what is
        # under test is that the SIGHT gate did not end it.
        looks["n"] = 0
        gap["tiles"] = 20
        m["approach"] = lambda *a, **k: False
        verdict = m["tame"](0xC001, "a white wolf")
        check("at twenty tiles the eyes are not consulted", looks["n"], 0)
        check("and it is the walk that decides",
              verdict in ("unreachable", "stuck"), True)

        # A CLIENT THAT CANNOT ANSWER must refuse nothing. None is not
        # False, and treating it as False would empty the map on a build
        # whose filter carries neither spelling of the line-of-sight flag.
        looks["n"] = 0
        gap["tiles"] = 2
        def cannot_say(serial):
            looks["n"] += 1
            return None
        m["can_see"] = cannot_say

        # It has to leave the loop somehow, so the creature vanishes after
        # one pass - "lost", which is nobody's fault and not a write-off.
        passes = {"n": 0}

        class Vanishing(HouseScan):
            def FindBySerial(self, serial):
                passes["n"] += 1
                return beast if passes["n"] <= 1 else None
        m["Mobiles"] = Vanishing([beast])
        m["approach"] = lambda *a, **k: True
        m["Journal"] = QuietJournal()
        m["Target"] = NoCursor()
        check("an unanswerable client writes nothing off",
              m["tame"](0xC001, "a white wolf"), "lost")
        check("and it did ask", looks["n"] >= 1, True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_houses"]()
        m["prime_ignore_listener"]()


def test_the_house_cache_is_dropped_with_the_spot(m):
    """A rune judged against the last neighbourhood's houses would refuse
    animals standing on open ground."""
    src = open(SCRIPT, encoding="utf-8").read()
    spot = src[src.index("def work_spot(rune_name"):]
    spot = spot[:spot.index("\n\ndef ")]
    check("a new spot forgets the old houses", "forget_houses()" in spot,
          True)


def test_the_walk_keeps_two_tiles_off_a_plot(m):
    """"It should attempt to navigate around the house at a two tile
    distance from the property."

    Razor's pathfinder picks its own route and takes no exclusions, so the
    only lever is WHERE IT AIMS - and that is the lever that matters, since
    steps and porches are walkable and a destination on the near side of a
    house is an invitation to stand on them.
    """
    saved = {k: m[k] for k in ("Statics", "debug", "log", "Player")}
    try:
        m["debug"] = lambda *a, **k: None
        m["log"] = lambda *a, **k: None

        class Me(object):
            Serial = 0x0001A2B3
            Map = 0
            Position = Point3(1000, 1000, 0)
        m["Player"] = Me()

        # One plot tile. The cordon is Chebyshev, so everything within 2 of
        # it is refused and the ring at 3 is the first clear ground.
        m["Statics"] = StubStatics(houses={(1010, 1000)})
        m["forget_houses"]()
        check("two tiles is the cordon", m["HOUSE_CLEARANCE"], 2)

        check("the plot tile itself is inside it",
              m["near_a_house"](1010, 1000), True)
        check("and so is one two tiles off",
              m["near_a_house"](1012, 1000), True)
        check("three tiles off is clear",
              m["near_a_house"](1013, 1000), False)

        # Aiming at the plot gets you aimed somewhere clear instead, and it
        # is the NEAREST clear tile to where we stand.
        spot = m["clear_walk_tile"](1010, 1000)
        check("the aim moves off the plot", m["near_a_house"](*spot), False)
        check("and it is the near side, not the far side",
              spot[0] < 1010, True)
        check("exactly outside the cordon",
              max(abs(spot[0] - 1010), abs(spot[1] - 1000)), 3)

        # Ground that was already clear is left exactly alone.
        check("clear ground is not second-guessed",
              m["clear_walk_tile"](1030, 1000), (1030, 1000))

        # A rune in the middle of a village: nothing clear within reach, so
        # walk where we meant to rather than refusing to walk at all.
        boxed = set()
        for x in range(960, 1061):
            for y in range(960, 1061):
                boxed.add((x, y))
        m["Statics"] = StubStatics(houses=boxed)
        m["forget_houses"]()
        check("boxed in, it aims where it meant to",
              m["clear_walk_tile"](1010, 1000), (1010, 1000))

        off = m["HOUSE_WALK_AROUND"]
        try:
            m["HOUSE_WALK_AROUND"] = False
            check("off by config",
                  m["clear_walk_tile"](1010, 1000), (1010, 1000))
            check("and the cordon with it",
                  m["near_a_house"](1010, 1000), False)
        finally:
            m["HOUSE_WALK_AROUND"] = off
            m["forget_houses"]()

        # The walk and the sight-recovery both have to use it, or the aim
        # is corrected in one place and not the other.
        src = open(SCRIPT, encoding="utf-8").read()
        walk = src[src.index("def approach(serial"):]
        walk = walk[:walk.index("\n\ndef ")]
        check("the walk aims through it", "clear_walk_tile(" in walk, True)

        lost = src[src.index("def walk_to_last_seen("):]
        lost = lost[:lost.index("\n\ndef ")]
        check("so does the walk to where it was last seen",
              "clear_walk_tile(" in lost, True)

        eyes = src[src.index("def reposition_for_sight("):]
        eyes = eyes[:eyes.index("\n\ndef ")]
        check("and a sidestep never lands on a porch",
              "near_a_house(" in eyes, True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_houses"]()


def test_the_client_is_asked_about_each_tile_once(m):
    """The cordon asks about 25 tiles per candidate and the ring search
    runs over dozens of candidates. Houses do not move, so without a cache
    the walk would spend more time asking than walking."""
    saved = {k: m[k] for k in ("Statics", "debug", "Player")}
    try:
        m["debug"] = lambda *a, **k: None

        class Me(object):
            Serial = 0x0001A2B3
            Map = 0
            Position = Point3(1000, 1000, 0)
        m["Player"] = Me()

        statics = StubStatics(houses={(1010, 1000)})
        m["Statics"] = statics
        m["forget_houses"]()

        m["near_a_house"](1010, 1000)
        first = len(statics.house_asks)
        m["near_a_house"](1010, 1000)
        check("the second look costs nothing",
              len(statics.house_asks), first)
        check("and every tile asked about was distinct",
              len(set(statics.house_asks)), len(statics.house_asks))

        # Leaving the spot has to drop it, or the next rune is judged
        # against the last neighbourhood's houses.
        m["forget_houses"]()
        m["near_a_house"](1010, 1000)
        check("a new spot asks again", len(statics.house_asks) > first, True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["forget_houses"]()


def test_something_it_cannot_see_from_close_up_is_dropped(m):
    """"It's only a guess of it being below the map, because it finds
    something it cannot see."

    So the client is asked the question itself rather than inferred from a
    Z coordinate. ONLY FROM CLOSE UP: at fifteen tiles "no line" is just as
    likely to be a hill the walk would go round, and refusing those would
    throw away perfectly good animals.
    """
    src = open(SCRIPT, encoding="utf-8").read()
    tamer = src[src.index("def tame(serial, label"):]
    tamer = tamer[:tamer.index("\n\ndef ")]

    check("close means a few tiles, not the whole screen",
          0 < m["TAME_SIGHT_RANGE"] <= 6, True)
    check("and one answer is not enough", m["TAME_SIGHT_TRIES"] >= 2, True)

    # The run of no-line answers has to be broken by a good one, or a
    # creature that steps in and out of cover is written off on the tally
    # of two separate moments rather than on being genuinely walled in.
    gate = tamer[tamer.index("TAME_SIGHT_ENABLED"):]
    gate = gate[:gate.index("attempts += 1")]
    check("a clear line resets the count", "blind[0] = 0" in gate, True)
    check("and it is written off, not retried for ever",
          'return "unreachable"' in gate, True)


def test_every_long_loop_hears_the_words(m):
    """"If I say skip or ignore at any time, it triggers and moves on, no
    matter what."

    The words are read BETWEEN calls, so every loop that does not poll is a
    window in which neither of them exists. There were a lot of those
    windows: a fight, a tame being watched, waiting on mana, waiting on the
    targeting cursor, walking to a map point. This walks the source and
    insists each one listens, because a loop added later that forgets to is
    exactly how the complaint comes back.
    """
    src = open(SCRIPT, encoding="utf-8").read()

    def body(name):
        start = src.index("def %s(" % name)
        rest = src[start:]
        cut = rest.index("\n\ndef ")
        return rest[:cut]

    import ast
    tree = ast.parse(src)
    funcs = {n.name: n for n in ast.walk(tree)
             if isinstance(n, ast.FunctionDef)}

    def dead_test(test):
        """`if False:` or `if False and ...:` - nothing else.

        Matching "False" anywhere in the dumped tree is too greedy: it
        hits an ordinary argument like WaitForTarget(ms, False) and the
        deliberate `can_see(serial) is False`.
        """
        if isinstance(test, ast.Constant) and test.value is False:
            return True
        if isinstance(test, ast.BoolOp):
            return any(isinstance(v, ast.Constant) and v.value is False
                       for v in test.values)
        return False

    listens = ("hear_commands", "listening_pause", "poll_ignore",
               "poll_skip", "take_ignore", "take_skip", "poll_command",
               "take_command", "kite_pause", "sleep_ms")
    for name in ("approach", "tame", "work_spot", "kill", "watch_attempt",
                 "peacemake", "kite_pause", "wait_for_cursor", "close_in",
                 "wait_for_mana", "get_in_range", "walk_to_point",
                 "sleep_ms", "escape_and_recover",
                 # Added 2026-11-02 after a sweep of EVERY loop found these
                 # still deaf - between them they can hold the script for
                 # most of a minute.
                 "calm_before_taming", "add_to_deed", "reposition_for_sight",
                 "scan_deeds", "full_deeds_in_pack", "sweep_strays",
                 "one_lap", "ar_enter_folder", "collect_runes", "find_rune",
                 "emergency_escape"):
        fn = funcs[name]
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)
                 and getattr(n.func, "id", None) in listens]
        check("%s listens" % name, bool(calls), True)

        # AND THE CALL IS LIVE. Looking for the name in the source is not
        # enough: `if False and hear_commands()` reads exactly the same,
        # and four mutations walked straight through the first version of
        # this test. A constant-False test is dead code in a function
        # whose whole job here is to react to something.
        dead = [n for n in ast.walk(fn)
                if isinstance(n, ast.If) and dead_test(n.test)]
        check("%s has no dead guard" % name, len(dead), 0)

    # Recovery is the deliberate exception: it hears, and carries on. The
    # call has to be a bare statement, never the test of an `if` that
    # returns out of staying alive.
    flee = funcs["escape_and_recover"]
    bare = [n for n in ast.walk(flee) if isinstance(n, ast.Expr)
            and isinstance(n.value, ast.Call)
            and getattr(n.value.func, "id", None) == "hear_commands"]
    check("recovery hears the word", len(bare), 1)
    guarded = [n for n in ast.walk(flee) if isinstance(n, ast.If)
               and "hear_commands" in ast.dump(n.test)]
    check("but does not break out of staying alive", guarded, [])


def test_no_loop_anywhere_is_deaf(m):
    """The named list above is how the holes survived three rounds of this.

    Every version of this test so far has checked a hand-written list of
    functions, and every round the report came back the same - "I said skip
    and nothing happened" - because the loop that was deaf was one nobody
    had thought to name. So this one walks EVERY loop in the file and makes
    the exceptions name themselves.

    A loop is in scope if it calls something that costs real time. The
    allowlist is short on purpose: each entry is a loop whose whole worst
    case is well under a second, where a poll would be journal churn for no
    gain. Anything that can hold the script longer than that has to listen.
    """
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)

    listens = set(["hear_commands", "listening_pause", "poll_ignore",
                   "poll_skip", "take_ignore", "take_skip", "poll_command",
                   "take_command", "kite_pause", "sleep_ms"])
    costly = set([
        "Pause", "WaitForProps", "WaitForGump", "WaitForTarget",
        "WaitForStats", "WaitForContents", "Go", "pathfind_to", "step_toward",
        "approach", "move", "UseSkill", "UseItem", "cast_at", "kill",
        "defend", "recall_to", "close_in", "walk_to_point", "add_to_deed",
        "peacemake", "calm_before_taming", "item_text", "mobile_tooltip",
        "scan_deeds", "identify", "clear_hostiles", "tame", "deed_attempt",
        "reposition_for_sight", "sweep_strays", "escape_and_recover",
        "emergency_escape",
    ])

    # (function, what the loop does, why it may stay deaf)
    ALLOWED = {
        ("step_away_from", "two tries each way, 100ms apart - 600ms at the "
                           "very worst, and it is a kiting primitive called "
                           "from loops that do listen"),
        ("kill", "the two-step close-up inside a fight whose own loop "
                 "listens: 2 x MOVE_PAUSE"),
        ("ar_enter_folder", "the button scan inside the page walk - it "
                            "returns on the match, and the page loop around "
                            "it listens"),
    }

    funcs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]

    def owner(node):
        best = None
        for f in funcs:
            if f.lineno <= node.lineno <= (f.end_lineno or f.lineno):
                if best is None or f.lineno > best.lineno:
                    best = f
        return best.name if best else "<module>"

    def called(node):
        out = set()
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                f = n.func
                if isinstance(f, ast.Name):
                    out.add(f.id)
                elif isinstance(f, ast.Attribute):
                    out.add(f.attr)
        return out

    deaf = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.While, ast.For)):
            continue
        names = called(node)
        if names & listens or not (names & costly):
            continue
        deaf.add(owner(node))

    allowed = set(name for name, _why in ALLOWED)
    check("no loop that costs time is deaf", sorted(deaf - allowed), [])

    # AND THE ALLOWLIST IS NOT A DUMPING GROUND. An entry that no longer
    # matches a deaf loop is either a loop someone fixed - in which case say
    # so by deleting the line - or a loop that was renamed, which means the
    # exemption is now covering something nobody has looked at.
    check("every exemption still describes a real loop",
          sorted(allowed - deaf), [])


def test_no_journal_clear_can_eat_a_word(m):
    """Journal.Clear() DELETES lines. It does not move a cursor past them.

    Every other way of missing a word is a delay - the poll comes round
    late, the walk leg finishes first - and the word is still sitting there
    when it does. This one is different: a word spoken in the window before
    a clear never existed, and nothing finds it afterwards. It is the only
    failure mode that matches "nothing happened at all", which is what was
    reported, twice.

    Three of the four clears in this file drained nothing, and the fourth
    drained "ignore" but not "skip".
    """
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)

    funcs = {n.name: n for n in ast.walk(tree)
             if isinstance(n, ast.FunctionDef)}

    def clears_in(node):
        return [n for n in ast.walk(node) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and n.func.attr == "Clear"
                and isinstance(n.func.value, ast.Name)
                and n.func.value.id == "Journal"]

    # ONE wipe in the whole file, and it is the wrapper's.
    everywhere = clears_in(tree)
    check("Journal.Clear() happens in exactly one place", len(everywhere), 1)
    check("and that place is clear_journal",
          len(clears_in(funcs["clear_journal"])), 1)

    # The drain comes FIRST. Called after, it reads an empty buffer.
    wrapper = funcs["clear_journal"]
    drain = [n.lineno for n in ast.walk(wrapper) if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "hear_commands"]
    check("the words are taken out before the wipe", bool(drain), True)
    check("and not after it", drain[0] < clears_in(wrapper)[0].lineno, True)

    # Behavioural, because the two checks above are satisfied by a wrapper
    # nobody calls: say the word, wipe the journal, and the flag survives.
    saved = {k: m[k] for k in ("Journal", "log", "Player")}
    try:
        m["log"] = lambda *a, **k: None
        me = m["Player"].Serial
        m["Journal"] = StubJournalLines([
            SpokenLine("skip", serial=me, stamp=2.0),
            SpokenLine("ignore", serial=me, stamp=3.0),
        ])
        m["prime_skip_listener"]()
        m["prime_ignore_listener"]()
        m["_skip"]["mark"] = 1.0
        m["_ignore_mark"][0] = 1.0

        # Nothing has polled yet - this is the window that was losing them.
        m["clear_journal"]()
        check("the journal really was wiped", m["Journal"].entries, [])
        check("but the skip survived it", m["take_skip"](), True)
        check("and so did the ignore", m["take_ignore"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["prime_skip_listener"]()
        m["prime_ignore_listener"]()


def test_calming_is_dropped_the_moment_a_word_is_said(m):
    """Calming is a courtesy, not the job.

    A mutation that deleted the poll at the top of this loop walked
    straight through the suite, because the function still contained a
    `listening_pause` further down and both the named-list test and the
    loop sweep were satisfied by it. Neither one asks the question that
    matters: does saying the word actually stop the work?
    """
    saved = {k: m[k] for k in ("peacemake", "should_peace", "Mobiles",
                               "Journal", "log", "listening_pause")}
    try:
        tried = []
        m["log"] = lambda *a, **k: None
        m["listening_pause"] = lambda ms: False
        m["should_peace"] = lambda mob, name=None: True
        m["peacemake"] = lambda serial, label: tried.append(serial) or "failed"
        mobs = StubMobiles()
        mobs.by_serial[0x99] = Mob(0x99, "a hind")
        m["Mobiles"] = mobs
        m["Journal"] = StubJournalLines([])
        m["prime_skip_listener"]()

        # Nothing said: it uses its attempts.
        m["calm_before_taming"](0x99, "a hind")
        check("with nothing said it tries", len(tried), m["PEACE_ATTEMPTS"])

        # Said: it does not play a note.
        del tried[:]
        me = m["Player"].Serial
        m["Journal"] = StubJournalLines([
            SpokenLine("skip", serial=me, stamp=9.0)])
        m["_skip"]["mark"] = 1.0
        m["calm_before_taming"](0x99, "a hind")
        check("told to move on it does not bother", tried, [])

        # AND IT DID NOT SPEND THE WORD. Hearing and acting are different
        # jobs - a calm that consumed the skip would leave the rune
        # un-left and the creature still being walked at.
        check("and the word is still there to spend", m["take_skip"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["prime_skip_listener"]()


def test_the_deed_loop_keeps_both_of_its_guards(m):
    """TWO LISTENERS, DELIBERATELY REDUNDANT. Do not "simplify" one away on
    the grounds that no test fails.

    `add_to_deed` is the one loop here that must NOT abandon its work - a
    pet that is not in its deed does not recall with you - so it hears
    without acting, in two places:

      * a bare `hear_commands()` at the top of each attempt, and
      * `listening_pause` instead of `Misc.Pause` between attempts.

    Each covers the other, which is why a mutation of either one alone
    survives the suite. So each is asserted as a unit here, and that is the
    only thing standing between them and somebody tidying one up.
    """
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)
    fn = [n for n in ast.walk(tree)
          if isinstance(n, ast.FunctionDef) and n.name == "add_to_deed"][0]
    loops = [n for n in ast.walk(fn) if isinstance(n, ast.For)]
    check("the retry loop is there", len(loops), 1)

    calls = [n for n in ast.walk(loops[0]) if isinstance(n, ast.Call)]
    bare = [n for n in ast.walk(loops[0]) if isinstance(n, ast.Expr)
            and isinstance(n.value, ast.Call)
            and getattr(n.value.func, "id", None) == "hear_commands"]
    check("guard 1: it hears at the top of each attempt", len(bare), 1)
    waits = [n for n in calls
             if getattr(n.func, "id", None) == "listening_pause"]
    check("guard 2: the pause between attempts listens", len(waits), 1)

    # And it never BREAKS on a word, which is the thing that would lose
    # the pet. Hearing is all it may do.
    acted = [n for n in ast.walk(loops[0]) if isinstance(n, ast.If)
             and "hear_commands" in ast.dump(n.test)]
    check("but it never gives up on the pet", acted, [])


def test_every_verdict_says_where_it_was(m):
    """Deleting the watch call from a giving-up line changes nothing any
    other test can see - which is how one of them survived.

    So the shape is pinned: a verdict that writes a creature off says
    where that creature was, in the statement immediately before it. That
    is the line the report asks for - "it's not registering the animal is
    unreachable" is answerable only by seeing WHICH animal, and WHERE.
    """
    import ast
    src = open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(src)
    funcs = {n.name: n for n in ast.walk(tree)
             if isinstance(n, ast.FunctionDef)}

    def blocks(node):
        """Every list of statements inside this node."""
        for n in ast.walk(node):
            for field in ("body", "orelse", "finalbody"):
                got = getattr(n, field, None)
                if isinstance(got, list) and got:
                    yield got

    def watches(stmt):
        return (isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Call)
                and getattr(stmt.value.func, "id", None) == "watch")

    missing = []
    for stmt_list in blocks(funcs["tame"]):
        for i, stmt in enumerate(stmt_list):
            if not isinstance(stmt, ast.Return):
                continue
            value = getattr(stmt.value, "value", None)
            if value not in ("unreachable", "stuck"):
                continue
            if i == 0 or not watches(stmt_list[i - 1]):
                missing.append((value, stmt.lineno))
    check("every write-off says where the creature was", missing, [])

    # And the creature it picks UP is announced too, or the window has
    # nothing in it until something goes wrong.
    #
    # PINNED TO THE LINE IT FOLLOWS, not merely "work_spot calls watch
    # somewhere". It calls it in several places, so a count survived
    # deleting exactly this one - which is the one that puts the creature
    # being worked on screen in the first place.
    found = None
    for stmt_list in blocks(funcs["work_spot"]):
        for i, stmt in enumerate(stmt_list):
            if (isinstance(stmt, ast.Expr)
                    and isinstance(stmt.value, ast.Call)
                    and getattr(stmt.value.func, "id", None) == "log"
                    and "Found %s at %d tiles." in ast.dump(stmt.value)):
                found = stmt_list[i + 1:i + 2]
    check("the found line is still there", found is not None, True)
    check("and the next thing it does is say where",
          bool(found) and watches(found[0]), True)


def test_the_watch_window_shows_what_it_has_hold_of(m):
    """"Maybe a small gump that opens up on the screen showing what it's
    detecting and what coordinates for X Y Z."

    Same line the journal gets, in a window that stays put. The journal
    scrolls, and the question being asked of it - which thing on screen is
    the script working right now - is about a state, not a history.
    """
    saved = {k: m[k] for k in ("Gumps", "Player", "log", "WATCH_GUMP",
                               "WATCH_ROWS")}
    try:
        class Spot(object):
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

        class Thing(object):
            def __init__(self, serial, x, y, z):
                self.Serial = serial
                self.Body = 0x0025
                self.Position = Spot(x, y, z)

        class At(object):
            Serial = 0x0001A2B3
            Position = Spot(4040, 548, 10)

        said = []
        m["Player"] = At
        m["log"] = lambda text, hue=0: said.append(text)
        gumps = StubGumps()
        m["Gumps"] = gumps
        m["WATCH_GUMP"] = True
        m["WATCH_ROWS"] = 3
        del m["_watch_rows"][:]
        m["_watch_last"][0] = ""

        m["watch"]("working a white wolf", Thing(0x000886C6, 4035, 543, 0))
        check("the window was sent", len(gumps.sent), 1)
        drawn = " | ".join(gumps.sent[-1][1])
        check("it says what it has hold of",
              "working a white wolf" in drawn, True)
        check("and the serial", "0x000886C6" in drawn, True)
        check("and the x,y,z", "at 4035,543,0" in drawn, True)
        check("the journal gets the same line",
              any("4035,543,0" in s for s in said), True)

        # THE SAME DETECTION TWICE DOES NOT REDRAW. Re-sending snaps the
        # window back to WATCH_X/WATCH_Y, which undoes dragging it
        # somewhere useful.
        m["watch"]("working a white wolf", Thing(0x000886C6, 4035, 543, 0))
        check("an unchanged window is not re-sent", len(gumps.sent), 1)

        # Newest first, and capped - it is a corner of the screen, not a log.
        m["watch"]("gave up - stuck", Thing(0x000886C6, 4035, 543, 0))
        check("a new detection does redraw", len(gumps.sent), 2)
        check("newest at the top",
              gumps.sent[-1][1][1].startswith("gave up - stuck"), True)
        for n in range(4):
            m["watch"]("row %d" % n)
        check("and it never grows past WATCH_ROWS",
              len(m["_watch_rows"]), 3)

        # Off by config: the journal line still happens, the window does not.
        before = len(gumps.sent)
        m["WATCH_GUMP"] = False
        del said[:]
        m["watch"]("quiet", Thing(0x000886C6, 4035, 543, 0))
        check("switched off, nothing is drawn", len(gumps.sent), before)
        # On content, not on a count: where() reads the land height, and on
        # a stub with no map that is one extra debug line. In game it is
        # not, but a test that counts log lines breaks on the next one
        # anybody adds, which is not what it is here to catch.
        check("but the journal still says it",
              any("quiet" in s for s in said), True)

        # A BUILD WITHOUT THE BUILDER MUST NOT END THE RUN. These calls sit
        # inside the walk, which is the last place in this file that can
        # afford to stop.
        m["WATCH_GUMP"] = True
        gumps.explode = True
        m["watch"]("after the gump API threw",
                   Thing(0x000886C6, 4035, 543, 0))
        check("a gump that throws is survivable",
              any("after the gump API threw" in s for s in said), True)
    finally:
        for k, v in saved.items():
            m[k] = v
        del m["_watch_rows"][:]
        m["_watch_last"][0] = ""


def test_a_creature_says_exactly_where_it_is(m):
    """"maybe we could include detection of the animal and the xyz
    coordinates for troubleshooting."

    The one question a log cannot answer afterwards is WHICH thing on screen
    the script had hold of - and a bearskin rug on the ground is the reason
    it matters: an item serial in a creature's place means something has
    gone wrong upstream of every guard in this file.
    """
    saved = {k: m[k] for k in ("Player", "Statics")}
    try:
        class Spot(object):
            def __init__(self, x, y, z):
                self.X, self.Y, self.Z = x, y, z

        class Thing(object):
            def __init__(self, serial, x, y, z, body=None, item=None):
                self.Serial = serial
                self.Position = Spot(x, y, z)
                if body is not None:
                    self.Body = body
                if item is not None:
                    self.ItemID = item

        class At(object):
            Serial = 0x0001A2B3
            Position = Spot(4040, 548, 10)

        m["Player"] = At

        line = m["where"](Thing(0x000886C6, 4035, 543, 0, body=0x0025))
        check("the serial is there", "0x000886C6" in line, True)
        check("the body is there", "body 0x0025" in line, True)
        check("its own x,y,z is there", "at 4035,543,0" in line, True)
        check("and ours", "me at 4040,548,10" in line, True)
        check("the flat distance Player.DistanceTo would give",
              "flat 5" in line, True)
        # The half DistanceTo does not measure - the one that cost a whole
        # round of chasing animals under the world.
        check("and the height gap, signed", "dZ -10" in line, True)

        # AN ITEM IS CALLED OUT. Razor serials above 0x40000000 are items:
        # a rug, a decoration, anything lying on the ground. Nothing in this
        # script should ever be walking at one, so if a serial like that
        # turns up in a creature's place the log has to say so rather than
        # print it as though it were a wolf.
        rug = m["where"](Thing(0x423B2905, 4203, 677, 7, item=0x1E57))
        check("an item serial is flagged as one",
              "AN ITEM, NOT A CREATURE" in rug, True)
        check("and a creature's is not",
              "AN ITEM, NOT A CREATURE" in line, False)
        # AND IT COMES FIRST, right after the serial. At the end of the
        # line it is the first thing the watch window crops, and it is the
        # most important thing on the line.
        check("the warning is not at the mercy of the crop",
              rug.index("AN ITEM") < rug.index("at 4203"), True)

        # It is a diagnostic. It may never be the thing that ends the run.
        class Broken(object):
            Serial = 0x1234

            @property
            def Position(self):
                raise RuntimeError("no position")

        check("an unreadable position does not raise",
              "0x1234" in m["where"](Broken()), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_hearing_a_word_does_not_spend_it(m):
    """Hearing and acting are different jobs. A deep loop hears the word,
    stops what it is doing and hands back; the one place that knows what
    "the current creature" and "this rune" mean is the one that spends it.

    A fight that consumed "ignore" would spend it on the monster and leave
    the animal you meant still being walked at.
    """
    saved = {k: m[k] for k in ("Journal", "log", "Misc")}
    try:
        m["log"] = lambda *a, **k: None
        m["Misc"] = StubMisc()
        me = m["Player"].Serial
        journal = SpeechJournal()
        m["Journal"] = journal
        m["prime_ignore_listener"]()
        m["prime_skip_listener"]()

        check("nothing said yet", m["hear_commands"](), False)

        journal.say("ignore", serial=me)
        check("heard", m["hear_commands"](), True)
        check("and heard again - hearing does not spend it",
              m["hear_commands"](), True)
        check("the one that acts spends it", m["take_ignore"](), True)
        check("and then it is gone", m["hear_commands"](), False)

        # The same for skip, and the two do not eat each other's word.
        journal.say("skip", serial=me)
        check("skip is heard too", m["hear_commands"](), True)
        check("ignore did not take it", m["take_ignore"](), False)
        check("skip did", m["take_skip"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["prime_ignore_listener"]()
        m["prime_skip_listener"]()


def test_a_long_pause_stops_the_moment_a_word_is_said(m):
    """A sleep that runs to the end regardless is, from outside, exactly
    what being ignored looks like."""
    saved = {k: m[k] for k in ("Journal", "log", "Misc")}
    try:
        import time as clock
        m["log"] = lambda *a, **k: None
        me = m["Player"].Serial
        journal = SpeechJournal()
        m["Journal"] = journal
        m["prime_ignore_listener"]()
        m["prime_skip_listener"]()

        slept = {"ms": 0}

        class Clock(object):
            def SendMessage(self, *a):
                pass

            def Pause(self, ms):
                slept["ms"] += ms
                clock.sleep(min(ms, 5) / 1000.0)

            def IgnoreObject(self, serial):
                pass
        m["Misc"] = Clock()

        # Nothing said: it waits the whole time.
        check("a quiet pause runs its course",
              m["listening_pause"](60), False)
        check("and it did actually wait", slept["ms"] >= 60, True)

        # Said: it stops, and says so.
        slept["ms"] = 0
        journal.say("skip", serial=me)
        check("a word cuts it short", m["listening_pause"](5000), True)
        check("without waiting out the five seconds",
              slept["ms"] < 5000, True)

        # The word is still there for whoever acts on it.
        check("and the word survives the pause", m["take_skip"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["prime_ignore_listener"]()
        m["prime_skip_listener"]()


def test_a_crowd_is_answered_with_a_field_between_tames(m):
    """"More than one red savage came at me and it killed them one at a
    time."

    It did. defend() has thrown a Wildfire at a crowd since it was written,
    but defend() only runs while a tame is in progress. clear_hostiles is
    the path that runs BETWEEN tames - which is where a pack actually walks
    up on you - and it went straight to fighting them one at a time.
    """
    saved = {k: m[k] for k in ("hostiles_near", "kill", "clear_cursor",
                               "wildfire_the_crowd", "log", "take_ignore")}
    try:
        m["log"] = lambda *a, **k: None
        m["clear_cursor"] = lambda: True
        m["take_ignore"] = lambda: False

        pack = []
        for i in range(3):
            savage = Mob(0xD000 + i, "a red savage", body=0x0190)
            savage.Position = Point3(1001 + i, 1000, 0)
            pack.append(savage)

        fired = {"at": None, "size": 0}

        def wildfire(crowd, quarry=None):
            fired["at"] = crowd[0].Serial
            fired["size"] = len(crowd)
            return True
        m["wildfire_the_crowd"] = wildfire

        killed = []

        def slay(serial, label, hits):
            killed.append(serial)
            return "dead"
        m["kill"] = slay

        m["hostiles_near"] = lambda r, x=None: [
            (mob, "a red savage", 100) for mob in pack]
        m["clear_hostiles"]()
        check("the crowd got the field", fired["size"], 3)
        check("aimed at the nearest of them", fired["at"], 0xD000)
        check("and the fight still happened afterwards", killed, [0xD000])

        # ONE enemy is not a crowd. A field costs 50 mana and a cooldown,
        # and spending it on a single wolf is how you have none when the
        # pack arrives.
        fired["at"] = None
        del killed[:]
        m["hostiles_near"] = lambda r, x=None: [(pack[0], "a red savage", 100)]
        m["clear_hostiles"]()
        check("one enemy gets no field", fired["at"], None)
        check("just the fight", killed, [0xD000])

        check("two is the threshold", m["WILDFIRE_MIN_ENEMIES"], 2)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_fight_called_off_spends_the_ignore_on_the_monster(m):
    """"ignore" said mid-fight was about the thing fighting you. Leaving it
    pending would spend it on whatever animal the next scan turned up -
    writing off the wrong creature, which is the bug the word exists to
    avoid."""
    saved = {k: m[k] for k in ("hostiles_near", "kill", "clear_cursor",
                               "wildfire_the_crowd", "log", "take_ignore")}
    try:
        m["log"] = lambda *a, **k: None
        m["clear_cursor"] = lambda: True
        m["wildfire_the_crowd"] = lambda crowd, quarry=None: False

        savage = Mob(0xD100, "a red savage", body=0x0190)
        savage.Position = Point3(1001, 1000, 0)
        m["hostiles_near"] = lambda r, x=None: [(savage, "a red savage", 100)]

        spent = {"n": 0}

        def consume():
            spent["n"] += 1
            return True
        m["take_ignore"] = consume

        m["kill"] = lambda s, l, h: "interrupted"
        check("an interrupted fight spends it",
              m["clear_hostiles"](), "interrupted")
        check("exactly once", spent["n"], 1)

        # A fight that ended normally must NOT eat a word said for the
        # animal being worked.
        spent["n"] = 0
        m["kill"] = lambda s, l, h: "dead"
        check("an ordinary kill", m["clear_hostiles"](), "dead")
        check("leaves the word alone", spent["n"], 0)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_fight_stops_dead_when_it_hears_a_word(m):
    """Run, not grepped for. The source version of this check passed with
    the call wrapped in `if False and ...`, and it passed again with the
    line that lets go of the monster deleted - at which point the very next
    scan walks straight back into the fight you just called off.
    """
    saved = {k: m[k] for k in ("Misc", "log", "debug", "hear_commands",
                               "pick_spell", "Mobiles", "too_hurt")}
    try:
        m["log"] = lambda *a, **k: None
        m["debug"] = lambda *a, **k: None
        m["pick_spell"] = lambda hits: ("Magic Arrow", 4)
        # If the word is NOT obeyed the fight runs on to this and answers
        # "escape" instead, so the two outcomes cannot be confused.
        m["too_hurt"] = lambda: True
        misc = StubMisc()
        m["Misc"] = misc

        savage = Mob(0xE001, "a red savage", body=0x0190)
        savage.Position = Point3(1001, 1000, 0)
        m["Mobiles"] = HouseScan([savage])

        m["hear_commands"] = lambda: True
        check("the fight is called off at once",
              m["kill"](0xE001, "a red savage", 100), "interrupted")
        check("and the monster is let go of, so the next scan skips it",
              0xE001 in misc.ignored, True)

        # Nothing said: the fight is not called off for this reason.
        misc.ignored = []
        m["hear_commands"] = lambda: False
        check("a quiet fight is not interrupted",
              m["kill"](0xE001, "a red savage", 100) != "interrupted", True)
    finally:
        for k, v in saved.items():
            m[k] = v


def main():
    m = load_script()
    m["build_species"]()
    m["build_hostiles"]()

    # EVERY TEST STARTS FROM THE REAL MODULE.
    #
    # Tests swap script functions for stubs - approach, clear_cursor,
    # calm_before_taming - and a test that returns early, or simply forgets,
    # leaves its stub in place for everything that runs after it. Three did.
    # The result is the worst kind of failure: later tests quietly exercise
    # a lambda instead of the code, and pass. One of them was still "passing"
    # against `lambda *a, **k: True`.
    #
    # Functions and scalar config are restored. The shared dicts and sets
    # (_active, _species, _body_owners) are deliberate state the harness
    # builds once, so they are left alone.
    import types
    pristine = {k: v for k, v in m.items()
                if isinstance(v, (types.FunctionType, int, float, str, bool))}

    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        m.update(pristine)
        # _feet is a dict, so `pristine` leaves it alone - and a test that
        # left the character standing still would otherwise hand the next one
        # a walk that is already 30 seconds overdue.
        m["reset_feet"]()
        m["reset_pathfinder"]()
        try:
            fn(m)
        except Exception as err:
            FAILURES.append("%s raised %r" % (name, err))
    if FAILURES:
        print("FAILED (%d):" % len(FAILURES))
        for f in FAILURES:
            print("  " + f)
        return 1
    print("OK - %d tests" % len(tests))
    return 0


if __name__ == "__main__":
    sys.exit(main())
