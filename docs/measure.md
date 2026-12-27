# Measuring a container

The models in this project come from published sizes and photos, so readings from a real container improve them. Each letter below marks one size, and the blue number is the value in the model now. Only the containers you own matter, and a partial list is useful.

Send readings as letters with the name of the container, for example "4-drawer box: A 409, C 88.5". Open an [issue](https://github.com/pedapudi/squeaky-cheese/issues), or give them to the AI agent that works on this project. To correct the walls of one project only, enter them under **Adjust**, **Correct the inside of the container**. The width there is the width just above the bevel at the floor. In a drawer that is A plus 11 mm.

![Calipers used on a gap, on a projection, and clay used for the height under the lid](measure-calipers.svg)

An insert has a gap of 1 mm to the walls and floor strips of a drawer and 3 mm around the holders. Readings to the nearest millimetre are good enough there, so a tape measure will do for most sizes. In a bin the gap to the walls is 0.5 mm, so take the width between its walls with calipers. Press the hook of the tape against the wall, because it slides by its own thickness.

## Measuring without calipers

A printed kit measures every size here except R. It has three sliding sticks and a card. Print it once with a 0.4 mm or 0.6 mm nozzle, flat on the bed and without supports:

```
uv run python -m squeaky_cheese.kit measuring-kit.3mf
```

Each stick is a pair of bars that belong together by length. Lay the two bars side by side with the ridge of one in the groove of the other. Slide them apart until both feet touch, pinch them together, lift the stick out and read it.

![A stick between two holders, set to 88.6 mm](measure-stick.svg)

| Stick | Range | Use it for |
|---|---|---|
| Short | 66 to 102 mm | C in the 4-drawer box, D, K, N, P, Q |
| Middle | 108 to 186 mm | C in the other drawers, J, L, M across |
| Long | 229 to 428 mm | A, B, F across, G across |

- **F, G and M across.** Instead of how far one holder or housing stands out, measure the gap between two that face each other, near their tops. The difference to the size from wall to wall is twice the projection. Report these as "F across", "G across" and "M across".
- **E.** Hold the card flat against the wall and push its slot down over a holder until it stops. Read the scale at the top of the holder.
- **H.** Stand the card on the floor over a strip. The smallest notch that fits over it gives the height. The notches grow by 0.5 mm, and every second one has a number.
- **Check the kit.** Set the short stick to the length of a bank card, which is 85.6 mm. If it reads something else, report that number with the readings. An insert printed in the same plastic shrinks by the same proportion, so a small difference does not spoil its fit.

Hold a stick square to the walls. A tilted stick reads too much, so take the smallest reading of a few.

## Drawers

Take the drawer out or open it fully, and remove the separators.

![Drawer of the 3-drawer box with the sizes A to H](measure-drawer.svg)

The models of the 2-drawer box and of the deep drawer of the multi-depth box have the same layout as the 3-drawer box. The shallow drawers of the multi-depth box are the same as those of the 4-drawer box below.

![Drawer of the 4-drawer box with the sizes A to H](measure-drawer-4.svg)

| | Size | How to take it | What it decides |
|---|---|---|---|
| A | Width of the floor, wall to wall | Tape measure, on the floor | Width of the insert |
| B | Depth of the floor, wall to wall | Tape measure, on the floor | Depth of the insert |
| C | Gap between two holders on the front wall | Small jaws | Position of the notches, and of the seams between parts |
| D | Gap between the two holders on a side wall | Small jaws | The same, on the sides |
| E | Width of a holder | Large jaws | Width of the notches |
| F | How far a holder stands out from the wall | Depth rod, near the top of the holder | Depth of the notches |
| G | How far a slide housing stands out from the side wall | Depth rod, near the top of the housing | Room lost at the sides |
| H | Height of a strip on the floor | Depth rod, from the top of the strip to the floor beside it | Grooves under the insert |

## 1-drawer box

The box without wheels (48-22-8441) has no model yet. Milwaukee gives its drawer as 16.5 × 13 × 10.25 in, rounded. A model needs A and B, and a photo from above for the holders and the other parts that stand out from the walls. Remove the dividers for the photo and lay a sheet of letter or A4 paper flat on the floor, because the paper gives the scale.

The rolling 1-drawer box (48-22-8420) is not supported.

## Deep organizer

![Deep organizer with the sizes J to M](measure-deep-organizer.svg)

| | Size | How to take it | What it decides |
|---|---|---|---|
| J | Front section, from the front wall to the fixed wall | Tape measure, on the floor | Depth of the front insert |
| K | Back section, from the fixed wall to the back wall | Tape measure, on the floor | Depth of the back insert |
| L | Gap between two holders | Small jaws, near the rim | Position of the notches |
| M | How far a holder stands out from the wall | Depth rod, near the rim | Depth of the notches |

## Small bins

![Small bin with the sizes N to R](measure-small-bin.svg)

The bins of the full-height organizer take the same letters. They have no separator holders. The half-width organizers use the same bins as the full-width ones.

| | Size | How to take it | What it decides |
|---|---|---|---|
| N | Wall to wall, beside the holders and above the bevel | Small jaws | Width of the insert |
| P | Gap between opposite holders, near their top | Small jaws | Depth of the notches: half of N minus P |
| Q | Gap between the feet of the same holders, at the floor | Small jaws | Depth of the notches at the floor |
| R | Floor to the closed lid | Soft clay, taller than the bin | Highest point for the insert and the objects. The model stays 1 mm below the reading |

The diagrams are drawn from `squeaky_cheese/bins.json` by `python -m squeaky_cheese.measure`.
