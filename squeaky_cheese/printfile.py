"""Files to print an insert from: 3MF for Bambu Studio and OrcaSlicer, STL for anything else."""
import itertools
import math
import zipfile
from dataclasses import dataclass

import numpy as np
import trimesh

from .blank import fits
from .insert import tiers
from .limits import BRIM, BRIM_GAP
from .solid import brim, build, gauge, support, to_trimesh

APART = 5  # between the brims of two pieces in one file
BRIM_SETTING = (f"The 3mf file contains the brim: a ring one layer high around each part, {BRIM_GAP:g} mm away from it. Leave the brim of the slicer off. "
                f"An stl file has no brim, so turn on an outer brim {BRIM:g} mm wide in the slicer.")
SUPPORT = ("The 3mf file contains a support, a grid of thin ribs in the hollow under the insert. Leave the supports of the slicer off, and pull the "
           "grid out from below after the print. An stl file does not contain it, so turn on supports in the slicer.")


@dataclass
class Piece:
    """One body to print, with its brim. A support under it is a part of the brim: both come off after the print."""
    name: str
    mesh: trimesh.Trimesh
    brim: trimesh.Trimesh
    ironing: str | None = None  # what the slicer irons: "topmost", or "top" for all surfaces that face up. None for its own setting

    def move(self, matrix):
        for m in (self.mesh, self.brim):
            m.apply_transform(matrix)


def pieces(project, part="insert"):
    """The bodies of an insert or its fit gauge, one behind the other. The gauge is for the lower one of two tiers."""
    out = []
    for insert in tiers(project)[:None if part == "insert" else 1]:
        for blank in insert.parts:
            solid = (build if part == "insert" else gauge)(insert, blank)
            off = brim(solid, blank.nozzle) + support(blank) if part == "insert" else brim(solid, blank.nozzle)
            tier = f"{insert.name} tier" if insert.name and part == "insert" else ""
            piece = Piece(tier or blank.name or part, to_trimesh(solid), to_trimesh(off))
            if project.ironing and part == "insert":
                # The topmost layer of a tier with posts is the ends of the posts, so there the slicer has to iron the pocket floors too.
                piece.ironing = "top" if blank.seat is not None and blank.post_outlines else "topmost"
            _, _, w, d = blank.frame
            if fits(project.bed, 2 * w, 2 * d) == 2:  # turned in the file, because slicers do not turn parts by default
                piece.move(trimesh.transformations.rotation_matrix(math.pi / 2, (0, 0, 1)))
            if out:
                piece.move(trimesh.transformations.translation_matrix((0, out[-1].brim.bounds[1][1] + APART - piece.brim.bounds[0][1], 0)))
            out.append(piece)
    return out


def write(project, folder, part="insert", format="3mf"):
    """Writes the file into a folder and says what is in it."""
    made = pieces(project, part)
    name = f"{project.id}-{part}"
    f = folder / f"{name}.{format}"
    if format == "3mf":
        write_3mf(f, made)
    elif len(made) == 1:
        made[0].mesh.export(f)
    else:
        f = f.with_suffix(".zip")
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for piece in made:
                z.writestr(f"{name}-{piece.name.replace(' ', '-')}.stl", piece.mesh.export(file_type="stl"))
    return {"path": str(f), "nozzle": project.nozzle, "brim": BRIM_SETTING,
            **({"support": SUPPORT} if part == "insert" and any(not support(b).is_empty() for i in tiers(project) for b in i.parts) else {}),
            "parts": [{"part": piece.name, "size": np.round(piece.mesh.extents, 1).tolist()} for piece in made],
            "volume_cm3": round(sum(piece.mesh.volume for piece in made) / 1000, 1),
            "watertight": all(bool(piece.mesh.is_watertight) for piece in made)}


HEAD = '<?xml version="1.0" encoding="UTF-8"?>'
CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"
MODEL = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
TYPES = (f'{HEAD}<Types xmlns="{PACKAGE}/content-types">'
         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
         '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
RELATIONS = f'{HEAD}<Relationships xmlns="{PACKAGE}/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="{MODEL}"/></Relationships>'


def write_3mf(path, made):
    """Writes one object for each piece, made of the insert and its brim, with the settings that they need.

    - Bambu Studio and OrcaSlicer shrink the first layer of every part, which would open the gap to the brim by 0.3 mm. This
      is turned off. The insert's foot is set in from its outline and has room for a first layer that is pressed wider.
    - They give a surface with nothing above it one loop only, and patches of fill for the rest. This is limited to the top
      of the insert, so that the brim is all loops along the edge and peels off as a strip.
    - The brim is never ironed, because the nozzle would smear it over the gap to the part.
    """
    ids = itertools.count(1)
    shapes, groups, plate, settings = [], [], [], []
    for piece in made:
        bodies = [(next(ids), "insert", piece.mesh, {}), (next(ids), "brim", piece.brim, {"wall_loops": 20, "ironing_type": "no ironing"})]
        group = next(ids)
        shapes += [_mesh_xml(id, name, mesh) for id, name, mesh, _ in bodies]
        members = "".join(f'<component objectid="{id}"/>' for id, *_ in bodies)
        groups.append(f'<object id="{group}" name="{piece.name}" type="model"><components>{members}</components></object>')
        plate.append(f'<item objectid="{group}"/>')
        whole = {"name": piece.name, "brim_type": "no_brim", "elefant_foot_compensation": 0, "top_one_wall_type": "topmost"}
        if piece.ironing:
            whole["ironing_type"] = piece.ironing
        parts = "".join(f'<part id="{id}" subtype="normal_part">{_keys(name=name, **extra)}</part>' for id, name, _, extra in bodies)
        settings.append(f'<object id="{group}">{_keys(**whole)}{parts}</object>')
    model = f'<resources>{"".join(shapes + groups)}</resources><build>{"".join(plate)}</build>'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", TYPES)
        z.writestr("_rels/.rels", RELATIONS)
        z.writestr("3D/3dmodel.model", f'{HEAD}<model unit="millimeter" xml:lang="en-US" xmlns="{CORE}">{model}</model>')
        z.writestr("Metadata/model_settings.config", f'{HEAD}<config>{"".join(settings)}</config>')


def _mesh_xml(id, name, mesh):
    corners = "".join('<vertex x="%.9g" y="%.9g" z="%.9g"/>' % tuple(v) for v in mesh.vertices)
    faces = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t) for t in mesh.faces)
    return f'<object id="{id}" name="{name}" type="model"><mesh><vertices>{corners}</vertices><triangles>{faces}</triangles></mesh></object>'


def _keys(**values):
    return "".join(f'<metadata key="{k}" value="{v}"/>' for k, v in values.items())
