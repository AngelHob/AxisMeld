# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot picks scoped to the captured CAD subject and viewport."""

import bpy
from bpy.props import EnumProperty
from mathutils import Vector

from . import cad_hotbox


def _identity(context):
    from bl_ui import space_axismeld_cad as cad
    obj = context.active_object
    if not obj or not obj.data or not context.region:
        return None
    return (cad._source(context), context.region.as_pointer(), context.view_layer.as_pointer(),
            obj.session_uid, obj.data.session_uid, obj.get('nproto_rev'))


def _hull(context, xy):
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from .parameter_pick import _visible
    obj = context.active_object
    cursor = Vector(xy)
    limit = 10 * context.preferences.system.ui_scale
    best = None
    for spline in obj.data.splines:
        if spline.hide:
            continue
        points = spline.points
        world = [obj.matrix_world @ p.co.xyz for p in points]
        projected = [location_3d_to_region_2d(context.region, context.region_data, p) for p in world]
        nu, nv = spline.point_count_u, spline.point_count_v
        for i, a in enumerate(projected):
            if a is None or points[i].hide:
                continue
            u, v = i % nu, i // nu
            for j in (i + 1 if u + 1 < nu else i - u if spline.use_cyclic_u else None,
                      i + nu if v + 1 < nv else u if nv > 1 and spline.use_cyclic_v else None):
                if j is None or projected[j] is None or points[j].hide:
                    continue
                d = projected[j] - a
                t = max(0, min(1, (cursor - a).dot(d) / max(1e-10, d.length_squared)))
                distance = (cursor - a - d * t).length
                if distance < limit and _visible(context, world[i].lerp(world[j], t)):
                    limit, best = distance, (points[i], points[j])
    if not best:
        return False
    for spline in obj.data.splines:
        if not spline.hide:
            for p in spline.points:
                if not p.hide:
                    p.select = p in best
    obj.data.update_tag()
    return True


def _patch(context, xy):
    from .parameter_project import ParameterProjector
    from .parameter_pick import _visible
    obj = context.active_object
    hit = ParameterProjector(context, obj, 'SURFACE').pick(context, xy, 8)
    if not hit or not _visible(context, hit[2]):
        return False
    spline = obj.data.splines[0]
    # At a knot the zero-weight endpoints can drop out. Evaluate inside the chosen span.
    samples = spline.axismeld_parameter_samples(mode='KNOTS', steps=1, u=.5, v=.5)
    params = []
    for axis in range(2):
        knots = sorted(set(samples[3 + axis::5]))
        if len(knots) < 2:
            return False
        low = max(k for k in knots[:-1] if k <= hit[axis])
        high = min(k for k in knots if k > low)
        params.append((low + high) / 2)
    weights = spline.axismeld_surface_influence(u=params[0], v=params[1])
    indices = {int(i) for i in weights[::4]}
    if not indices or 'FINISHED' not in cad_hotbox.run(context, 'cv'):
        return False
    for index, point in enumerate(obj.data.splines[0].points):
        point.select = index in indices
    obj.data.update_tag()
    return True


def _isoparms(pkg, obj, face, u, v):
    surf = face.surface()
    (u0, v0), (u1, v1) = face.uv_domain()
    paths = {}
    for key, fixed, a, b in (('U', u, v0, v1), ('V', v, u0, u1)):
        runs = pkg.draw._iso_runs(face, surf, fixed, a, b, key == 'V', 96)
        paths[key] = [obj.matrix_world @ Vector(point) for path in runs
                      for pair in zip(path, path[1:]) for point in pair]
    return paths


def _draw_guide(source, paths):
    import gpu
    from .parameter_draw import _line
    ctx = bpy.context
    if _identity(ctx) != source or not ctx.space_data.overlay.show_overlays:
        return
    depth, write = gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    try:
        gpu.state.depth_test_set('NONE')
        gpu.state.depth_mask_set(False)
        _line(paths[paths['axis']], (1.0, .58, .08, 1.0), 2 * ctx.preferences.system.ui_scale, 'LINES')
    finally:
        gpu.state.depth_mask_set(write)
        gpu.state.depth_test_set(depth)


