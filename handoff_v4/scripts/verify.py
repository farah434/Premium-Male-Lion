"""Check an upgraded lion against the file it was built from. Reads only, saves nothing.
blender --background --python verify.py -- <source.blend> <upgraded.blend>
"""
import bpy, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

src, new = sys.argv[sys.argv.index("--") + 1:][:2]


def snapshot():
    body = bpy.data.objects["SK_Body"]
    arm = bpy.data.objects["Lion_Armature"]
    me = body.data
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers["UVMap"].data.foreach_get("uv", uv)
    names = {g.index: g.name for g in body.vertex_groups}
    return dict(
        verts=len(me.vertices), faces=len(me.polygons), uv=uv,
        bones=[b.name for b in arm.data.bones], actions=sorted(a.name for a in bpy.data.actions),
        keys=[k.name for k in me.shape_keys.key_blocks] if me.shape_keys else [],
        weights=[{names[g.group]: g.weight for g in v.groups if names[g.group] in arm.data.bones} for v in me.vertices])


bpy.ops.wm.open_mainfile(filepath=src)
a = snapshot()
bpy.ops.wm.open_mainfile(filepath=new)
b = snapshot()
for k in ("verts", "faces", "bones", "actions", "keys"):
    print(k, "unchanged" if a[k] == b[k] else "CHANGED")
print("UVMap", "unchanged" if np.array_equal(a["uv"], b["uv"]) else "CHANGED")
changed = sum(any(abs(x.get(k, 0) - y.get(k, 0)) > 1e-3 for k in set(x) | set(y)) for x, y in zip(a["weights"], b["weights"]))
print("vertices with changed weights:", changed)

arm = bpy.data.objects["Lion_Armature"]
if arm.animation_data:
    arm.animation_data.action = None
for p in arm.pose.bones:
    p.matrix_basis.identity()
failures = 0


def check(label):
    global failures
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(bpy.data.objects["SK_Body"], dg)
    for o in [o for o in bpy.data.objects if o.type == "CURVES"]:
        data = o.evaluated_get(dg).data
        pts = np.empty(len(data.points) * 3, np.float32)
        data.attributes["position"].data.foreach_get("vector", pts)
        roots = pts.reshape(-1, 3)[::data.curves[0].points_length]
        off = sum(bvh.find_nearest(Vector(p))[3] > .01 for p in roots)
        failures += off
        print(label, o.name, "strands off the skin: %d of %d" % (off, len(roots)))


check("rest")
for name in ("A_Lion_Roar", "A_Lion_LieDown", "A_Lion_Walk", "A_Lion_Sit", "A_Lion_Run"):
    act = bpy.data.actions[name]
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    if act.slots:
        ad.action_slot = act.slots[0]
    start, end = act.frame_range
    frame = int(end) if name.endswith(("Down", "Sit")) else int((start + end) / 2)
    bpy.context.scene.frame_set(frame)
    check("%s frame %d" % (name, frame))
print("TOTAL strands off the skin:", failures)
