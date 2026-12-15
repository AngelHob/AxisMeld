# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross-boundary contracts: new application menus cannot widen the old hotbox."""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get('children', ()))
        if isinstance(node.get('options'), dict):
            yield from walk((node['options'],))


class MenubarIsolationTests(unittest.TestCase):
    def _restore_legacy_isolate_rows(self, tree):
        # Show > Isolate Select now owns both Local View actions. Rebuild their
        # former locations on the comparison copy to retain the complete golden.
        nodes = {node['id']: node for node in walk(tree)}
        group = 'maya.pane.show.isolate_select'
        children = nodes[group]['children']
        view, remove = children[0], children[5]
        for row, command in ((view, 'display.isolate'), (remove, 'display.isolate_remove')):
            self.assertEqual((row['id'], row['kind'], row['enabled'], row['command']),
                             ('m3.' + command, 'command', True, command))
        self.assertEqual((view['indicator'], view['checked']), ('checkbox', False))
        self.assertEqual(remove['reason'], 'Uses Blender operation semantics')
        old_view = dict(view, label='Toggle Local View')
        del old_view['indicator'], old_view['checked']
        old_remove = dict(remove, label='Remove from Local View',
                          reason='Uses Blender native selection, geometry and parameter semantics.')
        nodes['internal.blender.display']['children'].append({
            'id': 'internal.blender.display.section.cae567d51593732b',
            'kind': 'menu', 'label': 'Viewport', 'command': '', 'enabled': True,
            'reason': '', 'children': [old_view, old_remove], 'presentation': 'list',
        })
        for row, suffix in ((view, 'view_selected'), (remove, 'remove_selected_objects')):
            row.update(id=group + '.' + suffix, kind='disabled', enabled=False,
                       command='', reason='Maya command adapter not implemented')

    def test_new_catalog_keeps_the_verified_hotbox_tree_and_command_boundary(self):
        from axismeld.commands import COMMANDS
        from axismeld.hotbox_catalog import default_catalog
        from axismeld.menubar_catalog import build_menubar
        # Verified against 80a58c2c7cf (previous normalized tree 4775a154).
        # 53b234ec790 changes only the Q ring and its constraint list. The next
        # revision changes only 186 disabled tool explanations. Keep these
        # explanations in the fingerprint along with the original Maya fixes.
        expected_tree = '00389bea6f0ea86f80c296525123e4f41ab7a5f4b8c8f543116acc04afbf1c75'
        expected_commands = '40dc0b53a83508d66d7c31f628e5dd53a47982e7273bfec241c93f2ad3a08b72'
        # Independently approved context menus extend the hotbox itself, not the
        # application menu. Preserve the old complete-tree fingerprint as well
        # as checking that application-menu construction mutates neither tree.
        added_roots = {'context.convert', 'context.convert_menu', 'context.history'}
        added_commands = {'context.conversion_hotbox', 'context.tool_hotbox',
                          'file.open', 'file.save_as', 'view.tool_settings'}
        tool_settings = {f'tools.{tool}_menu.options' for tool in ('move', 'rotate', 'scale')}
        file_leaves = {'maya.common.file.open_scene': 'file.open',
                       'maya.common.file.save_scene_as': 'file.save_as'}
        conversion_leaves = {'m3.selection.convert_' + domain for domain in ('vert', 'edge', 'face')}
        def legacy_nodes(nodes):
            result = []
            for node in nodes:
                if node['id'] in added_roots:
                    continue
                node = dict(node, children=legacy_nodes(node['children']))
                if node['id'] == 'maya.pane.show.isolate_select.bookmarks':
                    # Capture now contains two real scene sets. Only the prior
                    # diagnostic changed, never the command or dynamic children.
                    self.assertEqual(node['reason'], 'Maya isolate bookmarks use scene sets shared by all panels. '
                                     'Blender has no matching bookmark source.')
                    node['reason'] = ('Dynamic Maya bookmark enumeration failed in the audited capture; '
                                      'fixed actions retained')
                if node['id'] in tool_settings:
                    # Pin the original tree while authorizing only these three bodies.
                    self.assertEqual((node['kind'], node['enabled'], node['command'], node['reason']),
                                     ('command', True, 'view.tool_settings', ''))
                    node.update(kind='disabled', enabled=False, command='',
                                reason='M1-P08: This menu cannot open tool settings yet')
                if node['id'] in file_leaves:
                    self.assertEqual(node['kind'], 'command')
                    self.assertTrue(node['enabled'])
                    self.assertEqual(node['command'], file_leaves[node['id']])
                    # Normalize exactly the two approved bodies; Options, label,
                    # identity, placement and every other old node stay pinned.
                    node.update(kind='disabled', enabled=False, command='',
                                reason='Maya command adapter not implemented')
                if node['id'] in conversion_leaves:
                    # The approved conversion behavior corrected only this
                    # explanation on these three existing native rows. Keep
                    # every other field and the original whole-tree golden.
                    self.assertEqual(node['reason'],
                                     "Higher domains select incident components; lower domains retain "
                                     "the source components' vertices or edges.")
                    node['reason'] = ('Uses Blender selection expansion when changing domain; '
                                      'contained/perimeter rules differ.')
                result.append(node)
            return result
        before = default_catalog()
        # These keys switch UI state through dedicated operators. Keep the original
        # command fingerprint and ensure none leaked into the hotbox dispatch list.
        sets = {'view.menu_set_' + name for name in ('modeling', 'rigging', 'animation', 'fx', 'rendering')}
        from axismeld.hotbox_runtime import SUPPORTED_COMMANDS
        sets.update(('view.swap_attribute_channel', 'view.maximize_panel', 'view.focus_panel'))
        self.assertTrue(sets.isdisjoint(SUPPORTED_COMMANDS))
        self.assertTrue(sets.isdisjoint(node.get('command') for node in walk(before)))
        added_commands.update(sets)
        command_ids = set(COMMANDS)
        self.assertTrue(added_commands <= command_ids)
        for _ in range(2):
            build_menubar()
            self.assertEqual(default_catalog(), before)
            self.assertEqual(set(COMMANDS), command_ids)
            normalized = legacy_nodes(default_catalog())
            self._restore_legacy_isolate_rows(normalized)
            serialized = json.dumps(normalized, sort_keys=True, separators=(',', ':')).encode()
            self.assertEqual(hashlib.sha256(serialized).hexdigest(), expected_tree)
            self.assertEqual(hashlib.sha256('\n'.join(sorted(command_ids - added_commands)).encode()).hexdigest(),
                             expected_commands)

    def test_isolate_select_keeps_one_native_dispatch_per_action(self):
        from axismeld.commands import COMMANDS
        from axismeld.hotbox_catalog import default_catalog
        from axismeld.hotbox_runtime import SUPPORTED_COMMANDS
        from axismeld.modeling_common import SPECS
        rows = list(walk(default_catalog()))
        specs = {spec.id: spec for spec in SPECS}
        for key, label in (('display.isolate', 'View Selected'),
                           ('display.isolate_remove', 'Remove Selected Objects')):
            self.assertIn(key, SUPPORTED_COMMANDS)
            self.assertEqual([node['label'] for node in rows if node.get('command') == key], [label])
            self.assertEqual(len(specs[key].calls), 1)
        shortcut = COMMANDS['display.isolate']
        self.assertEqual((shortcut.key, shortcut.ctrl, shortcut.alt, shortcut.shift, shortcut.oskey),
                         ('ONE', True, False, False, False))
        view = specs['display.isolate'].calls[0]
        self.assertEqual((view.operator, view.invoke, view.undo), ('view3d.localview', True, False))
        self.assertEqual(dict(view.kwargs), {'frame_selected': False, 'allow_empty': True})
        self.assertEqual(view.modes, ('OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'))
        remove = specs['display.isolate_remove']
        self.assertEqual(remove.requires, 'selection')
        self.assertEqual((remove.calls[0].operator, remove.calls[0].modes, remove.calls[0].undo),
                         ('view3d.localview_remove_from', ('OBJECT',), False))

    def test_authorized_maya_corrections_keep_native_actions_in_extensions(self):
        from axismeld.hotbox_catalog import default_catalog
        nodes = {node['id']: node for node in walk(default_catalog())}
        extension = nodes['internal.blender']
        extension_nodes = {node['id']: node for node in walk((extension,))}
        for maya_id, native_id, label in (
                ('maya.common.modify.snap_align_objects.point_to_point',
                 'snap.selected_to_active', 'Selection to Active'),
                ('maya.common.edit.duplicate_special', 'edit.duplicate_linked', 'Duplicate Linked')):
            row = nodes[maya_id]
            self.assertEqual(row['kind'], 'disabled')
            self.assertFalse(row['enabled'])
            self.assertEqual(row['command'], '')
            self.assertEqual([child['id'] for child in row['children']], [maya_id + '.options'])
            option = row['children'][0]
            self.assertEqual(option['kind'], 'disabled')
            self.assertFalse(option['enabled'])
            self.assertEqual(option['command'], '')
            native = extension_nodes['m3.' + native_id]
            self.assertEqual(native['kind'], 'command')
            self.assertEqual(native['command'], native_id)
            self.assertEqual(native['label'], label)

    def test_native_application_actions_cannot_be_smuggled_into_hotbox_json(self):
        from axismeld.menubar_catalog import build_menubar
        from axismeld.hotbox_runtime import make_snapshot, validate_snapshot
        build_menubar()
        for command in ('file.save', 'file.import', 'wm.open_mainfile', 'wm.quit_blender'):
            snapshot = make_snapshot(generation=1)
            leaf = next(node for node in walk(snapshot['menus']) if node['kind'] == 'command')
            leaf['command'] = command
            with self.subTest(command=command), self.assertRaises(ValueError):
                validate_snapshot(snapshot)

    def test_assembled_native_dynamic_entries_retain_original_menu_dispatch(self):
        from axismeld.menubar_catalog import build_menubar
        from axismeld.menubar_native import draw_native
        keys = {node.get('native_key') for node in walk(build_menubar()['menus'])}
        expected = {
            'file.import': 'TOPBAR_MT_file_import',
            'file.export': 'TOPBAR_MT_file_export',
            'file.recent': 'TOPBAR_MT_file_open_recent',
            'edit.undo_history': 'TOPBAR_MT_undo_history',
        }
        class NativeRegistryProbe:
            def __init__(self):
                self.calls = []
                self.append_events = []
            def row(self, *, align=False):
                return self
            def menu(self, identifier, **kwargs):
                self.calls.append(identifier)
                # Represents a live registration appended to an existing class.
                # The new assembly must dispatch that class, not copy its rows.
                if identifier in expected.values():
                    self.append_events.append(identifier)
        context = SimpleNamespace()
        for key, identifier in expected.items():
            with self.subTest(key=key):
                self.assertIn(key, keys)
                layout = NativeRegistryProbe()
                draw_native(layout, context, key, text='Native provider', icon='NONE')
                self.assertEqual(layout.calls, [identifier])
                self.assertEqual(layout.append_events, [identifier])

    def test_blender_additions_live_under_actual_editor_and_display_purposes(self):
        from axismeld.menubar_catalog import build_menubar
        paths = {}
        def collect(nodes, parent=()):
            for node in nodes:
                path = parent + (node['label'],)
                for field in ('command', 'native_key', 'action_key'):
                    if node.get(field):
                        paths.setdefault(node[field], []).append(path)
                collect(node.get('children', ()), path)
        collect(build_menubar()['menus'])
        # These are user-facing purposes, not registry section names or hashes.
        expected = {
            'editor.geometry_nodes': ('Windows', 'Modeling Editors'),
            'editor.shader': ('Windows', 'Rendering Editors'),
            'editor.compositor': ('Windows', 'Rendering Editors'),
            'editor.nla': ('Windows', 'Animation Editors'),
            'windows.workspace_next': ('Windows', 'Workspaces'),
            'windows.defaults': ('Windows', 'Settings/Preferences'),
            'display.type_meta': ('Display', 'Viewport Settings', 'Object Types'),
            'display.xray': ('Display', 'Viewport Settings', 'Shading'),
        }
        for capability, prefix in expected.items():
            with self.subTest(capability=capability):
                self.assertTrue(any(path[:len(prefix)] == prefix for path in paths[capability]))

    def test_plugin_trees_and_unadapted_dynamic_directories_are_retained(self):
        from axismeld.menubar_catalog import build_menubar
        from axismeld.menubar_reference import REFERENCE_MENUS, PLUGIN_DEPENDENCIES
        actual = {node['id']: node for node in walk(build_menubar()['menus'])}
        reference = {node['id']: node for node in walk(REFERENCE_MENUS)}
        for identifier in PLUGIN_DEPENDENCIES:
            with self.subTest(plugin_node=identifier):
                self.assertIn(identifier, actual)
                expected_descendants = {node['id'] for node in walk((reference[identifier],))}
                self.assertTrue(expected_descendants <= {node['id'] for node in walk((actual[identifier],))})
        for path in (('File', 'Recent Projects'), ('Select', 'Quick Select Sets'),
                     ('Lighting/Shading', 'Assign Existing Material')):
            node = next(node for node in actual.values() if tuple(node.get('path', ())) == path)
            self.assertEqual(node['kind'], 'menu', path)
            self.assertTrue(node.get('dynamic'), path)
            self.assertFalse(node.get('native_key'), path)
            self.assertFalse(node.get('command'), path)

    def test_core_topbar_source_retains_original_classes_for_external_callers(self):
        import ast
        tree = ast.parse((ROOT / 'scripts/startup/bl_ui/space_topbar.py').read_text(encoding='utf-8'))
        classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
        self.assertTrue({'TOPBAR_MT_file','TOPBAR_MT_edit','TOPBAR_MT_render','TOPBAR_MT_window',
                         'TOPBAR_MT_help','TOPBAR_MT_file_import','TOPBAR_MT_file_export'} <= classes)


if __name__ == '__main__':
    unittest.main(verbosity=2)