def _body_pick(context, xy, action):
    pkg = cad_hotbox.kernel()
    obj = context.active_object
    ss = pkg.subsel
    edge = action == 'trim'
    hit = ss.edge_under(context, xy) if edge else ss.face_under(context, xy)
    if not hit or hit[0] != obj:
        return None
    if action in {'trim', 'patch'}:
        ss.set_picks(obj, 'FACE' if edge else 'EDGE', [])
        ss.set_picks(obj, 'EDGE' if edge else 'FACE', [hit[1]])
        return ''
    import numpy as np
    origin, direction = ss._ray(context, xy)
    ok, location, _, _, target, _ = context.scene.ray_cast(context.evaluated_depsgraph_get(), origin, direction)
    if not ok or target.original != obj:
        return None
    face = pkg.store.get_brep(obj).faces()[hit[1]]
    surface = face.surface()
    u, v = pkg.square._foot(surface, np.array(obj.matrix_world.inverted() @ location))
    if face.classify_uv(u, v) == 'outside':
        return None
    if action == 'surface':
        point = obj.matrix_world @ Vector(surface.evaluate(u, v))
        return f'X {point.x:.6g}   Y {point.y:.6g}   Z {point.z:.6g}'
    if action == 'uv':
        return f'U {u:.6g}   V {v:.6g}'
    paths = _isoparms(pkg, obj, face, u, v)
    if not paths['U'] and not paths['V']:
        return None
    paths['axis'] = 'U' if paths['U'] else 'V'
    return paths, f'U = {u:.6g}   V = {v:.6g}'


class AXISMELD_OT_cad_pick(bpy.types.Operator):
    bl_idname = 'axismeld.cad_pick'
    bl_label = 'Pick CAD Component'
    bl_options = {'INTERNAL', 'UNDO', 'BLOCKING'}

    action: EnumProperty(items=tuple((k, k, '') for k in (
        'object', 'patch', 'trim', 'surface', 'uv', 'isoparm', 'hull')), options={'SKIP_SAVE'})

    def execute(self, context):
        if self.action != 'object' or cad_hotbox.subject(context) != 'CAD_BREP':
            return {'CANCELLED'}
        for kind in ('FACE', 'EDGE'):
            cad_hotbox.kernel().subsel.set_picks(context.active_object, kind, [])
        context.area.tag_redraw()
        return {'FINISHED'}

    def invoke(self, context, event):
        shape = cad_hotbox.subject(context)
        if (not shape or self.action not in cad_hotbox.capabilities(context, shape) or
                not ((shape == 'CAD_BREP' and self.action in {'patch', 'trim', 'surface', 'uv', 'isoparm'}) or
                     (shape == 'CAD_SURFACE' and self.action == 'patch') or
                     (context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'} and self.action == 'hull'))):
            return {'CANCELLED'}
        self._shape = shape
        self._source = _identity(context)
        self._area = context.area
        self._guide = None
        from bl_ui.space_axismeld_layout import _t
        _, en, zh = cad_hotbox.ROWS['cad_' + self.action]
        self._area.header_text_set(_t(context, en + '   LMB: Pick   Esc: Cancel', zh + '   左键拾取   Esc 取消'))
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        if self._guide is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self._guide, 'WINDOW')
            self._guide = None
        try:
            self._area.header_text_set(None)
            self._area.tag_redraw()
        except ReferenceError:
            pass

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'} or self._source != _identity(context):
            self.cancel(context)
            return {'CANCELLED'}
        if self._guide is not None and event.value == 'PRESS':
            if event.type in {'U', 'V'} and self._paths[event.type]:
                self._paths['axis'] = event.type
                self._area.tag_redraw()
            if event.type in {'RET', 'NUMPAD_ENTER', 'SPACE'}:
                self.cancel(context)
                return {'FINISHED'}
        if event.type != 'LEFTMOUSE' or event.value != 'PRESS':
            return {'RUNNING_MODAL'}
        self.cancel(context)
        xy = event.mouse_region_x, event.mouse_region_y
        if (not (0 <= xy[0] < context.region.width and 0 <= xy[1] < context.region.height) or
                self._shape != cad_hotbox.subject(context) or
                self.action not in cad_hotbox.capabilities(context, self._shape)):
            return {'CANCELLED'}
        try:
            if self._shape == 'CAD_BREP':
                text = _body_pick(context, xy, self.action)
                if text and self.action == 'isoparm':
                    self._paths, label = text
                    self._guide = bpy.types.SpaceView3D.draw_handler_add(
                        _draw_guide, (self._source, self._paths), 'WINDOW', 'POST_VIEW')
                    self._area.header_text_set(label + '    U / V    Enter / Esc')
                    self._area.tag_redraw()
                    return {'RUNNING_MODAL'}
                if text:
                    self.report({'INFO'}, text)
                success = text is not None
            else:
                success = (_hull if self.action == 'hull' else _patch)(context, xy)
        except (AttributeError, TypeError, RuntimeError, ValueError, ArithmeticError, IndexError) as exc:
            self.cancel(context)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'} if success else {'CANCELLED'}
