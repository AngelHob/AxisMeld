import importlib.util
from copy import deepcopy
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'scripts/startup/bl_ui/space_axismeld_menubar.py'

class Layout:
    def __init__(self, log=None):
        self.log = [] if log is None else log
        self.enabled = True
        self.context_strings = {}
    def row(self, **kw): return Layout(self.log)
    def column(self, **kw):
        child=Layout(self.log)
        self.log.append(('column',child))
        return child
    def menu(self, name, **kw): self.log.append(('menu', name, kw, self.enabled))
    def operator(self, name, **kw):
        props = types.SimpleNamespace()
        self.log.append(('operator', name, kw, props, self.enabled))
        return props
    def label(self, **kw): self.log.append(('label', kw, self.enabled))
    def separator(self, **kw): self.log.append(('separator', kw))
    def prop_menu_enum(self, owner, name): self.log.append(('enum', owner, name))
    def prop(self, *args, **kw): self.log.append(('prop', args, kw))
    def context_string_set(self, name, value): self.context_strings[name] = value
    def context_pointer_set(self, name, value): self.log.append(('context_pointer', name, value))

def load_ui():
    bpy = types.ModuleType('bpy')
    class Operator:
        axismeld_show_settings = False
        editor_subject = repeat_owner = ''
    bpy.types = types.SimpleNamespace(Menu=type('Menu', (), {}), Operator=Operator, WindowManager=type('WindowManager', (), {}))
    bookmarks = []
    bpy.types.FILEBROWSER_PT_bookmarks_favorites = types.SimpleNamespace(
        prepend=lambda callback: bookmarks.insert(0, callback), remove=bookmarks.remove)
    bpy.types.UIList = type('UIList', (), {})
    bpy.types.PropertyGroup = type('PropertyGroup', (), {})
    bpy.types.Panel = type('Panel', (), {})
    bpy.app = types.ModuleType('bpy.app')
    bpy.app.version = (5, 4, 0)
    bpy.app.handlers = types.ModuleType('bpy.app.handlers')
    bpy.app.handlers.persistent = lambda fn: fn
    bpy.app.handlers.load_pre = []
    bpy.app.handlers.load_post = []
    bpy.app.handlers.save_post = []
    bpy.app.translations = types.ModuleType('bpy.app.translations')
    bpy.app.translations.pgettext_iface = lambda text, context='*': text
    props = bpy.props = types.ModuleType('bpy.props')
    props.CollectionProperty = props.FloatProperty = props.FloatVectorProperty = lambda **kw: kw
    props.IntProperty = props.BoolProperty = props.StringProperty = props.EnumProperty = lambda **kw: kw
    props.BoolVectorProperty = props.IntVectorProperty = props.FloatVectorProperty
    nodes = [{'id':'common.file','kind':'menu','label':'File','children':[
        {'id':'new','kind':'command','label':'New','command':'new'},
        {'id':'missing','kind':'disabled','label':'Unavailable','reason':'No adapter', 'options':{'id':'missing.options','kind':'disabled','label':'Options'}},
        {'id':'native','kind':'native','label':'Recent','native_key':'file.recent'},
    ]}]
    cat = types.ModuleType('axismeld.menubar_catalog')
    cat.build_menubar = lambda: {'sets':{key:('common.file',) for key in ('MODELING','RIGGING','ANIMATION','FX','RENDERING')},'menus':nodes}
    projection = types.ModuleType('axismeld.workspace_menu_catalog')
    projection.build_workspace_menubar = cat.build_menubar
    runtime = types.ModuleType('axismeld.menubar_runtime')
    runtime.source_token = lambda context: 'captured'
    runtime.available = lambda *args: (True, '')
    runtime.state = lambda *args: None
    runtime.run = lambda *args: args
    runtime.shortcut_source = lambda *args: None
    runtime.shelf_handoff_origin = lambda *_: ''
    native = types.ModuleType('axismeld.menubar_native')
    native.draw_native = lambda layout, context, key, **kw: layout.log.append(('native', context, key, kw))
    blf = types.ModuleType('blf'); blf.size = lambda *args: None
    blf.dimensions = lambda font, text: (len(text)*10, 12)
    translations = types.ModuleType('axismeld.translations')
    translations.iface = translations.tip = lambda text, context='*': text
    # Use the checkout's workflow modules and mock only Blender-facing adapters.
    package = types.ModuleType('axismeld')
    package.__path__ = [str(ROOT / 'scripts/modules/axismeld')]
    mathutils = types.ModuleType('mathutils')
    mathutils.Vector = type('Vector', (), {})
    mathutils.Matrix = type('Matrix', (), {})
    extras = types.ModuleType('bpy_extras')
    extras.anim_utils = types.ModuleType('bpy_extras.anim_utils')
    # These helpers can be imported, but menu drawing must not run them.
    def no_animation(*args, **kwargs):
        raise AssertionError('Menu drawing must not access action channels')
    extras.anim_utils.action_ensure_channelbag_for_slot = no_animation
    extras.anim_utils.action_get_channelbag_for_slot = no_animation
    modules = {'blf': blf, 'bpy': bpy, 'bpy.types': bpy.types, 'bpy.props': props,
               'bpy.app': bpy.app, 'bpy.app.handlers': bpy.app.handlers,
               'bpy.app.translations': bpy.app.translations,
               'bmesh': types.ModuleType('bmesh'), 'mathutils': mathutils,
               'bpy_extras': extras, 'bpy_extras.anim_utils': extras.anim_utils,
               'axismeld': package, 'axismeld.menubar_catalog': cat,
               'axismeld.workspace_menu_catalog': projection, 'axismeld.menubar_runtime': runtime,
               'axismeld.menubar_native': native, 'axismeld.translations': translations}
    # Use a real package path for UI siblings without starting Blender's registration.
    ui_package = types.ModuleType('bl_ui')
    ui_package.__path__ = [str(UI.parent)]
    modules['bl_ui'] = ui_package
    # Keep the Blender API mocked but load the same label/context table as the menus.
    terms = importlib.util.spec_from_file_location(
        'axismeld.translations_maya', ROOT / 'scripts/modules/axismeld/translations_maya.py')
    modules[terms.name] = importlib.util.module_from_spec(terms)
    terms.loader.exec_module(modules[terms.name])
    with patch.dict(sys.modules, modules):
        for name in tuple(sys.modules):
            if name == 'axismeld.workflows' or name.startswith('axismeld.workflows.'):
                del sys.modules[name]
        # The original shelf IDs are indexed from the Windows entries at import.
        from axismeld import menubar_actions as actions
        nodes.append(dict(id='menubar.command.mesh.extrude_manifold', kind='command',
                          command='mesh.extrude_manifold', label='Extrude Manifold'))
        editors = {'editor.geometry_nodes': actions.GEOMETRY_EDITOR_ROW,
                   **{key: actions.WINDOW_EDITOR_ROWS[key] for key in actions.LEGACY_EDITORS}}
        nodes.extend(dict(id=row, kind='action', action_key=key, label=actions.ACTIONS[key]['label'])
                     for key, row in editors.items())
        spec=importlib.util.spec_from_file_location('bl_ui.space_axismeld_menubar', UI)
        mod = importlib.util.module_from_spec(spec)
        # This row fixture has a single File root. The full five-set composition
        # and its production root checks run in axismeld_application_menu_test.
        from axismeld import application_menu
        with patch.object(application_menu, 'install', side_effect=lambda catalog, _: catalog['sets']):
            spec.loader.exec_module(mod)
    ui_package.space_axismeld_menubar = mod
    # Keep the same host API for lazy imports during draw and unregister, but
    # release the mock catalog so coverage tests read the actual workspace rows.
    lazy = {name: module for name, module in modules.items() if name.startswith('bpy.')}
    lazy.update({'bpy': bpy, 'bl_ui': ui_package, mod.__name__: mod})
    return mod, lazy

