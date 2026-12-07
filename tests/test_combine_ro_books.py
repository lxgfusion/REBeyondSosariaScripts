"""Tests for Scripts/combine_ro_books.py.

Reads the script, strips the trailing main() call, execs it against stub Razor
objects and calls the REAL functions, so there is no copied logic to drift.

The first test is the one that matters most over time: half this script is
carried verbatim from resource_order_runner.py, and the whole point of that is
being able to diff the two. A test is the only thing that keeps it true.

    python tests/test_combine_ro_books.py
"""
import ast
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "Scripts", "combine_ro_books.py")
FILLER = os.path.join(HERE, "..", "Scripts", "resource_order_runner.py")

_checks = []


def check(label, got, want):
    _checks.append((label, got, want, got == want))


class _Stub(object):
    def __getattr__(self, name):
        return lambda *a, **k: None


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------

DEED = 0x14F0


class FakeItem(object):
    def __init__(self, serial, item_id=DEED, name="A Resource Order Deed",
                 tooltip=None):
        self.Serial = serial
        self.ItemID = item_id
        self.Name = name
        self.Hue = 0
        self.tooltip = (tooltip if tooltip is not None
                        else ["0 / 132 Valorite Granite ObtainedValued At: "
                              "400 Gold Each"])


class FakeBackpack(object):
    def __init__(self, items=None, serial=0x41D40F58):
        self.Serial = serial
        self.Contains = list(items or [])


class FakePlayer(object):
    def __init__(self, items=None, weight=100, max_weight=530):
        self.Backpack = FakeBackpack(items)
        self.Weight = weight
        self.MaxWeight = max_weight
        self.Mana = 100
        self.Serial = 0x1234
        self.Name = "Tester"

    def DistanceTo(self, item):
        return 1


class FakeItems(object):
    """Answers by serial from a registry, the way the real one resolves
    through the world item list rather than a container snapshot."""

    def __init__(self, pool=None, props_by_serial=None):
        self.pool = list(pool or [])
        self.props_by_serial = dict(props_by_serial or {})
        self.prop_reads = []
        self.find_all_calls = []
        self.used = []

    def FindBySerial(self, serial):
        for item in self.pool:
            if int(item.Serial) == int(serial):
                return item
        return None

    def FindAllByID(self, item_id, hue, container, rng, recursive):
        self.find_all_calls.append((item_id, hue, container, rng, recursive))
        return [i for i in self.pool if int(i.ItemID) == int(item_id)]

    def UseItem(self, item):
        self.used.append(item)

    def WaitForContents(self, item, timeout):
        return True

    def WaitForProps(self, item, timeout):
        self.prop_reads.append(int(getattr(item, "Serial", 0)))
        return True

    def GetPropStringList(self, item):
        serial = int(getattr(item, "Serial", 0))
        if serial in self.props_by_serial:
            return list(self.props_by_serial[serial])
        return list(getattr(item, "tooltip", []))

    def Move(self, *a, **k):
        return True


class FakeGumps(object):
    """One gump at a time, with a layout and a string table."""

    def __init__(self, open_ids=None, layouts=None, lines=None):
        self.open_ids = set(open_ids or [])
        self.layouts = dict(layouts or {})
        self.lines = dict(lines or {})
        self.actions = []
        self.advanced = []
        self.closed = []

    def HasGump(self, gump_id=None):
        if gump_id is None:
            return bool(self.open_ids)
        return int(gump_id) in self.open_ids

    def CurrentGump(self):
        return sorted(self.open_ids)[0] if self.open_ids else 0

    def AllGumpIDs(self):
        return sorted(self.open_ids)

    def GetLineList(self, gump_id, data_only=False):
        return list(self.lines.get(int(gump_id), []))

    def GetGumpRawLayout(self, gump_id):
        return self.layouts.get(int(gump_id), "")

    def CloseGump(self, gump_id):
        self.closed.append(int(gump_id))
        self.open_ids.discard(int(gump_id))

    def WaitForGump(self, gump_id, timeout):
        return int(gump_id) in self.open_ids

    def SendAction(self, gump_id, button):
        self.actions.append((int(gump_id), int(button)))
        return True

    def SendAdvancedAction(self, gump_id, button, switches, ids, values):
        self.advanced.append((int(gump_id), int(button), list(ids),
                              list(values)))
        return True


class FakeMisc(object):
    def __init__(self):
        self.paused = 0

    def Pause(self, ms):
        self.paused += int(ms)

    def SendMessage(self, *a, **k):
        return None


class FakeTarget(object):
    """Hands back a queued serial per prompt, then 0 for "cancelled"."""

    def __init__(self, serials=None):
        self.queue = list(serials or [])
        self.prompts = []

    def PromptTarget(self, prompt, hue=0):
        self.prompts.append(prompt)
        if not self.queue:
            return 0
        return self.queue.pop(0)


class FakeJournal(object):
    def GetJournalEntry(self, after):
        return []

    def Clear(self):
        return None

    def Search(self, text):
        return False


# A five-column order list: header row, sort buttons at y=70, fifteen rows
# from y=90 with a withdraw button and a details button each, filter boxes at
# y=412 and the footer below. Built to the shape docs/resource-order-book-
# gump.md records, because that is what the id derivation reads.
def orders_layout(rows=15, columns=5, base=None):
    if base is None:
        base = 10 + 6 * columns
    parts = ["{ page 0 }"]
    for col in range(columns):
        x = 40 + 150 * col
        parts.append("{ croppedtext %d 50 100 20 0 %d }" % (x, col))
        parts.append("{ button %d 70 4005 4007 1 0 %d }"
                     % (x, 10 + 6 * col + 1))
        parts.append("{ button %d 70 4005 4007 1 0 %d }"
                     % (x + 10, 10 + 6 * col + 5))        # REMOVE COLUMN
        parts.append("{ textentry %d 412 100 20 0 %d 0 }" % (x, col))
        parts.append("{ button %d 412 4011 4012 1 0 %d }"
                     % (x + 110, 10 + 6 * col + 2))
    for i in range(rows):
        y = 90 + 20 * i
        parts.append("{ button 20 %d 4005 4007 1 0 %d }" % (y, base + i))
        parts.append("{ button 30 %d 4011 4012 1 0 %d }"
                     % (y, base + 100000 + i))
    parts.append("{ button 20 440 4014 4016 1 0 4 }")
    parts.append("{ button 560 440 4005 4007 1 0 5 }")
    parts.append("{ button 40 470 4005 4007 1 0 1 }")       # Add
    parts.append("{ button 140 470 4005 4007 1 0 2 }")      # Fill
    parts.append("{ button 240 470 4005 4007 1 0 3 }")      # PURGE
    return "".join(parts)


