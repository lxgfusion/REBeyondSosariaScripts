"""Offline tests for Scripts/NetFarmer.py.

    python tests/test_netfarmer.py

Execs the real script with stub Razor globals and calls the real functions,
so there is no copied logic to drift.

WHAT MATTERS HERE. This script throws away consumables and drops an area
spell on its own caster, in a loop, unattended. So the checks that earn their
place are the ones about STOPPING and about NOT TOUCHING THE WRONG THING:

  * four nets per volley, each at a DIFFERENT tile
  * a refused spot costs a retry, not a net - and a net refused everywhere
    stops the run instead of being clicked for ever
  * it stops when the nets run out, on low health, and on death
  * it never treats a blue or a pet as something to burn
  * every cursor is cancelled before another is answered
"""
import ast
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "Scripts", "NetFarmer.py")

FAILURES = []


def check(label, got, want):
    ok = got == want
    if not ok:
        FAILURES.append(label)
    print("%s %-56s got=%-24r want=%r"
          % ("ok  " if ok else "FAIL", label, got, want))


# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

class StubItem(object):
    def __init__(self, serial, item_id, hue=0, name="", props=None,
                 root=0x40000001):
        self.Serial = serial
        self.ItemID = item_id
        self.Hue = hue
        self.Name = name
        self._props = list(props or [])
        self.RootContainer = root


class StubMobile(object):
    def __init__(self, serial, name, notoriety=3):
        self.Serial = serial
        self.Name = name
        self.Notoriety = notoriety


class StubFilter(object):
    """Mobiles.Filter(). Notorieties must behave like a .NET List."""
    def __init__(self):
        self.Enabled = False
        self.RangeMax = None
        self.IgnorePets = False
        self.Notorieties = _AddList()


class _AddList(list):
    def Add(self, value):
        self.append(value)


class StubMobiles(object):
    def __init__(self):
        self.world = []
        self.filters = []

    def Filter(self):
        return StubFilter()

    def ApplyFilter(self, flt):
        self.filters.append(flt)
        wanted = list(flt.Notorieties)
        return [m for m in self.world
                if not wanted or m.Notoriety in wanted]


class StubItems(object):
    def __init__(self):
        self.by_serial = {}
        self.pack = []
        self.used = []

    def add(self, item):
        self.by_serial[item.Serial] = item
        self.pack.append(item)
        return item

    def drop(self, serial):
        """What the server does when a net is really thrown."""
        item = self.by_serial.get(serial)
        if item is not None:
            item.RootContainer = 0
            self.pack = [i for i in self.pack if i.Serial != serial]

    def FindAllByID(self, item_id, hue, container, rng, ignore):
        return [i for i in self.pack
                if i.ItemID == item_id and (hue == -1 or i.Hue == hue)]

    def FindBySerial(self, serial):
        return self.by_serial.get(serial)

    def WaitForProps(self, item, delay):
        pass

    def GetPropStringList(self, item):
        return list(item._props)

    def UseItem(self, serial):
        self.used.append(serial)


class StubTarget(object):
    def __init__(self):
        self.cancels = 0
        self.executed = []
        self.relative = []
        self.events = []            # ordered: "cancel" / "execute"
        self.tiles = []
        self.cursor_for_net = True
        self.cursor_for_spell = True
        self.waits = []

    def Cancel(self):
        self.cancels += 1
        self.events.append("cancel")

    def WaitForTarget(self, delay, noshow=False):
        self.waits.append("WaitForTarget")
        return self.cursor_for_net

    def WaitForTargetOrFizzle(self, delay, noshow=False):
        self.waits.append("WaitForTargetOrFizzle")
        return self.cursor_for_spell

    def TargetExecute(self, *args):
        # TWO SHAPES: TargetExecute(serial) for the spell, and
        # TargetExecute(x, y, z) for a tile under the "around" aim mode.
        if len(args) == 3:
            self.tiles.append(tuple(args))
        else:
            self.executed.append(args[0])
        self.events.append("execute")

    def TargetExecuteRelative(self, serial, offset):
        self.relative.append((serial, offset))
        self.events.append("execute")


class StubSpells(object):
    def __init__(self):
        self.cast = []
        self.raise_on_cast = False

    def CastSpellweaving(self, name):
        if self.raise_on_cast:
            raise RuntimeError("no arcane focus")
        self.cast.append(("spellweaving", name))

    def CastMysticism(self, name):
        self.cast.append(("mysticism", name))

    def CastMagery(self, name):
        self.cast.append(("magery", name))


class StubMisc(object):
    def __init__(self, clock=None):
        self.messages = []
        self.beeps = 0
        self.paused = 0
        self.clock = clock
        # THE TWO HALVES, KEPT APART ON PURPOSE. `ran` is what ScriptRun was
        # asked for; `running` is what ScriptStatus will admit to. A stub
        # that recorded only the call could not tell a script that started
        # from one Razor has never heard of - which is the entire fault the
        # check in hand_over() exists for.
        self.ran = []
        self.running = set()
        self.starts_ok = True

    def ScriptStatus(self, name):
        return name in self.running

    def ScriptRun(self, name):
        self.ran.append(name)
        if self.starts_ok:
            self.running.add(name)

    def SendMessage(self, text, hue, flag):
        self.messages.append(text)

    def Pause(self, ms):
        # A PAUSE MOVES THE CLOCK, because it does in the real thing. The
        # burn window and both grab clocks are read off time.time(), so a
        # Pause that did not advance it left finish_fight() spinning on a
        # fire that could never burn down.
        self.paused += ms
        if self.clock is not None:
            self.clock.tick(ms / 1000.0)

    def Beep(self):
        self.beeps += 1


class StubClock(object):
    """time, with a hand on it.

    Wildfire's 8s window and the grab's 3s floor and 21s cadence are all
    read off time.time(). Against the wall clock this suite would have to
    sleep to test any of them.
    """
    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def tick(self, seconds):
        self.now += seconds


