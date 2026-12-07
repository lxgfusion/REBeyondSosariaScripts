"""
Imbuer - every item in a bag, imbued until it takes.
====================================================

For Razor Enhanced (IronPython 3.4). Target: the UOAlive / Beyond Sosaria
freeshard.

THE ROUND
---------
    YOU imbue the FIRST item by hand. That is where the property and its
    intensity get chosen, and this script never chooses either.
    LEAVE THE IMBUING MENU OPEN.

    Then, for every item in the SOURCE bag:
        press the menu's button           (the same one your hand press used)
        target the item
        read the journal for the answer
        success -> drag the item to the DONE bag, move on
        failure -> try the SAME item again
    until the source bag is empty, or something says stop.

THE DONE BAG IS THE PROGRESS RECORD, and that is the whole of why it exists.
An imbued item does not announce itself in any way this script can read back
later - the property is just another tooltip line, and a ring that had Hit
Chance Increase on it before you started looks exactly like one that has just
been given it. So "done" is a PLACE, not a flag: an item that made it to the
DONE bag is finished, an item still in the source bag is not. Stop the script
half way and run it again and it picks up exactly where it was, because the
bags still say so. Drop the one you imbued by hand into the DONE bag and it
is never touched.

IT STOPS RATHER THAN GUESSES
----------------------------
Every attempt costs ingredients whether it succeeds or fails. That one fact
decides the whole shape of this script.

    * An answer it does not recognise STOPS THE RUN. Out of residue, out of
      essence, a menu that did not open, a message this shard words
      differently - from in here they all look identical, and all of them
      mean the next attempt is wasted too. It says which item and how far it
      got.
    * MAX_ATTEMPTS_PER_ITEM caps one item, MAX_ATTEMPTS_PER_RUN caps the
      whole run, and hitting either stops rather than moving on. An item that
      has failed twenty times in a row is not unlucky.
    * PLAN_ONLY lists what it would work on and spends nothing. Run that
      first on a bag you have not used before.

WHAT THIS IS NOT
----------------
It is not the recorded macro, which was two items long:

    Gumps.WaitForGump(<the imbuing menu>, 10000)
    Gumps.SendAction(<the imbuing menu>, 10008)
    Target.WaitForTarget(10000, False)
    Target.TargetExecute(<one ring's serial>)
    ... and the same four lines again for the second ring

(The real numbers are deliberately not reproduced here. The shared copy of
every script in this repo carries example serials only - see CLAUDE.md.)

Three things in it do not survive being repeated:

  * THE SERIALS ARE ONE RING EACH. The number in the recording is that ring
    and no other; the next bag of rings has none of those numbers in it.
    Only the CONTAINERS are stable, which is why the two bags are the only
    serials configured here and every item is found by looking in a bag.
  * IT NEVER READS THE ANSWER. A recorded macro cannot tell success from
    failure, so replaying it imbues each item exactly once and walks away
    from the ones that failed - which is the whole job.
  * NO PAUSE ANYWHERE. A recorder replays instantly; the server does not
    answer instantly, and a drag has roughly a 900ms limit.

SETUP
-----
1.  Run once with SETUP_MODE = True. It prints:
        - every gump id open right now, so IMBUE_GUMP can be confirmed
        - what is in the bag you target, with graphics
        - a paste-ready CONFIG block
    It spends nothing and imbues nothing.

2.  Put the two serials in the CONFIG band below, or leave them at
    0x00000000 and the script asks you to target the bags each run.
    REAL SERIALS DO NOT GO IN THIS FILE: they live in
    .local/Imbuer.serials.py and reach the live copy through
    `python tools/sync_serials.py --deploy Imbuer.py`. The copy in the repo
    ships 0x00000000 on purpose.

3.  Confirm IMBUE_GUMP and IMBUE_BUTTON against your own recording. The
    button is the one YOUR hand press used - record yourself imbuing one
    item and read the SendAction line.

4.  Check SUCCESS_TEXTS and FAIL_TEXTS against your journal. They are
    matched as lowercase substrings of a whole journal line. If the shard
    words either one differently the run stops on the first item rather than
    guessing, and the journal will show you what it actually said.

USE
---
1.  Put the items to imbue in the SOURCE bag. Put nothing else in it.
2.  Have an empty DONE bag with room for all of them.
3.  Imbue ONE item by hand, setting the property and intensity you want.
    Put that item in the DONE bag.
4.  LEAVE THE IMBUING MENU OPEN.
5.  Run this.

It prints a line per item and a summary at the end. Stop it at any time -
the bags hold the progress, so starting again costs nothing but the attempt
it was in the middle of.
"""

