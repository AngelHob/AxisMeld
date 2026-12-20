# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""An optional, short page of local component coordinates inside the upper Channel Box."""

from dataclasses import dataclass
from itertools import count

import bpy
from bpy.props import EnumProperty, FloatVectorProperty, IntProperty, StringProperty
from bpy.types import Operator

from .space_axismeld_layout import _t, is_maya_panel


_SIZE = 6
_AUTO_LIMIT = 32768
_serial = count(1)
_pages = {}
_NAMES = {
    'EDIT_MESH': ('Vertices', '顶点'),
    'EDIT_SURFACE': ('Surface CVs', '曲面控制点'),
    'EDIT_CURVE': ('Curve CVs', '曲线控制点'),
    'EDIT_LATTICE': ('Lattice Points', '晶格点'),
}


@dataclass(frozen=True)
class _Page:
    owner: tuple
    revision: tuple
    token: str
    start: int
    rows: tuple
    more: bool
    message: str = ''


def reset():
    _pages.clear()


def _backend(context):
    if context.mode == 'EDIT_MESH':
        from axismeld import channel_mesh_points as points
    else:
        from axismeld import channel_control_points as points
    return points


def _owner(context):
    area, view, obj = context.area, context.space_data, context.edit_object
    if (context.mode not in _NAMES or not obj or obj != context.active_object or
            not area or area.type != 'VIEW_3D' or area.spaces.active != view or not is_maya_panel(context)):
        return ()
    return (context.window.as_pointer(), area.as_pointer(), view.as_pointer(),
            context.screen.session_uid, context.scene.session_uid, context.view_layer.name,
            context.mode, obj.session_uid, obj.data.session_uid)


def _revision(context):
    # The confirmation dialog can have a temporary region. Use the owner's sidebar.
    region = next((r for r in context.area.regions if r.type == 'UI'), None)
    if region is None:
        return ()
    mesh = context.edit_object.data if context.mode == 'EDIT_MESH' else None
    return (region.as_pointer(), getattr(region, 'axismeld_point_revision', -1),
            mesh.total_vert_sel if mesh else -1,
            tuple(context.tool_settings.mesh_select_mode) if mesh else (),
            getattr(context.space_data, 'axismeld_isolate_session', 0),
            bool(context.space_data.local_view), context.screen.is_animation_playing)


def _small(context):
    data = context.edit_object.data
    if context.mode == 'EDIT_MESH':
        import bmesh
        return len(bmesh.from_edit_mesh(data).verts) <= _AUTO_LIMIT
    if context.mode == 'EDIT_LATTICE':
        return data.points_u * data.points_v * data.points_w <= _AUTO_LIMIT
    total = 0
    for spline in data.splines:
        total += spline.point_count_u * max(1, spline.point_count_v)
        if total > _AUTO_LIMIT:
            return False
    return True


def _get(owner):
    page = _pages.get(owner[:3])
    return page if page and page.owner == owner else None


def _load(context, owner, start):
    revision = _revision(context)
    message = ''
    try:
        backend = _backend(context)
        rows, more = backend.page(context, start, _SIZE)
        if start and not rows:
            start = 0
            rows, more = backend.page(context, start, _SIZE)
    except ValueError as error:
        rows, more, message = (), False, str(error)
    except (AttributeError, IndexError, ReferenceError, RuntimeError):
        rows, more = (), False
        message = _t(context, 'Refresh the point selection', '请刷新选点')
    page = _Page(owner, revision, str(next(_serial)), start, rows, more, message)
    if len(_pages) >= 32 and owner[:3] not in _pages:
        del _pages[next(iter(_pages))]
    _pages[owner[:3]] = page
    return page


