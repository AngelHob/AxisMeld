# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Direct host exchange, source-preserving edits and an explicit FBX compatibility path."""

import os
from pathlib import Path
import shutil
import tempfile

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from axismeld import exchange


def _t(context, english, chinese):
    view = context.preferences.view
    return chinese if view.use_translate_interface and view.language.startswith('zh') else english


def _path(filepath, context, scene_ext='.ma'):
    path = Path(bpy.path.abspath(filepath))
    formats = {'.max'} if scene_ext == '.max' else {'.ma', '.mb'}
    if (not filepath or not path.is_absolute() or path.suffix.lower() not in formats or
            ':' in path.name or not path.parent.is_dir()):
        if scene_ext == '.max':
            raise ValueError(_t(context, 'Choose a .max file in an existing folder',
                                '请在已有文件夹中选择 .max 文件'))
        raise ValueError(_t(context, 'Choose a .ma or .mb file in an existing folder',
                            '请在已有文件夹中选择 .ma 或 .mb 文件'))
    return path


def _poll(cls, context):
    if not context.scene or context.mode != 'OBJECT':
        cls.poll_message_set(_t(context, 'Switch to Object Mode first', '请先切换到对象模式'))
        return False
    if not exchange.find_program(cls._scene_ext):
        if cls._scene_ext == '.max':
            cls.poll_message_set(_t(context, 'Install 3ds Max or configure AXISMELD_3DSMAX',
                                    '请安装 3ds Max 或设置 AXISMELD_3DSMAX'))
        else:
            cls.poll_message_set(_t(context, 'Install Maya or configure AXISMELD_MAYAPY',
                                    '请安装 Maya 或设置 AXISMELD_MAYAPY'))
        return False
    return True


def _animated(objects):
    # An unrelated animated object must not cause a static selection to be baked.
    pending, visited = list(objects), set()
    while pending:
        obj = pending.pop()
        if obj in visited:
            continue
        visited.add(obj)
        data = obj.data
        if (obj.animation_data or obj.constraints or getattr(data, 'animation_data', None) or
                getattr(getattr(data, 'shape_keys', None), 'animation_data', None)):
            return True
        if obj.pose and any(bone.constraints for bone in obj.pose.bones):
            return True
        if obj.parent:
            pending.append(obj.parent)
        if obj.instance_collection:
            pending.extend(obj.instance_collection.all_objects)
    return False


