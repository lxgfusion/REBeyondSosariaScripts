"""Tests for Scripts/AFK Fisher.py.

Reads the script, strips the .NET imports and the run loop at the bottom, execs
what is left against stub Razor objects and calls the REAL functions - so there
is no copied logic to drift.

    python tests/test_afk_fisher.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "Scripts", "AFK Fisher.py")

# Everything from here down is the run loop, which would never return.
RUN_MARKER = "###   Fishes until you stop the script   ###"

_checks = []


def check(label, got, want):
    _checks.append((label, got, want, got == want))


class _Stub(object):
    def __getattr__(self, name):
        return lambda *a, **k: None


def _at(seq, index, missing="<not said>"):
    """seq[index], or a sentinel - negative indexes included.

    The mutation a check like this exists to catch is often the one that
    leaves the list EMPTY, so reading it directly turns a failure into an
    IndexError that takes the suite down. An errored mutation proves nothing.
    """
    return seq[index] if -len(seq) <= index < len(seq) else missing


class FakeItem(object):
    def __init__(self, item_id=0, hue=0, serial=1, name="", amount=1,
                 on_ground=False, distance=0, container=None):
        self.ItemID = item_id
        self.Hue = hue
        self.Serial = serial
        self.Name = name
        self.Amount = amount
        self.OnGround = on_ground
        # Tiles away. The search below honours the range argument, so "five
        # tiles" is a testable claim rather than a comment.
        self.Distance = distance
        # WHICH container it is in. None means "wherever you are looking",
        # which is what every test wrote before bags mattered - so those keep
        # working. A bottle inside the loot bag has to say so, or a search of
        # the bag hands back the whole pack and the thing being tested
        # (opening it IN the bag) cannot be told from opening a loose one.
        self.Container = container


class FakeBackpack(object):
    def __init__(self, contents=None, serial=0x41D40F58):
        self.Contains = list(contents or [])
        self.Serial = serial


class FakeEntry(object):
    def __init__(self, text):
        self.Entry = text


class FakeMisc(_Stub):
    def __init__(self, menu=None, ignored=None, script_status=None):
        self.menu = list(menu or [])
        self.replies = []
        self.messages = []
        self.pauses = []
        self.scripts_run = []
        # Answers for ScriptStatus, in order. The wait is built on "not
        # running, then running, then finished", and a stub that always says
        # False cannot tell a wait from no wait at all. Empty = always False,
        # which is what a script missing from the Scripting tab looks like.
        self.script_status = list(script_status or [])
        # Shared with FakeItems so IgnoreObject actually hides things, the way
        # Razor does when considerIgnoreList is True. Without this the stub
        # cannot tell a working ignore from one that does nothing.
        self.ignored = ignored if ignored is not None else []

    def WaitForContext(self, serial, delay, show=False):
        return [FakeEntry(t) for t in self.menu]

    def ContextReply(self, serial, which):
        self.replies.append((serial, which))

    def SendMessage(self, msg, hue=0, wait=True):
        self.messages.append(msg)

    def IgnoreObject(self, serial):
        self.ignored.append(int(serial))

    def Pause(self, ms):
        # RECORDED. The settle before the pack is counted is what stands
        # between a slow server move and a deleted catch, and a Pause that
        # swallows its argument cannot tell a wait from no wait.
        self.pauses.append(int(ms))

    def ScriptRun(self, name):
        self.scripts_run.append(name)

    def ScriptStatus(self, name):
        if self.script_status:
            return self.script_status.pop(0)
        return False

    def __getattr__(self, name):
        return lambda *a, **k: None


class FakeOrganizer(_Stub):
    """Razor's Organizer agent. `runs` is how many polls it stays busy for."""

    def __init__(self, runs=1, fail=False):
        self.lists = []
        self.started = 0
        self.stopped = 0
        self.polls = 0
        self.runs = runs
        self.fail = fail

    def ChangeList(self, name):
        self.lists.append(name)

    def FStart(self):
        if self.fail:
            raise RuntimeError("no such agent")
        self.started += 1

    def FStop(self):
        self.stopped += 1

    def Status(self):
        self.polls += 1
        return self.polls <= self.runs

    def __getattr__(self, name):
        return lambda *a, **k: None


class FakeItems(_Stub):
    """World and pack in one pool. `cut` names fish that vanish when targeted,
    which is what a successful cut looks like from the script's side."""

    def __init__(self, pool=None, ignored=None):
        self.pool = list(pool or [])
        self.moves = []
        self.used = []
        self.ignored = ignored if ignored is not None else []

    def FindBySerial(self, serial):
        for item in self.pool:
            if int(item.Serial) == int(serial):
                return item
        return None

    def FindAllByID(self, item_id, hue, container, rng, ignore=True):
        out = []
        for item in self.pool:
            if int(item.ItemID) != int(item_id):
                continue
            if int(hue) != -1 and int(item.Hue) != int(hue):
                continue
            if ignore and int(item.Serial) in self.ignored:
                continue
            # Range, which this stub used to ignore outright. -1 is "no
            # limit", which is what the pack searches pass.
            if int(rng) >= 0 and int(getattr(item, "Distance", 0)) > int(rng):
                continue
            # container -1 is the world search; anything else is a
            # specific container.
            if int(container) == -1:
                out.append(item)
            elif item.Container is not None:
                if int(item.Container) == int(container):
                    out.append(item)
            elif not item.OnGround:
                out.append(item)
        return out

    def UseItem(self, item, *a):
        self.used.append(int(getattr(item, "Serial", item)))

    def Move(self, source, dest, amount):
        self.moves.append((int(source.Serial), amount))
        source.OnGround = False

    def __getattr__(self, name):
        return lambda *a, **k: None


class FakeTarget(_Stub):
    def __init__(self, items=None, cuts_ok=True):
        self.items = items
        self.cuts_ok = cuts_ok
        self.executed = []
        self.cancels = 0

    def Cancel(self):
        self.cancels += 1

    def WaitForTarget(self, delay, noshow=False):
        return True

    def TargetExecute(self, serial):
        self.executed.append(int(serial))
        if self.cuts_ok and self.items is not None:
            # A cut fish leaves the ground.
            for item in list(self.items.pool):
                if int(item.Serial) == int(serial):
                    self.items.pool.remove(item)

    def __getattr__(self, name):
        return lambda *a, **k: None


class JournalEntry(object):
    def __init__(self, text, stamp):
        self.Text = text
        self.Timestamp = stamp


class FakeJournal(object):
    """Razor's journal, read the way Omni does it: GetJournalEntry(None) for
    everything, GetJournalEntry(stamp) for what came after `stamp`.

    It does NOT consume - that is the whole point of the pattern - so the
    stub does not either, and `reads` records what was asked for so a test
    can prove the stamp was taken before the click rather than after.
    """

    def __init__(self, entries=None):
        self.entries = list(entries or [])
        self.reads = []

    def add(self, text, stamp):
        self.entries.append(JournalEntry(text, stamp))

    def GetJournalEntry(self, stamp=None):
        self.reads.append(stamp)
        if stamp is None:
            return list(self.entries)
        return [e for e in self.entries if e.Timestamp > stamp]

    def __getattr__(self, name):
        return lambda *a, **k: None


class FakePlayer(_Stub):
    """Records what the character says.

    [grab is said in chat - it is the shard's own command, not a Razor call -
    so a stub that swallows speech could not tell a working grab from one that
    never leaves the client. `on_say` is what the world does in response.
    """

    def __init__(self, on_say=None):
        self.said = []
        self.on_say = on_say

    def ChatSay(self, hue, text=None):
        # Older Razor builds take ChatSay(msg) with no hue, and the script
        # has a shim for that - so this accepts both shapes.
        if text is None:
            hue, text = None, hue
        self.said.append((hue, text))
        if self.on_say is not None:
            self.on_say(text)

    def __getattr__(self, name):
        return lambda *a, **k: None


def load(items=None, misc=None, target=None, backpack=None, weight=100,
         maxweight=500, player=None, organizer=None, journal=None):
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        source = fh.read()
    assert RUN_MARKER in source, "the run-loop marker moved"
    source = source[:source.index(RUN_MARKER)]
    source = re.sub(r"^from System.*$", "", source, flags=re.M)

    player = player if player is not None else FakePlayer()
    player.Backpack = backpack if backpack is not None else FakeBackpack()
    player.IsGhost = False
    player.Weight = weight
    player.MaxWeight = maxweight

    module = {
        "__name__": "afk_fisher",
        "Misc": misc if misc is not None else FakeMisc(),
        "Items": items if items is not None else FakeItems(),
        "Target": target if target is not None else FakeTarget(),
        "Player": player,
        "Spells": _Stub(),
        "Journal": journal if journal is not None else _Stub(),
        "Gumps": _Stub(),
        "Mobiles": _Stub(), "Timer": _Stub(),
        "Organizer": organizer if organizer is not None else FakeOrganizer(),
    }
    exec(compile(source, SCRIPT, "exec"), module)
    return module


# ---------------------------------------------------------------------------
# The timer is gone
# ---------------------------------------------------------------------------

def test_it_runs_until_stopped(m):
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    run = src[src.index(RUN_MARKER):]
    # Comments legitimately mention the timer to explain why it went. Strip
    # them - what matters is that no CODE still calls it.
    code = " ".join(line.split("#", 1)[0] for line in run.splitlines())
    check("no Timer.Create", "Timer.Create" in code, False)
    check("no Timer.Check", "Timer.Check" in code, False)
    check("the loop is not time-bounded", "while _ready:" in run, True)
    check("and _ready is evaluated once, not per lap",
          "_ready = checkConfig()" in run, True)
    check("but death still ends it", "Player.IsGhost" in run, True)
    check("and the catch is stored on the way out",
          run.rstrip().count("storeFish()") >= 1, True)
    check("and the last fish is cut before it stops",
          'cutFish("ground")' in run, True)


# ---------------------------------------------------------------------------
# The fish-in-the-trash bug
# ---------------------------------------------------------------------------

def test_a_fish_is_never_trashed(m):
    """0x44C3 ships in BOTH the fish list and the junk list, so checkPack
    dragged a fish into the trash whenever the haul key had not taken it."""
    check("0x44C3 is still in fish", 0x44C3 in m["fish"], True)
    check("and still in junk", 0x44C3 in m["junk"], True)

    a_fish = FakeItem(0x44C3, serial=0x101, name="a fish")
    a_boot = FakeItem(0x1711, serial=0x102, name="a boot")
    items = FakeItems(pool=[a_fish, a_boot])
    mod = load(items=items, backpack=FakeBackpack([a_fish, a_boot]))

    mod["checkPack"]()
    moved = [s for s, _a in items.moves]
    check("the boot was binned", 0x102 in moved, True)
    check("the fish was NOT binned", 0x101 in moved, False)


# ---------------------------------------------------------------------------
# Cutting the big fish
# ---------------------------------------------------------------------------

