# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""An on-demand relationship editor for the current 3D View."""
import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

from axismeld import component_sets, menubar_runtime, pose_sets, quick_sets, set_management, set_membership
from . import space_axismeld_dock as dock, space_axismeld_menubar as bar
from .space_axismeld_layout import _t


_PAGE = 'Sets'
_LIMIT = 6
_ICONS = {'POINT': 'VERTEXSEL', 'EDGE': 'EDGESEL', 'FACE': 'FACESEL', 'MIXED': 'MESH_DATA',
          'OBJECT': 'OBJECT_DATA', 'BONE': 'BONE_DATA'}
_snapshots = {}


def _reset_page(browser, _context):
    browser.page = 0


class AXISMELD_PG_set_browser(PropertyGroup):
    query: StringProperty(options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'}, update=_reset_page)
    token: StringProperty(options={'SKIP_SAVE'})
    summary: StringProperty(options={'SKIP_SAVE'})
    page: IntProperty(default=0, min=0, options={'SKIP_SAVE'})
    detail_page: IntProperty(default=0, min=0, options={'SKIP_SAVE'})
    prior: StringProperty(options={'SKIP_SAVE'})
    expanded: BoolProperty(options={'SKIP_SAVE'})


def _key(window, area):
    return '/'.join(str(item.as_pointer()) for item in (window, window.screen, area, area.spaces.active))


def state(context):
    if not context.window or not context.area or context.area.type != 'VIEW_3D':
        return None
    return context.window_manager.axismeld_set_browsers.get(_key(context.window, context.area))


def page_rows(context, browser):
    if context.mode == 'EDIT_MESH':
        rows = component_sets.menu_rows(context)
    elif context.mode == 'POSE':
        rows = pose_sets.rows(context)
    elif context.mode == 'OBJECT':
        rows = ((token, label, 'OBJECT') for token, label, _ in quick_sets.rows(context.scene))
    else:
        return [], 0, 0
    text = browser.query.strip().casefold()
    rows = [row for row in rows if text in row[1].casefold()]
    page = max(0, min(browser.page, (len(rows) - 1) // _LIMIT))
    return rows[page * _LIMIT:(page + 1) * _LIMIT], len(rows), page


def _scope(context):
    owners = bar._set_owners(context)
    return (context.scene.session_uid, context.view_layer.as_pointer(), context.mode, owners)


def _read_snapshot(context, token):
    """Take a text-only snapshot. Every write still resolves the live set."""
    entries = []
    scope = _scope(context)
    label = set_management.find(bar._set_rows(context), token)[1]
    if context.mode == 'EDIT_MESH':
        for obj, domains, visible in component_sets.details(context, token):
            for kind, indices in domains.items():
                entries.append((obj.name, kind, len(indices), len(indices) - len(visible.get(kind, ())),
                                set_management.member_key(obj, kind)))
    elif context.mode == 'POSE':
        entries.extend(pose_sets.details(context, token))
    elif context.mode == 'OBJECT':
        selectable = set(context.selectable_objects)
        for obj in quick_sets.members(context.scene, token):
            entries.append((obj.name, 'OBJECT', 1, int(obj not in selectable), set_management.member_key(obj, 'OBJECT')))
    else:
        raise set_management.SetError('MISSING')
    total = sum(row[2] for row in entries)
    missed = sum(row[3] for row in entries)
    text = _t(context, f'{total} member' if total == 1 else f'{total} members', f'{total} 个成员')
    if missed:
        text += _t(context, f' · {missed} unavailable', f' · {missed} 个不可用')
    return text, (scope, token, label, entries)


def _inspect(context, browser, token):
    text, snapshot = _read_snapshot(context, token)
    browser.summary, browser.token, browser.detail_page = text, token, 0
    _snapshots[browser.name] = snapshot


def _clear(browser):
    _snapshots.pop(browser.name, None)
    browser.token = browser.summary = ''
    browser.detail_page = 0


def changed(context, action, token, updated):
    """Refresh an existing inspector only. Do not open it or use it to drive an edit."""
    if token:
        for key, snapshot in tuple(_snapshots.items()):
            if snapshot[1] == token:
                del _snapshots[key]
    browser = state(context)
    if browser is None or (action != 'CREATE' and browser.token != token):
        return
    _clear(browser)
    if action in {'DELETE', 'DETACH'}:
        return
    try:
        _inspect(context, browser, updated or token)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        _clear(browser)


def _open(context):
    browsers = context.window_manager.axismeld_set_browsers
    area = context.area
    if state(context) is None:
        live = {_key(window, view) for window in context.window_manager.windows
                for view in window.screen.areas if view.type == 'VIEW_3D'}
        for i in reversed(range(len(browsers))):
            if browsers[i].name not in live:
                _snapshots.pop(browsers[i].name, None)
                browsers.remove(i)
        browser = browsers.add()
        browser.name = _key(context.window, area)
        browser.prior = dock._current(area) or ''
        browser.expanded = area.spaces.active.show_region_ui
    if not dock._show(context.window, area, _PAGE):
        _close(context, state(context))
        raise set_management.SetError('MISSING')


def _close(context, browser):
    area = context.area
    sidebar = dock._sidebar(area)
    space = area.spaces.active
    key = (context.window.as_pointer(), context.screen.as_pointer(), area.as_pointer(), space.as_pointer())
    pending = dock._pending.pop(key, None)
    if pending or (sidebar and sidebar.active_panel_category == _PAGE):
        if browser.prior:
            dock._activate(area, browser.prior)
        space.show_region_ui = browser.expanded
    _snapshots.pop(browser.name, None)
    browsers = context.window_manager.axismeld_set_browsers
    browsers.remove(browsers.find(browser.name))
    area.tag_redraw()


class OBJECT_OT_axismeld_set_editor(Operator):
    """Browse selection set membership in the source view"""
    bl_idname = 'object.axismeld_set_editor'
    bl_label = 'Sets'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    owners: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=[(key, key, '') for key in
                                ('OPEN', 'CLOSE', 'INSPECT', 'PREV', 'NEXT', 'MEMBER_PREV', 'MEMBER_NEXT')],
                         default='OPEN', options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'INSPECT':
            return _t(context, 'Inspect members without changing selection', '查看成员，不改变当前选择')
        if properties.action == 'CLOSE':
            return _t(context, 'Close and restore the sidebar', '关闭并恢复原侧栏')
        if properties.action != 'OPEN':
            return _t(context, 'Change page', '翻页')
        return _t(context, 'Manage quick select sets in this view', '管理当前视窗的快速选择集')

    def execute(self, context):
        if not bar.enabled(context):
            return {'CANCELLED'}
        source = (menubar_runtime._from_token(context, self.source, True) if self.source
                  else menubar_runtime.resolve_source(context))
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                view = bpy.context
                browser = state(view)
                if self.action == 'CLOSE' and browser is not None:
                    _close(view, browser)
                elif view.mode not in {'OBJECT', 'EDIT_MESH', 'POSE'}:
                    return {'CANCELLED'}
                elif self.action == 'OPEN':
                    _open(view)
                elif browser is None:
                    return {'CANCELLED'}
                elif self.owners and self.owners != bar._set_owners(view):
                    raise set_management.SetError('MISSING')
                elif self.action == 'INSPECT':
                    _inspect(view, browser, self.token)
                else:
                    details = self.action.startswith('MEMBER_')
                    if details:
                        snapshot = _snapshots.get(browser.name)
                        if not snapshot or snapshot[:2] != (_scope(view), browser.token):
                            return {'CANCELLED'}
                        count, page = len(snapshot[3]), browser.detail_page
                    else:
                        _, count, page = page_rows(view, browser)
                    step = 1 if self.action.endswith('NEXT') else -1
                    page = max(0, min(page + step, (count - 1) // _LIMIT))
                    if details:
                        browser.detail_page = page
                    else:
                        browser.page = page
                view.area.tag_redraw()
        except set_management.SetError as error:
            self.report({'WARNING'}, _t(context, *bar._QUICK_ERRORS.get(str(error), bar._QUICK_ERRORS['DATA'])))
            return {'CANCELLED'}
        return {'FINISHED'}


_DOMAINS = {'POINT': ('Vertices', '顶点'), 'EDGE': ('Edges', '边'), 'FACE': ('Faces', '面')}
_FAILURES = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _row_owner(scene, entry):
    obj = scene.objects.get(entry[0])
    return obj if obj and set_management.member_key(obj, entry[1]) == entry[4] else None


def _checked_row(view, token, member):
    """Address a current row in one open editor. Never resolve a stale name on its own."""
    browser = state(view)
    snapshot = _snapshots.get(browser.name) if browser else None
    if (not snapshot or browser.token != token or snapshot[:2] != (_scope(view), token)
            or dock._current(view.area) != _PAGE or not bar.enabled(view)):
        raise set_management.SetError('MISSING')
    _, _, label, entries = snapshot
    rows, _, page = page_rows(view, browser)
    # Component names can have an owner suffix in the menu only.
    if (not any(record[0] == token for record in rows)
            or set_management.find(bar._set_rows(view), token)[1] != label):
        raise set_management.SetError('MISSING')
    first = browser.detail_page * _LIMIT
    current = entries[first:first + _LIMIT]
    if view.mode == 'POSE':
        # Keep invalid bone entries inspectable, but never rebind a stale row.
        if not member or tuple(entries) != pose_sets.details(view, token):
            raise set_management.SetError('MISSING')
        for entry in current:
            if entry[4] == member:
                return view.object, (entry, label, browser.detail_page, page, browser.query)
    elif all(_row_owner(view.scene, item) for item in current):
        for entry in current:
            if entry[4] == member:
                return _row_owner(view.scene, entry), (entry, label, browser.detail_page, page, browser.query)
    raise set_management.SetError('MISSING')


class OBJECT_OT_axismeld_remove_set_member(Operator):
    """Remove only the displayed row from its parent set"""
    bl_idname = 'object.axismeld_remove_set_member'
    bl_label = 'Remove from Set'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    member: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if context.mode == 'POSE':
            return _t(context, 'Remove the bone from this set only', '只从此集中移除该骨骼')
        return _t(context, 'Remove this row from this set only. Keep the objects and geometry',
                  '只从此集中移除这一行，保留场景对象与几何体')

    def _error(self, context, exc):
        message = bar._QUICK_ERRORS.get(str(exc), bar._QUICK_ERRORS['DATA'])
        self.report({'WARNING'}, _t(context, *message))
        return {'CANCELLED'}

    def invoke(self, context, event):
        source = menubar_runtime._from_token(context, self.source, True)
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                obj, self._row = _checked_row(bpy.context, self.token, self.member)
                _, kind, total, _, _ = self._row[0]
                if kind == 'BONE':
                    self._plan = pose_sets.prepare(bpy.context, self.token, self.member)
                else:
                    self._plan = set_membership.prepare(bpy.context, self.token, obj, kind)
                if self._plan.count != total:
                    raise set_management.SetError('MISSING')
        except _FAILURES as exc:
            return self._error(context, exc)
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, 'Remove from Set', '从集中移除'), width=320, translate=False,
            confirm_text=_t(context, 'Remove', '移除'))

    def draw(self, context):
        entry, parent = self._row[:2]
        name, kind, total, missed, _ = entry
        col = self.layout.column(align=True)
        col.label(text=parent, translate=False, icon='GROUP')
        col.label(text=name, translate=False, icon='BONE_DATA' if kind == 'BONE' else 'OBJECT_DATA')
        if kind in _DOMAINS:
            col.label(text=f'{_t(context, *_DOMAINS[kind])} × {total}', translate=False, icon=_ICONS[kind])
        if missed:
            col.label(text=_t(context, f'Includes {missed} unavailable', f'包含 {missed} 个不可用成员'),
                      translate=False, icon='HIDE_ON')
        message = (('Keeps the bone and animation', '保留骨骼与动画') if kind == 'BONE' else
                   ('Keeps the objects and geometry', '保留场景对象与几何体'))
        col.label(text=_t(context, *message), translate=False)

    def execute(self, context):
        plan = getattr(self, '_plan', None)
        self._plan = None
        source = menubar_runtime._from_token(context, self.source, True)
        if not plan or not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                view = bpy.context
                _, row = _checked_row(view, self.token, self.member)
                if row != self._row:
                    raise set_management.SetError('MISSING')
                if view.mode == 'POSE':
                    result = pose_sets.apply(view, self.token, self.member, plan)
                else:
                    result = set_membership.apply(view, plan)
                try:
                    changed(view, 'REMOVE', self.token, result.token)
                    browser = state(view)
                    snapshot = _snapshots.get(browser.name)
                    if snapshot:
                        browser.detail_page = max(0, min(row[2], (len(snapshot[3]) - 1) // _LIMIT))
                    view.area.tag_redraw()
                except _FAILURES:
                    self.report({'WARNING'}, _t(context, 'Set saved. Refresh the member list',
                                                '选择集改动已保存，请刷新成员列表'))
        except _FAILURES as exc:
            return self._error(context, exc)
        if result.warning:
            self.report({'WARNING'}, _t(context, 'Set saved. Cleanup incomplete. Undo to restore',
                                        '选择集改动已保存，标记清理未完成，可撤销恢复'))
        return {'FINISHED'}


def _button(row, source, action, icon, *, token='', owners='', text='', **kwargs):
    op = row.operator('object.axismeld_set_editor', icon=icon, text=text, translate=False, **kwargs)
    op.source, op.action, op.token, op.owners = source, action, token, owners


def _target(row, mode, source, owners, token, action, icon, text='', member=''):
    item = row.row(align=True)
    item.operator_context = 'EXEC_DEFAULT' if action in {'ADD', 'REMOVE', 'SELECT'} else 'INVOKE_DEFAULT'
    op = bar._set_operator(item, owners, pose=mode == 'POSE', text=text, icon=icon, translate=False)
    op.action, op.token, op.source, op.member = action, token, source, member


def _pages(layout, source, page, count, *, prefix=''):
    if count <= _LIMIT:
        return
    row = layout.row(align=True)
    prev = row.row(align=True)
    prev.enabled = page > 0
    _button(prev, source, prefix + 'PREV', 'TRIA_LEFT')
    center = row.row(align=True)
    center.alignment = 'CENTER'
    center.label(text=f'{page + 1} / {(count + _LIMIT - 1) // _LIMIT}', translate=False)
    nxt = row.row(align=True)
    nxt.enabled = (page + 1) * _LIMIT < count
    _button(nxt, source, prefix + 'NEXT', 'TRIA_RIGHT')


def _draw(layout, context, browser, source):
    owners = _scope(context)[3]
    mode = context.mode
    writable = pose_sets.writable(context) if mode == 'POSE' else quick_sets.writable(context.scene)
    col = layout.column(align=True)
    row = col.row(align=True)
    row.context_string_set('axismeld_sidebar', _PAGE)
    row.prop(browser, 'query', text='', icon='VIEWZOOM', placeholder=_t(context, 'Filter sets', '筛选选择集'))
    new = row.row(align=True)
    new.enabled = writable
    _target(new, mode, source, owners, '', 'CREATE', 'ADD')
    rows, count, page = page_rows(context, browser)
    if not count:
        col.label(text=(_t(context, 'No matching sets', '没有匹配的选择集') if browser.query.strip() else
                        _t(context, 'Select members, then click +', '选择成员后点击 + 新建')), translate=False)
    snapshot = _snapshots.get(browser.name)
    if snapshot and snapshot[:2] != (_scope(context), browser.token):
        snapshot = None
    for token, label, kind in rows:
        row = col.row(align=True)
        _button(row, source, 'INSPECT', _ICONS[kind], text=label, token=token, owners=owners,
                depress=bool(snapshot and token == browser.token))
        _target(row, mode, source, owners, token, 'SELECT', 'RESTRICT_SELECT_OFF')
        manage = row.row(align=True)
        manage.enabled = writable
        _target(manage, mode, source, owners, token, 'RENAME', 'PREFERENCES')
    _pages(col, source, page, count)
    if not snapshot:
        return
    _, token, label, entries = snapshot
    if not any(item[0] == token for item in rows):
        return
    box = layout.box()
    title = box.row(align=True)
    title.label(text=label, translate=False)
    _button(title, source, 'INSPECT', 'FILE_REFRESH', token=token, owners=owners)
    first = browser.detail_page * _LIMIT
    entries_on_page = entries[first:first + _LIMIT]
    if mode == 'POSE':
        live = pose_sets.details(context, token)
        current = tuple(entries) == live
    else:
        current = all(_row_owner(context.scene, item) for item in entries_on_page)
    if not current:
        box.label(text=_t(context, 'Refresh members', '请刷新成员列表'), translate=False, icon='INFO')
        return
    box.label(text=browser.summary, translate=False)
    controls = box.row(align=True)
    editable = writable and (mode != 'POSE' or pose_sets.editable(context, token))
    controls.enabled = editable
    _target(controls, mode, source, owners, token, 'ADD', 'ADD', _t(context, 'Add', '添加'))
    _target(controls, mode, source, owners, token, 'REMOVE', 'REMOVE', _t(context, 'Remove', '移除'))
    col = box.column(align=True)
    prior = None
    for name, kind, total, missed, key in entries_on_page:
        if kind in _DOMAINS and name != prior:
            col.label(text=name, icon='OBJECT_DATA', translate=False)
            prior = name
        row = col.row(align=True)
        text = _t(context, *_DOMAINS[kind]) if kind in _DOMAINS else name
        row.label(text=text, icon=_ICONS[kind], translate=False)
        if kind in _DOMAINS or missed:
            end = row.row(align=True)
            end.alignment = 'RIGHT'
            count = (str(total) if not missed else
                     (f'{total - missed}/{total}' if kind in _DOMAINS else ''))
            end.label(text=count, icon='HIDE_ON' if missed else 'NONE', translate=False)
        pick = row.row(align=True)
        pick.enabled = total > missed and bool(key)
        _target(pick, mode, source, owners, token, 'SELECT', 'RESTRICT_SELECT_OFF', member=key)
        remove = row.row(align=True)
        remove.enabled = len(entries) > 1 and editable and bool(key)
        remove.operator_context = 'INVOKE_DEFAULT'
        op = remove.operator('object.axismeld_remove_set_member', text='', icon='X')
        op.source, op.token, op.member = source, token, key
    _pages(box, source, browser.detail_page, len(entries), prefix='MEMBER_')


class VIEW3D_PT_axismeld_sets(Panel):
    bl_label = 'Sets'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = _PAGE
    bl_options = {'HIDE_HEADER'}

    @classmethod
    def poll(cls, context):
        return bar.enabled(context) and state(context) is not None

    def draw(self, context):
        layout = self.layout
        source = menubar_runtime.source_token(context)
        title = layout.row(align=True)
        title.label(text=_t(context, 'Quick Select Sets', '快速选择集'), translate=False)
        _button(title, source, 'CLOSE', 'X')
        if context.mode not in {'OBJECT', 'EDIT_MESH', 'POSE'}:
            layout.label(text=_t(context, 'Use Object, Pose or Mesh Edit Mode', '请切换到对象、姿态或网格编辑模式'), translate=False)
            return
        try:
            _draw(layout, context, state(context), source)
        except set_management.SetError as error:
            message = bar._QUICK_ERRORS.get(str(error), bar._QUICK_ERRORS['DATA'])
            layout.label(text=_t(context, *message), icon='ERROR', translate=False)


@bpy.app.handlers.persistent
def _invalidate(*_args):
    _snapshots.clear()
    set_membership.invalidate()
    pose_sets.invalidate()


@bpy.app.handlers.persistent
def _loaded(*_args):
    _invalidate()
    for wm in bpy.data.window_managers:
        wm.axismeld_set_browsers.clear()


def _hooks():
    handlers = bpy.app.handlers
    return ((handlers.load_post, _loaded), (handlers.undo_post, _invalidate), (handlers.redo_post, _invalidate))


def register_props():
    bpy.types.WindowManager.axismeld_set_browsers = CollectionProperty(
        type=AXISMELD_PG_set_browser, options={'HIDDEN', 'SKIP_SAVE'})
    for callbacks, func in _hooks():
        if func not in callbacks:
            callbacks.append(func)


def unregister_props():
    _invalidate()
    for callbacks, func in _hooks():
        if func in callbacks:
            callbacks.remove(func)
    del bpy.types.WindowManager.axismeld_set_browsers


classes = (AXISMELD_PG_set_browser, OBJECT_OT_axismeld_set_editor, OBJECT_OT_axismeld_remove_set_member,
           VIEW3D_PT_axismeld_sets)
