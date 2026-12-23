# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3. Interrupt Duplicate Special immediately before its second collection link."""

import inspect
import os
from pathlib import Path
import sys

import bpy
from axismeld import duplicate_special as special, quick_sets as quick, view_isolation as isolate
from bl_ui.space_axismeld_layout import is_maya_panel


def _inventory():
    # Include IDs that are not reachable from the active scene.
    return tuple(tuple(sorted((item.session_uid, item.name, item.users, item.use_fake_user)
                              for item in group))
                 for group in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.collections))


def _snapshot(ctx, names, token, tag):
    obj, witness = (bpy.data.objects[name] for name in names[:2])
    mesh, orphan = (bpy.data.meshes[name] for name in names[2:4])
    material = bpy.data.materials[names[4]]
    assert obj.data == mesh and mesh.users == 1 and orphan.users == 0
    assert tuple(mesh.materials) == (material,) and tuple(orphan.materials) == (material,)
    assert material.users == 2 and material.diffuse_color[:] == (.25, .5, .75, 1)
    assert ctx.active_object == obj and tuple(ctx.selected_objects) == (obj,)
    assert quick.members(ctx.scene, token) == (witness, obj)
    assert {o for o in ctx.scene.objects if tag in getattr(o, isolate.TAGS).split()} == {obj}
    assert (tag, names[0], 1) in isolate.bookmarks(ctx.scene)

    def data(m):
        return (tuple(v.co[:] for v in m.vertices), tuple(e.vertices[:] for e in m.edges),
                tuple(p.vertices[:] for p in m.polygons), tuple(v.value for v in m.attributes['RC id'].data))

    return dict(ids=_inventory(), geometry=(data(mesh), data(orphan)), matrix=tuple(map(tuple, obj.matrix_world)),
                marker=witness.location[:], slots=tuple(slot.material.session_uid for slot in obj.material_slots),
                selection=tuple(sorted((o.session_uid, o.select_get()) for o in ctx.view_layer.objects)),
                sets=getattr(ctx.scene, quick.SETS), bookmarks=getattr(ctx.scene, isolate.BOOKMARKS),
                tags=tuple(sorted((o.session_uid, getattr(o, quick.TAGS), getattr(o, isolate.TAGS),
                                   tuple(sorted(c.session_uid for c in o.users_collection)))
                                  for o in ctx.scene.objects)),
                pins=dict(quick._known[ctx.scene.session_uid, token]), last=special._last)


def _interrupt(ctx, kind, log):
    op = bpy.ops.object.axismeld_m3_duplicate_special
    assert op.poll()
    code = special._build.__code__
    lines, first = inspect.getsourcelines(special._build)
    link, = (first + i for i, line in enumerate(lines) if line.strip() == 'collection.objects.link(new)')
    checkpoints = []
    source = ctx.active_object
    collection, = source.users_collection
    original_mesh = source.data.session_uid

    def at_link(frame, event, _arg):
        if event == 'line' and frame.f_lineno == link:
            local = frame.f_locals
            # Save plain values only. The second object will be freed by the exception handler.
            checkpoints.append((
                local['settings'][0], local['obj'].session_uid, local['collection'].session_uid,
                tuple((o.session_uid, o.data.session_uid, tuple(c.session_uid for c in o.users_collection))
                      for o in local['outputs']),
                tuple(m.session_uid for m in local['meshes'])))
            if len(checkpoints) == 2:
                raise RuntimeError('RC test interruption before second link')
        return at_link

    def trace(frame, event, _arg):
        if event == 'call' and frame.f_code is code:
            return at_link
        return None

    previous = sys.gettrace()
    assert previous is None, 'Do not displace an active debugger'
    try:
        sys.settrace(trace)
        outcome = op('EXEC_DEFAULT', True, geometry=kind, count=3, offset=(4, -2, 1),
                     rotation=(.125, .25, -.5), factor=(-1, 2, .5))
    finally:
        sys.settrace(previous)
    assert sys.gettrace() is previous
    log('RC_COPY_INTERRUPT', kind, link, outcome, checkpoints)
    assert outcome == {'CANCELLED'} and len(checkpoints) == 2
    for n, (mode, uid, owner, outputs, meshes) in enumerate(checkpoints, 1):
        assert (mode, uid, owner) == (kind, source.session_uid, collection.session_uid)
        assert len(outputs) == n and len({uid, *(row[0] for row in outputs)}) == n + 1
        assert outputs[-1][2] == ()
        if n == 2:
            assert outputs[0][:2] == checkpoints[0][3][0][:2] and outputs[0][2] == (owner,)
        if kind == 'COPY':
            assert len({original_mesh, *meshes}) == n + 1 and tuple(row[1] for row in outputs) == meshes
        else:
            assert not meshes and all(row[1] == original_mesh for row in outputs)
        assert {row[0] for row in outputs}.isdisjoint(o.session_uid for o in bpy.data.objects)
        assert set(meshes).isdisjoint(m.session_uid for m in bpy.data.meshes)


