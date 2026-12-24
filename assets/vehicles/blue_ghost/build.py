"""Builds Firefly's Blue Ghost Mission 1 lander in Blender, rigged and textured. See README.md.

Metres; x east, y north, z up as it stands on the Moon, with the undersides of the pads at z = 0.
Moving parts are their own objects, each with its origin at its joint:
  piston_0..3 slide along their strut (local +z) and carry pad_0..3 on ball joints;
  antenna_pan > antenna_tilt, and lexi_pan > lexi_tilt, are two-axis gimbals.
Empties rcs_0..7 and main_engine sit in the middle of each nozzle's exit.
"""

import math
import random
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

TEX = Path(globals()["TEX_DIR"])
QUARTERS = ((1, 1), (-1, 1), (-1, -1), (1, -1))
PAD, JOINT_Z, PAD_R = 1.165, 0.06, 0.2475
TOP, TOP_Z = 0.60, 1.75
RCS = [
    (1.176, -0.113),
    (1.176, 0.113),
    (0.113, 1.176),
    (-0.113, 1.176),
    (-1.176, 0.113),
    (-1.176, -0.113),
    (-0.113, -1.176),
    (0.113, -1.176),
]
rnd = random.Random(4)

bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
scene = bpy.context.scene


# Materials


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


FOIL = material("foil", base="foil_base", normal="foil_normal", orm="foil_orm", metal=1, both=True)
WRAP = material("foil_wrap", (0.80, 0.38, 0.10), 0.2, 1, normal="foil_normal", bump=0.25)
SILVER = material("foil_silver", (0.80, 0.80, 0.82), 0.25, 1, normal="foil_normal", both=True)
CARBON = material("carbon", base="carbon_base", normal="carbon_normal", rough=0.32, metal=0.1)
METAL = material("metal", base="metal_base", orm="metal_orm", metal=1)
TITANIUM = material("titanium", (0.36, 0.35, 0.34), 0.42, 0.9)
BELL = material("engine_bell", base="heat_base", rough=0.34, metal=0.95, both=True)
CLOTH = material("blanket", base="cloth_base", normal="cloth_normal", rough=0.85, both=True)
PLEATS = material("heat_shield", (0.72, 0.52, 0.22), 0.34, 1, both=True)
SOLAR = material("solar_side", base="solar_side", rough=0.22, metal=0.0)
SOLAR_TOP = material("solar_top", base="solar_top", rough=0.22, metal=0.0)
WHITE = material("white_paint", (0.80, 0.80, 0.78), 0.55)
BLACK = material("black", (0.012, 0.012, 0.014), 0.45)
GLASS = material("lens", (0.01, 0.015, 0.03), 0.05)
BLUE = material("retroreflector", (0.05, 0.22, 0.55), 0.08, 0.3)
COPPER = material("copper", (0.72, 0.34, 0.16), 0.3, 1)
RED = material("red_tag", (0.62, 0.03, 0.02), 0.5)
YELLOW = material("kapton", (0.85, 0.55, 0.08), 0.3, 0.6)
ARRAY = material("antenna_face", base="array", rough=0.5)
FLAG = material("decal_flag", base="flag", rough=0.5)
TARGET = material("decal_target", base="target", rough=0.5, alpha=True)
EMBLEM = material("decal_emblem", base="emblem", rough=0.5, alpha=True)
BARE = material("decal_emblem_bare", base="emblem_bare", rough=0.5, alpha=True)


# Shapes. Every one lands in a group, and each group becomes one object.

groups: dict[str, list] = {}


def add(group, mesh, mat, matrix=None, smooth=True):
    if matrix is not None:
        mesh.transform(matrix)
    mesh.materials.append(mat)
    if smooth:
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(38))
    groups.setdefault(group, []).append(mesh)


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


# The legs. Two smaller struts brace each main one; a piston comes out of its foot.

