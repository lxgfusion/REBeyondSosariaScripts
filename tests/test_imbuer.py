"""
Offline tests for Imbuer.py.
============================

Run with CPython 3 from the repo root:

    python tests/test_imbuer.py

The real script is exec'd with the trailing main() stripped and stub Razor
globals injected, and the real functions are called. The stubs record every
press, target and drag, so a whole run can be asserted on without a client.

WHAT THESE ARE FOR. Every imbue attempt costs ingredients, so the thing worth
testing is not that it imbues - it is that it STOPS. A script that mistakes
the previous item's success for this one's, or that keeps pressing after the
residue runs out, is not a script with a bug in it; it is a script that
empties your stock while printing good news.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "Scripts", "Imbuer.py")

FAILURES = []


def check(label, got, want):
    if got != want:
        FAILURES.append("%s: got %r, want %r" % (label, got, want))


def only(seq, otherwise=None):
    """The ONE thing expected here, or `otherwise`.

    INDEXED THROUGH A SENTINEL ON PURPOSE. seq[0] under a mutation that makes
    the list empty raises IndexError, and the run then reports "raised
    IndexError" instead of naming the check that actually failed.
    """
    return seq[0] if len(seq) == 1 else otherwise


# --------------------------------------------------------------------------
# Stubs
# --------------------------------------------------------------------------

class StubMisc(object):
    def __init__(self):
        self.messages = []

    def SendMessage(self, text, hue=0):
        self.messages.append(str(text))

    def Pause(self, ms):
        pass


class FakeItem(object):
    def __init__(self, serial, item_id=0x108A, hue=0, name="",
                 container=False, contains=None, parent=0):
        self.Serial = serial
        self.ItemID = item_id
        self.Hue = hue
        self.Name = name
        self.IsContainer = bool(container or contains)
        self.Contains = list(contains or [])
        self.Container = parent


class StubItems(object):
    def __init__(self, world=()):
        self.world = {}
        self.moves = []
        self.used = []
        self.refuses = set()        # serials whose Move does nothing
        for item in world:
            self.add(item)

    def add(self, item):
        self.world[int(item.Serial)] = item
        for inner in getattr(item, "Contains", []) or []:
            self.add(inner)

    def FindBySerial(self, serial):
        return self.world.get(int(serial))

    def UseItem(self, item):
        self.used.append(item)

    def WaitForContents(self, bag, delay):
        return True

    def Move(self, source, destination, amount):
        self.moves.append((int(source.Serial), int(destination.Serial),
                           amount))
        if int(source.Serial) in self.refuses:
            return
        # Take it out of whatever holds it and put it in the destination.
        for item in self.world.values():
            try:
                if source in item.Contains:
                    item.Contains.remove(source)
            except Exception:
                pass
        destination.Contains.append(source)
        source.Container = int(destination.Serial)


class StubTarget(object):
    def __init__(self, prompt=0, has_target=True):
        self.prompt = prompt
        self.has_target = has_target
        self.executed = []
        self.cancelled = 0
        self.waits = 0

    def PromptTarget(self, message="", color=945):
        return self.prompt

    def WaitForTarget(self, delay, noshow=False):
        self.waits += 1
        return bool(self.has_target)

    def TargetExecute(self, serial):
        self.executed.append(int(serial))

    def Cancel(self):
        self.cancelled += 1


class StubGumps(object):
    """The imbuing menu. `open_ids` is what AllGumpIDs answers."""

    def __init__(self, open_ids=(0x65290B89,), present=True):
        self.open_ids = list(open_ids)
        self.present = present
        self.actions = []

    def AllGumpIDs(self):
        return list(self.open_ids)

    def WaitForGump(self, gump_id, delay):
        return bool(self.present) and int(gump_id) in [
            int(g) for g in self.open_ids]

    def SendAction(self, gump_id, button_id):
        self.actions.append((int(gump_id), int(button_id)))


class Entry(object):
    def __init__(self, text, stamp):
        self.Text = text
        self.Timestamp = float(stamp)


class StubJournal(object):
    """A journal that ANSWERS EACH PRESS IN TURN.

    `script` is the answer to the 1st, 2nd, 3rd ... attempt, as whole journal
    lines. The stub appends them when asked for a mark, which is what the
    script does immediately before pressing - so every answer is newer than
    the mark taken for it and none of them is visible to the attempt before.
    """

    SUCCESS = "You successfully imbue the item!"
    FAIL = "You attempt to imbue the item, but fail."
    SKILL = "Your skill in Imbuing has changed by +0.1, it is now 108.0."

    def __init__(self, script=(), start=()):
        # STAMPED FROM 1, not 0. A real journal's timestamps are not zero,
        # and a 0 here would make "the newest line" and "no mark at all"
        # look alike to anything comparing against -1.
        self.lines = [Entry(text, i + 1) for i, text in enumerate(start)]
        self.script = list(script)
        self.clock = float(len(self.lines))
        self.pending = None
        self.cleared = 0

    def Clear(self, text=None):
        self.cleared += 1

    def _say(self, text):
        self.clock += 1.0
        self.lines.append(Entry(text, self.clock))

    def answer_next(self):
        """Put the next scripted answer in, as the server would."""
        if not self.script:
            return
        said = self.script.pop(0)
        for text in ([said] if isinstance(said, str) else list(said)):
            self._say(text)

    def GetJournalEntry(self, after=-1):
        return [e for e in self.lines if e.Timestamp > float(after)]


class StubPlayer(object):
    Serial = 0x1234


def load_script(items=None, target=None, gumps=None, misc=None, journal=None):
    with open(SCRIPT, encoding="utf-8") as fh:
        source = fh.read()
    source = re.sub(r"^main\(\)\s*$", "", source, flags=re.M)
    env = {
        "__name__": "imbuer_under_test",
        "Misc": misc or StubMisc(),
        "Player": StubPlayer(),
        "Items": items or StubItems(),
        "Target": target or StubTarget(),
        "Gumps": gumps or StubGumps(),
        "Journal": journal or StubJournal(),
    }
    exec(compile(source, SCRIPT, "exec"), env)
    return env


def _bags(m, count=2, source_serial=1, done_serial=2):
    """A source bag with `count` rings in it, and an empty done bag."""
    rings = [FakeItem(10 + i, 0x108A, name="a ring", parent=source_serial)
             for i in range(count)]
    source = FakeItem(source_serial, 0x0E76, container=True, contains=rings)
    done = FakeItem(done_serial, 0x0E76, container=True)
    items = StubItems([source, done])
    m["Items"] = items
    m["SOURCE_BAG_SERIAL"] = source_serial
    m["DONE_BAG_SERIAL"] = done_serial
    return source, done, rings, items


def _run(m, journal, target=None, gumps=None):
    """Wire a scripted journal in and run main()."""
    m["Journal"] = journal
    m["Target"] = target or ScriptedTarget(journal)
    m["Gumps"] = gumps or StubGumps()
    m["main"]()
    return m["Misc"].messages


class ScriptedTarget(StubTarget):
    """Targeting an item is what makes the server answer, so the scripted
    answer is released HERE and not at the press - the script reads the
    journal after targeting, and an answer released earlier would be true
    before the item was ever named."""

    def __init__(self, journal, has_target=True):
        StubTarget.__init__(self, has_target=has_target)
        self.journal = journal

    def TargetExecute(self, serial):
        StubTarget.TargetExecute(self, serial)
        self.journal.answer_next()


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------

def test_a_success_moves_the_item_to_the_done_bag(m):
    """THE DONE BAG IS THE PROGRESS RECORD. An item that was imbued and left
    in the source bag is one that gets imbued again on the next run."""
    source, done, rings, items = _bags(m, count=1)
    journal = StubJournal(script=[StubJournal.SUCCESS])
    _run(m, journal)

    check("the ring left the source bag", [i.Serial for i in source.Contains],
          [])
    check("and is in the done bag", [i.Serial for i in done.Contains], [10])
    check("one drag, into the done bag", items.moves, [(10, 2, 0)])


def test_it_tries_the_same_item_again_after_a_failure(m):
    """The whole job: a recorded macro imbues each item once and walks away
    from the ones that failed."""
    source, done, rings, items = _bags(m, count=1)
    journal = StubJournal(script=[
        StubJournal.FAIL,
        [StubJournal.FAIL, StubJournal.SKILL],
        StubJournal.SUCCESS,
    ])
    target = ScriptedTarget(journal)
    gumps = StubGumps()
    _run(m, journal, target=target, gumps=gumps)

    check("it pressed three times", len(gumps.actions), 3)
    check("at the same button every time",
          set(gumps.actions), set([(0x65290B89, 10008)]))
    check("at the same ring every time", target.executed, [10, 10, 10])
    check("and it ended up done", [i.Serial for i in done.Contains], [10])


def test_a_skill_line_is_not_mistaken_for_an_answer(m):
    """Imbuing prints a skill change after most attempts. It is neither a
    success nor a failure and must not read as either."""
    check("a skill line alone says nothing",
          m["read_outcome"]([StubJournal.SKILL]), "")
    check("a success beside it still reads",
          m["read_outcome"]([StubJournal.SKILL, StubJournal.SUCCESS]), "ok")
    check("and so does a failure",
          m["read_outcome"]([StubJournal.FAIL, StubJournal.SKILL]), "fail")
    check("nothing at all says nothing", m["read_outcome"]([]), "")
    check("nor does a line of nothing", m["read_outcome"]([None, ""]), "")


def test_the_previous_success_cannot_answer_for_this_attempt(m):
    """THE QUIET WAY A SCRIPT LIKE THIS LIES. The journal still holds the
    last item's "you successfully imbue the item!" when the next attempt
    starts; reading the whole journal rather than only what arrived after
    the press would report a bag of failures as a bag of successes."""
    source, done, rings, items = _bags(m, count=2)
    # The first ring succeeds. The second fails its whole cap - and the
    # first one's success is sitting in the journal the entire time.
    journal = StubJournal(script=[StubJournal.SUCCESS]
                          + [StubJournal.FAIL] * 40)
    m["MAX_ATTEMPTS_PER_ITEM"] = 3
    said = _run(m, journal)

    check("the first ring is done", [i.Serial for i in done.Contains], [10])
    check("the second is still in the source bag",
          [i.Serial for i in source.Contains], [11])
    check("and the run stopped rather than claiming it",
          len([t for t in said if t.startswith("STOPPED:")]), 1)


def test_an_unreadable_answer_stops_the_run(m):
    """Out of residue, a reworded message, a menu that did not open - from
    in here they look identical, and all of them mean the next attempt is
    wasted too."""
    source, done, rings, items = _bags(m, count=3)
    journal = StubJournal(script=[["Something else entirely."]] * 40)
    m["ANSWER_TIMEOUT_MS"] = 0
    gumps = StubGumps()
    said = _run(m, journal, gumps=gumps)

    check("it pressed once and stopped", len(gumps.actions), 1)
    check("nothing was moved", items.moves, [])
    check("and it said so",
          len([t for t in said if "STOPPED:" in t]), 1)
    check("naming the timeout rather than a guess",
          len([t for t in said if "no success and no failure" in t]), 1)


def test_a_stop_message_beats_a_failure_on_the_same_attempt(m):
    """A shard that prints both "but fail" and "you do not have enough" would
    otherwise burn the whole per-item cap finding out what the first line
    already said."""
    check("the stop word wins",
          m["read_outcome"]([StubJournal.FAIL,
                             "You do not have enough magical residue."]),
          "stop")
    check("but a success still beats it",
          m["read_outcome"]([StubJournal.SUCCESS,
                             "You do not have enough magical residue."]),
          "ok")
    check("and a stop word alone is enough",
          m["read_outcome"](["That item cannot be imbued."]), "stop")


def test_the_per_item_cap_stops_the_whole_run(m):
    """An item that has failed twenty times is not unlucky, and the next
    item will not do any better."""
    source, done, rings, items = _bags(m, count=4)
    journal = StubJournal(script=[StubJournal.FAIL] * 80)
    m["MAX_ATTEMPTS_PER_ITEM"] = 5
    gumps = StubGumps()
    said = _run(m, journal, gumps=gumps)

    check("it gave the first ring exactly its cap", len(gumps.actions), 5)
    check("it did not move on to the second",
          [i.Serial for i in source.Contains], [10, 11, 12, 13])
    check("and it stopped", len([t for t in said if "STOPPED:" in t]), 1)
    check("saying how many times it tried",
          len([t for t in said if "failed 5 time(s) in a row" in t]), 1)


def test_the_run_budget_caps_the_whole_bag(m):
    """The per-item cap is per item. Twelve rings at twenty attempts each is
    two hundred and forty attempts' worth of ingredients."""
    source, done, rings, items = _bags(m, count=6)
    journal = StubJournal(script=[StubJournal.FAIL] * 200)
    m["MAX_ATTEMPTS_PER_ITEM"] = 99
    m["MAX_ATTEMPTS_PER_RUN"] = 7
    gumps = StubGumps()
    said = _run(m, journal, gumps=gumps)

    check("it pressed the budget and no more", len(gumps.actions), 7)
    check("and said what ran out",
          len([t for t in said if "attempt budget is spent" in t]), 1)


