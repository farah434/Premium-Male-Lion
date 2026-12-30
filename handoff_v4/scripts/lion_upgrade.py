"""Lion upgrade pass 1: surface repair, strand mane, short body fur, eye colour.

blender --background 00_baseline.blend --python lion_upgrade.py -- --output lion_v4.blend

The input file is never written to. Checkpoints are saved beside --output.
SK_Body keeps its vertex order, original UVs, drivers and actions. Positions are
relaxed (same delta on every shape key) and skin weights change only around the mouth. The old card meshes are
hidden, not deleted.
"""
import bpy, sys, os, argparse
import numpy as np
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

p = argparse.ArgumentParser()
p.add_argument("--output", required=True)
p.add_argument("--density", type=float, default=1.0, help="strand count multiplier (use 0.5 if RAM is tight)")
args = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])

SRC = bpy.data.filepath
OUT = os.path.abspath(args.output)
if not SRC:
    raise SystemExit("Open the baseline .blend first (put it before --python).")
if os.path.normcase(OUT) == os.path.normcase(os.path.abspath(SRC)) or "baseline" in os.path.basename(OUT).lower():
    raise SystemExit("Refusing to write over the source/baseline file.")
if os.path.exists(OUT):
    raise SystemExit("Output already exists; choose a new name: " + OUT)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
missing = [n for n in ("SK_Body", "Lion_Armature", "SK_Mane", "SK_Eye_l", "SK_Eye_r") if n not in bpy.data.objects]
if missing:
    raise SystemExit("This file is not the expected lion build; missing objects: %s" % missing)

rng = np.random.default_rng(7)
body = bpy.data.objects["SK_Body"]
me = body.data
arm = bpy.data.objects["Lion_Armature"]

# build in rest pose
old_pose = arm.data.pose_position
arm.data.pose_position = "REST"


def checkpoint(tag):
    path = OUT[:-6] + "_checkpoint_" + tag + ".blend"
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    print("checkpoint:", path)


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def vec_attr(data, key, width):
    a = np.empty(len(data) * width, np.float32)
    data.foreach_get(key, a)
    return a.reshape(-1, width).astype(np.float64)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


nv = len(me.vertices)
co = vec_attr(me.vertices, "co", 3)
edges = np.empty(len(me.edges) * 2, np.int32)
me.edges.foreach_get("vertices", edges)
edges = edges.reshape(-1, 2)
deg = np.bincount(edges.ravel(), minlength=nv).astype(float)

eyes = []
for n in ("SK_Eye_l", "SK_Eye_r"):
    ob = bpy.data.objects[n]
    c = np.array([ob.matrix_world @ v.co for v in ob.data.vertices])
    eyes.append((c.min(0) + c.max(0)) / 2)
eye_d = np.min([np.linalg.norm(co - e, axis=1) for e in eyes], axis=0)

# mane region: where the original cards are rooted, plus the darkened shell
bvh0 = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
mane_attr = np.ones((nv, 4))
if "mane_dark" in me.attributes:
    mane_attr = vec_attr(me.attributes["mane_dark"].data, "color", 4)
shell = ss(0.02, 0.25, 1 - mane_attr[:, 0])

x, y, z = co.T
face_e = np.sqrt((x / .128) ** 2 + ((z - 1.235) / .155) ** 2)
face_core = (1 - ss(.92, 1.14, face_e)) * (1 - ss(-.98, -.93, y))
face_core += (1 - ss(-1.24, -1.19, y))                                  # muzzle, chin
face_core += (1 - ss(.075, .11, np.abs(x))) * (1 - ss(-1.12, -1.07, y)) * (z > 1.09)
face_core = np.clip(face_core, 0, 1)


def mane_region():
    lim = np.where(z > 1.0, -.34, np.where(z < .82, -.30, -.48))
    w = 1 - ss(lim - .10, lim + .06, y)
    w *= ss(.58, .68, z)
    w *= 1 - ss(.24, .30, np.abs(x)) * (1 - ss(.86, .94, z))
    w *= 1 - face_core
    w *= ss(.045, .065, eye_d)
    return np.clip(w, 0, 1)


