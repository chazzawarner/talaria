"""Shapes and materials for building craft in Blender. A model's build.py runs this first.

Expects `TEX_DIR`. Every shape lands in a named group, and `joined` makes each group one object.
"""

import math
import random
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

TEX = Path(globals()["TEX_DIR"])
rnd = random.Random(4)

bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
scene = bpy.context.scene


def material(
    name,
    color=None,
    rough=0.5,
    metal=0.0,
    base=None,
    normal=None,
    orm=None,
    bump=1.0,
    both=False,
    alpha=False,
    tint=False,
):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, link = m.node_tree.nodes, m.node_tree.links.new
    b = n["Principled BSDF"]
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
    if color:
        b.inputs["Base Color"].default_value = (*color, 1)

    def image(file, data):
        t = n.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(TEX / f"{file}.png"), check_existing=True)
        if data:
            t.image.colorspace_settings.name = "Non-Color"
        return t

    if base:
        t = image(base, False)
        if tint:  # times the colour that `tinted` gave each corner
            mix, own = n.new("ShaderNodeMix"), n.new("ShaderNodeVertexColor")
            mix.data_type, mix.blend_type, own.layer_name = "RGBA", "MULTIPLY", "Tint"
            mix.inputs["Factor"].default_value = 1
            link(t.outputs["Color"], mix.inputs["A"])
            link(own.outputs["Color"], mix.inputs["B"])
            link(mix.outputs["Result"], b.inputs["Base Color"])
        else:
            link(t.outputs["Color"], b.inputs["Base Color"])
        if alpha:
            link(t.outputs["Alpha"], b.inputs["Alpha"])
    if normal:
        k = n.new("ShaderNodeNormalMap")
        k.inputs["Strength"].default_value = bump
        link(image(normal, True).outputs["Color"], k.inputs["Color"])
        link(k.outputs["Normal"], b.inputs["Normal"])
    if orm:
        s = n.new("ShaderNodeSeparateColor")
        link(image(orm, True).outputs["Color"], s.inputs["Color"])
        link(s.outputs["Green"], b.inputs["Roughness"])
        link(s.outputs["Blue"], b.inputs["Metallic"])
    m.use_backface_culling = not both
    return m


groups: dict[str, list] = {}


def add(group, mesh, mat, matrix=None, smooth=True):
    if matrix is not None:
        mesh.transform(matrix)
    mesh.materials.append(mat)
    if smooth:
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(38))
    groups.setdefault(group, []).append(mesh)


def tinted(mesh, colour):
    """Gives each vertex colour(x, y, z), for a material with `tint`. Call it once in place."""
    layer = mesh.color_attributes.new("Tint", "FLOAT_COLOR", "POINT")
    for i, v in enumerate(mesh.vertices):
        layer.data[i].color = (*colour(*v.co), 1)
    return mesh


def grid(rows, cols, at, uv, close=False):
    """A sheet through at(i, j), with texture coordinates uv(i, j)."""
    n = cols if close else cols + 1
    verts = [at(i, j) for i in range(rows + 1) for j in range(n)]
    faces, tex = [], []
    for i in range(rows):
        for j in range(cols):
            a, b = i * n + j, i * n + (j + 1) % n
            faces.append((a, b, b + n, a + n))
            tex += [uv(i, j), uv(i, j + 1), uv(i + 1, j + 1), uv(i + 1, j)]
    m = bpy.data.meshes.new("part")
    m.from_pydata(verts, [], faces)
    layer = m.uv_layers.new(name="UVMap")
    for k, t in enumerate(tex):
        layer.data[k].uv = t
    m.update()
    return m


def lathe(profile, seg=32, tile=(1, 1)):
    """Turns (radius, height) points about z. Listed bottom to top, its outside faces out."""
    n = len(profile) - 1
    return grid(
        n,
        seg,
        lambda i, j: (
            profile[i][0] * math.cos(2 * math.pi * j / seg),
            profile[i][0] * math.sin(2 * math.pi * j / seg),
            profile[i][1],
        ),
        lambda i, j: (j / seg * tile[0], i / n * tile[1]),
        close=True,
    )


