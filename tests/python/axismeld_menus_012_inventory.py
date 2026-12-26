# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#40. Resolve factory command sources to the installed top bar without dispatching commands."""
import csv
import os
from pathlib import Path
from types import SimpleNamespace

import bpy
from axismeld import (application_menu as menu, application_shortcuts, cad_catalog, commands,
                       context_face_mapping, hotbox_catalog, hotbox_uv, viewport_actions as view)
from axismeld.uv_editor import viewport
from bl_ui import (space_axismeld_application as app, space_axismeld_layout as layout,
                   space_axismeld_menubar as bar, space_axismeld_shelf as shelf)
from bl_ui.space_toolsystem_toolbar import VIEW3D_PT_tools_active as toolbar

assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
out = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
paths = {}
rows = {}
sets = bar._APPLICATION_SETS
assert set(sets) == {'MODELING', 'RIGGING', 'ANIMATION', 'FX', 'RENDERING'}


def walk(node, path):
    current = (*path, node.get('label') or node['id'])
    rows[node['id']] = ' / '.join(current)
    if node['kind'] != 'disabled':
        for name in ('command', 'action_key', 'native_key', 'topic'):
            if key := node.get(name):
                paths.setdefault(key, rows[node['id']])
    for child in node.get('children', ()):
        walk(child, current)
    if node.get('options'):
        walk(node['options'], current)


for role, group in sets.items():
    assert tuple(group[:7]) == menu.SHARED and group[-1] == menu.HELP
    for key in group:
        walk(bar._NODES[key], ('Shared' if key in menu.SHARED or key == menu.HELP else role,))

aliases = {
    'file.create_reference': 'file.link', 'transform.toggle_pivot': 'selection.mask_shared_pivot',
    'time.play_pause': 'animation.play', 'object.modeling_mirror': 'mesh.mirror_geometry',
    'object.modeling_quadrangulate': 'mesh.quadrangulate', 'object.modeling_reduce': 'mesh.reduce_modifier',
    'object.modeling_remesh': 'mesh.remesh_modifier', 'object.modeling_smooth': 'mesh.subdivision_modifier',
    'object.modeling_triangulate': 'mesh.triangulate', 'context.color_editor': 'color.attribute_editor',
    'context.color_sets': 'color.attribute_active', 'context.object.bounds': 'display.bounds',
    'context.paint_color_attribute': 'modify.paint_color_attribute', 'preferences.preferences': 'windows.preferences',
    'window.home': 'help.splash', 'window.output_window': 'windows.console', 'window.render_view': 'render.view_render',
    'panel.panel_editor': 'preferences.panel_editor', 'panel.create_stereo_camera': 'create.stereo_camera',
    'panel.camera_sequencer': 'editor.sequencer', 'panel.content_browser': 'editor.assets',
    'panel.create_node': 'editor.geometry_groups', 'panel.dope_sheet': 'editor.dopesheet',
    'panel.graph_editor': 'editor.graph', 'panel.hypershade': 'editor.shader', 'panel.node_editor': 'editor.nodes',
    'panel.outliner': 'editor.outliner', 'panel.render_view': 'render.view_render', 'panel.script_editor': 'editor.text',
    'panel.shape_editor': 'editor.shape', 'panel.time_editor': 'editor.nla', 'panel.trax_editor': 'editor.trax',
    'panel.uv_editor': 'editor.uv', **view.PANEL_OBJECT_DIALOGS,
    **{'time.' + k: 'animation.' + k for k in ('next_frame', 'prev_frame', 'next_key', 'prev_key', 'start')},
    **{'tool.object_mesh_' + k: 'tool.mesh_' + k for k in ('append', 'poly_build', 'knife')},
}
for suffix in ('mirror', 'quadrangulate', 'reduce', 'smooth'):
    key = 'object.modeling_' + suffix
    aliases[key + '_options'] = aliases[key] + '.options'
assert 'animation.stop' in paths
uv_rows = {cmd: row for row, cmd in hotbox_uv.ROWS.items()}
uv_rows.update({'context.uv_set_editor': 'maya.modeling.uv.uv_set_editor',
                'context.convert.uv.perimeter': 'maya.common.select.convert_selection.to_uv_perimeter',
                'context.convert_menu.uv_shell': 'maya.common.select.convert_selection.to_uv_shell'})


def resolve(key):
    if key in paths:
        return 'direct', paths[key]
    if key in aliases:
        return 'equivalent entry', paths[aliases[key]]
    if key in commands.MENU_SET_COMMANDS:
        return 'selector', commands.MENU_SET_COMMANDS[key]
    base = key.removesuffix('.options')
    if base in cad_catalog.REPLACEMENTS:
        return 'CAD replacement, no legacy execution', paths[cad_catalog.REPLACEMENTS[base]]
    if base in cad_catalog.RETIRED:
        return 'retired', 'Not dispatched by CAD projection'
    if 'viewport.' + key in application_shortcuts.ENTRIES:
        return 'bound UV', paths['viewport.' + key]
    if key in context_face_mapping.COMMANDS:
        suffix = key.split('.')[2]
        if suffix == 'texture_border':
            return 'UV display', rows['maya.common.display.polygons.texture_border_edges']
        if suffix in context_face_mapping.AXES:
            return 'UV axis', paths[suffix]
        row = 'maya.modeling.uv.' + context_face_mapping._ACTIONS[suffix]
        if key.endswith('.options'):
            row += '.options'
        return 'UV mapping', rows[row]
    if key in uv_rows:
        row = uv_rows[key]
        return 'UV adapter', rows[row]
    for gesture, group, _, lines in application_shortcuts.PANE_GUIDE:
        for keys, label, _ in lines:
            if key in keys:
                return ('source gesture only', rows['application.pane_guide'] +
                        f' / {gesture} / {group} / {label}')
    raise AssertionError(('Unreviewed command', key))