class StubPosition(object):
    def __init__(self, x=100, y=200, z=-5):
        self.X = x
        self.Y = y
        self.Z = z


class StubPlayer(object):
    def __init__(self):
        self.Position = StubPosition()
        self.Direction = "North"
        self.Serial = 0x41414141
        self.Backpack = StubItem(0x40000001, 0x0E75, name="backpack")
        self.IsGhost = False
        self.Hits = 100
        self.HitsMax = 100
        self.said = []
        # OLD RAZOR BUILDS take only ChatSay(msg). The two-argument form
        # raises TypeError there, and without the fallback that ends the
        # run in the middle of a loot.
        self.old_build = False
        self.speech_fails = False

    def ChatSay(self, *args):
        if self.speech_fails:
            raise RuntimeError("speech is blocked")
        if len(args) == 2 and self.old_build:
            raise TypeError("ChatSay() takes 1 argument")
        self.said.append(args[-1])


def load():
    """The real script, with its one bare main() removed."""
    source = io.open(SCRIPT, encoding="utf-8").read()
    source = re.sub(r"^main\(\)\s*$", "", source, flags=re.M)
    # The script's own `import time` is dropped so the stub clock below is
    # what every timer in it reads.
    source = re.sub(r"^import time\s*$", "", source, flags=re.M)
    _clock = StubClock()
    env = {
        "__name__": "netfarmer_under_test",
        "time": _clock,
        "Items": StubItems(),
        "Target": StubTarget(),
        "Spells": StubSpells(),
        "Misc": StubMisc(_clock),
        "Mobiles": StubMobiles(),
        "Player": StubPlayer(),
    }
    exec(compile(source, SCRIPT, "exec"), env)
    return env


def a_net(m, serial, name="a special fishing net", hue=0x08A0,
          props=("A Special Fishing Net", "Weight: 15 Stones")):
    return m["Items"].add(StubItem(serial, 0x0DCA, hue, name, list(props),
                                   m["Player"].Backpack.Serial))


def nets(m, count, first=0x41000000):
    for n in range(count):
        a_net(m, first + n)


def throwing_works(m, refuse_offsets=()):
    """Make the throw actually consume the net, as the server would.

    `refuse_offsets` are distances the server rejects - the net stays in the
    pack, which is exactly the signal the script reads.
    """
    items = m["Items"]
    target = m["Target"]
    pending = {}

    real_use = items.UseItem

    def use(serial):
        real_use(serial)
        pending["serial"] = serial
    items.UseItem = use

    def land(key):
        """Did the server take this spot? Key is an offset or a tile."""
        if key in refuse_offsets:
            pending.pop("serial", None)       # refused: the net stays
            return
        if "serial" in pending:
            items.drop(pending.pop("serial"))

    real_rel = target.TargetExecuteRelative

    def rel(serial, offset):
        real_rel(serial, offset)
        land(offset)
    target.TargetExecuteRelative = rel

    # AND THE TILE AIM. Hooking only the relative call meant that under
    # NET_AIM_MODE = "around" no net ever left the pack, so every tile
    # read as land - which made a rendered run look like a total failure.
    real_exec = target.TargetExecute

    def execute(*args):
        real_exec(*args)
        if len(args) == 3:
            land(tuple(args))
    target.TargetExecute = execute


def volley_of(m, size, aim="ahead"):
    """Drive the volley size, and the aim mode, from the test.

    These tests are about distinct tiles, refusals and ordering, not about
    whatever NETS_PER_VOLLEY currently ships as - baking that number in
    broke all of them the day it went from 4 to 10.

    AIM DEFAULTS TO "ahead" here because the volley machinery is the same
    either way and the simple mode gives refuse_offsets a plain number to
    key on. The "around" aiming has tests of its own.
    """
    m["NETS_PER_VOLLEY"] = size
    m["NET_AIM_MODE"] = aim


def put_monster(m, name="a sea serpent", notoriety=3):
    mob = StubMobile(0x50000001, name, notoriety)
    m["Mobiles"].world.append(mob)
    return mob


# ===========================================================================
# 1. THE NET IS IDENTIFIED BEFORE IT IS THROWN
# ===========================================================================

def test_the_name_check_is_what_picks_the_net():
    """Graphic 0x0DCA may well be an ordinary fishing net too, and throwing
    the wrong one cannot be undone. The graphic alone is not enough."""
    m = load()
    a_net(m, 0x41000001)
    m["Items"].add(StubItem(0x41000002, 0x0DCA, 0x0000, "a fishing net",
                            ["A Fishing Net"], m["Player"].Backpack.Serial))

    found = [int(i.Serial) for i in m["find_nets"]()]
    check("only the special one is picked up", found, [0x41000001])
    check("but both are on the graphic", len(m["pack_items"]()), 2)


def test_the_tooltip_counts_as_well_as_the_name():
    """The inspector showed the words in BOTH places. A shard that drops one
    of them should not quietly stop this working."""
    m = load()
    a_net(m, 0x41000003, name="", props=["A Special Fishing Net"])
    check("matched on the tooltip alone", len(m["find_nets"]()), 1)


def test_clearing_the_words_accepts_any_net_on_the_graphic():
    m = load()
    m["NET_NAME_WORDS"] = []
    m["Items"].add(StubItem(0x41000004, 0x0DCA, 0, "a fishing net", [],
                            m["Player"].Backpack.Serial))
    check("the filter is off", len(m["find_nets"]()), 1)


# ===========================================================================
# 2. THE VOLLEY - four nets, four different tiles
# ===========================================================================

