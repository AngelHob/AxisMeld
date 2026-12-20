# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Status-line masks use the same live 3D view as the main menu."""

from bpy.props import StringProperty
from bpy.types import Menu, Operator
from axismeld import menubar_runtime, object_picking
from axismeld.modeling_common import PICKING_PRESETS
from axismeld.translations import iface, tip


# Same order as the Maya mask selector. Names state which object types Blender can filter.
_MASKS = (
    ('ALL', 'All Objects'), ('ANIMATION', 'Armatures'), ('MESH', 'Meshes'),
    ('CURVE_SURFACE', 'Curves'), ('DEFORM', 'Deform'), ('FX', 'FX'), ('RENDERING', 'Render'),
)
_DOMAINS = (
    ('VERT', 'Vertex', 'VERTEXSEL', 'selection.vertex_mode'),
    ('EDGE', 'Edge', 'EDGESEL', 'selection.edge_mode'),
    ('FACE', 'Face', 'FACESEL', 'selection.face_mode'),
)
SUPPORTED = {'OBJECT', 'EDIT_MESH', 'EDIT_SURFACE', 'EDIT_CURVE', 'EDIT_LATTICE'}


def _current(context, source):
    if context.mode == 'OBJECT':
        return object_picking.current(source.area.spaces.active)
    if context.mode == 'EDIT_MESH':
        mask = tuple(context.tool_settings.mesh_select_mode)
        if all(mask):
            return 'MULTI'
        if mask.count(True) == 1:
            return _DOMAINS[mask.index(True)][0]
        return 'MIXED'
    return 'CONTROL'


def _caption(active):
    if active == 'CONTROL':
        return 'CVs'
    if active == 'MULTI':
        return 'Multi'
    if active == 'MIXED':
        return 'Mixed'
    for key, name, *_ in (*_MASKS, *_DOMAINS):
        if active == key:
            return name
    return 'Custom'


def _item(layout, context, token, command, label, *, checked=False, icon='NONE', hint=''):
    allowed, reason = menubar_runtime.available(context, 'command', command, token)
    row = layout.row()
    row.enabled = bool(allowed and not checked)
    op = row.operator('axismeld.menubar_execute', text=iface(label), translate=False,
                      icon='CHECKMARK' if checked else icon)
    op.kind = 'command'
    op.key = command
    op.token = token
    op.reason = reason or hint or label
    return allowed


def _reset_stamp(context, view):
    fields = object_picking.reset_fields(view)
    return repr((context.workspace.session_uid, view.as_pointer(), fields)) if fields else ''


class AXISMELD_OT_reset_pick_mask(Operator):
    bl_idname = 'axismeld.reset_pick_mask'
    bl_label = 'Reset Object Picking Defaults'
    bl_description = 'Replace the custom picking mask in this viewport. Type presets can be reapplied'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def _source(self, context):
        from .space_axismeld_layout import is_maya
        if context.mode != 'OBJECT' or not self.stamp or not is_maya(context):
            return None
        source = menubar_runtime._from_token(context, self.token, True)
        if source and self.stamp == _reset_stamp(context, source.area.spaces.active):
            return source
        return None

    def invoke(self, context, event):
        if not self._source(context):
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=iface(self.bl_label), confirm_text=iface('Reset'), translate=False)

    def draw(self, context):
        self.layout.label(text=iface('Replace this view’s custom picking mask?'), translate=False, icon='INFO')
        self.layout.label(text=iface('You can reapply type presets.'), translate=False)
        self.layout.label(text=iface('Allow every type, image empty and selection handle.'), translate=False)
        self.layout.label(text=iface('Turn off root and asset picking. Keep visibility.'),
                          translate=False)

    def execute(self, context):
        source = self._source(context)
        if not source:
            return {'CANCELLED'}
        fields = object_picking.reset_fields(source.area.spaces.active)
        with context.temp_override(area=source.area, region=source.region):
            return object_picking.reset_defaults(context, fields)


# Manual edits, in contrast to the exclusive presets in the parent menu.
_PICK_GROUPS = {
    'GEOMETRY': (('mesh', 'surf', 'meta'), 'Meshes, Surfaces, Metaballs', '网格、曲面、融球'),
    'CURVE_SURFACE': (PICKING_PRESETS['CURVE_SURFACE'][1], 'Curves, Surfaces', '曲线、曲面'),
    'DEFORM': (PICKING_PRESETS['DEFORM'][1], 'Lattices, Curves', '晶格、曲线'),
    'FX': (PICKING_PRESETS['FX'][1], 'Point Clouds, Volumes, Hair Curves', '点云、体积、毛发曲线'),
    'RENDERING': (PICKING_PRESETS['RENDERING'][1], 'Lights, Cameras', '灯光、相机'),
}


