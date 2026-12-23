# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selected CAD subjects use the existing RMB session, never the display triangles."""

import json
import logging
from math import isfinite
import sys


ROWS = {
    'cad_object': ('NE', 'Object Mode', '物体模式'),
    'cad_cv': ('W', 'Control Vertex', '控制点'),
    'cad_hull': ('E', 'Hull', '控制笼'),
    'cad_curve': ('N', 'Curve Point', '曲线点'),
    'cad_edit': ('S', 'Edit Point', '编辑点'),
    'cad_isoparm': ('N', 'Isoparm', '等参线'),
    'cad_surface': ('S', 'Surface Point', '曲面点'),
    'cad_patch': ('SW', 'Surface Patch', '曲面片'),
    'cad_uv': ('SE', 'Surface UV', '曲面 UV'),
    'cad_trim': ('NW', 'Trim Edge', '修剪边'),
    'cad_menu': ('', 'Control Points…', '控制点…'),
    'cad_cancel': ('', 'Cancel CV Edits', '取消控制点编辑'),
}


_warned = set()
_bodies = {}
_previous = {}


def clear():
    _warned.clear()
    _bodies.clear()
    _previous.clear()


def _warn(obj, stage, exc):
    key = (obj.session_uid, stage, type(exc))
    if key not in _warned:
        if len(_warned) >= 64:
            _warned.clear()
        _warned.add(key)
        logging.getLogger(__name__).warning("CAD %s failed on object UID %s: %s", stage, key[0], exc)


def _selection(context):
    return [(ob.name, ob.session_uid) for ob in context.selected_objects if ob != context.active_object]


def _selection_key(context):
    from bl_ui import space_axismeld_cad as cad
    return cad._key(context), context.view_layer.as_pointer(), context.active_object.session_uid


def _remember(context, previous):
    key = _selection_key(context)
    if previous:
        if len(_previous) >= 32:
            _previous.clear()
        _previous[key] = previous
    else:
        _previous.pop(key, None)


