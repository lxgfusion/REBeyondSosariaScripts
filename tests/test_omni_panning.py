"""
Offline tests for Omni_Panning.py's Master Key unloading.
=========================================================

    python tests/test_omni_panning.py

WHY THIS PART. The owner turned on "Store everything in your Master Key
(never the bank)" and the run still went to a bank, and then died there:

    [Pan] Stopping: Your bank would not take 1 stack(s) of what you panned
    [16 Fire Ruby] -- it is full. Make room in your bank, then press Play.

The option was on in Setup.txt and the key was in the pack, so the only way
that message can appear is master_unload() answering False and unload()
falling through to _unload() -- the bank. It did that because the key's
context menu was asked for ONE exact label, "refill from stock", and a menu
worded "Fill from backpack" (which this shard also uses, and which
Omni_Panning's own storage-gump parser already lists) misses it.

So what is tested here is the promise the option makes, not the happy path:
with the option on and a key carried, NOTHING reaches a bank -- including
when the key refuses, which is the case that actually bit.

HOW IT LOADS. Omni_Panning is 5,700 lines, needs the whole RazorEnhanced API
and opens a window on import, so the functions under test are lifted out of
the shipped file by name with `ast` and exec'd against stubs. That keeps this
honest -- it is the shipped source, not a copy -- and immune to the rest of
the file changing. The script is live-only; there is no repo copy.
"""

import ast
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = r"E:\uoclients\RazorEnhanced\Scripts\Omni_Panning.py"

WANTED = ("context_fill", "master_fill_stop", "master_key", "master_said",
          "master_pace", "master_absorb", "master_unload", "bank_checks",
          "is_check", "opt")

# LIFTED, NEVER RETYPED. These were first written out by hand in the stub env,
# which meant the lifted functions read the TEST's idea of them and not the
# script's -- so reverting MASTER_FILL_LABELS to the single wording, the exact
# bug this suite exists for, changed nothing any check could see and the
# mutation survived all 39 of them. A test that supplies the value it is
# checking is a test of itself.
CONSTS = ("MASTER_FILL_LABELS", "MASTER_KEY_ID", "MASTER_KEY_HUE",
          "MASTER_KEY_NAME", "MASTER_PACE_S", "STORAGE_GUMP",
          "PAN_STORE_WAIT_RE")

FAILURES = []


def check(label, got, want):
    ok = got == want
    if not ok:
        FAILURES.append(label)
    print("%-4s %-56s got=%-26r want=%r"
          % ("ok" if ok else "FAIL", label, got, want))


def at(seq, i, attr=None):
    """seq[i], or a sentinel -- NEVER a raw index.

    A mutation that shortens a list would otherwise raise IndexError, stop the
    whole suite, and have its real verdict never reached: an errored mutation
    is not a caught one.
    """
    try:
        item = list(seq)[i]
    except Exception:
        return "<no item %d>" % i
    return getattr(item, attr, "<no %s>" % attr) if attr else item


# --- the world ---------------------------------------------------------------

LOGGED = []
PAUSED = []
BANKS_OPENED = []
MOVED = []


class StubItem(object):
    def __init__(self, serial, item_id=0, hue=0, name=""):
        self.Serial = serial
        self.ItemID = item_id
        self.Hue = hue
        self.Name = name
        self.Amount = 1


# The owner's own key, from the Item Inspector (2026-12-05): "Master Keys",
# ItemID 0x176B, Color 0x0481, Blessed, 5 stones, loose in the backpack.
def a_master_key(serial=0x4335A205, item_id=0x176B, hue=0x0481,
                 name="Master Keys"):
    return StubItem(serial, item_id, hue, name)


def a_check(serial=0xC0FFEE):
    return StubItem(serial, 0x14F0, 0, "a bank check")


# 16 Fire Ruby -- the stack named in the stop message.
def a_gem(serial=0xF17E):
    return StubItem(serial, 0x3195, 0, "Fire Ruby")