def test_a_volley_is_four_nets_at_four_different_spots():
    """"we need to throw 4 of them out in different valid locations" - the
    rule is one tile per net, whatever the volley size happens to be."""
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m)
    went, _next, stuck = m["throw_volley"](0)

    check("four went out", went, 4)
    check("nothing was refused", stuck, False)
    offsets = [off for _serial, off in m["Target"].relative]
    check("four throws", len(offsets), 4)
    check("at four DIFFERENT distances", len(set(offsets)), 4)
    check("every one aimed off the player",
          set(s for s, _o in m["Target"].relative), set([m["Player"].Serial]))


def test_consecutive_volleys_do_not_start_on_the_same_tile():
    """The rotation is the point: two volleys in a row landing on the same
    four tiles would be throwing at the same place twice."""
    m = load()
    volley_of(m, 4)
    nets(m, 8)
    throwing_works(m)

    _went, nxt, _stuck = m["throw_volley"](0)
    first = [off for _s, off in m["Target"].relative]
    m["Target"].relative = []
    m["throw_volley"](nxt)
    second = [off for _s, off in m["Target"].relative]

    check("the first volley threw four", len(first), 4)
    check("so did the second", len(second), 4)
    check("and they do not start on the same tile", first[0] == second[0],
          False)


def test_refusals_do_not_make_two_nets_share_a_tile():
    """THE BUG RENDERING FOUND, and the plain distinct-tiles test above does
    not catch it because nothing is refused there.

    Rotating the starting offset is not enough on its own: the moment a spot
    is refused, the next net walks onto a tile an earlier one already took.
    Three of four nets went to 4 tiles out.
    """
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m, refuse_offsets=(2, 3))      # the two nearest are land
    went, _next, stuck = m["throw_volley"](0)

    landed = [off for _s, off in m["Target"].relative
              if off not in (2, 3)]
    check("four nets went out", went, 4)
    check("nothing got stuck", stuck, False)
    check("and all four are on DIFFERENT tiles",
          len(set(landed)), len(landed))


def test_a_refused_tile_is_not_tried_again_that_volley():
    """Land does not become water between throws. Re-trying it costs a
    double-click and a NET_GONE_MS wait for every remaining net."""
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m, refuse_offsets=(2,))
    m["throw_volley"](0)
    tries_at_2 = [off for _s, off in m["Target"].relative if off == 2]
    check("the bad tile was tried once, not once per net",
          len(tries_at_2), 1)


def test_a_refused_spot_costs_a_retry_not_a_net():
    """A net the server refuses is NOT consumed - it is still in the pack,
    and that is the whole signal this uses to find a valid location."""
    m = load()
    volley_of(m, 4)
    nets(m, 1)
    throwing_works(m, refuse_offsets=(2,))        # the first offset is land
    went, _next, stuck = m["throw_volley"](0)

    check("the net still went out", went, 1)
    check("nothing got stuck", stuck, False)
    offsets = [off for _s, off in m["Target"].relative]
    check("it tried the refused spot first", offsets[0], 2)
    check("then moved to another one", len(offsets) >= 2, True)
    check("and only one net was consumed", len(m["find_nets"]()), 0)
    check("it said the spot was refused",
          any("refused" in t for t in m["Misc"].messages), True)


def test_a_net_refused_everywhere_stops_the_run():
    """WITHOUT THIS IT LOOPS FOR EVER, clicking the same net. Nowhere valid
    in front of you is a reason to stop, not to keep trying."""
    m = load()
    volley_of(m, 4)
    nets(m, 2)
    throwing_works(m, refuse_offsets=tuple(m["NET_OFFSETS"]))
    m["run"]()

    check("every offset was tried",
          len(set(off for _s, off in m["Target"].relative)),
          len(m["NET_OFFSETS"]))
    check("it dinged about it", m["Misc"].beeps, 1)
    check("and said to move to open water",
          any("open water" in t.lower() for t in m["Misc"].messages), True)
    check("the nets are all still in the pack", len(m["find_nets"]()), 2)


def test_a_short_pack_throws_what_is_left():
    """Two nets and a volley of four is two nets, not an error."""
    m = load()
    volley_of(m, 4)
    nets(m, 2)
    throwing_works(m)
    went, _next, stuck = m["throw_volley"](0)
    check("it threw what it had", went, 2)
    check("without getting stuck", stuck, False)


# ===========================================================================
# 3. STOPPING
# ===========================================================================

def test_it_stops_when_the_nets_run_out():
    """THE POINT OF THE SCRIPT: "it will run until there are no more of them
    in my backpack"."""
    m = load()
    volley_of(m, 4)
    nets(m, 8)
    throwing_works(m)
    m["run"]()

    check("all eight were thrown", len(m["Items"].used), 8)
    check("the pack is empty", m["find_nets"](), [])
    check("and it said so",
          any("No nets left" in t for t in m["Misc"].messages), True)
    check("over two volleys",
          any("2 volley" in t for t in m["Misc"].messages), True)


def test_low_health_ends_the_run():
    """This script cannot run away - it never moves - so the only honest
    thing a health check can do is stop."""
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m)
    m["Player"].Hits = 10          # 10% of 100
    m["run"]()

    check("nothing was thrown", m["Items"].used, [])
    check("it dinged", m["Misc"].beeps, 1)
    check("and said it does not run away",
          any("does not run away" in t for t in m["Misc"].messages), True)


def test_death_ends_the_run():
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m)
    m["Player"].IsGhost = True
    m["run"]()
    check("nothing was thrown", m["Items"].used, [])
    check("it said you are dead",
          any("You are dead" in t for t in m["Misc"].messages), True)


def test_health_is_checked_mid_volley_not_just_at_the_start():
    """Whatever the nets raise does its damage DURING the run, and a volley
    is four throws long. A check that only ran per volley would keep
    throwing while you died."""
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m)

    real_throw = m["throw_net"]

    def hurt_then_throw(net, offset):
        m["Player"].Hits = 5
        return real_throw(net, offset)
    m["throw_net"] = hurt_then_throw

    went, _next, _stuck = m["throw_volley"](0)
    check("it stopped after the first net, not after four", went, 1)


