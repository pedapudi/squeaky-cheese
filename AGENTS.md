# Notes for AI agents

To design an insert, use the `squeaky-cheese` MCP tools (see README.md). The server must be running: `uv run squeaky-cheese`. The usual order is `list_bins`, `create_project`, `add_photo`, `trace`, `arrange` or `update_item`, `check`, `export`. Without a `bin`, the first `arrange` chooses the smallest container that holds the items. `set_count` sets how many equal objects there are, or fills the container. `arrange` with `keep` leaves the items where they are and only places the new ones.

- Look at every returned image before going on. The green outline must follow the object.
- Ask the person for each object's thickness, which is its height as it stands in the bin. It sets the correction for camera height, the pocket depth and the insert height. Leave `height` and `depth` automatic unless the person asks for a value.
- Ask which printer and nozzle the person has, and set `printer` (a name from `list_printers`) and `nozzle` with `update_project`. For a printer that is not listed, set `bed` to the width, depth and height it can print. The defaults are 0.6 mm for bins, 0.8 mm for drawers, and a 256 × 256 × 250 mm bed.
- An insert larger than the bed is made in parts that meet at the separator holders. Keep each object inside one part if it fits, or place its pocket squarely across the seam.
- An issue of level `error` blocks the export of the insert. A `warning` does not, but tell the person about it. An insert or an object that reaches higher than fits in the container is a warning.
- Export the `gauge` first and suggest printing it. Printed rings and a corner piece were tried in the four removable organizer bins and in a 3-drawer box. The other containers have not been checked on the real product. If it does not fit, ask for a photo of the container with a tape measure in view, or for one or two sizes.

To change the code:

- Run the tests with `taskset -c 0-9 uv run --with pytest-xdist pytest -q -n 10`. This takes about a minute and a half and leaves the other processor cores free.
- Coordinates are in millimetres, with the origin at the centre of the container's floor. `Project` and `Item` hold what a person entered. `Insert` is one tier of it, from `insert.tiers(project)`. All are values that never change: make a new one with `dataclasses.replace`. An `Insert` works out its pockets, parts, notches and labels when something asks for them, and keeps them.
- Every question about where a pocket may be goes to `Blank.region(z)`, the places for a pocket with its floor at height z. It is a convex outline without some upright boxes. A new obstacle on the floor or on a wall belongs in `Blank.hollows`. The layouts, the check, the page and the solid then follow.
- `arrange.py` proposes places, and `check.py` judges them. Both ask the same functions, such as `Insert.slivers` for thin walls beside a seam. A layout that the program makes has to pass the check, and tests compare the two.
- The numbers in `limits.py` say why they exist and how certain they are. Keep the reason with the number when one changes.
- The lowest two layers of an insert must have the same outline. Otherwise the second layer is printed on top of the brim, which then does not peel off. The brim is `solid.brim`, a separate part of the 3MF file.
- Inserts print floor down without supports, and `test_prints_without_supports` compares every layer with the one below at three nozzle sizes. Give any new cavity a 45 degree roof. Size new walls and bevels with `Blank.wall` and `Blank.bevel`, which depend on the nozzle. Make a wall that is held at one end only at least `TONGUE` wide. `test_inserts_have_no_narrow_parts` looks for thin places in every container.
- `Insert.slots` decides what is cut beside each pocket. A finger slot that leaves less than `WALL` to another opening takes that wall out too. The solid, the check, the drawing and the page all read this shape. `test_finger_slots_leave_no_thin_walls_between_openings` checks finished layouts.
- `solid.smoothed` rounds the corners that the room for a holder or a finger notch makes with the outside. A sharp corner lifts off the print bed and catches the hand. `test_cutouts_at_the_edge_have_no_sharp_corners` looks for them.
- Each part of an insert is a `Blank` with a `cell`, the bounds of its area.
- The upper one of two tiers stands in what is left of the bin above the lower one, see `Container.above`. Only containers with `tiers` in `bins.json` have the option. `above` leaves out separator holders, so a container with holders cannot have it yet.
- `insert_height` in `bins.json` is the highest point that a layout gives the insert and every object, measured like all heights from the floor. Its reason is in `evidence`. The check warns above `insert_height + spare`.
- Container data lives in `squeaky_cheese/bins.json`. Each value needs its source readings in `evidence`. After a change, or after a change to `blank.py` or `solid.py`, rebuild the models and the meshes with `python -m squeaky_cheese.catalog`, and run the tests.
- Raised parts of the floor are `blocks` of kind `dome` or `pad`. Their size includes the error of their position. Their hollows have a flat ceiling, at most `BRIDGE` wide, so that they take no more depth than the part itself. The fit gauge is open in the middle and does not test them.
- The operations in `ops.py` are the interface for agents and for the web page. Changing or removing one breaks other programs. `project.json` files of earlier versions have to open.
- The web page has three steps: `start` or `size`, `photo`, and `place` (`stage` in `web/state.js`). A button names its command in a data attribute, and `DO` in `web/app.js` holds the commands. The server lays out and checks everything. For a pocket that is dragged, it sends the area in which the pocket may be, and `web/plan.js` keeps the pocket in that area.
- In the web page, red always marks an obstruction or a fault, dots are shade, and each line inside a pocket is 5 mm of depth. Keep those meanings.
- The catalog is also published without the server, from a subfolder. Links in the page must be relative, and code that calls the server must check `STATIC` in `web/app.js`.