for k, (sx, sy) in enumerate(QUARTERS):
    joint, top = Vector((sx * PAD, sy * PAD, JOINT_Z)), Vector((sx * TOP, sy * TOP, TOP_Z))
    up = (top - joint).normalized()
    at = lambda s, joint=joint, up=up: joint + up * s  # noqa: E731
    length = (top - joint).length
    tube("body", at(0.30), at(length - 0.07), 0.046, WRAP, 24, tile=2.5)
    for z in (0.55, 0.95, 1.35):
        tube("body", at(z), at(z + 0.012), 0.0475, YELLOW, 24)
    tube("body", at(length - 0.07), at(length), 0.046, TITANIUM, 24, r2=0.018)
    box("body", top + Vector((0, 0, 0.02)), (0.07, 0.07, 0.06), TITANIUM)
    # The fitting: a sleeve with two branches.
    tube("body", at(0.125), at(0.145), 0.043, METAL, 24)
    tube("body", at(0.145), at(0.32), 0.050, TITANIUM, 24, r2=0.053)
    tube("body", at(0.32), at(0.335), 0.056, METAL, 24, r2=0.047)
    for hip in (Vector((sx * 0.424, sy * 1.023, 0.70)), Vector((sx * 1.026, sy * 0.424, 0.70))):
        root = at(0.20)
        d = (hip - root).normalized()
        tube("body", root, root + d * 0.13, 0.030, TITANIUM, 16, r2=0.022)
        tube("body", root + d * 0.13, hip - d * 0.03, 0.0185, WRAP, 16)
        tube("body", hip - d * 0.04, hip, 0.016, METAL, 12)
        box("body", hip + Vector((0, 0, -0.005)), (0.075, 0.055, 0.02), METAL)
        tube("body", hip + Vector((0, 0, -0.03)), hip, 0.022, TITANIUM, 12)
    # Sensor cable, taped down the leg.
    wire = [
        at(s)
        + Vector((sy * 0.05, -sx * 0.05, 0))
        + 0.006 * Vector((math.sin(9 * s), math.cos(7 * s), 0))
        for s in np.linspace(0.34, length - 0.1, 30)
    ]
    pipe("body", wire, 0.0035, BLACK, 6)

    # In its own axes: +z up the strut from the ball joint.
    p = f"piston_{k}"
    tube(p, (0, 0, 0.012), (0, 0, 0.05), 0.018, METAL, 20, r2=0.026)
    tube(p, (0, 0, 0.05), (0, 0, 0.115), 0.026, METAL, 24, r2=0.036)
    tube(p, (0, 0, 0.115), (0, 0, 0.29), 0.036, METAL, 24)
    ball = lathe(
        [(0.026 * math.sin(a), -0.026 * math.cos(a)) for a in np.linspace(0, math.pi, 12)], 20
    )
    add(p, ball, METAL)
    # The pad: a dish. z is up from the joint.
    q, n = f"pad_{k}", 12
    depth = lambda r: 0.058 * (r / PAD_R) ** 2  # noqa: E731
    rs = [PAD_R * i / n for i in range(n + 1)]
    under = [(max(r, 1e-4), depth(r) - JOINT_Z) for r in rs]
    m = lathe([*under, (PAD_R + 0.003, depth(PAD_R) + 0.004 - JOINT_Z)], 56, (6, 2))
    add(q, m, CARBON)
    inner = [(max(r, 1e-4), depth(r) + 0.007 - JOINT_Z) for r in reversed(rs)]
    m = lathe([(PAD_R + 0.003, depth(PAD_R) + 0.004 - JOINT_Z), *inner], 56, (3, 1))
    for loop, tex in zip(m.loops, m.uv_layers[0].data, strict=True):
        c = m.vertices[loop.vertex_index].co
        tex.uv = (c.x * 2.4 + k * 0.3, c.y * 2.4)
    add(q, m, FOIL)
    for a in range(6):  # stitched seams
        c, s = math.cos(a * math.pi / 3 + 0.3), math.sin(a * math.pi / 3 + 0.3)
        pipe(
            q,
            [
                (c * r, s * r, depth(r) + 0.009 - JOINT_Z)
                for r in np.linspace(0.06, PAD_R - 0.01, 9)
            ],
            0.0022,
            YELLOW,
            5,
        )
    add(
        q,
        lathe(
            [(0.058, -0.052), (0.055, -0.02), (0.034, 0.004), (0.028, 0.004), (0.027, -0.012)], 28
        ),
        TITANIUM,
    )
    # Four contact sensors round the socket, wired up to the leg.
    for a in range(4):
        c, s = math.cos(a * math.pi / 2 + 0.4), math.sin(a * math.pi / 2 + 0.4)
        tube(q, (0.085 * c, 0.085 * s, -0.047), (0.085 * c, 0.085 * s, -0.022), 0.011, METAL, 12)
        tube(
            q,
            (0.085 * c, 0.085 * s, -0.022),
            (0.085 * c, 0.085 * s, -0.016),
            0.007,
            RED if a == 0 else BLACK,
            10,
        )
        pipe(
            q,
            arc((0.085 * c, 0.085 * s, -0.018), (0.034 * c, 0.034 * s, 0.0), (0, 0, 0.022), 8),
            0.002,
            YELLOW,
            5,
        )


# Decks


