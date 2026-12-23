"""Independent AxisMeld startup and source or round-trip sample."""
import bpy,os,sys,hashlib,json
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
sys.path.insert(0,os.environ['TIDE_SCRIPT'])
from scene_utils import w,phase,load,fpss as frames,alias
out=w/'geometry'/phase
out.mkdir(parents=True)
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
direct=phase=='source'
if direct:
    s,rig,obs=load()
    p=w/'src/assets/Tide07.blend'
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext=next(x for x in ['fbx','ma','mb','glb'] if phase.endswith(x))
    p=w/('raw' if phase.startswith('blraw') else 'delivery')/('Tide07.'+ext)
    assert p.is_file()
    if ext in ['ma','mb']:
        status=bpy.ops.import_scene.axismeld_import_maya('EXEC_DEFAULT',False,filepath=str(p),trusted=True)
    elif ext=='fbx':
        status=bpy.ops.import_scene.fbx('EXEC_DEFAULT',False,filepath=str(p),use_anim=True,anim_offset=0.0,ignore_leaf_bones=False,use_image_search=False)
    else:
        status=bpy.ops.import_scene.gltf('EXEC_DEFAULT',False,filepath=str(p),disable_bone_shape=True)
    assert status=={'FINISHED'}
    s=bpy.context.scene
    obs=list(s.objects)
    rigs=[o for o in obs if o.type=='ARMATURE']
    print('RIGS',[(r.name,len(r.data.bones)) for r in rigs])
    rig=rigs[0] if rigs else None
s.frame_set(frames[0])
bpy.context.view_layer.update()
prefix='M' if direct else ''
info=dict(version=bpy.app.version_string,sha=sha(p),actors=len(obs),up='z',unit=s.unit_settings.scale_length,time=s.render.fps/s.render.fps_base,
          interval=[s.frame_start,s.frame_end],actions={x.name:list(x.frame_range) for x in bpy.data.actions},rig={alias(b.name):alias(b.parent.name if b.parent else rig.name) for b in rig.data.bones} if rig else {},
          skins={o.name:[(m.name,m.use_deform_preserve_volume) for m in o.modifiers if m.type=='ARMATURE'] for o in obs if any(m.type=='ARMATURE' for m in o.modifiers)},
          images=[],shaders={},objects={})
for img in bpy.data.images:
    path=Path(bpy.path.abspath(img.filepath))
    data=img.packed_file.data if img.packed_file else path.read_bytes() if path.is_file() else None
    info['images'].append(dict(name=img.name,src=img.filepath,resolved=str(path.resolve()),hash=hashlib.sha256(data).hexdigest() if data else None,size=list(img.size),packed=bool(img.packed_file)))
for mat in bpy.data.materials:
    if not mat.node_tree:continue
    n=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
    if not n:continue
    desc={k:dict(value=float(n.inputs[k].default_value) if n.inputs[k].type=='VALUE' else list(n.inputs[k].default_value),linked=n.inputs[k].is_linked)
            for k in ['Base Color','Metallic','Roughness','Emission Color','Emission Strength','Coat Weight','Coat Roughness']}
    desc['images']=[(node.image.name,[(x.to_node.name,x.to_socket.name) for x in node.outputs['Color'].links]) for node in mat.node_tree.nodes if node.type=='TEX_IMAGE' and node.image]
    info['shaders'][prefix+alias(mat.name)]=desc
print('IMAGES',info['images'],flush=True)
print('RIG',info['rig'],info['skins'],flush=True)
owners={alias(o.name) if direct else o.name:o for o in obs if o.type=='MESH'}
assert len(owners)==len([o for o in obs if o.type=='MESH'])
for i,fr in enumerate(frames):
    s.frame_set(fr)
    dep=bpy.context.evaluated_depsgraph_get()
    points={};shared={}
    for name,obj in owners.items():
        ob=obj.evaluated_get(dep)
        mesh=ob.data
        arr=np.empty(len(mesh.vertices)*3,dtype=np.float32)
        mesh.vertices.foreach_get('co',arr)
        mx=np.array(ob.matrix_world,dtype=np.float64)
        points[name]=np.dot(arr.reshape(-1,3),mx[:3,:3].T)+mx[:3,3]
        if i:continue
        shared[name+'_degrees']=np.array([p.loop_total for p in mesh.polygons],dtype=np.int32)
        loops=np.empty(len(mesh.loops),dtype=np.int32)
        mesh.loops.foreach_get('vertex_index',loops)
        shared[name+'_loops']=loops
        uv=np.zeros(len(loops)*2,dtype=np.float32)
        if mesh.uv_layers.active:
            mesh.uv_layers.active.uv.foreach_get('vector',uv)
        shared[name+'_uv']=uv.reshape(-1,2)
        info['objects'][name]=dict(path=obj.name,parent=alias(obj.parent_bone if obj.parent_type=='BONE' else obj.parent.name) if obj.parent else None,materials=[prefix+alias(m.name) for m in mesh.materials if m],matidx=sorted({p.material_index for p in mesh.polygons}),v=len(mesh.vertices),f=len(mesh.polygons),tris=len(loops)-2*len(mesh.polygons),uvlayers=[l.name for l in mesh.uv_layers],loops=len(loops),uvloops=len(loops) if mesh.uv_layers.active else 0)
    if not i:
        np.savez(out/'topology.npz',**shared)
        (out/'scene.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),'utf8')
    np.savez(out/('%d.npz'%fr),**points)
print('GEOMETRY',len(owners),frames,flush=True)
print('DCC_OK')
