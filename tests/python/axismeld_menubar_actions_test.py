# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
from contextlib import contextmanager
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import sys
import unittest
from unittest.mock import patch

PACKAGE_DIR=Path(__file__).resolve().parents[2]/'scripts/modules/axismeld'
PACKAGE='_axismeld_actions_fixture'

def child_window(parent, alignment='TOP', *, visible=True):
    opposite = 'BOTTOM' if alignment == 'TOP' else 'TOP'
    regions = [NS(type='HEADER', alignment=alignment), NS(type='TOOL_HEADER', alignment=alignment),
               NS(type='FOOTER', alignment=opposite), NS(type='NAVIGATION_BAR', alignment='RIGHT')]
    area = NS(type='VIEW_3D', spaces=NS(active=NS(show_region_header=visible)), regions=regions)
    return NS(screen=NS(areas=[area], is_temporary=False), parent=parent)


class Op:
    def __init__(self,callback=None): self.calls=[]; self.callback=callback; self.allowed=True
    def poll(self): return self.allowed
    def __call__(self,*args,**kwargs):
        self.calls.append((args,kwargs))
        return self.callback() if self.callback else {'FINISHED'}

def fixture():
    area=NS(type='VIEW_3D',regions=[],spaces=NS(active=NS()))
    region=NS(type='WINDOW');area.regions=[region]
    screen=NS(areas=[area]);window=NS(screen=screen, parent=None)
    ctx=NS(window=window,screen=screen,area=area,region=region,mode='OBJECT',scene=NS(is_editable=True),
           window_manager=NS(windows=[window]), maya=True)

    @contextmanager
    def override(**kwargs):
        if 'window' in kwargs:
            kwargs['screen'] = kwargs['window'].screen
        original = {key: getattr(ctx, key) for key in kwargs}
        try:
            vars(ctx).update(kwargs)
            yield
        finally:
            vars(ctx).update(original)

    def flip():
        if ctx.area not in ctx.screen.areas or ctx.region not in ctx.area.regions:
            raise AssertionError('Header flip escaped its editor')
        ctx.region.alignment = {'TOP': 'BOTTOM', 'BOTTOM': 'TOP'}[ctx.region.alignment]
        return {'FINISHED'}

    ctx.temp_override = override
    object_ops=NS(**{name:Op() for name in ['camera_add','light_add','armature_add','metaball_add',
                     'volume_add','grease_pencil_add','speaker_add','effector_add']})
    wm=NS(window_new=Op(),window_close=Op())
    screen_ops = NS(axismeld_focus_outliner=Op(lambda: {'PASS_THROUGH'}), region_flip=Op(flip))
    bpy=NS(ops=NS(object=object_ops,wm=wm,screen=screen_ops),context=ctx,app=NS(background=False))
    sys.modules['bpy']=bpy
    sys.modules['bl_ui.space_axismeld_layout'] = NS(is_maya_panel=lambda c: c.maya and not c.screen.is_temporary)
    sys.modules['bl_ui.space_outliner'] = NS(init_maya_outliner=lambda s: setattr(s, 'use_filter_collection', False))
    return importlib.import_module(PACKAGE+'.menubar_actions'),bpy,ctx

