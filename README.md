# Squeaky Cheese

Designs 3D-printable inserts for Milwaukee Packout bins and drawers from photos of the objects they will hold. A person can work in the web page, and an AI agent can work through MCP tools. Both edit the same projects, and the page shows an agent's changes within about two seconds.

The [3D catalog](https://pedapudi.github.io/squeaky-cheese/) shows the inside of 20 containers, with dimensions and CAD files. To design an insert, run the program on your own computer.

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
5. Print the **fit gauge** first. It is a ring 15 mm tall with the outside shape of the insert, including the notches for the separator holders. If it drops in and sits flat, print the insert.

If the gauge does not fit, measure the container and enter the sizes under **Correct the interior**.

## Print and use the insert

Print the insert as it stands in the file, with its floor on the bed and supports turned off. The designer adds these features, and each can be turned off next to the insert height:

- **Finger notches.** Two notches at opposite edges reach from the top to the floor. Hook a fingertip under the 45 degree undercut in each one and lift. Inserts wider than 120 mm get notches for three fingers, for lifting with two hands. The notches move to where the pockets leave room, and **Checks** reports when there is none.
- **Air holes.** Holes 10 mm wide, about 80 mm apart, let air in under the insert. Without them, lifting a drawer insert quickly would take a calculated 135 N, because air enters only through the narrow gap at the edge. With the holes and notches the figure is 11 N, less than the weight of the insert. Holes stay out of compartments for loose parts.
- **Corner tabs.** Round tabs 0.4 mm thick hold the corners on the print bed, where a print starts to warp. Cut them off with a knife and trim the edge flush, because the insert has a gap of only 0.4 mm to the bin.

The upright corners are rounded, which also reduces warping. Every cavity on the underside has a 45 degree roof, so that it prints without support.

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

The tests lower an insert into the SolidCraft model of every container and require zero overlap at each height. They also check that an insert without room for the separator holders collides with them. Further tests compare each layer of an insert with the layer below to confirm that it needs no supports, and calculate the suction when it is lifted.

## Code

| File | Purpose |
|---|---|
| `squeaky_cheese/bins.json` | Interior dimensions, separator holders and evidence for each container |
| `squeaky_cheese/bins.py` | Free space in a container at any height |
| `squeaky_cheese/photo.py` | Paper detection, outline tracing, correction for object height |
| `squeaky_cheese/insert.py` | Pockets, insert solid, fit gauge, checks |
| `squeaky_cheese/catalog.py` | SolidCraft model builder |
| `squeaky_cheese/app.py` | Operations, MCP server, web server |
| `squeaky_cheese/site.py` | Static copy of the catalog for GitHub Pages |
| `squeaky_cheese/web/` | Web page. Bundles three.js and ET Book (MIT) and Bangers (OFL) |

Squeaky Cheese is not affiliated with Milwaukee Tool.
