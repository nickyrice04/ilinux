"""Local Blender check using procedurally generated geometry and EEVEE."""
import bpy,gpu
import hashlib, json, math, resource, sys, time
from mathutils import Vector
from array import array
base=time.monotonic()
samples,size,threads=map(int,sys.argv[sys.argv.index('--')+1:])
if not (1<=samples<=128 and 64<=size<=1024 and threads in (0,6,9,12,15,16,17,18)):raise ValueError()
bpy.ops.wm.read_factory_settings(use_empty=True)
world=bpy.data.worlds.new('Lab')
scene=bpy.context.scene
scene.world=world
world.color=(.12,.17,.25)
scene.render.engine='BLENDER_EEVEE' if bpy.app.version>=(5,0)else 'BLENDER_EEVEE_NEXT'
scene.eevee.taa_render_samples=samples
scene.render.threads_mode='FIXED' if threads else 'AUTO'
if threads:scene.render.threads=threads
scene.render.resolution_x=size
scene.render.resolution_y=size*5//8
scene.render.resolution_percentage=100
scene.render.dither_intensity=0
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGB'
scene.render.image_settings.color_depth='8'
scene.render.filepath=__import__('os').environ['HOME']+'/proof.png'
scene.view_settings.view_transform='Standard'
def paint(name,col,metal,rough):
    mat=bpy.data.materials.new(name)
    if bpy.app.version<(5,0):mat.use_nodes=True
    p=mat.node_tree.nodes.get('Principled BSDF')
    for field,value in [('Base Color',(*col,1)),('Metallic',metal),('Roughness',rough)]:
        p.inputs[field].default_value=value
    return mat
def face(ob,dest):
    ob.rotation_euler=(Vector(dest)-ob.location).to_track_quat('-Z','Y').to_euler()

mats=[paint('porcelain',(.64,.77,.82),.08,.26),paint('oxide',(.7,.19,.04),.76,.32),
      paint('slate',(.05,.09,.15),.37,.45),paint('cobalt',(.05,.24,.55),.16,.18)]
bpy.ops.mesh.primitive_plane_add(size=80)
bpy.context.object.data.materials.append(mats[2])
for x in range(-3,4):
    for y in range(-2,3):
        height=.29+.17*(1+math.sin(x*.92+y*.47))
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3,radius=height,location=(x*1.31,y*1.28,height))
        ob=bpy.context.object
        for f in ob.data.polygons:f.use_smooth=True
        ob.data.materials.append(mats[(x+3*y)%4])
        bpy.ops.mesh.primitive_torus_add(major_segments=48,minor_segments=12,
            location=(x*1.31,y*1.28,.055),major_radius=.555,minor_radius=.048)
        bpy.context.object.data.materials.append(mats[1])
for loc,watts,width in [((-2,-2,6),650,4),((2,3,4),340,3)]:
    bpy.ops.object.light_add(type='AREA',location=loc)
    lamp=bpy.context.object
    lamp.data.energy=watts
    lamp.data.size=width
    face(lamp,(0,0,0))
bpy.ops.object.camera_add(location=(6,-10,7.5))
scene.camera=bpy.context.object
scene.camera.data.lens=44
face(scene.camera,(0,.2,.5))
pre=time.monotonic()
print("EYE_START",pre,flush=True)
status=bpy.ops.render.render(write_still=True)
stop=time.monotonic()
if status!={'FINISHED'}:raise RuntimeError('render unfinished')
img=bpy.data.images.load(__import__('os').environ['HOME']+'/proof.png')
if list(img.size)!=[size,size*5//8]:raise RuntimeError('resolution')
data=array('f',[0.0])*len(img.pixels)
img.pixels.foreach_get(data)
if not (0.01<sum(data[::4])/(len(data)//4)<.97):raise RuntimeError('no detail')
info=dict(threads=threads,render_threads=scene.render.threads,engine=scene.render.engine,
          backend="EEVEE",height=size*5//8,samples=samples,width=size,seconds=stop-pre,
          build_s=pre-base,digest=hashlib.sha256(data.tobytes()).hexdigest(),
          cpu_s=time.process_time(),mean=sum(data[::4])/(len(data)//4))
print('EYE_PLATFORM',gpu.platform.renderer_get(),gpu.platform.vendor_get(),gpu.platform.version_get(),flush=True)
print('EYERESULT '+json.dumps(info),flush=True)
