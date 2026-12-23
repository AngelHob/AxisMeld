# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in an isolated factory process with the bundled or optional CAD runtime active.

Use --background --offline-mode --python-exit-code 1 --python <this file>
-- --output <directory> [--module bl_ext.<repo>.nurbs_modeling], or call run()
from the private-repository launcher. No registration, preference writes or GUI input.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import tomllib


def _package(bpy, module):
    if not module:
        names = [a.module for a in bpy.context.preferences.addons
                 if a.module.rsplit('.', 1)[-1] == 'nurbs_modeling']
        assert len(names) == 1, ('Expected one enabled NURBS Proto extension', names)
        module = names[0]
    pkg = sys.modules[module]
    manifest = Path(pkg.__file__).with_name('blender_manifest.toml')
    if module == 'axismeld_nurbs':
        expected = Path(sys.prefix).resolve() / 'lib' / 'site-packages' / module
        assert manifest.parent.resolve() == expected and not manifest.exists()
        assert 'NURBS Proto 0.20.1' in (expected / 'AXISMELD.txt').read_text(encoding='utf-8')
        assert not pkg.hints.NPROTO_AP_preferences.is_registered
    else:
        with manifest.open('rb') as stream:
            info = tomllib.load(stream)
        assert info['version'] == '0.20.1', info['version']
    assert hasattr(bpy.context.scene, 'nproto_settings')
    assert pkg.toolgroups.VIEW3D_MT_nproto_tools.is_registered
    assert pkg.toolgroups.VIEW3D_PT_nproto_surfaces.is_registered
    return pkg


def _inputs(bpy, pkg):
    wm = bpy.context.window_manager
    for name in ('movetool', 'toolpopup', 'toolpie', 'cvs', 'removeedges'):
        assert not getattr(getattr(pkg, name), '_keymaps', ()), name
    for name in ('curvesel', 'subsel'):
        picker = getattr(pkg, name)
        assert not picker.RUN['on'], name
        assert not bpy.app.timers.is_registered(picker._start_picker), name
    assert not any(op.bl_idname in {'NPROTO_OT_curve_picker', 'NPROTO_OT_subsel_picker'}
                   for win in wm.windows for op in win.modal_operators)
    counts = {}
    for layer in ('addon', 'user'):
        config = getattr(wm.keyconfigs, layer)
        count = 0
        for km in config.keymaps if config else ():
            if km.name not in {'Object Mode', 'Mesh', 'Curve', 'Lattice', '3D View', 'Window'}:
                continue
            for item in km.keymap_items:
                count += 1
                menu = getattr(item.properties, 'name', '') if item.idname in {
                    'wm.call_menu', 'wm.call_menu_pie'} else ''
                assert not (item.idname.startswith('nproto.') or menu.startswith('VIEW3D_MT_nproto')), (
                    layer, km.name, item.idname, item.type, menu)
        counts[layer] = count
    return dict(scanned=counts, addon_available=wm.keyconfigs.addon is not None,
                keymaps='checked' if wm.keyconfigs.addon is not None else 'unavailable',
                dispatch='requires a GUI input test')


def _cube(bpy):
    obj = bpy.context.scene.objects['Cube']
    mesh = obj.data
    assert obj.type == 'MESH' and len(mesh.vertices) == 8 and len(mesh.polygons) == 6
    return (mesh.name, tuple(tuple(row) for row in obj.matrix_world), sorted(obj.keys()), sorted(mesh.keys()),
            [tuple(v.co) for v in mesh.vertices], [tuple(e.vertices) for e in mesh.edges],
            [tuple(p.vertices) for p in mesh.polygons],
            [(a.name, a.domain, a.data_type) for a in mesh.attributes if not a.name.startswith('.')])


def _profile(bpy, name, y):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    spline = data.splines.new('NURBS')
    spline.points.add(3)
    for x, p in enumerate(spline.points):
        p.co = (x, y, 0, 1)
    spline.order_u = 4
    spline.use_endpoint_u = True
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return obj