SCRIPT_VERSION = "2026-11-30.1-imbue"

# =============================================================================
# CONFIG - THE THINGS YOU MUST SET
# =============================================================================

# The two bags. Leave either at 0x00000000 and the script asks you to target
# it at startup instead. A remembered serial is re-checked as a container
# before it is used, because the server reuses serials.
# >>> SERIALS
SOURCE_BAG_SERIAL = 0x00000000     # the items still to imbue
DONE_BAG_SERIAL = 0x00000000       # where a successful one goes
# <<< SERIALS

# The imbuing menu, from the recording. Gump ids are stable on this shard -
# Sandmaker, resource_order_runner and harvest_runner all share one - but
# SETUP_MODE prints what is open so this can be confirmed rather than hoped.
IMBUE_GUMP = 0x65290B89

# The button your own hand press used. 10008 is from the recording.
IMBUE_BUTTON = 10008

# WHAT THE JOURNAL SAYS. Lowercase substrings, matched against a whole
# journal line. Keep them long enough to be unambiguous and short enough to
# survive the shard rewording the edges.
SUCCESS_TEXTS = (
    "you successfully imbue the item",
)
FAIL_TEXTS = (
    "attempt to imbue the item, but fail",
)

# Messages that mean DO NOT TRY AGAIN - the next attempt would fail the same
# way and cost the same ingredients. These are guesses at the wording and
# cost nothing if they never match: an unrecognised answer stops the run
# anyway. Add whatever your shard actually says once you have seen it.
STOP_TEXTS = (
    "you do not have enough",
    "you lack the required",
    "you do not have the required",
    "cannot be imbued",
    "maximum intensity",
)

# THE CAPS. Every attempt costs ingredients, so these are the difference
# between a bad batch and an empty stock.
MAX_ATTEMPTS_PER_ITEM = 20     # one item's patience
MAX_ATTEMPTS_PER_RUN = 400     # the whole run's budget
MAX_ITEMS = 120                # how many items one run will look at

# Timings, in milliseconds.
GUMP_TIMEOUT_MS = 10000        # waiting for the imbuing menu
TARGET_TIMEOUT_MS = 10000      # waiting for it to ask for a target
ANSWER_TIMEOUT_MS = 6000       # waiting for the journal to say what happened
ANSWER_POLL_MS = 200           # how often the journal is re-read
ATTEMPT_PAUSE_MS = 600         # after targeting, before reading the answer
MOVE_PAUSE_MS = 1000           # after a drag; the limit is around 900
CONTENTS_TIMEOUT_MS = 3000     # waiting for a bag's contents to arrive

# Print the setup report and stop. Spends nothing.
SETUP_MODE = False

# List what would be worked on and stop. Spends nothing.
PLAN_ONLY = False

# Journal hues.
HUE_INFO = 68
HUE_GOOD = 68
HUE_WARN = 33
HUE_BAD = 33
HUE_TITLE = 1153


# =============================================================================
# The script
# =============================================================================

def log(text, hue=HUE_INFO):
    try:
        Misc.SendMessage(str(text), int(hue))
    except Exception:
        pass


def sleep_ms(milliseconds):
    try:
        Misc.Pause(int(max(0, milliseconds)))
    except Exception:
        pass


def hex8(value):
    try:
        return "0x%08X" % (int(value) & 0xFFFFFFFF)
    except Exception:
        return "0x????????"


# -- the world -------------------------------------------------------------

def find_item(serial):
    try:
        return Items.FindBySerial(int(serial))
    except Exception:
        return None


def is_container(item):
    try:
        return bool(item.IsContainer)
    except Exception:
        return False


def item_name(item):
    """A readable name, falling back to the graphic when the server sends
    none - two unnamed rings must never print identically."""
    for attempt_at in ("Name",):
        try:
            text = str(getattr(item, attempt_at, "") or "").strip()
            if text:
                return text
        except Exception:
            pass
    try:
        return "item %s (0x%04X)" % (hex8(item.Serial), int(item.ItemID))
    except Exception:
        return "an item"


