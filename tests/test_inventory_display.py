"""
Offline tests for InventoryDisplay.py.
======================================

Run with CPython 3 from the repo root:

    python tests/test_inventory_display.py

The real script is exec'd with the trailing main() stripped and stub Razor
globals injected, and the real functions are called. The gump stub records
every Add* call, so the window can be asserted on without a client.
"""

import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "Scripts", "InventoryDisplay.py")

FAILURES = []


def check(label, got, want):
    if got != want:
        FAILURES.append("%s: got %r, want %r" % (label, got, want))


# --------------------------------------------------------------------------
# Stubs
# --------------------------------------------------------------------------

class StubMisc(object):
    def __init__(self, script_dir=None):
        self.messages = []
        self.script_dir = script_dir

    def SendMessage(self, text, hue=0):
        self.messages.append(text)

    def Pause(self, ms):
        pass

    def CurrentScriptDirectory(self):
        """Razor answers the Scripts ROOT here, not the running copy's folder.
        None stands for a client that will not say."""
        return self.script_dir


class FakeItem(object):
    """An item, or a container when `contains` is given."""

    def __init__(self, serial, item_id, hue=0, amount=1, props=None,
                 contains=None, container=False, name="",
                 corpse=False, on_ground=False, dist=0,
                 corpse_items=None, lootable=None):
        self.Serial = serial
        self.ItemID = item_id
        self.Hue = hue
        self.Amount = amount
        self.Name = name
        self.Contains = list(contains or [])
        self.IsContainer = bool(container or contains)
        self._props = list(props or [])
        self.IsCorpse = bool(corpse)
        # A corpse is on the ground unless a test says otherwise.
        self.OnGround = bool(on_ground or corpse)
        self._dist = int(dist)
        # LEFT UNSET WHEN NOT ASKED FOR, so the script's fallbacks are
        # exercised: FakeItem has no __getattr__, so a missing field raises
        # exactly as a client that will not answer does.
        if corpse_items is not None:
            self.CorpseNumberItems = int(corpse_items)
        if lootable is not None:
            self.IsLootable = bool(lootable)


class StubFilter(object):
    """Items.Filter, with the fields the real one has."""

    def __init__(self):
        self.Enabled = False
        self.OnGround = -1
        self.RangeMax = -1.0
        self.RangeMin = -1.0
        self.Serials = []
        self.Graphics = []
        self.Hues = []
        self.IsCorpse = -1
        self.IsContainer = -1


class StubItems(object):
    Filter = StubFilter

    def __init__(self, world=None, unopenable=(), refuses=()):
        self.world = {}
        for it in (world or []):
            self.world[it.Serial] = it
            # Sub-containers have to be findable by serial too, or a move out
            # of a bag inside the chest cannot resolve its own source.
            for inner in list(getattr(it, "Contains", []) or []):
                self.world.setdefault(inner.Serial, inner)
        self.unopenable = set(unopenable)
        # A "Trash - Keep Britannia Clean" barrel takes only what has a
        # clean-up value. These serials RECORD the drag and stay put, which
        # is exactly what the real barrel does to a worthless item.
        self.refuses = set(refuses)
        self.opened = []
        self.moves = []
        self.filters = []

    def FindBySerial(self, serial):
        return self.world.get(serial)

    def ApplyFilter(self, f):
        """The ground, as the real one would answer it.

        RECORDED AS WELL AS ANSWERED, so a test can say the script asked for
        the ground within reach rather than for the whole world - a filter
        that forgot its RangeMax would turn up corpses that cannot be opened.
        """
        self.filters.append(f)
        out = []
        for it in self.world.values():
            if not getattr(it, "OnGround", False):
                continue
            far = getattr(f, "RangeMax", -1)
            if far is not None and far >= 0 and getattr(it, "_dist", 0) > far:
                continue
            out.append(it)
        return out

    def UseItem(self, item):
        self.opened.append(getattr(item, "Serial", item))

    def Move(self, source, destination, amount):
        """Records the drag AND performs it, so a second read of the chest
        shows what a second read in game would show."""
        src = getattr(source, "Serial", source)
        dst = getattr(destination, "Serial", destination)
        self.moves.append((src, dst, amount))
        if src in self.refuses:
            return                      # the barrel would not have it
        for holder in list(self.world.values()):
            for it in list(getattr(holder, "Contains", []) or []):
                if it.Serial == src:
                    holder.Contains.remove(it)
        bag = self.world.get(dst)
        if bag is not None:
            item = self.world.get(src)
            if item is not None:
                bag.Contains.append(item)

    def WaitForContents(self, item, delay):
        return getattr(item, "Serial", item) not in self.unopenable

    def WaitForProps(self, item, delay):
        pass

    def GetPropStringList(self, item):
        return list(item._props)


class StubTarget(object):
    """`serial` answers every prompt; `answers` answers them in turn."""

    def __init__(self, serial=0, answers=None):
        self.serial = serial
        self.answers = list(answers) if answers is not None else None
        self.prompts = []

    def PromptTarget(self, message="", color=0):
        self.prompts.append(message)
        if self.answers is not None:
            return self.answers.pop(0) if self.answers else 0
        return self.serial


class StubPlayer(object):
    Serial = 0x0001A2B3
    Weight = 100
    MaxWeight = 500

    def DistanceTo(self, item):
        return int(getattr(item, "_dist", 0))


class GumpData(object):
    def __init__(self):
        self.gumpDefinition = ""
        self.gumpStrings = []
        self.buttonid = 0


class StubGumps(object):
    """Records the window instead of drawing it."""

    def __init__(self, answers=None):
        self.calls = []
        self.sent = []
        self.answers = list(answers or [])
        self.closed = []

    # -- building ----------------------------------------------------------
    def CreateGump(self, movable=True, closable=True, disposable=True,
                   resizeable=True):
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

    def AddButton(self, gd, x, y, nid, pid, bid, typ, param):
        self._rec("button", (x, y, nid, pid, bid, typ, param))

    def AddItem(self, gd, x, y, item_id, hue=None):
        self._rec("item", (x, y, item_id, hue))

    def AddImageTiled(self, gd, x, y, w, h, gid):
        self._rec("tiled", (x, y, w, h, gid))

    def AddTooltip(self, gd, text):
        """THE STUB HAS TO HAVE THIS. draw() wraps the real call in a
        catch-all so an old client still gets its window; without the method
        here every call raised AttributeError, every one was swallowed, and
        the whole feature tested green while doing nothing."""
        self._rec("tooltip", (text,))

    # -- sending and answering ---------------------------------------------
    def SendGump(self, gid, serial, x, y, definition, strings):
        self.sent.append((gid, list(self.calls)))

    def WaitForGump(self, gid, delay):
        return bool(self.answers)

    def GetGumpData(self, gid):
        data = GumpData()
        data.buttonid = self.answers.pop(0) if self.answers else 0
        return data

    def CloseGump(self, gid):
        self.closed.append(gid)

    # -- what the tests ask -------------------------------------------------
    def labels(self, which=-1):
        return [c for c in self.sent[which][1]
                if c[0] in ("label", "cropped")]

    def rows(self, which=-1, col_name=56):
        """Just the item rows - cropped labels in the name column."""
        return [c for c in self.sent[which][1]
                if c[0] == "cropped" and c[1] == col_name]

    def extent(self, which=-1, char_width=9):
        """(leftmost, rightmost) pixel any drawn element reaches.

        Labels have no width of their own, so their text length stands in for
        it - deliberately a slight over-estimate, so a label that only just
        fits still reads as fitting.
        """
        left, right = 10 ** 6, -10 ** 6
        for call in self.sent[which][1]:
            kind = call[0]
            if kind in ("bg", "alpha"):
                continue                 # the window itself
            if kind == "tooltip":
                continue                 # hover text: no position at all
            x = call[1]
            if kind == "label":
                width = len(str(call[4])) * char_width
            elif kind == "cropped":
                width = call[3]
            elif kind == "button":
                width = 31
            elif kind == "item":
                width = 40
            elif kind == "tiled":
                width = call[3]
            else:
                width = 0
            left = min(left, x)
            right = max(right, x + width)
        return left, right

    def vextent(self, which=-1):
        """(top, bottom, panel height) in pixels.

        The horizontal twin of this caught a label hanging off the right-hand
        edge. Nothing was watching the BOTTOM edge, and that is exactly where
        the looting row ended up on 2026-11-26: drawn below the panel it was
        supposed to sit in, because the height was a sum of constants written
        when the footer had one line fewer.
        """
        top, bottom, panel = 10 ** 6, -10 ** 6, 0
        for call in self.sent[which][1]:
            kind = call[0]
            if kind in ("bg", "alpha"):
                panel = max(panel, call[2] + call[4])
                continue
            if kind in ("page", "tooltip"):
                continue             # neither draws anything or has a y
            y = call[2]
            if kind == "label":
                tall = 20            # a line of gump label text
            elif kind in ("cropped", "tiled"):
                tall = call[4]
            elif kind == "button":
                tall = 22
            elif kind == "item":
                tall = 40            # over-estimated on purpose
            else:
                tall = 0
            top = min(top, y)
            bottom = max(bottom, y + tall)
        return top, bottom, panel

    def texts(self, which=-1):
        return [c[-1] for c in self.labels(which)]

    def buttons(self, which=-1):
        return [c[5] for c in self.sent[which][1] if c[0] == "button"]

    def items(self, which=-1):
        return [c for c in self.sent[which][1] if c[0] == "item"]

    def tips(self, which=-1):
        """(the element it hangs off, the text) for every hover tooltip.

        THE ELEMENT BEFORE IT IS THE POINT: AddTooltip attaches to whatever
        was added last, so a tooltip is only on the name if the call that
        came before it was the name.
        """
        out, previous = [], None
        for call in self.sent[which][1]:
            if call[0] == "tooltip":
                out.append((previous, call[1]))
            else:
                previous = call
        return out


def load_script(items=None, target=None, gumps=None, misc=None):
    with open(SCRIPT, encoding="utf-8") as fh:
        source = fh.read()
    source = re.sub(r"^main\(\)\s*$", "", source, flags=re.M)
    env = {
        "__name__": "inventory_display_under_test",
        "Misc": misc or StubMisc(),
        "Player": StubPlayer(),
        "Items": items or StubItems(),
        "Target": target or StubTarget(),
        "Gumps": gumps or StubGumps(),
    }
    exec(compile(source, SCRIPT, "exec"), env)
    return env


def ingots(serial, amount, hue=0x0000, name="iron ingots"):
    return FakeItem(serial, 0x1BF2, hue=hue, amount=amount,
                    props=["%d %s" % (amount, name)])


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------

def test_one_line_per_item_with_the_total_across_stacks(m):
    """The headline ask. A stack holds 60,000 at most, so anything you own a
    lot of is spread over several - and the line has to show the sum, not a
    stack, however far above 60,000 that goes."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [ingots(10, 60000), ingots(11, 60000), ingots(12, 64000)]

    m["Items"] = StubItems([chest])
    rows, stats = m["count_container"](chest)
    lines = m["sort_rows"](rows)

    check("three stacks became one line", len(lines), 1)
    check("and the total is their sum", lines[0]["total"], 184000)
    check("which is well past one stack",
          lines[0]["total"] > m["MAX_STACK"], True)
    check("the stacks are still visible", lines[0]["stacks"], 3)
    check("every piece counted", stats["items"], 184000)
    check("and every stack", stats["stacks"], 3)


def test_the_same_graphic_in_two_hues_is_two_lines(m):
    """Iron and valorite ingots share a graphic and are told apart by hue.
    Grouping on the name instead would merge them whenever the server does
    not send the metal word - and would also split "iron ingot" from "iron
    ingots", which is the same thing said twice."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        ingots(10, 500, hue=0x0000, name="iron ingots"),
        ingots(11, 7, hue=0x08AB, name="valorite ingots"),
        # One lone iron ingot: singular in the tooltip, same thing.
        FakeItem(12, 0x1BF2, hue=0x0000, amount=1, props=["iron ingot"]),
    ]
    m["Items"] = StubItems([chest])
    lines = m["sort_rows"](m["count_container"](chest)[0])

    check("two lines, not three", len(lines), 2)
    totals = dict((r["name"], r["total"]) for r in lines)
    check("the iron is summed across singular and plural",
          totals.get("iron ingots"), 501)
    check("and the valorite is its own line",
          totals.get("valorite ingots"), 7)
    check("the name comes from the biggest stack, so it reads as a plural",
          "iron ingots" in totals, True)


def test_the_count_is_stripped_off_the_name(m):
    """The tooltip's first line carries the count of ONE stack. The line
    being built is the total of all of them, so leaving it on would print a
    number that contradicts the total beside it."""
    check("plain", m["strip_count"]("60000 iron ingots"), "iron ingots")
    check("with separators", m["strip_count"]("1,250 arrows"), "arrows")
    check("nothing to strip", m["strip_count"]("a chest"), "a chest")
    check("a number in the middle is left alone",
          m["strip_count"]("potion of 3 charges"), "potion of 3 charges")
    check("empty", m["strip_count"](""), "")
    check("none", m["strip_count"](None), "")


def test_bags_inside_bags_are_followed_but_not_for_ever(m):
    """A pack of pouches is the normal case. A bag that somehow contains
    itself is not, but it must not spin the script either."""
    inner = FakeItem(3, 0x0E76, container=True, props=["a bag"])
    inner.Contains = [ingots(30, 25)]
    outer = FakeItem(2, 0x0E76, container=True, props=["a bag"])
    outer.Contains = [inner, ingots(20, 10)]
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [outer, ingots(10, 5)]

    m["Items"] = StubItems([chest])
    rows, stats = m["count_container"](chest)
    check("everything at every depth is counted", stats["items"], 40)
    check("as one line, since it is all the same thing", len(rows), 1)
    check("and the bags were opened", stats["bags"], 2)

    # The bags themselves are not lines by default - "a bag x2" is noise.
    names = [r["name"] for r in rows.values()]
    check("bags are not listed as items", "a bag" in names, False)

    # A loop cannot hang it.
    loop = FakeItem(5, 0x0E76, container=True, props=["a bag"])
    loop.Contains = [loop, ingots(50, 3)]
    m["Items"] = StubItems([loop])
    rows, stats = m["count_container"](loop)
    check("a bag containing itself still terminates", stats["items"], 3)

    # Depth is bounded.
    saved = m["MAX_DEPTH"]
    try:
        m["MAX_DEPTH"] = 1
        m["Items"] = StubItems([chest])
        _rows, stats = m["count_container"](chest)
        check("at depth 1 only the targeted container is read",
              stats["items"], 5)
    finally:
        m["MAX_DEPTH"] = saved


def test_a_bag_that_will_not_open_is_reported_not_skipped(m):
    """An empty-looking bag that was simply never sent is the one result that
    would make the whole count wrong without saying so."""
    misc = StubMisc()
    shut = FakeItem(2, 0x0E76, container=True, props=["a locked bag"])
    shut.Contains = []
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [shut, ingots(10, 5)]

    m["Misc"] = misc
    m["Items"] = StubItems([chest, shut], unopenable=[2])
    _rows, stats = m["count_container"](chest)

    check("it is counted as unread", stats["unread"], 1)
    check("and it said so out loud",
          any("NOT counted" in t for t in misc.messages), True)