def rim(r, flat, half, cut=False):
    """The lower deck: a disc of radius r with square shoulders out to x = flat at the panels."""
    pts = []
    for a in range(0, 360, 5):
        t = math.radians(a)
        x, y = r * math.cos(t), r * math.sin(t)
        if abs(y) <= half and abs(x) > 0.5:
            continue
        pts.append((x, max(-1.133, min(1.133, y)), a))
    out = []
    for i, (x, y, a) in enumerate(pts):
        b = pts[i - 1]
        if b[0] * x > 0 and b[1] * y < 0 and abs(x) > 0.5:
            sx, sy = math.copysign(1, x), math.copysign(1, y)
            out += [(sx * flat, -sy * half), (sx * flat, sy * half)]
        if not (cut and 295 < a < 335):  # the arm's bay
            out.append((x, y))
    return out


lower = rim(1.17, 1.137, 0.597, cut=True)


def capsule(cx, cy, half, r, n=8):
    """A slot along a diagonal, for a tank lying through a deck."""
    d = Vector((1, -1)).normalized()
    out = []
    for side in (1, -1):
        a0 = math.atan2(d.y, d.x) + (0 if side == 1 else math.pi)
        for i in range(n + 1):
            a = a0 - math.pi / 2 + math.pi * i / n
            out.append(
                (cx + side * d.x * half + r * math.cos(a), cy + side * d.y * half + r * math.sin(a))
            )
    return out


HELIUM = ((0.568, 0.573), (-0.574, -0.574))
slab(
    "body",
    lower,
    0.705,
    0.745,
    SILVER,
    FOIL,
    [circle(0, 0, 0.56), *(capsule(x, y, 0.225, 0.20) for x, y in HELIUM)],
)
upper = []
for sx, sy, order in ((1, 1, 1), (-1, 1, -1), (-1, -1, 1), (1, -1, -1)):
    side = [
        (sx * 0.86, sy * 0.60),
        (sx * 0.72, sy * 0.68),
        (sx * 0.45, sy * 0.79),
        (sx * 0.15, sy * 0.84),
    ]
    upper += side[::order]
slab("body", upper, 1.80, 1.845, FOIL, FOIL)
slab(
    "body", [(-0.05, -0.56), (0.80, -0.56), (0.80, 0.56), (-0.05, 0.56)], 1.905, 1.922, BLACK, FOIL
)
for x in (0.0, 0.75):
    for y in (-0.5, 0.5):
        tube("body", (x, y, 1.845), (x, y, 1.905), 0.014, YELLOW, 10)
sheet(
    "body",
    [(0.0, -0.53, 1.9235), (0.77, -0.53, 1.9235), (0.77, 0.53, 1.9235), (0.0, 0.53, 1.9235)],
    SOLAR_TOP,
)

# Tanks, the truss, and the foil that hides most of both.

dome = [(0.27 * math.cos(a), 0.17 * math.sin(a)) for a in np.linspace(0, math.pi / 2, 9)]
profile = [(max(r, 1e-4), 0.95 - z) for r, z in reversed(dome)] + [
    (max(r, 1e-4), 1.55 + z) for r, z in dome
]
for x, y in ((0, 0.5), (0, -0.5), (0.5, 0), (-0.5, 0)):
    add("body", lathe(profile, 40, (12, 9)), CARBON, Matrix.Translation((x, y, 0)))
cap = [(0.205 * math.cos(a), 0.15 * math.sin(a)) for a in np.linspace(0, math.pi / 2, 8)]
profile = [(max(r, 1e-4), -0.285 - z) for r, z in reversed(cap)] + [
    (max(r, 1e-4), 0.285 + z) for r, z in cap
]
for x, y in HELIUM:
    add("body", lathe(profile, 40, (3, 2)), FOIL, along((x, y, 0.735), (x + 1, y - 1, 0.735)))
for sx in (1, -1):
    for sy in (1, -1):
        for foot in ((sx * 0.42, sy * 0.90), (sx * 0.90, sy * 0.42)):
            for head in (
                (sx * 0.46, sy * 0.46),
                (0, sy * 0.68) if abs(foot[0]) < 0.5 else (sx * 0.68, 0),
            ):
                tube("body", (*foot, 0.745), (*head, 1.80), 0.014, CARBON, 10, tile=8)

ring = [(0.55, 0.985, 0.42, 0.755), (0.80, 0.80, 0.555, 0.545), (1.03, 0.56, 0.78, 0.42)]


def corner(i, sx, sy, z):
    x0, y0, x1, y1 = ring[i]
    t = (z - 0.75) / 1.05
    return (sx * (x0 + (x1 - x0) * t), sy * (y0 + (y1 - y0) * t), z)