def container_at(serial):
    """The container at `serial`, or None.

    RE-CHECKED AS A CONTAINER, NOT MERELY FOUND. The server reuses serials,
    so a remembered number may now be a dagger, and dragging a bag of rings
    into a dagger is not a thing with an undo.
    """
    try:
        if not int(serial or 0):
            return None
    except Exception:
        return None
    item = find_item(serial)
    if item is None or not is_container(item):
        return None
    return item


def ask_for_container(what):
    """Target prompt for one bag. The container, or None."""
    log("Target the %s." % what, HUE_TITLE)
    try:
        picked = Target.PromptTarget("Target the %s" % what)
    except Exception as err:
        log("The targeting prompt failed: %r" % (err,), HUE_BAD)
        return None
    bag = container_at(picked)
    if bag is None:
        log("That is not a container.", HUE_BAD)
        return None
    return bag


def resolve_bag(serial, what):
    """The configured bag, or the one you target. None when neither works."""
    bag = container_at(serial)
    if bag is not None:
        return bag
    return ask_for_container(what)


def open_container(bag):
    try:
        Items.UseItem(bag)
    except Exception:
        pass
    try:
        Items.WaitForContents(bag, CONTENTS_TIMEOUT_MS)
    except Exception:
        pass


def contents(bag):
    """Every plain item in `bag`, nearest thing to "what you can see in it".

    CONTAINERS INSIDE IT ARE LEFT ALONE and so is anything inside them. A
    pouch in the source bag is not a ring, and following it would imbue
    things you did not put there.
    """
    open_container(bag)
    out = []
    try:
        inside = list(bag.Contains or [])
    except Exception:
        inside = []
    for item in inside:
        if item is None or is_container(item):
            continue
        out.append(item)
    return out


# -- the journal -----------------------------------------------------------

def journal_mark():
    """The newest timestamp in the journal right now, or None if unreadable.

    A MARK, NOT A CLEAR. Journal.Clear() throws away lines every other script
    running beside this one may be waiting on - a word said in the window
    before one is gone for good. Reading only what arrived after a mark
    leaves the journal exactly as it was found.
    """
    try:
        entries = Journal.GetJournalEntry(float(-1))
    except Exception:
        return None
    newest = -1.0
    for entry in (entries or []):
        try:
            newest = max(newest, float(entry.Timestamp))
        except Exception:
            pass
    return newest


def journal_since(mark):
    """Every line that arrived after `mark`."""
    if mark is None:
        return []
    try:
        entries = Journal.GetJournalEntry(float(mark))
    except Exception:
        return []
    out = []
    for entry in (entries or []):
        try:
            out.append(str(entry.Text or ""))
        except Exception:
            pass
    return out


def says(lines, texts):
    """Does any line hold any of `texts`? Lowercase substring either way."""
    low = [str(line or "").lower() for line in (lines or [])]
    for text in (texts or ()):
        needle = str(text or "").lower()
        if not needle:
            continue
        for line in low:
            if needle in line:
                return True
    return False


def read_outcome(lines):
    """"ok", "stop", "fail" or "" - what the journal says about one attempt.

    THE ORDER IS THE POINT. Success answers first because it is the only
    definitive good news. STOP ANSWERS BEFORE FAILURE: a run that is out of
    ingredients prints something in the stop list and nothing in the fail
    list, but a shard that prints both would otherwise burn the whole
    per-item cap finding out what the first line already said.
    """
    if says(lines, SUCCESS_TEXTS):
        return "ok"
    if says(lines, STOP_TEXTS):
        return "stop"
    if says(lines, FAIL_TEXTS):
        return "fail"
    return ""


def wait_outcome(mark):
    """Poll the journal until it answers or ANSWER_TIMEOUT_MS runs out."""
    waited = 0
    while True:
        answer = read_outcome(journal_since(mark))
        if answer:
            return answer
        if waited >= ANSWER_TIMEOUT_MS:
            return ""
        sleep_ms(ANSWER_POLL_MS)
        waited += ANSWER_POLL_MS


# -- one attempt -----------------------------------------------------------

def menu_open():
    try:
        return bool(Gumps.WaitForGump(IMBUE_GUMP, GUMP_TIMEOUT_MS))
    except Exception:
        return False


def ask_for_target():
    try:
        return bool(Target.WaitForTarget(TARGET_TIMEOUT_MS, False))
    except Exception:
        return False


