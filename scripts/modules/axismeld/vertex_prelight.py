# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Start a confirmed, asynchronous Cycles bake to new mesh color attributes only."""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import menubar_runtime, vertex_bake_ui as presets
from .custom_axis import text

_FILTERS = {
    'DIFFUSE': {'DIRECT', 'INDIRECT', 'COLOR'},
    'COMBINED': {'DIRECT', 'INDIRECT', 'DIFFUSE', 'GLOSSY', 'TRANSMISSION', 'EMIT'},
    'AO': set(), 'EMIT': set(),
}
_ERRORS = (AttributeError, RuntimeError, ReferenceError, TypeError, ValueError, LookupError)


def _ready(context):
    try:
        if (context.scene.render.engine != 'CYCLES' or context.screen.is_animation_playing or
                context.window_manager.is_interface_locked or bpy.app.is_job_running('RENDER') or
                bpy.app.is_job_running('OBJECT_BAKE') or not bpy.ops.object.axismeld_prelight.poll()):
            return False
        objects = presets._targets(context)
        return bool(objects and all(not obj.hide_render and obj.data.users == 1 and
                                    len(obj.data.polygons) for obj in objects))
    except _ERRORS:
        return False


COMMAND_POLLS = {'color.prelight': _ready, 'color.prelight_options': _ready}


def _signature(context):
    if not _ready(context):
        raise ValueError(text(context, 'Select renderable single-user mesh objects in Cycles',
                              '请在 Cycles 中选择可渲染的单用户网格物体'))
    stamp, objects, rows, members = presets._snapshot(context)
    groups = {obj: record for record in rows for obj in members[record.token]}
    selected = {groups.get(obj.session_uid) for obj in objects}
    mixed = len(selected) > 1
    record = None if mixed else next(iter(selected))
    attributes = frozenset(a.name for obj in objects for a in obj.data.attributes)
    sizes = tuple(sorted((obj.session_uid, len(obj.data.vertices), len(obj.data.polygons),
                          len(obj.data.loops)) for obj in objects))
    stamp = (stamp, context.view_layer.as_pointer(), context.scene.frame_current_final, sizes)
    return stamp, sorted((obj.name_full for obj in objects), key=str.casefold), attributes, mixed, record


def _destination(value, used):
    base = value.strip()
    if not base or not base.isprintable() or base.startswith('.') or len(base.encode('utf8')) > 63:
        return ''
    if base not in used:
        return base
    index = 1
    while True:
        suffix = f'.{index:03d}'
        candidate = base.encode('utf8')[:63 - len(suffix)].decode('utf8', 'ignore') + suffix
        if candidate not in used:
            return candidate
        index += 1


def _enum(layout, context, op, prop, choices):
    row = layout.row(align=True)
    for key, labels in choices.items():
        row.prop_enum(op, prop, key, text=text(context, *labels), translate=False)