def _export(context, destination, selected):
    if os.path.lexists(destination):
        raise FileExistsError(_t(context, 'File already exists. Choose a new name.', '文件已存在，请换一个文件名'))
    objects = context.selected_objects if selected else context.view_layer.objects
    if not objects:
        raise ValueError(_t(context, 'No objects to export', '没有可导出的对象'))
    scene = context.scene
    frame = scene.frame_current, scene.frame_subframe
    # Keep transfer names independent of the output folder. Maya interprets
    # semicolons in project directories as path-list separators on Windows.
    with tempfile.TemporaryDirectory(prefix='axm-', ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        fbx = work / 'transfer.fbx'
        try:
            status = bpy.ops.export_scene.fbx(
                'EXEC_DEFAULT', False, filepath=str(fbx), use_selection=selected, use_visible=False,
                add_leaf_bones=False, apply_unit_scale=True, axis_forward='-Z', axis_up='Y',
                path_mode='ABSOLUTE', bake_anim=_animated(objects),
                bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False, bake_anim_simplify_factor=0.0,
            )
        finally:
            if frame != (scene.frame_current, scene.frame_subframe):
                scene.frame_set(frame[0], subframe=frame[1])
        if 'FINISHED' not in status:
            raise RuntimeError(_t(context, 'FBX export failed', 'FBX 导出失败'))
        staged = work / ('converted' + destination.suffix.lower())
        if staged.suffix == '.max':
            fps = scene.render.fps / scene.render.fps_base
            summary = exchange.convert(fbx, staged, work, max_fps=round(fps))
        else:
            summary = exchange.convert(fbx, staged, work)
        # The complete, verified copy and final rename must be on one volume.
        with tempfile.TemporaryDirectory(dir=destination.parent, prefix='axm-', ignore_cleanup_errors=True) as publish:
            copy = Path(publish) / staged.name
            shutil.copyfile(staged, copy)
            if os.name == 'nt':
                copy.rename(destination)  # Windows refuses to replace an existing destination.
            else:
                os.link(copy, destination)
    return summary


def _retime(actions, ratio):
    # An FBX action is keyed in the source timeline. Preserve elapsed time when
    # merging it into an existing project with another frame rate.
    if abs(ratio - 1.0) < 1e-7:
        return
    for action in actions:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for key in curve.keyframe_points:
                            key.handle_left.x *= ratio
                            key.handle_right.x *= ratio
                            key.co.x *= ratio
                        curve.update()


def _import_fbx(context, fbx):
    scene = context.scene
    render = scene.render
    original_fps = render.fps, render.fps_base
    # A sequencer-only edit or a marked timeline can have no 3D objects.
    keep_timing = bool(scene.objects or scene.animation_data or scene.timeline_markers or
                       (scene.sequence_editor and scene.sequence_editor.strips_all))
    selected, active = list(context.selected_objects), context.view_layer.objects.active
    collections = ('objects', 'meshes', 'curves', 'armatures', 'cameras', 'lights',
                   'actions', 'materials', 'images', 'collections')
    before = {key: set(getattr(bpy.data, key)) for key in collections}
    try:
        status = bpy.ops.import_scene.fbx('EXEC_DEFAULT', False, filepath=str(fbx),
                                          use_anim=True, anim_offset=0.0, ignore_leaf_bones=False,
                                          use_image_search=False)
        if 'FINISHED' not in status or not set(bpy.data.objects).difference(before['objects']):
            raise RuntimeError(_t(context, 'No objects were imported', '没有导入任何对象'))
        actions = set(bpy.data.actions).difference(before['actions'])
        if keep_timing or not actions:
            _retime(actions, (original_fps[0] / original_fps[1]) / (render.fps / render.fps_base))
            render.fps, render.fps_base = original_fps
    except Exception:
        # The native importer may already have allocated data when it reports a failure.
        added = [data for key in collections for data in getattr(bpy.data, key) if data not in before[key]]
        if added:
            bpy.data.batch_remove(ids=added)
        render.fps, render.fps_base = original_fps
        for obj in selected:
            obj.select_set(True)
        context.view_layer.objects.active = active
        raise


_DIRECT = ('NATIVE', 'Native transfer', 'Exchange scene data directly through the local application')
_FBX = ('FBX', 'FBX compatibility', 'Use the previous FBX conversion route')
_PATCH = ('PATCH', 'Update a copy', 'Reopen the original and update only edited objects in a new file')


def _max_component_count(summary):
    count = summary.get('max_component_sets')
    return count if type(count) is int and count > 0 else 0


def _set_count(context, summary, scene_ext='.ma'):
    if scene_ext == '.max':
        count = summary.get('quick_sets')
        text = '  ·  ' + _t(context, 'Named Selection Sets', '命名选择集') + f'  {count}' if count else ''
        if components := _max_component_count(summary):
            label = (_t(context, 'Native component sets updated', '已回写原生组件集') if 'patched' in summary
                     else _t(context, 'Local component sets', '本地组件集'))
            text += f'  ·  {label}  {components}'
        return text
    faces = summary.get('face_bookmarks')
    fields = (('quick_sets', 'Quick sets', '快速选择集'),
              ('isolate_sets', 'Isolate Select bookmarks', '独立显示书签'))
    if type(faces) is int and faces > 0:
        fields = (fields[0], ('isolate_sets', 'Object bookmarks', '物体书签'),
                  ('face_bookmarks', 'Face bookmarks', '面书签'))
    return ''.join('  ·  ' + _t(context, en, zh) + f"  {summary[key]}"
                   for key, en, zh in fields if summary.get(key))


_SET_ERRORS = {
    'PROTECTED_ALIAS': ('The name attribute is locked, connected or protected. No copy was written.',
                        '名称属性已锁定、已连接或受保护，未写入副本'),
    'PROTECTED_SET': ('The Maya set is locked, referenced or part of a partition.',
                      'Maya 集已锁定、来自引用或属于分区'),
    'ROLE_CONFLICT': ('The Maya set type changed. Reimport the original.',
                      'Maya 集的用途已变更，请重新导入原件'),
    'NAME_CONFLICT': ('The set name is in use. Choose another name.', '集合名称冲突，请换一个名称'),
    'STALE_SET': ('The Maya set changed. Reimport the original.', 'Maya 集已变化，请重新导入原件'),
    'EMPTY': ('Empty set', '空集'),
    'PARTIAL': ('Some members are outside the export scope', '部分成员不在导出范围'),
    'PARTIAL_SELECTION': ('Select all former and current members', '请选择变更前后的全部成员'),
    'PARTIAL_OR_COPY': ('Members outside this export or duplicate bindings', '部分成员不在本次导出范围内或存在重复绑定'),
    'INCOMPLETE': ('Members are missing', '部分成员丢失'),
    'MEMBERS_CHANGED': ('Check the members and explicitly update the set before writing back',
                        '成员与原件不符，请核对并更新该组后再回写'),
    'AMBIGUOUS_ORIGIN': ('Multiple groups claim one source', '无法唯一确定来源'),
    'SOURCE_UNTRACKED': ('Reimport the original to track bookmarks', '请重新导入原件以跟踪书签来源'),
    'SOURCE_SET_RETAINED': ('Original set kept in the copy', '副本中已保留原有集合'),
    'SOURCE_NAME_CONFLICT': ('Name already used in the original', '原件中已有同名集合'),
    'INSTANCE': ('Instances require manual review', '实例成员需要手动检查'),
    'OBJECT_ONLY': ('Only complete objects can be bookmarked', '此版本的独立显示书签仅支持完整对象'),
    'TOPOLOGY': ('Cannot verify the original mesh members', '无法核对原网格成员'),
}


_BOOKMARK_ERRORS = {
    'FACE_BOOKMARK_UNSUPPORTED': ('This build cannot track face bookmarks', '当前版本无法跟踪面书签'),
    'MAX_FACE_BOOKMARK_UNSUPPORTED': ('This transfer to Max skips face bookmarks', 'Max 直传不支持面书签'),
    'FACE_ONLY': ('Only polygon faces are supported as bookmark components', '组件书签仅支持多边形面'),
    'ISOLATE_DOMAIN': ('Object bookmarks require whole objects', '物体书签只能包含完整物体'),
    'MIXED_DOMAINS': ('Save objects and components in separate bookmarks', '请将物体和组件分别保存为书签'),
    'RESTRICTED_SET': ('Restricted Maya set', 'Maya 集有成员限制'),
    'UNSUPPORTED_COMPONENT': ('Unsupported component type', '不支持此组件类型'),
    'UNSUPPORTED_MEMBER': ('Cannot verify the members', '无法核验成员'),
    'NON_DAG_OR_PLUG': ('Contains an attribute or non-scene node', '含属性或非场景节点'),
    'SHAPE_OBJECT': ('Contains a shape instead of a whole object', '成员是形状节点，未包含完整物体'),
    'UNKNOWN_NODE': ('Cannot identify the member node', '无法识别成员节点'),
    'UNSUPPORTED_OBJECT': ('Unsupported object type or shape hierarchy', '不支持该物体类型或形状层级'),
    'INCOMPLETE_DOMAIN': ('Component count does not match the mesh', '组件数量与网格不符'),
    'DUPLICATE_MEMBER': ('Repeated member', '成员重复'),
    'DUPLICATE': ('Duplicate name or identity', '名称或标识重复'),
    'CONFLICT': ('Conflicting identities', '成员或目录标识冲突'),
    'BROKEN': ('Incomplete or inconsistent membership', '成员缺失或记录不一致'),
    'DATA': ('Invalid bookmark data', '书签数据无效'),
    'MISSING': ('Bookmark not found', '找不到书签'),
    'MISSING_OBJECT': ('Missing object', '物体缺失'),
    'MISSING_MESH': ('Missing mesh', '网格缺失'),
    'UNSUPPORTED_MESH': ('Cannot verify the mesh', '无法核验网格'),
    'SOURCE_SET_RETAINED': ('Original bookmark kept in the copy', '副本中已保留原书签'),
    'SOURCE_NAME_CONFLICT': ('Bookmark name already in use in the original', '原件中已有同名书签'),
}
_BOOKMARK_ERRORS['FACE_BOOKMARK_DOMAIN'] = _BOOKMARK_ERRORS['FACE_ONLY']
_BOOKMARK_ERRORS['MIXED_OBJECT_COMPONENT'] = _BOOKMARK_ERRORS['MIXED_DOMAINS']
_BOOKMARK_ERRORS['NOT_MESH'] = _BOOKMARK_ERRORS['UNSUPPORTED_MESH']
_BOOKMARK_ERRORS['INDEX'] = _BOOKMARK_ERRORS['OUT_OF_RANGE'] = ('Invalid component index', '组件序号越界')


_MAX_SET_ERRORS = {
    'NAME': ('Invalid or duplicate name', '名称无效或重名'),
    'MEMBERS': ('Missing or duplicate members', '成员丢失或重复'),
    'REFERENCE': ('Check references and missing or duplicate members', '请检查外部引用、缺失或重复的成员'),
    'SOURCE_UNTRACKED': ('Reimport the original to track named sets', '请重新导入原件以跟踪命名选择集来源'),
    'MAX_COMPONENT_UNSUPPORTED': ('Only writable sets linked to the original can be updated',
                                  '仅可回写与原件关联且可写的组件集'),
    'MAX_POSE_UNSUPPORTED': ('This transfer skips pose sets', '本次直传跳过姿态集'),
    'MAX_ISOLATE_UNSUPPORTED': ('This transfer skips Isolate Select bookmarks', '本次直传跳过独立显示书签'),
    'SOURCE': ('Cannot verify the original set', '无法核对原始集合'),
    'SOURCE_CHANGED': ('The original sets changed. Reimport the scene.', '原始集合已变更，请重新导入'),
    'DUPLICATE': ('Duplicate name or identity', '名称或身份重复'),
    'AMBIGUOUS': ('Ambiguous membership', '无法唯一确定成员'),
    'MISSING': ('Set not found', '找不到集合'),
    'DATA': ('Invalid set data', '集合数据无效'),
    'READ_ONLY': ('Read-only set or member', '集合或成员为只读'),
    'MISSING_OBJECT': ('Missing object', '对象缺失'),
    'AMBIGUOUS_NODE': ('Multiple objects map to one node', '多个对象对应同一节点'),
    'INVALID_NODE': ('Invalid member node', '成员节点无效'),
    'NODE': ('Unknown or unsupported member', '成员未知或不受支持'),
    'GROUP': ('Invalid group', '集合无效'),
    'DOMAIN': ('Only object sets are supported', '仅支持对象集'),
    'VERSION': ('Unsupported set format', '不支持此集合格式'),
    'RENAME': ('Could not rename the set', '集合改名失败'),
    'UPDATE': ('Could not update members', '更新成员失败'),
    'SELECTION_CHANGED': ('The current selection changed', '当前选择已变化'),
    'WRITE': ('Set verification failed after writing', '写入后集合校验失败'),
    'REOPEN': ('Set verification failed after reopening', '重开后集合校验失败'),
}


_MAX_COMPONENT_ERRORS = {
    'MAX_COMPONENT_BINDING': ('Cannot verify the component set source. Reimport the original.',
                              '无法核对组件集来源，请重新导入原件'),
    'MAX_COMPONENT_WRITABLE': ('Cannot verify which objects have writable component sets',
                               '无法确认哪些物体的组件集可写'),
    'MAX_COMPONENT_RENAMED': ('Cannot update a renamed set. Restore its imported name.',
                              '改名后无法回写，请恢复导入时的名称'),
    'MAX_COMPONENT_RESTRICTED': ('Object is hidden or its mesh is shared', '物体已隐藏或网格由多个物体共享'),
    'MAX_COMPONENT_DOMAIN': ('Keep the original component type', '请保留原有组件类型'),
    'VERSION': ('Requires 3ds Max 2026', '需要 3ds Max 2026'),
    'STACK_OR_TYPE': ('Requires Editable Poly without modifiers', '需要不带修改器的可编辑多边形'),
    'IDENTITY': ('Cannot identify the object', '无法确认物体身份'),
    'XREF': ('Externally referenced object', '外部引用物体'),
    'SHARED': ('Multiple objects share this mesh', '多个物体共用此网格'),
    'HIDDEN_OR_FROZEN': ('Object hidden or frozen', '物体已隐藏或冻结'),
    'VISIBILITY': ('Cannot verify hidden components', '无法核对隐藏组件'),
    'EMPTY_OR_UNAVAILABLE': ('Empty or unavailable set', '集合为空或无法读取'),
    'INDICES': ('Invalid or repeated component index', '组件序号无效或重复'),
    'AMBIGUOUS_EDGE': ('Multiple edges share the same endpoints', '多条边共用相同端点'),
    'RING': ('Invalid polygon boundary', '多边形边界无效'),
    'FOCUS': ('Cannot confirm the active Max object', '无法确认 Max 活动物体'),
    'LEVEL': ('Cannot switch sub-object level', '无法切换子对象层级'),
    'LABEL': ('Invalid or duplicate component set name', '组件集名称无效或重复'),
    'CLEAR': ('Cannot clear the temporary selection', '无法清空临时选择'),
    'PINNED': ('Modifier stack is pinned', '修改器堆栈已固定'),
    'ACTIVE_LEVEL': ('Cannot verify the active sub-object level', '无法核验当前子对象层级'),
    'RESTORE_FAILED': ('Could not restore the import session state', '导入进程未能恢复隐藏状态或选区'),
    'PRIVATE_READ_REQUIRED': ('Requires an isolated import session', '需要独立的导入进程'),
    'ENDPOINTS': ('Invalid edge endpoints', '边端点无效'),
    'MISSING_MESH': _BOOKMARK_ERRORS['MISSING_MESH'],
    'UNSUPPORTED_MESH': _BOOKMARK_ERRORS['UNSUPPORTED_MESH'],
    'INDEX': _BOOKMARK_ERRORS['INDEX'],
    'ORDER': ('Repeated or unordered members', '成员重复或顺序无效'),
    'UNAVAILABLE': ('Cannot read component sets', '无法读取组件集'),
}
_MAX_COMPONENT_ERRORS['STANDALONE_REQUIRED'] = _MAX_COMPONENT_ERRORS['PRIVATE_READ_REQUIRED']
_MAX_COMPONENT_ERRORS['EDGE_ENDPOINTS'] = _MAX_COMPONENT_ERRORS['ENDPOINTS']
_MAX_COMPONENT_ERRORS['FACE_RING'] = _MAX_COMPONENT_ERRORS['DUPLICATE_FACE'] = _MAX_COMPONENT_ERRORS['RING']
_MAX_COMPONENT_ERRORS['INSTANCE'] = _MAX_COMPONENT_ERRORS['SHARED']
_MAX_COMPONENT_ERRORS['NAME_OR_DOMAIN'] = ('Invalid set name or component type', '集合名称或组件类型无效')


def _max_component_message(context, raw):
    worker = 'Max sub-object sets skipped / 已跳过 Max 子对象命名集  '
    local = '3ds Max component set skipped / 已跳过 3ds Max 组件集  '
    if raw.startswith(worker):
        code, _, address = raw[len(worker):].partition(' ')
        handle, _, domain = address.partition('/')
        name = _t(context, f'Object #{handle}', f'物体 #{handle}') if handle.isdecimal() else ''
        level = {'POINT': ('vertices', '点'), 'EDGE': ('edges', '边'), 'FACE': ('faces', '面')}.get(domain)
        if name and level:
            name += ' · ' + _t(context, *level)
    elif raw.startswith(local) and raw.endswith(')'):
        name, sep, code = raw[len(local):-1].rpartition('  (')
        if not sep:
            return None
    else:
        return None
    reason = _MAX_COMPONENT_ERRORS.get(code) or _MAX_SET_ERRORS.get(code) or _SET_ERRORS.get(code)
    detail = _t(context, *(reason or _MAX_COMPONENT_ERRORS['UNAVAILABLE']))
    heading = _t(context, 'Component sets skipped', '已跳过组件集')
    return ' · '.join(filter(None, (heading, name, detail)))


def _max_set_message(context, message, *, creating=False):
    # The shared binding layer calls object groups quick sets. The Max worker
    # reports its own native label. Only split the final reason after a known prefix.
    labels = (
        ('Named selection set skipped / 已跳过命名选择集', 'Named Selection Set', '命名选择集'),
        ('Quick set skipped / 已跳过快速选择集', 'Named Selection Set', '命名选择集'),
        ('Isolate Select bookmark skipped / 已跳过独立显示书签', 'Isolate Select bookmark', '独立显示书签'),
        ('3ds Max skips component sets on / 3ds Max 不传递此物体上的组件集', 'Component sets', '组件集'),
        ('3ds Max skips pose sets on / 3ds Max 不传递此物体上的姿态集', 'Pose sets', '姿态集'),
    )
    if message == 'Invalid quick set binding / 快速选择集来源不符，请重新导入':
        return _t(context, 'Reimport the original to verify Named Selection Sets', '命名选择集来源不符，请重新导入原件')
    prefix = 'Max named selection set / Max 命名选择集  '
    raw = message.removeprefix('3ds Max: ')
    if raw.startswith('MAX_COMPONENT_') and raw in _MAX_COMPONENT_ERRORS:
        return _t(context, *_MAX_COMPONENT_ERRORS[raw])
    if component := _max_component_message(context, raw):
        return component
    if raw.startswith(prefix):
        code = raw[len(prefix):]
        reason = _MAX_SET_ERRORS.get(code) or _SET_ERRORS.get(code)
        if reason:
            return _t(context, 'Max Named Selection Sets', 'Max 命名选择集') + ' · ' + _t(context, *reason)
        return message
    if message.startswith('[quickSets:') and '] ' in message:
        code, _, name = message[len('[quickSets:'):].partition('] ')
        en, zh = 'Named Selection Set', '命名选择集'
    else:
        for label, en, zh in labels:
            if message.startswith(label + '  ') and message.endswith(')'):
                name, separator, code = message[len(label) + 2:-1].rpartition('  (')
                if not separator:
                    return message
                break
        else:
            return message
    if creating and code == 'MAX_COMPONENT_UNSUPPORTED':
        return _t(context, f'Component sets on {name} are omitted from new .max files',
                  f'新建 .max 文件时不写入物体“{name}”上的组件集')
    reason = _MAX_SET_ERRORS.get(code) or _SET_ERRORS.get(code)
    detail = _t(context, *reason) if reason else code
    return _t(context, f'{en} skipped  {name} · {detail}', f'已跳过{zh}  {name} · {detail}')


def _set_message(context, message, scene_ext='.ma', *, creating=False):
    # Binding diagnostics may identify an object, not an individual bookmark.
    owner = 'Skipped face bookmarks on object / 已跳过下列物体上的面书签  '
    if message.startswith(owner) and message.endswith(')'):
        name, sep, code = message[len(owner):-1].rpartition('  (')
        if sep:
            reason = _BOOKMARK_ERRORS.get(code) or _SET_ERRORS.get(code)
            detail = _t(context, *reason) if reason else code
            return _t(context, f'Skipped face bookmarks on object {name} · {detail}',
                      f'已跳过物体“{name}”上的面书签 · {detail}')
    if scene_ext == '.max':
        return _max_set_message(context, message, creating=creating)
    if message in _SET_ERRORS:
        return _t(context, *_SET_ERRORS[message])
    # Only parse the two formats emitted by the native adapters. Preserve other
    # diagnostics verbatim, including names with parentheses and brackets.
    for key, english, chinese in (('isolateSets', 'Isolate Select bookmark', '独立显示书签'),
                                  ('faceBookmarks', 'Face bookmark', '面书签'),
                                  ('quickSets', 'Quick set', '快速选择集')):
        heading = f'[{key}:'
        label = f'{english} skipped / 已跳过{chinese}  '
        if message.startswith(heading) and '] ' in message:
            code, _, name = message[len(heading):].partition('] ')
        elif message.startswith(label) and message.endswith(')') and '  (' in message[len(label):]:
            name, _, code = message[len(label):-1].rpartition('  (')
        else:
            continue
        label_pair = _BOOKMARK_ERRORS.get(code) if key != 'quickSets' else None
        label_pair = label_pair or _SET_ERRORS.get(code)
        reason = _t(context, *label_pair) if label_pair else code
        return _t(context, f'{english} skipped  {name} · {reason}', f'已跳过{chinese}  {name} · {reason}')
    return message


def _warnings(op, context, summary):
    warnings = list(dict.fromkeys(summary.get('warnings', [])))
    for message in warnings[:3]:
        op.report({'WARNING'}, _set_message(context, message, getattr(op, '_scene_ext', '.ma'),
                                            creating=getattr(op, 'transfer', None) == 'NATIVE'))
    if len(warnings) > 3:
        more = len(warnings) - 3
        op.report({'WARNING'}, _t(context, f'{more} more warnings', f'另有 {more} 条警告'))


class _ExportScene:
    transfer: EnumProperty(name='Transfer', items=(_DIRECT, _PATCH, _FBX), default='NATIVE', options={'SKIP_SAVE'})
    trusted: BoolProperty(name='I trust the original scene', default=False, options={'SKIP_SAVE'})
    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options={'SKIP_SAVE'})
    use_selection: BoolProperty(name='Selected Objects', default=False)

    poll = classmethod(_poll)

    def _extension(self):
        return self._scene_ext

    def invoke(self, context, event):
        self.trusted = False
        if not self.filepath:
            self.filepath = str(Path(bpy.data.filepath or 'Untitled').with_suffix(self._extension()))
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        self.layout.prop(self, 'transfer', text=_t(context, 'Method', '方式'))
        self.layout.prop(self, 'use_selection', text=_t(context, 'Selected Objects Only', '仅选中对象'))
        if self.transfer == 'PATCH':
            from axismeld.exchange.native_scene import source_name
            path = source_name(context, self.use_selection)
            self.layout.label(text=_t(context, 'Reopen original scene', '将重新读取原件'), icon='ERROR')
            if path:
                self.layout.label(text=str(path), translate=False)
            else:
                self.layout.label(text=_t(context, 'Select imported objects', '请选择原生导入的对象'))
            self.layout.prop(self, 'trusted', text=_t(context, 'I trust the original scene', '我信任此原件'))
        self.layout.label(text=_t(context, 'Existing files are kept', '不会覆盖已有文件'), icon='INFO')

    def execute(self, context):
        try:
            path = self.filepath
            if path and not Path(path).suffix:
                path += self._extension()
            destination = _path(path, context, self._scene_ext)
            if os.path.lexists(destination):
                raise FileExistsError(_t(context, 'File already exists. Choose a new name.', '文件已存在，请换一个文件名'))
            if self.transfer == 'FBX':
                summary = _export(context, destination, self.use_selection)
            else:
                if self.transfer == 'PATCH' and not self.trusted:
                    raise ValueError(_t(context, 'Confirm that you trust the original scene', '回写前请确认原件可信'))
                from axismeld.exchange import native_scene
                summary = native_scene.save(context, destination, self.use_selection, self.transfer == 'PATCH')
                _warnings(self, context, summary)
        except (OSError, ValueError, RuntimeError, AttributeError, TypeError, LookupError, ArithmeticError) as exc:
            self.report({'WARNING'}, _set_message(context, str(exc), self._scene_ext))
            return {'CANCELLED'}
        if self._scene_ext == '.max' and 'fps' in summary:
            render = context.scene.render
            if abs(render.fps / render.fps_base - summary['fps']) > 0.0001:
                self.report({'WARNING'}, _t(context, 'Check animation timing in 3ds Max',
                                            'Max 的时间线帧率不同，请检查动画时间') + f" ({summary['fps']} fps)")
        if summary.get('copied') and not (self._scene_ext == '.max' and 'patched' in summary
                                          and _max_component_count(summary)):
            self.report({'INFO'}, _t(context, 'No mapped changes. Copied original.', '映射字段未变化，已原样复制原件'))
            return {'FINISHED'}
        if 'patched' in summary:
            counts = _set_count(context, summary, self._scene_ext)
            if counts and not summary['patched']:
                message = _t(context, 'Updated in copy', '已更新副本')
            else:
                message = _t(context, 'Objects updated in copy', '已在副本中回写对象') + f"  {summary['patched']}"
            self.report({'INFO'}, message + counts)
            return {'FINISHED'}
        message = (_t(context, '3ds Max objects exported', '已导出 3ds Max 对象') if self._scene_ext == '.max'
                   else _t(context, 'Maya objects exported', '已导出 Maya 对象'))
        self.report({'INFO'}, message + f"  {summary['objects']}" + _set_count(context, summary, self._scene_ext))
        return {'FINISHED'}