Z0, Z1 = 0.75, 1.80
for sy in (1, -1):
    a, b = corner(0, -sy * 1, sy, Z0), corner(0, sy * 1, sy, Z0)
    c, d = corner(0, sy * 1, sy, Z1), corner(0, -sy * 1, sy, Z1)
    a, b, c, d = b, a, d, c
    # Three gores with taped seams, as photographed.
    m0, m1 = Vector(a).lerp(Vector(b), 0.24), Vector(a).lerp(Vector(b), 0.76)
    t0, t1 = Vector(d).lerp(Vector(c), 0.42), Vector(d).lerp(Vector(c), 0.58)
    for quad in ((a, m0, t0, d), (m0, m1, t1, t0), (m1, b, c, t1)):
        sheet("body", quad, FOIL, n=(26, 40), bump=0.016, tile=1.3)
    off = Vector((0, sy * 0.012, 0))
    for p, q in ((m0, t0), (m1, t1), (Vector(a), Vector(d)), (Vector(b), Vector(c))):
        for i in range(26):
            u = p.lerp(q, i / 26) + off
            v = p.lerp(q, (i + 0.55) / 26) + off
            tube("body", u, v, 0.0045, YELLOW, 6)
for sx in (1, -1):
    for sy in (1, -1):
        for i in (0, 1):
            quad = [
                corner(i, sx, sy, Z0),
                corner(i + 1, sx, sy, Z0),
                corner(i + 1, sx, sy, Z1),
                corner(i, sx, sy, Z1),
            ]
            if sx * sy > 0:
                quad = [quad[1], quad[0], quad[3], quad[2]]
            sheet("body", quad, FOIL, n=(16, 40), bump=0.014, tile=1.3)
    quad = [
        corner(2, sx, -sx, Z0),
        corner(2, sx, sx, Z0),
        corner(2, sx, sx, Z1),
        corner(2, sx, -sx, Z1),
    ]
    sheet("body", quad, FOIL, n=(20, 20), bump=0.01, tile=1.3)

# Solar panels on the east and west faces, on a gold-backed sheet.
for sx in (1, -1):
    lo, hi = Vector((sx * 1.125, 0, 0.80)), Vector((sx * 0.875, 0, 1.795))
    w0, w1 = 0.665, 0.625
    out = Vector((sx * (hi.z - lo.z), 0, abs(lo.x - hi.x))).normalized()
    quad = [
        lo + Vector((0, -sx * w0, 0)),
        lo + Vector((0, sx * w0, 0)),
        hi + Vector((0, sx * w1, 0)),
        hi + Vector((0, -sx * w1, 0)),
    ]
    sheet("body", quad, SOLAR)
    back = [q - out * 0.018 for q in quad]
    sheet("body", [back[1], back[0], back[3], back[2]], FOIL, n=(12, 12), bump=0.004, tile=1.5)
    for i in range(4):
        a, b = quad[i] - out * 0.009, quad[(i + 1) % 4] - out * 0.009
        tube("body", a, b, 0.0095, METAL if i % 2 else YELLOW, 8)
    # Radiator flaps, one each side of the thrusters.
    for sy in (1, -1):
        p = [
            (sx * 1.137, sy * 0.33, 0.74),
            (sx * 1.137, sy * 0.78, 0.74),
            (sx * 1.36, sy * 0.66, 0.665),
            (sx * 1.36, sy * 0.36, 0.665),
        ]
        if sx * sy > 0:
            p = p[::-1]
        sheet("body", p, WHITE)
        sheet("body", [Vector(v) - Vector((0, 0, 0.008)) for v in p[::-1]], SILVER)

# Markings: a hair in front of the foil.


def decal(centre, wide, high, face_up, face_right, mat):
    c, u, r = Vector(centre), Vector(face_up).normalized(), Vector(face_right).normalized()
    quad = [
        c - r * wide / 2 - u * high / 2,
        c + r * wide / 2 - u * high / 2,
        c + r * wide / 2 + u * high / 2,
        c - r * wide / 2 + u * high / 2,
    ]
    sheet("body", quad, mat)


def on_face(sy, x, z):
    """A point just off the foil of the north or south face."""
    y = 0.985 + (0.755 - 0.985) * (z - 0.75) / 1.05
    return (x, sy * (y + 0.034), z)


lean = Vector((0, 0.23, 1.05))
decal(on_face(-1, 0.0, 1.20), 0.44, 0.44, lean, (1, 0, 0), EMBLEM)
decal(on_face(-1, -0.28, 1.55), 0.28, 0.28 / 1.9, lean, (1, 0, 0), FLAG)
decal(on_face(-1, 0.28, 1.53), 0.32, 0.32, lean, (1, 0, 0), TARGET)
decal(on_face(1, 0.0, 1.30), 0.52, 0.52, Vector((0, -0.23, 1.05)), (-1, 0, 0), BARE)


# Engines


def bell(throat, exit_r, length, n=14):
    """A parabolic nozzle from its exit (z = 0) up to the throat."""
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append((throat + (exit_r - throat) * (1 - t) ** 0.62 if t < 1 else throat, length * t))
    return pts