mane_w = mane_region()

ear_w = np.zeros(nv)
ear_ids = {body.vertex_groups[n].index for n in ("ear_l", "ear_r") if n in body.vertex_groups}
for v in me.vertices:
    ear_w[v.index] = sum(g.weight for g in v.groups if g.group in ear_ids)
# keep the ears reading clear of the mane (with a little margin around them)
ear_kd_pts = co[ear_w > .5]
if len(ear_kd_pts):
    ekd = KDTree(len(ear_kd_pts))
    for i, q in enumerate(ear_kd_pts):
        ekd.insert(Vector(q), i)
    ekd.balance()
    ear_near = np.array([ekd.find(Vector(q))[2] if q[1] < -.6 else 1.0 for q in co])
    mane_w = mane_w * ss(.012, .045, ear_near)

# ---------------------------------------------------------------- stage 1: surface repair
def lap(pos):
    s = np.zeros_like(pos)
    np.add.at(s, edges[:, 0], pos[edges[:, 1]])
    np.add.at(s, edges[:, 1], pos[edges[:, 0]])
    return s / np.maximum(deg, 1)[:, None] - pos


boundary = np.zeros(nv, bool)
count = {}
for poly in me.polygons:
    for k in poly.edge_keys:
        count[k] = count.get(k, 0) + 1
for (a, b), c in count.items():
    if c == 1:
        boundary[a] = boundary[b] = True


def taubin(pos, w, iters):
    w = w[:, None]
    for _ in range(iters):
        pos = pos + .60 * w * lap(pos)
        pos = pos - .61 * w * lap(pos)
    return pos


def sharp_edges():
    me.update()
    normals = vec_attr(me.polygons, "normal", 3)
    faces = {}
    for poly in me.polygons:
        for k in poly.edge_keys:
            faces.setdefault(k, []).append(poly.index)
    pairs = np.array([f for f in faces.values() if len(f) == 2])
    return int(((normals[pairs[:, 0]] * normals[pairs[:, 1]]).sum(1) < np.cos(np.radians(80))).sum())


before_sharp = sharp_edges()
w_all = np.full(nv, .55)
w_all[z < .12] = .25                                  # keep toes and claws crisp
w_all[(y < -1.33) & (z > 1.17) & (z < 1.27)] = .45    # nose leather
w_all[boundary] = 0
new = taubin(co.copy(), w_all, 6)

# unfold: plain relaxation only around edges that are still folded
for _ in range(3):
    n = lap(new)
    elen = np.zeros(nv)
    d = np.linalg.norm(new[edges[:, 0]] - new[edges[:, 1]], axis=1)
    np.add.at(elen, edges[:, 0], d)
    np.add.at(elen, edges[:, 1], d)
    elen /= np.maximum(deg, 1)
    spike = ss(.30, .60, np.linalg.norm(n, axis=1) / np.maximum(elen, 1e-6))
    spike[boundary | (z < .12)] = 0
    new += .7 * spike[:, None] * n

# mane shell and chin lump: heavier fairing
heavy = np.clip(mane_w * np.maximum(shell, .5), 0, 1)
chin = ((y < -1.19) & (y > -1.40) & (z < 1.125) & (z > 1.0) & (np.abs(x) < .09)).astype(float)
heavy = np.maximum(heavy, chin * .8)
heavy[boundary] = 0
new = taubin(new, heavy * .95, 30)

# tuck the protruding chin pad slightly up and back
cw = (1 - ss(1.085, 1.125, new[:, 2])) * ss(1.0, 1.02, new[:, 2]) * (1 - ss(.05, .085, np.abs(new[:, 0])))
cw *= (1 - ss(-1.24, -1.19, new[:, 1])) * ss(-1.40, -1.37, new[:, 1])
new[:, 2] += .012 * cw
new[:, 1] += .012 * cw

delta = new - co
if me.shape_keys:
    for kb in me.shape_keys.key_blocks:
        k = vec_attr(kb.data, "co", 3) + delta
        kb.data.foreach_set("co", k.ravel().astype(np.float32))
