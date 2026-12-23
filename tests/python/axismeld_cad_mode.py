# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory startup, background. Use an isolated preference directory."""
from types import SimpleNamespace
import bpy
import bmesh
from axismeld import cad_commands, cad_runtime
from bl_ui import space_axismeld_cad as cad

ctx = bpy.context
assert bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath
assert not cad._views
area = next(a for a in ctx.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
OK = {'FINISHED'}
NO = {'CANCELLED'}


class Entries:
    def __init__(self):
        self.rows = []
        self.buttons = []

    def operator(self, identifier, **kwargs):
        self.rows.append(identifier)
        op = SimpleNamespace()
        self.buttons.append((identifier, kwargs.get('text'), op))
        return op

    def row(self, **kwargs):
        return self

    def prop(self, owner, key, **kwargs):
        assert hasattr(owner, key)
        self.rows.append(key)

    def separator_spacer(self):
        pass

    def operator_enum(self, identifier, prop):
        self.rows.append((identifier, prop))

    def menu(self, name, **kwargs):
        self.rows.append(name)

    def separator(self):
        pass

    def label(self, **kwargs):
        pass


def menu(menu_type):
    ui = Entries()
    assert menu_type.poll(ctx)
    menu_type.draw(SimpleNamespace(layout=ui), ctx)
    return ui.rows


def mode_matrix(mesh):
    data = bpy.data
    native = ('object.mode_set', 'mode')
    group = data.objects.new('Group', None)
    if 'GROUP' in bpy.types.Object.bl_rna.properties['empty_display_type'].enum_items.keys():
        group.empty_display_type = 'GROUP'
    ctx.collection.objects.link(group)
    mesh.parent = group
    unavailable = [group]
    for name, block in (
            ('Locator', None), ('Camera', data.cameras.new('Camera')), ('Light', data.lights.new('Light', 'POINT')),
            ('Probe', data.lightprobes.new('Probe', 'SPHERE')), ('Speaker', data.speakers.new('Speaker')),
            ('Rig', data.armatures.new('Rig')), ('Lattice', data.lattices.new('Lattice')),
            ('Text', data.curves.new('Text', 'FONT')), ('Meta', data.metaballs.new('Meta')),
            ('Hair', data.hair_curves.new('Hair')), ('Cloud', data.pointclouds.new('Cloud')),
            ('Volume', data.volumes.new('Volume')), ('GP', data.grease_pencils.new('GP'))):
        obj = data.objects.new(name, block)
        ctx.collection.objects.link(obj)
        unavailable.append(obj)
    camera = unavailable[2]
    assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == OK
    surface = ctx.active_object
    assert bpy.ops.curve.primitive_nurbs_curve_add() == OK
    curve = ctx.active_object
    assert bpy.ops.curve.primitive_bezier_curve_add() == OK
    bezier = ctx.active_object
    poly = data.objects.new('Poly', data.curves.new('Poly', 'CURVE'))
    poly.data.splines.new('POLY').points.add(1)
    ctx.collection.objects.link(poly)
    ctx.view_layer.update()
    assert len({o.type for o in unavailable + [mesh, curve, surface]}) == 16
    mode = bpy.ops.curve.axismeld_cad_mode
    for obj in unavailable + [mesh, group, camera, surface, camera, curve, bezier, poly]:
        ctx.view_layer.objects.active = obj
        supports = obj not in unavailable
        assert mode.poll() == supports, obj.name
        assert menu(cad.VIEW3D_MT_axismeld_modes) == [native] + ['curve.axismeld_cad_mode'] * supports
        assert not cad.active(ctx)
        if supports and obj in (mesh, surface):
            assert mode(enable=True, source=cad._source(ctx)) == OK and cad.active(ctx)
    if cad_runtime.available():
        locator = unavailable[1]
        ctx.view_layer.objects.active = locator
        assert not mode.poll()
        locator.nproto_section.is_section = True
        assert mode.poll() and mode(enable=True, source=cad._source(ctx)) == OK
        assert cad.active(ctx)
        locator.nproto_section.is_section = False
        assert not cad.active(ctx) and menu(cad.VIEW3D_MT_axismeld_modes) == [native]
    ctx.view_layer.objects.active = mesh
    mesh.parent = None
    for item in unavailable + [surface, curve, bezier, poly]:
        data.objects.remove(item, do_unlink=True)
    mesh.select_set(True)
    ctx.view_layer.update()


with ctx.temp_override(area=area, region=region):
    mode = bpy.ops.curve.axismeld_cad_mode
    assert not mode.poll() and not cad.active(ctx)
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert bpy.utils.keyconfig_set(preset)
    ctx.workspace['axismeld_maya_layout'] = 1
    assert bpy.ops.mesh.primitive_cube_add() == OK
    assert mode.poll()
    native = ('object.mode_set', 'mode')
    assert menu(cad.VIEW3D_MT_axismeld_modes) == [native, 'curve.axismeld_cad_mode']
    obj = ctx.active_object
    ctx.view_layer.objects.active = None
    original = tuple(a.module for a in ctx.preferences.addons)
    snap = ctx.tool_settings.use_snap
    source = cad._source(ctx)
    assert mode(source=source, enable=True) == OK
    assert mode(source=source, enable=True) == NO
    assert cad.active(ctx) and ctx.active_object is None
    ui = Entries()
    cad.VIEW3D_MT_axismeld_modes.draw(SimpleNamespace(layout=ui), ctx)
    assert [name for _, name, _ in ui.buttons] == ['Object Mode', 'CAD Mode']
    assert [op.enable for _, _, op in ui.buttons] == [False, True]
    entries = menu(cad.VIEW3D_MT_axismeld_cad)
    assert 'curve.primitive_nurbs_curve_add' in menu(cad.VIEW3D_MT_axismeld_cad_curves)
    assert 'VIEW3D_MT_surface_add' in menu(cad.VIEW3D_MT_axismeld_cad_surfaces)
    assert 'use_snap' in menu(cad.VIEW3D_MT_axismeld_cad_modify)
    assert 'screen.userpref_show' not in entries
    if (cad_runtime._ROOT / '__init__.py').is_file():
        assert cad_runtime.available(), cad_runtime.error()
        assert {'screen.axismeld_dock_page', 'VIEW3D_MT_nproto_tools'} <= set(entries)
        assert {'nproto.import_step', 'nproto.export_step', 'nproto.import_iges',
                'nproto.export_iges'} == set(menu(cad.VIEW3D_MT_axismeld_cad_exchange))
        keys = [k for k in cad_commands.CURVES + cad_commands.SURFACES if k != '|']
        assert len(keys) == len(set(keys)) and set(keys) == cad_commands.ITEMS.keys()
        assert {'cad_rebuild_curve', 'cad_join_curves', 'cad_loft', 'cad_sweep', 'cad_trim'} <= set(keys)
        icons = bpy.types.UILayout.bl_rna.functions['operator'].parameters['icon'].enum_items.keys()
        for name, (_, _, icon, command) in cad_commands.ITEMS.items():
            assert icon in icons
            assert getattr(bpy.ops.nproto, command.split('.')[1]).get_rna_type().name
        assert all(cad_commands.allowed(ctx, key) for key in ('cad_draw_line', 'cad_loft', 'cad_sweep', 'cad_trim'))
        assert not any(cad_commands.allowed(ctx, key) for key in ('cad_join', 'cad_rebuild_curve', 'cad_edit_cvs'))
        assert cad_commands.invoke(ctx, 'not_valid') == NO
    else:
        assert cad_runtime.error() and 'screen.axismeld_dock_page' not in entries
        assert 'VIEW3D_MT_nproto_tools' not in entries
    assert mode(source=source + 'stale', enable=False) == NO and cad.active(ctx)
    assert mode(source=source, enable=False) == OK and not cad.active(ctx)
    mode_matrix(obj)
    assert mode(source=source, enable=True) == OK
    assert bpy.ops.object.mode_set(mode='EDIT') == OK
    assert not cad.active(ctx) and mode(source=source, enable=True) == NO
    bm = bmesh.from_edit_mesh(obj.data)
    vert = next(iter(bm.verts))
    vert.co.x += .125
    before = [(tuple(v.co), v.select) for v in bm.verts]
    source = cad._source(ctx)
    for _ in range(2):
        assert mode(source=source, enable=True) == OK and cad.active(ctx)
        ui = Entries()
        cad.VIEW3D_MT_axismeld_modes.draw(SimpleNamespace(layout=ui), ctx)
        assert [name for _, name, _ in ui.buttons][:3] == ['Object Mode', 'Edit Mode', 'Sculpt Mode']
        assert ui.buttons[-1][1] == 'CAD Mode' and all('Exit' not in name for _, name, _ in ui.buttons)
        same = ui.buttons[1][2]
        assert not same.enable and same.source == source
        ui = Entries()
        cad.draw_menus(ui, ctx)
        cad.draw_buttons(ui, ctx)
        assert not any('mesh' in row.lower() for row in ui.rows)
        for cls, _label in cad._GROUPS:
            entries = menu(cls)
            assert not any('mesh' in row.lower() or row.startswith('transform.') for row in entries)
        assert mode(source=same.source, enable=same.enable) == OK
        assert ctx.edit_object == obj and before == [(tuple(v.co), v.select) for v in bm.verts]
    assert tuple(a.module for a in ctx.preferences.addons) == original and ctx.tool_settings.use_snap == snap
    assert mode(source=source, enable=True) == OK
    cad._clear(None)
    assert not cad.active(ctx)
    del ctx.workspace['axismeld_maya_layout']
    assert not mode.poll()
print('AXISMELD_CAD_MODE_PASS')