class AXISMELD_OT_point_page(Operator):
    bl_idname = 'axismeld.point_page'
    bl_label = 'Channel Box Points'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=(
        ('OPEN', 'Show Selected Points', ''), ('CLOSE', 'Hide Coordinates', ''),
        ('REFRESH', 'Refresh Selection', ''), ('PREV', 'Previous Points', ''), ('NEXT', 'Next Points', ''),
    ), options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        return _t(context, *{
            'OPEN': ('Show local coordinates of selected points on the active object',
                     '显示活动对象所选点的局部坐标'),
            'CLOSE': ('Hide this list of coordinates', '隐藏坐标列表'),
            'REFRESH': ('Read the current point selection', '重新读取当前选点'),
            'PREV': ('Previous points', '上一页选点'),
            'NEXT': ('Next points', '下一页选点'),
        }[props.action])

    def execute(self, context):
        owner = _owner(context)
        if not owner:
            return {'CANCELLED'}
        page = _get(owner)
        if self.action == 'OPEN':
            if page or self.source != str(hash(owner)):
                return {'CANCELLED'}
            _load(context, owner, 0)
        elif not page or self.source != page.token:
            return {'CANCELLED'}
        elif self.action == 'CLOSE':
            _pages.pop(owner[:3], None)
        elif self.action == 'REFRESH':
            _load(context, owner, 0)
        elif page.revision == _revision(context) and (
                (self.action == 'NEXT' and page.more) or (self.action == 'PREV' and page.start)):
            _load(context, owner, page.start + (_SIZE if self.action == 'NEXT' else -_SIZE))
        else:
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


def _changed(context):
    return ValueError(_t(context, 'The selection changed. Refresh the point list.',
                        '选点已变化，请刷新坐标列表。'))


def _row(context, op):
    owner = _owner(context)
    page = _get(owner) if owner else None
    if (not page or not page.revision or page.token != op.source or
            page.revision != _revision(context) or not 0 <= op.index < len(page.rows)):
        raise _changed(context)
    key, label, xyz = page.rows[op.index]
    if tuple(_backend(context).read(context, key)) != xyz:
        raise _changed(context)
    return page, key, label, xyz


