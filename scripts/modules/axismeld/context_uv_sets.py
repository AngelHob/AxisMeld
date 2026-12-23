# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object RMB entry points for the existing viewport UV tools."""

from .uv_editor import translate as _t

EDITOR = 'context.uv_set_editor'
CHOOSE = 'context.choose_uv_set'
COMMANDS = frozenset({EDITOR, CHOOSE})
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError)
_TARGET = 'Requires an active selected mesh in Object Mode'


def available(context, command, *, cache=None):
    try:
        import bpy
        from .context_attributes import _target
        from .uv_editor import viewport

        if (command not in COMMANDS or context.region.type != 'WINDOW' or
                context.area.spaces.active != context.space_data or context.window_manager.is_interface_locked):
            return False, _TARGET
        obj = _target(context)
        if (not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.hide_select or
                obj.data.is_editmode or not all(block.is_editable and not block.library and
                                                not block.override_library for block in (obj, obj.data))):
            return False, _TARGET
        if not bpy.ops.uv.axismeld_uv_viewport.poll() or not viewport.ready(context, 'map_list'):
            return False, _t(context, 'UV tools unavailable or mesh busy', 'UV 工具不可用或网格正忙')
        if command == CHOOSE:
            if len(obj.data.uv_layers) < 2:
                return False, _t(context, 'Two or more UV sets required', '切换需要至少两个 UV 集')
            if not bpy.ops.uv.axismeld_uv_sets.poll():
                return False, _TARGET
        return True, ''
    except (ImportError, *_ERRORS):
        return False, _TARGET


def run(context, command):
    import bpy
    from . import menubar_runtime as runtime
    from .uv_editor import viewport

    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command == CHOOSE:
        return bpy.ops.uv.axismeld_choose_uv_set('INVOKE_REGION_WIN', True)
    token, stamp = runtime.source_token(context), viewport._stamp(context)
    if not token or not stamp or not runtime.resolve_source(context):
        return {'CANCELLED'}
    # The existing popup checks both values again before drawing its own controls.
    return bpy.ops.uv.axismeld_uv_viewport('INVOKE_REGION_WIN', True, action='map_list',
                                       source=token, stamp=stamp, options_only=False)


def _capture(context):
    from . import menubar_runtime as runtime
    from .uv_editor.sets import UV_OT_axismeld_uv_sets

    if not available(context, CHOOSE)[0]:
        return None
    token = runtime.source_token(context)
    obj = context.active_object
    if not token or obj not in set(context.selectable_objects):
        return None
    mesh = obj.data
    layers = mesh.uv_layers
    local = context.space_data.local_view
    # Use the toolkit's own stamp for the inner action. Keep only primitive data in the popup.
    return (token, context.workspace.session_uid, context.space_data.as_pointer(),
            local.as_pointer() if local else 0, obj.session_uid, mesh.session_uid,
            frozenset(o.session_uid for o in context.selected_objects),
            UV_OT_axismeld_uv_sets._source(context), obj.name, mesh.name, mesh.users,
            layers.active_index, tuple((uv.as_pointer(), uv.name, uv.active_render) for uv in layers))


def _classes():
    try:
        import bpy
        from bpy.props import CollectionProperty, IntProperty
    except ImportError:
        return ()

    class AXISMELD_PG_uv_choice(bpy.types.PropertyGroup):
        pass

    class UV_OT_axismeld_choose_uv_set(bpy.types.Operator):
        bl_idname = 'uv.axismeld_choose_uv_set'
        bl_label = 'Choose UV Set'
        bl_options = {'INTERNAL', 'UNDO'}

        choices: CollectionProperty(type=AXISMELD_PG_uv_choice, options={'SKIP_SAVE'})
        index: IntProperty(default=-1, options={'SKIP_SAVE'})

        def invoke(self, context, _event):
            try:
                proof = _capture(context)
            except _ERRORS:
                return {'CANCELLED'}
            if not proof:
                return {'CANCELLED'}
            self._proof = proof
            self._drawn = None
            self.choices.clear()
            for _, name, render in proof[-1]:
                self.choices.add().name = name + (_t(context, '  · Render', '  · 渲染') if render else '')
            self.index = proof[-2]
            return context.window_manager.invoke_props_dialog(
                self, width=370, title=_t(context, 'Choose UV Set', '切换 UV 集'),
                confirm_text=_t(context, 'Activate', '激活'), translate=False)

        def check(self, context):
            return True

        def draw(self, context):
            obj, mesh, users, active, layers = self._proof[-5:]
            layout = self.layout
            layout.label(text=obj, icon='OBJECT_DATA', translate=False)
            layout.label(text=mesh, icon='MESH_DATA', translate=False)
            if users > 1:
                layout.label(text=_t(context, 'All users of this mesh share the active UV set.',
                                     '共用此网格的物体将同步切换活动 UV 集。'), icon='INFO', translate=False)
            layout.template_list('UI_UL_list', 'axismeld_uv_choice', self, 'choices', self, 'index',
                                 rows=min(8, len(layers)), maxrows=10, sort_lock=True)
            self._drawn = None
            if 0 <= self.index < len(layers):
                label = (_t(context, 'Current', '当前') if self.index == active else
                         _t(context, 'Activate', '将激活'))
                layout.label(text=label + ' · ' + layers[self.index][1], icon='UV_DATA', translate=False)
                self._drawn = self.index

        def execute(self, context):
            from . import menubar_runtime as runtime

            proof = getattr(self, '_proof', None)
            if (not proof or self._drawn != self.index or self.index == proof[-2] or
                    not 0 <= self.index < len(proof[-1])):
                return {'CANCELLED'}
            try:
                source = runtime._from_token(context, proof[0], True)
                if source:
                    with runtime._override(source):
                        if _capture(bpy.context) == proof:
                            return bpy.ops.uv.axismeld_uv_sets('EXEC_REGION_WIN', False, action='active_set',
                                                          value=self.index, stamp=proof[7], all_selected=False)
            except _ERRORS:
                pass
            self.report({'WARNING'}, _t(context, 'Target or UV sets changed. Reopen the list.',
                                        '目标或 UV 集已变化，请重新打开列表。'))
            return {'CANCELLED'}

    return AXISMELD_PG_uv_choice, UV_OT_axismeld_choose_uv_set


classes = _classes()