me.vertices.foreach_set("co", new.ravel().astype(np.float32))
me.update()
co = new
x, y, z = co.T
print("sharp edges (>80 deg): %d -> %d" % (before_sharp, sharp_edges()))
if "mane_dark" in me.attributes:
    cdata = me.attributes["mane_dark"].data
    tint = vec_attr(cdata, "color", 4)
    under = ((1 - ss(1.13, 1.17, z)) * ss(.88, .94, z) * (1 - ss(.13, .17, np.abs(x)))
             * (1 - ss(-1.03, -.97, y)) * ss(-1.38, -1.34, y))
    tint[:, :3] += under[:, None] * np.maximum(.92 - tint[:, :3], 0)
    k = (1 - ss(1.11, 1.135, z)) * ss(1.0, 1.02, z) * (1 - ss(.07, .1, np.abs(x))) * (1 - ss(-1.22, -1.17, y))
    tint[:, :3] *= 1 - k[:, None] * (1 - np.array([.62, .50, .38]))
    cdata.foreach_set("color", tint.ravel().astype(np.float32))
# The normal map was baked for the old lumpy surface and turns black where the skin has been
# smoothed or folds under the jaw. Fade it there and keep it everywhere else.
under = ((1 - ss(1.18, 1.23, z)) * ss(.78, .84, z) * (1 - ss(.23, .29, np.abs(x)))
         * (1 - ss(-.90, -.82, y)) * ss(-1.40, -1.35, y))
keep = 1 - np.clip(np.maximum(under, heavy), 0, 1)
strength = me.attributes.new("normal_strength", "FLOAT", "POINT")
strength.data.foreach_set("value", keep.astype(np.float32))
_nt = bpy.data.materials["M_Lion_Skin"].node_tree
for node in [n for n in _nt.nodes if n.type == "NORMAL_MAP"]:
    fade = _nt.nodes.new("ShaderNodeAttribute")
    fade.attribute_name = "normal_strength"
    mul = _nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = node.inputs["Strength"].default_value
    _nt.links.new(fade.outputs["Fac"], mul.inputs[0])
    _nt.links.new(mul.outputs[0], node.inputs["Strength"])
checkpoint("1_surface")

# ---------------------------------------------------------------- mouth: separate the lips
TAPER = .085                                  # metres over which the gape closes


