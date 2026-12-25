# Measuring a container

The models in this project come from published sizes and photos, so readings from a real container improve them. Each letter below marks one size, and the blue number is the value in the model now. Only the containers you own matter, and a partial list is useful.

Send readings as letters with the name of the container, for example "4-drawer box: A 409, C 88.5". Open an [issue](https://github.com/pedapudi/squeaky-cheese/issues), or give them to the AI agent that works on this project. To correct the walls of one project only, enter them under **Correct the interior**. The width there is the width at the rim, which is A plus twice the lean.

![Calipers used on a gap, on a projection, and clay used for the height under the lid](measure-calipers.svg)

An insert has a gap of 0.4 mm to the walls and to the holders. Readings taken with calipers should therefore be good to about 0.2 mm. A tape measure is good enough for the sizes too long for calipers, if it is read to the nearest 0.5 mm. Press the hook of the tape against the wall, because it slides by its own thickness.

## Drawers

Take the drawer out or open it fully, and remove the separators.

![Drawer of the 3-drawer box with the sizes A to H](measure-drawer.svg)

The 2-drawer box and the multi-depth box have the same layout as the 3-drawer box. Their models differ from it by a few millimetres in A and B, because their walls have other heights.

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
| H | Low strips on the floor, or none | Large jaws or depth rod for the height, and a photo from above | Recesses under the insert |

## Deep organizer

![Deep organizer with the sizes J to M](measure-deep-organizer.svg)

| | Size | How to take it | What it decides |
|---|---|---|---|
| J | Front section, from the front wall to the fixed wall | Tape measure, on the floor | Depth of the front insert |
| K | Back section, from the fixed wall to the back wall | Tape measure, on the floor | Depth of the back insert |
| L | Gap between two holders | Small jaws, near the rim | Position of the notches |
| M | How far a holder stands out from the wall | Depth rod, near the rim | Depth of the notches |

## Small bin

![Small bin with the sizes N to R](measure-small-bin.svg)

| | Size | How to take it | What it decides |
|---|---|---|---|
| N | Wall to wall, beside the holders and above the bevel | Small jaws | Width of the insert |
| P | Gap between opposite holders, near their top | Small jaws | Depth of the notches: half of N minus P |
| Q | Gap between the feet of the same holders, at the floor | Small jaws | Depth of the notches at the floor |
| R | Floor to the closed lid | Soft clay, taller than the bin | Tallest insert that closes |

The diagrams are drawn from `squeaky_cheese/bins.json` by `python -m squeaky_cheese.measure`.
