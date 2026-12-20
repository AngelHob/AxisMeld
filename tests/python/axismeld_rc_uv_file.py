# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L05. Save multi-tile UVs in each real interface and inspect in a fresh process."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
MODES = ('maya', 'native')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def write(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, indent=2, allow_nan=False)


def read(path):
    return json.loads(path.read_bytes())


def launch():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_monitor_runner import isolated_environment, run_private

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', choices=MODES)
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and Python assertions required')
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    binary = digest(exe)
    results = {}
    for mode in ([args.only] if args.only else MODES):
        folder = root / mode
        folder.mkdir()
        # The two processes share only this test's disposable preferences and files.
        env = isolated_environment(folder)
        env.update(AXM_UV_MODE=mode, LOCALAPPDATA=str(folder / 'local'))
        project = folder / 'tiles.blend'
        library = folder / 'library.blend'
        stages = {}
        for phase in ('save', 'reopen'):
            env['AXM_UV_PHASE'] = phase
            cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--window-geometry', '30', '30', '1440', '900']
            if phase == 'reopen':
                cmd.append(str(project))
            cmd.extend(['--python-exit-code', '1', '--python', str(SCRIPT)])
            log = folder / (phase + '.log')
            status = run_private(cmd, env, log, timeout=150)
            text = log.read_text(encoding='utf8', errors='replace')
            print(text[-1000:], flush=True)
            status.update(logSha256=digest(log), phase=phase)
            write(folder / (phase + '-process.json'), status)
            assert status['samples'] and status['foreground'] == status['returncode'] == 0, log
            assert text.rstrip().endswith('Blender quit') and f'UV_FILE_OK {mode} {phase}' in text.splitlines()
            assert not any(s in text for s in ('Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory'))
            assert binary == digest(exe) and digest(library) == read(folder / 'before.json')['librarySha256']
            stages[phase] = digest(project)
        assert stages['save'] == stages['reopen']
        assert read(folder / 'save.json') == read(folder / 'reopen.json')
        results[mode] = dict(blendSha256=stages['save'], librarySha256=digest(library),
                             observedSha256=digest(folder / 'reopen.json'))
        write(folder / 'result.json', results[mode])
    if not args.only:
        assert read(root / 'maya/before.json')['meshes'] == read(root / 'native/before.json')['meshes']
    status = 'PARTIAL_PASS' if args.only else 'PASS'
    write(root / 'result.json', dict(status=status, binarySha256=binary, scriptSha256=digest(SCRIPT), modes=results))
    print(status, root / 'result.json')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
from axismeld.commands import PRESET_NAME
from axismeld.uv_editor import save


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
MODE = os.environ['AXM_UV_MODE']
PHASE = os.environ['AXM_UV_PHASE']
LIBRARY = ROOT / 'library.blend'
PROJECT = ROOT / 'tiles.blend'
NATIVE = MODE == 'native'
DONE = {'FINISHED'}


def create():
    def mesh(name, offset, uv=True):
        data = bpy.data.meshes.new(name)
        data.from_pydata([(x, y, 0) for y in range(2) for x in range(4)], [],
                         [(i, i + 1, i + 5, i + 4) for i in range(3)])
        data.update()
        if uv:
            for index, title in enumerate(('Tiles', 'Bake')):
                layer = data.uv_layers.new(name=title)
                for loop in data.loops:
                    x, y = loop.vertex_index % 4, loop.vertex_index // 4
                    # Tiles has continuous corners across 1001/1002 and a cut into 1013.
                    if index == 0:
                        pair = (.625 + .5 * x + (.75 if loop.index >= 8 else 0),
                                .125 + .5 * y + (1 if loop.index >= 8 else 0))
                    else:
                        pair = (3.125 + .25 * x, 1.75 + .5 * y)
                    layer.uv[loop.index].vector = (pair[0] + offset / 32, pair[1])
            data.uv_layers.active_index = 1
        for edge in data.edges:
            edge.use_seam = sorted(edge.vertices) == [1, 5] or (edge.index + offset) % 4 == 0
        data.update()
        return data

    def link(name, data):
        obj = bpy.data.objects.new(name, data)
        C.scene.collection.objects.link(obj)
        return obj

    src = mesh('ReadOnly', 3)
    bpy.data.libraries.write(str(LIBRARY), {src}, fake_user=True)
    bpy.data.meshes.remove(src)
    library_hash = digest(LIBRARY)
    with bpy.data.libraries.load(str(LIBRARY), link=True) as (_, linked):
        linked.meshes = ['ReadOnly']
    link('External', linked.meshes[0])
    shared = mesh('SharedTiles', 0)
    link('Primary', shared)
    link('Instance', shared)
    link('Hidden', mesh('HiddenTiles', 1)).hide_viewport = True
    link('NoUV', mesh('WithoutMap', 2, uv=False))
    C.view_layer.update()
    return library_hash