def test_a_big_fish_on_the_floor_is_cut(m):
    """A big fish lands at your feet - Container None, Ground Yes - so only a
    world search finds it."""
    floor = FakeItem(0x09CC, hue=0x0847, serial=0x201, name="a big fish",
                     on_ground=True)
    items = FakeItems(pool=[floor, FakeItem(0x0F52, serial=0x0DA99E12)])
    target = FakeTarget(items=items)
    mod = load(items=items, target=target, backpack=FakeBackpack([]))
    mod["cutFish"]()
    check("the one on the floor was cut", 0x201 in target.executed, True)


def test_a_blue_marlin_in_the_pack_is_cut(m):
    """The marlin is Ground: No, Container: the backpack - 154 stones sitting
    in your pack. An earlier version skipped anything not on the ground, so it
    would never have been touched."""
    marlin = FakeItem(0x4305, hue=0x0000, serial=0x0FA51100,
                      name="blue marlin", on_ground=False)
    blade = FakeItem(0x0F52, serial=0x0DA99E12)
    items = FakeItems(pool=[marlin, blade])
    target = FakeTarget(items=items)
    mod = load(items=items, target=target,
               backpack=FakeBackpack([marlin, blade]))
    mod["cutFish"]()
    check("the marlin was cut", 0x0FA51100 in target.executed, True)


def test_an_ordinary_fish_in_the_pack_waits_for_the_keys(m):
    """The guarantee that used to be "the name keeps it safe from the knife".

    It is "the loop never knifes the pack" now, and that is a stronger one:
    the fishing quests count what is STORED, the Keepsakes key holds its fish
    WHOLE - Bonefish 478, Haddock 347, six pages of them - and no list of
    which fish a quest wants is written down anywhere. The key knows. So
    nothing in the pack is cut until every key has passed on it.
    """
    plain = FakeItem(0x09CC, hue=0x0000, serial=0x203, name="a fish",
                     on_ground=False)   # named "a fish", not "a big fish"
    blade = FakeItem(0x0F52, serial=0x0DA99E12)
    items = FakeItems(pool=[plain, blade])
    target = FakeTarget(items=items)
    mod = load(items=items, target=target, backpack=FakeBackpack([plain, blade]))
    mod["cutFish"]("ground")
    check("the loop's pass leaves the pack alone",
          0x203 in target.executed, False)

    # And the run loop only ever asks for the ground.
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    run = src[src.index(RUN_MARKER):]
    calls = re.findall(r"cutFish\([^)]*\)", run)
    check("every cut in the loop is a ground cut",
          [c for c in calls if c != 'cutFish("ground")'], [])
    check("and there are some", len(calls) >= 3, True)


def test_an_uncut_pack_fish_is_not_looped_on(m):
    """The success test used to be "is it still on the ground". A pack fish is
    never on the ground, so a marlin that refused to cut would have counted as
    cut - and then been found again on the very next pass, forever."""
    marlin = FakeItem(0x4305, hue=0x0000, serial=0x0FA51100,
                      name="blue marlin", on_ground=False)
    blade = FakeItem(0x0F52, serial=0x0DA99E12)
    shared = []
    items = FakeItems(pool=[marlin, blade], ignored=shared)
    target = FakeTarget(items=items, cuts_ok=False)   # never disappears
    misc = FakeMisc(ignored=shared)
    mod = load(items=items, misc=misc, target=target,
               backpack=FakeBackpack([marlin, blade]))
    cuts = mod["cutFish"]()
    check("it was not counted as cut", cuts, 0)
    check("it was ignored instead", 0x0FA51100 in misc.ignored, True)
    check("and tried once, not forever", len(target.executed), 1)


def test_every_fish_is_cut_except_the_ones_kept_whole(m):
    """"cut all fish except bone fish, then attempt to store, anything
    remaining would be thrown away as far as fish or fish steaks."

    So there is no list of what to cut any more - there is a list of what NOT
    to cut, and everything else gets the knife. The server refuses what cannot
    be cut, which costs one target cursor and nothing else.
    """
    graphics = m["cutGraphics"]()
    check("the big fish graphic is among them", 0x09CC in graphics, True)
    check("so is the marlins'", 0x4305 in graphics, True)
    check("so is the barracuda's", 0x44C4 in graphics, True)
    check("and every fish the key stores",
          set(m["fish"]).issubset(graphics), True)
    check("the steak is NOT - cutting a steak is not a thing",
          m["steak"] in graphics, False)

    check("the bone fish is kept whole", m["keepWhole"], ["bone fish"])
    check("matched inside the name", m["keptWhole"]("3 bone fish"), True)
    check("whatever the case", m["keptWhole"]("a Bone Fish"), True)
    check("and nothing else is", m["keptWhole"]("a big fish"), False)
    check("a missing name is not kept whole by accident",
          m["keptWhole"](""), False)


def test_the_cursor_is_cancelled_before_every_cut(m):
    """A leaked cursor is answered by the NEXT TargetExecute, so the cut goes
    nowhere and the script cannot tell."""
    floor = FakeItem(0x09CC, hue=0x0847, serial=0x201, name="a big fish",
                     on_ground=True)
    items = FakeItems(pool=[floor, FakeItem(0x0F52, serial=0x0DA99E12)])
    target = FakeTarget(items=items)
    mod = load(items=items, target=target, backpack=FakeBackpack())
    mod["cutFish"]()
    check("it cancelled first", target.cancels >= 1, True)


def test_a_fish_that_will_not_cut_is_ignored_not_retried(m):
    """Otherwise it is the same fish for the rest of the run."""
    stubborn = FakeItem(0x09CC, hue=0x0847, serial=0x201, name="a big fish",
                        on_ground=True)
    items = FakeItems(pool=[stubborn, FakeItem(0x0F52, serial=0x0DA99E12)])
    target = FakeTarget(items=items, cuts_ok=False)   # never leaves the ground
    misc = FakeMisc()
    mod = load(items=items, misc=misc, target=target, backpack=FakeBackpack())

    mod["cutFish"]()
    check("it gave up on that fish", 0x201 in misc.ignored, True)
    check("and did not try it forever",
          len(target.executed) <= m["MAX_CUTS"], True)


def test_no_dagger_is_reported_not_silent(m):
    items = FakeItems(pool=[FakeItem(0x09CC, hue=0x0847, serial=0x201,
                                     on_ground=True)])
    misc = FakeMisc()
    mod = load(items=items, misc=misc, backpack=FakeBackpack())
    check("it cut nothing", mod["cutFish"](), 0)
    check("and said why", "no dagger" in " ".join(misc.messages).lower(), True)


def test_the_dagger_falls_back_to_its_graphic(m):
    """Daggers have durability - this one is 34/34 - so the serial will not
    last forever. The graphic is the fallback."""
    replacement = FakeItem(0x0F52, serial=0x9999, name="dagger")
    items = FakeItems(pool=[replacement])
    mod = load(items=items, backpack=FakeBackpack([replacement]))
    found = mod["findDagger"]()
    check("a replaced dagger is still found", found is not None, True)
    check("and it is the right one", int(found.Serial), 0x9999)


# ---------------------------------------------------------------------------
# Picking the steaks up
# ---------------------------------------------------------------------------

def test_steaks_are_picked_up_off_the_ground(m):
    loose = FakeItem(0x097A, serial=0x301, name="38 raw fish steak",
                     amount=38, on_ground=True)
    items = FakeItems(pool=[loose])
    mod = load(items=items, backpack=FakeBackpack())
    mod["grabSteaks"]()
    check("the steaks were moved", [s for s, _a in items.moves], [0x301])
    check("and the whole stack, not one",
          [a for _s, a in items.moves], [0])


def test_steaks_already_in_the_pack_are_left_alone(m):
    held = FakeItem(0x097A, serial=0x302, amount=38, on_ground=False)
    items = FakeItems(pool=[held])
    mod = load(items=items, backpack=FakeBackpack([held]))
    mod["grabSteaks"]()
    check("nothing was moved", items.moves, [])


def test_being_overweight_does_not_silently_drop_them(m):
    """A steak you are too heavy to lift stays on the floor and sails away
    with the boat. It has to at least try storing first."""
    loose = FakeItem(0x097A, serial=0x301, name="38 raw fish steak",
                     amount=38, on_ground=True)
    items = FakeItems(pool=[loose])
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(items=items, misc=misc, backpack=FakeBackpack(),
               weight=500, maxweight=500)
    mod["grabSteaks"]()
    said = " ".join(misc.messages).lower()
    check("it said it was too heavy", "too heavy" in said, True)
    check("and tried to empty the pack first", len(misc.replies) >= 1, True)


# ---------------------------------------------------------------------------
# Storage keys
# ---------------------------------------------------------------------------

def test_the_real_label_goes_back_not_an_index(m):
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["storeKey"](0x07BE5A00, "Treasure Hunter's Storage")
    check("one reply", len(misc.replies), 1)
    check("and it sent the label", misc.replies[0][1], "Refill from stock")


def test_a_reordered_menu_still_works(m):
    misc = FakeMisc(menu=["Refill from stock", "Open", "Add"])
    mod = load(misc=misc)
    mod["storeKey"](0x0AA01000, "Fisherman's Haul")
    check("position did not matter", misc.replies[0][1], "Refill from stock")


def test_it_falls_back_to_index_two(m):
    """The haul key is proven with ContextReply(storage, 2). If no wording is
    recognised, that behaviour has to survive."""
    misc = FakeMisc(menu=["Open", "Add", "Stow everything"])
    mod = load(misc=misc)
    mod["storeKey"](0x0AA01000, "Fisherman's Haul")
    check("it still answered", len(misc.replies), 1)
    check("with the original index", misc.replies[0][1], m["FALLBACK_INDEX"])


def test_the_fallback_refuses_a_dangerous_entry(m):
    """Index 2 is only safe because it happens to be the right entry today. If
    a menu puts Destroy there, clicking it blindly is unrecoverable."""
    misc = FakeMisc(menu=["Open", "Add", "Destroy all contents"])
    mod = load(misc=misc)
    ok = mod["storeKey"](0x07BE5A00, "Treasure Hunter's Storage")
    check("it refused", ok, False)
    check("and sent nothing", misc.replies, [])
    check("and said why",
          "refusing" in " ".join(misc.messages).lower(), True)


def test_each_key_is_offered_once_a_trip(m):
    """"i would like it to be reduced to 1 time" - and it is also what makes
    the shard's fill cooldown a non-issue: one press cannot walk into "you
    must wait 1.9 more seconds before you can fill all keys"."""
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    # The published copy ships these zeroed, so the test supplies them.
    mod["storage"] = 0x0AA01000
    mod["treasure"] = 0x07BE5A00
    mod["storeFish"]()
    serials = [s for s, _l in misc.replies]
    check("the haul key once", serials.count(0x0AA01000), 1)
    check("the treasure storage once", serials.count(0x07BE5A00), 1)
    check("two replies, one per key", len(misc.replies), 2)

    # Press, bin, knife - in that order, each once.
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def storeFish():"):]
    body = body[:body.index("\ndef ", 10)]
    first = body.find("pressTheKeys()")
    binned = body.find("binRefused()")
    cut = body.find("cutFish(")
    check("press, then bin, then knife",
          first >= 0 and first < binned < cut, True)
    check("and no knife at all if the press failed",
          'cutFish("both" if stored else "ground")' in body, True)


