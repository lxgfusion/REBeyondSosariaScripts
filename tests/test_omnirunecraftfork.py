"""
Offline tests for OmniRuneCraftFork.py's safe-press guard.
==========================================================

    python tests/test_omnirunecraftfork.py

WHY ONLY THIS PART. The fork is an 11,000-line third-party script and almost
all of it is upstream's, tested by them. What is tested here is the one piece
that is ours AND can take the player off the shard when it is wrong:

    sending a button id to a window that does not have it DISCONNECTS the
    client.

That happened twice on 2026-11-07. The first time the perk withdrawal
resolved a row by name, matched something that was not the codex, and pressed
a button the window did not have. So the fork now sends nothing without first
reading the live layout and finding the button in it, and this file is what
holds that rule in place.

HOW IT LOADS. The fork cannot be exec'd whole -- it needs the entire
RazorEnhanced API and runs a setup gump on import. The four functions under
test are lifted out of it by name with `ast` and exec'd on their own against
stubs. That keeps the test honest (it is the shipped source, not a copy) and
makes it immune to everything else in the file changing.
"""

import ast
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = r"E:\uoclients\RazorEnhanced\Scripts\OmniRuneCraftFork.py"

WANTED = ("gump_button_ids", "gump_textentry_ids", "perk_press",
          "perk_wait_for",
          # 2026-11-09: the apply progress screen. See section 5.
          "_apply_progress_where", "apply_progress_clock",
          "apply_progress_projection", "apply_progress_lines",
          "_draw_apply_progress", "_apply_progress_redraw",
          "apply_progress_begin", "apply_progress_stat",
          "apply_progress_pass", "apply_progress_event",
          "apply_progress_end")

FAILURES = []


def check(label, got, want):
    ok = got == want
    if not ok:
        FAILURES.append(label)
    print("%-4s %-54s got=%-24r want=%r"
          % ("ok" if ok else "FAIL", label, got, want))


# --- the stub gump ----------------------------------------------------------

LOGGED = []


class StubGumps(object):
    """One window at a time, with a layout we control.

    `layout` is the raw string RazorEnhanced returns. The real thing is a
    run of {...} pieces; these are the shapes the guard has to read.
    """

    def __init__(self):
        self.open_ids = set()
        self.layouts = {}
        self.sent = []
        self.raise_on_layout = False
        # the drawing side (2026-11-09)
        self.pending = []
        self.drawn = []
        self.closed = []
        self.box = None
        self.movable = None
        self.gump_data = None

    def HasGump(self, gump_id):
        return gump_id in self.open_ids

    def GetGumpRawLayout(self, gump_id):
        if self.raise_on_layout:
            raise Exception("no layout for you")
        return self.layouts.get(gump_id)

    def SendAction(self, gump_id, button):
        self.sent.append((gump_id, button, None, None))

    def SendAdvancedAction(self, gump_id, button, switches, text_ids, texts):
        self.sent.append((gump_id, button, list(text_ids), list(texts)))


    # --- the drawing side, for the progress screen (2026-11-09) ------------
    #
    # The press guard only ever READS gumps. The progress screen builds and
    # sends one, so these are the other half of the API, recording what was
    # drawn instead of pretending to draw it.

    def CreateGump(self, movable=True):
        self.movable = movable
        return StubGumpDef()

    def AddPage(self, gd, page):
        pass

    def AddBackground(self, gd, x, y, width, height, art):
        self.box = (width, height, art)

    def AddAlphaRegion(self, gd, x, y, width, height):
        pass

    def AddLabel(self, gd, x, y, hue, text):
        self.pending.append((x, y, hue, text))

    def SendGump(self, gump_id, serial, x, y, definition, strings):
        # (text, hue), THE SAME ORDER apply_progress_lines() returns, so a
        # check can be written against either without reversing in its head.
        self.drawn.append({"id": gump_id, "x": x, "y": y,
                           "rows": [(text, hue) for _x, _y, hue, text
                                    in self.pending]})
        self.pending = []

    def CloseGump(self, gump_id):
        self.closed.append(gump_id)

    def GetGumpData(self, gump_id):
        # An Exception INSTANCE means "this build raises", which is one of the
        # three ways _apply_progress_where() has to fall back.
        if isinstance(self.gump_data, Exception):
            raise self.gump_data
        return self.gump_data


class StubGumpDef(object):
    """What CreateGump() hands back. Only the two attributes SendGump reads."""
    gumpDefinition = "definition"
    gumpStrings = ["strings"]


class StubPlayer(object):
    Serial = 0x41414141


class StubClock(object):
    """A clock that only moves when the test moves it.

    THE THROTTLE AND THE ELAPSED FIGURE BOTH READ time.time(), so a real clock
    would make this section's results depend on how fast the machine runs it.
    Advancing a fake one is also the only way to test the redraw ceiling
    without sleeping through it."""

    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now


GUMPS = StubGumps()
PAUSES = []
PLAYER = StubPlayer()
CLOCK = StubClock()


def load():
    """Lift the four functions out of the shipped file and give them stubs."""
    with io.open(SCRIPT, encoding="utf-8") as handle:
        source = handle.read()
    tree = ast.parse(source)
    wanted = [n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name in WANTED]
    missing = set(WANTED) - set(n.name for n in wanted)
    if missing:
        print("MISSING from the fork: %s" % ", ".join(sorted(missing)))
        sys.exit(1)

    env = {
        "re": re,
        "Gumps": GUMPS,
        "log": lambda msg, hue=68: LOGGED.append(msg),
        "safe_pause": lambda ms: PAUSES.append(ms),
        "PERK_SETTLE_MS": 700,
        # Button 0 is the gump protocol's cancel, not a drawn button,
        # so perk_press exempts it from the layout check.
        "PERK_CANCEL_BUTTON": 0,
        "PERK_CODEX_GUMP_ID": 0xB2F21F1A,
        "PERK_CODEX_FORBIDDEN": {1: "Add", 2: "Fill from backpack",
                                 3: "Purge"},
        # The real one answers 0 for "already up" and None on timeout. That
        # contract is the whole point of perk_wait_for, so the stub keeps it.
        "wait_for_gump_present":
            lambda gid, ms: 0 if GUMPS.HasGump(gid) else None,
        # --- the progress screen (2026-11-09) ---
        "time": CLOCK,
        "Player": PLAYER,
        # NOT the real label_px(): the glyph table it reads is a module
        # constant, not a function, so lifting it would mean teaching load()
        # to lift assignments too. Nothing here is a claim about pixel
        # widths -- what is checked is that the box is sized from the text at
        # all, which a flat per-character stub proves just as well.
        "label_px": lambda text: 6 * len(text or ""),
        "_apply_progress": None,
        "APPLY_PROGRESS_GUMP_ID": 0x52554E41,
        "APPLY_PROGRESS_GUMP_X": 40,
        "APPLY_PROGRESS_GUMP_Y": 40,
        "APPLY_PROGRESS_ROW_HEIGHT": 26,
        "APPLY_PROGRESS_MIN_WIDTH": 300,
        "APPLY_PROGRESS_SIDE_MARGIN": 20,
        "APPLY_PROGRESS_REDRAW_MS": 1200,
    }
    exec(compile(ast.Module(body=wanted, type_ignores=[]), SCRIPT, "exec"),
         env)
    return env


