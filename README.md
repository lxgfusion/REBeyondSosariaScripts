# Razor Enhanced Scripts

Automation scripts for [Razor Enhanced](https://razorenhanced.net/), the Ultima
Online assistant. Written for its embedded IronPython 3.4 runtime and targeted
at a RunUO/ServUO-derived freeshard.

## Scripts

| Script | What it does |
|---|---|
| [`Scripts/TameAndFill.py`](Scripts/TameAndFill.py) | Reads the taming order deeds in your pack and hunts only those species. Walks to each one, tames it, and puts it in the deed for its species. |
| [`Scripts/FillTameDeeds.py`](Scripts/FillTameDeeds.py) | `TameAndFill` plus killing, an `[ar` rune round and a kill list. Magic Arrow only on single targets, Wildfire on a crowd. Reaches out past the normal scan range for a name at the edge of the screen when nothing is nearer, and follows one that blinks out of the list to where it last stood. Walks round a hill to get a clear line on something the server will not let it target, drops a creature it cannot cast at within 30s, leaves alone anything another player is standing over, double-clicks a taming order once it is full, skips anything standing below the land at its own tile - asked of the client's map, not guessed from the character's height (an animal under the world reads as adjacent, because distance is measured on X and Y only) - abandons a walk that has not moved it 3 tiles in 30s - pacing a corner counts as standing still - caps each pathfinder leg at 3s and stops using it on ground where it blocks instead of failing (an uncapped leg used to hold the whole script, so `skip` and `ignore` went unheard), leaves alone anything standing on a house plot (asked of the client with `Statics.CheckDeedHouse`, so the steps and the porch count) and never aims a walk within two tiles of one, drops a creature it is close to but still cannot see, throws Wildfire at a pack that walks up between tames instead of fighting them one at a time, hears `skip` and `ignore` from every long loop including mid-fight and mid-tame - every loop in the file, checked by a sweep rather than a list of names, and never through a `Journal.Clear()`, which deletes the lines rather than moving a cursor past them and was silently destroying words said while a creature was being worked - shows what it has hold of and its exact X,Y,Z in the journal and in a small window that stays put (an item serial in a creature's place is called out as one), takes `skip` in chat to leave a rune for the next one, gives up on a creature it is only pacing a house corner at, and takes `ignore` in chat - heard mid-walk, acknowledged at once - to write off whatever it is working. |
| [`Scripts/ManualTameAndFill.py`](Scripts/ManualTameAndFill.py) | **You tame, it fills.** A fork of `TameAndFill` with everything that moves your character or targets a creature taken out: no hunting, no walking, no casting, no recall, no butchering. It stands still, reads your journal, and when *you* tame something it works out which species it was and puts it in that species' deed. Nothing is filled without an unspent taming-success line from the journal, so a pet you have had for a year cannot be fed to a deed by walking back into range — and everything already yours at startup is snapshotted out of reach regardless. **It is quiet:** three lines at startup, one per animal deeded, and it answers with everything in your pack when you say `deeds` in game — but it **dings and shouts** the moment a creature type runs out of deeds, because every tame after that is wasted. |
| [`Scripts/InventoryDisplay.py`](Scripts/InventoryDisplay.py) | **Counts a container - a chest, a bag or a corpse - and shows it in a pageable gump, in either of two modes.** *Inventory* mode folds stacks of the same thing into one totalled line — what a storage chest wants, `60,000 iron ingots` rather than 60,000 lines — and *treasure* mode gives **every weapon, armour, clothing and jewellery piece a line of its own**, because two kryss of the same graphic are not the same item: one may be a relic, and a folded line can only ever show one of them. Everything else still folds in both modes, or a treasure chest would open as three hundred lines of scroll. Jewellery is told by its graphic (`JEWELRY_ID_RANGES`) rather than by the gear markers, which carry no sign of it — and deliberately so, since those markers are what *Trash gear* bins by and a ring is not junk. The button on the sort line swaps modes and recounts; `START_MODE` is where a run begins. Target a container and it opens it, follows the bags inside, and adds every stack of the same thing into one line with its full total — a stack holds 60,000 at most, so anything you own a lot of is spread over several and the line shows the sum. Lines are keyed on graphic plus hue, so iron and valorite ingots stay apart, and each line **names its material** — from the tooltip's own material line where the server sends one (`Mythril`), from a per-graphic hue table where it does not (boards name their wood nowhere else), and failing both, the hue itself so two rows are never indistinguishable. Prev/Next, a re-sort between total and name, and a recount without re-targeting. **Every line is colour-coded by what it is worth, in three bands.** A **Keep** column names the grade read off the tooltip — generated items carry “an additional line denoting its power”, so this is matched against the properties and never against the name — and the whole row takes that band's colour, which in a chest of mostly trash is the only thing you need to look at. **Prizes** (`HUE_PRIZE`, gold) are the things worth stopping a dig for: a **relic of any tier** (`Relic`, and the shard's `Quality Relic` and `Superior Relic` — the bare word is matched too, because a talisman relic is named *Old Duelist Relic* and carries no relic flag at all), an **epic of any name** (`Demonic Epic`, `Nefarious Epic`, `Sinister Epic`, `Epic Artifact`), a **`Treasure Hunter`** robe, and `Legendary Artifact`. **Keepers** (green) are the rest of the artifact tiers and `Blessed`, and are **never binned**. **Notes** (red) are the bottom four rungs of the standard ladder — `Minor`/`Lesser`/`Greater`/`Major Magic Item` — **named so a line can be dismissed at a glance, and still binned like the junk they are**: the column tells you which rung, the colour tells you it is trash. The search order is **derived** from the table rather than written into it, by band and then by phrase length, so the most important band answers first and the most specific phrase wins inside it — a `Superior Relic` never reports as a plain `Relic`, and a `Treasure Hunter` robe that also carries a `Lesser Magic Item` line is still a prize, even though the note line is the longer phrase. **One prize is a number rather than a word**: the clothing piece carrying 500% Spell Damage Increase has no tag on it at all and may well be wearing a `Minor Magic Item` line, so `VALUE_PRIZES` matches the property's **value** and is checked ahead of every non-prize word — the floor is 100%, well under 500, because the standard generator tops out near 15% and an exact test would walk past a 400% one. The piece measured in game is the **Priest Shroud** (`0x7816`, hue `0x0787`), and it is the case that ordering exists for: it carries a `Blessed` line three above the number, so a value rule running after the keeper words would have filed the best thing in the chest as an ordinary keeper. Its whole tooltip is pinned in the tests as `PRIEST_SHROUD` — but **neither its graphic nor its name is part of the test**, so a second piece carrying the same property is caught without being listed anywhere. **A prize is impossible to miss**: it is counted and named in the window's own header, shouted in the journal ahead of the ordinary keepers, and **sorted to the top of the first page** ahead of both sort orders, because a relic on page 4 of a sixty-line chest is not what anybody means by listed. The grade and its number are part of the **row key**, so a relic kryss gets a line of its own instead of folding into the plain ones beside it and a 500% robe never folds into a 200% one. `COLOUR_BY_GRADE = False` puts every row back to one colour and `PRIZES_FIRST = False` leaves the sort order alone. **The window's own art is named and derived, not typed.** Classic UO button art comes in threes — `n` normal, `n+1` released/checked, `n+2` pressed — and *Recount* and *Prev* shipped drawn as `(4011, 4012)` and `(4014, 4015)`, the **checked** frame in the pressed slot, so neither depressed on click; 155 tests stayed green through it because every window test read button ids and captions and never the two art numbers beside them. Every button now goes through `add_button()` with a pair built by `art_pair()` from the rule itself, and the test checks the art the window actually drew — against the **rule**, not a second list that would only have to agree with the first. The dimming is inset by `BG_MARGIN` rather than laid over the whole gump, so the background art's own border stays solid instead of being washed out along with the page behind the rows. Both were found by reading Mystic Llama's Gump Studio, whose own chrome draws `(4014, 4016)` and `(4017, 4019)`. **Hover a row's name and the item's own tooltip appears** — every property line the server sent, which is where the grade was read from in the first place. It costs no extra reading: those lines were already fetched to name the row, so nothing is looked up twice. A line that folds several stacks shows the biggest one's and says so; the text is capped at `TOOLTIP_MAX_LINES` / `TOOLTIP_MAX_CHARS` because every tooltip travels inside the gump's layout string (a full page of fourteen magic items measured 4,134 characters), and the characters the layout uses itself — `@ | ~ { }` and newlines — are stripped out of whatever the server put on the item. `TOOLTIP_ON_HOVER = False` turns it off. **And it loots.** Press *Set bag* and target a bag, and a **Take** button appears on every row that pulls every stack of that line into it; ***Gold + supplies* is one press for everything worth keeping that is not gear**: the gold, the gems, the reagents and the scrolls. It replaces the four separate *Gems*, *Reagents*, *Gold* and *Scrolls* buttons, which are gone — their ids (7, 8, 10, 13) are deliberately **not reused**, because a window left open from an older run still sends the id it was drawn with, and a reused id would make that stale press do something else. **The gold is claimed first**, by double-click, and never dragged: claiming weighs nothing, so it happens while the pack is still empty enough to take it, and a pack stopped at its weight limit stops every drag below it. Gems are every row whose whole name is a gem (so `fire ruby` goes and `ruby ring` stays) **plus rough stone and every “Essence Of …”** — crafting and imbuing stock that is wanted on the same press. Rough stone is told by graphic (`0x1726`) **or** name, which is singular at every stack size (`60000 Rough Stone`), and a full stack weighs 60,000 stones, so the press will stop on the weight guard and say so. Essence is **one graphic in many hues** (`0x571C`), so the hue can be no part of the test, and the name is matched as a **prefix** — the only one in the file that is not a whole name, because the essences are an open set (eleven today: Achievement, Balance, Control, Diligence, Direction, Feeling, Order, Passion, Persistence, Precision, Singularity) and a list cannot hold the twelfth. `ESSENCE_NAMES` holds those eleven, but is **not** the test — it is what proves the prefix against real names. and *Take all* empties the chest — **claiming the gold on the way rather than dragging it**, because a pile is too heavy for a bag here, so the drag it used to spend on each one moved nothing and left the gold behind. A gold row's own *Take* claims it the same way. **And it bins.** Press *Set trash*, target a container — the owner's is a “Trash – Keep Britannia Clean” barrel carried in the backpack — and *Trash gear* sends the leftover armour, clothing, weapons and shields straight into it. Gear is told by its tooltip (`GEAR_MARKERS`: a durability line, a strength requirement, the weapon lines, `last parry chance` — the markers [`RuneCraftAndStore.py`](Scripts/RuneCraftAndStore.py) measured on real items, not guesses), and **a keeper is never binned**: anything carrying a grade is skipped and named in the journal, which is what the Keep column is for. The bin is **remembered per character beside the loot bag**, in the same file and on the same line, and the two cannot be set to the same container.  ***All but scrolls* is the one-press treasure button**: it claims the gold, then pulls everything that is not a spell scroll — gems, reagents and whatever else is in there. **A spell scroll is told by its graphic, not its name**, because on this shard it is called after its spell and nothing else — `Gate Travel`, `Telekinesis`, `Poison Field` — so there is no “scroll” in the name to find, and a name test took the whole chest. `SCROLL_ID_RANGES` holds the blocks (magery is the 64 spells in casting order, `0x1F2D`–`0x1F6C`) and `SCROLL_IDS` takes anything they miss. A name that ends in “scroll” or reads “scroll of something” is left as well, and `SCROLL_KEEP` overrides both tests (blank scrolls are in it; put a power scroll's name there to have those dragged out too). Every press **says what it left**, with the graphic beside each name, so either kind of wrong call can be read off the journal and pasted into the config. Each stops short of your weight limit and of `MAX_PULL`, says what it moved and what it left, and recounts afterwards. *Reagents* does the same for the magery and necromancy reagents. The bag is **remembered per character** between runs, so setting it is a one-time job, and a remembered serial is re-checked as a container before it is used — the server reuses serials. Nothing moves until a bag is chosen, and `MOVE_ENABLED = False` makes it the read-only counter it was before. **And it does corpses.** A corpse *is* a container, so everything above works on one with nothing changed — the bands and the Keep column, the hover text, every Take button, *Trash gear*, the gold claim. What a corpse needs is a way to be **found**: after a fight there are six of them underfoot and targeting each one in turn is the whole of the slow part, so a **Next corpse** button on the sort line steps to the nearest one in reach, opens it and recounts, and each press moves to the next one it has not shown yet — then **starts the round again** rather than going quiet, because a corpse you looked at and walked away from is one you may want back. A corpse is told by the client's own `IsCorpse` flag first and by graphic (`CORPSE_IDS`) second, for the same reason `SCROLL_IDS` exists: a shard that does not set the flag would leave the button silently finding nothing, with no way to tell that from an empty floor. It is also accepted as a container **whatever `IsContainer` says**, so targeting one is never refused, and it is counted in **treasure mode** (`CORPSE_MODE`) however you arrived at it — a corpse drops individual pieces of kit, and folding two of them loses one. The journal says how many corpses are within `CORPSE_RANGE` tiles on startup, so the button is known to be worth pressing; `START_ON_CORPSE = True` skips the targeting prompt entirely and opens the nearest corpse, falling back to targeting when there is none, because “no corpse here” is no reason to refuse to count the chest in front of you. **A corpse streams its contents**, so the count is cross-checked against the client's own `CorpseNumberItems` and a short one says so and names *Recount* — compared against the **stack count** and not the item total, since one pile of 900 gold is one item to the corpse and 900 to the count, and only when no bag inside was followed, or a corpse holding a pack would disagree every time. A corpse the client calls unlootable is **warned about and opened anyway**: looting rights are the server's business and that flag is only the client's guess at them. **And there is a last press.** *Final trash run* puts every stack still in the container into the bin **whatever it is** — no gear test, no grade spared, no prize protected — because by the time it is pressed what is left is what you have decided not to keep. **One attempt per item and never a second**: a “Trash – Keep Britannia Clean” barrel takes only what has a clean-up value and leaves the rest exactly where it was, so a retry cannot change that answer and a loop that retries until the container is empty never ends. An item is marked as tried **before** the drag, not after, so a drag that throws is still that item's one attempt. There is no answer from the server to read, so it **looks again** and names what would not go: *“4 line(s) would not trash — no Clean Up Britannia value. Still in there, and NOT tried again”*. It says how many stacks and roughly how many seconds **before** it starts, since one attempt each at `MOVE_PAUSE_MS` is minutes on a full chest and a window that goes quiet for three of them looks hung rather than busy; `TRASH_ALL_MAX` caps one press at 300, above `MAX_PULL`, since this is meant to clear a whole chest in one go. **The gold is left alone** (`TRASH_ALL_SKIP_GOLD`) — “whatever it is” means no *grade* is spared, and gold is claimed by double-click here rather than dragged, so a barrel either refuses each pile or, far worse, accepts it; the press says what it left either way. And because this is the only press in the window that cannot be undone, it **arms** when it would destroy something graded: the first press names what is about to go and the second does it, **any other button calls it off** (enforced in the loop, not merely promised), and a container with nothing graded in it goes on the first press — which is the case the button is actually for. `TRASH_ALL_ARM_ON_PRIZE = False` removes that rail. |
| [`Scripts/NetFarmer.py`](Scripts/NetFarmer.py) | **Throws special fishing nets and burns what surfaces.** Ten nets at a time, each at a DIFFERENT tile — six distances in FRONT of you and the same six BEHIND, twelve tiles for one standing spot. **The fire runs beside the throwing, not instead of it:** the water is checked between every single net, Wildfire goes off the moment something hostile surfaces and then every 8s while it is still up, and the nets never stop going out for it - sea serpents, krakens, whatever else - Wildfire is Spellweaving and centred on you; 8s between casts against a 10s burn, so the next one overlaps the tail of the last. `[grab` is said every 21s and whenever the water clears, never closer together than the 3s the shard accepts. **A valid spot is discovered, not guessed:** a net the server refuses is not consumed, so it is still in your pack, and that is the signal - the offset is written off for the rest of the volley and the next one is tried. A net refused at every offset means there is nowhere valid in front of you, and it stops rather than clicking the same net for ever. Nets are matched by graphic AND name, so an ordinary fishing net on the same graphic is never thrown. **When the nets run out it hands over to `newmibopener.py`** (`AFTER_NETS_SCRIPT`) — after the last fight and the last grab, because the grab is what puts the bottles in the pack. It checks afterwards that the script really started, since `Misc.ScriptRun` finds a script by the name on Razor's **Scripting tab** and does nothing at all for one that is only sitting in the folder. It does not move, loot, or clear your journal, and it ends the run on low health rather than pretending it can run away. `SETUP_MODE = True` prints what is in your pack with a paste-ready filter line and throws nothing. |
| [`Scripts/COVFarm.py`](Scripts/COVFarm.py) | **Camps the Slasher of Veils, kills it from range, and loots it.** Waits for the spawn, **discords** it, opens with Wildfire, then holds 4-5 tiles while spamming Nether Blast — the standoff is enforced mid-cast, not just between casts. Nether Blast only fires along **eight headings**, so the band and the firing line are held together by one scorer, and a step that does not move the character is treated as a wall and avoided for a second or so — which is what stops the boss pinning you against one. See [docs/covfarm-handoff.md](docs/covfarm-handoff.md). Confirms the kill with a *corpse* rather than the monster vanishing, walks onto it, says `[grab`, and returns to the starting spot for the next spawn. Breaks off below a configurable health percentage. |
| [`Scripts/petcommandcenter2.py`](Scripts/petcommandcenter2.py) | **Deploy and shrink your pets by speaking a phrase.** Say one phrase to release every pet statue in your pack and issue the guard command; say another to shrink the nearest pets back in. **A statue is found by its ItemID, never by its colour**, which is the whole of a bug worth knowing about: dyeing a pet dyes its statue, so the hues `SETUP_MODE` used to write into the config stopped matching the moment somebody re-dyed their animals, and every statue they owned was reported “not in your pack” while sitting right there in it. A hue is now a **hint** — it can narrow a choice between two items that share an ItemID, and it can never hide one; when nothing carries it the script says so, names the hue your pack actually has, and uses the statue anyway. `HUE_MUST_MATCH = True` restores the strict behaviour for anyone who wants it. Two items told apart by hue alone are called out while the config is being read, because a dye tub breaks that and a pet's **name** survives one. **Your pets live in `petcommandcenter2.pets.txt` next to the script**, not inside it: `SETUP_MODE` scans your pack and lists what looks like a pet, you click the ones you want or press ESC to take the lot, and it writes that file — **there is nothing to paste**, and the script never rewrites itself while Razor has it compiled and in memory. Before writing it searches your pack with the list it just built and tells you, entry by entry, whether each one finds anything, so a wrong entry turns up during setup rather than in a fight. A bad line in the pet file is reported by line number and skipped; an unreadable file falls back to the `PET_STATUES` list in the script rather than to nothing. Hand-editable, and it documents its own format. |
| [`Scripts/harvest_runner.py`](Scripts/harvest_runner.py) | **Mining + lumberjacking on one script.** Account-runebook travel, per-job rune routes, smelting, drop-off runs, vendor rounds, meditation-backed mana, and the Greyskull call-out. Say `find bronze` to probe each rune for one metal and recall straight past the ones that do not carry it, or `Boys find me bronze` in global chat to set the same hunt on every gatherer at once; while that is running, every line the script says, every phase it enters and every line the server says goes to `find_trace_<Character>.txt` beside the script — each stamped with the clock and with where the character was standing, replaced at the start of each find, and ending with the reason the find stopped — and the Taming and Resource order books are left alone until it finishes. |
| [`Scripts/mining_runner.py`](Scripts/mining_runner.py) | Superseded by `harvest_runner.py`. Kept as a working fallback until the integrated script is confirmed in-game — delete it once it is. |
| [`Scripts/combine_ro_books.py`](Scripts/combine_ro_books.py) | **Empties several resource order books into one.** Set `SETUP_MODE = True` and run it once: it asks you to click your books, reads your pack and carry limits, lists your runebook, and prints a finished config block to paste in. Then it recalls round the `CombineRO` folder taking orders out of each source book a deed at a time - resource orders do not stack, so one press is one deed - and carries each load to the Deposit Book. How many it carries is worked out live from the backpack's own item count *and* from carry weight, whichever binds first. One book is emptied completely before the next is touched, and anything left in the pack goes in at the start of the next run, so stopping it mid-trip loses nothing. **Untested in game.** |
| [`Scripts/Resource_Runner_Gumped.py`](Scripts/Resource_Runner_Gumped.py) | **Fills resource orders, with a status window.** The copy that is run. Everything the frozen one below does, plus: one gump, redrawn in place, carrying the lap, what the run is doing, the finished orders taken and still listed, the deeds filled against the lap's ceiling, and what is in the chest biggest-first — so the routine messages stop scrolling up the left of the screen. Say `status off` to put them back without stopping the run. And the hand-in reads the pack **before every deed**: a hand-in puts a reward and a replacement order in, a pack at its item limit does not refuse that drop but puts the reward on the ground, so when there is no room it empties the carried storage, and if that is not enough recalls to the deposit stops and comes back to carry on with the deeds that are left. The window is passive — no buttons, nothing read back, every draw wrapped, and a draw that throws turns the window off and gives the messages back, and it carries a running **rough-stone count for the run** beside the deed counts. **The lap order is fixed**: every finished order is cashed first, however many trips that takes, and each trip ends back at the book with the rewards and the new deeds put away — then, and only with a pack that holds **no deeds at all**, does it fill anything new. A deed left in the pack is put in the book or handed in first, and if it cannot be, the lap fills nothing and says what is still in there. The reward **forges are binned at the hand-in**, where they arrive and where the trash bag is already in the pack, and for as many passes as it takes — one call of the shared `trash_junk` stops at 25, and a lap hands in up to 200 deeds. |
| [`Scripts/resource_order_runner.py`](Scripts/resource_order_runner.py) | **The frozen fallback**, at `2026-11-13.1`: fills resource orders exactly as the copy that has been running does, with no window and no mid-hand-in trip. Kept to fall back to, and pinned by a test that insists every definition the two copies share is byte-identical — 321 of them, against nine that are allowed to differ, each with its reason. It still has the pack-overflow bug; that is what being frozen means. Say `fill only` at the start of a run, or at any point during one, to bank finished deeds in the book instead of handing them in; in that mode it fills and stores only, and the orders already showing Completed are left where they are — the book's own Completed filter is set to `No` alongside the resource name, so a finished order is never offered to the scan in the first place, and that filter is restated on every press because a field left out of a response is a filter cleared. Otherwise: counts the chest's ingots by hue, then empties the book of finished orders before filling anything — `Yes` goes in the **Completed** box, the filter is pressed **once**, and the top row is taken off the list again and again until no more are listed. No row's own Completed cell is read and no resource name is ever submitted: the filter decides what is on the list and everything on it comes out, however many of one type that is. The backpack is the only ceiling (`pull_ceiling`), so `MAX_ORDERS_PER_RUN` does not ration money already earned. Then it takes orders it can afford out of the book, fills them, recalls to `RO > RO` and drags the deeds to the Resource Gatherer. Runs lap after lap until a full pass fills nothing. Keeps `KEEP_PER_TYPE` of each metal behind, which the user runs at 0. Confirmed end-to-end in game. |
| [`Scripts/RuneCraftAndStore.py`](Scripts/RuneCraftAndStore.py) | **Crafts rune-crafting runes and stores them. Applies nothing.** A modified version of [Omniwrath's Omni Runecrafting](https://github.com/Omniwrath/beyond-sosaria-runecrafting) cut down to one job: stocking the storage key. Pick an equipment slot, type the properties and target values you want on that kind of item, and it sizes the batch for **as many of them as you say** — type the number into the box under the slot picker's grid, 50 to start with — and that one number covers every piece on that screen. The count is assumed, not read off your backpack, so you do not need to own the gear you are stocking for. It crafts that many runes, puts them in the `Runecrafting Storage` key, and stops; no item of yours is ever at risk, and no Perk Deed is spent. The key's own stock is **ignored** (`IGNORE_STORED_RUNES`), so four sets of the same gear means four full batches rather than one and three reports of "already stocked". **GPL-3.0 like its upstream** — see the file header. |
| [`Scripts/Imbuer.py`](Scripts/Imbuer.py) | **Imbues every item in a bag, retrying each one until it takes.** You imbue the FIRST item by hand — that is where the property and its intensity get chosen, and the script never chooses either — then leave the imbuing menu open and it presses the same button at every other item in the source bag, reads the journal for the answer, and tries again on a failure. **The DONE bag is the progress record, and that is the whole of why it exists**: an imbued ring does not announce itself in any way a script can read back later, since the property is just another tooltip line and a ring that had Hit Chance Increase before you started looks exactly like one that has just been given it — so “done” is a **place**, not a flag. Stop it half way and run it again and it picks up exactly where it was, because the bags still say so; drop the one you did by hand into the DONE bag and it is never touched. **Every attempt costs ingredients, and that one fact decides the whole shape of it.** An answer it does not recognise **stops the run** — out of residue, out of essence, a menu that did not open, a message this shard words differently: from in there they are indistinguishable, and every one of them means the next attempt is wasted too. The journal is read **after a mark taken before the press**, never as a whole, because the last item's “you successfully imbue the item!” is still sitting in it when the next attempt starts — that is the quiet way a script like this reports a bag of failures as a bag of successes. `Journal.Clear()` is never called, so nothing running beside it loses a line it was waiting on. A stop word (`STOP_TEXTS`) outranks a failure on the same attempt, so a run that is out of materials halts instead of burning the per-item cap finding out what the first line already said. `MAX_ATTEMPTS_PER_ITEM` caps one item, `MAX_ATTEMPTS_PER_RUN` caps the whole run, and hitting either **stops rather than moving on** — an item that has failed twenty times is not unlucky. A successful item that will not go in the DONE bag also stops the run, because leaving it in the source bag means imbuing it a second time tomorrow. Containers inside the source bag are left alone, an item that vanished between the snapshot and its turn is reported rather than pressed at, a remembered bag serial is re-checked as a container before use, and the two bags cannot be the same one. `SETUP_MODE = True` prints every gump id open right now (so `IMBUE_GUMP` is confirmed rather than hoped), the bag's contents with graphics, and a paste-ready config block; `PLAN_ONLY = True` lists what it would work on. Both spend nothing. **Not yet run in game.** |

## A note on the diagnostics

Several of these scripts were built alongside `diag_*.py` troubleshooting
companions — they dump what Razor actually sees (gump layouts, NPC tooltips,
pack contents, creature bodies) instead of guessing. Those are not in this
repo, which is kept to the scripts that get run day to day, but they are what
found nearly every root cause recorded in `docs/`. If you are debugging one of
these scripts, writing a throwaway dump script first is almost always faster
than reasoning about it.

## Installing a script

1. Copy the `.py` file into your Razor Enhanced scripts directory (the folder
   configured under the **Scripting** tab).
2. In Razor Enhanced, open **Scripting**, hit **Reload**, select the script.
3. Optionally bind it to a hotkey.

## `TameAndFill.py`

### The deeds decide what gets hunted

There is nothing to configure and no prompts. Put your taming order deeds in your
backpack and run it. It reads each deed, works out which species it is for, and
hunts **only** those. No unicorn deed means unicorns are never approached.

1. Scan the pack. Each deed's name and tooltip is matched against a catalogue of
   112 tameable species — see [`docs/tameable-animals.md`](docs/tameable-animals.md).
2. The creature search filter is built from just those species' body values.
3. Chase the nearest match, tame it, put it in that species' deed.
4. Rescan after every success and every `DEED_RESCAN_MS`, so a deed that fills
   up drops out of the hunt and a newly added one joins it.

### Requirements

- Taming order deeds in your backpack.
- Enough Animal Taming for the species those deeds name. Species above your
  skill are reported and skipped rather than attempted.
- At least one free follower slot.

### Shared body values

Some species are indistinguishable by body: a **nightmare and a dread warhorse
are both body `0x74`**, and there are 14 other collisions. For those the script
reads the creature's *name* before touching it, and walks away if the name won't
load. A missed tame beats a tamed pet with no deed to hold it.

Name matching tolerates punctuation and spacing, so a deed saying `Ki-Rin`,
`Ki Rin` or `kirin` all resolve to the same species, and longer names win over
shorter ones — `hell cat` never resolves as `cat`, `dread warhorse` never as
`horse`.

### The deed format it reads

Confirmed against a live deed via Razor's Enhanced Item Inspector:

```
Name:   A Taming Order          ItemID: 0x2258
Serial: 0x4302A461              Root Container: 0x41D40F58  (the backpack)

A Taming Order
Weight: 1 Stone
Level: 2Creature Type: KirinFilled: 24/60Gold: 100%Runics:
```

Two things about that text drive the implementation:

- **Properties arrive concatenated** — `KirinFilled`, `2Creature`. There is no
  separator between one property's value and the next one's label. The script
  inserts a space at each lower/digit → upper seam before matching, otherwise
  `kirinfilled` never matches the species `ki-rin`.
- **`Creature Type:` is read as a field**, not found by scanning the whole
  tooltip. The value ends where the next field's label starts. Field labels are
  configurable via `DEED_SPECIES_FIELDS`.

`Filled: 24/60` is read too — a deed at `60/60` is full and is dropped from the
hunt list (`SKIP_FULL_DEEDS`), and progress is shown in the `DEBUG` scan output.

### If it finds no deeds

An item only counts as a deed if its name or tooltip contains one of
`DEED_NAME_HINTS` (default `order`, `deed`, `contract`) **and** it names a
species in the catalogue. Run `diag_deeds.py` —
it prints every item you carry, the exact tooltip text read from it, and which of
those two checks failed. It changes nothing, so it's safe to run any time.

### Configuration

Deed discovery:

| Setting | Default | Effect |
|---|---|---|
| `DEED_NAME_HINTS` | `["order","deed","contract"]` | Words that mark an item as a deed. `[]` accepts any item naming a species. |
| `DEED_SPECIES_FIELDS` | `["creature type", …]` | Tooltip fields naming the species, most specific first. |
| `DEED_PROGRESS_FIELDS` | `["filled", …]` | Tooltip fields holding `24/60` style progress. |
| `SKIP_FULL_DEEDS` | `True` | Drop deeds already at capacity from the hunt list. |
| `DEED_GRAPHICS` | `[]` | Restrict the scan to these item IDs. Learned automatically otherwise. |
| `DEED_RESCAN_MS` | `60000` | How often to re-read the pack. |
| `NARROW_RESCAN` | `True` | After the first scan, only re-check graphics that already matched. Faster. |
| `MAX_PACK_SCAN` | `300` | Tooltip-read cap for very full packs. |

What to hunt:

| Setting | Default | Effect |
|---|---|---|
| `ONLY_ANIMALS` | `[]` | Whitelist. Restrict to these species even if you hold other deeds. |
| `NEVER_ANIMALS` | `[]` | Blacklist. Never hunt these even holding a deed. |
| `EXTRA_ANIMALS` | `[]` | Shard-custom species: `("name", [body, ...], min_tame)`. Body collisions with the catalogue are detected automatically and name-verified. |
| `SKIP_ABOVE_SKILL` | `True` | Skip species whose minimum taming skill you lack. |

Distance handling — the creature wanders while being tamed, and the server
re-checks both range and line of sight on every taming tick, so the script stays
**adjacent** rather than trailing:

| Setting | Default | Effect |
|---|---|---|
| `STAY_DIST` | `1` | Distance held during an attempt. `1` = adjacent. Re-closes every `POLL_MS` (150 ms). |
| `TAME_START_DIST` | `2` | Will open or continue an attempt from here without re-approaching. The server itself allows 3. |
| `LEASH_DIST` | `7` | Server's own cutoff. Past this the attempt is abandoned and a pathfound approach is redone. |
| `SETTLE_STEPS` | `6` | Steps at `TAME_START_DIST` without improving before accepting it — stops the script grinding against terrain trying to touch a creature it can't reach. |
| `STALL_STEPS` | `40` | Steps without getting any closer before writing the creature off. |

Other behaviour: `SCAN_RANGE` (18 tiles), `MAX_TAME_ATTEMPTS`,
`TAME_ATTEMPT_TIMEOUT`, and the `DEED_*` timings. `DEBUG` is on by default and
prints the pack scan plus every journal line the deed produces — turn it off once
things are confirmed working.

### The deed sequence (confirmed working)

Verified in-game via `diag_deed_target.py`, sequence 1:

1. Cancel any stale target cursor and confirm `Target.HasTarget()` is false.
2. `Items.UseItem(deed)`.
3. `Target.WaitForTarget(4000, False)`.
4. Pause `DEED_SETTLE_MS` (400 ms).
5. `Target.TargetExecute(petSerial)`.
6. Pause `DEED_RESULT_MS` (1500 ms), then confirm the pet is gone.

Steps 1 and 4 are load-bearing. **Step 1 was the original bug**:
`Target.WaitForTarget` returns `True` for a cursor that is *already* open, so a
cursor leaked by an earlier action swallowed the deed's target — the deed
double-clicked, a cursor sat open, and nothing was added. The taming loop leaked
one every time its own `WaitForTarget` timed out and it re-issued `UseSkill`.

The combined `Items.UseItem(deed, pet)` form is deliberately **not** used: the
Razor docs warn its built-in target "may not work on some free shards."

If the deed step ever breaks again, stand next to one already-tamed animal and run
`diag_deed_target.py`. It tries five
sequences and stops at the first that consumes the pet, dumping the deed tooltip
and journal at each step.

### Caveats

- **It clears your journal** before every taming attempt. That is how it avoids
  reading a stale result. Don't run it when you need your journal history.
- It assumes the deed **consumes** the pet. If your deed leaves the pet standing,
  the script reports that the deed did not take.
- It does not fight. Creatures that need to be subdued first are skipped.
- Ruled-out creatures go on Razor's global ignore list. `Misc.ClearIgnore()` or a
  restart resets it.

## `ManualTameAndFill.py`

A fork of `TameAndFill.py` for taming by hand. **You tame. It fills.** That is
the whole script: it does not hunt, walk, chase, cast, recall, peacemake,
attack, loot or butcher, and it never targets a wild animal.

### How a fill happens

1. A taming-success line arrives in your journal — *"It seems to accept you as
   master."*, or *"That wasn't even challenging."* for something you have owned
   before. That banks one **credit**.
2. The animal is found: from the client's own pet list, or, when that has not
   caught up yet, by reading the tooltips of controlled creatures within
   `TAME_SCAN_RANGE`. The tooltip scan only runs while a credit is waiting, so
   it costs nothing when you are not taming.
3. Its **name** is matched against the species catalogue **in full**, not as a
   substring, and its body value has to agree with the name. A lesser hiryu is
   not a hiryu, and since the two share the body value `0xF3` the name is the
   only thing that can tell them apart.
4. That species' deed is read out of your pack, double-clicked, and the animal
   targeted. The credit is spent — but only once the fill has gone through, so
   an attempt that misses can be retried.

### What it will never touch

- **Anything already yours** when it started. Your pets and anything already
  tame standing near you are snapshotted out of reach before it reads a single
  journal line.
- **Your mount.**
- Anything named in `KEEP_NAME_WORDS`, or listed in `NEVER_FILL_SERIALS`.
  Renaming a keeper is the only guard that survives a restart, so it is the one
  to use for animals you would be upset to lose.
- Anything whose name does not match a species you hold a deed for **in
  full**. A name that merely contains one is named and refused — *"'paragon
  hiryu' is not a 'hiryu'"* — along with a paste-ready `EXTRA_ANIMALS` row,
  body included, for if your shard really does deed it.
- A **deed** whose `Creature Type:` names a species the catalogue does not know
  is skipped the same way, loudly and once, rather than filed under the nearest
  substring.
- Anything whose name and body value disagree.

**Nothing is filled without a credit**, which is what stops an old pet of yours
from being deeded: its taming line was spoken and spent long ago. That includes
the case a simple "is this new in the client's pet list?" test gets wrong — the
pet that was out of range at startup and wanders back an hour later. See
`REQUIRE_TAME_CREDIT`, and turning it off is reported in red at startup.

### When a creature type runs out of deeds

The one thing you have to act on, so it is the one thing that **dings**:

```
[ManualTamer] hind -> its taming order, which is now done. 1 deeded this run.
[ManualTamer] *** That was your LAST hind deed. Stop taming any more hind
              until you put another hind deed in your backpack - anything
              you tame now is wasted. ***
[ManualTamer]    Move on to these, they are still deeded: bird [11/20], dog [4/60]
```

This is **`HouseSignWatch.py`'s alert, deliberately** — the same `***`
wrapping, the same `HUE_ALERT` value and the same `ALERT_BEEP` switch name, so
the two scripts' alerts read alike. The beep is in its own `try/except`: a
client that cannot sound one still prints the line. **It fires at every talk
level**, never through `chat()`, because the quiet is exactly when this would
otherwise go unnoticed.

With nothing else deeded the last line becomes *"Nothing else is deeded. Put a
deed in your pack and this will pick it up on its own."* — pointing at an
empty list would read as a bug.

**A spare deed is not a stopping point.** Carry a second hind deed and the
rescan picks it up, so there is no alert at all. That falls out of how the
scan already worked: it keeps the FIRST deed per species and treats the rest
as spares, so a species missing from the active list after a fill already
means "there is no other deed for it in the pack".

### `CLAIM_FULL_DEEDS` — double-clicking a finished deed

**Off by default.** Double-clicking a deed cannot be undone and what this
shard does in response has not been watched from here; turn it on once you
have seen it, and the first run names the deed it clicked.

It covers **both** cases, and the second is the one that bites: the deed that
fills under the last animal, *and* a deed that was already full when the
script found it. Without that second one, a deed left full from an earlier
session would never be touched — `SKIP_FULL_DEEDS` passes a full deed over
for ever, so the fill path never sees it.

**Each serial is clicked once, ever** (`_claimed`). If the shard does not
consume a claimed deed it stays in the pack reading full, and `rescan()` runs
after every single fill — so without that guard it would be clicked again
on every one of them.

### What it says, and asking it something

It is **quiet**, because a script that stands still for an hour should not fill
your screen while it does it. At startup you get three lines — which copy Razor
loaded, how many pets of yours are already out of its reach, and the deeds you
are holding — and after that:

```
[ManualTamer] Deeds (startup): hind [23/60], hiryu [2/10]
[ManualTamer] hind -> its taming order [24/60]. 1 deeded this run.
[ManualTamer] hiryu -> its taming order [3/10]. 2 deeded this run.
[ManualTamer] Deeds (you asked): hind [24/60], hiryu [3/10]
```

**One line per animal deeded**, carrying the deed's progress and the running
count, plus anything you have to act on — a deed naming a species the
catalogue does not know, an animal the shard keeps refusing, a cursor stuck
open.

**Say `deeds` in game** and it answers with every deed in your pack and how far
along each one is. It also says that by itself within `STATUS_EVERY_MS`
(5 minutes) of the answer changing, and never repeats an answer that has not
changed — so an untouched pack is reported once and then stays quiet. The word
is `STATUS_COMMANDS`; a passer-by saying it gets you one status line too, which
is the price of a command that cannot fail to be heard.

**A tame that goes nowhere is still reported**, whatever the talk level: *"A
tame went undeeded — nothing in reach matched a deed in your pack."* A quiet
script that silently does nothing after you have tamed something reads as a
broken one, so that line stays.

`TALK` is the dial. **0** is the above. **1** adds what it is about to do and
why it left an animal alone, once per animal and per reason — no deed for that
species, too far away, the name will not load, a keep-word matched. **2** adds
every journal line a deed produced, which is what it used to do and what to put
back when something has gone wrong.

**None of it is load-bearing**, which is what makes the dial safe: every line
goes through one `Misc.SendMessage`, and nothing anywhere reads back something
that was printed. The suite proves it rather than asserting it — the same fill
is run at all three levels and the deed used, the animal targeted, the credit
spent and the running count are compared. Only the line count differs.

### Differences from the parent

- `SKIP_ABOVE_SKILL` is **False** here. The parent skips species it has not the
  skill to tame, because it is the one doing the taming; you are, and an animal
  standing in front of you already tamed settles the question.
- No body-value index is built. Nothing is searched for, so there is nothing to
  index.
- It puts nothing on Razor's ignore list, for the same reason.
- `EXTRA_ANIMALS` carries the species this shard added — currently
  `("lesser hiryu", [0xF3], 0.0)`, whose body was read off the Enhanced Mobile
  Inspector on a live one. `ANIMAL_CATALOGUE` stays as extracted from ServUO
  source. The skill figure in that row is **not** shard data and is never
  consulted, because `SKIP_ABOVE_SKILL` is `False` here.
- An animal the shard refuses `FILL_ATTEMPTS` times over is given up on. A deed
  is refused for reasons that do not change by asking again.
- It still clears your journal on each fill — that is how the deed's result is
  read — but it drains new lines immediately beforehand, so a tame that lands
  mid-fill is still counted.

The file is assembled from the parent by a builder rather than hand-copied, so
the animal catalogue, the deed tooltip parser and the confirmed-working deed
target sequence are carried over byte-for-byte. `tests/test_manualtameandfill.py`
holds the suite, including a check that the script only ever calls a fixed
allowlist of Razor methods — adding a `Player.Run` to it fails the tests.

### NetFarmer: handing over when the nets are gone

Asked for 2026-11-12: *"could we have it to where it runs out of nets, it
automatically runs the newmibopener.py script?"* `AFTER_NETS_SCRIPT` is
`"newmibopener.py"`; `""` switches it off.

**It fires on one exit only** — the nets ran out — and **after** the last
fight and the last grab, because that grab is what puts the last volley's
bottles in the pack. Not on the exit where a net cannot be thrown anywhere
(there are nets left; the answer is open water, not the opener), not on three
quiet volleys (something is wrong the script cannot name), and not on the
health floor (an abort). A run that *starts* with no nets cannot reach it
either: `preflight()` refuses that one before anything is thrown.

**The trap is a silent no-op.** `Misc.ScriptRun()` takes the filename as the
**Scripting tab** lists it. A script that has never been added to that list
is not found: the call returns, nothing runs, and the journal's last line
would be a hand-over that never happened — at the end of an unattended run,
which is the worst place for it. So it checks `Misc.ScriptStatus` afterwards.

A quiet result is reported as *not confirmed*, never as a failure: a short
script can be finished inside the wait and looks identical from here. The
message names the Scripting tab as the usual reason and leaves the conclusion
to whoever is reading.

**The suite's API allowlist forbade `Misc.ScriptRun` outright**, and the
change tripped it on the first run — which is what that list is for.
"Absent" stops being the right rule once the capability is wanted, so it was
replaced by **where**: `Misc.ScriptRun` and `Misc.ScriptStatus` may appear
inside `hand_over()` and nowhere else, and `ScriptStop`/`StopAll`/`Suspend`/
`Resume` stay absent. A count of calls would have been the weak half of that
on its own — two is the right number today and says nothing about where they
sit.

**And a misplaced `else`, found on the way.** `preflight()` had its
"nothing will be cast" warning hanging off `LOOT_ENABLED` while naming
`FIGHT_ENABLED`, so switching the *grab* off announced that no fire would be
cast, and switching the *fire* off said nothing at all — the one that matters,
since what Wildfire does to what surfaces is the whole point of throwing the
nets. Each switch now announces itself.

## `harvest_runner.py`

Mining and lumberjacking on one script, driven by the account runebook (`[ar`).
Both original scripts are by Cral; this merges them so travel, mana, drop-off,
the vendor round and the Greyskull response are shared rather than duplicated.

### Jobs

```python
JOBS = [
    {"enabled": True, "name": "Mining",        "folder": ['Mining'], "task": "mine"},
    {"enabled": True, "name": "Lumberjacking", "folder": ['Lumber'], "task": "lumber"},
]
```

Each job names a runebook folder and a harvesting task. A job runs until its
**whole rune route** has been worked, then the next job starts.

### Unreachable spots are remembered between runs

A standing spot a walk cannot reach is appended to `HarvestBadSpots/bad_spots.txt`
beside the script and read back at startup, so it is never walked at again. The
wall or cave mouth that blocked the path is still there next run; before this,
every visit paid a full move timeout to rediscover the same dead tile.

The key is `(facet, x, y)` — coordinates repeat across facets, so the map has to
be part of it. The file is appended to, never rewritten, so a client that dies
mid-write cannot lose what is already recorded.

**Only a failed walk is written down.** A spot written off by `stuck`, by the
no-progress clock or by barren ground is forgotten at the end of the run exactly
as before — those mean "nothing here right now", and ore banks refill. "There is
no path to this tile" is the only claim durable enough to keep.

Each character keeps its own list, in its own script folder: the three run with
different mounts and followers, and a tile one of them cannot path to is not
automatically bad for another.

### `find <ore>` — hunt one metal for a while

Say **`find bronze`** in game and each rune is probed: up to
`FIND_PROBE_SWINGS` (6) swings, and if none of them turns up the metal, the
script recalls straight onwards without working the area. A rune that *does*
produce it is worked **until the server says the bank is out** — everything
that comes out of the ground is kept, the probe only decides whether to stay.

Six swings means six that **reached rock**, spread over as many tiles as it
takes. A landing tile with nothing to mine on it says nothing about the rune,
so the probe walks to the next spot and keeps its budget rather than
condemning the rune on one `You can't mine there`. Wandering does not refresh
the budget: six swings judge the rune, not each tile.

**Another metal ends it immediately.** A rune carries one metal besides
iron, so a swing that gives something that is neither iron nor the metal
asked for settles the question on the spot — this is that metal's rune, and
the remaining swings could only confirm it. Iron is the exception
(`FIND_FILLER_ORES`): it turns up on every rune, so it says nothing and the
probe keeps its budget. Metals are compared by **hue**, so the alias
spellings in `ORE_HUES` (`dull` and `dull copper` are one metal) cannot read
as two, and a name the table does not know settles nothing either.

`ORE_HUES` holds the **journal's** names as well as the ones you can say, and
the ore item is not always named after the metal: gold ore is `golden ore`
(RunUO's own item name — the ingot is `gold ingot`). If the log ever says a
metal is not in the table, add it there with its metal's hue; that is the
whole fix. Unrecognised is never dangerous — it falls back to the pack count
and rules nothing out — but it costs the better signal and the early skip.

The rune is judged **per metal, not once per arrival**, and re-checked at
every spot — so a `find` said while an area is already being worked takes
effect at that area instead of sixteen spots later.

| Said | Effect |
|---|---|
| `find bronze` | hunt bronze for `FIND_MINUTES` (45) |
| `find dull copper` | two-word metals work too |
| `find all` | back to mining everything (`any`, `off`, `stop`, `normal` also work) |
| `Boys find me bronze` | **the whole crew**, said once in global chat — see below |
| `Boys find me all` | clears it on all of them |

### One call-out for the whole crew

`find bronze` is heard by the character that said it and by nobody else
(`FIND_SELF_ONLY`), so two gatherers meant two windows and the same line
typed twice. Said in global chat instead:

```
<Public> Fred Kruger: Boys find me gold
```

every gatherer that hears it with `FIND_ORE_ENABLED` on starts hunting gold.

| Setting | Default | Effect |
|---|---|---|
| `FIND_CREW_ENABLED` | `True` | Off switch. |
| `FIND_CREW_PHRASES` | `["boys find me", "boys find"]` | Anchored at the start of the line. Longest is matched first, whatever order the list is in. |
| `FIND_CREW_CALLERS` | `["Fred Kruger"]` | **Empty = NOBODY.** Whole-word match, so `Fred Krugerson` does not pass. |

**`FIND_CREW_CALLERS` is the opposite of `GREYSKULL_ALLOWED_CALLERS`**,
where empty means anyone. This one redirects the whole crew's mining for 45
minutes on the strength of a name read off a chat line, so it fails closed —
and the startup banner says the crew call is `DEAD` rather than letting an
empty list look alive.

The bare `find gold` stays self-only on purpose: `find` is an ordinary word,
and "find gold on the second floor" in chat would otherwise send everyone
after gold.


It ends itself after 45 minutes, so a mode set and forgotten cannot quietly
narrow a later run, and a script restart clears it — Razor keeps a script loaded
across a Reload, which is exactly how a forgotten mode would otherwise survive
one.

The verdict reads **two** signals, because neither is enough alone:

- **The journal line names the metal** — `You dig some iron ore and put it in
  your backpack.` (captured 2026-10-30). This is the direct answer, and it
  does not depend on what the pack then does with the ore. The name is
  resolved through `ORE_HUES` rather than compared as text, so a hunt for
  `iron` is *not* satisfied by `You dig some shadow iron ore`, which a
  substring test would have accepted. The read is **anchored on a timestamp
  taken before the swing**, so a line left over from an earlier rune cannot
  answer for this one — otherwise, once any rune turned up the metal, every
  rune after it would pass and find mode would quietly stop filtering.
- **Ore of the wanted hue arriving in the pack** — the fallback, and the only
  evidence there is in a mythril zone, where a successful swing says nothing
  at all. Hues come from the ingot table in `resource_order_runner.py`,
  confirmed against the shard's order book.

A probe that cannot get its swings in inside `FIND_PROBE_MS` (90s) **works**
the rune rather than skipping it — it has proved nothing, and mining a rune
you did not want is the cheaper mistake. A broken shovel or a word said
mid-probe are not verdicts either, and neither records one.

**A full pack is handled, not bailed on.** The probe smelts where it stands
and lets the carried keys take the ingots (`unload_in_place`), then carries
on judging — capped at `FIND_PROBE_UNLOADS` (2) per rune, because an unload
costs no swing. Handing the rune back unjudged is what made find mode die at
the first smelt: once the pack sat at the threshold the probe bailed on every
call, every rune came back "work it", and nothing was filtered again.

Once a rune is confirmed, `FIND_MINE_OUT` raises that rune's per-spot caps
(`FIND_MINE_OUT_SWINGS` 400, `FIND_MINE_OUT_MS` 10 min) so the bank is emptied
rather than sampled — the ordinary 2-minute cap would cut a rich vein off long
before the server got round to saying `There is no metal here to mine`. They
are still caps: a server that never says it must not own the character for the
rest of the 45 minutes.

**And a third cap that is the one that usually fires:**
`FIND_MINE_OUT_DRY_SWINGS` (12) — consecutive swings during a mine-out that
gave anything but the metal. The two caps above are both about ten minutes,
which is what the spot gets even when the confirming hit was a one-off. On
2026-11-07 at 1125,186 that bought 35 swings of iron, ten gems and no dull
copper at all; from outside that is ordinary mining, and it ended only because
`skip` was said out loud. Twelve is measured, not guessed: replaying that
run's mine-outs, the longest gap between two yields on a vein that still had
the metal was **eight** swings, and the two that had stopped giving it ran 35
and 72 dry.

**The waypoint watchdog does not count a producing rune as a stall.**
`WAYPOINT_HARD_CAP_MS` (3 min, measured from arrival) exists to catch a
character that has *stopped*, and it contradicted `FIND_MINE_OUT_MS` outright
— the watchdog won every time. The same trace shows it six times, one second
after a `You dig some dull copper ore` line, on a rune that went on to give
42. So while a find is running the clock runs from the **last swing that gave
the hunted metal** (`FIND_HOLD_WAYPOINT`, `FIND_YIELD_GRACE_MS` 90s) rather
than from arrival. It can only ever *extend* — a yield ten seconds after
arrival must not make the watchdog quicker than it already was — and
`FIND_WAYPOINT_CEILING_MS` (15 min) is measured from arrival and never pushed
out, so a sweep cannot renew the grace spot after spot forever. Replayed
against that trace, 8 of its 9 kicks become "keeps mining" and the ninth
(126s without the metal) still fires.

**The vendor round waits too** (`FIND_SUSPEND_VENDORS`). `VENDOR_INTERVAL_MS`
comes due every 30 minutes and `run_job` returned `"vendors"` the moment it
did, from wherever it was — on 2026-11-07 that was one minute into a
45-minute hunt, and Hanzo recalled out to collect a Resource Order and then
went home to store it. `FIND_SUSPEND_DEPOSITS` already held the order *books*
back on the trip home; this is the trip itself. Nothing is lost: the timer
stays expired, so the round goes the first time `run_job` looks after the mode
ends.

`FIND_ORE_ENABLED` is off in this copy and on for Hanzo and MrGatherer. It is
off for Mystic Gatherer too, who is a lumberjack only — lumberjacking is never
probed, because there is no ore in a tree.

`FIND_SKIP_MYTHRIL` (default on) steps the route straight over every rune in
`MYTHRIL_WAYPOINTS` **while a find is running** — no recall, no probe, no
swing. A mythril swing is ~8s against ~5s for rock and the probe takes six of
them, so on MrGatherer's 26 mythril runes that is the worst rate on the route
spent ruling out an answer already known. Nothing is disabled: the moment the
find ends, by hand or when `FIND_MINUTES` runs out, the next lap works them
exactly as before. If the whole folder is mythril it says so once and works
them normally rather than looking for a rune that is not there.

`CHEST_TOPUP_ENABLED` (Hanzo, MrGatherer and Mystic Gatherer) brings the stock
chests back up to `CHEST_TOPUP_TARGET` (120000) of each resource from the
storage keys, at startup if a chest is in reach and after every trip home —
**not during a find**, where the keys are deposited into but never drawn from.
One press of a key's button gives whatever its Withdrawal Amount says, so at
60000 a 120k target is two presses. **That amount is yours to set, one key at
a time** — unlocked on all three gatherers since 2026-11-09 — so each plan
takes a *range* rather than a fixed number and works the press count out from
whatever it reads:

- `amount_max` (60000) — nothing may read above it. A bigger number is not a
  dial anyone could have chosen, so it means this is not the window the plan
  thinks it is holding, and the pass stops.
- `amount_min` — only the **Stone Storage** has one, and it is all that is
  left of the old fixed rule. `Sandmaker.py` sets that key to `1` *while it
  runs*, so a 1 there is another script mid-operation rather than a choice,
  and drawing granite out behind it is exactly what the refusal prevents.

Dial a key below what a visit needs and it says so rather than letting the
chest creep: `CHEST_TOPUP_MAX_PRESSES` caps a visit at three presses, so an
amount of 5000 moves 15000 of a 120000 target and prints the arithmetic.

**The amount is read and never written.** Unlocking is a shard-side
permission; whether a window *draws* a text entry is a property of the gump,
and sending one to a window that draws none is a server-side disconnect —
that is what dropped Sandmaker, and the Stone Storage provably draws none.
`Scripts/diag_storage_gump.py` reports it per window in one run.

A resource whose first press cannot be found again in the chest switches
itself off for the run and logs the stack's real graphic, hue and name — and
a pile that will not *move* now says so in those words instead, rather than
blaming the row's identity for what is a problem about weight.

Three plans: the **Ingot key** into the ingot chest, the **Stone Storage** into
the granite chest, and the **Wood Storage** into `WOOD_CHEST_SERIAL`. Wood is
the lumberjack's alone — every character carries a wood key, so unlike the
other two the plan is gated on the *chest* serial, which ships `0` and is
filled in on one character only.

### Why the chest's wood count never moved

It was never wired. The harvest goes **into** the Wood Storage key on every
trip, which is what `RESTOCK_KEYS` is for, and until now nothing ever drew it
back out: there was no wood plan, so the key filled up while the chest the
order runner spends from stayed where it was. The button map came from the
owner's own recording of the window, 2026-11-09 — ten rows a side, so
column-major puts the nine woods on 1‑9 and the right-hand column starts at
11, not 10.

**A withdrawal is carried by one rule and counted by another**, and the two
are deliberately different. A lumberjack deposits boards *and* logs into that
one key, and which of the two a press hands back has never been seen in game.
So `carry_ids` searches for **both** graphics — a pile left at your feet
because its graphic was not the expected one is a pile that decays — while
the chest census still counts boards only, which is correct: the order book
has no log orders. Logs therefore arrive safely in the chest and show up as a
row that moved something and still counts zero, which switches that row off
after **one** press and logs what the stack really was.

**All fourteen buttons he pressed are stocked.** Parasitic Plant (`0x3190`)
and Switch (`0x2F5F`) came off the Item Inspector on 2026-11-09 and were the
last two; `0x3190` sits between bark fragment (`0x318F`) and luminescent
fungi (`0x3191`), which is the shard keeping its lumber by-products together.
Kindling, Crystal Shards, Shaft, Feather, Arrow and Bolt are **not listed at
all** rather than listed and disabled, so there is no button there to press
by accident.

Those two were briefly off, and the reason first written down was wrong —
worth recording, because it is the sort of mistake that gets copied. It
blamed `resource_order_runner.py` for being unable to count them. It counts
both perfectly well **by name**: disarming over there is *surgical*, marking
only the one entry a **generic** stack name would steal, which is granite's
"High Quality Granite" and nothing else. Delicate Scales (`0x573A`) is the
counter-example that file names about itself. The real blocker was on this
side — `topup_matches()` compares the graphic **before** it ever looks at
`by`, so a row with `id` 0 matches nothing here whatever the other script
can do: it would press the button, fail to find what came out, and report
"the key has none left" for ever. **A row needs a graphic to be stocked**,
and a test now pins that invariant in both directions.

Granite is told apart by **hue**, never by name: every stack of it is called
"<amount> high quality granite" whatever the metal, which appears only on the
third line of the tooltip. The nine hues are identical to `ORE_HUES`, and a
test pins them to `resource_order_runner.py`'s own `GRANITE_HUES` so the
script that stocks the chest and the script that spends it cannot drift
apart. There is no mythril granite on this shard.

A verdict is worth **one visit**. Recalling away and coming back asks again;
smelting where it stands does not — see `visit_changed()`, which is the
difference between a trip home and an in-place unload from inside the sweep.

### The 999999 in red was the Maximum Storage

Reported from the live Wood Storage on 2026-11-12: *"i think it's reading the
max storage as the withdrawl amount. I see a red message coming up showing
999999"*. It was. The window lays its strings out like this —

```
'Withdrawal Amount: '   '60000'   'Add'   'Maximum Storage: '   '999999'
```

— and the read walked **forward** from the label over three strings looking
for the first that was all digits. On that layout it finds the amount at
once. Take the amount's own string away and the same walk sails past `Add`
and `Maximum Storage: ` and lands on `999999`, which is over every key's
ceiling, so **every row was refused** and the journal filled with red while
the chest stayed empty.

**And the string really can be absent** — confirmed in game on 2026-11-12,
where the refusal reported the string after the label as `'fill'`. **Two
things look like that, and they have different fixes:**

- **The box is empty.** Razor drops an empty string out of a gump's table
  *without leaving a gap*, so the next label simply moves up into its place.
  Typing the amount into the box fixes it, with no code change at all.
- **The amount is a `textentry`.** `Gumps.GetLineList` returns one entry per
  `text`/`croppedtext` element and *never* a `textentry`'s contents, and the
  amounts were unlocked on all three keys on 2026-11-09 — a field you can
  type into is a `textentry`. If that is what unlocking did, the number is
  not in the table for any reader to find, and the script would have to
  *send* the amount with the press instead.

**It was the second one.** The live dump, 2026-11-13:

```
gump 0x6ABCE12: 42 button(s), 1 text entr(y/ies), 46 text cell(s), 46 string(s)
TEXT ENTRIES - what you can type into:
  entry 0    at  152,357   Withdrawal Amount:

{ text      15 355 88 41 }               <- 'Withdrawal Amount: '
{ textentry 152 357 66 16 1153 0 42 }    <- entry id 0
{ text     325 355 1153 43 }             <- 'Add'
```

**46 text elements, 46 strings** — so `GetLineList` returns one entry per
`text` element and the `textentry` contributes none of them. The layout's
text ids run `0…41` then jump to `43`; **42 is the textentry's**, so the
server's `43` (`'Add'`) lands at table index 42, one past the label. The
amount was never missing. It sits in a box Razor will not read out, and no
read can be made to work.

### So it types the amount instead

That TEXT ENTRIES line was the standing prerequisite for ever sending text
to this window, and it now reads *one entry, id 0*. Sandmaker was dropped
sending text to a window that drew **none** — `DisplayGumpResponse` kills a
client for **more** text entries than the gump drew, and one is not more
than one. The call shape is the owner's own Razor recording on this gump id.

The amount sent is the **shortfall**, capped by the plan's maximum, so a
trip asks for exactly what the chest is missing and drags no surplus home.

Three things keep it safe:

- **Checked at runtime, every window.** The entry id is read from the layout
  of the window actually open (`topup_gump_entry()`), never remembered from
  config. No `textentry`, no typing.
- **Only plans that ask.** `"type_amount": True` is on the ingot and wood
  plans and deliberately **not** on the Stone Storage — Sandmaker sets that
  key to `1` while it runs, and typing over it mid-operation is the one
  thing `amount_min` exists to prevent.
- **One path, not two.** The typed amount is fed into the same `per_press`
  the read produced, so the first press of a row is still proved to land in
  the chest census before a second is spent.

### `TOPUP_NEVER_PRESS` — the second button makes commodity deeds

Every row on that window draws **two** buttons: `1…20` at the left of each
pair and `21…40` beside them (Kindling draws only its first, so the pair is
not decoration). Per the owner: *"The second button in each row is to
extract the wood in commodity deeds, which we do not want."* `42` is Add and
`43` is Fill from backpack.

None of `21…43` is a withdrawal, so a row naming one is refused **before
anything is sent**. A draft of this change had a short delivery suggest
*"try this row's button + 20"* — advice to turn 60,000 boards into a deed
the chest census cannot count. A guess that names a button has to be right
or absent; this one is now a written-down rule instead.

### `CHEST_TOPUP_PLANS_HERE` — which plans this character runs

*"Mystic Gatherer does not do any mining, so we dont need to fill from the
ingot key on him, only the wood key."* Empty means every plan, which is what
every character did before. Mystic is set to `["Wood Storage"]` — and on him
the ingot plan's chest is the **same chest** the wood plan fills, so it was
opening a key and counting rows for nothing.

It is a list, not an inference from `JOBS`: "he does not mine" and "he should
not keep the ingot chest stocked" are two different statements, and a
character could be asked to stock a chest from a key somebody else fills.

That live line also gave a fact the September dump did not: the wood key's
next string is `'fill'`, where the stone key's is `'Add'`. **The three
windows do not share their right-hand labels**, so nothing should assume one
layout stands for all of them.

So the read is now **one string, not a search**: the number is on the label's
own string (`Withdrawal Amount: 60000`) or the very next one, and nowhere
else. A string that is not a number *ends* the read instead of being stepped
over. Unreadable now says which string it stopped on, names both
explanations, and names the diagnostic to run — rather than reporting a
number the script invented.

A test suite that only ever showed it the September layout could not see any
of this: the value was always there, so one string and three looked the same.
Both shapes are now fixtures, and so is a third — the `Maximum Storage: `
label itself dropped, which moves its `999999` one string closer — because
Razor drops an empty string out of the table *without leaving a gap*, and a
read that allows itself to step over one thing it does not understand finds
it again.

### Say `restock` and it goes and does it

Asked for 2026-11-12: *"when i say restock it will go and attempt to restock
the chest so we can see what it's doing ... then have it go back to resume
where it left off."* Say it out loud and the character recalls home, runs the
chest top-up, and comes back **to the rune it was working** — not the next
one.

| | |
|---|---|
| `RESTOCK_PHRASES` | `["restock"]` — matched on the whole spoken line |
| `RESTOCK_SELF_ONLY` | `True` — only this character may say it |

**It runs the top-up and nothing else.** No smelting, no key refills, no
order books, no chest sweep: a drop-off already does all of that on its own
schedule, and this exists so the top-up can be *watched* on demand instead of
waited for. A full pack still goes home by itself.

**Rows switched off earlier in the run get another go.** A row whose first
press does not land in the chest census is written off for the rest of the
run, on the assumption its name, graphic or hue is wrong in this file. Asking
by hand is asking for a real attempt — otherwise the one row you wanted to
watch is the one that quietly does not run.

It is answered at the **top of `run_job`'s loop**, which is where the
pack-full trip home already starts and the only place in the script a recall
is known to be safe. It deliberately does *not* go through the Greyskull
route: that returns `"interrupted"` and re-enters `run_job`, where the first
thing the loop does is take the **next** waypoint, so the rest of the rune
would be thrown away. Instead it ends with `goCurrent(job)`, exactly as the
pack-full trip does, and only a failed recall makes the loop take a fresh
waypoint. A declined restock — the top-up switched off, or a `find` running,
which the keys are never drawn from — says so and **stays where it is**.


| `JOB_ROTATION` | Switches jobs… |
|---|---|
| `"route"` *(default)* | after every rune in the folder has been worked once |
| `"dropoff"` | after each drop-off run |
| `"timer"` | every `JOB_TIME_MS` |
| `"never"` | never — stays on the first enabled job |

**Use `"route"`.** Wood is far heavier than ore, so a lumber run fills the pack
after one or two trees. Under `"dropoff"` that meant: chop one spot → pack full →
go home → *rotate away to mining*, with the rest of the lumber route never
visited. Under `"route"` a full pack is just a trip home — the script unloads,
returns to **the same spot**, and carries on for as many trips as it takes.

Unloading happens *inside* the job, so the route position survives it. Returning
home no longer resets or skips waypoints. A vendor round or Greyskull call
**resumes** the lap rather than restarting it — `run_job(job, resume=True)`.

`DROPOFF_BETWEEN_JOBS` (on by default) empties the pack when switching jobs.
Measured from a real trace: mining handed lumberjacking **225 of its 297 usable
stones**, and the wood storage only accepts wood — so lumber had two chops of
headroom and spent the route in a full/unload cycle instead of chopping.
`PACK_HANDOVER_LEVEL` (0.15) is the threshold that triggers it.

### Hostiles

| Setting | Default | Effect |
|---|---|---|
| `ABORT_ON_HOSTILES` | `True` | Skip to the next rune when something hostile is close. |
| `HOSTILE_RANGE` | `8` | Tiles. **Not optional** — see below. |
| `HOSTILE_NOTORIETIES` | `[4, 5, 6]` | Criminal, enemy, murderer. |
| `HOSTILE_SKIP_LIMIT` | `3` | Consecutive skips before harvesting anyway. |

The filter originally had **no `RangeMax`**, so it reported any criminal, enemy
or murderer anywhere the client could see — 18–25 tiles. In an area with
wandering spawns that is permanently true, and every hit skipped a waypoint, so
a route could burn from rune 1 to rune 9 without a single swing and then report
itself complete.

`HOSTILE_SKIP_LIMIT` is the backstop: after three skips in a row the script
harvests anyway rather than silently consuming the route, and says so.

### Axes

Found by **graphic first** (`AXE_IDS`, from ServUO), then by remembered serial,
then by name. Names are last because an item's `Name` is often empty until its
properties load — a name-only search returns nothing once the axe has been
stowed, which aborted the whole lumber job.

Meditation no longer disarms pre-emptively. It only frees hands if the server
actually answers `Your hands must be free to cast spells or meditate.`, so a
low-mana moment doesn't put your axe back in the pack for no reason.

**Set one job's `enabled` to `False` and the script behaves exactly like the
single-purpose version it came from.**

Jobs are validated at startup — a missing folder or an unknown task is named and
skipped rather than failing silently mid-run.

### What the merge changed

| Area | Before | Now |
|---|---|---|
| Runebook navigation | Two copies, only the lumber one page-aware | One page-aware navigator |
| Routes / waypoints | Single global | Per-job, so each folder keeps its own position |
| Weight check | Mining indexed tooltip line 2; lumber searched for "Contents" | Lumber's method, with mining's as fallback |
| Key restock | Two separate routines | One `RESTOCK_KEYS` table covering both |
| Hostile check | Lumber only | Shared, via `ABORT_ON_HOSTILES` |

Three bugs carried over from the originals were fixed:

- **`Player.UnEquipItemByLayer(layer, wait)` takes a Boolean**, not a timeout —
  the original passed `5000`.
- **Item names can be null.** The axe search called `.Name.lower()` unguarded and
  would throw on any unnamed item in the pack.
- **Page-walk duplication.** If the `Page X/Y` footer claims more pages than the
  next button delivers, the walk re-parsed the same page and duplicated every
  rune on it. The walk now verifies the page actually advanced.

### House deposits (order books)

`HOUSE_DEPOSITS` hands the taming and resource order books in on every drop-off
run — regardless of pack weight, which is why they aren't just `RESTOCK_KEYS`
entries (those only fire when the pack is full).

```python
HOUSE_DEPOSITS = [
    {"enabled": True, "label": "Taming orders",   "serial": 0x4057CC3A},
    {"enabled": True, "label": "Resource orders", "serial": 0x404AC332},
]
HOUSE_DEPOSIT_CONTEXT = ["Refill from stock"]
HOUSE_DEPOSIT_GUMP = 0x06ABCE12
```

The books use the **same `Refill from stock` entry as every other key**, and
pressing it deposits everything of that type at once. So this goes through the
same `context_select` as the keys and vendors, with the same exact-match-first
and `CONTEXT_NEVER` guards.

**No amount is ever sent.** The recorded macro ended with:

```
Gumps.SendAdvancedAction(0x6abce12, 0, [], [0], ["100"])
```

That is deliberately not reproduced. The deposit completes on the context reply;
the gump is just the book's window and its text field is for **withdrawing**, so
writing `"100"` into it risks pulling 100 items back out. The window is closed
instead, and a test asserts `SendAdvancedAction` appears nowhere in the deposit
path.

**Both books share one gump id**, so each deposit closes any stale window first —
`WaitForGump` returns `True` for an already-open gump, which would otherwise make
the second book answer the first one's window.

Deposits run *before* the chest sweep, same as the wood storage — specific
consumers get first refusal.

### Bulk order deeds

Deeds received from the scribe are dragged into a carried Bulk Order Book. **No
per-character editing is needed** — the book is found automatically:

```python
BOD_BOOK_BY_CHARACTER = {}   # optional: {"Hattori Hanzo": 0x413F54D6}
BOD_BOOK_SERIAL = 0          # optional: a specific book
BOD_BOOK_ID = 0x2259         # otherwise: first book of this graphic in the pack
```

Resolution is per-character map → explicit serial → graphic in the pack. The last
one is the default, so all three characters run the same file unedited. The
startup log says which book was found and how, plus its current deed count.

**A bulk order deed and a taming order share ItemID `0x2258`.** Two things keep
them apart:

1. `HOUSE_DEPOSITS` runs first, so `Refill from stock` has already taken the
   taming and resource orders out of the pack.
2. `BOD_EXCLUDE_TEXT` skips anything whose tooltip marks it as one of those.

The book itself also refuses taming and resource orders, so (2) is only there to
avoid pointless drag attempts — an empty list is safe, just noisier in the log.

Filing runs after the vendor round as well as at drop-off, since that's when
deeds are handed over. Every deed moved is logged by name, and the book's
`Deeds In Book: N` count is read before and after so a silent rejection shows up.

### Storage and drop-off

`RESTOCK_KEYS` lists containers that swallow harvested resources. Each is
single-clicked and answered with `Refill from stock`.

```python
{
    "label": "Wood Storage",
    "serial": 0x4290200A,          # tried first
    "id": 0x1BD9, "hue": 0x0058,   # fallback if the serial is gone
    "where": "world", "range": 12, # on the ground, not in the pack
}
```

**`where` matters.** The Wood Storage is *locked down on the ground at the
house* — the Item Inspector shows `Container: None`, `Root Container: None`,
`Ground: Yes`. The original searched `Player.Backpack.Serial` for it, so it could
never be found. `"world"` searches the ground within `range` tiles; `"pack"`
searches the backpack.

The wood storage is configured by four settings at the very top of the file, so
you can move it without touching `RESTOCK_KEYS`:

```python
WOOD_STORAGE_WHERE  = "world"      # "world" = locked down at the house
                                   # "pack"  = carried, empties on the spot
WOOD_STORAGE_SERIAL = 0x4290200A
WOOD_STORAGE_ID     = 0x1BD9
WOOD_STORAGE_HUE    = 0x0058
```

**A carried key never triggers a trip home.** When the pack fills, the script
first tries only storage it can find *on the player*, decided by where the item
actually is — not by `WOOD_STORAGE_WHERE`. If the key is in your pocket it
empties at the tree and the route carries straight on; the drop-off run only
happens when nothing carried can take the load.

Order in `dropoff()` is **storage first, then the chest.** `PURGE_ID` includes
logs and boards as a sweep, so running the chest first would empty the wood into
it before the Wood Storage ever saw it.

> This reverses the original mining order, where the chest ran before the keys.
> Ingots now get offered to the keys first. If that's wrong for mining, swap the
> two calls back in `dropoff()`.

### Lumberjacking

Needs an axe or hatchet in hand or pack; it equips one automatically.
`AXE_WORDS` / `AXE_EXCLUDE` control matching — `war axe` is excluded, `large
battle axe` is not.

Messages are from ServUO `Lumberjacking.cs`, plus the shard's own `You chop`
success line the original relied on:

| Message | Cliloc | Handling |
|---|---|---|
| `You chop` | shard | keep chopping |
| `You hack at the tree for a while` | 500495 | failed swing, keep chopping |
| `There's not enough wood here to harvest` | 500493 | next rune |
| `You can't use an axe on that` | 500489 | next rune |
| `You can't place any wood into your backpack` | 500497 | drop off |
| `You broke your axe` | 500499 | find another |

The server's lumberjacking `MaxRange` is **2 tiles**, so each rune has to land
within 2 tiles of a tree.

Mining's own detection is deliberately left exactly as the working original — the
verified ServUO strings are listed in a comment for future tuning, but nothing
that currently works was rewritten.

### Razor Enhanced signature changes that broke the original

Two API signatures changed underneath the script, which is why it stopped
working without being edited. Both are now called through shims that try the
current form and fall back to the old one:

| Was | Now |
|---|---|
| `Player.ChatSay(msg)` | `Player.ChatSay(colour, msg)` |
| `Gumps.GetLineList(gumpId)` | `Gumps.GetLineList(gumpId, dataOnly)` |

`Player.ChatSay` is what sends `[ar` to open the runebook, and
`Gumps.GetLineList` is what reads the folder and destination names out of it —
so between them they account for travel failing entirely.

### The Greyskull call-out

Global chat reaches the journal like this:

```
System: <Public> Fred Kruger: By The Power Of Greyskull!
```

Note that `entry.Name` is **`System`** — the actual speaker is buried in the
text. The script parses the channel and caller out of the line itself, so caller
filtering works on `Fred Kruger` rather than on `System`.

| Setting | Default | Effect |
|---|---|---|
| `GREYSKULL_PHRASES` | `["by the power of greyskull"]` | Matched **case-insensitively** as substrings. |
| `GREYSKULL_ALLOWED_CALLERS` | `[]` | **Empty = anyone can call it.** Add names only to restrict. |
| `GREYSKULL_REQUIRE_CHANNEL` | `""` | Empty = any channel. Set to `"Public"` to accept only `<Public>`. |
| `GREYSKULL_IGNORE_SELF` | `False` | Off, so calling it out yourself still works. |
| `GREYSKULL_HOLD_MS` | `20000` | How long to hold at the circle. |
| `GREYSKULL_DURING_FIND` | `False` | **Declined while a find is running** — and declined, not queued. |
| `GREYSKULL_BUSY_SAY` | `""` | What to say when declining. Sent exactly as typed, so the channel prefix goes in the string: MrGatherer answers `[c Sorry this is currently disabled as we are competing in the tournament`. Empty on the other copies — one character answers for the house. |
| `GREYSKULL_BUSY_SAY_MS` | `60000` | Shortest gap between two refusals, so a chanted call-out cannot spam the channel. |

Two bugs were fixed here:

**Case-sensitive matching.** The old code did an exact `Journal.Search` for
`"By The Power Of Greyskull!"`. Since that phrase is typed by hand, any variation
in capitalisation missed silently. Matching is now case-insensitive.

**Long waits swallowed the chant.** `checkGreyskull()` was only called from three
places, none of which run during meditation — and `ensure_mana()` can block for
90 seconds. Detection is now split from the response: `poll_greyskull()` only
raises a flag and is safe to call anywhere, including from inside travel waits,
while `checkGreyskull()` acts on the flag at the top of the main loop. Every long
pause now uses `interruptible_pause()`, which keeps listening. With a chant
pending, meditation also stops at the travel floor instead of topping up to full.

Detection uses a journal **timestamp cursor** rather than `Search` + `Clear`, so
one chant fires exactly once, chants said before the script started are ignored,
and the mining and meditation journal checks are left undisturbed.

If it still doesn't trigger, run `diag_journal.py`
and say it — that prints every journal line with its Type, speaker and text, and
says whether it would have matched.

### Mana management

Nothing travels on an empty pool. `ensure_mana()` runs before every recall and
retries a travel that bounced off "Insufficient mana".

| Setting | Default | Effect |
|---|---|---|
| `MIN_MANA_TO_TRAVEL` | `20` | Floor before any recall. Recall costs 11 on stock RunUO; the rest is headroom for a failed cast. |
| `MANA_TARGET` | `0` | Meditate up to this. `0` means to full. |
| `MEDITATION_TIMEOUT` | `90000` | Total ms to spend recovering before giving up. |
| `DISARM_FOR_MEDITATION` | `True` | Stow held items — meditation refuses to start with full hands. |

Two things stop meditation outright, both detected and handled:

- **`Your hands must be free to cast spells or meditate.`** — the script stows
  whatever is held and retries.
- **`Regenative forces cannot penetrate your armor!`** — metal armour blocks
  meditation completely. There is no way around it in script; it falls back to
  standing still for passive regeneration and says so once. If you mine in metal,
  swap to leather or expect slow recovery.

### Vendors — the `VENDORS` table

**This is the first thing in the script**, above every other setting, because it
is the config most likely to need editing. Every NPC the script talks to is
listed there and nothing else needs changing to add, remove or rename one.

```python
{
    "enabled": True,
    "label":   "Inscription Orders",
    "folder":  ['Inscription'],                       # runebook folder path
    "point":   'Inscription',                         # rune name
    "names":   ["Sahale the scribe", "Sahale", "scribe"],   # NPC, substring
    "context": ["Bulk Order Info", "Bulk Order", "Talk"],   # tried in order
    "gump":    (0x9bade6ea, 1),                       # optional follow-up
}
```

Each entry is self-contained — folder and rune name are inline, so there are no
separate constants elsewhere to keep in sync.

| Field | Notes |
|---|---|
| `enabled` | `False` skips a stop without deleting it. |
| `folder` | Folder path, e.g. `['RO']` or `['Work', 'RO']` when nested. |
| `point` | Rune name, matched case-insensitively as a substring. |
| `names` | Matched case-insensitively as **substrings** against the NPC's name *and* its tooltip. List several; first match wins. **This is the field that usually needs fixing.** |
| `context` | Menu entries tried in order until one is accepted. Prefer the exact label. |
| `gump` | `(gumpid, buttonid)` to answer afterwards, or `None`. |

### Context entries

Confirmed from `diag_vendors.py`:

| NPC | Menu | Entry used |
|---|---|---|
| Sherri | Open Paperdoll, Stable Pet, **Talk**, Buy, Sell, Train Animal Lore, Train Animal Taming, Train Veterinary | `Talk` |
| Edie | Open Paperdoll, **Bulk Order Info**, Bribe, Claim Rewards, Buy, Sell, Train Evaluating Intelligence, Train Inscription | `Bulk Order Info` |

Note what sits alongside them: **Buy, Sell, Bribe, Open Bankbox** and
**Train &lt;skill&gt;** — all of which cost gold. Selection therefore runs in two
passes:

1. An **exact** label match, always honoured. If you configured it verbatim, you
   meant it.
2. Otherwise a substring match, which refuses anything hitting `CONTEXT_NEVER`
   (`buy`, `sell`, `bribe`, `open bankbox`, `train `).

So a sloppy `context` value of `"Taming"` will **not** buy Train Animal Taming,
while configuring `"Train Animal Taming"` exactly still works if that is what you
want.

What gets sent to `Misc.ContextReply` is the real label read from the menu, not
your search string — so `"Bulk Order Info"` still works if the live entry reads
slightly differently.

### Bulk order gumps

`gump` accepts a **list** of `(gumpid, buttonid)` pairs, tried in order, because
large and small bulk orders may not use the same gump id:

```python
"gump": [(0x9bade6ea, 1)],
```

Two things address bulk orders intermittently not being accepted:

- **Stale gumps are closed first.** `Gumps.WaitForGump` returns `True` for a gump
  that is *already open* — the same trap as `Target.WaitForTarget`. A window left
  over from the previous vendor made the script answer the wrong one, which looks
  random from the outside.
- **The whole interaction retries** `VENDOR_RETRIES` times.

If the expected gump still doesn't appear, the log names the id that opened
instead:

```
[Harvest] Inscription Orders: expected gump 0x9BADE6EA but 0xXXXXXXXX opened
          instead. Add (0xXXXXXXXX, <button>) to this vendor's "gump" list.
```

Add that pair to the list. If the button number is also unknown, the Enhanced
Gump Inspector's response log shows it when you click Accept by hand.

**A vendor's title is usually in its tooltip, not its name.** Confirmed with the
Enhanced Mobile Inspector:

| NPC | `Name` | Properties |
|---|---|---|
| Resource Gatherer | `Davin the Resource Gatherer` | *(empty)* |
| Animal Trainer | `Sherri` | `Animal Trainer`, `Quest Giver` |
| Scribe | `Edie` | `Scribe` |

Matching only the name could never find Sherri or Edie. `find_vendors` now checks
the name first (cheap) and falls back to the tooltip, so **match on the title**
rather than a given name the shard may change — `Sahale the scribe` is already
gone, replaced by `Edie`.

`Mobiles.Filter().Name` is also an **exact** match, which is why the original
loop silently did nothing the moment an NPC was renamed.

When a lookup fails, the log now lists every NPC standing there with its tooltip,
so the real title is visible without running a separate diagnostic.

**Startup validation.** The table is printed and checked when the script starts.
An entry missing its NPC names, rune name, or context entries is called out and
skipped rather than failing silently mid-round:

```
[Mine] Vendor round:
[Mine]   Resource Orders        RO -> RO   NPC: Resource Gatherer, Resource
[Mine]   Taming Deeds           SKIPPED - no NPC names
[Mine]       Fill it in at the top of this script, or set "enabled": False.
```

Run `diag_vendors.py` beside an NPC to get its
real name and context entries verbatim.

### Runebook pages

Confirmed by gump inspection — full protocol in
[`docs/account-runebook-gump.md`](docs/account-runebook-gump.md):

| Button | Action |
|---|---|
| `504` | Page forward |
| `503` | Page back |
| `5` | Back to root |

Paging is **server-side**: each click returns a fresh gump carrying only that
page's nine entries, so pages must genuinely be walked. The `Page X/Y` footer
gives an exact page count, so walking is bounded rather than guessed.

This was the actual bug. Folder lookup and the mining route both only ever saw
page 1 — so `Arcane` (page 2 of the root) was unreachable, and a 3-page mining
folder ran the same 9 runes forever instead of all 12.

Two details the parser depends on:

- **A rune is followed by a coordinate line, a folder is not.** That's how they
  are told apart, rather than by guessing at button ids.
- **Entries are found by their `N. Name` text**, then paired with the page's
  entry buttons in display order. The inspector shows text but not button ids, so
  it's unknown whether page 2 restarts at button `10` or continues at `19` —
  pairing by display order is correct either way, and the tests assert both.

If the runebook changes, re-run `diag_ar_gump.py`.
Its click-probe stays off by default — blind-clicking runebook buttons can recall
you or spend a charge. Both diagnostics write a full dump to `%TEMP%` and print
the path.

## `RuneCraftAndStore.py`

A modified version of [Omniwrath's Omni
Runecrafting](https://github.com/Omniwrath/beyond-sosaria-runecrafting),
designed to do one thing: **make runes and store them**. It never applies a
rune to anything.

Upstream crafts rune-crafting runes *and* applies them to your equipment up
to a target value per stat. This fork keeps the first half. You pick a slot,
fill in the properties and the values you want on that kind of item, and it
runs upstream's own simulation to work out how many runes that gear would
consume — then crafts them, puts them in the `Runecrafting Storage` key,
and stops.

### How many items — you type it, on the slot picker

The batch is sized for a **number of pieces you set**, each starting with
none of the properties you asked for. Type it in the box under the slot
picker's grid:

```
Stocking for [ 200 ] of every piece above
```

**One number, every piece.** It is not per slot — the same figure sizes
Head, Weapon, Cloak and the rest, and each cell's own `x200` label reads it
too, so the screen cannot disagree with itself. It is **remembered between
runs**, in `RuneCraftAndStore/Setup.txt` beside the script, and saved the
moment you press anything — a cell, Settings or Close — so 200 one
day and 50 the next costs two keystrokes instead of a file edit.

A fresh copy starts at 50 (`ASSUMED_ITEM_COUNT`). The box takes 1 to
`STOCK_ITEM_COUNT_MAX` (1000) and **refuses anything else out loud** rather
than rounding it into range, because the whole bill is linear in this number
and a silently-honoured typo is the expensive way to find that out.

Nothing searches your backpack. That is deliberate and it is the point of the
script: you are stocking runes for gear you have not got yet, and sizing the
batch off whatever happens to be in your pack would craft nothing on the one
occasion it is most wanted — an empty pack. So the count on the preview
screen is the count you asked for, whatever you own.

The cost is exactly linear in it. Measured against the script's own
simulation (target 100, a 3—9 gain property): 14.8 runes per item at
every pool size from 1 to 100. So this is a batch-size dial, not a tuning
parameter — 200 makes four times what 50 does, for four times the stone.

### The key's own stock is ignored — four sets means four batches

`IGNORE_STORED_RUNES`, on by default. Asked for 2026-11-12: *"i want it to
always assume we have no runes stored and to craft the full amount for the
designated number of items, i sometimes have to make 4 of the same thing."*

Everything this script crafts goes **into** that key, so the key is holding
the *last* run's runes when the next one starts. Subtracting them is right in
the apply fork, where they are about to be spent; here it meant the second
batch of the same gear crafted nothing and called that success.

It changes exactly two places, and finding only one of them would have been
worse than finding neither:

- `prepare_and_store_one_stat()` subtracts only what is in the **pack**, so
  the craft size is the full amount the simulation asked for.
- `stored_rune_count()` reads the row as 0. That is the single chokepoint
  every estimate, preview, odds table and working-set size reaches the key
  through, so the cost on the screen is the cost of the batch it is about to
  make.

**Nothing is withdrawn either way.** This fork never pulls finished runes out
of the key — it is putting them in. The count is read, never moved.

Runes already loose in your **pack** still count and are still used first,
and the journal still reports what the key holds, so you can see what is
being ignored:

```
You already hold 7 in the pack and 1240 in the key -- the key's stock is
IGNORED, so the full batch is being crafted (IGNORE_STORED_RUNES).
```

Set it to `False` for the old behaviour: pack and key both subtracted. Both
paths are under test, the old one deliberately — pinning the behaviour that
was complained about is what proves the setting is the difference.

### What it deliberately does not do

- **It never applies a rune**, so no item of yours is ever at risk. This is
  the one promise worth proving, and `tests/test_runecraftandstore.py` proves
  it by reachability rather than by testing a happy path: there is no call
  path from the mode picker to the apply flow.
- **It never spends a Perk Deed** and never checks whether the break-chance
  buff is up. That perk reduces the chance of breaking an *item* while
  applying a rune; nothing is applied here. It does not travel to a perk
  chest either. The one perk it still reads is Infinite Backpack Weight,
  which tells the crafter whether it has to keep the run inside your weight
  limit.
- **The updater is off.** Upstream's signed self-update would replace this
  file with upstream's, losing the fork.

The preview still talks about breaks and odds, because that is where the
number comes from: "how many runes does this gear need" is exactly "how many
applications, including the ones lost to breakage". Those odds describe the
future apply run you are stocking for, not anything this script does.

### Setup

Identical to upstream's: 300 Inscription, a `Reagent Keys` and a
`Runecrafting Storage` key in your pack, and two runes in one Account
Runebook folder named exactly `Home` and `Scribe` (`Scribe` beside an NPC who
sells Rune Chisels). The perk-chest row of the setup screen is not used here.
Settings live in a `RuneCraftAndStore/` folder beside the script.

### Credit, and the licence

The crafting, the simulation, the gump handling and the storage-key
mechanics are Omniwrath's — roughly 11,000 lines of this file are their
work. What is this fork's is the make-and-store behaviour, the assumed gear,
the Master Key support and the gump-press guard. **Report faults here, not
upstream.**

Omni Runecrafting is GNU GPL v3, so this modified version is too: share it
and change it freely, but a changed version you hand out must stay GPL v3 and
go out with its source. The notice and the modification statement are in the
file's own header; this repository does not carry a copy of the licence text,
which is a deliberate choice and not a complete GPL section 4/5 conveyance.
Upstream's copy is at
[LICENSE](https://github.com/Omniwrath/beyond-sosaria-runecrafting/blob/main/LICENSE).
Nothing else in this repository is GPL — the other scripts are separate
works that happen to share a folder.

## `InventoryDisplay.py`

Target a container — a chest, a bag or a corpse — and it counts what is inside
and shows it in a gump you can page through. It walks the container and every
bag inside it to the depth in `MAX_DEPTH`, so a chest of bags is one listing
rather than a hunt.

**Reading was all it did before 2026-11-25, and all it does until you press one
of the buttons below.** Counting never moves anything.

### Two modes, and the button on the sort line swaps them

| Mode | What a row is |
|---|---|
| `inventory` | One line per *kind* of thing, stacks folded and totalled. What a storage chest wants: `60,000 iron ingots`, not 60,000 lines. The mode it has always had. |
| `treasure` | Every weapon, armour, clothing and jewellery piece gets a **line of its own**, so each can be hovered, read and taken by itself. |

Treasure mode exists because **two kryss of the same graphic are not the same
item** — one may be a relic, and a folded line can only ever show one of them.
Everything else still folds in both modes, or a treasure chest would open as
three hundred lines of scroll. `START_MODE` is where a run begins, and
`CORPSE_MODE` (`treasure`) is what stepping to a corpse switches to, because a
corpse drops individual pieces of kit and folding two of them loses one.

### One line per item, with the full total

A stack holds at most 60,000 on this shard, so anything you own a lot of is
spread across several stacks. Those are added together, which is why a line can
read 184,000 when no single stack can. The stack count is shown beside the
total, so the split stays visible rather than being hidden by the sum.

### "The same thing" means graphic plus hue, never the name

Hue is what separates iron from valorite ingots: they share a graphic, and
their names differ only by a word the server does not always send. Grouping by
name would also split `iron ingot` from `iron ingots`, which is one thing said
twice.

The name on the row is read from the **tooltip**, not `Item.Name`, which is
blank for a great many items. Any leading count is stripped, so
`60000 iron ingots` becomes `iron ingots`.

### Naming the material

A stack of ingots is called `<amount> ingots` and a stack of boards
`<amount> board`. Neither names the metal or the wood, so without help five
rows all read "ingots" and only the icon told them apart. Three things are
tried, in order:

1. **The tooltip's own material line.** A Mythril ingot stack carries
   `Mythril` on tooltip line 3 — confirmed by Item Inspector on 2026-08-18 in
   `resource_order_runner.py`. Plain iron has no such line at all, which is
   how the default renders.
2. **A hue table, per graphic.** Boards name their wood nowhere but the hue,
   and dragon scales do not even do that much. Both tables are lifted from
   `resource_order_runner.py`, where they were confirmed against this shard's
   own order book.
3. **The hue itself, as a suffix.** A material the script does not know still
   gets a line you can tell from its neighbours, instead of a second row that
   reads identically to the first.

### The Keep column, and what it is for

Each row names the grade read off its tooltip — `Blessed`, the relic tiers, the
epics, the artifacts and the magic-item ladder — and with `COLOUR_BY_GRADE` the
whole row takes that band's colour. In a chest of mostly trash that colour is
the only thing you need to look at. The bands live in `GRADE_BANDS`, and
`VALUE_PRIZES` catches the pieces that carry no grade word at all and have to be
recognised by a property's **value** instead.

**Hover a row's name** and the item's own tooltip appears — every property line
the server sent, which is where the grade was read from in the first place. It
costs no extra reading, because the tooltip was already fetched to name the row.
`TOOLTIP_ON_HOVER` turns it off.

### Taking things out

**Nothing moves until you give it somewhere to put things.** Press "Set bag"
and target a bag — usually one in your own backpack — and the title bar then
reads `-> <your bag>`. Until it does, every button that would move something
says so and does nothing. That is a one-time setup: the bag is remembered per
character and picked up again next run, and a remembered serial is re-checked
as a container before it is used, because the server reuses serials.
`REMEMBER_BAG` turns the memory off and `BAG_FILE` is where it lives.

| Button | What it takes |
|---|---|
| **Take** (on a row) | That row — every stack of it. |
| **Gold + supplies** | One press for everything worth keeping that is not gear: the gold, the gems, the reagents and the scrolls. |
| **All but scrolls** | The one-press treasure button: the gold, then everything that is *not* a spell scroll. |
| **Take all** | Every row, scrolls included. `MAX_PULL` caps one press. |
| **Recount** | Re-reads the container. The list is a snapshot, so press it after looting elsewhere. |

**The gold is claimed first, by double-click,** which is how gold is claimed on
this shard; it is never dragged. Claiming weighs nothing, so it happens while
the pack is still empty enough to take it — a pack stopped at its weight limit
stops every drag below it, so the order here is load-bearing rather than
cosmetic. Gold is also too heavy for a bag, so a press that *dragged* it moved
nothing and left the piles in the chest.

Names are matched **whole**, which is the difference between a thing and a thing
made of it: `GEM_NAMES` takes `fire ruby` and leaves `ruby ring`;
`REAGENT_NAMES` takes `mandrake root` and leaves `mandrake root box`. A spell
scroll is told by its **graphic** (`SCROLL_ID_RANGES`), not its name, because on
this shard it is called after its spell and nothing else — `Gate Travel`,
`Telekinesis` — so there is no "scroll" in the name to find.

Every press says **what it left**, with the graphic beside each name, so a wrong
call can be read off the journal and pasted into the config. Each stops short of
your weight limit and recounts afterwards.

### Binning

Press "Set trash" and target a container — remembered per character beside the
loot bag — and **Trash gear** sends the leftover armour, clothing, weapons and
shields into it. Gear is told by its tooltip (`GEAR_MARKERS`: a durability line,
a strength requirement, the weapon and shield markers, measured on real items
rather than guessed).

**A keeper is never binned.** Anything carrying a grade in the Keep column is
skipped and named, whatever else it is — which is what that column is for.

**Final trash run** is the last press: everything still in the container goes,
whatever it is, because by the time you press it what is left is what you have
decided not to keep. `TRASH_ALL_MAX` caps one press at 300 and
`TRASH_ALL_SKIP_GOLD` leaves the gold alone, since gold is claimed rather than
dragged here. Because it is the one press that cannot be undone, it **arms**
when it would destroy something graded: the first press names what is about to
go and the second does it.

## `Imbuer.py`

**You imbue the first item by hand.** That is where the property and its
intensity get chosen, and this script never chooses either. Leave the imbuing
menu open, and then for every item in the source bag it presses the menu's
button, targets the item, reads the journal for the answer, and either moves
the item to the done bag or tries the same item again.

### The done bag is the progress record

This is the whole reason it exists. An imbued item does not announce itself in
any way the script can read back later — the property is just another tooltip
line, and a ring that had Hit Chance Increase before you started looks exactly
like one that has just been given it.

So "done" is a **place, not a flag.** An item in the done bag is finished; an
item still in the source bag is not. Stop the script halfway and run it again
and it resumes exactly where it was, because the bags still say so. Drop the
one you imbued by hand into the done bag and it is never touched.

### It stops rather than guesses

Every attempt costs ingredients whether it succeeds or fails, and that one
fact decides the shape of the script.

- **An answer it does not recognise stops the run.** Out of residue, out of
  essence, a menu that did not open, a message this shard words differently —
  from inside the script these all look identical, and all of them mean the
  next attempt is wasted too. It says which item and how far it got.
- `MAX_ATTEMPTS_PER_ITEM` caps one item and `MAX_ATTEMPTS_PER_RUN` caps the
  run. Hitting either stops rather than moving on: an item that has failed
  twenty times running is not unlucky.
- `PLAN_ONLY` lists what it would work on and spends nothing. Run that first
  on a bag you have not used before.

### Why it is not the recorded macro

The macro this replaces was two items long, and three things in it do not
survive being repeated:

- **The serials are one ring each.** The number in a recording is that ring
  and no other; the next bag of rings has none of those numbers in it. Only
  the *containers* are stable, which is why the two bags are the only serials
  configured and every item is found by looking in a bag.
- **It never reads the answer,** so replaying it imbues each item once and
  walks away from the ones that failed — which is the entire job.
- **No pause anywhere.** A recorder replays instantly; the server does not
  answer instantly, and a drag has roughly a 900ms limit.

### Setup

Run once with `SETUP_MODE = True`. It spends nothing and imbues nothing, and
prints every gump id open right now (so `IMBUE_GUMP` can be confirmed), what
is in the bag you target, and a paste-ready CONFIG block. Confirm
`IMBUE_BUTTON` against your own recording — it is the button *your* hand press
used. Check `SUCCESS_TEXTS` and `FAIL_TEXTS` against your journal; they are
matched as lowercase substrings of a whole line, and if the shard words either
differently the run stops on the first item rather than guessing.

> **This script has never been run in game.** Its first run belongs at
> `SETUP_MODE = True` to confirm `IMBUE_GUMP`, and the `FAIL_TEXTS` /
> `STOP_TEXTS` wording has not been read off a live client.

## `NetFarmer.py`

Throws a volley of special fishing nets, burns whatever surfaces, and repeats
until the pack is empty. It is the AFK fisher's shape with the pole taken out:
nothing is fished, nothing is looted, nothing walks.

`NETS_PER_VOLLEY` (10) nets go out before it waits for something to come up,
then it drops Wildfire on what the nets raised — sea serpents, krakens,
whatever else — and throws the next volley.

### How a net is aimed

`NET_AIM_MODE` picks between two ways:

| Mode | What it does |
|---|---|
| `"around"` (default) | In front of you **and behind** you, by coordinate. Twice the water for the same standing spot, which is why it is the default. |
| `"ahead"` | Straight out along your facing only, with `TargetExecuteRelative` — the exact call the AFK fisher has always used. The fallback if coordinate aim misbehaves. |

`NET_OFFSETS` is `[2, 3, 4, 5, 6, 7]`, the distances from you. Under `"around"`
those six are used in front and then behind, so **six distances give twelve
tiles** — which is where a volley of ten fits with two spare for refusals.
Under `"ahead"` they are forward only, and there must be at least
`NETS_PER_VOLLEY` of them or the volley comes up short.

### A refused tile costs a double-click, not a net

This is not guesswork: a net thrown at a spot the server will not accept is
**not consumed** — it stays in your pack — and that refusal is the signal the
script steers by. A refused tile is written off for the rest of the volley and
the next offset is tried. A net refused at *every* offset means there is
nowhere valid around you, and the run stops rather than clicking the same net
forever.

### What it will not do

It does not move your character, open a corpse, loot, recall, or go to a bank.
If what comes up is more than you can handle it ends the run at
`STOP_AT_HEALTH_PCT` rather than running away, **because it cannot run.**

Nets are found by graphic and name, never by serial: each net is its own item
and is consumed as it is thrown, so a serial would be stale after the first
throw. There is nothing in the file to fill in. `SETUP_MODE = True` throws
nothing and prints every item in your pack that could be a net, with graphic,
hue and name, plus a paste-ready `NET_NAME_WORDS` line.

Wildfire is **Spellweaving** on this shard and is **centred on you** — the
spell asks for a target and the answer is your own character, not the monster.
You need the skill, the mana and an arcane focus. To fight some other way,
change `FIGHT_SPELL` and `FIGHT_SCHOOL` together.

It stops by itself when the nets run out (the point of the script), your health
falls below `STOP_AT_HEALTH_PCT`, you die, or a net will not throw at any
offset. It does **not** call `Journal.Clear()` — your journal is left alone.

## `combine_ro_books.py`

Empties several resource order books into one, unattended. One source book is
emptied completely before the next is touched:

```
Pull Books 1  ->  Deposit Book  ->  Pull Books 1  ->  ...   (per book)
Pull Books 2  ->  Deposit Book  ->  Pull Books 2  ->  ...
```

### One deed per press, and the loop is the mechanism

Resource orders do not stack, so the book hands over exactly one deed per row
press. The loop is not a slow version of a bulk operation — it is the only
operation there is. A 450-deed trip is 450 presses, about seven or eight
minutes, then a recall each way. A book with a few thousand orders in it is an
evening.

### `takes N` is the number that matters

`takes N` is the smallest of `PULL_BATCH`, the free slots in your pack, and
what your carry weight allows. A deed is a stone each, so weight usually runs
out before slots do, and the line says which. Nothing about how much to carry
is configured — it is worked out live from your own backpack and carry weight.

### It validates before it travels

The run checks every serial and rune name **before it recalls anywhere**, and
if a rune name does not match it lists what is really in your runebook folder
and stops. A mistyped rune should not be something you find out an hour in with
a full pack.

There is **no fallback by graphic**, so a wrong serial means that book is
skipped and said so, never guessed at. Rune names are matched exactly first and
as a substring second, so `Pull Books 1` finds the entry the book draws as
`2. Pull Books 1`; capitals do not matter.

### Setup writes itself

Set `SETUP_MODE = True`, stand next to the book you want everything deposited
*into*, and run it. It asks you to click that book first, then each book you
want emptied, reads your backpack's own limits, lists the runes in your
runebook, and prints a finished config block to paste in. You never have to
read a serial out of the inspector by hand. Run setup again at your other stop
if your source books are in more than one place and merge the `PULL_STOPS`
lines by hand — it can only see the books in front of you.

**Stopping it is safe at any point.** Whatever is in your pack is deposited at
the start of the next run, before any book is opened, so nothing is stranded
and no deed is ever thrown away.

## `Resource_Runner_Gumped.py`

**This is the fork that runs.** `resource_order_runner.py` beside it is
deliberately frozen at `2026-11-13.1` — the finished-order sweep and nothing
newer — and is the copy to fall back to if this one misbehaves. Everything new
goes in the gumped file.

What this one has that the frozen copy does not:

- **The status window.** One gump, redrawn in place, carrying the lap, what the
  run is doing, the finished orders taken and still listed, the deed counts and
  what is in the chest.
- **A quiet message area.** Routine lines go to that window's ticker instead of
  down the left of the screen; warnings and errors still print. Say
  `status off` to put them all back without stopping the run.
- **The hand-in reads the pack per deed.** A hand-in puts a reward *and* a
  replacement order in, and a pack at its item limit does not refuse that — it
  **drops the reward on the ground.** When there is no room this empties the
  carried storage, and if that is not enough, recalls to the deposit stops and
  comes back to carry on. See `HANDIN_ROOM_PER_DEED`.

The frozen copy keeps that overflow bug, and that is what being frozen means:
it is what was running, and it is there to go back to, not to live in.

### The circuit

```
Start Fill  ->  RO  ->  Deposit items  ->  Deposit PS  ->  Start Fill
```

repeated until a lap can fill nothing or `MAX_CYCLES` laps have run. All four
runes live in the `RO` folder of the account runebook, and it starts with a
recall, so you can begin anywhere.

0. Bin last lap's reward forges: anything in `TRASH_ITEM_IDS` goes from the
   pack into the trash bag. An **allowlist**, because that bag deletes what it
   holds.
1. Tidy every chest in `CHESTS`, then census them as one pool.
2. Work out a budget per resource. Ingots and gems leave `KEEP_PER_TYPE`
   behind; peerless ingredients carry `"keep": 0` and are spendable to the last
   one, because the obelisks refill them.
3. Filter the order book to each resource's exact name and pick an order that
   fits the budget. Resources are worked round-robin and **each lap resumes
   where the last stopped** — the cap is on withdrawals, so without that
   rotation nothing past position `MAX_ORDERS_PER_RUN` would ever get a turn.
4. Withdraw it, fill it by targeting the stack **where it sits in the chest**
   (nothing is carried), and verify the deed reads as fulfilled.
5. Recall to RO, find the Resource Gatherer, drag the deeds over, then sweep
   the pack for any fulfilled deed that got missed and hand that in too.
   Unfilled deeds are named and left alone.
6. Empty the rewards: the carried Runecrafting Storage, then Deposit items (the
   Armory) and Deposit PS (the Ultimate Power Scroll Book), each single-clicked
   and answered with "Refill From Stock".
7. Back to Start Fill and round again.

### How a resource is identified

**Ingots and gems by `ItemID` + hue, never by name** — an ingot stack is called
`<amount> ingots` and says nothing about the metal. Peerless ingredients are
the other way round: they carry their own name and their graphics are unknown,
so they match by name. `RESOURCES` holds all 79 names the book uses, harvested
from all 540 pages by `diag_order_names.py` and ordered by how many orders each
has.

Confirmed working in game on 2026-07-27. `MAX_ORDERS_PER_RUN` defaults to 5 —
all of them are filled at the chest and carried on a single recall trip.

## The variant copies — which one actually runs

Several scripts sit beside near-identical siblings. These are the forks the
work happened in, not improvements on their neighbours, and the names do not
say which is live. This is that list.

| File | Status |
|---|---|
| [`Scripts/AFK Fisher.py`](Scripts/AFK%20Fisher.py) | **The one that runs.** The deployed copy differs from this one only in its serials — 26 lines, all of them `0x00000000` here. |
| [`Scripts/AFK Fisher (full rewrite).py`](Scripts/AFK%20Fisher%20(full%20rewrite).py) | A rewrite that is *not* deployed. Stores into two keys instead of one and answers context menus **by label** rather than by a hardcoded position. |
| [`Scripts/Resource_Runner_Gumped.py`](Scripts/Resource_Runner_Gumped.py) | **The one that runs** for resource orders — see its section above. |
| [`Scripts/resource_order_runner.py`](Scripts/resource_order_runner.py) | Frozen at `2026-11-13.1` as the fallback. Keeps the hand-in overflow bug on purpose. |
| [`Scripts/resource_order_runner2.py`](Scripts/resource_order_runner2.py), [`3`](Scripts/resource_order_runner3.py) | Two further lines of the same work, 7,310 lines apart from each other. Neither is deployed. |
| [`Scripts/harvest_runner2.py`](Scripts/harvest_runner2.py) | A 3,142-line line of harvest work. |
| [`Scripts/harvest_runner3).py`](Scripts/harvest_runner3%29.py) | **The same file as `harvest_runner2.py` except for one line** — `WOOD_STORAGE_SERIAL`, `0x4247B87B` against `0x4290200A`. A per-character copy, not a newer version; verified by diffing the two rather than inferred from the name. |

`harvest_runner3).py` has an unbalanced paren in its filename. It is kept under
the name it has, because that name is what any note or path referring to it
says — worth renaming, but that is a decision rather than a cleanup.

## Diagnosing a job that fails

Set `DIAGNOSTIC_MODE = True` at the top of
[`Scripts/harvest_runner.py`](Scripts/harvest_runner.py) and run it. It walks
**every rune of every job**, takes one harvest swing at each, and prints exactly
what the server replied — then stops. No rotation, no vendor round, no drop-off.

This debugs the real code path rather than a parallel copy, and writes the whole
trace to `%TEMP%\harvest_diag.txt`.

Per waypoint it reports the axe found, pack and mana, the task's return value,
every journal line verbatim, and — the important one — which message bucket
matched:

```
======== Lumberjacking waypoint 3 of 9 ========
[Harvest] Lumberjacking waypoint 3/9: Lumber (Malas)
[Harvest]    axe: gargish axe (0x402119CB, id 0x48B2)
[Harvest]    pack: 40/125 items, 210/400 stones   mana: 74/100
[Harvest]    task returned: ok
[Harvest]    journal: You chop some logs and put them in your pack.
[Harvest]    matched: SUCCESS
```

If it says `matched: NOTHING`, the shard's wording isn't in any `LUMBER_*` list
and that is the bug — copy the raw line into the right one. It also unloads when
the pack fills so the trace keeps producing real swings rather than a run of
`full`.

Set it back to `False` for normal running.

## Tests

```bash
python tests/test_tame_animals.py
python tests/test_harvest_runner.py
python tests/sim_harvest_runner.py        # -v for every script log line
```

Both run under normal CPython 3 — no client, no Razor. Each loads the real script
with stub Razor globals and calls the actual functions, so the tests cannot drift
from the implementation.

- `test_tame_animals.py` — 43 checks: species matching, the live deed tooltip,
  container ownership, catalogue invariants.
- `test_fill_tame_deeds.py` — 87 tests on the hunt: who gets killed and with
  what, paragons, the `[ar` rune round, walking round a hill for a clear line,
  an animal standing below the land at its own tile or on a house plot, the
  two-tile cordon round a plot, a pathfinder that blocks instead of failing, a
  character that paces two tiles for thirty seconds without going anywhere,
  and a pack answered with one field instead of three fights. And the spoken
  words, which took four rounds: every loop in the file is swept rather than
  named (the named list is how the deaf ones kept surviving), a call left in
  but guarded by a constant `False` fails, the allowlist of deliberately deaf
  short loops is checked in both directions so a rename cannot keep a stale
  exemption, `Journal.Clear()` may happen in exactly one place and must drain
  first — asserted behaviourally too, because the AST checks are satisfied by
  a wrapper nobody calls — and every verdict that writes a creature off says
  which creature and its X,Y,Z.
- `sim_harvest_runner.py` — a **full-loop simulation**, 15 scenarios. Builds a
  fake world (paged runebook, a pack that fills, a wood key, a map with
  mineable ground on it, resources that run out) and runs the real `run_job()`
  end to end for both jobs. Covers: each job working all 9 runes, a mining
  patch with ground all around so the **area sweep** actually has somewhere to
  walk, the wood key carried vs at the house, two jobs rotating over two laps,
  a hostile permanently in range, and the diagnostic mode itself. Where the
  unit tests check functions in isolation, this checks that a job actually
  *finishes its route*.

  It prints **`simulation clean`** when it passes. One check is held open with
  `expect_fail`: `HOSTILE_SKIP_LIMIT`'s "harvest anyway" override is dead,
  because both sweeps re-check `hostiles_near()` inside their own loop, so an
  always-busy area means a job that recalls for ever and harvests nothing. The
  marker cannot rot — if that check starts passing, the run FAILS and tells you
  to delete it.
- `test_harvest_runner.py` — 1772 checks against a fake runebook whose pages are the
  verbatim text captured from the Gump Inspector, plus a fake journal fed the
  real `System: <Public> Fred Kruger: ...` line format. Covers page parsing,
  folder/rune discrimination, cross-page folder lookup, `goNext` visiting all 12
  runes across 3 pages before wrapping, chat-line parsing, case-insensitive
  call-out matching, any-caller-triggers behaviour, single-fire per chant, and
  vendor-table validation.
- `test_resource_order_runner.py` — 1637 checks, run against `Resource_Runner_Gumped.py` (the copy that is run) and pinning `resource_order_runner.py` beside it: every definition the two share must be byte-identical, with an allowlist that has to say why. The rest: hue-keyed stock, the per-metal reserve, row/button pairing including the amt-0 row that opens every page, deed tooltip parsing, the pack budget against the growth each hand-in causes, finished orders outranking new fills — every batch cashed before anything is filled, and a lap that still has a deed in the pack filling nothing at all — the finished-order sweep (one filter press per sweep, a row taken although its Completed cell never arrived, the pack rather than `MAX_ORDERS_PER_RUN` as its ceiling), the rough-stone count (credited as it arrives, banked before anything empties the pack, and never twice for a stack that merged), the status window (nothing drawn outside it at the widest content it can hold, and a window that cannot be drawn turning itself off and giving the messages back), and the hand-in's per-deed pack check with its trip home.
- `test_combine_ro_books.py` — 172 checks on the book combiner. Half that
  script is carried verbatim from `resource_order_runner.py`, so the first
  test diffs every shared definition and fails on drift, with an allowlist
  that has to say why. The rest: books resolved by serial only and never by
  graphic, emptiness read from `Contents` rather than `Displayed`, the row
  base counted from the filter boxes rather than the header names, every
  column control excluded by id, the trip bounded by carry weight as well as
  item slots, one tooltip proof per book instead of 450, a stall giving up
  rather than spinning, and nothing pulled out of a book when the deposit
  book will not take it. Plus the setup mode: the block it prints is
  pasteable, it moves nothing (checked by AST), and the shared copy of the
  script carries no real serial - that last rule is shared with
  `tools/sync_serials.py` rather than written twice.
- `test_afk_fisher.py` — 298 checks on the fisher: the storage key answered by the
  NAME of its menu entry rather than by position, one press or two, cutting the
  big fish that lands on the ground against the marlin that lands in the pack,
  the stale-backpack-snapshot ordering that made cutting look broken, and the
  corpse looting — `[grab` said only when a corpse is really within five tiles,
  the corpse vanishing as the only signal there is, and a corpse that will not
  empty dropped after two tries rather than said at on every cast.
  The barracuda and the black marlin are binned when the catch is stored — matched on the
  NAME, because the black marlin shares its graphic with the blue marlin you
  want cut and the bin deletes what it holds — and every 45 minutes the
  run stops to organize the looted MIBs into the main pack and hand over
  to the opener, waiting for it rather than fishing through it.
- `test_inventory_display.py` — 157 tests. The container count: stacks of
  the same thing folded into one line with a total above `MAX_STACK`, two
  hues of one graphic kept apart (and singular/plural tooltips of one hue
  merged), the stack's own count stripped off the name, bags followed to
  `MAX_DEPTH` with a bag that contains itself still terminating, a bag that
  will not open reported rather than counted as empty, paging that offers
  only the pages there are and covers every row exactly once, a Close
  button that is deliberately not button 0, the material named from the
  tooltip or the hue (with `Blessed` and the other flag words refused as
  metals), and a layout walk that fails if any drawn element lands outside
  the window — which is what the first version's Close label did, or
  BELOW it, which is what the looting row did. Then the looting half:
  nothing moved until a bag is chosen, only a container accepted as
  one, every stack behind a line taken when the line is taken, gold
  double-clicked rather than dragged, a pull stopped before the weight
  limit and at `MAX_PULL`, the bag remembered per character and
  re-checked as a container before it is used, whole-name matching for
  gems and reagents, and scrolls left behind while a scroll CASE is
  not.
- `test_extract_re_api.py` — 9 checks on the API extractor in `tools/`, one per
  C# declaration shape that an earlier version of the parser silently dropped
  (nested class with the brace on the next line, `public static int Hits { get`,
  `= new()` field initialisers, single-line method bodies, instance methods).
- `test_imbuer.py` — 24 tests on the imbuer, and nearly all of them are about
  stopping rather than imbuing: the previous item's success unable to answer
  for this attempt, a skill-gain line read as neither outcome, a stop word
  outranking a failure, an unreadable answer and both caps halting the run
  instead of moving on, a success that will not go in the done bag halting it
  too, the two bags refused when they are one, a closed menu and a menu that
  never asks for a target both stopping before anything is spent, the cursor
  put away on every stop, containers inside the source bag left alone, the
  journal never cleared and only read after a mark, and both safe modes
  proven to spend nothing.
- `test_petcommandcenter2.py` — 146 checks, and the newest of them are about
  a bug that only shows up weeks later: the player dyed their animals, which
  dyed the statues, and all five entries stopped matching at once. So three
  re-dyed statues still deploying, the drift explained once a run with the hue
  the pack actually has, a hue that still matches narrowing rather than widening,
  `HUE_MUST_MATCH` restoring the strict behaviour, and two entries told apart by
  hue alone called out as the trap they are. Then the pet file: a three-pet round
  trip through disk, the file winning over the script's own list, its tool line
  standing in for section 4 with both values logged, one bad line costing that
  line and not the file, a misspelt setting treated as an error rather than
  ignored, a pet called “Mike | Hawk” not corrupting the field separator,
  and an unreadable or unwritable file reported rather than assumed. Then setup
  for somebody who has never seen it: the scan telling pets from ingots, ESC
  taking the whole list, the same item clicked twice refused, the check step
  finding a MISS, and nothing deployed or shrunk at any point. A mutation prover
  (`prove_pcc.py`) breaks the script 39 ways: 38 caught, and the one survivor is
  listed with its reason — a readback that guards the disk, which no test can
  make fail, kept as insurance rather than deleted on the prover's word.
- `test_runecraftandstore.py` — 119 checks on the rune stocker, most of
  them structural: an 11,000-line script that drives gumps cannot be run
  offline, but "can control ever reach the apply flow?" is a question the
  call graph answers exactly, and it is the one question that matters here.
  The exception is `IGNORE_STORED_RUNES`, where what matters is a NUMBER —
  how many runes `craft_n_runes()` is asked for — so that section stubs the
  gump world out and runs the real arithmetic, with the setting on and off.
  So: no path from the mode picker to `run_slot_application()`, the store
  flow reached instead, no Perk Deed spent and no travel to a perk chest, the
  updater still disabled, the three assumed-gear overrides each defined
  *after* the original they shadow (shadowing is the mechanism, so the order
  of definition is the behaviour), and the fifty stand-ins carrying negative
  serials so none can collide with a real item. Three further checks diff
  every shared definition against the local `OmniRuneCraftFork.py` and fail
  on drift; that file is not published, so they announce themselves as
  skipped on a clone rather than passing quietly.
- `test_omni_panning.py` — 47 checks on `Omni_Panning.py`'s Master Key
  unloading, lifted out of the live script the same way (it is not in the
  repo either). The owner had "Store everything in your Master Key (never the
  bank)" turned on and the run went to a bank anyway, then died on a full
  one. The key's context menu was asked for one exact label, `refill from
  stock`, and a menu worded `Fill from backpack` — which this shard also uses
  — missed it, so the unload fell through to the bank. So these checks are
  about the promise rather than the happy path: either wording is answered,
  the menu's real entries are named when neither is, and **a key that is
  present but will not fill no longer reaches a bank at all** — the run stops
  with the reason instead. Harry's checks had their own ungated bank trip;
  they are cashed in the pack with a double-click now, because a check cannot
  go into a key at all — the first attempt put them in the Master Key, which
  would have stored nothing while the log said otherwise. The last few are
  structural: `_unload` is the only
  thing that says "what you panned", it has exactly one caller, and only two
  functions in the file open a bank.
- `test_omnirunecraftfork.py` — 175 checks on the apply-half fork, which is
  not in the repo either, so this suite lifts the functions it tests straight
  out of `E:\uoclients\RazorEnhanced\Scripts\OmniRuneCraftFork.py` with
  `ast` and runs them against stubs. Two halves. The first is the safe-press
  guard: sending a button id to a window that does not have it disconnects the
  client, which happened twice live, so nothing is pressed without reading the
  gump's real layout first — plus the apply progress screen, its redraw
  ceiling and its close in a `finally`.
  The second half (2026-12-04) is the **Spellbook** cell. Spellbooks were
  excluded from crafting outright; they now have one cell of their own, and
  most of these checks are about everything that still refuses them — the
  Weapon cell, every cell that passes no slot to the vote, and a made-up
  weapon-layer slot carrying no `requires`, which is the only shape of slot
  that asks the deeper of the two locks on its own. The rest is the sentinel
  under it: two fall-throughs used to answer "spellbook" for an item the
  script could not read, which was the *safe* answer only while no slot would
  accept one, so an unreadable item now answers `Unknown` and is refused
  everywhere. A failed rune application destroys the target item, which is
  why that is the section with the most checks in it.

## Reference

- **[Harvest & taming handoff](docs/harvest-and-taming-handoff.md)** — current
  state, unmerged live config, confirmed shard facts, open items.
- **[Resource identification checklist](docs/resource-identification-checklist.md)**
  — the 28 resources the order runner can still only find by name, and the
  one Item Inspector capture each needs to match by graphic instead.
- [Account Runebook gump](docs/account-runebook-gump.md) — `[ar` protocol: page
  buttons, page structure, folder vs rune, entry/button pairing.
- [Resource Order Book gump](docs/resource-order-book-gump.md) — both gumps
  mapped button by button, the row-button numbering across pages, the ore
  hue table, and the Razor Enhanced empty-string bug that shifts gump text ids.
- [Tameable animals](docs/tameable-animals.md) — 112 species, body values, min
  taming skill, and the 15 body collisions.
- [API cheatsheet](docs/razor-enhanced-api-cheatsheet.md) — the calls these
  scripts use, with the shard-specific caveats, for `Mobiles`, `Player`,
  `Journal`, `Target`, `Items`, `Misc`, `PathFinding`, `Gumps`, `Spells`,
  `Timer` and `Statics`.
- [Generated API reference](docs/api-reference-generated.md) — the **complete**
  surface: 68 classes, every overload, extracted from the Razor Enhanced C#
  source at tag `v1.0.0.14`. Ground truth when a signature is in doubt.
- [Animal taming messages](docs/animal-taming-messages.md) — cliloc table and
  range rules.
- [Official Razor Enhanced API docs](https://razorenhanced.github.io/doc/api/) —
  built from 1.0.0.11, so it lags the current release, but the API has not moved
  since; good for the prose descriptions. The older
  `razorenhanced.readthedocs.io` is stale enough to be misleading — avoid it.

## Keeping the API reference current

Razor Enhanced has a history of changing signatures between builds, which breaks
scripts with no edits. The reference is regenerated from source rather than
transcribed:

```bash
git clone --depth 1 --filter=blob:none --sparse --branch v1.0.0.14 https://github.com/RazorEnhanced/RazorEnhanced.git RE
```

```bash
git -C RE sparse-checkout set Razor/RazorEnhanced
```

```bash
RE_TAG=v1.0.0.14 python tools/extract_re_api.py RE/Razor/RazorEnhanced docs/api-reference-generated.md
```

The installed build is whatever version folder exists under
`%LOCALAPPDATA%\www.razorenhanced.net\RazorEnhanced.exe_Url_*\` — currently
**1.0.0.12**, whose API is identical to 1.0.0.14.