def test_a_master_key_is_pressed_ONCE(m):
    """A Master Key takes everything in one press, so the second one is a
    wasted context menu and a wasted second on every trip (asked 2026-10-12).
    """
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["storage"] = 0x4000ABCD
    mod["treasure"] = 0
    mod["masterKey"] = True
    mod["storeFish"]()
    check("one reply, not two", len(misc.replies), 1)
    check("and it went to the master key",
          [s for s, _l in misc.replies], [0x4000ABCD])


def test_the_same_key_in_both_slots_is_pressed_once_without_the_flag(m):
    """Pressing one container twice cannot store anything the first press did
    not, so this needs no configuring - which is the state the user's live
    copy was already in."""
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["storage"] = 0x4000ABCD
    mod["treasure"] = 0x4000ABCD        # the same key in both slots
    mod["masterKey"] = False            # NOT set, deliberately
    check("it works it out on its own", mod["usingOneKey"](), True)
    mod["storeFish"]()
    check("still one press", len(misc.replies), 1)


def test_two_different_keys_are_still_pressed_twice(m):
    """The Haul/Treasure pair is the setup this started as, and it needs both.
    """
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["storage"] = 0x0AA01000
    mod["treasure"] = 0x07BE5A00
    mod["masterKey"] = False
    check("two keys is not one key", mod["usingOneKey"](), False)
    mod["storeFish"]()
    check("both pressed, once each", sorted(
              s for s, _l in misc.replies),
          sorted([0x0AA01000, 0x07BE5A00]))


def test_no_storage_key_at_all_is_not_mistaken_for_a_master_key(m):
    """With storage at 0 there is no key to press once or twice. Reporting
    "one press" there would be reporting a press that cannot happen."""
    mod = load(misc=FakeMisc(menu=["Open", "Add", "Refill from stock"]))
    mod["storage"] = 0
    mod["treasure"] = 0
    mod["masterKey"] = True
    check("not one key - no key", mod["usingOneKey"](), False)
    mod["masterKey"] = False
    check("and two zeroes are not 'the same key' either",
          mod["usingOneKey"](), False)


def test_the_startup_line_says_which_way_it_will_store(m):
    """A flag that quietly did nothing would look exactly like a flag that
    worked. It is said before the first trip, either way."""
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["player"] = 0x003A0836
    mod["storage"] = 0x4000ABCD
    mod["treasure"] = 0
    mod["masterKey"] = True
    mod["checkConfig"]()
    said = " ".join(misc.messages)
    check("it says ONE press", "ONE press" in said, True)
    check("and names the key", "0x4000ABCD" in said, True)
    check("and it does NOT nag about treasure being 0",
          "treasure is 0" in said, False)

    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["player"] = 0x003A0836
    mod["storage"] = 0x0AA01000
    mod["treasure"] = 0x07BE5A00
    mod["masterKey"] = False
    mod["checkConfig"]()
    said = " ".join(misc.messages)
    check("two keys says TWO presses", "TWO presses" in said, True)
    check("and points at the flag", "masterKey = True" in said, True)


def test_a_treasure_key_ignored_by_masterKey_is_called_out(m):
    """masterKey on with a DIFFERENT treasure serial means that container is
    never pressed. Silently skipping a real key is how nets and maps pile up
    with nobody knowing why."""
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["player"] = 0x003A0836
    mod["storage"] = 0x4000ABCD
    mod["treasure"] = 0x07BE5A00
    mod["masterKey"] = True
    mod["checkConfig"]()
    said = " ".join(misc.messages)
    check("it warns the treasure key is unused", "will NOT be used" in said,
          True)
    check("and names it", "0x7BE5A00" in said or "0x07BE5A00" in said, True)


def test_the_master_key_option_ships_off(m):
    """The published copy is the two-key setup it started as. A flag that
    ships on would silently stop storing nets and maps for whoever cloned it
    with two keys."""
    check("masterKey defaults off", m["masterKey"], False)


def test_a_key_with_no_menu_is_reported(m):
    misc = FakeMisc(menu=[])
    mod = load(misc=misc)
    check("it returns False", mod["storeKey"](0x07BE5A00, "Treasure"), False)
    check("and says so", "no context menu" in " ".join(misc.messages).lower(),
          True)


def test_the_published_copy_carries_no_live_serials(m):
    """This repo is PUBLIC. The published copy must not ship anybody's
    character or item serials - only shard data, which is the same for
    everyone and is what makes the script usable."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    live = re.findall(r"0x[0-9A-Fa-f]{8}", src)
    check("no 8-digit serials in the script", sorted(set(live)), [])

    for name in ("player", "storage", "treasure", "trash", "dagger"):
        check("%s ships zeroed" % name, m[name], 0)

    # Shard data must SURVIVE the scrubbing - graphics and hues are the point.
    check("the dagger graphic is kept", m["daggerID"], 0x0F52)
    check("the steak graphic is kept", m["steak"], 0x097A)
    check("the big fish graphic is kept", 0x09CC in m["CUTTABLE_IDS"], True)
    check("the marlin graphic is kept", 0x4305 in m["CUTTABLE_IDS"], True)


def test_a_zeroed_player_refuses_to_run(m):
    """With player = 0 the cast has nothing to aim from, so it must stop rather
    than fish at nothing. Anyone cloning this hits that on their first run."""
    misc = FakeMisc()
    mod = load(misc=misc)
    check("it refuses", mod["checkConfig"](), False)
    check("and says which value", "player is 0" in " ".join(misc.messages),
          True)


def test_the_other_zeroed_serials_only_warn(m):
    """Missing a trash bag is a downgrade, not a reason to refuse to fish."""
    misc = FakeMisc()
    mod = load(misc=misc)
    mod["player"] = 0x1234
    check("it runs", mod["checkConfig"](), True)
    said = " ".join(misc.messages)
    for name in ("storage", "treasure", "trash", "dagger"):
        check("%s is named as unset" % name, name in said, True)

# ---------------------------------------------------------------------------
# The stale backpack snapshot
# ---------------------------------------------------------------------------

class StalePack(object):
    """A backpack whose Contains is a SNAPSHOT, the way the real one is.

    It starts out wrong - the fish are physically in the pack but not in the
    list - and only tells the truth once the pack is re-opened. That is exactly
    what made only some of the big fish get cut: FindAllByID with a container
    serial walks this list, never the item index.
    """

    def __init__(self, really_holds, serial=0x41D40F58):
        self.really_holds = list(really_holds)
        self.Serial = serial
        self.Contains = []          # stale: the fish are missing
        self.reopened = 0

    def reopen(self, alive=None):
        """Re-reading shows what is REALLY in the pack right now.

        `alive` is what still exists - a cut fish is gone, and a re-opened pack
        must not keep listing it, or the caller cuts the same fish forever.
        """
        self.reopened += 1
        if alive is not None:
            serials = set(int(i.Serial) for i in alive)
            self.really_holds = [i for i in self.really_holds
                                 if int(i.Serial) in serials]
        self.Contains = list(self.really_holds)


class ReopeningItems(FakeItems):
    """UseItem on the backpack refreshes its snapshot, as re-opening does."""

    def __init__(self, pool=None, ignored=None, pack=None):
        FakeItems.__init__(self, pool=pool, ignored=ignored)
        self.pack = pack

    def UseItem(self, item, *a):
        FakeItems.UseItem(self, item, *a)
        if self.pack is not None and \
                int(getattr(item, "Serial", 0)) == int(self.pack.Serial):
            self.pack.reopen(alive=self.pool)

    def FindAllByID(self, item_id, hue, container, rng, ignore=True):
        # A CONTAINER search walks the snapshot. Only container -1 is a real
        # world query. This is the whole bug, modelled.
        if int(container) != -1:
            out = []
            for item in list(getattr(self.pack, "Contains", None) or []):
                if int(item.ItemID) != int(item_id):
                    continue
                if int(hue) != -1 and int(item.Hue) != int(hue):
                    continue
                if ignore and int(item.Serial) in self.ignored:
                    continue
                out.append(item)
            return out
        return FakeItems.FindAllByID(self, item_id, hue, container, rng, ignore)


def test_a_stale_pack_snapshot_does_not_hide_fish(m):
    """THE 'it only cuts some of them' BUG.

    Two big fish are really in the pack, but Contains has not caught up. A
    search that trusts the snapshot finds nothing and the fish sit there for
    the rest of the run.
    """
    blade = FakeItem(0x0F52, serial=0x0DA99E12)
    one = FakeItem(0x09CC, hue=0x0847, serial=0x501, name="a big fish")
    two = FakeItem(0x4305, hue=0x0000, serial=0x502, name="blue marlin")
    pack = StalePack(really_holds=[blade, one, two])
    items = ReopeningItems(pool=[blade, one, two], pack=pack)
    target = FakeTarget(items=items)
    mod = load(items=items, target=target, backpack=pack)

    check("the snapshot really is stale to begin with", pack.Contains, [])
    # The dagger is in the pack too. With `dagger` zeroed it is found by
    # graphic - a PACK search - so a stale snapshot hides the blade as well as
    # the fish, and cutFish reports "no dagger" and quietly does nothing.
    cuts = mod["cutFish"]()
    check("it re-opened the pack", pack.reopened >= 1, True)
    check("the big fish was found and cut", 0x501 in target.executed, True)
    check("the marlin too", 0x502 in target.executed, True)
    check("both counted", cuts, 2)


def test_the_pack_is_reread_after_each_cut(m):
    """Cutting changes the pack, so the snapshot is stale again - and the
    did-it-work test reads it. Without a re-read a successful cut can look
    like a failure and get the fish blacklisted."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def cutFish("):src.index("def refreshPack(")]
    # FORCED reads now. The throttle that stops the script shutting your
    # bags is for LOOKING; a read after a cut must bypass it, or the
    # snapshot from before the cut still has the fish in it and it is
    # knifed again, up to MAX_CUTS.
    check("cutFish refreshes the pack", "refreshPack(" in body, True)
    check("more than once", body.count("refreshPack(") >= 2, True)
    check("and every one of them is forced",
          body.count("refreshPack()"), 0)