class EXPORT_SCENE_OT_axismeld_export_maya(_ExportScene, bpy.types.Operator):
    bl_idname = 'export_scene.axismeld_export_maya'
    bl_label = 'Export Maya Scene'
    bl_description = 'Export through the local Maya installation without replacing existing files'
    _scene_ext = '.ma'

    filter_glob: StringProperty(default='*.ma;*.mb', options={'HIDDEN'})
    format: EnumProperty(items=(('MA', 'Maya ASCII', ''), ('MB', 'Maya Binary', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    def _extension(self):
        return '.' + self.format.lower()


class EXPORT_SCENE_OT_axismeld_export_max(_ExportScene, bpy.types.Operator):
    bl_idname = 'export_scene.axismeld_export_max'
    bl_label = 'Export 3ds Max Scene'
    bl_description = 'Export through local 3ds Max without replacing existing files'
    _scene_ext = '.max'

    filter_glob: StringProperty(default='*.max', options={'HIDDEN'})


class _ImportScene:
    transfer: EnumProperty(name='Transfer', items=(_DIRECT, _FBX), default='NATIVE', options={'SKIP_SAVE'})
    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options={'SKIP_SAVE'})
    trusted: BoolProperty(name='I trust this scene', options={'SKIP_SAVE'}, default=False)

    poll = classmethod(_poll)

    def invoke(self, context, event):
        self.trusted = False
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        self.layout.prop(self, 'transfer', text=_t(context, 'Method', '方式'))
        self.layout.label(text=_t(context, 'External files may load', '场景可能引用外部文件'), icon='ERROR')
        self.layout.prop(self, 'trusted', text=_t(context, 'I trust this scene', '我信任此场景'))

    def execute(self, context):
        if not self.trusted:
            message = (_t(context, 'Only import trusted 3ds Max scenes', '仅导入可信的 3ds Max 场景，请先确认来源')
                       if self._scene_ext == '.max' else
                       _t(context, 'Only import trusted Maya scenes', '仅导入可信的 Maya 场景，请先确认来源'))
            self.report({'WARNING'}, message)
            return {'CANCELLED'}
        try:
            source = _path(self.filepath, context, self._scene_ext)
            if not source.is_file() or not source.stat().st_size:
                raise ValueError(_t(context, 'Missing or empty scene file', '场景文件不存在或为空'))
            if self.transfer == 'NATIVE':
                from axismeld.exchange import native_scene
                summary = native_scene.load(context, source)
                _warnings(self, context, summary)
                counts = _set_count(context, summary, self._scene_ext)
                if counts:
                    message = (_t(context, '3ds Max objects imported', '已导入 3ds Max 对象') if self._scene_ext == '.max'
                               else _t(context, 'Maya objects imported', '已导入 Maya 对象'))
                    self.report({'INFO'}, message + f"  {summary['objects']}" + counts)
                return {'FINISHED'}
            with tempfile.TemporaryDirectory(prefix='axm-', ignore_cleanup_errors=True) as temp:
                work = Path(temp)
                fbx = work / 'converted.fbx'
                summary = exchange.convert(source, fbx, work)
                _import_fbx(context, fbx)
                if summary.get('unresolved_images'):
                    self.report({'WARNING'}, _t(context, 'Check unresolved relative texture links',
                                                '请检查未解析的相对贴图路径'))
        except (OSError, ValueError, RuntimeError, AttributeError, TypeError, LookupError, ArithmeticError) as exc:
            self.report({'WARNING'}, _set_message(context, str(exc), self._scene_ext))
            return {'CANCELLED'}
        return {'FINISHED'}


class IMPORT_SCENE_OT_axismeld_import_maya(_ImportScene, bpy.types.Operator):
    bl_idname = 'import_scene.axismeld_import_maya'
    bl_label = 'Import Maya Scene'
    bl_description = 'Import only trusted Maya scenes. External references may be loaded'
    bl_options = {'UNDO'}
    _scene_ext = '.ma'

    filter_glob: StringProperty(default='*.ma;*.mb', options={'HIDDEN'})


class IMPORT_SCENE_OT_axismeld_import_max(_ImportScene, bpy.types.Operator):
    bl_idname = 'import_scene.axismeld_import_max'
    bl_label = 'Import 3ds Max Scene'
    bl_description = 'Import only trusted 3ds Max scenes. External references may be loaded'
    bl_options = {'UNDO'}
    _scene_ext = '.max'

    filter_glob: StringProperty(default='*.max', options={'HIDDEN'})


def _import_menu(self, context):
    self.layout.operator('import_scene.axismeld_import_maya', text=_t(context, 'Maya Scene (.ma, .mb)', 'Maya 场景 (.ma, .mb)'),
                         translate=False)
    self.layout.operator('import_scene.axismeld_import_max', text=_t(context, '3ds Max Scene (.max)', '3ds Max 场景 (.max)'),
                         translate=False)


def _export_menu(self, context):
    for kind, label in (('MA', 'Maya ASCII (.ma)'), ('MB', 'Maya Binary (.mb)')):
        self.layout.operator('export_scene.axismeld_export_maya', text=label, translate=False).format = kind
    self.layout.operator('export_scene.axismeld_export_max', text=_t(context, '3ds Max Scene (.max)', '3ds Max 场景 (.max)'),
                         translate=False)


def register_props():
    operator = bpy.app.translations.contexts.operator_default
    bpy.app.translations.register(__name__, {'zh_HANS': {
        ('*', _DIRECT[1]): '原生直传',
        ('*', _DIRECT[2]): '由本机程序直接交换场景数据',
        ('*', _FBX[1]): 'FBX 备用',
        ('*', _FBX[2]): '使用原有 FBX 中转方式',
        ('*', _PATCH[1]): '回写到副本',
        ('*', _PATCH[2]): '重开可信原件，仅将修改过的对象写入新文件',
        (operator, 'Export Maya Scene'): '导出 Maya 场景',
        (operator, 'Import Maya Scene'): '导入 Maya 场景',
        ('*', EXPORT_SCENE_OT_axismeld_export_maya.bl_description): '通过本机 Maya 导出，不覆盖已有文件',
        ('*', IMPORT_SCENE_OT_axismeld_import_maya.bl_description): '只导入可信的 Maya 场景，可能加载外部引用',
        (operator, 'Export 3ds Max Scene'): '导出 3ds Max 场景',
        (operator, 'Import 3ds Max Scene'): '导入 3ds Max 场景',
        ('*', EXPORT_SCENE_OT_axismeld_export_max.bl_description): '通过本机 3ds Max 导出，不覆盖已有文件',
        ('*', IMPORT_SCENE_OT_axismeld_import_max.bl_description): '只导入可信的 3ds Max 场景，可能加载外部引用',
    }})
    bpy.types.TOPBAR_MT_file_import.append(_import_menu)
    bpy.types.TOPBAR_MT_file_export.append(_export_menu)


def unregister_props():
    bpy.types.TOPBAR_MT_file_import.remove(_import_menu)
    bpy.types.TOPBAR_MT_file_export.remove(_export_menu)
    bpy.app.translations.unregister(__name__)


classes = (IMPORT_SCENE_OT_axismeld_import_maya, EXPORT_SCENE_OT_axismeld_export_maya, IMPORT_SCENE_OT_axismeld_import_max, EXPORT_SCENE_OT_axismeld_export_max)