def test_the_run_stops_when_you_are_dying_mid_fight():
    """Standing there throwing while on 5% is the worst thing it could do."""
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m)
    put_monster(m)
    m["Player"].Hits = 5
    m["run"]()
    check("nothing was thrown", m["Items"].used, [])
    check("it dinged", m["Misc"].beeps, 1)


def test_it_does_not_walk_away_from_a_fight_when_the_nets_run_out():
    """The run used to end the moment the pack emptied - leaving whatever
    the last net raised chewing on you."""
    m = load()
    volley_of(m, 2)
    nets(m, 2)
    throwing_works(m)
    mob = put_monster(m)

    real = m["cast_fight_spell"]
    hits = {"n": 0}

    def cast_and_kill():
        out = real()
        hits["n"] += 1
        if hits["n"] >= 2:
            m["Mobiles"].world.remove(mob)
        return out
    m["cast_fight_spell"] = cast_and_kill
    m["run"]()

    check("it kept fighting past the last net",
          len(m["Spells"].cast) >= 2, True)
    check("and said the water was clear",
          any("water is clear" in t for t in m["Misc"].messages), True)


# ===========================================================================
# 4. WHAT COMES UP
# ===========================================================================

def test_only_hostiles_are_burned():
    """1 innocent / 2 ally are never on the notoriety list. That is what
    keeps players and other people's pets out of this."""
    m = load()
    m["Mobiles"].world.append(StubMobile(0x50000010, "a player", 1))
    m["Mobiles"].world.append(StubMobile(0x50000011, "someone's pet", 2))
    check("neither counts as something that came up",
          m["monsters_near"](), [])

    put_monster(m, "a kraken", 3)
    check("a grey monster does", len(m["monsters_near"]()), 1)


def test_the_scan_always_sets_a_range():
    """A filter with no RangeMax reads the whole world. Every scan in this
    repo sets it; this one must too."""
    m = load()
    put_monster(m)
    m["monsters_near"]()
    flt = m["Mobiles"].filters[-1]
    check("range was set", flt.RangeMax, m["MONSTER_RANGE"])
    check("the filter was enabled", flt.Enabled, True)
    check("and pets are ignored outright", flt.IgnorePets, True)


def test_names_can_narrow_it_further():
    """["sea serpent", "kraken"] if you only want those two burned."""
    m = load()
    m["MONSTER_WORDS"] = ["kraken"]
    put_monster(m, "a sea serpent", 3)
    check("a serpent is ignored when only krakens are wanted",
          m["monsters_near"](), [])
    m["Mobiles"].world.append(StubMobile(0x50000012, "a kraken", 3))
    check("the kraken is not", len(m["monsters_near"]()), 1)


def test_the_first_sighting_casts_at_once():
    """"when we first see an enemy pop up, we need to cast wildfire" - not
    on the next tick, not in eight seconds. It has just surfaced on you."""
    m = load()
    put_monster(m)
    check("it cast", m["fight_tick"](), True)
    check("once", len(m["Spells"].cast), 1)
    check("and named what came up",
          any("came up - casting Wildfire" in t
              for t in m["Misc"].messages), True)


def test_it_does_not_recast_into_fire_that_is_still_burning():
    """"it lasts 10 seconds we do not need to cast it all the time"."""
    m = load()
    put_monster(m)
    m["fight_tick"]()
    for _ in range(5):
        m["time"].tick(1.0)        # 5 seconds of ticks
        m["fight_tick"]()
    check("still just the one cast", len(m["Spells"].cast), 1)


def test_it_recasts_once_the_window_has_passed():
    m = load()
    put_monster(m)
    m["fight_tick"]()
    m["time"].tick(m["FIGHT_SPELL_LASTS_MS"] / 1000.0)
    m["fight_tick"]()
    check("a second cast went out", len(m["Spells"].cast), 2)


def test_a_fizzle_does_not_start_the_clock():
    """A fizzle puts no fire down. Counting it would sit out the whole burn
    window having achieved nothing."""
    m = load()
    put_monster(m)
    m["Target"].cursor_for_spell = False
    m["fight_tick"]()
    m["Target"].cursor_for_spell = True
    m["time"].tick(1.0)
    m["fight_tick"]()
    check("it tried again a second later, not eight",
          len(m["Spells"].cast), 2)


def test_the_throwing_never_stops_for_the_fight():
    """"cast wildfire and continue throwing nets". The tick runs BETWEEN
    nets; it must not hold the volley up."""
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m)
    put_monster(m)
    went, _next, _stuck = m["throw_volley"](0)
    check("all four still went out", went, 4)
    check("and it cast while doing it", len(m["Spells"].cast) >= 1, True)


def test_nothing_surfacing_just_keeps_throwing():
    """An empty net is normal. It is not an error and must not stop it."""
    m = load()
    volley_of(m, 4)
    nets(m, 8)
    throwing_works(m)
    m["run"]()
    check("it threw everything", len(m["Items"].used), 8)
    check("casting nothing", m["Spells"].cast, [])


# ===========================================================================
# 5. CURSORS AND THE SPELL
# ===========================================================================

def test_every_cursor_is_cancelled_before_one_is_answered():
    """A LEAKED CURSOR IS ANSWERED BY THE NEXT TargetExecute. Something else
    left one open and this script would send a net, or a Wildfire, wherever
    that cursor was pointing."""
    m = load()
    volley_of(m, 4)
    nets(m, 4)
    throwing_works(m)
    put_monster(m)
    m["FIGHT_MAX_CASTS"] = 1
    m["run"]()

    events = m["Target"].events
    check("something happened", len(events) > 0, True)
    ok = True
    seen_cancel = False
    for event in events:
        if event == "cancel":
            seen_cancel = True
        else:
            ok = ok and seen_cancel
            seen_cancel = False
    check("no execute without a cancel first", ok, True)