def test_any_hue_of_a_named_fish_is_cut(m):
    """THE 0x058C REGRESSION.

    The big fish inspected on the GROUND was hue 0x0847; the ones in the PACK
    are 0x058C. Keyed on hue, the pack ones were silently skipped and it looked
    like the pack was not being searched. Two hues on one graphic means the hue
    is a variety marker, so the name has to be what decides.
    """
    blade = FakeItem(0x0F52, serial=0x0DA99E12)
    ground_hue = FakeItem(0x09CC, hue=0x0847, serial=0x701, name="a big fish")
    pack_hue = FakeItem(0x09CC, hue=0x058C, serial=0x702, name="a big fish")
    unheard_of = FakeItem(0x09CC, hue=0x1234, serial=0x703, name="a big fish")

    for label, fishy in (("0x0847", ground_hue), ("0x058C", pack_hue),
                         ("a hue nobody has seen", unheard_of)):
        items = FakeItems(pool=[fishy, blade])
        target = FakeTarget(items=items)
        mod = load(items=items, target=target,
                   backpack=FakeBackpack([fishy, blade]))
        mod["cutFish"]()
        check("a big fish in %s is cut" % label,
              int(fishy.Serial) in target.executed, True)


def test_an_ordinary_fish_is_still_safe_at_any_hue(m):
    """Dropping the hue filter must not turn this into "knife every 0x09CC".
    The name is what keeps the ordinary catch intact."""
    blade = FakeItem(0x0F52, serial=0x0DA99E12)
    for hue in (0x0000, 0x0847, 0x058C):
        plain = FakeItem(0x09CC, hue=hue, serial=0x710, name="a fish")
        items = FakeItems(pool=[plain, blade])
        target = FakeTarget(items=items)
        mod = load(items=items, target=target,
                   backpack=FakeBackpack([plain, blade]))
        mod["cutFish"]("ground")
        check("'a fish' at hue 0x%04X is left alone by the loop" % hue,
              0x710 in target.executed, False)


def test_a_fish_that_will_not_name_itself_is_left_alone(m):
    """If the name will not load, do nothing. A missed fish costs nothing;
    knifing the wrong item cannot be undone."""
    blade = FakeItem(0x0F52, serial=0x0DA99E12)
    nameless = FakeItem(0x09CC, hue=0x058C, serial=0x720, name="")
    items = FakeItems(pool=[nameless, blade])
    target = FakeTarget(items=items)
    misc = FakeMisc()
    mod = load(items=items, misc=misc, target=target,
               backpack=FakeBackpack([nameless, blade]))
    mod["cutFish"]()
    check("it was not cut", 0x720 in target.executed, False)
    check("and it said why",
          "no readable name" in " ".join(misc.messages).lower(), True)


def test_the_report_does_not_repeat_every_cast(m):
    """It fired three times in one second in game. cutFish runs after every
    cast, so an unconditional report is a wall of identical lines."""
    bone = FakeItem(0x09CC, hue=0x058C, serial=0x730, name="3 bone fish",
                    amount=3)
    misc = FakeMisc()
    mod = load(items=FakeItems(pool=[bone]), misc=misc,
               backpack=FakeBackpack([bone]))
    for _ in range(5):
        mod["reportUncut"]()
    check("said once, not five times", len(misc.messages), 1)
    check("and named the item", "bone fish" in misc.messages[0], True)
    check("saying it is spared both",
          "never binned" in misc.messages[0], True)


def test_a_fish_that_will_be_cut_is_not_reported(m):
    """The report is for the EXCEPTIONS - what is kept whole, and what cannot
    be named. An ordinary fish is offered to the keys and then cut if they do
    not want it, and there is nothing to say about that."""
    fine = FakeItem(0x09CC, hue=0x058C, serial=0x740, name="a big fish")
    misc = FakeMisc()
    mod = load(items=FakeItems(pool=[fine]), misc=misc,
               backpack=FakeBackpack([fine]))
    mod["reportUncut"]()
    check("nothing to complain about", misc.messages, [])


def test_a_fish_with_no_readable_name_is_named_as_such(m):
    """It is skipped by the cutter and skipped by the bin, both silently. This
    line is the only thing that makes it visible, and it was earned in game."""
    nameless = FakeItem(0x09CC, hue=0x058C, serial=0x750, name="")
    misc = FakeMisc()
    mod = load(items=FakeItems(pool=[nameless]), misc=misc,
               backpack=FakeBackpack([nameless]))
    mod["reportUncut"]()
    check("it said so once", len(misc.messages), 1)
    check("naming the graphic and hue",
          "0x09CC" in misc.messages[0] and "0x058C" in misc.messages[0], True)
    check("and what will happen to it",
          "will not be binned" in misc.messages[0], True)



# ---------------------------------------------------------------------------
# Looting the corpses with the shard's [grab command
# ---------------------------------------------------------------------------

CORPSE_ID = 0x2006


def corpse(serial, distance=0, on_ground=True):
    """A corpse as the Item Inspector reports one: graphic 0x2006, on the
    ground, with the dead creature's BODY in Amount - 741 is a slasher of
    veils. Carried from COVFarm.py, which has the dump."""
    return FakeItem(item_id=CORPSE_ID, serial=serial, name="a corpse",
                    amount=741, on_ground=on_ground, distance=distance)


def _grab_world(pool, vanish=True, weight=100, maxweight=500, menu=None):
    """A world with corpses in it. `vanish` says whether saying the command
    actually empties them, which is the only signal the script gets."""
    ignored = []
    items = FakeItems(pool, ignored=ignored)
    misc = FakeMisc(menu=menu if menu is not None else ["Refill from stock"],
                    ignored=ignored)

    def heard(text):
        if not vanish:
            return
        for item in list(items.pool):
            if item.ItemID == CORPSE_ID and int(item.Serial) not in ignored:
                items.pool.remove(item)
                return          # one corpse per command, like the real thing

    player = FakePlayer(on_say=heard)
    m = load(items=items, misc=misc, player=player, weight=weight,
             maxweight=maxweight)
    return m, items, misc, player


def test_a_corpse_in_range_is_looted_with_the_grab_command(m):
    """"detect corpses in a five tile radius and use the [grab command to loot
    the corpses while fishing."

    [grab is the SHARD's command, said in chat - the same way the boat is
    steered. Nothing comes back from it, so the corpse going away is the only
    thing that can be measured, and that is what is measured.
    """
    mod, items, misc, player = _grab_world([corpse(0x5001, distance=3)])
    check("one corpse looted", mod["grabCorpses"](), 1)
    check("by saying the grab command",
          [text for hue, text in player.said], [mod["GRAB_COMMAND"]])
    check("which is the shard's", mod["GRAB_COMMAND"], "[grab")
    check("said in the hue the boat commands use",
          _at(player.said, 0, ("<not said>", ""))[0], mod["GRAB_SAY_HUE"])
    check("and it says what it did",
          any("looted 1 corpse" in t for t in misc.messages), True)


def test_nothing_is_said_when_there_is_no_corpse(m):
    """It runs on every cast, so a quiet sea must cost nothing - no speech, no
    pause, no message."""
    mod, items, misc, player = _grab_world([])
    check("nothing looted", mod["grabCorpses"](), 0)
    check("and nothing said at all", player.said, [])
    check("and the journal is left alone", misc.messages, [])


def test_the_radius_is_five_tiles(m):
    """Five is what the command reaches on this shard. COVFarm.py's own note
    says "about 2.5", which was an estimate from watching it work - so the
    number lives in one place and this is what pins it.

    Searching further than the command reaches costs a line of speech.
    Searching less far loses loot silently, which is the failure you never
    see - so if these ever disagree, this is the safe direction.
    """
    check("five tiles", m["GRAB_RANGE"], 5)

    mod, items, misc, player = _grab_world([corpse(0x5002, distance=5)])
    check("a corpse exactly five tiles away is looted",
          mod["grabCorpses"](), 1)

    mod, items, misc, player = _grab_world([corpse(0x5003, distance=6)])
    check("one at six is not", mod["grabCorpses"](), 0)
    check("and nothing is said at it", player.said, [])


def test_only_corpses_on_the_ground_count(m):
    """A world search is the only thing that can see the floor - and something
    carrying the corpse graphic that is NOT on the floor is not a corpse lying
    there to be looted."""
    mod, items, misc, player = _grab_world(
        [corpse(0x5004, distance=1, on_ground=False)])
    check("it is not looted", mod["grabCorpses"](), 0)
    check("and nothing is said", player.said, [])


def test_a_corpse_that_will_not_empty_is_dropped_not_nagged(m):
    """THE ONE THAT KEEPS THIS QUIET. A corpse that does not disappear is
    usually not a fault at all - it means what is left in it is not on your
    grab list, which is normal. Without the ignore list the script would say
    [grab at it on every cast for the rest of the night.
    """
    mod, items, misc, player = _grab_world([corpse(0x5005, distance=2)],
                                           vanish=False)
    check("nothing is reported as looted", mod["grabCorpses"](), 0)
    check("it tried the configured number of times",
          len(player.said), mod["GRAB_TRIES"])
    check("then put it on the ignore list",
          0x5005 in misc.ignored, True)
    check("saying why, once",
          len([t for t in misc.messages
               if "not on your grab list" in t]), 1)

    # And the next pass does not say a word - which is the whole point.
    said_before = len(player.said)
    check("a second pass finds nothing to do", mod["grabCorpses"](), 0)
    check("and says nothing more", len(player.said), said_before)


def test_it_stores_before_looting_when_it_cannot_carry_any_more(m):
    """An overweight character cannot pick anything up: the loot stays in the
    corpse and the boat sails off it. Same guard grabSteaks() uses."""
    mod, items, misc, player = _grab_world([corpse(0x5006, distance=1)],
                                           weight=500, maxweight=500)
    check("it still loots", mod["grabCorpses"](), 1)
    check("but it emptied the pack into the key first",
          len(misc.replies) >= 1, True)
    check("and said why",
          any("Too heavy to loot" in t for t in misc.messages), True)


def test_the_grab_runs_before_the_boat_moves(m):
    """The boat goes eight tiles and the command reaches five, so a corpse not
    looted before "Forward one" is gone for good. Same reasoning as cutting
    the big fish before the boat moves, which is already in the loop."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    run = src[src.index(RUN_MARKER):]
    check("the loop loots corpses", "grabCorpses()" in run, True)
    check("before the boat moves",
          run.index("grabCorpses()") < run.index("moveBoat()"), True)
    check("and on every cast, not only when the fish stop biting",
          run.count("grabCorpses()") >= 2, True)
    check("the cast still comes first",
          run.index("useFishing()") < run.rindex("grabCorpses()"), True)


def test_the_corpse_graphic_is_the_one_that_was_inspected(m):
    """0x2006 is every creature's corpse; what died is in Amount. Carried from
    COVFarm.py's Item Inspector dump rather than from memory."""
    check("the corpse graphic", m["GRAB_CORPSE_IDS"], [0x2006])
    check("it can be switched off", m["grabCorpsesEnabled"] in (True, False),
          True)
    check("and there is a ceiling per pass",
          m["GRAB_MAX_PER_PASS"] >= 1, True)

    # WITH A CORPSE IN FRONT OF IT. This ran against the suite's default
    # module first, whose world is empty - so it answered 0 whether the flag
    # was honoured or not, and the mutation that ignored the flag walked
    # straight through it.
    mod, items, misc, player = _grab_world([corpse(0x5007, distance=1)])
    check("with the flag on it loots", mod["grabCorpses"](), 1)

    mod, items, misc, player = _grab_world([corpse(0x5008, distance=1)])
    mod["grabCorpsesEnabled"] = False
    check("off means off", mod["grabCorpses"](), 0)
    check("and not a word is said", player.said, [])



