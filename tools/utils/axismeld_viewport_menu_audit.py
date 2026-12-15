# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare Blender viewport menu registrations and draw traces against the pinned upstream."""
import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS, ModuleType
from itertools import product

if not __debug__:
    raise SystemExit('Run without -O so audit assertions remain active')
sys.dont_write_bytecode = True
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--report', type=Path, help='Write a new JSON report with the trace hashes')
args = parser.parse_args()
ROOT = Path(__file__).resolve().parents[2]
UP = '754ebe3c4b4e1402a159df6e1e58823cc93ef887'
PRE = '3f22e7a16aae538a04b6070e209a2ba9add7610f'
UI = 'scripts/startup/bl_ui/'
sys.path[:0] = [str(ROOT / 'scripts/modules'), str(ROOT / 'tests/python')]
def git(*args):
    return subprocess.check_output(['git','-C',str(ROOT),'-c','core.safecrlf=false',*args]).decode('utf-8')
def sha(value):
    return hashlib.sha256(value).hexdigest()

# Actual menu code with lightweight RNA placeholders. Never run an operator.
from axismeld_native_modeling_groups_test import Layout
# Track the inherited operator context on submenu, inline host and asset calls as well.
for method in ('menu','menu_contents','template_node_operator_asset_menu_items'):
    def track(self,*args,original=getattr(Layout,method),**kwargs):
        original(self,*args,**kwargs)
        self.log[-1]+=(self.operator_context,)
    setattr(Layout,method,track)
types = NS(Menu=type('Menu', (), {}), Operator=type('Operator', (), {}), WindowManager=type('WM', (), {}))
trans = NS(pgettext_iface=lambda text,*args: text, contexts=NS(operator_default='Operator',default='Default',id_mesh='Mesh'))
bpy = NS(types=types, app=NS(build_options=NS(bullet=True, freestyle=True),translations=trans))
pkg = ModuleType('bl_ui')
pkg.__path__ = [str(ROOT / UI)]
sys.modules.update({'bl_ui':pkg,'blf':NS(),'bpy':bpy,'bpy.types':types,
                    'bpy.app.translations':trans,'bpy.props':NS(BoolProperty=dict,EnumProperty=dict,StringProperty=dict,IntProperty=dict)})
from bl_ui import space_axismeld_menubar as ui, space_axismeld_native_modeling as model, space_axismeld_native_rigging as rig
from axismeld.menubar_reference import MENU_SETS
def parse(source):
    tree=ast.parse(source)
    classes={c.name:c for c in tree.body if isinstance(c,ast.ClassDef)}
    registration=next(n.value for n in tree.body if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='classes')
    return tree,classes,ast.dump(registration),[ast.unparse(n) for n in registration.elts]

def host_identity(cls):
    # Retain the public class, base types, metadata, poll and any non-draw method.
    obj=ast.ClassDef(**vars(cls))
    obj.body=[n for n in cls.body if not (isinstance(n,ast.FunctionDef) and n.name=='draw')
              and ast.unparse(n)!='draw = draw_curve']
    return ast.dump(obj)

# Allow only the documented UI dispatch calls and identity decorators in the native branch.
def normalized(node):
    src=ast.unparse(node).replace('_context)', 'context)')
    # Preserve all native branches. Only this guarded replacement of the global
    # bar and these three UI calls are new in the dedicated General workspace.
    if node.name == 'TOPBAR_HT_upper_bar':
        src=src.replace('        if space_axismeld_layout.is_maya(context) and (not context.screen.show_fullscreen):\n            space_axismeld_layout.draw_topbar(self.layout, context)\n            return\n', '')
    src=re.sub(r'(?m)^ +space_axismeld_layout\.(?:draw_entry\(layout, context(?:, compact=True)?\)|draw_panel_menus\(layout, context\))\n?', '', src)
    src=re.sub(r'(?m)^ +from bl_ui(?:\.space_axismeld_\w+)? import (?:space_axismeld_\w+|rigging_icon_layout)\n','',src)
    src=re.sub(r'(?m)^ +space_axismeld_menubar\.draw_(?:modeling_menus|rigging_menus|selected_menu_set|supplement|menu_sets_entry|viewport_menu_choice)\(.*\)\n?', '', src)
    src=re.sub(r'(?:space_axismeld_menubar\.viewport_menu_layout|space_axismeld_native_modeling\.modeling_icon_layout|rigging_icon_layout)\(self.layout, .*?\)', 'self.layout',src)
    src=src.replace('layout = self.layout\n        self.draw_generic(layout, is_editmode=False)', 'self.draw_generic(self.layout, is_editmode=False)')
    return ast.dump(ast.parse(src))

