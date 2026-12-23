# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit, paged transform-driver queries. No RNA references survive a query."""

from itertools import count
from time import monotonic
from typing import NamedTuple

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from axismeld import channel_actions, connection_editor
from axismeld.native_object_selection import select_peer as _select
from axismeld.translations import iface
from .space_axismeld_channel_controls import row_label, settings
from .space_axismeld_channel_host import host_region, source_area, source_view
from .space_axismeld_layout import _t

_PAGE = 4
_results = {}
_reveal = {}
_serial = count(1)


class _Link(NamedTuple):
    peer: int
    name: str
    local: tuple
    remote: tuple
    curve: int


def reset():
    _results.clear()
    _reveal.clear()


def take_reveal(ctx, token):
    """Only the next Channel Box layout may reveal a successful jump."""
    if not _reveal or not ctx.region or ctx.region != host_region(ctx.area):
        return None
    request = _reveal.pop(_view(ctx), None)
    if not request or not token or ctx.mode != 'OBJECT':
        return None
    origin, index, expires = request
    if monotonic() > expires or origin != _source(ctx, token):
        return None
    from . import space_axismeld_dock as dock
    if dock._channel_selection.get(token) == (1 << index, index):
        return index
    return None


def _view(ctx):
    return ctx.window.as_pointer(), ctx.area.as_pointer(), ctx.space_data.as_pointer()


def _source(ctx, token):
    area = source_area(ctx)
    origin = (area.as_pointer(), area.spaces.active.as_pointer()) if area else None
    return (token, ctx.workspace.session_uid, ctx.view_layer.as_pointer(), ctx.active_object.name_full, origin)


def _links(owner, active):
    data = owner.animation_data
    if not data:
        return
    rows = channel_actions.rows(owner)
    for curve in data.drivers:
        target = curve.data_path, curve.array_index
        if target not in rows:
            continue
        item = connection_editor._driver_input(curve)
        if not item:
            continue
        source = curve.driver.variables[0].targets[0].id
        if source == owner or (owner != active and source != active):
            continue
        field = connection_editor._AXES[item[2]]
        if field not in channel_actions.rows(source):
            continue
        if owner == active:
            yield _Link(source.session_uid, source.name_full, target, field, curve.as_pointer())
        else:
            yield _Link(owner.session_uid, owner.name_full, field, target, curve.as_pointer())


def _current(ctx, token):
    from . import space_axismeld_dock as dock
    return (ctx.mode == 'OBJECT' and token and token == dock._channel_token(ctx) and
            token not in dock._scrub_preview and ctx.area.spaces.active == ctx.space_data and
            ctx.view_layer.objects.active == ctx.active_object and not ctx.window_manager.is_interface_locked)


def _lookup(ctx, token, stamp):
    result = _results.get(_view(ctx))
    if result and result[0] == _source(ctx, token) and result[1] == stamp:
        return result
    return None


class UI_OT_axismeld_find_channel_links(bpy.types.Operator):
    bl_idname = 'ui.axismeld_find_channel_links'
    bl_label = 'Find Transform Drivers'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'SKIP_SAVE'})
    stamp: StringProperty(options={'SKIP_SAVE'})
    output: BoolProperty(options={'SKIP_SAVE'})
    page: IntProperty(default=-1, min=-1, options={'SKIP_SAVE'})

    def execute(self, context):
        if not _current(context, self.token):
            return {'CANCELLED'}
        if self.page >= 0:
            result = _lookup(context, self.token, self.stamp)
            if not result or self.page * _PAGE >= len(result[2][self.output]):
                return {'CANCELLED'}
            result[3][self.output] = self.page
        else:
            active = context.active_object
            inputs = list(_links(active, active))
            outside = {link.peer for link in inputs}
            outputs = []
            for obj in context.view_layer.objects:
                if obj == active:
                    continue
                if outside:
                    outside.discard(obj.session_uid)
                outputs.extend(_links(obj, active))
            rows = [link for link in inputs if link.peer not in outside], outputs
            key = _view(context)
            _results.pop(key, None)
            if len(_results) >= 8:
                _results.pop(next(iter(_results)))
            _results[key] = _source(context, self.token), str(next(_serial)), rows, [0, 0]
        context.area.tag_redraw()
        return {'FINISHED'}