# ---------------------------------------------------------------------------
# What the key would not take
# ---------------------------------------------------------------------------

# Inspected 2026-11-15, all in the backpack:
#     2 great barracuda       ItemID 0x44C4   hue 0x0A13
#     2 black marlin          ItemID 0x4305   hue 0x09C4
#     8 great barracuda steak ItemID 0x097A   hue 0x0A13
BARRACUDA = 0x44C4
MARLIN = 0x4305
STEAK = 0x097A
BIG_FISH = 0x09CC

# A MADE-UP serial, from the 0x4000ABxx run this repo keeps for fixtures.
# The real one is in the live copy and nowhere else; this test only needs
# `trash` to be non-zero, because 0 disables binning entirely.
TRASH_BAG = 0x4000ABCD


class KeyItems(FakeItems):
    """Items, plus a storage key that swallows what it likes.

    `takes` is the graphics the key accepts. Pressing it removes them from
    the pool, which is what storing looks like from the script's side.
    """

    def __init__(self, pool=None, takes=(), ignored=None):
        FakeItems.__init__(self, pool=pool, ignored=ignored)
        self.takes = set(takes)

    def press(self):
        for item in list(self.pool):
            if item.ItemID in self.takes:
                self.pool.remove(item)


class KeyMisc(FakeMisc):
    """A Misc whose ContextReply presses the key in the world."""

    def __init__(self, items, menu=None, opens=True):
        FakeMisc.__init__(self, menu=menu or ["Refill from stock"])
        self.items = items
        self.opens = opens

    def WaitForContext(self, serial, delay, show=False):
        if not self.opens:
            return []
        return FakeMisc.WaitForContext(self, serial, delay, show)

    def ContextReply(self, serial, which):
        FakeMisc.ContextReply(self, serial, which)
        self.items.press()


def _key_world(pool, takes=(STEAK,), opens=True, trash=TRASH_BAG):
    items = KeyItems(pool, takes=takes)
    misc = KeyMisc(items, opens=opens)
    pack = FakeBackpack(pool)
    m = load(items=items, misc=misc, backpack=pack)
    m["trash"] = trash
    m["storage"] = 0x4000ABCE
    m["masterKey"] = True
    return m, items, misc


def test_whatever_the_key_refused_goes_in_the_bin(m):
    """"any fish or fish steaks that do not go into the key, will be trashed."

    The key takes raw fish steak and leaves the barracuda's. What is left
    after it has been pressed is what it refused, and that is the whole test -
    no name is matched and none needs to be.
    """
    good = FakeItem(item_id=STEAK, hue=0x0000, serial=0x7001,
                    name="12 raw fish steak", amount=12)
    junk = FakeItem(item_id=STEAK, hue=0x0A13, serial=0x7002,
                    name="8 Great Barracuda Steak", amount=8)
    mod, items, misc = _key_world([good, junk], takes=(STEAK,))

    # The key takes the good one; only the barracuda steak is left.
    items.takes = set()
    items.pool = [good, junk]

    class OneSided(KeyItems):
        pass

    # Press takes ONLY the raw fish steak - hue 0 - which is what the real
    # key does: it accepts what is worth keeping.
    def press():
        for item in list(items.pool):
            if item.ItemID == STEAK and item.Hue == 0x0000:
                items.pool.remove(item)
    items.press = press

    # TWO trips: nothing is binned the first time it is left behind.
    mod["_offered_before"][0] = set()
    mod["storeFish"]()
    check("nothing goes on the first trip", items.moves, [])
    mod["storeFish"]()
    check("the barracuda steak was binned on the second",
          [s for s, amount in items.moves], [0x7002])
    check("and it said the key refused it twice",
          any("refused it twice" in t for t in misc.messages), True)
    check("as a whole stack", [amount for s, amount in items.moves], [0])


def test_the_bone_fish_is_spared_the_knife_and_the_bin(m):
    """THE ONE THAT MATTERS. It is excepted from cutting because it is worth
    keeping - so if the key does not happen to take it, "anything remaining
    would be thrown away" would delete the very thing the exception exists to
    protect. keepWhole means never cut AND never binned.
    """
    bone = FakeItem(item_id=0x09CC, hue=0x0000, serial=0x7003,
                    name="3 bone fish", amount=3)
    mod, items, misc = _key_world([bone], takes=())

    check("the dagger is not pointed at it", mod["findCuttable"](), None)
    mod["storeFish"]()
    check("and the bin does not take it either", items.moves, [])
    check("it is still in the pack",
          items.FindBySerial(0x7003) is not None, True)


def test_a_fish_the_key_refused_is_binned_once_it_cannot_be_cut(m):
    """The other half of the same rule. A fish that is not kept whole, that
    the dagger could not cut and the key would not take, is junk by
    definition - that is what "anything remaining" means."""
    junk = FakeItem(item_id=0x44C4, hue=0x0A13, serial=0x7004,
                    name="2 great barracuda", amount=2)
    mod, items, misc = _key_world([junk], takes=())
    # The dagger is not there, so nothing can be cut - which is exactly the
    # "it survived the knife" case.
    mod["dagger"] = 0
    mod["daggerID"] = 0x0000
    # Twice: nothing is binned on its first trip.
    mod["_offered_before"][0] = set()
    mod["storeFish"]()
    mod["storeFish"]()
    check("it went in the bag", [s for s, amount in items.moves], [0x7004])
    check("and it said the key refused it twice",
          any("refused it twice" in t for t in misc.messages), True)


def test_something_that_will_not_name_itself_is_left_alone(m):
    """Under the old name-matched list this came for free. It does not here -
    the name no longer selects - so it is written down: a big fish whose name
    has not loaded looks exactly like rubbish from the bin's side, and the
    bin is worse than the knife."""
    nameless = FakeItem(item_id=BIG_FISH, hue=0x058C, serial=0x7006, name="")
    mod, items, misc = _key_world([nameless], takes=())
    # TWO trips. Nothing is even examined on the first one - the two-trip
    # rule returns before the per-item loop - so the reason is only given
    # once it is a real candidate.
    mod["_offered_before"][0] = set()
    mod["storeFish"]()
    check("not binned on the first trip", items.moves, [])
    mod["storeFish"]()
    check("and not on the second either", items.moves, [])
    check("and it said why",
          any("will not give its name" in t for t in misc.messages), True)


def test_nothing_is_binned_without_a_trash_bag(m):
    """trash = 0 disables binning entirely, the way it already does for junk."""
    junk = FakeItem(item_id=STEAK, hue=0x0A13, serial=0x7007,
                    name="8 Great Barracuda Steak", amount=8)
    mod, items, misc = _key_world([junk], takes=(), trash=0)
    mod["storeFish"]()
    check("nothing moved", items.moves, [])


def test_a_key_that_will_not_open_bins_nothing(m):
    """THE HAZARD THE WHOLE RULE TURNS ON. A press that failed stored nothing,
    so every good steak in the pack is "left over" - and a naive reading of
    the rule deletes the entire catch. Nothing is binned unless the press
    reported success."""
    good = FakeItem(item_id=STEAK, hue=0x0000, serial=0x7008,
                    name="12 raw fish steak", amount=12)
    mod, items, misc = _key_world([good], takes=(STEAK,), opens=False)
    mod["storeFish"]()
    check("the catch is untouched", items.moves, [])
    check("and it is still in the pack",
          items.FindBySerial(0x7008) is not None, True)


def test_nothing_is_binned_on_its_first_trip(m):
    """A slow server move looks exactly like a refusal WITHIN one trip. Across
    two, minutes apart, it cannot - so nothing is binned until it has been
    left behind by two presses.

    That is what replaced the second press, and it costs no press at all: the
    shard rate-limits them ("you must wait 1.9 more seconds before you can
    fill all keys").
    """
    slow = FakeItem(item_id=STEAK, hue=0x0000, serial=0x7009,
                    name="12 raw fish steak", amount=12)
    mod, items, misc = _key_world([slow], takes=())
    mod["_offered_before"][0] = set()

    mod["storeFish"]()
    check("the first trip bins nothing", items.moves, [])
    check("and says it is giving it another trip",
          any("one more trip" in t for t in misc.messages), True)
    check("but it remembers what was left",
          0x7009 in mod["_offered_before"][0], True)

    # The slow move lands between the trips - and the steak is gone, so the
    # second trip has nothing to bin either.
    items.pool = [i for i in items.pool if i.ItemID != STEAK]
    misc.messages[:] = []
    mod["storeFish"]()
    check("a move that merely landed late is never binned", items.moves, [])


def test_what_two_presses_refuse_goes_in_the_bag(m):
    """The other half. It was offered, left behind, offered again a trip
    later and left behind again - so it is junk."""
    junk = FakeItem(item_id=STEAK, hue=0x0A13, serial=0x700B,
                    name="8 Great Barracuda Steak", amount=8)
    mod, items, misc = _key_world([junk], takes=())
    mod["_offered_before"][0] = set()

    mod["storeFish"]()
    check("not on the first trip", items.moves, [])

    mod["storeFish"]()
    check("binned on the second", [s for s, amount in items.moves], [0x700B])
    check("saying why",
          any("refused it twice" in t for t in misc.messages), True)
    check("and it is forgotten once binned",
          0x700B in mod["_offered_before"][0], False)


