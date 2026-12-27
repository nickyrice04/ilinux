"""Offline Blender editor smoke test. Only the disposable factory scene and its own window."""
import bpy,gpu,sys,time,os,json,traceback,hashlib,math
from mathutils import Quaternion
from pathlib import Path
assert not bpy.app.background
assert Path.home()==Path('/home/player')
assert os.environ.get('WAYLAND_DISPLAY')=='wayland-lab'
dest='/home/player/proof.png'
n=int(sys.argv[sys.argv.index('--')+1])
began=time.monotonic()
idx=0
def step():
    global idx
    try:
        win=bpy.context.window_manager.windows[0]
        area=next(a for a in win.screen.areas if a.type=='VIEW_3D')
        reg=next(x for x in area.regions if x.type=='WINDOW')
        with bpy.context.temp_override(window=win,area=area,region=reg):
            if idx<n:
                t=idx/n
                if not idx:
                    bpy.context.preferences.view.show_splash=False
                    bpy.context.space_data.shading.type='SOLID'
                    bpy.ops.mesh.primitive_torus_add(major_segments=64,minor_segments=32,location=(0.,0.,1.6))
                    bpy.context.space_data.region_3d.view_distance=7.5
                view=bpy.context.space_data.region_3d
                view.view_rotation=Quaternion((0,0,1),.65+math.pi*t)@Quaternion((1,0,0),1.06)
                area.tag_redraw()
                idx+=1
                return .05
            print('EYE_PLATFORM',gpu.platform.renderer_get(),gpu.platform.vendor_get(),gpu.platform.version_get(),flush=True)
            assert bpy.ops.screen.screenshot(filepath=dest)=={'FINISHED'}
            img=bpy.data.images.load(dest)
            w,h=img.size
            print('EYERESULT '+json.dumps(dict(engine='EDITOR',samples=idx,width=w,height=h,seconds=time.monotonic()-began,
                digest=hashlib.sha256(Path(dest).read_bytes()).hexdigest(),mean=None)),flush=True)
        bpy.ops.wm.quit_blender()
        return None
    except BaseException:
        traceback.print_exc()
        bpy.ops.wm.quit_blender()
        return None
bpy.app.timers.register(step,first_interval=2)
