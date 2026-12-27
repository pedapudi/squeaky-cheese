"""The server: the operations of ops.py as MCP tools and as POST /api/<operation>, and the web page with its files."""
import argparse
import functools
import inspect
import json
import re
from pathlib import Path

import cv2
import uvicorn
from mcp.server.mcpserver import Image, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.staticfiles import StaticFiles

from . import drawing, ops, page, project as store, solid
from .insert import tiers

PACKAGE = Path(__file__).parent
WEB, CATALOG = PACKAGE / "web", PACKAGE / "catalog"
APART = 25  # how far the 3D view draws the upper tier above the lower one, to show the pockets below

mcp = MCPServer("squeaky-cheese", instructions="""Designs 3D-printable inserts for Milwaukee Packout bins from photos.
Usual order: list_bins, create_project, add_photo, trace, arrange or update_item, check, export.
For objects of known size use add_shape, with count for several equal ones. For labels set label in update_project before arrange. For two inserts above each other in a full-height organizer bin set tiers to 2 there.
Millimetres throughout. In the bin, the origin is the centre, x is right and y is up in the plan view.
In a photo, coordinates are millimetres on the paper sheet, x right and y down from its top left corner.
Look at every returned image: confirm that the green outline follows the object before you use it.
Ask the person for the object's thickness, and for its length if they can measure it. Do not guess
them from the photo without saying so. Ask which printer and nozzle they have, and set both with
update_project (list_printers has the names); an insert larger than the print bed is made in parts that meet at the separator holders. A person may be editing the same project in the web page.""")


def _tool(operation):
    """An operation as an MCP tool. Its result is JSON, and a picture if the operation has one."""
    @functools.wraps(operation)
    def tool(**kw):
        result = operation(**kw)
        text = json.dumps(result)
        return [text, Image(data=operation.picture(result), format="png")] if operation.picture else text
    tool.__signature__ = inspect.signature(operation).replace(return_annotation=inspect.Signature.empty)
    tool.__annotations__ = {k: v for k, v in operation.__annotations__.items() if k != "return"}
    return tool


for operation in ops.OPS.values():
    mcp.add_tool(_tool(operation))


# --- web ---

@mcp.custom_route("/api/{name}", methods=["POST"])
async def call(request):
    # Requiring JSON makes browsers ask permission before another site can post here, and none is given.
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        return JSONResponse({"error": "Send application/json."}, 415)
    operation = ops.OPS.get(request.path_params["name"])
    if not operation:
        return JSONResponse({"error": f"Operations: {list(ops.OPS)}"}, 404)
    try:
        return JSONResponse(await run_in_threadpool(operation, **await request.json()))
    except ValidationError as e:
        return JSONResponse({"error": "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())}, 400)
    except (ValueError, OSError) as e:
        return JSONResponse({"error": str(e)}, 400)


@mcp.custom_route("/catalog.json", methods=["GET"])
def catalog(request):
    return JSONResponse(page.catalogue())


@mcp.custom_route("/files/{project}/{name}", methods=["GET"])
def files(request):
    """Live views of a project, and its photos and exported files."""
    id, name = request.path_params["project"], request.path_params["name"]
    try:
        return _file(id, name, request.query_params) or JSONResponse({"error": "Not found"}, 404)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, 404)


def _file(id, name, query):
    # A project is a value that does not change, so none of this holds up the operations.
    p, folder = store.load(id), store.folder(id)
    if name == "project.json":
        return JSONResponse(page.state(p))
    if name == "places.json":
        return JSONResponse(page.allowed(p, query.get("item"), float(query.get("angle", 0))))
    if name == "plan.png":
        return Response(drawing.plan(p), media_type="image/png")
    if name in ("insert.stl", "gauge.stl"):
        mesh = solid.mesh(tiers(p), solid.build if name == "insert.stl" else solid.gauge, APART)
        return Response(mesh.export(file_type="stl"), media_type="model/stl")
    if flat := re.fullmatch(r"(p\d+)-flat\.jpg", name):
        picture = cv2.imencode(".jpg", ops.flattened(p, flat[1]), [cv2.IMWRITE_JPEG_QUALITY, 88])[1]
        return Response(picture.tobytes(), media_type="image/jpeg")
    if re.fullmatch(rf"p\d+\.jpg|{id}-(insert|gauge)\.(stl|3mf|zip)", name) and (folder / name).exists():
        return FileResponse(folder / name, filename=None if name.endswith("jpg") else name)
    return None


@mcp.custom_route("/", methods=["GET"])
async def index(request):
    return FileResponse(WEB / "index.html")


class HostCheck:
    """Refuses requests addressed to other host names, so a web site cannot reach this server by renaming itself."""

    def __init__(self, app, hosts):
        self.app, self.hosts = app, hosts

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            host = dict(scope["headers"]).get(b"host", b"").decode().rsplit(":", 1)[0]
            if host not in self.hosts:
                return await JSONResponse({"error": f"Unknown host {host}"}, 421)(scope, receive, send)
        await self.app(scope, receive, send)


def make_app(host="127.0.0.1", port=8420):
    names = ["127.0.0.1", "localhost", host]
    allowed = [f"{n}:*" for n in names]
    security = TransportSecuritySettings(allowed_hosts=allowed, allowed_origins=[f"http://{a}" for a in allowed])
    app = mcp.streamable_http_app(stateless_http=True, json_response=True, max_request_body_size=64 << 20, transport_security=security)
    app.mount("/web", StaticFiles(directory=WEB))
    app.mount("/catalog", StaticFiles(directory=CATALOG))
    return HostCheck(app, names)


def main():
    a = argparse.ArgumentParser(description="Photo-to-insert designer for Packout bins")
    a.add_argument("--host", default="127.0.0.1", help="address to listen on; use this computer's LAN address to upload from a phone")
    a.add_argument("--port", type=int, default=8420)
    args = a.parse_args()
    store.DATA.mkdir(parents=True, exist_ok=True)
    print(f"Web page  http://{args.host}:{args.port}\nMCP       http://{args.host}:{args.port}/mcp\nProjects  {store.DATA}")
    uvicorn.run(make_app(args.host, args.port), host=args.host, port=args.port, log_level="warning")
