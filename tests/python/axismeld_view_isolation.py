# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise isolation in two real viewports, then reopen the fixture in a fresh process."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import traceback


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    program = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    source = output / 'isolation.blend'
    for stage in ('save', 'reopen'):
        root = output / stage
        root.mkdir()
        env = isolated_environment(root)
        command = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
                   '--window-geometry', '20', '20', '1620', '960']
        if stage == 'reopen':
            command.append(str(source))
        command.extend(['--python-exit-code', '1', '--python', str(Path(__file__).resolve())])
        log = root / 'events.log'
        if os.name == 'nt':
            from axismeld_monitor_runner import run_private
            result = run_private(command, env, log, timeout=120)
            code = result['returncode']
            print(stage, result, flush=True)
        else:
            with log.open('wb') as out:
                code = subprocess.run(command, env=env, stdout=out, stderr=subprocess.STDOUT, timeout=120).returncode
        content = log.read_bytes()
        if code or b'Traceback' in content or ('ISOLATION_PASS ' + stage).encode() not in content:
            sys.stdout.buffer.write(content[-3500:])
            raise SystemExit('Failed ' + stage)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if stage == 'save':
            expected = digest
        assert digest == expected, 'Reopen changed the saved fixture'
        print('PASS', stage, digest, flush=True)
    print('AXISMELD_VIEW_ISOLATION_PASS', flush=True)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from axismeld import adapter, hotbox_runtime, view_isolation as iso

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
FILE = ROOT.parent / 'isolation.blend'
STAGE = ROOT.name
assert __debug__ and not bpy.app.background
assert Path(bpy.utils.user_resource('CONFIG')).resolve() == ROOT / 'user/config'
C.preferences.use_preferences_save = False


def settle(n=7):
    for _ in range(n):
        yield


def override(window, area):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=window, area=area, region=region)


def select(obj=None):
    for target in C.view_layer.objects:
        target.select_set(target == obj)
    if obj is not None:
        C.view_layer.objects.active = obj


def check_members(*expected):
    actual = set(iso.current(C))
    assert actual == set(expected), ([ob.name for ob in actual], [ob.name for ob in expected])


def toggle():
    assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}


def create(name):
    assert bpy.ops.view3d.axismeld_isolation_bookmark(action='CREATE', name=name) == {'FINISHED'}
    rows = iso.bookmarks(C.scene)
    assert rows[-1][1] == name
    return rows[-1][0]


def recall(token=''):
    selected = {o.session_uid for o in C.view_layer.objects if o.select_get()}
    active = C.view_layer.objects.active
    scene = getattr(C.scene, iso.BOOKMARKS)
    tags = {o.session_uid: getattr(o, iso.TAGS) for o in C.view_layer.objects}
    assert bpy.ops.view3d.axismeld_isolation_recall(token=token) == {'FINISHED'}
    C.view_layer.update()
    assert active == C.view_layer.objects.active
    assert selected == {o.session_uid for o in C.view_layer.objects if o.select_get()}
    assert scene == getattr(C.scene, iso.BOOKMARKS)
    assert tags == {o.session_uid: getattr(o, iso.TAGS) for o in C.view_layer.objects}


def popup(window, area, shot, token='', *, hotbox=False, confirm=False):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2
    window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from settle()
    with override(window, area):
        if hotbox:
            command = 'display.isolation_bookmark'
            assert adapter.available(C, command)[0]
            result = hotbox_runtime.dispatch(C, command)
            assert result == {'RUNNING_MODAL'}, result
        elif token:
            assert bpy.ops.view3d.axismeld_isolation_bookmark('INVOKE_DEFAULT', token=token) == {'RUNNING_MODAL'}
        else:
            result = bpy.ops.wm.call_menu(name='VIEW3D_MT_axismeld_isolation_bookmarks')
            assert result in ({'FINISHED'}, {'INTERFACE'})
    yield from settle()
    with C.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (shot + '.png'))) == {'FINISHED'}
    if confirm and token:
        with override(window, area):
            iso.edit(bpy.data, C.scene, 'RENAME', token=token, name='Newer edit')
    for value in ('PRESS', 'RELEASE'):
        window.event_simulate(type='RET' if confirm else 'ESC', value=value, x=x, y=y)
        yield from settle(3)
    yield from settle()