class MenubarActionsTest(unittest.TestCase):
    def setUp(self):
        # Resolve relative workflow imports from this checkout in a fresh package.
        spec=importlib.util.spec_from_file_location(PACKAGE, PACKAGE_DIR/'__init__.py')
        package=importlib.util.module_from_spec(spec)
        self.enterContext(patch.dict(sys.modules, {PACKAGE:package}))
        spec.loader.exec_module(package)

    def test_metadata_import_does_not_require_bpy(self):
        with patch.dict(sys.modules,{'bpy':None}):
            module=importlib.import_module(PACKAGE+'.menubar_actions')
        categories = {'create': 'Create', 'animation': 'Visualize', 'cache': 'Cache', 'mash': 'MASH',
                      'editor': 'Windows', 'window': 'Windows', 'properties': 'Windows'}
        self.assertEqual({item['category'] for item in module.ACTIONS.values()}, set(categories.values()))
        for key, item in module.ACTIONS.items():
            with self.subTest(key=key):
                self.assertEqual(item['category'], categories[key.partition('.')[0]])
                self.assertIsInstance(item['section'], tuple)

    def test_closed_keys_and_semantic_rtcs(self):
        mod,bpy,ctx=fixture()
        expected = {
            'create': 'camera light_sun light_point light_spot light_area armature metaball volume '
                      'grease_pencil speaker force_field geometry_nodes_modifier multi_stereo_rig stereo_camera',
            'editor': 'outliner shader geometry_nodes compositor graph dopesheet nla text console uv '
                      'geometry_groups shader_groups trax sequencer viewport shape nodes assets',
            'properties': 'object_transform modifier tool_settings attribute channel render',
            'window': 'minimize_application raise_main_window raise_application_windows collection_membership '
                      'partition_membership animation_layers field_weights deformer_links key_links pass_links '
                      'camera_markers quick_rig ik_editor hair_curves stroke_paint create_stereo_layer '
                      'stereo_eye_preview pose_assets ghosting_editor motion_trail channel_control light_centric '
                      'object_centric render_flags shading_group home drivers render_layers stereo_editor '
                      'stereo_group_editor light_editor display_layers file_paths hypergraph_hierarchy '
                      'hypergraph_connections hypergraph_hierarchy.options hypergraph_connections.options '
                      'asset_editor evaluation_graph modifier_profiler namespace_editor connection_editor '
                      'component_editor attribute_spreadsheet',
            'animation': 'create_snapshot create_snapshot.options update_snapshot',
            'cache': 'fold_history paint_weights paint_weights.options append_pc2 append_pc2.options '
                     'merge_pc2 merge_pc2.options trim_pc2_frames trim_pc2_frames.options replace_pc2_frames '
                     'replace_pc2_frames.options create_pc2 create_pc2.options replace_pc2 replace_pc2.options '
                     'refresh_archives unlink_geometry unlink_geometry.options disable_mesh_viewport enable_mesh_viewport',
            'mash': 'connect_type_svg distribution_trails assign_solver shell_dynamics add_solver deform_points '
                    'blend_mesh cache_network create_network create_network.options editor switch_output create_pivot '
                    'bake_instancer mesh_from_points point_cloud_from_points distribute_on_points',
        }
        self.assertEqual(set(mod.ACTIONS),
                         {f'{prefix}.{key}' for prefix, keys in expected.items() for key in keys.split()})
        self.assertEqual(mod.ACTIONS['properties.render']['maya_command'],'RenderGlobalsWindow')
        self.assertEqual(mod.ACTIONS['create.camera']['maya_command'],'CreateCameraOnly')
        self.assertNotIn('maya_command',mod.ACTIONS['create.armature'])
        self.assertFalse(mod.available(ctx,'object.delete')[0])
        self.assertEqual(mod.run(ctx,'object.delete'),{'CANCELLED'})

    def test_workflows_preserve_native_creation_order_and_arguments(self):
        mod,bpy,ctx=fixture()
        expected={
            'camera': ('camera_add', {}),
            'light_sun': ('light_add', {'type':'SUN'}),
            'light_point': ('light_add', {'type':'POINT'}),
            'light_spot': ('light_add', {'type':'SPOT'}),
            'light_area': ('light_add', {'type':'AREA'}),
            'armature': ('armature_add', {}),
            'metaball': ('metaball_add', {'type':'BALL'}),
            'volume': ('volume_add', {}),
            'grease_pencil': ('grease_pencil_add', {'type':'EMPTY'}),
            'speaker': ('speaker_add', {}),
            'force_field': ('effector_add', {'type':'FORCE'}),
        }
        self.assertEqual(list(mod._CREATES), list(expected))
        additional = 'geometry_nodes_modifier multi_stereo_rig stereo_camera'.split()
        self.assertEqual([key for key in mod.ACTIONS if key.startswith('create.')],
                         ['create.' + key for key in (*expected, *additional)])
        for key,(name,props) in expected.items():
            with self.subTest(key=key):
                self.assertEqual(mod.run(ctx,'create.'+key),{'FINISHED'})
                op=getattr(bpy.ops.object,name)
                self.assertEqual(op.calls,[(('EXEC_DEFAULT',True),props)])
                op.calls.clear()

    def test_workflows_preserve_native_editor_order_and_subtypes(self):
        mod,bpy,ctx=fixture()
        expected={
            'outliner': ('OUTLINER',None),
            'shader': ('NODE_EDITOR','ShaderNodeTree'),
            'geometry_nodes': ('NODE_EDITOR','GeometryNodeTree'),
            'compositor': ('NODE_EDITOR','CompositorNodeTree'),
            'graph': ('GRAPH_EDITOR',None),
            'dopesheet': ('DOPESHEET_EDITOR',None),
            'nla': ('NLA_EDITOR',None),
            'text': ('TEXT_EDITOR',None),
            'console': ('CONSOLE',None),
            'uv': ('IMAGE_EDITOR','UV'),
        }
        self.assertEqual(list(mod._EDITORS), list(expected))
        additional = 'geometry_groups shader_groups trax sequencer viewport shape nodes assets'.split()
        self.assertEqual([key for key in mod.ACTIONS if key.startswith('editor.')],
                         ['editor.' + key for key in (*expected, *additional)])
        def create():
            ctx.window_manager.windows.append(child_window(ctx.window))
            return {'FINISHED'}
        bpy.ops.wm.window_new.callback=create
        for key,(kind,subtype) in expected.items():
            with self.subTest(key=key):
                self.assertEqual(mod.run(ctx,'editor.'+key),{'FINISHED'})
                area=ctx.window_manager.windows[-1].screen.areas[0]
                self.assertEqual(area.type,kind)
                self.assertEqual(getattr(area.spaces.active,'tree_type',None)
                                 if kind=='NODE_EDITOR' else getattr(area,'ui_type',None),subtype)
                self.assertEqual(ctx.area.type,'VIEW_3D')

    def test_creation_once_native_undo_and_no_mode_change(self):
        mod,bpy,ctx=fixture()
        self.assertEqual(mod.run(ctx,'create.light_sun'),{'FINISHED'})
        self.assertEqual(bpy.ops.object.light_add.calls,[(('EXEC_DEFAULT',True),{'type':'SUN'})])
        self.assertEqual(ctx.mode,'OBJECT')
    def test_no_implicit_edit_mode_or_context_switch(self):
        mod,bpy,ctx=fixture()
        for field,value in [('mode','EDIT_MESH'),('area',NS(type='TEXT_EDITOR')),('region',None)]:
            old=getattr(ctx,field);setattr(ctx,field,value)
            self.assertFalse(mod.available(ctx,'create.camera')[0])
            self.assertEqual(mod.run(ctx,'create.camera'),{'CANCELLED'})
            setattr(ctx,field,old)
        self.assertEqual(bpy.ops.object.camera_add.calls,[])
    def test_stale_source_window_and_native_poll_reject(self):
        mod,bpy,ctx=fixture();ctx.window_manager.windows=[]
        self.assertFalse(mod.available(ctx,'create.camera')[0])
        ctx.window_manager.windows=[ctx.window];bpy.ops.object.camera_add.allowed=False
        self.assertFalse(mod.available(ctx,'create.camera')[0])
    def test_outliner_opens_once_then_reuses_or_cancels_without_retry(self):
        mod, bpy, ctx = fixture()
        target = child_window(ctx.window, 'BOTTOM')
        lookup = bpy.ops.screen.axismeld_focus_outliner
        def create():
            ctx.window_manager.windows.append(target)
            return {'FINISHED'}
        bpy.ops.wm.window_new.callback = create
        self.assertEqual(mod.run(ctx, 'editor.outliner'), {'FINISHED'})
        self.assertEqual(target.screen.areas[0].type, 'OUTLINER')
        space = target.screen.areas[0].spaces.active
        self.assertFalse(space.use_filter_collection)
        space.use_filter_collection = True  # Explicit user change after creation.
        header = target.screen.areas[0].regions[0]
        self.assertEqual(header.alignment, 'TOP')
        header.alignment = 'BOTTOM'  # User flips it after creation.
        for result in ({'FINISHED'}, {'CANCELLED'}):
            lookup.callback = lambda: result
            self.assertEqual(mod.run(ctx, 'editor.outliner'), result)
        self.assertEqual(len(bpy.ops.wm.window_new.calls), 1)
        self.assertTrue(space.use_filter_collection)
        self.assertEqual(header.alignment, 'BOTTOM')
        self.assertEqual(bpy.ops.wm.window_close.calls, [])
        self.assertEqual(lookup.calls, [(('EXEC_DEFAULT', False), {'libraries': False})] * 3)
        self.assertEqual(ctx.area.type, 'VIEW_3D')

    def test_reference_and_compatibility_windows_keep_native_defaults(self):
        for maya in (True, False):
            mod, bpy, ctx = fixture()
            ctx.maya = maya
            target = child_window(ctx.window)
            space = target.screen.areas[0].spaces.active
            space.use_filter_collection = True

            def create():
                ctx.window_manager.windows.append(target)
                return {'FINISHED'}

            bpy.ops.wm.window_new.callback = create
            if maya:
                # The library editor calls _open_editor directly.
                result = mod._open_editor(ctx, 'editor.outliner')
            else:
                result = mod.run(ctx, 'editor.outliner')
            self.assertEqual(result, {'FINISHED'})
            self.assertTrue(space.use_filter_collection)

    def test_existing_reference_outliner_does_not_retarget_or_duplicate(self):
        mod, bpy, ctx = fixture()
        refs = importlib.import_module(PACKAGE + '.file_references')
        lookup = bpy.ops.screen.axismeld_focus_outliner
        for result in ({'FINISHED'}, {'CANCELLED'}):
            lookup.callback = lambda: result
            self.assertEqual(refs._editor(ctx), result)
        self.assertEqual(lookup.calls, [(('EXEC_DEFAULT', False), {'libraries': True})] * 2)
        self.assertEqual(bpy.ops.wm.window_new.calls, [])
        self.assertEqual(bpy.ops.wm.window_close.calls, [])
        self.assertEqual(ctx.area.type, 'VIEW_3D')

    def test_new_editor_header_only_flips_visible_bottom_maya_child(self):
        for case in ('bottom', 'top', 'hidden', 'no_header', 'blender', 'temporary', 'main'):
            with self.subTest(case=case):
                mod, bpy, ctx = fixture()
                source, source_area, source_region = ctx.window, ctx.area, ctx.region
                ctx.maya = case != 'blender'
                window = child_window(None if case == 'main' else source,
                                      'TOP' if case == 'top' else 'BOTTOM', visible=case != 'hidden')
                window.screen.is_temporary = case == 'temporary'
                area = window.screen.areas[0]
                if case == 'no_header':
                    area.regions.pop(0)
                original = [r.alignment for r in area.regions]

                def create():
                    ctx.window_manager.windows.append(window)
                    return {'FINISHED'}

                bpy.ops.wm.window_new.callback = create
                self.assertEqual(mod.run(ctx, 'editor.graph'), {'FINISHED'})
                expected = ['TOP', 'TOP', 'BOTTOM', 'RIGHT'] if case == 'bottom' else original
                self.assertEqual([r.alignment for r in area.regions], expected)
                self.assertEqual(bpy.ops.screen.region_flip.calls,
                                 [(('EXEC_DEFAULT', False), {})] * (3 if case == 'bottom' else 0))
                self.assertEqual(area.type, 'GRAPH_EDITOR')
                self.assertIs(ctx.window, source)
                self.assertIs(ctx.area, source_area)
                self.assertIs(ctx.region, source_region)
                self.assertEqual(bpy.ops.wm.window_close.calls, [])

    def test_editor_changes_only_unique_new_window(self):
        mod,bpy,ctx=fixture();source=ctx.window
        extra=NS(screen=NS(areas=[NS(type='TEXT_EDITOR')]))
        ctx.window_manager.windows.append(extra)
        target=child_window(ctx.window)
        def create():ctx.window_manager.windows.append(target);return {'FINISHED'}
        bpy.ops.wm.window_new.callback=create
        self.assertEqual(mod.run(ctx,'editor.geometry_nodes'),{'FINISHED'})
        self.assertEqual(target.screen.areas[0].type,'NODE_EDITOR')
        self.assertEqual(target.screen.areas[0].spaces.active.tree_type,'GeometryNodeTree')
        self.assertEqual(source.screen.areas[0].type,'VIEW_3D')
        self.assertEqual(extra.screen.areas[0].type,'TEXT_EDITOR')
        self.assertEqual(bpy.ops.wm.window_new.calls,[(('EXEC_DEFAULT',False),{})])
    def test_editor_refuses_reused_window(self):
        mod,bpy,ctx=fixture()
        self.assertEqual(mod.run(ctx,'editor.outliner'),{'CANCELLED'})
        self.assertEqual(ctx.area.type,'VIEW_3D')
        self.assertEqual(bpy.ops.wm.window_close.calls,[])
    def test_editor_invalid_new_layout_closes_only_new_window(self):
        mod,bpy,ctx=fixture()
        target=NS(screen=NS(areas=[]))
        def create():ctx.window_manager.windows.append(target);return {'FINISHED'}
        bpy.ops.wm.window_new.callback=create
        self.assertEqual(mod.run(ctx,'editor.outliner'),{'CANCELLED'})
        self.assertEqual(len(bpy.ops.wm.window_close.calls),1)
        self.assertEqual(ctx.area.type,'VIEW_3D')
    def test_editor_rejects_screen_shared_with_any_existing_window(self):
        mod,bpy,ctx=fixture()
        other=NS(screen=NS(areas=[NS(type='TEXT_EDITOR',spaces=NS(active=NS()))]))
        ctx.window_manager.windows.append(other)
        target=NS(screen=other.screen)
        def create():ctx.window_manager.windows.append(target);return {'FINISHED'}
        bpy.ops.wm.window_new.callback=create
        self.assertEqual(mod.run(ctx,'editor.outliner'),{'CANCELLED'})
        self.assertEqual(other.screen.areas[0].type,'TEXT_EDITOR')
        self.assertEqual(len(bpy.ops.wm.window_close.calls),1)

    def test_background_editor_is_honestly_unavailable(self):
        mod,bpy,ctx=fixture();bpy.app.background=True
        self.assertFalse(mod.available(ctx,'editor.outliner')[0])
        self.assertEqual(mod.run(ctx,'editor.outliner'),{'CANCELLED'})
        self.assertEqual(bpy.ops.wm.window_new.calls,[])

if __name__=='__main__':unittest.main()