report=dict(upstream=UP, prior=PRE, head=git('rev-parse','HEAD').strip(),classes={},headers={},bodies={})
files=['space_view3d.py','space_topbar.py','space_image.py','properties_data_mesh.py']
for file in files:
    old=parse(git('show',UP+':'+UI+file))
    cur=parse((ROOT/UI/file).read_text(encoding='utf-8'))
    assert old[1].keys()==cur[1].keys() and old[2]==cur[2],file
    changed=[k for k,v in old[1].items() if ast.dump(v)!=ast.dump(cur[1][k])]
    for name in changed:
        if name in model._ORIGINAL:
            assert host_identity(old[1][name])==host_identity(cur[1][name]),name
        else:
            assert normalized(old[1][name])==normalized(cur[1][name]),name
    assert [ast.dump(n) for n in old[0].body if not isinstance(n,ast.ClassDef)]==[
            ast.dump(n) for n in cur[0].body if not isinstance(n,ast.ClassDef)],file
    if file=='space_view3d.py':
        before,after=old,cur
        assert set(model._ORIGINAL)<=set(changed)
    report['classes'][file]=dict(count=len(old[1]),changed=changed,registration_unchanged=True)
paths=git('diff','--name-only',PRE,'--',UI).splitlines()
report['ui_delta_vs_prior']=paths
report['ui_delta_vs_upstream']=git('diff','--name-only',UP,'--',UI).splitlines()

def draw_fn(source,name):
    tree,classes,*_=source
    cls=classes[name]
    fn=next((n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='draw'),None)
    if fn is None: # The original Curve and Surface menus share draw_curve.
        assert any(ast.unparse(n)=='draw = draw_curve' for n in cls.body)
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='draw_curve')
    env=dict(bpy=bpy,i18n_contexts=trans.contexts,iface_=trans.pgettext_iface)
    exec(compile(ast.Module([fn],[]), name, 'exec'),env)
    label=next(ast.literal_eval(n.value) for n in cls.body if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='bl_label')
    def trace(ctx,inherit='INVOKE_REGION_WIN'):
        layout=Layout()
        layout.operator_context=inherit
        layout.template_node_operator_asset_root_items=lambda: layout.log.append(('root_assets',))
        env[fn.name](NS(layout=layout,bl_label=label),ctx)
        return layout.log
    return trace

header='VIEW3D_MT_editor_menus'
view=ast.unparse(after[1]['VIEW3D_MT_view'])
assert view.count('draw_viewport_menu_choice')==1
assert view.index('show_region_hud')<view.index('draw_viewport_menu_choice')<view.index('layout.separator()',view.index('show_region_hud'))
traces={key:[draw_fn(t,key) for t in (before,after)] for key in [header,*model._ORIGINAL]}
rna='source/blender/makesrna/intern/rna_context.cc'
modes=re.findall(r'\{CTX_MODE_(\w+), "(\w+)"',git('show',UP+':'+rna))
assert modes==re.findall(r'\{CTX_MODE_(\w+), "(\w+)"',(ROOT/rna).read_text())
modes=[x for k,x in modes if not k.endswith('_LEGACY')]
report['non_legacy_modes']=modes
def context(name='Modeling',role=None,area='VIEW_3D',preset=ui.PRESET_NAME,style='BLENDER'):
    wm=NS(axismeld_viewport_menus=style,keyconfigs=NS(active=NS(name=preset)))
    return NS(workspace=NS(name=name,get=lambda key:role),window_manager=wm,area=NS(type=area))
states=[context(),context('建模.001'),context('Rigging',preset='Blender'),context('Renamed','RIGGING')]
plain=[context('Layout'),context('Animation')]
styles=('MAYA','BLENDER','MODELING','RIGGING','ANIMATION','FX','RENDERING')
assert tuple(MENU_SETS)==styles[2:]
assert ui._RIGGING_HEADER_MENUS=={'VIEW3D_MT_edit_armature','VIEW3D_MT_pose','VIEW3D_MT_paint_weight'}
report['plain_workspaces']=[ctx.workspace.name for ctx in plain]
report['viewport_choices']=styles
report['manual_roots']={}
for style, roots in MENU_SETS.items():
    skip={'menubar.cache','menubar.flow','menubar.arnold','menubar.help'}
    if style=='MODELING':
        skip.update(('modeling.deform','modeling.generate'))
    report['manual_roots'][style]=[k for k in roots if not k.startswith('common.') and k not in skip]

