# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window. Select actual sphere Cast targets rather than sculpted meshes."""

import bpy
from axismeld import hotbox_catalog, menubar_catalog, modeling_adapter
from axismeld.modeling_registry import SPECS


_KEY = 'selection.sphere_cast_targets'


def _rows(nodes):
    for item in nodes:
        if item.get('command') == _KEY:
            yield item
        yield from _rows(item.get('children', ()))


def _case(api):
    for menus in (menubar_catalog.build_menubar()['menus'], hotbox_catalog.default_catalog()):
        row, = _rows(menus)
        assert row['label'] == 'Sphere Cast Control Objects'
        assert row['reason'] == SPECS[_KEY].difference

    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        owner = ctx.object
        owner_name = owner.name
        owner.data.attributes.new('.sculpt_mask', 'FLOAT', 'POINT').data[0].value = 1.0
        a, b, hidden, locked, other = [bpy.data.objects.new('R16 ' + name, None)
                                      for name in ('A', 'B', 'Hidden', 'Locked', 'Other')]
        for obj in (a, b, hidden, locked, other):
            ctx.collection.objects.link(obj)
        ctx.view_layer.update()
        hidden.hide_set(True)
        locked.hide_select = True

        def add(kind, target):
            mod = owner.modifiers.new('R16', 'CAST')
            mod.cast_type = kind
            mod.object = target

        add('SPHERE', hidden)
        add('SPHERE', locked)
        add('SPHERE', None)
        add('CYLINDER', other)
        add('CUBOID', other)
        ctx.view_layer.update()
        assert modeling_adapter.run(ctx, _KEY) == {'CANCELLED'}
        assert ctx.active_object == owner and set(ctx.selected_objects) == {owner}
        add('SPHERE', a)
        add('SPHERE', b)
        add('SPHERE', a)
        ctx.view_layer.update()
        b.select_set(True)
        ctx.view_layer.objects.active = b
        active_name = b.name
        assert bpy.ops.ed.undo_push(message='R16 sphere controls') == {'FINISHED'}
        assert modeling_adapter.run(ctx, _KEY) == {'FINISHED'}
        assert ctx.active_object == b and set(ctx.selected_objects) == {a, b}
        assert not hidden.select_get() and not locked.select_get()
        assert modeling_adapter.run(ctx, _KEY) == {'CANCELLED'}
    yield from api['wait'](5)
    yield from api['tap']('Z', ctrl=True, count=8)
    with api['view']():
        assert ctx.active_object.name == active_name
        assert {obj.name for obj in ctx.selected_objects} == {owner_name, active_name}


def cases():
    return [('sphere_cast_targets', _case)]