class StubItems(object):
    """Items.* for the cashing path.

    USING A CHECK REMOVES IT FROM THE PACK, which is what cashing looks like
    from this side -- the gold it turns into is the shard's business and
    nothing here claims anything about it. A serial in CASH_FAILS[0] is left
    where it is, for the one case that is about a check that will not cash.
    """

    def __init__(self):
        self.used = []

    def UseItem(self, item):
        serial = getattr(item, "Serial", item)
        self.used.append(serial)
        if serial in CASH_FAILS[0]:
            return
        PACK[0] = [it for it in PACK[0] if it.Serial != serial]


CASH_FAILS = [set()]
ITEMS = StubItems()


class StubMisc(object):
    """WaitForContext returns whatever MENU[0] holds; ContextReply records."""

    def __init__(self):
        self.replied = []

    def WaitForContext(self, serial, ms, showgump=None):
        return list(MENU[0])

    def ContextReply(self, serial, label):
        self.replied.append((serial, label))

    def Pause(self, ms):
        PAUSED.append(ms)

    def SendMessage(self, text, hue=0):
        LOGGED.append(text)


class StubEntry(object):
    """A context menu row. RazorEnhanced exposes the text as .Entry."""

    def __init__(self, text):
        self.Entry = text


MENU = [[]]
MISC = StubMisc()
PACK = [[]]
SETTINGS = {}
STOP_RUN = [None]


def load():
    """Lift the functions under test and give them a stub world."""
    with io.open(SCRIPT, encoding="utf-8") as handle:
        source = handle.read()
    tree = ast.parse(source)
    wanted = [n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name in WANTED]
    missing = set(WANTED) - set(n.name for n in wanted)
    if missing:
        print("MISSING from Omni_Panning: %s" % ", ".join(sorted(missing)))
        sys.exit(1)

    env = {
        "re": re,
        "Misc": MISC,
        "Items": ITEMS,
        "CHECK_CASH_MS": 500,
        "log": lambda msg, hue=68: LOGGED.append(msg),
        "doing": lambda text: None,
        "HUE_BAD": 33,
        "HUE_GOOD": 68,
        "SETTINGS": SETTINGS,
        "DEFAULTS": {"master_key": "1"},
        "STOP_RUN": STOP_RUN,
        # MASTER_KEY_ID, MASTER_KEY_HUE, MASTER_KEY_NAME,
        # MASTER_FILL_LABELS, MASTER_PACE_S, STORAGE_GUMP and
        # PAN_STORE_WAIT_RE are LIFTED below, not written here -- see CONSTS.
        "MASTER_SAID": {},
        "MASTER_LAST": [0.0],
        "pack_items": lambda: list(PACK[0]),
        "name_of": lambda it: getattr(it, "Name", "") or "",
        "close_storage": lambda: None,
        "wait_for_gump_present": lambda gid, ms: 0,
        "newest_journal_timestamp": lambda: 0,
        "journal_texts_after": lambda stamp: list(JOURNAL[0]),
        # THE KEY ACTUALLY TAKING THINGS is modelled by ABSORBS: what the key
        # swallows out of the pack when it is answered. The real one is the
        # server doing it; what this file is about is what the script does
        # with the outcome, not how many stacks moved.
        "file_orders_at_home": lambda: None,
        "open_a_bank": _open_a_bank,
        "move_all": _move_all,
        "bank_refused": lambda what: False,
        "Player": _PLAYER,
        "time": _CLOCK,
    }
    # The constants first, one at a time, so a line that needs something
    # the stub world has not got is skipped rather than taking the rest with
    # it. Every name CONSTS asks for is then checked to have arrived -- a
    # table that failed to build shows up as a missing name, not as a quietly
    # empty one.
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                getattr(t, "id", None) in CONSTS for t in node.targets):
            try:
                exec(compile(ast.Module(body=[node], type_ignores=[]),
                             SCRIPT, "exec"), env)
            except Exception:
                pass
    absent = [c for c in CONSTS if c not in env]
    if absent:
        print("MISSING from Omni_Panning: %s" % ", ".join(sorted(absent)))
        sys.exit(1)

    exec(compile(ast.Module(body=wanted, type_ignores=[]), SCRIPT, "exec"),
         env)
    return env


