# blender --background --python render_views.py -- <file.blend> <out_prefix> front,side,full 0.8 28
import bpy,sys
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]; src,prefix=a[0],a[1]; which=a[2].split(','); scale=float(a[3]); spp=int(a[4])
bpy.ops.wm.open_mainfile(filepath=src)
sc=bpy.context.scene
ad=bpy.data.objects['Lion_Armature'].animation_data
if ad: ad.action=None
for p in bpy.data.objects['Lion_Armature'].pose.bones: p.matrix_basis.identity()
V={'front':((0,-1.15,1.30),(0.02,-1,0.02),2.0,(800,800),70),
'side':((0,-0.95,1.28),(1,-0.04,0.02),2.6,(900,800),70),
'below':((0,-1.15,1.25),(0.25,-1,-0.42),1.9,(800,800),65),
'full':((0,-0.05,0.9),(1,-0.85,0.16),6.2,(1100,780),65),
'eye':((0.04,-1.30,1.33),(0.3,-1,0.05),0.75,(900,600),80),
'back':((0,0.1,0.8),(1,0.9,0.3),6.2,(1000,700),65)}
for k in which:
    t,d,dist,res,lens=V[k]; t=Vector(t)
    cam=sc.camera; cam.location=t+Vector(d).normalized()*dist
    cam.rotation_euler=(t-cam.location).to_track_quat('-Z','Y').to_euler(); cam.data.lens=lens
    sc.render.engine='CYCLES'; sc.cycles.device='CPU'; sc.cycles.samples=spp; sc.cycles.use_denoising=True
    sc.cycles.transparent_max_bounces=24
    sc.render.resolution_x,sc.render.resolution_y=[int(r*scale) for r in res]; sc.render.resolution_percentage=100
    sc.render.filepath=f"{prefix}_{k}.png"; bpy.ops.render.render(write_still=True)
