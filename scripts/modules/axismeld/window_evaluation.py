# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read a viewport dependency graph without evaluating, tagging or exporting it."""

from collections import Counter
import re

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import menubar_runtime
from .commands import PRESET_NAME
from .translations import iface

KEY = 'window.evaluation_graph'
_PAGE = 9
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)
_STATS = re.compile(r'Approx (\d+) Operations, (\d+) Relations, (\d+) Outer Nodes')


def target(context, key=KEY):
    if key != KEY:
        return None
    return (context.workspace.session_uid, context.scene.session_uid,
            context.view_layer.as_pointer(), context.space_data.as_pointer())


def available(context, key=KEY):
    from bl_ui.space_axismeld_layout import is_maya_panel

    try:
        win = context.window
        if (key == KEY and win.scene == context.scene and win.view_layer == context.view_layer and
                win.screen == context.screen and win.workspace == context.workspace and
                context.area.type == 'VIEW_3D' and context.region.type == 'WINDOW' and
                context.area.spaces.active == context.space_data and is_maya_panel(context) and
                context.window_manager.keyconfigs.active.name == PRESET_NAME and
                not context.window_manager.is_interface_locked):
            return True, ''
    except _ERRORS:
        pass
    return False, 'Source window is unavailable'


def _read(context, details):
    layer = context.view_layer
    graph = layer.depsgraph
    if (not graph or graph.mode != 'VIEWPORT' or graph.scene != context.scene or
            graph.view_layer != layer):
        return '', (), ()
    raw = graph.debug_stats()
    match = _STATS.fullmatch(raw)
    totals = tuple(map(int, match.groups())) if match else ()
    # Do not count objects from scene.objects or expand instances. IDs include dependencies.
    rows = ()
    if details:
        counts = Counter(item.bl_rna.name for item in graph.ids if item)
        rows = tuple(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))
    return raw, totals, rows


def _show(context, details=False, page=0):
    source = menubar_runtime.source_token(context)
    if not source:
        return {'CANCELLED'}
    stamp = repr(target(context))
    layer = context.view_layer.name
    scene = context.scene.name
    frame = context.scene.frame_current
    raw, totals, rows = _read(context, details)
    pages = max(1, (len(rows) + _PAGE - 1) // _PAGE)
    page = min(page, pages - 1)

    def draw(self, _context):
        layout = self.layout

        def button(parent, label, icon, expand, index=0):
            op = parent.operator('graph.axismeld_graph_snapshot', text=iface(label) if label else '',
                                 icon=icon, translate=False)
            op.source, op.stamp, op.details, op.page = source, stamp, expand, index

        header = layout.row(align=True)
        header.label(text=iface('Viewport Dependency Graph'), icon='RNA', translate=False)
        button(header, '', 'FILE_REFRESH', details, page)
        layout.label(text=f'{scene}  ·  {layer}  ·  ' + iface('Frame') + f' {frame}',
                     icon='RENDERLAYERS', translate=False)
        if not raw:
            layout.label(text=iface('No viewport graph available'), icon='INFO', translate=False)
            return
        if totals:
            line = layout.row(align=True)
            for label, total in zip(('Operations', 'Relations', 'Outer Nodes'), totals):
                cell = line.box().column(align=True)
                cell.label(text=iface(label), translate=False)
                cell.label(text=f'≈ {total:,}', translate=False)
        else:
            layout.label(text=raw, translate=False)
        layout.label(text=iface('Last available graph. No forced evaluation.'), translate=False)
        if not details:
            button(layout, 'Count Data-Blocks by Type', 'LINENUMBERS_ON', True)
            return
        heading = layout.row(align=True)
        heading.label(text=iface('Graph Data-Blocks') + f'  {sum(count for _, count in rows):,}',
                      icon='OUTLINER', translate=False)
        button(heading, '', 'TRIA_UP', False)
        col = layout.column(align=True)
        for name, count in rows[page * _PAGE:(page + 1) * _PAGE]:
            line = col.split(factor=0.71)
            line.label(text=bpy.app.translations.pgettext_iface(name), translate=False)
            number = line.row()
            number.alignment = 'RIGHT'
            number.label(text=f'{count:,}', translate=False)
        if pages > 1:
            footer = layout.row(align=True)
            if page:
                button(footer, '', 'TRIA_LEFT', True, page - 1)
            footer.label(text=f'{page + 1} / {pages}', translate=False)
            if page + 1 < pages:
                button(footer, '', 'TRIA_RIGHT', True, page + 1)

    context.window_manager.popover(draw, ui_units_x=22)
    return {'FINISHED'}


def run(context, key=KEY):
    try:
        if available(context, key)[0]:
            return _show(context)
    except _ERRORS:
        pass
    return {'CANCELLED'}


class GRAPH_OT_axismeld_graph_snapshot(bpy.types.Operator):
    bl_idname = 'graph.axismeld_graph_snapshot'
    bl_label = 'Refresh Dependency Graph Statistics'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    details: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=0, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        try:
            source = menubar_runtime._from_token(context, self.source, True)
            if source:
                with menubar_runtime._override(source):
                    ctx = bpy.context
                    if available(ctx)[0] and self.stamp == repr(target(ctx)):
                        return _show(ctx, self.details, self.page)
        except _ERRORS:
            pass
        self.report({'WARNING'}, iface('Source view layer is unavailable'))
        return {'CANCELLED'}


classes = (GRAPH_OT_axismeld_graph_snapshot,)