def _group_state(context, view):
    from axismeld.commands import PRESET_NAME
    from .space_axismeld_layout import is_maya
    if (not is_maya(context) or context.mode != 'OBJECT' or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
        return '', ()
    active = object_picking._read(view)
    return repr((context.workspace.session_uid, view.as_pointer(), sorted(active))), active


def _group_changes(view, kinds, active):
    fields = tuple('show_object_select_' + kind for kind in kinds)
    if not all(hasattr(view, name) for name in fields):
        return 0, ()
    count = sum(name in active for name in fields)
    enable = count != len(fields)
    changed = tuple(name for name in fields if (name in active) != enable)
    return count, () if any(view.is_property_readonly(name) for name in changed) else changed


class AXISMELD_OT_pick_group(Operator):
    bl_idname = 'axismeld.pick_group'
    bl_label = 'Toggle Picking by Group'
    bl_options = {'INTERNAL'}

    group: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context,
                  'Enable all types in this group, or disable them if all are on. Includes hidden types. '
                  'Keeps visibility and selection. Manual changes replace the previous preset restore point.',
                  '部分或全部关闭时整组开启，全部开启时整组关闭。包含已隐藏类型，保留显隐与选区。'
                  '手动更改后原预设恢复点失效。')

    def execute(self, context):
        source = menubar_runtime._from_token(context, self.token, True)
        if not source or not self.stamp or self.group not in _PICK_GROUPS:
            return {'CANCELLED'}
        view = source.area.spaces.active
        stamp, active = _group_state(context, view)
        if self.stamp != stamp:
            return {'CANCELLED'}
        _, changes = _group_changes(view, _PICK_GROUPS[self.group][0], active)
        if not changes:
            return {'CANCELLED'}
        with context.temp_override(area=source.area, region=source.region):
            written = []
            try:
                for name in changes:
                    written.append(name)
                    setattr(view, name, name not in active)
                    if getattr(view, name) == (name in active):
                        raise RuntimeError
            except (AttributeError, RuntimeError, TypeError, ValueError):
                for name in reversed(written):
                    try:
                        setattr(view, name, name in active)
                    except (AttributeError, RuntimeError, TypeError, ValueError):
                        continue
                object_picking._snapshot(context, view)
                return {'CANCELLED'}
            # Match manual changes in the native type controls, even if the user
            # toggles the same group again before reopening the preset menu.
            object_picking._snapshot(context, view)
            source.area.tag_redraw()
        return {'FINISHED'}


def _draw_groups(layout, context, source):
    from .space_axismeld_layout import _t
    view = source.area.spaces.active
    stamp, active = _group_state(context, view)
    token = menubar_runtime.source_token(context)
    if not token or not stamp:
        return
    column = layout.column()
    column.operator_context = 'EXEC_DEFAULT'
    column.label(text=_t(context, 'Picking by Group', '按组增减可拾取类型'), translate=False)
    for key, (kinds, en, zh) in _PICK_GROUPS.items():
        count, changes = _group_changes(view, kinds, active)
        icon = 'CHECKBOX_HLT' if count == len(kinds) else 'REMOVE' if count else 'CHECKBOX_DEHLT'
        row = column.row()
        row.enabled = bool(changes)
        text = f'{_t(context, en, zh)}  {count}/{len(kinds)}'
        op = row.operator('axismeld.pick_group', text=text, icon=icon, translate=False)
        op.group, op.token, op.stamp = key, token, stamp
    layout.separator()


class AXISMELD_MT_pick_types(Menu):
    bl_label = 'Object Types'

    def draw(self, context):
        source = menubar_runtime.resolve_source(context)
        if not source or context.mode != 'OBJECT':
            return
        _draw_groups(self.layout, context, source)
        # Bind native per-type controls to the actual view, never to the Top Bar space.
        from .space_view3d import VIEW3D_PT_object_type_visibility
        VIEW3D_PT_object_type_visibility.draw_ex(self, context, source.area.spaces.active, True)