def orders_lines(stored=8656, displayed=980, columns=5):
    head = ["Item", "Amt To Gather", "Amt Gathered", "Value Per", "Completed"]
    out = ["Resource Orders", "Contents: %d/100000" % stored,
           "Displayed: %d" % displayed]
    return out[:1] + head[:columns] + out[1:]


def load_tool(name):
    """Import a module from tools/, so the serial-leak rule has one home.

    The test and `tools/sync_serials.py --check` must not be allowed to
    disagree about what counts as a real serial; sharing the code is the only
    way that stays true.
    """
    import importlib.util
    path = os.path.join(HERE, "..", "tools", name + ".py")
    spec = importlib.util.spec_from_file_location("tool_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load():
    with io.open(SCRIPT, "r", encoding="utf-8") as fh:
        source = fh.read()
    source = re.sub(r"^main\(\)\s*$", "", source, flags=re.M)
    module = {
        "__name__": "combine_ro_books",
        "Misc": FakeMisc(), "Player": FakePlayer(), "Gumps": FakeGumps(),
        "Items": FakeItems(), "Mobiles": _Stub(), "Target": _Stub(),
        "Journal": FakeJournal(),
    }
    exec(compile(source, SCRIPT, "exec"), module)
    module["log"] = lambda *a, **k: None
    module["rule"] = lambda *a, **k: None
    return module


def quiet(m):
    m["log"] = lambda *a, **k: None
    m["rule"] = lambda *a, **k: None


# ---------------------------------------------------------------------------
# The carried half
# ---------------------------------------------------------------------------

# Deliberately different, and why. Anything else differing is drift.
EXPECTED_DIFFERENCES = {
    "main": "this script's own run",
    "validate": "this script's own config checks",
    "scan_journal": 'the filler\'s "fill only" branch is stripped - this '
                    "script has no such mode",
    "orders_action": 'the filler\'s "fill only" Completed filter is stripped '
                     "for the same reason - it asks the book for the "
                     "unfinished orders only, and this script empties a book "
                     "rather than filling from one, so there is nothing here "
                     "for it to be unfinished for",
    "BOOK_ORDERS_BUTTON": "same value, re-homed into this script's config "
                          "because the carried half does not define it",
    "SCRIPT_VERSION": "each script carries its own, and they are bumped "
                      "independently",
}


def top_level_defs(path):
    with io.open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    lines = text.replace("\r\n", "\n").split("\n")
    tree = ast.parse(text.replace("\r\n", "\n"))
    out = {}
    for node in tree.body:
        names = []
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names = [node.name]
        elif isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if not names:
            continue
        body = "\n".join(lines[node.lineno - 1:node.end_lineno])
        for name in names:
            out[name] = body
    return out


def test_the_carried_half_is_verbatim(m):
    """Half of this script is lifted from resource_order_runner.py, and the
    whole value of doing it that way is that the two can be diffed.

    Those bodies carry fixes that cost live debugging rounds - the stale-gump
    wait, the string-table shift, the fill rate limit, the header read that
    refuses a partial answer. A hand-edit here is how this script ends up
    running the version of a function nobody remembers changing, and nothing
    would say so.

    So: every definition the two files share must be byte-identical, except
    the handful listed above with a reason.
    """
    mine = top_level_defs(SCRIPT)
    theirs = top_level_defs(FILLER)
    shared = sorted(set(mine) & set(theirs))

    check("there is a real carried half", len(shared) > 100, True)
    drifted = sorted(n for n in shared
                     if mine[n] != theirs[n] and n not in EXPECTED_DIFFERENCES)
    check("nothing has drifted", drifted, [])

    # And the allowlist is not allowed to rot either: an entry that no longer
    # differs is an entry that should be deleted.
    stale = sorted(n for n in EXPECTED_DIFFERENCES
                   if n in shared and mine[n] == theirs[n])
    check("no stale entries in the allowlist", stale, [])
    for name in EXPECTED_DIFFERENCES:
        check("%s is still defined in both" % name, name in shared, True)


def test_the_filler_is_not_touched_by_any_of_this(m):
    """This script is new; the filler is live in E:\\uoclients and working.
    Nothing here may need a change over there."""
    with io.open(FILLER, "r", encoding="utf-8") as fh:
        src = fh.read()
    for name in ("combine_ro_books", "PULL_STOPS", "DEPOSIT_BOOK_SERIAL",
                 "empty_book"):
        check("the filler does not mention %s" % name, name in src, False)


# ---------------------------------------------------------------------------
# The books
# ---------------------------------------------------------------------------

def test_a_book_is_only_ever_found_by_serial(m):
    """Every book in this job shares ItemID 0x2259, two of them sit at the
    same rune, and the deposit book is a third.

    find_world_item's nearest-match-by-graphic fallback - which the filler
    uses and which is right for the filler, because it has one book - would be
    a coin flip here. Both mistakes it can make are unrecoverable: emptying
    the book meant to be filled, or filling one meant to be emptied. Afterwards
    every deed looks like every other deed.
    """
    saved = m["Items"]
    try:
        book = FakeItem(0x40859020, item_id=0x2259, name="Resource Orders")
        items = FakeItems([book])
        m["Items"] = items
        quiet(m)

        check("a book that resolves comes back",
              m["find_book"](0x40859020, "book"), book)
        check("and no graphic search was made", items.find_all_calls, [])

        check("a book that does not resolve is None",
              m["find_book"](0x4BFB0B46, "book"), None)
        check("and STILL no graphic search - that is the whole point",
              items.find_all_calls, [])
        check("no serial at all is None", m["find_book"](0, "book"), None)
    finally:
        m["Items"] = saved


def test_emptiness_is_read_from_contents_not_displayed(m):
    """A live book showed "Contents: 8656/100000" against "Displayed: 980".

    Rows are not orders. Reading Displayed as "orders left" would call a book
    with 8656 orders in it empty as soon as the rows ran out, and would keep
    pressing a book whose last few orders still draw a row.
    """
    saved = {k: m[k] for k in ("Gumps", "orders_gump")}
    try:
        quiet(m)
        m["orders_gump"] = lambda: 0xC5F60B43
        m["Gumps"] = FakeGumps(
            open_ids=[0xC5F60B43],
            layouts={0xC5F60B43: orders_layout()},
            lines={0xC5F60B43: orders_lines(stored=8656, displayed=980)})
        check("the book's own count is what is read",
              m["book_stored"]("book"), 8656)

        m["Gumps"].lines[0xC5F60B43] = orders_lines(stored=0, displayed=0)
        check("and 0 means empty", m["book_stored"]("book"), 0)

        # A book down to its last orders still draws rows.
        m["Gumps"].lines[0xC5F60B43] = orders_lines(stored=3, displayed=1)
        check("three orders is not empty", m["book_stored"]("book"), 3)

        m["Gumps"].lines[0xC5F60B43] = ["Resource Orders", "Displayed: 12"]
        check("no Contents line reads as unknown, not as empty",
              m["book_stored"]("book"), None)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_only_a_row_button_is_ever_pressed(m):
    """Button 3 on this gump is PURGE - a bulk delete - on the confirmed
    mapping, and "Fill from backpack" on the older one. Either way nothing
    below the withdraw base may be pressed, and the guard has to be the id
    range rather than a comment asking the next person to be careful.
    """
    saved = {k: m[k] for k in ("Gumps", "orders_gump")}
    try:
        quiet(m)
        m["orders_gump"] = lambda: 0xC5F60B43
        m["Gumps"] = FakeGumps(
            open_ids=[0xC5F60B43],
            layouts={0xC5F60B43: orders_layout()},
            lines={0xC5F60B43: orders_lines()})

        button = m["first_row_button"]("book")
        check("the top row of page 1 is chosen", button, 40)
        check("which is the derived withdraw base",
              m["orders_ids"]()["withdraw_base"], 40)
        check("never the footer", button in (0, 1, 2, 3, 4, 5), False)
        check("never a details button", button >= 100000, False)

        # A SIXTH COLUMN. This is the case that found a real hazard: the
        # header row came back naming five, the list actually has six, and
        # selecting row buttons by "id at or above the base" then offers up
        # the sixth column's controls - id 41 is its sort and 45 is its
        # REMOVE COLUMN. The base is counted from the filter boxes instead,
        # which cannot come back half-read, and column control ids are
        # excluded whatever the base says.
        m["Gumps"].layouts[0xC5F60B43] = orders_layout(columns=6, base=46)
        m["Gumps"].lines[0xC5F60B43] = orders_lines(columns=5)
        picked = m["first_row_button"]("book")
        check("the base follows the real column count", picked, 46)
        check("not the sixth column's sort button", picked == 41, False)
        check("and never its REMOVE COLUMN", picked == 45, False)
        # TWO GUARDS, DELIBERATELY REDUNDANT, and each sufficient on its
        # own: the base is counted from the filter boxes, AND every column
        # control id is excluded whatever the base says. A mutation of either
        # one alone therefore SURVIVES - the other catches it - which is why
        # each one's own contract is asserted here rather than only the
        # answer they agree on. Do not "simplify" one away on the grounds
        # that no test fails.
        check("the base is counted from the filter boxes",
              m["row_base"]("book"), 46)
        controls = m["column_controls"](6)
        check("the sixth column's sort is a control", 41 in controls, True)
        check("so is its REMOVE COLUMN", 45 in controls, True)
        check("and the first row is not", 46 in controls, False)
        check("five columns stop at 39",
              sorted(m["column_controls"](5))[-1], 39)
        check("no columns, no controls", m["column_controls"](0), set())

        # Nothing readable at all: press nothing.
        m["Gumps"].layouts[0xC5F60B43] = ""
        check("an unreadable layout presses nothing",
              m["first_row_button"]("book"), 0)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_trip_is_bounded_by_weight_as_well_as_slots(m):
    """500 item slots was the number asked about. Carry weight is the one that
    actually binds: a deed is a stone each, so 450 of them is 450 stones
    against a limit that is 530 on a 140-strength character.

    Both failures look identical from in game - the book just stops handing
    deeds over - so getting this wrong reads as the script having stopped.
    """
    saved = {k: m[k] for k in ("pack_item_count", "Player")}
    try:
        quiet(m)
        m["pack_item_count"] = lambda: (10, 500)

        # Plenty of slots, little carry left: weight decides.
        m["Player"] = FakePlayer(weight=100, max_weight=530)
        room, why = m["room_for_deeds"]()
        check("weight is the ceiling", room, 530 - 100 - m["WEIGHT_SAFETY"])
        check("and the reasoning says so", "stone(s) carried" in why, True)

        # Plenty of carry, few slots: slots decide.
        m["Player"] = FakePlayer(weight=0, max_weight=100000)
        m["pack_item_count"] = lambda: (480, 500)
        room, why = m["room_for_deeds"]()
        check("slots are the ceiling", room, 500 - 480 - m["PACK_SLOT_SAFETY"])

        # Neither binds: the batch target does.
        m["pack_item_count"] = lambda: (0, 100000)
        room, _why = m["room_for_deeds"]()
        check("otherwise the trip is PULL_BATCH", room, m["PULL_BATCH"])

        # A pack that is already full asks for nothing.
        m["pack_item_count"] = lambda: (500, 500)
        room, _why = m["room_for_deeds"]()
        check("a full pack asks for nothing", room, 0)

        # An unreadable weight is UNKNOWN, not zero - it must not be what
        # stops a run with an empty pack and a full book.
        class NoWeight(FakePlayer):
            def __init__(self):
                FakePlayer.__init__(self)
                self.MaxWeight = 0
        m["Player"] = NoWeight()
        m["pack_item_count"] = lambda: (0, 500)
        room, why = m["room_for_deeds"]()
        check("unknown weight does not read as zero", room > 0, True)
        check("and it says so", "UNKNOWN" in why, True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_withdrawal_is_proved_once_then_counted(m):
    """The row button is the only candidate for "take this order" and nothing
    in the gump proves it, so the pack is diffed around every press.

    The TOOLTIP check is a different question: is the thing that arrived a
    resource order. Worth asking of the first deed out of each book - that is
    what proves the button does what this script thinks - and not worth 450
    WaitForProps a trip after that, because the book cannot start handing out
    something else half way down.
    """
    saved = {k: m[k] for k in ("Items", "press_orders", "first_row_button",
                               "pack_serials", "settle_now", "Player")}
    try:
        quiet(m)
        m["first_row_button"] = lambda label: 40
        m["settle_now"] = lambda: 0
        m["Player"] = FakePlayer()

        items = FakeItems([])
        m["Items"] = items
        pack = set()
        handed = {"n": 0, "give": True}

        def press(button, **kwargs):
            """The book hands over ONE deed per press, which is the whole
            reason this loop exists - resource orders do not stack."""
            if handed["give"]:
                handed["n"] += 1
                serial = 0x500000 + handed["n"]
                items.pool.append(FakeItem(serial))
                pack.add(serial)
            return True
        m["press_orders"] = press
        m["pack_serials"] = lambda: set(pack)

        got = m["pull_one"](None, "book", prove=True)
        check("the deed that appeared is returned",
              getattr(got, "Serial", None), 0x500001)
        check("and it was proved by tooltip", items.prop_reads, [0x500001])

        del items.prop_reads[:]
        got = m["pull_one"](None, "book", prove=False)
        check("the next one still comes back",
              getattr(got, "Serial", None), 0x500002)
        check("without a single tooltip read", items.prop_reads, [])
        check("one press, one deed - never two", len(pack), 2)

        # Nothing arrived: that button does not withdraw an order, and saying
        # so beats looping 450 times over an empty press.
        handed["give"] = False
        check("no new item means no deed",
              m["pull_one"](None, "book", prove=False), None)

        # Something arrived and it is not a deed.
        handed["give"] = True

        def press_rock(button, **kwargs):
            rock = FakeItem(0x5000FF, item_id=0x1779, name="a rock")
            items.pool.append(rock)
            pack.add(0x5000FF)
            return True
        m["press_orders"] = press_rock
        check("a non-deed is not accepted",
              m["pull_one"](None, "book", prove=False), None)

        # A deed-shaped item that is NOT a resource order, on the press that
        # is being proved: refused rather than carried off.
        pack.clear()
        items.pool = []

        def press_taming(button, **kwargs):
            deed = FakeItem(0x5000AA, name="A Taming Order Deed",
                            tooltip=["Level: 2Creature Type: Kirin"])
            items.pool.append(deed)
            pack.add(0x5000AA)
            return True
        m["press_orders"] = press_taming
        check("the proving press refuses the wrong kind of deed",
              m["pull_one"](None, "book", prove=True), None)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_deeds_are_counted_without_reading_tooltips(m):
    """450 tooltips is minutes of WaitForProps for an answer that changes
    nothing - whether a deed is a RESOURCE order is the book's business, and
    it will not take one that is not."""
    saved = {k: m[k] for k in ("Items", "Player")}
    try:
        quiet(m)
        pool = [FakeItem(0x600000 + i) for i in range(12)]
        pool.append(FakeItem(0x6000FF, item_id=0x1779, name="a rock"))
        items = FakeItems(pool)
        m["Items"] = items
        m["Player"] = FakePlayer()

        check("every deed-graphic item is counted", len(m["deed_items"]()), 12)
        check("and not one tooltip was read", items.prop_reads, [])
        check("the query was scoped to the pack graphic",
              items.find_all_calls[0][0], 0x14F0)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_stall_gives_up_rather_than_spinning(m):
    """A book that is not handing deeds over has to end the trip. The usual
    reason is a full pack, and the worst answer is a loop that keeps pressing
    a row button forever with nothing to show for it."""
    saved = {k: m[k] for k in ("pull_one", "open_order_list",
                               "poll_world_save")}
    try:
        quiet(m)
        m["poll_world_save"] = lambda: False
        m["open_order_list"] = lambda book, label: True

        presses = {"n": 0}

        def nothing(book, label, prove=False):
            presses["n"] += 1
            return None
        m["pull_one"] = nothing

        check("it gives up with nothing pulled",
              m["pull_batch"](None, "book", 450, True), 0)
        check("after PULL_STALL_LIMIT presses, not 450",
              presses["n"], m["PULL_STALL_LIMIT"])

        # And a single lost press is NOT a stall: one miss then deeds again.
        presses["n"] = 0

        def flaky(book, label, prove=False):
            presses["n"] += 1
            if presses["n"] == 1:
                return None
            return FakeItem(0x700000 + presses["n"])
        m["pull_one"] = flaky
        check("one lost press does not end the trip",
              m["pull_batch"](None, "book", 3, True), 3)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_only_the_first_deed_of_a_book_is_proved(m):
    """450 WaitForProps a trip is minutes of waiting for an answer the first
    deed already gave: the book cannot start handing out something that is not
    a resource order half way down its own contents.

    Tested HERE rather than on pull_one, because the decision is the argument
    pull_batch passes - and a version that proved every deed passed every
    test written against pull_one on its own.
    """
    saved = {k: m[k] for k in ("pull_one", "open_order_list",
                               "poll_world_save")}
    try:
        quiet(m)
        m["poll_world_save"] = lambda: False
        m["open_order_list"] = lambda book, label: True
        proved = []

        def one(book, label, prove=False):
            proved.append(bool(prove))
            return FakeItem(0xC00000 + len(proved))
        m["pull_one"] = one

        m["pull_batch"](None, "book", 5, True)
        check("the first deed of a book is proved", proved[0], True)
        check("and none of the rest are", proved[1:], [False] * 4)

        # A later trip from the same book has already been proved once.
        del proved[:]
        m["pull_batch"](None, "book", 3, False)
        check("a later trip proves nothing", proved, [False] * 3)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_batch_asks_for_what_it_was_told_to(m):
    """`want` is the ceiling worked out from the pack, so the loop must stop
    at it rather than at the book running dry."""
    saved = {k: m[k] for k in ("pull_one", "open_order_list",
                               "poll_world_save")}
    try:
        quiet(m)
        m["poll_world_save"] = lambda: False
        m["open_order_list"] = lambda book, label: True
        made = {"n": 0}

        def one(book, label, prove=False):
            made["n"] += 1
            return FakeItem(0x800000 + made["n"])
        m["pull_one"] = one
        check("exactly `want` deeds come out",
              m["pull_batch"](None, "book", 7, True), 7)
        check("and no press beyond it", made["n"], 7)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_deposit_is_verified_by_counting(m):
    """"Fill from backpack" is rate-limited and a refused press is SILENT -
    the button takes the click, the window behaves, and nothing moves. So the
    press is checked by counting what is left, and the server's own "wait N
    seconds" is obeyed when it says one."""
    saved = {k: m[k] for k in ("travel_to", "find_book", "press_book_fill",
                               "deed_items", "is_order_deed", "Misc",
                               "scan_journal")}
    try:
        quiet(m)
        m["travel_to"] = lambda folder, point: (True, point)
        m["find_book"] = lambda serial, label: FakeItem(serial, 0x2259)
        m["scan_journal"] = lambda: False
        m["Misc"] = FakeMisc()
        m["is_order_deed"] = lambda item: True

        # Three presses: the first is refused silently, the second moves half,
        # the third clears it.
        state = {"left": 400, "presses": 0}
        steps = [400, 200, 0]

        def press(book):
            state["left"] = steps[min(state["presses"], len(steps) - 1)]
            state["presses"] += 1
            return True
        m["press_book_fill"] = press
        m["deed_items"] = lambda: [FakeItem(0x900000 + i)
                                   for i in range(state["left"])]

        check("every deed goes in", m["deposit_load"]("book"), 400)
        check("and it took more than one press", state["presses"] >= 2, True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_deeds_the_book_will_not_take_are_named_not_lost(m):
    """Nothing is ever thrown away. A deed that is not a resource order will
    never go into this book, and saying "400 would not go in, trying again"
    forever is the wrong answer - so the handful left over get identified
    properly, once."""
    saved = {k: m[k] for k in ("travel_to", "find_book", "press_book_fill",
                               "deed_items", "is_order_deed", "log", "Misc",
                               "scan_journal")}
    try:
        said = []
        m["log"] = lambda text, hue=None: said.append(str(text))
        m["rule"] = lambda *a, **k: None
        m["travel_to"] = lambda folder, point: (True, point)
        m["find_book"] = lambda serial, label: FakeItem(serial, 0x2259)
        m["press_book_fill"] = lambda book: True
        m["scan_journal"] = lambda: False
        m["Misc"] = FakeMisc()

        # Two taming deeds that this book has no use for, and nothing else.
        strays = [FakeItem(0xA00001, name="A Taming Order Deed"),
                  FakeItem(0xA00002, name="A Taming Order Deed")]
        m["deed_items"] = lambda: list(strays)
        m["is_order_deed"] = lambda item: False

        check("nothing is reported as banked", m["deposit_load"]("book"), 0)
        blob = " ".join(said).lower()
        check("the refusal is explained",
              "none of them is a resource order" in blob, True)
        check("and they are left where they are", "left alone" in blob, True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_nothing_is_pulled_out_when_there_is_nowhere_to_put_it(m):
    """ORDERS IN A BOOK ARE SAFE. If the deposit book will not take a load,
    pulling the next one moves the whole problem into a pack that a disconnect
    tips onto the floor - so the book stops instead."""
    saved = {k: m[k] for k in ("travel_to", "find_book", "open_order_list",
                               "book_stored", "room_for_deeds", "pull_batch",
                               "deposit_load", "deed_items", "tidy_gumps",
                               "Misc")}
    try:
        quiet(m)
        m["Misc"] = FakeMisc()
        m["travel_to"] = lambda folder, point: (True, point)
        m["find_book"] = lambda serial, label: FakeItem(serial, 0x2259)
        m["open_order_list"] = lambda book, label: True
        m["book_stored"] = lambda label: 5000
        m["room_for_deeds"] = lambda: (450, "room")
        m["tidy_gumps"] = lambda keep=(), why="": None

        trips = {"n": 0}

        def pulled(book, label, want, first):
            trips["n"] += 1
            return want
        m["pull_batch"] = pulled
        m["deposit_load"] = lambda label: 0       # the book takes nothing
        m["deed_items"] = lambda: [FakeItem(0xB00001)]

        check("the book is left alone after one failed deposit",
              m["empty_book"]("Pull Books 1", 0x40859020, "book"), 0)
        check("and only one load was ever taken out", trips["n"], 1)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_an_empty_book_ends_without_pressing_anything(m):
    """Contents 0 is the end of that book. Nothing is pressed, and the next
    book starts."""
    saved = {k: m[k] for k in ("travel_to", "find_book", "open_order_list",
                               "book_stored", "pull_batch", "deposit_load",
                               "tidy_gumps", "Misc")}
    try:
        quiet(m)
        m["Misc"] = FakeMisc()
        m["travel_to"] = lambda folder, point: (True, point)
        m["find_book"] = lambda serial, label: FakeItem(serial, 0x2259)
        m["open_order_list"] = lambda book, label: True
        m["book_stored"] = lambda label: 0
        m["tidy_gumps"] = lambda keep=(), why="": None

        pressed = {"n": 0}

        def never(book, label, want, first):
            pressed["n"] += 1
            return 0
        m["pull_batch"] = never
        m["deposit_load"] = lambda label: 0

        check("an empty book moves nothing",
              m["empty_book"]("Pull Books 1", 0x40859020, "book"), 0)
        check("and nothing was pressed", pressed["n"], 0)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_book_that_cannot_be_reached_does_not_stop_the_run(m):
    """One unreachable rune or one missing book is not a reason to abandon the
    other four."""
    saved = {k: m[k] for k in ("travel_to", "find_book", "Misc")}
    try:
        quiet(m)
        m["Misc"] = FakeMisc()
        m["travel_to"] = lambda folder, point: (False, "no mana")
        check("a failed recall ends THIS book, with no exception",
              m["empty_book"]("Pull Books 1", 0x40859020, "book"), 0)

        m["travel_to"] = lambda folder, point: (True, point)
        m["find_book"] = lambda serial, label: None
        check("a missing book ends this book too",
              m["empty_book"]("Pull Books 1", 0x40859020, "book"), 0)
    finally:
        for k, v in saved.items():
            m[k] = v


# ---------------------------------------------------------------------------
# Config and startup
# ---------------------------------------------------------------------------

def test_the_shared_copy_carries_no_real_serials(m):
    """The copy in Scripts/ is the one that goes to GitHub, and a serial
    belongs to one item on one shard - nobody else's would work.

    Worse than useless: a real serial left in a shared file makes the script
    LOOK configured when it is not, so the first thing a new user sees is it
    skipping books that were never theirs. The examples are 0x00000000, which
    serials_are_unset() recognises and refuses to run on.

    The live copy keeps the real ones. tools/sync_serials.py puts the two
    together and `--check` verifies the split; this test is the same rule
    applied through the test suite, so it fails whether or not anyone
    remembers to run the tool.
    """
    sync = load_tool("sync_serials")
    shared = io.open(SCRIPT, encoding="utf-8", newline="").read()
    before, block, after = sync.split_block(shared, "Scripts copy")

    check("the serial block is examples only",
          sorted(set(sync.real_serials(block))), [])
    check("and nothing leaked outside it",
          sorted(set(sync.leaked_serials(before + after))), [])
    check("the example is the all-zero one", "0x00000000" in block, True)

    # The shape still has to be right, or the block would not be pasteable.
    check("the deposit serial is in the block",
          "DEPOSIT_BOOK_SERIAL" in block, True)
    check("so are the stops", "PULL_STOPS" in block, True)
    check("an unset copy knows it is unset", m["serials_are_unset"](), True)


def test_the_live_copy_keeps_the_real_serials(m):
    """The other half of the same rule, checked only when the live copy is
    here - a clone of this repo has no E:/uoclients, and that must not be a
    test failure."""
    live = os.path.join("E:" + os.sep, "uoclients", "RazorEnhanced",
                        "Scripts", "combine_ro_books.py")
    if not os.path.exists(live):
        check("no live copy on this machine - nothing to check", True, True)
        return

    sync = load_tool("sync_serials")

    # ENDING-AGNOSTIC ON PURPOSE. The repo copy is LF (.gitattributes pins
    # `* text=auto eol=lf`) and the DEPLOYED copy is CRLF, which is the
    # distinction that file's own comment exists to keep. Comparing the two
    # raw would report every line as drift the moment a checkout normalizes
    # the repo copy -- the failure this guards against was a real one, seen
    # by running this suite against an export of HEAD. Flatten both and the
    # comparison is about the code, which is what it is asking about.
    def flat(t):
        return t.replace("\r\n", "\n").replace("\r", "\n")

    text = flat(io.open(live, encoding="utf-8", newline="").read())
    l_before, l_block, l_after = sync.split_block(text, "live copy")
    shared = flat(io.open(SCRIPT, encoding="utf-8", newline="").read())
    s_before, _s_block, s_after = sync.split_block(shared, "shared copy")

    check("the live copy has real serials in it",
          len(sync.real_serials(l_block)) >= 2, True)
    check("the deposit book is the one it has always been",
          "0x404AC332" in l_block, True)
    check("and the code is identical outside the block",
          (l_before, l_after), (s_before, s_after))


def test_a_source_book_may_not_be_the_deposit_book(m):
    """It would be emptied into itself, one deed at a time, forever."""
    saved = {k: m[k] for k in ("PULL_STOPS", "log", "openAR",
                               "DEPOSIT_BOOK_SERIAL")}
    try:
        said = []
        m["log"] = lambda text, hue=None: said.append(str(text))
        m["rule"] = lambda *a, **k: None
        m["openAR"] = lambda: False          # stop before the runebook

        # The shared copy ships unconfigured, and validate() refuses that
        # first and says to use SETUP_MODE - so a test that wants to reach
        # any later check has to set the serials itself.
        m["DEPOSIT_BOOK_SERIAL"] = 0x404AC332

        m["PULL_STOPS"] = [{"point": "Pull Books 1",
                            "books": [m["DEPOSIT_BOOK_SERIAL"]]}]
        check("refused", m["validate"](), False)
        check("and it says why",
              "emptied into itself" in " ".join(said), True)

        del said[:]
        m["PULL_STOPS"] = [{"point": "A", "books": [0x1111]},
                           {"point": "B", "books": [0x1111]}]
        check("a book listed twice is refused too", m["validate"](), False)
        check("naming both stops", "listed twice" in " ".join(said), True)

        del said[:]
        m["PULL_STOPS"] = []
        check("no books at all is refused", m["validate"](), False)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_runes_are_read_before_the_first_recall(m):
    """A mistyped rune name is the likeliest mistake in this config. Finding
    it out at the first deposit means finding it out with 450 deeds in the
    pack, so the runebook is read up front and what IS in the folder gets
    listed."""
    saved = {k: m[k] for k in ("openAR", "goDir", "ar_find", "log",
                               "iter_ar_pages", "DEPOSIT_BOOK_SERIAL",
                               "PULL_STOPS")}
    try:
        said = []
        m["log"] = lambda text, hue=None: said.append(str(text))
        m["rule"] = lambda *a, **k: None
        m["openAR"] = lambda: True
        m["DEPOSIT_BOOK_SERIAL"] = 0x404AC332
        m["PULL_STOPS"] = [{"point": "Pull Books 1", "books": [0x40859020]},
                           {"point": "Pull Books 2", "books": [0x4BFB0B46]}]
        m["goDir"] = lambda folder=None: True
        m["iter_ar_pages"] = lambda: iter(
            [(1, {}, {11: {"name": "Deposit Book"},
                      12: {"name": "Pull Books 1"}})])

        asked = []

        def found(point, want_dest):
            asked.append(point)
            if point == "Pull Books 2":
                return None
            return (1, 11, point)
        m["ar_find"] = found

        check("a missing rune is refused", m["validate"](), False)
        check("every rune was looked up",
              asked, ["Deposit Book", "Pull Books 1", "Pull Books 2"])
        blob = " ".join(said)
        check("the missing one is named", "'Pull Books 2' not found" in blob,
              True)
        check("and the folder's real contents are listed",
              "Deposit Book" in blob, True)

        del asked[:]
        m["ar_find"] = lambda point, want_dest: (1, 11, point)
        check("all present and it passes", m["validate"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_missing_folder_is_refused_before_anything_is_pressed(m):
    saved = {k: m[k] for k in ("openAR", "goDir", "log", "iter_ar_pages",
                               "DEPOSIT_BOOK_SERIAL", "PULL_STOPS")}
    try:
        said = []
        m["log"] = lambda text, hue=None: said.append(str(text))
        m["rule"] = lambda *a, **k: None
        m["openAR"] = lambda: True
        m["DEPOSIT_BOOK_SERIAL"] = 0x404AC332
        m["PULL_STOPS"] = [{"point": "Pull Books 1", "books": [0x40859020]}]
        m["iter_ar_pages"] = lambda: iter([(1, {7: "RO"}, {})])

        calls = []

        def dir_(folder=None):
            calls.append(folder)
            return folder is None        # root works, the folder does not
        m["goDir"] = dir_
        check("refused", m["validate"](), False)
        check("the folder it wanted is named",
              "'CombineRO' not found" in " ".join(said), True)
        check("and the root's folders are listed",
              "'RO'" in " ".join(said), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_pack_is_emptied_before_any_book_is_opened(m):
    """What makes a stopped run recover by itself. Razor's Stop button mid-trip
    leaves deeds in the pack; those go into the deposit book before anything
    is pulled, rather than being counted as part of the next book."""
    tree = ast.parse(io.open(SCRIPT, encoding="utf-8").read())
    run = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            run = node
    check("main exists", run is not None, True)
    if run is None:
        return

    deposits = [n.lineno for n in ast.walk(run) if isinstance(n, ast.Call)
                and getattr(n.func, "id", None) == "deposit_load"]
    empties = [n.lineno for n in ast.walk(run) if isinstance(n, ast.Call)
               and getattr(n.func, "id", None) == "empty_book"]
    check("the pack is deposited in main", bool(deposits), True)
    check("a book is emptied in main", bool(empties), True)
    check("and the deposit comes first",
          bool(deposits) and bool(empties) and min(deposits) < min(empties),
          True)

    # And it is guarded on there actually being something to deposit, so an
    # ordinary start does not make a wasted recall.
    guarded = [n for n in ast.walk(run) if isinstance(n, ast.If)
               and "deed_items" in ast.dump(n.test)]
    check("only when the pack holds deeds", bool(guarded), True)

    # Validation runs before any of it.
    checks = [n.lineno for n in ast.walk(run) if isinstance(n, ast.Call)
              and getattr(n.func, "id", None) == "validate"]
    check("the config is checked first",
          bool(checks) and checks[0] < min(deposits), True)


def test_the_bulk_withdrawal_box_is_never_touched(m):
    """The docs map button 3 on the order list to PURGE, a bulk delete, and
    the book window's own `Withdrawal Amount` box has never been pressed by
    anything here. Resource orders do not stack, so one deed per press is the
    only mechanism there is - and that box could only ever be a risk with no
    upside.
    """
    src = io.open(SCRIPT, encoding="utf-8").read()
    for word in ("Purge", "PURGE", "Rename Book"):
        pressed = re.search(r"SendAction\([^)]*%s" % re.escape(word), src)
        check("%s is never sent" % word, pressed, None)

    # The only SendAction on the book's own window is the one that opens the
    # list; everything else goes through press_orders, which refuses the
    # column and footer ids.
    tree = ast.parse(src)
    sends = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "SendAction"):
            args = [ast.dump(a) for a in node.args]
            sends.append(" ".join(args))
    # Two presses belong on the book's own window and no others: the one that
    # opens the order list, and "Fill from backpack" in the carried
    # press_book_fill. Anything else there is the Withdrawal Amount box, Add,
    # Purge or Rename Book.
    book_sends = [s for s in sends if "BOOK_GUMP" in s]
    check("two presses on the book window", len(book_sends), 2)
    named = sorted("BOOK_ORDERS_BUTTON" if "BOOK_ORDERS_BUTTON" in s
                   else "BOOK_FILL_BUTTON" if "BOOK_FILL_BUTTON" in s
                   else "SOMETHING ELSE" for s in book_sends)
    check("and both are named constants, not numbers",
          named, ["BOOK_FILL_BUTTON", "BOOK_ORDERS_BUTTON"])
    check("the withdrawal box's field is never submitted",
          "Withdrawal" in src and "SendAdvancedAction(BOOK_GUMP" in src,
          False)


def test_an_unset_copy_says_how_to_set_itself_up(m):
    """"0x0 is listed twice" is true and useless to somebody opening the
    script for the first time. The refusal has to name SETUP_MODE."""
    saved = {k: m[k] for k in ("DEPOSIT_BOOK_SERIAL", "PULL_STOPS", "log",
                               "rule", "openAR")}
    try:
        said = []
        m["log"] = lambda text, hue=None: said.append(str(text))
        m["rule"] = lambda text: said.append(str(text))
        m["openAR"] = lambda: False

        m["DEPOSIT_BOOK_SERIAL"] = 0x00000000
        m["PULL_STOPS"] = [{"point": "Pull Books 1",
                            "books": [0x00000000, 0x00000000]}]
        check("an untouched copy is recognised", m["serials_are_unset"](),
              True)
        check("and refused", m["validate"](), False)
        blob = " ".join(said)
        check("it names SETUP_MODE", "SETUP_MODE = True" in blob, True)
        check("rather than complaining about duplicates",
              "listed twice" in blob, False)

        # A deposit book with no sources is still unset - there would be
        # nothing to empty.
        m["DEPOSIT_BOOK_SERIAL"] = 0x404AC332
        check("a deposit book alone is not enough",
              m["serials_are_unset"](), True)

        # Both set is configured, and the ordinary checks take over.
        m["PULL_STOPS"] = [{"point": "Pull Books 1", "books": [0x40859020]}]
        check("a configured copy is not called unset",
              m["serials_are_unset"](), False)

        # And sources with no deposit book is unset too: nowhere to put them.
        m["DEPOSIT_BOOK_SERIAL"] = 0x00000000
        check("sources with nowhere to go are unset",
              m["serials_are_unset"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_setup_mode_writes_a_pasteable_block(m):
    """"So another user could easily set it up for themselves." Reading a
    serial out of the inspector is the step that stops people, so setup asks
    them to click the books instead and prints the config."""
    saved = {k: m[k] for k in ("Target", "Items", "log", "rule",
                               "pack_item_count", "openAR", "goDir",
                               "iter_ar_pages", "Player")}
    try:
        said = []
        m["log"] = lambda text, hue=None: said.append(str(text))
        m["rule"] = lambda text: said.append(str(text))
        m["pack_item_count"] = lambda: (14, 500)
        m["Player"] = FakePlayer(weight=100, max_weight=530)
        m["openAR"] = lambda: True
        m["goDir"] = lambda folder=None: True
        m["iter_ar_pages"] = lambda: iter(
            [(1, {}, {11: {"name": "Deposit Book"},
                      12: {"name": "Pull Books 1"}})])

        books = [FakeItem(0x404AC332, item_id=0x2259, name="Deposit"),
                 FakeItem(0x40859020, item_id=0x2259, name="Source A"),
                 FakeItem(0x40FA8F7C, item_id=0x2259, name="Source B")]
        m["Items"] = FakeItems(books)
        # The deposit book, two sources, the deposit book AGAIN (which must be
        # refused), a repeat (deduped), then ESC.
        m["Target"] = FakeTarget([0x404AC332, 0x40859020, 0x40FA8F7C,
                                  0x404AC332, 0x40859020, 0])

        m["run_setup"]()
        blob = "\n".join(said)

        check("the deposit serial is written out",
              "DEPOSIT_BOOK_SERIAL = 0x404AC332" in blob, True)
        check("both sources are in the stop",
              "0x40859020, 0x40FA8F7C" in blob, True)
        check("the markers come with it", "# >>> SERIALS" in blob, True)
        check("the deposit book is refused as a source",
              "cannot also be a source" in blob, True)
        check("a repeat click is not written twice",
              blob.count("0x40859020") <= 3, True)
        check("it says to turn SETUP_MODE off afterwards",
              "SETUP_MODE = False" in blob, True)
        check("the rune names are listed to copy from",
              "'Pull Books 1'" in blob, True)
        check("the rune it guessed is flagged as a guess",
              "GUESS" in blob, True)
        check("and the pack's own limits are reported",
              "14 of 500" in blob, True)
        check("including what carry weight allows",
              "stone(s) carried" in blob, True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_setup_mode_moves_nothing(m):
    """It is the mode people run before they trust the script. It must not
    recall, pull, press or deposit - and main() has to reach it before any of
    that, including before the config checks it would fail."""
    tree = ast.parse(io.open(SCRIPT, encoding="utf-8").read())
    funcs = {n.name: n for n in ast.walk(tree)
             if isinstance(n, ast.FunctionDef)}

    for name in ("run_setup", "setup_pack_report", "setup_rune_report",
                 "ask_for_item", "describe_book"):
        body = ast.dump(funcs[name])
        for forbidden in ("travel_to", "press_orders", "press_book_fill",
                          "pull_one", "pull_batch", "deposit_load",
                          "empty_book", "SendAction"):
            check("%s does not call %s" % (name, forbidden),
                  forbidden in body, False)

    run = funcs["main"]
    branch = None
    for node in ast.walk(run):
        if isinstance(node, ast.If) and "SETUP_MODE" in ast.dump(node.test):
            branch = node
    check("main hands over to setup mode", branch is not None, True)
    if branch is None:
        return
    inner = ast.dump(ast.Module(body=branch.body, type_ignores=[]))
    check("it runs setup", "run_setup" in inner, True)
    check("and returns rather than falling through",
          any(isinstance(n, ast.Return) for n in ast.walk(branch)), True)

    others = [n.lineno for n in ast.walk(run) if isinstance(n, ast.Call)
              and getattr(n.func, "id", None) in
              ("validate", "deposit_load", "empty_book",
               "prime_journal_cursor")]
    check("before anything else in main",
          bool(others) and branch.lineno < min(others), True)


def test_setup_warns_when_the_clicked_item_is_not_a_book(m):
    """Warned about, not refused: this shard renames and re-hues things, and
    "that is id 0x1BF2" is more use than "no"."""
    quiet(m)
    book = FakeItem(0x404AC332, item_id=0x2259, name="Resource Orders")
    check("a real book draws no warning",
          "may not be a resource order book" in m["describe_book"](book),
          False)
    check("its serial is shown", "0x404AC332" in m["describe_book"](book),
          True)

    rock = FakeItem(0x404AC333, item_id=0x1779, name="a rock")
    note = m["describe_book"](rock)
    check("something else is flagged",
          "may not be a resource order book" in note, True)
    check("and still reported rather than refused", "0x1779" in note, True)


def main():
    module = load()
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test(module)

    failed = 0
    for label, got, want, ok in _checks:
        print("%-4s %-52s got=%-24s want=%s"
              % ("ok" if ok else "FAIL", label, repr(got)[:24],
                 repr(want)[:34]))
        if not ok:
            failed += 1
    print("\n%d checks, %d failed" % (len(_checks), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