JOURNAL = [[]]
ABSORBS = [True]


def _open_a_bank():
    BANKS_OPENED.append(True)
    return StubItem(0xBA14, name="a bank box")


def _move_all(items, dest_serial):
    MOVED.extend(items)
    return len(list(items))


class _Player(object):
    Weight = 300
    MaxWeight = 550


class _Clock(object):
    def __init__(self):
        self.now = 10000.0

    def time(self):
        return self.now


_PLAYER = _Player()
_CLOCK = _Clock()


def reset(menu=None, pack=None, master_key_on=True, absorbs=True,
          journal=None):
    """A clean world for one case. EVERY recorder is cleared here.

    The lists are read by the checks that follow, so a case that forgot to
    clear one would read the previous case's bank trips and pass or fail for
    reasons that have nothing to do with it.
    """
    del LOGGED[:], PAUSED[:], BANKS_OPENED[:], MOVED[:], MISC.replied[:]
    del ITEMS.used[:]
    CASH_FAILS[0] = set()
    MENU[0] = [StubEntry(t) for t in (menu if menu is not None
                                      else ["Open", "Refill from stock"])]
    PACK[0] = list(pack or [])
    JOURNAL[0] = list(journal or [])
    ABSORBS[0] = absorbs
    STOP_RUN[0] = None
    SETTINGS.clear()
    SETTINGS["master_key"] = "1" if master_key_on else "0"
    _CLOCK.now += 100.0          # past every pace window


def absorbing(m):
    """master_absorb with the key actually swallowing the pack, when
    ABSORBS[0]. The real key empties the pack server-side between the two
    pack reads; the stub does it when the menu is answered."""
    real = m["context_fill"]

    def fill(serial, labels=None):
        got = real(serial) if labels is None else real(serial, labels)
        if got[0] and ABSORBS[0]:
            PACK[0] = [it for it in PACK[0]
                       if it.ItemID == 0x176B or "key" in (it.Name or "").lower()]
        return got

    m["context_fill"] = fill
    return m


