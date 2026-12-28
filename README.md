# Squeaky Cheese

Designs 3D-printable inserts for Milwaukee Packout bins and drawers from photos of the objects they will hold. A person can work in the web page, and an AI agent can work through MCP tools. Both edit the same projects, and the page shows an agent's changes within about two seconds.

The [3D catalog](https://pedapudi.github.io/squeaky-cheese/) shows 21 interiors of bins, drawers and boxes, with dimensions and CAD files. To design an insert, run the program on your own computer.

## Run it

```
uv run squeaky-cheese
```

Open http://127.0.0.1:8420. Projects are saved in `./projects`; set `SQUEAKY_CHEESE_DATA` to use another folder. To upload photos from a phone on the same network, add `--host` with the LAN address of this computer. The server has no login, so do that only on a network you trust.

The first trace downloads the SAM 2.1 outline model (about 180 MB, Apache-2.0). Tracing then runs on this computer.

## Make an insert

1. Choose **New insert**, then **Take a photo** or **Type a size**.
   - **Photo.** Lay the objects on a sheet of paper. Photograph them from directly above, at least 60 cm away, with all four corners of the sheet in view. The paper sets the scale, and a green line shows the outline of each object found. Drag a box around an object that was missed. Click with **Add to outline** or **Cut from outline** to correct a line.
   - **Size.** For a box, a cylinder or a hexagon, type the sizes on the drawing.
2. Enter the height of each object in a photo. A photo from above cannot show it, and it corrects the traced size, because tall objects look larger in a photo.
3. The page chooses the smallest container that holds everything, and prefers one with confirmed dimensions. Choose another under **Where it goes**. An insert started from the catalog with **Design an insert** uses that container.
4. Drag a pocket to move it, or its round handle to turn it. The arrow beside a tool shows where you grab it, and can be dragged too. Each line inside a pocket is 5 mm of depth. Each object has a number for how many there are. When all objects are equal, **As many as fit** fills the container, and pictures show how many fit lying flat, on edge or on end.
5. Problems marked red below the plan prevent the download until they are fixed. The other notes are warnings, and the download works with them. Print the **fit gauge** first. It is a low ring with the outside shape of the insert, including the notches for the separator holders. For an insert in several parts, the gauge has the same parts. If it drops in and sits flat, print the insert.

Everything else follows from the objects. **Adjust** shows the values on a drawing and lets you change them: the space between objects, the height, the pocket depth, labels, notches and two tiers.

An insert has a gap of 0.4 mm to the walls of a shallow removable bin, 0.6 mm to those of a full-height one, and 1 mm to the walls and floor strips of a drawer. Around the separator holders the gap is 1.2 mm in a bin and 3 mm in a drawer. In the other containers, which have not been tried with a printed part, it is 2 mm to the walls and 4 mm around the holders. The underside has hollows for the raised domes, pads and nubs on the floor.

If the gauge does not fit, measure the container and enter the sizes under **Adjust**, **Correct the inside of the container**. A tape measure is good enough for a drawer, where the gap is 1 mm. Press its hook against the wall, because it slides by its own thickness. In a removable bin the gap is 0.4 to 0.6 mm, so take the width between the walls with calipers.

### Heights and depths

- **Pocket depth.** An object with a finger slot sits flush with the top. An object without one stands 8 mm out, to pinch it, but at least half of it is in the pocket so that it does not tip over. In a grid of equal objects, every second one stands up to 6 mm higher, with at least a third in the pocket.
- **Pocket shape.** The pocket follows the outline with 0.5 mm of clearance. It leaves out gaps of the outline narrower than 4 mm, such as the one between the jaws of calipers, because a thin tongue of plastic in such a gap would break off. A **Simple** pocket leaves out every gap too narrow for a finger.
- **Finger slot.** The slot crosses the object near its balance point, where a hand can span it. This is at most 60 mm where the object has such a place. A slot that comes closer than 2 mm to another pocket or slot opens into it, so that no thin wall is left between them.
- **Pocket floor.** Each pocket ends at the lowest level that clears the bevel, the separator holders and the raised parts of the bin floor at its place. The hollow over a raised part is as shallow as the part allows, and has a flat ceiling that prints without support. In a grid, the higher objects stand above the raised parts, which then add no height.
- **Insert height.** The insert is as tall as the deepest pocket and the floor below it.
- **Lid.** Each container has one highest point for the insert and the objects: 35 mm above the floor in the shallow bins, 86 mm in the deep bins, and the top edge of the drawer in a drawer. Both bin heights were tried under a closed lid, and layouts stay 0.3 mm below them. The program keeps objects below it where it can. The page warns when something reaches higher.

An object that you add later takes a free place, and the others stay where they are if there is one. **Arrange** lays all objects out again. It spreads them over the space there is, up to 13 mm apart, the thickness of a fingertip. They get at least 8 mm where fingers take hold if they all fit that way. Otherwise the page shows how much room is left. **Space between objects** under **Adjust** sets another minimum. A smaller value holds more objects. Circuit boards 5 mm apart could be taken out of a printed insert, because they lean in their loose pockets and so make room for a finger. An object that cannot lean needs more space.

A single object goes in the middle, or turned to an angle at which it fits. If it fits at no angle, a message names containers that hold it.

**Label strips** keep a strip 9 mm high free along the front and the back, and the plan shows the places for labels. They are on in an insert started in the web page. An AI agent can set another height with `label`. The insert is made tall enough to be flat there, 16 to 17 mm in the shallow bins.

Enter a height or a pocket depth to replace the automatic value. Clear the field to return to it.

### Half of a large bin

An insert can fill one half of a large organizer bin and leave the other half open. Choose **Half of a large bin** under **Where it goes**, for the shallow or the deep bin. The insert fits both halves, turned around, so two of them stand side by side. The bin holds a single one in place: the shallow bin by its separator holders, and the deep bin by the raised pads on its floor. The page never chooses this by itself. The catalog has an STL file of the insert without pockets, as a starting point for a design in another program. No insert for half a bin has been printed yet.

### Two tiers in a deep bin

The full-height organizer bins have room for two inserts, one above the other. Turn on **Two tiers** under **Adjust**. An AI agent sets `tiers` to 2.

- **Objects.** **Arrange** divides the objects between the tiers, about half of the pocket area in each, with the tallest objects in the lower tier. To choose the tier of an object, select the object and set **Tier** under **Adjust**, in its numbers.
- **Support.** Where objects stand out of the lower tier, it has a post in each corner, 1 mm taller than its tallest object. The upper tier stands on the four posts. When all objects in the lower tier sit flush, the upper tier lies directly on it, and there are no posts.
- **Taper.** The walls of these bins lean outwards by about 1.8 degrees. Each tier follows the walls at its own height, so the upper tier is slightly larger than the lower one, and the two are not interchangeable.
- **Lifting out.** Each tier has its own finger notches, on the straight edges between the posts.
- **Printing.** The 3MF file holds both tiers as separate objects. Each has to fit on the print bed in one part. The fit gauge is for the lower tier.

No two-tier insert has been printed yet. The lean comes from a printed ring that fits at the bottom and a caliper reading at the rim, and the height that fits under the lid of these bins is an estimate. Print the lower tier first and check it in the bin.

## Print and use the insert

Choose the printer and the nozzle under **Printer**. Print each part as it stands in the file, with its floor on the bed and supports turned off.

### Nozzle and layer height

| | 0.4 mm | 0.6 mm | 0.8 mm |
|---|---|---|---|
| Default for | | Containers up to 256 mm long, such as the organizer bins | Drawers and other longer containers |
| Usual wall | 2.0 mm | 2.4 mm | 3.2 mm |
| Bevel on upper edges | 0.6 mm | 0.6 mm | 0.8 mm |
| Bevel on lower edges | 0.4 mm | 0.6 mm | 0.8 mm |

Walls are four passes of the nozzle wide, so that they are stiff and print solid. Where room is short they may be 2 mm with every nozzle, and the bevels are then smaller, to leave a flat top. An insert with 2 mm walls between its pockets came out whole with a 0.8 mm nozzle. The upper bevels leave a flat top two passes wide on the thinnest wall. A finger notch next to a separator holder opens into the room for the holder. Everywhere else, a wall at the edge that is held at one end only is at least 4 mm wide, because it is pushed when you lift the insert out.

### Smooth top

Turn on **Smooth top** under **Adjust** for a smoother top. The 3MF file then turns on ironing for the insert in Bambu Studio and OrcaSlicer: after the last layer, the hot nozzle passes over the top once more. This takes about half an hour more for each 100 cm² of top surface, 33 minutes for an insert in the wide shallow bin and several hours for a drawer. The speed and the line spacing come from the print profile. The brim is not ironed. In the lower one of two tiers, the pocket floors are ironed as well, because the slicer cannot choose the top without the posts. An STL file has no settings, so turn on ironing in the slicer.

### Printers

The list has the current Bambu Lab printers, including the H2D, P3C and X2D, and common printers from Anycubic, Creality, Elegoo, Flashforge, Prusa, Qidi, Snapmaker, Sovol and Voron. For any other printer, enter under **Another printer** the width, depth and height it can print. A new insert starts with the printer you used last.

The sizes come from the printer profiles of Bambu Studio and OrcaSlicer and are listed in `squeaky_cheese/printers.py`. The H2D counts as 325 × 320 mm, because each of its nozzles reaches 325 mm of the 350 mm bed. Printers whose slicer blocks a corner of the bed, such as the P1S and X1 Carbon, count as slightly narrower than their bed.

| Parts per insert | H2D | P3C, X2D, P1S, X1 Carbon | Prusa MK4S | A1 mini |
|---|---|---|---|---|
| Drawer of the 4-drawer box | 4 | 4 | 6 | 12 |
| Other drawers | 4 | 6 | 6 | 9 |
| Deep organizer, front section | 2 | 2 | 4 | 8 |
| Deep organizer, back section | 2 | 2 | 2 | 4 |
| Organizer bins, small and large | 1 | 1 | 1 | 1 or 2 |

### Inserts in several parts

An insert that is larger than the print bed is divided into parts that fit it. The seams run between the separator holders on opposite walls of the drawer. Each part has a notch for half a holder where a seam meets the wall, and the holders keep the parts in position. No glue or connectors are needed. In the drawer models, a part at a corner can move about 1 mm sideways or towards the outer walls. A part in the middle of a row is held on three sides by the drawer and on the fourth by the part behind or in front of it.

- **Arrange** keeps each object inside one part where it can. A pocket may also run across a seam, for a tool longer than one part. The page reports a pocket that leaves too thin a wall beside a seam.
- The 3MF file holds one named object for each part. The STL download is a zip file with one STL for each part. Use the arrange command of the slicer to spread the parts over print plates.

### Features added to every part

The notches can be turned off.

- **Finger notches.** Two notches at opposite edges reach from the top to the floor. Hook a fingertip under the 45 degree undercut in each one and lift. Parts wider than 120 mm get notches for three fingers where there is room, for lifting with two hands. The notches move to where the pockets leave room, and the page reports when there is none.
- **A foot for the brim.** The lowest two layers are upright and set in from the outline by one nozzle width where the bin's own bevel leaves room. The layers above stay clear of the brim, so the brim touches only the edge of the first layer and peels off along it. What remains of it stays inside the outline.
- **Bevels.** The upper edges and the mouths of the pockets are bevelled for the hand and to guide objects in. The lower edges are bevelled so that a squeezed first layer does not make the insert too wide. The same bevel guides the insert onto the separator holders.

**The brim is part of the 3MF file.** It is a ring around each part, one layer high, 4.5 to 5 mm wide and 0.22 mm away from the part. Its width is a whole number of lines, so it prints as loops along the edge and peels off as a strip. Turn off the brim of the slicer, or there will be two. It stays one layer high for every first layer between a quarter and three quarters of the nozzle width.

- **Bambu Studio and OrcaSlicer** shrink the first layer of every part by default, which would open the gap by 0.3 mm. The 3MF file turns this off for the insert (the setting is called elephant foot compensation). Check it if the brim comes loose. The gap was tried on one insert in matte PLA with a 0.8 mm nozzle: the brim peeled off except for a spot 1 mm long.
- **An STL file has no brim.** Turn on an outer brim 5 mm wide in the slicer. The automatic brim of Bambu Studio adds none to most inserts, because it checks only whether a part could topple.

The upright corners are rounded, which reduces warping, and smaller parts warp less than one large insert.

Leave the supports of the slicer off. Every downward face slopes at 45 degrees or steeper, except the ceilings of the hollows over raised parts of the floor. Over a small dome or nub the flat part is 7 mm wide and prints as a bridge. Over the pads in the full-height bins it is 30 mm wide, so the 3MF file contains a support there: a grid of thin ribs that stands on the print bed. At least one layer between the ribs and the ceiling stays empty at every usual layer height, so the grid can be pulled out from below with pliers. It has not been printed yet. An STL file does not contain it.

A sparse infill of 10 to 15% shrinks with less force than a dense one. The infill value is general printing practice and has not been tested on these inserts.

## Connect an AI agent

Start the server, then register its MCP address.

- Claude Code reads `.mcp.json` in this folder and asks once for approval.
- Antigravity (Gemini): `agy mcp add --type http squeaky-cheese http://127.0.0.1:8420/mcp`
- Any other program can send JSON to `POST /api/<operation>`, with the same operations and arguments as the MCP tools.

Agents receive a picture with most results, such as the traced outline on the photo or the plan of the insert, so that they can check their own work.

## Accuracy

- **Objects:** in simulated photos of objects 20 to 24 mm tall, taken from 45 to 52 cm, traced sizes were within 0.5 mm of the true size. Traces of real objects have not been compared with caliper readings, so measure your first object and compare. A trace can cut 1 to 2 mm off a sharp tip.
- **Containers:** most dimensions come from published sizes, models by other designers and photos. Only a few were measured on a real container, among them the depth of the organizer bins. [docs/dimensions.md](docs/dimensions.md) lists the sources and the expected error for each group of containers.
- **Prints:** one insert has been printed, for 22 circuit boards in the small shallow bin. It fits, its brim came off by hand, and the lid closes over the boards. Test pieces of the outside shape fitted in the four organizer bins and in the drawer of the 3-drawer box.

## Catalog models

`squeaky_cheese/catalog/<id>/` holds a SolidCraft model and a STEP file for each container, and light STL meshes for the web page: the container, its separator holders, and the block that an insert is cut from. They are built from `squeaky_cheese/bins.json`:

```
SOLIDCRAFT_CLI=/path/to/solidcraft-cli uv run python -m squeaky_cheese.catalog
```

Run this after changing `bins.json`. The build stops if the volume of a model differs from the volume computed from its dimensions.

## Publish the catalog

```
uv run python -m squeaky_cheese.site OUTPUT_FOLDER
```

This writes the 3D catalog as a static web site. The insert designer is left out, because it needs the local server. The workflow in `.github/workflows/pages.yml` publishes the site to GitHub Pages after each push to `main`.

## Tests

```
uv run --with pytest-xdist pytest -q -n 10
```

This runs ten tests at a time and takes about a minute and a half. `uv run pytest` runs them one after another and takes several times as long. The libraries for geometry and for tracing use every processor core. On Linux, put `taskset -c 0-9` in front to keep the tests on ten cores and leave the others free. The run takes no longer that way.

The tests lower an insert into the SolidCraft model of every container and require zero overlap at each height. They also check that an insert without room for the separator holders collides with them. Further tests build every insert for 0.4, 0.6 and 0.8 mm nozzles and compare each layer with the layer below, to confirm that no part needs supports. They check that parts fit the print bed and do not overlap, that a drawer keeps its parts in place, and how much suction resists lifting.

## Code

| File | Purpose |
|---|---|
| `squeaky_cheese/bins.json` | Interior dimensions, separator holders and evidence for each container |
| `squeaky_cheese/bins.py` | Free space in a container at any height |
| `squeaky_cheese/limits.py` | What printing and hands allow, each number with its reason |
| `squeaky_cheese/project.py` | A project and its items, as saved in `project.json` |
| `squeaky_cheese/objects.py` | Outline and height of an object, from typed sizes or from a photo |
| `squeaky_cheese/photo.py` | Paper detection, outline tracing, correction for object height |
| `squeaky_cheese/blank.py` | The block that an insert is cut from, and where pockets may be in it |
| `squeaky_cheese/insert.py` | Pockets, seams, finger notches, labels, heights and depths |
| `squeaky_cheese/arrange.py` | Layouts, how many objects fit, and the free places for one pocket |
| `squeaky_cheese/check.py` | Faults and warnings |
| `squeaky_cheese/solid.py` | The solids to print: insert, brim and fit gauge |
| `squeaky_cheese/printfile.py`, `drawing.py` | 3MF and STL files, and the plan as a picture |
| `squeaky_cheese/ops.py`, `app.py` | The operations, and the server that offers them to agents and to the web page |
| `squeaky_cheese/page.py` | What the web page draws, as data |
| `squeaky_cheese/catalog.py` | Builder for the catalog models |
| `squeaky_cheese/site.py` | Static copy of the catalog for GitHub Pages |
| `squeaky_cheese/web/` | Web page. `app.js` has the steps of a new insert and the commands, `state.js` the project on the screen, `entry.js`, `photo.js`, `plan.js`, `sidebar.js` and `panels.js` one part of the page each, `scene.js` the 3D drawings and `icons.js` the product pictures. Bundles three.js and ET Book (MIT) and Bangers (OFL) |

Squeaky Cheese is not affiliated with Milwaukee Tool.