class MenuBarUIContract(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, 'path', [str(ROOT / 'scripts/modules'), *sys.path]))
        self.ui, lazy = load_ui()
        # draw_grip lazily resolves these siblings. Our mock window has no tagged layout.
        layout = types.ModuleType('bl_ui.space_axismeld_layout')
        layout.is_maya = lambda context: False
        layout.is_maya_panel = lambda context: layout.is_maya(context)
        lazy[layout.__name__] = layout
        self.enterContext(patch.dict(sys.modules, lazy))
        self.context=types.SimpleNamespace(window_manager=types.SimpleNamespace(keyconfigs=types.SimpleNamespace(active=types.SimpleNamespace(name='Blender')), axismeld_menubar_set='MODELING'), window=types.SimpleNamespace(height=300), preferences=types.SimpleNamespace(system=types.SimpleNamespace(ui_scale=2),ui_styles=[types.SimpleNamespace(widget=types.SimpleNamespace(points=11))]))
        self.context.window.parent = None

    def test_native_profile_bypasses_axis_menu_for_named_workspaces(self):
        self.context.workspace = types.SimpleNamespace(name='Rigging')
        self.context.area = types.SimpleNamespace(type='VIEW_3D')
        self.context.window_manager.keyconfigs.active.name = self.ui.PRESET_NAME
        self.context.preferences.view = types.SimpleNamespace(use_axismeld_blender_ui=False)
        self.assertTrue(self.ui.enabled(self.context))
        self.assertEqual(self.ui._viewport_role(self.context), 'RIGGING')
        self.context.preferences.view.use_axismeld_blender_ui = True
        self.assertFalse(self.ui.enabled(self.context))
        self.assertIsNone(self.ui._viewport_role(self.context))

    def test_only_maya_named_separators_skip_the_icon_cell(self):
        host = sys.modules['bl_ui.space_axismeld_layout']
        for maya in (True, False):
            with patch.object(host, 'is_maya', return_value=maya):
                for title in ('Objects', 'Construction Aids', 'Scene Management', '场景管理'):
                    layout = Layout()
                    row = layout.row()
                    with patch.object(layout, 'row', return_value=row):
                        self.ui._draw_item(layout, self.context, {'kind': 'separator', 'label': title})
                    self.assertEqual(row.context_strings, {'axismeld_menu_section': '1'} if maya else {})
                    self.assertEqual(getattr(row, 'scale_y', 1.0), .5 if maya else 1.0)
                    self.assertEqual(layout.context_strings, {})
                    self.assertEqual(layout.log, [('label', {'text': title, 'text_ctxt': '*'}, False)])
                layout = Layout()
                self.ui._draw_item(layout, self.context, {'kind': 'separator', 'label': ''})
                self.assertEqual(layout.log, [('separator', {'factor': .3})])

    def test_tear_off_draws_only_one_gray_line_before_button_highlight(self):
        editors = ROOT / 'source/blender/editors'
        widgets = (editors / 'interface/interface_widgets.cc').read_text(encoding='utf-8')
        grip = widgets.split('void draw_maya_menu_grip(', 1)[1].split('static bool maya_workspace(', 1)[0]
        self.assertIn('top = bottom + 1;', grip)
        self.assertIn('immUniformColor4ub(gray, gray, gray, 255)', grip)
        self.assertNotIn('text_sel', grip)
        draw = widgets.split('void draw_button(', 1)[1]
        self.assertLess(draw.index('draw_maya_menu_grip('), draw.index('wt->draw(&wt->wcol'))
        overlay = (editors / 'space_view3d/view3d_axismeld_hotbox_draw.cc').read_text(encoding='utf-8')
        self.assertIn('entry.selected && !r.tear_off', overlay)
        self.assertIn('ui::draw_maya_menu_grip(', overlay)

    def test_windows_grip_precedes_return_files_and_editor_additions(self):
        ui, ctx = self.ui, self.context
        ctx.window_manager.keyconfigs.active.name = 'AxisMeld_Maya_2026'
        host = sys.modules['bl_ui.space_axismeld_layout']
        host.is_maya = lambda context: True
        dock = types.ModuleType('bl_ui.space_axismeld_dock')
        dock.draw_return_menu = lambda layout, context: layout.menu('return')
        self.enterContext(patch.dict(sys.modules, {dock.__name__: dock}))
        ui.bpy.types.Region = types.SimpleNamespace(
            bl_rna=types.SimpleNamespace(properties={'axismeld_menu_token'}))
        self.enterContext(patch.object(ui.palette.runtime, 'resolve_source', return_value=True, create=True))

        def additions(layout, context, identifier):
            layout.menu('AXISMELD_MT_window_files' if identifier == 'common.windows' else 'editor')
            return True

        host.draw_window_entries = additions
        identifiers = ['common.windows'] + ['maya.common.windows.' + group + '_editors'
                                             for group in ('general', 'modeling', 'animation', 'rendering')]
        for identifier in identifiers:
            for existing_separator in (False, True):
                with self.subTest(identifier=identifier, separator=existing_separator):
                    nodes = [{'id': 'new', 'kind': 'command', 'label': 'New', 'command': 'new'}]
                    if existing_separator:
                        nodes.insert(0, {'id': 'sep', 'kind': 'separator', 'label': ''})
                    layout = Layout()
                    with patch.dict(ui._MENU_NAMES, {identifier: 'host'}), patch.object(
                            ui, '_menu_nodes', return_value=nodes):
                        ui.draw_menu(layout, ctx, identifier)
                    lines = [row[1] if row[0] in {'operator', 'menu'} else row[0]
                             for row in layout.log if row[0] != 'column']
                    extra = ['return', 'AXISMELD_MT_window_files'] if identifier == 'common.windows' else ['editor']
                    self.assertEqual(lines, ['screen.axismeld_tear_off_menu', *extra, 'separator',
                                             'wm.axismeld_menubar_execute'])

    def test_opt_in_and_original_header_survives(self):
        layout=Layout(); self.assertFalse(self.ui.draw_bar(layout,self.context)); self.assertEqual(layout.log,[])
        self.context.window_manager.keyconfigs.active.name='AxisMeld_Maya_2026'
        self.assertTrue(self.ui.draw_bar(layout,self.context)); self.assertEqual(len([r for r in layout.log if r[0]=='menu']),1)
        source=(ROOT/'scripts/startup/bl_ui/space_topbar.py').read_text()
        self.assertNotIn('class TOPBAR_HT_menubar',source)
        registration=(ROOT/'scripts/startup/bl_ui/__init__.py').read_text()
        self.assertIn('space_axismeld_menubar.register_props()',registration)
        self.assertIn('space_axismeld_menubar.unregister_props()',registration)
        self.assertIn('TOPBAR_MT_editor_menus.draw_collapsible(context, layout)',source)
        self.assertIn('layout.template_ID_tabs(window, "workspace"',source)
        self.assertIn('screen.back_to_previous',source)
    def test_readonly_draw_native_context_and_options(self):
        layout=Layout(); self.ui.draw_menu(layout,self.context,'common.file')
        native=next(r for r in layout.log if r[0]=='native'); self.assertIs(native[1],self.context)
        ops=[r for r in layout.log if r[0]=='operator']
        self.assertTrue(all(r[2].get('icon') for r in ops))
        option=next(r for r in ops if r[2]['icon']=='PREFERENCES'); self.assertFalse(option[4])
        command=next(r for r in ops if getattr(r[3],'key','')=='new'); self.assertEqual(command[3].token,'captured')
    def test_localized_caption_measurement_uses_the_concrete_ui_context(self):
        rows = [
            {'id':'heading','kind':'separator','label':'Heading'},
            {'id':'submenu','kind':'menu','label':'Submenu','children':[{'kind':'disabled'}]},
            {'id':'empty','kind':'menu','label':'Empty','children':[]},
            {'id':'action','kind':'disabled','label':'Action'},
        ]
        contexts = []
        def translate(text, context='*'):
            contexts.append((text, context))
            return {'Heading':'分组标题','Submenu':'子菜单','Empty':'空菜单','Action':'操作'}[text]
        with patch.object(self.ui, '_NODES', {'test':{'children':rows}}), \
             patch.object(self.ui, 'iface', side_effect=translate), \
             patch.object(self.ui.blf, 'dimensions', return_value=(123,12)) as measured, \
             patch.object(self.ui, '_draw_item'):
            self.ui.draw_menu(Layout(), self.context, 'test')
        self.assertEqual(contexts, [('Heading','*'),('Submenu','*'),('Empty','Operator'),('Action','Operator')])
        self.assertEqual([call.args[1] for call in measured.call_args_list], ['分组标题','子菜单','空菜单','操作'])
    def test_search_options_carry_owner_and_keep_user_names(self):
        gear = self.ui.gear_button
        self.assertEqual(gear(self.context, 'Cube'), dict(text='', icon='PREFERENCES'))
        self.context.is_menu_search = True
        lookup = {('Cube', 'Operator'): '立方体', ('Options', '*'): '选项', ('Rename', 'Operator'): '重命名'}
        with patch.object(self.ui, 'iface', side_effect=lambda label, ctxt='*': lookup[label, ctxt]):
            self.assertEqual(gear(self.context, 'Cube'),
                             dict(text='立方体 · 选项', translate=False, icon='PREFERENCES'))
            self.assertEqual(gear(self.context, 'Cube', rename=True)['text'], 'Cube · 重命名')

    def test_search_aliases_end_with_their_owner_and_skip_native_groups(self):
        row = Layout()
        name = 'axismeld_search_names'
        item = {'id': 'image', 'kind': 'native', 'native_key': 'render.image', 'label': 'Render Image'}
        group = dict(item, native_key='render.native', label='Render')
        with patch.object(self.ui, 'iface', return_value='渲染'):
            with self.ui._search_names(row, self.context, item, item['label']):
                self.assertNotIn(name, row.context_strings)
            self.context.is_menu_search = True
            with self.ui._search_names(row, self.context, item, item['label']):
                self.assertIn('Render Image', row.context_strings[name])
            self.assertFalse(row.context_strings[name])
            with self.ui._search_names(row, self.context, group, group['label']):
                self.assertFalse(row.context_strings[name])
            with self.assertRaises(RuntimeError):
                with self.ui._search_aliases(row, ('Frame Selection',)):
                    raise RuntimeError
            self.assertFalse(row.context_strings[name])

    def test_maya_and_blender_rows_keep_distinct_drawing_and_measurement_contexts(self):
        self.context.is_menu_search = True
        for origin, expected in (('maya', 'AxisMeld Maya'), ('blender_extension', 'Operator')):
            node = {'id': 'combine', 'kind': 'command', 'label': 'Combine', 'origin': origin,
                    'command': 'mesh.combine_objects'}
            layout = Layout()
            with patch.object(self.ui, '_NODES', {'test': {'children': [node]}}), \
                 patch.object(self.ui, 'iface', wraps=self.ui.iface) as measured:
                self.ui.draw_menu(layout, self.context, 'test')
            # The width calculation and optional English search alias must agree.
            self.assertEqual([entry.args for entry in measured.call_args_list], [('Combine', expected)] * 2)
            cell = next(row[2] for row in layout.log if row[0] == 'operator')
            self.assertEqual((cell['text'], cell['text_ctxt']), ('Combine', expected))
    def test_old_saved_chinese_modeling_name_keeps_workspace_menus(self):
        self.context.area = types.SimpleNamespace(type='VIEW_3D')
        self.context.window_manager.keyconfigs.active.name = 'AxisMeld_Maya_2026'
        for name in ('Modeling','Modeling.001','建模','建模.001'):
            self.context.workspace = types.SimpleNamespace(name=name)
            self.assertTrue(self.ui.modeling_workspace(self.context))
        self.context.workspace = types.SimpleNamespace(name='My Custom Workspace')
        self.assertFalse(self.ui.modeling_workspace(self.context))
    def test_semantic_shortcut_context_comes_from_same_execution_token(self):
        source=types.SimpleNamespace(window=object(),screen=object(),scene=object(),
                                     view_layer=object(),area=object(),region=object())
        layout=Layout()
        with patch.object(self.ui.menubar_runtime,'shortcut_source',return_value=source) as resolve:
            self.ui._draw_item(layout,self.context,{'kind':'command','label':'Move Tool',
                                                   'command':'transform.move','options':{}})
        resolve.assert_called_once_with(self.context,'command','transform.move','captured')
        pointers={r[1]:r[2] for r in layout.log if r[0]=='context_pointer'}
        for name in ('window','screen','scene','view_layer','area','region'):
            self.assertIs(pointers['axismeld_shortcut_'+name],getattr(source,name))
        op=next(r[3] for r in layout.log if r[0]=='operator')
        self.assertEqual((op.kind,op.key,op.token),('command','transform.move','captured'))
    def test_empty_dynamic_directory_is_visible_gray_with_reason_and_no_empty_popup(self):
        for children in ([], [{'id':'heading','kind':'separator','label':'Scene items'},
                              {'id':'gap','kind':'separator','label':''}]):
            node={'id':'dynamic','kind':'menu','label':'Assign Existing Material',
                  'children':children,'reason':'Scene material provider is not adapted',
                  'icon':'MATERIAL'}
            layout=Layout()
            with patch.object(self.ui,'_MENU_NAMES',{'dynamic':'AXISMELD_MT_empty'}), \
                 patch.object(self.ui.menubar_runtime,'source_token',side_effect=AssertionError('No capture')):
                self.ui._draw_item(layout,self.context,node)
            self.assertFalse(any(row[0]=='menu' for row in layout.log), 'Empty submenu must not open')
            row=next(row for row in layout.log if row[0]=='operator')
            self.assertEqual((row[2]['text'],row[2]['icon'],row[4]),
                             ('Assign Existing Material','MATERIAL',False))
            self.assertEqual((row[3].kind,row[3].key,row[3].token),('disabled','',''))
            self.assertEqual(row[3].reason,node['reason'])
    def test_directory_with_disabled_body_keeps_its_inspectable_hierarchy(self):
        node={'id':'dynamic','kind':'menu','label':'Unavailable Tools',
              'children':[{'id':'tool','kind':'disabled','label':'Tool'}]}
        layout=Layout()
        with patch.object(self.ui,'_MENU_NAMES',{'dynamic':'AXISMELD_MT_tools'}):
            self.ui._draw_item(layout,self.context,node)
        self.assertEqual([row[1] for row in layout.log if row[0]=='menu'],['AXISMELD_MT_tools'])
        self.assertFalse(any(row[0]=='operator' for row in layout.log))
    def test_all_current_empty_directories_keep_their_labels_icons_and_provenance(self):
        from axismeld.workspace_menu_catalog import build_workspace_menubar
        catalog=build_workspace_menubar()
        before=deepcopy(catalog)
        def walk(nodes):
            for node in nodes:
                yield node
                yield from walk(node.get('children',()))
        empty=[node for node in walk(catalog['menus']) if node['kind']=='menu' and
               not any(child['kind']!='separator' for child in node['children'])]
        self.assertCountEqual([node['id'] for node in empty], [
            'maya.common.edit.delete_by_type.sounds',
            'maya.common.select.quick_select_sets',
            'maya.menubar.fx.effects.apply_effect',
            'maya.menubar.fx.effects.collide_with_effect',
            'maya.menubar.rendering.lighting_shading.assign_existing_material',
            'maya.menubar.rendering.toon.set_camera_background_color',
        ])
        for node in empty:
            with self.subTest(menu=node['id']):
                layout=Layout()
                self.ui._draw_item(layout,self.context,node)
                self.assertFalse(any(row[0]=='menu' for row in layout.log))
                row=next(row for row in layout.log if row[0]=='operator')
                self.assertEqual((row[2]['text'],row[2]['icon']), (node['label'],node['icon']))
                self.assertFalse(row[4])
                self.assertTrue(row[3].reason)
        # Quick Select Sets becomes a live submenu only in supported Maya modes.
        quick = next(node for node in empty if node['id'] == self.ui._QUICK_SELECT)
        self.context.window_manager.keyconfigs.active.name = 'AxisMeld_Maya_2026'
        self.context.mode = 'OBJECT'
        layout = Layout()
        with patch.dict(self.ui._MENU_NAMES, {quick['id']: 'AXISMELD_MT_test_quick'}):
            self.ui._draw_item(layout, self.context, quick)
        self.assertEqual([row[1] for row in layout.log if row[0] == 'menu'], ['AXISMELD_MT_test_quick'])
        self.assertFalse(any(row[0] == 'operator' for row in layout.log))
        self.assertEqual(catalog,before)
    def test_hair_curves_header_keeps_actual_native_plugin_host(self):
        for mode, host in [('EDIT_CURVES', 'VIEW3D_MT_edit_curves'), ('EDIT_CURVE', 'VIEW3D_MT_edit_curve')]:
            self.context.mode = mode
            layout = Layout()
            with patch.object(self.ui, 'modeling_workspace', return_value=True), \
                 patch.object(self.ui, '_CATALOG', {'modeling_roots': ('modeling.curves',)}), \
                 patch.object(self.ui, '_NODES', {'modeling.curves': {'label': 'Curves'}}), \
                 patch.object(self.ui, '_MENU_NAMES', {'modeling.curves': 'AXISMELD_MT_test_curves'}):
                self.ui.draw_modeling_menus(layout, self.context)
            self.assertEqual(layout.log[0][1], host)
    def test_component_submenus_keep_native_plugin_hosts_in_modeling(self):
        for label, host in [('Vertex', 'VIEW3D_MT_edit_mesh_vertices'),
                            ('Edge', 'VIEW3D_MT_edit_mesh_edges'),
                            ('Face', 'VIEW3D_MT_edit_mesh_faces')]:
            identifier = 'viewport.modeling.' + label.lower()
            node = {'id': identifier, 'kind': 'menu', 'label': label,
                    'children': [{'id': identifier + '.entry', 'kind': 'disabled', 'label': 'Entry'}]}
            with patch.object(self.ui, '_MENU_NAMES', {identifier: 'AXISMELD_MT_test_component'}):
                for active, expected in [(True, host), (False, 'AXISMELD_MT_test_component')]:
                    with patch.object(self.ui, 'modeling_workspace', return_value=active):
                        layout = Layout()
                        self.ui._draw_item(layout, self.context, node)
                    menu = next(row for row in layout.log if row[0] == 'menu')
                    self.assertEqual(menu[1], expected)
                    self.assertEqual(menu[2]['text'], label)
    def test_dispatch_never_recaptures_or_adds_undo(self):
        op=self.ui.WM_OT_axismeld_menubar_execute(); op.kind='command'; op.key='new'; op.token='old'
        self.assertEqual(op.execute(self.context),(self.context,'command','new','old'))
        self.assertNotIn('UNDO',op.bl_options)
    def test_complete_columns_no_pagination(self):
        rows=[{'id':str(i),'label':str(i),'kind':'disabled'} for i in range(70)]
        columns=self.ui.menu_columns(rows,self.context)
        self.assertGreater(len(columns),1)
        self.assertEqual([r['id'] for c in columns for r in c],[str(i) for i in range(70)])
    def test_child_modal_belongs_to_child_and_native_errors_cancel(self):
        op=self.ui.WM_OT_axismeld_menubar_execute(); op.kind='command'; op.key='new'; op.token='old'
        reports=[]; op.report=lambda level, message: reports.append((level,message))
        with patch.object(self.ui.menubar_runtime,'run',return_value={'RUNNING_MODAL'}):
            self.assertEqual(op.execute(self.context),{'FINISHED'})
        for error in (RuntimeError('poll failed'),ValueError('source expired')):
            with patch.object(self.ui.menubar_runtime,'run',side_effect=error):
                self.assertEqual(op.execute(self.context),{'CANCELLED'})
        self.assertEqual(len(reports),2)
    def test_unadapted_indicator_is_gray_and_never_uses_capture_checked(self):
        for indicator, icon in [('checkbox','CHECKBOX_DEHLT'),('radio','RADIOBUT_OFF')]:
            layout=Layout()
            self.ui._draw_item(layout,self.context,{'id':'missing','kind':'disabled','label':'Missing','indicator':indicator,'checked':True})
            state=next(r for r in layout.log if r[0]=='label')
            self.assertEqual(state[1]['icon'],icon); self.assertFalse(state[2])
        layout=Layout()
        with patch.object(self.ui.menubar_runtime,'state',return_value=('radio',True)):
            self.ui._draw_item(layout,self.context,{'id':'plain','kind':'command','label':'Plain','command':'new','origin':'maya','indicator':''})
        self.assertFalse(any(r[0]=='label' for r in layout.log))
    def test_half_height_titles_fit_two_groups_in_three_rows(self):
        layout = sys.modules['bl_ui.space_axismeld_layout']
        rows = [dict(kind='separator', label='Draw'), dict(kind='action', label='Line'),
                dict(kind='separator', label='Shape'), dict(kind='action', label='Arc')]
        for maya in (True, False):
            with patch.object(layout, 'is_maya', return_value=maya):
                columns = self.ui.menu_columns(rows, self.context)
                self.assertEqual(columns, [rows] if maya else [rows[:2], rows[2:]])

    def test_group_heading_keeps_next_item_in_same_column(self):
        nodes=[{'id':str(i),'kind':'disabled','label':str(i)} for i in range(2)]
        nodes += [{'id':'title','kind':'separator','label':'Group'}, {'id':'gap','kind':'separator','label':''}, {'id':'child','kind':'disabled','label':'Child'}]
        columns=self.ui.menu_columns(nodes,self.context)
        containing=next(column for column in columns if any(n['id']=='title' for n in column))
        self.assertIn('child',[n['id'] for n in containing])
        self.assertEqual([n['id'] for col in columns for n in col],[n['id'] for n in nodes])
    def test_viewport_menu_switch_preserves_native_hosts_and_route_back(self):
        ui, context = self.ui, self.context
        wm = context.window_manager
        wm.keyconfigs.active.name = 'AxisMeld_Maya_2026'
        context.area = types.SimpleNamespace(type='VIEW_3D')
        for name, roots in (('Modeling', ui._REPLACED_HEADER_MENUS),
                            ('建模.001', ui._REPLACED_HEADER_MENUS),
                            ('Rigging', ui._RIGGING_HEADER_MENUS)):
            context.workspace = types.SimpleNamespace(name=name)
            for style in ('MAYA', 'BLENDER', 'MAYA'):
                wm.axismeld_viewport_menus = style
                layout = Layout()
                ui.draw_viewport_menu_choice(layout, context)
                expected = [('enum', wm, 'axismeld_viewport_menus')]
                if style == 'MAYA':
                    expected.append(('menu', 'AXISMELD_MT_view_pies',
                                     {'text': 'Blender Pie Menus', 'translate': False}, True))
                self.assertEqual(layout.log, expected)
                active = ui.viewport_menu_layout(layout, context)
                for menu in sorted(roots):
                    active.menu(menu)
                visible = [row[1] for row in layout.log if row[0] == 'menu']
                self.assertEqual(visible, sorted(roots) if style == 'BLENDER' else ['AXISMELD_MT_view_pies'])
                if style == 'BLENDER':
                    self.assertIs(active, layout)
                    self.assertFalse(ui.draw_native_modeling_menu(layout, context, 'modeling.mesh'))
                    self.assertFalse(ui.rigging_workspace(context))
                self.assertEqual(wm.keyconfigs.active.name, 'AxisMeld_Maya_2026')

    def test_viewport_menu_choice_is_limited_to_customized_3d_views(self):
        wm = self.context.window_manager
        for name, area, key in (('Layout', 'VIEW_3D', 'AxisMeld_Maya_2026'),
                                ('Modeling', 'VIEW_3D', 'Blender'),
                                ('Modeling', 'IMAGE_EDITOR', 'AxisMeld_Maya_2026'),
                                ('Rigging', 'PROPERTIES', 'Blender')):
            self.context.workspace = types.SimpleNamespace(name=name)
            self.context.area = types.SimpleNamespace(type=area)
            wm.keyconfigs.active.name = key
            layout = Layout()
            self.ui.draw_viewport_menu_choice(layout, self.context)
            pies = [('menu', 'AXISMELD_MT_view_pies', {'text': 'Blender Pie Menus', 'translate': False}, True)]
            self.assertEqual(layout.log, pies if key == 'AxisMeld_Maya_2026' else [])
            self.assertIs(self.ui.viewport_menu_layout(layout, self.context), layout)

    def test_viewport_menu_choice_is_temporary_and_unregisters(self):
        self.ui.register_props()
        wm = self.ui.bpy.types.WindowManager
        self.assertEqual(self.ui.bpy.app.handlers.load_pre, [
            self.ui.surface_ink.clear, self.ui.popup_choices.clear_searches, self.ui.menu_repeat.clear,
            self.ui.palette.clear, self.ui.clear_ignored_frames])
        prop = wm.axismeld_viewport_menus
        self.assertEqual([item[0] for item in prop['items']],
                         ['MAYA', 'BLENDER', 'MODELING', 'RIGGING', 'ANIMATION', 'FX', 'RENDERING'])
        self.assertEqual(prop['default'], 'MAYA')
        self.assertIn('SKIP_SAVE', prop['options'])
        self.ui.unregister_props()
        self.assertFalse(hasattr(wm, 'axismeld_viewport_menus'))
        self.assertEqual(self.ui.bpy.app.handlers.load_pre, [])

    def test_explicit_sets_draw_domain_roots_in_catalog_order(self):
        ui, ctx = self.ui, self.context
        ctx.area = types.SimpleNamespace(type='VIEW_3D')
        ctx.workspace = types.SimpleNamespace(name='Layout')
        wm = ctx.window_manager
        wm.keyconfigs.active.name = 'AxisMeld_Maya_2026'
        from axismeld.workspace_menu_catalog import build_workspace_menubar
        catalog = build_workspace_menubar()
        roots = {node['id']: node for node in catalog['menus']}
        names = {identifier: 'host.' + identifier for identifier in roots}
        with patch.multiple(ui, _CATALOG=catalog, _NODES=roots, _MENU_NAMES=names):
            for key in ('MODELING', 'RIGGING', 'ANIMATION', 'FX', 'RENDERING'):
                wm.axismeld_viewport_menus = key
                layout = Layout()
                ui.draw_modeling_menus(layout, ctx)
                ui.draw_rigging_menus(layout, ctx)
                ui.draw_selected_menu_set(layout, ctx)
                titles = [row[2]['text'] for row in layout.log if row[0] == 'menu']
                expected = [roots[name]['label'] for name in catalog['sets'][key]
                            if not name.startswith('common.') and
                            name not in {'menubar.cache', 'menubar.flow', 'menubar.arnold', 'menubar.help'}]
                self.assertEqual(titles, expected)
                self.assertTrue(titles)
                self.assertEqual(len(titles), len(set(titles)))
                self.assertEqual(ctx.workspace.name, 'Layout')
                hosts = ui.viewport_menu_layout(layout, ctx)
                self.assertEqual(hosts is layout, key not in {'MODELING', 'RIGGING'})
            wm.axismeld_viewport_menus = 'BLENDER'
            ui.draw_viewport_menu_choice(layout, ctx)
            self.assertEqual(layout.log[-1][0], 'enum')
            wm.axismeld_viewport_menus = 'MAYA'
            self.assertIsNone(ui._active_role(ctx))

    def test_menu_set_operator_is_confined_to_maya_view_windows(self):
        ctx = self.context
        op = self.ui.WM_OT_axismeld_menu_set()
        ctx.area = types.SimpleNamespace(type='VIEW_3D')
        ctx.region = types.SimpleNamespace(type='WINDOW')
        self.assertFalse(op.poll(ctx))
        ctx.window_manager.keyconfigs.active.name = 'AxisMeld_Maya_2026'
        self.assertTrue(op.poll(ctx))
        op.command = 'view.menu_set_fx'
        self.assertEqual(op.execute(ctx), {'FINISHED'})
        self.assertEqual(ctx.window_manager.axismeld_viewport_menus, 'FX')
        op.command = 'view.menu_set_invalid'
        self.assertEqual(op.execute(ctx), {'CANCELLED'})
        self.assertEqual(ctx.window_manager.axismeld_viewport_menus, 'FX')
        ctx.region.type = 'UI'
        self.assertFalse(op.poll(ctx))
        ctx.region.type = 'WINDOW'
        ctx.area.type = 'IMAGE_EDITOR'
        self.assertFalse(op.poll(ctx))

    def test_enum_session_only_and_five_modes(self):
        self.ui.register_props()
        prop=self.ui.bpy.types.WindowManager.axismeld_menubar_set
        self.assertEqual(len(prop['items']),5); self.assertIn('SKIP_SAVE',prop['options'])
        self.ui.unregister_props(); self.assertFalse(hasattr(self.ui.bpy.types.WindowManager,'axismeld_menubar_set'))
    def test_column_uses_measured_glyph_width_and_option_cell(self):
        layout=Layout()
        self.ui._NODES['common.file']['children']=[n for n in self.ui._NODES['common.file']['children'] if n['kind']=='disabled']
        with patch.object(self.ui.blf,'dimensions',return_value=(800,20)):
            self.ui.draw_menu(layout,self.context,'common.file')
        column=next(r[1] for r in layout.log if r[0]=='column')
        self.assertGreaterEqual(column.ui_units_x*20,800/2+48+24)
    def test_native_shortcut_width_is_not_overridden_by_caption_measure(self):
        layout=Layout();self.ui.draw_menu(layout,self.context,'common.file')
        column=next(r[1] for r in layout.log if r[0]=='column')
        self.assertFalse(hasattr(column,'ui_units_x'))
    def test_semantic_shortcut_width_uses_native_estimate(self):
        layout=Layout()
        self.ui._NODES['common.file']['children']=[n for n in self.ui._NODES['common.file']['children'] if n['kind']!='native']
        self.ui.draw_menu(layout,self.context,'common.file')
        column=next(r[1] for r in layout.log if r[0]=='column')
        self.assertFalse(hasattr(column,'ui_units_x'))
    def test_modeling_host_keeps_native_modes_and_avoids_duplicate_roots(self):
        self.context.window_manager.keyconfigs.active.name='AxisMeld_Maya_2026'
        self.context.workspace=types.SimpleNamespace(name='Modeling')
        self.context.area=types.SimpleNamespace(type='VIEW_3D')
        layout=Layout(); hosted=self.ui.viewport_menu_layout(layout,self.context)
        for identifier in ('VIEW3D_MT_view','VIEW3D_MT_edit_mesh','VIEW3D_MT_edit_mesh_vertices','VIEW3D_MT_uv_map','VIEW3D_MT_sculpt'):
            hosted.menu(identifier)
        self.assertEqual([r[1] for r in layout.log],['VIEW3D_MT_view','VIEW3D_MT_sculpt'])
        self.context.workspace.name='Layout'
        self.assertIs(self.ui.viewport_menu_layout(layout,self.context),layout)
    def test_global_supplement_and_other_menu_sets_stay_opt_in(self):
        layout=Layout()
        self.ui.draw_supplement(layout,self.context,'common.file')
        self.ui.draw_menu_sets_entry(layout,self.context)
        self.assertEqual(layout.log,[])
        self.context.window_manager.keyconfigs.active.name='AxisMeld_Maya_2026'
        self.ui.draw_supplement(layout,self.context,'common.file')
        self.ui.draw_menu_sets_entry(layout,self.context)
        menus=[r for r in layout.log if r[0]=='menu']
        self.assertEqual(menus[0][1],self.ui._MENU_NAMES['common.file'])
        self.assertEqual(menus[1][2]['text'],'Maya Menu Sets')
    def test_native_menu_ids_host_new_groups_only_in_modeling(self):
        self.assertNotIn('Blender Tools', UI.read_text())
        self.context.window_manager.keyconfigs.active.name='AxisMeld_Maya_2026'
        self.context.workspace=types.SimpleNamespace(name='Modeling')
        self.context.area=types.SimpleNamespace(type='VIEW_3D')
        with patch.object(self.ui,'draw_menu') as draw:
            self.assertTrue(self.ui.draw_native_modeling_menu(Layout(),self.context,'viewport.modeling.vertex'))
            self.assertEqual(draw.call_args.args[2],'viewport.modeling.vertex')
            self.context.workspace.name='Layout'
            self.assertFalse(self.ui.draw_native_modeling_menu(Layout(),self.context,'viewport.modeling.vertex'))
            self.assertEqual(draw.call_count,1)
    def test_native_groups_keep_runtime_drawing_and_actual_height_budget(self):
        node={'id':'native.vertex.shape','kind':'native_group','label':'Shape Keys','group_key':'vertex.shape','row_count_hint':6}
        renderer=types.ModuleType('bl_ui.space_axismeld_native_modeling')
        drawn=[]
        renderer.draw_group=lambda *args,**kw:drawn.append((args,kw))
        with patch.dict(sys.modules,{'bl_ui':types.SimpleNamespace(space_axismeld_native_modeling=renderer)}):
            layout=Layout(); self.ui._draw_item(layout,self.context,node)
        self.assertEqual(drawn[0][0][1:],(self.context,'vertex.shape'))
        self.context.window.height=390
        self.context.preferences.system.ui_scale=1
        nodes=[dict(node,id='first'),dict(node,id='second'),dict(node,id='third')]
        columns=self.ui.menu_columns(nodes,self.context)
        self.assertEqual([len(c) for c in columns],[2,1])

if __name__=='__main__': unittest.main()