def restore(context, key):
    for name, uid in _previous.pop(key, ()):
        obj = context.view_layer.objects.get(name)
        if (obj and obj.session_uid == uid and not obj.hide_select and obj.mode == 'OBJECT' and
                obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            obj.select_set(True)


def kernel():
    from . import cad_runtime
    # Never assume a user extension with matching operator names exposes these private helpers.
    return sys.modules.get('axismeld_nurbs') if cad_runtime._owned else None


def valid_body(obj):
    """Reject copied flags and converted meshes. Do not write or refresh the kernel's pivot data."""
    if not obj or obj.type != 'MESH' or 'nproto_brep' not in obj or not obj.data:
        return False
    pkg = kernel()
    if not pkg:
        return False
    try:
        text = obj.get(pkg.store.PROP_BREP)
        if (not isinstance(text, str) or not text.startswith('Version ') or
                '//Brep Starts' not in text[:128] or not obj.get(pkg.store.PROP_REV) or
                pkg.store.PROP_DISP not in obj or not obj.data.polygons):
            return False
        sig = json.loads(obj[pkg.pivot.PROP_SIG])
        verts = obj.data.vertices
        n = len(verts)
        indices = sorted({0, n // 4, n // 2, 3 * n // 4, n - 1})
        if (not n or n != sig['n'] or sig['i'] != indices or len(sig['p']) != len(indices)
                or not isfinite(sig['s'])):
            return False
        tol = max(1e-9, sig['s']) * 1e-5
        if not all(len(p) == 3 and all(abs(a - b) <= tol for a, b in zip(verts[i].co, p))
                   for i, p in zip(indices, sig['p'])):
            return False
        return pkg.store.get_brep(obj).face_count() > 0
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, RuntimeError, OSError) as exc:
        _warn(obj, 'BRep validation', exc)
        return False


def _cage(context, pkg, obj):
    try:
        name = obj[pkg.cvs.CAGE_OF]
        body = context.view_layer.objects.get(name) if isinstance(name, str) else None
        if not body or not body.is_editable or not valid_body(body) or pkg.cvs.cage_for(body) != obj:
            return False
        meta = json.loads(obj[pkg.cvs.CAGE_META])
        count = len(obj.data.vertices)
        return (count > 0 and meta['nu'] * meta['nv'] == count and
                len(json.loads(obj[pkg.cvs.CAGE_CVS0])) == count and
                obj[pkg.cvs.CAGE_ORIG].startswith('Version '))
    except (AttributeError, KeyError, IndexError, TypeError, ValueError, RuntimeError) as exc:
        _warn(obj, 'cage validation', exc)
        return False


def subject(context):
    from bl_ui import space_axismeld_cad as cad
    obj = context.active_object
    if (not obj or obj.type not in {'CURVE', 'SURFACE', 'MESH'} or
            not cad._key(context) or getattr(context.region, 'type', '') != 'WINDOW' or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not context.scene.is_editable or obj.hide_select or not obj.is_editable or
            not obj.data or not obj.data.is_editable or obj.override_library or obj.data.override_library or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    if context.mode == 'OBJECT':
        if obj.mode != 'OBJECT' or not obj.select_get(view_layer=context.view_layer):
            return None
    elif context.edit_object != obj or tuple(context.objects_in_mode) != (obj,):
        return None
    if obj.type != 'MESH':
        if obj.data.splines and all(s.type == 'NURBS' for s in obj.data.splines):
            return 'CAD_' + obj.type
        return None
    pkg = kernel()
    if pkg:
        if context.mode == 'OBJECT' and valid_body(obj):
            return 'CAD_BREP'
        if context.mode == 'EDIT_MESH' and pkg.cvs.is_cage(obj) and _cage(context, pkg, obj):
            return 'CAD_CAGE'
    return None


def capabilities(context, shape):
    from . import control_hotbox as controls
    keys = ['object']
    obj = context.active_object
    if shape == 'CAD_CAGE':
        keys.append('cancel')
    if not context.space_data.overlay.show_overlays:
        return keys
    if shape == 'CAD_CAGE':
        return [*keys, 'cv', 'hull']
    if shape == 'CAD_BREP':
        pkg = kernel()
        try:
            from axismeld_nurbs import facecvs
            # Geometry-only results follow the kernel's fresh revision on every rebuild.
            # Never cache selection, live cages, or Python wrappers around Blender IDs.
            token = (obj.session_uid, obj.data.session_uid, obj[pkg.store.PROP_REV])
            if token not in _bodies:
                if len(_bodies) >= 64:
                    _bodies.clear()
                _bodies[token] = not pkg.cvs.editable_reason(obj), not pkg.store.is_natural(obj)
            editable, trimmed = _bodies[token]
            if not pkg.cvs.cage_for(obj) and (editable or facecvs.face_to_edit(obj) is not None):
                keys.extend(('cv', 'hull'))
            keys.extend(('patch', 'surface', 'uv', 'isoparm'))
            if trimmed:
                keys.append('trim')
        except (AttributeError, KeyError, IndexError, ValueError, RuntimeError, TypeError, OSError) as exc:
            _warn(obj, 'control menu', exc)
        return keys
    native = shape.removeprefix('CAD_')
    mixed = (context.mode == 'OBJECT' and len(context.selected_objects) > 1 and
             all(not ob.hide_select and ob.mode == 'OBJECT' for ob in context.selected_objects))
    if mixed or controls._available(context, native, 'cv')[0]:
        keys.append('cv')
        if sum(len(s.points) for s in obj.data.splines) <= 16384:
            keys.append('hull')
    for key in (('curve', 'edit') if native == 'CURVE' else ('isoparm', 'surface')):
        if controls._available(context, native, key)[0]:
            keys.append(key)
    if 'surface' in keys:
        keys.extend(('patch', 'uv'))
    return keys


def attach(context, internal, shape):
    from bl_ui.space_axismeld_layout import _t
    from .control_hotbox import ROOT, LIST
    from .hotbox_catalog import _node
    ring, menu = [], []
    for key in (*capabilities(context, shape), 'menu'):
        suffix = 'cad_' + key
        direction, en, zh = ROWS[suffix]
        if key == 'hull':
            zh = '控制多边形' if shape == 'CAD_CURVE' else '控制网'
        parent = ROOT if direction else LIST
        leaf = _node(parent + '.' + suffix, 'command', _t(context, en, zh),
                     command='control.' + suffix)
        if direction:
            leaf['direction'] = direction
            ring.append(leaf)
        else:
            menu.append(leaf)
    internal['children'].extend((
        _node(ROOT, 'menu', 'Control Points', children=ring, presentation='radial'),
        _node(LIST, 'menu', 'CAD', children=menu, presentation='list'),
    ))


def run(context, key):
    import bpy
    from bl_ui import space_axismeld_cad as cad
    from . import cad_commands, control_hotbox as controls
    shape = subject(context)
    if not shape:
        return {'CANCELLED'}
    if key == 'menu':
        if not cad.active(context):
            from . import cad_runtime
            cad_runtime.ensure()
            cad.activate(context)
        return bpy.ops.wm.call_menu('INVOKE_DEFAULT', name='VIEW3D_MT_axismeld_cad_control')
    if key not in capabilities(context, shape):
        return {'CANCELLED'}
    if shape == 'CAD_CAGE' and key in {'object', 'cancel'}:
        origin = _selection_key(context)
        result = (bpy.ops.nproto.cvs_cancel if key == 'cancel' else bpy.ops.nproto.cvs_done)()
        if 'FINISHED' in result:
            cad.activate(context)
            restore(context, origin)
        return result
    if shape == 'CAD_BREP' and key == 'object':
        return bpy.ops.curve.axismeld_cad_pick('EXEC_DEFAULT', True, action='object')
    if shape in {'CAD_BREP', 'CAD_CAGE'} and key in {'cv', 'hull'}:
        if shape == 'CAD_BREP':
            previous = _selection(context)
            result = cad_commands.invoke(context, 'cad_edit_cvs')
            if 'FINISHED' not in result or subject(context) != 'CAD_CAGE':
                return {'CANCELLED'}
            _remember(context, previous)
        if tuple(context.tool_settings.mesh_select_mode) == (key == 'cv', key == 'hull', False):
            return {'FINISHED'}
        return bpy.ops.mesh.select_mode('EXEC_DEFAULT', True, type='VERT' if key == 'cv' else 'EDGE')
    if key in {'cv', 'object'}:
        origin = _selection_key(context)
        keep_cad = cad.active(context) or key == 'cv'
        entering = key == 'cv' and context.mode == 'OBJECT'
        others = []
        if entering:
            others = [ob for ob in context.selected_objects if ob != context.active_object]
            for ob in others:
                ob.select_set(False)
        try:
            result = controls.switch_mode(context, (shape.removeprefix('CAD_'), key))
            if 'FINISHED' in result and keep_cad:
                from . import cad_runtime
                if not cad_runtime.available():
                    cad_runtime.ensure()
                cad.activate(context)
                if entering:
                    _remember(context, [(ob.name, ob.session_uid) for ob in others])
                elif key == 'object':
                    restore(context, origin)
            return result
        finally:
            if context.mode == 'OBJECT':
                for ob in others:
                    ob.select_set(True)
    if key == 'hull':
        if 'FINISHED' not in run(context, 'cv'):
            return {'CANCELLED'}
        if shape == 'CAD_SURFACE':
            context.space_data.overlay.show_surface_hulls = True
    if shape == 'CAD_BREP' or key in {'hull', 'patch'}:
        return bpy.ops.curve.axismeld_cad_pick('INVOKE_DEFAULT', True, action=key)
    if key == 'uv':
        # The native parameter picker exposes exact U and V together with the surface point.
        key = 'surface'
    return controls.run(context, 'control.' + key, controls.ROOT + '.' + key)