def test_the_window_pages_and_only_offers_the_pages_there_are(m):
    """A dead button that looks live is worse than no button."""
    rows = [{"name": "thing %d" % i, "total": 100 - i, "stacks": 1,
             "item_id": 0x1BF2, "hue": 0} for i in range(30)]
    stats = {"items": 1000, "stacks": 30, "bags": 0, "unread": 0}
    gumps = StubGumps()
    m["Gumps"] = gumps

    per = m["ROWS_PER_PAGE"]
    check("30 rows over %d per page" % per, m["page_count"](rows),
          (30 + per - 1) // per)

    # First page: Next but no Prev.
    m["draw"](rows, stats, 0, "total", "a chest")
    check("no Prev on the first page", m["BTN_PREV"] in gumps.buttons(), False)
    check("but there is a Next", m["BTN_NEXT"] in gumps.buttons(), True)
    check("and it says where you are",
          any("Page 1 of" in t for t in gumps.texts()), True)
    check("a full page of rows is drawn",
          len(gumps.rows(col_name=m["COL_NAME"])), per)

    # Last page: Prev but no Next.
    last = m["page_count"](rows) - 1
    m["draw"](rows, stats, last, "total", "a chest")
    check("Prev on the last page", m["BTN_PREV"] in gumps.buttons(), True)
    check("and no Next", m["BTN_NEXT"] in gumps.buttons(), False)

    # The slices cover every row exactly once, with nothing lost or repeated.
    seen = []
    for page in range(m["page_count"](rows)):
        seen.extend(r["name"] for r in m["page_slice"](rows, page))
    check("every row appears", len(seen), 30)
    check("and none twice", len(set(seen)), 30)

    # Close and Recount are always there.
    check("Close is always offered", m["BTN_CLOSE"] in gumps.buttons(), True)
    check("and Recount", m["BTN_REFRESH"] in gumps.buttons(), True)


def test_an_empty_container_says_so(m):
    """Zero rows must not render as a blank window that looks broken."""
    gumps = StubGumps()
    m["Gumps"] = gumps
    m["draw"]([], {"items": 0, "stacks": 0, "bags": 0, "unread": 0},
              0, "total", "a chest")
    check("it says it is empty",
          any("Nothing in it" in t for t in gumps.texts()), True)
    check("one page, not zero", m["page_count"]([]), 1)
    check("and no paging buttons",
          m["BTN_NEXT"] in gumps.buttons()
          or m["BTN_PREV"] in gumps.buttons(), False)


def test_the_close_button_is_not_button_zero(m):
    """0 is what the client reports for a window dismissed with the right
    mouse button, AND what GetGumpData reports for one that never answered.
    A Close button numbered 0 could not be told from either."""
    check("Close has an id of its own", m["BTN_CLOSE"] != 0, True)
    check("and nothing else uses zero",
          0 in (m["BTN_PREV"], m["BTN_NEXT"], m["BTN_REFRESH"],
                m["BTN_SORT"], m["BTN_CLOSE"]), False)
    check("dismissed is zero", m["BTN_DISMISSED"], 0)

    src = open(SCRIPT, encoding="utf-8").read()
    loop = src[src.index("def main():"):]
    check("and both end the run",
          "button in (BTN_CLOSE, BTN_DISMISSED)" in loop, True)


def test_totals_are_grouped_for_reading(m):
    """A six-figure total is unreadable as a run of digits."""
    check("thousands", m["commas"](1234567), "1,234,567")
    check("small numbers are left alone", m["commas"](7), "7")
    check("the stack size reads properly", m["commas"](60000), "60,000")


def test_sorting_puts_the_most_of_a_thing_first(m):
    rows = {
        (1, 0): {"name": "beeswax", "total": 5, "stacks": 1,
                 "item_id": 1, "hue": 0},
        (2, 0): {"name": "arrows", "total": 900, "stacks": 2,
                 "item_id": 2, "hue": 0},
        (3, 0): {"name": "cloth", "total": 900, "stacks": 1,
                 "item_id": 3, "hue": 0},
    }
    by_total = [r["name"] for r in m["sort_rows"](rows, "total")]
    check("most first", by_total[0] in ("arrows", "cloth"), True)
    check("ties break on name", by_total[:2], ["arrows", "cloth"])
    check("and the small one is last", by_total[-1], "beeswax")

    by_name = [r["name"] for r in m["sort_rows"](rows, "name")]
    check("alphabetical when asked", by_name,
          ["arrows", "beeswax", "cloth"])


def test_only_a_container_is_accepted(m):
    """"0 items" for a sword would look like a working script with a strange
    answer, so it is refused by name instead."""
    misc = StubMisc()
    sword = FakeItem(9, 0x0F5E, props=["a broadsword"])
    m["Misc"] = misc
    m["Items"] = StubItems([sword])
    m["Target"] = StubTarget(9)
    check("a sword is refused", m["ask_for_container"](), None)
    check("and named in the refusal",
          any("not a container" in t for t in misc.messages), True)

    misc.messages = []
    m["Target"] = StubTarget(0)
    check("nothing targeted is refused", m["ask_for_container"](), None)
    check("and says so",
          any("Nothing targeted" in t for t in misc.messages), True)

    misc.messages = []
    m["Target"] = StubTarget(404)
    check("an unknown serial is refused", m["ask_for_container"](), None)
    check("and says why",
            any("not an item this client knows" in t
                for t in misc.messages), True)

    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    m["Items"] = StubItems([chest])
    m["Target"] = StubTarget(1)
    check("a container is accepted", m["ask_for_container"](), chest)


def test_the_name_comes_from_the_tooltip_not_item_name(m):
    """Item.Name is blank for a great many items, so the tooltip's first line
    is the only reliable display name."""
    m["Items"] = StubItems()
    nameless = FakeItem(1, 0x1BF2, props=["60000 iron ingots"], name="")
    check("read from the tooltip", m["item_name"](nameless), "iron ingots")

    no_props = FakeItem(2, 0x1BF2, props=[], name="fallback name")
    check("falls back to Item.Name", m["item_name"](no_props),
          "fallback name")

    class Blind(StubItems):
        def GetPropStringList(self, item):
            raise RuntimeError("no props")
    m["Items"] = Blind()
    nothing = FakeItem(3, 0x1BF2, props=[], name="")
    check("and names it by graphic when there is nothing else",
          m["item_name"](nothing), "unknown (0x1BF2)")


def test_icons_are_drawn_at_the_right_hue(m):
    """Two metals share a graphic. Drawn without their hue they look
    identical, which is exactly the confusion the hue grouping avoids."""
    rows = [{"name": "valorite ingots", "total": 7, "stacks": 1,
             "item_id": 0x1BF2, "hue": 0x08AB},
            {"name": "iron ingots", "total": 500, "stacks": 1,
             "item_id": 0x1BF2, "hue": 0}]
    gumps = StubGumps()
    m["Gumps"] = gumps
    m["draw"](rows, {"items": 507, "stacks": 2, "bags": 0, "unread": 0},
              0, "total", "a chest")

    drawn = gumps.items()
    check("an icon per row", len(drawn), 2)
    hues = [c[4] for c in drawn]
    check("the hued one carries its hue", 0x08AB in hues, True)
    # Hue 0 means "as the artwork is" and some clients draw an explicit 0
    # black, so it is sent through the 4-argument form instead.
    check("and the unhued one sends no hue at all", None in hues, True)


def test_everything_drawn_stays_inside_the_window(m):
    """The first version put the Close label at COL_STACKS + 112 = 542 in a
    520-wide window, so it hung off the right-hand edge on screen. Positions
    are worked out from GUMP_WIDTH now, and this walks every element to make
    sure none of them lands outside it."""
    rows = [{"name": "a reasonably long item name here", "total": 1234567,
             "stacks": 14, "item_id": 0x1BF2, "hue": 0x08AB}
            for _ in range(m["ROWS_PER_PAGE"])]
    stats = {"items": 2386128, "stacks": 82, "bags": 3, "unread": 0}

    for page, how in ((0, "total"), (1, "name"), (2, "total")):
        gumps = StubGumps()
        m["Gumps"] = gumps
        m["draw"](rows * 3, stats, page, how,
                  "a glimmering chest of belongings")
        left, right = gumps.extent(char_width=m["CHAR_WIDTH"])
        check("page %d: nothing off the left" % page, left >= 0, True)
        check("page %d: nothing off the right (%d vs %d)"
              % (page, right, m["GUMP_WIDTH"]),
              right <= m["GUMP_WIDTH"], True)

    # And the footer buttons keep their order and do not sit on each other.
    gumps = StubGumps()
    m["Gumps"] = gumps
    m["draw"](rows, stats, 0, "total", "a chest")
    placed = dict((c[5], c[1]) for c in gumps.sent[-1][1] if c[0] == "button")
    check("Recount is left of Close",
          placed[m["BTN_REFRESH"]] < placed[m["BTN_CLOSE"]], True)
    check("and they do not overlap",
          placed[m["BTN_CLOSE"]] - placed[m["BTN_REFRESH"]] >= 31, True)


def test_the_metal_and_the_wood_are_named(m):
    """Five rows all reading "ingots" was the report. A stack is called
    "<amount> ingots" and names no metal, so it comes from the tooltip's own
    material line or, failing that, the hue."""
    m["Items"] = StubItems()

    # 1. The tooltip says it. Confirmed shape: the material is on line 3.
    mythril = FakeItem(1, 0x1BF2, hue=0x0057, amount=293,
                       props=["293 ingots", "Weight: 12 Stones", "Mythril"])
    name, material, _lines = m["describe"](mythril)
    check("the stack is still called ingots", name, "ingots")
    check("and the metal is read off the tooltip", material, "Mythril")
    check("the row says both",
          m["label_for"](name, material, 0x0057), "Mythril ingots")

    # A property line is not a material, whichever way it is written.
    check("weight is not a material",
          m["material_from_tooltip"](["7 ingots", "Weight: 12 Stones"]), None)
    check("nor is anything with a number",
          m["material_from_tooltip"](["7 ingots", "Charges 3"]), None)
    check("nor a whole sentence",
          m["material_from_tooltip"](
              ["7 ingots", "an ancient and storied relic"]), None)
    # "Blessed" is one alphabetic word, exactly like "Mythril" - the shape
    # rules cannot tell them apart, so the list is what does.
    check("nor a flag that looks just like a metal",
          m["material_from_tooltip"](["7 ingots", "Blessed"]), None)
    check("nor the other common ones",
          m["material_from_tooltip"](["7 ingots", "Exceptional"]), None)
    check("but a real material still reads",
          m["material_from_tooltip"](["7 ingots", "Mythril"]), "Mythril")

    # A MATERIAL THE HUE TABLE DOES NOT KNOW. This is the case that proves
    # the tooltip is read at all: with a hue nothing recognises, the tooltip
    # line is the only thing that can name it.
    strange = FakeItem(9, 0x1BF2, hue=0x0456, amount=12,
                       props=["12 ingots", "Weight: 1 Stones", "Obsidian"])
    name, material, _lines = m["describe"](strange)
    check("an unknown hue is named by its tooltip", material, "Obsidian")
    check("and the row reads properly",
          m["label_for"](name, material, 0x0456), "Obsidian ingots")
    check("the hue table really does not know it",
          m["material_from_hue"](0x1BF2, 0x0456), None)

    # 2. Boards name their wood NOWHERE but the hue.
    oak = FakeItem(2, 0x1BD7, hue=0x07DA, amount=189690,
                   props=["189690 board"])
    name, material, _lines = m["describe"](oak)
    check("the board names no wood", name, "board")
    check("so the hue does", material, "Oak")
    check("the row says both", m["label_for"](name, material, 0x07DA),
          "Oak board")

    # Logs share the wood table.
    check("logs use the same woods",
          m["MATERIAL_HUES"].get(0x1BDD), m["WOOD_HUES"])

    # 3. Neither works: the hue goes on the line so the rows still differ.
    odd = FakeItem(3, 0x9999, hue=0x0451, amount=5, props=["a widget"])
    name, material, _lines = m["describe"](odd)
    check("nothing names it", material, None)
    check("so the hue is shown", m["label_for"](name, material, 0x0451),
          "a widget (hue 0x0451)")

    # Plain iron is the default and has no material line at all - it must
    # NOT pick up a hue suffix, because hue 0 is the absence of a hue.
    iron = FakeItem(4, 0x1BF2, hue=0x0000, amount=60000,
                    props=["60000 ingots", "Weight: 12 Stones"])
    name, material, _lines = m["describe"](iron)
    check("plain iron names nothing", material, None)
    check("and gets no suffix", m["label_for"](name, material, 0x0000),
          "ingots")

    # A hue table is scoped to its graphic: a robe dyed the same colour as
    # dull copper is not "Dull Copper".
    check("the table does not apply to other graphics",
          m["material_from_hue"](0x1F03, 0x0973), None)
    check("but it does to ingots",
          m["material_from_hue"](0x1BF2, 0x0973), "Dull Copper")

    # And a material already in the name is not said twice.
    check("no stutter", m["label_for"]("valorite ingots", "Valorite", 0x08AB),
          "valorite ingots")


def test_named_materials_reach_the_rows(m):
    """The whole point: the five "ingots" rows have to come out as five
    different lines you can read."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(10, 0x1BF2, hue=0x0057, amount=293,
                 props=["293 ingots", "Weight: 12 Stones", "Mythril"]),
        FakeItem(11, 0x1BF2, hue=0x08AB, amount=7,
                 props=["7 ingots", "Weight: 1 Stones", "Valorite"]),
        FakeItem(12, 0x1BF2, hue=0x0000, amount=60000,
                 props=["60000 ingots", "Weight: 12 Stones"]),
        FakeItem(13, 0x1BD7, hue=0x07DA, amount=1000, props=["1000 board"]),
    ]
    m["Items"] = StubItems([chest])
    names = sorted(r["name"] for r in m["count_container"](chest)[0].values())
    check("every line names its material",
          names, ["Mythril ingots", "Oak board", "Valorite ingots", "ingots"])



# --------------------------------------------------------------------------
# Taking things out
# --------------------------------------------------------------------------

def gem(serial, name, amount=1, item_id=0x0F13, hue=0):
    return FakeItem(serial, item_id, hue=hue, amount=amount,
                    props=["%d %s" % (amount, name)])


def _loot_world(m, extra=()):
    """A chest with gold, gems and junk in it, and a bag to put them in."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    bag = FakeItem(2, 0x0E76, container=True, props=["a bag"])
    chest.Contains = [
        gem(10, "fire ruby", 3, 0x3194),
        gem(11, "fire ruby", 2, 0x3194),      # a second stack of the same
        gem(12, "white pearl", 4, 0x3197),
        FakeItem(13, 0x0EED, amount=500, props=["500 gold"]),
        FakeItem(14, 0x0EED, amount=250, props=["250 gold"]),
        FakeItem(15, 0x1035, amount=1, props=["a ruby ring"]),
        FakeItem(16, 0x0F51, amount=1, props=["a dagger"]),
    ] + list(extra)
    items = StubItems([chest, bag])
    m["Items"] = items
    return chest, bag, items


def test_rows_remember_every_stack_behind_them(m):
    """A line is a sum over stacks that may sit in different bags. Taking the
    line means taking all of them, and a row that only knew its total could
    not say which."""
    chest, bag, items = _loot_world(m)
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    ruby = [r for r in rows if "fire ruby" in r["name"]][0]
    check("the two ruby stacks are one line", ruby["stacks"], 2)
    check("and the line totals them", ruby["total"], 5)
    check("and it knows both serials", sorted(ruby["serials"]), [10, 11])


def test_nothing_moves_until_a_bag_is_chosen(m):
    """The whole script was read-only before this. It stays read-only until
    the player says where things go."""
    chest, bag, items = _loot_world(m)
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    moved, _touched = m["take_rows"](rows, "Take all")
    check("nothing was dragged", items.moves, [])
    check("and it reports nothing moved", moved, 0)
    check("saying why",
          any("No bag chosen" in t for t in m["Misc"].messages), True)


def test_set_bag_takes_a_container_only(m):
    """Dropping a chest of loot onto a sword would scatter it on the floor."""
    chest, bag, items = _loot_world(m)

    m["Target"] = StubTarget(16)            # the dagger
    check("a dagger is refused", m["ask_for_bag"](), False)
    check("and the bag is still unset", m["BAG"]["serial"], 0)
    check("saying why",
          any("not a container" in t for t in m["Misc"].messages), True)

    m["Target"] = StubTarget(2)             # the bag
    check("a bag is accepted", m["ask_for_bag"](), True)
    check("and remembered", m["BAG"]["serial"], 2)


def test_taking_one_row_moves_every_stack_of_it(m):
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    ruby = [r for r in rows if "fire ruby" in r["name"]][0]

    moved, touched = m["take_rows"]([ruby], "fire ruby")
    check("both stacks went", moved, 2)
    check("one row was touched", touched, 1)
    check("into the bag we chose",
          sorted(set(dst for _s, dst, _a in items.moves)), [2])
    check("and the stacks that went are the row's",
          sorted(src for src, _d, _a in items.moves), [10, 11])
    check("the amount is explicit, never 0 or -1",
          sorted(a for _s, _d, a in items.moves), [2, 3])


def test_gems_takes_the_gems_and_leaves_the_jewellery(m):
    """THE WHOLE NAME IS MATCHED. A substring test would empty the player's
    jewellery into the bag - "ruby ring" contains "ruby"."""
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    wanted = m["gem_rows"](rows)
    names = sorted(r["name"] for r in wanted)
    check("the gems are found", names, ["fire ruby", "white pearl"])
    check("the ruby RING is not a gem",
          [r for r in wanted if "ring" in r["name"]], [])

    m["take_rows"](wanted, "Gems")
    check("only gem stacks moved",
          sorted(src for src, _d, _a in items.moves), [10, 11, 12])


def test_a_plural_gem_is_still_a_gem(m):
    chest, bag, items = _loot_world(m)
    check("rubies", m["is_gem"]({"name": "rubies"}), True)
    check("diamonds", m["is_gem"]({"name": "diamonds"}), True)
    check("white pearls", m["is_gem"]({"name": "white pearls"}), True)
    check("a hue suffix does not stop it",
          m["is_gem"]({"name": "fire ruby (hue 0x0026)"}), True)
    check("a dagger is not", m["is_gem"]({"name": "a dagger"}), False)
    check("nor is a ruby ring", m["is_gem"]({"name": "ruby ring"}), False)


def test_gold_is_double_clicked_not_dragged(m):
    """That is how gold is claimed on this shard, which is why this one needs
    no bag at all."""
    chest, bag, items = _loot_world(m)
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    items.opened = []

    clicked = m["claim_gold"](rows)
    check("both piles were claimed", clicked, 2)
    check("by double-clicking them", sorted(items.opened), [13, 14])
    check("and nothing was dragged", items.moves, [])
    check("no bag was needed", m["BAG"]["serial"], 0)


def test_take_all_moves_everything_it_can(m):
    """Everything it can DRAG. The two gold piles are not draggable here and
    are claimed instead - see the test below."""
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    moved, _touched = m["take_rows"](m["dragged_rows"](rows), "Take all")
    check("every draggable stack in the chest moved", moved, 5)
    check("all into the bag",
          sorted(set(d for _s, d, _a in items.moves)), [2])
    check("and neither gold pile was dragged",
          [s for s, _d, _a in items.moves if s in (13, 14)], [])


def test_a_pull_stops_before_it_drops_things_on_the_floor(m):
    """Dragging past the weight limit scatters loot, which during a treasure
    hunt means losing it to whatever is still attacking."""
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    class Heavy(object):
        Serial = 0x0001A2B3
        Weight = 495
        MaxWeight = 500
    m["Player"] = Heavy()

    moved, _touched = m["take_rows"](list(rows), "Take all")
    check("it refused to drag", moved, 0)
    check("nothing was moved", items.moves, [])
    check("and it says why",
          any("weight limit" in t for t in m["Misc"].messages), True)


def test_one_press_is_capped(m):
    """MAX_PULL is the only thing between Take all on a huge container and a
    run that cannot be stopped but by closing Razor."""
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    m["MAX_PULL"] = 3
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    moved, _touched = m["take_rows"](list(rows), "Take all")
    check("it stopped at the cap", moved, 3)
    check("and said so",
          any("MAX_PULL" in t for t in m["Misc"].messages), True)


def test_a_stack_that_vanished_is_skipped_not_failed(m):
    """The rows are a snapshot. Something else looting the same chest is a
    normal thing to happen, not an error."""
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    ruby = [r for r in rows if "fire ruby" in r["name"]][0]

    del items.world[10]                     # gone from the world
    moved, _touched = m["take_rows"]([ruby], "fire ruby")
    check("the one that is still there moved", moved, 1)
    check("and it was the survivor",
          [src for src, _d, _a in items.moves], [11])


def test_the_window_has_a_take_button_on_every_row(m):
    chest, bag, items = _loot_world(m)
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    drawn = [c for c in gumps.sent[-1][1] if c[0] == "button"]
    row_ids = sorted(c[5] for c in drawn if c[5] >= m["BTN_ROW_BASE"])
    shown = m["page_slice"](rows, 0)
    check("one per row on the page", len(row_ids), len(shown))
    check("numbered from the base, by position on the page", row_ids,
          [m["BTN_ROW_BASE"] + i for i in range(len(shown))])
    check("and they sit in the Take column",
          sorted(set(c[1] for c in drawn if c[5] >= m["BTN_ROW_BASE"])),
          [m["COL_TAKE"]])


def test_the_window_offers_the_loot_buttons(m):
    chest, bag, items = _loot_world(m)
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    ids = [c[5] for c in gumps.sent[-1][1] if c[0] == "button"]
    for name in ("BTN_SETBAG", "BTN_HAUL", "BTN_PULLALL"):
        check("%s is on the window" % name, m[name] in ids, True)
    texts = gumps.texts()
    for caption in ("Set bag", "Gold + supplies", "Take all"):
        check("%r is labelled" % caption, caption in texts, True)
    # THE FOUR THAT WERE MERGED AWAY ARE REALLY GONE.
    for caption in ("Gems", "Gold", "Reagents", "Scrolls"):
        check("%r is not drawn any more" % caption, caption in texts, False)


def test_the_title_says_where_things_are_going(m):
    """Every button moves things into it; which bag must never need looking
    for."""
    chest, bag, items = _loot_world(m)
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    m["draw"](rows, stats, 0, "total", "a chest")
    check("with no bag it says so",
          any("no bag yet" in str(t) for t in gumps.texts()), True)

    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    m["draw"](rows, stats, 0, "total", "a chest")
    check("with one it names it",
          any("a bag" in str(t) and "->" in str(t) for t in gumps.texts()),
          True)


def test_row_button_ids_do_not_collide_with_the_fixed_ones(m):
    """A row press is read as a row press by being >= BTN_ROW_BASE, so no
    fixed button may ever reach it."""
    # EVERY BUTTON, FOUND IN THE MODULE. A hand-written list here goes
    # stale the moment a button is added or removed - which is how four
    # removed buttons took twelve tests down with them.
    fixed = [m[n] for n in dir_names(m)
             if n.startswith("BTN_") and n != "BTN_ROW_BASE"]
    check("every fixed id is below the row base",
          [b for b in fixed if b >= m["BTN_ROW_BASE"]], [])
    check("and they are all different", len(set(fixed)), len(fixed))
    check("a page of rows cannot reach the next hundred",
          m["BTN_ROW_BASE"] + m["ROWS_PER_PAGE"] < m["BTN_ROW_BASE"] + 100,
          True)


def test_moving_can_be_switched_off_entirely(m):
    """Off, it is the read-only counter it was before 2026-11-25."""
    chest, bag, items = _loot_world(m)
    gumps = StubGumps()
    m["Gumps"] = gumps
    m["MOVE_ENABLED"] = False
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    ids = [c[5] for c in gumps.sent[-1][1] if c[0] == "button"]
    check("no row buttons",
          [b for b in ids if b >= m["BTN_ROW_BASE"]], [])
    check("no loot buttons",
          [b for b in ids if b in (m["BTN_SETBAG"], m["BTN_HAUL"],
                                   m["BTN_PULLALL"])], [])
    # ... and no heading over the column that is no longer there. A "Take"
    # header above an empty strip reads as a broken window.
    texts = [str(t) for t in gumps.texts()]
    check("no Take heading", "Take" in texts, False)
    check("nor any of the loot captions",
          [c for c in ("Set bag", "Gems", "Gold", "Take all")
           if c in texts], [])
    check("and the title does not offer a bag",
          [t for t in texts if "no bag yet" in t or " -> " in t], [])
    check("and it still refuses to move",
          m["take_rows"](list(rows), "Take all"), (0, 0))
    check("and to claim gold", m["claim_gold"](rows), 0)



def test_the_loop_reads_a_row_press_against_the_page_on_screen(m):
    """A SOURCE CHECK, not a run: load_script() strips main(), so the button
    loop is never executed here. Weaker than a real test and said so - but
    the alternative is no cover at all on the two things in that loop that
    would loot the wrong item.
    """
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = src[src.index("    while True:"):]

    # The row press is resolved from `page`, right there, not from whatever
    # `shown` happened to hold.
    at_rebuild = loop.find("shown = page_slice(rows, page)")
    at_index = loop.find("shown[index]")
    check("the page is re-sliced when the press is handled",
          at_rebuild >= 0, True)
    check("and before the row is taken off it",
          0 <= at_rebuild < at_index, True)

    # An index that is no longer on the page is refused, not clamped - the
    # list may have shrunk under it.
    check("an out-of-range row is refused",
          "0 <= index < len(shown)" in loop, True)

    # Everything that moves is followed by a recount.
    branch = loop[loop.index("if MOVE_ENABLED and loots:"):]
    branch = branch[:branch.index("# Anything else")]
    check("the chest is recounted after moving",
          "count_container(container)" in branch, True)
    check("and the rows rebuilt from it", "sort_rows(counted, how)" in branch,
          True)
    check("the page is kept in range afterwards",
          "page_count(rows) - 1" in branch, True)


def test_set_bag_does_not_recount_or_move(m):
    """Choosing a bag changes nothing in the chest, so it must not pay for a
    recount - and must not be swept into the looting branch."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = src[src.index("    while True:"):]
    setbag = loop[loop.index("if MOVE_ENABLED and button == BTN_SETBAG:"):]
    setbag = setbag[:setbag.index("loots =")]
    check("Set bag just asks", "ask_for_bag()" in setbag, True)
    check("and does not recount", "count_container" in setbag, False)
    check("and does not move anything", "take_rows" in setbag, False)
    check("BTN_SETBAG is not in the looting group",
          "BTN_SETBAG" in loop[loop.index("loots ="):
                               loop.index("loots =") + 160], False)



# --------------------------------------------------------------------------
# Remembering the bag
# --------------------------------------------------------------------------

def _bag_world(m, script_dir):
    """A chest, a bag, and somewhere to write the bag file."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    bag = FakeItem(2, 0x0E76, container=True, props=["a loot bag"])
    other = FakeItem(3, 0x0E76, container=True, props=["another bag"])
    sword = FakeItem(4, 0x0F51, props=["a dagger"])
    chest.Contains = [gem(10, "fire ruby", 3, 0x3194)]
    m["Items"] = StubItems([chest, bag, other, sword])
    m["Misc"] = StubMisc(script_dir)
    return chest, bag, other, sword


def test_the_bag_is_remembered_for_next_time(m):
    """"i would like it to remember the bag for the next time we run it"."""
    folder = tempfile.mkdtemp()
    try:
        chest, bag, other, sword = _bag_world(m, folder)
        m["Target"] = StubTarget(2)
        check("the bag is set", m["ask_for_bag"](), True)
        check("and written down", os.path.isfile(
            os.path.join(folder, m["BAG_FILE"])), True)

        # A FRESH RUN: a new module, the same folder and the same character.
        m2 = load_script(items=m["Items"], misc=StubMisc(folder))
        check("it starts with no bag", m2["BAG"]["serial"], 0)
        check("and picks the old one up", m2["load_bag"](), True)
        check("the same bag", m2["BAG"]["serial"], 2)
        check("named", m2["BAG"]["name"], "a loot bag")
        check("and it says so",
              any("as last time" in t for t in m2["Misc"].messages), True)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_setting_the_bag_again_changes_it(m):
    """"if we set the bag again it changes it if needed"."""
    folder = tempfile.mkdtemp()
    try:
        chest, bag, other, sword = _bag_world(m, folder)
        m["Target"] = StubTarget(2)
        m["ask_for_bag"]()
        m["Target"] = StubTarget(3)
        check("the second one takes", m["ask_for_bag"](), True)
        check("and it is the new bag", m["BAG"]["serial"], 3)

        m2 = load_script(items=m["Items"], misc=StubMisc(folder))
        m2["load_bag"]()
        check("the new one is what next run gets", m2["BAG"]["serial"], 3)

        # Re-targeting the SAME bag is not an error, and says it changed
        # nothing rather than claiming a change.
        m2["Target"] = StubTarget(3)
        m2["ask_for_bag"]()
        check("re-setting the same bag is fine", m2["BAG"]["serial"], 3)
        check("and it says it is unchanged",
              any("unchanged" in t for t in m2["Misc"].messages), True)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_a_remembered_bag_is_rechecked_before_it_is_used(m):
    """Serials are reused by the server. Dropping a chest of loot into
    whatever inherited the old one would be a bad way to find that out."""
    folder = tempfile.mkdtemp()
    try:
        chest, bag, other, sword = _bag_world(m, folder)
        m["Target"] = StubTarget(2)
        m["ask_for_bag"]()

        # Serial 2 now belongs to a dagger.
        world = StubItems([chest, FakeItem(2, 0x0F51, props=["a dagger"])])
        m2 = load_script(items=world, misc=StubMisc(folder))
        check("it is refused", m2["load_bag"](), False)
        check("and nothing is set", m2["BAG"]["serial"], 0)
        check("saying why", any("not a container" in t
                                for t in m2["Misc"].messages), True)

        # And a bag that is simply out of range.
        m3 = load_script(items=StubItems([chest]), misc=StubMisc(folder))
        check("an out-of-range bag is refused", m3["load_bag"](), False)
        check("and it says so", any("not in range" in t
                                    for t in m3["Misc"].messages), True)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_each_character_remembers_its_own_bag(m):
    """A bag serial means nothing on another character - theirs is a
    different bag, or nothing at all."""
    folder = tempfile.mkdtemp()
    try:
        chest, bag, other, sword = _bag_world(m, folder)
        m["Target"] = StubTarget(2)
        m["ask_for_bag"]()

        class Second(object):
            Serial = 0x00BBCCDD
            Weight = 100
            MaxWeight = 500

        m2 = load_script(items=m["Items"], misc=StubMisc(folder))
        m2["Player"] = Second()
        check("the other character inherits nothing", m2["load_bag"](), False)
        m2["Target"] = StubTarget(3)
        m2["ask_for_bag"]()
        check("and sets its own", m2["BAG"]["serial"], 3)

        # The FIRST character's line must have survived that write.
        m3 = load_script(items=m["Items"], misc=StubMisc(folder))
        check("the first character still has its bag", m3["load_bag"](), True)
        check("unchanged", m3["BAG"]["serial"], 2)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_no_script_directory_is_not_a_crash(m):
    """A client that will not say where the scripts are just means the bag is
    asked for every run."""
    chest, bag, other, sword = _bag_world(m, None)
    check("there is nowhere to write", m["bag_file_path"](), "")
    m["Target"] = StubTarget(2)
    check("setting the bag still works", m["ask_for_bag"](), True)
    check("and loading just finds nothing", m["load_bag"](), False)


def test_remembering_can_be_switched_off(m):
    folder = tempfile.mkdtemp()
    try:
        chest, bag, other, sword = _bag_world(m, folder)
        m["REMEMBER_BAG"] = False
        m["Target"] = StubTarget(2)
        m["ask_for_bag"]()
        check("nothing was written",
              os.path.isfile(os.path.join(folder, m["BAG_FILE"])), False)
        check("and nothing is loaded", m["load_bag"](), False)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# --------------------------------------------------------------------------
# Reagents
# --------------------------------------------------------------------------

SCREENSHOT_REAGENTS = [
    "pig iron", "sulfurous ash", "grave dust", "batwing", "nox crystal",
    "mandrake root", "spiders' silk", "blood moss", "ginseng", "nightshade",
    "garlic", "daemon blood", "black pearl",
]


def test_every_reagent_in_the_screenshot_is_taken(m):
    """All thirteen the owner showed: eight magery, five necromancy."""
    for name in SCREENSHOT_REAGENTS:
        check("%r is a reagent" % name, m["is_reagent"]({"name": name}), True)


def test_reagent_spelling_variants_still_match(m):
    """"spiders' silk" is written at least three ways depending on who is
    spelling it, and bloodmoss is one word about half the time."""
    for name in ("spiders silk", "spider's silk", "spiders\u2019 silk",
                 "bloodmoss", "bat wing", "demon blood", "mandrake",
                 "sulphurous ash"):
        check("%r matches" % name, m["is_reagent"]({"name": name}), True)
    check("a plural is still one",
          m["is_reagent"]({"name": "black pearls"}), True)
    check("and a hue suffix does not stop it",
          m["is_reagent"]({"name": "nightshade (hue 0x0026)"}), True)


def test_a_reagent_name_inside_a_longer_one_is_not_a_reagent(m):
    """THE WHOLE NAME IS MATCHED. A substring test would take the box too."""
    for name in ("mandrake root box", "a bag of garlic", "ginseng tea",
                 "nightshade potion", "pig iron ingot"):
        check("%r is not a reagent" % name, m["is_reagent"]({"name": name}),
              False)


def test_reagents_and_gems_do_not_take_each_other(m):
    check("a gem is not a reagent",
          m["is_reagent"]({"name": "fire ruby"}), False)
    check("a reagent is not a gem",
          m["is_gem"]({"name": "nightshade"}), False)


def test_the_reagents_button_takes_only_reagents(m):
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    bag = FakeItem(2, 0x0E76, container=True, props=["a bag"])
    chest.Contains = [
        FakeItem(10, 0x0F7A, amount=20, props=["20 black pearl"]),
        FakeItem(11, 0x0F88, amount=15, props=["15 nightshade"]),
        FakeItem(12, 0x0F8D, amount=12, props=["12 spiders' silk"]),
        FakeItem(13, 0x0F8F, amount=9, props=["9 pig iron"]),
        gem(14, "fire ruby", 3, 0x3194),
        FakeItem(15, 0x0F51, props=["a dagger"]),
    ]
    items = StubItems([chest, bag])
    m["Items"] = items
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    wanted = m["reagent_rows"](rows)
    check("the four reagents are found", len(wanted), 4)
    m["take_rows"](wanted, "Reagents")
    check("and only they moved",
          sorted(src for src, _d, _a in items.moves), [10, 11, 12, 13])


def test_the_window_offers_the_one_supply_button(m):
    """REPORTED: "can we merge the Gems, Reagents Gold And Scrolls into a
    single button ... i feel i am just going to always grab those items." """
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [FakeItem(10, 0x0F7A, amount=20,
                               props=["20 black pearl"])]
    m["Items"] = StubItems([chest])
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    ids = [c[5] for c in gumps.sent[-1][1] if c[0] == "button"]
    check("the button is there", m["BTN_HAUL"] in ids, True)
    check("and labelled", "Gold + supplies" in gumps.texts(), True)
    check("its id does not clash with a row",
          m["BTN_HAUL"] < m["BTN_ROW_BASE"], True)
    check("nor with any other fixed button",
          [n for n in dir_names(m)
           if n.startswith("BTN_") and n not in ("BTN_HAUL", "BTN_ROW_BASE")
           and m[n] == m["BTN_HAUL"]], [])
    # THE RETIRED IDS ARE NOT REUSED. A window left open from an older run
    # still sends the id it was drawn with, and 7, 8, 10 and 13 must now do
    # nothing rather than something else.
    check("the merged button does not take a retired id",
          m["BTN_HAUL"] in (7, 8, 10, 13), False)
    for gone in ("BTN_GEMS", "BTN_GOLD", "BTN_REAGENTS", "BTN_SCROLLS"):
        check("%s is gone from the script" % gone, gone in dir_names(m),
              False)


def test_the_loop_handles_the_one_supply_button(m):
    """A SOURCE CHECK - load_script() strips main(), so the loop is not run
    here. Without it a button can be drawn and do nothing at all, which is
    exactly what Final trash run did until it was caught in game."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = seg(src, "    while True:")
    check("it counts as a looting press",
          "BTN_HAUL" in seg(loop, "loots = (button in (",
                            "or button >= BTN_ROW_BASE"), True)
    branch = branch_of(loop, "if button == BTN_HAUL:", 12)
    check("and has a branch of its own", branch != "", True)
    check("that claims the gold", "claim_gold_first(rows)" in branch, True)
    check("and drags the rest", "haul_rows(rows)" in branch, True)
    check("into the loot bag, with no bin named",
          'take_rows(wanted, "Gold + supplies")' in branch, True)
    check("no bin is named on this press", "into=TRASH" in branch, False)
    # GOLD BEFORE THE DRAGS, always: claiming weighs nothing and a pack at
    # its limit stops every drag below it.
    check("the gold is claimed before anything is dragged",
          0 <= where(branch, "claim_gold_first")
          < where(branch, "take_rows(", -2), True)
    # AND THE FOUR OLD BRANCHES ARE GONE.
    for gone in ("BTN_GEMS", "BTN_GOLD", "BTN_REAGENTS", "BTN_SCROLLS"):
        check("no branch is left for %s" % gone, gone in loop, False)


def test_everything_drawn_stays_inside_the_window_top_to_bottom(m):
    """THE BOTTOM EDGE, which nothing used to watch.

    The height was 92 + rows + 56 (+26 with looting on) - numbers written
    when the footer was shorter. The looting row sat at +70 and the sort line
    at +44, so both were drawn below the panel: on screen the buttons hung
    off the bottom of the window. The height is worked out from footer_top()
    and FOOTER_PITCH now, and this is what says so.
    """
    rows = [{"name": "a reasonably long item name here", "total": 1234567,
             "stacks": 14, "item_id": 0x1BF2, "hue": 0x08AB}
            for _ in range(m["ROWS_PER_PAGE"])]
    stats = {"items": 2386128, "stacks": 82, "bags": 3, "unread": 0}

    for how_many in (0, 1, m["ROWS_PER_PAGE"]):
        for moving in (True, False):
            m["MOVE_ENABLED"] = moving
            gumps = StubGumps()
            m["Gumps"] = gumps
            m["draw"](rows[:how_many] * 3, stats, 0, "total", "a chest")
            top, bottom, panel = gumps.vextent()
            where = "%d row(s), moving %s" % (how_many, moving)
            check("%s: nothing above the top" % where, top >= 0, True)
            check("%s: nothing below the panel (%d vs %d)"
                  % (where, bottom, panel), bottom <= panel, True)
    m["MOVE_ENABLED"] = True

    # And on the later pages, where the last page holds fewer rows.
    for page in (0, 1, 2):
        gumps = StubGumps()
        m["Gumps"] = gumps
        m["draw"](rows * 2 + rows[:3], stats, page, "name", "a chest")
        _top, bottom, panel = gumps.vextent()
        check("page %d: nothing below the panel (%d vs %d)"
              % (page, bottom, panel), bottom <= panel, True)

    # A SEVENTH BUTTON must cost a line of window, not hang off the bottom
    # of it. This is the whole point of working the height out from the
    # packing rather than from a constant.
    m["LOOT_BUTTONS"] = tuple(m["LOOT_BUTTONS"]) + (
        (90, "Something else"), (91, "And another"), (92, "One more"))
    gumps = StubGumps()
    m["Gumps"] = gumps
    m["draw"](rows, stats, 0, "total", "a chest")
    _top, bottom, panel = gumps.vextent()
    check("three more buttons: still inside the panel (%d vs %d)"
          % (bottom, panel), bottom <= panel, True)
    check("and the window grew to hold them",
          panel > m["window_height"](m["ROWS_PER_PAGE"]) - 26, True)


def test_the_looting_row_wraps_instead_of_running_off_the_edge(m):
    """Five buttons fitted across a 600-wide window. The sixth did not, and
    drawn on the same line it was off the right-hand edge.

    THE WRAP IS TESTED AT A WIDTH THAT FORCES IT, not at whatever the window
    currently is. The row fitted on one line again the moment the Keep
    column widened the window to 760, and a check that only watched the real
    set would have quietly stopped testing the wrap at all.
    """
    narrow = m["pack_buttons"](m["LOOT_BUTTONS"], left=20, right=320)
    check("a window too narrow for them wraps", len(narrow) > 1, True)
    check("and still places every one of them exactly once",
          sorted(bid for line in narrow for _x, bid, _cap in line),
          sorted(bid for bid, _cap in m["LOOT_BUTTONS"]))
    for number, line in enumerate(narrow):
        last_x, _bid, caption = line[-1]
        check("narrow line %d ends inside its margin" % number,
              last_x + m["button_width"](caption) <= 320 or len(line) == 1,
              True)

    lines = m["pack_buttons"](m["LOOT_BUTTONS"])
    margin = m["GUMP_WIDTH"] - m["COL_ICON"]
    for number, line in enumerate(lines):
        last_x, _bid, caption = line[-1]
        right = last_x + m["button_width"](caption)
        check("line %d ends inside the margin (%d vs %d)"
              % (number, right, margin), right <= margin, True)
        check("line %d starts at the margin" % number, line[0][0],
              m["COL_ICON"])
    drawn = [bid for line in lines for _x, bid, _cap in line]
    check("every button is placed exactly once", sorted(drawn),
          sorted(bid for bid, _cap in m["LOOT_BUTTONS"]))

    # One that is wider than the window at all cannot be wrapped anywhere -
    # it must still be placed, not dropped on the floor.
    only = m["pack_buttons"](((1, "x" * 200),))
    check("a button too wide for the window is still drawn once",
          [bid for line in only for _x, bid, _c in line], [1])


def test_the_window_offers_the_no_scrolls_button(m):
    chest, bag, items = _loot_world(m)
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    ids = [c[5] for c in gumps.sent[-1][1] if c[0] == "button"]
    check("it is on the window", m["BTN_NOSCROLLS"] in ids, True)
    check("and labelled", "All but scrolls" in
          [str(t) for t in gumps.texts()], True)
    check("its id is below the row base",
          m["BTN_NOSCROLLS"] < m["BTN_ROW_BASE"], True)
    check("and collides with no other fixed button",
          [n for n in dir_names(m)
           if n.startswith("BTN_") and n != "BTN_NOSCROLLS"
           and n != "BTN_ROW_BASE" and m[n] == m["BTN_NOSCROLLS"]], [])


def test_a_spell_scroll_is_told_from_a_scroll_case(m):
    """THE SECOND NET - the name test, for rows with no graphic to go on.
    Matched on the LAST WORD, not as a substring: a scroll case is a
    container, and leaving it behind leaves everything inside it too."""
    def scroll(name):
        return m["is_scroll"]({"name": name})

    for name in ("magic arrow scroll", "Recall Scroll", "greater heal scroll",
                 "scroll of recall", "wither scroll", "scrolls",
                 "20 mana drain scrolls"):
        check("%r is a scroll" % name, scroll(name), True)
    for name in ("a scroll case", "scroll case", "a spellbook", "fire ruby",
                 "mandrake root", "a dagger", "", "blank scroll",
                 "blank scrolls"):
        check("%r is not a scroll" % name, scroll(name), False)


def test_gold_is_told_by_its_graphic_not_its_name(m):
    """"500 gold", "gold coins" and a pile the server never named are all
    0x0EED, and nothing else is."""
    check("a gold pile", m["is_gold"]({"item_id": m["GOLD_ID"]}), True)
    check("whatever it is called",
          m["is_gold"]({"item_id": m["GOLD_ID"], "name": "a pile of coins"}),
          True)
    check("a gold ring is not gold",
          m["is_gold"]({"item_id": 0x1F09, "name": "a gold ring"}), False)
    check("and a row with nothing to go on is not",
          m["is_gold"]({"name": "gold"}), False)


def test_no_scrolls_leaves_the_scrolls_and_the_gold(m):
    """Gold is left out on purpose - it is claimed by double-click, so a drag
    for it would do nothing while the pile sat there."""
    chest, bag, items = _loot_world(m, extra=[
        FakeItem(20, 0x1F4C, amount=4, props=["4 magic arrow scroll"]),
        FakeItem(21, 0x1F2D, amount=1, props=["a scroll of recall"]),
        FakeItem(22, 0x0F86, amount=7, props=["7 mandrake root"]),
    ])
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    names = sorted(r["name"] for r in m["loot_rows"](rows))
    check("the scrolls stay", [n for n in names if "scroll" in n], [])
    check("the gold stays", [n for n in names if "gold" in n], [])
    check("the gems go", "fire ruby" in names, True)
    check("the reagents go", "mandrake root" in names, True)
    check("and so does the rest of it",
          sorted(n for n in names if n in ("a dagger", "a ruby ring")),
          ["a dagger", "a ruby ring"])


def test_no_scrolls_moves_what_it_keeps(m):
    chest, bag, items = _loot_world(m, extra=[
        FakeItem(20, 0x1F4C, amount=4, props=["4 magic arrow scroll"]),
    ])
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    moved, touched = m["take_rows"](m["loot_rows"](rows),
                                    "All but scrolls")

    went = sorted(s for s, _dest, _amount in items.moves)
    check("the scroll was not dragged", 20 in went, False)
    check("nor the gold piles", [s for s in went if s in (13, 14)], [])
    check("both ruby stacks were", [s for s in went if s in (10, 11)],
          [10, 11])
    # Two ruby stacks, one of pearls, the ring and the dagger: five
    # stacks across four rows, with the gold and the scroll left behind.
    check("and it reports what it did", (moved, touched), (5, 4))


def test_the_loop_handles_the_no_scrolls_button(m):
    """A SOURCE CHECK - load_script() strips main(), so the loop is not run
    here. Without it the button can be drawn and do nothing at all."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = src[src.index("    while True:"):]
    group = loop[loop.index("loots ="):loop.index("loots =") + 200]
    check("it counts as a looting press", "BTN_NOSCROLLS" in group, True)
    check("and has a branch of its own",
          "elif button == BTN_NOSCROLLS:" in loop, True)
    branch = branch_of(loop, "elif button == BTN_NOSCROLLS:", 12)
    check("that claims the gold", "claim_gold_first(rows)" in branch, True)
    check("and takes the rest", "loot_rows(rows)" in branch, True)
    check("and says what it is leaving behind",
          "scroll_rows(rows)" in branch and "id_report(left)" in branch,
          True)
    check("gold first, before the pack fills up",
          0 <= branch.find("claim_gold_first(rows)")
          < branch.find("loot_rows(rows)"), True)


# ---------------------------------------------------------------------------
# A spell scroll is told by its graphic
# ---------------------------------------------------------------------------

# WHAT THE SHARD ACTUALLY HANDED OVER, read off the item inspector: the name
# the server gives a spell scroll is the SPELL, with no "scroll" in it at all.
SHARD_SCROLLS = (
    ("Gate Travel", 0x1F60),
    ("Poison Field", 0x1F53),
    ("Telekinesis", 0x1F41),
    ("Summon Creature", 0x1F54),
)


def test_the_scrolls_the_shard_hands_over_are_told_by_their_graphic(m):
    """REPORTED: "when i click no scrolls, it appears to grab everything from
    the chest, including scrolls."

    And it did. The name test looked for the word "scroll" and not one of
    these four has it, so is_scroll() said no to every one and the button
    dragged the lot. All four sit in the 64-spell magery block.
    """
    for name, item_id in SHARD_SCROLLS:
        check("%s 0x%04X is a scroll by its graphic" % (name, item_id),
              m["is_scroll"]({"name": name, "item_id": item_id}), True)
        check("and its name alone would still have missed it",
              m["is_scroll"]({"name": name}), False)


def test_the_magery_block_is_the_whole_sixty_four_and_no_more(m):
    """Clumsy through Summon Water Elemental. One graphic either side of it
    is not a scroll - the range is a claim about where the block ENDS."""
    first, last = 0x1F2D, 0x1F6C
    check("the block is 64 spells long", last - first + 1, 64)
    check("Clumsy is in", m["is_scroll"]({"item_id": first}), True)
    check("Summon Water Elemental is in",
          m["is_scroll"]({"item_id": last}), True)
    check("the graphic before it is not",
          m["is_scroll"]({"item_id": first - 1}), False)
    check("nor the one after",
          m["is_scroll"]({"item_id": last + 1}), False)
    check("and every one of the four seen in game falls inside it",
          [n for n, i in SHARD_SCROLLS if not first <= i <= last], [])


def test_the_keep_list_beats_the_graphic(m):
    """SCROLL_KEEP is the override for BOTH tests. A blank scroll carrying a
    spell-scroll graphic is still inscription stock worth carrying out, and
    this is also where a power scroll's name goes."""
    row = {"name": "blank scroll", "item_id": 0x1F41}
    check("the graphic says scroll", m["scroll_graphic"](row), True)
    check("the keep list says take it", m["is_scroll"](row), False)


def test_a_row_with_no_graphic_falls_back_to_the_name(m):
    """scroll_graphic() has nothing to go on at 0, and must not guess - the
    name test is what is left."""
    check("no graphic, no claim", m["scroll_graphic"]({"name": "recall"}),
          False)
    check("a junk graphic is not a claim either",
          m["scroll_graphic"]({"item_id": "not a number"}), False)
    check("but the name still carries it",
          m["is_scroll"]({"name": "a scroll of recall"}), True)


def test_a_graphic_pasted_into_scroll_ids_is_honoured(m):
    """THE SETUP PATH: a press names what it left with the graphic beside it,
    and that graphic goes straight into SCROLL_IDS."""
    odd = {"name": "Arcane Circle", "item_id": 0x2D51}
    check("unknown to begin with", m["is_scroll"](odd), False)
    was = m["SCROLL_IDS"]
    try:
        m["SCROLL_IDS"] = frozenset([0x2D51])
        check("and known once pasted in", m["is_scroll"](odd), True)
    finally:
        m["SCROLL_IDS"] = was


def test_the_press_names_what_it_is_leaving_with_the_graphics(m):
    """Both ways of getting it wrong show up in that one line: a scroll
    missing from it was dragged out, and anything in it that is not a scroll
    was left behind."""
    rows = [{"name": n, "item_id": i} for n, i in SHARD_SCROLLS]
    said = m["id_report"](rows)
    check("it names them", "Gate Travel 0x1F60" in said, True)
    check("with the graphic in the form the config takes",
          "Telekinesis 0x1F41" in said, True)
    check("all four of them", said.count(", "), 3)

    check("and it stops counting at the cap",
          m["id_report"](rows, cap=2),
          "Gate Travel 0x1F60, Poison Field 0x1F53, and 2 more")
    check("a nameless row still reports its graphic",
          m["id_report"]([{"item_id": 0x1F41}]), "(unnamed) 0x1F41")


def test_all_but_scrolls_leaves_a_scroll_named_for_its_spell(m):
    """END TO END, through the rows the window actually builds: the chest
    from the report, with a Gate Travel in it."""
    chest, bag, items = _loot_world(m, extra=[
        FakeItem(23, 0x1F60, amount=2, props=["2 Gate Travel"]),
        FakeItem(24, 0x1F53, amount=1, props=["Poison Field"]),
        FakeItem(25, 0x0F86, amount=7, props=["7 mandrake root"]),
    ])
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    taken = sorted((r["name"] or "").lower() for r in m["loot_rows"](rows))
    check("the gate travel stays", "gate travel" in taken, False)
    check("the poison field stays", "poison field" in taken, False)
    check("the reagents go", "mandrake root" in taken, True)
    check("the gems go", "fire ruby" in taken, True)

    left = sorted((r["name"] or "").lower() for r in m["scroll_rows"](rows))
    check("and both are named as left behind", left,
          ["gate travel", "poison field"])


# ---------------------------------------------------------------------------
# Gold is claimed, never dragged - by every button that touches it
# ---------------------------------------------------------------------------

def test_take_all_claims_the_gold_instead_of_dragging_it(m):
    """REPORTED: "when we use take all, it cannot take the gold as it\'s too
    heavy for bags normally."

    It is. The drag this used to spend on each pile moved nothing at all,
    counted as a row handled, and left the gold in the chest.
    """
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    items.opened = []

    check("both piles were claimed", m["claim_gold_first"](rows), 2)
    check("by double-clicking them", sorted(items.opened), [13, 14])
    check("and the gold is not in what gets dragged",
          [r for r in m["dragged_rows"](rows) if m["is_gold"](r)], [])
    check("while everything else still is",
          len(m["dragged_rows"](rows)), len(rows) - 1)


def test_claiming_first_says_nothing_when_there_is_no_gold(m):
    """The Gold button says "No gold in it." on an empty chest, which is the
    right answer to a press. It is noise in the middle of Take all."""
    chest, bag, items = _loot_world(m)
    counted, _stats = m["count_container"](chest)
    rows = [r for r in m["sort_rows"](counted) if not m["is_gold"](r)]
    items.opened = []
    m["Misc"].messages = []

    check("nothing claimed", m["claim_gold_first"](rows), 0)
    check("nothing double-clicked", items.opened, [])
    check("and it said nothing at all",
          [t for t in m["Misc"].messages if "gold" in t.lower()], [])


def test_a_gold_rows_own_take_button_claims_it(m):
    """THE SAME FAULT, one row at a time: the Take on a gold row dragged a
    pile that cannot be dragged."""
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    gold = [r for r in rows if m["is_gold"](r)][0]
    items.opened = []

    check("the row is gold", m["is_gold"](gold), True)
    check("and claiming it clicks both piles", m["claim_gold"]([gold]), 2)
    check("with nothing dragged", items.moves, [])


def test_the_loop_claims_the_gold_on_take_all_and_on_a_gold_row(m):
    """A SOURCE CHECK - load_script() strips main(), so the loop is not run
    here. Both branches are one line each and both were wrong."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = src[src.index("    while True:"):]

    branch = loop[loop.index("elif button == BTN_PULLALL:"):]
    branch = branch[:branch.index("# A ROW BUTTON")]
    check("take all claims the gold", "claim_gold_first(rows)" in branch, True)
    check("and drags only what can be dragged",
          'take_rows(wanted, "Take all")' in branch
          and "wanted = dragged_rows(rows)" in branch, True)
    check("claiming comes first",
          0 <= branch.find("claim_gold_first(rows)")
          < branch.find("dragged_rows(rows)"), True)
    check("and the old whole-list drag is gone",
          'take_rows(list(rows), "Take all")' in loop, False)

    row_branch = loop[loop.index("# A ROW BUTTON"):]
    row_branch = row_branch[:row_branch.index("# ALWAYS RECOUNT")]
    check("a gold row is claimed, not dragged",
          "claim_gold([row])" in row_branch, True)
    check("and anything else is dragged",
          'take_rows([row], row["name"])' in row_branch, True)


# ---------------------------------------------------------------------------
# The keep grades: green for a keeper, red for the rest
# ---------------------------------------------------------------------------

def ser(item, otherwise=None):
    """An item's serial, or `otherwise` when there is no item.

    next_corpse() hands back None on an empty floor, and `found.Serial` on
    that None reports "raised AttributeError" rather than the check that
    was actually meant to fail.
    """
    return getattr(item, "Serial", otherwise)


def first_of(seq, otherwise=None):
    """The first of a sequence, or `otherwise` when it is empty.

    seq[0] on an empty list reports "raised IndexError" instead of naming
    the check that was meant to fail.
    """
    seq = list(seq or [])
    return seq[0] if seq else otherwise


def branch_of(text, marker, indent=8):
    """One branch of the button loop: from `marker` to the NEXT branch at
    the same indentation.

    NEVER TO A NAMED NEXT BRANCH. Ending a slice at some other button's name
    means the slice grows the day a branch is inserted between the two - and
    a slice that grows keeps passing on code it was never meant to see. That
    is exactly how "switching mode recounts" came to be satisfied by the
    recount in the corpse branch underneath it.
    """
    pad = " " * int(indent)
    out = seg(text, marker)
    if not out:
        return ""
    rest = out[len(marker):]
    at = -1
    for lead in ("if ", "elif ", "else:"):
        found = rest.find("\n" + pad + lead)
        if found >= 0 and (at < 0 or found < at):
            at = found
    return out if at < 0 else out[:len(marker) + at]


def seg(text, start, end=None, otherwise=""):
    """The slice of `text` from `start` up to `end`, or `otherwise`.

    A MISSING MARKER IS A VERDICT, NOT AN EXCEPTION. text.index() raises
    ValueError the moment a mutation deletes the line it looks for, and the
    run then blames the test rather than naming the fault.
    """
    at = text.find(start)
    if at < 0:
        return otherwise
    out = text[at:]
    if end is None:
        return out
    to = out.find(end)
    return out if to < 0 else out[:to]


def where(text, needle, otherwise=-1):
    """text.find(), so an ordering check reads as a verdict and not a raise."""
    at = text.find(needle)
    return otherwise if at < 0 else at


def only_call(calls, part, otherwise=None):
    """One part of the ONE recorded gump call expected here, or `otherwise`.

    Same reason as only(): a mutation that stops the call being made leaves
    this empty, and calls[0] would report "raised IndexError" rather than the
    check that actually failed.
    """
    return calls[0][part] if len(calls) == 1 else otherwise


def only(lines, field, otherwise=None):
    """The field off the ONE line expected here, or `otherwise`.

    INDEXED THROUGH A SENTINEL ON PURPOSE. lines[0] under a mutation that
    folds two rows into none raises IndexError, and the run then reports
    "raised IndexError" instead of naming the fault that caused it.
    """
    return lines[0].get(field) if len(lines) == 1 else otherwise


def _graded(serial, item_id, grade, name, hue=0, amount=1):
    """One item whose tooltip carries a grade line."""
    props = ["%s" % name, "Weight: 2 Stones"]
    if grade:
        props.append(grade)
    return FakeItem(serial, item_id, hue=hue, amount=amount, props=props)


def test_every_grade_asked_for_is_found(m):
    """REPORTED: "i want to be able to keep things that are Blessed, Relic of
    any type, Epic of any type, And Legendary Artifact.\""""
    for grade in ("Blessed", "Relic", "Epic", "Artifact",
                  "Legendary Artifact", "Major Artifact", "Minor Artifact"):
        check("%r is a grade" % grade,
              m["grade_of"](["a kryss", grade]), grade)
    check("and case does not matter",
          m["grade_of"](["a kryss", "blessed"]), "Blessed")
    check("wherever on the tooltip it sits",
          m["grade_of"](["a kryss", "Weight: 2", "Hit Fireball 40%",
                         "Relic"]), "Relic")
    check("including inside a longer line",
          m["grade_of"](["an ancient and storied relic"]), "Relic")


def test_the_longest_grade_wins(m):
    """A legendary artifact reports BOTH words on its tooltip. Tried the
    other way round, every legendary in the chest would read "Artifact" and
    the column would be a lie."""
    check("legendary beats artifact",
          m["grade_of"](["a kryss", "Legendary Artifact"]),
          "Legendary Artifact")
    check("and the order in the config is what does it",
          list(m["KEEP_GRADES"]).index("Legendary Artifact")
          < list(m["KEEP_GRADES"]).index("Artifact"), True)
    check("epic artifact likewise",
          m["grade_of"](["a kryss", "Epic Artifact"]), "Epic Artifact")


def test_a_grade_is_matched_as_a_whole_word(m):
    """A substring test would make an epicurean feast worth keeping."""
    check("nothing in a plain item", m["grade_of"](["a dagger"]), "")
    check("nor in a word that merely contains one",
          m["grade_of"](["an epicurean feast"]), "")
    check("nor in a blessedly long word",
          m["grade_of"](["blessedness"]), "")
    check("an empty tooltip is not a grade", m["grade_of"]([]), "")
    check("nor a tooltip of nothing", m["grade_of"]([None, ""]), "")


def test_a_grade_cannot_be_split_across_two_lines(m):
    """The lines are joined with a separator, not run together - otherwise
    a tooltip ending "...Legendary" above a line starting "Artifact..." would
    assemble a grade that is on neither line."""
    check("two halves on two lines are not one grade",
          m["grade_of"](["Hit Legendary", "Artifact Slayer"]),
          "Legendary")


def test_a_grade_is_not_mistaken_for_a_material(m):
    """"Relic" is one alphabetic word, which is exactly the shape
    material_from_tooltip() looks for. Without the grades in NOT_MATERIALS a
    relic kryss would read "Relic a kryss" and carry it in two places."""
    for grade in m["KEEP_GRADES"]:
        check("%r is not a metal" % grade,
              m["material_from_tooltip"](["a kryss", grade]), None)
    check("but a real material still reads",
          m["material_from_tooltip"](["7 ingots", "Mythril"]), "Mythril")


def test_a_relic_does_not_fold_into_the_plain_item_beside_it(m):
    """THE ONE THING THIS WINDOW MUST NOT DO. The two share graphic AND hue,
    so on those alone they are one line - and the relic disappears behind
    whichever of them was read first."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        _graded(30, 0x1401, "", "a kryss"),
        _graded(31, 0x1401, "Relic", "a kryss"),
        _graded(32, 0x1401, "", "a kryss"),
    ]
    m["Items"] = StubItems([chest])
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    # THROUGH A SENTINEL, not [0]: a mutation that folds the two lines back
    # together empties one of these lists, and indexing it raises - which
    # reports "IndexError" where the verdict should name what actually went
    # wrong.
    check("two lines, not one", len(rows), 2)
    graded = [r for r in rows if r["grade"]]
    plain = [r for r in rows if not r["grade"]]
    check("one of them is the relic", len(graded), 1)
    check("and it is a line of its own", only(graded, "total"), 1)
    check("the other two stayed together", only(plain, "total"), 2)
    check("every stack is still counted once", stats["stacks"], 3)
    check("and the relic can be taken on its own",
          only(graded, "serials"), [31])