def nozzle(group, x, y, z, throat, exit_r, length, seg):
    wall = bell(throat, exit_r, length)
    chamber = [(throat, length), (throat * 1.9, length * 1.16), (throat * 1.9, length * 1.36)]
    move = Matrix.Translation((x, y, z))
    add(group, lathe(wall + chamber, seg), BELL, move)
    skin = max(0.0015, exit_r * 0.015)
    inside = [(max(r - skin, 1e-4), h) for r, h in reversed(wall)]
    m = lathe(inside, seg)
    for t in m.uv_layers[0].data:
        t.uv = (t.uv[0], 1 - t.uv[1])
    add(group, m, BELL, move)
    add(
        group,
        lathe(
            [(exit_r - skin, 0), (exit_r + skin, 0), (exit_r + skin, skin * 3), (exit_r, skin * 3)],
            seg,
        ),
        METAL,
        move,
    )
    add(group, lathe([(1e-4, length * 1.02), (throat, length * 1.0)], seg), BLACK, move)


nozzle("body", 0, 0, 0.17, 0.040, 0.22, 0.42, 72)
pleats, inner = 40, 0.115
m = grid(
    5,
    pleats * 2,
    lambda i, j: (lambda r, a: (r * math.cos(a), r * math.sin(a), 0.60 - 0.115 * i / 5))(
        inner + (0.545 + (0.012 if j % 2 else -0.012) - inner) * i / 5, math.pi * j / pleats
    ),
    lambda i, j: (j / 8, i / 5),
    close=True,
)
add("body", m, PLEATS, smooth=False)
add("body", lathe([(0.572, 0.47), (0.590, 0.47), (0.590, 0.705)], 72), BLACK)
add("body", lathe([(0.560, 0.705), (0.560, 0.47), (0.572, 0.47)], 72), BLACK)
pipe(
    "body",
    [
        (0.581 * math.cos(a), 0.581 * math.sin(a), 0.468)
        for a in np.linspace(0, 2 * math.pi, 72, endpoint=False)
    ],
    0.009,
    METAL,
    8,
    close=True,
)
for a in range(4):
    c, s = math.cos(a * math.pi / 2), math.sin(a * math.pi / 2)
    tube("body", (0.54 * c, 0.54 * s, 0.482), (0.575 * c, 0.575 * s, 0.482), 0.008, METAL, 8)


def shield(t, low):
    """Plan of the blanket round a thruster pair, open outwards. t from 0 to 1 along it."""
    path = [
        (-0.235, 0.165),
        (-0.30, 0.09),
        (-0.318, 0.0),
        (-0.315, -0.10),
        (-0.26, -0.19),
        (-0.15, -0.228),
        (0, -0.232),
    ]
    path += [(-x, y) for x, y in reversed(path[:-1])]
    s = t * (len(path) - 1)
    i = min(int(s), len(path) - 2)
    p0, p1, p2, p3 = (Vector(path[max(0, min(len(path) - 1, i + q))]) for q in (-1, 0, 1, 2))
    f = s - i
    p = 0.5 * (
        2 * p1
        + (p2 - p0) * f
        + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f**2
        + (3 * p1 - p0 - 3 * p2 + p3) * f**3
    )
    return p * (0.60 + 0.40 * low)