def test_wildfire_is_aimed_at_you_not_at_the_monster():
    """It is centred on the caster. Answering its cursor with anything else
    puts the fire somewhere you are not standing."""
    m = load()
    put_monster(m)
    m["cast_fight_spell"]()
    check("the spell's cursor took the player",
          m["Target"].executed, [m["Player"].Serial])
    check("by spellweaving", m["Spells"].cast,
          [("spellweaving", "Wildfire")])


def test_the_cast_waits_for_a_fizzle_not_the_whole_delay():
    """WaitForTarget sits out the FULL delay when a spell fizzles - ten
    seconds of nothing, every time. The repo's own cheatsheet says to use
    WaitForTargetOrFizzle after a cast, and that is the one this calls."""
    m = load()
    m["cast_fight_spell"]()
    check("the cast used the fizzle-aware wait",
          [w for w in m["Target"].waits if w == "WaitForTargetOrFizzle"],
          ["WaitForTargetOrFizzle"])


def test_a_fizzle_is_survivable():
    m = load()
    m["Target"].cursor_for_spell = False
    check("it reports rather than raising", m["cast_fight_spell"](), False)
    check("and says what happened",
          any("No cursor for" in t for t in m["Misc"].messages), True)


def test_a_cast_that_raises_is_reported_not_fatal():
    """No skill, no focus, no mana: say so rather than taking the run down."""
    m = load()
    m["Spells"].raise_on_cast = True
    check("it reports rather than raising", m["cast_fight_spell"](), False)
    check("and names the problem",
          any("is the skill and the focus there" in t
              for t in m["Misc"].messages), True)


def test_a_net_that_opens_no_cursor_is_still_counted():
    """Whether this shard's net asks for a target has not been watched from
    here, so neither answer is treated as the failure case."""
    m = load()
    net = a_net(m, 0x41000090)
    m["Target"].cursor_for_net = False

    real_use = m["Items"].UseItem

    def use(serial):
        real_use(serial)
        m["Items"].drop(serial)     # it goes in where you stand
    m["Items"].UseItem = use

    check("the throw reports success", m["throw_net"](net, 3), True)
    check("and nothing was aimed", m["Target"].relative, [])


# ===========================================================================
# 6. CONFIG AND SURFACE
# ===========================================================================

def test_setup_mode_throws_nothing():
    """It is the thing you run FIRST, before you trust any of this."""
    m = load()
    a_net(m, 0x410000D0)
    m["report_pack"]()
    check("nothing was double-clicked", m["Items"].used, [])
    check("nothing was targeted", m["Target"].events, [])
    check("it said it was in setup mode",
          any("SETUP_MODE" in t for t in m["Misc"].messages), True)


def test_setup_mode_prints_a_paste_ready_line_when_nothing_matches():
    """The whole point of a setup mode: it hands you the fix."""
    m = load()
    m["Items"].add(StubItem(0x410000E0, 0x0DCA, 0, "a fishing net", [],
                            m["Player"].Backpack.Serial))
    m["report_pack"]()
    said = "\n".join(m["Misc"].messages)
    check("it offers NET_NAME_WORDS to paste",
          "NET_NAME_WORDS = [" in said, True)
    check("built from what is really there", '"a fishing net"' in said, True)


# ===========================================================================
# 8. AIMING IN FRONT AND BEHIND
# ===========================================================================

def test_front_and_back_double_the_tiles():
    """"for more tiles, use the ones in front and in back of the
    character". Six distances become twelve tiles."""
    m = load()
    m["NET_AIM_MODE"] = "around"
    m["Player"].Direction = "North"          # (0, -1): Y grows SOUTH
    m["Player"].Position = StubPosition(100, 200, -5)
    points = m["aim_points"]()

    check("twice as many tiles as distances",
          len(points), 2 * len(m["NET_OFFSETS"]))
    check("every tile is distinct",
          len(set((x, y) for _l, x, y, _z in points)), len(points))

    ahead = [(x, y) for label, x, y, _z in points if "ahead" in label]
    behind = [(x, y) for label, x, y, _z in points if "behind" in label]
    check("two tiles out in front is north of you", ahead[0], (100, 198))
    check("and two behind is south of you", behind[0], (100, 202))
    check("the z is yours", set(z for _l, _x, _y, z in points), set([-5]))


def test_every_heading_mirrors_correctly():
    """Eight headings, and 'behind' is the facing step negated. Getting one
    of the four DIAGONALS wrong would put nets on land in one direction
    only - the kind of thing that looks like bad luck for a long time."""
    m = load()
    m["NET_AIM_MODE"] = "around"
    m["NET_OFFSETS"] = [3]
    for heading, (dx, dy) in sorted(m["DIRECTION_DELTA"].items()):
        m["Player"].Direction = heading
        m["Player"].Position = StubPosition(500, 500, 0)
        points = m["aim_points"]()
        check("%s: in front" % heading, (points[0][1], points[0][2]),
              (500 + dx * 3, 500 + dy * 3))
        check("%s: behind" % heading, (points[1][1], points[1][2]),
              (500 - dx * 3, 500 - dy * 3))


def test_an_unreadable_facing_falls_back_rather_than_guessing():
    """Razor naming a heading this table does not know must not put a net
    at a tile picked at random. It drops to the forward-only aim, which
    needs no table at all."""
    m = load()
    m["NET_AIM_MODE"] = "around"
    m["Player"].Direction = "Sideways"
    check("no tiles were invented", m["aim_points"](), [])
    check("and it said why",
          any("not one of the eight" in t for t in m["Misc"].messages), True)


