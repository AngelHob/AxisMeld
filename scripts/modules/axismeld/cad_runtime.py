# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-owned NURBS services. UI drawing only queries registration state."""

from contextlib import ExitStack
import importlib.util
from pathlib import Path
import sys
import traceback

import bpy
from bpy.app.handlers import persistent

from .cad_shelf_cache import ShelfCache

_PACKAGE = 'axismeld_nurbs'
_ROOT = Path(sys.prefix).resolve() / 'lib' / 'site-packages' / _PACKAGE
_owned = None
_shelf_cache = ShelfCache()
_loading = False
_error = ''


class _Unavailable(RuntimeError):
    pass


def available():
    panel = getattr(bpy.types, 'VIEW3D_PT_nproto_curves', None)
    return (getattr(panel, 'bl_category', None) == 'NURBS Proto' and
            hasattr(bpy.types, 'VIEW3D_MT_nproto_tools') and hasattr(bpy.types, 'NPROTO_OT_loft') and
            hasattr(bpy.types.Scene, 'nproto_settings') and hasattr(bpy.types.WindowManager, 'nproto_view'))


def error():
    return _error


def _package():
    # Resolve only the distribution package, even when a user script has the same name.
    path = _ROOT / '__init__.py'
    if not path.is_file():
        raise _Unavailable('Built-in CAD files are missing')
    for name in tuple(sys.modules):
        if name.rsplit('.', 1)[-1] == '_nproto_kernel' and name != _PACKAGE + '.kernel._nproto_kernel':
            raise _Unavailable('A different NURBS kernel is loaded. Restart AxisMeld')
    pkg = sys.modules.get(_PACKAGE)
    if pkg is None:
        if any(name.startswith(_PACKAGE + '.') for name in sys.modules):
            raise _Unavailable('Partial CAD import. Restart AxisMeld')
        spec = importlib.util.spec_from_file_location(_PACKAGE, path)
        pkg = importlib.util.module_from_spec(spec)
        sys.modules[_PACKAGE] = pkg
        try:
            spec.loader.exec_module(pkg)
        except Exception:
            del sys.modules[_PACKAGE]
            raise
    elif Path(pkg.__file__).resolve() != path:
        raise _Unavailable('A different CAD package is loaded')
    if not pkg.kernel.available():
        raise _Unavailable('CAD kernel unavailable: ' + str(pkg.kernel.error))
    return pkg