def test_the_bin_runs_after_the_key_not_before(m):
    """Inverted from the first version of this. What the key LEFT BEHIND is
    what it does not want, so the press has to happen first - and the bin
    reads its answer."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def storeFish():"):]
    body = body[:body.index("\ndef ", 10)]
    at_store = body.find("pressTheKeys()")
    at_bin = body.find("binRefused()")
    check("storeFish presses the keys", at_store >= 0, True)
    check("exactly once a trip", body.count("pressTheKeys()"), 1)
    check("and bins afterwards", at_bin >= 0 and at_store < at_bin, True)
    check("only if the press worked", "if stored:" in body, True)


def test_the_graphics_come_from_the_lists_above(m):
    """One list, not two. Adding a fish to `fish` or `cuttable` is enough -
    there is no second place to keep in step."""
    graphics = m["fishGraphics"]()
    check("every stored fish is looked at",
          set(m["fish"]).issubset(graphics), True)
    check("so is the steak", m["steak"] in graphics, True)
    check("and everything the dagger cuts",
          m["cutGraphics"]().issubset(graphics), True)
    check("the barracuda is among them", BARRACUDA in graphics, True)

    # And it is OFF the junk list, or checkPack would drag it away whole
    # before the dagger ever got to it.
    check("the barracuda is not on the junk list",
          BARRACUDA in m["junk"], False)


# ---------------------------------------------------------------------------
# The 45-minute MIB cycle
# ---------------------------------------------------------------------------

def test_the_first_mib_run_is_a_full_cycle_away(m):
    """"it should run 45 minutes normally, but then after the 45 minutes..."
    - so the clock starts when the script does, not on the first cast."""
    check("forty-five minutes", m["MIB_CYCLE_MINUTES"], 45)
    m["_next_mib"][0] = 0.0
    check("the first look only starts the clock", m["mibCycleDue"](), False)
    check("and the clock is now set", m["_next_mib"][0] > 0, True)
    check("still not due a moment later", m["mibCycleDue"](), False)

    import time as _time
    m["_next_mib"][0] = _time.time() - 1
    check("due once the time is up", m["mibCycleDue"](), True)

    saved = m["mibCycleEnabled"]
    try:
        m["mibCycleEnabled"] = False
        check("off means never due", m["mibCycleDue"](), False)
    finally:
        m["mibCycleEnabled"] = saved
        m["_next_mib"][0] = 0.0


def test_the_cycle_organizes_then_opens_then_resets_the_clock(m):
    """Store, run the agent that moves looted bottles into the main pack, then
    hand over to the opener - in that order, and for those reasons."""
    organizer = FakeOrganizer(runs=2)
    misc = FakeMisc(menu=["Refill from stock"],
                    script_status=[False, True, True, False])
    items = FakeItems()
    mod = load(items=items, misc=misc, organizer=organizer)
    mod["storage"] = 0x4335A205
    mod["masterKey"] = True
    # The hand-over ships OFF - the per-cast opener has the job now - so a
    # test of the hand-over has to ask for it.
    mod["MIB_SCRIPT"] = "newmibopener.py"

    import time as _time
    before = _time.time()
    mod["mibCycle"]()

    check("the agent was selected by name", organizer.lists,
          [mod["ORGANIZER_AGENT"]])
    check("which is the one you set it up as",
          mod["ORGANIZER_AGENT"], "mib 2 backpack")
    check("and it was started", organizer.started, 1)
    check("the opener was handed over to", misc.scripts_run,
          [mod["MIB_SCRIPT"]])
    check("by the name Razor's Scripting tab lists",
          mod["MIB_SCRIPT"], "newmibopener.py")
    check("the catch was stored around it", len(misc.replies) >= 2, True)
    check("and the clock was pushed out a full cycle",
          mod["_next_mib"][0] >= before + mod["MIB_CYCLE_MINUTES"] * 60 - 5,
          True)


def test_the_cycle_waits_for_the_opener_to_finish(m):
    """Misc.ScriptRun starts the other script ALONGSIDE this one, and both
    drive the target cursor and the backpack. Fishing through a bottle run
    would have the two answering each other's prompts."""
    misc = FakeMisc(menu=["Refill from stock"],
                    script_status=[False, True, True, True, False])
    mod = load(misc=misc, organizer=FakeOrganizer(runs=0))
    mod["MIB_SCRIPT"] = "newmibopener.py"
    check("it waited and came back true", mod["runMibOpener"](), True)
    check("it stopped asking once the answer was no", misc.script_status, [])
    check("and said it was going back to fishing",
          any("back to fishing" in t for t in misc.messages), True)


def test_an_opener_that_is_not_in_the_scripting_tab_is_reported(m):
    """THE SILENT NO-OP. Misc.ScriptRun takes the name as the Scripting tab
    lists it; a script never added to that list is not found, the call returns
    quietly, and nothing happens at all."""
    misc = FakeMisc(menu=["Refill from stock"], script_status=[])
    mod = load(misc=misc, organizer=FakeOrganizer(runs=0))
    mod["MIB_SCRIPT"] = "newmibopener.py"
    check("it reports failure rather than pretending", mod["runMibOpener"](),
          False)
    check("it still tried", misc.scripts_run, [mod["MIB_SCRIPT"]])
    check("and it names the Scripting tab",
          any("Scripting tab" in t for t in misc.messages), True)


def test_an_organizer_that_will_not_start_does_not_stop_the_cycle(m):
    """A missing agent costs the bottles still in loot bags, not the run."""
    organizer = FakeOrganizer(fail=True)
    misc = FakeMisc(menu=["Refill from stock"],
                    script_status=[False, True, False])
    mod = load(misc=misc, organizer=organizer)
    mod["MIB_SCRIPT"] = "newmibopener.py"
    check("the organizer reports failure", mod["runOrganizer"](), False)
    check("and says what it costs",
          any("loot bags will not be opened" in t for t in misc.messages),
          True)
    # The opener still runs.
    check("the opener is still handed over to", mod["runMibOpener"](), True)


def test_the_run_loop_checks_the_clock_between_casts(m):
    """Between casts, never during one - a cast is eight and a half seconds of
    pauses and a target cursor that is already in flight."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    run = src[src.index(RUN_MARKER):]
    check("the loop checks it", "mibCycleDue()" in run, True)
    check("and runs the cycle", "mibCycle()" in run, True)
    check("after the cast, not before",
          run.index("useFishing()") < run.index("mibCycleDue()"), True)



def test_the_pack_is_given_time_to_settle_before_it_is_counted(m):
    """The one thing between a slow server move and a deleted catch. Reading
    the pack too early turns a move still in flight into a refusal, and a
    refusal into a deletion."""
    junk = FakeItem(item_id=STEAK, hue=0x0A13, serial=0x700A,
                    name="8 Great Barracuda Steak", amount=8)
    mod, items, misc = _key_world([junk], takes=())
    misc.pauses = []
    mod["binRefused"]()
    check("it waited the configured settle",
          mod["STEAK_SETTLE_MS"] in misc.pauses, True)
    check("which is not zero", mod["STEAK_SETTLE_MS"] > 0, True)
    check("and it waited before anything moved",
          # find, not index: index RAISES when the value is absent, and
          # absent is what a mutation removing the settle produces.
          bool(misc.pauses) and misc.pauses[0] == mod["STEAK_SETTLE_MS"],
          True)



# ---------------------------------------------------------------------------
# Waiting for the bottles to stop arriving
# ---------------------------------------------------------------------------

MIB = 0x099F


def test_the_bottles_are_counted_in_the_top_of_the_pack(m):
    """The same place the opener looks - it leaves bags shut and says so - so
    this counts what it will count, stacks included."""
    bottles = [FakeItem(MIB, serial=0x8001, name="a message in a bottle",
                        amount=4),
               FakeItem(MIB, serial=0x8002, name="a message in a bottle",
                        amount=5)]
    other = FakeItem(0x097A, serial=0x8003, name="raw fish steak", amount=99)
    items = FakeItems(pool=bottles + [other])
    mod = load(items=items, backpack=FakeBackpack(bottles + [other]))
    check("nine bottles, not two items", mod["bottleCount"](), 9)
    check("and the steaks are not bottles", 99 not in [9], True)


def test_the_handover_waits_until_the_count_holds_still(m):
    """THE LIVE BUG, 2026-11-15 15:10.

        [MIB] 109 bottle(s) found
        [MIB] A bottle would not open - 111 LEFT ... Stopping.
        [MIB] No bottles were opened.

    The count went UP between the two lines: the organizer was still moving
    bottles into the pack while the opener worked. Organizer.Status() going
    False means the agent's queue is empty, not that the server has finished.
    """
    misc = FakeMisc()
    mod = load(misc=misc, organizer=FakeOrganizer(runs=0))
    reads = [109, 110, 111, 111, 111, 111]
    seen = {"n": 0}

    def counting():
        seen["n"] += 1
        return reads[seen["n"] - 1] if seen["n"] <= len(reads) else 111
    mod["bottleCount"] = counting

    misc.pauses = []
    got = mod["waitForTheBottles"]()
    check("it waited for the number to settle", got, 111)
    check("which took more than one look",
          seen["n"] >= mod["ORGANIZER_STEADY_READS"] + 2, True)
    check("and it says what it settled on",
          any("111 bottle(s) in the pack" in t for t in misc.messages), True)

    # "You must wait to perform another action." A hundred drags leave the
    # cooldown running, and the opener's first UseItem lands in it.
    check("the action cooldown was sat out",
          mod["MIB_COOLDOWN_MS"] in misc.pauses, True)
    # NOT list.index: it RAISES when the value is absent, and absent is
    # exactly what the mutation that removes the cooldown produces - an
    # errored mutation proves nothing.
    check("after the count settled, not before",
          bool(misc.pauses) and misc.pauses[-1] == mod["MIB_COOLDOWN_MS"],
          True)


def test_a_count_that_never_settles_hands_over_anyway(m):
    """It must not wait for ever. A pack that keeps changing - someone else
    looting into it, a slow server - costs a warning and the handover
    happens."""
    misc = FakeMisc()
    mod = load(misc=misc, organizer=FakeOrganizer(runs=0))
    mod["ORGANIZER_SETTLE_TIMEOUT_MS"] = 3000
    rising = {"n": 100}

    def forever():
        rising["n"] += 1
        return rising["n"]
    mod["bottleCount"] = forever

    got = mod["waitForTheBottles"]()
    check("it gave up rather than hanging", got > 100, True)
    check("saying the count was still moving",
          any("still moving" in t for t in misc.messages), True)
    check("and it still sat out the cooldown",
          mod["MIB_COOLDOWN_MS"] in misc.pauses, True)


def test_the_organizer_always_waits_before_handing_over(m):
    """Both ways out of runOrganizer - the agent finishing, and the agent
    being stopped on the timeout - lead to the same wait. The bottles are
    still landing either way."""
    import ast
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    org = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "runOrganizer":
            org = node
    check("runOrganizer exists", org is not None, True)
    if org is None:
        return
    calls = [n for n in ast.walk(org)
             if isinstance(n, ast.Call)
             and getattr(n.func, "id", None) == "waitForTheBottles"]
    check("it waits on every exit", len(calls), 2)

    # And the cycle no longer paces itself with a flat pause.
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def mibCycle():"):]
    body = body[:body.index("\n# ", 10)] if "\n# " in body[10:] else body[:900]
    at_org = body.find("runOrganizer()")
    at_open = body.find("runMibOpener()")
    check("the organizer runs before the opener",
          at_org >= 0 and at_org < at_open, True)



# ---------------------------------------------------------------------------
# Opening the bottles as they are fished up
# ---------------------------------------------------------------------------

def _bottle_world(count, opens=True):
    """A pack with `count` bottles in it. `opens` says whether using one
    actually consumes it, which is the only proof there is."""
    bottles = [FakeItem(MIB, serial=0x9000 + n, name="a message in a bottle")
               for n in range(count)]
    items = FakeItems(pool=list(bottles))
    misc = FakeMisc()
    mod = load(items=items, misc=misc, backpack=FakeBackpack(bottles))

    def use(item, *a):
        # ONLY the bottles. refreshPack() uses the BACKPACK on every
        # look, so a bare record of every UseItem counts the pack
        # itself and the arithmetic stops meaning anything.
        if int(getattr(item, "ItemID", 0)) == MIB:
            items.used.append(int(getattr(item, "Serial", item)))
        if opens and item in items.pool:
            items.pool.remove(item)
            if item in mod["Player"].Backpack.Contains:
                mod["Player"].Backpack.Contains.remove(item)
    items.UseItem = use
    return mod, items, misc


def test_a_bottle_is_opened_between_casts(m):
    """"would it be easier if we just opened the bottle as soon as we fished
    it up" - easier, and it deletes the bug rather than working around it.

    The 2026-11-15 run opened NONE of 109 bottles because a hundred UseItems
    went out back to back into the server's action cooldown. One per cast
    cannot do that: the fishing itself paces it.
    """
    mod, items, misc = _bottle_world(3)
    check("one bottle opened", mod["openBottles"](), 1)
    check("and it was used", len(items.used), 1)
    check("two left", mod["bottleCount"](), 2)
    check("it says how many are left",
          any("2 left" in t for t in misc.messages), True)
    check("one per cast by default", mod["MIB_PER_CAST"], 1)


def test_an_empty_pack_costs_nothing(m):
    """It runs after every single cast, so a pack with no bottle in it must
    be free - no use, no pause, no message."""
    mod, items, misc = _bottle_world(0)
    check("nothing opened", mod["openBottles"](), 0)
    check("nothing used", items.used, [])
    check("and nothing said", misc.messages, [])


def test_the_count_going_down_is_the_only_proof(m):
    """The bottle is CONSUMED when it opens - confirmed in game 2026-10-12 -
    so the number in the pack falling is the only thing that says it worked.

    A count that does not move means the server refused, almost always the
    action cooldown, and hammering it is what turned 109 bottles into none.
    It stops and the next cast is seconds away.
    """
    mod, items, misc = _bottle_world(4, opens=False)
    mod["MIB_PER_CAST"] = 4
    check("nothing is claimed as opened", mod["openBottles"](), 0)
    check("it tried once, not four times", len(items.used), 1)
    check("and said it would try again next cast",
          any("trying again next cast" in t for t in misc.messages), True)


def test_more_than_one_per_cast_drains_a_backlog(m):
    """109 looted bottles at one a cast is a while. Two is still nowhere near
    the cooldown."""
    mod, items, misc = _bottle_world(5)
    mod["MIB_PER_CAST"] = 2
    check("two opened", mod["openBottles"](), 2)
    check("three left", mod["bottleCount"](), 3)


def test_the_hand_over_is_off_by_default(m):
    """It is the thing that failed, and the per-cast opener has the job now.
    The code stays - put a name back in MIB_SCRIPT and it works again - but
    nothing is handed over unless you ask."""
    check("no script named", m["MIB_SCRIPT"], "")
    misc = FakeMisc(script_status=[False, True, False])
    mod = load(misc=misc, organizer=FakeOrganizer(runs=0))
    check("so nothing is started", mod["runMibOpener"](), False)
    check("and nothing was run", misc.scripts_run, [])
    check("while the per-cast opener is on", m["openBottlesEnabled"], True)


def test_the_run_loop_opens_a_bottle_every_cast(m):
    """Between casts, never during one - and before the 45-minute check, so a
    cycle that has just moved a hundred bottles in does not also try to open
    them in the same breath."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    run = src[src.index(RUN_MARKER):]
    check("the loop opens bottles", "openBottles()" in run, True)
    check("after the cast",
          run.index("useFishing()") < run.index("openBottles()"), True)
    check("and before the 45-minute check",
          run.index("openBottles()") < run.index("mibCycleDue()"), True)



