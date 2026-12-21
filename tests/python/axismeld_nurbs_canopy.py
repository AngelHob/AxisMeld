# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate a curved, editable canopy in a fresh, isolated NURBS Proto test profile."""
import json
import math
from pathlib import Path
import runpy

from mathutils import Vector


def _section(bpy, name, y, width, rise, base):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    profile = data.splines.new('NURBS')
    profile.points.add(3)
    for p, (u, v) in zip(profile.points, ((-1, 0), (-.92, 1), (.92, 1), (1, 0))):
        p.co = (width * u, y, base + v * rise, 1)
    profile.order_u = 4
    profile.use_endpoint_u = True
    data.resolution_u = 32
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return obj


def _read(pkg, obj):
    body = pkg.store.brep_from_text(obj[pkg.store.PROP_BREP])
    assert body.is_manifold_solid() and body.face_count() == 6
    volume = abs(body.volume(1e-6))
    assert math.isfinite(volume) and volume > 0
    return volume


def example(bpy, module, output):
    ctx = bpy.context
    helpers = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))
    pkg = helpers['_package'](bpy, module)
    root = Path(output)
    root.mkdir(exist_ok=False)
    assert not bpy.data.filepath and ctx.mode == 'OBJECT'
    assert set(ctx.scene.objects.keys()) == {'Camera', 'Cube', 'Light'}
    assert not bpy.data.libraries and not bpy.app.online_access
    # Only the untouched factory objects in this process may be removed.
    assert bpy.ops.object.select_all(action='SELECT') == {'FINISHED'}
    assert bpy.ops.object.delete(use_global=False) == {'FINISHED'}
    ctx.scene.name = 'Canopy'
    settings = ctx.scene.nproto_settings
    settings.construction_history = settings.live_update = True
    settings.pause_rebuild = False
    sections = (
        ('Profile A', -2.75, 1.65, 1.40, .04),
        ('Profile B', 0., 2.0, 2.30, .22),
        ('Profile C', 2.75, 1.70, 1.82, .12),
    )
    profiles = [_section(bpy, *section) for section in sections]
    ctx.view_layer.update()
    refs = json.dumps([[guide.name, 'S0'] for guide in profiles])
    assert bpy.ops.nproto.loft(inputs=refs) == {'FINISHED'}
    ctx.view_layer.update()
    sheet = ctx.active_object
    helpers['_history'](pkg, sheet, 'loft', [p.name for p in profiles])
    assert bpy.ops.nproto.thicken(distance=.08, symmetric=True) == {'FINISHED'}
    ctx.view_layer.update()
    solid = ctx.active_object
    helpers['_history'](pkg, solid, 'thicken', [sheet.name])
    original = _read(pkg, solid)
    print('CURVED', original, len(solid.data.polygons), flush=True)
    mat = bpy.data.materials.new('Glazed ceramic')
    mat.diffuse_color = (.086, .34, .42, 1.)
    mat.roughness = .3
    mat.metallic = .25
    solid.data.materials.append(mat)
    for area in ctx.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        view = area.spaces.active
        view.shading.color_type = 'MATERIAL'
        view.region_3d.view_location = (0, 0, .85)
        view.region_3d.view_rotation = Vector((-7, 6, -4)).to_track_quat('-Z', 'Y')
        view.region_3d.view_distance = 9.
    assert not bpy.data.libraries
    blend = root / 'Canopy.blend'
    step = root / 'Canopy.step'
    name = solid.name
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend), check_existing=False) == {'FINISHED'}
    assert bpy.ops.nproto.export_step(filepath=str(step), unit='MM', use_selection=True,
                                     curves=False) == {'FINISHED'}
    assert step.read_bytes().count(b'MANIFOLD_SOLID_BREP(') == 1
    assert bpy.ops.nproto.import_step(filepath=str(step), stitch=True, curves=False) == {'FINISHED'}
    ctx.view_layer.update()
    obj, = ctx.selected_objects
    assert obj != solid
    imported = _read(pkg, obj)
    print('IMPORTED', imported, 'relative error', abs(imported/original - 1), flush=True)
    assert math.isclose(original, imported, rel_tol=.001)
    assert bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False) == {'FINISHED'}
    ctx.view_layer.update()
    restored = _read(pkg, bpy.data.objects[name])
    assert math.isclose(restored, original, rel_tol=1e-7)
    assert len(ctx.scene.objects) == 5
    return dict(name=name, volume=original, imported=imported, reopened=restored)