BUTTON_LAYOUT = ("{page 0}{gumppic 0 0 83}"
                 "{button 20 68 4005 4007 1 0 24}"
                 "{button 20 85 4005 4007 1 0 25}"
                 "{text 60 85 1158 3}")

ENTRY_LAYOUT = ("{page 0}"
                "{button 20 68 4005 4007 1 0 22}"
                "{textentry 60 600 100 20 1152 0 7}"
                "{textentry 60 620 100 20 1152 1 8}")




# ============================================================================
# SECTIONS 6-8 (2026-12-04) -- THE SPELLBOOK CELL, AND THE SENTINEL UNDER IT
#
# Per the user: "we need to add spell books to the list of things that can be
# crafted". That narrows the 2026-09-11 exclusion, which the source quotes
# twice and emphatically: "I never want this to randomly break those while
# trying to craft on a weapon" and "i never ever want those to craft on
# spellbooks. I refuse."
#
# WHAT THESE CHECKS ARE FOR. The change is narrow on purpose - one cell the
# player must deliberately click - and the harm the original instruction named
# is a book being hit WHILE CRAFTING ON A WEAPON. So most of what follows is
# about what still REFUSES a spellbook, not about what now accepts one.
#
# AND THE REAL DANGER WAS NOT THE CELL. Two fall-throughs answered
# "(SPELLBOOK,)" for an item the script could not read, and both were
# documented as the SAFE answer precisely because a spellbook was never a
# target. Adding the cell inverted that: an item whose tooltip never arrived
# would have become a rune target, and a failed application DESTROYS the
# target item. Hence UNKNOWN, and hence section 8.
#
# HOW THIS LOADS. These are classification and pool functions, not gump
# functions, so they need different stubs from load() above and the module
# CONSTANTS as well (RUNE_TARGETS, SLOT_CATALOG, the category names).
# load_slots() lifts both, for the same reason load() lifts four functions:
# the fork cannot be imported, so the shipped source is sliced, never copied.
# ============================================================================

SLOT_FUNCS = ("classify_item", "runes_for_categories", "runes_for_slot",
              "slot_categories", "item_categories", "item_is_spellbook",
              "find_slot_items", "partition_slot_items",
              "vote_winning_category", "slot_def_for_label")

# Needed by name, so a rename upstream is a loud failure rather than a quiet
# skip. SLOT_CATEGORIES is what makes the "cell's own categories" check mean
# something; UNIVERSAL is how the 22 are identified without listing them here.
SLOT_CONSTS = ("RUNE_TARGETS", "SLOT_CATALOG", "PAPERDOLL_LAYOUT",
               "SLOT_CATEGORIES", "PROPERTY_CATALOG", "UNIVERSAL",
               "SPELLBOOK", "UNKNOWN", "WEAPON", "SHIELD")


class StubItem(object):
    """A backpack item. `props` is what GetPropStringList would return.

    `unreadable` makes BOTH property calls raise, which is the case
    item_categories' except branch exists for -- not an empty list, which is a
    different thing (the item answered, with nothing to say)."""

    def __init__(self, serial, layer, props=None, name=""):
        self.Serial = serial
        self.Layer = layer
        self.Name = name
        self.props = list(props or [])
        self.unreadable = False


class StubItems(object):
    def __init__(self):
        self.pack = []

    def WaitForProps(self, item, delay):
        if getattr(item, "unreadable", False):
            raise RuntimeError("properties never arrived")

    def GetPropStringList(self, item):
        if getattr(item, "unreadable", False):
            raise RuntimeError("properties never arrived")
        return list(item.props)

    def FindBySerial(self, serial):
        for it in self.pack:
            if it.Serial == serial:
                return it
        return None

    def WaitForContents(self, container, delay):
        return True


class SlotPlayer(object):
    Serial = 0x41414141
    Backpack = "the-backpack"


ITEMS = StubItems()


def load_slots():
    """Lift the slot/classification functions AND the module constants.

    ASSIGNMENTS ARE EXEC'D ONE AT A TIME and failures skipped. The ones that
    fail are the handful that call into the API at module scope; skipping is
    safe because every name this section actually uses is asserted present
    below, so a table that failed to build shows up as a missing name rather
    than as a silently empty one.
    """
    with io.open(SCRIPT, encoding="utf-8") as handle:
        source = handle.read()
    tree = ast.parse(source)

    env = {
        "re": re,
        "Items": ITEMS,
        "Player": SlotPlayer(),
        "log": lambda msg, hue=68: LOGGED.append(msg),
        "safe_pause": lambda ms: PAUSES.append(ms),
    }

    for node in tree.body:
        if isinstance(node, ast.Assign):
            try:
                exec(compile(ast.Module(body=[node], type_ignores=[]),
                             SCRIPT, "exec"), env)
            except Exception:
                pass            # a module-scope API call; see the docstring
        elif isinstance(node, ast.FunctionDef) and node.name in SLOT_FUNCS:
            exec(compile(ast.Module(body=[node], type_ignores=[]),
                         SCRIPT, "exec"), env)

    missing = [n for n in SLOT_FUNCS + SLOT_CONSTS if n not in env]
    if missing:
        print("MISSING from the fork: %s" % ", ".join(sorted(missing)))
        sys.exit(1)

    # THE POOL, STUBBED. find_slot_items() builds its own from the backpack
    # and the source chest; the test owns ITEMS.pack instead so each case can
    # say exactly what is in play. WORK_SET stays None (nothing narrowed) and
    # the chest stays empty -- both are other features, tested elsewhere.
    env["container_items"] = lambda container: list(ITEMS.pack)
    env["source_items_remaining"] = lambda: []
    env["WORK_SET"] = [None]
    return env


def fresh(m, *items):
    """Put `items` in the pack and EMPTY THE CLASSIFICATION CACHE.

    item_categories() memoises on (Serial, Layer) for the life of a run. These
    cases deliberately reuse serials -- the same book appears readable in one
    and unreadable in the next -- so without this a later case would be
    answered from an earlier case's cache and pass for the wrong reason.
    """
    ITEMS.pack = list(items)
    m["_item_category_cache"].clear()


# A real spellbook, from the user's own Item Inspector captures (2026-09-11):
# the identifying line is a bare "<int> Spells", and one of the four samples
# had ZERO spells in it -- which is why the test is for the line and not for a
# positive count.
BOOK_LINES = ["Hallowed Spellbook", "34 Spells", "Weight: 3 Stones"]
EMPTY_BOOK_LINES = ["Fallen Mystic's Spellbook", "0 Spells"]
SWORD_LINES = ["a katana", "one-handed weapon", "weapon damage 13 - 17",
               "durability 255 / 255"]


