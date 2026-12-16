from pathlib import Path
import json,os,re
import bpy
w=Path(os.environ['TIDE_WORK'])
fpss=[int(v) for v in os.environ['TIDE_FRAMES'].split(',')]
phase=os.environ['TIDE_PHASE']
assert bpy.app.background and not bpy.app.online_access
def alias(text):
    return re.sub('[^A-Za-z0-9_]+','_',text).strip('_')
def load():
    p=w/'src/assets/Tide07.blend'
    assert bpy.ops.wm.open_mainfile(filepath=str(p),load_ui=False,use_scripts=False)=={'FINISHED'}
    c=bpy.data.collections['TIDE07']
    s=bpy.context.scene
    s.frame_set(1)
    for ob in s.objects:
        ob.select_set(ob.name in c.all_objects and ob.type in {'MESH','ARMATURE'} and not ob.hide_render)
    rig=bpy.data.objects['RIG_Sub']
    bpy.context.view_layer.objects.active=rig
    obs=list(bpy.context.selected_objects)
    assert rig in obs and s.render.fps==24 and s.render.fps_base==1 and s.unit_settings.scale_length==1 and (s.frame_start,s.frame_end)==(1,144)
    assert len(obs)==len(c.all_objects)
    assert len(bpy.data.images)==1 and Path(bpy.path.abspath(bpy.data.images[0].filepath)).resolve()==w/'src/textures/HullMark.png'
    return s,rig,obs
def staging(s,rig,obs):
    d={}
    for name,items,prefix in [('bones',rig.data.bones,''),('materials',bpy.data.materials,'M'),('objects',obs,'')]:
        records={}
        for obj in list(items):
            old=obj.name
            obj.name=prefix+alias(old)
            assert obj.name==prefix+alias(old) and not obj.name[0].isnumeric() and obj.name not in records
            records[obj.name]=old
        d[name]=records
    for ob in obs:
        if ob.type!='MESH':continue
        assert len(ob.material_slots)==1 and len(ob.data.uv_layers)==1 and ob.parent==rig
        if ob.parent_type=='BONE':assert ob.parent_bone in rig.data.bones
        else:assert ob.parent_type=='OBJECT'
    d['shaders']={}
    for mat in bpy.data.materials:
        n=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        d['shaders'][mat.name]={k:dict(value=float(n.inputs[k].default_value) if n.inputs[k].type=='VALUE' else list(n.inputs[k].default_value),linked=n.inputs[k].is_linked)
            for k in ['Base Color','Metallic','Roughness','Emission Color','Emission Strength','Coat Weight','Coat Roughness']}
    (w/'staged.json').write_text(json.dumps(d,indent=2,ensure_ascii=False),'utf8')
    s.frame_set(1)
    bpy.context.view_layer.update()
