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

1. Pick a container in the catalog and choose **Design an insert**.
2. Lay the objects on a sheet of Letter or A4 paper. Photograph them from directly above, at least 60 cm away, with all four corners of the sheet in view.
3. Add the photo, drag a box around each object, and enter its thickness. The paper sets the scale. The thickness corrects the traced size, because tall objects look larger in a photo. If you also enter a caliper reading of the length, it replaces the size from the photo.
4. Arrange the pockets. Problems marked red under **Checks** prevent export until they are fixed.
5. Print the **fit gauge** first. It is a ring 15 mm tall with the outside shape of the insert, including the notches for the separator holders. For an insert in several parts, the gauge has the same parts. If it drops in and sits flat, print the insert.

If the gauge does not fit, [measure the container](docs/measure.md), with calipers or with a printed measuring kit, and enter the sizes under **Correct the interior**.

## Print and use the insert

Choose the printer and the nozzle under **Printer**, next to the insert height. Print each part as it stands in the file, with its floor on the bed and supports turned off.

### Nozzle and layer height

| | 0.4 mm | 0.6 mm | 0.8 mm |
|---|---|---|---|
| Default for | | Containers up to 256 mm long, such as the organizer bins | Drawers and other longer containers |
| Thinnest wall and floor | 1.2 mm | 1.2 mm | 1.6 mm |
| Bevel on upper edges | 0.8 mm | 1.2 mm | 1.6 mm |
| Bevel on lower edges | 0.4 mm | 0.6 mm | 0.8 mm |

Walls are at least two passes of the nozzle wide, so that they print solid. The bevels are sized for layers half as thick as the nozzle is wide. An upper bevel is then four layers tall.

### Printers

The list has the current Bambu Lab printers, including the H2D, P3C and X2D, and common printers from Anycubic, Creality, Elegoo, Flashforge, Prusa, Qidi, Snapmaker, Sovol and Voron. For any other printer, choose **Other** and enter the width, depth and height it can print. A new insert starts with the printer you used last.

The sizes come from the printer profiles of Bambu Studio and OrcaSlicer and are listed in `squeaky_cheese/printers.py`. The H2D counts as 325 × 320 mm, because each of its nozzles reaches 325 mm of the 350 mm bed. Printers whose slicer blocks a corner of the bed, such as the P1S and X1 Carbon, count as slightly narrower than their bed.

| Parts per insert | H2D | P3C, X2D, P1S, X1 Carbon | Prusa MK4S | A1 mini |
|---|---|---|---|---|
| Drawer of the 4-drawer box | 4 | 4 | 6 | 12 |
| Other drawers | 4 | 6 | 6 | 9 |
| Deep organizer, front section | 2 | 2 | 4 | 8 |
| Deep organizer, back section | 2 | 2 | 2 | 4 |
| Organizer bins, small and large | 1 | 1 | 1 | 1 or 2 |

### Inserts in several parts

An insert that is larger than the print bed is divided into parts that fit it. The seams run between the separator holders on opposite walls of the drawer. Each part has a notch for half a holder where a seam meets the wall, and the holders keep the parts in position. No glue or connectors are needed. In the drawer models, a part at a corner can move less than 1 mm in any direction. A part in the middle of a row is held on three sides by the drawer and on the fourth by the part behind or in front of it.

- **Arrange** keeps each object inside one part where it can. A pocket may also run across a seam, for a tool longer than one part. **Checks** reports a pocket that leaves too thin a wall beside a seam.
- The 3MF file holds one named object for each part. The STL download is a zip file with one STL for each part. Use the arrange command of the slicer to spread the parts over print plates.

### Features added to every part

The notches, holes and tabs can each be turned off.

- **Finger notches.** Two notches at opposite edges reach from the top to the floor. Hook a fingertip under the 45 degree undercut in each one and lift. Parts wider than 120 mm get notches for three fingers where there is room, for lifting with two hands. The notches move to where the pockets leave room, and **Checks** reports when there is none.
- **Air holes.** Holes 10 mm wide, about 80 mm apart, let air in under the insert. Without holes and notches, lifting the largest part of a 4-drawer insert quickly would take a calculated 27 N, because air enters only through the narrow gap at the edge. With them the figure is 1 N, less than the weight of the part. Holes stay out of compartments for loose parts.
- **Corner tabs.** Round tabs 0.4 mm thick hold the corners on the print bed, where a print starts to warp. Cut them off with a knife and trim the edge flush, because the insert has a gap of only 0.4 mm to the bin.
- **Bevels.** The upper edges and the mouths of the pockets are bevelled for the hand and to guide objects in. The lower edges are bevelled so that a squeezed first layer does not make the insert too wide. The same bevel guides the insert onto the separator holders.

The upright corners are rounded, which also reduces warping, and smaller parts warp less than one large insert.

No supports are included, because no face needs them. Every cavity on the underside has a 45 degree roof, and every other downward face is at least as steep.

A sparse infill of 10 to 15% shrinks with less force than a dense one. The infill value is general printing practice and has not been tested on these inserts.

## Connect an AI agent

Start the server, then register its MCP address.

- Claude Code reads `.mcp.json` in this folder and asks once for approval.
- Antigravity (Gemini): `agy mcp add --type http squeaky-cheese http://127.0.0.1:8420/mcp`
- Any other program can send JSON to `POST /api/<operation>`, with the same operations and arguments as the MCP tools.

Agents receive a picture with most results, such as the traced outline on the photo or the plan of the insert, so that they can check their own work.

## Accuracy

- **Objects:** in simulated photos of objects 20 to 24 mm tall, taken from 45 to 52 cm, traced sizes were within 0.5 mm of the true size. Traces of real objects have not been compared with caliper readings, so measure your first object and compare. A trace can cut 1 to 2 mm off a sharp tip.
- **Containers:** no dimension here was measured on a real Packout container. [docs/dimensions.md](docs/dimensions.md) lists the sources and the expected error for each group of containers.
- **Prints:** no insert has been printed yet.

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
uv run pytest
```

The tests lower an insert into the SolidCraft model of every container and require zero overlap at each height. They also check that an insert without room for the separator holders collides with them. Further tests build every insert for 0.4, 0.6 and 0.8 mm nozzles and compare each layer with the layer below, to confirm that no part needs supports. They check that parts fit the print bed and do not overlap, that a drawer keeps its parts in place, and how much suction resists lifting.

## Code

| File | Purpose |
|---|---|
| `squeaky_cheese/bins.json` | Interior dimensions, separator holders and evidence for each container |
| `squeaky_cheese/bins.py` | Free space in a container at any height |
| `squeaky_cheese/photo.py` | Paper detection, outline tracing, correction for object height |
| `squeaky_cheese/insert.py` | Pockets, bevels, division into parts, fit gauge, checks |
| `squeaky_cheese/catalog.py` | SolidCraft model builder |
| `squeaky_cheese/app.py` | Operations, MCP server, web server |
| `squeaky_cheese/site.py` | Static copy of the catalog for GitHub Pages |
| `squeaky_cheese/web/` | Web page. Bundles three.js and ET Book (MIT) and Bangers (OFL) |

Squeaky Cheese is not affiliated with Milwaukee Tool.