def fix_mouth_weights():
    adj = {}
    for (a_, b_), c_ in count.items():
        if c_ == 1:
            adj.setdefault(a_, []).append(b_)
            adj.setdefault(b_, []).append(a_)
    loops, seen = [], set()
    for s0 in adj:
        if s0 in seen:
            continue
        order, prev, cur = [], None, s0
        while cur is not None and cur not in seen:
            order.append(cur)
            seen.add(cur)
            nxt = [n for n in adj[cur] if n != prev and n not in seen]
            prev, cur = cur, (nxt[0] if nxt else None)
        loops.append(order)
    loop = max(loops, key=len) if loops else []
    if len(loop) < 40 or "jaw" not in body.vertex_groups or "head" not in body.vertex_groups:
        print("mouth: expected lip opening not found, weights left as they were")
        return
    loop = np.array(loop)
    # mouth corners = rearmost rim vertex on each side; the two arcs between them are the lips
    c1 = max(range(len(loop)), key=lambda i: (co[loop[i], 0] > 0, co[loop[i], 1]))
    c2 = max(range(len(loop)), key=lambda i: (co[loop[i], 0] < 0, co[loop[i], 1]))
    i1, i2 = sorted((c1, c2))
    arc1 = loop[i1 + 1:i2]
    arc2 = np.concatenate([loop[i2 + 1:], loop[:i1]])
    # which arc is which: the upper lip has its neighbouring skin above it, the lower lip below
    rim = set(loop.tolist())
    side = np.zeros(nv)
    for a_, b_ in edges.tolist():
        if a_ in rim and b_ not in rim:
            side[a_] += co[b_, 2] - co[a_, 2]
        if b_ in rim and a_ not in rim:
            side[b_] += co[a_, 2] - co[b_, 2]
    upper, lower = (arc1, arc2) if side[arc1].sum() > side[arc2].sum() else (arc2, arc1)
    print("mouth: rim %d, upper lip %d, lower lip %d" % (len(loop), len(upper), len(lower)))

    jaw_gi = body.vertex_groups["jaw"].index
    old = np.zeros(nv)
    for v in me.vertices:
        for g in v.groups:
            if g.group == jaw_gi:
                old[v.index] = g.weight
    slit_z = co[loop, 2].mean()
    region = (y < -1.08) & (z > .98) & (z < 1.24) & (np.abs(x) < .15)
    front = (y < -1.265) & (np.abs(x) < .10) & region
    w = old.copy()
    fixed = ~region
    low = front & (z < slit_z - .012) & (z > 1.04)
    high = front & (z > slit_z + .018)
    w[low], w[high] = 1.0, 0.0
    fixed |= low | high
    # open fully at the front, closing gradually toward each mouth corner
    corner_y = co[loop[[i1, i2]], 1].mean()
    for arc, goal in ((upper, 0.0), (lower, 1.0)):
        opening = ss(0.0, TAPER, corner_y - co[arc, 1])
        w[arc] = .5 + (goal - .5) * opening
    fixed[upper] = fixed[lower] = True
    corners = loop[[i1, i2]]
    w[corners] = .5
    fixed[corners] = True
    free = ~fixed
    for _ in range(400):                      # harmonic blend between the pinned values
        avg = w + lap(w[:, None])[:, 0]
        w[free] = avg[free]
    w = np.clip(w, 0, 1)

    names = {g.index: g.name for g in body.vertex_groups}
    changed = np.nonzero(np.abs(w - old) > .005)[0]
    for i in changed:
        i = int(i)
        others = [(g.group, g.weight) for g in me.vertices[i].groups
                  if g.group != jaw_gi and names[g.group] in arm.data.bones]
        total = sum(q for _, q in others)
        rest = 1 - float(w[i])
        if total > 1e-6:
            for gi, q in others:
                body.vertex_groups[gi].add([i], q / total * rest, "REPLACE")
        elif rest > 0:
            body.vertex_groups["head"].add([i], rest, "REPLACE")
        body.vertex_groups["jaw"].add([i], float(w[i]), "REPLACE")
    print("mouth: reweighted %d vertices" % len(changed))

    # fuller, smoother lower jaw; fades to zero at the lip line so the closed lips still meet
    shaped = co.copy()
    centre = co[loop, 0].mean()
    below = ss(.004, .030, slit_z - z) * ss(.96, 1.02, z) * (1 - ss(-1.17, -1.10, y)) * ss(.05, .5, w)
    shaped[:, 0] = centre + (shaped[:, 0] - centre) * (1 + .18 * below)
    fair = np.clip(below, 0, 1)
    fair[loop] = 0
    shaped = taubin(shaped, fair * .9, 25)
    move = shaped - co
    if me.shape_keys:
        for kb in me.shape_keys.key_blocks:
            k = vec_attr(kb.data, "co", 3) + move
            kb.data.foreach_set("co", k.ravel().astype(np.float32))
    co[:] = shaped
    me.vertices.foreach_set("co", co.ravel().astype(np.float32))
    me.update()

    # the mouth lining's side walls sat wider than the skin and showed through at the corners
    bag = bpy.data.objects.get("SK_MouthBag")
    if bag:
        bc = vec_attr(bag.data.vertices, "co", 3)
        rear = ss(-1.345, -1.29, bc[:, 1])
        bc[:, 0] = centre + (bc[:, 0] - centre) * (1 - .18 * rear)
        bag.data.vertices.foreach_set("co", bc.ravel().astype(np.float32))
        bag.data.update()


fix_mouth_weights()
checkpoint("1b_mouth")