class MESH_OT_axismeld_vertex_prelight(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_vertex_prelight'
    bl_label = 'Vertex Prelight'
    bl_options = {'INTERNAL'}

    options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mode: EnumProperty(items=tuple((k, v[0], '') for k, v in presets._MODES.items()),
                       options={'SKIP_SAVE'})
    domain: EnumProperty(items=tuple((k, v[0], '') for k, v in presets._DOMAINS.items()),
                         options={'SKIP_SAVE'})
    output: StringProperty(options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
    override_mixed: BoolProperty(options={'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._stamp, self._objects, self._used, self._mixed, record = _signature(context)
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        if self._mixed and not self.options:
            self.report({'WARNING'}, text(context, 'Mixed presets. Use Prelight Options for a one-time override.',
                                          '选择中有不同的烘焙集，请通过预照明选项指定本次参数。'))
            return {'CANCELLED'}
        self._preset = record.name if record else ''
        self.mode = record.mode if record else 'DIFFUSE'
        self.domain = record.domain if record else 'CORNER'
        self.output = record.output if record else 'Prelight'
        self._configuration = self.options, self.mode, self.domain, self.output
        self._pages = (len(self._objects) + 4) // 5
        scale = max(.5, context.preferences.system.ui_scale)
        return context.window_manager.invoke_props_dialog(
            self, width=max(274, min(420, int(context.window.width / scale) - 36)),
            title=text(context, 'Prelight · Cycles', '预照明 · Cycles'),
            confirm_text=text(context, 'Bake to New Colors', '烘焙到新颜色层'))

    def check(self, _context):
        self.page = min(self.page, self._pages)
        return True

    def draw(self, context):
        col = self.layout
        col.use_property_decorate = False
        n = len(self._objects)
        row = col.row()
        row.label(text=text(context, f'Selected meshes · {n}', f'所选网格 · {n}'), translate=False)
        if self._pages > 1:
            row.prop(self, 'page', text=text(context, f'of {self._pages}', f'共 {self._pages} 页'),
                     translate=False)
        box = col.box().column(align=True)
        for name in self._objects[(self.page - 1) * 5:self.page * 5]:
            box.label(text=name, icon='MESH_DATA', translate=False)
        if self._preset:
            col.label(text=self._preset, icon='PRESET', translate=False)
        if self.options:
            col.label(text=text(context, 'This bake only', '仅本次烘焙'), translate=False)
            _enum(col, context, self, 'mode', presets._MODES)
            _enum(col, context, self, 'domain', presets._DOMAINS)
            col.prop(self, 'output', text=text(context, 'Base Name', '基础名称'), translate=False)
        else:
            col.label(text=' · '.join((text(context, *presets._MODES[self.mode]),
                                       text(context, *presets._DOMAINS[self.domain]))), translate=False)
        if self._mixed:
            col.prop(self, 'override_mixed', text=text(
                context, 'Use these settings across the selected sets once', '本次对不同组统一使用以上参数'),
                translate=False)
        new_name = _destination(self.output, self._used)
        if not new_name:
            col.label(text=text(context, 'Name must be visible and fit in 63 UTF-8 bytes',
                                '请填写非隐藏名称，UTF-8 长度不超过 63 字节'), icon='ERROR', translate=False)
        else:
            col.label(text=text(context, 'New float colors · ', '新建浮点颜色层 · ') + new_name,
                      icon='GROUP_VCOL', translate=False)
        col.label(text=text(context, 'Keep existing layers. Esc cancels the bake.',
                            '保留既有颜色层。Esc 可取消烘焙。'), icon='INFO', translate=False)

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(owner):
                stamp, _, used, mixed, _ = _signature(bpy.context)
                name = _destination(self.output, used)
                if (stamp != self._stamp or mixed != self._mixed or self.options != self._configuration[0] or
                        (not self.options and self._configuration[1:] != (self.mode, self.domain, self.output)) or
                        name != _destination(self.output, self._used)):
                    raise ValueError(text(context, 'Objects, frame, presets or output changed. Reopen Prelight.',
                                          '物体、帧、预设或输出名称已变化，请重新打开预照明。'))
                if not name or (mixed and not self.override_mixed):
                    raise ValueError(text(context, 'Check the new name and confirm any preset override',
                                          '请检查新名称，跨组烘焙时请明确勾选确认'))
                result = bpy.ops.object.axismeld_prelight(
                    'INVOKE_REGION_WIN', True, type=self.mode, pass_filter=_FILTERS[self.mode],
                    target='VERTEX_COLORS', save_mode='INTERNAL', use_selected_to_active=False,
                    use_clear=False, use_cage=False, axismeld_output=name,
                    axismeld_point_domain=self.domain == 'POINT')
                if 'RUNNING_MODAL' not in result:
                    raise ValueError(text(context, 'Could not start the bake', '无法启动烘焙任务'))
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (MESH_OT_axismeld_vertex_prelight,)
