# Notes for AI agents

To design an insert, use the `squeaky-cheese` MCP tools (see README.md). The server must be running: `uv run squeaky-cheese`. The usual order is `list_bins`, `create_project`, `add_photo`, `trace`, `arrange` or `update_item`, `check`, `export`.

- Look at every returned image before going on. The green outline must follow the object.
- Ask the person for each object's thickness. It sets the correction for camera height and the pocket depth.
- Ask which printer and nozzle the person has, and set `printer` (a name from `list_printers`) and `nozzle` with `update_project`. For a printer that is not listed, set `bed` to the width, depth and height it can print. The defaults are 0.6 mm for bins, 0.8 mm for drawers, and a 256 × 256 × 250 mm bed.
- An insert larger than the bed is made in parts that meet at the separator holders. Keep each object inside one part if it fits, or place its pocket squarely across the seam.
- Export the `gauge` first and suggest printing it. No container dimension here has been measured on the real product. `docs/measure.md` has diagrams of the sizes to ask for, and `python -m squeaky_cheese.kit` writes a printable measuring kit for people without calipers.

To change the code:

- Inserts print floor down without supports, and `test_prints_without_supports` compares every layer with the one below at three nozzle sizes. Give any new cavity a 45 degree roof. Size new walls and bevels with `wall(tub)` and `bevel(tub)`, which depend on the nozzle.
- A part of an insert is a tub with a `cell`, the bounds of its area. Functions that take a tub also work on a part, so use `insert.parts` before `build`, `gauge`, `notches`, `vents` and `tabs`.
- `python -m squeaky_cheese.catalog` also rebuilds the insert meshes that the web page shows. Run it after changing `squeaky_cheese/insert.py`.
- Container data lives in `squeaky_cheese/bins.json`. Each value needs its source readings in `evidence`. After a change, rebuild the models and the measuring diagrams with `python -m squeaky_cheese.catalog` and run `uv run pytest`.
- In the web page, red always marks an obstruction or a fault, dots are shade, and each line inside a pocket is 5 mm of depth. Keep those meanings.
- The catalog is also published without the server, from a subfolder. Links in the page must be relative, and code that calls the server must check `STATIC` in `web/app.js`.
