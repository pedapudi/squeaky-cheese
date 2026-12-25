# Notes for AI agents

To design an insert, use the `squeaky-cheese` MCP tools (see README.md). The server must be running: `uv run squeaky-cheese`. The usual order is `list_bins`, `create_project`, `add_photo`, `trace`, `arrange` or `update_item`, `check`, `export`.

- Look at every returned image before going on. The green outline must follow the object.
- Ask the person for each object's thickness. It sets the correction for camera height and the pocket depth.
- Export the `gauge` first and suggest printing it. No container dimension here has been measured on the real product.

To change the code:

- Inserts print floor down without supports, and `test_prints_without_supports` compares every layer with the one below. Give any new cavity a 45 degree roof.
- `python -m squeaky_cheese.catalog` also rebuilds the insert meshes that the web page shows. Run it after changing `squeaky_cheese/insert.py`.
- Container data lives in `squeaky_cheese/bins.json`. Each value needs its source readings in `evidence`. After a change, rebuild the models with `python -m squeaky_cheese.catalog` and run `uv run pytest`.
- In the web page, red always marks an obstruction or a fault, dots are shade, and each line inside a pocket is 5 mm of depth. Keep those meanings.
- The catalog is also published without the server, from a subfolder. Links in the page must be relative, and code that calls the server must check `STATIC` in `web/app.js`.