def test_it_refuses_when_the_two_bags_are_one(m):
    """The done bag is the only record of what is finished. One bag playing
    both parts would re-imbue everything it had already done."""
    source, done, rings, items = _bags(m, count=2)
    m["DONE_BAG_SERIAL"] = 1          # the source bag
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    gumps = StubGumps()
    said = _run(m, journal, gumps=gumps)

    check("it never pressed", gumps.actions, [])
    check("it moved nothing", items.moves, [])
    check("and it said why",
          len([t for t in said if "same container" in t]), 1)


def test_a_closed_menu_stops_before_anything_is_spent(m):
    source, done, rings, items = _bags(m, count=2)
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    gumps = StubGumps(present=False)
    said = _run(m, journal, gumps=gumps)

    check("nothing was pressed", gumps.actions, [])
    check("nothing was moved", items.moves, [])
    check("and it named the menu",
          len([t for t in said if "imbuing menu is not open" in t]), 1)


def test_a_menu_that_never_asks_for_a_target_stops(m):
    """The press went in and the server never asked. Targeting nothing and
    reading the journal anyway would blame the item."""
    source, done, rings, items = _bags(m, count=2)
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    target = ScriptedTarget(journal, has_target=False)
    said = _run(m, journal, target=target)

    check("it targeted nothing", target.executed, [])
    check("it moved nothing", items.moves, [])
    check("and it said what did not happen",
          len([t for t in said if "never asked for a target" in t]), 1)


