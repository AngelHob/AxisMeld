# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Integration test. Requires a new isolated background process and a local Maya license."""
import bpy
import hashlib
import json
import os
import tempfile
from pathlib import Path
assert bpy.app.background and not bpy.data.filepath
base=Path(os.environ['AXM_TMP_TEST'])
folder=Path(tempfile.mkdtemp(prefix='中文 ; (操作) ',dir=base))
print('TEST_FOLDER',str(folder),flush=True)
export=bpy.ops.export_scene.axismeld_export_maya
imp=bpy.ops.import_scene.axismeld_import_maya
assert export.poll() and imp.poll()
from bl_ui import space_axismeld_exchange as module
module.unregister_props()
module.register_props()
view=bpy.context.preferences.view
view.language='zh_HANS'
view.use_translate_interface=True
print('LABEL',bpy.app.translations.pgettext_iface('Export Maya Scene',bpy.app.translations.contexts.operator_default))
def call(op,path,expect="FINISHED",**kw):
    # Exercise the original intermediate-file route even when direct transfer is the default.
    result=op("EXEC_DEFAULT",filepath=str(path),transfer='FBX',**kw)
    print("RESULT",path.name,result,kw,flush=True)
    assert result=={expect},(result,expect)
def new():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene
s=new()
pre=folder/'existing.ma'
pre.write_bytes(b'protected')
call(export,pre,"CANCELLED")
assert pre.read_bytes()==b'protected'
call(export,folder/'empty.mb',"CANCELLED",use_selection=True)
call(imp,pre,"CANCELLED")
call(export,folder/'wrong.abc',"CANCELLED")
s.render.fps=30;s.frame_start=1;s.frame_end=31
bpy.ops.object.empty_add(type='PLAIN_AXES',location=(1,0,1));root=bpy.context.active_object;root.name='Root'
bpy.ops.mesh.primitive_cube_add(size=2);cube=bpy.context.active_object;cube.name='CubeUV';cube.parent=root
m=bpy.data.materials.new('BlueTest');cube.data.materials.append(m)
cube.location=(2,0,1);cube.keyframe_insert('location',frame=1)
cube.location=(4,0,1);cube.keyframe_insert('location',frame=31)
s.frame_set(7,subframe=.25)
bpy.ops.mesh.primitive_cube_add(size=3,location=(5,0,1));left=bpy.context.active_object;left.name='NoAnimation'
bpy.ops.wm.save_as_mainfile(filepath=str(folder/'master.blend'))
def sign():
    return ([o.name for o in s.objects],[o.name for o in bpy.context.selected_objects],getattr(bpy.context.active_object,'name',None),s.frame_current,s.frame_subframe,bpy.data.filepath,s.render.fps,s.render.fps_base)
orig=sign()
ma=folder/'导出 ; 动画.ma';mb=folder/'选中对象.mb'
call(export,ma,use_selection=False)
assert orig==sign(),(orig,sign())
call(export,mb,use_selection=True)
assert orig==sign(),(orig,sign())
assert ma.read_bytes()[:12]==b'//Maya ASCII'
assert mb.read_bytes()[:4]==b'FOR8'
hs=[hashlib.sha256(f.read_bytes()).hexdigest() for f in (ma,mb)]
s=new()
call(imp,ma,trusted=True)
print('IMPORTED',[o.name for o in s.objects],s.render.fps,flush=True)
assert len(s.objects)==3 and s.render.fps==30
cube=s.objects['CubeUV']
assert len(cube.data.uv_layers)==1 and cube.parent.name=='Root' and cube.active_material.name=='BlueTest'
for frame,x in ((1,3),(31,5)):
    s.frame_set(frame)
    assert abs(cube.matrix_world.translation.x-x)<1e-4
s=new()
call(imp,mb,trusted=True)
print("SELECTED",[o.name for o in s.objects],s.render.fps,flush=True)
assert len(s.objects)==1 and not s.objects.get('Root')
o=next(iter(s.objects))
assert all(abs(v-3)<1e-5 for v in o.dimensions) and not o.animation_data
s.render.fps=24
prior=tuple(s.objects)
call(imp,ma,trusted=True)
assert len(s.objects)==4 and s.render.fps==24 and prior[0] in tuple(s.objects)
cube=s.objects['CubeUV']
s.frame_set(24,subframe=.8)
assert abs(cube.matrix_world.translation.x-5)<1e-4,cube.matrix_world.translation.x
preserved=sign()
call(imp,pre,'CANCELLED',trusted=True)
assert preserved==sign()
assert pre.read_bytes()==b'protected'
assert hs==[hashlib.sha256(f.read_bytes()).hexdigest() for f in (ma,mb)]
assert not list(folder.glob('axm-*'))
(folder/'pass.json').write_text(json.dumps({'passed':True,'format':['ma','mb'],'fps':[30,24],'retime':True,'hashes':hs}),encoding='utf8')
print("PASS_OPERATOR",str(folder))
