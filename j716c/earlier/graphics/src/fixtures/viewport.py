"""Interactive Blender viewport workload (UI mode, not --background) for the lab's headless Weston.

Builds the ev.py scene, switches the 3D viewport to the requested shading, waits for EEVEE's shader compilation
job (cold-start latency), then orbits the view for N frames, each a synchronous redraw and buffer swap of the
window, and records per-frame times. Finally it lets the viewport converge and takes a window screenshot.
Arguments after --: FRAMES MODE [SETTLE RESET], where MODE is SOLID, MATERIAL or RENDERED (see below). Blender must be started with
--enable-event-simulate (used once, to dismiss the first-run splash).
Prints EYE_PLATFORM and one EYERESULT JSON line, then quits. Writes only $HOME/proof.png.
"""
import bpy, gpu
import hashlib, json, math, os, sys, time, traceback
from array import array
from pathlib import Path
from mathutils import Quaternion, Vector

assert not bpy.app.background
args = sys.argv[sys.argv.index('--') + 1:]
FRAMES, MODE = int(args[0]), args[1]
SETTLE = float(args[2]) if len(args) > 2 else 0.0      # optional: seconds handed to the event loop before the screenshot
RESET = int(args[3]) if len(args) > 3 else 0            # optional: 1 = restart the viewport engine before the screenshot
if not (16 <= FRAMES <= 2000 and MODE in ('SOLID', 'MATERIAL', 'RENDERED') and 0 <= SETTLE <= 30 and RESET in (0, 1)):
    raise ValueError('arguments')
DEST = str(Path(os.environ['HOME']) / 'proof.png')
BEGAN = time.monotonic()
S = dict(phase='setup', frames=[], compile_s=None, draws_during_compile=0)


def paint(name, col, metal, rough):
    mat = bpy.data.materials.new(name)
    if bpy.app.version < (5, 0):
        mat.use_nodes = True
    p = mat.node_tree.nodes.get('Principled BSDF')
    for field, value in [('Base Color', (*col, 1)), ('Metallic', metal), ('Roughness', rough)]:
        p.inputs[field].default_value = value
    return mat


def face(ob, dest):
    ob.rotation_euler = (Vector(dest) - ob.location).to_track_quat('-Z', 'Y').to_euler()


def build():
    scene = bpy.context.scene
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    world = bpy.data.worlds.new('Lab')
    scene.world = world
    world.color = (.12, .17, .25)
    scene.render.engine = 'BLENDER_EEVEE' if bpy.app.version >= (5, 0) else 'BLENDER_EEVEE_NEXT'
    scene.eevee.taa_samples = 16
    scene.view_settings.view_transform = 'Standard'
    mats = [paint('porcelain', (.64, .77, .82), .08, .26), paint('oxide', (.7, .19, .04), .76, .32),
            paint('slate', (.05, .09, .15), .37, .45), paint('cobalt', (.05, .24, .55), .16, .18)]
    bpy.ops.mesh.primitive_plane_add(size=80)
    bpy.context.object.data.materials.append(mats[2])
    for x in range(-3, 4):
        for y in range(-2, 3):
            h = .29 + .17 * (1 + math.sin(x * .92 + y * .47))
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=h, location=(x * 1.31, y * 1.28, h))
            ob = bpy.context.object
            for f in ob.data.polygons:
                f.use_smooth = True
            ob.data.materials.append(mats[(x + 3 * y) % 4])
            bpy.ops.mesh.primitive_torus_add(major_segments=48, minor_segments=12, location=(x * 1.31, y * 1.28, .055),
                                             major_radius=.555, minor_radius=.048)
            bpy.context.object.data.materials.append(mats[1])
    for loc, watts, width in [((-2, -2, 6), 650, 4), ((2, 3, 4), 340, 3)]:
        bpy.ops.object.light_add(type='AREA', location=loc)
        lamp = bpy.context.object
        lamp.data.energy = watts
        lamp.data.size = width
        face(lamp, (0, 0, 0))
    bpy.ops.object.select_all(action='DESELECT')


def ctx():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    reg = next(x for x in area.regions if x.type == 'WINDOW')
    return win, area, reg


def orbit(view, t):
    view.view_rotation = Quaternion((0, 0, 1), .65 + 2 * math.pi * t) @ Quaternion((1, 0, 0), 1.06)


def compiling():
    try:
        return bpy.app.is_job_running('SHADER_COMPILATION')
    except (TypeError, ValueError):
        return False