def test_an_imbued_item_that_will_not_move_stops_the_run(m):
    """A drag that silently did nothing leaves a finished item in the source
    bag, where the next run imbues it a second time. That is a wasted item
    and a wasted set of ingredients, so it stops."""
    source, done, rings, items = _bags(m, count=2)
    items.refuses.add(10)
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    gumps = StubGumps()
    said = _run(m, journal, gumps=gumps)

    check("the drag was attempted", items.moves, [(10, 2, 0)])
    check("the ring is still in the source bag",
          [i.Serial for i in source.Contains], [10, 11])
    check("it did not go on to the second ring", len(gumps.actions), 1)
    check("and it said what would happen if it had",
          len([t for t in said if "imbued again next run" in t]), 1)


def test_it_leaves_no_target_cursor_behind_when_it_stops(m):
    """A run that halts with a live cursor puts it over whatever you click
    next."""
    source, done, rings, items = _bags(m, count=2)
    journal = StubJournal(script=[["Something else entirely."]] * 9)
    m["ANSWER_TIMEOUT_MS"] = 0
    target = ScriptedTarget(journal)
    _run(m, journal, target=target)

    check("the cursor was put away", target.cancelled > 0, True)


def test_containers_inside_the_source_bag_are_left_alone(m):
    """A pouch in the source bag is not a ring, and following it would imbue
    things you did not put there."""
    inner_ring = FakeItem(20, 0x108A, name="a ring in a pouch", parent=5)
    pouch = FakeItem(5, 0x0E79, container=True, contains=[inner_ring],
                     parent=1)
    ring = FakeItem(10, 0x108A, name="a ring", parent=1)
    source = FakeItem(1, 0x0E76, container=True, contains=[ring, pouch])
    done = FakeItem(2, 0x0E76, container=True)
    items = StubItems([source, done])
    m["Items"] = items
    m["SOURCE_BAG_SERIAL"] = 1
    m["DONE_BAG_SERIAL"] = 2

    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    target = ScriptedTarget(journal)
    _run(m, journal, target=target)

    check("only the loose ring was targeted", target.executed, [10])
    check("the pouch is untouched", [i.Serial for i in pouch.Contains], [20])


