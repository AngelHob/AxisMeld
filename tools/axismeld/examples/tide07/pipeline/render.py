"""Render selected camera cuts, or the complete sequence with no frame numbers."""
import bpy,sys,time
from pathlib import Path
P=Path(__file__).resolve().parents[1]
args=sys.argv[sys.argv.index('--')+1:]
mode,width,samples=args[:3]
assert mode in ('proof','hero','final','resume','move')
bpy.ops.wm.open_mainfile(filepath=str(P/'shots/Tide07.blend'),load_ui=False)
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.device='CPU'
s.cycles.samples=int(samples)
s.cycles.use_denoising=True
s.render.use_persistent_data=True
s.render.resolution_percentage=100
s.render.resolution_x=int(width)
s.render.resolution_y=int(width)*9//16
s.render.image_settings.file_format='PNG'
s.render.image_settings.color_mode='RGB'
frames=list(map(int,args[3:])) or range(s.frame_start,s.frame_end+1)
t=time.perf_counter()
for f in frames:
    s.frame_set(f)
    camera=max((m for m in s.timeline_markers if m.camera and m.frame<=f),key=lambda m:m.frame).camera
    assert s.camera==camera,(f,s.camera,camera)
    fn=P/'render'/('Tide_%04d.png'%f) if mode in ('final','resume') else P/'preview'/('%s_%04d.png'%(mode,f))
    if mode=='resume' and fn.exists():
        continue
    s.render.filepath=str(fn)
    assert bpy.ops.render.render(write_still=True)=={'FINISHED'}
    assert fn.stat().st_size>10000
    print('FRAME',f,s.camera.name,round(time.perf_counter()-t,2),flush=True)