def _geometry(pkg, obj, width, solid):
    from mathutils import Vector

    assert pkg.store.is_nurbs(obj) and len(obj.data.polygons) > 0, obj.name
    # Read the persisted kernel representation independently of the viewport cache.
    text = obj[pkg.store.PROP_BREP]
    body = pkg.store.brep_from_text(text)
    assert bool(body.is_manifold_solid()) == solid, obj.name
    assert body.face_count() == (6 if solid else 1), (obj.name, body.face_count())
    volume = abs(body.volume(1e-6)) if solid else 0.
    assert math.isclose(volume, 3 * width * .2 if solid else 0, abs_tol=.002), volume
    half = .1 if solid else 0.
    expected = (0, 0, -half, 3, width, half)
    bbox = pkg.kernel.load().brep_bounding_box(body, True)
    exact = [float(x) for p in bbox for x in obj.matrix_world @ Vector(tuple(p))]
    verts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    display = [f(axis) for f in (min, max) for axis in zip(*verts)]
    for bounds in (exact, display):
        assert len(bounds) == 6 and all(abs(x - y) < .002 for x, y in zip(bounds, expected)), (
            obj.name, bounds, expected)
    return dict(name=obj.name, faces=body.face_count(), polygons=len(obj.data.polygons),
                volume=volume, exact=exact, display=display, brep_sha256=sha256(text.encode()).hexdigest())


def _history(pkg, obj, op, sources):
    h = pkg.features.history(obj)
    assert h and h['op'] == op and [o.name for o, ref in h['inputs']] == sources, (obj.name, op, sources)


def _partial_failure(bpy, solid, target):
    """A failed second body must not silently replace the last good export."""
    layer = bpy.context.view_layer
    bad = solid.copy()
    bpy.context.scene.collection.objects.link(bad)
    baseline = target.read_bytes()
    files = set(target.parent.iterdir())
    try:
        bad.name = 'Nonuniform offset'
        bad.scale.x = 1.75
        bad.select_set(True)
        layer.update()
        assert set(bpy.context.selected_objects) == {bad, solid}
        try:
            bpy.ops.nproto.export_step(filepath=str(target), unit='MM', use_selection=True,
                                      curves=False, check_existing=False)
        except RuntimeError as exc:
            message = str(exc)
            assert bad.name in message and 'non-uniform scale' in message, message
        else:
            raise AssertionError('Failed export did not explain which object was skipped')
        assert target.read_bytes() == baseline
        assert set(target.parent.iterdir()) == files
    finally:
        bpy.data.objects.remove(bad, do_unlink=True)
        layer.update()


def _iges_roundtrip(bpy, pkg, solid, target, result):
    """Check actual IGES geometry and a partial write against the last valid file."""
    from unittest.mock import patch

    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    options = dict(filepath=str(target), unit='MM', use_selection=True, curves=False,
                   mode='SOLIDS', check_existing=False)
    assert bpy.ops.nproto.export_iges(**options) == {'FINISHED'}
    baseline = target.read_bytes()
    assert baseline.splitlines()[-1][72:73] == b'T'
    result['iges_sha256'] = sha256(baseline).hexdigest()
    layer = bpy.context.view_layer
    existing = set(bpy.data.objects.keys())
    assert bpy.ops.nproto.import_iges(filepath=str(target), join=True, curves=False) == {'FINISHED'}
    layer.update()
    imported, = bpy.context.selected_objects
    assert set(bpy.data.objects.keys()) - existing == {imported.name} and imported.data != solid.data
    result['iges'] = _geometry(pkg, imported, 3, True)
    solid.select_set(True)
    assert set(bpy.context.selected_objects) == {solid, imported}
    assert bpy.ops.nproto.export_iges(**options) == {'FINISHED'}
    # A one-body rewrite can be byte-identical to the first round-trip file.
    both_bodies = target.read_bytes()
    assert len(both_bodies) > len(baseline)
    files = set(target.parent.iterdir())
    exporter = pkg.iges_export.IgesExporter
    body = exporter.body

    def fail_one(self, obj):
        if obj == imported:
            raise ValueError('Injected IGES body failure')
        return body(self, obj)

    with patch.object(exporter, 'body', fail_one):
        try:
            bpy.ops.nproto.export_iges(**options)
        except RuntimeError as exc:
            assert imported.name in str(exc) and 'Injected IGES body failure' in str(exc), exc
        else:
            raise AssertionError(f'Partial export succeeded, overwritten={target.read_bytes() != both_bodies}')
    assert target.read_bytes() == both_bodies
    assert set(target.parent.iterdir()) == files
    result['iges_partial_failure_preserved'] = True


