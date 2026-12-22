# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory startup, background. Use an isolated preference directory."""
from types import SimpleNamespace
import bpy
import bmesh
from axismeld import cad_runtime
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

    def operator(self, identifier, **kwargs):
        self.rows.append(identifier)
        return SimpleNamespace()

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


with ctx.temp_override(area=area, region=region):
    mode = bpy.ops.axismeld.cad_mode
    assert not mode.poll() and not cad.active(ctx)
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert bpy.utils.keyconfig_set(preset)
    ctx.workspace['axismeld_maya_layout'] = 1
    assert mode.poll()
    native = ('object.mode_set', 'mode')
    assert menu(cad.VIEW3D_MT_axismeld_modes) == [native, 'axismeld.cad_mode']
    obj = ctx.active_object
    ctx.view_layer.objects.active = None
    original = tuple(a.module for a in ctx.preferences.addons)
    snap = ctx.tool_settings.use_snap
    source = cad._source(ctx)
    assert mode(source=source, enable=True) == OK
    assert mode(source=source, enable=True) == NO
    assert cad.active(ctx) and ctx.active_object is None
    assert menu(cad.VIEW3D_MT_axismeld_modes) == ['axismeld.cad_mode', native]
    entries = menu(cad.VIEW3D_MT_axismeld_cad)
    assert 'curve.primitive_nurbs_curve_add' in entries and 'VIEW3D_MT_surface_add' in entries
    assert 'VIEW3D_MT_snap' in entries and 'screen.userpref_show' not in entries
    if (cad_runtime._ROOT / '__init__.py').is_file():
        assert cad_runtime.available(), cad_runtime.error()
        assert {'axismeld.dock_page', 'VIEW3D_MT_nproto_tools', 'nproto.import_step',
                'nproto.export_step', 'nproto.import_iges', 'nproto.export_iges'} <= set(entries)
    else:
        assert cad_runtime.error() and 'axismeld.dock_page' not in entries
        assert 'VIEW3D_MT_nproto_tools' not in entries
    assert mode(source=source + 'stale', enable=False) == NO and cad.active(ctx)
    assert mode(source=source, enable=False) == OK and not cad.active(ctx)
    ctx.view_layer.objects.active = obj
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
        entries = menu(cad.VIEW3D_MT_axismeld_cad)
        assert 'curve.primitive_nurbs_curve_add' not in entries
        assert 'VIEW3D_MT_transform' in entries
        assert mode(source=source, enable=False) == OK
        assert ctx.edit_object == obj and before == [(tuple(v.co), v.select) for v in bm.verts]
    assert tuple(a.module for a in ctx.preferences.addons) == original and ctx.tool_settings.use_snap == snap
    assert mode(source=source, enable=True) == OK
    cad._clear(None)
    assert not cad.active(ctx)
    del ctx.workspace['axismeld_maya_layout']
    assert not mode.poll()
print('AXISMELD_CAD_MODE_PASS')