def main():
    m = load()

    print("=" * 100)
    print("1. THE MENU IS ASKED FOR EITHER WORDING")
    print("=" * 100)
    print("   One exact label was matched before today, and a key whose menu")
    print("   says the other one sent a whole unload to the bank.")
    print()

    reset(menu=["Open", "Refill from stock", "Empty"])
    check("'Refill from stock' is answered", m["context_fill"](1)[0], True)
    check("   and the real label is replied, not the lowercase one",
          at(MISC.replied, 0, None), (1, "Refill from stock"))

    reset(menu=["Open", "Fill from backpack"])
    check("'Fill from backpack' is answered too -- THE BUG",
          m["context_fill"](1)[0], True)
    check("   with that wording replied back",
          at(MISC.replied, 0, None), (1, "Fill from backpack"))

    reset(menu=["Open", "REFILL FROM STOCK"])
    check("case does not matter", m["context_fill"](1)[0], True)
    reset(menu=["Open", "  Refill from stock  "])
    check("nor does padding", m["context_fill"](1)[0], True)

    reset(menu=["Open", "Add", "Purge"])
    picked, offered = m["context_fill"](1)
    check("a menu with no fill entry is refused", picked, False)
    # THE DIAGNOSTIC. "offered no Refill from stock" could not tell a menu
    # worded differently from a menu that never opened, and those need
    # opposite fixes. Naming the entries is what makes the next one a
    # one-line change.
    check("   and it names what the menu DID say", offered, "Open, Add, Purge")
    check("   nothing was answered", MISC.replied, [])

    reset(menu=[])
    picked, offered = m["context_fill"](1)
    check("a menu that never opened is told apart from a worded one",
          (picked, offered), (False, "nothing at all"))

    reset(menu=["Open", "Destroy"])
    check("a non-fill entry is never answered by accident",
          m["context_fill"](1)[0], False)

    print()
    print("=" * 100)
    print("2. THE KEY IS FOUND")
    print("=" * 100)
    reset(pack=[a_gem(), a_master_key()])
    check("by ItemID and hue", at([m["master_key"]()], 0, "Serial"),
          0x4335A205)
    # A dyed key still has to be found: the same lesson as petcommandcenter2's
    # statues -- a hue is a hint, never an identity.
    reset(pack=[a_master_key(hue=0x0026)])
    check("and by name when the hue has changed",
          at([m["master_key"]()], 0, "Serial"), 0x4335A205)
    reset(pack=[a_gem()])
    check("absent when there is none", m["master_key"](), None)

    print()
    print("=" * 100)
    print("3. THE PROMISE: WITH THE OPTION ON, NOTHING REACHES A BANK")
    print("=" * 100)
    print("   This is the whole point. The option's own text is 'Store")
    print("   everything in your Master Key (never the bank)'.")
    print()

    m = absorbing(m)

    reset(pack=[a_gem(), a_master_key()])
    check("a normal unload answers True, so unload() skips _unload()",
          m["master_unload"](), True)
    check("   and no bank was opened", BANKS_OPENED, [])
    check("   nothing was left to stop the run for", STOP_RUN[0], None)

    # THE CASE THAT BIT. The key is right there and its menu offers no fill.
    reset(pack=[a_gem(), a_master_key()], menu=["Open", "Add"])
    answer = m["master_unload"]()
    check("A KEY THAT WILL NOT FILL STILL ANSWERS True -- no bank",
          answer, True)
    check("   and no bank was opened", BANKS_OPENED, [])
    check("   the run is stopped instead", STOP_RUN[0] is not None, True)
    check("   saying the bank was not used",
          "nothing was put in the bank" in (STOP_RUN[0] or ""), True)
    check("   and naming what the menu said",
          "Open, Add" in (STOP_RUN[0] or ""), True)

    # A stop already set is not overwritten: the FIRST reason is the useful
    # one, and the loop reports whatever is in STOP_RUN.
    reset(pack=[a_master_key()], menu=["Open"])
    STOP_RUN[0] = "an earlier reason"
    m["master_unload"]()
    check("an existing stop reason is kept", STOP_RUN[0], "an earlier reason")

    print()
    print("   -- the two fallbacks that are deliberate, and stay --")
    reset(pack=[a_gem(), a_master_key()], master_key_on=False)
    check("option off: False, so the unload goes on as it always did",
          m["master_unload"](), False)
    check("   and nothing was stopped", STOP_RUN[0], None)

    reset(pack=[a_gem()])
    check("no key in the pack: False, same reason",
          m["master_unload"](), False)
    check("   with the run left running", STOP_RUN[0], None)
    check("   and it says so",
          any("none is in your pack" in t for t in LOGGED), True)

    print()
    print("=" * 100)
    print("4. HARRY'S CHECKS ARE CASHED, NOT KEYED AND NOT BANKED")
    print("=" * 100)
    print("   Owner, 2026-12-05: \"they just need to be double clicked in")
    print("   the backpack, as they cannot be keyed\". This section replaced")
    print("   one that asserted the opposite -- checks into the Master Key --")
    print("   which was my wrong answer to the same bank trip.")
    print()

    one, two = a_check(0xC0FFEE), a_check(0xC0FFEF)
    reset(pack=[one, two, a_master_key()])
    m["bank_checks"]()
    check("every check is double-clicked", sorted(ITEMS.used),
          [0xC0FFEE, 0xC0FFEF])
    check("   no bank is opened", BANKS_OPENED, [])
    check("   nothing is moved anywhere", MOVED, [])
    # THE KEY IS NOT EVEN ASKED. A check has no row to go into, so touching
    # the key here would be a wasted click against its 3-second timer and a
    # log line that was not true.
    check("   and the Master Key is not touched", MISC.replied, [])
    check("   it says how many were cashed",
          any("Cashed 2 of 2 check(s)" in t for t in LOGGED), True)
    # WHERE THE MONEY WENT. Cashing auto-deposits to the bank account (owner,
    # 2026-12-05), so the gold never reaches the pack. Pinned because this is
    # the one user-visible claim the line makes, and an earlier draft of it
    # reported the pack weight instead -- which would have read as though the
    # gold had landed there.
    check("   and that the gold is banked, not in the pack",
          any("the gold is in your bank account" in t for t in LOGGED), True)

    reset(pack=[a_check(), a_master_key()], master_key_on=False)
    m["bank_checks"]()
    check("with the option OFF the bank trip is unchanged",
          len(BANKS_OPENED), 1)
    check("   and nothing was cashed", ITEMS.used, [])

    # NO KEY NEEDED. Unlike master_unload(), cashing works with an empty
    # pack, so there is no "no key, carry on as usual" fallback to make.
    reset(pack=[a_check()])
    m["bank_checks"]()
    check("the option alone is enough -- no key in the pack",
          len(ITEMS.used), 1)
    check("   and still no bank", BANKS_OPENED, [])

    reset(pack=[a_check(0xC0FFEE), a_check(0xC0FFEF), a_master_key()])
    CASH_FAILS[0] = set([0xC0FFEF])
    m["bank_checks"]()
    check("a check that will not cash is counted honestly",
          any("Cashed 1 of 2 check(s)" in t for t in LOGGED), True)
    check("   and named",
          any("would not cash" in t for t in LOGGED), True)
    # NOT A STOP: it is not a full bank, and the pack-full handling in
    # pan_or_unload() already stops the run if the weight becomes a problem.
    check("   but the run is not stopped for it", STOP_RUN[0], None)
    check("   and it is still not sent to a bank", BANKS_OPENED, [])

    reset(pack=[a_master_key()])
    m["bank_checks"]()
    check("no checks: nothing happens at all",
          (BANKS_OPENED, ITEMS.used, MISC.replied), ([], [], []))

    print()
    print("=" * 100)
    print("5. THE SHORT-CIRCUIT IN unload(), AS SOURCE")
    print("=" * 100)
    print("   Everything above is about master_unload()'s answer. This is the")
    print("   one line that makes the answer mean anything.")
    print()
    source = io.open(SCRIPT, encoding="utf-8").read()
    tree = ast.parse(source)
    funcs = dict((n.name, n) for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef))
    body = ast.get_source_segment(source, funcs["unload"]) or ""
    check("unload() reaches _unload only when master_unload() is falsy",
          "True if master_unload() else _unload(" in body, True)

    # _unload IS THE ONLY ROUTE to the message the owner saw, so the
    # short-circuit above is the only thing standing in front of it.
    ul = ast.get_source_segment(source, funcs["_unload"]) or ""
    check('and _unload is what says "what you panned"',
          'bank_refused("what you panned")' in ul, True)
    check("it is called from exactly one place",
          sum(1 for n in ast.walk(tree)
              if isinstance(n, ast.Call)
              and getattr(n.func, "id", None) == "_unload"), 1)

    # NO SLOT LEFT UNGATED. open_a_bank() is the only way to a bank box, so
    # counting its callers is how "is there another bank trip?" is answered
    # without reading 5,700 lines again. Three: its own definition's use in
    # bank_checks, in _unload, and nothing else.
    callers = sorted(
        f.name for f in funcs.values()
        for n in ast.walk(f)
        if isinstance(n, ast.Call) and getattr(n.func, "id", None)
        == "open_a_bank")
    # STILL TWO. bank_checks() keeps its bank trip for when Master Key
    # storing is off -- cashing is gated on the option, not forced on
    # everyone. If that ever becomes unconditional this check is the one
    # that will say so, by dropping to ["_unload"].
    check("only two functions open a bank at all", callers,
          ["_unload", "bank_checks"])

    print()
    print("=" * 100)
    if FAILURES:
        print("%d FAILURE(S): %s" % (len(FAILURES), ", ".join(FAILURES)))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
