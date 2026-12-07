# Resource identification checklist

Every resource `resource_order_runner.py` can only find by the stack's own
**name**. Each needs one Enhanced Item Inspector capture to match by
**graphic** instead.

## Why it matters

A name-only entry is invisible whenever the stack's `Name` has not arrived
from the server. The resource then reports:

```
<resource>: SKIPPED - not in the chest census at all.
```

...with the pile sitting in the chest. Star Sapphire hit this on 2026-10-29
and was fixed with one capture (`ItemID 0x0F0F`), so these 28 are the same
risk, unfixed. Between them they carry **3144 orders**.

## What to send

Inspect **one stack of each, in the chest**, and send the screenshot. Three
fields are what matter:

| Field | Example | Why |
|---|---|---|
| `ItemID` | `0x0F0F` | the graphic - this is the fix |
| `Color` | `0x0000` | decides whether the hue is pinned or `-1` |
| `Name` | `37770 Star Sapphire` | confirms which resource it is |

Batches are fine - send however many at a time suits. If two of these turn
out to share a graphic and differ only by hue, the duplicate-graphic test
catches it and the hues get pinned instead of `-1`.

## Gems (6)

Highest priority. Each gem has its own graphic, exactly like Star
Sapphire did, so all eight are one empty `Name` away from the same
failure.

| Resource | Orders in book | ItemID | Color |
|---|---:|---|---|
| Amber | 167 | | |
| Citrine | 141 | | |
| Diamond | 138 | | |
| Emerald | 137 | | |
| Sapphire | 122 | | |
| Tourmaline | 120 | | |

## Peerless ingredients (15)

These genuinely carry their own names, so by-name works today - but a
graphic is still stricter and free once captured. Several may share a
graphic and differ by hue; `Color` is what settles that.

| Resource | Orders in book | ItemID | Color |
|---|---:|---|---|
| Muculent | 165 | | |
| Taint | 160 | | |
| Dark Medusa Scales | 154 | | |
| Corruption | 152 | | |
| Light Medusa Scales | 148 | | |
| Dread Horn Mane | 142 | | |
| Lard of Paroxysmus | 136 | | |
| Scourge | 135 | | |
| Blight | 132 | | |
| Putrefaction | 126 | | |
| Grizzled Bones | 126 | | |
| Captured Essence | 116 | | |
| Eye of the Travesty | 116 | | |
| Delicate Scales | 17 | | |
| Parasitic Plant | 16 | | |

## Other (5)

Low order counts, but the same failure mode.

| Resource | Orders in book | ItemID | Color |
|---|---:|---|---|
| Bone | 153 | | |
| Sand | 149 | | |
| Fertile Dirt | 144 | | |
| Switch | 19 | | |
| Raw Fish Steak | 13 | | |

## Already complete - nothing needed

- **Boards, scales, granite** - all three hue families are fully listed
  (9, 6 and 9 hues), and no family member is missing a hue.
- **Ingots, leather, and every other graphic entry** - already captured.
- **Star Sapphire** - done 2026-10-29, `0x0F0F` / any hue.
- **Amethyst** `0x0F16`, **Ruby** `0x0F13` - done 2026-10-29, any hue.
- **Turquoise** `0x3193` - a 2026-10-29 capture confirmed the entry that
  was already there; no change needed.

A blank fill-in sheet for the 26 still outstanding is in
[`resource-identification-template.txt`](resource-identification-template.txt).

