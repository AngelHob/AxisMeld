# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross-object UV revision on a verified, isolated copy of the animated Field controller."""

from pathlib import Path
import hashlib
import json
import os
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector
from axismeld.uv_editor import brush, precision

C = bpy.context
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
ORIGINAL = Path(os.environ['FIELD_EXAMPLE']).resolve(strict=True)
INPUT_SHA = '9e97a2cd8c57a5cf2ff27bd898266bc744f143a31cd320329b5cb41f1a959129'
ATLAS, MASK = 'Print · 02', 'Mask · 02'
LABELS = (ATLAS, MASK)
SPARE = '备用件 · 同网格'
NAMES = ('软键.001', '软键.002')
DONE = {'FINISHED'}
assert __debug__ and bpy.app.axismeld_version == '0.1.16' and not bpy.app.background
assert not bpy.app.online_access and not bpy.data.filepath and not ORIGINAL.is_relative_to(OUT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(OUT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.filepaths.save_version = 0
META = json.loads((Path(bpy.app.binary_path).parent / 'AxisMeld-build.json').read_bytes())
assert META['projectVersion'] == bpy.app.axismeld_version
RESULT = dict(passed=False, source=META['sourceCommit'], version=META['projectVersion'], input=INPUT_SHA)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record():
    (OUT / 'result.json').write_text(json.dumps(RESULT, indent=2, ensure_ascii=False), encoding='utf8')


def pause(n=5):
    for _ in range(n):
        yield


def view(win, area):
    region = area.axismeld_active_view_region if area.type == 'VIEW_3D' else None
    region = region or next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=win, area=area, region=region)


def main():
    win, = (w for w in C.window_manager.windows if not w.parent)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    return view(win, area)


def objects():
    return [C.scene.objects[name] for name in NAMES]


def uv_snapshot():
    result = {}
    for obj in objects():
        data = obj.data
        if data.is_editmode:
            bm = bmesh.from_edit_mesh(data)
            bm.faces.ensure_lookup_table()
            layers = bm.loops.layers.uv
            for name in LABELS:
                result[obj.name, name] = tuple((tuple(loop[layers[name]].uv), loop[layers[name]].pin_uv)
                                               for face in bm.faces for loop in face.loops)
        else:
            for name in LABELS:
                layer = data.uv_layers[name]
                result[obj.name, name] = tuple((tuple(item.vector), pin.value)
                                               for item, pin in zip(layer.uv, layer.pin, strict=True))
    return result


def checksum(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def uv_digest(uv):
    return checksum([(k, v) for k, v in sorted(uv.items())])


def scene_digest():
    # Deliberately exclude UVs under test. Check every face loop, material index,
    # animation shape coordinates, material slots and referenced mesh name.
    assert C.mode == 'OBJECT' and not bpy.data.libraries
    assert C.scene.objects[SPARE].data == objects()[0].data
    rows = []
    for obj in sorted(C.scene.objects, key=lambda x: x.name):
        d = obj.data
        entry = [obj.name, obj.type, d.name, [slot.name for slot in d.materials]]
        if obj.type == 'MESH':
            entry += [[tuple(v.co) for v in d.vertices], [tuple(e.vertices) for e in d.edges],
                      [(tuple(f.vertices), f.material_index) for f in d.polygons],
                      [a.name for a in d.uv_layers]]
            if d.shape_keys:
                entry += [(k.name, k.relative_key.name, [tuple(v.co) for v in k.data])
                          for k in d.shape_keys.key_blocks]
            for uv in d.uv_layers:
                if uv.name not in LABELS:
                    entry.append([tuple(co.vector) for co in uv.uv])
        else:
            entry.append(d.body)
        rows.append(entry)
    return checksum(rows)


def select():
    assert bpy.ops.object.select_all(action='DESELECT') == DONE
    for obj in objects():
        obj.select_set(True)
    C.view_layer.objects.active = objects()[1]
    C.view_layer.update()


def save(name):
    destination = OUT / (name + '.blend')
    assert not destination.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(destination), relative_remap=False, compress=True) == DONE
    RESULT[name] = digest(destination)
    record()
    return destination


def select_patch():
    ts = C.tool_settings
    ts.use_uv_select_sync = True
    ts.mesh_select_mode = (True, False, False)
    ts.uv_sticky_select_mode = 'SHARED_LOCATION'
    ts.use_proportional_edit = ts.use_snap_uv = False
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    assert bpy.ops.mesh.select_all(action='SELECT') == DONE
    chosen = {}
    for obj in objects():
        bm = bmesh.from_edit_mesh(obj.data)
        assert bm.loops.layers.uv.active.name == ATLAS
        if not bm.uv_select_sync_valid:
            bm.uv_select_sync_from_mesh(sticky_select_mode=ts.uv_sticky_select_mode)
        for face in bm.faces:
            face.uv_select = False
        loops = [loop for f in bm.faces for loop in f.loops]
        uv = bm.loops.layers.uv[ATLAS]
        chosen[obj.name] = {i for i, l in enumerate(loops) if l[uv].uv.y >= .65 and not l[uv].pin_uv
                            and not .505 <= l[uv].uv.x <= .53}
        assert 1 < len(chosen[obj.name]) < len(loops)
        for i, loop in enumerate(loops):
            loop.uv_select_vert = i in chosen[obj.name]
            loop.uv_select_edge = False
        bm.uv_select_sync_to_mesh()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    assert len(C.objects_in_mode_unique_data) == 2
    return chosen


def matching(actual, expected, msg):
    assert actual.keys() == expected.keys(), msg
    for key, values in actual.items():
        for i, (item, wanted) in enumerate(zip(values, expected[key], strict=True)):
            assert item == wanted, (msg, key, i, item, wanted)


def load(path):
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == DONE
    yield from pause(18)


def event(key, xy, value='PRESS', frames=4):
    with uv_view():
        C.window.event_simulate(type=key, value=value, x=C.region.x + xy[0], y=C.region.y + xy[1])
    yield from pause(frames)


def uv_view():
    win, = (w for w in C.window_manager.windows if w.parent)
    area = next(a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
    return view(win, area)


def screen(co):
    reg = C.region
    p = reg.view2d.view_to_region(*co, clip=False)
    assert 0 < p[0] < reg.width and 0 < p[1] < reg.height, (tuple(co), p)
    return p


def place(chosen, before):
    with uv_view():
        value = C.window_manager.axismeld_uv_fields
        value.axis, value.move_snap, value.move_increment = 'OFF', 'ABS', .125
        value.keep_spacing, value.pivot = False, 4
        value.pivot_region = value.custom_pivot = False
        assert bpy.ops.wm.tool_set_by_id(name='builtin.move', space_type='IMAGE_EDITOR') == DONE
    yield from pause()
    with uv_view():
        from axismeld.uv_editor.geometry import maps
        selection = {m.obj.name: len(m.selected) for m in maps(C)}
        assert selection == {key: len(indices) for key, indices in chosen.items()}, (selection, chosen.keys())
        pos = [co for name in NAMES for i, (co, _) in enumerate(before[name, ATLAS]) if i in chosen[name]]
        pivot = (Vector(tuple(map(min, zip(*pos)))) + Vector(tuple(map(max, zip(*pos))))) * .5
        other = [Vector(p) for p, b in before[NAMES[1], ATLAS] if .505 <= p[0] <= .53]
        assert other
        end = screen(min(other, key=lambda p: (p-pivot).length_squared))
        mouse = Vector(C.region.view2d.region_to_view(*end))
        pixel = Vector(C.region.view2d.region_to_view(1, 1)) - Vector(C.region.view2d.region_to_view(0, 0))
        scale = Vector((1 / pixel.x, 1 / pixel.y))
        target = min(other, key=lambda p: ((p - mouse)*scale).length_squared)
        movement = target - pivot
        assert .005 < movement.length < .055
        start = screen((.35, .535))
        print('FIELD_MARK', tuple(pivot), tuple(target), selection, flush=True)
    yield from event('MOUSEMOVE', start, 'NOTHING')
    yield from event('LEFTMOUSE', start)
    yield from event('MOUSEMOVE', end, 'NOTHING')
    assert precision._active
    yield from event('V', end)
    yield from event('LEFTMOUSE', end, 'RELEASE')
    yield from event('V', end, 'RELEASE')
    assert not precision._active
    with uv_view():
        after = uv_snapshot()
        for (obj, label), coords in before.items():
            for i, (co, pin) in enumerate(coords):
                moved = label == ATLAS and i in chosen[obj]
                actual, flag = after[obj, label][i]
                assert pin == flag
                if moved:
                    assert not pin and (Vector(co)+movement-Vector(actual)).length < 1.e-6, (obj, i, co, actual, tuple(movement))
                else:
                    assert actual == co, (obj, label, i, co, actual)
        RESULT.update(moved=selection, pivot=list(pivot), target=list(target), targetObject=NAMES[1],
                      afterPlacement=uv_digest(after))
        record()
    return after


def smudge(before):
    with uv_view():
        for obj in objects():
            obj.data.uv_layers.active_index = obj.data.uv_layers.find(MASK)
        C.tool_settings.uv_sculpt_all_islands = False
        fields = C.window_manager.axismeld_uv_fields
        fields.brush_size, fields.brush_strength, fields.brush_falloff = 32, .28, 1.
        fields.brush_pin_border = False
        fields.move_snap = 'OFF'
        assert bpy.ops.ed.undo_push(message='Before refining the Mask') == DONE
    yield from pause()
    with uv_view():
        assert all(o.data.uv_layers.active.name == MASK for o in objects())
        matching(uv_snapshot(), before, 'change active map')
        point = min((Vector(p) for p, b in before[NAMES[1], MASK] if p[0] < 1 and not b),
                    key=lambda p: (p-Vector((.58, .815))).length)
        start = screen(point)
        assert bpy.ops.uv.axismeld_uv_stroke('INVOKE_REGION_WIN', action='smudge') == {'RUNNING_MODAL'}
    yield from event('MOUSEMOVE', start, 'NOTHING')
    yield from event('LEFTMOUSE', start)
    assert brush._active
    for dx, dy in ((2, 1), (6, 4), (13, 8), (18, 9), (24, 7)):
        end = (start[0]+dx, start[1]+dy)
        yield from event('MOUSEMOVE', end, 'NOTHING', 2)
    yield from event('LEFTMOUSE', end, 'RELEASE')
    assert not brush._active
    with uv_view():
        changed = []
        after = uv_snapshot()
        for key, coords in before.items():
            for i, (co, b) in enumerate(coords):
                actual, flag = after[key][i]
                assert flag == b
                if actual != co:
                    assert key == (NAMES[1], MASK) and not b and co[0] < 1 and co[1] > .65, (key, i, co, actual)
                    changed.append(i)
        assert 0 < len(changed) < len(before[NAMES[1], MASK])
        RESULT.update(maskEdits=len(changed), revised=uv_digest(after))
        record()
        print('FIELD_EDIT', len(changed), flush=True)
        assert bpy.ops.ed.undo() == DONE
    yield from pause(9)
    with uv_view():
        matching(uv_snapshot(), before, 'Mask undo')
        assert bpy.ops.ed.redo() == DONE
    yield from pause(9)
    with uv_view():
        matching(uv_snapshot(), after, 'Mask redo')
        RESULT.update(undo=True, redo=True)
        record()
    return after


def suite():
    seed = json.loads((ORIGINAL.parent/'result.json').read_bytes())
    assert seed['passed'] and seed['Base016'] == digest(ORIGINAL) == INPUT_SHA
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from load(ORIGINAL)
    with main():
        assert C.workspace.get('axismeld_maya_layout') and len(C.scene.objects) == 129
        assert objects()[0].data.users >= 2 and len(C.scene.objects) == seed['objects']
        assert scene_digest() == seed['scene']
        before = uv_snapshot()
        assert uv_digest(before) == seed['baseline']
        RESULT.update(scene=seed['scene'], baseline=seed['baseline'], pinCount=seed['pinCount'],
                      objects=seed['objects'], loops=seed['loops'], instance=SPARE, maps=LABELS)
        record()
        select()
        chosen = select_patch()
        assert bpy.ops.screen.axismeld_open_editor(editor='UV') == DONE
    yield from pause(20)
    with uv_view():
        C.space_data.image = bpy.data.images['Controller · 2 to 1']
        assert tuple(C.space_data.image.size) == (1024, 512)
        assert bpy.ops.image.view_all(fit_view=True) == DONE
        matching(uv_snapshot(), before, 'entered edit')
    yield from pause(12)
    placed = yield from place(chosen, before)
    (OUT/'placement.json').write_text(json.dumps(sorted(placed.items())), encoding='utf8')
    edited = yield from smudge(placed)
    (OUT/'mask.json').write_text(json.dumps(sorted(edited.items())), encoding='utf8')
    yield from pause(6)
    with uv_view():
        assert bpy.ops.screen.screenshot_area(filepath=str(OUT/'UV-016.png')) == DONE
        assert bpy.ops.wm.window_close() == DONE
    yield from pause(15)
    with main():
        assert C.mode == 'EDIT_MESH'
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        for obj in objects():
            obj.data.uv_layers.active_index = obj.data.uv_layers.find(ATLAS)
        C.view_layer.update()
        matching(uv_snapshot(), edited, 'exit edit')
        assert scene_digest() == seed['scene'], 'geometry, materials or shapes changed'
        candidate = save('Field-016')
    yield from pause(5)
    for path, snapshot in ((ORIGINAL, before), (candidate, edited)):
        yield from load(path)
        with main():
            assert Path(bpy.data.filepath).resolve() == path and C.workspace.get('axismeld_maya_layout')
            matching(uv_snapshot(), snapshot, 'reload '+path.stem)
            assert all(o.data.uv_layers.active.name == ATLAS for o in objects())
            assert scene_digest() == seed['scene'] and C.scene.objects[SPARE].data == objects()[0].data
    yield from pause(15)
    with main():
        assert bpy.ops.screen.screenshot_area(filepath=str(OUT/'Field-016.png')) == DONE
    assert digest(ORIGINAL) == INPUT_SHA and digest(candidate) == RESULT['Field-016']
    RESULT.update(reopenedBoth=True, originalPreserved=True, instancePreserved=True, passed=True)
    record()
    print('AXISMELD_016_FIELD_PASS', RESULT['objects'], RESULT['moved'], RESULT['maskEdits'], flush=True)


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        record()
        sys.stdout.flush()
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1., persistent=True)
