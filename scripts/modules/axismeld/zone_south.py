# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""South hotbox zone. Importing the catalog requires no Blender runtime."""

ROWS = (
    ('outliner', 'N', 'Outliner', 'zone.south.outliner'),
    ('graph_editor', 'E', 'Graph Editor', 'zone.south.graph_editor'),
    ('dope_sheet', 'SE', 'Dope Sheet', 'zone.south.dope_sheet'),
    ('hypergraph', 'S', 'Hypergraph', 'zone.south.hypergraph'),
    ('node_editor', 'SW', 'Geometry / Compositing…', 'zone.south.node_editor'),
    ('hypershade', 'W', 'Material Shader', 'zone.south.hypershade'),
    ('render_view', 'NW', 'Render Result', 'zone.south.render_view'),
    ('set_editor', 'NE', 'Selection Set Editor…', 'zone.south.set_editor'),
)
COMMANDS = frozenset(key for _, _, _, key in ROWS if key)
_SETS = 'zone.south.set_editor'
_GRAPH = 'zone.south.hypergraph'
_HIERARCHY = 'window.hypergraph_hierarchy'
_PANELS = {key: 'panel.' + suffix for suffix, _, _, key in ROWS if key and key not in {_SETS, _GRAPH}}
_MODES = {
    'panel.graph_editor': ('GRAPH_EDITOR', 'FCURVES'),
    'panel.dope_sheet': ('DOPESHEET_EDITOR', 'DOPESHEET'),
}


def available(context, key):
    if key not in COMMANDS:
        return False, 'No matching editor'
    window = getattr(context, 'window', None)
    if not window or window.parent or context.screen != window.screen or context.screen.is_temporary:
        return False, 'Requires a 3D viewport in the main window'

    if key in {_SETS, _GRAPH}:
        from bl_ui import space_axismeld_dock as dock
        if not dock.hotbox_editor_available(context):
            return False, 'Requires a 3D viewport outside modal editing'
        if key == _GRAPH:
            from . import object_graph
            return object_graph.available(context, _HIERARCHY)
        from . import hotbox_sets
        return hotbox_sets.available(context, hotbox_sets.EDITOR)

    from . import viewport_actions
    panel = _PANELS[key]
    ok, reason = viewport_actions.available(context, panel)
    if ok and panel in _MODES:
        editor, mode = _MODES[panel]
        if any(page.type == editor and page.mode != mode for page in context.area.spaces):
            return False, 'Keep the existing animation editor mode in this panel.'
    return ok, reason


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    from . import viewport_actions
    panel = _PANELS.get(key)
    if panel and panel not in _MODES:
        # Preserve the native material / image identity captured before release.
        return viewport_actions.run(context, panel)

    from bl_ui import space_axismeld_dock as dock
    mode = context.mode
    if key == _GRAPH:
        from . import object_graph
        scope = object_graph._scope(context, _HIERARCHY)

    def dispatch(ctx, _token):
        if ctx.mode != mode or not available(ctx, key)[0]:
            return {'CANCELLED'}
        if key == _GRAPH:
            if object_graph._scope(ctx, _HIERARCHY) != scope:
                return {'CANCELLED'}
            return object_graph.run(ctx, _HIERARCHY)
        if key == _SETS:
            from . import hotbox_sets
            return hotbox_sets.run(ctx, hotbox_sets.EDITOR)
        return viewport_actions.run(ctx, panel)

    return dock._after_hotbox_release(context, dispatch)
