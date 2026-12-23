# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Whole-mesh shading, link preservation, atomic failure and undo in a private viewport."""
from math import pi
import os
from pathlib import Path
import traceback
from unittest.mock import patch

import bpy
from axismeld import adapter, menubar_runtime, object_shading
from bl_ui import space_axismeld_shelf as shelf


def wait(count=6):
    for _ in range(count):
        yield


def normals(mesh):
    return tuple(tuple(round(c, 5) for c in n.vector) for n in mesh.corner_normals)


def flags(mesh):
    return sum(f.use_smooth for f in mesh.polygons), sum(e.use_edge_sharp for e in mesh.edges)


def suite():
    ctx = bpy.context
    assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']))
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    ctx.preferences.edit.use_global_undo = True
    win = ctx.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait()
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)

    def override():
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return ctx.temp_override(window=win, area=area, region=region)

    def menu(key):
        token = menubar_runtime.source_token(ctx)
        ok, reason = menubar_runtime.available(ctx, 'command', key, token)
        assert ok, (key, reason)
        assert menubar_runtime.run(ctx, 'command', key, token) == {'FINISHED'}, key

    def evaluate(name):
        ctx.view_layer.update()
        return bpy.data.objects[name].evaluated_get(ctx.evaluated_depsgraph_get()).data

    with override():
        assert bpy.ops.mesh.primitive_cylinder_add(vertices=16) == {'FINISHED'}
        src = ctx.object
        src.name = 'Edited'
        src.data.normals_split_custom_set_from_vertices([(1., 0., 0.)] * len(src.data.vertices))
        linked = src.copy()
        linked.name = 'Unselected'
        ctx.collection.objects.link(linked)
        linked.select_set(False)
        src.data.use_fake_user = True
        base = normals(src.data)
        assert src.data.has_custom_normals
        assert bpy.ops.mesh.primitive_cylinder_add(vertices=16, location=(3, 0, 0)) == {'FINISHED'}
        plain = ctx.object
        plain.name = 'Plain'
        src.select_set(True)
        assert bpy.ops.ed.undo_push(message='Two cylinders') == {'FINISHED'}
        menu('normals.soften_edges')
    yield from wait()

    def check(sharp):
        src, plain, linked = (bpy.data.objects[name] for name in ('Edited', 'Plain', 'Unselected'))
        assert ctx.mode == 'OBJECT' and ctx.active_object == plain
        assert set(ctx.selected_objects) == {src, plain}
        assert src.data == linked.data and src.data.has_custom_normals
        assert normals(src.data) == normals(evaluate('Unselected')) == base
        assert not linked.modifiers and not plain.modifiers
        assert len(src.modifiers) == 1, [(m.name, m.type) for m in src.modifiers]
        assert flags(evaluate('Edited')) == flags(plain.data) == (18, sharp), (flags(evaluate('Edited')), sharp)

    with override():
        check(0)
        menu('normals.harden_edges')
    yield from wait()
    with override():
        check(48)
        menu('normals.harden_by_angle')
    yield from wait()
    with override():
        check(32)
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    with override():
        check(48)
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    with override():
        check(0)
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    with override():
        src, plain = (bpy.data.objects[name] for name in ('Edited', 'Plain'))
        assert not src.modifiers and normals(src.data) == base and flags(plain.data) == (0, 0)
        assert 'normals.harden_by_angle' in {shelf._COMMANDS[k]['command'] for k in shelf.pages()['Poly Modeling']
                                            if isinstance(k, str) and k.startswith('#')}
        groups = set(bpy.data.node_groups)
        # Exercise both rollback directions: discard a newly attached modifier and restore raw flags.
        for failure, order in (('_apply_mesh', (src, plain)), ('_apply_modifier', (plain, src))):
            reports = []
            reporter = type('Probe', (), {'report': lambda self, level, text: reports.append((level, text))})()
            with patch.object(object_shading, failure, side_effect=RuntimeError('fixture')):
                assert object_shading.run(ctx, order, reporter, 'HARD', pi / 6) == {'CANCELLED'}
            assert reports == [({'WARNING'}, 'fixture')]
            assert set(bpy.data.node_groups) == groups and not src.modifiers and flags(plain.data) == (0, 0)
        ctx.view_layer.objects.active = src
        plain.select_set(False)
        assert adapter.run(ctx, 'object.modeling_harden_edges') == {'FINISHED'}
        assert flags(evaluate('Edited')) == (18, 48)
        src.modifiers.remove(src.modifiers[0])
        assert normals(evaluate('Edited')) == base
        assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
        assert not adapter.available(ctx, 'object.modeling_harden_edges')[0]
        assert not adapter.available(ctx, 'normals.soften_edges')[0]
    print('EDGE_SHADING_016_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(tick, first_interval=.4)