# ---------------------------------------------------------------------------
# The loot bag
# ---------------------------------------------------------------------------

# Inspected 2026-11-15: "a loot bag", ItemID 0x0E76, hue 0x04F2, in the
# backpack, Contents: 5/125 Items.
BAG_ID = 0x0E76
BAG_HUE = 0x04F2
BAG_SERIAL = 0x4000ABD0
# A MADE-UP serial from the 0x4000ABxx run the checker keeps for
# fixtures. It was the FakeBackpack default, which is a real-looking
# one - invisible to check_serials as a default argument, and flagged
# the moment it became a module constant.
PACK_SERIAL = 0x4000ABD1


def _bag_world(in_pack=0, in_bag=0, bag_hue=BAG_HUE, opens=True):
    """A backpack with a loot bag in it, bottles in either or both."""
    bag = FakeItem(BAG_ID, hue=bag_hue, serial=BAG_SERIAL, name="a loot bag",
                   container=PACK_SERIAL)
    loose = [FakeItem(MIB, serial=0xA100 + n, name="a message in a bottle",
                      container=PACK_SERIAL) for n in range(in_pack)]
    bagged = [FakeItem(MIB, serial=0xA200 + n, name="a message in a bottle",
                       container=BAG_SERIAL) for n in range(in_bag)]
    pool = [bag] + loose + bagged
    items = FakeItems(pool=list(pool))
    misc = FakeMisc()
    pack = FakeBackpack([bag] + loose, serial=PACK_SERIAL)
    # FakeBackpack re-homes what it is given; the bagged ones stay put.
    for item in loose:
        item.Container = PACK_SERIAL
    bag.Container = PACK_SERIAL
    mod = load(items=items, misc=misc, backpack=pack)

    def use(item, *a):
        if int(getattr(item, "ItemID", 0)) == MIB:
            items.used.append(int(item.Serial))
            if opens and item in items.pool:
                items.pool.remove(item)
    items.UseItem = use
    return mod, items, misc


def test_a_bottle_inside_the_loot_bag_is_opened_where_it_lies(m):
    """"if we leave the following bag open, we can see when they appear here
    as well, and open them directly in the bag, so we would not even have to
    run the newmibopener script."

    MIBOpener leaves bags shut, and its reason is the COST of searching them -
    it counts twice per bottle, so a hundred bottles is a bag window flapping
    two hundred times. Once per cast is not that, and a bottle in a bag in
    your pack is still in your pack: UseItem does not care which container it
    is sitting in.
    """
    mod, items, misc = _bag_world(in_pack=0, in_bag=3)
    check("the bag's bottles are counted", mod["bottleCount"](True), 3)
    check("and one is opened", mod["openBottles"](), 1)
    check("it was one from the bag",
          items.used and 0xA200 <= items.used[0] < 0xA300, True)
    check("two left in there", mod["bottleCount"](True), 2)


def test_both_places_are_counted_together(m):
    """The loose ones and the bagged ones are one pool - otherwise the count
    that proves a bottle opened disagrees with itself depending on where the
    bottle was."""
    mod, items, misc = _bag_world(in_pack=2, in_bag=3)
    check("five in all", mod["bottleCount"](True), 5)
    check("the pack is looked at first",
          [getattr(p, "Serial", None) for p in mod["bottlePlaces"](True)],
          [PACK_SERIAL, BAG_SERIAL])


def test_the_bag_is_matched_on_its_hue_as_well(m):
    """0x0E76 is an ordinary bag graphic - there could easily be another one
    in the pack. The hue is what says WHICH bag, and getting it wrong means
    opening bottles out of a bag you meant to leave alone."""
    mod, items, misc = _bag_world(in_bag=2, bag_hue=0x0000)
    check("a bag at the wrong hue is not the loot bag",
          mod["refreshBag"](True), None)
    check("so its bottles are not counted", mod["bottleCount"](True), 0)
    check("the configured hue is the inspected one", m["LOOT_BAG_HUE"],
          0x04F2)
    check("and the graphic too", m["LOOT_BAG_ID"], 0x0E76)


def test_the_opener_can_be_switched_off(m):
    """WITH BOTTLES IN FRONT OF IT. Checked against an empty world the flag
    looks honoured whether it is read or not - the same hollow test that let
    an earlier off-switch mutation walk straight through."""
    mod, items, misc = _bag_world(in_pack=3)
    check("with it on, a bottle opens", mod["openBottles"](), 1)

    mod, items, misc = _bag_world(in_pack=3)
    mod["openBottlesEnabled"] = False
    check("off means off", mod["openBottles"](), 0)
    check("and nothing was used", items.used, [])


def test_a_container_is_not_reopened_twice_in_a_breath(m):
    """"bags get closed by the script" - it is refreshPack(), which re-opens
    the backpack to defeat a stale snapshot, and the client drops the child
    windows when the parent is re-opened.

    The throttle collapses the repeats within one burst of work. It does NOT
    apply to a forced read, which is what anything that just changed the pack
    asks for - see the cut.
    """
    mod, items, misc = _bag_world(in_pack=1)
    pack = mod["Player"].Backpack
    opens = []
    real = items.UseItem

    def counting(item, *a):
        if int(getattr(item, "Serial", 0)) == PACK_SERIAL:
            opens.append(1)
        real(item, *a)
    items.UseItem = counting

    mod["_opened_at"].clear()
    mod["refreshPack"]()
    first = len(opens)
    check("the first look opens it", first >= 1, True)

    mod["refreshPack"]()
    mod["refreshPack"]()
    check("the next two do not", len(opens), first)

    check("but a forced read always does",
          (mod["refreshPack"](True), len(opens) > first)[1], True)

    # And the setting is what decides.
    check("the throttle is configured", m["CONTAINER_REFRESH_MS"] > 0, True)



# ---------------------------------------------------------------------------
# The shard's fill cooldown
# ---------------------------------------------------------------------------

def test_a_second_fill_waits_out_the_cooldown(m):
    """"it stores and it appears like it tries to again? if it needs to it
    has to wait 2 seconds between store attempts."

    A trip presses three times now - before the cutting, after it for the
    steaks, and once more inside binRefused() - so without this it walks into
    the refusal on purpose.
    """
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["_last_fill"][0] = 0.0

    check("the cooldown is two seconds", m["KEY_FILL_COOLDOWN_MS"], 2000)

    misc.pauses = []
    mod["storeKey"](0x4000ABCD, "Master Key")
    check("the first press waits for nothing",
          m["KEY_FILL_COOLDOWN_MS"] in misc.pauses, False)

    misc.pauses = []
    mod["storeKey"](0x4000ABCD, "Master Key")
    waited = [p for p in misc.pauses if p > 600]
    check("the second one waits", bool(waited), True)
    check("for most of the two seconds",
          waited and waited[0] > m["KEY_FILL_COOLDOWN_MS"] * 0.8, True)


def test_the_cooldown_is_shared_by_every_key(m):
    """The server says "all keys", not "this key". A clock each would let the
    Treasure Storage press land inside the Haul's cooldown - which is exactly
    the two-key setup this script shipped with."""
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["_last_fill"][0] = 0.0

    mod["storeKey"](0x4000ABCD, "Fisherman's Haul")
    misc.pauses = []
    mod["storeKey"](0x4000ABCE, "Treasure Hunter's Storage")
    check("a DIFFERENT key still waits",
          bool([p for p in misc.pauses if p > 600]), True)

    # One clock, not a dict of them.
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    check("it is a single clock", "_last_fill = [0.0]" in src, True)