def test_the_simple_mode_still_aims_relative():
    """"ahead" is the call the AFK fisher has always used, kept as the
    one-line fallback if coordinates misbehave here."""
    m = load()
    m["NET_AIM_MODE"] = "ahead"
    check("no tiles are computed", m["aim_points"](), [])
    net = a_net(m, 0x41000500)
    m["Target"].cursor_for_net = True
    m["throw_net"](net, 4)
    check("it used the relative aim",
          m["Target"].relative, [(m["Player"].Serial, 4)])
    check("and no tile was targeted", m["Target"].tiles, [])


def test_the_around_mode_targets_a_tile():
    m = load()
    net = a_net(m, 0x41000501)
    m["throw_net"](net, ("3 behind", 10, 20, -5))
    check("it targeted the tile", m["Target"].tiles, [(10, 20, -5)])
    check("and used no relative aim", m["Target"].relative, [])


def test_the_defaults_are_what_was_asked_for():
    """THE ONLY PLACE the shipped numbers are asserted. Everything else
    drives its own volley size, so tuning this does not break the suite."""
    m = load()
    check("ten nets a volley", m["NETS_PER_VOLLEY"], 10)
    check("thrown in front and behind", m["NET_AIM_MODE"], "around")
    # NO TWO NETS SHARE A TILE. Front and back doubles each distance into
    # two tiles, so six distances carry a volley of ten with two spare for
    # refusals.
    check("six distances", len(m["NET_OFFSETS"]), 6)
    check("all of them different", len(set(m["NET_OFFSETS"])), 6)
    check("which is twelve tiles, enough for a full volley",
          2 * len(m["NET_OFFSETS"]) >= m["NETS_PER_VOLLEY"], True)
    check("the grab cadence", m["GRAB_EVERY_MS"], 21000)
    check("and the shard's floor under it", m["GRAB_MIN_GAP_MS"], 3000)
    check("the spell", m["FIGHT_SPELL"], "Wildfire")
    check("and its school", m["FIGHT_SCHOOL"], "spellweaving")
    # EIGHT, NOT TEN. Counted in game at ten seconds; the recast sits just
    # inside that so the next fire overlaps the tail of the last and
    # nothing gets a gap to live in.
    check("the burn window is eight seconds", m["FIGHT_SPELL_LASTS_MS"],
          8000)
    check("and it is shorter than the real duration, on purpose",
          m["FIGHT_SPELL_LASTS_MS"] < 10000, True)


def test_the_script_never_moves_the_character():
    """Nothing in the ask involves walking, and an unattended script that
    can move is a different risk. Absent, not merely unused."""
    source = io.open(SCRIPT, encoding="utf-8").read()
    code = "\n".join(line.split("#")[0] for line in source.splitlines())
    # Player.ChatSay IS NOT ON THIS LIST ANY MORE. It was, and rightly,
    # while the script said nothing; saying a word does not move the
    # character, so it was the wrong thing to forbid once a grab command
    # was asked for. What replaces it is the rule the old one only implied
    # - see the test below.
    # Misc.ScriptRun IS NOT ON THIS LIST ANY MORE EITHER, for the same
    # shape of reason: starting the MIB opener when the nets run out was
    # asked for, and running another script does not move the character.
    # "Absent" stops being the right rule once a capability is wanted, so
    # it is replaced by WHERE - see the test below. It came off only
    # because this list tripped the change on its first run, which is what
    # the list is for.
    for forbidden in ("Player.Run", "Player.Walk", "Player.Attack",
                      "PathFinding."):
        check("it never calls %s" % forbidden, forbidden in code, False)


def test_the_only_thing_it_ever_says_is_the_grab_command():
    """A script that can speak can be made to say anything. Every ChatSay
    in the file lives in say(), and the only caller that passes it anything
    is grab_the_loot() passing LOOT_COMMAND."""
    tree = ast.parse(io.open(SCRIPT, encoding="utf-8").read())
    speakers = [n.name for n in tree.body
                if isinstance(n, ast.FunctionDef) and "ChatSay" in ast.dump(n)]
    check("only say() talks to ChatSay", speakers, ["say"])

    callers = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for sub in ast.walk(node):
            if (isinstance(sub, ast.Call)
                    and isinstance(sub.func, ast.Name)
                    and sub.func.id == "say"):
                callers.append(node.name)
    check("and only grab_the_loot() calls say()", sorted(set(callers)),
          ["grab_the_loot"])


def test_it_never_clears_the_journal():
    """The docstring promises this. Journal.Clear() deletes lines rather
    than moving a cursor past them, and this script has no business doing
    it to anyone else's.

    ASKED OF THE PARSED TREE, not of the text. A substring search matched
    the sentence in the module docstring that PROMISES the script does not
    do it - so the promise failed its own test. Only a real call counts.
    """
    tree = ast.parse(io.open(SCRIPT, encoding="utf-8").read())
    called = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            owner = getattr(node.func.value, "id", None)
            if owner:
                called.add("%s.%s" % (owner, node.func.attr))
    check("no Journal.Clear is called", "Journal.Clear" in called, False)
    check("nothing on Journal at all is called",
          sorted(c for c in called if c.startswith("Journal.")), [])


def test_the_old_phase_based_fight_is_gone_not_just_unused():
    """A fork that keeps a dead approach() is one edit from using it. The
    watch-then-burn phase was replaced, so it is DELETED."""
    tree = ast.parse(io.open(SCRIPT, encoding="utf-8").read())
    names = set(n.name for n in tree.body
                if isinstance(n, ast.FunctionDef))
    for gone in ("wait_for_something", "burn_them", "wait_out_the_fire"):
        check("%s is gone" % gone, gone in names, False)
    for here in ("fight_tick", "finish_fight", "aim_points"):
        check("%s is what replaced it" % here, here in names, True)


