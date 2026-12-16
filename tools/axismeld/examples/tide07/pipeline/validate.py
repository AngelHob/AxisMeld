"""Read back contents and evaluated results. No edits to the authored files."""
import bpy,bmesh,hashlib,json,math,sys
from pathlib import Path
from mathutils import Vector
P=Path(__file__).resolve().parents[1]
C,D=bpy.context,bpy.data
report={}
def opened(leaf):
    assert bpy.ops.wm.open_mainfile(filepath=str(P/leaf),load_ui=False)=={'FINISHED'}
    s=C.scene
    assert s.render.fps==24 and (s.frame_start,s.frame_end)==(1,144)
    for img in D.images:
        if img.source!='FILE' or not img.filepath:continue
        assert img.filepath.startswith('//') and tuple(img.size)==(2048,620),(img.filepath,list(img.size))
        assert Path(bpy.path.abspath(img.filepath,library=img.library)).resolve()==P/'textures/HullMark.png'
    return s
s=opened('assets/Tide07.blend')
assert len(D.collections['TIDE07'].all_objects)==171 and len(D.meshes)==170
assert len(D.materials)==12 and all(m.users for m in D.materials)
assert D.images['HullMark.png'].users>0
stats={'meshes':0,'polygons':0,'triangles':0,'uvLoops':0,'closedEvaluated':0}
issues=[]
for o in s.objects:
    if o.type!='MESH':continue
    d=o.data
    stats['meshes']+=1
    stats['polygons']+=len(d.polygons)
    stats['triangles']+=len(d.loop_triangles)
    if not d.materials or not d.uv_layers.active:
        issues.append([o.name,'missing UV or material']);continue
    layer=d.uv_layers.active.uv
    assert len(layer)==len(d.loops)
    stats['uvLoops']+=len(layer)
    for loop in layer:
        assert all(math.isfinite(x) and -1e-5<=x<=1.00001 for x in loop.vector),(o.name,loop.vector[:])
    for poly in d.polygons:
        uv=[layer[i].vector for i in poly.loop_indices]
        a=sum(v.x*w.y-v.y*w.x for v,w in zip(uv,uv[1:]+uv[:1]))
        if not (abs(a)>1e-10 and poly.area>1e-11):
            issues.append([o.name,'degenerate',poly.index,poly.area,a]);break
    bm=bmesh.new()
    bm.from_mesh(o.evaluated_get(C.evaluated_depsgraph_get()).data)
    if any(not e.is_manifold or not e.is_contiguous for e in bm.edges):
        issues.append([o.name,'open or winding'])
    elif bm.calc_volume(signed=True)<=0:issues.append([o.name,'winding'])
    else:stats['closedEvaluated']+=1
    bm.free()
print(stats,len(issues),issues[:12],flush=True)
report['geometry']=stats
rig=D.objects['RIG_Sub']
assert len(rig.data.bones)==7 and len(rig.pose.bones['Shoulder'].constraints)
hose=D.objects['Flexible hose']
assert all(abs(sum(w.weight for w in v.groups)-1)<1e-6 for v in hose.data.vertices)
samples=[]
for f in (1,30,77,96,105,120,144):
    s.frame_set(f)
    deps=C.evaluated_depsgraph_get()
    end=rig.pose.bones['Finger.A'].head.copy()
    mesh=hose.evaluated_get(deps).data
    v=mesh.vertices[-1].co.copy()
    samples.append((end,v,rig.pose.bones['Rotor.L'].rotation_euler.y))
for i in range(2):
    assert (samples[0][i]-samples[3][i]).length>.5
    assert (samples[0][i]-samples[-1][i]).length<1e-4
assert abs(samples[-1][2]-samples[0][2])>45
report['rig']={'samples':[[list(x),list(y),z] for x,y,z in samples]}
s=opened('shots/Tide07.blend')
assert len(D.libraries)==1
lib=D.libraries[0]
assert lib.filepath.startswith('//') and Path(bpy.path.abspath(lib.filepath)).resolve()==P/'assets/Tide07.blend'
assert D.objects['Tide07 • flight'].instance_collection.library==lib
assert len(s.compositor_effects) and any(n.type=='GLARE' for tree in D.node_groups for n in tree.nodes)
keys=('Underwater snow','Bubble columns')
frames=[]
for f in (1,42,43,70,96,102,103,122,144):
    s.frame_set(f)
    assert s.camera.name[0]==('A' if f<43 else 'B' if f<103 else 'C')
    groups={k:[] for k in keys}
    linked=set()
    for dupli in C.evaluated_depsgraph_get().object_instances:
        if dupli.is_instance and dupli.parent:
            name=dupli.parent.name
            if name in groups:groups[name].append(dupli.matrix_world.translation.z)
            if name=='Tide07 • flight':linked.add(dupli.object.name)
    print(f,[len(x) for x in groups.values()],len(linked),flush=True)
    assert len(linked)>=170 and [len(x) for x in groups.values()]==[785,164]
    frames.append(dict(frame=f,camera=s.camera.name,fx=[v[0] for v in groups.values()],
        sample=list(D.objects['Specimen • lantern'].location),flight=list(D.objects['Tide07 • flight'].location)))
for k in ('sample','flight','fx'):
    assert math.dist(frames[0][k],frames[-1][k])>.1
report['shot']=frames
assert not issues,issues[:10]
report['ok']=True
report['version']=bpy.app.version_string
(P/'reports'/'scene.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print('TIDE_SCENE_PASS')