def section_spellbook():
    m = load_slots()
    SPELLBOOK, UNKNOWN = m["SPELLBOOK"], m["UNKNOWN"]
    slot = m["slot_def_for_label"]("Spellbook")
    weapon_slot = m["slot_def_for_label"]("Weapon")

    print()
    print("=" * 94)
    print("6. THE SPELLBOOK CELL")
    print("=" * 94)
    check("the cell exists", slot is not None, True)
    check("and it is the only one that requires a book",
          [s["label"] for s in m["SLOT_CATALOG"]
           if s.get("requires") == SPELLBOOK], ["Spellbook"])

    print()
    print("   -- identified by its own line, not by a layer --")
    check("a 34-spell book classifies as one",
          m["classify_item"](BOOK_LINES, "FirstValid"), (SPELLBOOK,))
    check("a ZERO-spell book does too -- the measured edge case",
          m["classify_item"](EMPTY_BOOK_LINES, "FirstValid"), (SPELLBOOK,))
    check("and it does not need the layer to agree",
          m["classify_item"](BOOK_LINES, "LeftHand"), (SPELLBOOK,))
    check("a katana on the same layer is still a weapon",
          m["WEAPON"] in m["classify_item"](SWORD_LINES, "FirstValid"), True)
    check("and is not a book",
          SPELLBOOK in m["classify_item"](SWORD_LINES, "FirstValid"), False)

    print()
    print("   -- it offers exactly the wiki's 22 --")
    offered = m["runes_for_categories"]((SPELLBOOK,))
    check("22 runes", len(offered), 22)
    check("which are the rows valid on everything",
          sorted(offered), sorted(s for s, t in m["RUNE_TARGETS"].items()
                                  if set(t) == set(m["UNIVERSAL"])))
    check("no weapon-only rune among them",
          sorted(s for s in offered
                 if set(m["RUNE_TARGETS"][s]) == set([m["WEAPON"]])), [])
    # COUNTERINTUITIVE AND DELIBERATE: the wiki's Valid Targets column gives
    # neither ahm nor cah a Spellbook, so the two properties a player would
    # most expect on a book are the two this cell cannot offer. Asserted so
    # that "it is missing" is a recorded fact rather than a suspected bug.
    check("Spell Channeling is NOT offered", "ahm" in offered, False)
    check("nor Mage Armor", "cah" in offered, False)
    check("Spell Damage Increase is", "corp" in offered, True)
    check("a book takes no rune a shield does not, so nothing is new",
          sorted(set(offered) - set(m["runes_for_categories"]((m["SHIELD"],)))),
          [])

    print()
    print("   -- the cell names its own category, and must --")
    # It shares FirstValid with weapons, so the bare LAYER answer is the union
    # of both kinds. Without "categories" the cell would inherit that union
    # and offer weapon-only runes on a book.
    check("the layer alone holds weapons as well",
          m["WEAPON"] in m["slot_categories"]("FirstValid"), True)
    check("so the layer would over-offer",
          len(m["runes_for_slot"]("FirstValid")) > 22, True)
    check("and the cell carries the narrower list",
          slot.get("categories"), ("Spellbook",))

    print()
    print("   -- its place on the paperdoll grid --")
    cells = dict((label, (col, row)) for label, col, row in m["PAPERDOLL_LAYOUT"])
    check("Spellbook has a cell", cells.get("Spellbook"), (0, 1))
    # It took the (0,1) hole Ranged left when Ranged folded into the Weapon
    # cell (2026-09-14), so nothing else on the grid had to move. Both
    # neighbours are asserted because "filled an existing hole" is the claim.
    check("Weapon did not move", cells.get("Weapon"), (1, 1))
    check("nor Shield", cells.get("Shield"), (3, 1))
    # THE GRID IS HAND-ALIGNED COLUMNS. Two labels at one position means one
    # cell is simply unreachable -- and a mutation that moved Spellbook on top
    # of Weapon passed every other check in this file.
    check("no two cells share a position",
          len(set(cells.values())), len(cells))
    check("and every cell resolves to a real slot",
          sorted(label for label, _, _ in m["PAPERDOLL_LAYOUT"]
                 if m["slot_def_for_label"](label) is None), [])

    print()
    print("=" * 94)
    print("7. WHAT STILL REFUSES A SPELLBOOK")
    print("=" * 94)
    book = StubItem(0xB01, "FirstValid", BOOK_LINES, "Hallowed Spellbook")
    sword = StubItem(0x5A1, "FirstValid", SWORD_LINES, "a katana")

    fresh(m, book, sword)
    check("THE WEAPON CELL STILL REFUSES THE BOOK",
          [it.Serial for it in m["find_slot_items"](weapon_slot)], [0x5A1])
    fresh(m, book, sword)
    check("and the Spellbook cell takes the book, not the katana",
          [it.Serial for it in m["find_slot_items"](slot)], [0xB01])

    print()
    print("   -- and the lock that protects the NEXT slot --")
    # WHY A MADE-UP SLOT. find_slot_items() strips spellbooks from any pool
    # whose layers include FirstValid, and separately filters on the slot's
    # "requires". Every real slot on that layer has a "requires" of its own,
    # so the strip can be deleted and every check above still passes -- the
    # mutation prover found exactly that. The strip is not redundant, it is
    # the lock for a slot added to the weapon layer WITHOUT a requires, which
    # is how a book gets hit while crafting on a weapon. This is the only
    # shape of slot that asks lock 1 on its own, so it is tested on one.
    future = {"label": "Some Future Cell", "layer": "FirstValid"}
    fresh(m, book, sword)
    check("a weapon-layer slot with no requires STILL refuses the book",
          [it.Serial for it in m["find_slot_items"](future)], [0x5A1])
    # And the same slot shape with the requires set to Spellbook is the one
    # thing that opens it, so the lock is keyed where it claims to be.
    future_book = {"label": "Some Future Cell", "layer": "FirstValid",
                   "requires": "Spellbook"}
    fresh(m, book, sword)
    check("unless it is a cell about spellbooks",
          [it.Serial for it in m["find_slot_items"](future_book)], [0xB01])

    print()
    print("   -- the vote, which the chest flow calls directly --")
    fresh(m, book)
    winners, excluded, cats = m["vote_winning_category"]([book, book])
    check("with no slot passed at all, books never win", winners, [])
    check("they come back as excluded", len(excluded), 2)
    check("and no category is claimed", cats, ())
    fresh(m, book)
    winners, excluded, cats = m["vote_winning_category"]([book], weapon_slot)
    check("nor do they for the Weapon cell", winners, [])
    fresh(m, book)
    winners, excluded, cats = m["vote_winning_category"]([book, book], slot)
    check("BUT the Spellbook cell gets them", len(winners), 2)
    check("named as spellbooks", cats, (SPELLBOOK,))
    check("with none excluded", excluded, [])

    print()
    print("   -- a mixed chest: the majority still decides --")
    fresh(m, book, sword)
    winners, excluded, cats = m["vote_winning_category"](
        [sword, sword, sword, book], slot)
    check("three katanas outvote one book even on the Spellbook cell",
          len(winners), 3)
    check("and the book is the one left out",
          [it.Serial for it in excluded], [0xB01])

    print()
    print("=" * 94)
    print("8. AN ITEM THE SCRIPT CANNOT READ IS NEVER A TARGET")
    print("=" * 94)
    print("   A failed application DESTROYS the target item, so this is the")
    print("   section that matters most. Before today both fall-throughs here")
    print("   answered (SPELLBOOK,), which was the SAFE answer only while no")
    print("   slot would accept a spellbook.")
    print()

    check("an unmarked item on the weapon layer is UNKNOWN, not a book",
          m["classify_item"]([], "FirstValid"), (UNKNOWN,))
    check("so is one whose lines say nothing useful",
          m["classify_item"](["Weight: 1 Stone"], "FirstValid"), (UNKNOWN,))
    check("UNKNOWN offers no rune at all",
          m["runes_for_categories"]((UNKNOWN,)), [])
    check("because it is in no rune's target list",
          sorted(s for s, t in m["RUNE_TARGETS"].items() if UNKNOWN in t), [])
    check("and no layer can hold it",
          sorted(k for k, v in m["SLOT_CATEGORIES"].items() if UNKNOWN in v),
          [])

    mystery = StubItem(0x111, "FirstValid", [], "something odd")
    broken = StubItem(0x222, "FirstValid", BOOK_LINES, "a book, unread")
    broken.unreadable = True

    fresh(m, broken)
    check("an item whose properties RAISE classifies UNKNOWN",
          m["item_categories"](broken, "FirstValid"), (UNKNOWN,))
    fresh(m, broken)
    check("and is not taken for the book it looks like",
          m["item_is_spellbook"](broken), False)

    fresh(m, book, mystery, broken)
    check("NEITHER reaches the Spellbook pool",
          [it.Serial for it in m["find_slot_items"](slot)], [0xB01])
    fresh(m, book, mystery, broken)
    check("nor the Weapon pool",
          [it.Serial for it in m["find_slot_items"](weapon_slot)], [])

    fresh(m, book, mystery)
    winners, excluded, cats = m["vote_winning_category"](
        [mystery, mystery, mystery, book], slot)
    check("three unreadable items cannot outvote one real book",
          [it.Serial for it in winners], [0xB01])
    check("they are excluded, not left undecided in the pool",
          len(excluded), 3)
    # UNDECIDED IS A DIFFERENT ANSWER AND STAYS DIFFERENT. classify_item
    # answers () for an item it cannot place between two REAL kinds, and such
    # an item deliberately stays in the pool for the shard to rule on. UNKNOWN
    # means "no evidence at all" and must not inherit that leniency.
    check("an item undecided between real kinds still rides along",
          m["classify_item"](["Weight: 1 Stone"], "LeftHand"), ())
    fresh(m, sword)
    undecided = StubItem(0x333, "LeftHand", ["Weight: 1 Stone"], "a thing")
    fresh(m, undecided)
    winners, excluded, cats = m["vote_winning_category"]([undecided])
    check("   -- so it is a winner, where UNKNOWN never is",
          [it.Serial for it in winners], [0x333])

    print()
    print("   -- and the old answer cannot quietly come back --")
    # STRUCTURAL, because behaviour alone cannot distinguish "answers UNKNOWN"
    # from "answers UNKNOWN today". NOT a blanket ban on `return (SPELLBOOK,)`
    # -- classify_item has a legitimate one, the POSITIVE match on the spell
    # count line, and a blanket check would have failed on the very code it is
    # meant to protect. What must never again be (SPELLBOOK,) is specifically
    # the two no-evidence paths.
    tree = ast.parse(io.open(SCRIPT, encoding="utf-8").read())
    funcs = dict((n.name, n) for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef))

    def tuple_names(node):
        if isinstance(node, ast.Tuple):
            return [getattr(e, "id", None) for e in node.elts]
        return None

    def layer_branches(func):
        """[(layers tested, [tuple answers returned])] for each `layer == ...`
        branch -- the per-layer fall-throughs at the bottom of the function."""
        out = []
        for node in ast.walk(func):
            if not isinstance(node, ast.If):
                continue
            test = node.test
            if not (isinstance(test, ast.Compare)
                    and getattr(test.left, "id", None) == "layer"):
                continue
            wanted = []
            for comp in test.comparators:
                if isinstance(comp, ast.Constant):
                    wanted.append(comp.value)
                elif isinstance(comp, (ast.Tuple, ast.List, ast.Set)):
                    wanted.extend(getattr(e, "value", None) for e in comp.elts)
            answers = [tuple_names(i.value) for i in ast.walk(node)
                       if isinstance(i, ast.Return)]
            out.append((wanted, answers))
        return out

    branches = layer_branches(funcs["classify_item"])
    # NOT "every branch answers UNKNOWN" -- the first version of this check
    # asserted that and failed on ['SHIELD'] and ['CLOTHING'], which are REAL
    # answers: a packed shield carries no "last parry chance" line at all, so
    # the LeftHand fall-through is the only thing that identifies one, and the
    # cloth layers are how unremarkable clothing is classified. Demanding
    # UNKNOWN of those would have demanded a regression. Only the FirstValid
    # branch is the one that used to say SPELLBOOK.
    first_valid = [answers for layers, answers in branches
                   if "FirstValid" in layers]
    check("the FirstValid fall-through -- the dangerous one -- answers "
          "UNKNOWN", first_valid, [[["UNKNOWN"]]])
    check("and NO layer fall-through anywhere answers SPELLBOOK",
          [layers for layers, answers in branches
           if ["SPELLBOOK"] in answers], [])

    handled = []
    for node in ast.walk(funcs["item_categories"]):
        if isinstance(node, ast.ExceptHandler):
            for inner in ast.walk(node):
                if isinstance(inner, ast.Assign):
                    handled.append(tuple_names(inner.value))
    check("item_categories' except branch assigns UNKNOWN",
          handled, [["UNKNOWN"]])

    positive = []
    for node in ast.walk(funcs["classify_item"]):
        if isinstance(node, ast.Return) and tuple_names(node.value) == \
                ["SPELLBOOK"]:
            positive.append(node.lineno)
    check("exactly one place still answers SPELLBOOK -- the positive match",
          len(positive), 1)

    # THE TWO LOCKS, as source. Both are one-line conditions three functions
    # apart, and either one silently widening is how a book becomes a weapon
    # cell's target again. The behavioural checks above prove them for the
    # slots that exist today; these prove they are keyed on "requires" rather
    # than on a label, which is display text this project has renamed before.
    src = io.open(SCRIPT, encoding="utf-8").read()
    check("find_slot_items keys its strip on the slot's requires",
          'slot_def.get("requires") != SPELLBOOK' in src, True)
    check("the vote keys its refusal the same way",
          '(slot_def or {}).get("requires") != SPELLBOOK' in src, True)
    check("neither is keyed on a label",
          'label") == "Spellbook"' in src, False)


