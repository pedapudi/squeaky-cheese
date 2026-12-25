# Notes for AI agents

To design an insert, use the `squeaky-cheese` MCP tools (see README.md). The server must be running: `uv run squeaky-cheese`. The usual order is `list_bins`, `create_project`, `add_photo`, `trace`, `arrange` or `update_item`, `check`, `export`.

- Look at every returned image before going on. The green outline must follow the object.
- Ask the person for each object's thickness. It sets the correction for camera height and the pocket depth.
- Export the `gauge` first and suggest printing it. No container dimension here has been measured on the real product.

To change the code:

- Container data lives in `squeaky_cheese/bins.json`. Each value needs its source readings in `evidence`. After a change, rebuild the models with `python -m squeaky_cheese.catalog` and run `uv run pytest`.
- Red in the web page always marks an obstruction or a fault. Do not use it for anything else.