def _workflow(bpy, pkg, step, blend, result):
    ctx = bpy.context
    assert bpy.app.factory_startup and not bpy.data.filepath and ctx.mode == 'OBJECT'
    assert not ctx.scene.objects, 'Use a fresh AxisMeld factory scene'
    assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    cube = _cube(bpy)
    settings = ctx.scene.nproto_settings
    settings.construction_history = settings.live_update = True
    settings.pause_rebuild = False
    a, b = _profile(bpy, 'Guide A', 0), _profile(bpy, 'Guide B', 2)
    guides = [a.name, b.name]
    ctx.view_layer.update()
    inputs = json.dumps([[name, 'S0'] for name in guides])
    assert bpy.ops.nproto.loft(inputs=inputs) == {'FINISHED'}
    sheet = ctx.active_object
    ctx.view_layer.update()
    _history(pkg, sheet, 'loft', guides)
    result['loft'] = _geometry(pkg, sheet, 2, False)

    for point in b.data.splines[0].points:
        point.co.y = 3
    ctx.view_layer.update()
    # A background process has no timer loop. Flush the actual dependency-graph queue.
    pkg.history.settle_now()
    ctx.view_layer.update()
    result['rebuilt'] = _geometry(pkg, sheet, 3, False)
    assert result['loft']['brep_sha256'] != result['rebuilt']['brep_sha256']
    assert list(ctx.selected_objects) == [sheet]
    assert bpy.ops.nproto.thicken(distance=.2, symmetric=True) == {'FINISHED'}
    solid = ctx.active_object
    ctx.view_layer.update()
    _history(pkg, solid, 'thicken', [sheet.name])
    result['solid'] = _geometry(pkg, solid, 3, True)
    assert list(ctx.selected_objects) == [solid]
    assert bpy.ops.nproto.export_step(filepath=str(step), unit='MM', use_selection=True,
                                      curves=False) == {'FINISHED'}
    raw = step.read_bytes()
    assert raw.startswith(b'ISO-10303-21;') and raw.count(b'MANIFOLD_SOLID_BREP(') == 1
    result['step_sha256'] = sha256(raw).hexdigest()
    _partial_failure(bpy, solid, step)
    result['partial_failure_preserved'] = True
    existing = set(bpy.data.objects.keys())
    assert bpy.ops.nproto.import_step(filepath=str(step), stitch=True, curves=False) == {'FINISHED'}
    ctx.view_layer.update()
    imported, = ctx.selected_objects
    assert set(bpy.data.objects.keys()) - existing == {imported.name} and imported.data != solid.data
    result['imported'] = _geometry(pkg, imported, 3, True)
    if pkg.__name__ == 'axismeld_nurbs':
        _iges_roundtrip(bpy, pkg, imported, step.with_suffix('.igs'), result)
    assert _cube(bpy) == cube
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend), check_existing=False) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    bpy.context.view_layer.update()
    assert Path(bpy.data.filepath).samefile(blend) and _cube(bpy) == cube
    objects = bpy.context.scene.objects
    result['reopened'] = {}
    for key in ('rebuilt', 'solid', 'imported'):
        previous = result[key]
        obj = objects[previous['name']]
        current = _geometry(pkg, obj, 3, key != 'rebuilt')
        assert current['brep_sha256'] == previous['brep_sha256'], key
        result['reopened'][key] = current
    _history(pkg, objects[result['rebuilt']['name']], 'loft', guides)
    _history(pkg, objects[result['solid']['name']], 'thicken', [result['rebuilt']['name']])


def run(output, module=None):
    import bpy

    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    root = Path(output).resolve()
    root.mkdir(parents=True, exist_ok=True)
    step, blend, log = (root / name for name in ('solid.step', 'workflow.blend', 'result.json'))
    if any(p.exists() or p.is_symlink() for p in (step, blend, log)):
        raise FileExistsError('Use fresh test outputs')
    result = dict(passed=False, background=bpy.app.background, version=bpy.app.version_string)
    try:
        pkg = _package(bpy, module)
        result['module'] = pkg.__name__
        result['extension_version'] = '0.20.1'
        result['before'] = _inputs(bpy, pkg)
        _workflow(bpy, pkg, step, blend, result)
        result['after'] = _inputs(bpy, _package(bpy, pkg.__name__))
        result['passed'] = True
    finally:
        with log.open('x', encoding='utf8') as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
    print('AXISMELD_NURBS_OK', flush=True)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--module')
    if argv is None:
        argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    args = parser.parse_args(argv)
    return run(args.output, args.module)


if __name__ == '__main__':
    main()