def shot_digest():
    assert bpy.ops.screen.screenshot(filepath=DEST) == {'FINISHED'}
    img = bpy.data.images.load(DEST)
    data = array('f', [0.0]) * len(img.pixels)
    img.pixels.foreach_get(data)
    bpy.data.images.remove(img)
    return hashlib.sha256(data.tobytes()).hexdigest()


def swap():
    bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)


def step():
    try:
        win, area, reg = ctx()
        with bpy.context.temp_override(window=win, area=area, region=reg):
            sd = bpy.context.space_data
            view = sd.region_3d
            if S['phase'] == 'setup':
                # The factory first-run splash (Quick Setup) covers the viewport; dismiss it with a simulated Escape
                # (needs --enable-event-simulate) and give the event loop a moment to close it.
                bpy.context.preferences.view.show_splash = False
                win.event_simulate(type='ESC', value='PRESS')
                win.event_simulate(type='ESC', value='RELEASE')
                S['phase'] = 'scene'
                return 0.3
            if S['phase'] == 'scene':
                build()
                view.view_distance = 13.5
                view.view_location = (0, 0, .4)
                orbit(view, 0)
                sd.shading.type = MODE
                S['phase'], S['t0'] = 'compile', time.monotonic()
                return 0.0
            if S['phase'] == 'compile':
                swap()
                S['draws_during_compile'] += 1
                if compiling() and time.monotonic() - S['t0'] < 180:
                    return 0.0
                S['compile_s'] = time.monotonic() - S['t0']
                for i in range(30):          # warm-up: let deferred work and the swapchain settle
                    orbit(view, i / 240)
                    swap()
                times = []
                for i in range(FRAMES):
                    orbit(view, i / FRAMES)
                    a = time.perf_counter()
                    swap()
                    times.append((time.perf_counter() - a) * 1e3)
                S['frames'] = times
                orbit(view, 0.125)
                for _ in range(48):          # converge the viewport (16 TAA samples) before the screenshot
                    swap()
                S['busy_converged'] = compiling()
                if SETTLE > 0 or RESET:
                    # Everything above runs inside one timer callback. Record the converged image, return to the event
                    # loop for SETTLE seconds, then restart accumulation (nudge the view) and converge again: a
                    # transient (timing) effect disappears in the second image, a persistent one does not.
                    # RESET instead shows SOLID shading for a few redraws, which frees the viewport's EEVEE instance
                    # (sampling state and temporal history), and returns to MODE with the already compiled materials,
                    # so the final image starts from a fresh engine whatever happened during startup.
                    S['pre_digest'] = shot_digest()
                    if RESET:
                        sd.shading.type = 'SOLID'
                        for _ in range(3):
                            swap()
                        sd.shading.type = MODE
                        S['t1'] = time.monotonic()
                    S['phase'] = 'settle'
                    return max(SETTLE, 0.05)
            elif S['phase'] == 'settle':
                if RESET:
                    if compiling() and time.monotonic() - S['t1'] < 60:
                        swap()
                        return 0.0
                else:
                    orbit(view, 0.13)
                    swap()
                    orbit(view, 0.125)
                for _ in range(48):
                    swap()
            times = S['frames']
            if True:
                print('EYE_PLATFORM', gpu.platform.renderer_get(), gpu.platform.vendor_get(),
                      gpu.platform.version_get(), flush=True)
                assert bpy.ops.screen.screenshot(filepath=DEST) == {'FINISHED'}
                img = bpy.data.images.load(DEST)
                data = array('f', [0.0]) * len(img.pixels)
                img.pixels.foreach_get(data)
                print('EYERESULT ' + json.dumps(dict(
                    engine='VIEWPORT', mode=MODE, samples=FRAMES, frames=[round(t, 4) for t in times],
                    seconds=sum(times) / 1e3, compile_s=S['compile_s'], draws_during_compile=S['draws_during_compile'],
                    width=img.size[0], height=img.size[1], region=[reg.width, reg.height],
                    digest=hashlib.sha256(data.tobytes()).hexdigest(), mean=sum(data[::4]) / (len(data) // 4),
                    build_s=S['t0'] - BEGAN, backend=gpu.platform.backend_type_get(), settle_s=SETTLE,
                    busy_converged=S.get('busy_converged'), busy_shot=compiling(), pre_digest=S.get('pre_digest'),
                    reset=RESET)), flush=True)
        bpy.ops.wm.quit_blender()
        return None
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        os._exit(37)


bpy.app.timers.register(step, first_interval=1.5)