def _exercise(api, kind):
    ctx = bpy.context
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not bpy.app.online_access and bpy.app.factory_startup and '--enable-event-simulate' in sys.argv
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(api['root'].resolve())
    with api['view']():
        assert is_maya_panel(ctx) and ctx.mode == 'OBJECT' and ctx.preferences.edit.use_global_undo
        prefix = 'RC Rollback ' + kind
        names = (prefix, prefix + ' witness', prefix, prefix + '.001', prefix + ' material')
        assert not any(name in group for name, group in zip(
            names, (bpy.data.objects, bpy.data.objects, bpy.data.meshes, bpy.data.meshes, bpy.data.materials)))
        original_selection = sorted(o.name for o in ctx.selected_objects)
        original_active = ctx.active_object.name if ctx.active_object else None
        assert bpy.ops.ed.undo_push(message='RC before rollback fixture') == {'FINISHED'}
        mesh = bpy.data.meshes.new(prefix)
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 2, 0)], [], [(0, 1, 2)])
        mesh.update()
        attr = mesh.attributes.new('RC id', 'INT', 'POINT')
        for i, row in enumerate(attr.data):
            row.value = i + 17
        material = bpy.data.materials.new(names[4])
        material.diffuse_color = (.25, .5, .75, 1)
        mesh.materials.append(material)
        orphan = mesh.copy()
        assert orphan.name == names[3] and orphan.users == 0
        orphan.vertices[0].co.z = 9
        orphan.attributes['RC id'].data[0].value = 403
        obj = bpy.data.objects.new(prefix, mesh)
        witness = bpy.data.objects.new(names[1], None)
        ctx.collection.objects.link(obj)
        ctx.collection.objects.link(witness)
        for other in ctx.selected_objects:
            other.select_set(False)
        obj.location, obj.scale = (2, -3, 5), (.5, 1.5, 2)
        obj.select_set(True)
        ctx.view_layer.objects.active = obj
        ctx.view_layer.update()
        token = quick.edit(bpy.data, ctx.scene, 'CREATE', name=prefix, members=[witness, obj])
        tag = isolate.edit(bpy.data, ctx.scene, 'CREATE', name=prefix, members=[obj])
        assert bpy.ops.ed.undo_push(message='RC rollback baseline') == {'FINISHED'}
        witness.location.x = 37
        ctx.view_layer.update()
        assert bpy.ops.ed.undo_push(message='RC rollback sentinel') == {'FINISHED'}
    yield from api['wait'](5)
    with api['view']():
        initial = _snapshot(ctx, names, token, tag)
        assert initial['marker'] == (37, 0, 0)
        _interrupt(ctx, kind, api['log'])
        assert _snapshot(ctx, names, token, tag) == initial
    yield from api['wait'](6)
    with api['view']():
        assert _snapshot(ctx, names, token, tag) == initial
        # A cancelled duplicate must not add an undo step. Resolve all IDs anew.
        assert bpy.ops.ed.undo() == {'FINISHED'}
        assert bpy.data.objects[names[1]].location.x == 0 and ctx.active_object.name == prefix
        assert tuple(o.name for o in quick.members(ctx.scene, token)) == (names[1], prefix)
        assert (tag, prefix, 1) in isolate.bookmarks(ctx.scene) and special._last == initial['last']
        assert bpy.ops.ed.redo() == {'FINISHED'}
        assert bpy.data.objects[names[1]].location.x == 37
        assert bpy.ops.ed.undo() == {'FINISHED'} and bpy.ops.ed.undo() == {'FINISHED'}
        assert prefix not in bpy.data.objects and prefix not in bpy.data.meshes
        assert names[3] not in bpy.data.meshes and names[4] not in bpy.data.materials
        assert sorted(o.name for o in ctx.selected_objects) == original_selection
        assert (ctx.active_object.name if ctx.active_object else None) == original_active
        api['log']('RC_COPY_ROLLBACK_OK', kind, initial['last'])
    yield from api['wait'](5)


def cases():
    return [('copy_rollback', lambda api: _exercise(api, 'COPY')),
            ('instance_rollback', lambda api: _exercise(api, 'INSTANCE'))]