def hotbox(node):
    if node.get('command') and node.get('kind') == 'command':
        yield node['command']
    for child in node.get('children', ()):
        yield from hotbox(child)


report = []
for origin, entries in (('registry', commands.COMMANDS),
                        ('hotbox', {k for n in hotbox_catalog.default_catalog() for k in hotbox(n)})):
    for key in sorted(entries):
        report.append((origin, key, *resolve(key)))
assert sum(r[2] == 'source gesture only' for r in report) == 20
native = app.directory()
for name in bpy.ops._ui_idnames():
    namespace, _, op = name.partition('_OT_')
    key = namespace.lower() + '.' + op
    topic = menu.topic_for(key)
    if topic:
        assert key in native[topic]
        report.append(('public native', key, 'directory', paths[topic] + ' / ' + key))
tools = {key for mode, _ in toolbar.tools_all() if mode for key in app._tools(None, mode)}
editors = {key: rows[owner] for owner in layout._WINDOW_EDITOR_GROUPS
           for key in layout.window_editor_keys(owner)}
editors.update(dict.fromkeys(layout.window_file_keys(), rows['common.windows'] + ' / Files and Projects'))
editor_alias = {'TEXT_EDITOR': 'editor.text', 'PREFERENCES': 'windows.preferences', 'UV': 'editor.uv', 'GeometryNodeTree': 'editor.geometry_nodes', 'GRAPH_EDITOR': 'editor.graph',
                'DOPESHEET_EDITOR': 'editor.dopesheet', 'NLA_EDITOR': 'editor.nla', 'ShaderNodeTree': 'editor.shader',
                'CompositorNodeTree': 'editor.compositor'}
for tab, items in shelf._DEFAULTS.items():
    for key in items:
        if key == '|':
            continue
        if key.startswith('#'):
            path = rows[key[1:]]
        elif key.startswith('@'):
            target = key[1:]
            path = editors[target] if target in editors else paths[editor_alias[target]]
        elif key in cad_catalog.ITEMS:
            path = paths[key]
        elif key in layout._SHELF_EDIT_TOOLS:
            path = paths[layout._SHELF_EDIT_TOOLS[key]]
        elif key in shelf._TOOLS:
            assert 'builtin.' + key in tools, key
            path = rows['application.tools']
        else:
            op = shelf._PRIMITIVES[key][3]
            assert op in native[menu.topic_for(op)], op
            path = paths[menu.topic_for(op)] + ' / ' + op
        report.append(('shelf ' + tab, key, 'factory entry', path))
for key in application_shortcuts.ENTRIES:
    report.append(('bound editor', key, 'fixed parameters', paths[key]))


class Capture:
    def row(self, **kwargs):
        return self

    def operator(self, name, **kwargs):
        assert name == 'uv.axismeld_uv_viewport'
        self.props = SimpleNamespace()
        return self.props


for action in sorted(context_face_mapping.AXES):
    cap = Capture()
    bar._draw_item(cap, bpy.context, bar._NODES['application.uv.' + action])
    assert cap.props.action == action and cap.props.source and not cap.props.options_only
    assert action in viewport._EXTRA


class Guide:
    def __init__(self):
        self.lines = []

    def separator(self):
        pass

    def label(self, *, text, **kwargs):
        self.lines.append(text)


def check_guide():
    # Isolated keyconfig items exercise the actual RNA formatting and lookup.
    config = bpy.context.window_manager.keyconfigs.new('Menu012 guide fixture')
    try:
        def bind(name, command, key):
            km = config.keymaps.new(name=name)
            item = km.keymap_items.new('wm.axismeld_command', key, 'PRESS')
            item.properties.command = command
            return item
        hot = bind('AxisMeld Hotbox', 'hotbox.open', 'F19')
        target = bind('Object Mode', 'context.component_hotbox', 'F18')
        bind('Mesh', 'context.component_hotbox', 'F17')
        view = SimpleNamespace(language='en_US', use_translate_interface=True)
        ctx = SimpleNamespace(window_manager=SimpleNamespace(keyconfigs=SimpleNamespace(user=config)),
                              preferences=SimpleNamespace(view=view))

        def read():
            guide = Guide()
            bar._draw_item(guide, ctx, bar._NODES['application.pane_guide.paths'])
            assert len(guide.lines) == 11 and 'F17' not in str(guide.lines), guide.lines
            return guide.lines

        english = read()
        assert english[0].startswith('F19') and english[-2].startswith('F18'), english
        hot.type = 'F16'
        target.active = False
        view.language = 'zh_HANS'
        chinese = read()
        assert chinese[0].startswith('F16') and '视图' in chinese[0] and '未分配' in chinese[-2], chinese
        assert 'F19' not in str(chinese) and 'F18' not in str(chinese)
    finally:
        bpy.context.window_manager.keyconfigs.remove(config)


check_guide()
with (out / 'menu-reachability-012.csv').open('w', encoding='utf8', newline='') as fp:
    writer = csv.writer(fp, lineterminator='\n')
    writer.writerow(('source', 'key', 'route', 'path_or_reason'))
    writer.writerows(report)
print('MENU012_AUDIT_PASS', len(report), 'registered and contextual rows, 3 axis routes')