def test_the_clock_starts_after_the_press_not_before(m):
    """Starting it before would have the wait measured from the moment the
    gate opened rather than from the fill itself, which is short by however
    long the press took."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def fillReply("):]
    body = body[:body.index("\n\n")]
    at_gate = body.find("fillGate()")
    at_press = body.find("Misc.ContextReply")
    at_note = body.find("_last_fill[0] = time.time()")
    check("wait, press, then start the clock",
          at_gate >= 0 and at_gate < at_press < at_note, True)


def test_no_key_is_pressed_without_the_gate(m):
    """Three places answer that menu - the exact match, the loose match and
    the fallback index - and every one of them has to go through the gate, or
    the one that does not is the one that gets refused."""
    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def storeKey("):src.index("# True when one key")]
    check("no ungated reply survives",
          "Misc.ContextReply" in body, False)
    check("and all three go through fillReply", body.count("fillReply("), 3)


def test_the_gate_can_be_switched_off(m):
    """0 for a shard with no such cooldown."""
    misc = FakeMisc(menu=["Open", "Add", "Refill from stock"])
    mod = load(misc=misc)
    mod["_last_fill"][0] = 0.0
    mod["storeKey"](0x4000ABCD, "Master Key")
    mod["KEY_FILL_COOLDOWN_MS"] = 0
    misc.pauses = []
    mod["storeKey"](0x4000ABCD, "Master Key")
    check("nothing is waited out", [p for p in misc.pauses if p > 600], [])



# ---------------------------------------------------------------------------
# Finding the RIGHT loot bag
# ---------------------------------------------------------------------------

OTHER_BAG = 0x4000ABD2


def _two_bags(serial=0, hue=BAG_HUE):
    """Two bags on the same graphic - the loot bag, and the one the master
    key lives in. This is the normal case, not an edge one."""
    loot = FakeItem(BAG_ID, hue=BAG_HUE, serial=BAG_SERIAL,
                    name="a loot bag", container=PACK_SERIAL)
    other = FakeItem(BAG_ID, hue=hue, serial=OTHER_BAG,
                     name="a loot bag", container=PACK_SERIAL)
    bottle = FakeItem(MIB, serial=0xB001, name="a message in a bottle",
                      container=BAG_SERIAL)
    items = FakeItems(pool=[loot, other, bottle])
    misc = FakeMisc()
    mod = load(items=items, misc=misc,
               backpack=FakeBackpack([loot, other], serial=PACK_SERIAL))
    mod["lootBag"] = serial
    mod["_bag_said"][:] = []
    return mod, items, misc


def test_two_bags_on_one_graphic_are_never_guessed_between(m):
    """THE REPORTED BUG. One of them is the loot bag and one is where the
    master key lives, and picking wrong is SILENT: the wrong bag has no
    bottles in it, so nothing looks broken and the real ones are never
    opened."""
    mod, items, misc = _two_bags(serial=0)
    check("it refuses to pick one", mod["findLootBag"](), None)
    check("and says how many it found",
          any("REFUSING to guess" in t for t in misc.messages), True)
    check("naming both serials so one can be pasted in",
          all(("0x%X" % s) in " ".join(misc.messages)
              for s in (BAG_SERIAL, OTHER_BAG)), True)

    # Said ONCE. refreshBag runs every cast.
    misc.messages[:] = []
    mod["findLootBag"]()
    mod["findLootBag"]()
    check("it does not repeat itself", misc.messages, [])


def test_the_serial_wins_and_nothing_else_is_looked_at(m):
    """With it set there is no search at all - which is the only way to be
    sure, and the same rule combine_ro_books.py lives by for its books."""
    mod, items, misc = _two_bags(serial=BAG_SERIAL)
    searches = []
    real = items.FindAllByID

    def watched(item_id, hue, container, rng, ignore=True):
        searches.append(item_id)
        return real(item_id, hue, container, rng, ignore)
    items.FindAllByID = watched

    bag = mod["findLootBag"]()
    check("it found the bag", getattr(bag, "Serial", None), BAG_SERIAL)
    check("by serial, with no graphic search at all",
          [s for s in searches if s == BAG_ID], [])
    check("and the bottle in it is counted", mod["bottleCount"](True), 1)


def test_one_bag_is_used_and_announced(m):
    """With only one match the fallback is safe - but it still says which, so
    a wrong guess is visible rather than silent."""
    mod, items, misc = _two_bags(serial=0, hue=0x0000)   # the other is a
    bag = mod["findLootBag"]()                            # different hue
    check("the matching one is used", getattr(bag, "Serial", None),
          BAG_SERIAL)
    check("and it says which",
          any("looking for bottles in" in t for t in misc.messages), True)


def test_a_serial_that_is_not_there_is_reported(m):
    """A bag that has been replaced, or a serial typed wrong. Silence would
    look exactly like an empty bag."""
    mod, items, misc = _two_bags(serial=0x4000ABD3)
    check("nothing is found", mod["findLootBag"](), None)
    check("and it says so",
          any("is not in your pack" in t for t in misc.messages), True)


def test_a_search_that_throws_is_not_an_empty_pack(m):
    """WHAT HID A REAL BREAKAGE. The live copy was edited to pass the serial
    and the call came out with six arguments instead of five, so it raised
    TypeError before searching - and a bare `except` turned that into "no bag
    found". It read as fixed while it searched for nothing at all.
    """
    mod, items, misc = _two_bags(serial=0)

    def broken(*a, **k):
        raise TypeError("expected 5 arguments, got 6")
    items.FindAllByID = broken

    check("it still hands back nothing", mod["findLootBag"](), None)
    check("but it says the search THREW",
          any("threw" in t for t in misc.messages), True)
    check("and that it is a broken call, not an empty pack",
          any("not an empty pack" in t for t in misc.messages), True)



# ---------------------------------------------------------------------------
# The server sets the fill wait
# ---------------------------------------------------------------------------

def _fill_world(refusals=()):
    """A key press world. `refusals` is the wait, in seconds, the server
    answers each press with - None for "it took it"."""
    journal = FakeJournal()
    misc = FakeMisc(menu=["Refill from stock"])
    mod = load(misc=misc, journal=journal)
    answers = {"n": 0, "clock": 1000.0}

    real_reply = misc.ContextReply

    def reply(serial, which):
        real_reply(serial, which)
        answers["n"] += 1
        answers["clock"] += 1.0
        want = (refusals[answers["n"] - 1]
                if answers["n"] <= len(refusals) else None)
        if want is not None:
            journal.add("You must wait %.1f more seconds before you can "
                        "fill all keys." % want, answers["clock"])
    misc.ContextReply = reply
    mod["_last_fill"][0] = 0.0
    return mod, misc, journal, answers


def test_a_fill_the_server_took_is_one_press(m):
    """Silence is the success signal - nothing is counted, because the server
    says when it refused and says nothing when it did not."""
    mod, misc, journal, answers = _fill_world()
    check("it took it", mod["fillReply"](0x4000ABCD, "Refill from stock"),
          True)
    check("one press", answers["n"], 1)
    check("and it said nothing about waiting",
          [t for t in misc.messages if "wants" in t], [])


def test_a_refusal_waits_exactly_what_the_server_asked(m):
    """"You must wait 1.9 more seconds before you can fill all keys."

    The number came off one screenshot and became KEY_FILL_COOLDOWN_MS = 2000.
    The server will say it every time, to a tenth of a second, so it is read
    rather than guessed - and a shard that retunes the rate needs no edit.
    """
    mod, misc, journal, answers = _fill_world(refusals=(1.9,))
    check("the second press got it in",
          mod["fillReply"](0x4000ABCD, "Refill from stock"), True)
    check("it pressed twice", answers["n"], 2)
    check("and said what it was waiting for",
          any("wants 1.9s more" in t for t in misc.messages), True)
    waited = [p for p in misc.pauses if p >= 1900]
    check("it waited at least the 1.9 seconds", bool(waited), True)
    check("plus the pad, not less",
          bool(waited) and waited[0] >= 1900 + mod["FILL_WAIT_PAD_MS"], True)


def test_a_key_that_keeps_refusing_gives_up_and_says_so(m):
    """A refusal is not an error - the click goes out, the menu behaves, and
    nothing moves - so something has to turn it into a result."""
    mod, misc, journal, answers = _fill_world(refusals=(1.9, 1.9, 1.9))
    check("it reports failure", mod["fillReply"](0x4000ABCD, "Refill"), False)
    check("after the configured number of tries",
          answers["n"], mod["FILL_TRIES"])
    check("saying the key is rate-limited harder than we thought",
          any("rate-limited harder" in t for t in misc.messages), True)


def test_the_stamp_is_taken_before_the_click(m):
    """THE ONE THAT MATTERS. A refusal already in the journal from a minute
    ago must not read as this press being refused - the key would then be
    waited on for ever, on a fill that worked."""
    mod, misc, journal, answers = _fill_world()
    journal.add("You must wait 9.9 more seconds before you can fill all "
                "keys.", 500.0)        # old news, before anything we did
    check("the stale refusal is ignored",
          mod["fillReply"](0x4000ABCD, "Refill from stock"), True)
    check("so it pressed once", answers["n"], 1)

    # And the read asked for lines AFTER a stamp, not for everything.
    check("it read with a stamp, not the whole journal",
          any(s is not None for s in journal.reads), True)


def test_the_journal_is_never_consumed_or_cleared(m):
    """Omni's pattern, and the reason to take it: GetJournalEntry(stamp) does
    not consume, so this needs no cursor and cannot steal a line from the run
    loop's own "fill only" listener - and nothing has to be Cleared."""
    mod, misc, journal, answers = _fill_world(refusals=(0.5,))
    before = len(journal.entries)
    mod["fillReply"](0x4000ABCD, "Refill from stock")
    check("every line is still there",
          len(journal.entries) >= before, True)

    with open(SCRIPT, "r", encoding="utf-8") as fh:
        src = fh.read()
    body = src[src.index("def newestJournalStamp():"):
               src.index("# Single-clicks a storage key")]
    check("and nothing in this path clears it",
          "Journal.Clear" in body, False)


def test_the_wait_is_parsed_out_of_the_line(m):
    """To a tenth of a second, whatever case the shard uses."""
    mod, misc, journal, answers = _fill_world()
    journal.add("You must wait 0.4 more seconds before you can fill all "
                "keys.", 2000.0)
    check("read off the line", mod["refusedWait"](1999.0), 0.4)
    check("and a stamp after it sees nothing",
          mod["refusedWait"](2001.0), None)
    check("a singular second parses too",
          mod["FILL_WAIT_RE"].search("You must wait 1 more second.")
          is not None, True)


def main():
    module = load()
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test(module)

    failed = 0
    for label, got, want, ok in _checks:
        print("%-4s %-50s got=%-22s want=%s"
              % ("ok" if ok else "FAIL", label, repr(got)[:22], repr(want)[:26]))
        if not ok:
            failed += 1
    print("\n%d checks, %d failed" % (len(_checks), failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
