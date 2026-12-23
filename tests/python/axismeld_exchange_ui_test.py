# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the real exchange operator methods with in-memory Blender and converter doubles."""

import importlib.util
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch


MODULE = Path(__file__).resolve().parents[2] / 'scripts/startup/bl_ui/space_axismeld_exchange.py'


class Operator:
    # Legacy cases exercise the explicitly selected compatibility route.
    transfer = 'FBX'
    poll_message_set = Mock()

    def __init__(self, **properties):
        self.report = Mock()
        self.filepath = ''
        self.__dict__.update(properties)


class ExchangeUITest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.converter = Mock()
        self.operators = NS(export_scene=Mock(), import_scene=Mock())
        self.data = NS(filepath=str(self.folder / '原件.blend'), batch_remove=Mock())
        for name in ('objects', 'meshes', 'curves', 'armatures', 'cameras', 'lights',
                     'actions', 'materials', 'images', 'collections'):
            setattr(self.data, name, [])
        self.menu = NS(Operator=Operator, TOPBAR_MT_file_import=[], TOPBAR_MT_file_export=[])
        props = NS(BoolProperty=dict, EnumProperty=dict, StringProperty=dict)
        translations = NS(contexts=NS(operator_default='Operator'), register=Mock(), unregister=Mock())
        bpy = NS(path=NS(abspath=lambda p: p), types=self.menu, ops=self.operators, data=self.data,
                 app=NS(translations=translations), props=props)
        spec = importlib.util.spec_from_file_location('exchange_ui', MODULE)
        self.ui = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'bpy': bpy, 'bpy.props': props, 'axismeld': NS(exchange=self.converter)}):
            spec.loader.exec_module(self.ui)
        self.scene = NS(objects=self.data.objects, frame_current=9, frame_subframe=.5, frame_set=Mock(),
                        sequence_editor=None, animation_data=None, timeline_markers=[],
                        render=NS(fps=24, fps_base=1.0))
        self.context = NS(scene=self.scene, mode='OBJECT', selected_objects=[], view_layer=NS(objects=NS(active=None)),
                          window_manager=Mock(), preferences=NS(view=NS(use_translate_interface=True, language='zh_HANS')))

    def test_isolation_feedback_keeps_counts_roles_and_labels_distinct(self):
        ui, ctx = self.ui, self.context
        self.assertEqual(ui._set_count(ctx, {}), '')
        counts = ui._set_count(ctx, {'quick_sets': 2, 'isolate_sets': 3})
        self.assertIn('快速选择集  2', counts)
        self.assertIn('独立显示书签  3', counts)
        title = '壳体 (low)  (2) ] 板'
        wire = 'Isolate Select bookmark skipped / 已跳过独立显示书签  ' + title + '  (PARTIAL_SELECTION)'
        op = NS(report=Mock())
        ui._warnings(op, ctx, {'warnings': [wire, wire]})
        op.report.assert_called_once()
        message = op.report.call_args.args[1]
        self.assertIn('变更前后', message)
        self.assertIn(title, message)
        self.assertIn('连接', ui._set_message(ctx, 'PROTECTED_ALIAS'))
        changed = wire.replace('PARTIAL_SELECTION', 'MEMBERS_CHANGED')
        self.assertIn('核对并更新', ui._set_message(ctx, changed))
        self.assertIn('空集', ui._set_message(ctx, '[isolateSets:EMPTY] ' + title))
        ctx.preferences.view.language = 'en_US'
        self.assertIn('Isolate Select bookmarks  1', ui._set_count(ctx, {'isolate_sets': 1}))
        self.assertIn('former and current', ui._set_message(ctx, wire))
        self.assertIn('explicitly update', ui._set_message(ctx, changed))
        self.assertIn('Quick set skipped', ui._set_message(ctx, '[quickSets:UNKNOWN] X'))
        self.assertEqual(ui._set_message(ctx, 'Asset [Rig] (0)'), 'Asset [Rig] (0)')

    def test_native_set_reports_by_host(self):
        ui, ctx = self.ui, self.context
        native = Mock()
        source = self.folder / '原件.MAX'
        source.write_bytes(b'max')
        summary = dict(objects=4, quick_sets=2, isolate_sets=0)
        with patch.dict(sys.modules, {'axismeld.exchange': NS(native_scene=native)}):
            for language, label, imported, exported, updated in (
                    ('zh_HANS', '命名选择集  2', '已导入 3ds Max 对象', '已导出 3ds Max 对象', '已更新副本'),
                    ('en_US', 'Named Selection Sets  2', '3ds Max objects imported', '3ds Max objects exported',
                     'Updated in copy')):
                ctx.preferences.view.language = language
                native.load.return_value = summary
                op = ui.IMPORT_SCENE_OT_axismeld_import_max(filepath=str(source), transfer='NATIVE', trusted=True)
                self.assertEqual(op.execute(ctx), {'FINISHED'})
                op.report.assert_called_once_with({'INFO'}, imported + '  4  ·  ' + label)
                for method, data, expected in [('NATIVE', summary, exported + '  4'),
                                               ('PATCH', dict(summary, patched=0), updated)]:
                    native.save.return_value = data
                    op = ui.EXPORT_SCENE_OT_axismeld_export_max(filepath=str(self.folder / '副本.max'), transfer=method,
                                                   trusted=True, use_selection=True)
                    self.assertEqual(op.execute(ctx), {'FINISHED'})
                    op.report.assert_called_once_with({'INFO'}, expected + '  ·  ' + label)
                self.assertEqual(ui._set_count(ctx, {'quick_sets': 0}, '.max'), '')
            native.load.return_value = dict(summary, isolate_sets=1)
            maya = self.folder / '原件.mb'
            maya.write_bytes(b'mb')
            op = ui.IMPORT_SCENE_OT_axismeld_import_maya(filepath=str(maya), transfer='NATIVE', trusted=True)
            self.assertEqual(op.execute(ctx), {'FINISHED'})
            op.report.assert_called_once_with(
                {'INFO'}, 'Maya objects imported  4  ·  Quick sets  2  ·  Isolate Select bookmarks  1')

    def test_maya_face_reports(self):
        ui, ctx = self.ui, self.context
        ui.bpy.app.background = True
        ctx.window_manager = None
        source = self.folder / 'A.mb'
        source.write_bytes(b'mb')
        native = Mock()
        summary = dict(objects=5, quick_sets=3, isolate_sets=1, face_bookmarks=2)
        self.assertIn('UNDO', ui.IMPORT_SCENE_OT_axismeld_import_maya.bl_options)
        self.assertIn('UNDO', ui.IMPORT_SCENE_OT_axismeld_import_max.bl_options)
        with patch.dict(sys.modules, {'axismeld.exchange': NS(native_scene=native)}):
            for language, counts, updated, copied in (
                    ('zh_HANS', '快速选择集  3  ·  物体书签  1  ·  面书签  2', '已更新副本', '已原样复制原件'),
                    ('en_US', 'Quick sets  3  ·  Object bookmarks  1  ·  Face bookmarks  2',
                     'Updated in copy', 'Copied original.')):
                ctx.preferences.view.language = language
                native.load.return_value = summary
                op = ui.IMPORT_SCENE_OT_axismeld_import_maya(filepath=str(source), transfer='NATIVE', trusted=True)
                self.assertEqual(op.execute(ctx), {'FINISHED'})
                self.assertTrue(op.report.call_args.args[1].endswith('  5  ·  ' + counts))
                label = counts.split('  ·  ')[-1]
                for mode, value, suffix in (
                        ('NATIVE', summary, '  5  ·  ' + counts),
                        ('PATCH', dict(summary, patched=4), '  4  ·  ' + counts),
                        ('PATCH', dict(patched=0, face_bookmarks=2), updated + '  ·  ' + label),
                        ('PATCH', dict(copied=True, patched=0, face_bookmarks=2), copied)):
                    native.save.return_value = value
                    op = ui.EXPORT_SCENE_OT_axismeld_export_maya(filepath=str(self.folder / 'B.ma'), transfer=mode,
                                                    trusted=True, use_selection=True)
                    self.assertEqual(op.execute(ctx), {'FINISHED'})
                    op.report.assert_called_once()
                    level, text = op.report.call_args.args
                    self.assertEqual(level, {'INFO'})
                    self.assertTrue(text.endswith(suffix), text)
                self.assertEqual(ui._set_count(ctx, dict(face_bookmarks=1), '.max'), '')
                for bad in (0, -1, True, None):
                    self.assertEqual(ui._set_count(ctx, dict(face_bookmarks=bad)), '')
        self.converter.convert.assert_not_called()

    def test_unmapped_copies_can_be_in_the_same_scene(self):
        for language, export_range, duplicate in (
                ('zh_HANS', '本次导出范围', '重复绑定'),
                ('en_US', 'outside this export', 'duplicate bindings')):
            self.context.preferences.view.language = language
            for role in ('faceBookmarks', 'quickSets'):
                message = self.ui._set_message(self.context, '[' + role + ':PARTIAL_OR_COPY] A+B', '.mb')
                self.assertIn('A+B', message)
                self.assertIn(export_range, message)
                self.assertIn(duplicate, message)

    def test_face_bookmark_skips_and_rejected_copy(self):
        ui, ctx = self.ui, self.context
        title = 'Rig ] 一  (low)  (2)'
        owner = 'Skipped face bookmarks on object / 已跳过下列物体上的面书签  ' + title
        face = 'Face bookmark skipped / 已跳过面书签  ' + title
        native = Mock()
        with patch.dict(sys.modules, {'axismeld.exchange': NS(native_scene=native)}):
            for language, label, mixed, retained, track, max_skip in (
                    ('zh_HANS', '面书签', '分别保存', '已保留原书签', '重新导入', 'Max 直传不支持'),
                    ('en_US', 'Face bookmark', 'separate bookmarks', 'Original bookmark kept',
                     'Reimport', 'transfer to Max')):
                ctx.preferences.view.language = language
                for wire, text, ext in (
                        ('[isolateSets:MIXED_DOMAINS] ' + title, mixed, '.ma'),
                        (face + '  (SOURCE_SET_RETAINED)', retained, '.ma'),
                        (owner + '  (SOURCE_UNTRACKED)', track, '.ma'),
                        (owner + '  (MAX_FACE_BOOKMARK_UNSUPPORTED)', max_skip, '.max'),
                        (face + '  (FUTURE_CODE)', 'FUTURE_CODE', '.ma')):
                    message = ui._set_message(ctx, wire, ext)
                    self.assertIn(text, message)
                    self.assertIn(title, message)
                wire = face + '  (FACE_BOOKMARK_DOMAIN)'
                native.save.return_value = dict(copied=True, warnings=[wire, wire])
                op = ui.EXPORT_SCENE_OT_axismeld_export_maya(filepath=str(self.folder / 'C.mb'), transfer='PATCH',
                                                trusted=True, use_selection=False)
                self.assertEqual(op.execute(ctx), {'FINISHED'})
                self.assertEqual(op.report.call_count, 2)
                first = op.report.call_args_list[0].args
                self.assertEqual(first[0], {'WARNING'})
                self.assertIn(label, first[1])
                self.assertIn(title, first[1])
                self.assertNotIn('FACE_BOOKMARK_DOMAIN', first[1])
            diagnostic = 'BOOKMARK_MEMBERS: ' + title + ' (uuid) / Maya 组件书签重开后不符，未发布'
            native.save.side_effect = ValueError(diagnostic)
            op.report.reset_mock()
            self.assertEqual(op.execute(ctx), {'CANCELLED'})
            op.report.assert_called_once_with({'WARNING'}, diagnostic)

    def test_max_warning_formats_retain_names_and_translate_reasons(self):
        ui, ctx = self.ui, self.context
        title = '面板 "low"  (2) ] Plate (A)'
        named = 'Named selection set skipped / 已跳过命名选择集'
        quick = 'Quick set skipped / 已跳过快速选择集'
        cases = [
            (named, 'NAME', '重名', 'duplicate name'),
            (named, 'EMPTY', '空集', 'Empty set'),
            (named, 'MEMBERS', '成员丢失', 'Missing or duplicate'),
            (named, 'REFERENCE', '引用', 'references'),
            (quick, 'SOURCE_NAME_CONFLICT', '同名', 'already used'),
            (quick, 'SOURCE_UNTRACKED', '命名选择集来源', 'track named sets'),
            (quick, 'PARTIAL_SELECTION', '变更前后', 'former and current'),
            (quick, 'INCOMPLETE', '成员丢失', 'Members are missing'),
            ('Isolate Select bookmark skipped / 已跳过独立显示书签', 'MAX_ISOLATE_UNSUPPORTED',
             '独立显示书签', 'Isolate Select'),
            ('3ds Max skips component sets on / 3ds Max 不传递此物体上的组件集', 'MAX_COMPONENT_UNSUPPORTED',
             '组件集', 'Component sets'),
            ('3ds Max skips pose sets on / 3ds Max 不传递此物体上的姿态集', 'MAX_POSE_UNSUPPORTED',
             '姿态集', 'Pose sets'),
        ]
        for lang in ('zh_HANS', 'en_US'):
            ctx.preferences.view.language = lang
            for label, code, zh, en in cases:
                with self.subTest(language=lang, code=code):
                    op = ui.EXPORT_SCENE_OT_axismeld_export_max()
                    wire = f'{label}  {title}  ({code})'
                    ui._warnings(op, ctx, {'warnings': [wire, wire]})
                    op.report.assert_called_once()
                    message = op.report.call_args.args[1]
                    self.assertIn(title, message)
                    self.assertNotIn(code, message)
                    self.assertIn((zh if lang == 'zh_HANS' else en).lower(), message.lower())
                    if label in (named, quick):
                        self.assertIn('命名选择集' if lang == 'zh_HANS' else 'Named Selection Set', message)
        ctx.preferences.view.language = 'zh_HANS'
        for prefix in ('', '3ds Max: '):
            wire = prefix + 'Max named selection set / Max 命名选择集  NAME_CONFLICT'
            self.assertIn('名称冲突', ui._set_message(ctx, wire, '.max'))
        self.assertIn(title, ui._set_message(ctx, '[quickSets:EMPTY] ' + title, '.max'))
        self.assertEqual(ui._set_message(ctx, title + '  (NAME)', '.max'), title + '  (NAME)')

    def test_file_menus_register_once_without_losing_maya_or_external_entries(self):
        for entries in (self.menu.TOPBAR_MT_file_import, self.menu.TOPBAR_MT_file_export):
            entries.append('external')
        for _ in range(2):
            self.ui.register_props()
            for callbacks, action in ((self.menu.TOPBAR_MT_file_import, 'import'),
                                      (self.menu.TOPBAR_MT_file_export, 'export')):
                self.assertEqual(len(callbacks), 2)
                for language, label in [('en_US', '3ds Max Scene (.max)'), ('zh_HANS', '3ds Max 场景 (.max)')]:
                    self.context.preferences.view.language = language
                    entries = []

                    def add(name, **props):
                        entries.append(NS(name=name, **props))
                        return entries[-1]

                    callbacks[-1](NS(layout=NS(operator=add)), self.context)
                    self.assertEqual((entries[-1].name, entries[-1].text), (action + '_scene.axismeld_' + action + '_max', label))
                    self.assertEqual([e.name for e in entries[:-1]],
                                     [action + '_scene.axismeld_' + action + '_maya'] * (2 if action == 'export' else 1))
                    if action == 'export':
                        self.assertEqual([e.format for e in entries[:-1]], ['MA', 'MB'])
            self.ui.unregister_props()
            self.assertEqual(self.menu.TOPBAR_MT_file_import, ['external'])
            self.assertEqual(self.menu.TOPBAR_MT_file_export, ['external'])

    def test_poll_checks_only_the_selected_application_and_mode(self):
        for cls in self.ui.classes:
            self.context.mode = 'EDIT_MESH'
            self.converter.find_program.reset_mock()
            self.assertFalse(cls.poll(self.context))
            self.converter.find_program.assert_not_called()
            self.context.mode = 'OBJECT'
            self.converter.find_program.return_value = None
            self.assertFalse(cls.poll(self.context))
            is_max = cls.bl_idname.endswith('_max')
            self.converter.find_program.assert_called_once_with('.max' if is_max else '.ma')
            self.assertIn('AXISMELD_3DSMAX' if is_max else 'AXISMELD_MAYAPY',
                          cls.poll_message_set.call_args.args[0])
            self.converter.find_program.return_value = True
            self.assertTrue(cls.poll(self.context))

    def test_selector_extension_and_per_invocation_trust(self):
        for op, ext in ((self.ui.EXPORT_SCENE_OT_axismeld_export_max(), '.max'),
                        (self.ui.EXPORT_SCENE_OT_axismeld_export_maya(format='MB'), '.mb')):
            self.assertEqual(op.invoke(self.context, None), {'RUNNING_MODAL'})
            self.assertEqual(Path(op.filepath), self.folder / ('原件' + ext))
            self.context.window_manager.fileselect_add.assert_called_with(op)
        for cls, ext in ((self.ui.IMPORT_SCENE_OT_axismeld_import_max, '.max'), (self.ui.IMPORT_SCENE_OT_axismeld_import_maya, '.ma')):
            source = self.folder / ('可信' + ext)
            source.write_bytes(b'existing')
            op = cls(filepath=str(source), trusted=True)
            self.assertEqual(op.invoke(self.context, None), {'RUNNING_MODAL'})
            self.assertFalse(op.trusted)
            self.assertEqual(op.execute(self.context), {'CANCELLED'})
            self.assertIn('可信', op.report.call_args.args[1])
        self.converter.convert.assert_not_called()

    def test_cross_format_missing_and_existing_paths_do_not_convert(self):
        for kind, suffix in [('max', '.mb'), ('max', '.ma'), ('max', '.fbx'), ('maya', '.max'), ('max', '.max')]:
            source = self.folder / ('文件' + suffix)
            source.write_bytes(b'protected' if suffix != '.max' or kind == 'maya' else b'')
            before = source.read_bytes()
            op = getattr(self.ui, 'IMPORT_SCENE_OT_axismeld_import_' + kind)(filepath=str(source), trusted=True)
            self.assertEqual(op.execute(self.context), {'CANCELLED'})
            op = getattr(self.ui, 'EXPORT_SCENE_OT_axismeld_export_' + kind)(filepath=str(source), use_selection=True)
            self.assertEqual(op.execute(self.context), {'CANCELLED'})
            self.assertEqual(source.read_bytes(), before)
        op = self.ui.IMPORT_SCENE_OT_axismeld_import_max(filepath=str(self.folder / 'missing.max'), trusted=True)
        self.assertEqual(op.execute(self.context), {'CANCELLED'})
        op = self.ui.EXPORT_SCENE_OT_axismeld_export_max(filepath=str(self.folder / 'empty.max'), use_selection=True)
        self.assertEqual(op.execute(self.context), {'CANCELLED'})
        self.assertFalse((self.folder / 'empty.max').exists())
        self.converter.convert.assert_not_called()
        self.operators.export_scene.fbx.assert_not_called()

    @staticmethod
    def static_object():
        obj = Mock(data=None, animation_data=None, pose=None, constraints=[], instance_collection=None)
        obj.parent = None
        return obj

    def test_animated_selection_visits_shared_nested_collection_instances(self):
        selected, nested, child = (self.static_object() for _ in range(3))
        selected.instance_collection = NS(all_objects=[nested, nested])
        nested.instance_collection = NS(all_objects=[child])
        self.assertFalse(self.ui._animated([selected]))
        child.animation_data = object()
        self.assertTrue(self.ui._animated([selected]))
        child.animation_data = None
        child.parent = selected
        self.assertFalse(self.ui._animated([selected]))

    def test_export_selection_and_all_share_verified_transfer_and_restore_frame(self):
        obj = self.static_object()
        self.context.selected_objects = [obj]
        self.context.view_layer.objects = [obj, Mock(data=None, animation_data=True)]

        def export(*args, **kwargs):
            self.scene.frame_current = 30
            Path(kwargs['filepath']).write_bytes(b'transfer')
            return {'FINISHED'}

        def convert(source, target, work, **kwargs):
            self.assertEqual(kwargs, {'max_fps': 24} if target.suffix == '.max' else {})
            self.assertEqual((source.name, target.parent), ('transfer.fbx', work))
            self.assertEqual(source.read_bytes(), b'transfer')
            target.write_bytes(b'converted')
            return {'objects': 1}

        self.operators.export_scene.fbx.side_effect = export
        self.converter.convert.side_effect = convert
        for kind, name, selected in [('max', '仅选中', True), ('max', '全部.MAX', False), ('maya', '全部.mb', False)]:
            self.scene.frame_current = 9
            op = getattr(self.ui, 'EXPORT_SCENE_OT_axismeld_export_' + kind)(filepath=str(self.folder / name), use_selection=selected)
            self.assertEqual(op.execute(self.context), {'FINISHED'})
            options = self.operators.export_scene.fbx.call_args.kwargs
            self.assertEqual((options['use_selection'], options['bake_anim']), (selected, not selected))
            destination = self.folder / (name if '.' in name else name + '.max')
            self.assertEqual(destination.read_bytes(), b'converted')
            self.assertEqual(self.converter.convert.call_args.args[1].suffix, destination.suffix.lower())
            self.scene.frame_set.assert_called_with(9, subframe=.5)
            self.assertFalse(list(self.folder.glob('axm-*')))
        self.converter.convert.side_effect = RuntimeError('Conversion failed')
        failure = self.folder / 'failed.max'
        op = self.ui.EXPORT_SCENE_OT_axismeld_export_max(filepath=str(failure), use_selection=True)
        self.assertEqual(op.execute(self.context), {'CANCELLED'})
        self.assertFalse(failure.exists())

    def test_trusted_import_merges_into_existing_scene_and_preserves_fps(self):
        source = self.folder / '可信.max'
        source.write_bytes(b'source')
        old, new = object(), object()
        self.data.objects.append(old)

        def convert(path, target, work):
            self.assertEqual((path, target.parent, target.suffix), (source, work, '.fbx'))
            target.write_bytes(b'transfer')
            return {'objects': 1, 'unresolved_images': 1}

        def import_fbx(*args, **kwargs):
            self.assertEqual(Path(kwargs['filepath']).read_bytes(), b'transfer')
            self.assertTrue(kwargs['use_anim'])
            self.assertFalse(kwargs['use_image_search'])
            self.scene.render.fps = 30
            self.data.objects.append(new)
            return {'FINISHED'}

        self.converter.convert.side_effect = convert
        self.operators.import_scene.fbx.side_effect = import_fbx
        op = self.ui.IMPORT_SCENE_OT_axismeld_import_max(filepath=str(source), trusted=True)
        self.assertEqual(op.execute(self.context), {'FINISHED'})
        self.assertEqual(self.data.objects, [old, new])
        self.assertEqual(self.scene.render.fps, 24)
        self.assertIn('贴图', op.report.call_args.args[1])
        self.assertFalse(self.converter.convert.call_args.args[2].exists())

    def test_import_animation_retimes_only_new_actions_when_project_already_has_timing(self):
        def action():
            key = NS(co=NS(x=30), handle_left=NS(x=29), handle_right=NS(x=31))
            curve = NS(keyframe_points=[key], update=Mock())
            bag = NS(fcurves=[curve])
            return Mock(layers=[NS(strips=[NS(channelbags=[bag])])]), key

        for case in ('objects', 'strips', 'scene_animation', 'markers', 'empty_editor', 'new'):
            with self.subTest(case=case):
                self.data.objects[:] = [object()] if case == 'objects' else []
                previous, old_key = action()
                self.data.actions[:] = [previous]
                self.scene.animation_data = NS(action=previous) if case == 'scene_animation' else None
                self.scene.sequence_editor = NS(strips_all=[object()]) if case == 'strips' else None
                if case == 'empty_editor':
                    self.scene.sequence_editor = NS(strips_all=[])
                self.scene.timeline_markers = [object()] if case == 'markers' else []
                render = self.scene.render
                render.fps, render.fps_base = 24, 1.001
                incoming, key = action()

                def import_fbx(*args, **kwargs):
                    render.fps, render.fps_base = 30, 1.0
                    self.data.objects.append(object())
                    self.data.actions.append(incoming)
                    return {'FINISHED'}

                self.operators.import_scene.fbx.side_effect = import_fbx
                self.ui._import_fbx(self.context, self.folder / 'transfer.fbx')
                preserve = case not in {'empty_editor', 'new'}
                self.assertEqual((render.fps, render.fps_base), (24, 1.001) if preserve else (30, 1.0))
                ratio = (24 / 1.001) / 30 if preserve else 1
                self.assertAlmostEqual(key.co.x, 30 * ratio)
                self.assertAlmostEqual(key.handle_left.x, 29 * ratio)
                self.assertAlmostEqual(key.handle_right.x, 31 * ratio)
                self.assertEqual(old_key.co.x, 30)

    def test_failed_import_restores_active_selection_and_timing(self):
        source = self.folder / '模型 ; 01.MAX'
        source.write_bytes(b'model')
        current, added = Mock(), Mock()
        self.context.view_layer.objects.active = current
        self.context.selected_objects = [current]
        self.data.objects.append(current)
        op = self.ui.IMPORT_SCENE_OT_axismeld_import_max(filepath=str(source), trusted=True)
        self.converter.convert.side_effect = RuntimeError('Conversion failed')
        self.assertEqual(op.execute(self.context), {'CANCELLED'})
        self.operators.import_scene.fbx.assert_not_called()

        def import_fbx(*args, **kwargs):
            self.assertEqual(Path(kwargs['filepath']).name, 'converted.fbx')
            self.scene.render.fps = 60
            self.data.objects.append(added)
            self.context.view_layer.objects.active = added
            return {'CANCELLED'}

        self.converter.convert.side_effect = None
        self.converter.convert.return_value = {'objects': 1}
        self.operators.import_scene.fbx.side_effect = import_fbx
        self.assertEqual(op.execute(self.context), {'CANCELLED'})
        self.assertEqual(self.converter.convert.call_args.args[0], source)
        self.data.batch_remove.assert_called_once_with(ids=[added])
        current.select_set.assert_called_once_with(True)
        self.assertIs(self.context.view_layer.objects.active, current)
        self.assertEqual(self.scene.render.fps, 24)
        self.assertEqual(source.read_bytes(), b'model')


if __name__ == '__main__':
    unittest.main()