def ring_of(r, x, a):
    """For craft that lie along x: a place r from that axis, at angle a from +y towards +z."""
    return (x, r * math.cos(a), r * math.sin(a))


def surface(group, rows, cols, at, mat, tex, smooth_=True):
    add(group, grid(rows, cols, at, tex, close=False), mat, smooth=smooth_)


def turned(group, profile, mat, seg=96, tile=(8, 1), a0=0.0, a1=2 * math.pi):
    """(x, radius) pairs turned about x. Listed from the back forwards, the outside faces out."""
    n = len(profile) - 1
    surface(
        group, n, seg,
        lambda i, j: ring_of(profile[i][1], profile[i][0], a0 + (a1 - a0) * j / seg), mat,
        lambda i, j: (j / seg * tile[0], i / n * tile[1]),
    )  # fmt: skip


TO_X = Matrix(((0, 0, 1, 0), (0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 0, 1)))  # a lathe's z to x


def along(a, b):
    """Takes +z at the origin to the line from a towards b."""
    a, b = Vector(a), Vector(b)
    return Matrix.Translation(a) @ (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4()


def tube(group, a, b, r, mat, seg=14, r2=None, tile=3.0):
    length = (Vector(b) - Vector(a)).length
    r2 = r if r2 is None else r2
    m = lathe([(0, 0), (r, 0), (r2, length), (0, length)], seg)
    # Wrap textures at an even size along the tube.
    for poly in m.polygons:
        ring = poly.loop_indices[0] // (4 * seg)
        for k in poly.loop_indices:
            u, _ = m.uv_layers[0].data[k].uv
            z = m.vertices[m.loops[k].vertex_index].co.z
            m.uv_layers[0].data[k].uv = (
                u * max(1, round(2 * math.pi * r * tile)),
                z * tile if ring == 1 else 0,
            )
    add(group, m, mat, along(a, b))


def pipe(group, points, r, mat, seg=8, close=False):
    """A bent tube through points."""
    p = [Vector(q) for q in points]
    n = len(p)
    frames, side = [], None
    for i in range(n):
        ahead = p[(i + 1) % n if close else min(i + 1, n - 1)]
        back = p[(i - 1) % n if close else max(i - 1, 0)]
        t = (ahead - back).normalized()
        if side is None:
            side = t.orthogonal().normalized()
        side = (side - t * side.dot(t)).normalized()
        frames.append((side, t.cross(side)))
    rows = n if close else n - 1

    def at(i, j):
        (u, v), c, a = frames[i % n], p[i % n], 2 * math.pi * j / seg
        return c + r * (math.cos(a) * u + math.sin(a) * v)

    m = grid(rows, seg, at, lambda i, j: (j / seg, i / 4), close=True)
    add(group, m, mat)


def arc(a, b, lift, n=10):
    """Points from a to b that bow out by `lift`."""
    a, b, lift = Vector(a), Vector(b), Vector(lift)
    return [a.lerp(b, i / n) + lift * math.sin(math.pi * i / n) for i in range(n + 1)]


def box(group, centre, size, mat, turn=None, bevel=0.006, tile=2.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((*size, 1)))
    if bevel:
        bmesh.ops.bevel(
            bm, geom=bm.edges[:], offset=min(bevel, min(size) / 4), segments=1, affect="EDGES"
        )
    layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        i = max(range(3), key=lambda k: abs(f.normal[k]))
        for corner in f.loops:
            c = corner.vert.co
            corner[layer].uv = (c[(i + 1) % 3] * tile, c[(i + 2) % 3] * tile)
    m = bpy.data.meshes.new("box")
    bm.to_mesh(m)
    bm.free()
    turn = turn.to_matrix().to_4x4() if isinstance(turn, Quaternion) else (turn or Matrix())
    add(group, m, mat, Matrix.Translation(centre) @ turn, smooth=False)


def slab(group, outline, z0, z1, face, edge, holes=(), tile=1.6):
    """A flat deck. Holes are drawn as outlines too."""
    bm = bmesh.new()
    loops = [outline, *holes]
    for pts in loops:
        vs = [bm.verts.new((x, y, z0)) for x, y in pts]
        for i in range(len(vs)):
            bm.edges.new((vs[i], vs[(i + 1) % len(vs)]))
    bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=bm.edges[:])
    got = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    bmesh.ops.translate(
        bm, verts=[v for v in got["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(0, 0, z1 - z0)
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    layer = bm.loops.layers.uv.new("UVMap")
    for part, mat in ((True, face), (False, edge)):
        copy = bm.copy()
        layer = copy.loops.layers.uv.active
        wrong = [f for f in copy.faces if (abs(f.normal.z) > 0.7) != part]
        bmesh.ops.delete(copy, geom=wrong, context="FACES")
        for f in copy.faces:
            for corner in f.loops:
                c = corner.vert.co
                corner[layer].uv = (c.x * tile, c.y * tile) if part else ((c.x + c.y) * 3, c.z * 3)
        m = bpy.data.meshes.new("slab")
        copy.to_mesh(m)
        copy.free()
        add(group, m, mat, smooth=False)
    bm.free()


def circle(cx, cy, r, n=40):
    return [
        (cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
        for i in range(n)
    ]


def sheet(group, corners, mat, uv=((0, 0), (1, 0), (1, 1), (0, 1)), n=(1, 1), bump=0.0, tile=None):
    """A sheet with four corners, counter-clockwise from outside, crumpled inside by `bump`."""
    a, b, c, d = map(Vector, corners)
    out = (b - a).cross(d - a).normalized()
    creases = [
        (rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0, 9), rnd.uniform(4, 15))
        for _ in range(9)
    ]

    def at(i, j):
        u, v = j / n[0], i / n[1]
        p = a.lerp(b, u).lerp(d.lerp(c, u), v)
        if bump:
            fold = (
                sum(abs(math.sin(w * (cx * u + cy * v) + p0)) for cx, cy, p0, w in creases) / 9
                - 0.6
            )
            hold = min(1.0, 12 * min(u, 1 - u, v, 1 - v))
            p = p + out * bump * hold * (fold * 2 + 0.6)
        return p

    if tile:
        wide, high = (b - a).length * tile, (d - a).length * tile
        off = (rnd.random(), rnd.random())
        m = grid(n[1], n[0], at, lambda i, j: (off[0] + j / n[0] * wide, off[1] + i / n[1] * high))
    else:

        def tex(i, j):
            u, v = j / n[0], i / n[1]
            lo = [uv[0][k] + (uv[1][k] - uv[0][k]) * u for k in (0, 1)]
            hi = [uv[3][k] + (uv[2][k] - uv[3][k]) * u for k in (0, 1)]
            return [lo[k] + (hi[k] - lo[k]) * v for k in (0, 1)]

        m = grid(n[1], n[0], at, tex)
    add(group, m, mat)


def empty(name, at, parent=None):
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = 0.08
    o.location = at
    o.parent = parent
    scene.collection.objects.link(o)
    return o


def joined(name):
    parts = []
    for m in groups[name]:
        o = bpy.data.objects.new(name, m)
        scene.collection.objects.link(o)
        parts.append(o)
    with bpy.context.temp_override(
        active_object=parts[0], selected_editable_objects=parts, selected_objects=parts
    ):
        bpy.ops.object.join()
    o = parts[0]
    o.name = o.data.name = name
    return o


def save(blend, glb):
    """The Blender file with its textures inside, and the GLB the app loads."""
    for image in list(bpy.data.images):
        if image.users == 0:
            bpy.data.images.remove(image)
    bpy.ops.file.pack_all()
    for image in bpy.data.images:  # where they came from is nobody's business
        image.filepath = image.filepath_raw = "//" + Path(image.filepath).name
        for packed in image.packed_files:
            packed.filepath = image.filepath
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
    bpy.ops.export_scene.gltf(
        filepath=glb, export_format="GLB", export_yup=False, export_image_format="WEBP",
        export_image_quality=88, export_tangents=False, export_animations=False,
        export_cameras=False, export_lights=False, export_extras=False,
    )  # fmt: skip