def test_the_row_colours_say_keep_or_bin(m):
    prize = {"grade": "Relic", "name": "a kryss"}
    keeper = {"grade": "Blessed", "name": "a sash"}
    note = {"grade": "Minor Magic Item", "name": "a cap"}
    trash = {"grade": "", "name": "a dagger"}

    check("a prize is a prize", m["is_prize"](prize), True)
    check("a prize is a keeper too", m["is_keeper"](prize), True)
    check("a keeper is a keeper", m["is_keeper"](keeper), True)
    check("but not a prize", m["is_prize"](keeper), False)
    # THE WHOLE POINT OF THE THIRD BAND. A Minor Magic Item carries a grade
    # so the column can name it, and is still exactly what the bin is for.
    check("a note carries a grade", bool(note["grade"]), True)
    check("and is still not worth keeping", m["is_keeper"](note), False)
    check("nor a prize", m["is_prize"](note), False)
    check("and a plain item is not a keeper", m["is_keeper"](trash), False)

    check("the prize colour for the prize", m["row_hue"](prize),
          m["HUE_PRIZE"])
    check("green for the keeper", m["row_hue"](keeper), m["HUE_KEEP"])
    check("red for the note", m["row_hue"](note), m["HUE_TRASH"])
    check("red for the rest", m["row_hue"](trash), m["HUE_TRASH"])
    check("and all three colours are different",
          len(set([m["HUE_PRIZE"], m["HUE_KEEP"], m["HUE_TRASH"]])), 3)

    was = m["COLOUR_BY_GRADE"]
    try:
        m["COLOUR_BY_GRADE"] = False
        check("switched off, all of them go back to the old single hue",
              (m["row_hue"](prize), m["row_hue"](keeper),
               m["row_hue"](trash)),
              (m["HUE_ROW"], m["HUE_ROW"], m["HUE_ROW"]))
    finally:
        m["COLOUR_BY_GRADE"] = was


