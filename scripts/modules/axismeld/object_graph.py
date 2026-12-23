# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Browse explicit object relationships without creating a node tree or changing the scene."""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import object_relations
from .custom_axis import text
from .native_object_selection import select_peer


_MODES = {'window.hypergraph_hierarchy': 'HIERARCHY', 'window.hypergraph_connections': 'CONNECTIONS'}
_ERRORS = (ReferenceError, RuntimeError, TypeError, ValueError, AttributeError)
_SLOT_COUNT = 8
_JUMPS = (
    ('IDLE', 'Focus', ''), ('BACK', 'Back', ''), ('FORWARD', 'Forward', ''),
    ('ACTIVE', 'Active Object', ''), ('LIST', 'All Objects', ''),
    *((f'{kind}{i}', 'Browse', 'Follow this object without changing the selection')
      for kind in ('IN', 'OUT', 'FOUND') for i in range(_SLOT_COUNT)),
)
_ICONS = {
    'MESH': 'OUTLINER_OB_MESH', 'EMPTY': 'OUTLINER_OB_EMPTY', 'CAMERA': 'OUTLINER_OB_CAMERA',
    'LIGHT': 'OUTLINER_OB_LIGHT', 'ARMATURE': 'OUTLINER_OB_ARMATURE', 'CURVE': 'OUTLINER_OB_CURVE',
    'LATTICE': 'OUTLINER_OB_LATTICE', 'SURFACE': 'OUTLINER_OB_SURFACE', 'FONT': 'OUTLINER_OB_FONT',
}


def target(context, key):
    if key.removesuffix('.options') not in _MODES or context.mode != 'OBJECT':
        return None
    obj = context.active_object
    return (key, context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
            obj.session_uid if obj else 0)


def available(context, key):
    from bl_ui import space_axismeld_dock as dock
    try:
        if (not context.window or not context.area or context.area.type != 'VIEW_3D' or
                not context.region or context.region.type != 'WINDOW' or not dock.is_maya(context) or
                context.area.spaces.active != context.space_data or context.window_manager.is_interface_locked):
            return False, 'Source window is unavailable'
        if not target(context, key):
            return False, 'Use Object Mode'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_object_graph('INVOKE_REGION_WIN', True, menu_key=key)


def _scope(context, key):
    return (context.window.as_pointer(), context.area.as_pointer(), context.space_data.as_pointer(),
            target(context, key), tuple(sorted(obj.session_uid for obj in context.selected_objects)))


