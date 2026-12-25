# Container dimensions and their sources

Milwaukee publishes the interior width, depth and height of each container, rounded to 0.1 in. The other dimensions that affect the fit of an insert are the floor bevel, the wall lean, the corner cuts and the separator holders. They come from models published by other designers and from measurements on catalog photos. A separator holder is a pair of fins on a wall with a slot between them, into which a separator slides. Every value, with each source's reading, is in `squeaky_cheese/bins.json` and on the container's page in the web catalog.

## Confidence

| Level | Meaning | Containers |
|---|---|---|
| cross-checked | Independent models of the interior agree within about 2 mm on the main sizes | Low-profile small and large bins |
| photo-measured | Published width, depth and height, with holder positions measured on a catalog photo | 2-, 3- and 4-drawer boxes, deep drawer of the multi-depth box, both sections of the deep organizer, compact tool box |
| estimated | Some sizes are assumed to equal those of a similar container | Full-height bins, shallow drawer of the multi-depth box |
| published | Published width, depth and height only | The remaining organizers, tool boxes and the crate |

## The low-profile small bin

- The walls are 88 mm apart and the rim is 43 mm above the floor.
- A bevel runs around the floor and leaves a flat area 76 mm wide. A block 88 mm wide with square lower edges would rest on the bevel, 10 mm above the floor.
- The corners are cut at 45 degrees, which takes 12 mm from each wall.
- A separator holder stands in the middle of each wall. It is 12 mm wide and 34.3 mm tall. It projects 4 mm, and 7.5 mm at its foot. The photo shows two of the walls, and the other two are assumed to match.
- An insert 34.3 mm tall fits under the closed lid. The maximum height has not been measured.

The projection of the fins is an estimate. The photo suggests 2 to 3 mm, and the HumanCrafted insert has notches 6.3 mm deep.

## Separator holders in the larger containers

| Container | Holders |
|---|---|
| 2- and 3-drawer boxes, multi-depth box | Two on each wall: 69 mm either side of centre at front and back, 54 mm at the sides |
| 4-drawer box | Three at front and back (centre and 103 mm either side), two at the sides (54 mm). They end about 17 mm below the rim |
| Deep organizer | In each of its two sections, three on each long side (centre and 124 mm either side), and a ridge across the floor |
| Compact tool box | Two holders and a tray ledge on each side wall, a toothed holder on each end wall |

The photos of the 3-drawer and multi-depth boxes agree within 1.5 mm. They also supply the positions for the 2-drawer box, whose separators form the same three-by-three grid.

## Drawer walls and floors

- **Slide housings.** The drawer slides are attached through two raised boxes low on each side wall. They stand out 2 to 5 mm, and the models use 5.5 mm plus the wall lean. Their tops are about 30 mm above the floor in the 4-drawer box, 50 mm in the 3-drawer box and 90 mm in the deep drawer of the multi-depth box. The front one ends 85 mm in front of the centre and the rear one 134 mm behind it. The other end of each is hidden in the photos.
- **Floor of the 4-drawer box.** The visible parts of the floor are flat, so its model has no fins.
- **Floor of the other drawers.** The drawer planner lists six fins 3 mm tall. The 3-drawer photo shows a low strip on the floor in line with a separator. The models have the six fins and a strip 24 mm long at each holder.

## The two sections of the deep organizer

A wall moulded in one piece with the body runs from side to side. In the catalog photo it has the colour of the body and joins the side walls without a gap, and the removable separators are black. An insert therefore goes in the front section or the back section. The front section is about 202 mm deep and the back section about 90 mm. Milwaukee publishes only the total of 304.8 mm. The error of both figures is about 4 mm, because the height of the fixed wall is uncertain. A vertical step is visible on the side wall of the front section, 68 mm in front of the centre. Its depth cannot be measured in the photo and it is not in the model.

## Assumptions

The models rest on three assumptions:

- **Hidden walls** are assumed to match the visible ones.
- **The floor fins** in the drawers are from a single source. An insert notched for them also fits a flat floor.
- **The floor ridge** of the deep organizer is visible, but its height of 3 mm is a guess.

## Method for photo measurements

The published width, depth and height of a container fix the camera position for its catalog photo. The position of a holder then follows from where it appears in the picture. The estimated error is about 1 mm for the drawers and the deep organizer. Unknown lens distortion and rounded published sizes add to it, so allow 3 mm. The compact tool box fits less well, and its holders may be off by more than 3 mm.

For the drawers, this method and the parametric drawer planner listed below agree within 2.4 mm on the side holders. They disagree by 26 mm on the front and back holders of the 3-drawer box. The value from the photo is used, because the separators in the photo form three compartments of equal width.

## Wall lean

Published sizes are taken as the size at the rim, and the floor is smaller. The drawer planner gives the drawer walls a lean of 1.5 degrees, and gives an organizer floor that is 10 mm shorter at each end than the published width. In the photo of the deep organizer, the floor starts 8 mm in from the rim. Where the lean is unknown, the model has upright walls and the real floor may be narrower. Print the fit gauge before an insert for these containers.

## Measurements needed

[Measuring a container](measure.md) shows each size on a diagram, with the value the model uses now and how to take the reading. The least certain sizes are these:

1. In the low-profile small bin: how far the holders project, at the top (P) and at the foot (Q), and the height under the closed lid (R).
2. In a drawer: the width at the floor (A), the gap between the holders on the front wall (C), how far the slide housings stand out (G), and whether the floor has strips (H).
3. In the deep organizer: the depth of the front section (J) and of the back section (K), at the floor.

## Sources

- [Milwaukee PACKOUT dimension catalog, summer 2023](https://www.milwaukeetool.com/-/media/PDFs/Sizing-Charts/Summer-2023_PACKOUT-Dimension-Catalog.pdf): interior sizes and the photos.
- [electronsmith/Packout-Bin-STEP-Files](https://github.com/electronsmith/Packout-Bin-STEP-Files): replica of the low-profile bin.
- [pcon/printing](https://github.com/pcon/printing): replica of the low-profile bin.
- [HumanCrafted/xyz-fyi](https://github.com/HumanCrafted/xyz-fyi): inserts made for the low-profile bins.
- [KevinPuklicz/Drawer-Organizer-Parametric-STL](https://github.com/KevinPuklicz/Drawer-Organizer-Parametric-STL): drawer planner with holder positions, floor fins and wall lean.

This project uses dimensions from these sources and contains none of their models or code.