def test_the_window_draws_the_grade_and_colours_the_line(m):
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        _graded(30, 0x1401, "Legendary Artifact", "a kryss"),
        _graded(31, 0x0F51, "", "a dagger"),
        _graded(32, 0x1035, "Blessed", "a ruby ring"),
    ]
    m["Items"] = StubItems([chest])
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted, "name")
    m["draw"](rows, stats, 0, "name", "a chest")

    check("the column has a header",
          [c for c in gumps.labels() if c[4] == "Keep"
           and c[1] == m["COL_GRADE"]] != [], True)

    drawn = {}
    for call in gumps.rows():
        drawn[call[6]] = call[5]          # name -> hue
    check("the legendary line is the prize colour",
          drawn.get("a kryss"), m["HUE_PRIZE"])
    check("the blessed line is green",
          drawn.get("a ruby ring"), m["HUE_KEEP"])
    check("the plain dagger is red", drawn.get("a dagger"), m["HUE_TRASH"])

    # FROM ROW_TOP DOWN. The prize banner is a cropped label in the same
    # column, up in the header, and counting it here would read as a grade.
    grades = [(c[5], c[6]) for c in gumps.labels()
              if c[0] == "cropped" and c[1] == m["COL_GRADE"]
              and c[2] >= m["ROW_TOP"]]
    # SORTED ON THE TEXT, not on the tuple. Sorting the pairs orders them
    # by hue NUMBER, which made this pass or fail on whether HUE_PRIZE
    # happened to be below HUE_KEEP - nothing this test is about.
    check("the grades are written out, each in its own band's colour",
          sorted(grades, key=lambda pair: pair[1]),
          [(m["HUE_KEEP"], "Blessed"),
           (m["HUE_PRIZE"], "Legendary Artifact")])
    check("and nothing is written for the plain one", len(grades), 2)


def test_the_keep_column_has_room_for_the_longest_grade(m):
    """The column is sized from the grades themselves, so adding a longer one
    widens it instead of cropping it."""
    longest = max([g for g, _b in m["GRADE_BANDS"]]
                  + [lab for _n, _f, lab in m["VALUE_PRIZES"]], key=len)
    check("the column fits the longest grade",
          len(longest) * m["CHAR_WIDTH"] <= m["GRADE_WIDTH"], True)
    check("it sits left of Total", m["COL_GRADE"] < m["COL_TOTAL"], True)
    check("clear of it", m["COL_GRADE"] + m["GRADE_WIDTH"]
          <= m["COL_TOTAL"], True)
    check("right of the name", m["COL_NAME"] < m["COL_GRADE"], True)
    check("and the name column still has useful room",
          m["NAME_WIDTH"] >= 25 * m["CHAR_WIDTH"], True)


