#!/usr/bin/env python3
"""Render exact orthographic views from one mesh in Blender.

Run with Blender, for example:
  blender -b --factory-startup -P blender_mesh_to_ortho_views.py -- \
    --input /path/model.glb --output-dir /path/ortho_views --size 1024 --sheet

Convention: the mesh front should face Blender -Y (the front view sees the
face). The script centers X/Y, puts the lowest point at Z=0, and uses one
orthographic scale for every view so front/back/left/right share a baseline.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


VIEWS = {
    "front": ((0, -1, 0), (math.radians(90), 0, 0)),
    "back": ((0, 1, 0), (math.radians(90), 0, math.radians(180))),
    "left": ((-1, 0, 0), (math.radians(90), 0, math.radians(-90))),
    "right": ((1, 0, 0), (math.radians(90), 0, math.radians(90))),
    "top": ((0, 0, 1), (0, 0, 0)),
    "bottom": ((0, 0, -1), (math.radians(180), 0, 0)),
}


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render orthographic mesh views")
    parser.add_argument("--input", required=True, help="GLB/GLTF/OBJ/FBX/STL/PLY mesh path")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--margin", type=float, default=1.08)
    parser.add_argument("--views", default="front,back,left,right,top,bottom")
    parser.add_argument("--sheet", action="store_true", help="also write a contact sheet if Pillow is available")
    return parser.parse_args(argv)


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    for block in (bpy.data.meshes, bpy.data.cameras, bpy.data.lights):
        for item in list(block):
            block.remove(item)


def import_mesh(path: Path) -> list[bpy.types.Object]:
    suffix = path.suffix.lower()
    before = set(bpy.data.objects)
    if suffix in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif suffix == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    elif suffix == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    elif suffix == ".stl":
        bpy.ops.wm.stl_import(filepath=str(path))
    elif suffix == ".ply":
        bpy.ops.wm.ply_import(filepath=str(path))
    else:
        raise ValueError(f"Unsupported mesh format: {suffix}")
    objects = [obj for obj in bpy.data.objects if obj not in before and obj.type == "MESH"]
    if not objects:
        raise RuntimeError("No mesh objects were imported")
    return objects


def world_bbox(objects: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    mins = Vector((math.inf, math.inf, math.inf))
    maxs = Vector((-math.inf, -math.inf, -math.inf))
    for obj in objects:
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            mins.x = min(mins.x, world.x)
            mins.y = min(mins.y, world.y)
            mins.z = min(mins.z, world.z)
            maxs.x = max(maxs.x, world.x)
            maxs.y = max(maxs.y, world.y)
            maxs.z = max(maxs.z, world.z)
    return mins, maxs


def normalize(objects: list[bpy.types.Object]) -> tuple[Vector, float]:
    mins, maxs = world_bbox(objects)
    center = (mins + maxs) / 2
    offset = Vector((-center.x, -center.y, -mins.z))
    for obj in objects:
        obj.location += offset
    bpy.context.view_layer.update()
    mins, maxs = world_bbox(objects)
    size = maxs - mins
    return (mins + maxs) / 2, max(size.x, size.y, size.z)


def setup_scene(size: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in bpy.types.RenderEngine.__subclasses__()} else "BLENDER_EEVEE"
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("OrthoWorld") if not bpy.data.worlds else bpy.data.worlds[0]
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (1, 1, 1, 1)
        bg.inputs[1].default_value = 1.0
    for name, location, energy in [
        ("Key", (4, -6, 6), 4.0),
        ("Fill", (-5, 4, 3), 2.0),
        ("Top", (0, 0, 8), 2.5),
    ]:
        data = bpy.data.lights.new(name, type="SUN")
        data.energy = energy
        obj = bpy.data.objects.new(name, data)
        obj.location = location
        obj.rotation_euler = (math.radians(50), 0, math.radians(35))
        bpy.context.collection.objects.link(obj)


def render_view(name: str, center: Vector, ortho_scale: float, output_dir: Path) -> Path:
    direction, rotation = VIEWS[name]
    distance = max(ortho_scale * 3, 5)
    camera_data = bpy.data.cameras.new(f"Ortho_{name}")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = ortho_scale
    camera_data.clip_start = 0.01
    camera_data.clip_end = distance * 4
    camera = bpy.data.objects.new(f"Ortho_{name}", camera_data)
    camera.location = center + Vector(direction) * distance
    camera.rotation_euler = rotation
    bpy.context.collection.objects.link(camera)
    bpy.context.scene.camera = camera
    output = output_dir / f"{name}.png"
    bpy.context.scene.render.filepath = str(output)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(camera_data)
    return output


def make_sheet(outputs: dict[str, Path], output_dir: Path) -> None:
    try:
        from PIL import Image
    except Exception as exc:
        print(f"Sheet skipped: Pillow unavailable ({exc!r})")
        return
    order = ["front", "left", "back", "right", "top", "bottom"]
    images = [Image.open(outputs[name]).convert("RGB") for name in order if name in outputs]
    if not images:
        return
    w, h = images[0].size
    sheet = Image.new("RGB", (w * 4, h * 2), "white")
    positions = [(0, 0), (1, 0), (2, 0), (3, 0), (1, 1), (2, 1)]
    for image, (col, row) in zip(images, positions):
        sheet.paste(image, (col * w, row * h))
    sheet.save(output_dir / "ortho_sheet.png")


def main() -> int:
    args = parse_args()
    input_path = Path(args.input).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    clear_scene()
    objects = import_mesh(input_path)
    center, max_size = normalize(objects)
    setup_scene(args.size)
    ortho_scale = max_size * args.margin
    outputs = {}
    for name in [item.strip() for item in args.views.split(",") if item.strip()]:
        if name not in VIEWS:
            raise ValueError(f"Unknown view: {name}")
        outputs[name] = render_view(name, center, ortho_scale, output_dir)
        print(f"Rendered {name}: {outputs[name]}")
    if args.sheet:
        make_sheet(outputs, output_dir)
    print(f"Orthographic views written to {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
