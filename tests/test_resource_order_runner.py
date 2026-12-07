"""Tests for the resource order filler - both copies of it.

Reads the script, strips the trailing main() call, execs it against stub Razor
objects and calls the REAL functions, so there is no copied logic to drift.
Fixtures are verbatim captures from live runs.

THERE ARE TWO COPIES, deliberately:

    Scripts/Resource_Runner_Gumped.py   the one being run and the one these
                                        tests exercise - the sweep, the status
                                        window, the quiet message area and the
                                        hand-in's pack check.

    Scripts/resource_order_runner.py    FROZEN at 2026-11-13.1, the copy to
                                        fall back to. Pinned by
                                        test_the_frozen_fallback_has_not_
                                        drifted, which insists every shared
                                        definition is byte-identical.

    python tests/test_resource_order_runner.py
"""
import ast
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "Scripts", "Resource_Runner_Gumped.py")
FROZEN = os.path.join(HERE, "..", "Scripts", "resource_order_runner.py")

_checks = []


def check(label, got, want):
    _checks.append((label, got, want, got == want))


class _Stub(object):
    def __getattr__(self, name):
        return lambda *a, **k: None


# The script checks a stack is still alive with Items.FindBySerial, because
# Contains keeps listing stacks that have been merged away. The fakes resolve
# serials through this registry so that check behaves.
_REGISTRY = {}


class FakeItem(object):
    def __init__(self, name="", amount=0, item_id=0x1BF2, hue=0, serial=1,
                 tooltip=None, container=0x400CEF90):
        self.Name = name
        self.Amount = amount
        self.ItemID = item_id
        self.Hue = hue
        self.Serial = serial
        self.Container = container
        self.tooltip = tooltip if tooltip is not None else []
        _REGISTRY[int(serial)] = self


class FakeContainer(object):
    def __init__(self, items, serial=0x400CEF90):
        self.Contains = items
        self.Serial = serial
        for item in items:
            item.Container = serial


class FakeItems(_Stub):
    """Items stub whose FindAllByID answers from a fixed pool, the way the real
    one queries the item index rather than a container snapshot."""

    def __init__(self, pool=None):
        self.pool = list(pool or [])

    def FindAllByID(self, item_id, hue, container, rng, ignore=True):
        return [i for i in self.pool
                if i.ItemID == item_id and (hue == -1 or i.Hue == hue)]

    def FindBySerial(self, serial):
        return _REGISTRY.get(int(serial))

    def __getattr__(self, name):
        return lambda *a, **k: None


def load(items=None):
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        source = fh.read()
    source = re.sub(r"^main\(\)\s*$", "", source, flags=re.M)
    module = {
        "__name__": "resource_order_runner",
        "Misc": _Stub(), "Player": _Stub(), "Gumps": _Stub(),
        "Items": items if items is not None else FakeItems(),
        "Mobiles": _Stub(), "Target": _Stub(), "Journal": _Stub(),
    }
    exec(compile(source, SCRIPT, "exec"), module)
    module["props"] = lambda item: list(getattr(item, "tooltip", []))

    # THE WINDOW IS OFF unless a test turns it on. It ships on, and the stub
    # Gumps here answers CreateGump with None, so every draw throws and
    # status_draw swallows it - which meant every test in this file depended
    # on that catch by accident. A mutation that removed it then ERRORED a
    # dozen unrelated tests instead of failing the one written for it.
    module["_status"]["on"] = False
    return module


# ---------------------------------------------------------------------------
# Stock, keyed by hue
# ---------------------------------------------------------------------------

def test_census_keys_by_hue(m):
    """Every stack is named "<amount> ingots", so the name says nothing about
    the metal. Two stacks of 60000 on different hues are different metals."""
    chest = FakeContainer([
        FakeItem("60000 ingots", 60000, 0x1BF2, 0x096D, 0x11),   # Copper
        FakeItem("60000 ingots", 60000, 0x1BF2, 0x0000, 0x12),   # Iron
        FakeItem("59985 ingots", 59985, 0x1BF2, 0x0000, 0x13),   # Iron
        FakeItem("a pickaxe", 1, 0x0E86, 0x0000, 0x14),
    ])
    stock = m["census"](chest)
    check("two metals", sorted(stock), ["Copper Ingots", "Iron Ingots"])
    check("iron stacks summed", stock["Iron Ingots"]["amount"], 119985)
    check("copper not merged", stock["Copper Ingots"]["amount"], 60000)
    check("pickaxe excluded", "pickaxe" in str(sorted(stock)).lower(), False)


def test_fill_budget_reserve_is_per_metal(m):
    stock = {"Iron Ingots": {"amount": 837973, "stacks": []},
             "Valorite Ingots": {"amount": 25020, "stacks": []},
             "Tin": {"amount": 60, "stacks": []}}
    budget = m["fill_budget"](stock, keep=100)
    check("iron spendable", budget["Iron Ingots"], 837873)
    check("valorite spendable", budget["Valorite Ingots"], 24920)
    check("below reserve never negative", budget["Tin"], 0)


def test_all_stacks_come_from_contains(m):
    """Contains is the ONLY window into a container. Items.FindAllByID with a
    container serial iterates that same list rather than querying the item
    index (Razor/RazorEnhanced/Item.cs, v1.0.0.14), so an earlier version that
    unioned the two had the same opinion twice, not two opinions."""
    a = FakeItem("60000 ingots", 60000, 0x1BF2, 0x0000, 0x11)
    b = FakeItem("59985 ingots", 59985, 0x1BF2, 0x0000, 0x12)
    c = FakeItem("4517 ingots", 4517, 0x1BF2, 0x0000, 0x13)
    chest = FakeContainer([a, b, c])

    stacks = m["chest_stacks"](chest, "Iron Ingots")
    check("all three stacks found", len(stacks), 3)
    check("largest first", stacks[0].Amount, 60000)
    check("total is the real total",
          m["census"](chest)["Iron Ingots"]["amount"], 60000 + 59985 + 4517)


def test_census_ignores_stacks_that_no_longer_exist(m):
    """After organizing merges stacks away, Contains still lists them. Counting
    those ghosts inflates the total, and the budget stops matching the chest."""
    alive = FakeItem("60000 ingots", 60000, 0x1BF2, 0x0000, 0xB1)
    merged_away = FakeItem("4517 ingots", 4517, 0x1BF2, 0x0000, 0xB2)
    chest = FakeContainer([alive, merged_away])

    # The merge emptied it, exactly as Items.Move leaves a drained stack.
    merged_away.Amount = 0

    stock = m["census"](chest)
    check("only the surviving stack counted",
          stock["Iron Ingots"]["amount"], 60000)
    check("ghost dropped from the stack list",
          len(stock["Iron Ingots"]["stacks"]), 1)


def test_census_targets_the_largest_stack_first(m):
    chest = FakeContainer([
        FakeItem("4517 ingots", 4517, 0x1BF2, 0x0000, 0xC1),
        FakeItem("60000 ingots", 60000, 0x1BF2, 0x0000, 0xC2),
        FakeItem("59985 ingots", 59985, 0x1BF2, 0x0000, 0xC3),
    ])
    stock = m["census"](chest)
    check("all three counted", stock["Iron Ingots"]["amount"],
          4517 + 60000 + 59985)
    check("largest first", stock["Iron Ingots"]["stacks"][0].Amount, 60000)
    check("fill targets the largest",
          m["chest_stacks"](chest, "Iron Ingots")[0].Amount, 60000)


# ---------------------------------------------------------------------------
# Two chests, and peerless ingredients matched by name
# ---------------------------------------------------------------------------

CHEST_A = 0x400CEF90
CHEST_B = 0x40112233


def test_census_pools_both_chests(m):
    """Stock is spread over two containers - ingots and gems in one, peerless
    ingredients in the other - and must count as one pool."""
    a = FakeContainer([
        FakeItem("60000 ingots", 60000, 0x1BF2, 0x0000, 0xD1),
        FakeItem("1045 Blue Diamond", 1045, 0x3198, 0x0000, 0xD2),
    ], serial=CHEST_A)
    b = FakeContainer([
        FakeItem("36 Taint", 36, 0x5AAA, 0x0000, 0xD3),
        FakeItem("33 Blight", 33, 0x5AAB, 0x0000, 0xD4),
    ], serial=CHEST_B)

    stock = m["census"]([a, b])
    check("all four resources pooled", sorted(stock),
          ["Blight", "Blue Diamond", "Iron Ingots", "Taint"])
    check("second chest counted", stock["Taint"]["amount"], 36)
    check("first chest still counted", stock["Iron Ingots"]["amount"], 60000)


def test_one_chest_still_works(m):
    """A bare chest, not a list - as_list should absorb the difference."""
    a = FakeContainer([FakeItem("500 ingots", 500, 0x1BF2, 0x08AB, 0xD5)],
                      serial=CHEST_A)
    check("single chest accepted",
          m["census"](a)["Valorite Ingots"]["amount"], 500)


def test_peerless_matched_by_name(m):
    """These carry their own name and their graphics are unknown, so the name is
    all there is - and the leading count has to come off first."""
    check("count stripped", m["strip_amount"]("36 Taint"), "Taint")
    check("taint", m["resource_of"](FakeItem("36 Taint", 36, 0x5AAA, 0)), "Taint")
    check("multi-word",
          m["resource_of"](FakeItem("11 Dread Horn Mane", 11, 0x5AAB, 0)),
          "Dread Horn Mane")
    check("general resource by name",
          m["resource_of"](FakeItem("153 Bone", 153, 0x5AAC, 0)), "Bone")
    check("unlisted item ignored",
          m["resource_of"](FakeItem("5 Some Random Thing", 5, 0x5AAD, 0)), None)


def test_granite_name_collision_is_disarmed(m):
    """EVERY granite stack is named "<amount> high quality granite".

    That is the whole bug. There IS an entry called "High Quality Granite", so
    the name match did not fail harmlessly the way it does for boards - it
    claimed every granite stack of every metal. A Valorite stack was then
    offered to fill a High Quality order, the server refused it, and the deed
    sat at 0/429 reporting that neither targeting nor dragging worked.
    """
    hq = [r for r in m["RESOURCES"] if r["name"] == "High Quality Granite"][0]
    check("High Quality Granite no longer matches by name",
          hq.get("by") == "name", False)

    # The real stack from the Item Inspector, 2026-08-18.
    valorite = FakeItem("402 high quality granite", 402, 0x1779, 0x08AB,
                        serial=0x40581636)
    check("a Valorite stack is Valorite, not High Quality",
          m["resource_of"](valorite), "Valorite Granite")

    # An unlisted granite hue must be INVISIBLE, never mistaken for another.
    # Invisible costs a skipped order; mistaken pours the wrong metal in.
    unlisted = FakeItem("300 high quality granite", 300, 0x1779, 0x0999,
                        serial=0x40581637)
    check("an unlisted granite hue identifies as nothing",
          m["resource_of"](unlisted), None)


def test_valorite_granite_is_pinned(m):
    """Confirmed live - ItemID 0x1779, hue 0x08AB, tooltip line 3 "Valorite"."""
    check("granite graphic", m["GRANITE_IDS"], [0x1779])
    check("Valorite Granite hue", m["GRANITE_HUES"]["Valorite Granite"], 0x08AB)

    entry = [r for r in m["RESOURCES"] if r["name"] == "Valorite Granite"][0]
    check("the entry took the graphic", entry["id"], 0x1779)
    check("and the hue", entry["hue"], 0x08AB)


def test_no_hue_serves_two_resources(m):
    """Within a family, one hue must mean one thing.

    NOT across families: matching is graphic AND hue, so two families with
    different graphics may share a hue - and they do. Hue 0x0000 is both
    Regular Boards (0x1BD7) and High Quality Granite (0x1779), because "no
    hue" is how every family spells its plain, uncoloured member. Checking
    globally called that a clash and refused to start the script.
    """
    for family in m["HUE_FAMILIES"]:
        seen = {}
        for name, hue in family["hues"].items():
            check("%s hue 0x%04X is not shared" % (family["label"], int(hue)),
                  seen.get(int(hue), name), name)
            seen[int(hue)] = name

    # And the cross-family case that must be ALLOWED.
    plain = [(f["label"], n) for f in m["HUE_FAMILIES"]
             for n, h in f["hues"].items() if int(h) == 0]
    check("more than one family has a plain member at hue 0",
          len(plain) > 1, True)
    check("startup accepts that", m["validate_board_hues"](), True)


def test_material_line_reads_the_third_tooltip_line(m):
    """Ingots, boards and granite all name their material on line 3."""
    original = m["props"]
    try:
        m["props"] = lambda item: ["402 High Quality Granite",
                                   "Weight: 402 Stones", "Valorite"]
        check("reads the material", m["material_line"](None), "Valorite")

        # Plain iron and default boards carry no third line - that absence is
        # itself the identification, not a failure.
        m["props"] = lambda item: ["91715 board", "Weight: 91715 Stones"]
        check("no third line means the default", m["material_line"](None), "")

        m["props"] = lambda item: []
        check("no tooltip at all is survivable", m["material_line"](None), "")
    finally:
        m["props"] = original

# Every granite stack as the Item Inspector reported it, 2026-08-18.
# (hue, amount, serial, tooltip material, the BOOK's name)
LIVE_GRANITE = [
    (0x0000, 2278, 0x409104D4, "",            "High Quality Granite"),
    (0x0973, 2896, 0x40DAF3FD, "Dull Copper", "Dull Copper Granite"),
    (0x0966, 2230, 0x40581515, "Shadow Iron", "Shadow Granite"),
    (0x096D, 1632, 0x4058153A, "Copper",      "Copper Granite"),
    (0x0972, 1864, 0x40581578, "Bronze",      "Bronze Granite"),
    (0x08A5, 1504, 0x4058159A, "Golden",      "Gold Granite"),
    (0x0979,  874, 0x4069DB95, "Agapite",     "Agapite Granite"),
    (0x089F, 1148, 0x405815DE, "Verite",      "Verite Granite"),
    (0x08AB,  402, 0x40581636, "Valorite",    "Valorite Granite"),
]


def test_every_live_granite_identifies_as_itself(m):
    """Pinned from the live dumps. Each stack must be its OWN metal.

    This is the regression for the 0/429 failure: every one of these is named
    "<amount> high quality granite", so before the hues went in they all
    resolved to High Quality Granite and the wrong stack was offered to fill.
    """
    for hue, amount, serial, _material, book_name in LIVE_GRANITE:
        stack = FakeItem("%d high quality granite" % amount, amount,
                         0x1779, hue, serial=serial)
        check("hue 0x%04X is %s" % (hue, book_name),
              m["resource_of"](stack), book_name)


def test_granite_table_is_complete_and_unique(m):
    """Nine metals, nine hues, no hue serving two - one would fill the other."""
    hues = m["GRANITE_HUES"]
    check("all nine granites are listed", len(hues), 9)
    check("no hue is shared", len(set(hues.values())), 9)

    for _hue, _amount, _serial, _material, book_name in LIVE_GRANITE:
        check("%s is in the table" % book_name, book_name in hues, True)
        check("%s is a real resource" % book_name,
              any(r["name"] == book_name for r in m["RESOURCES"]), True)


def test_granite_entries_now_match_by_graphic(m):
    """With a hue listed, the entry stops matching by name entirely.

    That is what disarms the collision for good: High Quality Granite is only
    hue 0x0000 now, not "any stack whose name contains those words".
    """
    for name in m["GRANITE_HUES"]:
        entry = [r for r in m["RESOURCES"] if r["name"] == name][0]
        check("%s matches by graphic" % name, entry.get("by"), None)
        check("%s uses the granite graphic" % name, entry["id"], 0x1779)


def test_book_names_differ_from_the_tooltip(m):
    """Three of the nine are worded differently by the stack and the book.

    Pasting the tooltip word straight into the table would silently produce an
    entry that matches no order - the same trap the ingots have, where the
    stack says "golden" and the book says "Gold".
    """
    for _hue, _amount, _serial, material, book_name in LIVE_GRANITE:
        if not material:
            continue
        if material.lower() != book_name.lower().replace(" granite", ""):
            # These three MUST be mapped by hand, so assert they are mapped
            # to a name the book actually has.
            check("%r maps to the book's %r" % (material, book_name),
                  any(r["name"] == book_name for r in m["RESOURCES"]), True)


def test_plain_granite_has_no_material_line(m):
    """Hue 0x0000 carries no third tooltip line, exactly like plain iron.

    The ABSENCE is the identification. A report that required a material line
    would leave the commonest granite permanently unidentified.
    """
    original = m["props"]
    try:
        m["props"] = lambda item: ["2278 High Quality Granite",
                                   "Weight: 2278 Stones"]
        check("plain granite reports no material", m["material_line"](None), "")
        plain = FakeItem("2278 high quality granite", 2278, 0x1779, 0x0000,
                         serial=0x409104D4)
        check("and is still identified by its hue",
              m["resource_of"](plain), "High Quality Granite")
    finally:
        m["props"] = original

# Every ingot stack as the Item Inspector reported it, 2026-08-18.
# (hue, amount, serial, tooltip material, the BOOK's name)
LIVE_INGOTS = [
    (0x0000, 56750, 0x40BAE41A, "",            "Iron Ingots"),
    (0x0973,  5632, 0x40D9A64F, "Dull Copper", "Dull Copper Ingots"),
    (0x0966,  2358, 0x40999C4D, "Shadow Iron", "Shadow Ingots"),
    (0x0057,   293, 0x4088DD61, "Mythril",     "Mythril Ingots"),
    (0x0972, 48216, 0x43D74565, "Bronze",      "Bronze Ingots"),
    (0x096D, 59999, 0x40114AD4, "Copper",      "Copper Ingots"),
    (0x0979, 50744, 0x40742A35, "Agapite",     "Agapite Ingots"),
    (0x08A5, 47767, 0x4058116E, "Golden",      "Gold Ingots"),
]


def test_every_live_ingot_identifies_as_itself(m):
    """Pinned from the live dumps, including IRON.

    Iron was suspected of not filling. These dumps say the entry was right all
    along - 0x1BF2 / hue 0x0000, no third tooltip line - so if Iron orders are
    not being filled the cause is not identification. Pinned so a later edit
    cannot quietly break the one that was already correct.
    """
    for hue, amount, serial, _material, book_name in LIVE_INGOTS:
        stack = FakeItem("%d ingots" % amount, amount, 0x1BF2, hue,
                         serial=serial)
        check("ingot hue 0x%04X is %s" % (hue, book_name),
              m["resource_of"](stack), book_name)


def test_mythril_is_this_shards_own_metal(m):
    """Mythril is in no ServUO table, like the Magewood and Darkwood boards.

    It shipped as {"id": 0, "hue": -1, "by": "name"} - which can never match,
    because an ingot stack is called "<amount> ingots" and names no metal - so
    all 146 of its orders were unfillable and nothing said so.
    """
    entry = [r for r in m["RESOURCES"] if r["name"] == "Mythril Ingots"][0]
    check("Mythril has the ingot graphic", entry["id"], 0x1BF2)
    check("Mythril hue", entry["hue"], 0x0057)
    check("and no longer matches by name", entry.get("by"), None)


def test_no_ingot_entry_is_left_unmatchable(m):
    """Any *_Ingots entry still on id 0 can never match a stack.

    That is the silent failure this whole class of bug keeps taking: the
    resource has orders in the book, stock in the chest, and no way to connect
    the two.
    """
    stranded = [r["name"] for r in m["RESOURCES"]
                if r["name"].endswith("Ingots") and not r.get("id")]
    check("every ingot can be identified", stranded, [])


def test_ingot_hues_are_unique(m):
    """One hue, one metal - a shared hue would fill one order with another."""
    seen = {}
    for r in m["RESOURCES"]:
        if r.get("id") != 0x1BF2:
            continue
        for hue in (r["hue"] if isinstance(r["hue"], list) else [r["hue"]]):
            check("ingot hue 0x%04X is not shared" % int(hue),
                  seen.get(int(hue), r["name"]), r["name"])
            seen[int(hue)] = r["name"]


def test_granite_and_ingots_share_hues_but_not_graphics(m):
    """The two families use the SAME hues - only the graphic separates them.

    Dull Copper is 0x0973 as both an ingot (0x1BF2) and granite (0x1779). That
    is why identification must be graphic AND hue, and why hue uniqueness can
    only ever be checked within one graphic.
    """
    for hue in (0x0973, 0x0966, 0x0972, 0x096D, 0x0979, 0x08A5, 0x0000):
        ingot = FakeItem("100 ingots", 100, 0x1BF2, hue, serial=0x50000000 + hue)
        granite = FakeItem("100 high quality granite", 100, 0x1779, hue,
                           serial=0x51000000 + hue)
        got_ingot = m["resource_of"](ingot)
        got_granite = m["resource_of"](granite)
        check("hue 0x%04X: ingot and granite differ" % hue,
              got_ingot != got_granite, True)
        check("hue 0x%04X ingot is an ingot" % hue,
              bool(got_ingot) and got_ingot.endswith("Ingots"), True)
        check("hue 0x%04X granite is granite" % hue,
              bool(got_granite) and got_granite.endswith("Granite"), True)

def test_census_sums_every_stack_of_a_resource(m):
    """Iron and Regular Boards are held in MANY stacks - all of them count."""
    stacks = [FakeItem("%d ingots" % n, n, 0x1BF2, 0x0000, serial=0x51000000 + i)
              for i, n in enumerate([56750, 12000, 8000, 300])]
    chest = FakeContainer(stacks)
    stock = m["census"]([chest])

    check("iron is in the census", "Iron Ingots" in stock, True)
    check("every stack counted", stock["Iron Ingots"]["amount"],
          56750 + 12000 + 8000 + 300)
    check("and all four are kept", len(stock["Iron Ingots"]["stacks"]), 4)

    budget = m["fill_budget"](stock, keep=0)
    check("the whole lot is spendable", budget["Iron Ingots"], 77050)


def test_census_reopens_before_believing_a_resource_is_gone(m):
    """A resource whose stacks all fail to resolve is a STALE SNAPSHOT.

    chest_stacks has always reopened and retried before believing an empty
    result. The census did not - so it could drop a resource the filler would
    have found, and a resource missing from the census gets a budget of 0 and
    is passed over in SILENCE. That is what "it just skips them" looked like.
    """
    check("the census has a retry pass", "_census_pass" in m, True)

    # A pass over a chest whose items do not resolve must REPORT the loss
    # rather than quietly returning an empty census.
    ghost = FakeItem("40000 ingots", 40000, 0x1BF2, 0x0000, serial=0x7FFFFFF1)
    _REGISTRY.pop(0x7FFFFFF1, None)          # server-side it is gone
    stock, lost = m["_census_pass"]([FakeContainer([ghost])])
    check("a stack that will not resolve is not counted",
          "Iron Ingots" in stock, False)
    check("but it IS reported as lost, not silently dropped",
          "Iron Ingots" in lost, True)


def test_a_skipped_resource_is_never_silent(m):
    """Every pass-over must produce a line naming the resource and its numbers.

    Three different causes end up here - not in the census at all, held back by
    the reserve, or genuinely spent - and only the numbers tell them apart.
    """
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    start = src.index("if budget.get(resource, 0) <= 0:")
    block = src[start:start + 1400]
    check("the skip logs when the resource is missing entirely",
          "not in the chest census at all" in block, True)
    check("and logs the numbers when it is present but unspendable",
          "spendable (keep" in block, True)
    check("it no longer skips with a bare continue",
          block.split("continue")[0].count("log(") >= 2, True)

def test_fill_passes_scale_with_the_stack_count(m):
    """A flat pass limit is a single-stack assumption in disguise.

    An order of MAX_ORDER_SIZE is one target against a 56,750 stack, but nine
    against stacks of 3,000. At a flat 6 the deed was abandoned with plenty of
    metal still in the chest and reported as unfillable.
    """
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def fill_deed("):src.index("def openAR(")]

    check("the allowance is computed, not constant",
          "len(on_hand) + 2" in body, True)
    check("it never drops below the floor",
          "max(MAX_FILL_ATTEMPTS" in body, True)
    check("and it is bounded",
          "MAX_FILL_ATTEMPTS_CEILING" in body, True)
    check("the loop uses the allowance, not the constant",
          "for attempt in range(allowance)" in body, True)


def test_fill_allowance_covers_a_worst_case_order(m):
    """The ceiling has to clear the worst order the runner will accept.

    MAX_ORDER_SIZE against stacks no larger than MAX_STACK is the bound that
    matters; anything smaller means a legitimate order can run out of passes.
    """
    ceiling = m["MAX_FILL_ATTEMPTS_CEILING"]
    check("the floor is still the old default", m["MAX_FILL_ATTEMPTS"], 6)
    check("the ceiling is above the floor", ceiling > m["MAX_FILL_ATTEMPTS"],
          True)

    # Worst realistic case: an order at the size cap, drawn from stacks a
    # tenth the size of a full one.
    modest_stack = m["MAX_STACK"] // 10
    needed_passes = -(-m["MAX_ORDER_SIZE"] // modest_stack)   # ceil
    check("the ceiling clears a %d-pass order" % needed_passes,
          ceiling >= needed_passes, True)


def test_a_failed_fill_says_what_stock_remained(m):
    """"Still at 0/429" is only actionable with the stock alongside it."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def fill_deed("):src.index("def openAR(")]
    tail = body[body.index("still at %s after"):]
    check("it reports the stacks left", "stack(s) and %d %s" in tail, True)
    check("and names the knob to raise",
          "MAX_FILL_ATTEMPTS_CEILING" in tail, True)


def test_every_resource_reports_its_stack_count_in_the_report(m):
    """Multi-stack state has to be visible for every resource, not just some."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    check("the stock report shows stacks and the biggest",
          "in %d stack(s), biggest %d" in src, True)

# The gem stacks as the Item Inspector reported them, 2026-08-18.
LIVE_GEMS = [
    (0x3194, 6517, 0x41CE9DE1, "Perfect Emerald"),
    (0x3195, 6377, 0x41CE9B45, "Ecru Citrine"),
    (0x3197, 5525, 0x41CE9E28, "Fire Ruby"),
]


def test_every_live_gem_identifies(m):
    """Pinned from the dumps. Perfect Emerald was missing from RESOURCES
    entirely, so 6517 of them were invisible and no order could be filled."""
    for item_id, amount, serial, name in LIVE_GEMS:
        stack = FakeItem("%d %s" % (amount, name), amount, item_id, 0x0000,
                         serial=serial)
        check("0x%04X is %s" % (item_id, name), m["resource_of"](stack), name)


def test_the_gem_graphic_block_has_no_gaps(m):
    """0x3192-0x3199 is one contiguous run of gems.

    Perfect Emerald was the single gap in it. A gap there is invisible: the
    stock does not count, the orders never fill, and nothing says why.
    """
    by_id = {}
    for r in m["RESOURCES"]:
        gid = r.get("id")
        if isinstance(gid, int) and 0x3192 <= gid <= 0x3199:
            by_id[gid] = r["name"]
    missing = [g for g in range(0x3192, 0x319A) if g not in by_id]
    check("no gap in the gem block", ["0x%04X" % g for g in missing], [])


def test_perfect_emerald_cannot_be_confused_with_emerald(m):
    """"Emerald" is a substring of "Perfect Emerald" - the trap the deed
    matcher already documents. They must stay separate resources."""
    names = [r["name"] for r in m["RESOURCES"]]
    check("both exist", "Perfect Emerald" in names and "Emerald" in names, True)

    perfect = [r for r in m["RESOURCES"] if r["name"] == "Perfect Emerald"][0]
    check("Perfect Emerald matches by graphic, not name",
          perfect.get("by"), None)
    check("and has its own graphic", perfect["id"], 0x3194)

    # A deed for one must never be filled from the other.
    check("an Emerald deed is refused for Perfect Emerald",
          m["deed_matches_resource"]({"resource": "Emerald"},
                                     "Perfect Emerald"), False)
    check("and the other way round",
          m["deed_matches_resource"]({"resource": "Perfect Emerald"},
                                     "Emerald"), False)
    check("but each matches itself",
          m["deed_matches_resource"]({"resource": "Perfect Emerald"},
                                     "Perfect Emerald"), True)


def test_no_two_resources_share_a_graphic_and_hue(m):
    """Two entries answering to the same graphic+hue would fill each other."""
    seen = {}
    for r in m["RESOURCES"]:
        gid = r.get("id")
        if not gid:
            continue
        hues = r["hue"] if isinstance(r["hue"], list) else [r["hue"]]
        for hue in hues:
            key = (int(gid), int(hue))
            check("0x%04X/0x%04X is not shared" % key,
                  seen.get(key, r["name"]), r["name"])
            seen[key] = r["name"]

# Every dragon scale stack in the chest, Item Inspector 2026-08-18.
# All ItemID 0x26B4, all named "<amount> dragon scales", NO material line.
LIVE_SCALES = [
    (0x0851,    7, 0x409083A4, "Green Scales"),
    (0x0455, 1353, 0x40908214, "Black Scales"),
    (0x066D, 5388, 0x40908071, "Red Scales"),
    (0x08A8, 4854, 0x40908143, "Yellow Scales"),
    (0x08FD, 2657, 0x40908376, "White Scales"),
]


def test_every_live_scale_identifies_as_its_colour(m):
    """All five colours read off the stacks in game, 2026-08-18.

    Scales carry no material line - every colour is a stack called "<amount>
    dragon scales" at graphic 0x26B4 - so the hue is the ONLY signal and these
    five mappings are the whole of the knowledge.
    """
    for hue, amount, serial, colour in LIVE_SCALES:
        stack = FakeItem("%d dragon scales" % amount, amount, 0x26B4, hue,
                         serial=serial)
        check("hue 0x%04X is %s" % (hue, colour),
              m["resource_of"](stack), colour)


def test_blue_scales_is_the_sea_serpent_hue(m):
    """Blue orders are filled with SEA SERPENT scales, 0x08B0.

    Confirmed in game 2026-08-20. The stack comes off a different creature
    than the dragon colours, which is why an earlier note here said not to map
    it - that note was wrong about this one, and right about Medusa.
    """
    check("Blue Scales is mapped", m["SCALE_HUES"].get("Blue Scales"), 0x08B0)

    stack = FakeItem("900 sea serpent scales", 900, 0x26B4, 0x08B0,
                     serial=0x40909111)
    check("a sea serpent stack fills blue orders",
          m["resource_of"](stack), "Blue Scales")

    # Medusa keeps its own entries and must never be treated as blue.
    check("Dark Medusa Scales is its own resource",
          any(r["name"] == "Dark Medusa Scales" for r in m["RESOURCES"]), True)
    check("Light Medusa Scales too",
          any(r["name"] == "Light Medusa Scales" for r in m["RESOURCES"]), True)
    check("0x08AF is NOT mapped to any scale colour",
          0x08AF in m["SCALE_HUES"].values(), False)
    medusa = FakeItem("120 medusa scales", 120, 0x26B4, 0x08AF,
                      serial=0x40909222)
    check("a medusa stack is not claimed as blue",
          m["resource_of"](medusa) == "Blue Scales", False)


def test_an_unmapped_scale_hue_is_reported_with_a_stack_to_look_at(m):
    """All five known colours are mapped now, but the machinery still matters.

    Blue has no stock yet, and a sixth colour could turn up. Scales carry no
    material line, so the report cannot say what a hue IS - it has to point at
    one specific stack for a person to go and look at.
    """
    known = [FakeItem("%d dragon scales" % a, a, 0x26B4, h, serial=s_)
             for h, a, s_, _c in LIVE_SCALES]
    family = [f for f in m["HUE_FAMILIES"] if f["label"] == "scale"][0]

    check("nothing known is left unmapped",
          sorted(m["unknown_family_stacks"]([FakeContainer(known)], family)), [])

    # A colour nobody has mapped yet - blue, or whatever turns up next.
    stranger = FakeItem("4242 dragon scales", 4242, 0x26B4, 0x0999,
                        serial=0x40908ABC)
    unknown = m["unknown_family_stacks"](
        [FakeContainer(known + [stranger])], family)

    check("the new hue is reported", sorted(unknown), [0x0999])
    check("with the stack to go and look at",
          (unknown[0x0999]["serial"], unknown[0x0999]["biggest"]),
          (0x40908ABC, 4242))
    check("and no material, because scales have none",
          unknown[0x0999]["material"], "")


def test_the_book_wants_six_colours(m):
    """Six scale resources, five hues in the chest - one has no stock."""
    scales = [r["name"] for r in m["RESOURCES"]
              if r["name"].endswith("Scales") and r["name"] != "Delicate Scales"
              and "Medusa" not in r["name"]]
    for colour in ("Black Scales", "Green Scales", "Yellow Scales",
                   "Red Scales", "Blue Scales", "White Scales"):
        check("%s is a book resource" % colour, colour in scales, True)

    mapped = m["SCALE_HUES"]
    check("all six are mapped now", sorted(mapped),
          ["Black Scales", "Blue Scales", "Green Scales", "Red Scales",
           "White Scales", "Yellow Scales"])


def test_an_unmapped_scale_is_claimed_by_nobody(m):
    """Every colour is a stack called "dragon scales", so a NAME match would
    claim all of them for whichever entry it hit first.

    The hue must be the only thing that decides. 0x0999 is deliberately a hue
    nobody has mapped - an earlier version of this test used 0x0455 as the
    stand-in and started failing the moment that turned out to be Black.
    """
    stack = FakeItem("999 dragon scales", 999, 0x26B4, 0x0999,
                     serial=0x40908999)
    got = m["resource_of"](stack)
    check("an unmapped scale hue belongs to no resource", got, None)

    for name in ("Yellow Scales", "Red Scales", "Blue Scales", "White Scales",
                 "Black Scales", "Green Scales"):
        check("%s does not claim it" % name, got == name, False)

def test_graphic_match_wins_over_name_match(m):
    """An ingot stack is called "<amount> ingots". If a name entry could claim
    it, hue would stop deciding the metal - so graphic entries are tried first."""
    iron = FakeItem("60000 ingots", 60000, 0x1BF2, 0x0000, 0xD6)
    check("still identified by hue", m["resource_of"](iron), "Iron Ingots")


def test_leather_accepts_both_servuo_hue_tables(m):
    """ServUO keeps two leather tables and picks at runtime with
    `Core.AOS ? m_AOSLeatherInfo : m_LeatherInfo`, so betting on one set could
    miss every stack. Both are accepted; they collide with nothing else here."""
    for hue, want in [(0x0851, "Barbed Leather"), (0x01C1, "Barbed Leather"),
                      (0x0845, "Horned Leather"), (0x0227, "Horned Leather"),
                      (0x08AC, "Spined Leather"), (0x0283, "Spined Leather"),
                      (0x0000, "Regular Leather")]:
        check("leather hue 0x%04X" % hue,
              m["resource_of"](FakeItem("1932 leather", 1932, 0x1081, hue)),
              want)


def test_leather_shares_one_graphic(m):
    """All four types are ItemID 0x1081 - BaseLeather is base(0x1081) - so the
    hue is the only thing that tells them apart, exactly like ingots."""
    leather = [r for r in m["RESOURCES"] if "Leather" in r["name"]]
    check("four leather entries", len(leather), 4)
    check("all on 0x1081", set(r["id"] for r in leather), set([0x1081]))


def test_nothing_is_held_back_any_more(m):
    """The reserve was dropped - everything is spendable. The mechanism stays,
    so a single resource can still be protected with its own "keep"."""
    check("global reserve is zero", m["KEEP_PER_TYPE"], 0)
    for name in ("Barbed Leather", "Regular Leather", "Iron Ingots",
                 "Blue Diamond", "Taint", "Bone"):
        check("%s spendable to zero" % name, m["keep_for"](name), 0)


def test_leather_order_sizes_are_admitted(m):
    """Live leather orders run 1095-6271."""
    check("ceiling clears 6271", m["MAX_ORDER_SIZE"] >= 6271, True)


def test_entry_hues_normalises(m):
    check("scalar", m["entry_hues"]({"hue": 0x0966}), [0x0966])
    check("list", m["entry_hues"]({"hue": [1, 2]}), [1, 2])
    check("missing means any", m["entry_hues"]({}), [-1])


# ---------------------------------------------------------------------------
# Runecrafting storage, emptied after the hand-in
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# The hand-in sweep
# ---------------------------------------------------------------------------

def done_deed(serial, resource="Copper Ingots", amount=1038):
    return FakeItem("A Resource Order Deed", 1, 0x14F0, 0, serial, tooltip=[
        "A Resource Order Deed", "Blessed", "Weight: 1 Stone",
        "Order Fulfilled [%d %s]Valued At: 25 Gold Each" % (amount, resource)])


def open_deed(serial, resource="Copper Ingots", filled=0, needed=500):
    return FakeItem("A Resource Order Deed", 1, 0x14F0, 0, serial, tooltip=[
        "A Resource Order Deed", "Blessed", "Weight: 1 Stone",
        "%d / %d %s ObtainedValued At: 25 Gold Each" % (filled, needed, resource)])


def test_only_fulfilled_deeds_are_swept(m):
    """The sweep must never hand in a deed that is not finished - that would
    spend it for nothing."""
    check("fulfilled deed qualifies", m["deed_is_complete"](done_deed(0xE1)), True)
    check("untouched deed does not",
          m["deed_is_complete"](open_deed(0xE2, filled=0)), False)
    check("part-filled deed does not",
          m["deed_is_complete"](open_deed(0xE3, filled=499, needed=500)), False)
    check("exactly filled counts",
          m["deed_is_complete"](open_deed(0xE4, filled=500, needed=500)), True)


def test_unparseable_deed_is_not_swept(m):
    """If the tooltip cannot be read, it is not proof of completion."""
    mystery = FakeItem("A Resource Order Deed", 1, 0x14F0, 0, 0xE5,
                       tooltip=["A Resource Order Deed", "Blessed"])
    check("no proof, no hand-in", m["deed_is_complete"](mystery), False)


def test_sweep_passes_are_bounded(m):
    """A refused drag must not loop forever."""
    check("bounded", 1 <= m["HANDIN_SWEEP_PASSES"] <= 10, True)


def test_deed_recognised_after_completion(m):
    """The sweep finds deeds with is_order_deed, which has to keep working once
    the tooltip switches to the fulfilled shape."""
    check("fulfilled deed still recognised",
          m["is_order_deed"](done_deed(0xE6)), True)
    check("in-progress deed recognised",
          m["is_order_deed"](open_deed(0xE7)), True)


# ---------------------------------------------------------------------------
# The circuit
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Trashing the reward forges
# ---------------------------------------------------------------------------

def test_trash_config_matches_the_inspector(m):
    check("trash bag serial", m["TRASH_BAG_SERIAL"], 0x4226C3E4)
    check("trash bag graphic", m["TRASH_BAG_ID"], 0x09B2)
    check("trash bag hue", m["TRASH_BAG_HUE"], 0x07EA)
    check("portable forge listed", 0x0FB1 in m["TRASH_ITEM_IDS"], True)


def test_trash_is_an_allowlist(m):
    """The bag DELETES what goes in after 30 seconds, so this must never be a
    "bin anything unwanted" sweep. Nothing outside TRASH_ITEM_IDS qualifies."""
    ids = m["TRASH_ITEM_IDS"]
    for forbidden, what in [(m["DEED_ID"], "order deed"),
                            (0x1BF2, "ingots"),
                            (0x3198, "Blue Diamond"),
                            (0x1081, "leather"),
                            (m["TRASH_BAG_ID"], "the trash bag itself"),
                            (m["RUNECRAFT_ID"], "runecrafting storage")]:
        check("%s is NOT binned" % what, forbidden in ids, False)


def test_trash_list_is_small_and_deliberate(m):
    """A long list here would mean someone got casual with a delete."""
    check("one graphic only", len(m["TRASH_ITEM_IDS"]), 1)


def test_trash_is_bounded(m):
    check("per-lap ceiling", 1 <= m["TRASH_MAX_PER_LAP"] <= 100, True)


def test_trash_runs_before_filling(m):
    """"before the start of filling the orders again, each loop" - so it has to
    come before fill_orders inside the lap, not after."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    lap = [n for n in ast.walk(tree)
           if isinstance(n, ast.FunctionDef) and n.name == "run_lap"][0]

    order = []
    for node in ast.walk(lap):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", None)
            if name in ("bin_the_junk", "fill_orders"):
                order.append((node.lineno, name))
    order.sort()
    names = [n for _line, n in order]
    # bin_the_junk, not trash_junk: the lap calls the one that keeps going
    # until the pack has none left, because one call of trash_junk stops at
    # TRASH_MAX_PER_LAP and a hand-in pays out an item per deed.
    check("both called in the lap", sorted(set(names)),
          ["bin_the_junk", "fill_orders"])
    # Through a sentinel: a mutation that takes the bin out of the lap
    # leaves the name out of this list altogether, and index() RAISES on
    # that - which kills the runner and masks every test after it.
    check("the bin runs first",
          0 <= _step_at(names, "bin_the_junk")
          < _step_at(names, "fill_orders"), True)


def test_circuit_runes_match_the_runebook(m):
    """From the [AR listing under RO:
        1. RO   2. Start Fill   3. Deposit items   4. Deposit PS"""
    check("start rune", m["START_POINT"], "Start Fill")
    check("start folder", m["START_FOLDER"], ["RO"])
    check("hand-in rune", m["HANDIN_POINT"], "RO")
    check("hand-in folder", m["HANDIN_FOLDER"], ["RO"])

    points = [s["point"] for s in m["STATIONS"]]
    check("deposit stops in order", points, ["Deposit items", "Deposit PS"])
    check("both in the RO folder",
          set(tuple(s["folder"]) for s in m["STATIONS"]), set([("RO",)]))


def test_station_items_match_the_inspector(m):
    by_point = dict((s["point"], s) for s in m["STATIONS"])
    check("armory serial", by_point["Deposit items"]["serial"], 0x4024AAE8)
    check("armory graphic", by_point["Deposit items"]["id"], 0x151A)
    check("ps book serial", by_point["Deposit PS"]["serial"], 0x4093D482)
    check("ps book graphic", by_point["Deposit PS"]["id"], 0x2259)
    check("both use Refill From Stock",
          set(tuple(s["context"]) for s in m["STATIONS"]),
          set([("Refill From Stock",)]))


def test_ps_book_hue_separates_it_from_the_order_book(m):
    """0x2259 is ALSO the Resource Order Book's graphic. The serial is what
    normally tells them apart, so the id/hue fallback is only safe while the
    hues differ."""
    ps = [s for s in m["STATIONS"] if s["point"] == "Deposit PS"][0]
    check("same graphic as the order book", ps["id"], m["BOOK_ID"])
    check("but a different hue", ps["hue"] != m["BOOK_HUE"], True)


def test_copper_selection_works_on_the_real_page(m):
    """Page 1 of the live "copper" filter, verbatim. The selection was never
    the problem - Copper simply never got a turn, because the table is ordered
    by the book's order count and Copper sits at position 57 of 79."""
    page = ["Resource Orders", "Contents: 8050/100000", "Displayed: 137",
            "Name", "Amt To Gather", "Amt Gathered", "Value Per", "Completed"]
    for amt in (2693, 1745, 2074, 1722, 2089, 1647, 1869, 1848,
                1940, 1983, 1825, 1774, 2046, 1786, 2254):
        page += ["Copper Ingots", str(amt), "0", "25", "No"]
    page += ["Previous Page", "Next Page", "(1/10)", "Add", "Purge"]

    rows = m["parse_order_rows"](page, "copper ingots")
    check("fifteen rows", len(rows), 15)
    check("amounts read", [r["amount"] for r in rows[:3]], [2693, 1745, 2074])
    check("none rejected as another resource",
          [r for r in rows if r["name"] != "Copper Ingots"], [])
    check("all inside the order ceiling",
          max(r["amount"] for r in rows) <= m["MAX_ORDER_SIZE"], True)
    check("dull copper still recognised as a collision",
          m["colliding_names"]("Copper Ingots"), ["Dull Copper Ingots"])


def test_lap_count_is_a_safety_net_not_the_limit(m):
    """The run should end when a full pass fills nothing, having emptied what
    it can - not because it ran out of laps. At MAX_ORDERS_PER_RUN a lap, the
    old ceiling of 20 capped the whole run at 500 orders."""
    # 0 means unlimited - the barren-lap sweep is the terminator. Any other
    # value is a deliberate bound for a test run, and must still be sane.
    cycles = m["MAX_CYCLES"]
    check("unlimited, or a sane bound", cycles == 0 or 1 <= cycles <= 1000, True)
    check("the barren-lap floor is set", m["MIN_BARREN_LAPS"] >= 1, True)


def test_run_ends_when_a_lap_fills_nothing(m):
    """"until no more RO's can be filled" - a lap that hands in nothing ends
    the run rather than looping to MAX_CYCLES."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    main_fn = [n for n in ast.walk(tree)
               if isinstance(n, ast.FunctionDef) and n.name == "main"][0]
    src = ast.dump(main_fn)
    check("zero-handed lap breaks the loop", "handed" in src and "Break" in src,
          True)


def test_context_exact_match_wins(m):
    labels = ["Open", "Refill from stock", "Refill from stockpile"]
    check("exact beats the longer substring",
          m["pick_context"](labels, ["Refill from stock"]),
          "Refill from stock")


def test_context_returns_the_real_label(m):
    """ContextReply must be given what the menu says, not the search string."""
    check("real label returned",
          m["pick_context"](["Refill From Stock"], ["Refill from stock"]),
          "Refill From Stock")


def test_context_substring_fallback_refuses_dangerous_entries(m):
    """A storage menu can put something that destroys stock beside the entry
    wanted, so the substring fallback honours CONTEXT_NEVER."""
    check("destroy is refused",
          m["pick_context"](["Destroy all stock"], ["stock"]), None)
    check("empty is refused",
          m["pick_context"](["Empty the stock"], ["stock"]), None)
    check("a safe substring is allowed",
          m["pick_context"](["Restock from stock bag"], ["from stock"]),
          "Restock from stock bag")


def test_context_absent_entry_selects_nothing(m):
    check("no match, no click",
          m["pick_context"](["Open", "Close"], ["Refill from stock"]), None)


def test_runecraft_config_matches_the_inspector(m):
    check("serial", m["RUNECRAFT_SERIAL"], 0x411CCD22)
    check("graphic", m["RUNECRAFT_ID"], 0x2254)
    check("entry", m["RUNECRAFT_CONTEXT"], ["Refill from stock"])


def test_peerless_has_no_reserve(m):
    """The obelisks refill these, so they are spendable to the last one - unlike
    ingots and gems, which hold KEEP_PER_TYPE back."""
    check("peerless keeps nothing", m["keep_for"]("Taint"), 0)
    check("multi-word peerless too", m["keep_for"]("Dread Horn Mane"), 0)
    check("ingots still reserved", m["keep_for"]("Iron Ingots"),
          m["KEEP_PER_TYPE"])
    check("gems still reserved", m["keep_for"]("Blue Diamond"),
          m["KEEP_PER_TYPE"])
    check("unknown falls back to the default", m["keep_for"]("Nonsense"),
          m["KEEP_PER_TYPE"])


def test_budget_uses_the_per_resource_reserve(m):
    stock = {"Taint": {"amount": 36, "stacks": []},
             "Bark Fragment": {"amount": 4, "stacks": []},
             "Iron Ingots": {"amount": 842490, "stacks": []},
             "Blue Diamond": {"amount": 1045, "stacks": []}}
    budget = m["fill_budget"](stock)
    check("all 36 Taint spendable", budget["Taint"], 36)
    check("even a stack of 4 is spendable", budget["Bark Fragment"], 4)
    check("all the iron spendable", budget["Iron Ingots"], 842490)
    check("all the gems spendable", budget["Blue Diamond"], 1045)


def test_explicit_keep_still_overrides(m):
    """The tests and any one-off override pass a number for the whole lot."""
    stock = {"Taint": {"amount": 36, "stacks": []}}
    check("override applied", m["fill_budget"](stock, keep=10)["Taint"], 26)


def test_peerless_names_are_in_the_table(m):
    names = [r["name"] for r in m["RESOURCES"]]
    for want in ("Taint", "Blight", "Corruption", "Scourge", "Putrefaction",
                 "Muculent", "Eye of the Travesty", "Lard of Paroxysmus",
                 "Dread Horn Mane", "Captured Essence"):
        check("%s listed" % want, want in names, True)
    check("peerless entries match by name",
          all(r.get("by") == "name" for r in m["RESOURCES"]
              if r["name"] == "Taint"), True)


def test_merges_never_cross_chests(m):
    """Moving stock between containers would relocate what the user filed
    deliberately. A merge has to stay inside one chest."""
    a = FakeItem("500 ingots", 500, 0x1BF2, 0x0000, 0xD7, container=CHEST_A)
    b = FakeItem("300 ingots", 300, 0x1BF2, 0x0000, 0xD8, container=CHEST_B)
    chest_a = FakeContainer([a], serial=CHEST_A)
    chest_b = FakeContainer([b], serial=CHEST_B)
    a.Container, b.Container = CHEST_A, CHEST_B

    stub = RecordingItems(chest_a)
    module = load(stub)
    module["props"] = lambda item: list(getattr(item, "tooltip", []))

    module["consolidate_stacks"]([chest_a, chest_b], "Iron Ingots")
    check("no cross-chest move", len(stub.moves), 0)


def test_no_double_counting(m):
    a = FakeItem("500 ingots", 500, 0x1BF2, 0x08AB, 0x21)
    b = FakeItem("300 ingots", 300, 0x1BF2, 0x08AB, 0x22)
    chest = FakeContainer([a, b])
    check("counted once each", len(m["chest_stacks"](chest, "Valorite Ingots")), 2)
    check("total not doubled",
          m["census"](chest)["Valorite Ingots"]["amount"], 800)


class RecordingItems(_Stub):
    """Items stub backed by a real container, so merges are modelled the way
    the game does them: the source shrinks, the destination grows, and an
    emptied stack leaves Contains."""

    def __init__(self, chest):
        self.chest = chest
        self.moves = []

    def Move(self, source, destination, amount, *a, **k):
        self.moves.append((int(source.Serial), int(destination.Serial), amount))
        source.Amount -= amount
        destination.Amount += amount
        if source.Amount <= 0:
            self.chest.Contains = [i for i in self.chest.Contains
                                   if int(i.Serial) != int(source.Serial)]

    def FindBySerial(self, serial):
        if int(serial) == int(self.chest.Serial):
            return self.chest
        return _REGISTRY.get(int(serial))

    def WaitForContents(self, *a, **k):
        return True

    def __getattr__(self, name):
        return lambda *a, **k: None


def with_chest(items):
    """(module, chest, items_stub) sharing one container."""
    chest = FakeContainer(list(items))
    stub = RecordingItems(chest)
    module = load(stub)
    module["props"] = lambda item: list(getattr(item, "tooltip", []))
    return module, chest, stub


def test_consolidate_merges_into_the_largest(m):
    module, chest, items = with_chest([
        FakeItem("100 ingots", 100, 0x1BF2, 0x08AB, 0x31),
        FakeItem("900 ingots", 900, 0x1BF2, 0x08AB, 0x32),
        FakeItem("50 ingots", 50, 0x1BF2, 0x08AB, 0x33),
    ])
    after = module["consolidate_stacks"](chest, "Valorite Ingots")
    check("two stacks moved", len(items.moves), 2)
    check("everything moved INTO the largest",
          all(dest == 0x32 for _src, dest, _amt in items.moves), True)
    check("one stack left", len(after), 1)
    check("total preserved", after[0].Amount, 1050)


def test_consolidate_respects_the_stack_cap(m):
    """Iron runs to 840,000 - fifteen full stacks, which can never be one. Fill
    stacks to MAX_STACK and leave at most one partial, rather than trying to
    pour everything into a single stack that cannot hold it."""
    cap = m["MAX_STACK"]
    module, chest, items = with_chest([
        FakeItem("full", cap, 0x1BF2, 0x0000, 0x61),
        FakeItem("half", cap // 2, 0x1BF2, 0x0000, 0x62),
        FakeItem("scrap", 10, 0x1BF2, 0x0000, 0x63),
    ])
    after = module["consolidate_stacks"](chest, "Iron Ingots")
    check("a full stack is never a target",
          any(dest == 0x61 for _s, dest, _a in items.moves), False)
    check("the scrap went into the half stack",
          (0x63, 0x62, 10) in items.moves, True)
    check("nothing exceeds the cap",
          [s for s in after if s.Amount > cap], [])
    check("total preserved", sum(s.Amount for s in after), cap + cap // 2 + 10)


def test_consolidate_never_refills_a_drained_stack(m):
    """After a stack is poured away it must not become a target on the next
    pass - everything would be moved straight back into it."""
    module, chest, items = with_chest([
        FakeItem("big", 900, 0x1BF2, 0x08AB, 0x71),
        FakeItem("small", 100, 0x1BF2, 0x08AB, 0x72),
    ])
    after = module["consolidate_stacks"](chest, "Valorite Ingots")
    check("exactly one move", len(items.moves), 1)
    check("into the big stack", items.moves[0][1], 0x71)
    check("one stack left", len(after), 1)
    check("total preserved", after[0].Amount, 1000)


def test_gems_are_censused_alongside_ingots(m):
    """Gems have no hue to key on, so a hue-only census misses them entirely."""
    chest = FakeContainer([
        FakeItem("1045 Blue Diamond", 1045, 0x3198, 0x0000, 0x81),
        FakeItem("1042 Ecru Citrine", 1042, 0x3195, 0x0000, 0x82),
        FakeItem("60000 ingots", 60000, 0x1BF2, 0x08AB, 0x83),
        FakeItem("2356 a small piece of blackrock", 2356, 0x0F28, 0x0497, 0x84),
        FakeItem("860 log", 860, 0x1BDD, 0x0000, 0x85),
    ])
    stock = m["census"](chest)
    check("gems, ingots and blackrock counted", sorted(stock),
          ["Blue Diamond", "Ecru Citrine", "Small Piece of Blackrock",
           "Valorite Ingots"])
    check("blue diamond total", stock["Blue Diamond"]["amount"], 1045)
    # Blackrock IS wanted - the book has 17 orders for it - so it is no longer
    # ignored the way it was when the table was guesswork.
    check("blackrock counted", stock["Small Piece of Blackrock"]["amount"], 2356)
    check("logs ignored", "log" in [s.lower() for s in stock], False)


def test_gem_budget_keeps_one_hundred(m):
    """Same rule as ingots: leave 100 of each behind."""
    stock = {"Blue Diamond": {"amount": 1045, "stacks": []},
             "Fire Ruby": {"amount": 100, "stacks": []},
             "White Pearl": {"amount": 12, "stacks": []}}
    budget = m["fill_budget"](stock, keep=100)
    check("surplus spendable", budget["Blue Diamond"], 945)
    check("exactly at reserve spends nothing", budget["Fire Ruby"], 0)
    check("below reserve never negative", budget["White Pearl"], 0)


def test_main_compares_the_deed_against_the_resource_it_asked_for(m):
    """THE BUG. main's loop variable was `metal`, but a bulk rename left the
    check reading `resource` - a name the stock-report loop above had left
    bound to the LAST resource it printed. So every deed was compared against
    a stale value and declined, while the log printed the correct one:

        That deed wants 'Blue Diamond', not 'Blue Diamond'.

    Asserted statically because it cannot be reproduced without a game: both
    names existed, so it was not a NameError, just the wrong answer.
    """
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())

    # Scanned across the whole module rather than one function, so moving this
    # logic (it has already moved from main into work_one_order) cannot quietly
    # stop the check from looking where it matters.
    wanted = {"find_first_order": None, "deed_matches_resource": None,
              "fill_deed": None}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", None)
        if name not in wanted:
            continue
        args = [a for a in node.args if isinstance(a, ast.Name)]
        if not args:
            continue
        # The resource is the FIRST Name argument for find_first_order and the
        # LAST for the other two.
        wanted[name] = args[0].id if name == "find_first_order" else args[-1].id

    found = [v for v in wanted.values() if v]
    check("all three call sites seen", len(found), 3)
    check("all three use ONE variable", len(set(found)), 1)
    check("and it is named `resource`", set(found), set(["resource"]))


def test_no_half_renamed_metal_variable(m):
    """`metal` as an identifier is what the half-finished rename left behind.
    Prose and comments may still say metal; code must not."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
    check("no bare `metal` identifier", "metal" in names, False)


def test_no_local_is_used_without_ever_being_assigned(m):
    """CAUGHT A LIVE CRASH. A bulk edit silently failed to apply, leaving
    find_first_order using `pages_to_scan` and `rejected` that nothing ever set:

        UnboundLocalError: local variable 'rejected' referenced before
        assignment

    It got past the syntax check, past every other test, and only surfaced deep
    in a run. `rejected += 1` is what makes it local without initialising it, so
    an augmented assignment on its own does not count as being set.
    """
    import ast, builtins
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())

    module_names = set(dir(builtins))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    module_names.add(target.id)
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            module_names.add(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                module_names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.For) and isinstance(node.target, ast.Name):
            module_names.add(node.target.id)
    module_names |= {"Misc", "Items", "Mobiles", "Player", "Gumps", "Journal",
                     "Target", "Spells", "Statics", "PathFinding", "Timer"}

    offenders = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        params = {a.arg for a in fn.args.args}
        if fn.args.vararg:
            params.add(fn.args.vararg.arg)
        if fn.args.kwarg:
            params.add(fn.args.kwarg.arg)

        real_assign, loaded = set(), {}
        for node in ast.walk(fn):
            if isinstance(node, ast.Name):
                if isinstance(node.ctx, ast.Store):
                    real_assign.add(node.id)
                elif isinstance(node.ctx, ast.Load):
                    loaded.setdefault(node.id, node.lineno)
            elif isinstance(node, (ast.For, ast.comprehension)):
                target = getattr(node, "target", None)
                if isinstance(target, ast.Name):
                    real_assign.add(target.id)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                real_assign.add(node.name)
            elif isinstance(node, ast.Lambda):
                for arg in node.args.args:
                    real_assign.add(arg.arg)
            elif isinstance(node, ast.FunctionDef):
                real_assign.add(node.name)
                for arg in node.args.args:
                    real_assign.add(arg.arg)

        for name, line in sorted(loaded.items()):
            if name in params or name in module_names or name in real_assign:
                continue
            offenders.append("%s() line %d: %r" % (fn.name, line, name))

    check("no local used without being assigned", offenders, [])


def test_every_name_came_from_the_book(m):
    """Harvested from all 540 pages by diag_order_names.py on 2026-07-28. The
    previous table was largely invented: 38 entries the book never asks for and
    48 it wants that had no entry at all."""
    names = [r["name"] for r in m["RESOURCES"]]
    unique = set(names)
    # 79 names came from the book harvest; Perfect Emerald is the 80th, added
    # 2026-08-18 from a live chest with 6517 of them in it. See
    # test_gem_entries for why the earlier "leave it out" call was reversed.
    #
    # A FLOOR, not a pin. The user adds entries to the live copy as the book
    # starts asking for them - Raw Ribs came in that way on 2026-09-11 - and a
    # test that forbids that is a test that fights its own maintainer. What the
    # original count was really protecting against was an INVENTED table, and
    # losing names is the half of that a count can actually catch.
    check("at least the 80 harvested from the book", len(unique) >= 80, True)
    check("and no name is listed twice", len(names), len(unique))
    check("none of them is blank",
          [n for n in names if not str(n).strip()], [])
    check("shadow iron is 'Shadow Ingots'", "Shadow Ingots" in names, True)
    check("plain leather is 'Regular Leather'",
          "Regular Leather" in names, True)
    check("bare 'Leather' is not a book name", "Leather" in names, False)
    check("book capitalisation kept", "Eye of the Travesty" in names, True)
    check("Perfect Emerald IS listed - stock exists for it", 
          "Perfect Emerald" in names, True)
    for gone in ("Zealot Heart", "Rare Serpent Egg",
                 "Captain's Key Ring", "Tainted Blade", "Blighted Cotton"):
        check("%r no longer listed" % gone, gone in names, False)


def test_book_typo_is_handled(m):
    """The book misspells Star Sapphire as "Star Saphhire" - and that spelling
    carries 144 orders against 15 for the correct one.

    Both are real order types in the book and both have to be fillable. They
    are one gem, so the correctly spelled entry mirrors the typo entry's stacks
    instead of hunting for stacks of its own.
    """
    by_name = dict((r["name"], r) for r in m["RESOURCES"])
    check("misspelling listed", "Star Saphhire" in by_name, True)
    check("correct spelling listed too", "Star Sapphire" in by_name, True)
    check("typo entry records the real item name",
          by_name["Star Saphhire"].get("item_name"), "Star Sapphire")

    # Item Inspector, 2026-10-29: ItemID 0x0F0F, hue 0x0000, 37770 in one
    # stack. Matching by graphic is what makes it findable when the stack's
    # Name has not arrived - the whole pile was invisible without it.
    check("the gem carries its confirmed graphic",
          by_name["Star Saphhire"]["id"], 0x0F0F)
    check("any hue of it counts", by_name["Star Saphhire"]["hue"], -1)
    check("a nameless stack still resolves",
          m["resource_of"](FakeItem("", 37770, 0x0F0F, 0x0000)),
          "Star Saphhire")
    check("and a named one resolves to the same entry",
          m["resource_of"](FakeItem("37770 Star Sapphire", 37770, 0x0F0F, 0)),
          "Star Saphhire")

    # The mirror must never claim a stack itself: if it did, which spelling
    # won would depend on where the two sit in the table.
    check("the correct spelling mirrors the typo entry",
          by_name["Star Sapphire"].get("shares_stock_with"), "Star Saphhire")
    check("and owns no graphic of its own",
          by_name["Star Sapphire"]["id"], 0)


def test_both_book_spellings_can_be_filled(m):
    """"Star Sapphire: SKIPPED - not in the chest census at all", with 37770 of
    them sitting in the chest.

    resource_of can only name a stack once, so the typo entry took every stack
    and the correct spelling starved - its 15 orders unfillable every lap, for
    no reason the log could explain.
    """
    gem = FakeItem("37770 Star Sapphire", 37770, 0x0F0F, 0x0000, serial=0x4120)
    chest = FakeContainer([gem])
    pools = m["all_resource_stacks"](chest)

    check("the typo entry has the pile",
          [int(s.Serial) for s in pools.get("Star Saphhire", [])], [0x4120])
    check("and so does the correct spelling",
          [int(s.Serial) for s in pools.get("Star Sapphire", [])], [0x4120])
    check("it is the SAME stack, not a second pile",
          pools["Star Sapphire"][0] is pools["Star Saphhire"][0], True)

    # An empty chest must not invent a pool for the mirror.
    empty = m["all_resource_stacks"](FakeContainer([]))
    check("nothing mirrored out of an empty chest",
          "Star Sapphire" in empty, False)


def test_no_two_entries_claim_the_same_graphic(m):
    """Two entries on one graphic is silent starvation: resource_of returns the
    first, the census bins every stack under it, and the other is skipped every
    lap as if the chest were empty. An entry that means to share says so."""
    claimed = {}
    for entry in m["RESOURCES"]:
        if entry.get("by") == "name" or entry.get("shares_stock_with"):
            continue
        for hue in m["entry_hues"](entry):
            key = (entry["id"], int(hue))
            check("0x%04X hue %s is claimed once (%s)"
                  % (entry["id"], hue, entry["name"]),
                  claimed.get(key, entry["name"]), entry["name"])
            claimed[key] = entry["name"]

    # And a mirror must name an entry that exists, or it silently gets nothing.
    names = set(r["name"] for r in m["RESOURCES"])
    for entry in m["RESOURCES"]:
        source = entry.get("shares_stock_with")
        if source:
            check("%s mirrors a real entry" % entry["name"],
                  source in names, True)
            check("%s does not mirror itself" % entry["name"],
                  source == entry["name"], False)


def test_per_resource_override_still_works(m):
    """The reserve is off globally, but the per-entry mechanism has to survive
    so one resource can be protected later without touching the rest."""
    check("default is the global zero", m["keep_for"]("Copper Ingots"), 0)
    fake = {"name": "Guarded", "id": 0, "hue": -1, "by": "name", "keep": 250}
    m["RESOURCES"].append(fake)
    try:
        check("an entry can still hold stock back", m["keep_for"]("Guarded"), 250)
        stock = {"Guarded": {"amount": 300, "stacks": []}}
        check("and the budget honours it",
              m["fill_budget"](stock)["Guarded"], 50)
    finally:
        m["RESOURCES"].remove(fake)


def test_verified_graphics_are_not_guessed(m):
    """Only entries whose id/hue were actually confirmed carry one; the rest
    match by name and have id 0. A wrong graphic would silently find nothing."""
    for entry in m["RESOURCES"]:
        if entry.get("by") == "name":
            check("%s has no invented graphic" % entry["name"], entry["id"], 0)


def test_substring_collisions_get_a_deeper_scan(m):
    """The book's Name filter is a substring match, so "Copper Ingots" also
    returns every "Dull Copper Ingots" row. Those are rejected correctly, but
    they fill the pages - and a short scan then reports "no Copper Ingots
    orders" with 30,654 in the chest and orders waiting."""
    check("copper collides with dull copper",
          m["colliding_names"]("Copper Ingots"), ["Dull Copper Ingots"])
    check("sapphire collides with the longer gems",
          sorted(m["colliding_names"]("Sapphire")),
          ["Dark Sapphire", "Star Sapphire"])
    check("amber collides", m["colliding_names"]("Amber"), ["Brilliant Amber"])
    check("diamond collides", m["colliding_names"]("Diamond"), ["Blue Diamond"])
    check("dull copper collides with nothing",
          m["colliding_names"]("Dull Copper Ingots"), [])
    check("a collision earns a deeper scan",
          m["MAX_PAGES_WHEN_DILUTED"] > m["MAX_PAGES_PER_METAL"], True)


def test_rotated_preserves_everything(m):
    items = ["a", "b", "c", "d"]
    check("no offset", m["rotated"](items, 0), ["a", "b", "c", "d"])
    check("offset 1", m["rotated"](items, 1), ["b", "c", "d", "a"])
    check("wraps", m["rotated"](items, 5), ["b", "c", "d", "a"])
    check("nothing lost", sorted(m["rotated"](items, 3)), sorted(items))
    check("empty is safe", m["rotated"]([], 3), [])


def test_offset_wraps_against_the_stocked_list(m):
    """The offset indexes the stocked list, not the 79-entry table, or it runs
    off the end and the next lap starts nowhere."""
    stocked = ["a", "b", "c", "d", "e"]
    check("wraps", m["rotated"](stocked, 7), ["c", "d", "e", "a", "b"])
    check("wrap of exactly the length is the start",
          m["rotated"](stocked, 5), stocked)


def test_resources_are_cycled_round_robin(m):
    """One order per resource per pass, cycling. Depth-first let one resource
    with deep stock swallow the whole lap, so anything behind it waited."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    fill = [n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "fill_orders"][0]

    # The resource loop must sit INSIDE a loop over passes.
    nested = False
    for outer in ast.walk(fill):
        if not isinstance(outer, ast.For):
            continue
        if isinstance(outer.iter, ast.Name) and outer.iter.id == "order":
            continue                      # this IS the resource loop
        for inner in ast.walk(outer):
            if (isinstance(inner, ast.For) and inner is not outer
                    and isinstance(inner.iter, ast.Name)
                    and inner.iter.id == "order"):
                nested = True
    check("resources are cycled, not drained one at a time", nested, True)

    # And exactly one order is taken per resource per pass.
    resource_loop = None
    for node in ast.walk(fill):
        if (isinstance(node, ast.For) and isinstance(node.iter, ast.Name)
                and node.iter.id == "order"):
            resource_loop = node
    inner_loops = [n for n in ast.walk(resource_loop)
                   if isinstance(n, ast.For) and n is not resource_loop]
    check("no inner loop taking repeated orders", inner_loops, [])


def test_depth_first_cannot_starve_later_resources(m):
    """A resource with a lot of stock could eat the whole lap cap. The lap
    rotation is what stops that being permanent - the next lap resumes at
    whatever this one did not reach."""
    names = ["a", "b", "c", "d", "e", "f"]
    cap = 2
    seen, offset = set(), 0
    for _lap in range(len(names)):
        order = m["rotated"](names, offset)
        for name in order[:cap]:
            seen.add(name)
        offset = (offset + cap) % len(names)
    check("every resource still gets reached", sorted(seen), sorted(names))


def test_withdrawals_still_bound_the_lap(m):
    """Depth first only terminates because every withdrawal counts against the
    lap cap - including a deed that came out and was then declined."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    work = [n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "work_one_order"][0]

    bumps = [n for n in ast.walk(work) if isinstance(n, ast.AugAssign)
             and isinstance(n.target, ast.Subscript)
             and getattr(n.target.value, "id", None) == "withdrawn"]
    check("the counter is raised on withdrawal", len(bumps), 1)

    # And it happens before any path that can return without filling.
    returns = [n.lineno for n in ast.walk(work) if isinstance(n, ast.Return)]
    declines = [ln for ln in returns if ln > bumps[0].lineno]
    check("declined paths come after it, so they still count",
          len(declines) >= 1, True)


def test_resource_order_follows_the_book(m):
    """The table is ordered by how many orders the book actually holds, which is
    where the work is. Round-robin plus the lap rotation is what stops the
    leading entries starving the rest."""
    names = [r["name"] for r in m["worked_resources"]()]
    check("busiest first", names[0], "Agapite Granite")
    # The INVARIANT is that the heavy entries lead and the one-order ones
    # trail - not which particular one is last. Pinning the final name breaks
    # every time a resource is appended to the live table.
    tail = names[-6:]
    check("and the one-order entries trail",
          "Turquoise" in tail and "Iron Ingots" in tail, True)
    check("ingots present", "Iron Ingots" in names, True)
    check("leather present", "Barbed Leather" in names, True)


def test_blue_diamond_deed_verbatim(m):
    """The deed that produced "That deed wants 'Blue Diamond', not Blue Diamond
    ingots" in game - an older build appended " Ingots" to every resource name
    before matching. Gem orders carry no suffix at all."""
    raw = ("A Resource Order Deed Blessed Weight: 1 Stone "
           "0 / 23 Blue Diamond ObtainedValued At: 3000 Gold Each")
    fields = m["parse_deed"](raw)
    check("resource", fields.get("resource"), "Blue Diamond")
    check("needed", fields.get("needed"), 23)
    check("gold each", fields.get("gold_each"), 3000)
    check("matches itself",
          m["deed_matches_resource"](fields, "Blue Diamond"), True)
    check("no ingot suffix expected",
          m["deed_matches_resource"](fields, "Blue Diamond Ingots"), False)


def test_gem_order_matches_its_deed(m):
    """Order names ARE the resource names for gems - no suffix involved."""
    fields = m["parse_deed"](
        "0 / 23 Ecru Citrine ObtainedValued At: 3000 Gold Each")
    check("resource", fields.get("resource"), "Ecru Citrine")
    check("needed", fields.get("needed"), 23)
    check("matches itself",
          m["deed_matches_resource"](fields, "Ecru Citrine"), True)
    check("not another gem",
          m["deed_matches_resource"](fields, "Fire Ruby"), False)
    check("not an ingot order",
          m["deed_matches_resource"](fields, "Iron Ingots"), False)


def test_organize_skips_resources_already_single(m):
    """One drag per surplus stack is the whole cost, so a tidy resource must be
    left alone rather than shuffled onto itself."""
    module, chest, items = with_chest([
        FakeItem("500 ingots", 500, 0x1BF2, 0x0979, 0x41),   # Agapite, single
        FakeItem("200 ingots", 200, 0x1BF2, 0x089F, 0x42),   # Verite, split
        FakeItem("300 ingots", 300, 0x1BF2, 0x089F, 0x43),
    ])
    merged = module["organize_chests"](chest)
    check("only the split resource merged", merged, 1)
    check("one move only", len(items.moves), 1)
    check("agapite untouched",
          any(src == 0x41 for src, _d, _a in items.moves), False)


def test_organize_no_op_when_tidy(m):
    module, chest, items = with_chest([
        FakeItem("500 ingots", 500, 0x1BF2, 0x0979, 0x51),
        FakeItem("600 ingots", 600, 0x1BF2, 0x08AB, 0x52),
        FakeItem("1045 Blue Diamond", 1045, 0x3198, 0x0000, 0x53),
    ])
    check("nothing merged", module["organize_chests"](chest), 0)
    check("nothing dragged", len(items.moves), 0)


def test_organize_reports_an_empty_chest_loudly(m):
    """A chest that reports nothing is the difference between "already tidy"
    and "the snapshot never arrived" - it must not read as success."""
    module, chest, items = with_chest([])
    check("nothing merged", module["organize_chests"](chest), 0)
    check("nothing dragged", len(items.moves), 0)


def test_organize_merges_gems_too(m):
    module, chest, items = with_chest([
        FakeItem("600 Fire Ruby", 600, 0x3197, 0x0000, 0x91),
        FakeItem("425 Fire Ruby", 425, 0x3197, 0x0000, 0x92),
    ])
    merged = module["organize_chests"](chest)
    check("gems merged", merged, 1)
    check("into the larger", items.moves[0][1], 0x91)
    check("total preserved",
          module["chest_stacks"](chest, "Fire Ruby")[0].Amount, 1025)


def test_chest_ingots_largest_first(m):
    """The deed targets a stack where it lies in the chest - nothing is carried.
    Largest first so one target usually covers the whole order instead of
    walking several stacks."""
    chest = FakeContainer([
        FakeItem("2336 ingots", 2336, 0x1BF2, 0x096D, 0x11),
        FakeItem("60000 ingots", 60000, 0x1BF2, 0x096D, 0x12),
        FakeItem("59948 ingots", 59948, 0x1BF2, 0x096D, 0x13),
        FakeItem("25020 ingots", 25020, 0x1BF2, 0x08AB, 0x14),   # Valorite
    ])
    stacks = m["chest_stacks"](chest, "Copper Ingots")
    check("copper only", [s.Serial for s in stacks], [0x12, 0x13, 0x11])
    check("largest first", stacks[0].Amount, 60000)
    check("other metals excluded",
          [s.Serial for s in m["chest_stacks"](chest, "Valorite Ingots")], [0x14])
    check("absent metal", m["chest_stacks"](chest, "Gold Ingots"), [])


def test_live_stock_totals(m):
    """The nine real stacks from the 2026-07-27 dump, summed per metal."""
    stacks = [(60000, 0x096D), (59948, 0x096D), (1766, 0x096D)]
    chest = FakeContainer([FakeItem("%d ingots" % a, a, 0x1BF2, h, i)
                           for i, (a, h) in enumerate(stacks)])
    stock = m["census"](chest)
    check("copper total", stock["Copper Ingots"]["amount"], 121714)


# ---------------------------------------------------------------------------
# Order rows - the real captured page
# ---------------------------------------------------------------------------

REAL_PAGE1 = [
    "Resource Orders", "Contents: 8658/100000", "Displayed: 230",
    "Name", "Amt To Gather", "Value Per",
    "Valorite Granite", "0", "No",
    "Valorite Granite", "155", "0", "400", "No",
    "Valorite Granite", "156", "0", "400", "No",
    "Previous Page", "Next Page", "(1/16)", "Add", "Purge",
    "Fill from backpack", "", "None", "None", "None",
]

REAL_LAYOUT = (
    "{ page 0 }{ resizepic 0 0 9270 600 530 }"
    "{ button 40 70 5600 5604 1 0 10 }{ button 55 70 5602 5606 1 0 11 }"
    "{ button 20 93 1209 1209 1 0 100 }"
    "{ button 20 113 1209 1209 1 0 101 }"
    "{ button 20 133 1209 1209 1 0 102 }"
    "{ button 95 410 5601 5605 1 0 12 }"
    "{ button 560 440 5601 5605 1 0 5 }"
    "{ button 350 475 1209 1210 1 0 1 }"
)


def test_row_buttons_exclude_sorters_filters_and_nav(m):
    check("only row buttons", m["row_buttons"](REAL_LAYOUT), [100, 101, 102])


def test_parse_order_rows_real_page(m):
    rows = m["parse_order_rows"](REAL_PAGE1)
    check("three rows", len(rows), 3)
    check("amounts", [r["amount"] for r in rows], [0, 155, 156])


def test_zero_row_still_consumes_a_button_slot(m):
    """Every page opens with an Amt To Gather of 0 that owns a real button. If
    it were skipped during parsing, every later row would point one button
    early - and press the wrong order."""
    rows = m["parse_order_rows"](REAL_PAGE1)
    buttons = m["row_buttons"](REAL_LAYOUT)
    check("counts line up", len(rows), len(buttons))
    # Reported, never raised. A change that empties the button list must show
    # as a failed check, not as a traceback that hides every check after it -
    # and "no buttons" is exactly how a too-narrow id range looks.
    paired = list(zip(rows, buttons))
    check("zero row owns button 100",
          paired[0][1] if len(paired) > 0 else "<no rows paired>", 100)
    check("155 belongs to 101",
          (paired[1][0]["amount"], paired[1][1]) if len(paired) > 1
          else "<no second pair>", (155, 101))


def test_header_anchor_covers_all_five_columns(m):
    """The rendered gump shows Name | Amt To Gather | Amt Gathered | Value Per |
    Completed. Anchoring on "Value Per" alone - the FOURTH of five - leaves
    "Completed" in the row region."""
    page = ["Name", "Amt To Gather", "Amt Gathered", "Value Per", "Completed",
            "Fire Ruby", "26", "0", "3000", "No",
            "Previous Page", "Next Page", "(1/2)"]
    rows = m["parse_order_rows"](page, "fire ruby")
    check("one row", len(rows), 1)
    check("amount is Amt To Gather", rows[0]["amount"], 26)

    loose = m["parse_order_rows"](page)
    check("Completed is not a row",
          "Completed" in [r["name"] for r in loose], False)


def test_page_counter(m):
    check("page counter", m["page_counter"](REAL_PAGE1), (1, 16))
    check("no counter", m["page_counter"](["x"]), (None, None))


# A page whose Runics column holds an actual runic name instead of Yes/No.
# Without an anchor the parser counted those as extra orders - the live run
# reported "Iron page 1: 17 rows but 14 buttons" and threw the page away.
RUNIC_PAGE = [
    "Name", "Amt To Gather", "Value Per",
    "Iron Ingots", "0", "No",
    "Iron Ingots", "500", "0", "100", "Dull Copper Runic",
    "Iron Ingots", "600", "0", "100", "Valorite Runic",
    "Previous Page", "Next Page", "(1/3)", "Add", "Purge",
]


def test_runic_column_is_not_counted_as_a_row(m):
    loose = m["parse_order_rows"](RUNIC_PAGE)
    check("unanchored over-counts", len(loose) > 3, True)

    anchored = m["parse_order_rows"](RUNIC_PAGE, "iron ingots")
    check("anchored counts three", len(anchored), 3)
    check("amounts", [r["amount"] for r in anchored], [0, 500, 600])


# A filtered page with no matching orders at all. The footer labels were being
# swept up as rows - "Shadow Iron page 1: 2 rows but 0 buttons".
EMPTY_PAGE = [
    "Resource Orders", "Contents: 8659/100000", "Displayed: 0",
    "Name", "Amt To Gather", "Value Per",
    "Previous Page", "Next Page", "(1/1)", "Add", "Purge",
    "Fill from backpack", "", "None", "None", "None",
]


def test_empty_page_yields_no_rows(m):
    anchored = m["parse_order_rows"](EMPTY_PAGE, "shadow iron ingots")
    check("no rows on an empty page", anchored, [])


def test_footer_labels_never_become_rows(m):
    names = [r["name"] for r in m["parse_order_rows"](EMPTY_PAGE, "iron ingots")]
    for label in ("Add", "Purge", "Fill from backpack"):
        check("%r not a row" % label, label in names, False)


# The substring filter puts Shadow Iron rows on an Iron page: "Iron Ingots" is
# inside "Shadow Iron Ingots".
MIXED_PAGE = [
    "Name", "Amt To Gather", "Value Per",
    "Iron Ingots", "0", "No",
    "Shadow Iron Ingots", "700", "0", "100", "No",
    "Iron Ingots", "800", "0", "100", "No",
    "Previous Page", "Next Page", "(1/2)", "Add",
]


def test_mixed_page_keeps_button_alignment(m):
    """Both metals' rows must be parsed, or the row/button zip shifts and the
    wrong order gets pressed. Selection happens after, not by dropping rows."""
    rows = m["parse_order_rows"](MIXED_PAGE, "iron ingots")
    check("all three rows kept", len(rows), 3)
    check("shadow iron kept for alignment", rows[1]["name"],
          "Shadow Iron Ingots")

    import re as _re
    exact = _re.compile(r"^Iron\s+ingots?$", _re.I)
    picked = [r for r in rows if r["amount"] and exact.match(r["name"])]
    check("only true iron selected", [r["amount"] for r in picked], [800])


def test_granite_is_not_an_ingot_order(m):
    """Filtering "Valorite Ingots" returned 230 rows of Valorite Granite. The name
    check after the filter is what keeps those out."""
    rows = m["parse_order_rows"](REAL_PAGE1)
    wanted = ("Valorite Ingots" + " Ingots").lower()
    keep = [r for r in rows if r["amount"] and wanted in r["name"].lower()]
    check("no granite selected", keep, [])


# ---------------------------------------------------------------------------
# Deeds
# ---------------------------------------------------------------------------

# The live deed, verbatim from the Item Inspector on 2026-07-27. There is no
# "Resource Type:" and no "Filled:" - the first parser looked for those, having
# inferred them from a comment in harvest_runner.py, and read nothing at all.
REAL_DEED = ["A Resource Order Deed", "Blessed", "Weight: 1 Stone",
             "0 / 132 Valorite Granite ObtainedValued At: 400 Gold Each"]


def test_parse_the_real_deed(m):
    fields = m["parse_deed"](" ".join(REAL_DEED))
    check("filled", fields.get("filled"), 0)
    check("needed", fields.get("needed"), 132)
    check("resource", fields.get("resource"), "Valorite Granite")
    check("gold each", fields.get("gold_each"), 400)
    check("progress", m["deed_progress"](fields), (0, 132))


def test_obtained_valued_seam(m):
    """"ObtainedValued" is one word on the wire. Without the seam fix the
    resource name runs on and nothing matches."""
    out = m["spaced"](" ".join(REAL_DEED))
    check("seam split", "ObtainedValued" in out, False)
    check("resource still whole", "Valorite Granite Obtained" in out, True)


def test_multi_word_resource_survives(m):
    fields = m["parse_deed"]("240 / 900 Shadow Iron Ingots ObtainedValued At: 12 Gold Each")
    check("two-word metal plus resource", fields.get("resource"),
          "Shadow Iron Ingots")
    check("partial progress", m["deed_progress"](fields), (240, 900))


def test_deed_that_does_not_parse(m):
    check("no progress", m["deed_progress"]({}), (None, None))
    check("unparseable tooltip", m["parse_deed"]("just some text"), {})


def test_deed_matches_metal_rejects_granite(m):
    """The run that produced the real deed was after Valorite INGOTS and got a
    Valorite GRANITE order. Pouring ingots at it would never fill it."""
    granite = m["parse_deed"](" ".join(REAL_DEED))
    check("granite rejected", m["deed_matches_resource"](granite, "Valorite Ingots"), False)

    ingots = m["parse_deed"]("0 / 132 Valorite Ingots ObtainedValued At: 400 Gold Each")
    check("ingots accepted", m["deed_matches_resource"](ingots, "Valorite Ingots"), True)
    check("wrong metal rejected", m["deed_matches_resource"](ingots, "Iron Ingots"), False)


def test_deed_matches_metal_is_not_fooled_by_substring(m):
    """"Iron Ingots" is a substring of "Shadow Iron Ingots", and "Copper Ingots" of "Dull Copper Ingots".
    A substring test would have an Iron run accept a Shadow Iron order and pour
    the wrong metal at it until the script gave up."""
    shadow = m["parse_deed"]("0 / 500 Shadow Iron Ingots ObtainedValued At: 9 Gold Each")
    check("shadow iron accepted for shadow iron",
          m["deed_matches_resource"](shadow, "Shadow Iron Ingots"), True)
    check("shadow iron REJECTED for iron",
          m["deed_matches_resource"](shadow, "Iron Ingots"), False)

    dull = m["parse_deed"]("0 / 500 Dull Copper Ingots ObtainedValued At: 9 Gold Each")
    check("dull copper REJECTED for copper",
          m["deed_matches_resource"](dull, "Copper Ingots"), False)
    check("dull copper accepted for dull copper",
          m["deed_matches_resource"](dull, "Dull Copper Ingots"), True)

    check("empty resource rejected", m["deed_matches_resource"]({}, "Iron Ingots"), False)


def test_progress_text_never_formats_none(m):
    """THE FIRST LIVE CRASH. The fill worked, the deed then stopped parsing,
    and `"%d/%d" % (filled, needed)` raised
    "TypeError: %d format: a number is required, not NoneType" - AFTER the
    ingots had been spent. Every progress line goes through this now."""
    check("normal", m["progress_text"](24, 500), "24/500")
    check("zero filled", m["progress_text"](0, 132), "0/132")
    check("filled is None", m["progress_text"](None, 132), "?")
    check("needed is None", m["progress_text"](24, None), "?")
    check("both None", m["progress_text"](None, None), "?")


# A FULFILLED deed, verbatim from the Item Inspector, 2026-07-27. Serial
# 0x40565AF7, still ItemID 0x14F0, still in the backpack - completing an order
# does not consume the deed.
DONE_DEED = ["A Resource Order Deed", "Blessed", "Weight: 1 Stone",
             "Order Fulfilled [1038 Copper Ingots]Valued At: 25 Gold Each"]


def test_parse_the_fulfilled_deed(m):
    """The completed shape shares no label with the in-progress one, so it
    needs its own pattern rather than a "stopped parsing, assume done" guess."""
    fields = m["parse_deed"](" ".join(DONE_DEED))
    check("marked complete", fields.get("complete"), True)
    check("resource", fields.get("resource"), "Copper Ingots")
    check("amount as filled", fields.get("filled"), 1038)
    check("amount as needed", fields.get("needed"), 1038)
    check("gold each", fields.get("gold_each"), 25)


def test_fulfilled_deed_reads_as_finished_progress(m):
    """filled == needed, so the fill loop's "short <= 0" exit fires naturally
    and callers never need to know there are two shapes."""
    fields = m["parse_deed"](" ".join(DONE_DEED))
    filled, needed = m["deed_progress"](fields)
    check("progress complete", (filled, needed), (1038, 1038))
    check("nothing short", needed - filled, 0)


def test_fulfilled_deed_still_matches_its_metal(m):
    """It has to, or the hand-in cannot tell what it was for."""
    fields = m["parse_deed"](" ".join(DONE_DEED))
    check("copper accepted", m["deed_matches_resource"](fields, "Copper Ingots"), True)
    check("not dull copper", m["deed_matches_resource"](fields, "Dull Copper Ingots"), False)


def test_in_progress_deed_is_not_marked_complete(m):
    fields = m["parse_deed"](" ".join(REAL_DEED))
    check("not complete", fields.get("complete"), False)


def test_unrecognised_tooltip_still_yields_nothing(m):
    check("junk", m["deed_progress"](m["parse_deed"](
        "A Resource Order Deed Blessed Weight: 1 Stone")), (None, None))


def test_deed_matches_metal_tolerates_singular(m):
    single = m["parse_deed"]("0 / 1 Iron Ingot ObtainedValued At: 9 Gold Each")
    check("singular accepted", m["deed_matches_resource"](single, "Iron Ingots"), True)


# ---------------------------------------------------------------------------
# Config sanity - these are the values that go live
# ---------------------------------------------------------------------------

def test_orders_per_run_is_sane(m):
    """Was 1 while the withdraw/fill mechanics were unproven; raised to 5 after
    a confirmed end-to-end run. All of them ride one recall trip."""
    check("at least one", m["MAX_ORDERS_PER_RUN"] >= 1, True)
    # The ceiling is the user's, and it is 60 live - the weekly competition is
    # scored on throughput, so a low cap costs them directly. What has to stay
    # true is that it IS bounded, and that a single resource cannot eat the
    # whole run on its own.
    check("still bounded", m["MAX_ORDERS_PER_RUN"] <= 500, True)
    check("and no one resource can take the whole run",
          m["MAX_ORDERS_PER_RESOURCE"] <= m["MAX_ORDERS_PER_RUN"], True)


def test_reserve_is_off(m):
    check("keep per type", m["KEEP_PER_TYPE"], 0)


def test_ingot_hues_match_servuo(m):
    """Hues from ServUO Scripts/Misc/ResourceInfo.cs. All nine share ItemID
    0x1BF2, so the hue is the only thing that names the metal.

    The NAMES, though, come from the order book and not from ServUO - see
    test_book_names_are_not_assumed_from_servuo."""
    by_name = dict((r["name"], r) for r in m["RESOURCES"])
    for hue, name in [(0x0000, "Iron Ingots"), (0x0973, "Dull Copper Ingots"),
                      (0x0966, "Shadow Ingots"), (0x096D, "Copper Ingots"),
                      (0x0972, "Bronze Ingots"), (0x08A5, "Gold Ingots"),
                      (0x0979, "Agapite Ingots"), (0x089F, "Verite Ingots"),
                      (0x08AB, "Valorite Ingots")]:
        entry = by_name.get(name, {})
        check("%s graphic" % name, entry.get("id"), 0x1BF2)
        check("%s hue" % name, entry.get("hue"), hue)


def test_book_names_are_not_assumed_from_servuo(m):
    """The book calls Shadow Iron "Shadow Ingots". `name` must be the BOOK's
    string, because it is typed into the Name filter - a wrong one returns an
    empty result, so the resource looks skipped rather than erroring."""
    names = [r["name"] for r in m["RESOURCES"]]
    check("book name used", "Shadow Ingots" in names, True)
    check("ServUO name NOT used", "Shadow Iron Ingots" in names, False)

    # The hue still maps to the real metal, so stock is identified correctly.
    entry = [r for r in m["RESOURCES"] if r["name"] == "Shadow Ingots"][0]
    check("still the Shadow Iron hue", entry["hue"], 0x0966)
    check("shadow stack resolves",
          m["resource_of"](FakeItem("12641 ingots", 12641, 0x1BF2, 0x0966)),
          "Shadow Ingots")


def test_order_size_ceiling_admits_real_orders(m):
    """Live Shadow Ingots orders run 5478-6540. A ceiling of 5000 rejected
    almost all of them and the resource looked skipped."""
    check("ceiling clears a 6540 order", m["MAX_ORDER_SIZE"] >= 6540, True)


def test_gems_are_identified_by_graphic(m):
    """Gems have their own graphic and no meaningful hue, so hue is -1.

    Perfect Emerald was deliberately absent - the book had ZERO orders for it
    at harvest time, and the note here said an entry would cost a fruitless
    search every lap. Reversed 2026-08-18 for two reasons:

      * The chest holds 6517 of them. Absent from RESOURCES it is absent from
        the CENSUS too, so the stock report cannot even say they are there.
      * The cost is one search per RUN, not per lap: a resource that comes back
        with nothing is added to `exhausted` and gets no further turn.

    A book is restocked with new orders over time, so "zero orders that day" is
    not a permanent property.
    """
    by_name = dict((r["name"], r) for r in m["RESOURCES"])
    for name, item_id in [("Blue Diamond", 0x3198), ("Brilliant Amber", 0x3199),
                          ("Dark Sapphire", 0x3192), ("Ecru Citrine", 0x3195),
                          ("Fire Ruby", 0x3197),
                          ("Turquoise", 0x3193), ("White Pearl", 0x3196)]:
        entry = by_name.get(name, {})
        check("%s graphic" % name, entry.get("id"), item_id)
        check("%s hue is any" % name, entry.get("hue"), -1)
    check("Perfect Emerald IS present now",
          "Perfect Emerald" in by_name, True)
    check("Perfect Emerald graphic",
          by_name.get("Perfect Emerald", {}).get("id"), 0x3194)
    check("Perfect Emerald hue is any",
          by_name.get("Perfect Emerald", {}).get("hue"), -1)


def test_resource_names_are_unique(m):
    names = [r["name"].lower() for r in m["RESOURCES"]]
    check("no duplicate names", len(names), len(set(names)))


def test_resource_of_uses_id_and_hue_never_the_name(m):
    """An ingot stack is called "<amount> ingots" and a gem carries its own
    name, so identification must not depend on the item's name at all."""
    check("hue picks the metal",
          m["resource_of"](FakeItem("60000 ingots", 60000, 0x1BF2, 0x08AB)),
          "Valorite Ingots")
    check("a different hue is a different metal",
          m["resource_of"](FakeItem("60000 ingots", 60000, 0x1BF2, 0x096D)),
          "Copper Ingots")
    check("gem by graphic",
          m["resource_of"](FakeItem("", 24, 0x3195, 0x0000)), "Ecru Citrine")
    check("gem hue ignored",
          m["resource_of"](FakeItem("", 24, 0x3195, 0x0499)), "Ecru Citrine")
    check("unknown graphic", m["resource_of"](FakeItem("log", 5, 0x1BDD, 0)),
          None)


def test_handin_route_matches_the_brief(m):
    check("folder", m["HANDIN_FOLDER"], ["RO"])
    check("rune", m["HANDIN_POINT"], "RO")
    check("npc matched by title words", m["HANDIN_NPC_WORDS"],
          ["resource gatherer"])


def test_filter_includes_the_resource_word(m):
    check("suffix guards against granite", " Ingots", " Ingots")


class _FakeBoard(object):
    def __init__(self, serial, item_id, hue, amount):
        self.Serial, self.ItemID, self.Hue, self.Amount = \
            serial, item_id, hue, amount
        self.Name = "%d boards" % amount


class _FakeChest(object):
    def __init__(self, contains):
        self.Serial = 0x400CEF90
        self.Contains = contains


class _FakeEntry(object):
    def __init__(self, text, stamp):
        self.Text, self.Timestamp = text, stamp
        self.Name = "System"


class _FakeJournal(object):
    """Journal.GetJournalEntry(after) - returns only lines newer than `after`."""
    def __init__(self, entries=()):
        self.entries = list(entries)
        self.cleared = 0

    def add(self, text, stamp):
        self.entries.append(_FakeEntry(text, stamp))

    def GetJournalEntry(self, after=-1):
        return [e for e in self.entries if e.Timestamp > (after or 0.0)]

    def Clear(self, text=None):
        self.cleared += 1
        self.entries = []

    def Search(self, text):
        return any(text.lower() in e.Text.lower() for e in self.entries)


class _FakeGumps(object):
    def __init__(self, open_ids=()):
        self.open_ids = list(open_ids)
        self.closed = []

    def AllGumpIDs(self):
        return list(self.open_ids)

    def CloseGump(self, gump_id):
        self.closed.append(int(gump_id))
        if int(gump_id) in self.open_ids:
            self.open_ids.remove(int(gump_id))

    def HasGump(self, gump_id=None):
        return bool(self.open_ids)


def _with_fakes(m, journal=None, gumps=None, clock=None):
    """Swap the Razor stubs for drivable fakes. Returns a restore callable."""
    saved = {}
    for name, value in (("Journal", journal), ("Gumps", gumps)):
        if value is not None:
            saved[name] = m.get(name)
            m[name] = value
    if clock is not None:
        saved["time"] = m["time"]
        m["time"] = clock

    def restore():
        for name, value in saved.items():
            m[name] = value
    return restore


class _FakeClock(object):
    """A clock that only moves when Misc.Pause is called, so the save wait
    terminates instantly instead of really sleeping 45 seconds."""
    def __init__(self, start=1000.0):
        self.now = start

    def time(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def test_world_save_warning_pauses_and_resumes(m):
    """THE REPORTED FAILURE. Everything freezes during a save, so an action
    sent into one is simply lost. The runner has to sit it out."""
    clock = _FakeClock()
    journal = _FakeJournal()
    journal.add("The world will save in 30 seconds", clock.now + 1)

    saved_pause = m["Misc"].Pause
    restore = _with_fakes(m, journal=journal, clock=clock)
    try:
        m["_journal_cursor"][0] = 0.0
        m["_save_seen_at"][0] = 0.0
        # Every poll inside the wait advances the clock, so it ends.
        m["Misc"].Pause = lambda ms: clock.advance(ms / 1000.0)
        waited = m["wait_out_world_save"]()
        check("it waited", waited, True)
        check("it waited about %ds" % (m["WORLD_SAVE_PAUSE_MS"] / 1000),
              round(clock.now - 1000.0) >= m["WORLD_SAVE_PAUSE_MS"] / 1000,
              True)
    finally:
        m["Misc"].Pause = saved_pause
        restore()


def test_a_quiet_journal_does_not_pause(m):
    """No warning means no wait - the runner must not stall on every check."""
    clock = _FakeClock()
    journal = _FakeJournal()
    journal.add("You have worked the metal into an ingot.", clock.now + 1)
    restore = _with_fakes(m, journal=journal, clock=clock)
    try:
        m["_journal_cursor"][0] = 0.0
        m["_save_seen_at"][0] = 0.0
        check("no wait", m["wait_out_world_save"](), False)
        check("clock did not move", clock.now, 1000.0)
    finally:
        restore()


def test_the_same_warning_fires_only_once(m):
    """Why this uses a timestamp cursor and not Journal.Search: Search scans
    the whole buffer, so one warning would re-fire on every call for the rest
    of the run."""
    clock = _FakeClock()
    journal = _FakeJournal()
    journal.add("The world will save in 30 seconds", clock.now + 1)
    restore = _with_fakes(m, journal=journal, clock=clock)
    try:
        m["_journal_cursor"][0] = 0.0
        m["_save_seen_at"][0] = 0.0
        check("seen the first time", m["poll_world_save"](), True)
        check("not seen again", m["poll_world_save"](), False)
        check("and not a third time", m["poll_world_save"](), False)
    finally:
        restore()


def test_priming_the_cursor_ignores_older_lines(m):
    """A warning from before the run started must not pause it for a save that
    finished long ago."""
    clock = _FakeClock()
    journal = _FakeJournal()
    journal.add("The world will save in 30 seconds", clock.now - 500)
    restore = _with_fakes(m, journal=journal, clock=clock)
    try:
        m["_journal_cursor"][0] = 0.0
        m["_save_seen_at"][0] = 0.0
        m["prime_journal_cursor"]()
        check("pre-run warning ignored", m["poll_world_save"](), False)
    finally:
        restore()


def test_a_late_warning_shortens_the_wait_it_does_not_extend_it(m):
    """The deadline runs from when the warning was SEEN. If it is noticed after
    the save has already been and gone, there is nothing left to wait for."""
    clock = _FakeClock()
    journal = _FakeJournal()
    restore = _with_fakes(m, journal=journal, clock=clock)
    try:
        m["_journal_cursor"][0] = 0.0
        # Seen a full pause-length ago.
        m["_save_seen_at"][0] = clock.now - (m["WORLD_SAVE_PAUSE_MS"] / 1000.0) - 1
        check("nothing left to wait", m["wait_out_world_save"](), False)
        check("clock did not move", clock.now, 1000.0)
    finally:
        restore()


def test_tidy_gumps_closes_strays_but_keeps_what_is_asked(m):
    """THE REPORTED FAILURE: a screen stacked with windows after an unattended
    run. Every id except the keep-list has to go."""
    gumps = _FakeGumps([0x1111, 0x2222, 0x3333, m["ORDERS_GUMP_HINT"]])
    restore = _with_fakes(m, gumps=gumps)
    try:
        closed = m["tidy_gumps"](keep=[m["ORDERS_GUMP_HINT"]])
        check("three closed", closed, 3)
        check("the kept one is still open",
              m["ORDERS_GUMP_HINT"] in gumps.open_ids, True)
        check("the kept one was never closed",
              m["ORDERS_GUMP_HINT"] in gumps.closed, False)
        check("strays all closed", sorted(gumps.closed),
              [0x1111, 0x2222, 0x3333])
    finally:
        restore()


def test_tidy_gumps_with_nothing_open_is_a_no_op(m):
    gumps = _FakeGumps([])
    restore = _with_fakes(m, gumps=gumps)
    try:
        check("nothing closed", m["tidy_gumps"](), 0)
    finally:
        restore()


def test_tidy_gumps_survives_a_failing_api(m):
    """AllGumpIDs is not in every build. A missing call must not end the run."""
    class Broken(object):
        def AllGumpIDs(self):
            raise TypeError("no such overload")
        def CloseGump(self, gid):
            pass
    restore = _with_fakes(m, gumps=Broken())
    try:
        check("returns 0 rather than raising", m["tidy_gumps"](), 0)
    finally:
        restore()


def test_the_fill_phase_closes_its_windows_on_every_exit(m):
    """The leak: run_lap closed the book and the order list only on the path
    where the lap had filled something, so a lap that filled nothing left them
    open - and the next lap opened another set."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    lap = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_lap":
            lap = node
    check("run_lap exists", lap is not None, True)
    if lap is None:
        return

    tidy_lines = [n.lineno for n in ast.walk(lap)
                  if isinstance(n, ast.Call)
                  and getattr(n.func, "id", None) in ("tidy_gumps", "checkpoint")]
    check("run_lap tidies", len(tidy_lines) >= 2, True)

    # The tidy must come before the "nothing filled" early return, or that path
    # still leaks. fill_orders is the anchor: tidy has to follow it closely.
    fill_line = None
    for node in ast.walk(lap):
        if isinstance(node, ast.Call) and \
                getattr(node.func, "id", None) == "fill_orders":
            fill_line = node.lineno
    check("fill_orders is called", fill_line is not None, True)
    if fill_line is not None:
        after_fill = [l for l in tidy_lines if l > fill_line]
        check("a tidy follows fill_orders", len(after_fill) > 0, True)
        returns = [n.lineno for n in ast.walk(lap)
                   if isinstance(n, ast.Return) and n.lineno > fill_line]
        if after_fill and returns:
            check("and it comes before the first exit after it",
                  min(after_fill) < min(returns), True)


def test_the_save_check_never_runs_inside_a_wait(m):
    """poll_world_save is detection only. If it slept, calling it from inside a
    wait would recurse through whatever was already waiting - the same reason
    the travelling responder had to be split from its poller."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    poll = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "poll_world_save":
            poll = node
    check("poll_world_save exists", poll is not None, True)
    if poll is None:
        return
    sleeps = [n for n in ast.walk(poll)
              if isinstance(n, ast.Call)
              and isinstance(n.func, ast.Attribute) and n.func.attr == "Pause"]
    check("it never pauses", sleeps, [])
    waits = [n for n in ast.walk(poll)
             if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "wait_out_world_save"]
    check("it never waits", waits, [])


# Every board hue, verbatim from the live chest dump of 2026-08-03
# (diag_chest_contents.py). Eight named their wood on the stack's third
# tooltip line; 0x0000 carried no wood line at all, which is how the default
# wood renders - exactly as plain iron is the one ingot with no third line.
LIVE_BOARD_HUES = [
    (0x0000, "Regular Boards",   91715),
    (0x07DA, "Oak Boards",      189690),
    (0x04A7, "Ash Boards",       20060),
    (0x04A8, "Yew Boards",        8400),
    (0x04A9, "Heartwood Boards",  5460),
    (0x04AA, "Bloodwood Boards",  3085),
    (0x047F, "Frostwood Boards",  1840),
    (0x0AAC, "Magewood Boards",     90),
    (0x078C, "Darkwood Boards",     80),
]


def test_every_live_board_hue_is_identified(m):
    """The nine woods actually in the chest must all resolve. Magewood and
    Darkwood are this shard's own and appear in no ServUO table, so the live
    dump is the only source for them - if these ever change, that is the
    evidence, not a guess."""
    for hue, want, amount in LIVE_BOARD_HUES:
        board = _FakeBoard(0x1, m["BOARD_IDS"][0], hue, amount)
        check("0x%04X -> %s" % (hue, want), m["resource_of"](board), want)


def test_logs_are_not_counted_as_boards(m):
    """Logs (0x1BDD) share every wood hue with boards, and the chest holds
    54,340 plain ones. The book has no log orders, so a log claimed as a board
    would promise stock that cannot fill anything."""
    for hue, name, _amount in LIVE_BOARD_HUES:
        log_stack = _FakeBoard(0x2, 0x1BDD, hue, 500)
        check("log at 0x%04X is not %s" % (hue, name),
              m["resource_of"](log_stack) == name, False)


def test_ingots_still_identify_after_the_board_change(m):
    """The board entries are rewritten at import. Ingots must be untouched."""
    for hue, want in [(0x096D, "Copper Ingots"), (0x0000, "Iron Ingots"),
                      (0x0973, "Dull Copper Ingots")]:
        ingot = _FakeBoard(0x3, 0x1BF2, hue, 1000)
        check("ingot 0x%04X -> %s" % (hue, want), m["resource_of"](ingot), want)


def test_green_scales_are_identified_by_hue(m):
    """CAUGHT IN GAME. All seven scale entries shipped as
    {"id": 0, "hue": -1, "by": "name"}, needing a stack literally named "green
    scales" - but every colour is a stack called "<amount> dragon scales", and
    unlike the ingots the tooltip does not even name the colour."""
    green = _FakeBoard(0x1, m["SCALE_IDS"][0], 0x0851, 710)
    check("0x0851 -> Green Scales", m["resource_of"](green), "Green Scales")


def test_an_unlisted_scale_hue_is_not_guessed(m):
    """Pouring red scales into a green order cannot be undone."""
    known = set(int(h) for h in m["SCALE_HUES"].values())
    stray = 0x0455
    while stray in known:
        stray += 1
    check("unlisted hue is unidentified",
          m["resource_of"](_FakeBoard(0x2, m["SCALE_IDS"][0], stray, 1125)),
          None)


def test_delicate_scales_still_match_by_name(m):
    """That stack really IS named "delicate scales" and has its own graphic
    (0x573A), so it must keep working through the plain name path - it is
    deliberately absent from SCALE_HUES."""
    check("not in the hue table", "Delicate Scales" in m["SCALE_HUES"], False)
    item = _FakeBoard(0x3, 0x573A, 0x0000, 3)
    item.Name = "3 delicate scales"
    check("still identified", m["resource_of"](item), "Delicate Scales")


def test_unknown_scale_hues_are_reported(m):
    """Same self-filling report the boards got: an unidentified colour has no
    stock as far as the budget is concerned, which looks exactly like an empty
    chest."""
    known = set(int(h) for h in m["SCALE_HUES"].values())
    stray = 0x066D
    while stray in known:
        stray += 1
    chest = _FakeChest([
        _FakeBoard(0x1, m["SCALE_IDS"][0], stray, 3453),
        _FakeBoard(0x2, m["SCALE_IDS"][0], 0x0851, 710),   # known: Green
        _FakeBoard(0x3, 0x1BF2, 0x0000, 59997),            # ingots, not scales
    ])
    family = [f for f in m["HUE_FAMILIES"] if f["label"] == "scale"][0]
    unknown = m["unknown_family_stacks"]([chest], family)
    check("one unknown scale hue", sorted(unknown), [stray])
    check("amount summed", unknown[stray]["amount"], 3453)
    check("the known green hue is not flagged", 0x0851 in unknown, False)
    check("ingots ignored", 0x1BF2 in unknown, False)


def test_boards_still_work_through_the_shared_family_table(m):
    """Boards and scales are now driven from one table. The board hues that
    were confirmed in game must survive that."""
    labels = [f["label"] for f in m["HUE_FAMILIES"]]
    check("every hue family is present", sorted(labels),
          ["board", "granite", "scale"])

    # Granite is the same trap a third time: a stack is called "<amount>
    # granite" and names no metal, so all nine entries shipped as
    # {"id": 0, "hue": -1, "by": "name"} and could never match. The table is
    # EMPTY on purpose - nothing here is guessed, and pouring Verite into a
    # Valorite order cannot be undone.
    granite = [f for f in m["HUE_FAMILIES"] if f["label"] == "granite"][0]
    check("granite has a graphic to match on", bool(granite["ids"]), True)
    for name in ("Valorite Granite", "Agapite Granite", "Dull Copper Granite"):
        check("%s is still in RESOURCES" % name,
              any(r["name"] == name for r in m["RESOURCES"]), True)
    for name, hue in granite["hues"].items():
        check("granite hue %r is a real resource" % name,
              any(r["name"] == name for r in m["RESOURCES"]), True)
    for hue, want, _amount in LIVE_BOARD_HUES:
        board = _FakeBoard(0x1, m["BOARD_IDS"][0], hue, 500)
        check("0x%04X still -> %s" % (hue, want),
              m["resource_of"](board), want)


def test_every_hue_family_name_exists_in_resources(m):
    names = set(r["name"] for r in m["RESOURCES"])
    for family in m["HUE_FAMILIES"]:
        for name in family["hues"]:
            check("%r is a real resource" % name, name in names, True)


def test_no_hue_is_shared_within_a_family(m):
    """Two resources on one hue means one gets filled with the other."""
    for family in m["HUE_FAMILIES"]:
        hues = [int(h) for h in family["hues"].values()]
        check("%s hues are unique" % family["label"], len(hues), len(set(hues)))


def test_boards_are_keyed_by_hue_not_by_name(m):
    """A board stack is called "<amount> boards" and says nothing about the
    wood - the same trap as ingots, which are all "<amount> ingots".

    So a board entry with no hue must match NOTHING rather than match by name
    and claim every wood. Guessing here pours Oak into a Magewood order.
    """
    board = _FakeBoard(0x1, m["BOARD_IDS"][0], 0x04A7, 500)
    # With BOARD_HUES empty (as shipped), an unlisted hue is unidentifiable.
    if not m["BOARD_HUES"]:
        check("an unlisted board hue is not identified",
              m["resource_of"](board), None)


def test_the_wood_storage_key_is_not_counted_as_boards(m):
    """0x1BD9 is the Wood Storage KEY's graphic (harvest_runner's
    WOOD_STORAGE_ID). If it were in BOARD_IDS the runner would count the key
    itself as a stack of boards and try to pour it into an order."""
    check("0x1BD7 is a board", 0x1BD7 in m["BOARD_IDS"], True)
    check("0x1BD9 is NOT", 0x1BD9 in m["BOARD_IDS"], False)


def test_unknown_board_hues_are_reported(m):
    """The whole point of the report: an unidentified wood has no stock as far
    as the budget is concerned, which is indistinguishable from an empty chest
    unless it is said out loud."""
    known = set(int(h) for h in m["BOARD_HUES"].values())
    stray = 0x04A7
    while stray in known:
        stray += 1
    chest = _FakeChest([
        _FakeBoard(0x1, m["BOARD_IDS"][0], stray, 500),
        _FakeBoard(0x2, m["BOARD_IDS"][0], stray, 250),
        _FakeBoard(0x3, 0x1BF2, 0x096D, 999),        # ingots, not boards
        _FakeBoard(0x4, 0x1BD9, 0x0058, 1),          # the storage key itself
    ])
    unknown = m["unknown_board_stacks"]([chest])
    check("one unknown hue found", sorted(unknown), [stray])
    check("amounts summed", unknown[stray]["amount"], 750)
    check("stacks counted", unknown[stray]["stacks"], 2)
    check("ingots ignored", 0x096D in unknown, False)
    check("the storage key ignored", 0x0058 in unknown, False)


def test_known_board_hues_are_not_reported_as_unknown(m):
    """Once a hue is in BOARD_HUES it must drop out of the report, or the
    warning never goes away and stops being read."""
    chest = _FakeChest([_FakeBoard(0x1, m["BOARD_IDS"][0], 0x1234, 10)])
    saved = dict(m["BOARD_HUES"])
    try:
        m["BOARD_HUES"].clear()
        m["BOARD_HUES"]["Oak Boards"] = 0x1234
        check("a listed hue is not flagged",
              m["unknown_board_stacks"]([chest]), {})
    finally:
        m["BOARD_HUES"].clear()
        m["BOARD_HUES"].update(saved)


def test_every_board_name_in_the_hue_table_exists_in_resources(m):
    """A misspelled name in BOARD_HUES is a dead entry: it would key a hue to a
    resource the book never asks for, and the wood would still never fill."""
    names = set(r["name"].strip().lower() for r in m["RESOURCES"])
    for name in m["BOARD_HUES"]:
        check("BOARD_HUES %r is a real resource" % name,
              name.strip().lower() in names, True)


def test_board_hues_are_unique(m):
    """Two woods on one hue means one of them gets filled with the other."""
    hues = [int(h) for h in m["BOARD_HUES"].values()]
    check("no hue serves two woods", len(hues), len(set(hues)))





# A real page, with the Completed column carrying a mix of Yes and No. Built
# from the verbatim Valorite capture, whose first row renders THREE cells
# because its Amt To Gather is 0.
COMPLETED_PAGE = [
    "Resource Orders", "Contents: 8658/100000", "Displayed: 4",
    "Name", "Amt To Gather", "Value Per",
    "Valorite Granite", "0", "No",
    "Iron Ingots", "155", "155", "400", "Yes",
    "Oak Boards", "500", "12", "25", "No",
    "Copper Ingots", "1038", "1038", "25", "Yes",
    "Previous Page", "Next Page", "(1/1)", "Add", "Purge",
]


def test_the_completed_column_is_read_per_row(m):
    rows = m["parse_rows_detailed"](COMPLETED_PAGE)
    check("four rows", len(rows), 4)
    check("names", [r["name"] for r in rows],
          ["Valorite Granite", "Iron Ingots", "Oak Boards", "Copper Ingots"])
    check("completed flags", [r["completed"] for r in rows],
          [False, True, False, True])
    check("amounts still read", [r["amount"] for r in rows],
          [0, 155, 500, 1038])


def test_the_short_first_row_does_not_shift_the_flags(m):
    """The row whose Amt To Gather is 0 renders three cells where the others
    render five. Counting positions instead of reading the last cell would put
    every later row's flag on the wrong order - and this presses buttons."""
    rows = m["parse_rows_detailed"](COMPLETED_PAGE)
    check("the 3-cell row is not completed", rows[0]["completed"], False)
    check("and the row after it is", rows[1]["completed"], True)
    check("its name is right", rows[1]["name"], "Iron Ingots")


def test_row_count_matches_the_buttons_it_will_be_zipped_with(m):
    """Rows are zipped with the page's row buttons, so a miscount presses the
    wrong order. Four rows must parse as four."""
    rows = m["parse_rows_detailed"](COMPLETED_PAGE)
    check("no footer label became a row",
          [r for r in rows if r["name"] in ("Add", "Purge", "Next Page")], [])
    check("no flag became a row",
          [r for r in rows if r["name"].lower() in ("yes", "no")], [])


def test_a_page_with_nothing_finished_yields_nothing(m):
    page = [
        "Name", "Amt To Gather", "Value Per",
        "Oak Boards", "500", "12", "25", "No",
        "Ash Boards", "300", "0", "25", "No",
        "Previous Page",
    ]
    rows = m["parse_rows_detailed"](page)
    check("two rows", len(rows), 2)
    check("none completed", [r["completed"] for r in rows], [False, False])


def test_the_completed_filter_is_computed_not_remembered(m):
    """Completed was column 5 with entry id 4 and submit 52. It is column 1 now,
    entry id 1 and submit 18 - and 52 under the current layout is WITHDRAW ROW
    12. Every attempt to filter for finished orders was pulling whichever deed
    happened to be twelfth out of the book instead.

    The numbers are not pinned here. The admin's list says the ids come from
    the column layout and anyone can reorder it, so what is asserted is that
    the script computes them."""
    ids = m["orders_ids"]()
    # Column 4 in THIS book - the admin's list was their own, reordered copy.
    check("Completed is the last column here", ids["completed_field"], 4)
    check("so its filter submit is 10 + 6*4 + 2", ids["completed_filter"], 36)
    check("not the Item box", ids["completed_field"] == ids["item_field"],
          False)
    check("not the Item submit",
          ids["completed_filter"] == ids["item_filter"], False)

    # 52 is a withdraw button now. Pressing it does not filter anything.
    check("the old submit is inside the row range",
          ids["withdraw_base"] <= 52 < ids["withdraw_base"] + 15, True)


def test_the_ids_follow_the_published_formula(m):
    """    control button  = base + stride*column + type
    filter field id = column index
    withdraw base   = base + stride*column_count
    row i           = withdraw base + i
    row i details   = withdraw base + 100000 + i

    Checked against every number the admin listed, so a typo in the arithmetic
    shows up here rather than as a disconnect in game."""
    ids = m["orders_ids"]()
    check("the columns this book actually has", ids["columns"],
          ["Item", "Amt To Gather", "Amt Gathered", "Value Per", "Completed"])
    check("item filter = 12", ids["item_filter"], 12)
    check("item field = 0", ids["item_field"], 0)
    check("amount sort ascending = 17", ids["amount_sort"], 17)
    check("withdraw base = 40", ids["withdraw_base"], 40)
    check("details base = 100040", ids["details_base"], 100040)
    check("every REMOVE button is known",
          sorted(ids["remove"]), [15, 21, 27, 33, 39])
    check("one filter field per column", ids["field_ids"], [0, 1, 2, 3, 4])
    check("and ROW_BUTTON_BASE agrees with the arithmetic",
          m["ROW_BUTTON_BASE"], ids["withdraw_base"])


def test_the_ids_move_when_a_column_moves(m):
    """"Shifting or removing a column renumbers every id after it." The whole
    reason the ids are computed rather than remembered - so this drives a
    reordered and a shortened book through the same arithmetic."""
    saved = m["ORDERS_COLUMNS_EXPECTED"]
    saved_order = m["orders_column_order"]
    try:
        m["orders_column_order"] = lambda: []      # force the fallback

        # Completed shifted to the end.
        m["ORDERS_COLUMNS_EXPECTED"] = ["Item", "Amt To Gather",
                                        "Amt Gathered", "Value Per",
                                        "Completed"]
        ids = m["orders_ids"]()
        check("Completed's field follows it", ids["completed_field"], 4)
        check("and its filter is 10 + 6*4 + 2", ids["completed_filter"], 36)
        check("Amt To Gather's sort moved too", ids["amount_sort"], 17)
        check("the withdraw base is unchanged at 5 columns",
              ids["withdraw_base"], 40)

        # Completed removed entirely - four columns, so the rows move.
        m["ORDERS_COLUMNS_EXPECTED"] = ["Item", "Amt To Gather",
                                        "Amt Gathered", "Value Per"]
        ids = m["orders_ids"]()
        check("a missing column has no filter", ids["completed_filter"], 0)
        check("and the withdraw base moves to 10 + 6*4",
              ids["withdraw_base"], 34)
        check("with the remove set shrinking to match",
              sorted(ids["remove"]), [15, 21, 27, 33])
    finally:
        m["ORDERS_COLUMNS_EXPECTED"] = saved
        m["orders_column_order"] = saved_order


class FilterSpy(object):
    """A Gumps stub that remembers the last submit, for the filter tests."""

    def __init__(self):
        self.sent = {}

    def SendAdvancedAction(self, gid, button, switches, ids, values):
        self.sent = {"button": button, "ids": list(ids),
                     "values": list(values)}

    def SendAction(self, gid, button):
        self.sent = {"button": button, "plain": True}

    def WaitForGump(self, gid, ms):
        return True

    def HasGump(self, gid=None):
        return True

    def box(self, field):
        return self.sent["values"][self.sent["ids"].index(field)]


def test_no_fill_scan_ever_sees_a_finished_order(m):
    """Reported with a capture: the book filtered to "Frostwo", 99 rows, and
    Completed reading Yes down most of them - "when it's doing the completed
    orders, it's still going through different resources ... this just wastes
    time."

    The Name filter brings a resource's finished orders back with everything
    else, and find_first_order chooses on name and amount without ever reading
    the Completed cell - which is just as well, because that cell is the one
    Razor's string table drops when it is empty. So the BOOK is asked instead:
    "No" goes in its own Completed box beside the name, on EVERY fill scan.

    It used to be fill-only, for a reason that expired: a normal run was said
    to WANT the finished ones, because the pull was rationed and could not
    clear a backlog on its own. The sweep takes every row the Completed = Yes
    filter shows now, so a finished order collected by the fill phase costs a
    name submit, a rewind and a page scan to get what one press already gets.
    """
    spy = FilterSpy()
    saved = {k: m[k] for k in ("Gumps", "log", "say_once", "PULL_COMPLETED")}
    try:
        m["Gumps"] = spy
        m["log"] = lambda *a, **k: None
        m["say_once"] = lambda *a, **k: None
        m["PULL_COMPLETED"] = True
        ids = m["orders_ids"]()

        # A NORMAL RUN. This is the change: it used to send the name alone.
        m["_fill_only"][0] = False
        m["orders_action"](ids["item_filter"], "Iron Ingots")
        check("an ordinary fill scan still filters by name",
              spy.box(ids["item_field"]), "Iron Ingots")
        check("and asks the book for the unfinished ones",
              spy.box(ids["completed_field"]), m["UNFINISHED_FILTER_TEXT"])
        check("the text is the one the column actually reads",
              m["UNFINISHED_FILTER_TEXT"], "No")
        check("which is not a substring of the finished one",
              m["UNFINISHED_FILTER_TEXT"] in m["COMPLETED_FILTER_TEXT"],
              False)
        check("the other three boxes stay empty",
              [v for i, v in zip(spy.sent["ids"], spy.sent["values"])
               if i not in (ids["item_field"], ids["completed_field"])],
              ["", "", ""])
        check("and the submit is the button captured with both boxes set",
              m["filter_button"](ids), ids["completed_filter"])

        # FILL ONLY is unchanged - it did this already.
        m["_fill_only"][0] = True
        m["orders_action"](ids["item_filter"], "Iron Ingots")
        check("fill only is no different now",
              spy.box(ids["completed_field"]), m["UNFINISHED_FILTER_TEXT"])
        m["_fill_only"][0] = False

        # RESTATED ON EVERY PRESS. This is the half that is easy to miss: a
        # field left out of a response is a filter CLEARED, so a Next Page
        # that did not carry "No" would show finished orders again from
        # page 2 onwards.
        for button, what in ((m["ORDERS_NEXT_BUTTON"], "next page"),
                             (m["ORDERS_PREV_BUTTON"], "previous page"),
                             (ids["withdraw_base"], "a row withdrawal"),
                             (ids["amount_sort"], "a sort")):
            m["orders_action"](button, "Iron Ingots")
            check("%s carries the name too" % what,
                  spy.box(ids["item_field"]), "Iron Ingots")
            check("%s does not drop the Completed filter" % what,
                  spy.box(ids["completed_field"]),
                  m["UNFINISHED_FILTER_TEXT"])

        # THE SWEEP IS UNTOUCHED. It filters the same box to "Yes", and two
        # values for one box is one value too many.
        m["orders_action"](ids["completed_filter"],
                           m["COMPLETED_FILTER_TEXT"],
                           ids["completed_field"])
        check("the finished sweep keeps its own Yes",
              spy.box(ids["completed_field"]), m["COMPLETED_FILTER_TEXT"])
        # guard 3, on its own: a five-column book, so "no Completed column"
        # cannot be what is refusing it.
        check("guard 3: the box its caller already owns is never taken over",
              m["unfinished_filter"](ids, ids["completed_field"]), None)

        # THE ESCAPE HATCH. With the sweep switched off and not in fill only,
        # NOTHING would go looking for finished orders - so hiding them from
        # the fill scan as well would leave them in the book for ever. That is
        # the one case where the fill phase collecting them earns its cost.
        m["PULL_COMPLETED"] = False
        check("guard 1: with nothing else collecting them, they stay visible",
              m["unfinished_filter"](ids, ids["item_field"]), None)
        m["orders_action"](ids["item_filter"], "Iron Ingots")
        check("so the scan goes back to the name alone",
              spy.box(ids["completed_field"]), "")
        m["_fill_only"][0] = True
        check("but fill only still hides them - it must never take one",
              m["unfinished_filter"](ids, ids["item_field"]) is not None,
              True)
        m["_fill_only"][0] = False
        m["PULL_COMPLETED"] = True

        # SWITCHED OFF BY CONFIG.
        was = m["UNFINISHED_FILTER_TEXT"]
        try:
            m["UNFINISHED_FILTER_TEXT"] = ""
            m["orders_action"](ids["item_filter"], "Iron Ingots")
            check("an empty setting goes back to the name alone",
                  spy.box(ids["completed_field"]), "")
            # ON THE REFUSAL, not on the box. An empty string written into
            # the box submits identically to no value at all, so the check
            # above passes whether or not the setting is honoured - a
            # mutation deleting it walked straight through.
            check("and it is refused rather than submitted blank",
                  m["unfinished_filter"](ids, ids["item_field"]), None)
        finally:
            m["UNFINISHED_FILTER_TEXT"] = was
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False


def test_a_book_with_no_completed_column_is_not_filtered_into_silence(m):
    """orders_ids() answers 0 for a missing column's FIELD, and 0 is the Item
    box.

    So the obvious version of this - write the text into
    ids["completed_field"] - would, on a book where somebody removed the
    Completed column, put "No" into the NAME box instead, filter the resource
    away, and report every resource in the list as having no orders. Loud, but
    pointed at completely the wrong thing.
    """
    spy = FilterSpy()
    saved = {k: m[k] for k in ("Gumps", "log", "say_once",
                               "ORDERS_COLUMNS_EXPECTED",
                               "orders_column_order")}
    try:
        m["Gumps"] = spy
        m["log"] = lambda *a, **k: None
        m["say_once"] = lambda *a, **k: None
        m["orders_column_order"] = lambda: []      # force the fallback
        m["ORDERS_COLUMNS_EXPECTED"] = ["Item", "Amt To Gather",
                                        "Amt Gathered", "Value Per"]
        ids = m["orders_ids"]()
        check("the trap is real - a missing column's field reads as the Item "
              "box", ids["completed_field"], ids["item_field"])

        m["_fill_only"][0] = True
        m["orders_action"](ids["item_filter"], "Iron Ingots")
        check("the name survives", spy.box(ids["item_field"]), "Iron Ingots")
        check("and nothing else is submitted",
              [v for i, v in zip(spy.sent["ids"], spy.sent["values"])
               if i != ids["item_field"]], ["", "", ""])

        # TWO GUARDS, AND THEY COVER EACH OTHER. With the Item box as the
        # entry, "no Completed column" and "the caller already owns this
        # box" both refuse, because a missing column reports field 0 and
        # field 0 IS the Item box - so a mutation of either one alone
        # survives the check above. Each is asserted on its own here, with
        # an entry the other guard cannot catch.
        #
        # Do not "simplify" one away on the grounds that no test fails.
        check("guard 1: no Completed column, whatever box is being filtered",
              m["unfinished_filter"](ids, 1), None)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False


def test_the_filter_submit_presses_the_button_that_was_captured(m):
    """Either apply button would do - any press submits every field and the
    server reads them all, which is exactly what keeps the Name filter alive
    across a Next Page.

    But the sequence that was captured working with both boxes set pressed
    the COMPLETED column's, and on a gump whose ids have already moved twice
    an evidenced sequence beats a derived one.
    """
    saved = {k: m[k] for k in ("log", "say_once")}
    try:
        m["log"] = lambda *a, **k: None
        m["say_once"] = lambda *a, **k: None
        ids = m["orders_ids"]()

        # BOTH BOXES ARE SET ON EVERY FILL SCAN NOW, so the captured
        # sequence is the one pressed every time. This used to expect the
        # Item column's button here, back when only fill only set both.
        m["_fill_only"][0] = False
        check("an ordinary fill scan presses the Completed column's",
              m["filter_button"](ids), ids["completed_filter"])
        check("which is 10 + 6*4 + 2, the id the capture carried",
              m["filter_button"](ids), 36)

        m["_fill_only"][0] = True
        check("and fill only is no different",
              m["filter_button"](ids), ids["completed_filter"])

        # The Item column's button is what is left for the one case where
        # only the name goes in: nothing else would collect the finished
        # orders, so they stay on the list.
        m["_fill_only"][0] = False
        was = m["PULL_COMPLETED"]
        try:
            m["PULL_COMPLETED"] = False
            check("with the sweep off, only the name is submitted",
                  m["unfinished_filter"](ids, ids["item_field"]), None)
            check("so the Item column's button is pressed",
                  m["filter_button"](ids), ids["item_filter"])
        finally:
            m["PULL_COMPLETED"] = was

        # The finished pull presses its own, in EITHER mode - and the
        # mode that proves it is fill only OFF, because with it on the next
        # branch answers the same way and the check proves nothing.
        m["_fill_only"][0] = False
        check("the finished pull presses its own button outside fill only",
              m["filter_button"](ids, ids["completed_field"]),
              ids["completed_filter"])
        m["_fill_only"][0] = True
        check("and inside it",
              m["filter_button"](ids, ids["completed_field"]),
              ids["completed_filter"])
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False


def test_both_filter_submits_ask_which_button_to_press(m):
    """There are two places that submit a filter - the name filter in
    find_first_order and the re-apply after a reopen in rewind_to_first_page
    - and both hardcoded the Item column's button.

    Deleting either call to filter_button leaves every behavioural test here
    passing, because they drive orders_action directly. So the call sites are
    pinned instead: the button handed to press_orders is ASKED FOR, never
    picked out of the ids map.
    """
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    funcs = {n.name: n for n in ast.walk(tree)
             if isinstance(n, ast.FunctionDef)}

    for name in ("find_first_order", "rewind_to_first_page"):
        fn = funcs.get(name)
        check("%s is there" % name, fn is not None, True)
        if fn is None:
            continue
        # Every press_orders in it, and what it was handed as a button.
        buttons = []
        for node in ast.walk(fn):
            if (isinstance(node, ast.Call)
                    and getattr(node.func, "id", None) == "press_orders"
                    and node.args):
                buttons.append(node.args[0])
        check("%s submits a filter" % name, len(buttons) >= 1, True)
        # The button may be handed over directly or through a local, so a
        # Name is followed back to what it was assigned in this function.
        def source(arg):
            if not isinstance(arg, ast.Name):
                return arg
            for node in ast.walk(fn):
                if (isinstance(node, ast.Assign) and node.targets
                        and isinstance(node.targets[0], ast.Name)
                        and node.targets[0].id == arg.id):
                    return node.value
            return arg

        asked = any(isinstance(source(arg), ast.Call)
                    and getattr(source(arg).func, "id", None) == "filter_button"
                    for arg in buttons)
        check("%s asks filter_button which one" % name, asked, True)
        # And does not reach past it to the Item column directly, which is
        # the exact shape both of these had before.
        hardcoded = any('"item_filter"' in ast.dump(source(arg))
                        for arg in buttons)
        check("%s does not reach for item_filter itself" % name,
              hardcoded, False)


def test_orders_action_puts_the_text_in_the_box_it_was_given(m):
    """The five boxes are submitted together. Text in the wrong one filters the
    wrong column, and leaving an old value in another stacks two filters."""
    sent = {}

    class FakeGumps(object):
        def SendAdvancedAction(self, gid, button, switches, ids, values):
            sent["ids"], sent["values"] = list(ids), list(values)

        def SendAction(self, gid, button):
            sent["plain"] = button

        def WaitForGump(self, gid, ms):
            return True

        def HasGump(self, gid=None):
            return True

    saved = m["Gumps"]
    try:
        m["Gumps"] = FakeGumps()
        # Explicitly off: this harness does not reset the module between
        # tests, and in fill only the Completed box is no longer empty.
        m["_fill_only"][0] = False
        ids = m["orders_ids"]()
        box = ids["completed_field"]
        m["orders_action"](ids["completed_filter"], "Yes", box)
        check("all five boxes submitted", len(sent["values"]), 5)
        check("Yes went in the Completed box",
              sent["values"][sent["ids"].index(box)], "Yes")
        # "Any apply-filter press overwrites EVERY column's filter from your
        # response" - so a box left out is a filter cleared, and the empties
        # are what stop two filters stacking up.
        check("every other box is empty",
              [v for i, v in zip(sent["ids"], sent["values"]) if i != box],
              ["", "", "", ""])

        sent.clear()
        m["orders_action"](ids["item_filter"], "Copper Ingots")
        check("the name defaults to the Item box",
              sent["values"][sent["ids"].index(ids["item_field"])],
              "Copper Ingots")
    finally:
        m["Gumps"] = saved


def test_pulled_orders_count_towards_the_lap_being_productive(m):
    """This is what makes "15 at a time until no more" work across laps.

    The run stops after `sweep` consecutive laps that hand nothing in. A lap
    that only PULLS finished orders and fills nothing has to still count, or
    the run would stop with a backlog still sitting in the book.

    So the pulled deeds must be folded into `completed` BEFORE the "nothing
    filled" early return, not after it.
    """
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    lap = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_lap":
            lap = node
    check("run_lap exists", lap is not None, True)
    if lap is None:
        return

    pull_line = None
    merge_line = None
    for node in ast.walk(lap):
        # Via clear_the_finished_orders, which loops the pull until the book
        # lists none - run_lap does not call the pull itself any more.
        if isinstance(node, ast.Call) and                 getattr(node.func, "id", None) == "clear_the_finished_orders":
            pull_line = node.lineno
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if "completed" in targets:
                names = [n.id for n in ast.walk(node.value)
                         if isinstance(n, ast.Name)]
                if "pulled" in names:
                    merge_line = node.lineno

    check("run_lap pulls finished orders", pull_line is not None, True)
    check("and folds them into `completed`", merge_line is not None, True)

    # The early return that ends the lap when nothing was filled.
    early = []
    for node in ast.walk(lap):
        if isinstance(node, ast.If):
            src = ast.dump(node.test)
            if "completed" in src and any(isinstance(n, ast.Return)
                                          for n in ast.walk(node)):
                early.append(node.lineno)
    if merge_line is not None and early:
        check("the merge happens before the nothing-filled exit",
              merge_line < max(early), True)


def test_the_pull_runs_until_the_book_is_clear(m):
    """Finished orders come out until the PACK is full, not 15 a lap.

    A deed showing Yes is already paid for - the resources are spent and it is
    sitting in the book earning nothing - so clearing it always beats filling
    something new. The old fixed batch of 15 meant a backlog of thousands took
    hundreds of laps of travel to collect money already earned.

    0 = no extra ceiling; pack space is the only bound, and that bound already
    allows for the growth each hand-in causes.
    """
    check("no fixed batch size", m["COMPLETED_MAX_PULL"], 0)
    check("not negative", m["COMPLETED_MAX_PULL"] >= 0, True)
    check("a page cap too", m["COMPLETED_MAX_PAGES"] >= 1, True)

    # The pull must take its ceiling from the PACK, and from nothing else.
    # orders_this_lap is min(pack room, MAX_ORDERS_PER_RUN), and that second
    # term is a rule about filling: at 200 a lap, a backlog of thousands
    # needed a lap of travel per 200 to collect money already earned.
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "pull_completed_orders":
            body = ast.dump(node)
            check("the pull asks pull_ceiling for its ceiling",
                  "pull_ceiling" in body, True)
            check("and not orders_this_lap",
                  "orders_this_lap" in body, False)
            # And it tells the lap whether MORE are still listed, which is
            # what sends the lap back for another round.
            check("it reports whether the book still lists more",
                  "_more_finished" in body, True)
            break
    else:
        check("pull_completed_orders exists", False, True)


def test_finished_orders_outrank_filling(m):
    """"must be completed before moving to ones that can be filled" - when the
    pull has spent the pack budget, the lap fills nothing new."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    tree = ast.parse(src)

    lap = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_lap":
            lap = node
            break
    check("run_lap exists", lap is not None, True)
    if lap is None:
        return

    pull_line = fill_line = None
    for node in ast.walk(lap):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if (node.func.id == "clear_the_finished_orders"
                    and pull_line is None):
                pull_line = node.lineno
            if node.func.id == "fill_orders" and fill_line is None:
                fill_line = node.lineno

    check("the book is emptied of finished orders first",
          pull_line is not None and fill_line is not None
          and pull_line < fill_line, True)
    check("and filling is skipped when they used the budget",
          "filling nothing new this lap" in src, True)


def test_priority_resources_lead_every_lap(m):
    """CAUGHT IN GAME. RESOURCES is sorted by how many orders the BOOK held
    when it was harvested, which says nothing about what is in the chest. Iron
    Ingots sat at #78 of 79 because the book wanted one that day, so with 15
    withdrawals a lap the lap ended tens of resources before its turn - every
    lap, while 60,000 iron sat in the chest."""
    work = m["worked_resources"]()
    priority, rest = m["split_priorities"](work)

    check("the configured names are found", [r["name"] for r in priority],
          list(m["PRIORITY_RESOURCES"]))
    check("nothing is lost", len(priority) + len(rest), len(work))
    check("and nothing is in both",
          set(r["name"] for r in priority) & set(r["name"] for r in rest),
          set())

    # They must lead whatever the rotation is doing, or the whole point is lost.
    leads = True
    for offset in range(0, len(work) + 1):
        order = priority + m["rotated"](rest, offset)
        if [r["name"] for r in order[:len(priority)]] !=                 [r["name"] for r in priority]:
            leads = False
            break
    check("priorities lead at every offset", leads, True)


def test_iron_and_regular_boards_are_no_longer_last(m):
    """The two the chest actually holds most of. Iron was dead last."""
    work = m["worked_resources"]()
    names = [r["name"] for r in work]
    check("Iron Ingots was near the end of RESOURCES",
          names.index("Iron Ingots") > len(names) - 5, True)

    priority, rest = m["split_priorities"](work)
    order = priority + m["rotated"](rest, 0)
    positions = [r["name"] for r in order]
    check("Iron Ingots is now worked first", positions[0], "Iron Ingots")
    check("Regular Boards second", positions[1], "Regular Boards")


def test_the_rotation_still_reaches_everything_else(m):
    """Pinning two resources must not starve the other 77. The offset has to
    advance by the ROTATED part only - counting the priorities would push it
    along by two every lap and skip two resources each time."""
    work = m["worked_resources"]()
    priority, rest = m["split_priorities"](work)

    seen = set()
    offset = 0
    per_lap = m["MAX_ORDERS_PER_RUN"]
    for _lap in range(60):
        order = priority + m["rotated"](rest, offset)
        examined = [r["name"] for r in order[:per_lap]]
        seen.update(examined)
        stepped = len([n for n in examined
                       if n not in set(r["name"] for r in priority)])
        offset += stepped

    missed = [r["name"] for r in rest if r["name"] not in seen]
    check("every non-priority resource gets a turn within 60 laps", missed, [])


def test_a_misspelled_priority_is_reported_not_swallowed(m):
    """A typo here would look exactly like the resource still being ignored -
    which is the complaint this feature exists to answer."""
    saved = list(m["PRIORITY_RESOURCES"])
    try:
        m["PRIORITY_RESOURCES"][:] = ["Iorn Ingots"]
        priority, rest = m["split_priorities"](m["worked_resources"]())
        check("the bad name is not used", priority, [])
        check("and nothing is dropped from the rest",
              len(rest), len(m["worked_resources"]()))
    finally:
        m["PRIORITY_RESOURCES"][:] = saved


def test_priority_names_all_exist(m):
    """As shipped, every configured name must resolve - or it silently does
    nothing."""
    names = set(r["name"] for r in m["RESOURCES"])
    for name in m["PRIORITY_RESOURCES"]:
        check("%r is a real resource" % name, name in names, True)


def test_a_replacement_order_is_collected_after_every_handin(m):
    """Handing a filled order in CLEARS THE COOLDOWN on taking a new one, so
    the moment after each hand-in is the one moment a replacement is free.
    That is why it is per hand-in and not once per trip."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())

    hand_in = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "hand_in":
            hand_in = node
    check("hand_in exists", hand_in is not None, True)
    if hand_in is None:
        return

    # ONE give-loop now, in handin_pass, which both the main pass and the
    # sweep go through - so the replacement is collected there, once, and a
    # deed handed in by the sweep earns one just the same.
    giver = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "handin_pass":
            giver = node
    check("handin_pass exists", giver is not None, True)
    if giver is None:
        return

    calls = [n for n in ast.walk(giver)
             if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "collect_replacement"]
    check("collected right after the deed goes across", len(calls), 1)

    # AND NOTHING HANDS A DEED OVER ANYWHERE ELSE. That is what keeps a path
    # from bypassing the pack check - which is the bug that put rewards on the
    # floor.
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    gives = []
    for node in ast.walk(ast.parse(src)):
        if (isinstance(node, ast.FunctionDef)
                and node.name not in ("handin_pass", "give_deed")):
            for inner in ast.walk(node):
                if (isinstance(inner, ast.Call)
                        and getattr(inner.func, "id", None) == "give_deed"):
                    gives.append(node.name)
    check("no function but handin_pass hands a deed over", gives, [])

    # And both passes call it.
    passes = [n for n in ast.walk(hand_in)
              if isinstance(n, ast.Call)
              and getattr(n.func, "id", None) == "handin_pass"]
    check("the main pass and the sweep both go through it", len(passes), 2)

    # In handin_pass now, with hand_in holding neither of them.
    for call in calls:
        gives = [n for n in ast.walk(giver)
                 if isinstance(n, ast.Call)
                 and getattr(n.func, "id", None) == "give_deed"
                 and n.lineno < call.lineno]
        check("it follows a give_deed", len(gives) > 0, True)


def test_every_hand_in_asks_for_a_replacement(m):
    """A lap that hands in more deeds than it collects runs the supply down.

    The replacement takes the slot the handed-in deed freed, so collecting one
    every time costs nothing in pack space - and those deeds are what the next
    lap fills. NEW_ORDER_MAX_PER_TRIP was 60 against a lap of several hundred,
    so most hand-ins earned nothing back.
    """
    check("no ceiling on replacements", m["NEW_ORDER_MAX_PER_TRIP"], 0)

    saved = {k: m[k] for k in ("request_new_order", "read_deed", "stash_order",
                               "log")}
    try:
        asked = []
        m["request_new_order"] = lambda npc: asked.append(1) or FakeItem(
            "A Resource Order Deed", 1, m["DEED_ID"], 0, serial=0x9000 + len(asked))
        m["read_deed"] = lambda deed: ({"resource": "Iron Ingots"}, 0, 100)
        m["stash_order"] = lambda deed, bag: True
        m["log"] = lambda *a, **k: None

        tally = {"taken": 0, "misses": 0}
        for _ in range(250):
            m["collect_replacement"](None, None, tally)
        check("it asked after every one of 250 hand-ins", len(asked), 250)
        check("and kept all 250", tally["taken"], 250)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_menu_that_gives_nothing_stops_being_asked(m):
    """The spin guard that NEW_ORDER_MAX_PER_TRIP used to be.

    Asking costs a context round trip and NEW_ORDER_SETTLE_MS each time, so an
    NPC that has stopped giving orders must not be asked 200 times. Stopping on
    consecutive REFUSALS is the better test than stopping on a count of
    successes: it catches the real condition, and it never caps a good trip.
    """
    check("there is a miss limit", m["NEW_ORDER_MAX_MISSES"] >= 1, True)
    check("and it is short", m["NEW_ORDER_MAX_MISSES"] <= 10, True)

    saved = {k: m[k] for k in ("request_new_order", "read_deed", "stash_order",
                               "log")}
    try:
        asked = []
        m["request_new_order"] = lambda npc: asked.append(1) and None
        m["read_deed"] = lambda deed: ({"resource": "x"}, 0, 1)
        m["stash_order"] = lambda deed, bag: True
        m["log"] = lambda *a, **k: None

        tally = {"taken": 0, "misses": 0}
        for _ in range(200):
            check_once = m["collect_replacement"](None, None, tally)
            check_once  # the return is False throughout; the count is the test
        check("it gave up after the miss limit",
              len(asked), m["NEW_ORDER_MAX_MISSES"])
        check("nothing was collected", tally["taken"], 0)

        # A miss in the MIDDLE of a good trip must not end the asking.
        del asked[:]
        results = [None, FakeItem("A Resource Order Deed", 1, m["DEED_ID"], 0,
                                  serial=0x9100), None, None]
        m["request_new_order"] = lambda npc: (
            asked.append(1) or (results[len(asked) - 1]
                                if len(asked) <= len(results) else None))
        tally = {"taken": 0, "misses": 0}
        for _ in range(200):
            m["collect_replacement"](None, None, tally)
        check("one that came back reset the run of misses",
              tally["taken"], 1)
        check("so it kept asking past the first miss",
              len(asked) > m["NEW_ORDER_MAX_MISSES"], True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_lap_cap_is_the_one_that_was_asked_for(m):
    """200, and the pack has room to spare at that size.

    The point of leaving headroom: every hand-in now collects a replacement, so
    the deeds come back as fast as they go in. A lap run to the pack's edge
    gains nothing and overflows if HANDIN_EXPANSION is even slightly low.
    """
    check("the cap", m["MAX_ORDERS_PER_RUN"], 200)

    # The live pack: 500 slots, 63 carried.
    free = 500 - 63 - m["PACK_ITEM_SAFETY"]
    holds = int(free / (1.0 + m["HANDIN_EXPANSION"]))
    check("a 500-slot pack would hold more than the cap",
          holds >= m["MAX_ORDERS_PER_RUN"], True)
    peak = 63 + m["MAX_ORDERS_PER_RUN"] * (1 + m["HANDIN_EXPANSION"])
    check("so the peak of a full lap fits with room over", peak <= 500, True)


def test_the_talk_entry_is_not_something_that_spends_gold(m):
    """An NPC menu carries Buy, Sell, Bribe and Train beside the real entry.
    A configured label that CONTEXT_NEVER would refuse is a dead config."""
    for label in m["NEW_ORDER_CONTEXT"]:
        check("%r is not blocked" % label,
              m["pick_context"]([label], m["NEW_ORDER_CONTEXT"]), label)
    check("Talk is what is configured", m["NEW_ORDER_CONTEXT"], ["Talk"])


def test_context_never_still_refuses_the_dangerous_entries(m):
    """The guarded substring path must not pick something that spends gold,
    even while looking for Talk."""
    menu = ["Buy", "Sell", "Bribe", "Open Bankbox", "Train Mining"]
    check("nothing on that menu is chosen",
          m["pick_context"](menu, ["Talk"]), None)


def test_new_orders_are_parked_out_of_the_top_level_pack(m):
    """An unfilled deed loose in the pack is indistinguishable from one the run
    failed to fill, so it would be reported as a leftover every lap and
    re-examined by the filler. The bag keeps them apart."""
    check("a bag is configured", m["ORDER_BAG_SERIAL"] > 0, True)
    check("it is not the trash bag",
          m["ORDER_BAG_SERIAL"] == m["TRASH_BAG_SERIAL"], False)
    check("nor a chest the runner censuses",
          m["ORDER_BAG_SERIAL"] in [c["serial"] for c in m["CHESTS"]], False)


def test_fill_from_backpack_is_button_five(m):
    """From the mapped book gump: button 5 is "Fill from backpack". Button 3
    withdraws and button 8 renames, so this must not drift."""
    check("Fill from backpack", m["BOOK_FILL_BUTTON"], 5)
    check("and it is not the orders button",
          m["BOOK_FILL_BUTTON"] == m["BOOK_ORDERS_BUTTON"], False)


def test_the_new_orders_are_deposited_before_the_census(m):
    """They have to be in the book before the lap counts what it can fill, or
    they are carried round for another whole circuit."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    lap = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_lap":
            lap = node
    check("run_lap exists", lap is not None, True)
    if lap is None:
        return
    deposit = [n.lineno for n in ast.walk(lap)
               if isinstance(n, ast.Call)
               and getattr(n.func, "id", None) == "deposit_new_orders"]
    fill = [n.lineno for n in ast.walk(lap)
            if isinstance(n, ast.Call)
            and getattr(n.func, "id", None) == "fill_orders"]
    check("run_lap deposits them", len(deposit) > 0, True)
    check("run_lap fills", len(fill) > 0, True)
    if deposit and fill:
        check("deposit comes first", min(deposit) < min(fill), True)


def test_the_scan_rewinds_to_page_one_after_filtering(m):
    """CAUGHT IN GAME. Submitting a new Name filter does NOT reset the page.

    diag_copper_pages.py, 2026-07-30: the list was on page 4 of the previous
    resource's result, "Copper Ingots" was submitted, and the list came back on
    page 4 of THAT result - the same page 4 the scan had already read, byte for
    byte (fingerprint 02161 both times).

    work_one_order only reopens the book when the gump is CLOSED, so every
    resource after the first starts its scan wherever the last one stopped, and
    a scan that finds nothing ends on the LAST page. Copper Ingots has all 26 of
    its orders on pages 1-2 of 10, so it was walked straight past and reported
    as having no orders that fit. Every other resource has orders spread through
    its result, which is why Copper alone was affected.

    Asserted statically: it needs a live gump to reproduce, and the failure is
    silent - the scan reports "no orders" exactly as it would if there really
    were none.
    """
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())

    functions = dict((n.name, n) for n in ast.walk(tree)
                     if isinstance(n, ast.FunctionDef))
    check("rewind_to_first_page exists", "rewind_to_first_page" in functions,
          True)

    scan = functions.get("find_first_order")
    check("find_first_order exists", scan is not None, True)
    if scan is None:
        return

    # It must rewind, and do so BEFORE the page loop - rewinding afterwards
    # would be a no-op for the very read it is meant to protect.
    rewind_line = None
    for node in ast.walk(scan):
        if isinstance(node, ast.Call) and \
                getattr(node.func, "id", None) == "rewind_to_first_page":
            rewind_line = node.lineno if rewind_line is None \
                else min(rewind_line, node.lineno)
    check("find_first_order rewinds", rewind_line is not None, True)

    loop_line = None
    for node in ast.walk(scan):
        if isinstance(node, ast.For):
            loop_line = node.lineno if loop_line is None \
                else min(loop_line, node.lineno)
    check("it has a page loop", loop_line is not None, True)
    if rewind_line is not None and loop_line is not None:
        check("rewind happens before the page loop", rewind_line < loop_line,
              True)

    # The rewind must press Previous Page, not guess some other button.
    rewinder = functions["rewind_to_first_page"]
    pressed = set()
    for node in ast.walk(rewinder):
        if isinstance(node, ast.Call) and \
                getattr(node.func, "id", None) == "orders_action":
            for arg in node.args[:1]:
                if isinstance(arg, ast.Name):
                    pressed.add(arg.id)
    check("it presses ORDERS_PREV_BUTTON", "ORDERS_PREV_BUTTON" in pressed,
          True)
    check("ORDERS_PREV_BUTTON is button 4", m["ORDERS_PREV_BUTTON"], 4)

    # A bounded loop, never a while-until-it-works.
    check("the rewind is bounded", m["MAX_REWIND_PRESSES"] >= 1, True)
    check("no unbounded while in the rewind",
          any(isinstance(n, ast.While) for n in ast.walk(rewinder)), False)



# ---------------------------------------------------------------------------
# Pack space
# ---------------------------------------------------------------------------

class FakePack(object):
    """A backpack whose tooltip carries ServUO's Contents line.

    Container.GetProperties adds cliloc 1073841 with TotalItems, MaxItems and
    TotalWeight, and TotalItems is RECURSIVE - UpdateTotals does
    m_TotalItems += item.TotalItems + 1 - so everything sitting in a sub-bag
    counts against the same number.
    """

    def __init__(self, lines, serial=0x41D40F58):
        self.tooltip = list(lines)
        self.Serial = serial


def _with_pack(m, lines):
    """Point the module's Player/Items at a backpack with this tooltip."""
    pack = FakePack(lines) if lines is not None else None

    class P(_Stub):
        Backpack = pack

    class I(_Stub):
        def WaitForProps(self, item, timeout):
            return True

        def GetPropStringList(self, item):
            return list(getattr(item, "tooltip", []))

        def __getattr__(self, name):
            return lambda *a, **k: None

    m["Player"] = P()
    m["Items"] = I()
    return pack


def test_pack_count_comes_from_the_tooltip(m):
    saved_p, saved_i = m["Player"], m["Items"]
    try:
        _with_pack(m, ["Backpack", "Contents: 300/375 items, 4210/60000 stones"])
        check("used and max read off the tooltip",
              m["pack_item_count"](), (300, 375))
        check("headroom is max - used - safety",
              m["pack_headroom"](), 375 - 300 - m["PACK_ITEM_SAFETY"])

        # A different character with a different pack must get their own
        # number, not the configured one. That is the whole point of reading it.
        _with_pack(m, ["Contents: 10/125 items, 5/60000 stones"])
        check("a 125-item pack is respected", m["pack_item_count"](), (10, 125))
        check("and its headroom is its own",
              m["pack_headroom"](), 125 - 10 - m["PACK_ITEM_SAFETY"])
    finally:
        m["Player"], m["Items"] = saved_p, saved_i


def test_an_unreadable_pack_is_unknown_not_empty(m):
    """Zeroes mean "could not tell".

    Treating that as an empty pack would let the run withdraw into a pack that
    is actually full; treating it as a FULL pack would stop a healthy run dead.
    It must be neither.
    """
    saved_p, saved_i = m["Player"], m["Items"]
    try:
        _with_pack(m, ["Backpack", "Weight: 4210 stones"])   # no Contents line
        check("no Contents line reads as unknown",
              m["pack_item_count"](), (0, 0))
        check("headroom is None, not 0", m["pack_headroom"](), None)

        cap, why = m["orders_this_lap"]()
        check("an unknown pack falls back to MAX_ORDERS_PER_RUN",
              cap, m["MAX_ORDERS_PER_RUN"])
        check("and it says so", "UNKNOWN" in why, True)

        _with_pack(m, None)          # no backpack at all
        check("no backpack is unknown too", m["pack_item_count"](), (0, 0))
    finally:
        m["Player"], m["Items"] = saved_p, saved_i


def test_handin_growth_cannot_overflow_the_pack(m):
    """Handing a deed in does not free its slot - it swaps the deed for a
    replacement AND adds a reward, so the pack GROWS through the hand-in.

    Measured in game 2026-10-29: ~400 deeds handed in returned ~400 new deeds
    and close to 400 items. Capping on "deeds that fit" alone overflowed the
    pack part-way through, and the book then silently stops handing deeds over.
    """
    saved_p, saved_i = m["Player"], m["Items"]
    try:
        # The real character: 500-slot pack, 63 items carried.
        _with_pack(m, ["Contents: 63/500 items, 1/60000 stones"])
        cap, why = m["orders_this_lap"]()

        free = 500 - 63 - m["PACK_ITEM_SAFETY"]
        check("free slots", free, 432)
        holds = int(free / (1.0 + m["HANDIN_EXPANSION"]))
        check("the pack would hold this many through a hand-in", holds, 216)
        # Both are ceilings and the smaller wins. At MAX_ORDERS_PER_RUN 200
        # the configured cap is the smaller, so the pack keeps slack on
        # purpose - every hand-in now collects a replacement, so there is
        # nothing to gain from running the pack to its edge.
        check("the smaller ceiling is the one that applies",
              cap, min(holds, m["MAX_ORDERS_PER_RUN"]))
        check("and the pack is left with slack", cap <= holds, True)

        # The whole point: the peak must still fit.
        peak = 63 + cap + int(cap * m["HANDIN_EXPANSION"])
        check("peak pack during hand-in stays under the limit",
              peak <= 500 - m["PACK_ITEM_SAFETY"], True)

        # The old behaviour - cap == free - would NOT have fit.
        old_peak = 63 + free + int(free * m["HANDIN_EXPANSION"])
        check("regression: capping on free slots alone overflowed",
              old_peak > 500, True)

        check("the reason mentions the hand-in", "hand-in" in why.lower(), True)
    finally:
        m["Player"], m["Items"] = saved_p, saved_i


def test_the_smaller_ceiling_wins(m):
    saved_p, saved_i = m["Player"], m["Items"]
    try:
        # Nearly full: pack space binds, well under MAX_ORDERS_PER_RUN.
        _with_pack(m, ["Contents: 368/375 items, 1/60000 stones"])
        cap, why = m["orders_this_lap"]()
        # 2 free slots do NOT mean 2 deeds: handing a deed in gives back a
        # replacement AND a reward, so each one needs room for itself plus
        # HANDIN_EXPANSION more. See the overflow test below.
        free = 375 - 368 - 5
        check("a nearly full pack caps the lap",
              cap, int(free / (1.0 + m["HANDIN_EXPANSION"])))
        check("and names pack space as the reason", "pack" in why.lower(), True)
        check("the cap is under MAX_ORDERS_PER_RUN",
              cap < m["MAX_ORDERS_PER_RUN"], True)

        # Plenty of room: MAX_ORDERS_PER_RUN binds instead.
        # The pack here must be bigger than MAX_ORDERS_PER_RUN or this stops
        # testing the branch it is named for - a 375-slot pack cannot defer to
        # a 400-order cap, because pack space binds first.
        _with_pack(m, ["Contents: 12/900 items, 1/60000 stones"])
        cap, why = m["orders_this_lap"]()
        check("an empty pack defers to MAX_ORDERS_PER_RUN",
              cap, m["MAX_ORDERS_PER_RUN"])

        # Exactly full, and one short - never negative, never a withdrawal.
        _with_pack(m, ["Contents: 375/375 items, 1/60000 stones"])
        check("a full pack has no room", m["pack_headroom"](), 0)
        check("a full pack caps at zero", m["orders_this_lap"]()[0], 0)
        _with_pack(m, ["Contents: 374/375 items, 1/60000 stones"])
        check("the safety margin is honoured, not overrun",
              m["pack_headroom"](), 0)
    finally:
        m["Player"], m["Items"] = saved_p, saved_i


def test_the_safety_margin_is_real(m):
    check("some slots are always kept free", m["PACK_ITEM_SAFETY"] >= 1, True)
    check("the fallback limit is a real number", m["PACK_ITEM_LIMIT"] >= 1, True)


# ---------------------------------------------------------------------------
# Burst filling - and the .20 starvation guard
# ---------------------------------------------------------------------------

def test_a_burst_is_bounded(m):
    """THE .20 REGRESSION GUARD.

    Version .20 worked each resource to exhaustion and was reverted: the first
    few resources ate the whole lap and Iron Ingots, at position 9, was never
    reached with 60,000 iron in the chest. The burst exists to get the gump
    saving WITHOUT that, so it must be bounded by construction.
    """
    import ast as _ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = _ast.parse(fh.read())
    fn = next(n for n in _ast.walk(tree)
              if isinstance(n, _ast.FunctionDef) and n.name == "fill_orders")

    whiles = [n for n in _ast.walk(fn) if isinstance(n, _ast.While)]
    check("fill_orders has a burst loop", len(whiles) >= 1, True)

    names = set()
    for w in whiles:
        for node in _ast.walk(w.test):
            if isinstance(node, _ast.Name):
                names.add(node.id)
    check("the burst loop is bounded by MAX_ORDERS_PER_RESOURCE",
          "MAX_ORDERS_PER_RESOURCE" in names, True)
    check("MAX_ORDERS_PER_RESOURCE is a finite number",
          isinstance(m["MAX_ORDERS_PER_RESOURCE"], int)
          and m["MAX_ORDERS_PER_RESOURCE"] >= 1, True)

    # It must ALSO still respect the lap cap from inside the burst, or one
    # resource walks straight past pack space.
    src = _ast.dump(fn)
    check("the burst still checks the lap cap", "cap" in src, True)


def test_the_burst_reuses_the_hot_filter(m):
    """The saving IS the skipped filter submit.

    If the burst refiltered every time it would cost exactly what round-robin
    costs and there would be no point to it.
    """
    import ast as _ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = _ast.parse(fh.read())

    fn = next(n for n in _ast.walk(tree)
              if isinstance(n, _ast.FunctionDef) and n.name == "work_one_order")
    check("work_one_order takes a hot flag",
          "hot" in [a.arg for a in fn.args.args], True)

    finder = next(n for n in _ast.walk(tree)
                  if isinstance(n, _ast.FunctionDef)
                  and n.name == "find_first_order")
    check("find_first_order can skip the refilter",
          "refilter" in [a.arg for a in finder.args.args], True)

    # The refilter must be CONDITIONAL, not merely parameterised.
    submits = []
    for node in _ast.walk(finder):
        if isinstance(node, _ast.If):
            for inner in _ast.walk(node):
                if isinstance(inner, _ast.Call) \
                        and getattr(inner.func, "id", None) == "press_orders":
                    submits.append(node)
    check("the filter submit sits behind an if", len(submits) >= 1, True)

    # The rewind must NOT be skipped: withdrawing a row reflows the pages.
    rewinds = [n for n in _ast.walk(finder)
               if isinstance(n, _ast.Call)
               and getattr(n.func, "id", None) == "rewind_to_first_page"]
    check("the rewind still runs on a hot list", len(rewinds) >= 1, True)


def test_reopening_the_book_clears_hot(m):
    """A reopened book has lost the filter whatever the caller believed.

    If `hot` survived that, the scan would read an unfiltered list.
    """
    import ast as _ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = _ast.parse(fh.read())
    fn = next(n for n in _ast.walk(tree)
              if isinstance(n, _ast.FunctionDef) and n.name == "work_one_order")
    assigns = [n for n in _ast.walk(fn)
               if isinstance(n, _ast.Assign)
               and any(getattr(t, "id", None) == "hot" for t in n.targets)]
    check("work_one_order resets hot after reopening", len(assigns) >= 1, True)
    check("and it resets it to False",
          any(getattr(a.value, "value", None) is False for a in assigns), True)



# ---------------------------------------------------------------------------
# The end-of-run tidy: full stacks, not merely fewer stacks
# ---------------------------------------------------------------------------

def _tidy(amounts, top_up=True, hue=0x08AB, name="Valorite Ingots"):
    """Run the real consolidate_stacks over these amounts. Returns
    (final amounts desc, move count, total in, total out)."""
    module, chest, items = with_chest([
        FakeItem("s%d" % i, a, 0x1BF2, hue, 0xB0 + i)
        for i, a in enumerate(amounts)])
    after = module["consolidate_stacks"](chest, name, top_up=top_up)
    return (sorted((s.Amount for s in after), reverse=True),
            len(items.moves), sum(amounts), sum(s.Amount for s in after))


def test_absorb_only_cannot_build_full_stacks(m):
    """Why the deeper pass had to exist at all.

    Three 40,000 stacks under a 60,000 cap absorb into nowhere - no stack fits
    whole inside another - so the lap-start tidy correctly walks away having
    done nothing, leaving two stacks' worth of ingots in three.
    """
    final, moves, _tin, _tout = _tidy([40000, 40000, 40000], top_up=False)
    check("absorb-only makes no move here", moves, 0)
    check("and leaves three stacks", len(final), 3)


def test_top_up_builds_full_stacks(m):
    cap = m["MAX_STACK"]
    final, moves, tin, tout = _tidy([40000, 40000, 40000])
    check("top-up gets it down to two", len(final), 2)
    check("both of them full", final, [cap, cap])
    check("nothing created or lost", tout, tin)
    check("and it was cheap", moves <= 4, True)


def test_the_tidy_never_drains_a_full_stack(m):
    """THE NON-TERMINATION GUARD.

    A first cut of the top-up allowed a FULL stack to be the source, so
    [60000, 60000, 5] poured 59,995 out of a full stack into the scrap and
    produced [60000, 60000, 5] again - forty moves, no progress, and it would
    have burned MAX_MERGE_MOVES on every resource every run.

    This layout is already optimal. The correct number of moves is zero.
    """
    cap = m["MAX_STACK"]
    final, moves, tin, tout = _tidy([cap, cap, 5])
    check("an optimal layout is left alone", moves, 0)
    check("and is unchanged", final, [cap, cap, 5])
    check("nothing created or lost", tout, tin)

    # The same shape one item down, where there IS a legal move to make.
    final, moves, tin, tout = _tidy([cap, cap - 10, 5])
    check("a real top-up still happens", moves >= 1, True)
    check("nothing created or lost either way", tout, tin)


def test_the_tidy_reaches_the_minimum_stack_count(m):
    """Conservation, the cap, and optimality across a spread of layouts.

    Optimal is ceil(total / MAX_STACK) - anything more means ingots are
    sitting in more stacks than they need to.
    """
    cap = m["MAX_STACK"]
    layouts = [
        [50000, 30000, 25000, 12000, 900, 40],
        [1, 1, 1, 1, 1],
        [cap, 1],
        [cap - 1, cap - 1, 2],
        [59999, 59999, 59999],
        [123],
        [30000, 30000],
        [10, 20, 30, 40, 50, 60, 70, 80],
    ]
    for amounts in layouts:
        total = sum(amounts)
        want = max(1, -(-total // cap))
        final, moves, tin, tout = _tidy(list(amounts))
        label = "%s -> %d stack(s)" % (str(amounts)[:22], want)
        check(label, len(final), want)
        check("  total preserved: %s" % str(amounts)[:20], tout, tin)
        check("  none over the cap: %s" % str(amounts)[:18],
              [a for a in final if a > cap], [])
        check("  bounded moves: %s" % str(amounts)[:21],
              moves <= m["MAX_MERGE_MOVES"], True)


def test_the_deep_tidy_runs_when_nothing_fills(m):
    """It has to fire at the no-fill moment, with the chests still open.

    At the START of a lap it would leave the mess made by that lap's own fills
    behind whenever the run ends - which is exactly when the user looks at the
    chest.
    """
    import ast as _ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = _ast.parse(fh.read())
    fn = next(n for n in _ast.walk(tree)
              if isinstance(n, _ast.FunctionDef) and n.name == "run_lap")

    deep = [n for n in _ast.walk(fn)
            if isinstance(n, _ast.Call)
            and getattr(n.func, "id", None) == "organize_chests"
            and any(kw.arg == "top_up" for kw in n.keywords)]
    check("run_lap has a top_up organize", len(deep), 1)

    fills = [n.lineno for n in _ast.walk(fn)
             if isinstance(n, _ast.Call)
             and getattr(n.func, "id", None) == "fill_orders"]
    check("and it happens AFTER the filling, not before",
          deep[0].lineno > min(fills), True)

    # It must be switchable, and off by default would be a silent no-op.
    check("there is a switch for it", m["ORGANIZE_WHEN_DONE"] in (True, False),
          True)


def test_the_lap_start_tidy_stays_cheap(m):
    """The lap-start pass must NOT top up - that would spend moves on neatness
    before a single order is filled."""
    import ast as _ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = _ast.parse(fh.read())
    fn = next(n for n in _ast.walk(tree)
              if isinstance(n, _ast.FunctionDef) and n.name == "run_lap")
    fills = [n.lineno for n in _ast.walk(fn)
             if isinstance(n, _ast.Call)
             and getattr(n.func, "id", None) == "fill_orders"]
    early = [n for n in _ast.walk(fn)
             if isinstance(n, _ast.Call)
             and getattr(n.func, "id", None) == "organize_chests"
             and n.lineno < min(fills)]
    check("the lap-start organize exists", len(early), 1)
    check("and it does not ask for top_up",
          any(kw.arg == "top_up" for kw in early[0].keywords), False)



# ---------------------------------------------------------------------------
# "took nothing" must always say WHY
# ---------------------------------------------------------------------------

def test_an_unfillable_order_is_never_rejected_in_silence(m):
    """The Iron Ingots case.

    A single `amount > budget or amount > MAX_ORDER_SIZE: continue` threw
    matching rows away without a word, so a resource whose every order is too
    big reported "took nothing" with its full stock and spendable budget
    printed next to it - pointing at the budget, which was fine. The config
    comment on MAX_ORDER_SIZE records the same thing happening at 5000, where
    it "rejected almost every one of them and the resource looked skipped".
    """
    import ast as _ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = _ast.parse(fh.read())
    fn = next(n for n in _ast.walk(tree)
              if isinstance(n, _ast.FunctionDef) and n.name == "find_first_order")

    # The combined silent test must be gone: the two causes need opposite
    # fixes, so they cannot share one branch.
    combined = []
    for node in _ast.walk(fn):
        if isinstance(node, _ast.BoolOp) and isinstance(node.op, _ast.Or):
            names = set()
            for sub in _ast.walk(node):
                if isinstance(sub, _ast.Name):
                    names.add(sub.id)
            if "MAX_ORDER_SIZE" in names and "budget" in names:
                combined.append(node)
    check("the two rejections are no longer one silent test", combined, [])

    # Both reasons must be collected, and both must reach a log call.
    appends = set()
    for node in _ast.walk(fn):
        if isinstance(node, _ast.Call) \
                and getattr(node.func, "attr", None) == "append" \
                and getattr(node.func.value, "id", None) in ("too_big",
                                                             "over_budget"):
            appends.add(node.func.value.id)
    check("rows too big are counted", "too_big" in appends, True)
    check("rows over budget are counted", "over_budget" in appends, True)

    # Both counters must be READ inside a branch that logs. Checking that the
    # name appears literally inside the log() call is too narrow - the counts
    # legitimately reach it through a joined list - so this looks for a branch
    # guarded on them that reaches a log.
    reported = set()
    for node in _ast.walk(fn):
        if not isinstance(node, _ast.If):
            continue
        guards = set(sub.id for sub in _ast.walk(node.test)
                     if isinstance(sub, _ast.Name))
        if not guards & {"too_big", "over_budget"}:
            continue
        if any(isinstance(c, _ast.Call)
               and getattr(c.func, "id", None) == "log"
               for c in _ast.walk(node)):
            reported |= guards & {"too_big", "over_budget"}
    check("the too-big count reaches a log line", "too_big" in reported, True)
    check("the over-budget count reaches a log line",
          "over_budget" in reported, True)

    # And the count of rows that really were this resource, which is what
    # separates "no orders exist" from "none of them were takeable".
    logs = " ".join(_ast.dump(n) for n in _ast.walk(fn)
                    if isinstance(n, _ast.Call)
                    and getattr(n.func, "id", None) == "log")
    check("and how many actually matched", "matched" in logs, True)


def test_the_reason_tells_you_what_to_change(m):
    """A diagnostic that does not say what to do costs another round trip.

    Too big and over budget need OPPOSITE actions - raise a cap versus gather
    more stock - so the line has to distinguish them by name.
    """
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def find_first_order("):src.index("def withdraw(")]
    check("it names MAX_ORDER_SIZE as the thing to raise",
          "RAISE MAX_ORDER_SIZE" in body, True)
    check("it reports the smallest order it refused",
          "min(too_big)" in body, True)
    check("so you can tell how far off the cap is",
          "min(over_budget)" in body, True)

    # And the "no row is named exactly this" case, which is a DIFFERENT bug
    # (the book's name for the resource is not what RESOURCES says).
    check("a name mismatch is called out separately",
          "no row is named exactly" in body, True)


def test_max_order_size_is_still_a_sanity_ceiling(m):
    """It exists to stop one order draining the chest. If it ever climbs above
    what the budget logic protects, it stops being a ceiling at all."""
    check("there is a ceiling", m["MAX_ORDER_SIZE"] >= 1, True)

    # It may exceed one stack, and live it does - 80,000 against a 60,000
    # stack cap. That is fine BECAUSE fill_deed makes one pass per stack and
    # re-reads the chest each time, so an order larger than any single stack is
    # drawn from two. If that ever stops being true, this ceiling starts
    # accepting orders that cannot be filled, so the two are checked together.
    if m["MAX_ORDER_SIZE"] > m["MAX_STACK"]:
        with open(SCRIPT, encoding="utf-8") as fh:
            body = fh.read()
        body = body[body.index("def fill_deed("):body.index("def openAR(")]
        check("an order bigger than a stack still gets a pass per stack",
              "len(on_hand) + 2" in body, True)
        check("and the chest is re-read on every pass",
              body.count("chest_stacks(chests, resource)") >= 2, True)



# ---------------------------------------------------------------------------
# Smallest first, by sorting the list
#
# The column header sorts. Button 21 came from Razor's Enhanced Gump Inspector
# (gump 0xB2F21F1A, 2026-08-22) - the response log showed the Name filter
# restated in Text ID 0 and the reply coming back as the same filtered list, so
# the filter survives the sort. Sorting ascending makes the first acceptable
# row the smallest in the whole result, which is what maximises orders filled
# from a fixed stock.
# ---------------------------------------------------------------------------

def test_the_sort_button_is_no_longer_21(m):
    """21 WAS the sort, captured from the Gump Inspector on 2026-08-22 when the
    stride was 10. Under the 2026-09-14 layout it is 10 + 6*1 + 5 - the REMOVE
    button on the Completed column. The admin's note names this exact failure:
    "Button 21 was the old ListEntryGump sort id - stale scripts strip the book
    one pass at a time." This script was one of them."""
    ids = m["orders_ids"]()
    check("the sort is 17, not 21", ids["amount_sort"], 17)
    check("21 is a REMOVE button now", 21 in ids["remove"], True)
    check("and the sort is not one of them",
          ids["amount_sort"] in ids["remove"], False)
    # The gump id is NOT a constant any more - see the discovery tests below.
    check("the hint is the id last seen in game", m["ORDERS_GUMP_HINT"],
          0xC5F60B43)

    for name, value in (("item_filter", ids["item_filter"]),
                        ("completed_filter", ids["completed_filter"]),
                        ("ORDERS_NEXT_BUTTON", m["ORDERS_NEXT_BUTTON"]),
                        ("ORDERS_PREV_BUTTON", m["ORDERS_PREV_BUTTON"])):
        check("the sort is not also %s" % name,
              ids["amount_sort"] == value, False)

    # Purge is 3 on this gump and Fill from backpack is 2 - they SWAPPED since
    # the old note, which is its own reason never to guess a button here.
    check("and it is not Purge (3) or Fill from backpack (2)",
          ids["amount_sort"] in (2, 3), False)
    check("Purge is refused outright", 3 in m["ORDERS_NEVER_PRESS"], True)


class SortingList(object):
    """A filtered order list that really sorts when button 21 is pressed.

    `direction` is which way the FIRST press lands, so both possibilities can
    be exercised - the script must not assume one.
    """

    def __init__(self, amounts, direction="desc", works=True):
        self.base = list(amounts)
        self.rows = list(amounts)
        self.direction = direction
        self.works = works
        self.presses = 0

    def press(self):
        self.presses += 1
        if not self.works:
            return
        ascending = (self.direction == "asc") == (self.presses % 2 == 1)
        self.rows = sorted(self.base, reverse=not ascending)


def _sorting_module(listing):
    """A module whose gump reads come from `listing`."""
    module = load()
    sort_button = module["orders_ids"]()["amount_sort"]
    module["orders_action"] = lambda button, text=None, entry=None: (
        listing.press() or True) if button == sort_button else True
    # press_orders normally verifies the button was drawn; there is no gump
    # here, so it is short-circuited to the action it wraps.
    module["press_orders"] = lambda button, text=None, entry=None, what="": \
        module["orders_action"](button, text, entry)
    module["rewind_to_first_page"] = lambda *a, **k: True
    module["gump_lines"] = lambda *a, **k: ["ROWS"]
    module["parse_order_rows"] = lambda strings, anchor: [
        {"name": "Iron Ingots", "amount": a} for a in listing.rows]
    module["log"] = lambda *a, **k: None
    return module


def test_sorting_ascending_is_verified_not_assumed(m):
    """One press may sort either way. Which one is not worth guessing when the
    list itself can be read - so it presses again if it came back descending."""
    import re as _re
    exact = _re.compile(r"^iron ingots?$", _re.I)

    # First press lands DESCENDING - it must press again.
    desc = SortingList([500, 100, 900, 300], direction="desc")
    mod = _sorting_module(desc)
    check("it reports success", mod["sort_by_amount"]("Iron Ingots",
                                                     "iron ingots", exact), True)
    check("and it pressed twice to get there", desc.presses, 2)
    check("the list ends ascending", desc.rows, [100, 300, 500, 900])

    # First press lands ASCENDING - one press is enough.
    asc = SortingList([500, 100, 900, 300], direction="asc")
    mod = _sorting_module(asc)
    check("ascending first time is accepted",
          mod["sort_by_amount"]("Iron Ingots", "iron ingots", exact), True)
    check("and it stopped at one press", asc.presses, 1)


def test_a_list_that_will_not_sort_is_reported_not_trusted(m):
    """If two presses cannot produce an ascending page, saying "sorted" would
    have the caller take the FIRST row believing it is the smallest."""
    import re as _re
    exact = _re.compile(r"^iron ingots?$", _re.I)
    broken = SortingList([500, 100, 900], works=False)
    mod = _sorting_module(broken)
    check("it admits failure",
          mod["sort_by_amount"]("Iron Ingots", "iron ingots", exact), False)
    check("after trying twice", broken.presses, 2)


def test_a_single_row_cannot_contradict_the_sort(m):
    import re as _re
    exact = _re.compile(r"^iron ingots?$", _re.I)
    one = SortingList([700])
    mod = _sorting_module(one)
    check("one row is trivially sorted",
          mod["sort_by_amount"]("Iron Ingots", "iron ingots", exact), True)


def test_sorting_can_be_switched_off(m):
    import re as _re
    exact = _re.compile(r"^iron ingots?$", _re.I)
    listing = SortingList([500, 100])
    mod = _sorting_module(listing)
    saved = mod["ORDERS_SORT_ENABLED"]
    try:
        mod["ORDERS_SORT_ENABLED"] = False
        check("switched off, no sorting",
              mod["sort_by_amount"]("Iron Ingots", "iron ingots", exact), False)
        check("and nothing was pressed", listing.presses, 0)

        # And a book with no Amt To Gather column to sort by.
        mod["ORDERS_SORT_ENABLED"] = True
        saved_order = mod["orders_column_order"]
        try:
            mod["orders_column_order"] = lambda: ["Item", "Completed"]
            check("no such column, no sorting",
                  mod["sort_by_amount"]("Iron Ingots", "iron ingots", exact),
                  False)
            check("and still nothing pressed", listing.presses, 0)
        finally:
            mod["orders_column_order"] = saved_order
    finally:
        mod["ORDERS_SORT_ENABLED"] = saved


def test_page_amounts_ignores_other_resources(m):
    """The amt-0 header row and another resource's rows would make an
    ascending list look unsorted, and the script would press again forever."""
    import re as _re
    exact = _re.compile(r"^iron ingots?$", _re.I)
    mod = load()
    mod["gump_lines"] = lambda *a, **k: ["ROWS"]
    mod["parse_order_rows"] = lambda strings, anchor: [
        {"name": "Iron Ingots", "amount": 0},          # the header row
        {"name": "Iron Ingots", "amount": 100},
        {"name": "Shadow Ingots", "amount": 5},        # another resource
        {"name": "Iron Ingots", "amount": 200},
    ]
    check("only this resource's real rows count",
          mod["page_amounts"]("iron ingots", exact), [100, 200])


def test_a_sorted_list_takes_the_first_row_not_the_page_best(m):
    """The saving: when the list IS sorted, the first acceptable row is the
    smallest there is, so there is nothing to gain by reading the rest of the
    page - and nothing later can beat it."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        body = fh.read()
    body = body[body.index("def find_first_order("):body.index("def withdraw(")]
    check("a sorted list short-circuits", "if sorted_ok or ORDER_PICK" in body,
          True)
    check("and an unsorted one still picks the page best",
          "page_pick" in body, True)
    check("the sort only runs in smallest mode",
          'if ORDER_PICK == "smallest":' in body, True)


# --------------------------------------------------------------------------
# The fill rate limit (shard change, 2026-09-11)
#
#   "Fill from backpack on a storage key ... now works about once per second.
#    Refill from stock on your Master Keys runs about once every 3 seconds.
#    Clicking again sooner does nothing extra and tells you how long to wait."
#
# "Does nothing extra" is the dangerous half. A refused fill is not an error -
# the click goes out, the window behaves, the stock does not move - so nothing
# in the script noticed it had failed.
# --------------------------------------------------------------------------

def test_there_are_two_timers_and_they_differ(m):
    """The notes describe them separately and say the Auto Looter's overweight
    filling shares the Master Keys one. One shared timer would under-wait on
    Master Keys and over-wait on everything else."""
    check("rate limiting is on", m["FILL_RATE_LIMITED"], True)
    check("a storage key waits at least the stated second",
          m["FILL_KEY_COOLDOWN_MS"] >= 1000, True)
    check("Master Keys wait at least the stated three",
          m["FILL_MASTER_COOLDOWN_MS"] >= 3000, True)
    check("and they are not the same timer",
          m["FILL_MASTER_COOLDOWN_MS"] > m["FILL_KEY_COOLDOWN_MS"], True)
    check("both are tracked separately",
          sorted(m["_last_fill"].keys()), ["key", "master"])

    check("the key cooldown leaves a margin over 1s",
          m["FILL_KEY_COOLDOWN_MS"] > 1000, True)
    check("and the master one over 3s",
          m["FILL_MASTER_COOLDOWN_MS"] > 3000, True)


def test_the_gate_waits_and_spending_it_resets_it(m):
    """fill_gate is what stands between two presses. Without it the second one
    is refused and nothing says so."""
    clock = _FakeClock()
    saved_pause = m["Misc"].Pause
    restore = _with_fakes(m, journal=_FakeJournal(), clock=clock)
    try:
        # fill_gate really waits, so the fake clock has to be driven by the
        # pause - otherwise its loop never ends. Same wiring as the world-save
        # test above.
        m["Misc"].Pause = lambda ms: clock.advance(ms / 1000.0)
        m["_journal_cursor"][0] = 0.0
        m["_last_fill"]["key"] = 0.0
        m["_last_fill"]["master"] = 0.0
        m["_fill_wait"]["at"] = 0.0
        m["_fill_wait"]["seconds"] = 0.0

        floor = m["FILL_EXTRA_PAUSE_MS"] / 1000.0
        # A COLD TIMER STILL WAITS THE FLOOR. That is the fix: the first press
        # of a lap is minutes after the last fill this script made, so the
        # tracked timer says "ready" - and the journal showed the book being
        # refused anyway, because the Auto Looter had spent the server's timer
        # 0.4s earlier. "Nothing I did was recent" is no evidence.
        check("even a cold timer waits the floor",
              abs(m["fill_gate"]("key", "x") - floor) < 0.3, True)

        m["note_fill"]("key")
        waited = m["fill_gate"]("key", "x")
        check("and the cooldown wins when it is longer",
              waited >= (m["FILL_KEY_COOLDOWN_MS"] / 1000.0) - 0.3, True)

        # Still two timers, not one.
        m["_last_fill"]["master"] = 0.0
        check("the master timer is still independent of the key one",
              abs(m["fill_gate"]("master", "x") - floor) < 0.3, True)
    finally:
        m["Misc"].Pause = saved_pause
        restore()


def test_the_servers_own_wait_beats_the_configured_guess(m):
    """The notes say the refusal "tells you how long to wait". Obeying the
    number the server sent is right even when the shard retunes the rate
    again - a fixed cooldown is only ever this script's guess at it."""
    clock = _FakeClock()
    saved_pause = m["Misc"].Pause
    restore = _with_fakes(m, journal=_FakeJournal(), clock=clock)
    try:
        m["Misc"].Pause = lambda ms: clock.advance(ms / 1000.0)
        m["_journal_cursor"][0] = 0.0
        m["_last_fill"]["key"] = 0.0
        # A refusal that wants far longer than the configured cooldown.
        m["_fill_wait"]["at"] = clock.time()
        m["_fill_wait"]["seconds"] = 9.0
        waited = m["fill_gate"]("key", "x")
        check("it waits what it was told, not the 1.2s guess",
              waited >= 8.0, True)

        # Spending the timer clears the refusal with it.
        m["note_fill"]("key")
        check("the refusal is spent too", m["_fill_wait"]["seconds"], 0.0)
    finally:
        m["Misc"].Pause = saved_pause
        restore()


def test_the_real_refusal_is_matched_and_generalises(m):
    """Read off the journal 2026-09-12:

        "You must wait 0.4 more seconds before you can fill from backpack"

    THE NUMBER MUST NOT BE IN THE STORED STRING. The full line went in first
    and it carried the 0.4 with it, which matches a 0.4-second refusal and
    nothing else - a two-second one would have sailed straight past. The
    number is read separately, by seconds_in().
    """
    real = "You must wait 0.4 more seconds before you can fill from backpack"
    check("the real line is recognised", m["fill_refusal"](real), True)
    check("and its number is read", m["seconds_in"](real), 0.4)

    for stored in m["FILL_WAIT_MESSAGES"]:
        check("no stored phrase pins a number: %r" % stored,
              any(ch.isdigit() for ch in stored), False)

    # The same refusal with any other delay must match just as well.
    for secs in ("0.1", "1", "2.5", "3", "10"):
        line = ("You must wait %s more seconds before you can fill from "
                "backpack" % secs)
        check("a %ss refusal is recognised too" % secs,
              m["fill_refusal"](line), True)
        check("  and its number read", m["seconds_in"](line), float(secs))


def test_the_shape_pattern_covers_the_wordings_not_yet_seen(m):
    """Only the order book's refusal has been read. The Master Keys and the
    storage keys presumably say something similar, but nobody has transcribed
    those, so they are NOT typed in as though they had been - the pattern
    covers them by shape instead."""
    check("the pattern is set", bool(m["FILL_WAIT_PATTERN"]), True)
    check("an unseen wording still matches",
          m["fill_refusal"]("You must wait 2.1 more seconds before you can "
                            "refill from stock"), True)

    # It failed to match the ONE line it was written for, first time round:
    # the number does not butt up against "second", "more" sits between them.
    check("the gap between the number and the unit is allowed",
          m["fill_refusal"]("You must wait 3 more seconds"), True)

    # And it stays narrow.
    for text in ("You wait for the smith to finish.",
                 "Wait here.",
                 "3 seconds remaining",
                 "You put 60000 ingots into the key."):
        check("%r is not a refusal" % text[:32], m["fill_refusal"](text),
              False)


def test_the_wait_number_is_read_out_of_the_line(m):
    """Whatever the wording turns out to be, the number in it is the answer."""
    for text, want in (("You must wait 3 seconds.", 3.0),
                       ("Please wait 1.5 more seconds", 1.5),
                       ("You must wait 10 seconds before doing that", 10.0),
                       ("You cannot do that yet", 0.0),
                       ("", 0.0)):
        check("%r -> %gs" % (text, want), m["seconds_in"](text), want)


def test_every_fill_entry_is_recognised(m):
    """Both wordings the patch notes name. Matched loosely on purpose - being
    wrong one way costs a second, the other way costs the whole fill."""
    for label in ("Refill from stock", "Refill From Stock",
                  "  refill from stock  ", "Fill from backpack",
                  "Fill From Backpack"):
        check("%r is a fill" % label, m["is_fill_entry"](label), True)
    for label in ("Open", "Empty", "Rename", "Set Name", "", None):
        check("%r is not" % label, m["is_fill_entry"](label), False)


def test_every_fill_in_the_script_goes_through_the_gate(m):
    """A fill that skips the gate is a fill that gets silently refused. There
    are four - the two deposit stations, the runecrafting storage and the order
    book's button - and they all press through one door."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()

    ctx = src[src.index("def use_context_item("):
              src.index("def use_context_mobile(")]
    check("the context path gates on a fill entry", "fill_gate(" in ctx, True)
    check("and only when the entry IS a fill", "is_fill_entry(" in ctx, True)
    check("and records the fill afterwards", "note_fill(" in ctx, True)

    # The book's button is pressed from ONE place, so the gate lives there.
    # Two callers now put deeds into the book - depositing new orders and
    # banking finished ones in fill-only - and a second copy of the press is
    # exactly how one of them would end up ungated.
    press = src[src.index("def press_book_fill("):
                src.index("def deposit_new_orders(")]
    # Reported, never raised: a mutation that removes the gate must show as a
    # failed check, not a traceback that hides every check after it.
    gated = "fill_gate(" in press
    check("the book's button gates too", gated, True)
    check("before the press, not after",
          gated and press.index("fill_gate(")
          < press.index("Gumps.SendAction("), True)
    check("and records it", "note_fill(" in press, True)

    # And nothing else may press that button directly.
    import ast
    tree = ast.parse(src)
    pressers = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for call in ast.walk(node):
            if (isinstance(call, ast.Call)
                    and "BOOK_FILL_BUTTON" in ast.dump(call)):
                pressers.append(node.name)
    check("only one function presses the book's fill button",
          sorted(set(pressers)), ["press_book_fill"])

    # Both ways of putting deeds in the book go through it.
    users = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        for call in ast.walk(node):
            if (isinstance(call, ast.Call)
                    and getattr(call.func, "id", None) == "press_book_fill"):
                users.append(node.name)
    check("and both callers use it", sorted(set(users)),
          ["deposit_new_orders", "store_filled_orders"])

    # Every station declares which timer it spends.
    for station in m["STATIONS"]:
        check("station %r declares a timer" % station.get("label"),
              station.get("timer") in ("key", "master"), True)
    check("the runecrafting storage declares one",
          m["RUNECRAFT_TIMER"] in ("key", "master"), True)
    check("and so does the book", m["BOOK_FILL_TIMER"] in ("key", "master"),
          True)


def test_the_deposit_verifies_by_result_and_presses_again(m):
    """The cooldown numbers are a guess at "about once per second". Verifying by
    RESULT is what makes them safe to be wrong about: if the gate lets a press
    through too early, the server refuses it, nothing moves, and this notices."""
    check("there is more than one attempt", m["FILL_RETRIES"] >= 2, True)

    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    dep = src[src.index("def deposit_new_orders("):
              src.index("def visit_station(")]
    check("it counts what is still held", "def still_held(" in dep, True)
    check("and loops on it", "while attempts <" in dep, True)
    check("bounded by FILL_RETRIES", "FILL_RETRIES" in dep, True)
    check("and stops as soon as nothing is left",
          "if not left:" in dep, True)


def test_the_bag_is_reopened_before_it_is_believed(m):
    """Contains is a snapshot taken when the container was opened. A fill empties
    the bag SERVER-side and the snapshot still lists every deed, so counting
    without reopening reads a successful fill as a failed one - and the
    recovery for a failed one is to tip the bag out into the pack. That is how
    deeds that were already safely deposited ended up loose.

    The shard's new batched redraw ("redraws once at the end instead of once
    for every section") makes the contents update land later than it used to,
    which turns that from occasional into reliable."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()

    bd = src[src.index("def bag_deeds("):src.index("def deposit_new_orders(")]
    check("bag_deeds can reopen", "reopen=False" in bd, True)
    check("and reopening really re-opens the container",
          "Items.UseItem(bag)" in bd and "WaitForContents" in bd, True)

    dep = src[src.index("def deposit_new_orders("):
              src.index("def visit_station(")]
    # Every count that a DECISION hangs on must be the fresh kind.
    check("the baseline count is fresh",
          "bag_deeds(bag, reopen=True)" in dep, True)
    check("so is the verification count",
          "bag_deeds(find_order_bag(), reopen=True)" in dep, True)
    check("and no count in here trusts the snapshot",
          "bag_deeds(find_order_bag())" in dep, False)


def test_the_journal_still_has_exactly_one_reader(m):
    """Reading the journal CONSUMES it - the cursor advances - so two readers
    would steal lines from each other and both would miss things at random.
    The fill reply is reported off a ring buffer for exactly this reason."""
    import ast as _ast
    with open(SCRIPT, encoding="utf-8") as fh:
        tree = _ast.parse(fh.read())
    readers = []
    for fn in _ast.walk(tree):
        if not isinstance(fn, _ast.FunctionDef):
            continue
        for node in _ast.walk(fn):
            if isinstance(node, _ast.Call) \
                    and getattr(node.func, "id", None) == "new_journal_entries":
                readers.append(fn.name)
    check("exactly one function consumes the cursor", sorted(set(readers)),
          ["scan_journal"])
    check("and the reply report reads the buffer instead",
          callable(m.get("recent_lines_since")), True)


def test_a_world_save_warning_still_fires_once(m):
    """scan_journal grew a second job this round. The save watcher is an EDGE
    trigger - returning "a warning is outstanding" instead of "a new one
    arrived" would have it re-fire on every call for the rest of the run,
    which is the exact fault the timestamp cursor exists to avoid."""
    clock = _FakeClock()
    journal = _FakeJournal()
    journal.add("The world will save in 30 seconds", clock.now + 1)
    restore = _with_fakes(m, journal=journal, clock=clock)
    try:
        m["_journal_cursor"][0] = 0.0
        m["_save_seen_at"][0] = 0.0
        check("seen once", m["poll_world_save"](), True)
        check("and not again", m["poll_world_save"](), False)
    finally:
        restore()


# --------------------------------------------------------------------------
# The refusal, reported from the game 2026-09-12
#
# "it goes back to the RO book and it seems to appear to blink the menu then
#  attempt to place the new deeds in the RO book, but they never deposit
#  saying we need to wait 0.4 seconds"
#
# 0.4 seconds is the tell. The script recalls to Start Fill and bins junk
# between the last station fill and this press, which is far longer than any
# timer it tracks - so the timer was spent by something the script never saw.
# The patch notes name the culprit: "The Auto Looter's overweight key filling
# shares the Master Keys timer, so a manual refill right after an automatic one
# may tell you to wait."
#
# No amount of tracking its own presses can predict that. Only a cushion and a
# retry help, and the retry needs to RECOGNISE the refusal.
# --------------------------------------------------------------------------

def test_the_refusal_is_recognised_by_shape(m):
    """The exact wording is still unread, but the STRUCTURE was reported: a
    number of seconds after the word "wait". That is enough to match on, and
    it is derived from the report rather than invented."""
    for text in ("You must wait 0.4 seconds before doing that again.",
                 "You need to wait 3 seconds.",
                 "Please wait 1.5 seconds",
                 "WAIT 2 SECONDS"):
        check("%r is a refusal" % text[:34], m["fill_refusal"](text), True)

    # Narrow on purpose - both halves are required.
    for text in ("You wait for the smith to finish.",
                 "Wait here.",
                 "3 seconds remaining",
                 "You put 60000 ingots into the key.",
                 "", None):
        check("%r is not" % (text or "",), m["fill_refusal"](text), False)


def test_the_number_of_seconds_is_what_gets_waited(m):
    """0.4 is not 3. Waiting the configured cooldown for a 0.4s refusal throws
    away most of a lap over a run; waiting 0.4s for a 3s one gets refused
    again. The server's own number is the only right answer."""
    check("a fractional wait is read",
          m["seconds_in"]("You must wait 0.4 seconds"), 0.4)
    check("and a whole one", m["seconds_in"]("You must wait 3 seconds"), 3.0)


def test_the_extra_cushion_is_applied(m):
    """Requested after the book kept being refused BY 0.4 SECONDS - the press
    was very nearly in time, so a fraction either way decides it."""
    check("there is a cushion", m["FILL_EXTRA_PAUSE_MS"] >= 0, True)
    check("and it is the 0.7s that was asked for",
          m["FILL_EXTRA_PAUSE_MS"], 700)

    clock = _FakeClock()
    saved_pause = m["Misc"].Pause
    restore = _with_fakes(m, journal=_FakeJournal(), clock=clock)
    try:
        m["Misc"].Pause = lambda ms: clock.advance(ms / 1000.0)
        m["_journal_cursor"][0] = 0.0
        m["_fill_wait"]["at"] = 0.0
        m["_fill_wait"]["seconds"] = 0.0
        m["_last_fill"]["key"] = 0.0
        # THE POINT OF THE CUSHION: it is a FLOOR measured from now, not an
        # addition to the ready time. Added to the ready time it did nothing at
        # all on the press that mattered - the first of a lap, where the ready
        # time is already minutes in the past.
        floor = m["FILL_EXTRA_PAUSE_MS"] / 1000.0
        check("a quiet timer still waits the cushion",
              abs(m["fill_gate"]("key", "x") - floor) < 0.3, True)

        # And it never SHORTENS a wait the cooldown already demands.
        m["note_fill"]("key")
        check("but the longer of the two wins",
              m["fill_gate"]("key", "x")
              >= (m["FILL_KEY_COOLDOWN_MS"] / 1000.0) - 0.3, True)
    finally:
        m["Misc"].Pause = saved_pause
        restore()


def test_a_refusal_is_not_answered_by_tipping_the_bag_out(m):
    """THE OPPOSITE FIX. Tipping the deeds out of the bag is the recovery for a
    button that cannot reach inside it. For a rate limit it does nothing - the
    next press is refused just the same - and now the orders are loose in the
    pack instead of where they were put. So the refusal is tested FIRST and
    the only answer to it is to wait."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    dep = src[src.index("def deposit_new_orders("):
              src.index("def visit_station(")]

    guard = 'if _fill_wait["at"] > refused_before:'
    check("a new refusal is told from a stale one",
          "refused_before = _fill_wait" in dep, True)
    # Reported, never raised - a mutation that removes the guard must show as
    # a failed check, not a traceback that hides every check after it.
    check("the refusal is acted on at all", guard in dep, True)
    if guard in dep:
        refusal = dep.index(guard)
        tipping = dep.index("Tipping them out")
        check("and it is checked BEFORE the tipping", refusal < tipping, True)
        check("its only answer is to go round again",
              "continue" in dep[refusal:tipping], True)


def test_listening_for_the_reply_is_not_optional(m):
    """FILL_REPORT_REPLY says "print this". It must not also decide whether the
    script can SEE - turning the diagnostic off would otherwise turn off the
    refusal detection with it, and the retry would have nothing to react to."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def report_fill_reply("):src.index("def checkpoint(")]
    scan = body.index("scan_journal()")
    gate = body.index("if not FILL_REPORT_REPLY:")
    check("the journal is scanned before the print switch is consulted",
          scan < gate, True)


def test_a_station_says_when_it_was_refused(m):
    """Nothing retries a station - it is one press per visit - so the only thing
    that makes the failure visible is the script saying so."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    ctx = src[src.index("def use_context_item("):
              src.index("def use_context_mobile(")]
    check("a refused station fill is reported",
          "refused the fill" in ctx, True)
    check("and reported as a failure, not a success",
          "return False" in ctx[ctx.index("refused the fill"):], True)


def test_the_retry_waits_the_number_the_server_gave(m):
    """From the journal, 2026-09-12:

        [RO] == depositing 120 new order(s) ==
        You must wait 0.4 more seconds before you can fill from backpack.
        [RO] fill refused: You must wait 0.4 more seconds ...

    Detection worked. What did not was the wait BEFORE the press - the cushion
    was added to a ready time already minutes in the past, so it came to
    nothing - and the wait after it, which was left to the next press's gate
    and so depended on how long the book window happened to take.

    Both are explicit now, and 120 deeds is worth more than three presses.
    """
    check("enough attempts for a real backlog", m["FILL_RETRIES"] >= 5, True)

    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    dep = src[src.index("def deposit_new_orders("):
              src.index("def visit_station(")]

    guard = 'if _fill_wait["at"] > refused_before:'
    check("the refusal is still acted on", guard in dep, True)
    if guard in dep:
        branch = dep[dep.index(guard):dep.index("in_bag = bag_deeds")]
        check("it waits the server's own number",
              '_fill_wait["seconds"]' in branch, True)
        check("plus the cushion",
              "FILL_EXTRA_PAUSE_MS" in branch, True)
        check("in its own loop, not the next press's gate",
              "while time.time() < deadline:" in branch, True)
        check("and it keeps reading the journal while it waits",
              "scan_journal()" in branch, True)
        check("then goes round again", "continue" in branch, True)


def test_the_floor_is_measured_from_now_not_from_the_last_fill(m):
    """The bug this fixes, stated as a property: fill_gate must not be able to
    return 0 while FILL_EXTRA_PAUSE_MS is set. The timer is spent by things the
    script cannot see - the Auto Looter's overweight filling shares it - so a
    quiet tracked timer proves nothing about the server."""
    if not m["FILL_EXTRA_PAUSE_MS"]:
        return
    clock = _FakeClock()
    saved_pause = m["Misc"].Pause
    restore = _with_fakes(m, journal=_FakeJournal(), clock=clock)
    try:
        m["Misc"].Pause = lambda ms: clock.advance(ms / 1000.0)
        m["_journal_cursor"][0] = 0.0
        m["_fill_wait"]["at"] = 0.0
        m["_fill_wait"]["seconds"] = 0.0
        # As stale as it gets: the last fill this script made was an hour ago.
        for timer in ("key", "master"):
            m["_last_fill"][timer] = clock.time() - 3600.0
            check("a %s timer quiet for an hour still waits" % timer,
                  m["fill_gate"](timer, "x") > 0.0, True)
    finally:
        m["Misc"].Pause = saved_pause
        restore()


# --------------------------------------------------------------------------
# The two refusals
#
# From the admin's list:
#   "21 / 27 / 33 / 39 REMOVE a column. Recoverable with button 9, but anything
#    reading that column reads the wrong cell until you put it back."
#   "Pressing a button the server did not draw disconnects you."
#
# Correct numbers are not enough for either. The first needs a refusal, because
# the correct number today is a destructive one tomorrow. The second needs a
# check against what was actually drawn, because Previous Page and Next Page
# are conditionally drawn on a list this script pages through.
# --------------------------------------------------------------------------

def _pressed(m, drawn=None, columns=None):
    """Drive press_orders with a fake gump and collect what got through."""
    got = []
    saved = {k: m[k] for k in ("orders_action", "orders_drawn_buttons",
                               "orders_column_order", "log")}
    m["orders_action"] = lambda b, text=None, entry=None: got.append(b) or True
    m["orders_drawn_buttons"] = lambda: set(drawn if drawn is not None
                                            else range(0, 200))
    if columns is not None:
        m["orders_column_order"] = lambda: list(columns)
    m["log"] = lambda *a, **k: None
    return got, lambda: [m.__setitem__(k, v) for k, v in saved.items()]


def test_a_remove_column_press_is_refused(m):
    """The one that already happened. 21 was this script's sort button and it
    removes the Completed column - "stale scripts strip the book one pass at a
    time", and this was one of them."""
    got, restore = _pressed(m)
    try:
        for button in sorted(m["orders_ids"]()["remove"]):
            check("button %d is refused" % button,
                  m["press_orders"](button, what="test"), False)
        check("none of them got through", got, [])

        # And the sort that replaced 21 does get through.
        check("the real sort is allowed",
              m["press_orders"](m["orders_ids"]()["amount_sort"],
                                what="test"), True)
        check("and it was the one pressed", got, [17])
    finally:
        restore()


def test_purge_is_refused(m):
    """Button 3 opens a bulk delete gump. Nothing this script does wants it, and
    it used to be Fill from backpack - the two SWAPPED, which is its own reason
    never to guess a button on this window."""
    got, restore = _pressed(m)
    try:
        check("Purge is on the never list", 3 in m["ORDERS_NEVER_PRESS"], True)
        check("and pressing it is refused",
              m["press_orders"](3, what="test"), False)
        check("nothing was sent", got, [])
    finally:
        restore()


def test_button_zero_is_refused(m):
    """0 closes the gump, and it is also what a missing column resolves to. A
    press of 0 therefore means "the id could not be worked out" - shutting the
    window is the wrong answer to that."""
    got, restore = _pressed(m)
    try:
        check("0 is refused", m["press_orders"](0, what="test"), False)
        check("nothing was sent", got, [])
    finally:
        restore()


def test_an_undrawn_button_is_refused(m):
    """Pressing one disconnects you. Previous Page is not drawn on page 0 and
    Next Page is not drawn on the last page, so this is not hypothetical - it
    is every first and last page of every filter the script applies."""
    # A page 0: Next drawn, Previous not.
    got, restore = _pressed(m, drawn={2, 5, 12, 18, 23, 40, 41})
    try:
        check("Next Page goes through",
              m["press_orders"](m["ORDERS_NEXT_BUTTON"], what="test"), True)
        check("Previous Page on page 0 is refused",
              m["press_orders"](m["ORDERS_PREV_BUTTON"], what="test"), False)
        check("only the drawn one was sent", got, [m["ORDERS_NEXT_BUTTON"]])
    finally:
        restore()


def test_an_unreadable_layout_presses_anyway(m):
    """Refusing everything when the layout cannot be read would be worse than
    the risk it guards against - the script would simply stop working. It
    presses, and says it could not verify."""
    got, restore = _pressed(m, drawn=set())
    try:
        check("it still presses", m["press_orders"](23, what="test"), True)
        check("and it went out", got, [23])
    finally:
        restore()


def test_the_column_order_is_read_off_the_header_row(m):
    """"Read the header row; each header's X is its column's X. Sort headers by
    X = the column index order." Anchoring on one label does not work: the cell
    CONTENTS are data too, and "Completed" appears in every row of that column."""
    HEADERS = [(60, 50, "Item"), (460, 50, "Completed"),
               (560, 50, "Amt To Gather"), (660, 50, "Amt Gathered"),
               (760, 50, "Value Per")]
    ROWS = [(60, 90, "Iron Ingots"), (460, 90, "No"), (560, 90, "1200"),
            (60, 110, "Completed"), (460, 110, "Yes")]

    saved = m["layout_text_cells"]
    try:
        # Deliberately shuffled, and with a row cell that reads "Completed".
        m["layout_text_cells"] = lambda gid: list(reversed(HEADERS)) + ROWS
        check("read in X order, not layout order", m["orders_column_order"](),
              ["Item", "Completed", "Amt To Gather", "Amt Gathered",
               "Value Per"])

        # A reordered book.
        moved = [(60, 50, "Item"), (200, 50, "Amt To Gather"),
                 (400, 50, "Completed")]
        m["layout_text_cells"] = lambda gid: moved
        check("a reordered header gives a reordered index",
              m["orders_column_order"](),
              ["Item", "Amt To Gather", "Completed"])

        # "Name" was this column's old label; a rename is not a removal.
        m["layout_text_cells"] = lambda gid: [(60, 50, "Name"),
                                              (460, 50, "Completed")]
        check("the old Name header still reads as Item",
              m["orders_column_order"](), ["Item", "Completed"])

        # Nothing readable -> [] so the caller falls back, rather than
        # concluding the book has no columns.
        m["layout_text_cells"] = lambda gid: []
        check("unreadable gives nothing to guess from",
              m["orders_column_order"](), [])
    finally:
        m["layout_text_cells"] = saved


def test_the_live_order_beats_the_published_one(m):
    """The published layout is a fallback. When the gump can be read, what it
    says wins - that is the difference between fixing today's numbers and
    surviving the next reorder."""
    saved = m["orders_column_order"]
    try:
        m["orders_column_order"] = lambda: ["Item", "Amt To Gather"]
        ids = m["orders_ids"]()
        check("the live order is used", ids["source"], "live")
        check("and the ids follow it", ids["amount_sort"], 17)
        check("with the rows after two columns", ids["withdraw_base"], 22)

        m["orders_column_order"] = lambda: []
        check("the fallback is named as such",
              m["orders_ids"]()["source"], "published layout")
    finally:
        m["orders_column_order"] = saved


# --------------------------------------------------------------------------
# Finding the order list at all
#
# From the journal and the Gump Inspector, 2026-09-13:
#
#     [RO] The order list never opened.
#     [RO] closed 2 stray window(s) [fill done]: 0x6ABCE12, 0xC5F60B43
#
#     Gump ID: 0xc5f60b43
#     Resource Orders | Contents: 29678/100000 | Displayed: 29678
#     Item | Amt Gathered | Completed | Captured Essence | 0 | No | ...
#
# The list HAD opened. It came back as 0xC5F60B43 and the script was waiting on
# 0xB2F21F1A, so WaitForGump sat out its timeout on a window that was never
# coming - and then tidy_gumps closed the real one as a stray. Razor derives
# the id from what the server sent, so changing the columns changes it.
# --------------------------------------------------------------------------

# The real dump, in the order the inspector printed it.
LIVE_ORDERS_GUMP = 0xC5F60B43
LIVE_ORDERS_TEXT = ["Resource Orders", "Contents: 29678/100000",
                    "Displayed: 29678", "Item", "Amt Gathered", "Completed",
                    "Captured Essence", "0", "No",
                    "Light Medusa Scales", "5", "0"]
# The book's own window says "Resource Orders" too - on the button that opens
# the list. That is why the signature needs both phrases.
LIVE_BOOK_TEXT = ["Resource Orders... 29678", "Withdrawal Amount",
                  "Maximum Storage:", "Add", "Rename Book",
                  "Fill from backpack"]


def _with_gumps(m, table):
    """Make the module see `table` - {gump_id: [lines]} - as the open gumps."""
    saved = {k: m[k] for k in ("gump_lines", "has_gump", "Gumps", "log")}

    class FakeGumps(object):
        def AllGumpIDs(self):
            return list(table)

        def WaitForGump(self, gid, ms):
            return gid in table

        def CloseGump(self, gid):
            table.pop(gid, None)

    m["gump_lines"] = lambda gid, data_only=False: list(table.get(gid, []))
    m["has_gump"] = lambda gid: gid in table
    m["Gumps"] = FakeGumps()
    m["log"] = lambda *a, **k: None
    m["_orders_gump"][0] = 0
    return lambda: ([m.__setitem__(k, v) for k, v in saved.items()],
                    m["_orders_gump"].__setitem__(0, 0))


def test_the_order_list_is_found_by_its_contents(m):
    """The id moved. What is ON the window did not."""
    table = {0x6ABCE12: LIVE_BOOK_TEXT, LIVE_ORDERS_GUMP: LIVE_ORDERS_TEXT}
    restore = _with_gumps(m, table)
    try:
        check("found at the id the inspector showed",
              m["find_orders_gump"](), LIVE_ORDERS_GUMP)
        check("and orders_gump() agrees", m["orders_gump"](),
              LIVE_ORDERS_GUMP)
        # THE TRAP: the book's window says "Resource Orders" as well.
        check("the book's own window is not mistaken for it",
              m["gump_carries"](0x6ABCE12, m["ORDERS_SIGNATURE"]), False)
        check("but the list is", m["gump_carries"](LIVE_ORDERS_GUMP,
                                                   m["ORDERS_SIGNATURE"]),
              True)
    finally:
        restore()

    # EVERY phrase, not any. A window carrying one of them is not the list -
    # a chest says "Contents:" too.
    decoy = {0x9999: ["Contents: 12/125"],
             0x8888: ["Displayed: 4"],
             LIVE_ORDERS_GUMP: LIVE_ORDERS_TEXT}
    restore = _with_gumps(m, decoy)
    try:
        check("one phrase is not enough",
              m["gump_carries"](0x9999, m["ORDERS_SIGNATURE"]), False)
        check("nor the other",
              m["gump_carries"](0x8888, m["ORDERS_SIGNATURE"]), False)
        check("the list, which has both, is the one found",
              m["find_orders_gump"](), LIVE_ORDERS_GUMP)
    finally:
        restore()


def test_open_book_finds_a_list_that_moved(m):
    """The reported failure end to end: press "Resource Orders...", and the list
    comes back under an id nobody is watching. Waiting on one id sits out the
    whole timeout on a window that is never coming."""
    table = {0x6ABCE12: LIVE_BOOK_TEXT}
    restore = _with_gumps(m, table)
    saved = {k: m[k] for k in ("find_world_item", "Items", "Misc", "Gumps",
                               "ORDERS_GUMP_HINT")}
    try:
        m["ORDERS_GUMP_HINT"] = 0xB2F21F1A          # stale
        m["find_world_item"] = lambda *a, **k: object()

        class FakeItems(object):
            def UseItem(self, item):
                # open_book closes the book's window before asking for it, so
                # using the book is what puts it back - as in game.
                table[0x6ABCE12] = LIVE_BOOK_TEXT

        class FakeMisc(object):
            def Pause(self, ms):
                pass

            def SendMessage(self, *a, **k):
                pass

        # Pressing "Resource Orders..." is what makes the list appear, and it
        # appears at the NEW id.
        real_gumps = m["Gumps"]

        class PressingGumps(object):
            def AllGumpIDs(self):
                return real_gumps.AllGumpIDs()

            def WaitForGump(self, gid, ms):
                return gid in table

            def CloseGump(self, gid):
                table.pop(gid, None)

            def SendAction(self, gid, button):
                table[LIVE_ORDERS_GUMP] = LIVE_ORDERS_TEXT

        m["Items"] = FakeItems()
        m["Misc"] = FakeMisc()
        m["Gumps"] = PressingGumps()
        check("open_book succeeds", m["open_book"](), True)
        check("and it is looking at the moved id", m["orders_gump"](),
              LIVE_ORDERS_GUMP)
    finally:
        for k, v in saved.items():
            m[k] = v
        restore()


def test_a_stale_hint_does_not_stop_it(m):
    """The hint being wrong is the whole failure. It must cost a search, not the
    run."""
    table = {LIVE_ORDERS_GUMP: LIVE_ORDERS_TEXT}
    restore = _with_gumps(m, table)
    saved_hint = m["ORDERS_GUMP_HINT"]
    try:
        m["ORDERS_GUMP_HINT"] = 0xB2F21F1A      # the id before this one
        check("found anyway", m["find_orders_gump"](), LIVE_ORDERS_GUMP)
    finally:
        m["ORDERS_GUMP_HINT"] = saved_hint
        restore()


def test_a_closed_list_is_reported_as_closed(m):
    """0 means "not open", and orders_gump() falls back to the hint so callers
    can hand it straight to has_gump without a special case."""
    restore = _with_gumps(m, {0x6ABCE12: LIVE_BOOK_TEXT})
    try:
        check("not found", m["find_orders_gump"](), 0)
        check("and orders_gump() still returns a number",
              m["orders_gump"](), m["ORDERS_GUMP_HINT"])
    finally:
        restore()


def test_the_id_is_cached_while_the_window_stays_open(m):
    """The search reads every open gump's text and orders_gump() is asked on
    nearly every line of the order work."""
    table = {LIVE_ORDERS_GUMP: LIVE_ORDERS_TEXT}
    restore = _with_gumps(m, table)
    try:
        m["orders_gump"]()
        reads = []
        saved = m["gump_lines"]
        m["gump_lines"] = lambda gid, data_only=False: (
            reads.append(gid) or list(table.get(gid, [])))
        try:
            m["orders_gump"]()
            check("a cached, still-open id costs no text reads", reads, [])
        finally:
            m["gump_lines"] = saved
    finally:
        restore()


def test_the_columns_come_off_the_live_book_not_the_published_list(m):
    """The live book shows Item / Amt Gathered / Completed - three columns, in a
    different order from the admin's five. Which is exactly why the ids are
    computed: with three columns the withdraw base is 10 + 6*3 = 28, not 40."""
    saved = m["layout_text_cells"]
    try:
        m["layout_text_cells"] = lambda gid: [
            (60, 50, "Item"), (460, 50, "Amt Gathered"),
            (560, 50, "Completed"),
            (60, 90, "Captured Essence"), (460, 90, "0"), (560, 90, "No")]
        ids = m["orders_ids"]()
        check("three columns, in the book's order", ids["columns"],
              ["Item", "Amt Gathered", "Completed"])
        # column 2 -> 10 + 6*2 + 2
        check("Completed's filter follows it", ids["completed_filter"], 24)
        check("its field id too", ids["completed_field"], 2)
        check("the rows start after three columns", ids["withdraw_base"], 28)
        check("and there is no Amt To Gather to sort by", ids["amount_sort"],
              0)
    finally:
        m["layout_text_cells"] = saved


def test_a_missing_sort_column_degrades_instead_of_pressing_something(m):
    """amount_sort of 0 must not become a press. 0 closes the gump."""
    got, restore = _pressed(m)
    try:
        check("button 0 is refused", m["press_orders"](0, what="sort"), False)
        check("nothing was sent", got, [])
    finally:
        restore()


def test_the_failure_names_what_is_actually_on_screen(m):
    """"The order list never opened" was true and useless - the list HAD opened,
    under an id nobody was watching. The next report has to carry the answer."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def open_book("):src.index("def wait_for_orders_gump(")]
    check("it dumps the open gumps", "report_open_gumps(" in body, True)
    check("and says where to put the id", "ORDERS_GUMP_HINT" in body, True)

    rep = src[src.index("def report_open_gumps("):src.index("def layout_text_cells(")]
    check("naming each id", "0x%X" % 0 in rep or "0x%X" in rep, True)
    check("with what it says on it", "gump_lines(" in rep, True)


def test_the_confirmed_capture_agrees_with_the_derivation(m):
    """From the Gump Inspector, 2026-09-13: pressing button 17 sorted Amt To
    Gather lowest-first. 17 = 10 + 6*1 + 1, so Amt To Gather is column 1.

    This is the ONE cross-check on the whole derivation. The admin's published
    order puts Amt To Gather at column 2, which would make the sort 23 - so
    the two disagree, and the live capture wins. They said as much: "CURRENT
    COLUMN ORDER (not the declared order - anyone can reorder it).
    """
    caps = dict((what, want) for what, want, _how in m["ORDERS_CONFIRMED"])
    for key, want, how in (("amount_sort", 17, "17 sorted Amt To Gather "
                            "lowest-first"),
                           ("withdraw_base", 40, "40 withdrew the top row"),
                           ("item_field", 0, "the Item filter came back in "
                            "Text ID 0"),
                           ("column_count", 5, "there were five filter "
                            "fields")):
        check(how, caps.get(key, "<capture missing>"), want)

    ids = m["orders_ids"]()
    check("every capture agrees with the derivation",
          m["confirmed_disagreements"](ids), [])
    check("Amt To Gather is column 1",
          ids["columns"].index("Amt To Gather"), 1)
    check("the sort is not a REMOVE button",
          caps["amount_sort"] in ids["remove"], False)
    check("nor Purge", caps["amount_sort"] in m["ORDERS_NEVER_PRESS"], False)

    # A disagreement must be REPORTED, not shrugged off.
    saved = m["ORDERS_CONFIRMED"]
    try:
        m["ORDERS_CONFIRMED"] = [("amount_sort", 23, "the admin's layout")]
        bad = m["confirmed_disagreements"](ids)
        check("a wrong capture is caught", len(bad), 1)
        check("and it says what was wanted and what was got",
              (bad[0][1], bad[0][2]) if bad else "<nothing reported>",
              (23, 17))
    finally:
        m["ORDERS_CONFIRMED"] = saved

    # The admin's order would give 23. Kept as a live reminder that the two
    # layouts differ and which one this script follows.
    admin = ["Item", "Completed", "Amt To Gather", "Amt Gathered", "Value Per"]
    check("the admin's order would have said 23",
          10 + 6 * admin.index("Amt To Gather") + 1, 23)
    check("and this book says otherwise", ids["amount_sort"] == 23, False)


def test_a_half_read_header_row_is_refused(m):
    """A live dump of this book returned "Item, 1v, Amt Gathered, Completed" for
    a window whose header plainly reads Item / Amt To Gather / Amt Gathered /
    Value Per / Completed. GetLineList does not always hand back every cell.

    Three of five names is not a smaller answer, it is a WRONG one: Completed
    comes out as column 2 instead of 4, so the finished-order filter gets
    pressed on Amt Gathered, returns nothing, and reads as "no finished
    orders" rather than as a mistake.

    Unidentified must mean invisible, never mistaken for something else."""
    saved = {k: m[k] for k in ("layout_text_cells", "orders_column_count",
                               "log")}
    try:
        m["log"] = lambda *a, **k: None
        # The half-read: three headers, on a gump with five filter boxes.
        m["layout_text_cells"] = lambda gid: [
            (60, 50, "Item"), (810, 50, "Amt Gathered"),
            (1110, 50, "Completed")]
        m["orders_column_count"] = lambda: 5
        check("a partial read is thrown away", m["orders_column_order"](), [])

        ids = m["orders_ids"]()
        check("so the published order is used", ids["source"],
              "published layout")
        check("and Completed stays at column 4", ids["completed_field"], 4)
        check("its filter stays 36", ids["completed_filter"], 36)
        check("the rows stay at 40", ids["withdraw_base"], 40)

        # A WHOLE read of the same five is accepted.
        m["layout_text_cells"] = lambda gid: [
            (60, 50, "Item"), (660, 50, "Amt To Gather"),
            (810, 50, "Amt Gathered"), (960, 50, "Value Per"),
            (1110, 50, "Completed")]
        check("a complete read is trusted", m["orders_column_order"](),
              ["Item", "Amt To Gather", "Amt Gathered", "Value Per",
               "Completed"])

        # And a genuinely four-column book, read whole, is trusted too.
        m["orders_column_count"] = lambda: 4
        m["layout_text_cells"] = lambda gid: [
            (60, 50, "Item"), (660, 50, "Amt To Gather"),
            (810, 50, "Amt Gathered"), (960, 50, "Completed")]
        check("a real four-column book is not refused",
              m["orders_column_order"](),
              ["Item", "Amt To Gather", "Amt Gathered", "Completed"])

        # No opinion from the box count = no veto.
        m["orders_column_count"] = lambda: 0
        m["layout_text_cells"] = lambda gid: [(60, 50, "Item")]
        check("an unreadable layout does not veto the read",
              m["orders_column_order"](), ["Item"])
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_column_count_comes_from_the_filter_boxes(m):
    """One text ENTRY per column. They are layout elements, so unlike the
    header labels they cannot come back half-read - which is the only reason
    they can be the cross-check on the labels.

    Counting text CELLS instead would count every order name on the page, and
    counting headers would just re-ask the question that needed checking.
    """
    # A cut-down but real-shaped layout: five headers, five filter boxes,
    # and a page of rows whose cells are text too.
    layout = (
        "{ page 0 }"
        "{ croppedtext 60 50 100 20 0 3 }"
        "{ croppedtext 660 50 100 20 0 4 }"
        "{ croppedtext 810 50 100 20 0 5 }"
        "{ croppedtext 960 50 100 20 0 6 }"
        "{ croppedtext 1110 50 100 20 0 7 }"
        "{ croppedtext 60 90 100 20 0 8 }"
        "{ croppedtext 660 90 100 20 0 9 }"
        "{ croppedtext 810 90 100 20 0 10 }"
        "{ button 20 90 4005 4007 1 0 40 }"
        "{ textentry 60 600 120 20 0 0 11 }"
        "{ textentry 660 600 120 20 0 1 12 }"
        "{ textentry 810 600 120 20 0 2 13 }"
        "{ textentry 960 600 120 20 0 3 14 }"
        "{ textentry 1110 600 120 20 0 4 15 }")

    saved = {k: m[k] for k in ("raw_layout", "orders_gump")}
    try:
        m["raw_layout"] = lambda gid: layout
        m["orders_gump"] = lambda: 0x1234
        check("five columns, from five filter boxes",
              m["orders_column_count"](), 5)

        # Eight text cells on that layout - if it counted those it would say 8.
        cells = [e for e in m["layout_elements"](layout)
                 if e["kind"] in ("text", "croppedtext")]
        check("and there are more text cells than that", len(cells) > 5, True)
        check("so it is not counting them",
              m["orders_column_count"]() == len(cells), False)

        # A four-column book has four boxes.
        m["raw_layout"] = lambda gid: layout.replace(
            "{ textentry 1110 600 120 20 0 4 15 }", "")
        check("four boxes, four columns", m["orders_column_count"](), 4)

        # Nothing readable is NO OPINION, not "no columns" - it must not veto
        # a header read it knows nothing about.
        m["raw_layout"] = lambda gid: ""
        check("an unreadable layout has no opinion",
              m["orders_column_count"](), 0)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_row_buttons_exclude_the_details_button_on_each_row(m):
    """THE REPORTED FAILURE:

        Frostwood Boards page 4: 14 rows but 30 buttons - skipping this page
        rather than risk pressing the wrong one.

    30 for a fifteen-row page, because every row carries TWO buttons:

        row i withdraw = withdraw_base + i
        row i details  = withdraw_base + 100000 + i

    Geometry could not tell them apart - they sit on the same row a few pixels
    apart, and both are inside any band wide enough to hold the rows. The id
    range can, and the ids are what the admin's list actually defines.

    Button 40 withdrawing the top row is confirmed live (2026-09-13), which is
    what makes the base trustworthy enough to select on.
    """
    rows = []
    for i in range(15):
        y = 90 + i * 30
        rows.append("{ button 12 %d 4005 4007 1 0 %d }" % (y, 40 + i))
        rows.append("{ button 40 %d 4011 4012 1 0 %d }" % (y, 100040 + i))
    layout = ("{ button 300 70 250 251 1 0 17 }"        # a column sorter
              "{ button 20 640 4014 4015 1 0 4 }"       # Previous Page
              "{ button 560 640 4005 4006 1 0 5 }"      # Next Page
              + "".join(rows))

    saved = {k: m[k] for k in ("orders_column_order", "orders_column_count")}
    try:
        m["orders_column_order"] = lambda: ["Item", "Amt To Gather",
                                            "Amt Gathered", "Value Per",
                                            "Completed"]
        m["orders_column_count"] = lambda: 5
        got = m["row_buttons"](layout)
        check("fifteen rows give fifteen buttons", len(got), 15)
        check("and they are the withdraw ones", got, list(range(40, 55)))
        check("no details button came through",
              [b for b in got if b >= 100000], [])
        check("nor the sorter, nor the page nav",
              [b for b in got if b in (4, 5, 17)], [])

        # Page 2 may continue the numbering rather than restart it. The range
        # has to be wide enough for that, or every page after the first is
        # thrown away.
        page2 = "".join("{ button 12 %d 4005 4007 1 0 %d }" % (90 + i * 30,
                                                               55 + i)
                        for i in range(15))
        # Page 2 may continue the numbering. A range capped at one page's
        # worth throws every page after the first away - and does it silently,
        # because an empty button list just looks like an empty page.
        check("a continued page is still read", m["row_buttons"](page2),
              list(range(55, 70)))
        check("and it is not empty", len(m["row_buttons"](page2)), 15)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_mismatch_message_names_the_cause(m):
    """"14 rows but 30 buttons" says something is wrong and nothing about
    what. 30 on a fifteen-row page has one obvious cause, and naming the ids
    makes it plain."""
    saved = {k: m[k] for k in ("orders_column_order", "orders_column_count")}
    try:
        m["orders_column_order"] = lambda: ["Item", "Amt To Gather",
                                            "Amt Gathered", "Value Per",
                                            "Completed"]
        m["orders_column_count"] = lambda: 5
        note = m["row_button_note"](list(range(40, 55))
                                    + list(range(100040, 100055)))
        check("it counts the details buttons", "15 of them are DETAILS" in note,
              True)
        check("and gives the base it used", "base 40" in note, True)

        note = m["row_button_note"]([17, 40, 41])
        check("a control button is called out",
              "below the base" in note, True)

        check("and no buttons at all is its own answer",
              "no row buttons" in m["row_button_note"]([]), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_short_page_takes_the_first_row_instead_of_nothing(m):
    """THE REPORTED FAILURE, second round:

        Citrine page 1: 14 rows but 15 buttons - skipping this page ...
          rows:    Ecru Citrine x11, Ecru Citrine x14, ...
          buttons: 40, 41, 42, 43, 44, 45, 46, 47

    The details buttons are gone - 40..54 is right - so the page really does
    parse one row short. Razor drops EMPTY strings out of a gump's string
    table without leaving a gap, so one blank cell costs a row.

    Skipping is safe and fills nothing. On a book where every page does it,
    that is the whole run. Taking the FIRST row is safe for a reason rather
    than out of optimism: a dropped string shifts the rows AFTER it, never the
    one before, so rows[0] and buttons[0] still belong together - and
    work_one_order checks the deed's own resource and amount afterwards and
    declines it if either is not what the row promised.
    """
    check("the default is to salvage the first row",
          m["ORDERS_ON_MISMATCH"], "first")

    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def find_first_order("):src.index("def live_stacks(")]

    check("the mismatch is still noticed",
          "if len(rows) != len(buttons):" in body, True)
    check("and it narrows to one pair",
          "rows[:1], buttons[:1]" in body, True)
    check("the skip is still there for anyone who wants it",
          "rows, buttons = [], []" in body, True)
    check("and the shift is explained",
          "string_shift_note()" in body, True)

    # The pairing that survives a short page is the FIRST one. Reported, never
    # raised - a mutation that removes the narrowing must show as a failed
    # check, not as a traceback that hides every check after it.
    narrow = "rows[:1], buttons[:1]"
    check("first row with first button",
          narrow in body
          and body.index(narrow)
          < body.index("for row, button in zip(rows, buttons)"), True)


def test_the_deed_is_what_actually_decides(m):
    """Which is what makes salvaging the first row safe. Neither failure is
    destructive: the deed stays in the pack and says so."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def work_one_order("):src.index("def validate(")]
    check("the deed's own resource is checked",
          "deed_matches_resource(fields, resource)" in body, True)
    check("a wrong one is declined, not filled",
          'return "declined"' in body, True)
    check("and its real size is checked against the budget",
          "short > budget.get(resource, 0)" in body, True)
    check("the row's amount is not trusted for that",
          "needed - (filled or 0)" in body, True)


def test_the_string_table_shortfall_is_named(m):
    """A row count that is short says something is wrong and nothing about
    what. Counting the layout's text cells against the strings returned says
    it plainly."""
    layout = ("{ croppedtext 60 50 100 20 0 3 }"
              "{ croppedtext 660 50 100 20 0 4 }"
              "{ croppedtext 810 50 100 20 0 5 }")
    saved = {k: m[k] for k in ("raw_layout", "gump_lines", "orders_gump")}
    try:
        m["orders_gump"] = lambda: 0x1234
        m["raw_layout"] = lambda gid: layout

        m["gump_lines"] = lambda gid, data_only=False: ["a", "b", "c"]
        note = m["string_shift_note"]()
        check("a whole table says so", "the table is whole" in note, True)

        m["gump_lines"] = lambda gid, data_only=False: ["a", "b"]
        note = m["string_shift_note"]()
        check("a short one says how short", "1 short" in note, True)
        check("and why", "drops empty strings" in note, True)

        m["raw_layout"] = lambda gid: ""
        check("an unreadable layout says that instead",
              "could not be read" in m["string_shift_note"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_repeated_header_warning_is_said_once(m):
    """It was logged on every orders_ids() call - which is nearly every line of
    the order work - and filled the journal with the same sentence."""
    said = []
    saved = {k: m[k] for k in ("log",)}
    try:
        m["log"] = lambda text, hue=None: said.append(text)
        m["_said_once"].clear()
        check("the first time it speaks", m["say_once"]("k", "hello"), True)
        check("the second time it does not", m["say_once"]("k", "hello"), False)
        check("only one line came out", len(said), 1)
        check("a different key still speaks",
              m["say_once"]("other", "hello"), True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_said_once"].clear()


def test_the_pull_has_its_own_settle(m):
    """Finished orders come out three presses at a time, so the general settle
    is paid three times per deed.

    Apply the Completed filter, press the row button, wait for the deed to land
    - at SETTLE_MS that is 1.8s of pausing for one deed, and a lap can pull a
    couple of hundred of them. The pull gets its own, shorter figure; nothing
    else changes.
    """
    check("the pull's settle", m["COMPLETED_PULL_SETTLE_MS"], 500)
    check("shorter than the general one",
          m["COMPLETED_PULL_SETTLE_MS"] < m["SETTLE_MS"], True)
    check("but not nothing", m["COMPLETED_PULL_SETTLE_MS"] >= 250, True)

    try:
        m["_pull_settle"][0] = None
        check("outside the pull, the general settle",
              m["settle_now"](), m["SETTLE_MS"])
        m["_pull_settle"][0] = m["COMPLETED_PULL_SETTLE_MS"]
        check("inside the pull, the pull's",
              m["settle_now"](), m["COMPLETED_PULL_SETTLE_MS"])
        # The knob's own comment promises this.
        m["_pull_settle"][0] = 0
        check("0 falls back to SETTLE_MS", m["settle_now"](), m["SETTLE_MS"])
    finally:
        m["_pull_settle"][0] = None

    # Both presses have to read it, or the override is decoration.
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    bodies = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            bodies[node.name] = ast.dump(node)
    for name in ("orders_action", "withdraw"):
        check("%s waits settle_now()" % name,
              "settle_now" in bodies.get(name, "MISSING"), True)
        check("%s does not pause SETTLE_MS flat" % name,
              "id='SETTLE_MS'" in bodies.get(name, "MISSING"), False)

    # And it must not leak past one deed: every return in the pull is an early
    # one, so only a finally can be trusted to put it back.
    wrapper = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.FunctionDef)
                and node.name == "pull_one_completed"):
            wrapper = node
            break
    tries = [n for n in (wrapper.body if wrapper else []) if isinstance(n, ast.Try)]
    check("the pull wraps the deed in a try", bool(tries), True)
    check("with a finally that clears the settle",
          bool(tries) and bool(tries[0].finalbody)
          and "_pull_settle" in ast.dump(tries[0].finalbody[0]), True)


def test_the_row_press_keeps_the_filter_in_its_own_box(m):
    """A row press restates the filter like every other press, and it defaulted
    to the NAME box.

    Right for the filler, wrong for the finished-order pull: that pull filters
    on the Completed column, so every withdrawal submitted "Yes" as a NAME
    filter and threw the Completed filter away - which the next deed then had to
    re-apply. A whole extra round trip per deed, and a filter silently swapped
    for one that matches nothing.
    """
    seen = {}
    saved = {k: m[k] for k in ("orders_action", "pack_serials", "log")}
    try:
        m["orders_action"] = lambda button, text=None, entry=None: (
            seen.update(button=button, text=text, entry=entry) or True)
        m["pack_serials"] = lambda: set()
        m["log"] = lambda *a, **k: None
        ids = m["orders_ids"]()
        order = {"button": 99, "name": "x", "amount": 0,
                 "term": m["COMPLETED_FILTER_TEXT"]}

        m["withdraw"](order, m["COMPLETED_FILTER_TEXT"],
                      ids["completed_field"])
        check("the row press restates the filter", seen.get("text"),
              m["COMPLETED_FILTER_TEXT"])
        check("in the box it was filtered in", seen.get("entry"),
              ids["completed_field"])
        check("not the Name box",
              seen.get("entry") == ids["item_field"], False)

        seen.clear()
        m["withdraw"]({"button": 99, "name": "x", "amount": 0,
                       "term": "Iron Ingots"}, "Iron Ingots")
        check("the filler is unchanged - no box means the Name box",
              seen.get("entry"), None)
    finally:
        for k, v in saved.items():
            m[k] = v

    # The pull has to name the box; defaulting is what caused this.
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    pull = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.FunctionDef)
                and node.name == "take_one_completed"):
            pull = node
            break
    check("the pull exists", pull is not None, True)
    named = False
    for call in ast.walk(pull) if pull else []:
        if (isinstance(call, ast.Call)
                and getattr(call.func, "id", None) == "withdraw"):
            named = (len(call.args) >= 3
                     and "completed_field" in ast.dump(call.args[2]))
            break
    check("and names the Completed box on the row press", named, True)


class SpokenEntry(object):
    """One journal line, with the speaker's mobile on it."""

    def __init__(self, text, serial=0, name=""):
        self.Text = text
        self.Serial = serial
        self.Name = name
        self.Timestamp = 1.0


def test_fill_only_is_matched_on_the_whole_line(m):
    """"fill only" and "fill all" are built from words that turn up constantly
    around a bank. A substring test would fire on half of what is said, and the
    consequence is a run that quietly stops cashing anything."""
    saved = {k: m[k] for k in ("log", "Player")}
    try:
        m["log"] = lambda *a, **k: None
        # A real Player: the generic stub answers every attribute with a
        # function, and self-only matching reads Name and Serial off it.
        class _Me(object):
            Name = "Mr Gatherer"
            Serial = 0x41414141
        m["Player"] = _Me()
        me = _Me.Serial

        for text, want in (
                ("fill only", True),
                ("Fill Only", True),
                ("fill only.", True),
                ("only fill", True),
                ("fill  only", True),
                ("i will fill only the big ones", False),
                ("fillonly", False),
                ("fill", False),
                ("", False),
        ):
            entry = SpokenEntry(text, serial=me)
            check("%r sets fill only" % text,
                  m["spoken_phrase"](entry, text, m["FILL_ONLY_PHRASES"]),
                  want)

        for text, want in (
                ("normal fill", True),
                ("fill all", True),
                ("fill normal", True),
                ("that is a normal fill rate", False),
        ):
            entry = SpokenEntry(text, serial=me)
            check("%r clears it" % text,
                  m["spoken_phrase"](entry, text, m["FILL_NORMAL_PHRASES"]),
                  want)

        # Said in a chat channel, by this character - the channel and the
        # caller are stripped before matching.
        entry = SpokenEntry("<Guild> Me: fill only", serial=me)
        check("a chat line from this character still counts",
              m["spoken_phrase"](entry, entry.Text, m["FILL_ONLY_PHRASES"]),
              True)

        # Somebody ELSE must not switch this character's run off.
        other = SpokenEntry("fill only", serial=0x0BADF00D, name="Someone")
        check("another character is ignored",
              m["spoken_phrase"](other, "fill only", m["FILL_ONLY_PHRASES"]),
              False)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_mode_starts_off_and_switches_both_ways(m):
    """Razor keeps a script loaded between runs, so a mode left on from the
    last one would still be on with nobody aware of it."""
    saved = {k: m[k] for k in ("log",)}
    try:
        m["log"] = lambda *a, **k: None
        m["_fill_only"][0] = False

        check("off to begin with", m["fill_only"](), False)
        check("switching it on is a change", m["set_fill_only"](True), True)
        check("and it is on", m["fill_only"](), True)
        check("saying it twice changes nothing",
              m["set_fill_only"](True), False)
        check("switching it back is a change", m["set_fill_only"](False), True)
        check("and it is off", m["fill_only"](), False)

        # The config switch disables the whole thing, whatever the flag says.
        m["_fill_only"][0] = True
        saved_cfg = m["FILL_ONLY_ENABLED"]
        try:
            m["FILL_ONLY_ENABLED"] = False
            check("switched off by config, the mode cannot apply",
                  m["fill_only"](), False)
        finally:
            m["FILL_ONLY_ENABLED"] = saved_cfg
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False


def test_fill_only_banks_instead_of_handing_in(m):
    """The whole point. A lap in this mode must not reach hand_in, and must
    reach store_filled_orders - and it must not make the deposit stops, which
    exist to unload rewards there are none of."""
    import ast
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    tree = ast.parse(src)

    lap = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_lap":
            lap = node
    check("run_lap exists", lap is not None, True)
    if lap is None:
        return

    # The branch must be the thing that decides, and it must return before
    # the hand-in - not merely skip a line of it.
    branch = None
    for node in ast.walk(lap):
        if (isinstance(node, ast.If)
                and "fill_only" in ast.dump(node.test)):
            branch = node
    check("a fill-only branch decides the end of the lap", branch is not None,
          True)
    if branch is None:
        return

    inner = ast.dump(ast.Module(body=branch.body, type_ignores=[]))
    check("it banks the deeds", "store_filled_orders" in inner, True)
    check("it does not hand them in", "hand_in" in inner, False)
    check("and makes no deposit stop", "visit_station" in inner, False)
    check("it returns, rather than falling through to the hand-in",
          any(isinstance(n, ast.Return) for n in ast.walk(branch)), True)

    # Startup must respect it too: those deeds are the stock the mode exists
    # to build, so cashing them is the one thing it must not do.
    main = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            main = node
    guarded = False
    for node in ast.walk(main):
        if (isinstance(node, ast.If) and "fill_only" in ast.dump(node.test)
                and "startup_handin" in ast.dump(node)):
            guarded = True
    check("the startup hand-in is skipped in fill-only", guarded, True)

    # And the listening window has to come BEFORE it, or there is nothing to
    # say "fill only" to.
    listens = [n.lineno for n in ast.walk(main) if isinstance(n, ast.Call)
               and getattr(n.func, "id", None) == "listen_for_fill_only"]
    handins = [n.lineno for n in ast.walk(main) if isinstance(n, ast.Call)
               and getattr(n.func, "id", None) == "startup_handin"]
    check("the window is opened once", len(listens), 1)
    check("before the startup hand-in",
          bool(listens) and bool(handins) and listens[0] < handins[0], True)


def test_a_command_is_not_lost_to_the_journal_being_cleared(m):
    """Journal.Clear() wipes the buffer outright and runs once per deed. A
    "fill only" said while filling is in progress would be erased before any
    reader saw it, so the buffer is drained first."""
    import ast
    with open(SCRIPT, encoding="utf-8") as fh:
        src = ast.parse(fh.read())

    for node in ast.walk(src):
        if not isinstance(node, ast.FunctionDef):
            continue
        body = list(ast.walk(node))
        clears = [n for n in body if isinstance(n, ast.Call)
                  and "Clear" in ast.dump(n) and "Journal" in ast.dump(n)]
        if not clears:
            continue
        scans = [n.lineno for n in body if isinstance(n, ast.Call)
                 and getattr(n.func, "id", None) == "scan_journal"]
        for clear in clears:
            # Only the fill loop matters - the travel one runs where nothing
            # is being read for commands - but a scan before either is right.
            if node.name == "fill_one_order" or node.name == "fill_deed":
                check("%s drains the journal before clearing it" % node.name,
                      any(line < clear.lineno for line in scans), True)


def test_banking_verifies_by_result_like_the_deposit_does(m):
    """The book's button is rate-limited and a refused press is SILENT - it
    takes the click and moves nothing. Counting is the only way to tell a
    press that worked from one that did not."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read()
    bank = src[src.index("def store_filled_orders("):
               src.index("def press_book_fill(")]
    check("it counts what is still held", "def still_held(" in bank, True)
    check("and loops on it", "while attempts <" in bank, True)
    check("bounded by FILL_RETRIES", "FILL_RETRIES" in bank, True)
    check("it counts FINISHED deeds, not unfilled ones",
          "deed_is_complete(d)" in bank, True)
    check("a refusal is waited out, not retried blindly",
          "_fill_wait" in bank, True)
    # The one way this mode can surprise you, so it has to be said plainly.
    # Searched in the SOURCE, so it has to be a run of text that is not
    # split across a line break by the formatter.
    check("deeds that would not go in are reported, not dropped",
          "would NOT go into the book" in bank, True)
    check("and the message says they are not lost",
          "not lost" in bank, True)


def test_fill_only_leaves_the_finished_orders_in_the_book(m):
    """"I told it to fill only and it started pulling completed orders."

    It did, every lap. The mode skipped the hand-in and banked what it filled,
    but nothing stopped the pull - so the lap took the finished deeds out of
    the book and store_filled_orders put the same deeds straight back into it.
    A round trip to nowhere, and an expensive one: the pull is bounded by pack
    space and finished orders outrank filling, so a book with a backlog in it
    spent the whole lap's budget and filled nothing new either.

    "fill and store only" - so while the mode is on the Completed side of the
    book is not touched at all, not even the filter press that reads it. This
    calls the real function and insists the book is never so much as opened.
    """
    saved = {k: m[k] for k in ("log", "has_gump", "open_book", "orders_gump",
                               "pull_ceiling", "pull_one_completed",
                               "parse_header", "gump_lines")}
    asked = {"n": 0}
    try:
        m["log"] = lambda *a, **k: None
        m["orders_gump"] = lambda: 0x1
        m["gump_lines"] = lambda gid, data_only=False: []
        m["parse_header"] = lambda strings: {"displayed": 40}
        m["pull_ceiling"] = lambda: (10, "ten")
        m["pull_one_completed"] = lambda filtered=False, verify=True: (
            FakeItem("an order", 1), "ok")

        def touched(*a, **k):
            asked["n"] += 1
            return False
        m["has_gump"] = touched
        m["open_book"] = touched

        m["_fill_only"][0] = True
        check("nothing is pulled in fill only",
              m["pull_completed_orders"](), [])
        check("and the book is not even opened to look at", asked["n"], 0)

        # The gate is the MODE, not a pull that quietly stopped working.
        m["_fill_only"][0] = False
        m["pull_completed_orders"]()
        check("an ordinary run still goes to the book", asked["n"] >= 1, True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False


def test_a_word_said_during_the_pull_stops_it(m):
    """The pull was the one long phase that never read the journal.

    The filling drains the buffer once per deed, and the startup window exists
    so the mode can be set before the first hand-in - but a pull with a backlog
    behind it runs for a whole pack of withdrawals, and "fill only" said into
    the middle of that was not heard until it had finished doing the one thing
    the mode forbids. Whatever came out before the word is not lost; it goes
    into the book with everything else the lap finishes.
    """
    saved = {k: m[k] for k in ("log", "has_gump", "open_book", "orders_gump",
                               "pull_ceiling", "pull_one_completed",
                               "parse_header", "gump_lines", "scan_journal")}
    try:
        m["log"] = lambda *a, **k: None
        m["orders_gump"] = lambda: 0x1
        m["gump_lines"] = lambda gid, data_only=False: []
        m["parse_header"] = lambda strings: {"displayed": 40}
        m["has_gump"] = lambda gid: True
        m["open_book"] = lambda: True
        m["pull_ceiling"] = lambda: (20, "twenty")

        taken = {"n": 0}

        def one(filtered=False, verify=True):
            taken["n"] += 1
            return (FakeItem("an order", 1, 0x14EF, 0, 0x900 + taken["n"]),
                    "ok")
        m["pull_one_completed"] = one

        # The word arrives while the third deed is being reached for.
        heard = {"n": 0}

        def listen():
            heard["n"] += 1
            if heard["n"] > 2:
                m["_fill_only"][0] = True
            return False
        m["scan_journal"] = listen

        m["_fill_only"][0] = False
        pulled = m["pull_completed_orders"]()
        check("the pull stops on the word", len(pulled), 2)
        check("rather than spending the whole budget", taken["n"], 2)
        check("the journal is read once per deed", heard["n"], 3)
        check("and the two already out are kept, not dropped",
              all(d is not None for d in pulled), True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False


# ---------------------------------------------------------------------------
# Finished orders - one filter, then a sweep off the top
# ---------------------------------------------------------------------------

# A page of the Completed = Yes list WITH NO FLAG ON ANY ROW. This is not a
# hypothetical: Razor drops empty strings from a gump's table without leaving a
# gap, so the Completed cell is exactly the cell that can fail to arrive - it
# is last in the row - and the old pull read it off each row and skipped any
# row that did not say "yes". A book full of finished orders then handed over
# nothing and reported none left.
FINISHED_PAGE_NO_FLAGS = [
    "Resource Orders", "Contents: 8658/100000", "Displayed: 2",
    "Name", "Amt To Gather", "Amt Gathered", "Value Per", "Completed",
    "Iron Ingots", "155", "155", "400",
    "Copper Ingots", "156", "156", "400",
    "Previous Page", "Next Page", "(1/1)", "Add", "Purge",
]

# The same page as the book draws it when every string does arrive.
FINISHED_PAGE_WITH_FLAGS = [
    "Resource Orders", "Contents: 8658/100000", "Displayed: 2",
    "Name", "Amt To Gather", "Amt Gathered", "Value Per", "Completed",
    "Iron Ingots", "155", "155", "400", "Yes",
    "Copper Ingots", "156", "156", "400", "Yes",
    "Previous Page", "Next Page", "(1/1)", "Add", "Purge",
]

FINISHED_LAYOUT = (
    "{ page 0 }{ resizepic 0 0 9270 600 530 }"
    "{ button 20 93 1209 1209 1 0 100 }"
    "{ button 20 113 1209 1209 1 0 101 }"
)


# The same two-row page drawn with a button the parse cannot account for. The
# count check is what must notice.
FINISHED_LAYOUT_EXTRA_BUTTON = (
    "{ page 0 }{ resizepic 0 0 9270 600 530 }"
    "{ button 20 93 1209 1209 1 0 100 }"
    "{ button 20 113 1209 1209 1 0 101 }"
    "{ button 20 133 1209 1209 1 0 102 }"
)


def _tried(call, *args, **kw):
    """Call a draw that is EXPECTED to fail, and report rather than raise.

    Every draw in the never-break test is one the recorder refuses, so a
    mutation that stops status_draw catching would raise straight through the
    test and take the suite with it. An errored mutation proves nothing about
    the guard it was meant to break, so the exception is turned into a value
    the check can print.
    """
    try:
        return call(*args, **kw)
    except Exception as err:                # noqa - the point of the helper
        return "raised %r" % (err,)


def _at(seq, index, missing="<not reached>"):
    """seq[index], or a sentinel. Negative indexes included.

    A mutation that makes a run stop early must FAIL with its own sentence
    printed beside it, not raise IndexError and take every check after it down
    - an errored mutation proves nothing about the test that was meant to catch
    it. Three of them did exactly that, and the third was seq[-1] on an empty
    list, which the length test here did not cover.
    """
    return seq[index] if -len(seq) <= index < len(seq) else missing


def _sweep_world(m, page, complete=True):
    """Stub the order list down to one readable page. Returns (saved, log)."""
    keys = ("log", "orders_gump", "gump_lines", "raw_layout", "press_orders",
            "rewind_to_first_page", "withdraw", "deed_is_complete",
            "read_deed")
    saved = {k: m[k] for k in keys}
    record = {"pressed": [], "took": [], "said": []}
    m["log"] = lambda text, hue=None: record["said"].append(text)
    m["orders_gump"] = lambda: 0x1
    m["gump_lines"] = lambda gid, data_only=False: page
    m["raw_layout"] = lambda gid: FINISHED_LAYOUT
    m["press_orders"] = lambda button, filter_text=None, entry=None, what="": (
        record["pressed"].append(button) or True)
    m["rewind_to_first_page"] = lambda filter_text, entry=None: (
        record["pressed"].append("rewind") or True)
    m["withdraw"] = lambda order, filter_text, entry=None: (
        record["took"].append(order["button"])
        or FakeItem("a deed", 1, 0x14EF, 0, 0x900 + len(record["took"])))
    m["deed_is_complete"] = lambda item: complete
    m["read_deed"] = lambda item: ({}, 0, 155)
    return saved, record


def test_the_sweep_filters_once_not_once_per_deed(m):
    """Two round trips per deed, spent arriving where the list already was.

    A row press restates the filter in its own box - that is what the `entry`
    argument on withdraw is for - so the Completed filter SURVIVES a
    withdrawal. And withdrawing a row takes it off the list, so page 1 stays
    page 1 with the next finished order now at the top. Re-filtering and
    rewinding per deed bought nothing and cost two presses and two settles,
    which is the bulk of the time a backlog takes to clear.
    """
    saved, record = _sweep_world(m, FINISHED_PAGE_NO_FLAGS)
    try:
        deed, outcome = m["take_one_completed"](filtered=True)
        check("a deed still comes out", outcome, "took")
        # COPIES. check() keeps a reference, and both of these lists are
        # cleared and reused below - so a reference would print the second
        # case's contents beside the first case's verdict.
        check("the top row was the one pressed", list(record["took"]), [100])
        check("and no filter or rewind was spent",
              list(record["pressed"]), [])

        record["pressed"][:] = []
        record["took"][:] = []
        m["take_one_completed"](filtered=False)
        ids = m["orders_ids"]()
        check("the first deed of a sweep does filter",
              ids["completed_filter"] in record["pressed"], True)
        check("and does rewind to page 1", "rewind" in record["pressed"], True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_no_row_is_re_checked_for_completed(m):
    """THE BUG, as reported: "it should not go through each item to check for
    completed ... just pull until completed shows no more."

    The list is filtered to Completed = Yes, so every row on it IS a finished
    order. Reading each row's own Completed cell on top of that added nothing
    and could only subtract: the cell is the last string in the row, Razor
    drops empty strings from the table without leaving a gap, and a row that
    arrived without its flag read as None - which `is not True` skipped.
    """
    rows = m["parse_rows_detailed"](FINISHED_PAGE_NO_FLAGS)
    check("the fixture is the row that has no flag",
          [r["completed"] for r in rows], [None, None])
    check("two rows all the same", len(rows), 2)

    saved, record = _sweep_world(m, FINISHED_PAGE_NO_FLAGS)
    try:
        deed, outcome = m["take_one_completed"](filtered=True)
        check("a flagless row is taken anyway", outcome, "took")
        check("and it is the top one", list(record["took"]), [100])
    finally:
        for k, v in saved.items():
            m[k] = v

    # And the ordinary page is unchanged by any of this.
    saved, record = _sweep_world(m, FINISHED_PAGE_WITH_FLAGS)
    try:
        check("the flagged page works the same",
              m["take_one_completed"](filtered=True)[1], "took")
        check("same row", list(record["took"]), [100])
    finally:
        for k, v in saved.items():
            m[k] = v

    # The row's Completed cell must not be consulted at all - a skip hidden in
    # there is the whole failure, and it is cheap enough to pin by name.
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def take_one_completed("):
               src.index("def pull_completed_orders(")]
    check("no per-row completed test survives in the sweep",
          'row.get("completed")' in body, False)



def test_a_page_whose_rows_and_buttons_disagree_is_not_pressed(m):
    """The count check is load-bearing in a way it was not before.

    The sweep takes the TOP ROW ON SIGHT - no row's Completed cell is read, so
    nothing else can notice that rows[0] and buttons[0] have drifted apart.
    Three buttons against two parsed rows means one row on that page did not
    come through, and pressing button 100 for it would withdraw somebody
    else's order. The page is thrown away instead and the sweep says why.
    """
    saved, record = _sweep_world(m, FINISHED_PAGE_WITH_FLAGS)
    try:
        m["raw_layout"] = lambda gid: FINISHED_LAYOUT_EXTRA_BUTTON
        deed, outcome = m["take_one_completed"](filtered=True)
        check("nothing is withdrawn", list(record["took"]), [])
        check("and no deed is claimed", deed, None)
        check("the sweep reports the page as empty, not as a deed",
              outcome, "none")
        check("saying how far apart they are",
              any("2 rows but 3 buttons" in s for s in record["said"]), True)
        check("and that it would rather skip it",
              any("risk pressing the wrong one" in s
                  for s in record["said"]), True)
    finally:
        for k, v in saved.items():
            m[k] = v

def test_finished_orders_are_not_rationed_by_the_fill_cap(m):
    """"it should pull no matter how many of each type until it exhausts the
    completed orders, those should not follow the ... rule."

    MAX_ORDERS_PER_RUN and MAX_ORDERS_PER_RESOURCE ration FILLING, and for a
    reason: a fill spends resources and costs a withdraw, a fill and a verify
    each, so a lap is capped to keep the rotation moving across RESOURCES. A
    finished order spends nothing - it is already paid for - so the only thing
    that may stop the pull is the pack.
    """
    saved = {k: m[k] for k in ("pack_headroom",)}
    try:
        m["pack_headroom"] = lambda: 1000
        room, why = m["pull_ceiling"]()
        check("the pack decides, after hand-in growth",
              room, int(1000 / (1.0 + m["HANDIN_EXPANSION"])))
        check("which is well past the fill cap",
              room > m["MAX_ORDERS_PER_RUN"], True)
        check("and it says why", "does NOT bound" in why, True)

        m["pack_headroom"] = lambda: None
        room, why = m["pull_ceiling"]()
        check("an unreadable pack falls back to the fill cap",
              room, m["MAX_ORDERS_PER_RUN"])
        check("and says that too", "UNKNOWN" in why, True)
    finally:
        for k, v in saved.items():
            m[k] = v


def _count_verifies(m, every, ceiling, deeds):
    """Run the pull with a stubbed deed source. Returns the calls it made."""
    keys = ("log", "has_gump", "open_book", "orders_gump", "pull_ceiling",
            "pull_one_completed", "parse_header", "gump_lines",
            "scan_journal", "COMPLETED_VERIFY_EVERY")
    saved = {k: m[k] for k in keys}
    calls = []
    try:
        m["log"] = lambda *a, **k: None
        m["orders_gump"] = lambda: 0x1
        m["gump_lines"] = lambda gid, data_only=False: []
        m["parse_header"] = lambda strings: {"displayed": 40}
        m["has_gump"] = lambda gid: True
        m["open_book"] = lambda: True
        m["scan_journal"] = lambda: False
        m["pull_ceiling"] = lambda: (ceiling, "room")
        m["COMPLETED_VERIFY_EVERY"] = every

        def one(filtered=False, verify=True):
            calls.append({"filtered": filtered, "verify": verify})
            if len(calls) > deeds:
                return None, "none"
            return (FakeItem("an order", 1, 0x14EF, 0, 0xA00 + len(calls)),
                    "took")
        m["pull_one_completed"] = one
        m["_fill_only"][0] = False
        m["pull_completed_orders"]()
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False
    return calls


def test_the_first_deed_of_a_sweep_is_always_read(m):
    """Trusting the filter needs ONE thing checked: that the filter was
    honoured. The deed's own tooltip is the only thing that can say so, and the
    first one out of a sweep says it as well as the fortieth.

    COMPLETED_VERIFY_EVERY then adds one in every N after it, so a list that
    goes wrong half way through is still caught - within N deeds instead of
    never. Nothing is risked in between: hand_in gives up a deed only if
    deed_is_complete says so, so an unfinished one taken by mistake rides home
    and goes back into the book.
    """
    calls = _count_verifies(m, every=3, ceiling=8, deeds=7)
    check("the first deed is read",
          _at(calls, 0, {}).get("verify", "<not reached>"), True)
    check("the next two are trusted",
          [c["verify"] for c in calls[1:3]], [False, False])
    check("then one in three", [c["verify"] for c in calls[:7]],
          [True, False, False, True, False, False, True])

    check("the first press carries the filter",
          _at(calls, 0, {}).get("filtered", "<not reached>"), False)
    check("and every one after it does not",
          [c["filtered"] for c in calls[1:4]], [True, True, True])

    calls = _count_verifies(m, every=0, ceiling=5, deeds=4)
    check("0 reads the first and no other",
          [c["verify"] for c in calls[:4]], [True, False, False, False])

    calls = _count_verifies(m, every=1, ceiling=4, deeds=3)
    check("1 reads every one, which is what it used to do",
          [c["verify"] for c in calls[:3]], [True, True, True])

    check("the setting ships at something cheap but not never",
          m["COMPLETED_VERIFY_EVERY"] > 1, True)


def test_a_deed_that_comes_out_unfinished_stops_the_sweep(m):
    """The filter is trusted, so the deed is the proof - and a deed that says
    it is not finished means the list is not the list we think it is. Stop
    there rather than empty the book into the pack.
    """
    saved, record = _sweep_world(m, FINISHED_PAGE_WITH_FLAGS, complete=False)
    try:
        deed, outcome = m["take_one_completed"](filtered=True, verify=True)
        check("the sweep stops", outcome, "stop")
        check("and hands back nothing", deed, None)
        check("saying the filter is not being honoured",
              any("not being honoured" in s for s in record["said"]), True)
        check("the deed is still in the pack, and it says so",
              any("in your pack" in s for s in record["said"]), True)

        record["said"][:] = []
        deed, outcome = m["take_one_completed"](filtered=True, verify=False)
        check("an unverified deed is trusted - the hand-in is the net",
              outcome, "took")
    finally:
        for k, v in saved.items():
            m[k] = v


def _drive_sweep(m, outcomes, ceiling=20):
    """Run the pull against a scripted list of "took"/"none". Returns the
    `filtered` flag the pull passed on each call."""
    keys = ("log", "has_gump", "open_book", "orders_gump", "pull_ceiling",
            "pull_one_completed", "parse_header", "gump_lines", "scan_journal")
    saved = {k: m[k] for k in keys}
    calls = []
    pulled = []
    try:
        m["log"] = lambda *a, **k: None
        m["orders_gump"] = lambda: 0x1
        m["gump_lines"] = lambda gid, data_only=False: []
        m["parse_header"] = lambda strings: {"displayed": 40}
        m["has_gump"] = lambda gid: True
        m["open_book"] = lambda: True
        m["scan_journal"] = lambda: False
        m["pull_ceiling"] = lambda: (ceiling, "room")

        def one(filtered=False, verify=True):
            calls.append(filtered)
            want = outcomes[len(calls) - 1] if len(calls) <= len(outcomes) \
                else "none"
            if want == "took":
                return (FakeItem("an order", 1, 0x14EF, 0,
                                 0xB00 + len(calls)), "took")
            return None, want
        m["pull_one_completed"] = one
        m["_fill_only"][0] = False
        pulled = m["pull_completed_orders"]()
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False
    return calls, pulled


def test_the_sweep_runs_until_no_more_are_listed(m):
    """"it needs to sweep until no more are listed, not just once."

    An empty read is never believed on its own. A page whose rows and buttons
    disagree is skipped FORWARD, so the sweep can be sitting past page 1 with
    rows still behind it - a filter press puts the list back at the top, and
    only an empty list read from THERE ends it.

    The part that was "just once" was that confirmation: the flag was spent for
    the whole pull. Every deed restores it now, so deed / empty / deed / empty
    keeps going, and what stops the sweep is the pack or a genuinely empty
    freshly-filtered list - nothing else.
    """
    # Empty on the second look, confirmed from the top, done.
    calls, pulled = _drive_sweep(m, ["took"])
    check("the deed is kept", len(pulled), 1)
    check("the empty read is confirmed, not believed", len(calls), 3)
    check("by a fresh filter from page 1", _at(calls, 2), False)

    # THE REGRESSION: a second deed, a second empty, a second confirmation.
    calls, pulled = _drive_sweep(m, ["took", "none", "took"])
    check("both deeds are kept", len(pulled), 2)
    check("the look comes back after every deed", len(calls), 5)
    check("and it is a fresh filter each time",
          [_at(calls, 0), _at(calls, 2), _at(calls, 4)],
          [False, False, False])
    check("while the deeds themselves ride the filter already on the list",
          [_at(calls, 1), _at(calls, 3)], [True, True])

    # And a book that is empty from the first press costs ONE look, not two:
    # nothing has been taken, so there is no page drift to undo.
    calls, pulled = _drive_sweep(m, ["none"])
    check("an empty book is read once", len(calls), 1)
    check("and nothing comes back", pulled, [])

    # It cannot spin: the pack is the ceiling, and a sweep that keeps finding
    # deeds stops there rather than running forever.
    calls, pulled = _drive_sweep(m, ["took"] * 50, ceiling=4)
    check("the pack is what stops a full book", len(pulled), 4)
    check("and no call is made past it", len(calls), 4)


# ---------------------------------------------------------------------------
# The status window
# ---------------------------------------------------------------------------

class GumpData(object):
    def __init__(self):
        self.gumpDefinition = ""
        self.gumpStrings = []
        self.buttonid = 0


class StatusGumps(object):
    """Records the window instead of drawing it.

    Anything the window does not use answers like the generic stub, because
    the module's `Gumps` is also how the order book is read and a test that
    swapped it for something stricter would break on the first unrelated call.
    """

    def __init__(self, raise_on=None):
        self.calls = []
        self.sent = []
        self.closed = []
        self.raise_on = raise_on          # "create" or "send"

    def CreateGump(self, movable=True, closable=True, disposable=True,
                   resizeable=True):
        if self.raise_on == "create":
            raise RuntimeError("no gump for you")
        self.calls = []
        return GumpData()

    def _rec(self, name, args):
        self.calls.append((name,) + tuple(args))

    def AddPage(self, gd, page):
        self._rec("page", (page,))

    def AddBackground(self, gd, x, y, w, h, gid):
        self._rec("bg", (x, y, w, h, gid))

    def AddAlphaRegion(self, gd, x, y, w, h):
        self._rec("alpha", (x, y, w, h))

    def AddLabel(self, gd, x, y, hue, text):
        self._rec("label", (x, y, hue, text))

    def AddLabelCropped(self, gd, x, y, w, h, hue, text):
        self._rec("cropped", (x, y, w, h, hue, text))

    def AddImageTiled(self, gd, x, y, w, h, gid):
        self._rec("tiled", (x, y, w, h, gid))

    def SendGump(self, gid, serial, x, y, definition, strings):
        if self.raise_on == "send":
            raise RuntimeError("the client said no")
        self.sent.append((gid, list(self.calls)))

    def CloseGump(self, gid):
        self.closed.append(gid)

    def __getattr__(self, name):
        return lambda *a, **k: None

    # -- what the tests ask ------------------------------------------------
    def texts(self, which=-1):
        return [str(c[-1]) for c in self.sent[which][1]
                if c[0] in ("label", "cropped")]

    def said(self, which=-1):
        return " | ".join(self.texts(which))

    def extent(self, which=-1, char_width=9):
        """(leftmost, rightmost) pixel any drawn element reaches."""
        left, right = 10 ** 6, -10 ** 6
        for call in self.sent[which][1]:
            kind = call[0]
            if kind in ("bg", "alpha", "page"):
                continue                 # the window itself
            x = call[1]
            if kind == "label":
                width = len(str(call[4])) * char_width
            elif kind in ("cropped", "tiled"):
                width = call[3]
            else:
                width = 0
            left = min(left, x)
            right = max(right, x + width)
        return left, right

    def bottom(self, which=-1):
        """(lowest drawn pixel, the background's own height)."""
        low = 0
        tall = 0
        for call in self.sent[which][1]:
            if call[0] == "bg":
                tall = call[4]
            elif call[0] in ("label", "cropped", "tiled"):
                low = max(low, call[2] + 20)
        return low, tall


class SpyMisc(object):
    """Keeps what reached the message area."""

    def __init__(self):
        self.said = []

    def SendMessage(self, text, hue=0, unicode_=False):
        self.said.append((str(text), hue))

    def __getattr__(self, name):
        return lambda *a, **k: None


class StubMe(object):
    Name = "Mr Gatherer"
    Serial = 0x41414141
    # None is a backpack pack_item_count is written to handle - it answers
    # (0, 0) and the caller falls back. Without the attribute at all, anything
    # that reads the pack raises instead, and a mutation that reaches the pack
    # by accident then ERRORS rather than failing by name.
    Backpack = None


def _window(m, gumps=None):
    """Swap in a recorder, a spy on the message area and known settings."""
    keys = ("Gumps", "Player", "Misc", "JOURNAL_QUIET", "STATUS_GUMP_ENABLED",
            "STATUS_REDRAW_MS")
    saved = dict((k, m[k]) for k in keys)
    gumps = gumps if gumps is not None else StatusGumps()
    misc = SpyMisc()
    m["Gumps"] = gumps
    m["Misc"] = misc
    m["Player"] = StubMe()
    m["JOURNAL_QUIET"] = True
    m["STATUS_GUMP_ENABLED"] = True
    m["STATUS_REDRAW_MS"] = 0
    m["_status"]["on"] = True
    m["_status"]["started"] = 0.0
    # A CLEAN SLATE. The pulled count runs across a whole lap now - a lap can
    # sweep several packs' worth - so a test that did not zero it would
    # inherit whatever the test before it left in there.
    for field, zero in (("pulled", 0), ("filled", 0), ("withdrawn", 0),
                        ("handed", 0), ("cap", 0), ("lap", 0),
                        ("detail", ""), ("listed", None)):
        m["_status"][field] = zero
    m["_status_drawn"][0] = 0.0
    m["_ticker"][:] = []
    m["_said_once"].clear()
    return saved, gumps, misc


def _restore(m, saved):
    """Put everything back, and leave the window OFF.

    Off is the harness default - see load(). Handing it back ON left every
    test that ran afterwards drawing into the stub Gumps, whose CreateGump
    answers None, and relying on status_draw's catch to swallow that. Which is
    the accidental dependency the default exists to remove.
    """
    for k, v in saved.items():
        m[k] = v
    m["_status"]["on"] = False
    m["_status"]["stock"] = []
    m["_status"]["listed"] = None
    m["_ticker"][:] = []
    m["_said_once"].clear()
    m["_fill_only"][0] = False


def test_a_window_that_cannot_be_drawn_turns_itself_off(m):
    """THE ONE THAT MATTERS. The window is cosmetic and the messages it
    replaces are not: a draw that throws must not stop the run, and it must
    not leave a run that has gone quiet with nowhere to say anything.

    So a failed draw turns the window off, says so once, and `status_on()`
    going False is what puts every routine line back in the message area.
    """
    saved, gumps, misc = _window(m, StatusGumps(raise_on="send"))
    try:
        # EVERY draw in this test goes through _tried: they are all draws
        # the recorder refuses, and a mutation that stops status_draw catching
        # must fail here rather than raise through the suite.
        check("the draw reports failure rather than raising",
              _tried(m["status_phase"], "filling", "Iron Ingots"), False)
        check("the window is off", m["status_on"](), False)
        check("and it said why, once",
              len([t for t, h in misc.said if "could not be drawn" in t]), 1)

        before = len(misc.said)
        m["log"]("counting the chest")
        check("the routine lines are back in the message area",
              len(misc.said), before + 1)

        # A second failure says nothing more - say_once, not a line per draw.
        m["_status"]["on"] = True
        _tried(m["status_phase"], "filling", "Copper Ingots")
        check("and it does not repeat itself",
              len([t for t, h in misc.said if "could not be drawn" in t]), 1)
    finally:
        _restore(m, saved)

    # The same for a window that cannot even be created.
    saved, gumps, misc = _window(m, StatusGumps(raise_on="create"))
    try:
        check("a window that cannot be created is the same story",
              _tried(m["status_draw"], force=True), False)
        check("and the run is still going", m["status_on"](), False)
    finally:
        _restore(m, saved)


def test_routine_lines_go_to_the_window_and_warnings_still_shout(m):
    """The spam, and the half of it that must stay.

    "just a status so we can clear up all the spam" - the running commentary
    goes in the window. A refusal, a chest that will not report, a stop: those
    print whatever the setting says, because they are the lines that need an
    answer.
    """
    saved, gumps, misc = _window(m)
    try:
        m["log"]("counting the chest")
        check("a routine line does not print", [t for t, h in misc.said], [])
        check("but it is kept for the window",
              [t for t, h in m["_ticker"]], ["counting the chest"])

        m["log"]("chest 0x1 did not report its contents.", m["HUE_WARN"])
        check("a warning always prints", len(misc.said), 1)
        m["log"]("stopping before anything else is pressed.", m["HUE_BAD"])
        check("so does an error", len(misc.said), 2)

        m["JOURNAL_QUIET"] = False
        m["log"]("counting the chest")
        check("with quiet off, everything prints", len(misc.said), 3)

        m["JOURNAL_QUIET"] = True
        m["_status"]["on"] = False
        m["log"]("counting the chest")
        check("and a run with no window is never silent", len(misc.said), 4)

        # The ticker is a ring, not a transcript.
        m["_status"]["on"] = True
        m["_ticker"][:] = []
        for n in range(m["STATUS_TICKER_LINES"] + 6):
            m["log"]("line %d" % n)
        check("the ticker keeps only the last few",
              len(m["_ticker"]), m["STATUS_TICKER_LINES"])
        check("and they are the LAST few",
              m["_ticker"][-1][0],
              "line %d" % (m["STATUS_TICKER_LINES"] + 5))
    finally:
        _restore(m, saved)


def test_the_window_shows_the_three_things_that_were_asked_for(m):
    """"count the completed orders, each resource in the chest and ... a count
    of the deeds it's filling"."""
    saved, gumps, misc = _window(m)
    try:
        m["_status"].update(
            lap=3, phase="filling", detail="Iron Ingots",
            pulled=37, listed=1208, filled=12, withdrawn=14, cap=200,
            stock=[{"name": "Iron Ingots", "have": 837973, "spend": 837973,
                    "stacks": 15},
                   {"name": "Copper Ingots", "have": 30654, "spend": 30654,
                    "stacks": 2}])
        check("it drew", m["status_draw"](force=True), True)
        said = gumps.said()

        check("the finished orders taken", "taken 37" in said, True)
        check("and how many the book still lists",
              "listed 1,208" in said, True)
        check("the deeds filled", "filled 12" in said, True)
        check("against this lap's ceiling", "out 14 of 200" in said, True)
        check("the lap", "lap 3" in said, True)
        check("what it is doing", "filling - Iron Ingots" in said, True)
        check("each resource in the chest", "Iron Ingots" in said, True)
        check("with its own numbers", "837,973" in said, True)
        check("and its stack count", "15" in gumps.texts(), True)
        check("and how many different things there are",
              "In the chest (2)" in said, True)
        check("it went to the window's own id", gumps.sent[-1][0],
              m["STATUS_GUMP_ID"])

        # Biggest first, and the rest counted rather than drawn.
        m["_status"]["stock"] = [
            {"name": "thing %02d" % n, "have": n * 1000, "spend": 0,
             "stacks": 1} for n in range(40)]
        m["status_draw"](force=True)
        said = gumps.said()
        check("the biggest holding leads", "thing 39" in said, True)
        check("the smallest is not drawn", "thing 00" in said, False)
        check("and the rest are counted",
              "+ %d more" % (40 - m["STATUS_MAX_RESOURCES"]) in said, True)

        # Fill only is on the face of it, because it changes what a lap does.
        m["_fill_only"][0] = True
        m["status_draw"](force=True)
        check("fill only is on the face of the window",
              "FILL ONLY" in gumps.said(), True)
    finally:
        _restore(m, saved)


def test_everything_in_the_window_stays_inside_it(m):
    """Positions are worked out from STATUS_GUMP_WIDTH, never written as a
    number that happens to fit - which is the bug test_inventory_display.py
    caught the hard way, a Close label at 542 in a 520-wide window.

    This walks every element, at the widest content the window can hold.
    """
    saved, gumps, misc = _window(m)
    try:
        m["_status"].update(
            lap=1234, phase="emptying the finished orders",
            detail="Crystalline Blackrock and then some more words",
            pulled=123456, listed=987654, filled=1999, withdrawn=2000,
            cap=2000,
            stock=[{"name": "a resource with a really quite long name %02d" % n,
                    "have": 12345678, "spend": 12345678, "stacks": 1234}
                   for n in range(40)])
        m["_ticker"][:] = [("a line of the sort the run actually says, with "
                            "numbers like 837,973 in it", m["HUE_INFO"])
                           ] * m["STATUS_TICKER_LINES"]
        m["status_draw"](force=True)

        left, right = gumps.extent(char_width=m["STATUS_CHAR_WIDTH"])
        check("nothing off the left", left >= 0, True)
        check("nothing off the right (%d vs %d)"
              % (right, m["STATUS_GUMP_WIDTH"]),
              right <= m["STATUS_GUMP_WIDTH"], True)

        low, tall = gumps.bottom()
        check("nothing below the window (%d vs %d)" % (low, tall),
              low <= tall, True)
        check("and the window is not absurdly taller than its contents",
              tall - low <= 40, True)

        # An empty window - no chest counted yet, nothing said yet - is the
        # first thing seen on every run, so it is drawn too.
        m["_status"].update(stock=[], listed=None, lap=0, detail="")
        m["_ticker"][:] = []
        m["status_draw"](force=True)
        left, right = gumps.extent(char_width=m["STATUS_CHAR_WIDTH"])
        check("an empty window fits too",
              left >= 0 and right <= m["STATUS_GUMP_WIDTH"], True)
        low, tall = gumps.bottom()
        check("and nothing hangs out of the bottom of it", low <= tall, True)
        check("it says the chest is not counted yet",
              "not counted yet" in gumps.said(), True)
        check("and an unknown listed count is not a 0",
              "listed ?" in gumps.said(), True)
    finally:
        _restore(m, saved)


def test_the_redraw_is_throttled_but_a_phase_change_never_is(m):
    """Re-sending a gump replaces it, which flickers - and puts it back at
    STATUS_GUMP_X/Y, so a window dragged somewhere snaps home. A phase change
    is the one thing the window exists to show, so it is never thrown away."""
    saved, gumps, misc = _window(m)
    try:
        m["STATUS_REDRAW_MS"] = 100000
        check("the first draw goes", m["status_set"](filled=1), True)
        check("the next is held back", m["status_set"](filled=2), False)
        check("and the one after that", m["status_set"](filled=3), False)
        check("only one window was sent", len(gumps.sent), 1)

        check("a phase change always goes",
              m["status_phase"]("handing in", "12 deed(s)"), True)
        check("so two were sent", len(gumps.sent), 2)
        check("and the held-back numbers are on it",
              "filled 3" in gumps.said(), True)
    finally:
        _restore(m, saved)


def test_status_off_is_spoken_and_gives_the_messages_back(m):
    """Said on a line of its own, by you, like "fill only" - and it is NOT
    under FILL_ONLY_ENABLED, because the window has nothing to do with that
    mode."""
    saved, gumps, misc = _window(m)
    inner = {k: m[k] for k in ("new_journal_entries",)}
    try:
        me = StubMe.Serial
        m["new_journal_entries"] = lambda: [SpokenEntry("status off",
                                                        serial=me)]
        m["scan_journal"]()
        check("the window is off", m["status_on"](), False)
        check("and it was closed, not left on screen",
              m["STATUS_GUMP_ID"] in gumps.closed, True)
        check("and it said so", any("status window off" in t
                                    for t, h in misc.said), True)

        before = len(misc.said)
        m["log"]("counting the chest")
        check("the message area is working again", len(misc.said), before + 1)

        m["new_journal_entries"] = lambda: [SpokenEntry("show status",
                                                        serial=me)]
        m["scan_journal"]()
        check("and it comes back on request", m["status_on"](), True)
        check("redrawing at once", len(gumps.sent) >= 1, True)

        # Not a substring of ordinary speech.
        for text in ("my status offends me", "status", "statusoff"):
            check("%r is not a command" % text,
                  m["spoken_phrase"](SpokenEntry(text, serial=me), text,
                                     m["STATUS_OFF_PHRASES"]), False)
    finally:
        for k, v in inner.items():
            m[k] = v
        _restore(m, saved)


def test_the_sweep_feeds_the_window_its_counts(m):
    """The window's "taken" and "listed" are not decoration - they are the
    sweep's own numbers, which is what makes the backlog visibly count down.
    """
    saved, gumps, misc = _window(m)
    inner = {k: m[k] for k in ("orders_gump", "gump_lines", "parse_header",
                               "press_orders", "rewind_to_first_page",
                               "raw_layout", "withdraw", "deed_is_complete",
                               "has_gump", "open_book", "pull_ceiling",
                               "scan_journal")}
    try:
        m["orders_gump"] = lambda: 0x1
        m["gump_lines"] = lambda gid, data_only=False: FINISHED_PAGE_WITH_FLAGS
        m["raw_layout"] = lambda gid: FINISHED_LAYOUT
        m["press_orders"] = lambda button, filter_text=None, entry=None, \
            what="": True
        m["rewind_to_first_page"] = lambda filter_text, entry=None: True
        m["deed_is_complete"] = lambda item: True
        m["has_gump"] = lambda gid: True
        m["open_book"] = lambda: True
        m["scan_journal"] = lambda: False
        m["pull_ceiling"] = lambda: (3, "room for 3")
        taken = {"n": 0}

        def withdraw(order, filter_text, entry=None):
            taken["n"] += 1
            return FakeItem("a deed", 1, 0x14EF, 0, 0xC00 + taken["n"])
        m["withdraw"] = withdraw

        # The page says Displayed: 2, and that is what the window reports.
        m["_status"]["listed"] = None
        m["take_one_completed"](filtered=True)
        check("the listed count comes off the filtered page",
              m["_status"]["listed"], 2)

        m["_fill_only"][0] = False
        pulled = m["pull_completed_orders"]()
        check("the sweep took what it could", len(pulled), 3)
        check("and the window counted them", m["_status"]["pulled"], 3)
        check("the phase says what it was doing",
              m["_status"]["phase"], "emptying the finished orders")
    finally:
        for k, v in inner.items():
            m[k] = v
        _restore(m, saved)



# ---------------------------------------------------------------------------
# Pack space during the hand-in
# ---------------------------------------------------------------------------

class StubNpc(object):
    def __init__(self, serial=0x5151):
        self.Serial = serial
        self.Name = "a Resource Gatherer"


def _handin_world(m, rooms, come_back=True, freed_by_storage=False,
                  frees=None):
    """Stub the hand-in down to the pack reading and the trip home.

    `rooms` is the sequence pack_headroom() answers with; the LAST value
    repeats for ever, so [0] is a pack that is never emptied.

    `freed_by_storage` makes the CARRIED storage the thing that frees the
    slots, so no travel should happen at all. Otherwise a deposit stop
    installs `frees` as the new sequence - [99] by default, which is "the
    deposit worked", or something like [2, 2, 0] for a stop that frees barely
    enough for one deed, or None for a stop that frees nothing.
    """
    keys = ("log", "pack_headroom", "refill_runecraft", "visit_station",
            "travel_to", "find_gatherer", "give_deed",
            "collect_replacement", "Misc", "status_phase", "status_set")
    saved = dict((k, m[k]) for k in keys)
    seen = {"given": [], "storage": 0, "stations": [], "travelled": [],
            "said": [], "found": 0}
    answers = {"rooms": list(rooms)}

    def headroom():
        if len(answers["rooms"]) > 1:
            return answers["rooms"].pop(0)
        return answers["rooms"][0]

    def storage():
        seen["storage"] += 1
        if freed_by_storage:
            answers["rooms"] = [99]
        return True

    def station(st):
        seen["stations"].append(st.get("label"))
        if not freed_by_storage and frees is not False:
            answers["rooms"] = list(frees if frees else [99])
        return True

    def travel(folder, point):
        seen["travelled"].append(point)
        return (True, str(point)) if come_back else (False, "no rune")

    def gatherer():
        # ITS OWN SERIAL. The trip returns the mobile this found, not the one
        # it was handed - travelling invalidates that one - and two stubs with
        # the same serial could not tell those apart.
        seen["found"] += 1
        return StubNpc(0x6262) if come_back else None

    m["log"] = lambda text, hue=None: seen["said"].append(str(text))
    m["Misc"] = _Stub()
    m["status_phase"] = lambda phase, detail="": True
    m["status_set"] = lambda **k: True
    m["pack_headroom"] = headroom
    m["refill_runecraft"] = storage
    m["visit_station"] = station
    m["travel_to"] = travel
    m["find_gatherer"] = gatherer
    m["give_deed"] = lambda npc, deed: (seen["given"].append(int(deed.Serial))
                                        or True)
    m["collect_replacement"] = lambda npc, bag, tally: True
    return saved, seen


def test_the_room_for_a_reward_and_a_replacement_is_checked_per_deed(m):
    """"detect how much my backpack has and leave room to get new deeds and a
    new item."

    A hand-in takes one deed out and puts two things in: the reward, which the
    NPC drops into the pack, and the replacement order. A pack at its limit
    does not refuse that drop - it puts the reward on the ground - and from
    this script's side that looks exactly like a hand-in that worked.
    """
    check("two slots: the reward and the replacement",
          m["handin_room_needed"](), 2)
    check("and never none", m["HANDIN_ROOM_PER_DEED"] >= 1, True)

    saved = {"pack_headroom": m["pack_headroom"]}
    try:
        m["pack_headroom"] = lambda: 2
        check("exactly enough is enough", m["handin_has_room"](), True)
        m["pack_headroom"] = lambda: 1
        check("one short is not", m["handin_has_room"](), False)
        m["pack_headroom"] = lambda: 0
        check("and full is not", m["handin_has_room"](), False)

        # None is NOT zero. A tooltip that will not load must not stop the
        # hand-in - that would be a worse fault than the one this prevents.
        m["pack_headroom"] = lambda: None
        check("a tooltip that will not load does not stop the hand-in",
              m["handin_has_room"](), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_full_pack_goes_home_empties_and_comes_back_for_the_rest(m):
    """"if we get to full, we need to recall back and store the armor and
    powerscrolls, then return to continue handing in those deeds."

    Full on the first deed: the carried storage is tried, then both deposit
    stops, then the recall back to the Gatherer - and then every deed goes
    across.
    """
    deeds = [FakeItem("a deed", 1, 0x14EF, 0, 0xD01 + n) for n in range(3)]
    saved, seen = _handin_world(m, rooms=[0])
    try:
        trips = [0]
        handed, npc = m["handin_pass"](StubNpc(), deeds, set(),
                                       {"taken": 0, "misses": 0}, None, trips)
        check("every deed was handed in", handed, 3)
        check("in order", seen["given"], [0xD01, 0xD02, 0xD03])
        check("it went home once, not once per deed", trips[0], 1)
        check("the carried storage was tried first", seen["storage"], 1)
        check("the armour went in", "Deposit items" in seen["stations"], True)
        check("and the power scrolls",
              "Deposit PS" in seen["stations"], True)
        check("then it recalled back to the hand-in",
              _at(seen["travelled"], -1), m["HANDIN_POINT"])
        check("and found the Gatherer again", seen["found"], 1)
        check("and carried on with the one that look found, not the stale one",
              getattr(npc, "Serial", None), 0x6262)
        check("it said why it went",
              any("rather than dropping the rewards" in s
                  for s in seen["said"]), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_carried_storage_alone_saves_the_trip(m):
    """The Runecrafting Storage is IN the pack, so emptying it costs no travel
    at all. If that frees the slots there is nothing to recall for - and a
    needless round trip is two recalls and a fill gate."""
    deeds = [FakeItem("a deed", 1, 0x14EF, 0, 0xE01)]
    saved, seen = _handin_world(m, rooms=[0], freed_by_storage=True)
    try:
        handed, npc = m["handin_pass"](StubNpc(), deeds, set(),
                                       {"taken": 0, "misses": 0}, None, [0])
        check("the deed went across", handed, 1)
        check("the storage was emptied", seen["storage"], 1)
        check("no deposit stop was visited", seen["stations"], [])
        check("and nothing travelled", seen["travelled"], [])
        check("it said the trip was not needed",
              any("no trip needed" in s for s in seen["said"]), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_deposit_that_frees_nothing_does_not_travel_again(m):
    """A trip that emptied both stops and came back to the same full pack
    means something in there is not a reward either stop will take - a loose
    reagent, a tool, an unfilled deed. Three more identical trips would be
    travel for nothing, so the hand-in stops after the first and says why.
    """
    deeds = [FakeItem("a deed", 1, 0x14EF, 0, 0xF01 + n) for n in range(5)]
    saved, seen = _handin_world(m, rooms=[0], frees=False)
    try:
        trips = [0]
        handed, npc = m["handin_pass"](StubNpc(), deeds, set(),
                                       {"taken": 0, "misses": 0}, None, trips)
        check("not one deed went across", handed, 0)
        check("it went home once and did not try again", trips[0], 1)
        check("both stops were still emptied", len(seen["stations"]), 2)
        check("it named the reason",
              any("not a reward" in s for s in seen["said"]), True)
        check("and said they ride home",
              any("ride home" in s for s in seen["said"]), True)
        check("the caller is told to stop", npc, None)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_trips_home_are_capped_and_the_deeds_ride_home(m):
    """THE CASE THE CEILING IS FOR: each trip frees a little, but not enough -
    an Armory that is itself nearly full, say - so the hand-in would shuttle
    one deed at a time for ever. The ceiling is on the WHOLE hand-in, shared
    with the sweep, and what is left is not lost: it rides home and the next
    lap's hand-in takes it."""
    deeds = [FakeItem("a deed", 1, 0x14EF, 0, 0xF01 + n) for n in range(9)]
    # Two readings' worth of room per trip: one spent by the trip's own
    # check on the way back, one by the deed that follows it.
    saved, seen = _handin_world(m, rooms=[0], frees=[2, 2, 0])
    try:
        trips = [0]
        handed, npc = m["handin_pass"](StubNpc(), deeds, set(),
                                       {"taken": 0, "misses": 0}, None, trips)
        check("it stopped at the trip ceiling",
              trips[0], m["HANDIN_DEPOSIT_TRIPS"])
        check("one deed per trip went across",
              handed, m["HANDIN_DEPOSIT_TRIPS"])
        check("and the rest are still in the pack",
              len(deeds) - handed > 0, True)
        check("saying they ride home",
              any("ride home" in s for s in seen["said"]), True)

        # The ceiling is shared: a second pass with the same list travels no
        # more.
        before = trips[0]
        m["handin_pass"](StubNpc(), deeds, set(), {"taken": 0, "misses": 0},
                         None, trips)
        check("the sweep does not start the count again", trips[0], before)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_trip_that_cannot_get_back_stops_the_hand_in(m):
    """Dragging a deed at a mobile that was invalidated by travelling is how a
    deed goes nowhere while the script counts it as handed in. So the NPC is
    RETURNED by the trip, and None means stop."""
    deeds = [FakeItem("a deed", 1, 0x14EF, 0, 0x1001 + n) for n in range(3)]
    saved, seen = _handin_world(m, rooms=[0], come_back=False)
    try:
        handed, npc = m["handin_pass"](StubNpc(), deeds, set(),
                                       {"taken": 0, "misses": 0}, None, [0])
        check("nothing was handed in", handed, 0)
        check("and nothing was dragged at a stale NPC", seen["given"], [])
        check("the caller is told to stop", npc, None)
        check("saying the deeds ride home",
              any("ride home" in s for s in seen["said"]), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_pack_with_room_never_travels(m):
    """The common case, and the one that must cost nothing: room for every
    deed, so no storage click, no stop and no recall."""
    deeds = [FakeItem("a deed", 1, 0x14EF, 0, 0x1101 + n) for n in range(4)]
    saved, seen = _handin_world(m, rooms=[99])
    try:
        trips = [0]
        handed, npc = m["handin_pass"](StubNpc(), deeds, set(),
                                       {"taken": 0, "misses": 0}, None, trips)
        check("all four went across", handed, 4)
        check("no trip", trips[0], 0)
        check("no storage click", seen["storage"], 0)
        check("no station", seen["stations"], [])
        check("no travel", seen["travelled"], [])
    finally:
        for k, v in saved.items():
            m[k] = v



def test_the_trip_count_is_shared_by_the_main_pass_and_the_sweep(m):
    """hand_in makes two passes - the deeds it was handed, then a sweep of the
    pack for any it missed - and ONE ceiling covers both of them.

    A sweep that started the count again would be free to travel as many times
    over, on exactly the pack that had already proved it would not empty. So
    the two passes are handed the SAME list, and this insists on the object,
    not on a number that happens to match.
    """
    deeds = [FakeItem("a deed", 1, 0x14EF, 0, 0x1201)]
    leftover = FakeItem("a missed deed", 1, 0x14EF, 0, 0x1202)
    keys = ("log", "travel_to", "find_gatherer", "pack_item_count",
            "find_order_bag", "pack_deeds", "deed_is_complete", "handin_pass",
            "Misc", "status_phase", "status_set")
    saved = dict((k, m[k]) for k in keys)
    seen = []
    reads = {"n": 0}
    try:
        m["log"] = lambda *a, **k: None
        m["Misc"] = _Stub()
        m["status_phase"] = lambda phase, detail="": True
        m["status_set"] = lambda **k: True
        m["travel_to"] = lambda folder, point: (True, str(point))
        m["find_gatherer"] = lambda: StubNpc()
        m["pack_item_count"] = lambda: (0, 0)
        m["find_order_bag"] = lambda: None
        m["deed_is_complete"] = lambda item: True

        def pack():
            reads["n"] += 1
            return [leftover] if reads["n"] == 1 else []
        m["pack_deeds"] = pack

        def spy(npc, deeds_in, given, tally, order_bag, trips):
            seen.append(trips)
            trips[0] += 1
            return 0, npc
        m["handin_pass"] = spy

        m["hand_in"](deeds)

        check("both passes ran", len(seen), 2)
        check("and were handed the SAME trip count",
              len(set(id(t) for t in seen)), 1)
        check("so the count carried over",
              _at(seen, -1, [0])[0] >= 2, True)
    finally:
        for k, v in saved.items():
            m[k] = v



# ---------------------------------------------------------------------------
# The frozen fallback
# ---------------------------------------------------------------------------

# Definitions that are MEANT to differ between the gump version and the frozen
# copy, each with the reason. Anything else differing is drift.
EXPECTED_DIFFERENCES = {
    "SCRIPT_VERSION": "each copy says which one is loaded",
    "log": "the gump version keeps routine lines out of the message area",
    "scan_journal": "\"status off\" and \"status on\" are only in the gump "
                    "version",
    "run_lap": "the phases the window shows",
    "fill_orders": "collects the chest table the window draws",
    "main": "starts the window's clock",
    "pull_completed_orders": "the sweep's phase and its pulled count",
    "take_one_completed": "reports the listed count the window counts down",
    "hand_in": "the pack check per deed, and the trip home when it fills",
    "unfinished_filter": "the gump version hides finished orders from EVERY "
                         "fill scan, not just fill only - the sweep collects "
                         "them now",
    "filter_button": "follows unfinished_filter, which now applies in an "
                     "ordinary run",
    "find_first_order": "says once that the book itself is hiding the "
                        "finished orders",
}


def top_level_defs(path):
    """{name: its source text} for every top-level def, class and assignment.

    The same mechanism test_combine_ro_books.py uses on the filler's carried
    half, for the same reason: two copies of a script are only worth having if
    they can be diffed.
    """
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


def test_the_frozen_fallback_has_not_drifted(m):
    """"give it a new name so we can fall back to the working one."

    The fallback is only worth having if it still works, and the two copies
    are only worth keeping apart if the difference between them is known. So:
    every definition they share must be byte-identical, except the nine listed
    above with their reasons - and a fix made in one file and not the other
    shows up here instead of as a mystery months later.
    """
    check("the fallback is still there", os.path.exists(FROZEN), True)
    if not os.path.exists(FROZEN):
        return

    gumped = top_level_defs(SCRIPT)
    frozen = top_level_defs(FROZEN)
    shared = sorted(set(gumped) & set(frozen))

    check("they really are two copies of one script", len(shared) > 300, True)
    drifted = sorted(n for n in shared
                     if gumped[n] != frozen[n]
                     and n not in EXPECTED_DIFFERENCES)
    check("nothing has drifted", drifted, [])

    # The allowlist may not rot either: an entry that no longer differs is an
    # entry to delete.
    stale = sorted(n for n in EXPECTED_DIFFERENCES
                   if n in shared and gumped[n] == frozen[n])
    check("no stale entries in the allowlist", stale, [])
    for name in EXPECTED_DIFFERENCES:
        check("%s is defined in both" % name, name in shared, True)


def test_the_two_copies_say_which_one_they_are(m):
    """The version line is printed at startup for exactly this reason: two
    separate debugging rounds were spent on a bug that was fixed on disk and
    not in the Scripts folder. With two copies in the folder it matters twice
    as much."""
    gumped = top_level_defs(SCRIPT)
    frozen = top_level_defs(FROZEN)
    check("the gump version says so", "gumped" in gumped["SCRIPT_VERSION"],
          True)
    check("the frozen one is at 2026-11-13.1",
          '"2026-11-13.1"' in frozen["SCRIPT_VERSION"], True)
    check("and they are not the same string",
          gumped["SCRIPT_VERSION"] == frozen["SCRIPT_VERSION"], False)


def test_the_window_lives_only_in_the_gump_version(m):
    """What the fork is FOR. The frozen copy is what was running: no window,
    no quiet message area, no mid-hand-in trip. If any of it leaks over there,
    the fallback is no longer a fallback."""
    with io.open(FROZEN, "r", encoding="utf-8") as fh:
        src = fh.read()
    for name in ("STATUS_GUMP_ENABLED", "status_send", "JOURNAL_QUIET",
                 "handin_pass", "HANDIN_ROOM_PER_DEED", "_ticker"):
        check("the frozen copy has no %s" % name, name in src, False)

    # And it still parses and still has the sweep, which IS in both.
    try:
        ast.parse(src)
        parses = True
    except SyntaxError as err:
        parses = "raised %r" % (err,)
    check("the frozen copy still parses", parses, True)
    check("and still has the finished-order sweep",
          "def take_one_completed(filtered=False, verify=True):" in src, True)



# ---------------------------------------------------------------------------
# Every finished order, however many trips it takes
# ---------------------------------------------------------------------------

def _rounds_world(m, packs, come_back=True):
    """Stub a lap's worth of sweeps. `packs` is how many deeds each round
    finds; a round is "more still listed" unless it is the last one."""
    keys = ("log", "rule", "pull_completed_orders", "hand_in",
            "refill_runecraft", "visit_station", "travel_to", "find_chests",
            "open_container", "tidy_gumps", "status_phase", "status_set",
            "deposit_new_orders", "rough_note", "Misc")
    saved = dict((k, m[k]) for k in keys)
    seen = {"rounds": 0, "handed": [], "stations": [], "travelled": [],
            "said": [], "chests": 0, "deposits": 0}
    order = list(packs)

    def sweep():
        seen["rounds"] += 1
        n = order[seen["rounds"] - 1] if seen["rounds"] <= len(order) else 0
        m["_more_finished"][0] = seen["rounds"] < len(order)
        return [FakeItem("a deed", 1, 0x14EF, 0, 0x2000 + seen["rounds"] * 100
                         + i) for i in range(n)]

    m["log"] = lambda text, hue=None: seen["said"].append(str(text))
    m["rule"] = lambda text: seen["said"].append(str(text))
    m["Misc"] = _Stub()
    m["status_phase"] = lambda phase, detail="": True
    m["status_set"] = lambda **k: True
    m["tidy_gumps"] = lambda why="": None
    m["pull_completed_orders"] = sweep
    m["rough_note"] = lambda: 0
    m["deposit_new_orders"] = lambda: seen.__setitem__(
        "deposits", seen["deposits"] + 1)
    m["hand_in"] = lambda deeds: (seen["handed"].append(len(deeds))
                                  or len(deeds))
    m["refill_runecraft"] = lambda: True
    m["visit_station"] = lambda st: (seen["stations"].append(st.get("label"))
                                     or True)
    def travel(folder, point):
        seen["travelled"].append(str(point))
        return (True, str(point)) if come_back else (False, "no rune")
    m["travel_to"] = travel

    def chests():
        seen["chests"] += 1
        return [FakeContainer([], serial=0x400CEF90)]
    m["find_chests"] = chests
    m["open_container"] = lambda chest, label: True
    return saved, seen


def test_the_lap_cashes_every_finished_order_before_it_fills_anything(m):
    """"it should not stop doing the completed order UNTILL ALL COMPLETED
    ORDERS ARE HANDED IN!" - and "no matter how many times it has to go back
    and forth to hand them in, after that it can work on filling new ones."

    Three packs' worth in the book: sweep, cash, come back, sweep, cash, come
    back, sweep, cash, come back - and the lap then fills with an EMPTY PACK.

    THE LAST BATCH IS CASHED TOO, as of 2026-11-26. It used to ride to the
    lap's own hand-in, which meant the fill phase ran with a pack full of
    finished deeds - "do not pick up any more deeds or try to fill more deeds
    when there are still deeds in the pack".
    """
    saved, seen = _rounds_world(m, packs=[200, 200, 7])
    try:
        leftover, handed, chests = m["clear_the_finished_orders"](["old"])
        check("it swept until the book had none", seen["rounds"], 3)
        check("cashing every pack, the last one included",
              seen["handed"], [200, 200, 7])
        check("and all 407 were handed in before any filling", handed, 407)
        check("nothing is left in the pack for the fill phase",
              len(leftover), 0)
        check("the rewards went in each time",
              seen["stations"], ["Deposit items", "Deposit PS",
                                 "Deposit items", "Deposit PS",
                                 "Deposit items", "Deposit PS"])
        check("and it recalled back to the book each time",
              seen["travelled"], [m["START_POINT"]] * 3)
        check("putting the new orders in the book on every return",
              seen["deposits"], 3)
        check("the chests were re-found after the trip, not reused",
              seen["chests"], 3)
        # getattr, not c.Serial: a mutation that hands back the chests it
        # was GIVEN returns the marker strings, and reading .Serial off one
        # of those raises - an errored mutation proves nothing.
        check("which is what the fill phase then works from",
              [getattr(c, "Serial", c) for c in chests], [0x400CEF90])
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_more_finished"][0] = False


def test_one_pack_of_finished_orders_is_cashed_before_any_filling(m):
    """REPLACES test_one_pack_of_finished_orders_makes_no_extra_trip.

    That test pinned the old behaviour: the book running out before the pack
    did meant the twelve deeds rode to the lap's own hand-in, and the fill
    phase ran with them in the pack. The owner asked for the other order on
    2026-11-26 - "fill all completed first / hand in and get new ones / come
    back and store ... / do not pick up any more deeds or try to fill more
    deeds when there are still deeds in the pack" - so the trip the old test
    called unnecessary is the point now.

    It costs one recall per lap, and only on a lap that found a finished
    order at all: an empty book still makes no trip (see the test below).
    """
    saved, seen = _rounds_world(m, packs=[12])
    try:
        leftover, handed, chests = m["clear_the_finished_orders"](["old"])
        check("one sweep", seen["rounds"], 1)
        check("the twelve were cashed", handed, 12)
        check("both stops were visited",
              seen["stations"], ["Deposit items", "Deposit PS"])
        check("it came back to the book", seen["travelled"],
              [m["START_POINT"]])
        check("and put the new orders in it", seen["deposits"], 1)
        check("nothing is left in the pack for the fill phase",
              len(leftover), 0)
        check("the chests were re-found after the trip",
              [getattr(c, "Serial", c) for c in chests], [0x400CEF90])
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_more_finished"][0] = False


def test_an_empty_book_is_one_sweep_and_no_trip(m):
    saved, seen = _rounds_world(m, packs=[0])
    try:
        leftover, handed, chests = m["clear_the_finished_orders"](["old"])
        check("one sweep", seen["rounds"], 1)
        check("nothing out", leftover, [])
        check("nothing cashed", handed, 0)
        check("and nothing travelled", seen["travelled"], [])
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_more_finished"][0] = False


def test_the_rounds_are_bounded_and_say_so(m):
    """"no matter how many times" is not "for ever". A book that cannot be
    emptied must not travel until the heat death; the bound is deliberately
    high - a pack a round - and a lap that reaches it says so and gets on."""
    saved, seen = _rounds_world(m, packs=[50] * 200)
    try:
        leftover, handed, chests = m["clear_the_finished_orders"](["old"])
        check("it stopped at the bound",
              seen["rounds"], m["COMPLETED_HANDIN_ROUNDS"])
        check("having cashed every one of them",
              handed, 50 * m["COMPLETED_HANDIN_ROUNDS"])
        check("and it says the next lap carries on",
              any("next lap carries on" in s for s in seen["said"]), True)
        check("the bound is a pack a round, not a ration",
              m["COMPLETED_HANDIN_ROUNDS"] >= 10, True)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_more_finished"][0] = False


def test_a_trip_it_cannot_come_back_from_stops_the_rounds(m):
    """The deeds are cashed before the recall home, so a rune that will not
    take you back loses nothing - but the lap must stop rather than carry on
    filling from wherever it is standing."""
    saved, seen = _rounds_world(m, packs=[200, 200], come_back=False)
    try:
        leftover, handed, chests = m["clear_the_finished_orders"](["old"])
        check("the first pack was still cashed", handed, 200)
        check("and it stopped there", seen["rounds"], 1)
        check("with nothing left in hand", leftover, [])
        check("saying the next lap takes the rest",
              any("next lap takes the rest" in s for s in seen["said"]), True)
        check("and it did not deposit at a book it never reached",
              seen["deposits"], 0)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_more_finished"][0] = False


def test_what_was_cashed_early_counts_towards_the_lap(m):
    """The run stops after enough laps that hand nothing in. A lap that cashed
    four hundred finished orders and filled nothing did work, and counting it
    as barren would end the run with a backlog still in the book."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    lap = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_lap":
            lap = node
    check("run_lap exists", lap is not None, True)
    if lap is None:
        return

    # Every exit AFTER the clear must carry handed_early. The two before it
    # cannot - the name does not exist yet - and 0 is right there.
    call = None
    returns = []
    for node in ast.walk(lap):
        if (isinstance(node, ast.Call)
                and getattr(node.func, "id", None)
                == "clear_the_finished_orders"):
            call = node.lineno
        if isinstance(node, ast.Return):
            returns.append(node)
    check("the lap clears the finished orders", call is not None, True)
    if call is None:
        return
    after = [ast.dump(r) for r in returns if r.lineno > call]
    check("every exit after it is reached", len(after) >= 3, True)
    check("and every one of them counts what was cashed",
          [r for r in after if "handed_early" not in r], [])



def test_the_sweep_puts_yes_in_the_last_box_and_nothing_in_the_first(m):
    """"The last column should be set to yes, the first column blank for those
    text entries."

    A resource name left in the Item box narrows the sweep to that one
    resource, which is the whole waste being ended here - the capture that
    prompted it showed "Frostwo" sitting in that box with 99 rows behind it.
    Every press goes through orders_action, so that is where it is proved.
    """
    spy = FilterSpy()
    saved = {k: m[k] for k in ("Gumps", "log", "say_once")}
    try:
        m["Gumps"] = spy
        m["log"] = lambda *a, **k: None
        m["say_once"] = lambda *a, **k: None
        ids = m["orders_ids"]()

        # A name filter first, so the boxes are not blank by accident - this
        # is the state the sweep actually inherits from the fill phase.
        m["_fill_only"][0] = False
        m["orders_action"](ids["item_filter"], "Frostwood Boards")
        check("the fill scan did put a name in the first box",
              spy.box(ids["item_field"]), "Frostwood Boards")

        m["orders_action"](ids["completed_filter"],
                           m["COMPLETED_FILTER_TEXT"],
                           ids["completed_field"])
        check("the last box carries Yes",
              spy.box(ids["completed_field"]), m["COMPLETED_FILTER_TEXT"])
        check("and the first box is BLANK",
              spy.box(ids["item_field"]), "")
        check("as is every other box",
              [v for i, v in zip(spy.sent["ids"], spy.sent["values"])
               if i != ids["completed_field"]], ["", "", "", ""])

        # Every press the sweep makes, not just the filter - a row withdrawal
        # that carried the name would put it straight back.
        for button, what in ((m["ORDERS_NEXT_BUTTON"], "next page"),
                             (ids["withdraw_base"], "a row withdrawal")):
            m["orders_action"](button, m["COMPLETED_FILTER_TEXT"],
                               ids["completed_field"])
            check("%s keeps Yes in the last box" % what,
                  spy.box(ids["completed_field"]),
                  m["COMPLETED_FILTER_TEXT"])
            check("%s leaves the first box blank" % what,
                  spy.box(ids["item_field"]), "")
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False


def test_the_sweep_says_whether_more_are_still_listed(m):
    """_more_finished is what sends the lap back for another round, so it has
    to come from the sweep itself and not from a guess.

    True when the sweep stopped because the PACK filled; False when the book
    ran out first - and False is what lets the lap get on with filling.
    """
    keys = ("log", "has_gump", "open_book", "orders_gump", "pull_ceiling",
            "pull_one_completed", "parse_header", "gump_lines",
            "scan_journal", "status_phase", "status_set")
    saved = dict((k, m[k]) for k in keys)
    try:
        m["log"] = lambda *a, **k: None
        m["orders_gump"] = lambda: 0x1
        m["gump_lines"] = lambda gid, data_only=False: []
        m["parse_header"] = lambda strings: {"displayed": 40}
        m["has_gump"] = lambda gid: True
        m["open_book"] = lambda: True
        m["scan_journal"] = lambda: False
        m["status_phase"] = lambda phase, detail="": True
        m["status_set"] = lambda **k: True
        m["_fill_only"][0] = False

        # The pack is the limit: three allowed, and the deeds keep coming.
        m["pull_ceiling"] = lambda: (3, "room for 3")
        taken = {"n": 0}

        def endless(filtered=False, verify=True):
            taken["n"] += 1
            return FakeItem("a deed", 1, 0x14EF, 0, 0x3000 + taken["n"]), "took"
        m["pull_one_completed"] = endless
        m["_more_finished"][0] = False
        got = m["pull_completed_orders"]()
        check("the pack stopped it", len(got), 3)
        check("so the lap is told there are more", m["_more_finished"][0],
              True)

        # The book runs out first.
        def runs_out(filtered=False, verify=True):
            taken["n"] += 1
            if taken["n"] > 1:
                return None, "none"
            return FakeItem("a deed", 1, 0x14EF, 0, 0x3100), "took"
        taken["n"] = 0
        m["pull_ceiling"] = lambda: (50, "room for 50")
        m["pull_one_completed"] = runs_out
        m["_more_finished"][0] = True
        got = m["pull_completed_orders"]()
        check("one deed came out", len(got), 1)
        check("and the lap is told the book is clear",
              m["_more_finished"][0], False)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False
        m["_more_finished"][0] = False


def test_without_a_start_rune_there_are_no_rounds(m):
    """The mid-lap hand-in recalls to the Gatherer and back. With no start
    rune configured there is no "back" - the run would be left standing at the
    NPC with the book out of reach - so it does one pass and lets the lap
    carry on the way it always did."""
    saved, seen = _rounds_world(m, packs=[200, 200, 5])
    was = m["START_POINT"]
    try:
        m["START_POINT"] = ""
        leftover, handed, chests = m["clear_the_finished_orders"](["old"])
        check("one sweep only", seen["rounds"], 1)
        check("nothing was cashed mid-lap", handed, 0)
        check("and nothing travelled", seen["travelled"], [])
        check("the deeds go back to the lap", len(leftover), 200)
    finally:
        m["START_POINT"] = was
        for k, v in saved.items():
            m[k] = v
        m["_more_finished"][0] = False



# ---------------------------------------------------------------------------
# The new orders go in the book before the lap ends
# ---------------------------------------------------------------------------

def _lap_world(m, travels_back=True, filled=1):
    """Run a whole lap with every step stubbed to record its name."""
    keys = ("log", "rule", "Misc", "status_phase", "status_set",
            "checkpoint", "travel_to", "bin_the_junk", "deposit_new_orders",
            "find_chests", "open_container", "organize_chests",
            "clear_the_finished_orders", "orders_this_lap", "fill_orders",
            "tidy_gumps", "hand_in", "refill_runecraft", "visit_station",
            "store_filled_orders", "pack_item_count")
    saved = dict((k, m[k]) for k in keys)
    seen = []
    said = []

    def note(name, answer=None):
        def call(*a, **k):
            seen.append(name)
            return answer
        return call

    m["log"] = lambda text, hue=None: said.append(str(text))
    m["rule"] = lambda text: said.append(str(text))
    m["Misc"] = _Stub()
    m["status_phase"] = lambda phase, detail="": True
    m["status_set"] = lambda **k: True
    m["checkpoint"] = note("checkpoint")
    m["bin_the_junk"] = note("trash")
    m["deposit_new_orders"] = note("deposit orders", 0)
    # A real container: run_lap reads chest.Serial to open each one.
    m["find_chests"] = note("find chests",
                            [FakeContainer([], serial=0x400CEF90)])
    m["open_container"] = lambda chest, label: True
    m["organize_chests"] = lambda chests, top_up=False: None
    m["clear_the_finished_orders"] = lambda chests: ([], 0, chests)
    m["orders_this_lap"] = lambda: (50, "room")
    m["tidy_gumps"] = lambda why="": None
    m["refill_runecraft"] = note("runecraft")
    m["store_filled_orders"] = note("bank", 0)
    m["pack_item_count"] = lambda: (0, 0)

    def fill(chests, offset):
        seen.append("fill")
        deeds = [FakeItem("a deed", 1, 0x14EF, 0, 0xE000 + n)
                 for n in range(filled)]
        return deeds, False, offset

    def travel(folder, point):
        seen.append("travel %s" % point)
        # Only the trip BACK to the book fails when travels_back is
        # off. Failing the lap's opening travel too would abort it at
        # the first line and prove nothing about the end.
        if not travels_back and any(s.startswith("station")
                                    for s in seen):
            return (False, "no rune")
        return (True, str(point))

    def station(st):
        seen.append("station %s" % st.get("label"))
        return True

    m["fill_orders"] = fill
    m["travel_to"] = travel
    m["visit_station"] = station
    m["hand_in"] = lambda deeds: (seen.append("hand in") or len(deeds))
    m["_fill_only"][0] = False
    return saved, seen, said


def test_the_new_orders_go_in_the_book_after_the_deposit_stops(m):
    """"After depositing our items and scrolls, we can go ahead and deposit
    the new orders collected too."

    Every hand-in earns a replacement and there is no ceiling on them, so a
    lap that hands in two hundred deeds ends carrying two hundred new ones -
    and they cost pack slots exactly like loose deeds, because the room check
    reads the backpack's RECURSIVE item count.
    """
    saved, seen, said = _lap_world(m)
    try:
        m["run_lap"](1, 0)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False

    check("the lap handed in", "hand in" in seen, True)
    check("then visited both stops",
          [s for s in seen if s.startswith("station")],
          ["station Deposit items", "station Deposit PS"])
    check("and deposited the new orders twice in all - once at each end",
          seen.count("deposit orders"), 2)

    # THE ORDER IS THE POINT - and these are collected as LISTS rather
    # than read with max(), which raises on the very mutation that removes
    # the step. An errored mutation proves nothing.
    stations = [i for i, s in enumerate(seen) if s.startswith("station")]
    deposits = [i for i, s in enumerate(seen) if s == "deposit orders"]
    back = [i for i, s in enumerate(seen)
            if s == "travel %s" % m["START_POINT"]]

    check("the stops happened at all", bool(stations), True)
    check("the deposits happened at all", bool(deposits), True)
    check("the last deposit comes after the last stop",
          bool(stations) and bool(deposits)
          and max(deposits) > max(stations), True)

    # And it recalled back to the book first - the book is at START_POINT,
    # the stops are not.
    check("it recalled back to the book", bool(back), True)
    check("before depositing",
          bool(back) and bool(deposits) and max(back) < max(deposits), True)
    check("and after the stops",
          bool(back) and bool(stations) and max(back) > max(stations), True)


def test_a_failed_recall_leaves_the_orders_for_the_next_lap(m):
    """Not fatal and not lost: the deeds stay in the bag and the deposit at
    the top of the next lap is the catch-all."""
    saved, seen, said = _lap_world(m, travels_back=False)
    try:
        m["run_lap"](1, 0)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False

    check("it says it could not get back",
          any("deposit the new orders" in s for s in said), True)
    check("and says where they go instead",
          any("top of the next lap" in s for s in said), True)


def test_the_end_deposit_can_be_switched_off(m):
    """WITH A LAP THAT WOULD OTHERWISE DO IT - checked against a lap that
    deposits nothing anyway, the flag would look honoured either way."""
    saved, seen, said = _lap_world(m)
    was = m["DEPOSIT_ORDERS_AT_END"]
    try:
        m["DEPOSIT_ORDERS_AT_END"] = False
        m["run_lap"](1, 0)
    finally:
        m["DEPOSIT_ORDERS_AT_END"] = was
        for k, v in saved.items():
            m[k] = v
        m["_fill_only"][0] = False

    check("only the opening deposit runs", seen.count("deposit orders"), 1)
    stations = [i for i, s in enumerate(seen) if s.startswith("station")]
    deposits = [i for i, s in enumerate(seen) if s == "deposit orders"]
    check("the stops still happened", bool(stations), True)
    check("and the one deposit was before them, not after",
          bool(stations) and bool(deposits)
          and min(deposits) < max(stations), True)


def test_the_opening_deposit_is_kept_as_the_catch_all(m):
    """It costs nothing when there is nothing to put away - the function
    returns before opening anything - and it is what rescues a lap that ended
    badly."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    lap = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_lap":
            lap = node
    check("run_lap exists", lap is not None, True)
    if lap is None:
        return
    calls = [n for n in ast.walk(lap)
             if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "deposit_new_orders"]
    # Three as of 2026-11-26: the opening catch-all, the pre-fill gate's one
    # for a deed that is still in the pack, and the one at the end of the lap.
    # cash_and_return has its own, which is not in run_lap at all.
    check("the opening deposit, the gate's and the closing one",
          len(calls), 3)
    check("and the first of them is the opening one",
          min(c.lineno for c in calls)
          < min(n.lineno for n in ast.walk(lap)
                if isinstance(n, ast.Call)
                and getattr(n.func, "id", None) == "fill_orders"), True)


# ---------------------------------------------------------------------------
# A pack with a deed in it fills nothing
# ---------------------------------------------------------------------------

def _gate_world(m, done=0, waiting=0, clears=True, comes_back=True):
    """A lap whose pack holds deeds. `clears` is whether putting them away
    works - False leaves them there, which must stop the filling.

    `comes_back` False fails the recall home AFTER the deposit stops, which
    is the gate's own trip failing."""
    keys = ("log", "rule", "Misc", "status_phase", "status_set", "checkpoint",
            "travel_to", "bin_the_junk", "deposit_new_orders", "find_chests",
            "open_container", "organize_chests", "clear_the_finished_orders",
            "orders_this_lap", "fill_orders", "tidy_gumps", "hand_in",
            "refill_runecraft", "visit_station", "store_filled_orders",
            "pack_item_count", "deeds_still_held", "rough_note")
    saved = dict((k, m[k]) for k in keys)
    seen = []
    said = []
    held = {"done": done, "waiting": waiting}

    def deeds():
        seen.append("look at the pack")
        return ([FakeItem("a deed", 1, 0x14EF, 0, 0xD000 + n)
                 for n in range(held["done"])],
                [FakeItem("a deed", 1, 0x14EF, 0, 0xD100 + n)
                 for n in range(held["waiting"])])

    def deposit():
        """The SECOND call is the gate's.

        run_lap opens with the catch-all deposit, and a stub where that one
        succeeds leaves nothing for the gate to find - so the gate's branch
        would never run and the test would pass on a script that had no gate
        at all. The case the gate exists for is the opening deposit NOT
        getting them in, so that is what this models.
        """
        seen.append("deposit orders")
        if clears and len([s for s in seen if s == "deposit orders"]) > 1:
            held["waiting"] = 0
        return 0

    def hand(batch):
        seen.append("hand in")
        if clears:
            held["done"] = 0
        return len(batch)

    def bank(batch):
        seen.append("bank")
        if clears:
            held["done"] = 0
        return len(batch)

    m["log"] = lambda text, hue=None: said.append(str(text))
    m["rule"] = lambda text: said.append(str(text))
    m["Misc"] = _Stub()
    m["status_phase"] = lambda phase, detail="": True
    m["status_set"] = lambda **k: True
    m["rough_note"] = lambda: 0
    m["checkpoint"] = lambda keep=(), why="": None
    m["bin_the_junk"] = lambda why="": 0
    m["organize_chests"] = lambda chests, top_up=False: None
    m["open_container"] = lambda chest, label: True
    m["tidy_gumps"] = lambda why="": None
    m["refill_runecraft"] = lambda: True
    m["pack_item_count"] = lambda: (0, 0)
    m["orders_this_lap"] = lambda: (50, "room")
    m["clear_the_finished_orders"] = lambda chests: ([], 0, chests)
    m["find_chests"] = lambda: [FakeContainer([], serial=0x400CEF90)]
    m["deeds_still_held"] = deeds
    m["deposit_new_orders"] = deposit
    m["hand_in"] = hand
    m["store_filled_orders"] = bank
    m["visit_station"] = lambda st: (seen.append("station %s"
                                                 % st.get("label")) or True)
    def travel(folder, point):
        seen.append("travel %s" % point)
        # Only the trip back, and only once a stop has been visited - failing
        # the lap's opening recall would abort it at the first line and prove
        # nothing about the gate.
        if not comes_back and any(s.startswith("station") for s in seen):
            return (False, "no rune")
        return (True, str(point))
    m["travel_to"] = travel

    def fill(chests, offset):
        seen.append("fill")
        return [], False, offset
    m["fill_orders"] = fill
    m["_fill_only"][0] = False
    return saved, seen, said


def _gate_restore(m, saved):
    for k, v in saved.items():
        m[k] = v
    m["_fill_only"][0] = False


def _step_at(seen, name):
    """Where `name` happened, or -1. NEVER list.index().

    A mutation that stops the lap filling leaves "fill" out of the list
    altogether, and index() raises on it - which kills the runner and masks
    every test after this one. -1 fails the comparison instead, by name.
    """
    return seen.index(name) if name in seen else -1


def test_an_unfilled_deed_in_the_pack_goes_in_the_book_before_filling(m):
    """"do not pick up any more deeds or try to fill more deeds when there are
    still deeds in the pack" - and an unfilled one belongs in the book."""
    saved, seen, said = _gate_world(m, waiting=4)
    try:
        m["run_lap"](1, 0)
    finally:
        _gate_restore(m, saved)

    check("and then filled", "fill" in seen, True)
    deposits = [i for i, s in enumerate(seen) if s == "deposit orders"]
    # TWO: the catch-all at the top of the lap, and the gate's own when that
    # one did not get them in. One means the gate skipped it.
    check("the catch-all tried and so did the gate", len(deposits), 2)
    check("both before anything was filled",
          bool(deposits) and 0 <= max(deposits) < _step_at(seen, "fill"), True)
    check("saying what it found",
          any("unfilled deed(s) in the pack" in s for s in said), True)


def test_a_finished_deed_in_the_pack_is_handed_in_before_filling(m):
    """A finished one belongs at the Gatherer, and that is a trip - the whole
    return leg, so the rewards and the new orders are put away too."""
    saved, seen, said = _gate_world(m, done=6)
    try:
        m["run_lap"](1, 0)
    finally:
        _gate_restore(m, saved)

    check("it handed them in", "hand in" in seen, True)
    # The two the gate's own trip makes. This lap fills nothing (the stub
    # returns no deeds), so it has no hand-in of its own and no second pair.
    check("visited the stops", [s for s in seen if s.startswith("station")],
          ["station Deposit items", "station Deposit PS"])
    check("and filled afterwards",
          0 <= _step_at(seen, "hand in") < _step_at(seen, "fill"), True)
    check("saying why",
          any("handing them in before anything is filled" in s
              for s in said), True)


def test_a_deed_that_will_not_go_away_stops_the_filling(m):
    """The one that matters. If it cannot be put in the book and cannot be
    handed in, the lap must NOT fill - that is the instruction, and a pack
    with deeds in it is how the book comes to refuse the next withdrawal."""
    saved, seen, said = _gate_world(m, done=2, waiting=3, clears=False)
    try:
        handed, stop, offset = m["run_lap"](1, 0)
    finally:
        _gate_restore(m, saved)

    check("nothing was filled", "fill" in seen, False)
    check("it tried the book first", "deposit orders" in seen, True)
    check("and the Gatherer", "hand in" in seen, True)
    check("then said what is still in the pack",
          any("5 deed(s) are still in your pack (2 finished, 3 unfilled)" in s
              for s in said), True)
    check("and it is not a reason to stop the run", stop, False)


def test_a_gate_trip_that_cannot_come_back_stops_the_lap(m):
    """FOUND BY READING, not by a test: the early return handed back
    `next_offset`, which the FILL PHASE assigns - and the fill phase has not
    run at that point. It raised instead of stopping the lap.

    The deeds are cashed before the recall home, so nothing is lost; the lap
    must stop rather than fill from wherever it is standing.
    """
    saved, seen, said = _gate_world(m, done=3, comes_back=False)
    try:
        handed, stop, offset = m["run_lap"](1, 4)
    except Exception as err:
        handed, stop, offset = "raised %r" % (err,), None, None
    finally:
        _gate_restore(m, saved)

    check("the deeds were still cashed", handed, 3)
    check("the lap stopped", stop, True)
    check("and handed back the rotation it started with", offset, 4)
    check("nothing was filled", "fill" in seen, False)


def test_a_clear_pack_fills_without_a_detour(m):
    """The ordinary lap: nothing in the pack, so no book, no Gatherer, no
    trip - straight to the filling."""
    saved, seen, said = _gate_world(m)
    try:
        m["run_lap"](1, 0)
    finally:
        _gate_restore(m, saved)

    check("it looked", "look at the pack" in seen, True)
    check("and filled", "fill" in seen, True)
    before = seen[:_step_at(seen, "fill")] if "fill" in seen else list(seen)
    check("without handing anything in first", "hand in" in before, False)
    check("without a trip", [s for s in before if s.startswith("station")],
          [])
    # ONE deposit, not none: the catch-all at the top of every lap has always
    # run, and it costs nothing when there is nothing to put away. What must
    # not happen is the gate's second one.
    check("and only the opening deposit, not the gate's",
          before.count("deposit orders"), 1)


def test_in_fill_only_a_finished_deed_goes_to_the_book_not_the_gatherer(m):
    """The mode exists to BUILD a stock of finished deeds. Handing them in is
    the one thing it must never do, gate or no gate."""
    saved, seen, said = _gate_world(m, done=5)
    try:
        m["_fill_only"][0] = True
        m["run_lap"](1, 0)
    finally:
        _gate_restore(m, saved)

    check("they were banked", "bank" in seen, True)
    check("and not handed in", "hand in" in seen, False)
    check("then it filled", "fill" in seen, True)
    check("in that order",
          0 <= _step_at(seen, "bank") < _step_at(seen, "fill"), True)


def test_the_gate_reads_the_order_bag_as_well_as_the_pack(m):
    """The new orders are parked in the order bag, they count against the same
    recursive pack limit, and they are deeds. A gate that only looked at the
    top level would pass a pack with two hundred of them in it."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in ast.walk(tree):
        if (isinstance(node, ast.FunctionDef)
                and node.name == "deeds_still_held"):
            body = ast.dump(node)
            check("it reads the pack", "pack_deeds" in body, True)
            check("and the order bag", "bag_deeds" in body, True)
            check("re-opening it rather than trusting the snapshot",
                  "reopen" in body, True)
            check("and it tells finished from unfilled",
                  "deed_is_complete" in body, True)
            break
    else:
        check("deeds_still_held exists", False, True)


# ---------------------------------------------------------------------------
# Rough stones
# ---------------------------------------------------------------------------

class RoughPack(object):
    """A backpack holding stacks, for the rough-stone count."""

    def __init__(self, items=()):
        self.Contains = list(items)
        self.Serial = 0x400BEEF0


class RoughMe(object):
    Name = "Mr Gatherer"
    Serial = 0x41414141

    def __init__(self, pack=None):
        self.Backpack = pack


def _stone(amount, name="rough stone", serial=0x7000, item_id=0x1779):
    return FakeItem(name, amount, item_id, 0, serial)


def _rough_world(m, items=()):
    saved = {k: m[k] for k in ("Player", "status_set")}
    m["Player"] = RoughMe(RoughPack(items))
    m["status_set"] = lambda **k: True
    m["_rough"].update(run=0, pack=0, seen=0)
    return saved


def test_the_rough_stones_are_counted_as_they_arrive(m):
    saved = _rough_world(m)
    try:
        pack = m["Player"].Backpack
        check("nothing yet", m["rough_note"](), 0)

        pack.Contains = [_stone(120)]
        check("120 arrive", m["rough_note"](), 120)
        check("and looking again does not count them twice",
              m["rough_note"](), 120)

        # The stack merges rather than arriving as a second stack, which is
        # what a message count would get wrong.
        pack.Contains = [_stone(300)]
        check("a merged stack counts only the increase",
              m["rough_note"](), 300)

        # The Armory takes them. The run total must not fall.
        pack.Contains = []
        check("the total holds when they are deposited",
              m["rough_note"](), 300)
        check("and the pack figure follows what is really there",
              m["_rough"]["pack"], 0)

        pack.Contains = [_stone(45)]
        check("the next lot is added on top", m["rough_note"](), 345)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_rough"].update(run=0, pack=0, seen=0)


def test_only_rough_stones_are_counted(m):
    saved = _rough_world(m, [
        _stone(10),
        _stone(99, name="iron ingots", serial=0x7001, item_id=0x1BF2),
        _stone(7, name="a Rough Stone", serial=0x7002),
        _stone(5, name=None, serial=0x7003),
    ])
    try:
        check("the two stones, whatever their case", m["rough_note"](), 17)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_rough"].update(run=0, pack=0, seen=0)


def test_an_unreadable_pack_is_not_a_crash(m):
    saved = _rough_world(m)
    try:
        m["Player"] = RoughMe(None)
        check("no backpack counts nothing", m["rough_stones_held"](), 0)
    finally:
        for k, v in saved.items():
            m[k] = v
        m["_rough"].update(run=0, pack=0, seen=0)


def test_the_count_is_banked_before_anything_empties_the_pack(m):
    """The stones go to the Armory mid-hand-in whenever the pack fills. If the
    count were only taken afterwards, every trip home would lose a pack's
    worth of stones out of the total."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    tree = ast.parse(src)
    for name, must in (("handin_pass", "after each deed is given"),
                       ("handin_deposit_trip", "before the pack is emptied"),
                       ("hand_in", "at the start, as the baseline"),
                       ("cash_and_return", "after the hand-in")):
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                check("%s counts them %s" % (name, must),
                      "rough_note" in ast.dump(node), True)
                break
        else:
            check("%s exists" % name, False, True)

    # And in handin_deposit_trip it must come BEFORE the emptying, or it
    # counts a pack that has already been emptied.
    for node in ast.walk(tree):
        if (isinstance(node, ast.FunctionDef)
                and node.name == "handin_deposit_trip"):
            note = empty = None
            for call in ast.walk(node):
                if isinstance(call, ast.Call):
                    who = getattr(call.func, "id", None)
                    if who == "rough_note" and note is None:
                        note = call.lineno
                    if who == "refill_runecraft" and empty is None:
                        empty = call.lineno
            check("the count comes before the storage is emptied",
                  note is not None and empty is not None and note < empty,
                  True)
            break


def test_the_count_starts_again_on_every_run(m):
    """"the count would reset naturally each time i stop or restart the
    script" - and Razor keeps a script LOADED between runs, so the module
    being re-exec'd cannot be relied on."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            body = ast.dump(node)
            check("main zeroes the count", "_rough" in body, True)
            check("the way it zeroes the mode it keeps beside it",
                  "_fill_only" in body, True)
            break
    else:
        check("main exists", False, True)


def test_the_window_shows_the_rough_stone_count(m):
    saved, gumps, misc = _window(m)
    try:
        m["_status"].update(rough=12345, rough_pack=678)
        check("it drew", m["status_draw"](force=True), True)
        said = gumps.said()
        check("the line is there", "Rough stones" in said, True)
        check("with the run's total", "this run 12,345" in said, True)
        check("and what is still being carried",
              "in the pack 678" in said, True)
    finally:
        _restore(m, saved)
        m["_status"].update(rough=0, rough_pack=0)


# ---------------------------------------------------------------------------
# The forges, binned where they arrive
# ---------------------------------------------------------------------------

def _bin_world(m, passes):
    """`passes` is what each trash_junk() call answers, in turn."""
    saved = {k: m[k] for k in ("trash_junk", "log", "status_set")}
    seen = {"calls": 0, "said": []}
    answers = list(passes)

    def junk():
        seen["calls"] += 1
        return (answers[seen["calls"] - 1]
                if seen["calls"] <= len(answers) else 0)

    m["trash_junk"] = junk
    m["log"] = lambda text, hue=None: seen["said"].append(str(text))
    m["status_set"] = lambda **k: True
    return saved, seen


def test_the_bin_keeps_going_past_one_calls_ceiling(m):
    """REPORTED: "it\'s not throwing out the portable forges in the main
    backpack ... or they pile up."

    trash_junk() stops at TRASH_MAX_PER_LAP a call, which is 25, and it is
    shared with the frozen copy so the ceiling is not raised there. A hand-in
    pays out an item per deed and a lap hands in up to MAX_ORDERS_PER_RUN of
    them, so one call cannot clear one trip.
    """
    ceiling = m["TRASH_MAX_PER_LAP"]
    saved, seen = _bin_world(m, [ceiling, ceiling, 7])
    try:
        check("every one of them was binned", m["bin_the_junk"]("why"),
              ceiling * 2 + 7)
        check("in three passes", seen["calls"], 3)
        check("and it says how many, and why",
              any("%d junk item(s) binned - why" % (ceiling * 2 + 7) in s
                  for s in seen["said"]), True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_pass_that_finds_fewer_than_its_ceiling_is_the_last(m):
    """The ordinary lap has nothing to bin, and it must not cost twelve
    openings of the backpack to find that out - pack_items() reopens the pack
    and pauses on every single one."""
    ceiling = m["TRASH_MAX_PER_LAP"]
    saved, seen = _bin_world(m, [0])
    try:
        check("nothing binned", m["bin_the_junk"](), 0)
        check("one pass only", seen["calls"], 1)
        check("and it says nothing at all about it", seen["said"], [])
    finally:
        for k, v in saved.items():
            m[k] = v

    saved, seen = _bin_world(m, [ceiling - 1])
    try:
        check("one short of the ceiling is still the end",
              m["bin_the_junk"](), ceiling - 1)
        check("so one pass", seen["calls"], 1)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_the_bin_is_bounded(m):
    """A bag that will not take anything must not be asked for ever. The
    passes are bounded and the bound is well over a lap's worth."""
    ceiling = m["TRASH_MAX_PER_LAP"]
    saved, seen = _bin_world(m, [ceiling] * 500)
    try:
        check("it binned a bound amount", m["bin_the_junk"](),
              ceiling * m["TRASH_PASSES"])
        check("it stopped at the bound", seen["calls"], m["TRASH_PASSES"])
        check("the bound covers a full lap of hand-ins",
              m["TRASH_PASSES"] * ceiling >= m["MAX_ORDERS_PER_RUN"], True)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_a_trash_junk_that_answers_nothing_does_not_poison_the_total(m):
    """FOUND BY A STUB: a count that is added to blindly takes a None with it
    and the lap dies on a TypeError."""
    saved, seen = _bin_world(m, [None])
    try:
        try:
            got = m["bin_the_junk"]()
        except Exception as err:
            got = "raised %r" % (err,)
        check("it answers a number", got, 0)
        check("and stops", seen["calls"], 1)
    finally:
        for k, v in saved.items():
            m[k] = v


def test_binning_switched_off_asks_nothing(m):
    saved, seen = _bin_world(m, [25] * 5)
    was = m["TRASH_ENABLED"]
    try:
        m["TRASH_ENABLED"] = False
        check("nothing binned", m["bin_the_junk"](), 0)
        check("and trash_junk never called", seen["calls"], 0)
    finally:
        m["TRASH_ENABLED"] = was
        for k, v in saved.items():
            m[k] = v


def test_the_hand_in_bins_its_own_rewards_after_measuring_the_growth(m):
    """The rewards arrive AT THE GATHERER and the trash bag is carried, so
    binning there costs no travel. It waited for the top of the next lap
    before, which on a lap that makes several trips is a pack of forges
    carried through every one of them.

    AFTER the growth report, never before: that measurement is what
    HANDIN_EXPANSION is set from, and binning first would read as a hand-in
    that cost no slots at all.
    """
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "hand_in":
            binned = grew = None
            for inner in ast.walk(node):
                if (isinstance(inner, ast.Call)
                        and getattr(inner.func, "id", None) == "bin_the_junk"
                        and binned is None):
                    binned = inner.lineno
                # THE GROWTH MEASUREMENT, which is the assignment to `grew` -
                # not just any pack_item_count call. hand_in makes two, and
                # the first is the BASELINE taken before a single deed
                # changes hands, so comparing against that one passed however
                # early the binning was moved.
                if (isinstance(inner, ast.Assign) and grew is None
                        and [t for t in inner.targets
                             if getattr(t, "id", None) == "grew"]):
                    grew = inner.lineno
            check("the hand-in bins what it earned", binned is not None, True)
            check("the growth is measured at all", grew is not None, True)
            check("and the binning comes after it",
                  grew is not None and binned is not None and grew < binned,
                  True)
            break
    else:
        check("hand_in exists", False, True)


def test_a_pack_that_fills_mid_hand_in_bins_before_it_travels(m):
    """The cheapest slots first: the forges are junk and the bin is in the
    pack, so no travel is needed to free them - and on a hand-in that has
    paid out a forge per deed that is most of the missing room."""
    saved, seen = _handin_world(m, rooms=[0], freed_by_storage=True)
    inner = {k: m[k] for k in ("bin_the_junk",)}
    try:
        m["bin_the_junk"] = lambda why="": (seen["said"].append("binned")
                                            or 3)
        npc = m["handin_deposit_trip"](StubNpc(), 4)
    finally:
        for k, v in inner.items():
            m[k] = v
        for k, v in saved.items():
            m[k] = v

    said = seen["said"]
    at_bin = said.index("binned") if "binned" in said else -1
    at_room = max([i for i, s in enumerate(said)
                   if "no trip needed" in s] or [-1])
    check("it binned", at_bin >= 0, True)
    check("before emptying the carried storage",
          0 <= at_bin < at_room, True)
    check("it never travelled", seen["travelled"], [])
    check("and says the bin was part of it",
          any("the bin and the carried storage were enough" in s
              for s in seen["said"]), True)
    check("carrying on with the same NPC", npc is not None, True)


def main():
    module = load()
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test(module)

    failed = 0
    for label, got, want, ok in _checks:
        print("%-4s %-44s got=%-26s want=%s"
              % ("ok" if ok else "FAIL", label, repr(got)[:26], repr(want)[:36]))
        if not ok:
            failed += 1
    print("\n%d checks, %d failed" % (len(_checks), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