def test_the_journal_lists_the_keepers(m):
    """The window closes and the journal does not, and forty lines are read
    faster here than scrolled."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        _graded(30, 0x1401, "Relic", "a kryss"),
        _graded(31, 0x0F51, "", "a dagger"),
        _graded(32, 0x1F03, "Blessed", "a sash"),
    ]
    m["Items"] = StubItems([chest])
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["Misc"].messages = []
    m["report"](rows, stats, "a chest")

    said = " ".join(m["Misc"].messages)
    check("it shouts the prize count", "1 PRIZE(S) IN THIS CHEST" in said,
          True)
    check("and names the grade with the item", "Relic - a kryss" in said,
          True)
    # SAID ONCE, NOT TWICE. A prize is a keeper as well, so a keeper list
    # that did not take them out would name the relic in both places.
    check("the keepers are counted apart from the prizes",
          "1 other line(s) worth keeping" in said, True)
    check("and the plain keeper is in that list", "Blessed - a sash" in said,
          True)
    check("the dagger is not among them", "- a dagger" in said, False)

    m["Misc"].messages = []
    m["report"]([r for r in rows if not r["grade"]], stats, "a chest")
    check("and a chest of nothing but trash says so",
          any("nothing in it carries a grade" in t
              for t in m["Misc"].messages), True)


def test_the_band_table_is_sound(m):
    """A typo in the table would quietly put a grade in no band at all, and
    band_of() would answer "" - which reads as "not worth keeping"."""
    bands = m["GRADE_BANDS"]
    names = [grade for grade, _band in bands]
    check("every band is one of the three",
          sorted(set(band for _g, band in bands)),
          ["keep", "note", "prize"])
    check("no grade is in the table twice", len(names), len(set(names)))
    check("every grade lands in a band",
          [g for g in names if m["band_of"](g) == ""], [])
    check("a grade this build never heard of lands in none",
          m["band_of"]("Fabulous Thing"), "")
    check("and so does nothing at all", m["band_of"](None), "")
    # THE LABELS ARE PRIZES TOO. band_of() reads the same table, so a label
    # missing from it would make the 500% piece a non-keeper.
    for _name, _floor, label in m["VALUE_PRIZES"]:
        check("the value label %r is a prize" % label,
              m["band_of"](label), "prize")


def test_every_grade_in_the_table_reports_itself(m):
    """THE ORDER IS DERIVED, SO THIS IS THE TEST OF THE DERIVATION. Every
    phrase in the table has to come back out of a tooltip carrying it - if
    the sort put a shorter phrase first, the longer ones would report as the
    shorter one and the column would be a lie."""
    for grade, _band in m["GRADE_BANDS"]:
        check("%r reports itself" % grade,
              m["grade_of"](["a kryss", grade]), grade)


def test_the_shards_own_relic_and_epic_tags(m):
    """REPORTED, with the shard's wiki: the relic title tag is "Relic",
    prefixed "Quality " and "Superior " at the higher levels, and epic gear
    uses a separate tag the wiki never names."""
    check("a superior relic is not filed as a plain relic",
          m["grade_of"](["a kryss", "Superior Relic"]), "Superior Relic")
    check("nor a quality relic",
          m["grade_of"](["a kryss", "Quality Relic"]), "Quality Relic")
    check("a plain relic is still a relic",
          m["grade_of"](["a kryss", "Relic"]), "Relic")
    # A TALISMAN RELIC CARRIES NO RELIC FLAG AT ALL, says the wiki - the word
    # in its name is the only mark on it, which is why the bare word is
    # matched and not only the prefixed forms.
    check("a talisman relic is caught by the word in its name",
          m["grade_of"](["Old Duelist Relic", "Weight: 1 Stone"]), "Relic")
    check("and a preserved one",
          m["grade_of"](["Preserved Zoology Relic"]), "Relic")

    for epic in ("Demonic Epic", "Nefarious Epic", "Sinister Epic"):
        check("%s reports its own name, not bare Epic" % epic,
              m["grade_of"](["a plate gauntlet", epic]), epic)
        check("and it is a prize", m["is_prize"]({"grade": epic}), True)

    check("a treasure hunter robe is a prize",
          m["is_prize"]({"grade": m["grade_of"](["a robe",
                                                 "Treasure Hunter"])}),
          True)
    check("every relic tier is a prize",
          [m["band_of"](g) for g in ("Relic", "Quality Relic",
                                     "Superior Relic")],
          ["prize", "prize", "prize"])


def test_the_band_outranks_the_phrase_length(m):
    """A generated item can carry its power line AND a shard tag at once, and
    the power line is the longer phrase. The band comes first in the search
    key for this and only this: length alone would file a Treasure Hunter
    robe as a Lesser Magic Item and lose it in the red."""
    robe = ["a robe", "Lesser Magic Item", "Treasure Hunter"]
    check("the shorter prize tag still wins",
          m["grade_of"](robe), "Treasure Hunter")
    check("so the robe is a prize", m["is_prize"]({"grade": "Treasure Hunter"}),
          True)
    check("and the note phrase really is the longer one",
          len("Lesser Magic Item") > len("Treasure Hunter"), True)

    kryss = ["a kryss", "Greater Magic Item", "Relic"]
    check("a bare Relic beats a much longer note line",
          m["grade_of"](kryss), "Relic")
    check("a keeper word beats a longer note line too",
          m["grade_of"](["a sash", "Greater Magic Item", "Blessed"]),
          "Blessed")


def test_the_standard_magic_item_ladder(m):
    """UOGuide on the Random Magic Item Generation System: generated items
    carry "an additional line denoting its power". The bottom four rungs are
    the trash being pulled out, named so a line can be dismissed at a glance
    - and still binnable."""
    for rung in ("Minor Magic Item", "Lesser Magic Item",
                 "Greater Magic Item", "Major Magic Item"):
        check("%r is named" % rung, m["grade_of"](["a cap", rung]), rung)
        check("and filed as a note", m["band_of"](rung), "note")
        check("and is not worth keeping", m["is_keeper"]({"grade": rung}),
              False)
    for tier in ("Lesser Artifact", "Greater Artifact", "Major Artifact"):
        check("%r is worth keeping" % tier,
              m["is_keeper"]({"grade": tier}), True)
        check("without being shouted about",
              m["is_prize"]({"grade": tier}), False)
    check("the legendary one is shouted about",
          m["is_prize"]({"grade": "Legendary Artifact"}), True)
    # "Magic Item" is a substring of all four rungs. The longest-first
    # derivation is what stops it answering for them.
    check("the bare phrase still lands when it is all there is",
          m["grade_of"](["a cap", "Magic Item"]), "Magic Item")


def test_a_minor_magic_item_is_binned_and_a_relic_is_not(m):
    """The bin asks is_keeper(), so naming the bottom rungs had to leave them
    binnable - otherwise Trash gear would refuse the trash it is for."""
    junk = {"grade": "Minor Magic Item", "gear": True, "name": "a cap"}
    prize = {"grade": "Relic", "gear": True, "name": "a kryss"}
    keeper = {"grade": "Blessed", "gear": True, "name": "a sash"}
    binned = [r["name"] for r in m["junk_rows"]([junk, prize, keeper])]
    check("the minor magic item goes in the bin", binned, ["a cap"])
    check("the relic is spared",
          [r["name"] for r in m["kept_gear_rows"]([junk, prize, keeper])],
          ["a kryss", "a sash"])


def test_the_value_rule_finds_the_500_percent_piece(m):
    """REPORTED: "there is another clothing item of sorts with 500% spell
    damage increase which is also important to know is there." No tag marks
    it - the number is the whole of the mark."""
    check("the number after the name is read",
          m["value_prize"](["a robe", "Spell Damage Increase 500%"]),
          ("Spell Damage", 500))
    check("a colon and a plus do not hide it",
          m["value_prize"](["Spell Damage Increase: +500%"]),
          ("Spell Damage", 500))
    check("an ordinary magic item is left alone",
          m["value_prize"](["a robe", "Spell Damage Increase 12%"]),
          ("", 0))
    check("and so is a tooltip that never mentions it",
          m["value_prize"](["a robe", "Weight: 2 Stones"]), ("", 0))
    check("nothing at all is not a prize", m["value_prize"]([]), ("", 0))
    check("nor a tooltip of nothing", m["value_prize"]([None, ""]), ("", 0))

    floor = m["VALUE_PRIZES"][0][1]
    check("the floor is well under 500, so a 400% one cannot slip past",
          floor <= 400, True)
    check("at the floor it counts",
          m["value_prize"](["Spell Damage Increase %d%%" % floor])[1], floor)
    check("one under it does not",
          m["value_prize"](["Spell Damage Increase %d%%" % (floor - 1)]),
          ("", 0))
    check("the property name alone, with no number, is not a prize",
          m["value_prize"](["Spell Damage Increase"]), ("", 0))

    # THE NUMBER AFTER THE NAME, not the first number on the line. Nothing
    # else in here puts a number in front of it, so without this case the
    # whole reason that code reads `line[at + len(name):]` goes untested.
    check("a number in front of the name does not answer for it",
          m["value_prize"](["Weight: 3 Stones Spell Damage Increase 500%"]),
          ("Spell Damage", 500))
    check("and a small one in front cannot drag it under the floor",
          m["value_prize"](["Physical Resist 35% Spell Damage Increase 12%"]),
          ("", 0))
    # AND IF NOTHING FOLLOWS THE NAME, what is in front of it will do. That
    # is the whole of the `or` in the search, and without this case deleting
    # it changes no answer anywhere.
    check("a line with the number in front of the name is still read",
          m["value_prize"](["500% Spell Damage Increase"]),
          ("Spell Damage", 500))
    # The word grades are matched with re.I; this one lowercases by hand and
    # has to be held to the same thing.
    check("the case the shard writes it in does not matter",
          m["value_prize"](["spell damage increase 500%"]),
          ("Spell Damage", 500))


def test_the_value_rule_outranks_a_note_but_not_a_prize_word(m):
    """THE ORDER THAT MATTERS MOST. The 500% piece may well be wearing a
    "Minor Magic Item" line; a note word answering first would file the best
    thing in the chest as trash."""
    robe = ["a robe", "Minor Magic Item", "Spell Damage Increase 500%"]
    check("the value beats the note word",
          m["grade_and_value"](robe), ("Spell Damage", 500))
    check("so the robe is a prize",
          m["is_prize"]({"grade": m["grade_of"](robe)}), True)
    # A prize WORD is the shard's own tag and says more than the number does.
    relic = ["a kryss", "Superior Relic", "Spell Damage Increase 500%"]
    check("but a prize word beats the value",
          m["grade_and_value"](relic), ("Superior Relic", 0))
    check("a keeper word does not",
          m["grade_and_value"](["a robe", "Blessed",
                                "Spell Damage Increase 500%"]),
          ("Spell Damage", 500))


# The Priest Shroud, typed off the Enhanced Item Inspector in game: ItemID
# 0x7816, Color 0x0787, and the Attributes box in the order it lists them.
# THE WHOLE TOOLTIP, including the lines that are not properties at all - a
# trimmed one would quietly test something easier than the real thing.
PRIEST_SHROUD = [
    "Priest Shroud",
    "Blessed",
    "Weight: 3 Stones",
    "Dexterity Bonus 15",
    "Intelligence Bonus 15",
    "Hit Point Increase 25",
    "Stamina Increase 15",
    "Mana Increase 25",
    "Hit Point Regeneration 15",
    "Stamina Regeneration 25",
    "Mana Regeneration 15",
    "Hit Chance Increase 50%",
    "Spell Damage Increase 500%",
    "Physical Resist 35%",
    "Strength Requirement 10",
    "Enhancements: 0/3",
]


def test_the_real_priest_shroud_is_a_prize(m):
    """REPORTED, with the inspector open on it: "we want to make sure this
    gets marked as a reward item as well."

    THE WHOLE WAY TO THE WINDOW, not just the classifier. Three things on
    this tooltip could each have sunk it on their own: "Blessed" is a keeper
    word sitting two lines above the number and would have answered first if
    the bands were searched in list order; "Hit Chance Increase 50%" is a
    percentage on an earlier line and would have answered if the value rule
    read the first number it found instead of the one after the name; and
    "Strength Requirement 10" makes the shroud GEAR, which is what the Trash
    button bins by.
    """
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(90, 0x7816, hue=0x0787, props=PRIEST_SHROUD),
        # Something graded below it, and something not graded at all, so the
        # sort has a real list to put it at the top of.
        FakeItem(91, 0x1B76, props=["a heater shield", "Minor Magic Item",
                                    "Strength Requirement 20"]),
        FakeItem(92, 0x1401, props=["a kryss", "Weapon Damage 10 - 12",
                                    "Strength Requirement 15"]),
    ]
    m["Items"] = StubItems([chest])
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    shroud = [r for r in rows if 90 in (r.get("serials") or [])]

    check("the shroud is one line", len(shroud), 1)
    check("the number is what graded it", only(shroud, "grade"),
          "Spell Damage")
    check("and it kept the number", only(shroud, "grade_value"), 500)
    check("Blessed, two lines above it, did not answer first",
          only(shroud, "grade") == "Blessed", False)

    row = shroud[0] if len(shroud) == 1 else {}
    check("it is a prize", m["is_prize"](row), True)
    check("so it is a keeper too", m["is_keeper"](row), True)
    check("the line is drawn in the prize colour", m["row_hue"](row),
          m["HUE_PRIZE"])
    check("the journal spells the number out", m["grade_label"](row),
          "Spell Damage 500%")

    check("it is gear by its strength requirement", m["is_gear"](row), True)
    check("and Trash gear still will not bin it",
          [r.get("name") for r in m["junk_rows"](rows)
           if 90 in (r.get("serials") or [])], [])

    check("it sorts above the magic item and the plain kryss",
          90 in (rows[0].get("serials") or []) if rows else False, True)
    check("and the header names it",
          m["prize_banner"](rows), "*** 1 PRIZE(S): Spell Damage 500% ***")


def test_the_grade_label_carries_the_number(m):
    """The column is sized from the labels, so the number lives in the
    journal and the hover text instead."""
    check("a value grade shows its number",
          m["grade_label"]({"grade": "Spell Damage", "grade_value": 500}),
          "Spell Damage 500%")
    check("a word grade shows no number",
          m["grade_label"]({"grade": "Relic", "grade_value": 0}), "Relic")
    check("a row with no number at all is fine",
          m["grade_label"]({"grade": "Relic"}), "Relic")
    check("and a junk value does not raise",
          m["grade_label"]({"grade": "Relic", "grade_value": "eh"}), "Relic")
    check("nothing at all is nothing", m["grade_label"](None), "")


def test_two_pieces_with_different_numbers_are_two_lines(m):
    """The number joins the row key for the same reason the grade did: two
    robes that share a graphic and a hue are not the same item when one has
    500% on it and the other 200%, and a folded line can only show one."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(30, 0x1F03, props=["a robe", "Spell Damage Increase 500%"]),
        FakeItem(31, 0x1F03, props=["a robe", "Spell Damage Increase 200%"]),
        FakeItem(32, 0x1F03, props=["a robe", "Spell Damage Increase 200%"]),
    ]
    m["Items"] = StubItems([chest])
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    check("the two numbers are two lines", len(rows), 2)
    check("every robe is still counted once", stats["stacks"], 3)
    big = [r for r in rows if r["grade_value"] == 500]
    small = [r for r in rows if r["grade_value"] == 200]
    check("the 500% one is a line of its own", only(big, "total"), 1)
    check("and can be taken by itself", only(big, "serials"), [30])
    check("the two 200% ones stayed together", only(small, "total"), 2)


def test_the_prizes_sort_to_the_top_of_the_first_page(m):
    """"inform me one is present to pull" - a relic on page 4 of a sixty-line
    chest is not what anybody means by listed."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        _graded(30, 0x0EED, "", "gold coins", amount=5000),
        _graded(31, 0x0F51, "Minor Magic Item", "a dagger", amount=40),
        _graded(32, 0x1401, "Superior Relic", "a kryss"),
    ]
    m["Items"] = StubItems([chest])
    counted, _stats = m["count_container"](chest)

    by_total = [r["name"] for r in m["sort_rows"](counted, "total")]
    check("the relic is first even though it is one item",
          by_total[0], "a kryss")
    by_name = [r["name"] for r in m["sort_rows"](counted, "name")]
    check("and first alphabetically too", by_name[0], "a kryss")
    check("the rest keep their own order",
          by_total[1:], ["gold coins", "a dagger"])

    was = m["PRIZES_FIRST"]
    try:
        m["PRIZES_FIRST"] = False
        plain = [r["name"] for r in m["sort_rows"](counted, "total")]
        check("switched off, the order is the old one",
              plain, ["gold coins", "a dagger", "a kryss"])
    finally:
        m["PRIZES_FIRST"] = was


def test_the_header_says_a_prize_is_there(m):
    """Said in the window as well as the journal: the journal is read
    afterwards and this is read before the first Take."""
    check("nothing to shout about says nothing", m["prize_banner"]([]), "")
    check("nor a chest of trash",
          m["prize_banner"]([{"grade": "Minor Magic Item"}]), "")
    banner = m["prize_banner"]([{"grade": "Superior Relic"},
                                {"grade": "Demonic Epic"},
                                {"grade": "Superior Relic"}])
    check("it counts every prize line", "3 PRIZE(S)" in banner, True)
    check("and names the grades", "Superior Relic" in banner
          and "Demonic Epic" in banner, True)
    check("each one only once", banner.count("Superior Relic"), 1)
    check("the number comes with a value grade",
          "Spell Damage 500%" in m["prize_banner"](
              [{"grade": "Spell Damage", "grade_value": 500}]), True)

    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        _graded(30, 0x1401, "Superior Relic", "a kryss"),
        _graded(31, 0x0F51, "", "a dagger"),
    ]
    m["Items"] = StubItems([chest])
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted, "name")
    m["draw"](rows, stats, 0, "name", "a chest")
    shouted = [c for c in gumps.labels()
               if c[0] == "cropped" and c[5] == m["HUE_PRIZE"]
               and "PRIZE(S)" in str(c[6])]
    check("the banner is drawn in the prize colour", len(shouted), 1)
    check("up in the header, above the first row",
          only_call(shouted, 2, m["ROW_TOP"]) < m["ROW_TOP"], True)
    check("and it stays inside the window",
          only_call(shouted, 1, m["GUMP_WIDTH"])
          + only_call(shouted, 3, 1) <= m["GUMP_WIDTH"], True)


def test_a_grade_is_still_never_read_as_a_material(m):
    """"Relic" is one alphabetic word, exactly the shape a material is."""
    for grade, _band in m["GRADE_BANDS"]:
        if len(grade.split()) == 1:
            check("%r is not a material" % grade,
                  m["material_from_tooltip"](["a kryss", grade]), None)
    for _n, _f, label in m["VALUE_PRIZES"]:
        if len(label.split()) == 1:
            check("nor the label %r" % label,
                  m["material_from_tooltip"](["a kryss", label]), None)


# ---------------------------------------------------------------------------
# The trash container, the gear test and the Scrolls button
# ---------------------------------------------------------------------------

def _gear(serial, item_id, name, grade="", marker="Durability 255 / 255"):
    props = [name, "Weight: 7 Stones"]
    if marker:
        props.append(marker)
    if grade:
        props.append(grade)
    return FakeItem(serial, item_id, amount=1, props=props)


def test_gear_is_told_by_the_markers_measured_on_this_shard(m):
    """REPORTED: "send stuff left over in the chest like armor clothing and
    weapons to this container."

    The markers are RuneCraftAndStore.py's own, taken off real items - not
    guessed from what a tooltip might say.
    """
    for marker in ("Durability 255 / 255", "Strength Requirement 20",
                   "Weapon Damage 11 - 14", "Weapon Speed 2.5s",
                   "One-Handed Weapon", "Two-Handed Weapon",
                   "Last Parry Chance 5%"):
        check("%r is gear" % marker,
              m["is_gear_tooltip"](["a thing", marker]), True)
    check("case does not matter",
          m["is_gear_tooltip"](["a thing", "DURABILITY 10 / 10"]), True)

    for tooltip in (["a scroll of recall"], ["7 mandrake root"],
                    ["500 gold"], ["fire ruby", "Weight: 1 Stone"], [], [None]):
        check("%r is not gear" % (tooltip,), m["is_gear_tooltip"](tooltip),
              False)


def test_a_keeper_is_never_binned(m):
    """THE ONE MISTAKE THIS BUTTON COULD MAKE THAT CANNOT BE UNDONE. A relic
    breastplate is gear by every marker there is."""
    rows = [
        {"name": "a kryss", "gear": True, "grade": ""},
        {"name": "a relic kryss", "gear": True, "grade": "Relic"},
        {"name": "a legendary plate", "gear": True,
         "grade": "Legendary Artifact"},
        {"name": "a blessed cloak", "gear": True, "grade": "Blessed"},
        {"name": "mandrake root", "gear": False, "grade": ""},
    ]
    binned = [r["name"] for r in m["junk_rows"](rows)]
    check("only the plain gear goes", binned, ["a kryss"])
    spared = [r["name"] for r in m["kept_gear_rows"](rows)]
    check("and every graded one is named instead", spared,
          ["a relic kryss", "a legendary plate", "a blessed cloak"])
    check("the reagents are neither", "mandrake root" in binned
          or "mandrake root" in spared, False)


def test_the_rows_carry_the_gear_flag_from_the_tooltip(m):
    """Read once, when the row is built - pressing a button must not cost a
    tooltip lookup per line all over again."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        _gear(40, 0x1401, "a kryss"),
        _gear(41, 0x1415, "a plate chest", grade="Relic"),
        FakeItem(42, 0x0F86, amount=7, props=["7 mandrake root"]),
    ]
    m["Items"] = StubItems([chest])
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    by_name = dict((r["name"], r) for r in rows)
    check("the kryss is gear", m["is_gear"](by_name.get("a kryss", {})), True)
    check("the plate is gear",
          m["is_gear"](by_name.get("a plate chest", {})), True)
    check("the reagent is not",
          m["is_gear"](by_name.get("mandrake root", {})), False)
    check("and only the plain kryss would be binned",
          [r["name"] for r in m["junk_rows"](rows)], ["a kryss"])


def test_the_trash_container_is_targeted_and_remembered(m):
    """Targeted, not configured: a serial written into a script is a serial
    that will one day belong to something else."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    bag = FakeItem(2, 0x0E76, container=True, props=["a bag"])
    barrel = FakeItem(3, 0x0FAE, container=True,
                      props=["Trash - Keep Britannia Clean"])
    m["Items"] = StubItems([chest, bag, barrel])

    m["Target"] = StubTarget(3)
    check("the barrel is accepted", m["ask_for_trash"](), True)
    check("and remembered", m["TRASH"]["serial"], 3)
    check("by name too", m["TRASH"]["name"], "Trash - Keep Britannia Clean")
    check("the loot bag is untouched", m["BAG"]["serial"], 0)

    m["Target"] = StubTarget(1)
    m["ask_for_bag"]()
    check("and setting the bag does not lose the barrel",
          m["TRASH"]["serial"], 3)

    # NOT THE SAME CONTAINER AS THE BAG. Binning into what you are looting
    # into would put the whole chest in one place and call half of it junk.
    m["Target"] = StubTarget(1)
    check("the loot bag is refused as a bin", m["ask_for_trash"](), False)
    check("and the bin is unchanged", m["TRASH"]["serial"], 3)

    m["Target"] = StubTarget(2)
    m["TRASH"]["serial"] = 0
    m["TRASH"]["name"] = ""
    m["ask_for_trash"]()
    m["Target"] = StubTarget(2)
    check("and the bin is refused as the loot bag", m["ask_for_bag"](), False)


def test_a_non_container_is_refused_as_a_bin(m):
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    sword = FakeItem(5, 0x0F51, props=["a dagger"])
    m["Items"] = StubItems([chest, sword])
    m["Target"] = StubTarget(5)
    check("a dagger is not a bin", m["ask_for_trash"](), False)
    check("and nothing was remembered", m["TRASH"]["serial"], 0)


def test_both_containers_survive_a_save_and_a_reload(m):
    """They share a line in the file. Setting one must not drop the other off
    the end of it."""
    folder = tempfile.mkdtemp()
    try:
        chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
        bag = FakeItem(2, 0x0E76, container=True, props=["a bag"])
        barrel = FakeItem(3, 0x0FAE, container=True,
                          props=["a trash barrel"])
        m["Misc"].script_dir = folder
        m["Items"] = StubItems([chest, bag, barrel])
        m["Target"] = StubTarget(2)
        m["ask_for_bag"]()
        m["Target"] = StubTarget(3)
        m["ask_for_trash"]()

        # A FRESH RUN: a new module, the same folder, the same character.
        m2 = load_script(items=m["Items"], misc=StubMisc(folder))
        check("the bag comes back", m2["load_bag"](), True)
        check("and so does the bin", m2["load_trash"](), True)
        check("the right one each",
              (m2["BAG"]["serial"], m2["TRASH"]["serial"]), (2, 3))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_an_old_three_column_file_still_loads_its_bag(m):
    """A file written before the bin existed has three columns. Throwing it
    away would cost someone their bag for no reason."""
    folder = tempfile.mkdtemp()
    try:
        bag = FakeItem(2, 0x0E76, container=True, props=["a bag"])
        m["Misc"].script_dir = folder
        m["Items"] = StubItems([bag])
        with open(os.path.join(folder, m["BAG_FILE"]), "w") as handle:
            handle.write("# old\n%s\t0x2\ta bag\n" % m["my_key"]())

        check("the bag still loads", m["load_bag"](), True)
        check("and there is simply no bin yet", m["load_trash"](), False)
        check("which is not an error", m["TRASH"]["serial"], 0)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_binning_needs_a_bin_and_says_so(m):
    chest, bag, items = _loot_world(m)
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    m["Misc"].messages = []
    moved, _touched = m["take_rows"]([{"name": "a kryss", "serials": [10]}],
                                     "Trash gear", into=m["TRASH"])
    check("nothing moved", moved, 0)
    check("and it says which button to press",
          any("Set trash" in t for t in m["Misc"].messages), True)
    check("nothing was dragged", items.moves, [])


def test_the_gear_goes_to_the_bin_not_the_loot_bag(m):
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    bag = FakeItem(2, 0x0E76, container=True, props=["a bag"])
    barrel = FakeItem(3, 0x0FAE, container=True, props=["a trash barrel"])
    chest.Contains = [
        _gear(40, 0x1401, "a kryss"),
        _gear(41, 0x1415, "a plate chest", grade="Relic"),
    ]
    items = StubItems([chest, bag, barrel])
    m["Items"] = items
    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    m["Target"] = StubTarget(3)
    m["ask_for_trash"]()

    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    moved, _touched = m["take_rows"](m["junk_rows"](rows), "Trash gear",
                                     into=m["TRASH"])
    check("one stack binned", moved, 1)
    check("into the barrel, not the bag",
          [(s, d) for s, d, _a in items.moves], [(40, 3)])


def test_the_window_offers_the_new_buttons(m):
    chest, bag, items = _loot_world(m)
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    ids = [c[5] for c in gumps.sent[-1][1] if c[0] == "button"]
    texts = [str(t) for t in gumps.texts()]
    for bid, caption in ((m["BTN_SETTRASH"], "Set trash"),
                         (m["BTN_TRASH"], "Trash gear")):
        check("%s is on the window" % caption, bid in ids, True)
        check("and labelled", caption in texts, True)

    fixed = [n for n in dir_names(m) if n.startswith("BTN_")
             and n != "BTN_ROW_BASE"]
    values = [m[n] for n in fixed]
    check("no two fixed buttons collide", len(set(values)), len(values))
    check("and all of them stay below the row base",
          [n for n in fixed if m[n] >= m["BTN_ROW_BASE"]], [])


def test_every_button_uses_the_pressed_frame_and_not_the_checked_one(m):
    """THE FAULT THIS WAS WRITTEN FOR SHIPPED AND NOTHING NOTICED.

    Classic UO button art comes in threes - `n` normal, `n+1`
    released/checked, `n+2` pressed - and Recount and Prev were drawn as
    (4011, 4012) and (4014, 4015), which puts the CHECKED frame where the
    pressed one goes. Every window test here reads button ids and captions,
    so all 155 of them stayed green while two buttons failed to depress.

    Checked against the RULE, not a list of pairs: a list would have to be
    kept in step with the script's own, and two lists that agree prove
    nothing about either.
    """
    chest, bag, items = _loot_world(m)
    # THREE pages, drawn on the middle one, so Prev AND Next are both there
    # - the two buttons this test exists for sit on opposite ends of that
    # line and only one of them is drawn on an end page. Each dagger gets
    # its own hue or they would fold into a single row and there would be
    # one page.
    chest.Contains = chest.Contains + [
        FakeItem(100 + i, 0x0F51, hue=i + 1, props=["a dagger"])
        for i in range(m["ROWS_PER_PAGE"] * 2 + 2)]
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 1, "total", "a chest")

    calls = [c for c in gumps.sent[-1][1] if c[0] == "button"]
    check("the window drew buttons at all", len(calls) > 6, True)

    known = set(tuple(pair) for pair in m["BUTTON_ARTS"])
    wrong = sorted(set((c[3], c[4]) for c in calls
                       if (c[3], c[4]) not in known))
    check("every button uses a named art pair", wrong, [])

    off = sorted(set((c[3], c[4]) for c in calls if c[4] != c[3] + 2))
    check("and the pressed frame is two past the normal one", off, [])

    # THE TWO THAT WERE WRONG, BY NAME. The checks above would pass if both
    # the script and the rule were changed together; these say what the art
    # actually has to be.
    by_id = dict((c[5], (c[3], c[4])) for c in calls)
    check("Recount depresses", by_id.get(m["BTN_REFRESH"]), (4011, 4013))
    check("Prev depresses", by_id.get(m["BTN_PREV"]), (4014, 4016))
    check("Close was already right", by_id.get(m["BTN_CLOSE"]), (4017, 4019))
    check("and so was Next", by_id.get(m["BTN_NEXT"]), (4005, 4007))

    # The rule itself, in case the helper is what gets broken.
    check("the rule is n + 2", m["pressed_art"](4005), 4007)
    check("and a pair is built from it", m["art_pair"](4011), (4011, 4013))


def test_the_dimming_stops_at_the_frame(m):
    """AddAlphaRegion over the whole gump darkens the background art's own
    border along with the page behind the rows, which is what made the
    window look washed out. The panel stays full size; the dimming is inset
    by the frame's width."""
    chest, bag, items = _loot_world(m)
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    page = gumps.sent[-1][1]
    panels = [c for c in page if c[0] == "bg"]
    alphas = [c for c in page if c[0] == "alpha"]
    margin = m["BG_MARGIN"]

    check("one panel", len(panels), 1)
    check("one dimmed region", len(alphas), 1)
    check("the panel starts at the corner",
          only_call(panels, 1), 0)
    check("and fills the width", only_call(panels, 3), m["GUMP_WIDTH"])
    check("the dimming starts inside it", only_call(alphas, 1), margin)
    check("on both axes", only_call(alphas, 2), margin)
    check("and stops short of the far edge",
          only_call(alphas, 3), m["GUMP_WIDTH"] - margin * 2)
    check("the panel is taller than the dimming",
          (only_call(panels, 4) or 0) - (only_call(alphas, 4) or 0),
          margin * 2)
    check("and the margin is not zero, or none of this means anything",
          margin > 0, True)