def _maya(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    return context.window is not None and is_maya_panel(context)


def _panel_scope(cls, stack):
    original = getattr(cls, 'poll', None)

    def poll(_cls, context):
        if not _maya(context):
            return False
        if getattr(_cls, 'bl_category', None) == 'NURBS Proto':
            from bl_ui import space_axismeld_cad
            if not space_axismeld_cad.active(context):
                return False
        return original is None or original(context)

    if 'poll' in vars(cls):
        stack.callback(setattr, cls, 'poll', vars(cls)['poll'])
    else:
        stack.callback(delattr, cls, 'poll')
    cls.poll = classmethod(poll)


def _draw_in_maya(fn):
    context = bpy.context
    if _maya(context) and context.space_data.overlay.show_overlays:
        fn()


def _edge_fillet_hint(jobs, stack):
    """Add a recovery hint to the existing operator report, before any geometry is committed."""
    original = jobs.run

    def run(op, *args, **kwargs):
        try:
            return original(op, *args, **kwargs)
        except jobs.JobError as exc:
            if op == 'edge_fillet' and str(exc) == 'surface is not a B-spline surface':
                from .cad_commands import _hint
                hint = _hint(bpy.context, 'Pick a shared edge between two B-spline faces.',
                             '此边未修改，请选择两个 B 样条面之间的共用边。')
                exc.args = (f'{exc}. {hint}',)
            raise

    stack.callback(setattr, jobs, 'run', original)
    jobs.run = run


def _live_measurements(pkg, stack):
    """Do not start a whole-body mass integral from the viewport paint callback."""
    owner = bpy.types.WindowManager
    prop = 'axismeld_cad_live_measurements'
    if hasattr(owner, prop):
        raise _Unavailable('Existing CAD measurement setting')
    setattr(owner, prop, bpy.props.BoolProperty(
        name='Live Surface and Solid Measurements', options={'SKIP_SAVE'},
        description='Compute exact area and mass properties on selection. Complex geometry can slow redraw. '
                    'Leave off to measure on demand in Analyze'))
    stack.callback(delattr, owner, prop)
    info = pkg.measureinfo
    original = info.enabled

    def enabled(context=None):
        if not original(context):
            return False
        if context is None or context.window_manager.axismeld_cad_live_measurements:
            return True
        for obj in context.selected_objects:
            if not pkg.store.is_nurbs(obj) or any(info._picked(obj)):
                continue
            # Analyze populates this cache. Do not present partial totals for
            # mixed selections, or reuse readings after transforms or edits.
            hit = info._cache.get(obj.name)
            if hit is None or hit[0] != info._key(obj):
                return False
        return True

    stack.callback(setattr, info, 'enabled', original)
    info.enabled = enabled


def _register(pkg, stack):
    # Keep the upstream operators and panels, but not AddonPreferences, toolbar tools,
    # global file/transform menus, button context overrides or add-on keymaps.
    for cls in pkg._classes:
        if issubclass(cls, bpy.types.AddonPreferences):
            continue
        if hasattr(bpy.types, cls.__name__):
            raise _Unavailable('Existing NURBS registration: ' + cls.__name__)
        if issubclass(cls, bpy.types.Panel):
            _panel_scope(cls, stack)
        bpy.utils.register_class(cls)
        stack.callback(bpy.utils.unregister_class, cls)

    # The upstream cvs hook registers its own nested classes outside _classes.
    for cls in importlib.import_module('.facecvs', pkg.__name__).classes:
        if hasattr(bpy.types, cls.__name__):
            raise _Unavailable('Existing NURBS registration: ' + cls.__name__)
    sources = pkg.store.MESH_SOURCES
    if pkg.subd_brep.display_mesh not in sources:
        sources.append(pkg.subd_brep.display_mesh)
        stack.callback(sources.remove, pkg.subd_brep.display_mesh)
    stack.callback(pkg.jobs.shutdown)
    modules = [pkg.sections, pkg.measurepin, pkg.measureinfo, pkg.workplanes,
               pkg.feature_ui, pkg.history_ui, pkg.ui, pkg.history, pkg.pivot, pkg.cvs,
               pkg.blendedit, pkg.symmetry, pkg.contcheck, pkg.snapping, pkg.fileload]
    if not bpy.app.background:
        modules.extend((pkg.subsel, pkg.curvesel))
    for module in modules:
        stack.callback(module.unregister)
        if module is pkg.subsel:
            stack.callback(_cancel_timer, pkg.subsel._sync_modes)
        module.register()
    pkg.cvnudge.cvtweak.register()
    if not bpy.app.background:
        from . import cad_offset_preview, cad_sketch_preview, cad_snap_bounds, surface_isoparms
        cad_snap_bounds.register(pkg.snapping, stack)
        cad_sketch_preview.register(pkg.drawshapes, stack)
        cad_offset_preview.register(pkg.surfoffset, stack)
        cad_sketch_preview.once_per_preview(
            pkg.fillet.NPROTO_OT_fillet_curves, '_shape', lambda tool: len(tool._picks) == 2, stack)
        _edge_fillet_hint(pkg.jobs, stack)
        _live_measurements(pkg, stack)
        surface_isoparms.register(stack)
        view = bpy.types.SpaceView3D
        for fn, stage in ((pkg.draw._draw, 'POST_VIEW'), (pkg.draw._draw_px, 'POST_PIXEL'),
                          (pkg.cvnudge._draw_view, 'POST_VIEW'), (pkg.cvnudge._draw_px, 'POST_PIXEL')):
            handle = view.draw_handler_add(_draw_in_maya, (fn,), 'WINDOW', stage)
            stack.callback(view.draw_handler_remove, handle, 'WINDOW')
        handle = view.draw_handler_add(_draw_in_maya, (lambda: surface_isoparms.draw(bpy.context),),
                                       'WINDOW', 'POST_VIEW')
        stack.callback(view.draw_handler_remove, handle, 'WINDOW')


def _cancel_timer(fn):
    if bpy.app.timers.is_registered(fn):
        bpy.app.timers.unregister(fn)


def _external_extension():
    return any(a.module.rsplit('.', 1)[-1] == 'nurbs_modeling' for a in bpy.context.preferences.addons)


def prepare_shelf():
    if (_shelf_cache.attempted or bpy.app.background or _loading or _PACKAGE in sys.modules or
            available() or _external_extension()):
        return
    _shelf_cache.prepare(bpy.app.binary_path, sys.prefix, _ROOT, bpy.app.timers)


def ensure():
    """Load once, or share the existing registration without assuming its ownership."""
    global _owned, _loading, _error
    if _loading:
        return False
    if available():
        _error = ''
        return True
    _loading = True
    try:
        if (_owned or hasattr(bpy.types, 'VIEW3D_MT_nproto_tools') or
                any(name.startswith('nproto_') for owner in (bpy.types.WindowManager, bpy.types.Scene, bpy.types.Object)
                    for name in dir(owner)) or
                _external_extension()):
            raise _Unavailable('Incomplete NURBS registration. Check the existing extension and restart')
        with ExitStack() as stack:
            _register(_package(), stack)
            if not available():
                raise _Unavailable('CAD tools did not register')
            _owned = stack.pop_all()
        _error = ''
        return True
    except _Unavailable as exc:
        _error = str(exc)
        print('AxisMeld CAD:', _error)
        return False
    except Exception as exc:
        _error = str(exc) or type(exc).__name__
        traceback.print_exc()
        return False
    finally:
        _loading = False


@persistent
def restore_file(_unused):
    if not available() and any((obj.type == 'MESH' and 'nproto_brep' in obj) or 'nproto_hist' in obj
                               for obj in bpy.data.objects):
        ensure()


def register():
    if restore_file not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(restore_file)


def unregister():
    global _owned, _error
    if restore_file in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(restore_file)
    _shelf_cache.close(bpy.app.timers)
    owned, _owned, _error = _owned, None, ''
    if owned:
        owned.close()