def test_the_journal_is_never_cleared(m):
    """Journal.Clear() throws away lines every other script running beside
    this one may be waiting on. Reading after a mark leaves it as found."""
    source, done, rings, items = _bags(m, count=2)
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9,
                          start=["an older line", "and another"])
    _run(m, journal)

    check("Clear was never called", journal.cleared, 0)
    check("and the older lines are still there",
          len([e for e in journal.lines if e.Text == "an older line"]), 1)


def test_a_mark_only_shows_what_came_after_it(m):
    source, done, rings, items = _bags(m, count=1)
    journal = StubJournal(start=["before one", "before two"])
    m["Journal"] = journal
    mark = m["journal_mark"]()
    journal._say("after one")

    check("the mark is the newest line's stamp", mark, 2.0)
    check("only the new line comes back",
          m["journal_since"](mark), ["after one"])
    check("an unreadable mark reads nothing",
          m["journal_since"](None), [])


def test_an_empty_source_bag_does_nothing_at_all(m):
    source, done, rings, items = _bags(m, count=0)
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    gumps = StubGumps()
    said = _run(m, journal, gumps=gumps)

    check("it never pressed", gumps.actions, [])
    check("and said so", len([t for t in said if "bag is empty" in t]), 1)


def test_setup_mode_spends_nothing(m):
    source, done, rings, items = _bags(m, count=2)
    m["SETUP_MODE"] = True
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    gumps = StubGumps()
    said = _run(m, journal, gumps=gumps)

    check("it never pressed", gumps.actions, [])
    check("it moved nothing", items.moves, [])
    check("it printed the gump that is open",
          len([t for t in said if "0x65290B89 is one of them" in t]), 1)
    check("and a line to paste",
          len([t for t in said if t.startswith("SOURCE_BAG_SERIAL = ")]), 1)