def dir_names(m):
    return [k for k in m.keys() if isinstance(k, str)]


def test_the_loop_handles_the_scrolls_and_trash_buttons(m):
    """A SOURCE CHECK - load_script() strips main(), so the loop is not run
    here. Without it a button can be drawn and do nothing at all."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = src[src.index("    while True:"):]
    group = seg(loop, "loots = (button in (",
                "or button >= BTN_ROW_BASE")
    check("the supply press counts as a looting press",
          "BTN_HAUL" in group, True)
    check("and so does the bin", "BTN_TRASH" in group, True)
    check("setting the bin does not - it is handled before",
          "BTN_SETTRASH" in group, False)
    check("but it IS handled", "button == BTN_SETTRASH:" in loop, True)
    check("by targeting", "ask_for_trash()" in loop, True)

    branch = branch_of(loop, "elif button == BTN_TRASH:", 12)
    check("the bin takes the junk rows", "junk_rows(rows)" in branch, True)
    check("into the bin", "into=TRASH" in branch, True)
    check("and names what it spared", "kept_gear_rows(rows)" in branch, True)


# ---------------------------------------------------------------------------
# Hover a row's name to see its properties
# ---------------------------------------------------------------------------

def _tip_world(m):
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(50, 0x1401, amount=1,
                 props=["a kryss", "Weight: 7 Stones",
                        "Durability 255 / 255", "Hit Fireball 40%",
                        "Relic"]),
        FakeItem(51, 0x0F86, amount=7, props=["7 mandrake root"]),
    ]
    m["Items"] = StubItems([chest])
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted, "name")
    m["draw"](rows, stats, 0, "name", "a chest")
    return gumps, rows


def test_a_rows_properties_hang_off_its_name(m):
    """ASKED: "if we mouse over the name of the item in the gump it displays
    it's properties".

    AddTooltip attaches to the element added BEFORE it, so this is as much a
    test of where the call sits as of what it says.
    """
    gumps, _rows = _tip_world(m)
    tips = gumps.tips()
    check("every row has one", len(tips), 2)
    for previous, text in tips:
        check("it hangs off a cropped label", previous[0], "cropped")
        check("and that label is the name column", previous[1],
              m["COL_NAME"])
    said = [text for _previous, text in tips]
    check("the kryss shows its properties",
          [s for s in said if "Durability 255 / 255" in s] != [], True)
    check("every line of them",
          [s for s in said if "Hit Fireball 40%" in s] != [], True)
    check("the grade among them",
          [s for s in said if "Relic" in s] != [], True)
    check("and the lines are separated",
          [s for s in said if "<br>" in s] != [], True)


def test_the_hover_text_costs_no_second_tooltip_read(m):
    """The lines were fetched to NAME the row. The whole answer to "would
    that be too much" is that nothing is read twice."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [FakeItem(50, 0x1401, props=["a kryss", "Durability 1"])]
    items = StubItems([chest])
    reads = {"n": 0}
    inner = items.GetPropStringList

    def counted(item):
        reads["n"] += 1
        return inner(item)

    items.GetPropStringList = counted
    m["Items"] = items
    rows = m["sort_rows"](m["count_container"](chest)[0])
    before = reads["n"]
    check("the hover text is already in hand",
          "Durability 1" in m["tooltip_for"](rows[0]), True)
    check("and asking for it read nothing new", reads["n"], before)


def test_the_layout_characters_cannot_reach_the_packet(m):
    """The text is whatever the SERVER put on an item, not something this
    script gets to vet. @ closes a cliloc argument, { } and | separate
    layout entries, ~ opens a placeholder - and a newline corrupts the
    packet outright rather than merely shortening the tooltip."""
    row = {"props": ["a {weird} item", "Owner: bob@example", "a|b", "~1_x~",
                     "two\nlines"], "stacks": 1}
    text = m["tooltip_for"](row)
    for bad in "@|~{}":
        check("%r never reaches the layout" % bad, bad in text, False)
    check("nor a newline", "\n" in text, False)
    check("but the words survive", "weird" in text and "lines" in text, True)
    check("the empty line is dropped, not sent blank",
          m["tooltip_for"]({"props": ["a kryss", "", "   "]}),
          "a kryss")


def test_the_hover_text_is_capped_at_both_ends(m):
    long_lines = ["line %d" % n for n in range(40)]
    text = m["tooltip_for"]({"props": long_lines, "stacks": 1})
    check("it says how many it left out",
          "...and %d more line(s)" % (40 - m["TOOLTIP_MAX_LINES"]) in text,
          True)
    check("and the whole thing fits the character cap",
          len(text) <= m["TOOLTIP_MAX_CHARS"], True)

    huge = m["tooltip_for"]({"props": ["x" * 5000], "stacks": 1})
    check("one enormous line is cut too",
          len(huge) <= m["TOOLTIP_MAX_CHARS"], True)
    check("and says it was cut", huge.endswith("..."), True)


def test_a_folded_row_says_whose_properties_it_is_showing(m):
    """A line is a sum over stacks that may not be identical. The biggest
    one's tooltip is shown, the same rule the NAME follows, and a row that
    folds more than one must not quietly speak for all of them."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(60, 0x1BF2, hue=0, amount=5,
                 props=["5 ingots", "Weight: 1 Stones"]),
        FakeItem(61, 0x1BF2, hue=0, amount=90,
                 props=["90 ingots", "Weight: 18 Stones"]),
    ]
    m["Items"] = StubItems([chest])
    rows = m["sort_rows"](m["count_container"](chest)[0])
    check("they folded into one line", len(rows), 1)
    text = m["tooltip_for"](rows[0])
    check("the biggest stack's tooltip is the one shown",
          "Weight: 18 Stones" in text, True)
    check("not the smaller one's", "Weight: 1 Stones" in text, False)
    check("and it says it is speaking for one of two",
          "(the largest of 2 stacks on this line)" in text, True)

    check("a single-stack row says nothing of the kind",
          "largest of" in m["tooltip_for"](
              {"props": ["a kryss"], "stacks": 1}), False)


def test_a_whole_page_of_tooltips_stays_a_sane_size(m):
    """THE REAL COST IS PACKET, not time: every tooltip is text inside the
    gump's layout string and a full page carries ROWS_PER_PAGE of them."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(70 + n, 0x1401 + n, amount=1,
                 props=["a thing %d" % n] + ["Property %d 100%%" % p
                                             for p in range(30)])
        for n in range(m["ROWS_PER_PAGE"])
    ]
    m["Items"] = StubItems([chest])
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    tips = gumps.tips()
    check("a full page of them", len(tips), m["ROWS_PER_PAGE"])
    total = sum(len(text) for _previous, text in tips)
    check("and the page's tooltip text stays under 8k (%d)" % total,
          total <= 8000, True)
    check("no single one is over its own cap",
          [t for _p, t in tips if len(t) > m["TOOLTIP_MAX_CHARS"]], [])


def test_switching_the_hover_off_draws_none(m):
    was = m["TOOLTIP_ON_HOVER"]
    try:
        m["TOOLTIP_ON_HOVER"] = False
        gumps, _rows = _tip_world(m)
        check("no tooltips at all", gumps.tips(), [])
        check("but the rows are still drawn", len(gumps.rows()), 2)
    finally:
        m["TOOLTIP_ON_HOVER"] = was


def test_a_client_that_refuses_tooltips_still_gets_its_window(m):
    """And IS TOLD. A catch-all that says nothing turns a wrong call into
    "your client cannot do this", which is never chased."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [FakeItem(50, 0x1401, props=["a kryss", "Durability 1"])]
    m["Items"] = StubItems([chest])

    class NoTips(StubGumps):
        def AddTooltip(self, gd, text):
            raise AttributeError("no such method")

    gumps = NoTips()
    m["Gumps"] = gumps
    m["Misc"].messages = []
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")
    m["draw"](rows, stats, 0, "total", "a chest")

    check("the window was still sent", len(gumps.sent), 2)
    check("the rows are on it", len(gumps.rows()), 1)
    complaints = [t for t in m["Misc"].messages
                  if "would not take a hover tooltip" in t]
    check("it said so", len(complaints), 1)
    check("once, not once a row and not once a redraw", len(complaints), 1)


# ---------------------------------------------------------------------------
# Two modes: the counter, and the treasure hunt
# ---------------------------------------------------------------------------

def _kit_chest(m, mode="inventory"):
    """Two kryss of the SAME graphic and hue, one a relic, plus a ring and a
    heap of reagents."""
    m["_mode"]["now"] = mode
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(80, 0x1401, amount=1,
                 props=["a kryss", "Durability 255 / 255",
                        "Hit Fireball 40%"]),
        FakeItem(81, 0x1401, amount=1,
                 props=["a kryss", "Durability 120 / 120",
                        "Hit Lightning 50%", "Relic"]),
        FakeItem(82, 0x1401, amount=1,
                 props=["a kryss", "Durability 90 / 90"]),
        FakeItem(83, 0x108A, amount=1,
                 props=["a gold ring", "Faster Casting 1"]),
        FakeItem(84, 0x0F86, amount=7, props=["7 mandrake root"]),
        FakeItem(85, 0x0F86, amount=5, props=["5 mandrake root"]),
    ]
    m["Items"] = StubItems([chest])
    counted, stats = m["count_container"](chest)
    return chest, m["sort_rows"](counted, "name"), stats


def test_inventory_mode_still_folds_the_way_it_always_has(m):
    """THE FOLD IS THE POINT OF THIS MODE, which is why the treasure hunt is
    a mode and not a fix. A storage chest wants one line per kind."""
    _chest, rows, stats = _kit_chest(m, "inventory")
    names = sorted(r["name"] for r in rows)
    check("the three kryss are two lines, split only by grade",
          len([r for r in rows if r["name"] == "a kryss"]), 2)
    check("the plain two folded together",
          [r["total"] for r in rows
           if r["name"] == "a kryss" and not r["grade"]], [2])
    check("the relic stayed apart",
          [r["total"] for r in rows
           if r["name"] == "a kryss" and r["grade"] == "Relic"], [1])
    check("the reagents are one line",
          [r["total"] for r in rows if r["name"] == "mandrake root"], [12])
    check("four lines in all", len(rows), 4)
    check("and every item is still counted", stats["items"], 16)
    check("the ring is there too", "a gold ring" in names, True)


def test_treasure_mode_gives_every_piece_a_line_of_its_own(m):
    """ASKED: "a treasure hunting mode that shows each individual weapon,
    armor, clothing, and jewlery as each piece should be examined by me in
    the window ... since these stack, it does not display both."

    Three kryss of ONE graphic and ONE hue. Folded, two of them cannot be
    looked at at all.
    """
    _chest, rows, stats = _kit_chest(m, "treasure")
    kryss = [r for r in rows if r["name"] == "a kryss"]
    check("all three kryss are their own line", len(kryss), 3)
    check("each standing for one item",
          sorted(r["total"] for r in kryss), [1, 1, 1])
    check("each with its own serial",
          sorted(s for r in kryss for s in r["serials"]), [80, 81, 82])

    # AND EACH ONE CAN BE READ. This is what the fold was hiding.
    tips = sorted(m["tooltip_for"](r) for r in kryss)
    check("every one of them shows its own properties",
          [1 for t in tips if "Durability 255 / 255" in t]
          + [1 for t in tips if "Durability 120 / 120" in t]
          + [1 for t in tips if "Durability 90 / 90" in t], [1, 1, 1])
    check("only one of them is the relic",
          len([r for r in kryss if r["grade"] == "Relic"]), 1)
    check("and the ring is on its own too",
          [r["total"] for r in rows if r["name"] == "a gold ring"], [1])
    check("nothing was lost or double counted", stats["items"], 16)


def test_treasure_mode_still_folds_everything_that_is_not_kit(m):
    """A treasure chest would otherwise open as three hundred lines of
    scroll."""
    _chest, rows, _stats = _kit_chest(m, "treasure")
    check("the two reagent stacks are still one line",
          [r["total"] for r in rows if r["name"] == "mandrake root"], [12])
    check("and it knows both stacks",
          sorted(r["serials"] for r in rows
                 if r["name"] == "mandrake root"), [[84, 85]])

    m["_mode"]["now"] = "treasure"
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(90 + n, 0x1F60, amount=1, props=["Gate Travel"])
        for n in range(12)
    ] + [FakeItem(120, 0x0EED, amount=500, props=["500 gold"]),
         FakeItem(121, 0x0EED, amount=250, props=["250 gold"])]
    m["Items"] = StubItems([chest])
    rows = m["sort_rows"](m["count_container"](chest)[0])
    check("twelve scrolls are one line", len(rows), 2)
    check("totalled", sorted(r["total"] for r in rows), [12, 750])


def test_jewellery_is_told_by_its_graphic(m):
    """It carries no durability and no strength requirement, so the gear
    markers cannot see it - and must not, because that is what the Trash
    button bins by."""
    for item_id in (0x1085, 0x108A, 0x1F05, 0x1F0A):
        check("0x%04X is jewellery" % item_id,
              m["jewelry_graphic"](item_id), True)
    for item_id in (0x1084, 0x108B, 0x1F04, 0x1F0B, 0x1401, 0):
        check("0x%04X is not" % item_id, m["jewelry_graphic"](item_id),
              False)
    check("a junk graphic is refused, not guessed at",
          m["jewelry_graphic"]("not a number"), False)

    ring = ["a gold ring", "Faster Casting 1"]
    check("a ring is a piece to examine",
          m["piece_of_kit"](0x108A, ring), True)
    check("but NOT gear to be binned", m["is_gear_tooltip"](ring), False)
    check("a kryss is both",
          (m["piece_of_kit"](0x1401, ["a kryss", "Durability 1"]),
           m["is_gear_tooltip"](["a kryss", "Durability 1"])), (True, True))
    check("and a reagent is neither",
          (m["piece_of_kit"](0x0F86, ["7 mandrake root"]),
           m["is_gear_tooltip"](["7 mandrake root"])), (False, False))


def test_the_trash_button_never_bins_jewellery(m):
    """It was asked for armour, clothing and weapons. A ring is not junk."""
    m["_mode"]["now"] = "treasure"
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(80, 0x1401, props=["a kryss", "Durability 1"]),
        FakeItem(83, 0x108A, props=["a gold ring", "Faster Casting 1"]),
    ]
    m["Items"] = StubItems([chest])
    rows = m["sort_rows"](m["count_container"](chest)[0])
    check("both are their own line", len(rows), 2)
    check("only the kryss would be binned",
          [r["name"] for r in m["junk_rows"](rows)], ["a kryss"])
    check("the ring is still a piece worth examining",
          [r["name"] for r in rows if m["is_piece"](r)],
          sorted(["a kryss", "a gold ring"], key=lambda n: n))


def test_the_mode_can_be_asked_and_switched(m):
    check("it starts where START_MODE says", m["mode_now"](),
          m["START_MODE"])
    check("and that is one of the two", m["mode_now"]() in m["MODES"], True)
    check("the other is the other", m["other_mode"]() != m["mode_now"](),
          True)

    check("switching answers the new one", m["set_mode"]("treasure"),
          "treasure")
    check("and it sticks", m["treasure_mode"](), True)
    check("switching back", m["set_mode"]("inventory"), "inventory")
    check("a mode that does not exist is refused",
          m["set_mode"]("nonsense"), "inventory")
    check("and leaves the real one alone", m["mode_now"](), "inventory")

    # A TYPO IN THE CONFIG MUST NOT MAKE THE WINDOW UNDRAWABLE.
    m["_mode"]["now"] = "treasurehunt"
    check("an unknown mode reads as the first", m["mode_now"](), m["MODES"][0])
    check("and is not treasure mode", m["treasure_mode"](), False)


def test_the_window_offers_the_mode_button(m):
    chest, bag, items = _loot_world(m)
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    ids = [c[5] for c in gumps.sent[-1][1] if c[0] == "button"]
    texts = [str(t) for t in gumps.texts()]
    check("the button is there", m["BTN_MODE"] in ids, True)
    check("labelled with what it WILL do, like Sort beside it",
          "Treasure mode" in texts, True)
    check("and the subtitle says where we are",
          [t for t in texts if "inventory mode" in t] != [], True)

    # IT MUST NOT LAND ON THE SORT BUTTON'S LABEL. Both captions change.
    labels = dict((str(c[4]), c[1]) for c in gumps.labels()
                  if c[0] == "label")
    sort_at = labels.get("Sort by name")
    mode_at = labels.get("Treasure mode")
    check("both labels are drawn", sort_at is not None
          and mode_at is not None, True)
    check("and the mode label starts clear of the sort one",
          sort_at is None or mode_at is None
          or sort_at + len("Sort by name") * m["CHAR_WIDTH"] <= mode_at,
          True)

    m["set_mode"]("treasure")
    gumps = StubGumps()
    m["Gumps"] = gumps
    m["draw"](rows, stats, 0, "total", "a chest")
    texts = [str(t) for t in gumps.texts()]
    check("in treasure mode it offers the way back",
          "Inventory mode" in texts, True)
    check("and says so in the subtitle",
          [t for t in texts if "treasure mode" in t] != [], True)


def test_the_loop_recounts_when_the_mode_changes(m):
    """A SOURCE CHECK - load_script() strips main(). A re-sort would not do:
    the rows are BUILT differently and there is nothing to re-fold them
    from."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = src[src.index("    while True:"):]
    branch = branch_of(loop, "if button == BTN_MODE:")
    check("it switches", "set_mode(other_mode())" in branch, True)
    check("and walks the container again",
          "count_container(container)" in branch, True)
    check("rebuilding the rows from that",
          "sort_rows(counted, how)" in branch, True)
    check("back to the first page", "page = 0" in branch, True)
    check("and switching comes before the recount",
          branch.find("set_mode") < branch.find("count_container"), True)


def _corpse(serial, name, dist=0, contents=None, corpse_items=None,
            lootable=None, flag=True):
    """One corpse on the ground. `flag=False` is a shard that does not set
    IsCorpse, so only the graphic says what it is."""
    it = FakeItem(serial, 0x2006, props=[name], name=name,
                  corpse=flag, on_ground=True, dist=dist,
                  corpse_items=corpse_items, lootable=lootable)
    it.Contains = list(contents or [])
    return it


def test_a_corpse_is_recognised_by_flag_and_by_graphic(m):
    """REPORTED: "add support to use it to view and loot corpses." The flag
    is asked first because the client answers it; the graphic is the fallback
    for the same reason SCROLL_IDS exists - a shard that does not set the
    flag would leave the button silently finding nothing."""
    check("the client's flag is enough",
          m["is_corpse"](FakeItem(30, 0x0E7C, corpse=True)), True)
    check("and so is the graphic on its own",
          m["is_corpse"](_corpse(31, "a corpse of a dragon", flag=False)),
          True)
    check("a chest is not a corpse",
          m["is_corpse"](FakeItem(32, 0x0E7C, container=True)), False)
    check("nor is a dagger", m["is_corpse"](FakeItem(33, 0x0F51)), False)
    check("a graphic that is not a number does not raise",
          m["is_corpse"](FakeItem(34, "eh")), False)
    check("every graphic in the table counts",
          [m["is_corpse"](FakeItem(35, gid))
           for gid in m["CORPSE_IDS"]],
          [True] * len(m["CORPSE_IDS"]))


def test_a_corpse_is_accepted_as_a_container(m):
    """If IsContainer came back false for a corpse, ask_for_container() would
    refuse a targeted one outright - the one thing this must not do."""
    bare = _corpse(30, "a corpse of a dragon")
    check("the corpse has no container flag of its own",
          bare.IsContainer, False)
    check("and is a container anyway", m["is_container"](bare), True)
    check("a chest still is one",
          m["is_container"](FakeItem(31, 0x0E7C, container=True)), True)
    check("and a dagger still is not",
          m["is_container"](FakeItem(32, 0x0F51)), False)

    # END TO END: targeting one is accepted rather than refused.
    m["Items"] = StubItems([bare])
    m["Target"] = StubTarget(serial=30)
    check("so targeting a corpse hands it back",
          m["ask_for_container"](), bare)


