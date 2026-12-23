# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check native animation menu arguments, render destinations and localization."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from axismeld_menubar_native_test import Layout, context
from axismeld_menubar_ui_test import load_ui

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import menubar_actions, menubar_catalog, menubar_native, translations, translations_maya
from axismeld.commands import baseline_bindings
from axismeld.keymap import generate_keymaps


class AnimationRenderMenuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = menubar_catalog.build_menubar()
        cls.nodes = {n['id']: n for n in menubar_catalog._walk(catalog['menus'])}
        cls.rows = {n.get('maya_command'): n for n in cls.nodes.values() if n.get('maya_command')}

    def draw(self, command, *, playing=False, jack=False):
        node = self.rows[command]
        self.assertEqual(node['kind'], 'native', command)
        ctx = context()
        ctx.screen.is_animation_playing = playing
        ctx.scene.sync_mode = 'AUDIO_SYNC'
        ctx.preferences.system = type('Sound', (), {'audio_device': 'JACK' if jack else 'NONE'})()
        layout = Layout()
        menubar_native.draw_native(layout, ctx, node['native_key'], text=node['label'], icon=node['icon'])
        record, = layout.records
        return record

    def test_existing_positions_and_native_parameters(self):
        cases = {
            'SetKey': ('anim.keyframe_insert', {}),
            'SetKeyTranslate': ('anim.keyframe_insert_by_name', {'type': 'Location'}),
            'SetKeyRotate': ('anim.keyframe_insert_by_name', {'type': 'Rotation'}),
            'SetKeyScale': ('anim.keyframe_insert_by_name', {'type': 'Scaling'}),
            'PlaybackForward': ('screen.animation_play', {'reverse': False}),
            'PlaybackBackward': ('screen.animation_play', {'reverse': True}),
            'PlaybackStop': ('screen.animation_pause', {}),
            'NextKey': ('screen.keyframe_jump', {'next': True}),
            'PreviousKey': ('screen.keyframe_jump', {'next': False}),
            'NextFrame': ('screen.frame_offset', {'delta': 1}),
            'PreviousFrame': ('screen.frame_offset', {'delta': -1}),
            'GoToMinFrame': ('screen.frame_jump', {'end': False}),
            'GoToMaxFrame': ('screen.frame_jump', {'end': True}),
        }
        for command, pair in cases.items():
            with self.subTest(command=command):
                _, op, kwargs, props, _, enabled = self.draw(command, playing=command == 'PlaybackStop')
                self.assertEqual((op, vars(props)), pair)
                self.assertTrue(enabled)
                self.assertIn(kwargs['text'], translations.ZH_HANS)
        self.assertEqual(len({self.rows[k]['icon'] for k in cases}), len(cases))
        self.assertEqual(self.rows['SetKey']['options']['kind'], 'disabled')
        self.assertEqual(self.rows['SetKeyAnimated']['kind'], 'disabled')

    def test_object_and_pose_bindings_match_the_same_native_operators(self):
        def load(path):
            spec = importlib.util.spec_from_file_location('keymap_data', path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module

        base = Path(__file__).resolve().parents[2] / 'scripts/presets/keyconfig/keymap_data'
        industry = load(base / 'industry_compatible_data.py')
        with patch.dict(sys.modules, {'bpy.utils': SimpleNamespace(execfile=load)}):
            keymaps = generate_keymaps(industry.generate_keymaps(industry.Params()), baseline_bindings())
        for mode in ('Object Mode', 'Pose'):
            items = next(data['items'] for name, _, data in keymaps if name == mode)
            for key, command in [('S', 'SetKey'), ('W', 'SetKeyTranslate'), ('E', 'SetKeyRotate'), ('R', 'SetKeyScale')]:
                _, operator, _, properties, _, _ = self.draw(command)
                bindings = [(op, dict((args or {}).get('properties', ()))) for op, event, args in items
                            if event == {'type': key, 'value': 'PRESS', 'shift': True}]
                expected = [(operator, vars(properties))]
                # Only Object Mode wraps factory Shift+S; the native fallback stays second.
                if (mode, key) == ('Object Mode', 'S'):
                    expected.insert(0, ('anim.axismeld_key_mark_menu', {}))
                self.assertEqual(bindings, expected, (mode, key))
            self.assertIn(('anim.keyframe_insert_by_name', {'type': 'S', 'value': 'PRESS'},
                           {'properties': [('type', 'LocRotScale')]}), items)

    def test_playback_guards_preserve_current_frame(self):
        for cmd in ('PlaybackForward', 'PlaybackBackward'):
            self.assertFalse(self.draw(cmd, playing=True)[-1])
        self.assertFalse(self.draw('PlaybackStop')[-1])
        self.assertFalse(self.draw('PlaybackBackward', jack=True)[-1])
        self.assertTrue(self.draw('PlaybackForward', jack=True)[-1])

    def test_render_settings_reuse_one_action(self):
        rows = [node for node in self.nodes.values() if node.get('action_key') == 'properties.render']
        self.assertEqual({r['id'] for r in rows}, {
            'maya.common.windows.rendering_editors.render_settings',
            'maya.menubar.animation.playback.render_settings',
            'maya.menubar.rendering.render.render_settings_6cec3be042_1',
        })
        self.assertTrue(all(r['kind'] == 'action' and r['label'] in translations.ZH_HANS for r in rows))
        test = self.nodes['maya.menubar.rendering.render.test_resolution.render_settings_960x540']
        self.assertEqual(test['kind'], 'disabled')

    def test_test_resolution_uses_current_scene_without_touching_captured_rows(self):
        ui, lazy = load_ui()
        self.enterContext(patch.dict(sys.modules, lazy))
        key = 'maya.menubar.rendering.render.test_resolution'
        ui._NODES[key] = self.nodes[key]
        original = [dict(n) for n in self.nodes[key]['children']]
        for width, height, percent, full, tenth, enlarged in (
            (1280, 720, 100, '1280x720', '128x72', '1920x1080'),
            (1280, 720, 50, '640x360', '64x36', '960x540'),
            (1283, 723, 50, '641x361', '64x36', '961x541'),
            (4, 4, 1, '1x1', '1x1', '1x1'),
        ):
            render = SimpleNamespace(resolution_x=width, resolution_y=height, resolution_percentage=percent)
            ctx = SimpleNamespace(scene=SimpleNamespace(render=render))
            nodes = ui._menu_nodes(ctx, key)
            self.assertEqual([dict(n, label=old['label']) for n, old in zip(nodes, original)], original)
            self.assertEqual(nodes[0], original[0])
            rows = [n['label'] for n in nodes[1:] if n['kind'] == 'disabled']
            self.assertEqual(len(rows), 8)
            self.assertEqual(rows[0], f'Render Settings ({full})')
            self.assertEqual(rows[1], f'10% Settings ({tenth})')
            self.assertEqual(rows[-1], f'150% Settings ({enlarged})')
            with patch.object(ui, 'iface', lambda text: translations.ZH_HANS[text]):
                translated = ui._menu_nodes(ctx, key)
            self.assertEqual(translated[1]['label'], '渲染设置（' + full.replace('x', '×') + '）')
            self.assertEqual(translated[-1]['label'], '150% 分辨率设置（' + enlarged.replace('x', '×') + '）')
            self.assertEqual(vars(render), dict(resolution_x=width, resolution_y=height, resolution_percentage=percent))
            self.assertEqual(self.nodes[key]['children'], original)

    def test_maya_captions_do_not_replace_native_terms(self):
        for text, expected in (('Play Range Start', '播放范围开头'), ('Prev Key', '上一关键帧'),
                               ('Set Key on Translate', '设置平移关键帧'), ('Set Key on Rotate', '设置旋转关键帧'),
                               ('Set Key on Scale', '设置缩放关键帧'),
                               ('Next Key', '下一关键帧'), ('Render Settings...', '渲染设置...')):
            self.assertEqual(translations_maya.WORKSPACE_LABELS[text], expected)
            self.assertNotEqual(translations.ZH_HANS[text], expected)

    def test_properties_search_is_limited_to_current_scene_and_window_family(self):
        def editor(**attributes):
            space = SimpleNamespace(use_pin_id=False, pin_id=None, search_filter='')
            vars(space).update(attributes)
            region = SimpleNamespace(type='WINDOW', width=280, height=420)
            return SimpleNamespace(type='PROPERTIES', regions=[region], width=300, height=460,
                                   spaces=SimpleNamespace(active=space))

        scene, workspace = object(), object()

        def window(*areas, parent=None, current=scene, owner=workspace, temporary=False):
            return SimpleNamespace(parent=parent, scene=current, workspace=owner, view_layer=object(),
                                   screen=SimpleNamespace(areas=areas, is_temporary=temporary))

        disabled = [editor(use_pin_id=True), editor(pin_id=scene), editor(search_filter='Output')]
        hidden = editor()
        hidden.width = 1
        parent = window(*disabled, hidden)
        windows = [parent, window(editor()), window(editor(), parent=parent, current=object()),
                   window(editor(), parent=parent, temporary=True), window(editor(), parent=parent, owner=object())]
        ctx = SimpleNamespace(window=parent, window_manager=SimpleNamespace(windows=windows), scene=scene)
        self.assertIsNone(menubar_actions._render_editor(ctx))
        valid = editor()
        windows.append(window(valid, parent=parent))
        self.assertIs(menubar_actions._render_editor(ctx)[1], valid)
        local = editor()
        parent.screen.areas = (*parent.screen.areas, local)
        self.assertIs(menubar_actions._render_editor(ctx)[1], local)
        self.assertEqual(disabled[2].spaces.active.search_filter, 'Output')
        self.assertIs(disabled[1].spaces.active.pin_id, scene)


if __name__ == '__main__':
    unittest.main()