def test_setup_mode_says_so_when_the_menu_is_shut(m):
    source, done, rings, items = _bags(m, count=1)
    m["SETUP_MODE"] = True
    journal = StubJournal()
    gumps = StubGumps(open_ids=[0x11111111])
    said = _run(m, journal, gumps=gumps)

    check("it warned rather than reporting success",
          len([t for t in said if "is NOT open" in t]), 1)


def test_plan_only_spends_nothing(m):
    source, done, rings, items = _bags(m, count=3)
    m["PLAN_ONLY"] = True
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    gumps = StubGumps()
    said = _run(m, journal, gumps=gumps)

    check("it never pressed", gumps.actions, [])
    check("it moved nothing", items.moves, [])
    check("it listed every item",
          len([t for t in said if t.startswith("  would imbue ")]), 3)


def test_a_remembered_serial_that_is_not_a_container_is_refused(m):
    """The server reuses serials, so a remembered number may now be a
    dagger - and dragging a bag of rings into a dagger has no undo."""
    dagger = FakeItem(99, 0x0F51, name="a dagger")
    items = StubItems([dagger])
    m["Items"] = items
    check("a non-container is not a bag", m["container_at"](99), None)
    check("and neither is nothing at all", m["container_at"](0), None)
    check("nor a serial that is not there", m["container_at"](12345), None)


def test_the_item_list_is_rechecked_before_each_item(m):
    """The list is a snapshot taken before the first attempt, and an item can
    be gone by the time its turn comes."""
    source, done, rings, items = _bags(m, count=2)

    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)

    class Vanishing(ScriptedTarget):
        def TargetExecute(self, serial):
            ScriptedTarget.TargetExecute(self, serial)
            # The SECOND ring disappears while the first is being worked on.
            items.world.pop(11, None)

    target = Vanishing(journal)
    said = _run(m, journal, target=target)

    check("only the first ring was targeted", target.executed, [10])
    check("and the second was reported, not pressed at",
          len([t for t in said if "no longer there" in t]), 1)


def test_the_press_goes_to_the_configured_gump_and_button(m):
    """The button is the one your own hand press used. A script that pressed
    a different one would imbue with a different property."""
    source, done, rings, items = _bags(m, count=1)
    journal = StubJournal(script=[StubJournal.SUCCESS])
    gumps = StubGumps()
    _run(m, journal, gumps=gumps)

    check("one press", len(gumps.actions), 1)
    check("at the configured gump and button", only(gumps.actions),
          (m["IMBUE_GUMP"], m["IMBUE_BUTTON"]))
    # AND THE SHIPPED DEFAULTS ARE THE RECORDED ONES. The check above reads
    # both numbers out of the module, so changing either would satisfy it
    # while pressing something else entirely - two values agreeing with
    # themselves. These are the numbers off the recording.
    check("the shipped gump is the recorded one", m["IMBUE_GUMP"],
          0x65290B89)
    check("and so is the shipped button", m["IMBUE_BUTTON"], 10008)


def test_max_items_caps_what_one_run_looks_at(m):
    source, done, rings, items = _bags(m, count=5)
    m["MAX_ITEMS"] = 2
    journal = StubJournal(script=[StubJournal.SUCCESS] * 9)
    target = ScriptedTarget(journal)
    said = _run(m, journal, target=target)

    check("it worked on two", target.executed, [10, 11])
    check("and said it was capping",
          len([t for t in said if "MAX_ITEMS is 2" in t]), 1)


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------

def main():
    tests = [(name, obj) for name, obj in sorted(globals().items())
             if name.startswith("test_") and callable(obj)]
    ran = 0
    for name, test in tests:
        env = load_script(misc=StubMisc())
        try:
            test(env)
        except Exception as err:
            FAILURES.append("%s raised %r" % (name, err))
        ran += 1

    if FAILURES:
        print("FAILED (%d):" % len(FAILURES))
        for line in FAILURES:
            print("  " + line)
        return 1
    print("OK - %d tests" % ran)
    return 0


if __name__ == "__main__":
    sys.exit(main())
