# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Short, UI-independent compatibility checks inside a stock Blender build.

Run with --background --factory-startup --offline-mode --disable-autoexec
--python-exit-code 1 --python <path to this file>. No AxisMeld installation,
custom Blender properties, edited preferences or user files required.
"""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import bpy


assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
assert not bpy.app.online_access and not hasattr(bpy.types.WindowManager, 'axismeld_uv_fields')
MODULES = Path(__file__).resolve().parents[2] / 'scripts/modules'
sys.path.insert(0, str(MODULES))
from axismeld.uv_editor import boundaries, buttons, geometry, lightmap, material_filter, materials, rectangle, save
from axismeld.uv_editor import seams, selection, sets, settings, solvers
from axismeld.workflows import uv


C = bpy.context
DONE = {'FINISHED'}


def native_signature():
    assert Path(geometry.__file__).resolve().is_relative_to(MODULES)
    assert all(hasattr(bpy.app.handlers, s) for s in ('save_pre', 'save_post', 'save_post_fail'))
    assert 'show_edge_seams' in bpy.types.View3DOverlay.bl_rna.properties
    assert all(hasattr(bpy.types, name) for name in ('IMAGE_HT_header', 'IMAGE_HT_tool_header'))
    for cls in solvers.classes:
        if not hasattr(cls, 'operation'):
            continue
        rna = getattr(bpy.ops.uv, cls.operation).get_rna_type().properties
        for key, prop in cls.__annotations__.items():
            assert key in rna, (cls.operation, key)
            if 'items' in prop.keywords:
                items = {item[0] for item in prop.keywords['items']}
                assert items <= set(rna[key].enum_items.keys()), (key, items)
    picking = (('uv.select', {'location', 'deselect_all'}),
               ('uv.select_box', {'xmin', 'ymin', 'xmax', 'ymax', 'wait_for_input', 'mode'}))
    for name, args in (*buttons.NATIVE.values(), *(v[3:] for v in uv.EDITOR_ACTIONS.values()), *picking):
        if '.axismeld_' in name:
            continue
        group, identifier = name.split('.')
        rna = getattr(getattr(bpy.ops, group), identifier).get_rna_type().properties
        assert set(args) <= set(rna.keys()), (name, args)
    assert {'mouse_prev_press_x', 'mouse_prev_press_y'} <= set(bpy.types.Event.bl_rna.properties.keys())
    assert {'display_aspect', 'is_runtime_data'} <= set(bpy.types.Image.bl_rna.properties.keys())
    assert 'stretch_opacity' in bpy.types.SpaceUVEditor.bl_rna.properties
    assert 'layers_uv_select_src' in bpy.types.DataTransferModifier.bl_rna.properties
    print('NATIVE_API', bpy.app.version_string, bpy.app.build_hash.decode())


def sample():
    bpy.ops.object.select_all(action='DESELECT')
    data = bpy.data.meshes.new('UV upgrade')
    vertices = [(i, j, 0.) for j in (0, 1) for i in range(3)]
    data.from_pydata(vertices, [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    data.update()
    for i in range(2):
        data.materials.append(bpy.data.materials.new('Slot'))
        layer = data.uv_layers.new(name=('A', 'B')[i])
        for l in data.loops:
            x, y, _ = vertices[l.vertex_index]
            layer.uv[l.index].vector = (.1 + x * .33 + i, .1 + y * .5)
    data.polygons[1].material_index = 1
    data.uv_layers.active_index = 0
    obj = bpy.data.objects.new('UV upgrade', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    return data


def current():
    return geometry.maps(C)[0]


def native_data():
    data = sample()
    fields = C.window_manager.axismeld_uv_fields
    original = sets._copy(data, 1)
    for key in uv.MASKS:
        assert selection.select_mask(C, key, 0) == DONE and C.tool_settings.use_uv_select_sync
        assert buttons.active_mask(C.tool_settings) == key
    assert set(material_filter.used(C)) == {1, 2}
    assert material_filter.apply(C, 'mat_filter', 2) == DONE
    assert [f.hide for f in current().bm.faces] == [True, False] and material_filter.filter_id(C) == 2
    assert material_filter.apply(C, 'mat_filter', 0) == DONE
    assert not any(f.hide for f in current().bm.faces) and material_filter._LAYER not in data.attributes
    fields.select_id = 2
    assert materials.select(C, 'mat_faces', 0) == DONE
    assert [f.select for f in current().bm.faces] == [False, True]
    assert materials.select(C, 'mat_shells', 0) == DONE
    assert all(f.select for f in current().bm.faces)
    assert rectangle.rectangularize(C, 'rectangularize', 0) == DONE
    for op, args in (('smart_project', {}), ('arrange_islands', {}), ('align', {'axis': 'ALIGN_S'})):
        assert solvers.solve(C, op, **args) == DONE
    sets._write(data, 0, original)
    m = current()
    m.bm.faces.active = m.faces[0]
    shared = next(e for e in m.bm.edges if e.is_manifold)
    shared.seam = True
    assert solvers.solve(C, 'follow_active_quads', mode='LENGTH_AVERAGE') == DONE
    assert shared.seam and len(current().shells) == 1
    for method in ('ANGLE_BASED', 'CONFORMAL', 'MINIMUM_STRETCH'):
        assert solvers.solve(C, 'unwrap', method=method) == DONE
        assert len(current().shells) == 1 and shared.seam
    shared.seam = False
    selection.select_mask(C, 'edge', 0)
    m = current()
    m.select(edges=[l for l in m.loops if l.edge.is_manifold])
    assert seams.cut(C, 'split', 0) == DONE and len(current().shells) == 2
    assert not any(e.seam for e in current().bm.edges)
    assert selection.select(C, 'uv_seams', 0) == DONE and sum(e.select for e in current().bm.edges) == 1
    assert seams.sew(C, 'sew', 0) == DONE and len(current().shells) == 1
    assert seams.cut(C, 'split', 0) == DONE
    selection.select_mask(C, 'face', 0)
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    assert solvers.solve(C, 'unwrap', method='ANGLE_BASED') == DONE and len(current().shells) == 2
    assert bpy.ops.uv.pack_islands('EXEC_REGION_WIN', margin=.001) == DONE
    with boundaries.solver_input(C):
        assert sum(e.seam for e in current().bm.edges) == 1
    assert not any(e.seam for e in current().bm.edges)
    plan = lightmap._packed(C, SimpleNamespace(new_set=True, share_space=True, quality=12, margin=.1))
    assert len(plan) == 1 and len(plan[0][-1]) == 8
    assert sets._copy(data, 1) == original
    for e in current().bm.edges:
        e.seam = True
    snapshots = []
    save._strip(data, snapshots)
    assert not any(e.seam for e in current().bm.edges)
    save._restore_snapshots(snapshots)
    assert all(e.seam for e in current().bm.edges)
    assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    assert data.attributes.get('uv_seam')
    save._strip(data, snapshots)
    assert not data.attributes.get('uv_seam')
    return data


def native_display(data):
    from axismeld.uv_editor import colors, image_view, visual

    with visual.preview_maps(C, visual.objects(C)) as views:
        view = next(m for m in views if m.obj.data == data)
        assert len(view.shells) == 2 and not view.selected
    area = C.space_data
    old = area.image
    image = bpy.data.images.new('Display', 3, 2, alpha=True, float_buffer=True)
    image.pixels[:] = [.18, .15, .1, .625] * 6
    pixels = tuple(image.pixels)
    area.image = image
    image_view.present(C, adjustments=colors.Adjustment(exposure=1.))
    assert abs(area.image.pixels[0] - .36) < .0001 and area.image.pixels[3] == .625
    image_view.present(C, adjustments=colors.Adjustment(view_transform='Raw', use_view_transform=True))
    assert .025 < area.image.pixels[0] < .03
    image_view.release(area)
    assert area.image == image and tuple(image.pixels) == pixels and not image_view._previews
    area.image = old
    bpy.data.images.remove(image)
    print('NATIVE_DISPLAY_PASS')


def check():
    native_signature()
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    area.ui_type = 'UV'
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(area=area, region=region):
        data = native_data()
        native_display(data)
        name = data.name
    with TemporaryDirectory() as tmp:
        path = str(Path(tmp) / 'test.blend')
        assert bpy.ops.wm.save_as_mainfile(filepath=path, copy=True) == DONE
        save.restore()
        assert bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False) == DONE
        data = bpy.data.meshes[name]
        assert not data.attributes.get('uv_seam') and not any(e.use_seam for e in data.edges)
        assert data.uv_layers.keys() == ['A', 'B']
        assert [tuple(l.uv[1].vector) != tuple(l.uv[4].vector) for l in data.uv_layers] == [True, False]


def registration():
    # Register only the UV entry point in this clean background process.
    # Do not draw or save here. Those hooks expect the AxisMeld workspace.
    sys.path.insert(0, str(MODULES.parent / 'startup'))
    try:
        import uv_axismeld as entry
    finally:
        sys.path.pop(0)
    assert Path(entry.__file__).resolve() == MODULES.parent / 'startup/uv_axismeld.py'

    def handlers():
        names = ('load_pre', 'save_pre', 'save_post', 'save_post_fail', 'undo_post', 'redo_post')
        return {n: tuple(getattr(bpy.app.handlers, n)) for n in names}

    # Gizmos lack is_registered. A registered class owns its RNA descriptor.
    before = handlers()
    for _ in range(2):
        assert not any('bl_rna' in vars(cls) for cls in entry._classes)
        entry.register()
        try:
            assert hasattr(bpy.types.WindowManager, 'axismeld_uv_fields')
            assert all('bl_rna' in vars(cls) for cls in entry._classes)
            keys = entry.shortcuts._items
            doubles = {(bool(item.shift), bool(item.ctrl)) for _, item in keys
                       if item.idname == 'uv.axismeld_uv_double_select' and item.type == 'LEFTMOUSE'
                       and item.value == 'DOUBLE_CLICK'}
            assert doubles == {(False, False), (True, False), (False, True)}
            assert len(keys) == len(uv.SHORTCUTS) + len(uv.MARKING_KEYS) + 9 + 2 * len(entry.precision.TOOLS)
            active = handlers()
            assert active != before
            entry.register()
            assert handlers() == active
        finally:
            entry.unregister()
        assert not entry.shortcuts._items and not entry.precision._held and not entry.picking._boxes
        assert handlers() == before
        assert not hasattr(bpy.types.WindowManager, 'axismeld_uv_fields')
        assert not any('bl_rna' in vars(cls) for cls in entry._classes)
    print('NATIVE_REGISTRATION_PASS', len(entry._classes))


bpy.utils.register_class(settings.AXISMELD_PG_uv_row)
bpy.utils.register_class(settings.AXISMELD_PG_uv_fields)
bpy.types.WindowManager.axismeld_uv_fields = bpy.props.PointerProperty(type=settings.AXISMELD_PG_uv_fields)
try:
    check()
finally:
    save.restore()
    material_filter.unregister()
    del bpy.types.WindowManager.axismeld_uv_fields
    bpy.utils.unregister_class(settings.AXISMELD_PG_uv_fields)
    bpy.utils.unregister_class(settings.AXISMELD_PG_uv_row)

registration()
print('NATIVE_COMPAT_PASS')