def suite():
    yield from settle(12)
    window = next(w for w in C.window_manager.windows if not w.parent)
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    print('ISOLATION_BUILD', STAGE, bpy.app.binary_path, bpy.app.build_hash, flush=True)
    assert C.scene.bl_rna.properties[iso.BOOKMARKS].is_hidden
    assert bpy.types.Object.bl_rna.properties[iso.TAGS].is_hidden
    if STAGE == 'reopen':
        assert Path(bpy.data.filepath).resolve() == FILE
        assert bpy.data.objects.get('TemporaryIsolatedObject') is None
        cube = bpy.data.objects['外壳']
        light = bpy.data.objects['Light']
        with override(window, area):
            assert not iso.has_previous(C)
            rows = iso.bookmarks(C.scene)
            assert [r[1] for r in rows] == ['外壳组', 'Light', '空组', 'Removed']
            assert C.space_data.local_view is None
            select(light)
            toggle()
            check_members(light)
            recall(rows[0][0])
            check_members(cube)
            recall(rows[1][0])
            check_members(light)
            assert bpy.ops.view3d.axismeld_isolation_recall(token=rows[3][0]) == {'CANCELLED'}
            check_members(light)
            recall(rows[2][0])
            check_members()
            recall()
            check_members(light)
            toggle()
            token = rows[0][0]
            assert bpy.ops.ed.undo_push(message='Isolation fixture') == {'FINISHED'}
            assert bpy.ops.view3d.axismeld_isolation_bookmark('EXEC_DEFAULT', True, action='DELETE',
                                                        token=token) == {'FINISHED'}
            assert token not in getattr(cube, iso.TAGS) and iso.bookmarks(C.scene) == rows[1:]
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from settle()
        with override(window, area):
            cube = bpy.data.objects['外壳']
            assert token in getattr(cube, iso.TAGS) and iso.bookmarks(C.scene) == rows
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from settle()
        with override(window, area):
            cube = bpy.data.objects['外壳']
            assert token not in getattr(cube, iso.TAGS) and iso.bookmarks(C.scene) == rows[1:]
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from settle()
        with override(window, area):
            cube = bpy.data.objects['外壳']
            sibling = cube.copy()
            C.scene.collection.objects.link(sibling)
            assert token in getattr(sibling, iso.TAGS)
            library = ROOT / 'linked.blend'
            source = bpy.data.objects.new('Linked', None)
            bpy.data.libraries.write(str(library), {source})
            bpy.data.objects.remove(source)
            digest = hashlib.sha256(library.read_bytes()).hexdigest()
            with bpy.data.libraries.load(str(library), link=True) as (_, linked):
                linked.objects = ['Linked']
            remote = linked.objects[0]
            assert remote.library is not None
            C.scene.collection.objects.link(remote)
            C.view_layer.update()
            select(cube)
            remote.select_set(True)
            toggle()
            check_members(cube, remote)
            for action in ('CREATE', 'UPDATE'):
                result = bpy.ops.view3d.axismeld_isolation_bookmark(action=action, name='Rejected',
                                                             token=token if action == 'UPDATE' else '')
                assert result == {'CANCELLED'}
                check_members(cube, remote)
                assert cube.select_get() and remote.select_get()
                assert iso.bookmarks(C.scene) == rows and not remote.is_property_set(iso.TAGS)
            recall(token)
            check_members(cube, sibling)
            recall()
            check_members(cube, remote)
            toggle()
            assert digest == hashlib.sha256(library.read_bytes()).hexdigest()
            print('ISOLATION_UNDO_LINKED_PASS', flush=True)
        return

    assert STAGE == 'save' and not bpy.data.filepath and not FILE.exists()
    with override(window, area):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from settle(12)
    left, right = sorted((a for a in window.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
    cube, light = bpy.data.objects['Cube'], bpy.data.objects['Light']
    hidden = [(obj, obj.hide_get(), obj.hide_render, obj.hide_viewport, obj.users) for obj in C.view_layer.objects]
    with override(window, left):
        assert not adapter.available(C, 'display.isolation_bookmark')[0]
        assert hotbox_runtime.dispatch(C, 'display.isolation_bookmark') == {'CANCELLED'}
        select(cube)
        toggle()
        check_members(cube)
        assert not C.scene.is_property_set(iso.BOOKMARKS)
        assert not any(o.is_property_set(iso.TAGS) for o in C.view_layer.objects)
        camera = C.space_data.region_3d.view_matrix.copy()
        # Bookmark the local view while an object outside it is selected in the Outliner.
        select(light)
        body = create('Body')
        assert bpy.ops.view3d.axismeld_isolation_bookmark(action='RENAME', token=body, name='外壳组') == {'FINISHED'}
        assert bpy.ops.view3d.axismeld_isolation_bookmark(action='CREATE', name=' 外壳组 ') == {'CANCELLED'}
        assert bpy.ops.view3d.axismeld_isolate_members(action='ADD') == {'FINISHED'}
        check_members(cube, light)
        assert bpy.ops.view3d.axismeld_isolate_members(action='LOAD') == {'FINISHED'}
        check_members(light)
        assert bpy.ops.view3d.axismeld_isolate_members(action='REMOVE') == {'FINISHED'}
        check_members()
        recall()
        check_members(light)
        select()
        assert not bpy.ops.view3d.axismeld_isolate_members.poll()
        recall(body)
        check_members(cube)
        recall(body)
        recall()
        check_members(light)
        assert camera == C.space_data.region_3d.view_matrix
    with override(window, right):
        assert not bpy.ops.view3d.axismeld_isolation_recall.poll()
        select(light)
        toggle()
        check_members(light)
        lighting = create('Light')
        recall(body)
        check_members(cube)
        recall()
        check_members(light)
    with override(window, left):
        check_members(light)
        assert bpy.ops.view3d.axismeld_isolate_members(action='REMOVE') == {'FINISHED'}
        check_members()
        empty = create('空组')
        recall(body)
        check_members(cube)
        temporary = create('Update')
        recall(lighting)
        assert bpy.ops.view3d.axismeld_isolation_bookmark(action='UPDATE', token=temporary) == {'FINISHED'}
        updated = iso.bookmarks(C.scene)[-1][0]
        assert updated != temporary
        recall(empty)
        check_members()
        recall(updated)
        check_members(light)
        assert bpy.ops.view3d.axismeld_isolation_bookmark(action='DELETE', token=updated) == {'FINISHED'}
        assert updated not in getattr(light, iso.TAGS)
        assert temporary not in getattr(cube, iso.TAGS)
        recall(body)
        check_members(cube)
        from bl_ui.space_axismeld_view import _isolation_panel, _isolation_source
        source = _isolation_source(_isolation_panel(C), body, '外壳组')
        assert source != 'INVALID'
    with override(window, right):
        check_members(light)
        assert bpy.ops.view3d.axismeld_isolation_recall(token=body, source=source) == {'CANCELLED'}
        check_members(light)
        toggle()
    print('ISOLATION_PANEL_PIN_PASS', flush=True)

    before = getattr(C.scene, iso.BOOKMARKS)
    yield from popup(window, left, 'hotbox-bookmark', hotbox=True)
    with override(window, left):
        check_members(cube)
        assert before == getattr(C.scene, iso.BOOKMARKS)
        print('HOTBOX_BOOKMARK_CANCEL_PASS', flush=True)
    yield from popup(window, left, 'confirm-bookmark', hotbox=True, confirm=True)
    with override(window, left):
        rows = iso.bookmarks(C.scene)
        assert len(rows) == 4 and rows[-1][2] == 1
        pinned = rows[-1][0]
    yield from popup(window, left, 'concurrent-edit', pinned, confirm=True)
    with override(window, left):
        assert iso.bookmarks(C.scene) == [*rows[:-1], (pinned, 'Newer edit', 1)]
        assert bpy.ops.view3d.axismeld_isolation_bookmark(action='DELETE', token=pinned) == {'FINISHED'}
        assert before == getattr(C.scene, iso.BOOKMARKS)
        check_members(cube)
        print('ISOLATION_DIALOG_PIN_PASS', flush=True)
    for language in ('en_US', 'zh_HANS'):
        C.preferences.view.language = language
        C.preferences.view.use_translate_interface = True
        yield from settle()
        yield from popup(window, left, 'bookmarks-' + language)
        yield from popup(window, left, 'edit-' + language, body)
    with override(window, left):
        assert [r[1] for r in iso.bookmarks(C.scene)] == ['外壳组', 'Light', '空组']
        check_members(cube)
        select(cube)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert not adapter.available(C, 'display.isolation_bookmark')[0]
        assert not bpy.ops.view3d.axismeld_isolation_recall.poll()
        assert not bpy.ops.view3d.axismeld_isolation_bookmark.poll()
        assert not bpy.ops.view3d.axismeld_isolate_members.poll()
        toggle()
        toggle()
        check_members(cube)
        assert C.mode == 'EDIT_MESH'
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        toggle()
        assert not bpy.ops.view3d.axismeld_isolation_recall.poll()
        assert bpy.ops.view3d.axismeld_isolation_bookmark(action='CREATE', name='Off') == {'CANCELLED'}
        assert all((obj.hide_get(), obj.hide_render, obj.hide_viewport, obj.users) == (eye, render, view, users)
                   for obj, eye, render, view, users in hidden)
        cube.name = '外壳'
        temp = bpy.data.objects.new('TemporaryIsolatedObject', None)
        C.scene.collection.objects.link(temp)
        C.view_layer.update()
        select(temp)
        toggle()
        check_members(temp)
        before = temp.users
        create('Removed')
        assert temp.users == before
        toggle()
        select(cube)
        C.scene.collection.objects.unlink(temp)
        C.view_layer.update()
        assert temp.users == 0
        assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}


steps = suite()


def tick():
    try:
        next(steps)
        return .03
    except StopIteration:
        print('ISOLATION_PASS', STAGE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