class UI_OT_axismeld_follow_channel_link(bpy.types.Operator):
    bl_idname = 'ui.axismeld_follow_channel_link'
    bl_label = 'Select Connected Object'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'SKIP_SAVE'})
    stamp: StringProperty(options={'SKIP_SAVE'})
    output: BoolProperty(options={'SKIP_SAVE'})
    index: IntProperty(default=-1, min=-1, options={'SKIP_SAVE'})
    hint: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return properties.hint

    def execute(self, context):
        from . import space_axismeld_dock as dock
        if not _current(context, self.token):
            return {'CANCELLED'}
        result = _lookup(context, self.token, self.stamp)
        if (not result or not 0 <= self.index < len(result[2][self.output]) or
                result[3][self.output] != self.index // _PAGE):
            return {'CANCELLED'}
        link = result[2][self.output][self.index]
        active = context.active_object
        with source_view(context) as area:
            if not area or context.active_object != active:
                return {'CANCELLED'}
            selectable = set(context.selectable_objects)
            peer = next((obj for obj in selectable if obj.session_uid == link.peer), None)
            if (not peer or peer.mode != 'OBJECT' or peer.hide_select or
                    not peer.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
                self.report({'WARNING'}, _t(context, 'Connected object is not selectable in this view',
                                           '对端物体在当前视图不可选'))
                return {'CANCELLED'}
            if link not in _links(peer if self.output else active, active):
                self.report({'WARNING'}, _t(context, 'Driver changed. Refresh links.', '驱动已变化，请刷新连接。'))
                return {'CANCELLED'}
            if not _select(context, active, peer, selectable):
                self.report({'WARNING'}, _t(context, 'Selection cannot be replaced safely', '当前选择无法安全替换'))
                return {'CANCELLED'}
        token = dock._channel_token(context)
        index = channel_actions.rows(peer).index(link.remote)
        bit = 1 << index
        dock._scrub_targets.pop(self.token, None)
        dock._scrub_targets.pop(token, None)
        if token and dock._channel_view(context, token)[1] & bit:
            if len(dock._channel_selection) >= 64 and token not in dock._channel_selection:
                oldest = next(iter(dock._channel_selection))
                dock._channel_selection.pop(oldest)
                dock._scrub_targets.pop(oldest, None)
            # Navigation must not change animation curve selection or arm a batch scrub.
            dock._channel_selection[token] = bit, index
            # Never carry an undrawn request across a long absence from this tab.
            key = _view(context)
            _reveal.pop(key, None)
            if len(_reveal) >= 8:
                _reveal.pop(next(iter(_reveal)))
            _reveal[key] = _source(context, token), index, monotonic() + 1.0
        else:
            self.report({'INFO'}, _t(context, 'Object selected. Channel hidden by filter.',
                                    '已选中物体，对应通道被筛选条件隐藏。'))
        _results.pop(_view(context), None)
        context.area.tag_redraw()
        return {'FINISHED'}


def _name(field, mode):
    path, index = field
    name = {'location': 'Translate', 'rotation_euler': 'Rotate', 'scale': 'Scale'}[path]
    label, translate = row_label(mode, name, 'XYZ'[index], True)
    return iface(label) if translate else label


def draw(layout, context, token):
    if context.mode != 'OBJECT' or not token:
        return
    header, body = layout.panel('AXISMELD_PT_channel_drivers', default_closed=True)
    header.label(text=_t(context, 'Transform Drivers', '变换驱动'), icon='DRIVER', translate=False)
    if body is not None:
        _draw_links(body.column(align=True), context, token)


def _draw_links(col, context, token):
    key = _view(context)
    result = _results.get(key)
    if result and result[0] != _source(context, token):
        _results.pop(key)
        result = None
    col.operator_context = 'EXEC_REGION_WIN'
    label = (_t(context, 'Refresh Links', '刷新连接') if result else
             _t(context, 'Find Inputs / Outputs', '查找输入与输出'))
    col.operator('ui.axismeld_find_channel_links', text=label, translate=False, icon='FILE_REFRESH').token = token
    if not result:
        return
    _, stamp, groups, pages = result
    names = settings(context).names
    for output, links in enumerate(groups):
        title = _t(context, 'Outputs', '输出') if output else _t(context, 'Inputs', '输入')
        page = pages[output]
        total = (len(links) + _PAGE - 1) // _PAGE
        row = col.row(align=True)
        row.label(text=f'{title} ({len(links)})', translate=False)
        if total > 1:
            row.label(text=f'{page + 1}/{total}', translate=False)
            for step, icon in ((-1, 'TRIA_LEFT'), (1, 'TRIA_RIGHT')):
                cell = row.row(align=True)
                cell.enabled = 0 <= page + step < total
                op = cell.operator('ui.axismeld_find_channel_links', text='', icon=icon)
                op.token, op.stamp, op.output, op.page = token, stamp, bool(output), page + step
        start = page * _PAGE
        for index in range(start, min(len(links), start + _PAGE)):
            link = links[index]
            local, remote = _name(link.local, names), _name(link.remote, names)
            arrow = '→' if output else '←'
            label = f'{local} {arrow} {remote} · {link.name}'
            op = col.operator('ui.axismeld_follow_channel_link', text=label, translate=False)
            op.token, op.stamp, op.output, op.index = token, stamp, bool(output), index
            op.hint = (_t(context, 'Select only the connected object and highlight its visible channel',
                          '仅选中对端物体并高亮对应的可见通道') +
                       f'\n{context.active_object.name_full} · {local} {arrow} {link.name} · {remote}')


class VIEW3D_MT_axismeld_transform_drivers(bpy.types.Menu):
    bl_label = 'Transform Drivers'

    def draw(self, context):
        from . import space_axismeld_dock as dock
        token = dock._channel_token(context)
        if _current(context, token):
            _draw_links(self.layout, context, token)


classes = (UI_OT_axismeld_find_channel_links, UI_OT_axismeld_follow_channel_link,
           VIEW3D_MT_axismeld_transform_drivers)