def main():
    m = load()

    print("=" * 94)
    print("1. READING WHAT A WINDOW REALLY HAS")
    print("=" * 94)
    GUMPS.layouts[0x1111] = BUTTON_LAYOUT
    check("every button id is found", m["gump_button_ids"](0x1111),
          set([24, 25]))
    check("a window with no layout offers nothing",
          m["gump_button_ids"](0x2222), set())

    # AN UNREADABLE LAYOUT MUST READ AS "press nothing", never as "no
    # restrictions" -- that inversion is the whole bug class.
    GUMPS.raise_on_layout = True
    check("an unreadable layout offers nothing", m["gump_button_ids"](0x1111),
          set())
    GUMPS.raise_on_layout = False

    GUMPS.layouts[0x3333] = ENTRY_LAYOUT
    check("text entry ids are read positionally",
          m["gump_textentry_ids"](0x3333), set([0, 1]))
    check("a window with no text entries has none",
          m["gump_textentry_ids"](0x1111), set())

    print()
    print("=" * 94)
    print("2. THE GUARD - nothing is pressed that is not there")
    print("=" * 94)
    print("   (this is the one that disconnected the player on 2026-11-07)")
    print()

    GUMPS.open_ids = set([0x1111])
    del GUMPS.sent[:]
    check("a button the window HAS is pressed",
          m["perk_press"](0x1111, 24, "opening the key"), True)
    check("and it went out", GUMPS.sent, [(0x1111, 24, None, None)])

    del GUMPS.sent[:]
    del LOGGED[:]
    check("a button the window does NOT have is refused",
          m["perk_press"](0x1111, 1, "the codex row"), False)
    check("and nothing was sent at all", GUMPS.sent, [])
    check("and it says which buttons there were",
          any("24" in x and "25" in x for x in LOGGED), True)

    # A CLOSED WINDOW THAT STILL HAS A LAYOUT. Razor remembers both the id
    # and the layout of a window that has since closed, so "I can read a
    # layout" is NOT proof it is on screen -- and 0x6abce12 is shared by
    # every storage key here, so it is remembered from the first one opened.
    # This is the stale window the whole guard exists for.
    del GUMPS.sent[:]
    GUMPS.layouts[0x5555] = BUTTON_LAYOUT      # readable...
    check("a window that is closed but still readable is refused",
          m["perk_press"](0x5555, 24, "a stale window"), False)
    check("nothing sent to a window that is not on screen", GUMPS.sent, [])

    del GUMPS.sent[:]
    check("a window that was never open is refused",
          m["perk_press"](0x9999, 24, "a closed window"), False)
    check("still nothing sent", GUMPS.sent, [])

    del GUMPS.sent[:]
    del LOGGED[:]
    GUMPS.open_ids.add(0x4444)          # open, but no layout to read
    check("a window whose layout will not read is refused",
          m["perk_press"](0x4444, 24, "an unreadable window"), False)
    check("still nothing sent", GUMPS.sent, [])
    # SAID AS ITS OWN FAULT. "Cannot read the window" and "that button is
    # not in the window" send the player to different places, and only this
    # one means the guard itself could not do its job.
    check("and it says the layout could not be read",
          any("layout" in x.lower() for x in LOGGED), True)

    print()
    print("   -- text payloads are filtered the same way --")
    print("      (a payload for a field that is not there is the same crash)")
    GUMPS.open_ids.add(0x3333)
    del GUMPS.sent[:]
    check("a payload the window can take is sent whole",
          m["perk_press"](0x3333, 22, "codex step", [0, 1], ["", "break"]),
          True)
    check("with both fields", GUMPS.sent,
          [(0x3333, 22, [0, 1], ["", "break"])])

    del GUMPS.sent[:]
    check("fields the window does not have are dropped",
          m["perk_press"](0x3333, 22, "codex step", [0, 1, 2, 3],
                          ["", "break", "", ""]), True)
    check("only the real ones go", GUMPS.sent,
          [(0x3333, 22, [0, 1], ["", "break"])])

    del GUMPS.sent[:]
    check("a window with NO text fields gets a plain press",
          m["perk_press"](0x1111, 24, "no fields here", [0], ["100"]), True)
    check("sent without any payload", GUMPS.sent,
          [(0x1111, 24, None, None)])

    print()
    print("   -- button 0 is the CANCEL, not a button --")
    print("      (refusing it is what left the storage window sat open)")
    GUMPS.open_ids.add(0x6666)
    GUMPS.layouts[0x6666] = BUTTON_LAYOUT      # has 24 and 25, no 0
    del GUMPS.sent[:]
    check("a close goes out even though 0 is not in the layout",
          m["perk_press"](0x6666, 0, "closing the window"), True)
    check("and it goes as a plain press, carrying nothing",
          GUMPS.sent, [(0x6666, 0, None, None)])

    del GUMPS.sent[:]
    check("a close carrying a payload still sends none",
          m["perk_press"](0x6666, 0, "closing", [0, 1], ["x", "y"]), True)
    check("nothing is attached to a cancel", GUMPS.sent,
          [(0x6666, 0, None, None)])

    del GUMPS.sent[:]
    check("but a window that is not open is still not closed",
          m["perk_press"](0x7777, 0, "closing nothing"), False)
    check("nothing sent at a window that is not there", GUMPS.sent, [])

    print()
    print("   -- Add, Fill and Purge are refused by NAME --")
    print("      (a layout check cannot save you from a button that is")
    print("       really there and really does the wrong thing)")
    CODEX = 0xB2F21F1A
    GUMPS.open_ids.add(CODEX)
    # A layout where all three ARE present, which is the real case.
    GUMPS.layouts[CODEX] = ("{button 300 475 1209 1210 1 0 1}"
                            "{button 300 505 1209 1210 1 0 2}"
                            "{button 100 475 1209 1210 1 0 3}"
                            "{button 20 93 1209 1209 1 0 100}")
    for bid, what in ((1, "Add"), (2, "Fill from backpack"), (3, "Purge")):
        del GUMPS.sent[:]
        del LOGGED[:]
        check("button %d (%s) is refused" % (bid, what),
              m["perk_press"](CODEX, bid, "a forbidden press"), False)
        check("  ...and nothing was sent", GUMPS.sent, [])
        check("  ...and it names it", any(what in x for x in LOGGED), True)

    del GUMPS.sent[:]
    check("a row button is still allowed",
          m["perk_press"](CODEX, 100, "the top row"), True)
    check("and it went out", GUMPS.sent, [(CODEX, 100, None, None)])

    # The same ids on a DIFFERENT window are ordinary buttons - 1 is the
    # codex row on the storage window, and it must not be caught by this.
    del GUMPS.sent[:]
    check("button 1 elsewhere is not forbidden",
          m["perk_press"](0x3333, 22, "the storage row"), True)

    print()
    print("=" * 94)
    print("3. 'ALREADY OPEN' IS SUCCESS, NOT FAILURE")
    print("=" * 94)
    print("   wait_for_gump_present answers 0 for a window already up, and")
    print("   `if not 0` read that as 'it never opened' -- the other half of")
    print("   the disconnect.")
    print()
    del LOGGED[:]
    check("a window already up is waited for successfully",
          m["perk_wait_for"](0x1111, 1000, "the key window"), True)
    check("and it settled before anything is pressed", PAUSES[-1], 700)
    check("a window that never appears is a failure",
          m["perk_wait_for"](0x8888, 1000, "a window that is not there"),
          False)
    check("and it says so", any("did not appear" in x for x in LOGGED), True)

    print()
    print("=" * 94)
    print("4. THE PRESS SEQUENCE - sort first, then the top row")
    print("=" * 94)
    print("   Read from the shipped source: the cells on this window cannot")
    print("   be parsed, so the ORDER is the whole correctness argument.")
    print()
    with io.open(SCRIPT, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    conf = {}
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "").startswith("PERK_")):
            name = node.targets[0].id
            try:
                conf[name] = ast.literal_eval(node.value)
                continue
            except Exception:
                pass
            # PERK_CODEX_PRESSES is a tuple of NAMES, not of literals, so
            # that the sort and the row are each defined once. Resolve them
            # against what has already been read.
            # PERK_CODEX_ROW_BUTTONS is tuple(range(100, 115)).
            if (isinstance(node.value, ast.Call)
                    and getattr(node.value.func, "id", "") == "tuple"
                    and node.value.args
                    and isinstance(node.value.args[0], ast.Call)
                    and getattr(node.value.args[0].func, "id", "") == "range"):
                try:
                    bounds = [ast.literal_eval(a)
                              for a in node.value.args[0].args]
                    conf[name] = tuple(range(*bounds))
                    continue
                except Exception:
                    pass
            if isinstance(node.value, ast.Tuple):
                vals = []
                for el in node.value.elts:
                    if isinstance(el, ast.Name) and el.id in conf:
                        vals.append(conf[el.id])
                    else:
                        vals = None
                        break
                if vals is not None:
                    conf[name] = tuple(vals)
    presses = conf.get("PERK_CODEX_PRESSES")
    rows = conf.get("PERK_CODEX_ROW_BUTTONS") or ()
    forbidden = conf.get("PERK_CODEX_FORBIDDEN") or {}

    check("there are exactly two presses", len(presses or ()), 2)
    check("the first is the QTY ascending sort", presses[0], 30)
    check("the second is the top row", presses[1], 100)
    check("the sort comes BEFORE the row", presses.index(30) < presses.index(100),
          True)
    check("the row press is a real row button", presses[1] in rows, True)
    for press in presses:
        check("press %d is not Add/Fill/Purge" % press,
              press in forbidden, False)
    check("Purge is on the forbidden list", forbidden.get(3), "Purge")
    check("Add is too", forbidden.get(1), "Add")
    check("and Fill from backpack", forbidden.get(2), "Fill from backpack")
    check("the row buttons are the fifteen the layout showed",
          (min(rows), max(rows), len(rows)), (100, 114, 15))

    print()
    print("=" * 94)
    print("5. THE APPLY PROGRESS SCREEN (2026-11-09)")
    print("=" * 94)
    print("   Asked for by the owner: a screen that stays up during application")
    print("   with the broken count and the items remaining on it, to work out")
    print("   whether fifty items is the right number to bring. The figures are")
    print("   pinned because somebody is going to decide with them.")
    print()

    state = {"slot": "Shoes", "stat": "Reflect Physical", "target": 15,
             "stat_i": 2, "stat_n": 3, "pool": 43, "at_target": 7,
             "runes": 812, "applied": 709, "broken": 3, "refused": 0,
             "started": 1000.0, "tick": 0, "last": 0.0}

    # --- the clock ----------------------------------------------------------
    check("under a minute", m["apply_progress_clock"](7), "0m 07s")
    check("a minute and a bit", m["apply_progress_clock"](64), "1m 04s")
    check("an hour reads in hours", m["apply_progress_clock"](3600), "1h 00m")
    check("and so does two of them", m["apply_progress_clock"](7384), "2h 03m")
    # A NEGATIVE ELAPSED IS NOT IMPOSSIBLE: `started` is a clock reading, and a
    # clock that steps backwards mid-run must not print "-1m -5s" on screen.
    check("a backwards clock still reads as zero",
          m["apply_progress_clock"](-5), "0m 00s")

    # --- the projection, which is the whole point ---------------------------
    CLOCK.now = 1000.0
    p = dict(state)
    # 812 runes left, 3 broken out of 709 applied -> 812 * 3/709 = 3.44 items.
    text, hue = m["apply_progress_projection"](p)
    check("the supply is converted into items at the measured break rate",
          text, "Supply: 812 runes left -> ~3.4 more breaks, of 43 in the pack")
    check("and reads as fine, because 3.4 is well under the 43 on hand", hue, 68)

    # THE CASE THE SCREEN EXISTS FOR. Same 812 runes against a break rate ten
    # times worse: the supply would eat 81 items and only 43 are in the pack,
    # so fifty was not enough and the screen has to say so rather than leave it
    # to be worked out from two numbers on different lines.
    p = dict(state, applied=20, broken=2)
    text, hue = m["apply_progress_projection"](p)
    check("a supply that outruns the items says MORE THAN",
          "MORE THAN THE 43 in the pack" in text, True)
    check("and says it in red", hue, 33)

    # IT REFUSES TO ANSWER ON NO EVIDENCE, twice over. A rate of 0 breaks out
    # of 40 applications is not "nothing will break", it is "too early", and
    # printing a projection of 0.0 would be believed.
    p = dict(state, applied=0, broken=0)
    text, hue = m["apply_progress_projection"](p)
    check("before the first application it says it is waiting",
          "waiting for the first application" in text, True)
    check("and is not green about it", hue, 43)
    p = dict(state, applied=40, broken=0)
    text, hue = m["apply_progress_projection"](p)
    check("with nothing broken yet it says there is no rate to project from",
          "no rate to project from" in text, True)
    check("and does NOT project zero breaks", "~0.0" in text, False)
    check("and is not green about that either", hue, 43)

    # --- the rows -----------------------------------------------------------
    CLOCK.now = 1000.0 + 724.0          # 12m 04s of run, 709 applied
    rows = m["apply_progress_lines"](dict(state))
    texts = [text for text, _hue in rows]
    check("seven rows", len(rows), 7)
    check("the slot is in the title", texts[0], "Applying to Shoes.")
    check("the stat and its place in the queue",
          texts[1], "Reflect Physical -> 15    (stat 2 of 3)")
    # THE TWO COUNTS THAT WERE ASKED FOR, in the words of the request: "a count
    # of broken items and how many items remain".
    check("the items remaining, with the ones already done split out",
          texts[2], "Items: 43 in the pack -- 7 at target, 36 to go")
    check("the broken count, with the rate it works out to",
          texts[3], "Broken: 3  (1 per 236 applied)")
    # AMBER, NOT RED: red is reserved for the Supply row's "the supply will
    # outrun the items" case, and a Broken row that goes red on the first break
    # and stays red would be competing with it for the rest of the run.
    check("and the broken row is amber, not red", rows[3][1], 43)
    check("the rune supply", texts[4], "Runes: 812 left -- 709 applied")
    check("the elapsed time and the throughput",
          texts[6], "12m 04s elapsed -- 59 applied/min")

    rows = m["apply_progress_lines"](dict(state, broken=0))
    check("nothing broken says so plainly, not 'Broken: 0'",
          rows[3], ("Broken: none yet", 68))
    rows = m["apply_progress_lines"](dict(state, refused=2))
    check("refusals only appear once there are some",
          rows[4][0], "Runes: 812 left -- 709 applied,  2 refused")
    # AT TARGET CANNOT EXCEED THE POOL in a healthy run, but it is two
    # separately-sourced numbers and "-4 to go" on screen would be a bug
    # report about the screen rather than about the run.
    rows = m["apply_progress_lines"](dict(state, pool=3, at_target=7))
    check("more at target than in the pack never reads as negative",
          "0 to go" in rows[2][0], True)
    ticks = [m["apply_progress_lines"](dict(state, tick=t))[0][0]
             for t in (0, 1, 2, 3)]
    check("the liveness dots cycle", [t.count(".") for t in ticks],
          [1, 2, 3, 1])

    # --- where it is sent ---------------------------------------------------
    GUMPS.gump_data = None
    check("no gump data at all: the configured corner",
          m["_apply_progress_where"](), (40, 40))
    GUMPS.gump_data = Exception("no such thing on this build")
    check("a build that raises: the configured corner",
          m["_apply_progress_where"](), (40, 40))

    class _Where(object):
        def __init__(self, x, y):
            self.x, self.y = x, y

    GUMPS.gump_data = _Where(612, 377)
    check("a position the client reports is honoured, so a screen the player "
          "moved stays moved", m["_apply_progress_where"](), (612, 377))
    # A FIELD THAT EXISTS AND MEANS NOTHING is the failure mode that would park
    # the screen in the top-left corner forever, so 0 is not a position.
    GUMPS.gump_data = _Where(0, 0)
    check("a meaningless zero falls back instead of parking it at the corner",
          m["_apply_progress_where"](), (40, 40))
    GUMPS.gump_data = None

    # --- the state machine --------------------------------------------------
    CLOCK.now = 2000.0
    del GUMPS.drawn[:]
    del GUMPS.closed[:]
    m["apply_progress_begin"]("Shoes", 3)
    # ARMED IS NOT SHOWN, and this is the whole reason the published store-only
    # fork can share this code: it reaches this call and never reaches
    # apply_progress_pass(), so it never puts anything on screen. Drawing here
    # would have given it a window reading "Applying to Shoes -- Items: 0 in
    # the pack" for the length of a craft that applies nothing to anything.
    check("arming draws nothing", len(GUMPS.drawn), 0)
    m["apply_progress_stat"]("Reflect Physical", 15, 1)
    check("and neither does a stat starting, with nothing true on it yet",
          len(GUMPS.drawn), 0)
    m["apply_progress_event"]("broke")
    check("nor even a break, which forces a redraw once it is visible",
          len(GUMPS.drawn), 0)

    # THE FIRST REAL FIGURES ARE WHAT PUT IT ON SCREEN, and they come only from
    # run_slot_application() -- see the parse further down.
    m["apply_progress_pass"](43, 7, 812, 0)
    check("the first pass shows it", len(GUMPS.drawn), 1)
    check("at the configured corner", (GUMPS.drawn[0]["x"],
                                       GUMPS.drawn[0]["y"]), (40, 40))
    check("movable, so it can be shoved aside", GUMPS.movable, True)
    # SIZED FROM ITS WIDEST ROW, so a five-digit rune count widens the box
    # instead of running off the end of it. Checked exactly rather than as
    # "wider than the minimum", which some states clear by four pixels and
    # would therefore pass on a hardcoded width too.
    _rows = GUMPS.drawn[-1]["rows"]
    check("the box is sized from its widest row, not a fixed width",
          GUMPS.box[0],
          max(300, 40 + 6 * max(len(text) for text, _hue in _rows)))
    check("and is tall enough for seven rows", GUMPS.box[1],
          18 + 7 * 26)
    # COUNTED WHILE DARK. The break above happened before the screen existed
    # and still has to be on it, or every figure resets the moment the screen
    # appears and the projection is measured from the wrong denominator.
    check("the break from before it was visible is on it",
          "Broken: 1" in _rows[3][0], True)

    # THE REDRAW CEILING. Everything below happens inside the same 1200ms, so
    # only the break is allowed through -- that is the whole bargain: a screen
    # that can be picked up and moved, which a redraw every 400ms would make
    # impossible.
    drawn_before = len(GUMPS.drawn)
    for _ in range(6):
        m["apply_progress_event"]("applied")
    check("six applications inside the ceiling draw nothing",
          len(GUMPS.drawn), drawn_before)
    m["apply_progress_event"]("broke")
    check("but a break draws immediately -- it is the number that was asked "
          "for", len(GUMPS.drawn), drawn_before + 1)
    check("and the counts are all kept whether or not they were drawn",
          (GUMPS.drawn[-1]["rows"][4][0], GUMPS.drawn[-1]["rows"][3][0]),
          ("Runes: 812 left -- 6 applied", "Broken: 2  (1 per 3 applied)"))

    CLOCK.now += 2.0                    # past the ceiling
    m["apply_progress_event"]("refused")
    check("past the ceiling an ordinary event draws again",
          len(GUMPS.drawn), drawn_before + 2)
    check("and the refusal is on it",
          "1 refused" in GUMPS.drawn[-1]["rows"][4][0], True)

    CLOCK.now += 2.0
    m["apply_progress_pass"](40, 9, 700, 1)
    check("the pass figures land", GUMPS.drawn[-1]["rows"][2][0],
          "Items: 40 in the pack -- 9 at target, 31 to go")
    CLOCK.now += 2.0
    m["apply_progress_stat"]("Luck", 140, 2)
    check("a new stat clears the refusals, which belong to the old one",
          "refused" in GUMPS.drawn[-1]["rows"][4][0], False)
    check("but NOT the breaks, which are attrition on the whole run",
          "Broken: 2" in GUMPS.drawn[-1]["rows"][3][0], True)

    m["apply_progress_end"]()
    check("end closes it", GUMPS.closed, [0x52554E41])

    # THE STORE-ONLY RUN, EXACTLY AS RuneCraftAndStore.py PERFORMS IT: the
    # flow arms the screen, works through its stats, and disarms, never once
    # reaching the apply loop. Nothing may be drawn and nothing closed -- a
    # CloseGump for a window that was never sent is harmless, but asserting it
    # is what proves the published file shows no window at all.
    del GUMPS.drawn[:]
    del GUMPS.closed[:]
    m["apply_progress_begin"]("Shoes", 1)
    m["apply_progress_stat"]("Reflect Physical", 15, 1)
    m["apply_progress_event"]("applied")
    m["apply_progress_end"]()
    check("a run that never applies anything draws nothing", GUMPS.drawn, [])
    check("and closes nothing either", GUMPS.closed, [])

    # EVERY ONE OF THEM IS A NO-OP WHEN THE SCREEN IS NOT ARMED. This is what
    # lets run_slot_application() call them unconditionally, which is why a
    # craft-only run and this file's own dead apply path are unaffected. If any
    # of these raises, the screen takes the run down with it.
    del GUMPS.drawn[:]
    del GUMPS.closed[:]
    _quiet = True
    try:
        m["apply_progress_stat"]("Luck", 140, 1)
        m["apply_progress_pass"](1, 2, 3, 4)
        m["apply_progress_event"]("applied")
        m["apply_progress_event"]("broke")
        m["apply_progress_event"]("refused")
        m["_apply_progress_redraw"](force=True)
        m["_draw_apply_progress"]()
        m["apply_progress_end"]()
    except Exception as exc:
        _quiet = "raised %r" % (exc,)
    check("disarmed, every entry point does nothing and raises nothing",
          _quiet, True)
    check("and nothing was drawn", GUMPS.drawn, [])
    check("and the already-closed screen was not closed twice",
          GUMPS.closed, [])
    # An unknown event name must not become a counter of its own, silently.
    m["apply_progress_begin"]("Shoes", 1)
    m["apply_progress_pass"](1, 0, 0, 0)
    CLOCK.now += 2.0
    m["apply_progress_event"]("exploded")
    check("an event name nobody defined counts as nothing",
          GUMPS.drawn[-1]["rows"][4][0], "Runes: 0 left -- 0 applied")
    m["apply_progress_end"]()

    # --- where the calls sit in the shipped file ----------------------------
    with io.open(SCRIPT, encoding="utf-8") as handle:
        source = handle.read()

    # NO GUMP ID MAY REPEAT. Sending a button to the wrong window disconnects
    # the client (section 1), and closing the wrong window takes down a screen
    # the player is using -- both start with two constants holding one number.
    # This file has already had that bug once: PREFLIGHT_GUMP_ID shipped as
    # 0x52554E50, the same value as APPLY_PREVIEW_GUMP_ID, and its own comment
    # says so.
    ids = re.findall("^([A-Z_]*GUMP_?ID) = (0x[0-9A-Fa-f]+)", source, re.M)
    values = [int(value, 16) for _name, value in ids]
    repeated = sorted(set(v for v in values if values.count(v) > 1))
    check("every gump id in the file is its own number",
          ["0x%08X" % v for v in repeated], [])
    check("and the progress screen has one",
          0x52554E41 in values, True)

    # ONE CALLER, FOUND BY PARSING. apply_progress_pass() is the only thing
    # that can put the screen on screen, so where it is called from is what
    # decides whether the published store-only fork ever shows one. The name
    # appears in three docstrings explaining exactly that, so counting strings
    # would be counting the explanation; this walks the tree instead.
    callers = []
    for node in ast.parse(source).body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for sub in ast.walk(node):
            if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)
                    and sub.func.id == "apply_progress_pass"):
                callers.append(node.name)
    check("the screen can only be shown from the loop that applies the runes",
          callers, ["run_slot_application"])

    loop = source[source.index("def run_slot_application("):]
    loop = loop[:loop.index("TOP-LEVEL MODE PICKER")]
    # SIZED OFF THE WALK THE PASS ALREADY DID. count_rune_amount() would walk
    # the backpack a second time for a number total_amount(runes) already has,
    # in a loop that manages 150 applications a minute at best.
    check("the figures are taken after the pass has counted its runes",
          loop.index("runes = count_runes(property_def)")
          < loop.index("apply_progress_pass("), True)
    check("and before the out-of-runes branch that would skip them",
          loop.index("apply_progress_pass(") < loop.index("if not runes:"),
          True)
    # COMMENTS STRIPPED FIRST. The comment at the call site explains that it
    # uses total_amount(runes) rather than count_rune_amount(), so a check for
    # the call would match the sentence saying it is not made.
    code_only = " ".join(line for line in loop.splitlines()
                         if not line.strip().startswith("#"))
    check("and they cost no extra walk of the backpack",
          "count_rune_amount(" in code_only, False)
    check("a break is counted where the item is found to be gone",
          loop.index("it broke.") < loop.index('apply_progress_event("broke")')
          < loop.index("_value_cache.pop"), True)
    check("an application is counted where it is confirmed, not where it is "
          "attempted",
          loop.index("Survived: now")
          < loop.index('apply_progress_event("applied")'), True)

    branch = source[source.index('elif mode == "apply":'):]
    branch = branch[:branch.index("THE LAST THING WE DO")]
    # THE CLOSE IS THE PART THAT MATTERS. run_application_flow() has six
    # separate `return False` paths; a close written after the call instead of
    # in a finally would leave the screen on screen on all six.
    check("the flow runs inside a try", branch.count("try:"), 1)
    # COMMENTS STRIPPED, the same trap as the count_rune_amount check above:
    # the note at the call site names apply_progress_end() while explaining
    # why it is safe to call there, and it sits ABOVE the finally it is about,
    # so .index() found the explanation instead of the call.
    branch_code = " ".join(line for line in branch.splitlines()
                           if not line.strip().startswith("#"))
    check("and the screen is closed in the finally",
          branch_code.index("run_application_flow()")
          < branch_code.index("finally:")
          < branch_code.index("apply_progress_end()"), True)

    # SECTIONS 6-8 live in their own function because they need their own
    # stubs and their own lift of the file; the summary below is what makes
    # them count, so the call belongs here rather than under __main__.
    section_spellbook()

    print()
    print("=" * 94)
    if FAILURES:
        print("%d FAILURE(S): %s" % (len(FAILURES), ", ".join(FAILURES)))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