def snapshot():
    objects = bpy.data.objects
    assert objects['Primary'].data == objects['Instance'].data and objects['Primary'].data.users == 2
    assert objects['Hidden'].hide_viewport and not objects['Hidden'].visible_get()
    result = {}
    for name in ('Primary', 'Hidden', 'NoUV', 'External'):
        data = objects[name].data
        if name == 'External':
            assert data.library and not data.is_editable
            assert Path(bpy.path.abspath(data.library.filepath)).samefile(LIBRARY)
        else:
            assert data.is_editable and data.library is None
        maps = {layer.name: [list(item.vector) for item in layer.uv] for layer in data.uv_layers}
        if name == 'NoUV':
            assert not maps
        else:
            assert list(maps) == ['Tiles', 'Bake'] and data.uv_layers.active.name == 'Bake'
            assert all(len(values) == 12 for values in maps.values())
            assert {1001 + int(u) + 10 * int(v) for u, v in maps['Tiles']} == {1001, 1002, 1013}
            assert maps['Tiles'][1] == maps['Tiles'][4] and maps['Tiles'][5] != maps['Tiles'][8]
        result[name] = dict(mesh=data.name, loops=[p.vertex_index for p in data.loops], maps=maps,
                            edges=[list(e.vertices) for e in data.edges], flags=[e.use_seam for e in data.edges])
    return dict(meshes=result, librarySha256=digest(LIBRARY))


def suite():
    assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.app.factory_startup
    assert MODE in MODES and PHASE in ('save', 'reopen') and '--disable-autoexec' in sys.argv
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == ROOT / 'user/config'
    assert Path(save.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    main, = (w for w in C.window_manager.windows if not w.parent)
    if PHASE == 'save':
        assert not bpy.data.filepath and not PROJECT.exists() and not LIBRARY.exists()
        if NATIVE:
            with C.temp_override(window=main):
                assert bpy.ops.screen.userpref_show(section='INTERFACE') == DONE
            yield .5
            pref, area = next((w, a) for w in C.window_manager.windows for a in w.screen.areas
                              if a.type == 'PREFERENCES')
            with C.temp_override(window=pref, area=area):
                assert bpy.ops.axismeld.interface_mode(native=True) == DONE
            yield .5
            with C.temp_override(window=pref, area=area):
                assert bpy.ops.wm.save_userpref() == DONE
                assert bpy.ops.wm.window_close() == DONE
            yield .5
    else:
        assert bpy.data.filepath and Path(bpy.data.filepath).samefile(PROJECT)
    with C.temp_override(window=main):
        assert C.preferences.view.use_axismeld_blender_ui == NATIVE
        assert C.window_manager.keyconfigs.active.name == ('Blender' if NATIVE else PRESET_NAME)
        assert save._enabled(C) == (not NATIVE) and save.before_save in bpy.app.handlers.save_pre
        if PHASE == 'save':
            original = create()
            before = snapshot()
            assert before['librarySha256'] == original
            assert all(0 < sum(row['flags']) < len(row['edges']) for row in before['meshes'].values())
            write(ROOT / 'before.json', before)
            assert bpy.ops.wm.save_as_mainfile(filepath=str(PROJECT), copy=False) == DONE
        expected = read(ROOT / 'before.json')
        if not NATIVE:
            for name in ('Primary', 'Hidden'):
                row = expected['meshes'][name]
                row['flags'] = [False] * len(row['edges'])
        observed = snapshot()
        write(ROOT / (PHASE + '.json'), observed)
        assert observed['librarySha256'] == expected['librarySha256'] and not save._pending
        for name, row in expected['meshes'].items():
            for key, value in row.items():
                assert observed['meshes'][name][key] == value, (MODE, PHASE, name, key)
        print('UV_FILE_OK', MODE, PHASE, flush=True)


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender('EXEC_DEFAULT')


bpy.app.timers.register(tick, first_interval=1.2)
