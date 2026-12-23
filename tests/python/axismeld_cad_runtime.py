# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated packaged build, -b --factory-startup --offline-mode --python-exit-code 1."""
from contextlib import ExitStack
import json
from pathlib import Path
import runpy
import sys

import bpy

from axismeld import cad_runtime as cad


def preferences():
    return (tuple(addon.module for addon in bpy.context.preferences.addons),
            bpy.context.window_manager.keyconfigs.active.name)


def clear():
    cad.unregister()
    assert not cad.available()
    assert not hasattr(bpy.types.Scene, 'nproto_settings')
    assert not hasattr(bpy.types.WindowManager, 'nproto_face_cvs')
    for event in ('load_post', 'save_pre', 'undo_post', 'redo_post', 'depsgraph_update_post'):
        assert not any(fn.__module__.startswith('axismeld_nurbs.') for fn in getattr(bpy.app.handlers, event))
    cad.register()


def check_bounds(snapping):
    """Compare the original kernel candidate predicate, including view changes."""
    import numpy as np
    from itertools import product
    from axismeld import cad_snap_bounds

    original = snapping.MeshTarget.near
    identity = np.eye(4)
    corners = np.array(list(product((-.25, .25), repeat=3)))
    camera = identity.copy()
    camera[3, 2] = 6.0
    with ExitStack() as stack:
        cad_snap_bounds.register(snapping, stack)
        for cls in (snapping.MeshTarget, snapping.SurfaceTarget):
            target = object.__new__(cls)
            target.box = corners
            projections = []

            class CountingView(snapping.View):
                def project(self, points):
                    projections.append(1)
                    return super().project(points)

            for matrix, width in ((identity, 800), (identity, 800), (identity, 1000), (camera, 1000)):
                old = snapping.View(matrix, identity, width, 600)
                new = CountingView(matrix, identity, width, 600)
                for coords in product((0, 288, 289, 512, 513, 800), (0, 213, 388, 600)):
                    mouse = np.asarray(coords, float)
                    assert target.near(new, mouse) == original(target, old, mouse)
            assert len(projections) == 3
    assert snapping.MeshTarget.near is original


def run():
    assert bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
    assert 'axismeld_nurbs' not in sys.modules and not cad.available()
    before = preferences()
    cad.register()
    assert bpy.app.handlers.load_post.count(cad.restore_file) == 1
    assert cad.ensure() and cad.ensure(), cad.error()
    pkg = sys.modules['axismeld_nurbs']
    assert pkg.kernel.available()
    check_bounds(pkg.snapping)
    assert not pkg.hints.NPROTO_AP_preferences.is_registered
    assert pkg.history._on_undo in bpy.app.handlers.undo_post
    assert pkg.history._on_undo in bpy.app.handlers.redo_post
    assert not pkg.jobs._spares
    checks = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))
    checks['_inputs'](bpy, pkg)
    clear()
    # A compatible registration owned by someone else must survive our unregister.
    with ExitStack() as other:
        cad._register(pkg, other)
        assert cad.ensure() and cad._owned is None
        cad.unregister()
        assert cad.available()
    cad.register()
    # A mid-registration class collision must unwind only classes we installed.
    conflict = pkg.step_import.NPROTO_OT_import_step
    bpy.utils.register_class(conflict)
    try:
        assert not cad.ensure() and cad.error()
        assert conflict.is_registered and not pkg.toolgroups.VIEW3D_PT_nproto_curves.is_registered
    finally:
        bpy.utils.unregister_class(conflict)
    assert cad.ensure(), cad.error()
    ctx = bpy.context
    ctx.scene.nproto_settings.construction_history = True
    ctx.scene.nproto_settings.live_update = True
    names = [checks['_profile'](bpy, 'Guide', y).name for y in (0, 2)]
    ctx.view_layer.update()
    assert bpy.ops.nproto.loft(inputs=json.dumps([[name, 'S0'] for name in names])) == {'FINISHED'}
    sheet = ctx.active_object.name
    path = Path(bpy.app.tempdir) / 'cad-runtime.blend'
    assert not path.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    clear()
    assert bpy.ops.wm.open_mainfile(filepath=str(path)) == {'FINISHED'}
    assert cad.available() and cad._owned and not cad.error()
    assert bpy.app.handlers.load_post.count(pkg.fileload._on_load) == 1
    checks['_history'](pkg, bpy.data.objects[sheet], 'loft', names)
    checks['_geometry'](pkg, bpy.data.objects[sheet], 2, False)
    assert bpy.ops.ed.undo_push(message='Before guide edit') == {'FINISHED'}
    for point in bpy.data.objects[names[1]].data.splines[0].points:
        point.co.y = 3
    ctx.view_layer.update()
    pkg.history.settle_now()
    ctx.view_layer.update()
    checks['_geometry'](pkg, bpy.data.objects[sheet], 3, False)
    assert bpy.ops.ed.undo_push(message='After guide edit') == {'FINISHED'}
    for operation, width in ((bpy.ops.ed.undo, 2), (bpy.ops.ed.redo, 3)):
        assert operation() == {'FINISHED'}
        pkg.history.settle_now()
        checks['_geometry'](pkg, bpy.data.objects[sheet], width, False)
        checks['_history'](pkg, bpy.data.objects[sheet], 'loft', names)
    assert preferences() == before and not pkg.jobs._spares
    clear()
    print('AXISMELD_CAD_RUNTIME_PASS')


if __name__ == '__main__':
    run()
