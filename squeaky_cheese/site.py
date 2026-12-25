"""Writes the catalog as a static web site, for GitHub Pages.

    python -m squeaky_cheese.site OUTPUT_FOLDER

The site is the same page that the server gives, without the insert designer, which needs the server.
"""
import json
import shutil
import sys
from pathlib import Path

from .catalog import OUT as CATALOG, page_data

WEB = Path(__file__).parent / "web"


def build(folder):
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} is not empty.")
    shutil.copytree(CATALOG, folder / "catalog")
    shutil.copytree(WEB, folder / "web", ignore=shutil.ignore_patterns("index.html"))
    page = (WEB / "index.html").read_text()
    if "<html " not in page:
        raise SystemExit("index.html has no <html> tag to mark as static.")
    (folder / "index.html").write_text(page.replace("<html ", "<html data-static ", 1))
    (folder / "catalog.json").write_text(json.dumps(page_data()))


if __name__ == "__main__":
    build(sys.argv[1])
