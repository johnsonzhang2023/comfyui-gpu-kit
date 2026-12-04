"""Project orthographic multi-view images onto a white mesh in Blender.

Light replacement for the ComfyUI-3D-Pack texturing route. Run headless:

  blender -b --python blender_project_texture.py -- \
    --mesh white_mesh.glb --views-dir mv_draft --out textured.glb

Views directory holds front/back/left/right/top/bottom PNGs (any subset).
Convention matches blender_mesh_to_ortho_views.py: mesh front faces -Y,
lowest point at Z=0 after centering. Colors are projected per-vertex with
raycast visibility checks, blended by facing ratio, then baked to a UV
image texture and exported as GLB.
"""

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

VIEWS = {
    "front": Vector((0, -1, 0)),
    "back": Vector((0, 1, 0)),
    "left": Vector((-1, 0, 0)),
    "right": Vector((1, 0, 0)),
    "top": Vector((0, 0, 1)),
    "bottom": Vector((0, 0, -1)),
}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--mesh", required=True)
    parser.add_argument("--views-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--texture-size", type=int, default=2048)
    return parser.parse_args(argv)


def import_mesh(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    suffix = Path(path).suffix.lower()
    if suffix in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=path)
    elif suffix == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif suffix == ".stl":
        bpy.ops.wm.stl_import(filepath=path)
    elif suffix == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise ValueError(f"Unsupported mesh format: {suffix}")
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        raise RuntimeError("No mesh object imported")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    return bpy.context.view_layer.objects.active


def normalize(obj):
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    center = sum(corners, Vector()) / len(corners)
    min_z = min(c.z for c in corners)
    obj.location -= Vector((center.x, center.y, min_z))
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    size = max(max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3))
    return size


def ensure_uv(obj):
    if obj.data.uv_layers:
        return
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.003)
    bpy.ops.object.mode_set(mode="OBJECT")


def load_image(path):
    img = bpy.data.images.load(str(path))
    w, h = img.size
    px = list(img.pixels)
    return w, h, px


def sample(img, u, v):
    w, h, px = img
    x = min(w - 1, max(0, int(u * w)))
    y = min(h - 1, max(0, int(v * h)))
    i = (y * w + x) * 4
    return px[i], px[i + 1], px[i + 2], px[i + 3]


def project(obj, views, size):
    deps = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(deps)
    mesh = eval_obj.to_mesh()
    mesh.calc_loop_triangles()
    normals = [v.normal.copy() for v in mesh.vertices]
    colors = [[0.0, 0.0, 0.0, 0.0] for _ in mesh.vertices]
    center = Vector((0, 0, size / 2))
    for name, direction in views.items():
        img = load_image(views[name])
        cam_pos = center + direction * size * 2
        up = Vector((0, 0, 1)) if abs(direction.z) < 0.9 else Vector((0, 1, 0))
        right = direction.cross(up).normalized()
        true_up = right.cross(direction).normalized()
        for i, vert in enumerate(mesh.vertices):
            facing = normals[i].dot(-direction)
            if facing <= 0.05:
                continue
            world = eval_obj.matrix_world @ vert.co
            hit, loc, *_ = bpy.context.scene.ray_cast(deps, cam_pos, (world - cam_pos).normalized())
            if hit and (loc - world).length > size * 0.01:
                continue
            rel = world - center
            u = rel.dot(right) / size + 0.5
            v = rel.dot(true_up) / size + 0.5
            if not (0.0 <= u <= 1.0 and 0.0 <= v <= 1.0):
                continue
            r, g, b, a = sample(img, u, v)
            if a < 0.05:
                continue
            wgt = facing * a
            c = colors[i]
            c[0] += r * wgt
            c[1] += g * wgt
            c[2] += b * wgt
            c[3] += wgt
    # Fill uncolored vertices from nearest colored neighbor (simple dilation).
    for _ in range(8):
        changed = False
        for edge in mesh.edges:
            a, b = edge.vertices
            if colors[a][3] == 0 and colors[b][3] > 0:
                colors[a] = colors[b][:]
                changed = True
            elif colors[b][3] == 0 and colors[a][3] > 0:
                colors[b] = colors[a][:]
                changed = True
        if not changed:
            break
    out = []
    for c in colors:
        if c[3] > 0:
            out.append((c[0] / c[3], c[1] / c[3], c[2] / c[3], 1.0))
        else:
            out.append((0.8, 0.8, 0.8, 1.0))
    return mesh, out


def bake_and_export(obj, mesh, colors, out_path, tex_size):
    attr = mesh.color_attributes.new(name="projected", type="FLOAT_COLOR", domain="POINT")
    for i, c in enumerate(colors):
        attr.data[i].color = c
    mat = bpy.data.materials.new("projected_mat")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = nodes["Principled BSDF"]
    vcol = nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "projected"
    mat.node_tree.links.new(vcol.outputs["Color"], bsdf.inputs["Base Color"])
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.new("projected_texture", tex_size, tex_size)
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    bpy.context.view_layer.objects.active = obj
    nodes.active = tex
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=8)
    tex.image.pack()
    bpy.ops.export_scene.gltf(filepath=out_path, export_format="GLB", export_image_format="AUTO")
    print(f"Exported textured mesh: {out_path}")


def main():
    args = parse_args()
    views_dir = Path(args.views_dir)
    views = {}
    for name in VIEWS:
        for ext in (".png", ".jpg", ".jpeg"):
            candidate = views_dir / f"{name}{ext}"
            if candidate.is_file():
                views[name] = candidate
                break
    if not views:
        raise RuntimeError(f"No view images found in {views_dir}")
    obj = import_mesh(args.mesh)
    size = normalize(obj)
    ensure_uv(obj)
    mesh, colors = project(obj, views, size)
    obj.data = mesh
    bake_and_export(obj, mesh, colors, args.out, args.texture_size)


if __name__ == "__main__":
    main()
