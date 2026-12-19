# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Status-line masks use the same live 3D view as the main menu."""

from bpy.types import Menu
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


class AXISMELD_MT_pick_types(Menu):
    bl_label = 'Object Types'

    def draw(self, context):
        source = menubar_runtime.resolve_source(context)
        if not source or context.mode != 'OBJECT':
            return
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
                if hasattr(view, 'axismeld_pick_selection_handles'):
                    handles = layout.row()
                    handles.enabled = view.axismeld_show_selection_handles
                    handles.prop(view, 'axismeld_pick_selection_handles', text='Pick Selection Handles')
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
        cell.context_string_set('axismeld_help', tip('Lock Selection in Transform Tools'))
        cell.prop(wm, 'axismeld_transform_selection_lock', text='', toggle=True,
                  icon='RESTRICT_SELECT_ON' if wm.axismeld_transform_selection_lock else 'RESTRICT_SELECT_OFF')


classes = (AXISMELD_MT_pick_types, AXISMELD_MT_pick_mask)
