# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Status-line drafts live in one window. Only explicit Return commits a change."""
from dataclasses import dataclass, field
from itertools import count

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Menu, Operator

from axismeld import quick_component_names
from axismeld import menubar_runtime as runtime, quick_components, quick_names, quick_transform, tool_hotbox


_MODES = (
    ('ABS', 'Absolute Transform', '绝对变换', 'Abs', '绝对'),
    ('REL', 'Relative Transform', '相对变换', 'Rel', '相对'),
    ('RENAME', 'Rename', '重命名', 'Name', '改名'),
    ('SELECT', 'Select by Name', '按名称选择', 'Find', '选择'),
)
_FIELDS = ('axismeld_quick_x', 'axismeld_quick_y', 'axismeld_quick_z', 'axismeld_quick_text')
_tokens = count(1)
_windows = {}


@dataclass
class _Draft:
    identity: tuple
    token: str = field(default_factory=lambda: str(next(_tokens)))
    values: dict = field(default_factory=dict)
    components: list | None = None


def _t(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _index(context):
    value = context.workspace.get('axismeld_quick_mode', 0)
    return value if type(value) is int and 0 <= value < len(_MODES) else 0


def _state(context):
    return _windows.get(context.window.as_pointer()) if context.window else None


def _property(key):
    def read(_manager):
        draft = _state(bpy.context)
        return draft.values.get(key, '') if draft else ''

    def write(_manager, value):
        draft = _state(bpy.context)
        if draft:
            draft.values[key] = value

    # Do not truncate long pasted names into a different, potentially valid target.
    return StringProperty(name='Quick Input', get=read, set=write, options={'SKIP_SAVE'})


def reset(*_args):
    _windows.clear()


def dismiss(context):
    _windows.pop(context.window.as_pointer(), None)


def register_props():
    for key in _FIELDS:
        setattr(bpy.types.WindowManager, key, _property(key))


def unregister_props():
    reset()
    for key in _FIELDS:
        delattr(bpy.types.WindowManager, key)


def _binding(context, source_key, mode):
    """Called under the resolved 3D view, including its local visibility."""
    active = context.active_object
    key = (source_key, context.workspace.session_uid, mode, context.mode)
    if context.mode == 'EDIT_MESH' and mode in {'ABS', 'REL'}:
        targets, message = quick_components.binding(context, mode)
        return (*key, tool_hotbox.current_tool_root(context), targets), '', message
    if context.mode == 'EDIT_MESH' and mode == 'SELECT':
        target, message = quick_component_names.binding(context)
        return (*key, target), '', message
    if context.mode != 'OBJECT':
        return key, '', _t(context, 'Use Object Mode', '请在物体模式下使用')
    if mode == 'SELECT':
        return key, '', ''
    if mode == 'RENAME':
        names = tuple((obj.session_uid, obj.name) for obj in context.selected_objects)
        uid = active.session_uid if active else None
        label = active.name if active and any(k == uid for k, _ in names) else ''
        return (*key, uid, names), label, '' if names else _t(context, 'Select objects to rename', '请选择要重命名的物体')
    targets, message = quick_transform.binding(context, mode)
    return (*key, tool_hotbox.current_tool_root(context), active.session_uid if active else None, targets), '', message


def _refresh(context, mode):
    source_key = runtime.source_token(context)
    source = runtime._from_token(context, source_key, True)
    if source:
        with runtime._override(source):
            key, name, reason = _binding(context, source_key, mode)
    else:
        key, name, reason = (source_key, mode), '', _t(context, 'Open a 3D View', '请先打开三维视图')
    draft = _state(context)
    if not draft or key != draft.identity:
        window = context.window.as_pointer()
        if window not in _windows:
            live = {w.as_pointer() for w in context.window_manager.windows}
            for old in _windows.keys() - live:
                del _windows[old]
        draft = _windows[window] = _Draft(key)
        if name:
            draft.values[_FIELDS[3]] = name
    return draft, reason


def _redraw(context):
    from .space_axismeld_shelf import _redraw
    _redraw(context)


class VIEW3D_OT_axismeld_quick_mode(Operator):
    bl_idname = 'view3d.axismeld_quick_mode'
    bl_label = 'Quick Input'
    bl_options = {'INTERNAL'}
    index: IntProperty(min=0, max=len(_MODES) - 1, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return _t(context, *_MODES[properties.index][1:3])

    def execute(self, context):
        from .space_axismeld_layout import is_maya
        if not is_maya(context):
            return {'CANCELLED'}
        context.workspace['axismeld_quick_mode'] = self.index
        dismiss(context)
        _redraw(context)
        return {'FINISHED'}


def _outliner_source(context):
    from .space_axismeld_layout import is_maya
    if not is_maya(context) or context.mode != 'OBJECT':
        return ''
    layer = context.view_layer
    obj = layer.objects.active
    if not obj or not obj.select_get(view_layer=layer):
        return ''
    return repr((context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
                 context.scene.session_uid, layer.as_pointer(), obj.session_uid))


def _outliners(context):
    targets = []
    for area in context.screen.areas:
        if area.type != 'OUTLINER' or area.spaces.active.display_mode != 'VIEW_LAYER':
            continue
        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
        if not region or min(region.width, region.height) < 20 * context.preferences.system.ui_scale:
            continue
        token = repr((area.as_pointer(), area.spaces.active.as_pointer(), region.as_pointer(),
                      area.x, area.y, area.width, area.height))
        targets.append((token, area, region))
    return sorted(targets, key=lambda item: (-item[1].y - item[1].height, item[1].x))


class VIEW3D_OT_axismeld_quick_reveal(Operator):
    bl_idname = 'view3d.axismeld_quick_reveal'
    bl_label = 'Reveal Active Object in Outliner'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Expand and scroll to the active object, keeping Outliner filters',
                  '展开并滚动到活动物体，保留大纲筛选')

    def execute(self, context):
        if not self.source or self.source != _outliner_source(context):
            return {'CANCELLED'}
        for token, area, region in _outliners(context):
            if token != self.target:
                continue
            with context.temp_override(area=area, region=region):
                reveal = bpy.ops.outliner.show_active
                if reveal.poll() and 'FINISHED' in reveal('EXEC_DEFAULT', False):
                    return {'FINISHED'}
            self.report({'INFO'}, _t(context, 'Object not found in this Outliner. Check search and filters',
                                     '此大纲中未找到活动物体，请查看搜索和筛选条件'))
            break
        return {'CANCELLED'}


def _draw_reveal(layout, context):
    source = _outliner_source(context)
    targets = _outliners(context)
    label = _t(context, 'Reveal Active Object in Outliner', '在大纲中定位活动物体')
    layout.separator()
    if not source or not targets:
        row = layout.row()
        row.enabled = False
        row.label(text=label, translate=False, icon='OUTLINER')
        return
    for index, (token, area, _) in enumerate(targets, 1):
        text = label if len(targets) == 1 else f'{label} {index}  ({area.x}, {area.y})'
        op = layout.operator('view3d.axismeld_quick_reveal', text=text, translate=False, icon='OUTLINER')
        op.source, op.target = source, token


class AXISMELD_MT_quick_mode(Menu):
    bl_label = 'Quick Input'

    def draw(self, context):
        for i, (_, en, zh, *_) in enumerate(_MODES):
            if i == 2:
                self.layout.separator()
            icon = 'RADIOBUT_ON' if i == _index(context) else 'RADIOBUT_OFF'
            self.layout.operator('view3d.axismeld_quick_mode', text=_t(context, en, zh), icon=icon, translate=False).index = i
        _draw_reveal(self.layout, context)


class UI_OT_axismeld_quick_input(Operator):
    bl_idname = 'ui.axismeld_quick_input'
    bl_label = 'Quick Input'
    bl_options = {'INTERNAL', 'UNDO'}
    token: StringProperty(options={'SKIP_SAVE'})
    field: StringProperty(options={'SKIP_SAVE'})
    text: StringProperty(options={'SKIP_SAVE'})
    discard: BoolProperty(options={'SKIP_SAVE'})
    focus: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from .space_axismeld_layout import is_maya
        draft = _state(context)
        if not draft or draft.token != self.token or not is_maya(context):
            return {'CANCELLED'}
        window = context.window.as_pointer()
        if self.discard:
            _windows.pop(window, None)
            _redraw(context)
            return {'CANCELLED'}
        mode = _MODES[_index(context)][0]
        numeric = mode in ('ABS', 'REL')
        if self.field not in (_FIELDS[:3] if numeric else _FIELDS[3:]):
            return {'CANCELLED'}
        source_key = draft.identity[0]
        source = runtime._from_token(context, source_key, True)
        if not source:
            _windows.pop(window, None)
            return {'CANCELLED'}
        with runtime._override(source):
            key, _, reason = _binding(context, source_key, mode)
            if key != draft.identity or reason:
                _windows.pop(window, None)
                self.report({'WARNING'}, reason or _t(context, 'Target changed. Input discarded', '目标已改变，已放弃输入'))
                return {'CANCELLED'}
            component_name = mode == 'SELECT' and context.mode == 'EDIT_MESH'
            if self.focus:
                # Capture the initial selection once the UI has finished dispatching the click.
                # A focus event itself never commits a property or pushes an undo step.
                if (numeric or component_name) and context.mode == 'EDIT_MESH':
                    try:
                        backend = quick_component_names if component_name else quick_components
                        current = backend.snapshot(context, mode)
                        if draft.components is None or not any(draft.values.values()):
                            draft.components = current
                        elif draft.components != current:
                            raise ValueError(_t(context, 'Selection changed. Start a new entry',
                                                '选择已变化，请重新输入'))
                    except ValueError as error:
                        _windows.pop(window, None)
                        self.report({'WARNING'}, str(error))
                        _redraw(context)
                return {'CANCELLED'}
            draft.values[self.field] = self.text
            if numeric or component_name:
                try:
                    values = [draft.values.get(k, '') for k in _FIELDS[:3]]
                    if component_name:
                        changed, count = quick_component_names.apply(context, self.text, draft.components)
                        if count:
                            self.report({'INFO'}, _t(context, f'{count} components selected', f'已选中 {count} 个组件'))
                        else:
                            self.report({'WARNING'}, _t(context, 'Incomplete restoration. Undo this operation.',
                                                         '未能完全恢复，请撤销本次操作。'))
                    elif context.mode == 'EDIT_MESH':
                        changed = quick_components.apply(context, mode, values, draft.components)
                    else:
                        changed = quick_transform.apply(context, mode, values)
                except ValueError as error:
                    if isinstance(error, quick_components.SelectionChanged):
                        _windows.pop(window, None)
                        _redraw(context)
                    self.report({'WARNING'}, str(error))
                    return {'CANCELLED'}
            else:
                changed, en, zh = quick_names.apply(context, mode, self.text)
                self.report({'WARNING'} if changed is False else {'INFO'}, _t(context, en, zh))
                if changed is False:
                    return {'CANCELLED'}
        _windows.pop(window, None)
        _redraw(context)
        return {'FINISHED'} if changed else {'CANCELLED'}


def draw(row, context):
    mode, en, zh, short, compact = _MODES[_index(context)]
    draft, reason = _refresh(context, mode)
    choice = row.row(align=True)
    choice.ui_units_x = 3.55
    choice.context_string_set('axismeld_help', _t(context, en, zh))
    choice.menu('AXISMELD_MT_quick_mode', text=_t(context, short, compact), translate=False)
    fields = row.row(align=True)
    fields.enabled = not reason
    fields.context_string_set('axismeld_quick_token', draft.token)
    if mode in ('ABS', 'REL'):
        hint = _t(context, 'Q/W world position · E degrees · R scale. Tab changes axis, Enter applies to the selection',
                  'Q/W 世界坐标、E 旋转（度）、R 缩放。Tab 换轴，回车应用到所选物体')
        if mode == 'REL':
            hint = _t(context, 'Q/W offset · E degrees · R factors. Rotate and scale around the selected pivot',
                      'Q/W 偏移、E 角度、R 倍率。旋转和缩放使用所选轴心')
        if len(draft.identity) >= 4 and draft.identity[3] == 'EDIT_MESH':
            fields.context_string_set('axismeld_component_input', '1')
            if mode == 'ABS':
                hint = _t(context, 'Align each selected vertex on the entered world axes. Blank axes do not move',
                          '逐点对齐到填写的世界坐标，可能压平选区。留空轴保持原位')
            else:
                hint = _t(context, 'Q/W offset · E degrees · R factors. Enter transforms selected components',
                          'Q/W 位移、E 旋转（度）、R 缩放倍率。回车应用到所选组件')
        fields.context_string_set('axismeld_help', reason or hint)
        for axis, key in zip('XYZ', _FIELDS):
            cell = fields.row(align=True)
            cell.ui_units_x = 3.0
            cell.prop(context.window_manager, key, text=axis, translate=False)
    else:
        hint = (_t(context, 'Rename selected objects, active first. Enter to apply', '活动物体优先，回车重命名所选物体')
                if mode == 'RENAME' else _t(context, 'Select by name with * and ?. Press Enter', '支持 * 和 ?，回车按名称选择'))
        placeholder = _t(context, en, zh)
        if mode == 'SELECT' and len(draft.identity) >= 5 and draft.identity[3] == 'EDIT_MESH':
            fields.context_string_set('axismeld_component_input', '1')
            if not reason:
                placeholder = ('vtx[0:3]', 'e[0:3]', 'f[0:3]')[draft.identity[4][-1]]
                hint = _t(context, 'Current mesh and mode only. Enter selects the inclusive range or [*] for all visible',
                          '仅当前网格和选择模式。回车选取含两端的范围，用 [*] 选全部可见组件')
        fields.context_string_set('axismeld_help', reason or hint)
        fields.ui_units_x = 9.0
        fields.prop(context.window_manager, _FIELDS[3], text='', placeholder=placeholder, translate=False)


classes = (VIEW3D_OT_axismeld_quick_mode, VIEW3D_OT_axismeld_quick_reveal, AXISMELD_MT_quick_mode, UI_OT_axismeld_quick_input)
