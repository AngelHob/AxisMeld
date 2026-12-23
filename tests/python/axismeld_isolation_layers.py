# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise native local-view membership with an excluded collection and two real view layers."""
import argparse
import json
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
    parser.add_argument('--window', action='store_true', help='Explicit Windows private desktop fallback')
    args = parser.parse_args()
    if args.window and sys.platform != 'win32':
        parser.error('--window requires Windows')
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True)
    env = isolated_environment(root)
    log = root / 'events.log'
    options = ['--window-geometry', '80', '80', '1280', '860'] if args.window else [
        '--background', '--factory-startup', '--threads', '1']
    cmd = [str(exe), *options, '--offline-mode', '--disable-autoexec',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    if args.window:
        from axismeld_monitor_runner import run_private
        result = run_private(cmd, env, log, timeout=90)
    else:
        with log.open('xb') as stream:
            proc = subprocess.run(cmd, env=env, cwd=root, stdout=stream, stderr=subprocess.STDOUT, timeout=90)
        result = dict(returncode=proc.returncode)
    data = log.read_bytes()
    result.update(background=not args.window, passed=(result['returncode'] == 0 and
                  b'ISOLATION_LAYERS_OK' in data and b'Traceback' not in data))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
from axismeld import view_isolation as iso

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.online_access and not bpy.data.filepath
assert bpy.app.background or os.environ.get('AXISMELD_TEST_DESKTOP')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def members(*objects):
    layer = C.window.view_layer
    assert layer == C.view_layer
    layer.update()
    view = C.space_data
    graph = layer.depsgraph
    actual = {obj for obj in layer.objects if obj.evaluated_get(graph).local_view_get(view)}
    cached = {obj for obj in layer.objects if obj.local_view_get(view)}
    if cached != actual:
        print('LAYER CACHE', sorted(o.name for o in cached), sorted(o.name for o in actual), flush=True)
    # All fixture objects are visible in this view except for local view membership.
    visible = {obj for obj in layer.objects if obj.visible_get(view_layer=layer, viewport=view)}
    assert visible == actual and set(iso.current(C)) == actual
    print('MEMBERS', layer.name, sorted(o.name for o in actual), flush=True)
    assert actual == set(objects)


def toggle():
    assert bpy.ops.view3d.localview.poll(), 'Requires an active VIEW_3D context'
    assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}


def enter(*objects):
    assert C.space_data.local_view is None
    for obj in C.view_layer.objects:
        obj.select_set(obj in objects, view_layer=C.view_layer)
    if objects:
        C.view_layer.objects.active = objects[0]
    toggle()
    members(*objects)


def save(name, *objects):
    enter(*objects)
    assert bpy.ops.view3d.axismeld_isolation_bookmark(action='CREATE', name=name) == {'FINISHED'}
    token, label, count = iso.bookmarks(C.scene)[-1]
    assert label == name and count == len(objects)
    toggle()
    return token


def selected(layer):
    return layer.objects.active, {o.session_uid for o in layer.objects if o.select_get(view_layer=layer)}


def suite():
    window = C.window
    assert window and window.screen and C.mode == 'OBJECT'
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return C.temp_override(window=window, area=area, region=region)

    with override():
        scene = C.scene
        first = window.view_layer
        a = C.active_object
        assert a.type == 'MESH'
        collection = bpy.data.collections.new('Temporary exclusion')
        scene.collection.children.link(collection)
        b = a.copy()
        b.name = 'Layer B'
        collection.objects.link(b)
        sentinel = a.copy()
        sentinel.name = 'Unrelated'
        scene.collection.objects.link(sentinel)
        second = scene.view_layers.new('Full layer')
        first.update()
        assert first == window.view_layer and second != first
        many = save('Both', a, b)
        single = save('Only B', b)
        empty = save('Explicit empty')
        sibling = a.copy()
        sibling.name = 'Layer A copy'
        scene.collection.objects.link(sibling)
        first.update()
        assert many in getattr(sibling, iso.TAGS).split()
        assert many not in getattr(sentinel, iso.TAGS).split()

        def exclude(value):
            first.layer_collection.children[collection.name].exclude = value
            first.update()
            assert (b.name in first.objects) == (not value)
            assert b.name in second.objects and not second.layer_collection.children[collection.name].exclude
            assert first == C.view_layer == window.view_layer

        enter(sentinel)
        assert iso.change(C, 'BOOKMARK', single) == 0
        members(b)
        assert iso.change(C, 'PREVIOUS') == 0
        members(sentinel)
        assert iso.has_previous(C)
        exclude(True)
        members(sentinel)
        assert not iso.has_previous(C)
        assert bpy.ops.view3d.axismeld_isolation_recall() == {'CANCELLED'}
        members(sentinel)

        before = selected(first), selected(second)
        # RNA writes through the screen's actual window. Only the Python view_layer is overridden.
        with C.temp_override(view_layer=second):
            assert C.view_layer == second and C.window.view_layer == first
            assert b.name in C.view_layer.objects and b.name not in C.window.view_layer.objects
            print('OVERRIDE', C.view_layer.name, 'ACTIVE', C.window.view_layer.name, flush=True)
            assert bpy.ops.view3d.axismeld_isolation_recall(token=many) == {'CANCELLED'}
        members(sentinel)
        assert before == (selected(first), selected(second))
        assert not iso.has_previous(C)
        exclude(False)
        # Re-enabling the collection recreates B's Base with all local view bits set.
        members(sentinel, b)
        assert iso.has_previous(C)
        assert iso.change(C, 'PREVIOUS') == 0
        members(b)
        assert iso.change(C, 'PREVIOUS') == 0
        members(sentinel, b)
        print('PASS mismatched layer and restored history', flush=True)

        exclude(True)
        assert iso.change(C, 'BOOKMARK', many) == 1
        members(a, sibling)
        exclude(False)
        assert iso.change(C, 'BOOKMARK', many) == 0
        members(a, sibling, b)
        assert iso.change(C, 'BOOKMARK', empty) == 0
        members()
        assert iso.has_previous(C) and iso.change(C, 'PREVIOUS') == 0
        members(a, sibling, b)
        assert iso.has_previous(C) and iso.change(C, 'PREVIOUS') == 0
        members()
        toggle()
        exclude(True)
        print('PASS duplicate, partial recall and explicit empty', flush=True)

    window.view_layer = second
    with override():
        assert window.view_layer == second == C.view_layer
        assert b.name not in first.objects and b.name in second.objects
        enter(sentinel)
        assert not iso.has_previous(C)
        assert iso.change(C, 'BOOKMARK', many) == 0
        members(a, sibling, b)
        assert iso.change(C, 'PREVIOUS') == 0
        members(sentinel)
        toggle()
    print('ISOLATION_LAYERS_OK', flush=True)


def tick():
    try:
        suite()
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if bpy.app.background:
    suite()
else:
    bpy.app.timers.register(tick, first_interval=1)