def check_manual_header(ctx, native, style):
    """Only the two regrouped sets may replace native hosts. Other sets append their own roots."""
    ctx.window_manager.axismeld_viewport_menus=style
    rows=traces[header][1](ctx)
    hidden={'MODELING':model._ORIGINAL,'RIGGING':ui._RIGGING_HEADER_MENUS}.get(style,())
    kept=[r for r in native if r[0]!='menu' or r[1] not in hidden]
    assert rows[:len(kept)]==kept,(style,ctx.mode)
    roots=report['manual_roots'].get(style,())
    hosts=ui._BLENDER_MODELING_MENUS if style=='MODELING' else {}
    ids=[hosts.get(k,ui._MENU_NAMES[k]) for k in roots]
    if style=='MODELING' and ctx.mode=='EDIT_CURVES':
        ids[roots.index('modeling.curves')]='VIEW3D_MT_edit_curves'
    assert [(r[0],r[1]) for r in rows[len(kept):]]==[('menu',k) for k in ids],(style,ctx.mode)

for mode in modes:
    for mask in (range(4) if mode in {'PAINT_WEIGHT','PAINT_TEXTURE','PAINT_VERTEX'} else
                 range(8) if mode=='SCULPT_GREASE_PENCIL' else range(2) if mode=='OBJECT' else range(1)):
        kind={'EDIT_TEXT':'FONT','EDIT_METABALL':'META','POSE':'ARMATURE','SCULPT_CURVES':'CURVES'}.get(
            mode,'GREASEPENCIL' if mode.endswith('GREASE_PENCIL') else mode[5:] if mode.startswith('EDIT_') else 'MESH')
        obj=NS(type=kind,data=NS(use_paint_mask=bool(mask&1),use_paint_mask_vertex=bool(mask&2)))
        for ctx in (*states,*plain):
            ctx.mode,ctx.active_object,ctx.edit_object=mode,None if mode=='OBJECT' and mask else obj,obj if mode.startswith('EDIT_') else None
            ctx.tool_settings=NS(use_gpencil_select_mask_point=mask&1,use_gpencil_select_mask_stroke=mask&2,use_gpencil_select_mask_segment=mask&4)
        for ctx in states:
            a,b=(f(ctx) for f in traces[header])
            assert a==b,(mode,mask,a,b)
            report['headers'][f'{mode}/{mask}']=[row[1] if row[0]=='menu' else row[0] for row in a]
            for host in (r[1] for r in a if r[0]=='menu' and r[1] in model._ORIGINAL):
                for bullet,freestyle,inherit in product((False,True),(False,True),('INVOKE_REGION_WIN','EXEC_DEFAULT')):
                    bpy.app.build_options=NS(bullet=bullet,freestyle=freestyle)
                    left,right=(f(ctx,inherit) for f in traces[host])
                    assert left==right,(mode,host,inherit,[(i,x,y) for i,(x,y) in enumerate(zip(left,right)) if x!=y][:3],len(left),len(right))
                    key=mode+'/'+host
                    report['bodies'].setdefault(key,[]).append(sha(json.dumps(left,sort_keys=True).encode()))
        # Plain workspaces stay native until a deliberate choice. Returning to Maya clears the choice.
        for ctx in plain:
            native=traces[header][0](ctx)
            for style in styles:
                check_manual_header(ctx,native,style)
assert {k.split('/')[1] for k in report['bodies']}==set(model._ORIGINAL)
ids={m for row in report['headers'].values() for m in row}-{'root_assets'}
assert ids<=set(after[3]) and ids<=after[1].keys(),ids-set(after[3])
assert ui._VIEWPORT_SUPPLEMENTS.keys()<=ids and ui._RIGGING_HEADER_MENUS<=ids
assert ui._REPLACED_HEADER_MENUS==set(model._ORIGINAL)
report['header_registered_menu_ids']=sorted(ids)

# Retained registered host IDs and callback lifecycle with simulated append/prepend sentinels.
hosts={k:[object(),object()] for k in ui._VIEWPORT_SUPPLEMENTS}
for key,lst in hosts.items():
    setattr(types,key,lst)
sentinels={key:list(lst) for key,lst in hosts.items()}
for cycle in range(2):
    ui.register_props()
    assert types.WindowManager.axismeld_viewport_menus['default']=='MAYA'
    assert types.WindowManager.axismeld_viewport_menus['options']=={'SKIP_SAVE'}
    assert tuple(k for k,*_ in types.WindowManager.axismeld_viewport_menus['items'])==styles
    assert all(len(lst)==3 for lst in hosts.values())
    for ctx in states:
        assert ui.viewport_menu_layout(hosts,ctx) is hosts
        assert model.modeling_icon_layout(hosts,ctx,None) is hosts and rig.rigging_icon_layout(hosts,ctx,None) is hosts
        for lst in hosts.values():
            layout=Layout()
            lst[-1](NS(layout=layout),ctx)
            assert not layout.log
        for style in (*styles,'BLENDER'):
            ctx.window_manager.axismeld_viewport_menus=style
            seen=[]
            ui.draw_viewport_menu_choice(NS(prop_menu_enum=lambda wm,key:seen.append(key)),ctx)
            assert seen==['axismeld_viewport_menus']
            roles=(ui.modeling_workspace(ctx),ui.rigging_workspace(ctx))
            expected=(ctx in states[:2],ctx in states[2:]) if style=='MAYA' else (style=='MODELING',style=='RIGGING')
            assert roles==expected
    ui.unregister_props()
    assert hosts==sentinels and not ui._HOST_CALLBACKS
    assert not hasattr(types.WindowManager,'axismeld_viewport_menus')