def _pages(count, size):
    return max(1, (count + size - 1) // size)


def _icon(graph, uid):
    return _ICONS.get(graph.types.get(uid), 'OBJECT_DATA')


class OBJECT_OT_axismeld_object_graph(bpy.types.Operator):
    bl_idname = 'object.axismeld_object_graph'
    bl_label = 'Object Relationships'
    bl_options = {'INTERNAL', 'UNDO'}

    menu_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    graph_mode: EnumProperty(items=(
        ('HIERARCHY', 'Hierarchy', 'Browse parents and children'),
        ('CONNECTIONS', 'Connections', 'Browse direct object inputs and outputs'),
    ), options={'SKIP_SAVE'})
    jump: EnumProperty(items=_JUMPS, default='IDLE', options={'SKIP_SAVE'})
    direction: EnumProperty(items=(('BOTH', 'Both', ''), ('SOURCES', 'Inputs', ''),
                                   ('TARGETS', 'Outputs', '')), options={'SKIP_SAVE'})
    query: StringProperty(options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
    extend: BoolProperty(options={'SKIP_SAVE'})
    details: BoolProperty(options={'SKIP_SAVE'})
    source_page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})
    target_page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})
    result_page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        if not available(context, self.menu_key)[0]:
            return {'CANCELLED'}
        self.graph_mode = self._kind = _MODES[self.menu_key.removesuffix('.options')]
        self._advanced = self.menu_key.endswith('.options')
        self._scope = _scope(context, self.menu_key)
        try:
            self._graph = graph = object_relations.snapshot(context, self._kind)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        if not graph.names:
            self.report({'INFO'}, text(context, 'This view layer is empty', '当前视图层中没有物体'))
            return {'CANCELLED'}
        self._active = self._scope[3][-1]
        self._focus = self._active if self._active in graph.names else 0
        self._list = self._advanced or not self._focus
        self._path = [(self._focus, '')]
        self._cursor = 0
        self._all = tuple(graph.names)
        self._found = self._all
        self._query = ''
        self._buttons = {}
        scale = max(.5, context.preferences.system.ui_scale)
        width = max(260, min(880, int(context.window.width / scale) - 56))
        height = int(context.window.height / scale)
        self._stack = width < 610
        self._rows = max(1, min(_SLOT_COUNT, (height - (388 if self._stack else 285)) //
                                (86 if self._stack else 44)))
        self._result_count = max(1, min(_SLOT_COUNT, (height - 288) // 27))
        title = text(context, 'Hypergraph', '超图')
        return context.window_manager.invoke_props_dialog(
            self, width=width, title=title, confirm_text=text(context, 'Select', '选中'))

    def _browse(self, uid, detail):
        if uid != self._focus:
            del self._path[self._cursor + 1:]
            self._path.append((uid, detail))
            self._path = self._path[-100:]
            self._cursor = len(self._path) - 1
        else:
            self._path[self._cursor] = uid, detail
        self._focus = uid
        self._list = False
        self._query = self.query = ''
        self._found = self._all
        self.source_page = self.target_page = self.result_page = 1

    def _switch_graph(self, context):
        # Keep menu_key as the original invocation identity, including its options suffix.
        changed = text(context, 'The source view or objects changed. Reopen the browser.',
                       '来源视图或物体已改变，请重新打开超图')
        try:
            if _scope(context, self.menu_key) != self._scope:
                raise ValueError(changed)
            graph = object_relations.snapshot(context, self.graph_mode)
            if graph.names != self._graph.names or graph.types != self._graph.types:
                raise ValueError(changed)
        except _ERRORS as exc:
            self.graph_mode = self._kind
            self.report({'WARNING'}, str(exc) if isinstance(exc, ValueError) else changed)
            return

        self._kind = self.graph_mode
        self._graph = graph
        # Names and their sort order match. Keep search, page and focus history,
        # but a path taken in the other graph no longer describes a visible edge.
        self._path = [(uid, '') for uid, _detail in self._path]
        self._buttons.clear()
        self.source_page = self.target_page = 1

    def check(self, context):
        action = self.jump
        self.jump = 'IDLE'
        if self.graph_mode != self._kind:
            self._switch_graph(context)
            action = 'IDLE'
        if action in self._buttons:
            self._browse(*self._buttons[action])
        elif action == 'ACTIVE' and self._active in self._graph.names:
            self._browse(self._active, '')
        elif action == 'LIST':
            self._list = not self._list or not self._focus
            self._query = self.query = ''
            self._found = self._all
            self.result_page = 1
        elif action in {'BACK', 'FORWARD'}:
            pos = self._cursor + (-1 if action == 'BACK' else 1)
            if 0 <= pos < len(self._path):
                self._cursor = pos
                self._focus = self._path[pos][0]
                self._query = self.query = ''
                self._found = self._all
                self._list = not self._focus
                self.source_page = self.target_page = self.result_page = 1
        query = self.query.strip().casefold()
        if query != self._query:
            self._query = query
            self._found = tuple(k for k, v in self._graph.names.items()
                                if query in v.casefold()) if query else self._all
            self.result_page = 1
        self.result_page = min(self.result_page, _pages(len(self._found), self._result_count))
        for prop, rows in (('source_page', self._graph.sources), ('target_page', self._graph.destinations)):
            setattr(self, prop, min(getattr(self, prop), _pages(len(rows.get(self._focus, ())), self._rows)))
        return True

    def _nav(self, row, action, label, icon, enabled=True):
        cell = row.row(align=True)
        cell.enabled = enabled
        cell.prop_enum(self, 'jump', action, text=label, icon=icon, translate=False)

    def _directions(self, context, layout):
        row = layout.row(align=True)
        hierarchy = self._kind == 'HIERARCHY'
        source = text(context, 'Parent', '父级') if hierarchy else text(context, 'Inputs', '输入')
        target_label = text(context, 'Children', '子级') if hierarchy else text(context, 'Outputs', '输出')
        for value, label in (('SOURCES', source), ('BOTH', text(context, 'Both', '两侧')),
                             ('TARGETS', target_label)):
            row.prop_enum(self, 'direction', value, text=label, translate=False)

    def _select_button(self, parent, slot, uid, detail=''):
        self._buttons[slot] = uid, detail
        parent.prop_enum(self, 'jump', slot, text=self._graph.names[uid],
                         icon=_icon(self._graph, uid), translate=False)

    def _page(self, context, parent, prop, count, size):
        pages = _pages(count, size)
        if pages > 1:
            parent.prop(self, prop, text=text(context, f'Page of {pages}', f'共 {pages} 页'), translate=False)
        offset = (getattr(self, prop) - 1) * size
        return slice(offset, offset + size)

    def _list_view(self, context, layout):
        box = layout.box()
        n = len(self._found)
        box.label(text=text(context, f'View layer · {n} objects', f'视图层 · {n} 个物体'), translate=False)
        page = self._page(context, box, 'result_page', n, self._result_count)
        for i, uid in enumerate(self._found[page]):
            self._select_button(box, f'FOUND{i}', uid)
        if not n:
            box.label(text=text(context, 'No matching objects', '没有匹配的物体'), translate=False, icon='INFO')

    def _neighbors(self, context, layout, up):
        box = layout.box()
        graph = self._graph
        uid = self._focus
        links = (graph.sources if up else graph.destinations)[uid]
        if self._kind == 'HIERARCHY':
            title = text(context, 'Parent', '父级') if up else text(context, 'Children', '子级')
        else:
            title = text(context, 'Inputs', '输入') if up else text(context, 'Outputs', '输出')
        box.label(text=f'{title}  ·  {len(links)}', translate=False)
        page = self._page(context, box, 'source_page' if up else 'target_page', len(links), self._rows)
        if not links:
            box.label(text=text(context, 'None', '无'), translate=False)
        for i, edge in enumerate(links[page]):
            col = box.column(align=True)
            source, destination = (edge.uid, uid) if up else (uid, edge.uid)
            detail = f'{graph.names[source]} → {graph.names[destination]}\n{edge.detail}'
            self._select_button(col, ('IN' if up else 'OUT') + str(i), edge.uid, detail)
            if self._kind != 'HIERARCHY':
                col.label(text=edge.label, translate=False)

    def _graph_view(self, context, layout):
        if not self._advanced:
            self._directions(context, layout)
        row = layout.column(align=True) if self._stack else layout.row(align=True)
        arrow = 'TRIA_DOWN' if self._stack else 'TRIA_RIGHT'
        if self.direction != 'TARGETS':
            self._neighbors(context, row, True)
            row.label(text='', icon=arrow)
        center = row.box()
        center.label(text=text(context, 'Current Object', '当前物体'), translate=False)
        center.label(text=self._graph.names[self._focus], icon=_icon(self._graph, self._focus), translate=False)
        if self.direction != 'SOURCES':
            row.label(text='', icon=arrow)
            self._neighbors(context, row, False)
        detail = self._path[self._cursor][1]
        if detail:
            lines = detail.splitlines()
            line = layout.row(align=True)
            line.label(text=lines[0], icon='LINKED', translate=False)
            if len(lines) > 1:
                line.prop(self, 'details', text=text(context, 'Details', '详情'), toggle=True, translate=False)
                if self.details:
                    for item in lines[1:]:
                        layout.label(text=item, translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_decorate = False
        self._buttons = {}
        nav = layout.row(align=True)
        self._nav(nav, 'BACK', '', 'BACK', self._cursor > 0)
        self._nav(nav, 'FORWARD', '', 'FORWARD', self._cursor + 1 < len(self._path))
        self._nav(nav, 'ACTIVE', text(context, 'Active', '活动项'), 'OBJECT_DATA',
                  self._active in self._graph.names)
        browsing = self._list or bool(self._query)
        title = text(context, 'Back to Graph', '返回关系图') if browsing and self._focus else text(
            context, 'All Objects', '全部物体')
        self._nav(nav, 'LIST', title, 'OUTLINER', not browsing or bool(self._focus))
        search = layout.row(align=True)
        modes = search.row(align=True)
        modes.alignment = 'LEFT'
        modes.prop_enum(self, 'graph_mode', 'HIERARCHY', icon='OUTLINER', translate=False,
                        text='' if self._stack else text(context, 'Hierarchy', '层级'))
        modes.prop_enum(self, 'graph_mode', 'CONNECTIONS', icon='NODETREE', translate=False,
                        text='' if self._stack else text(context, 'Connections', '连接'))
        search.prop(self, 'query', text='', icon='VIEWZOOM',
                    placeholder=text(context, 'Find an object in this view layer', '在当前视图层查找物体'))
        if self._advanced:
            self._directions(context, layout)
        if browsing:
            self._list_view(context, layout)
        else:
            self._graph_view(context, layout)
        layout.separator()
        layout.prop(self, 'extend', text=text(context, 'Add to Selection', '添加到现有选择'), translate=False)
        if self._focus and not browsing:
            layout.label(text=text(context, 'Select  ', '选中  ') + self._graph.names[self._focus],
                         icon='RESTRICT_SELECT_OFF', translate=False)
        else:
            layout.label(text=text(context, 'Choose a starting object', '先选择一个起始物体'),
                         icon='INFO', translate=False)

    def execute(self, context):
        try:
            if (not getattr(self, '_focus', 0) or self._list or self._query or
                    not available(context, self.menu_key)[0] or
                    _scope(context, self.menu_key) != self._scope):
                self.report({'WARNING'}, text(context, 'Choose an object in the original view and selection',
                                              '请在原视图和原选区中选择一个物体'))
                return {'CANCELLED'}
            if self.graph_mode != self._kind or object_relations.snapshot(context, self._kind) != self._graph:
                self.report({'WARNING'}, text(context, 'Object relationships changed. Reopen the browser.',
                                              '物体关系已改变，请重新打开超图'))
                return {'CANCELLED'}
            selectable = set(context.selectable_objects)
            peer = next((obj for obj in selectable if obj.session_uid == self._focus), None)
            if (not peer or peer.name_full != self._graph.names[self._focus] or peer.mode != 'OBJECT' or
                    not peer.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                    not select_peer(context, context.active_object, peer, selectable,
                                    extend=self.extend, require_active=False)):
                self.report({'WARNING'}, text(context, 'The object changed or cannot be selected in this view',
                                              '物体已变化或无法在当前视图中选中'))
                return {'CANCELLED'}
            return {'FINISHED'}
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'The source view changed', '来源视图已改变'))
            return {'CANCELLED'}


classes = (OBJECT_OT_axismeld_object_graph,)
