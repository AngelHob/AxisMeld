# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Place an editor-local UV transform pivot, without modifying the selected geometry."""
from mathutils import Vector

from . import translate as t
from .drawing import draw, square

# Keep in sync with ED_axismeld_uv_pivot.hh. Anchors are the nine Toolkit cells.
INACTIVE = -2
CUSTOM = -1
CENTER = 4


def info(context):
    space = context.space_data
    if not hasattr(space, 'axismeld_uv_pivot_info'):
        # Commands also run from 3D View, which has no UV cursor.
        return INACTIVE, None
    slot, position = space.axismeld_uv_pivot_info()
    return slot, Vector(position)


def place(context, slot, position=(0., 0.)):
    space = context.space_data
    if not hasattr(space, 'axismeld_uv_pivot_set') or not space.axismeld_uv_pivot_set(slot, position):
        raise ValueError(t(context, 'Cannot place the pivot in this UV editor', '无法在当前 UV 编辑器放置枢轴'))
    # Keep legacy operator fields readable for scripts. The owning editor is
    # authoritative when a different area is active or the selection changes.
    fields = context.window_manager.axismeld_uv_fields
    fields.custom_pivot = slot == CUSTOM
    if slot != CUSTOM:
        fields.pivot = CENTER if slot == INACTIVE else slot


def description(context):
    return t(context,
             'Drag to place the pivot. Hold X for grid or V for UV points. Esc or Insert cancels',
             '拖动放置枢轴。按住 X 吸附网格，V 吸附 UV 点。Esc 或 Insert 取消')


class Placement:
    def __init__(self, context):
        from . import buttons, precision

        self.original = self._state(context)
        tool = precision.TOOLS.get(buttons.active_tool(context))
        self.tool_map = 'Image Editor Tool: Uv, ' + tool if tool else None
        self.held = {}
        self.button = self.nearest = self.position = None
        self.snapped = False

    @staticmethod
    def _state(context):
        return context.space_data.pivot_point, info(context)

    def current(self, context):
        return self.original == self._state(context)

    def handle_key(self, context, event):
        from . import shortcuts

        key = event.type
        if key not in {'X', 'V'}:
            return
        if event.value == 'RELEASE':
            self.held.pop(key, None)
        elif (event.value == 'PRESS' and not event.is_repeat and
              not (event.ctrl or event.shift or event.alt or event.oskey or event.hyper) and
              not shortcuts.reserved(context, event, tool_map=self.tool_map, snap=True)):
            self.held[key] = None

    def update(self, context, mouse, load_meshes):
        from . import align

        region = context.region
        self.position = None
        self.snapped = False
        if not (0 <= mouse.x < region.width and 0 <= mouse.y < region.height):
            return
        point = Vector(region.view2d.region_to_view(*mouse))
        key = next(reversed(self.held), None)
        if key == 'X':
            steps = context.space_data.axismeld_grid_increment(region)
            self.position = align.grid_point(point, steps)
        elif key == 'V':
            if self.nearest is None:
                # Nothing moves when placing a pivot. Selected corners are valid targets.
                self.nearest = align.snap_targets(region, load_meshes(context), ())
            self.position = self.nearest(point)
        self.snapped = self.position is not None
        if not self.snapped:
            self.position = point

    def draw(self, context, pixel):
        if self.position is None:
            return
        x, y = pixel(self.position)
        scale = context.preferences.system.ui_scale
        length = 10 * scale
        color = (1., .68, .12, 1.) if self.snapped else (.3, 1., .65, 1.)
        draw('LINES', [(x - length, y), (x + length, y),
                       (x, y - length), (x, y + length)], color)
        if self.snapped:
            draw('TRIS', square((x, y), 3 * scale), color)

    def event(self, context, event, mouse, load_meshes, unchanged):
        if event.type == 'INSERT' and event.value == 'PRESS' and not event.is_repeat:
            return {'CANCELLED'}
        if event.type not in {'X', 'V', 'LEFTMOUSE', 'MIDDLEMOUSE', 'MOUSEMOVE'}:
            return {'RUNNING_MODAL'}
        self.handle_key(context, event)
        self.update(context, mouse, load_meshes)
        if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'} and event.value == 'PRESS':
            if self.button or self.position is None or event.alt:
                return {'CANCELLED'}
            self.button = event.type
        if event.type == self.button and event.value == 'RELEASE':
            if self.position is None or not unchanged():
                return {'CANCELLED'}
            place(context, CUSTOM, self.position)
            return {'FINISHED'}
        return {'RUNNING_MODAL'}