class AXISMELD_OT_point_coordinates(Operator):
    bl_idname = 'axismeld.point_coordinates'
    bl_label = 'Edit Local Coordinates'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    index: IntProperty(min=0, max=_SIZE - 1, options={'HIDDEN', 'SKIP_SAVE'})
    axis: IntProperty(min=0, max=2, options={'HIDDEN', 'SKIP_SAVE'})
    position: FloatVectorProperty(name='Position', size=3, subtype='TRANSLATION', unit='LENGTH',
                                  precision=6, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        page = _get(_owner(context))
        if page and page.token == props.source and props.index < len(page.rows):
            _, label, xyz = page.rows[props.index]
            return _t(context, 'Edit one point in local space', '只修改此点的局部坐标') + ' ' + label + '\n' + (
                '    '.join(f'{axis}  {_value(context, v, 8)}' for axis, v in zip('XYZ', xyz)))
        return ''

    def invoke(self, context, event):
        try:
            page, key, label, self._original = _row(context, self)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        except (AttributeError, IndexError, ReferenceError, RuntimeError):
            self.report({'WARNING'}, str(_changed(context)))
            return {'CANCELLED'}
        self._binding = (page.owner, page.revision, key)
        self.position = self._original
        self._flat = (context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'} and
                      context.edit_object.data.dimensions == '2D')
        title = _t(context, 'Local Coordinates', '局部坐标') + '  ' + label
        return context.window_manager.invoke_props_dialog(self, title=title, width=278)

    def draw(self, context):
        self.layout.use_property_decorate = False
        for i, axis in enumerate('XYZ'):
            field = self.layout.row(align=True)
            field.enabled = i != 2 or not self._flat
            field.activate_init = i == self.axis and field.enabled
            field.prop(self, 'position', index=i, text=axis, translate=False)

    def execute(self, context):
        try:
            page, key, _, current = _row(context, self)
            if getattr(self, '_binding', None) != (page.owner, page.revision, key):
                raise _changed(context)
            if tuple(self.position) == current:
                return {'CANCELLED'}
            _backend(context).apply(context, key, tuple(self.position))
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        except (AttributeError, IndexError, ReferenceError, RuntimeError):
            self.report({'WARNING'}, str(_changed(context)))
            return {'CANCELLED'}
        _load(context, page.owner, page.start)
        context.area.tag_redraw()
        return {'FINISHED'}


def _value(context, value, precision):
    units = context.scene.unit_settings
    if units.system == 'NONE':
        return f'{value:.{precision}g}'
    return bpy.utils.units.to_string(units.system, 'LENGTH', value * units.scale_length,
                                     precision=precision, split_unit=False)


def _control(row, source, action, icon, text=''):
    row.operator_context = 'EXEC_DEFAULT'
    op = row.operator('axismeld.point_page', text=text, icon=icon, translate=False, emboss=False)
    op.source, op.action = source, action


def _draw_values(column, context, page, width):
    wide = width >= 302
    narrow = width < 206
    flat = context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'} and context.edit_object.data.dimensions == '2D'
    for index, (_, label, xyz) in enumerate(page.rows):
        # Labels such as a lattice [u][v][w] must not squeeze the value fields.
        if wide and len(label) < 10:
            split = column.split(factor=.23, align=True)
            split.label(text=label, translate=False)
            row = split.row(align=True)
        else:
            column.label(text=label, translate=False)
            row = column.row(align=True)
        for axis, value in enumerate(xyz):
            field = (column if narrow else row).row(align=True)
            field.operator_context = 'INVOKE_DEFAULT'
            field.enabled = axis != 2 or not flat
            text = 'XYZ'[axis] + ' ' + _value(context, value, 5 if narrow or width >= 365 else 3)
            op = field.operator('axismeld.point_coordinates', text=text, translate=False)
            op.source, op.index, op.axis = page.token, index, axis


def draw(layout, context):
    owner = _owner(context)
    if not owner:
        return
    page = _get(owner)
    name = _t(context, *_NAMES[context.mode])
    box = layout.column(align=True)
    title = box.row(align=True)
    if not page:
        _control(title, str(hash(owner)), 'OPEN', 'TRIA_RIGHT', name + _t(context, ' (Show)', '（点击显示）'))
        return

    revision = _revision(context)
    if page.revision != revision:
        # Large sparse selections can require a complete walk to find even the first point.
        # Never repeat that on hover, selection drag, playback or a scene notifier.
        if not context.screen.is_animation_playing and _small(context):
            page = _load(context, owner, page.start)
        else:
            _control(title, page.token, 'CLOSE', 'TRIA_DOWN', name)
            title.separator_spacer()
            _control(title, page.token, 'REFRESH', 'FILE_REFRESH', _t(context, 'Refresh', '刷新'))
            return
    width = context.region.width / context.preferences.system.ui_scale - 30
    _control(title, page.token, 'CLOSE', 'TRIA_DOWN', name)
    title.separator_spacer()
    _control(title, page.token, 'REFRESH', 'FILE_REFRESH')
    if page.message:
        from textwrap import wrap
        length = max(7, int(width / (14 if any(ord(c) > 127 for c in page.message) else 8)))
        for line in wrap(page.message, width=length):
            box.label(text=line, translate=False)
        return
    if not page.rows:
        empty = {
            'EDIT_CURVE': ('Select NURBS or Poly CVs', '请选择 NURBS 或多段线控制点'),
            'EDIT_SURFACE': ('Select surface CVs', '请选择曲面控制点'),
            'EDIT_MESH': ('Select visible vertices', '请选择可见顶点'),
            'EDIT_LATTICE': ('Select lattice points', '请选择晶格点'),
        }
        box.label(text=_t(context, *empty[context.mode]), translate=False)
        return
    row = box.row(align=True)
    row.label(text=_t(context, 'Local XYZ', '局部 XYZ'), translate=False)
    if page.start or page.more:
        row.separator_spacer()
        prev = row.row(align=True)
        prev.enabled = bool(page.start)
        _control(prev, page.token, 'PREV', 'TRIA_LEFT')
        row.label(text=str(page.start // _SIZE + 1), translate=False)
        nxt = row.row(align=True)
        nxt.enabled = page.more
        _control(nxt, page.token, 'NEXT', 'TRIA_RIGHT')
    _draw_values(box, context, page, width)


classes = (AXISMELD_OT_point_page, AXISMELD_OT_point_coordinates)