def test_the_fight_runs_between_nets_not_around_volleys():
    """The tick belongs INSIDE the throwing loop. Called from run() instead
    it would only fire between volleys, which is the old behaviour wearing
    a new name."""
    tree = ast.parse(io.open(SCRIPT, encoding="utf-8").read())
    volley = [n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name == "throw_volley"][0]
    calls = [n.func.id for n in ast.walk(volley)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    check("throw_volley ticks the fight", "fight_tick" in calls, True)
    check("and it throws", "throw_net" in calls, True)


# ===========================================================================
# 7. THE GRAB COMMAND
# ===========================================================================

def test_grab_is_said_on_its_cadence():
    """"we can wait every 21 seconds" - most of what a net raises is not
    hostile, so the edge below would never fire for it."""
    m = load()
    check("nothing yet", m["grab_is_due"](), False)
    m["time"].tick(m["GRAB_EVERY_MS"] / 1000.0)
    check("due after the cadence", m["grab_is_due"](), True)
    m["fight_tick"]()
    check("and it was said", m["Player"].said, [m["LOOT_COMMAND"]])
    check("naming the reason",
          any("every 21s" in t for t in m["Misc"].messages), True)


def test_grab_is_said_when_the_water_clears():
    """The edge: a scan that had enemies comes back empty. That is exactly
    when there is a corpse, and never otherwise."""
    m = load()
    mob = put_monster(m)
    m["fight_tick"]()                       # sees it, casts
    check("nothing said yet", m["Player"].said, [])
    m["Mobiles"].world.remove(mob)
    m["time"].tick(m["GRAB_MIN_GAP_MS"] / 1000.0)
    m["fight_tick"]()
    check("said once the water cleared", m["Player"].said,
          [m["LOOT_COMMAND"]])
    check("naming the reason",
          any("water cleared" in t for t in m["Misc"].messages), True)


def test_the_shard_floor_is_respected():
    """"grab can be used every 3 seconds" - anything faster is a command
    the shard throws away, and the loot it was for stays put."""
    m = load()
    m["time"].tick(m["GRAB_MIN_GAP_MS"] / 1000.0)   # past the opening floor
    check("the first one goes", m["grab_the_loot"]("test"), True)
    m["time"].tick(1.0)
    check("a second one, one second later, does not",
          m["grab_the_loot"]("test"), False)
    check("still only one said", len(m["Player"].said), 1)
    m["time"].tick(m["GRAB_MIN_GAP_MS"] / 1000.0)
    check("but it goes once the floor has passed",
          m["grab_the_loot"]("test"), True)


def test_a_kill_right_after_a_cadence_grab_does_not_double_up():
    """Two reasons to grab inside three seconds is one grab, not two."""
    m = load()
    m["time"].tick(m["GRAB_MIN_GAP_MS"] / 1000.0)
    # THE CAST'S OWN SETTLE IS 2.5s, which on its own carries the two
    # grabs 3.5s apart - above the floor, so the script was right and the
    # first version of this test was measuring its own pauses. Zero it, so
    # the two reasons really do land inside three seconds.
    m["CAST_SETTLE_MS"] = 0
    m["grab_the_loot"]("cadence")
    mob = put_monster(m)
    m["fight_tick"]()
    m["Mobiles"].world.remove(mob)
    m["fight_tick"]()                       # the water cleared - too soon
    check("the shard only heard it once", len(m["Player"].said), 1)


def test_grab_can_be_switched_off():
    m = load()
    m["LOOT_ENABLED"] = False
    m["time"].tick(100.0)
    m["fight_tick"]()
    check("nothing was said", m["Player"].said, [])


def test_one_last_grab_when_the_run_ends():
    """The cadence will not come round again, and whatever the last volley
    raised is still lying there."""
    m = load()
    volley_of(m, 2)
    nets(m, 2)
    throwing_works(m)
    m["run"]()
    check("it said it on the way out",
          any("last one" in t for t in m["Misc"].messages), True)


def test_an_old_razor_build_still_gets_the_command_out():
    """Older builds take only ChatSay(msg) and raise TypeError on the
    two-argument form. Without the fallback that ends the run mid-loot."""
    m = load()
    m["time"].tick(m["GRAB_MIN_GAP_MS"] / 1000.0)
    m["Player"].old_build = True
    check("it said it anyway", m["grab_the_loot"]("test"), True)
    check("with the message intact", m["Player"].said, [m["LOOT_COMMAND"]])


def test_speech_that_fails_does_not_stop_the_run():
    """Silenced, squelched, whatever. Losing the loot is not losing the
    run."""
    m = load()
    volley_of(m, 4)
    nets(m, 8)
    throwing_works(m)
    m["Player"].speech_fails = True
    m["run"]()
    check("every net still went out", len(m["Items"].used), 8)
    check("and it said what went wrong",
          any("Could not say" in t for t in m["Misc"].messages), True)


# ---------------------------------------------------------------------------
# HANDING OVER WHEN THE NETS RUN OUT
#
# Asked for 2026-11-12: "could we have it to where it runs out of nets, it
# automatically runs the newmibopener.py script?"
# ---------------------------------------------------------------------------

def test_only_hand_over_may_start_another_script():
    """THE RULE THAT REPLACED "Misc.ScriptRun must be absent".

    Starting another script is a capability with one legitimate home: the
    end of the run, once the nets are spent. Anywhere else - inside the
    throwing loop, the fight tick, a retry - and an unattended script would
    start the opener over and over.

    A COUNT IS THE WEAK HALF. Two calls is the right number today and says
    nothing at all about where they sit, so this names the function they
    are allowed to be in.
    """
    source = io.open(SCRIPT, encoding="utf-8").read()
    code = "\n".join(line.split("#")[0] for line in source.splitlines())
    start = code.index("def hand_over():")
    end = code.index("\ndef ", start + 10)
    inside = code[start:end]
    outside = code[:start] + code[end:]

    for call in ("Misc.ScriptRun", "Misc.ScriptStatus"):
        check("%s is in hand_over" % call, call in inside, True)
        check("  ...and nowhere else", call in outside, False)
    # AND NOTHING ELSE THAT RUNS CODE. ScriptStop/StopAll/Suspend would let
    # this script reach into whatever else the player has going.
    for never in ("Misc.ScriptStop", "Misc.ScriptStopAll",
                  "Misc.ScriptSuspend", "Misc.ScriptResume"):
        check("it never calls %s" % never, never in code, False)


def test_the_hand_over_is_configured_for_the_opener():
    m = load()
    check("the script it hands to", m["AFTER_NETS_SCRIPT"],
          "newmibopener.py")
    check("and it waits before deciding whether it started",
          m["AFTER_NETS_WAIT_MS"] > 0, True)


def test_it_starts_the_script_and_confirms_it():
    m = load()
    said = m["Misc"].messages
    check("it reports success", m["hand_over"](), True)
    check("it asked for the configured script", m["Misc"].ran,
          ["newmibopener.py"])
    check("and said it is running",
          any("is running" in t for t in said), True)


def test_a_script_razor_has_never_heard_of_is_named_as_such():
    """THE FAULT THIS GUARDS. Misc.ScriptRun() takes the name as the
    Scripting tab lists it; a file sitting in the Scripts folder that was
    never added to that list is not found, the call returns, and nothing
    runs. Without the check afterwards the journal's last line would be a
    hand-over that never happened."""
    m = load()
    m["Misc"].starts_ok = False          # asked for, never starts
    said = m["Misc"].messages
    check("it does not claim success", m["hand_over"](), False)
    check("it still tried", m["Misc"].ran, ["newmibopener.py"])
    warn = [t for t in said if "Scripting tab" in t]
    check("it names the Scripting tab as the usual reason", len(warn), 1)
    # AND IT DOES NOT ASSERT A FAILURE IT CANNOT ESTABLISH: a short script
    # can be finished inside the wait, which looks identical from here.
    # GUARDED, because an empty list here is the OTHER check's business.
    # Indexing warn[0] raised and aborted this test under a mutation that
    # had already been named by the line above - a raise reports less than
    # a failure does.
    check("without calling it a failure outright",
          "finished already" in (warn[0] if warn else ""), True)


def test_a_script_already_running_is_not_started_twice():
    m = load()
    m["Misc"].running.add("newmibopener.py")
    said = m["Misc"].messages
    check("it reports it is up", m["hand_over"](), True)
    check("and started nothing", m["Misc"].ran, [])
    check("saying so", any("already running" in t for t in said), True)


def test_an_empty_setting_hands_over_to_nothing():
    m = load()
    m["AFTER_NETS_SCRIPT"] = ""
    said = m["Misc"].messages
    check("it does nothing", m["hand_over"](), False)
    check("and starts nothing", m["Misc"].ran, [])
    check("quietly", said, [])


def test_a_script_that_will_not_start_at_all_is_caught():
    """Misc.ScriptRun raising is not a crash this run should die on - the
    nets are already spent and the fight is already over."""
    m = load()

    def boom(name):
        raise RuntimeError("no such script")

    m["Misc"].ScriptRun = boom
    said = m["Misc"].messages
    check("it reports failure", m["hand_over"](), False)
    check("and says what went wrong",
          any("Could not start" in t for t in said), True)


def test_running_out_of_nets_hands_over_after_the_last_grab():
    """THE ORDER IS THE POINT. The last grab is what puts the last volley's
    bottles in the pack, so an opener started before it would open a pack
    that is still missing them."""
    m = load()
    throwing_works(m)
    nets(m, 2)
    m["NETS_PER_VOLLEY"] = 10
    said = m["Misc"].messages
    m["run"]()
    check("it handed over", m["Misc"].ran, ["newmibopener.py"])
    grabbed = [i for i, t in enumerate(said) if "last one" in t]
    handed = [i for i, t in enumerate(said) if "handing over" in t]
    check("the last grab was said", len(grabbed), 1)
    check("and the hand-over came after it",
          bool(handed) and handed[0] > grabbed[0], True)


def test_the_other_exits_do_not_hand_over():
    """Only "out of nets" means the work is done.

      nowhere valid    there are nets left - moving to open water and
                       starting it again is the answer, not the opener
      three quiet      something is wrong this script cannot name
      health floor     an abort
    """
    # NOWHERE VALID TO THROW. Every tile refused, so no net is consumed.
    m = load()
    nets(m, 4)
    said = m["Misc"].messages
    m["run"]()
    check("nowhere valid: nothing handed over", m["Misc"].ran, [])
    check("  ...and it said why instead",
          any("nowhere valid" in t for t in said), True)

    # THE HEALTH FLOOR.
    m = load()
    throwing_works(m)
    nets(m, 4)
    m["Player"].Hits = 10
    m["Player"].HitsMax = 100
    said = m["Misc"].messages
    m["run"]()
    check("health floor: nothing handed over", m["Misc"].ran, [])


def test_the_hand_over_appears_once_in_the_loop():
    """A structural pin on top of the behaviour above: a second call added
    to any other exit is exactly the mistake that would pass every test
    here except this one."""
    body = io.open(SCRIPT, encoding="utf-8").read()
    loop = body[body.index("def run():"):body.index("def main():")]
    check("one hand-over in run()", loop.count("hand_over()"), 1)
    check("and the nets-exhausted exit is where it is",
          loop.index("hand_over()") > loop.index('"last one"'), True)


def main():
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
    for test in tests:
        print("")
        print("-- %s" % test.__name__)
        try:
            test()
        except Exception as problem:
            FAILURES.append("%s raised" % test.__name__)
            print("FAIL %-56s %s: %s"
                  % (test.__name__, type(problem).__name__, problem))

    print("")
    if FAILURES:
        print("%d FAILED:" % len(FAILURES))
        for label in FAILURES:
            print("   %s" % label)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