for pair in range(4):
    turn = Matrix.Rotation(-math.pi / 2 + pair * math.pi / 2, 4, "Z") @ Matrix.Translation(
        (0, 1.176, 0)
    )
    put = lambda p, turn=turn: turn @ Vector(p)  # noqa: E731
    for x in (-0.113, 0.113):
        e = put((x, 0, 0))
        nozzle("body", e.x, e.y, 0.44, 0.014, 0.094, 0.24, 40)
        tube("body", put((x, 0, 0.765)), put((x, 0, 0.80)), 0.040, METAL, 16)
        tube("body", put((x, 0, 0.80)), put((x, 0, 0.87)), 0.024, METAL, 14)
        for s in (-1, 1):  # fuel and oxidiser valves
            tube(
                "body",
                put((x + s * 0.028, 0.0, 0.86)),
                put((x + s * 0.028, 0.0, 0.93)),
                0.016,
                TITANIUM,
                12,
            )
            tube(
                "body",
                put((x + s * 0.028, 0.0, 0.93)),
                put((x + s * 0.028, 0.0, 0.945)),
                0.019,
                YELLOW if s > 0 else METAL,
                6,
            )
            pipe(
                "body",
                arc(
                    put((x + s * 0.028, 0, 0.945)),
                    put((s * 0.045, -0.14, 0.79)),
                    put((0, 0, 0)) - turn.translation + Vector((0, 0, 0.09)),
                ),
                0.005,
                METAL,
                8,
            )
    pipe(
        "body",
        arc(put((-0.141, 0, 0.94)), put((0.141, 0, 0.94)), (0, 0, 0.055), 14),
        0.005,
        METAL,
        8,
    )
    box(
        "body",
        put((0, -0.06, 0.775)),
        (0.34, 0.15, 0.045) if pair % 2 else (0.15, 0.34, 0.045),
        METAL,
    )
    box(
        "body",
        put((0, -0.12, 0.83)),
        (0.09, 0.07, 0.10) if pair % 2 else (0.07, 0.09, 0.10),
        YELLOW,
    )
    for x in (-0.085, 0.085):  # brackets down to the hoop
        tube("body", put((x * 0.6, -0.10, 0.74)), put((x, -0.225, 0.45)), 0.006, TITANIUM, 8)
    N = 40
    for thick, flip in ((0.0, False), (0.007, True)):

        def at(i, j, thick=thick, flip=flip, N=N, put=put):
            low = 1 - i / 8
            p = shield((N - j) / N if flip else j / N, low**0.8)
            size = p.length
            p = p * ((size - thick) / size)
            z = 0.435 + (0.755 - 0.435) * i / 8
            # Scarfed: cut higher where it opens outwards.
            return put((p.x, p.y, z + max(0, p.y) * 0.12 * low))

        m = grid(8, N, at, lambda i, j: (j / 10, i / 8))
        add("body", m, CLOTH)
    hoop = [
        put((*shield(j / N, 1.0), 0.435 + max(0, shield(j / N, 1.0).y) * 0.12))
        for j in range(N + 1)
    ]
    front = [
        Vector(hoop[-1]).lerp(Vector(hoop[0]), i / 10)
        + (put((0, 1, 0)) - put((0, 0, 0))) * 0.05 * math.sin(math.pi * i / 10)
        for i in range(1, 10)
    ]
    pipe("body", [*hoop, *front], 0.0055, METAL, 8, close=True)

# Cold gas thrusters: little clusters at the corners of the lower deck.
for sx, sy in QUARTERS:
    c = Vector((sx * 0.90, sy * 0.70, 0.775))
    box("body", c, (0.05, 0.05, 0.05), METAL)
    for d in (Vector((sx, 0, 0)), Vector((0, sy, 0)), Vector((sx * 0.7, sy * 0.7, 0))):
        tube("body", c + d * 0.02, c + d * 0.06, 0.006, TITANIUM, 10, r2=0.013)

# What it carried.

box(
    "body", (0.70, -0.79, 0.86), (0.30, 0.16, 0.20), METAL, Quaternion((0, 0, 1), math.radians(38))
)  # RadPC
for dx, dz in ((-0.08, 0.05), (0.08, 0.05), (-0.08, -0.05), (0.08, -0.05)):
    p = Vector((0.70, -0.79, 0.86)) + Quaternion((0, 0, 1), math.radians(38)) @ Vector(
        (dx, -0.082, dz)
    )
    box("body", p, (0.035, 0.006, 0.02), RED, Quaternion((0, 0, 1), math.radians(38)), bevel=0)
for x, y, s in (
    (-0.30, -1.04, (0.10, 0.07, 0.09)),
    (0.42, 1.02, (0.13, 0.08, 0.10)),
    (-0.72, 0.86, (0.12, 0.10, 0.12)),
    (0.30, -1.05, (0.08, 0.06, 0.06)),
):
    box("body", (x, y, 0.745 + s[2] / 2), s, FOIL if x < 0 else METAL)
for x, y in (
    (0.14, -1.10),
    (0.33, -1.08),
    (-0.20, 1.08),
    (-0.28, 1.06),
):  # terrain cameras, sun sensors
    tube("body", (x, y, 0.775), (x, y * 1.055, 0.765), 0.024, BLACK, 18, r2=0.028)
    d = Vector((x, y * 1.056, 0.765))
    tube("body", d, d + Vector((0, 0.002 * np.sign(y), 0)), 0.018, GLASS, 18)
for x, y in ((-0.45, 0.72), (0.18, 0.86)):  # navigation cameras look down
    box("body", (x, y, 0.665), (0.07, 0.07, 0.08), METAL)
    tube("body", (x, y, 0.625), (x, y, 0.59), 0.022, BLACK, 18, r2=0.027)
    tube("body", (x, y, 0.5895), (x, y, 0.588), 0.022, GLASS, 18)
for x, y in ((1.16, 0.50), (-1.16, 0.50), (0.80, 0.78), (-0.78, 0.78)):  # SCALPSS
    box("body", (x, y, 0.675), (0.07, 0.055, 0.045), WHITE)
    tube("body", (x, y, 0.655), (x * 0.985, y * 0.985, 0.632), 0.012, BLACK, 14)