class AXISMELD_MT_pick_mask(Menu):
    bl_label = 'Selection Masks'

    def draw(self, context):
        source = menubar_runtime.resolve_source(context)
        token = menubar_runtime.source_token(context)
        if not source or not token or context.mode not in SUPPORTED:
            return
        active = _current(context, source)
        layout = self.layout
        if context.mode == 'OBJECT':
            restore = None
            for key, _name in _MASKS:
                command = 'selection.pick_' + key.lower()
                label = PICKING_PRESETS[key][0]
                enabled = _item(layout, context, token, command, label, checked=key == active,
                                hint='Filter picking in this viewport. Existing selections stay selected.')
                if enabled and key == active:
                    restore = command
            if restore:
                _item(layout, context, token, restore, 'Restore Previous Mask', icon='LOOP_BACK')
            layout.menu('AXISMELD_MT_pick_types', text='Object Types', icon='FILTER')
            layout.separator()
            view = source.area.spaces.active
            layout.prop(view, 'axismeld_pick_root', text='Pick Hierarchy Root')
            if hasattr(view, 'axismeld_pick_asset'):
                layout.prop(view, 'axismeld_pick_asset', text='Pick Nearest Asset Object')
            from axismeld.commands import PRESET_NAME
            if (hasattr(view, 'axismeld_pick_image_empties') and
                    getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME):
                images = layout.row()
                images.enabled = (view.show_object_viewport_empty and view.show_object_select_empty and
                                  getattr(view, 'axismeld_show_image_empties', True))
                images.prop(view, 'axismeld_pick_image_empties', text='Pick Image Empties')
                if hasattr(view, 'axismeld_pick_spring_empties'):
                    springs = layout.row()
                    springs.enabled = view.show_object_viewport_empty and view.show_object_select_empty
                    springs.prop(view, 'axismeld_pick_spring_empties', text='Pick Spring Empties')
                if hasattr(view, 'axismeld_pick_selection_handles'):
                    handles = layout.row()
                    handles.enabled = view.axismeld_show_selection_handles
                    handles.prop(view, 'axismeld_pick_selection_handles', text='Pick Selection Handles')
            reset = layout.row()
            reset.operator_context = 'INVOKE_DEFAULT'
            stamp = _reset_stamp(context, view)
            reset.enabled = bool(stamp)
            op = reset.operator('axismeld.reset_pick_mask', icon='FILE_REFRESH')
            op.token = token
            op.stamp = stamp
            _item(layout, context, token, 'selection.parent', 'Select Parent', icon='TRIA_UP')
            _item(layout, context, token, 'selection.child', 'Select Child', icon='TRIA_DOWN')
            layout.separator()
        else:
            if context.mode == 'EDIT_MESH':
                _item(layout, context, token, 'selection.toggle_component', 'Object Mode', icon='OBJECT_DATAMODE')
            else:
                # Native context switching uses the current active edit object.
                layout.operator('object.mode_set', text='Object Mode', icon='OBJECT_DATAMODE').mode = 'OBJECT'
            layout.separator()
        if context.mode == 'OBJECT' and context.active_object and context.active_object.type in {
                'SURFACE', 'CURVE', 'LATTICE'}:
            _item(layout, context, token, 'selection.control_points', 'Edit Control Points', icon='EDITMODE_HLT')
        elif context.mode in {'OBJECT', 'EDIT_MESH'}:
            for key, name, icon, command in _DOMAINS:
                _item(layout, context, token, command, name, checked=active == key, icon=icon)
            _item(layout, context, token, 'selection.multi_component', 'Multi-Component',
                  checked=active == 'MULTI', icon='MESH_DATA')
        elif context.mode == 'EDIT_SURFACE':
            _item(layout, context, token, 'selection.surface_border', 'Surface Border', icon='SURFACE_DATA')
        else:
            layout.label(text='Control Points', icon='EDITMODE_HLT')


def draw(layout, context, source, hidden):
    if not source or context.mode not in SUPPORTED:
        return
    if 'pick_mask' not in hidden:
        cell = layout.row(align=True)
        cell.context_string_set('axismeld_help', tip('Selection Masks'))
        label = iface(_caption(_current(context, source)))
        cell.ui_units_x = 6.0 if len(label) > 10 else 5.2
        root = context.mode == 'OBJECT' and source.area.spaces.active.axismeld_pick_root
        cell.menu('AXISMELD_MT_pick_mask', text=label, translate=False,
                  icon='OUTLINER' if root else 'NONE')
    if 'selection_lock' not in hidden and context.mode in {'OBJECT', 'EDIT_MESH'}:
        wm = context.window_manager
        cell = layout.row(align=True)
        locked = wm.axismeld_transform_selection_lock
        hint = 'Unlock Selection in Transform Tools' if locked else 'Lock Selection in Transform Tools'
        cell.context_string_set('axismeld_help', tip(hint))
        cell.prop(wm, 'axismeld_transform_selection_lock', text='', toggle=True,
                  icon='RESTRICT_SELECT_ON' if locked else 'RESTRICT_SELECT_OFF')


from axismeld import trim_domain

classes = (*trim_domain.classes, AXISMELD_OT_reset_pick_mask, AXISMELD_OT_pick_group,
           AXISMELD_MT_pick_types, AXISMELD_MT_pick_mask)