report['supplement_hosts']=sorted(hosts)
for ctx,style in product(plain,styles):
    ctx.window_manager.axismeld_viewport_menus=style
    seen=[]
    ui.draw_viewport_menu_choice(NS(prop_menu_enum=lambda wm,key:seen.append(key)),ctx)
    assert seen==([] if style=='MAYA' else ['axismeld_viewport_menus'])
    assert ui._active_role(ctx)==(style if style in MENU_SETS else None)
inactive=[context('Modeling',preset='Blender')]
rna_area='source/blender/makesrna/intern/rna_space.cc'
def read_areas(text):
    block=text.split('rna_enum_space_type_items[] = {')[1].split('};')[0]
    block=re.sub(r'#if 0.*?#endif','',block,flags=re.S)
    return sorted(set(re.findall(r'\{SPACE_\w+,\s*"([A-Z_0-9]+)"',block))-{'VIEW_3D','EMPTY'})
areas=read_areas(git('show',UP+':'+rna_area))
assert areas==read_areas((ROOT/rna_area).read_text())
assert {'IMAGE_EDITOR','OUTLINER','PROPERTIES','TOPBAR'}<=set(areas),areas
inactive.extend(context(name,area=area) for area,name in product(areas,('Modeling','Rigging')))
for ctx,style in product(inactive,styles):
    ctx.window_manager.axismeld_viewport_menus=style
    assert ui.viewport_menu_layout(hosts,ctx) is hosts
    ui.draw_viewport_menu_choice(NS(),ctx)
    ui.draw_selected_menu_set(NS(),ctx)
    assert not ui.modeling_workspace(ctx) and not ui.rigging_workspace(ctx)
    assert model.modeling_icon_layout(hosts,ctx,None) is hosts and rig.rigging_icon_layout(hosts,ctx,None) is hosts
report['non_target_area_ids']=areas
for preset in (ui.PRESET_NAME,'Blender'):
    entries=[]
    for style in styles:
        layout=Layout()
        ctx=context(area='TOPBAR',preset=preset,style=style)
        for key in ('common.file','common.edit','common.windows','menubar.help'):
            ui.draw_supplement(layout,ctx,key)
        ui.draw_menu_sets_entry(layout,ctx)
        entries.append([r[1] for r in layout.log if r[0]=='menu'])
    assert all(entry==entries[0] for entry in entries)
    assert entries[0]==([ui._MENU_NAMES[k] for k in ('common.file','common.edit','common.windows','menubar.help')]+
                        ['AXISMELD_MT_workspace_menu_sets'] if preset==ui.PRESET_NAME else [])
    report.setdefault('global_supplements_by_keymap',{})[preset]=entries[0]
report['script_sha256']=sha(Path(__file__).read_bytes())
report['python']=sys.version
report['states']=['Modeling (AxisMeld Maya)','建模.001 (AxisMeld Maya)','Rigging (Blender)','Renamed (role RIGGING)']
report['menu_signature_checks']=['registered IDs','native order','keyword arguments','operator properties',
                                'operator context','enabled','separators','node assets','menu contents']
watch=[UI+p for p in files+['space_axismeld_menubar.py','space_axismeld_layout.py','space_axismeld_shelf.py','space_axismeld_dock.py','space_axismeld_native_modeling.py','space_axismeld_native_rigging.py']]
watch.extend(['scripts/modules/axismeld/menubar_reference.py','scripts/modules/axismeld/workspace_menu_catalog.py'])
report['sha256']={f:sha((ROOT/f).read_bytes()) for f in watch+[rna,rna_area,'tests/python/axismeld_native_modeling_groups_test.py']}
report['scope']='Offline source traces with stub UI. No GUI execution, operator polling or third-party callbacks.'
report['summary']=dict(mode_count=len(modes),header_menu_ids=len(ids),header_cases=len(report['headers'])*len(states),host_mode_paths=len(report['bodies']),
                       original_draw_cases=sum(map(len,report['bodies'].values())),inactive_cases=len(inactive)*len(styles),
                       plain_workspace_headers=len(plain)*len(styles)*len(report['headers']))
report['bodies']={k:dict(cases=len(v),distinct_trace_hashes=sorted(set(v))) for k,v in report['bodies'].items()}
if args.report:
    with args.report.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
print('PASS', report['summary'])