# LISTER, the heat-flow drill, under the north-west.
add(
    "body",
    lathe([(0.10, 0.37), (0.118, 0.40), (0.118, 0.70)], 36, (3, 2)),
    SILVER,
    Matrix.Translation((-0.384, 0.858, 0)),
)
add(
    "body",
    lathe([(0.004, 0.17), (0.007, 0.27), (0.02, 0.32), (0.10, 0.355), (0.10, 0.37)], 36),
    COPPER,
    Matrix.Translation((-0.384, 0.858, 0)),
)
# The arm that carries the sample pump, folded under the south-east bay.
arm0, arm1 = Vector((0.22, -0.90, 0.60)), Vector((0.80, -0.62, 0.58))
side = (arm1 - arm0).normalized().cross(Vector((0, 0, 1)))
for s in (-1, 1):
    for z in (-0.028, 0.028):
        tube(
            "body",
            arm0 + side * s * 0.028 + Vector((0, 0, z)),
            arm1 + side * s * 0.028 + Vector((0, 0, z)),
            0.0055,
            WHITE,
            8,
        )
    for i in range(9):
        p, q = arm0.lerp(arm1, i / 9), arm0.lerp(arm1, (i + 1) / 9)
        z = 0.028 if i % 2 else -0.028
        tube(
            "body",
            p + side * s * 0.028 + Vector((0, 0, z)),
            q + side * s * 0.028 + Vector((0, 0, -z)),
            0.004,
            WHITE,
            6,
        )
box("body", arm0, (0.09, 0.09, 0.12), METAL)
tube("body", arm0, arm0 + Vector((0, 0, 0.11)), 0.02, METAL, 12)
tube("body", arm1, arm1 + Vector((0.07, 0.02, -0.02)), 0.055, SILVER, 20, r2=0.075)
box(
    "body", (0.46, -0.80, 0.50), (0.20, 0.14, 0.12), WHITE, Quaternion((0, 0, 1), math.radians(-28))
)
# On the upper deck.
Z = 1.845
box("body", (-0.10, 0.66, Z + 0.05), (0.16, 0.10, 0.10), SILVER)
box("body", (-0.22, -0.70, Z + 0.04), (0.12, 0.10, 0.08), FOIL)
for sx, sy in ((1, -1), (1, 1), (-1, 1)):  # S-band patches
    q = Quaternion((0, 0, 1), math.radians(45 * sx * sy)) @ Quaternion((1, 0, 0), math.radians(30))
    box("body", (sx * 0.84, sy * 0.65, Z + 0.025), (0.10, 0.10, 0.025), WHITE, q)
for x, y, d in ((0.83, 0.12, 1), (0.83, 0.02, 1), (-0.80, 0.10, -1)):  # star trackers
    tube("body", (x, y, Z + 0.035), (x + d * 0.07, y, Z + 0.05), 0.02, BLACK, 18, r2=0.033)
tube("body", (-0.72, 0.42, Z), (-0.72, 0.42, Z + 0.05), 0.02, METAL, 12)  # the laser reflector
tube("body", (-0.72, 0.42, Z + 0.09), (-0.755, 0.42, Z + 0.10), 0.062, METAL, 32)
tube("body", (-0.755, 0.42, Z + 0.10), (-0.757, 0.42, Z + 0.1005), 0.054, BLUE, 32)
for y in (-0.12, 0.05):  # sample catcher and mast
    for x in (-0.12, -0.02):
        tube("body", (x - 0.1, y + 0.02, Z), (x - 0.1, y + 0.02, Z + 0.20), 0.007, METAL, 8)
box("body", (-0.17, -0.015, Z + 0.21), (0.15, 0.22, 0.012), METAL)
tube("body", (-0.17, -0.015, Z), (-0.17, -0.015, Z + 0.15), 0.045, WHITE, 24)
tube("body", (0.05, 0.68, Z), (0.05, 0.68, Z + 0.11), 0.018, METAL, 12)
box("body", (0.05, 0.68, Z + 0.14), (0.075, 0.06, 0.06), WHITE)
for i in range(26):  # harness clips and connectors along the edge
    a = 2 * math.pi * i / 26
    x, y = 0.80 * math.cos(a), 0.74 * math.sin(a)
    if abs(x) < 0.72:
        box("body", (x, y, Z + 0.008), (0.022, 0.016, 0.016), rnd.choice([METAL, YELLOW, BLACK]))
for a, b, h in (
    ((-0.6, 0.3, Z), (-0.15, 0.6, Z), 0.05),
    ((-0.5, -0.5, Z), (-0.2, -0.66, Z), 0.04),
    ((-0.3, 0.2, Z), (-0.2, 0.0, Z), 0.05),
):
    pipe("body", arc(a, b, (0, 0.02, h), 12), 0.006, BLACK, 8)