def drop_target():
    """Put the cursor away. Called on every stop, so a run that halts does
    not leave a live target cursor over the next thing you click."""
    try:
        Target.Cancel()
    except Exception:
        pass


def attempt(serial):
    """One press and one target. ("ok" / "fail" / "stop", why).

    THE MARK IS TAKEN BEFORE THE PRESS. Taking it afterwards would race the
    server's answer, and reading the whole journal instead would let the
    PREVIOUS item's success answer for this one - which is the quiet way a
    script like this reports a bag of failures as a bag of successes.
    """
    if not menu_open():
        return "stop", "the imbuing menu is not open"

    mark = journal_mark()
    if mark is None:
        return "stop", "the journal could not be read"

    try:
        Gumps.SendAction(IMBUE_GUMP, IMBUE_BUTTON)
    except Exception as err:
        return "stop", "the menu button would not press: %r" % (err,)

    if not ask_for_target():
        return "stop", "the menu never asked for a target"

    try:
        Target.TargetExecute(int(serial))
    except Exception as err:
        drop_target()
        return "stop", "the item could not be targeted: %r" % (err,)

    sleep_ms(ATTEMPT_PAUSE_MS)
    answer = wait_outcome(mark)
    if answer == "ok":
        return "ok", ""
    if answer == "fail":
        return "fail", ""
    if answer == "stop":
        return "stop", "the journal said to stop"
    return "stop", ("no success and no failure in %d ms - see the journal"
                    % ANSWER_TIMEOUT_MS)


def put_in_done(serial, done_bag):
    """Drag a finished item to the DONE bag. True when it got there.

    LOOKED AT AFTERWARDS, NOT ASSUMED. The drag is the only record that this
    item is finished, so a drag that silently did nothing would leave it in
    the source bag to be imbued a second time on the next run.
    """
    item = find_item(serial)
    if item is None:
        return False
    try:
        Items.Move(item, done_bag, 0)
    except Exception as err:
        log("Could not move it to the done bag: %r" % (err,), HUE_BAD)
        return False
    sleep_ms(MOVE_PAUSE_MS)
    moved = find_item(serial)
    if moved is None:
        return False
    try:
        return int(moved.Container) == int(done_bag.Serial)
    except Exception:
        return False


def imbue_one(serial, name, done_bag, budget):
    """Attempt one item until it takes. ("ok" / "stop", why)."""
    for tries in range(1, int(MAX_ATTEMPTS_PER_ITEM) + 1):
        if budget[0] <= 0:
            return "stop", "the run's attempt budget is spent"
        budget[0] -= 1

        answer, why = attempt(serial)
        if answer == "stop":
            return "stop", why
        if answer == "ok":
            log("  %s imbued on attempt %d." % (name, tries), HUE_GOOD)
            if not put_in_done(serial, done_bag):
                return "stop", ("%s was imbued but would not go in the done "
                                "bag - it would be imbued again next run"
                                % name)
            return "ok", ""
        log("  %s failed attempt %d." % (name, tries), HUE_WARN)

    return "stop", ("%s failed %d time(s) in a row"
                    % (name, MAX_ATTEMPTS_PER_ITEM))


# -- the reports -----------------------------------------------------------

def setup_report():
    """What is open, what is in the bag, and a config block to paste."""
    log("Imbuer v%s - SETUP, nothing will be imbued." % SCRIPT_VERSION,
        HUE_TITLE)

    ids = []
    try:
        ids = [int(g) for g in (Gumps.AllGumpIDs() or [])]
    except Exception:
        pass
    if ids:
        log("Gump(s) open now: %s" % ", ".join(hex8(g) for g in ids),
            HUE_INFO)
        if IMBUE_GUMP in ids:
            log("IMBUE_GUMP %s is one of them." % hex8(IMBUE_GUMP), HUE_GOOD)
        else:
            log("IMBUE_GUMP %s is NOT open. Open the imbuing menu and run "
                "this again." % hex8(IMBUE_GUMP), HUE_WARN)
    else:
        log("No gump is open, or this client will not list them. Open the "
            "imbuing menu and run this again.", HUE_WARN)

    bag = resolve_bag(SOURCE_BAG_SERIAL, "SOURCE bag (the items to imbue)")
    if bag is None:
        log("No source bag, so there is nothing to report on.", HUE_WARN)
        return

    items = contents(bag)
    log("Source bag %s holds %d item(s):" % (hex8(bag.Serial), len(items)),
        HUE_INFO)
    for item in items[:MAX_ITEMS]:
        try:
            log("  %s  graphic 0x%04X  hue 0x%04X"
                % (item_name(item), int(item.ItemID), int(item.Hue)),
                HUE_INFO)
        except Exception:
            log("  %s" % item_name(item), HUE_INFO)

    log("PASTE THIS INTO THE CONFIG BAND (and the serials into "
        ".local/Imbuer.serials.py):", HUE_TITLE)
    log("SOURCE_BAG_SERIAL = %s" % hex8(bag.Serial), HUE_TITLE)
    log("IMBUE_GUMP = %s" % hex8(IMBUE_GUMP), HUE_TITLE)
    log("IMBUE_BUTTON = %d" % int(IMBUE_BUTTON), HUE_TITLE)


