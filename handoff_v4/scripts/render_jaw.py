# Roar frame 52, three close views; card mane and whiskers hidden.
# blender --background --python render_jaw.py -- <file.blend> <out_prefix>
import bpy,sys
from mathutils import Vector
src,out=sys.argv[sys.argv.index('--')+1:][:2]
bpy.ops.wm.open_mainfile(filepath=src)
sc=bpy.context.scene; arm=bpy.data.objects['Lion_Armature']
ad=arm.animation_data or arm.animation_data_create(); act=bpy.data.actions['A_Lion_Roar']; ad.action=act
if act.slots: ad.action_slot=act.slots[0]
sc.frame_set(52); bpy.context.view_layer.update()
jb=arm.matrix_world@arm.pose.bones['jaw'].head
fwd=(arm.matrix_world@arm.pose.bones['jaw'].tail-jb).normalized(); t=jb+fwd*.14
cam=sc.camera; cam.data.lens=70
for o in bpy.data.objects:
    if o.name in('SK_Mane','SK_Whiskers'): o.hide_render=True
for i,d in enumerate([Vector((1,-.3,-.25)), Vector((.45,-1,-.55)), Vector((0,-1,.15))]):
    cam.location=t+d.normalized()*1.0; cam.rotation_euler=(t-cam.location).to_track_quat('-Z','Y').to_euler()
    sc.render.engine='CYCLES'; sc.cycles.samples=16; sc.cycles.transparent_max_bounces=24
    sc.render.resolution_x=600; sc.render.resolution_y=520; sc.render.filepath=f"{out}_{i}.png"; bpy.ops.render.render(write_still=True)