# Two gimbals. Parts are laid out about the moving joint.


def gimballed(name, at, pan, tilt):
    tube("body", at - Vector((0, 0, 0.10)), at - Vector((0, 0, 0.03)), 0.05, METAL, 24)
    tube(f"{name}_pan", (0, 0, -0.03), (0, 0, 0.0), 0.055, TITANIUM, 24)
    for s in (-1, 1):
        box(f"{name}_pan", (0, s * 0.055, 0.035), (0.05, 0.015, 0.09), TITANIUM)
    tube(f"{name}_tilt", (0, -0.07, 0.05), (0, 0.07, 0.05), 0.016, METAL, 16)
    joints[name] = (at, pan, tilt)


joints = {}
gimballed("antenna", Vector((-0.50, -0.42, Z + 0.10)), math.pi, math.radians(8))
g = "antenna_tilt"  # +x is where it points
tube(g, (0, 0, 0.05), (0.03, 0, 0.16), 0.05, FOIL, 20, r2=0.07)
box(g, (0.055, 0, 0.29), (0.03, 0.62, 0.46), FOIL, bevel=0.004, tile=1.5)
sheet(
    g,
    [
        (0.0725, -0.305, 0.065),
        (0.0725, 0.305, 0.065),
        (0.0725, 0.305, 0.515),
        (0.0725, -0.305, 0.515),
    ],
    ARRAY,
)
box(g, (0.02, 0.0, 0.525), (0.05, 0.20, 0.03), BLACK)
back = 0.0375
for y, z, w, h, mat in (
    (0.20, 0.44, 0.10, 0.10 / 1.9, FLAG),
    (0.07, 0.40, 0.09, 0.09, TARGET),
    (-0.17, 0.33, 0.17, 0.17, EMBLEM),
):
    sheet(
        g,
        [
            (back, y + w / 2, z - h / 2),
            (back, y - w / 2, z - h / 2),
            (back, y - w / 2, z + h / 2),
            (back, y + w / 2, z + h / 2),
        ],
        mat,
    )

gimballed("lexi", Vector((-0.42, 0.16, Z + 0.10)), math.pi, math.radians(28))
g = "lexi_tilt"
box(g, (0, 0, 0.30), (0.185, 0.185, 0.50), FOIL, bevel=0.012)
box(g, (0, 0, 0.57), (0.20, 0.20, 0.10), FOIL, bevel=0.01)
sheet(
    g,
    [
        (-0.075, -0.075, 0.6205),
        (0.075, -0.075, 0.6205),
        (0.075, 0.075, 0.6205),
        (-0.075, 0.075, 0.6205),
    ],
    BLACK,
)
for z in (0.18, 0.40):
    tube(g, (0.09, 0.05, z), (0.105, 0.05, z), 0.012, BLACK, 12)


# Put it together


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


root = empty("blue_ghost", (0, 0, 0))
made = {name: joined(name) for name in groups}
made["body"].parent = root
for k, (sx, sy) in enumerate(QUARTERS):
    joint, top = Vector((sx * PAD, sy * PAD, JOINT_Z)), Vector((sx * TOP, sy * TOP, TOP_Z))
    piston, pad = made[f"piston_{k}"], made[f"pad_{k}"]
    q = Vector((0, 0, 1)).rotation_difference((top - joint).normalized())
    piston.rotation_mode = pad.rotation_mode = "QUATERNION"
    slide = empty(f"leg_{k}", joint, root)
    slide.rotation_mode = "QUATERNION"
    slide.rotation_quaternion = q
    piston.parent, pad.parent = slide, piston
    pad.rotation_quaternion = q.inverted()  # flat, whatever the strut's slope
    stop = piston.constraints.new("LIMIT_LOCATION")
    stop.owner_space = "LOCAL"
    for axis in "xyz":
        setattr(stop, f"use_min_{axis}", True)
        setattr(stop, f"use_max_{axis}", True)
    stop.max_z = 0.11
for name, (at, pan, tilt) in joints.items():
    p, t = made[f"{name}_pan"], made[f"{name}_tilt"]
    p.parent, p.location, p.rotation_euler = root, at, (0, 0, pan)
    t.parent, t.rotation_euler = p, (0, tilt, 0)
for i, (x, y) in enumerate(RCS):
    empty(f"rcs_{i}", (x, y, 0.44), root)
empty("main_engine", (0, 0, 0.17), root)

result = {
    "objects": len(bpy.data.objects),
    "triangles": sum(len(p.vertices) - 2 for o in made.values() for p in o.data.polygons),
}