def plan_report(items):
    log("PLAN ONLY - nothing will be imbued.", HUE_TITLE)
    for item in items:
        log("  would imbue %s" % item_name(item), HUE_INFO)
    log("%d item(s), up to %d attempt(s) each, %d for the run."
        % (len(items), MAX_ATTEMPTS_PER_ITEM, MAX_ATTEMPTS_PER_RUN),
        HUE_INFO)


# -- the run ---------------------------------------------------------------

def main():
    log("Imbuer v%s" % SCRIPT_VERSION, HUE_TITLE)

    if SETUP_MODE:
        setup_report()
        return

    source = resolve_bag(SOURCE_BAG_SERIAL, "SOURCE bag (the items to imbue)")
    if source is None:
        log("No source bag - nothing to do.", HUE_BAD)
        return

    done = resolve_bag(DONE_BAG_SERIAL, "DONE bag (where finished items go)")
    if done is None:
        log("No done bag - nothing to do.", HUE_BAD)
        return

    # THE TWO BAGS CANNOT BE THE SAME ONE. They are what tells a finished
    # item from an unfinished one, and one bag playing both parts would
    # re-imbue everything it had already done, forever.
    try:
        if int(source.Serial) == int(done.Serial):
            log("The source bag and the done bag are the same container. "
                "The done bag is the only record of what is finished.",
                HUE_BAD)
            return
    except Exception:
        log("Could not read the bags' serials.", HUE_BAD)
        return

    items = contents(source)
    if not items:
        log("The source bag is empty.", HUE_WARN)
        return

    if len(items) > MAX_ITEMS:
        log("%d item(s) in the bag and MAX_ITEMS is %d - working on the "
            "first %d." % (len(items), MAX_ITEMS, MAX_ITEMS), HUE_WARN)
        items = items[:MAX_ITEMS]

    if PLAN_ONLY:
        plan_report(items)
        return

    log("%d item(s) to imbue. Up to %d attempt(s) each and %d for the run. "
        "Leave the imbuing menu open."
        % (len(items), MAX_ATTEMPTS_PER_ITEM, MAX_ATTEMPTS_PER_RUN),
        HUE_TITLE)

    # A LIST, NOT A COUNTER. The budget is read and written inside
    # imbue_one(), and a plain integer would be copied rather than shared.
    budget = [int(MAX_ATTEMPTS_PER_RUN)]
    finished = 0
    stopped = ""

    for item in items:
        # RE-CHECKED EVERY TIME. The list is a snapshot taken before the
        # first attempt, and an item can be gone by the time its turn comes.
        serial = None
        try:
            serial = int(item.Serial)
        except Exception:
            pass
        name = item_name(item)
        if serial is None or find_item(serial) is None:
            log("  %s is no longer there - skipped." % name, HUE_WARN)
            continue

        answer, why = imbue_one(serial, name, done, budget)
        if answer == "stop":
            stopped = why
            break
        finished += 1

    log("Imbued %d of %d item(s); %d attempt(s) left in the budget."
        % (finished, len(items), budget[0]),
        HUE_GOOD if finished else HUE_WARN)
    if stopped:
        drop_target()
        log("STOPPED: %s" % stopped, HUE_BAD)
        log("Nothing was guessed at. The source bag still holds everything "
            "that is not finished, so fixing the cause and running again "
            "costs nothing.", HUE_INFO)
    else:
        log("The source bag is done.", HUE_GOOD)


main()