def test_the_corpses_in_reach_are_found_nearest_first(m):
    """After a fight there are six of them underfoot, and targeting each one
    in turn is the whole of the slow part."""
    near = _corpse(30, "a corpse of a rat", dist=1)
    far = _corpse(31, "a corpse of a dragon", dist=3)
    away = _corpse(32, "a corpse of an ogre", dist=9)
    chest = FakeItem(33, 0x0E7C, container=True, props=["a chest"])
    chest.OnGround = True
    stub = StubItems([near, far, away, chest])
    m["Items"] = stub

    found = m["find_corpses"]()
    check("the chest on the floor is not a corpse",
          [f.Serial for f in found], [30, 31])
    check("nearest first", first_of([f.Serial for f in found]), 30)
    check("the one out of reach is left alone",
          32 in [f.Serial for f in found], False)

    # THE FILTER REALLY WAS ASKED, and asked for the right thing. Without
    # this the catch-all in find_corpses() would swallow a broken call and
    # the whole feature would read as "no corpses here".
    check("a filter was used", len(stub.filters) >= 1, True)
    last = first_of(reversed(stub.filters), StubFilter())
    check("it was enabled", last.Enabled, True)
    check("it asked for the ground", last.OnGround, 1)
    check("and bounded the range to what can be opened",
          last.RangeMax, float(m["CORPSE_RANGE"]))
    # IsCorpse is deliberately NOT set on the filter - setting it would throw
    # away the graphic fallback on a shard that does not set the flag.
    check("it did not narrow on the flag the shard may not set",
          last.IsCorpse, -1)

    check("a shard that sets no flag is still served",
          [f.Serial for f in m["find_corpses"]()],
          [f.Serial for f in found])

    # BUILT IN THE WRONG ORDER ON PURPOSE. The stub answers the ground in
    # the order it was given, so a pile whose nearest corpse was added last
    # is the only arrangement in which "nearest first" can fail at all.
    m["Items"] = StubItems([_corpse(40, "a corpse of an ogre", dist=3),
                            _corpse(41, "a corpse of a dragon", dist=2),
                            _corpse(42, "a corpse of a rat", dist=1)])
    check("the nearest comes first however they were found",
          [f.Serial for f in m["find_corpses"]()], [42, 41, 40])


def test_a_corpse_is_found_even_when_distance_is_unanswerable(m):
    """distance_to() is sorted on, never filtered on: a client that will not
    answer it can push a corpse down the queue but must never hide one."""
    class Mute(object):
        Serial = 0x0001A2B3
        Weight = 100
        MaxWeight = 500

    m["Player"] = Mute()
    check("it falls back to a big number rather than raising",
          m["distance_to"](_corpse(30, "a corpse", dist=1)), 999)
    m["Items"] = StubItems([_corpse(30, "a corpse of a rat", dist=1),
                            _corpse(31, "a corpse of an ogre", dist=2)])
    check("and both corpses are still found",
          sorted(f.Serial for f in m["find_corpses"]()), [30, 31])


def test_next_corpse_walks_the_pile_and_starts_again(m):
    """A button that does nothing with four corpses underfoot reads as broken
    rather than as finished."""
    m["Items"] = StubItems([_corpse(30, "a corpse of a rat", dist=1),
                            _corpse(31, "a corpse of an ogre", dist=2)])
    m["_seen_corpses"].clear()

    first, note = m["next_corpse"]()
    check("the nearest comes first", ser(first), 30)
    check("with nothing to say about it", note, "")
    second, note = m["next_corpse"]()
    check("then the next one", ser(second), 31)
    check("still nothing to say", note, "")

    third, note = m["next_corpse"]()
    check("then it starts the round again", ser(third), 30)
    check("and says so", "starting again" in note, True)
    check("naming how many there were", "2 corpse(s)" in note, True)

    m["Items"] = StubItems([])
    m["_seen_corpses"].clear()
    none, note = m["next_corpse"]()
    check("an empty floor hands back nothing", none, None)
    check("and says how far it looked",
          "within %d tile(s)" % m["CORPSE_RANGE"] in note, True)


def test_the_journal_says_how_many_corpses_are_underfoot(m):
    m["Items"] = StubItems([_corpse(30, "a corpse of a rat", dist=1),
                            _corpse(31, "a corpse of an ogre", dist=2)])
    m["Misc"].messages = []
    check("both are counted", len(m["announce_corpses"]()), 2)
    check("and said in the journal",
          any("2 corpse(s) within" in t for t in m["Misc"].messages), True)

    m["Items"] = StubItems([])
    m["Misc"].messages = []
    check("an empty floor finds none", m["announce_corpses"](), [])
    check("and says nothing at all about it",
          any("corpse" in t for t in m["Misc"].messages), False)


def test_looting_rights_are_a_warning_and_never_a_refusal(m):
    """The flag is only the client's guess at the server's business. A wrong
    False that stopped the script would be worse than opening a corpse the
    server then declines to send."""
    check("a corpse the client calls unlootable says so",
          m["lootable"](_corpse(30, "a corpse", lootable=False)), False)
    check("one it calls lootable is",
          m["lootable"](_corpse(31, "a corpse", lootable=True)), True)
    check("and a client that will not say is taken at its best",
          m["lootable"](_corpse(32, "a corpse")), True)

    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    branch = branch_of(seg(src, "    while True:"),
                       "if button == BTN_CORPSE:")
    check("the press warns about it", "not lootable(container)" in branch,
          True)
    check("and opens it regardless",
          0 <= where(branch, "lootable(container)")
          < where(branch, "open_container(container)", -2), True)


def test_a_short_corpse_count_is_reported_not_believed(m):
    """A corpse STREAMS its contents, so a count taken a moment too early is
    short without anything going wrong on the way - the one failure this
    window could otherwise report as a confident, wrong answer."""
    corpse = _corpse(30, "a corpse of a dragon", corpse_items=5,
                     contents=[FakeItem(40, 0x0F51, props=["a dagger"])])
    m["Items"] = StubItems([corpse])
    counted, stats = m["count_container"](corpse)
    m["Misc"].messages = []
    check("the mismatch is refused", m["check_corpse_count"](corpse, stats),
          False)
    said = " ".join(m["Misc"].messages)
    check("and both numbers are named", "5 item(s) and 1 were counted"
          in said, True)
    check("with the press that would fix it", "Recount" in said, True)

    # Agreeing is silent.
    agreed = _corpse(31, "a corpse of a rat", corpse_items=1,
                     contents=[FakeItem(41, 0x0F51, props=["a dagger"])])
    m["Items"] = StubItems([agreed])
    _c, stats = m["count_container"](agreed)
    m["Misc"].messages = []
    check("an agreeing count says nothing",
          m["check_corpse_count"](agreed, stats), True)
    check("really nothing", m["Misc"].messages, [])

    # A STACK IS ONE ITEM TO THE CORPSE AND MANY TO THE COUNT. This is the
    # case that tells the two numbers apart: one pile of 900 gold is 900
    # items and 1 stack, and comparing against the wrong one would fire this
    # warning on nearly every corpse in the game.
    piled = _corpse(34, "a corpse of a lich", corpse_items=1,
                    contents=[FakeItem(44, 0x0EED, amount=900,
                                       props=["900 gold coins"])])
    m["Items"] = StubItems([piled])
    _c, stats = m["count_container"](piled)
    check("the pile is 900 items", stats["items"], 900)
    check("and one stack", stats["stacks"], 1)
    m["Misc"].messages = []
    check("so the corpse and the count agree",
          m["check_corpse_count"](piled, stats), True)
    check("and nothing is said", m["Misc"].messages, [])

    # A client that will not say cannot disagree.
    mute = _corpse(32, "a corpse of an ogre",
                   contents=[FakeItem(42, 0x0F51, props=["a dagger"])])
    m["Items"] = StubItems([mute])
    _c, stats = m["count_container"](mute)
    check("a client that will not say is not argued with",
          m["check_corpse_count"](mute, stats), True)

    # A CHEST IS NEVER CHECKED THIS WAY.
    chest = FakeItem(33, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [FakeItem(43, 0x0F51, props=["a dagger"])]
    chest.CorpseNumberItems = 99
    m["Items"] = StubItems([chest])
    _c, stats = m["count_container"](chest)
    check("a chest is not cross-checked at all",
          m["check_corpse_count"](chest, stats), True)


def test_a_corpse_holding_a_bag_is_not_cross_checked(m):
    """CorpseNumberItems counts what is directly in the corpse and this walk
    counts into bags as well, so a corpse holding a pack would disagree every
    single time and the warning would be noise within a day."""
    bag = FakeItem(41, 0x0E76, container=True, props=["a bag"])
    bag.Contains = [FakeItem(42, 0x0F51, props=["a dagger"]),
                    FakeItem(43, 0x0F52, props=["a kryss"])]
    corpse = _corpse(30, "a corpse of a dragon", corpse_items=1,
                     contents=[bag])
    m["Items"] = StubItems([corpse, bag])
    counted, stats = m["count_container"](corpse)
    check("the bag was followed", stats["bags"] >= 1, True)
    check("so more was counted than the corpse admits to",
          stats["items"] > 1, True)
    m["Misc"].messages = []
    check("and the check holds its tongue",
          m["check_corpse_count"](corpse, stats), True)
    check("saying nothing", m["Misc"].messages, [])


def test_the_next_corpse_button_is_on_the_sort_line(m):
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [FakeItem(30, 0x0F51, props=["a dagger"])]
    m["Items"] = StubItems([chest])
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")

    buttons = dict((c[5], (c[1], c[2])) for c in gumps.calls
                   if c[0] == "button")
    check("the button is there", m["BTN_CORPSE"] in buttons, True)
    corpse_at = buttons.get(m["BTN_CORPSE"], (-1, -1))
    mode_at = buttons.get(m["BTN_MODE"], (-1, -1))
    check("on the same line as the mode button",
          corpse_at[1], mode_at[1])
    check("and to the right of it", corpse_at[0] > mode_at[0], True)

    labels = [c for c in gumps.calls
              if c[0] == "label" and c[4] == "Next corpse"]
    check("it is labelled", len(labels), 1)
    ends = (only_call(labels, 1, m["GUMP_WIDTH"])
            + len("Next corpse") * m["CHAR_WIDTH"])
    check("clear of the right-hand margin",
          ends <= m["GUMP_WIDTH"] - m["COL_ICON"], True)
    # THE FOOTER ON THE SAME LINE IS RIGHT-ALIGNED, so the two can collide.
    stack = [c for c in gumps.calls
             if c[0] == "label" and str(c[4]).startswith("Max stack")]
    check("and clear of the Max stack note beside it",
          ends < only_call(stack, 1, 0), True)


def test_the_corpse_press_switches_what_is_being_counted(m):
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = seg(src, "    while True:")
    branch = branch_of(loop, "if button == BTN_CORPSE:")

    check("it asks for the next corpse", "next_corpse()" in branch, True)
    check("it stays put when there is none",
          "if found is None:" in branch and "continue" in branch, True)
    check("the corpse becomes the container", "container = found" in branch,
          True)
    check("the title follows it", "title = item_name(container)" in branch,
          True)
    check("it is opened", "open_container(container)" in branch, True)
    check("and recounted, not re-sorted",
          "count_container(container)" in branch, True)
    check("the rows are rebuilt", "sort_rows(counted, how)" in branch, True)
    check("the journal is told", "report(rows, stats, title)" in branch,
          True)
    check("the short-count check runs on it",
          "check_corpse_count(container, stats)" in branch, True)
    check("and the page goes back to the first", "page = 0" in branch, True)
    check("switching comes before the count",
          0 <= where(branch, "container = found")
          < where(branch, "count_container", -2), True)
    # NOT A LOOTING PRESS. It must not be swept into the branch that moves
    # things, or stepping to a corpse would empty it.
    check("it is handled before the looting branch",
          0 <= where(loop, "if button == BTN_CORPSE:")
          < where(loop, "if MOVE_ENABLED and loots:", -2), True)
    check("and is not in the looting set",
          "BTN_CORPSE" in seg(loop, "loots = (button in (",
                              "or button >= BTN_ROW_BASE"),
          False)


def test_a_corpse_is_counted_in_treasure_mode(m):
    """A corpse drops INDIVIDUAL pieces of kit, every one of which wants a
    line of its own for exactly the reason a treasure chest does."""
    check("the configured mode is a real one",
          m["CORPSE_MODE"] in m["MODES"], True)
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    start = seg(src, "def main():", "    while True:")
    check("a targeted corpse switches mode",
          "if CORPSE_MODE and is_corpse(container):" in start, True)
    check("before anything is counted",
          0 <= where(start, "set_mode(CORPSE_MODE)")
          < where(start, "count_container(container)", -2), True)

    # Two same-graphic pieces in one corpse are two lines in that mode.
    was = m["_mode"]["now"]
    try:
        m["set_mode"]("treasure")
        kit = [FakeItem(40, 0x1401, props=["a kryss", "Durability 20 / 30"]),
               FakeItem(41, 0x1401, props=["a kryss", "Durability 11 / 30"])]
        corpse = _corpse(30, "a corpse of a dragon", contents=kit)
        m["Items"] = StubItems([corpse])
        counted, _stats = m["count_container"](corpse)
        check("the two kryss are two lines", len(counted), 2)
    finally:
        m["_mode"]["now"] = was


def test_starting_on_a_corpse_falls_back_to_targeting(m):
    """"No corpse here" is not a reason to refuse to count the chest in front
    of you."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    start = seg(src, "def main():", "    while True:")
    check("it is off unless asked for", m["START_ON_CORPSE"], False)
    check("the corpse is tried first", "if START_ON_CORPSE:" in start, True)
    check("and targeting is still reached",
          0 <= where(start, "if START_ON_CORPSE:")
          < where(start, "container = ask_for_container()", -2), True)
    check("the fallback is not conditional on the switch",
          "if container is None:\n        container = ask_for_container()"
          in start, True)
    check("and an empty floor still gives up cleanly",
          "if container is None:\n        return" in start, True)

    # THE CALLS, NOT JUST THE FUNCTIONS. Both of these are tested on their
    # own above, so deleting the call sites broke nothing at all.
    check("the corpses underfoot are announced on startup",
          "announce_corpses()" in start, True)
    check("and the first count is cross-checked",
          "check_corpse_count(container, stats)" in start, True)
    check("after the count, not before it",
          0 <= where(start, "count_container(container)")
          < where(start, "check_corpse_count(container, stats)", -2), True)


def test_a_corpse_is_looted_by_the_buttons_already_here(m):
    """The point of making a corpse a container: nothing below the counting
    needed changing."""
    corpse = _corpse(30, "a corpse of a dragon", contents=[
        FakeItem(40, 0x0EED, amount=900, props=["900 gold coins"]),
        FakeItem(41, 0x1401, props=["a kryss", "Durability 20 / 30",
                                    "Superior Relic"]),
        FakeItem(42, 0x0F51, props=["a dagger", "Durability 5 / 30",
                                    "Minor Magic Item"]),
    ])
    bag = FakeItem(90, 0x0E76, container=True, props=["a bag"])
    bin_ = FakeItem(91, 0x0FAE, container=True, props=["a trash barrel"])
    stub = StubItems([corpse, bag, bin_])
    m["Items"] = stub
    m["BAG"]["serial"] = 90
    m["BAG"]["name"] = "a bag"
    m["TRASH"]["serial"] = 91
    m["TRASH"]["name"] = "a trash barrel"

    counted, stats = m["count_container"](corpse)
    rows = m["sort_rows"](counted)
    check("the relic is a prize on a corpse too",
          [r["grade"] for r in rows if m["is_prize"](r)], ["Superior Relic"])

    moved, _left = m["take_rows"](m["loot_rows"](rows), "Take all")
    check("the kit comes out of the corpse", moved >= 2, True)
    check("without dragging the gold",
          [mv for mv in stub.moves if mv[0] == 40], [])

    counted, stats = m["count_container"](corpse)
    rows = m["sort_rows"](counted)
    # THE NAME DROPS THE LEADING COUNT - the line carries the total in its
    # own column, so "900 gold coins" is shown as "gold coins" with 900
    # beside it. That is the window's own long-standing behaviour, not
    # anything a corpse changes.
    check("and nothing but the gold is left behind",
          sorted(r["name"] for r in rows), ["gold coins"])


def _dig(serial=1, refuses=(), gold=900):
    """A chest part-way through a dig: a relic, two junk pieces and gold."""
    chest = FakeItem(serial, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        FakeItem(40, 0x1401, props=["a kryss", "Durability 20 / 30",
                                    "Superior Relic"]),
        FakeItem(41, 0x0F51, props=["a dagger", "Durability 5 / 30",
                                    "Minor Magic Item"]),
        FakeItem(42, 0x1F03, props=["a robe"]),
    ]
    if gold:
        chest.Contains.append(
            FakeItem(43, 0x0EED, amount=gold,
                     props=["%d gold coins" % gold]))
    bin_ = FakeItem(91, 0x0FAE, container=True, props=["a trash barrel"])
    stub = StubItems([chest, bin_], refuses=refuses)
    return chest, bin_, stub


def _armed(m, chest, stub, bin_name="a trash barrel"):
    """Wire the bin up and let an armed run through."""
    m["Items"] = stub
    m["TRASH"]["serial"] = 91
    m["TRASH"]["name"] = bin_name
    m["_trash_armed"][0] = False
    m["TRASH_ALL_ARM_ON_PRIZE"] = False
    counted, _stats = m["count_container"](chest)
    return m["sort_rows"](counted)


def test_the_final_run_bins_everything_whatever_it_is(m):
    """REPORTED: "takes all items and throws them into the trash no matter
    what they are." No gear test, no grade spared - this is the one button
    here that ignores every other rule in the window."""
    chest, _bin, stub = _dig()
    rows = _armed(m, chest, stub)
    tried, refused = m["trash_everything"](chest, rows)

    check("the relic went in with the rest", 40 in tried, True)
    check("and the Minor Magic Item", 41 in tried, True)
    check("and the plain robe", 42 in tried, True)
    check("nothing refused it", refused, [])
    # EVERY DRAG WENT TO THE BIN and not to the loot bag.
    check("all of it into the bin",
          sorted(set(mv[1] for mv in stub.moves)), [91])

    counted, _stats = m["count_container"](chest)
    check("only the gold is left",
          sorted(r["name"] for r in m["sort_rows"](counted)),
          ["gold coins"])


def test_the_final_run_tries_each_item_exactly_once(m):
    """REPORTED: "only one attempt to trash per item, some has no clean up
    britiania value so they dont always trash." A second drag cannot change
    the barrel's answer, so a retry is pure delay - and a loop that retries
    until the chest is empty never ends."""
    chest, _bin, stub = _dig(refuses=(41, 42))
    rows = _armed(m, chest, stub)
    tried, refused = m["trash_everything"](chest, rows)

    check("every piece was tried", sorted(tried), [40, 41, 42])
    counts = {}
    for src, _dst, _amt in stub.moves:
        counts[src] = counts.get(src, 0) + 1
    check("and each one exactly once", sorted(counts.values()), [1, 1, 1])
    check("the two that refused were not tried twice",
          (counts.get(41), counts.get(42)), (1, 1))
    check("they are reported as refused",
          sorted(r["name"] for r in refused), ["a dagger", "a robe"])
    check("and they are still in the chest",
          sorted(int(s) for r in refused
                 for s in (r.get("serials") or [])), [41, 42])


def test_a_drag_that_throws_still_counts_as_the_one_attempt(m):
    """Counted as tried BEFORE the drag, not after. Counting only the
    successes would let a failing item be picked up again by a later pass."""
    chest, _bin, stub = _dig(gold=0)

    class Awkward(StubItems):
        def Move(self, source, destination, amount):
            if getattr(source, "Serial", source) == 41:
                raise RuntimeError("the server said no")
            return StubItems.Move(self, source, destination, amount)

    awkward = Awkward([chest, _bin])
    rows = _armed(m, chest, awkward)
    tried, _refused = m["trash_everything"](chest, rows)
    check("the throwing item is still one of the attempts", 41 in tried,
          True)
    check("and the rest went on being tried", sorted(tried), [40, 41, 42])


def test_the_final_run_names_what_would_not_trash(m):
    chest, _bin, stub = _dig(refuses=(41,), gold=0)
    rows = _armed(m, chest, stub)
    m["Misc"].messages = []
    _tried, refused = m["trash_everything"](chest, rows)
    said = " ".join(m["Misc"].messages)
    check("it says how many went", "2 of 3 stack(s) binned" in said, True)
    check("it names the bin", "a trash barrel" in said, True)
    check("it says why the rest did not",
          "no Clean Up Britannia value" in said, True)
    check("it promises not to try them again",
          "NOT tried again" in said, True)
    check("and names the thing itself", "a dagger" in said, True)
    check("one line refused", len(refused), 1)


def test_the_final_run_leaves_the_gold_alone(m):
    """"Whatever it is" means no GRADE is spared. The gold is claimed by
    double-click here rather than dragged, and a barrel either refuses each
    pile or - far worse - accepts it."""
    chest, _bin, stub = _dig()
    rows = _armed(m, chest, stub)
    check("the switch is on by default", m["TRASH_ALL_SKIP_GOLD"], True)
    serials, skipped = m["trash_all_serials"](rows)
    check("the gold is not among the attempts", 43 in serials, False)
    check("and it is counted as left alone", skipped, 1)

    m["Misc"].messages = []
    m["trash_everything"](chest, rows)
    said = " ".join(m["Misc"].messages)
    check("the press says it left it", "gold pile(s) left alone" in said,
          True)
    check("and how to change that", "TRASH_ALL_SKIP_GOLD" in said, True)
    check("no drag was ever aimed at the pile",
          [mv for mv in stub.moves if mv[0] == 43], [])

    # SWITCHED OFF, the gold goes in with everything else.
    was = m["TRASH_ALL_SKIP_GOLD"]
    try:
        m["TRASH_ALL_SKIP_GOLD"] = False
        chest2, _b2, stub2 = _dig(serial=2)
        rows2 = _armed(m, chest2, stub2)
        serials2, skipped2 = m["trash_all_serials"](rows2)
        check("switched off, the pile is attempted too", 43 in serials2,
              True)
        check("and nothing is reported as left", skipped2, 0)
    finally:
        m["TRASH_ALL_SKIP_GOLD"] = was


def test_the_final_run_is_capped(m):
    """A cap so a runaway cannot drag for an hour."""
    check("the cap is higher than a normal pull",
          m["TRASH_ALL_MAX"] > m["MAX_PULL"], True)
    chest, _bin, stub = _dig(gold=0)
    rows = _armed(m, chest, stub)
    was = m["TRASH_ALL_MAX"]
    try:
        m["TRASH_ALL_MAX"] = 2
        m["Misc"].messages = []
        tried, _refused = m["trash_everything"](chest, rows)
        check("it stops at the cap", len(tried), 2)
        check("and says why",
              any("TRASH_ALL_MAX is 2" in t for t in m["Misc"].messages),
              True)
        # THE ESTIMATE COUNTS WHAT WILL ACTUALLY BE TRIED. Taken from the
        # full list it would promise three drags and do two, which is the
        # one number anybody reads this line for.
        said = " ".join(m["Misc"].messages)
        check("and the estimate was for the capped number",
              "2 stack(s), one attempt each" in said, True)
        check("not for the whole chest",
              "3 stack(s), one attempt each" in said, False)
    finally:
        m["TRASH_ALL_MAX"] = was


def test_the_final_run_says_how_long_it_will_take(m):
    """One attempt each at MOVE_PAUSE_MS apiece is minutes on a full chest,
    and a window that goes quiet for three of them looks hung."""
    chest, _bin, stub = _dig(gold=0)
    rows = _armed(m, chest, stub)
    m["Misc"].messages = []
    m["trash_everything"](chest, rows)
    said = " ".join(m["Misc"].messages)
    check("it says how many stacks before it starts",
          "3 stack(s), one attempt each" in said, True)
    check("and roughly how long that is",
          "about %d second(s)" % ((3 * m["MOVE_PAUSE_MS"]) // 1000) in said,
          True)


def test_the_final_run_arms_when_it_would_destroy_a_keeper(m):
    """The only press here that cannot be undone, and the only one that
    ignores the grade - so it asks twice, and ONLY when something graded is
    in there."""
    chest, _bin, stub = _dig(gold=0)
    m["Items"] = stub
    m["TRASH"]["serial"] = 91
    m["TRASH"]["name"] = "a trash barrel"
    m["_trash_armed"][0] = False
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    check("it is armed by default", m["TRASH_ALL_ARM_ON_PRIZE"], True)
    m["Misc"].messages = []
    check("the first press does not go", m["trash_all_armed"](rows), False)
    said = " ".join(m["Misc"].messages)
    check("it says what it would destroy", "would DESTROY" in said, True)
    check("naming the relic", "a kryss" in said, True)
    check("and how to go ahead", "again to go ahead" in said, True)
    check("nothing was dragged", stub.moves, [])

    check("the second press goes", m["trash_all_armed"](rows), True)
    check("and it is no longer armed", m["_trash_armed"][0], False)

    # NOTHING GRADED: it goes on the first press, which is the case this
    # button is actually for.
    plain = FakeItem(3, 0x0E7C, container=True, props=["a chest"])
    plain.Contains = [FakeItem(50, 0x1F03, props=["a robe"])]
    m["Items"] = StubItems([plain, _bin])
    m["_trash_armed"][0] = False
    counted, _stats = m["count_container"](plain)
    check("a chest of nothing graded goes straight away",
          m["trash_all_armed"](m["sort_rows"](counted)), True)
    check("without arming anything", m["_trash_armed"][0], False)

    # A KEEPER THAT IS NOT A PRIZE STILL ARMS IT. Every other case here
    # uses a relic, which is a prize as well - so asking the prize question
    # instead of the keeper one would destroy a Blessed sash without a word
    # and nothing would have noticed.
    sash = FakeItem(5, 0x0E7C, container=True, props=["a chest"])
    sash.Contains = [FakeItem(52, 0x1F03, props=["a sash", "Blessed"])]
    m["Items"] = StubItems([sash, _bin])
    m["_trash_armed"][0] = False
    counted, _stats = m["count_container"](sash)
    sash_rows = m["sort_rows"](counted)
    check("the sash is a keeper and not a prize",
          (m["is_keeper"](sash_rows[0]), m["is_prize"](sash_rows[0])),
          (True, False))
    m["Misc"].messages = []
    check("and it arms the run all the same",
          m["trash_all_armed"](sash_rows), False)
    check("naming the sash",
          any("a sash" in t for t in m["Misc"].messages), True)

    # A NOTE IS NOT WORTH ASKING ABOUT - it is exactly what the bin is for.
    noted = FakeItem(4, 0x0E7C, container=True, props=["a chest"])
    noted.Contains = [FakeItem(51, 0x0F51, props=["a dagger",
                                                  "Minor Magic Item"])]
    m["Items"] = StubItems([noted, _bin])
    m["_trash_armed"][0] = False
    counted, _stats = m["count_container"](noted)
    check("a Minor Magic Item does not arm it",
          m["trash_all_armed"](m["sort_rows"](counted)), True)

    was = m["TRASH_ALL_ARM_ON_PRIZE"]
    try:
        m["TRASH_ALL_ARM_ON_PRIZE"] = False
        m["_trash_armed"][0] = False
        check("switched off, a relic does not stop it",
              m["trash_all_armed"](rows), True)
    finally:
        m["TRASH_ALL_ARM_ON_PRIZE"] = was


def test_any_other_press_calls_off_an_armed_final_run(m):
    """The warning promises this, so it has to be true: without it the
    arming would outlive a sort or a page turn and a later stray press
    would fire it."""
    m["_trash_armed"][0] = True
    check("disarming reports that it was armed", m["disarm_trash_all"](),
          True)
    check("and it is off now", m["_trash_armed"][0], False)
    check("disarming again reports nothing to do",
          m["disarm_trash_all"](), False)

    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = seg(src, "    while True:")
    check("the loop disarms on any other press",
          "if button != BTN_TRASHALL and disarm_trash_all():" in loop, True)
    # BEFORE ANY BRANCH ACTS, or a press could do its own job and leave the
    # run armed behind it.
    check("before the close branch",
          0 <= where(loop, "disarm_trash_all()")
          < where(loop, "if button in (BTN_CLOSE, BTN_DISMISSED):", -2),
          True)


def test_the_final_run_needs_a_bin_and_moving_switched_on(m):
    chest, _bin, stub = _dig(gold=0)
    rows = _armed(m, chest, stub)

    m["TRASH"]["serial"] = 0
    m["TRASH"]["name"] = ""
    check("no bin set, nothing moves",
          m["trash_everything"](chest, rows), ([], []))
    check("and really nothing", stub.moves, [])

    m["TRASH"]["serial"] = 91
    m["TRASH"]["name"] = "a trash barrel"
    was = m["MOVE_ENABLED"]
    try:
        m["MOVE_ENABLED"] = False
        m["Misc"].messages = []
        check("moving switched off, nothing moves",
              m["trash_everything"](chest, rows), ([], []))
        check("and it says why",
              any("MOVE_ENABLED" in t for t in m["Misc"].messages), True)
        check("still nothing dragged", stub.moves, [])
    finally:
        m["MOVE_ENABLED"] = was


def test_the_final_run_button_is_on_the_looting_row(m):
    ids = [bid for bid, _caption in m["LOOT_BUTTONS"]]
    check("the button is in the row", m["BTN_TRASHALL"] in ids, True)
    captions = dict(m["LOOT_BUTTONS"])
    check("and says what it is", captions.get(m["BTN_TRASHALL"]),
          "Final trash run")
    check("its id clashes with nothing",
          len(set(ids)), len(ids))

    # IT IS A LOOTING PRESS, so the loop recounts after it like the rest.
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = seg(src, "    while True:")
    check("it is in the looting set",
          "BTN_TRASHALL" in seg(loop, "loots = (button in (",
                                "or button >= BTN_ROW_BASE"), True)

    # AND IT IS DRAWN, inside the panel, wherever the row wraps to.
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [FakeItem(30, 0x0F51, props=["a dagger"])]
    m["Items"] = StubItems([chest])
    gumps = StubGumps()
    m["Gumps"] = gumps
    counted, stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    m["draw"](rows, stats, 0, "total", "a chest")
    drawn = [c for c in gumps.calls
             if c[0] == "button" and c[5] == m["BTN_TRASHALL"]]
    check("the button is drawn once", len(drawn), 1)
    labels = [c for c in gumps.calls
              if c[0] == "label" and c[4] == "Final trash run"]
    check("with its label", len(labels), 1)
    check("and the label stays inside the window",
          only_call(labels, 1, m["GUMP_WIDTH"])
          + len("Final trash run") * m["CHAR_WIDTH"]
          <= m["GUMP_WIDTH"] - m["COL_ICON"], True)


def _stone(serial, amount):
    """Rough stone as the shard sends it: the count in front of the name,
    and SINGULAR at every size - "60000 Rough Stone"."""
    return FakeItem(serial, 0x1726, hue=0x0000, amount=amount,
                    props=["%d Rough Stone" % amount, "Weight: %d Stones"
                           % amount])


def _essence(serial, what, amount=7, hue=0x0481, item_id=0x571C):
    """One essence. ONE GRAPHIC IN MANY HUES - Essence Of Order is 0x571C at
    hue 0x0481, measured off the shard."""
    name = "Essence Of %s" % what
    return FakeItem(serial, item_id, hue=hue, amount=amount,
                    props=["%d %s" % (amount, name),
                           "Weight: %d Stones" % amount])


def test_rough_stone_goes_with_the_gems(m):
    """REPORTED: "make sure rough stones and any Essence is pulled with the
    gems button, those are both important items for crafting and imbuing."
    """
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [_stone(30, 1), _stone(31, 50), _stone(32, 60000)]
    m["Items"] = StubItems([chest])
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    check("every stack size is a rough stone",
          [m["is_rough_stone"](r) for r in rows], [True])
    check("they fold into one line", len(rows), 1)
    check("with the whole total", only(rows, "total"), 60051)
    check("and the Gems button takes it", len(m["gem_rows"](rows)), 1)

    # THE GRAPHIC AND THE NAME ARE EACH ENOUGH ON THEIR OWN.
    check("the graphic alone is enough",
          m["is_rough_stone"]({"item_id": 0x1726, "name": "mystery pebble"}),
          True)
    check("and the name alone is",
          m["is_rough_stone"]({"item_id": 0x0000, "name": "rough stone"}),
          True)
    check("the plural is taken too",
          m["is_rough_stone"]({"item_id": 0, "name": "rough stones"}), True)
    check("a plain stone is not one",
          m["is_rough_stone"]({"item_id": 0x1779, "name": "a stone"}), False)
    check("and neither is a gem",
          m["is_rough_stone"]({"item_id": 0x0F13, "name": "ruby"}), False)


def test_every_essence_on_the_key_goes_with_the_gems(m):
    """The eleven the shard uses, from the owner's own key. The PREFIX is
    the test, not the list - but the list is what proves the prefix."""
    for whole in sorted(m["ESSENCE_NAMES"]):
        what = whole[len("essence of "):]
        check("%r is an essence" % whole,
              m["is_essence"]({"item_id": 0, "name": whole}), True)
        check("and the Gems button takes it",
              len(m["gem_rows"]([{"item_id": 0, "name": whole}])), 1)
        check("however it is capitalised",
              m["is_essence"]({"item_id": 0,
                               "name": "Essence Of %s" % what.title()}),
              True)
    check("the key has eleven on it", len(m["ESSENCE_NAMES"]), 11)

    # A TWELFTH IS CAUGHT ON THE DAY IT APPEARS. That is the whole reason
    # this one test is a prefix and not a whole name.
    check("an essence nobody has listed is still an essence",
          m["is_essence"]({"item_id": 0, "name": "essence of something new"}),
          True)
    check("and the list does not have to be touched for it",
          "essence of something new" in m["ESSENCE_NAMES"], False)


def test_an_essence_is_told_by_graphic_whatever_its_hue(m):
    """ONE GRAPHIC IN MANY HUES, so the hue can be no part of the test."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        _essence(30, "Order", amount=7, hue=0x0481),
        _essence(31, "Diligence", amount=240, hue=0x0021),
        _essence(32, "Singularity", amount=163, hue=0x0455),
    ]
    m["Items"] = StubItems([chest])
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    check("three hues are three lines", len(rows), 3)
    check("every one of them is an essence",
          [m["is_essence"](r) for r in rows], [True, True, True])
    check("and the Gems button takes all three",
          len(m["gem_rows"](rows)), 3)

    check("the graphic alone is enough, whatever it is called",
          m["is_essence"]({"item_id": 0x571C, "name": "unnamed thing"}),
          True)
    check("every graphic in the table counts",
          [m["is_essence"]({"item_id": gid, "name": "x"})
           for gid in m["ESSENCE_IDS"]],
          [True] * len(m["ESSENCE_IDS"]))


