# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-way sync of visible transform F-Curve selection from a Channel Box."""

import bpy
from axismeld import channel_actions
from bpy_extras.anim_utils import action_get_channelbag_for_slot
from . import space_axismeld_channel_ticks as ticks


_sessions = {}


def reset():
    _sessions.clear()
    ticks.reset()


def _source(context):
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid, context.view_layer.name)


def _graph(context):
    # Selection belongs to the Action and would also appear in another open graph.
    found = None
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != 'GRAPH_EDITOR' or area.spaces.active.mode != 'FCURVES':
                continue
            if found:
                return None
            if window != context.window:
                # The regular Graph Editor command creates a separate child window.
                # Only accept a child of this layout, never a second independent main window.
                root = context.window.parent or context.window
                if ((window.parent or window) != root or window.screen.is_temporary or
                        window.workspace != context.workspace or window.scene != context.scene or
                        window.view_layer != context.view_layer):
                    return None
            region = next((r for r in area.regions if r.type == 'WINDOW' and r.width > 1 and r.height > 1), None)
            if region:
                identity = (window.as_pointer(), window.screen.session_uid, area.as_pointer(),
                            area.spaces.active.as_pointer(), region.as_pointer())
                found = (area, region, identity, window)
    return found


def _curves(context, area, region, target, window):
    owner = context.active_object
    data = owner.animation_data
    if not data or data.use_tweak_mode or not data.action or not data.action_slot:
        return None
    action = data.action
    if (any(id_.library or id_.override_library or not id_.is_editable for id_ in (owner, action)) or
            tuple(data.action_slot.users()) != (owner,) or channel_actions._shared_nla_slot(data) or
            channel_actions._shared_constraint_slot(owner, data) or
            len(action.layers) != 1 or len(action.layers[0].strips) != 1):
        return None
    bag = action_get_channelbag_for_slot(action, data.action_slot)
    if not bag:
        return None

    paths = {(target.path_from_id(path) if target != owner else path, index): 1 << row
             for row, (path, index) in enumerate(channel_actions.rows(target))}
    candidates = {fc.as_pointer(): paths[fc.data_path, fc.array_index] for fc in bag.fcurves
                  if (fc.data_path, fc.array_index) in paths and not fc.hide and not fc.lock
                  and not (fc.group and fc.group.lock) and not fc.is_property_readonly('select')}
    if not candidates:
        return None
    with context.temp_override(window=window, area=area, region=region):
        if context.active_object != owner:
            return None
        visible = tuple(context.visible_fcurves or ())
        curves = {fc.as_pointer(): fc for fc in context.editable_fcurves or ()
                  if fc.as_pointer() in candidates}
    if not curves:
        return None
    # Include the rest of the visible selection in the restore guard, never in the write set.
    identity = (action.session_uid, data.action_slot_handle, bag.as_pointer(),
                tuple((ptr, candidates[ptr]) for ptr in curves),
                frozenset(fc.as_pointer() for fc in visible if fc.select and fc.as_pointer() not in curves))
    return identity, curves, candidates


def _select(area, curves, before, after):
    changed = []
    try:
        for ptr in before ^ after:
            curves[ptr].select = ptr in after
            changed.append(ptr)
    except (AttributeError, TypeError, ValueError, RuntimeError, ReferenceError):
        for ptr in changed:
            curves[ptr].select = ptr in before
        raise
    if changed:
        area.tag_redraw()


def sync(context, token, mask):
    ticks.changed(context, token)
    _sync_graph(context, token, mask)


def _sync_graph(context, token, mask):
    from .space_axismeld_dock import _target
    session = _sessions.get(_source(context))
    if session is None:
        return
    if session.get('manual') == token and mask:
        return
    session.pop('manual', None)
    previous = session.pop('selection', None)
    if not mask and not previous:
        return
    try:
        graph = _graph(context)
        if not graph or graph[2] != session['graph']:
            if mask:
                session['manual'] = token
            return
        area, region, _, window = graph
        result = _curves(context, area, region, _target(context), window)
        if not result:
            if mask and previous:
                session['manual'] = token
            return
        identity, curves, bits = result
        current = frozenset(ptr for ptr, fc in curves.items() if fc.select)
        stamp = (token, identity)
        owned = previous and previous[0] == stamp and previous[2] == current
        if not mask:
            if owned:
                _select(area, curves, current, previous[1])
            return
        if previous and previous[0][0] == token and not owned:
            # A graph edit or a new Action has priority until the highlight is cleared.
            session['manual'] = token
            return
        desired = frozenset(ptr for ptr in curves if bits[ptr] & mask)
        _select(area, curves, current, desired)
        session['selection'] = stamp, previous[1] if owned else current, desired
    except (AttributeError, TypeError, ValueError, RuntimeError, ReferenceError):
        # A disappearing editor must never interrupt the original row selection.
        return


class ANIM_OT_axismeld_channel_graph_sync(bpy.types.Operator):
    bl_idname = 'anim.axismeld_channel_graph_sync'
    bl_label = 'Sync Active Action Transform Curve Selection'
    bl_options = {'INTERNAL'}

    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    enable: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context,
                  'Keep one Graph Editor in this window or its child. Sync visible, editable transform curve selection '
                  'in the active object or bone’s unshared action slot. Keyframe selection is unchanged',
                  '本窗口或其子窗口中只打开一个曲线图编辑器。同步活动物体或骨骼当前独享动作槽中可见、可编辑的变换曲线选择，保留关键帧选择')

    def execute(self, context):
        from .space_axismeld_dock import _channel_token, _channel_view
        token = _channel_token(context)
        if not token:
            return {'CANCELLED'}
        source = _source(context)
        graph = _graph(context)
        if self.enable == (source in _sessions) or self.source != repr((token, graph and graph[2])):
            return {'CANCELLED'}
        if self.enable:
            if not graph:
                return {'CANCELLED'}
            if len(_sessions) >= 64:
                _sessions.pop(next(iter(_sessions)))
            _sessions[source] = {'graph': graph[2]}
            _sync_graph(context, token, _channel_view(context, token)[2])
        else:
            _sync_graph(context, token, 0)
            _sessions.pop(source, None)
        context.area.tag_redraw()
        return {'FINISHED'}


def draw(layout, context, token):
    from .space_axismeld_layout import _t
    graph = _graph(context)
    session = _sessions.get(_source(context))
    active = session is not None
    text = _t(context, 'Sync Active Action Transform Curve Selection', '在曲线图编辑器中同步选择')
    if active and (not graph or session['graph'] != graph[2] or session.get('manual') == token):
        text += _t(context, ' (Paused)', '（暂停）')
    row = layout.row()
    row.enabled = active or bool(graph)
    op = row.operator(ANIM_OT_axismeld_channel_graph_sync.bl_idname, text=text, translate=False,
                      icon='CHECKBOX_HLT' if active else 'CHECKBOX_DEHLT')
    op.source, op.enable = repr((token, graph and graph[2])), not active
    ticks.draw(layout, context, token)


classes = (ANIM_OT_axismeld_channel_graph_sync, *ticks.classes)
