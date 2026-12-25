# Container dimensions and their sources

Milwaukee publishes interior sizes rounded to 0.1 in, and no drawings of the interiors. The details that decide whether an insert fits (floor bevel, wall lean, corner clips, separator holders) come from other people's models and from measurements on catalog photos. Every value, with each source's reading, is in `squeaky_cheese/bins.json` and on the container's page in the web catalog.

## Confidence

| Level | Meaning | Containers |
|---|---|---|
| cross-checked | Independent models of the interior agree within about 2 mm on the main sizes | Low-profile small and large bins |
| photo-measured | Published size, holder positions measured on a catalog photo | 2-, 3- and 4-drawer boxes, deep drawer of the multi-depth box, deep organizer, compact tool box |
| estimated | Some sizes carried over from a similar container | Full-height bins, shallow drawer of the multi-depth box |
| published | Rounded sizes only | The remaining organizers, tool boxes and the crate |

## The low-profile small bin

This is the bin of about 90 mm for which the first inserts are designed.

- The walls are 88 mm apart and the rim is 43 mm above the floor.
- A bevel runs around the floor and leaves a flat area 76 mm wide. A block 88 mm wide with square lower edges would rest on the bevel, 10 mm above the floor.
- The corners are clipped at 45 degrees, with 12 mm legs.
- A pair of fins that holds a separator stands in the middle of each wall. The pair is 12 mm wide and 34.3 mm tall. It projects 4 mm, and 7.5 mm at its foot. The photo shows two of the walls; the other two are assumed to match.
- An insert 34.3 mm tall is known to close under the lid. The real limit has not been measured.

The projection of the fins is the least certain size: the sources give 2.5 and 6.3 mm.

## Separator holders in the larger containers

| Container | Holders |
|---|---|
| 2- and 3-drawer boxes, multi-depth box | Two pairs on each wall: 69 mm either side of centre at front and back, 53 mm at the sides |
| 4-drawer box | Three pairs at front and back (centre and 103 mm either side), two at the sides (53 mm) |
| Deep organizer | Three pairs on each long wall (centre and 124 mm either side), one on each side wall for the long divider, and a ridge across the floor |
| Compact tool box | Two pairs and a tray ledge on each side wall, a toothed ladder on each end wall |

The 3-drawer photo supplies the positions for the 2-drawer and multi-depth boxes, whose separators form the same three-by-three grid.

Three assumptions remain:

- **Hidden walls** are taken to match the visible ones.
- **Six floor fins** in the drawers, 3 mm tall, come from a single source. An insert notched for them also fits a flat floor.
- **The floor ridge** of the deep organizer is visible, but its height of 3 mm is a guess.

## Method for photo measurements

The published width, depth and height of a container fix the camera position for its catalog photo. The position of a holder then follows from where it appears in the picture. The estimated error is 1 mm for the 4-drawer box and the deep organizer, and 2.6 mm for the 3-drawer box. The compact tool box fits less well, and its holders may be off by more than 3 mm.

For the drawers, this method and the parametric drawer planner listed below agree within 1 mm on the side holders. They disagree by 26 mm on the front and back holders of the 3-drawer box. The value from the photo is used, because the separators in the photo form three equal bays.

## Wall lean

Published sizes are taken as the size at the rim, and the floor is smaller. The drawer planner gives the drawer walls a lean of 1.5 degrees, and gives an organizer floor that is 10 mm shorter at each end than the published width. In the photo of the deep organizer, the floor starts 8 mm in from the rim. For the containers marked "published" whose lean is unknown, the model has upright walls, so the fit gauge matters most there.

## Measurements that would help most

1. In the low-profile small bin: how far the fins project, at the top and at the foot.
2. In the same bin: the height from the floor to the closed lid.
3. In a drawer: the width at the floor, the distance between the holders on the front wall, and whether the floor has fins.

## Sources

- [Milwaukee PACKOUT dimension catalog, summer 2023](https://www.milwaukeetool.com/-/media/PDFs/Sizing-Charts/Summer-2023_PACKOUT-Dimension-Catalog.pdf): interior sizes and the photos.
- [electronsmith/Packout-Bin-STEP-Files](https://github.com/electronsmith/Packout-Bin-STEP-Files): replica of the low-profile bin.
- [pcon/printing](https://github.com/pcon/printing): replica of the low-profile bin.
- [HumanCrafted/xyz-fyi](https://github.com/HumanCrafted/xyz-fyi): inserts made for the low-profile bins.
- [KevinPuklicz/Drawer-Organizer-Parametric-STL](https://github.com/KevinPuklicz/Drawer-Organizer-Parametric-STL): drawer planner with holder positions, floor fins and wall lean.

Only dimensions were taken from these sources. No model or code was copied.