def test_the_essence_prefix_does_not_overreach(m):
    """Every other name test here matches the WHOLE name so that "ruby ring"
    is not a ruby. This one cannot, so it has to stop at the right place."""
    check("a word that merely starts the same is not one",
          m["is_essence"]({"item_id": 0, "name": "essences of order"}),
          False)
    check("nor is the phrase run together",
          m["is_essence"]({"item_id": 0, "name": "essenceof order"}), False)
    check("nor the two words with nothing after them",
          m["is_essence"]({"item_id": 0, "name": "essence of"}), False)
    check("and not something merely containing it",
          m["is_essence"]({"item_id": 0, "name": "bottled essence of order"}),
          False)
    check("a plain item is not an essence",
          m["is_essence"]({"item_id": 0x0F51, "name": "a dagger"}), False)
    check("nothing at all is not an essence", m["is_essence"]({}), False)


def test_the_gems_button_still_means_gems(m):
    """is_gem() answers "is this a gem" and is_gem_like() answers "does this
    press take it". Folding the two would make the first one a lie."""
    stone = {"item_id": 0x1726, "name": "rough stone"}
    essence = {"item_id": 0x571C, "name": "essence of order"}
    ruby = {"item_id": 0x0F13, "name": "ruby"}
    check("a rough stone is not a gem", m["is_gem"](stone), False)
    check("nor is an essence", m["is_gem"](essence), False)
    check("a ruby is", m["is_gem"](ruby), True)
    check("but the press takes all three",
          [m["is_gem_like"](r) for r in (stone, essence, ruby)],
          [True, True, True])
    check("and leaves a dagger",
          m["is_gem_like"]({"item_id": 0x0F51, "name": "a dagger"}), False)


def test_a_graphic_that_is_not_a_number_is_refused_not_raised(m):
    """graphic_in() is asked in the middle of a press, so a row the client
    sent oddly must answer no rather than stop the button."""
    check("a graphic that is not a number", m["graphic_in"](
        {"item_id": "eh"}, m["ESSENCE_IDS"]), False)
    check("no graphic at all",
          m["graphic_in"]({}, m["ESSENCE_IDS"]), False)
    check("no row at all", m["graphic_in"](None, m["ESSENCE_IDS"]), False)
    check("and a real one still answers yes",
          m["graphic_in"]({"item_id": 0x571C}, m["ESSENCE_IDS"]), True)


def test_the_gems_press_pulls_the_crafting_stock_end_to_end(m):
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        _stone(30, 50),
        _essence(31, "Precision", amount=175),
        gem(32, "fire ruby", 3, 0x3194),
        FakeItem(33, 0x0F51, props=["a dagger"]),
    ]
    bag = FakeItem(90, 0x0E76, container=True, props=["a bag"])
    stub = StubItems([chest, bag])
    m["Items"] = stub
    m["BAG"]["serial"] = 90
    m["BAG"]["name"] = "a bag"

    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    wanted = m["gem_rows"](rows)
    check("three lines are wanted", len(wanted), 3)
    m["take_rows"](wanted, "Gems")

    moved = sorted(mv[0] for mv in stub.moves)
    check("the stone, the essence and the ruby went", moved, [30, 31, 32])
    check("the dagger stayed", 33 in moved, False)

    counted, _stats = m["count_container"](chest)
    check("and only the dagger is left",
          [r["name"] for r in m["sort_rows"](counted)], ["a dagger"])
    check("the ruby is not left behind",
          any("ruby" in r["name"] for r in m["sort_rows"](counted)), False)


def _handled_in(loop, name):
    """Does `loop` branch on this button?

    TWO FORMS, BOTH REAL. `button == BTN_X` is one; `button in (BTN_X, ...)`
    is the other, and Close and the dismissed-window id are handled that
    way. A test that knew only the first called a real handler missing.
    """
    if ("button == %s" % name) in loop:
        return True
    for chunk in loop.split("button in (")[1:]:
        tested = chunk.split(")")[0]
        if name in [part.strip() for part in tested.split(",")]:
            return True
    return False


def _button_names(m):
    """{id: "BTN_WHATEVER"} for every button constant in the script."""
    out = {}
    for name, value in m.items():
        if name.startswith("BTN_") and isinstance(value, int):
            out.setdefault(value, name)
    return out


def test_every_looting_button_has_a_branch_in_the_loop(m):
    """REPORTED IN GAME: "when trying to use final trash run, i get the
    following error" - "That row is not on this page any more - recounting."

    BTN_TRASHALL was in the tuple of presses that LOOT, so the loop recounted
    after it, and it had no branch of its own. It fell through the elif chain
    to the row-button handler, which worked out 17 - 100 = -83, failed the
    range check and said the row was gone. The press did nothing but recount.

    WRITTEN FOR EVERY BUTTON, not for that one: the next button added without
    a branch fails here rather than in game.
    """
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = seg(src, "    while True:")
    names = _button_names(m)

    missing = []
    for bid, caption in m["LOOT_BUTTONS"]:
        name = names.get(bid)
        if name is None or not _handled_in(loop, name):
            missing.append(caption)
    check("every looting button is handled somewhere in the loop",
          missing, [])

    # AND NONE OF THEM CAN BE READ AS A ROW. The row handler is the `else`
    # at the bottom of that chain, and it takes anything that reaches it.
    clashes = [caption for bid, caption in m["LOOT_BUTTONS"]
               if bid >= m["BTN_ROW_BASE"]]
    check("no looting button sits in the row-button range", clashes, [])

    # THE HELPER HAS TO BE ABLE TO FAIL. It reads source text, so a
    # version that answered yes to everything would hide exactly the bug
    # this test exists for.
    check("a button nothing branches on is reported",
          _handled_in(loop, "BTN_NOT_A_REAL_BUTTON"), False)
    check("an equality branch is found",
          _handled_in(loop, "BTN_SORT"), True)
    check("and a membership branch is found",
          _handled_in(loop, "BTN_DISMISSED"), True)

    # EVERY BUTTON THE WINDOW DRAWS, not only the looting row.
    for name in ("BTN_CLOSE", "BTN_PREV", "BTN_NEXT", "BTN_SORT",
                 "BTN_REFRESH", "BTN_MODE", "BTN_CORPSE"):
        check("%s is handled" % name, _handled_in(loop, name), True)


def test_the_final_run_press_actually_runs_it(m):
    """The seam itself, named: the branch has to call the thing."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    loop = seg(src, "    while True:")
    branch = branch_of(loop, "elif button == BTN_TRASHALL:", 12)

    check("the branch exists at all", branch != "", True)
    check("it runs the final trash run",
          "trash_everything(container, rows)" in branch, True)
    check("it asks the arming first",
          0 <= where(branch, "trash_all_armed")
          < where(branch, "trash_everything(", -2), True)
    # AN ARMED PRESS MUST NOT FALL THROUGH TO THE RECOUNT. Nothing moved,
    # and a recount would print the whole report between the warning and
    # the press that answers it.
    check("an armed press goes straight back to the window",
          "continue" in branch, True)
    check("and it sits before the row-button handler",
          0 <= where(loop, "elif button == BTN_TRASHALL:")
          < where(loop, "# A ROW BUTTON, read against the page", -2), True)


def test_no_button_id_is_used_twice(m):
    """Two buttons sharing an id means one of them silently does the other's
    job - which is the same class of fault as having no branch at all."""
    ids = {}
    for name, value in sorted(m.items()):
        if name.startswith("BTN_") and isinstance(value, int):
            ids.setdefault(value, []).append(name)
    shared = dict((value, names) for value, names in ids.items()
                  if len(names) > 1)
    check("every button constant has an id of its own", shared, {})


def test_the_one_press_takes_all_four_kinds(m):
    """Gems - rough stone and essence included - reagents and scrolls are
    dragged; the gold is claimed instead."""
    chest = FakeItem(1, 0x0E7C, container=True, props=["a chest"])
    chest.Contains = [
        gem(10, "fire ruby", 3, 0x3194),
        FakeItem(11, 0x0F7A, amount=20, props=["20 black pearl"]),
        FakeItem(12, 0x1F60, props=["Gate Travel"]),
        _stone(13, 40),
        _essence(14, "Diligence", amount=240),
        FakeItem(15, 0x0EED, amount=900, props=["900 gold coins"]),
        FakeItem(16, 0x0F51, props=["a dagger"]),
    ]
    m["Items"] = StubItems([chest])
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)
    wanted = m["haul_rows"](rows)
    names = sorted(r["name"] for r in wanted)
    check("the gem goes", "fire rubies" in names or "fire ruby" in names,
          True)
    check("five lines are dragged", len(wanted), 5)
    check("the dagger is not one of them",
          [r for r in wanted if "dagger" in r["name"]], [])

    # THE GOLD IS NOT DRAGGED. A pile is too heavy for a bag here, so a
    # drag moves nothing, counts as a row handled and leaves it behind.
    check("and neither is the gold",
          [r for r in wanted if m["is_gold"](r)], [])
    check("though the gold row is in the chest",
          len([r for r in rows if m["is_gold"](r)]), 1)


def test_the_one_press_claims_the_gold_then_drags(m):
    chest, bag, items = _loot_world(m)
    counted, _stats = m["count_container"](chest)
    rows = m["sort_rows"](counted)

    m["Target"] = StubTarget(2)
    m["ask_for_bag"]()
    items.opened = []
    claimed = m["claim_gold_first"](rows)
    check("the piles are claimed by double-click", claimed >= 1, True)
    check("and nothing was dragged to do it",
          [mv for mv in items.moves if mv[0] == 10 or mv[0] == 11], [])

    moved, _touched = m["take_rows"](m["haul_rows"](rows),
                                     "Gold + supplies")
    check("then the rest is dragged", moved >= 1, True)
    check("no drag was ever aimed at a gold pile",
          [mv for mv in items.moves
           if m["is_gold"]({"item_id": 0x0EED})
           and getattr(items.world.get(mv[0]), "ItemID", 0) == 0x0EED], [])


def test_an_empty_chest_says_so_once(m):
    """"No gold, gems, reagents or scrolls in it" after claiming four piles
    reads as a broken button, so it is said only when there was nothing."""
    with open(SCRIPT, encoding="utf-8") as fh:
        src = fh.read().replace("\r\n", "\n")
    branch = branch_of(seg(src, "    while True:"),
                       "if button == BTN_HAUL:", 12)
    check("the message is there", "No gold, gems, reagents or scrolls"
          in branch, True)
    check("it is reached only when nothing was claimed",
          "elif not claimed:" in branch, True)
    check("and the drag comes first",
          0 <= where(branch, "if wanted:")
          < where(branch, "elif not claimed:", -2), True)


def main():
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        env = load_script()
        try:
            fn(env)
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