# ---------------------------------------------------------------- surface sampling
me.calc_loop_triangles()
T = np.empty(len(me.loop_triangles) * 3, np.int32)
me.loop_triangles.foreach_get("vertices", T)
T = T.reshape(-1, 3)
TL = np.empty(len(me.loop_triangles) * 3, np.int32)
me.loop_triangles.foreach_get("loops", TL)
TL = TL.reshape(-1, 3)
TP = np.empty(len(me.loop_triangles), np.int32)
me.loop_triangles.foreach_get("polygon_index", TP)
mat_index = np.empty(len(me.polygons), np.int32)
me.polygons.foreach_get("material_index", mat_index)
# A private, non-overlapping UV layer so every strand root has exactly one home on the skin.
tex_uv_name = me.uv_layers.active.name
cells = int(np.ceil(np.sqrt(len(me.polygons))))
hair_uv = np.empty((len(me.loops), 2))
for poly in me.polygons:
    origin = np.array([poly.index % cells, poly.index // cells])
    m_ = poly.loop_total
    ang = 2 * np.pi * np.arange(m_) / m_
    local = np.array([[.1, .1], [.9, .1], [.1, .9]]) if m_ == 3 else .5 + .4 * np.stack([np.cos(ang), np.sin(ang)], 1)
    hair_uv[poly.loop_start:poly.loop_start + m_] = (origin + local) / cells
layer = me.uv_layers.new(name="HairAttach", do_init=False)
layer.data.foreach_set("uv", hair_uv.astype(np.float32).ravel())
me.uv_layers.active = me.uv_layers[tex_uv_name]
me.update()
uv = vec_attr(me.uv_layers[tex_uv_name].data, "uv", 2)
area = np.linalg.norm(np.cross(co[T[:, 1]] - co[T[:, 0]], co[T[:, 2]] - co[T[:, 0]]), axis=1) / 2
socket = mat_index[TP] == 1
vn = vec_attr(me.vertex_normals, "vector", 3)


def sample(vw, n):
    w = area * vw[T].mean(1)
    w[socket] = 0
    w[area < 2e-7] = 0          # slivers cannot hold a root reliably once posed
    tri = rng.choice(len(T), n, p=w / w.sum())
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
    b = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    pos = (co[T[tri]] * b[..., None]).sum(1)
    nor = unit((vn[T[tri]] * b[..., None]).sum(1))
    tex = (uv[TL[tri]] * b[..., None]).sum(1)
    suv = (hair_uv[TL[tri]] * b[..., None]).sum(1)
    return pos, nor, (tex, suv)


mat_skin = bpy.data.materials["M_Lion_Skin"]
base = next(i for i in bpy.data.images if i.name.startswith("T_Lion_BaseColor"))
W, H = base.size
px = np.empty(W * H * 4, np.float32)
base.pixels.foreach_get(px)
px = px.reshape(H, W, 4)


def skin_colour(suv):
    c = px[(suv[:, 1] % 1 * (H - 1)).astype(int), (suv[:, 0] % 1 * (W - 1)).astype(int), :3].astype(float)
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)    # to linear


bvh = BVHTree.FromPolygons([Vector(v) for v in co], T.tolist())


def keep_out(pt, clearance):
    hit, n, _, d = bvh.find_nearest(Vector(pt))
    if hit is None:
        return pt
    s = (Vector(pt) - hit).dot(n)
    if s < clearance and d < .08:
        return np.array(Vector(pt) + n * (clearance - s))
    return pt


# ---------------------------------------------------------------- hair objects
def hair_material():
    m = bpy.data.materials.new("M_Lion_Strands")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    hair = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "col"
    hair.parametrization = "COLOR"
    hair.inputs["Roughness"].default_value = .46
    hair.inputs["Radial Roughness"].default_value = .55
    hair.inputs["Random Roughness"].default_value = .2
    nt.links.new(attr.outputs["Color"], hair.inputs["Color"])
    nt.links.new(hair.outputs[0], out.inputs["Surface"])
    return m


strand_mat = hair_material()
coll = bpy.data.collections.new("Lion_Groom")
bpy.context.scene.collection.children.link(coll)
body.add_rest_position_attribute = True


def deform_group():
    g = bpy.data.node_groups.new("Lion_DeformHairOnBody", "GeometryNodeTree")
    g.is_modifier = True
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    i, o = g.nodes.new("NodeGroupInput"), g.nodes.new("NodeGroupOutput")
    d = g.nodes.new("GeometryNodeDeformCurvesOnSurface")
    g.links.new(i.outputs[0], d.inputs[0])
    g.links.new(d.outputs[0], o.inputs[0])
    return g


deform = deform_group()


def make_curves(name, pts, radius, colour, suv):
    n, k, _ = pts.shape
    cu = bpy.data.hair_curves.new(name)
    cu.add_curves([k] * n)
    cu.attributes["position"].data.foreach_set("vector", pts.astype(np.float32).ravel())
    r = cu.attributes.get("radius") or cu.attributes.new("radius", "FLOAT", "POINT")
    r.data.foreach_set("value", radius.astype(np.float32).ravel())
    c = cu.attributes.new("col", "FLOAT_COLOR", "POINT")
    c.data.foreach_set("color", np.concatenate([colour, np.ones((n, k, 1))], 2).astype(np.float32).ravel())
    s = cu.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE")
    s.data.foreach_set("vector", suv[1].astype(np.float32).ravel())
    cu.materials.append(strand_mat)
    cu.surface = body
    cu.surface_uv_map = "HairAttach"
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    ob.modifiers.new("FollowBody", "NODES").node_group = deform
    print(name, n, "strands")
    return ob


def radii(n, k, root):
    t = np.linspace(0, 1, k)
    return root * (1 - .9 * t ** 1.6)[None, :] * rng.uniform(.7, 1.3, (n, 1))


# ---------------------------------------------------------------- stage 2: mane
FACE_C = np.array([0, -1.16, 1.235])


def mane_fields(pos, nor):
    px_, py_, pz_ = pos.T
    back = ss(-.98, -.62, py_)
    low = 1 - ss(.86, 1.10, pz_)
    crown = ss(1.45, 1.65, pz_)
    length = .065 + .15 * back + .09 * low - .045 * crown * (1 - back)
    radial = unit((pos - FACE_C) * np.array([1.0, .25, 1.0]))
    flow = radial * (1 - back)[:, None] * .9 + np.array([0, .9, -.35]) + np.array([0, -.35, -.9]) * low[:, None]
    front = ss(.25, .75, -nor[:, 1]) * (1 - ss(1.08, 1.2, pz_))
    flow = flow * (1 - front)[:, None] + np.array([0, -.05, -1.0]) * front[:, None]
    length = length + .05 * front
    flow = flow - nor * (flow * nor).sum(1, keepdims=True)
    return length, unit(flow), back, low, crown


def guides(pos, nor, length, flow, k):
    out = np.empty((len(pos), k, 3))
    for i in range(len(pos)):
        lift = rng.uniform(.22, .55)
        d = unit(flow[i] + nor[i] * lift)
        q = pos[i].copy()
        out[i, 0] = q
        step = length[i] / (k - 1)
        for j in range(1, k):
            t = j / (k - 1)
            d = unit(d + np.array([0, .02, -.20]) * t)
            w = noise.noise_vector(Vector(q * 14.0))
            d = unit(d + np.array(w) * .16)
            q = keep_out(q + d * step, .004 + .022 * t * min(1, length[i] / .2))
            out[i, j] = q
    return out


K = 9
n_clump = int(3400 * args.density)
n_strand = int(110000 * args.density)
gp, gn, _ = sample(mane_w, n_clump)
gl, gf, gback, glow, gcrown = mane_fields(gp, gn)
gl *= rng.uniform(.75, 1.3, n_clump)
G = guides(gp, gn, gl, gf, K)

pos, nor, suv = sample(mane_w, n_strand)
kd = KDTree(n_clump)
for i, q in enumerate(gp):
    kd.insert(Vector(q), i)
kd.balance()
near = np.array([kd.find(Vector(q))[1] for q in pos])
t = np.linspace(0, 1, K)[None, :, None]
own = G[near] - gp[near][:, None, :]
offset = (pos - gp[near])[:, None, :]
clump = rng.uniform(.65, .97, (n_strand, 1, 1))
# own root + guide shape, converging on the clump guide toward the tip
P = pos[:, None, :] + own * rng.uniform(.82, 1.12, (n_strand, 1, 1)) - offset * clump * t ** 1.4
P += rng.normal(0, .0035, (n_strand, K, 3)) * t
ml = mane_w[T].mean(1)
# feather the outer border: shorter hair where the region fades out
vkd = KDTree(nv)
for i, q in enumerate(co):
    vkd.insert(Vector(q), i)
vkd.balance()
edge_w = np.array([mane_w[vkd.find(Vector(q))[1]] for q in pos])
P = pos[:, None, :] + (P - pos[:, None, :]) * (.35 + .65 * ss(.05, .9, edge_w))[:, None, None]

_, _, back, low, crown = mane_fields(pos, nor)
gold = np.array([.34, .14, .030])
rust = np.array([.12, .035, .007])
dark = np.array([.018, .007, .003])
a = ss(.05, .65, back + .30 * low)[:, None]
colour = gold * (1 - a) + rust * a
b = np.clip(ss(.55, 1.0, back) * .75 + low * .85, 0, 1)[:, None]
colour = colour * (1 - b) + dark * b
clump_tone = rng.uniform(.65, 1.4, n_clump)[near][:, None]
colour = colour * clump_tone * rng.uniform(.8, 1.2, (n_strand, 1))
blond = rng.random(n_strand) < .05
colour[blond] = colour[blond] * .4 + np.array([.55, .36, .16]) * .6
# blend the face border into the skin colour so there is no hard ring
skin = skin_colour(suv[0])
face_mix = (1 - ss(.02, .09, gl[near] - .055))[:, None] * .7
colour = colour * (1 - face_mix) + skin * face_mix
C = colour[:, None, :] * (.6 + .65 * t ** 1.2)
make_curves("HAIR_Mane", P, radii(n_strand, K, .00036), np.clip(C, 0, 1), suv)
checkpoint("2_mane")

# ---------------------------------------------------------------- stage 3: short fur and tail tuft
lum = skin_colour(uv).mean(1)
vlum = np.zeros(nv)
cnt = np.zeros(nv)
loop_v = np.empty(len(me.loops), np.int32)
me.loops.foreach_get("vertex_index", loop_v)
np.add.at(vlum, loop_v, lum)
np.add.at(cnt, loop_v, 1)
vlum /= np.maximum(cnt, 1)

fur_w = 1 - mane_w * .85
fur_w *= ss(.022, .036, eye_d)
fur_w[(y < -1.34) & (vlum < .09)] = 0              # nose leather and lips
fur_w[(y < -1.18) & (vlum < .035)] = 0
fur_w[(z < .025)] = 0                              # pads
fur_w[(z < .06) & (vlum < .05)] = 0                # claws
head_boost = 1 + 2.5 * (y < -.92)


def short_fur(name, n, k=4):
    pos, nor, suv = sample(fur_w * head_boost, n)
    qx, qy, qz = pos.T
    head = 1 - ss(-1.02, -.90, qy)
    muzzle = 1 - ss(-1.33, -1.25, qy)
    length = .020 - .009 * head - .005 * muzzle
    length += .012 * (1 - ss(.55, .72, qz)) * ss(.40, .55, qz) * (np.abs(qx) < .16)   # belly
    length *= rng.uniform(.7, 1.3, n)
    flow = np.tile([0, 1.0, -.25], (n, 1))
    legs = (qz < .62)
    flow[legs] = [0, .15, -1]
    face = qy < -.96
    flow[face] = unit((pos[face] - np.array([0, -1.45, 1.19])) * [1, .8, 1])
    flow = unit(flow - nor * (flow * nor).sum(1, keepdims=True))
    d = unit(flow + nor * .28)
    t = np.linspace(0, 1, k)[None, :, None]
    jit = unit(d + rng.normal(0, .18, (n, 3)))
    P = pos[:, None, :] + jit[:, None, :] * t * length[:, None, None] - nor[:, None, :] * (t ** 2) * length[:, None, None] * .08
    c = skin_colour(suv[0]) * rng.uniform(.8, 1.25, (n, 1))
    under = ((qz > .5) & (qz < .7) & (np.abs(qx) < .12) & (qy > -.3))[:, None]
    c = np.where(under, c * .5 + np.array([.55, .43, .28]) * .5, c)
    chin = ((qy < -1.19) & (qz < 1.125) & (qz > 1.0))[:, None]
    c = np.where(chin, c * np.array([.55, .43, .30]), c)
    P = np.where(chin[:, :, None], pos[:, None, :] + unit(d + np.array([0, .25, -.9]))[:, None, :] * t * (length * 1.9)[:, None, None], P)
    C = c[:, None, :] * (.85 + .35 * t)
    return make_curves(name, P, radii(n, k, .00024), np.clip(C, 0, 1), suv)


short_fur("HAIR_BodyFur", int(170000 * args.density))

# chin beard: short tuft under the lower lip
cb = ((1 - ss(1.10, 1.125, z)) * ss(.99, 1.01, z) * (1 - ss(.06, .085, np.abs(x)))
      * (1 - ss(-1.21, -1.17, y)) * ss(-1.42, -1.39, y))
if (cb > .1).sum() > 10:
    n, k = int(3500 * args.density), 5
    pos, nor, suv = sample(cb, n)
    d = unit(nor * .7 + np.array([0, .3, -.75]) + rng.normal(0, .2, (n, 3)))
    t = np.linspace(0, 1, k)[None, :, None]
    P = pos[:, None, :] + d[:, None, :] * t * rng.uniform(.018, .045, (n, 1, 1)) + np.array([0, .006, -.012]) * t ** 2
    c = np.array([.40, .27, .15]) * rng.uniform(.7, 1.4, (n, 1))
    make_curves("HAIR_ChinTuft", P, radii(n, k, .00026), np.clip(c[:, None, :] * (.8 + .5 * t), 0, 1), suv)

# tail tuft: roots on the last tail segments
tail_end = arm.data.bones["tail_08"]
a0 = np.array(arm.matrix_world @ tail_end.head_local)
a1 = np.array(arm.matrix_world @ tail_end.tail_local)
axis = a1 - a0
tpar = np.clip(((co - a0) @ axis) / (axis @ axis), -1, 1)
tw = ((np.linalg.norm(co - (a0 + tpar[:, None] * axis), axis=1) < .09) & (y > a0[1] - .06)).astype(float)
if tw.sum() > 10:
    n = int(5000 * args.density)
    pos, nor, suv = sample(tw, n)
    d = unit(nor * .55 + unit(axis) + rng.normal(0, .15, (n, 3)))
    t = np.linspace(0, 1, K)[None, :, None]
    length = rng.uniform(.06, .17, (n, 1, 1))
    P = pos[:, None, :] + d[:, None, :] * t * length + np.array([0, 0, -.04]) * t ** 2
    c = np.array([.028, .015, .008]) * rng.uniform(.7, 1.8, (n, 1))
    make_curves("HAIR_TailTuft", P, radii(n, K, .00036), np.clip(c[:, None, :] * (.7 + .6 * t), 0, 1), suv)

# old cards stay in the file for the game/LOD export, hidden from render
for name in ("SK_Mane", "Tail_Tuft"):
    ob = bpy.data.objects.get(name)
    if ob:
        ob.hide_render = True
        ob.hide_set(True)
checkpoint("3_fur")

# ---------------------------------------------------------------- stage 4: eye colour
m = bpy.data.materials.get("M_Eye_Ball")
if m:
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    link = bsdf.inputs["Base Color"].links
    if link:
        source = link[0].from_socket
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 1.25
        hsv.inputs["Value"].default_value = 1.9
        nt.links.new(source, hsv.inputs["Color"])
        nt.links.new(hsv.outputs[0], bsdf.inputs["Base Color"])

arm.data.pose_position = old_pose
bpy.context.scene.render.engine = "CYCLES"
bpy.context.scene.cycles_curves.shape = "THICK"
bpy.context.scene.cycles.transparent_max_bounces = 24
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("SAVED", OUT)
