# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise workspace recovery with a synthetic linked project in private Windows desktops."""

import argparse
import ctypes
import hashlib
import json
import os
import secrets
import shutil
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path
from threading import Thread


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Run with normal Python on Windows')
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    props = dict(exe=digest(exe), runs={})
    cmd = [
        str(exe),
        '--offline-mode',
        '--disable-autoexec',
        '--window-border',
        '--window-geometry',
        '50',
        '60',
        '1300',
        '830',
        '--python-exit-code',
        '1',
        '--python',
        str(Path(__file__).resolve()),
    ]
    stages = ['create', 'reopen', 'interrupt', 'current', 'previous', 'recover', 'retain', 'locked', 'retry']
    failures = []
    for phase in stages:
        output = root / phase
        output.mkdir(exist_ok=False)
        env = isolated_environment(output)
        env['LOCALAPPDATA'] = str(output / 'local')
        env['AXM_PHASE'] = phase
        nonce = secrets.token_hex(32)
        env['AXM_RECOVERY_NONCE'] = nonce
        (output / 'authorization').write_text(nonce, encoding='ascii')
        log = output / 'stage.log'
        rec = run_private(cmd, env, log, timeout=90)
        text = log.read_text('utf8', errors='replace')
        print(phase, rec, text, flush=True)
        if phase == 'create':
            props['multimonitor'] = 'DUAL_SCREEN_OK' in text
        rec['ok'] = (
            rec['returncode'] == (83 if phase == 'interrupt' else 0)
            and not rec['foreground']
            and 'Traceback' not in text
        )
        rec['ok'] = rec['ok'] and ('INTERRUPTING_SELF' in text if phase == 'interrupt' else 'M5_OK ' + phase in text)
        props['runs'][phase] = rec
        project = root / '双屏工程.blend'
        pending = root / '双屏工程.blend@'
        if phase == 'create' and rec['ok']:
            files = {p.name: digest(p) for p in (project, root / '双屏工程.blend1', root / '链接.blend')}
            props['original'] = files
        if phase == 'interrupt' and rec['ok']:
            (auto,) = output.glob('*_autosave.blend')
            files[auto.relative_to(root).as_posix()] = digest(auto)
            assert 0 < pending.stat().st_size < 32 * 1024 * 1024
            props['partialBytes'] = pending.stat().st_size
        if rec['ok']:
            assert all(digest(root / k) == h for k, h in files.items())
        else:
            failures.append(phase)
        (root / 'result.json').write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding='utf8')
        if phase in {'create', 'interrupt', 'locked'} and not rec['ok']:
            break
    assert not failures, failures
    print('AXISMELD_WORKSPACE_RECOVERY_PASS')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
from bl_ui import space_axismeld_workspaces as ws

C = bpy.context
PHASE = os.environ['AXM_PHASE']
R = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()


def private_process():
    # A direct --python invocation or opening the script in a user's project must never arm an exit.
    nonce = os.environ.pop('AXM_RECOVERY_NONCE', '')
    name = os.environ.get('AXISMELD_TEST_DESKTOP', '')
    if not __debug__ or not name.startswith('AxisMeldTest_') or R.name != PHASE or len(nonce) != 64:
        return False
    if (R / 'authorization').read_text(encoding='ascii') != nonce:
        return False
    user = ctypes.WinDLL('user32')
    user.GetThreadDesktop.restype = wintypes.HANDLE
    desktop = user.GetThreadDesktop(ctypes.WinDLL('kernel32').GetCurrentThreadId())
    actual = ctypes.create_unicode_buffer(256)
    if not user.GetUserObjectInformationW(wintypes.HANDLE(desktop), 2, actual, ctypes.sizeof(actual), None):
        return False
    return name == actual.value and not bpy.data.filepath and not bpy.app.background


if not private_process():
    raise RuntimeError('Expected the isolated workspace recovery launcher')

ROOT = R.parent
assert Path(bpy.app.tempdir).resolve().is_relative_to(R)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(R)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
C.preferences.use_preferences_save = False
C.preferences.filepaths.save_version = 1
C.preferences.filepaths.use_auto_save_temporary_files = False
C.preferences.view.show_splash = False
project = ROOT / '双屏工程.blend'
lib = ROOT / '链接.blend'
if PHASE == 'recover':
    (auto,) = (ROOT / 'interrupt').glob('*_autosave.blend')
pending = ROOT / '双屏工程.blend@'


def settle(n=10):
    for _ in range(n):
        yield


def done(r):
    assert r == {'FINISHED'}, r


def add_link():
    block = bpy.data.meshes.new('SourceMesh')
    block.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    block.update()
    bpy.data.libraries.write(str(lib), {block}, fake_user=True)
    with bpy.data.libraries.load(str(lib), link=True) as (_, dest):
        dest.meshes = ['SourceMesh']
    obj = bpy.data.objects.new('LinkedTriangle', dest.meshes[0])
    C.scene.collection.objects.link(obj)


def display_origins():
    user = ctypes.WinDLL('user32')
    height = user.GetSystemMetrics(79)
    screens = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    def visit(_monitor, _dc, rect, _unused):
        r = rect.contents
        if r.right - r.left >= 780 and r.bottom - r.top >= 700:
            screens.append(
                (r.left + (r.right - r.left - 601) // 2, height - r.bottom + (r.bottom - r.top - 455) // 2)
            )
        return True

    if not user.EnumDisplayMonitors(None, None, visit, 0):
        raise ctypes.WinError()
    if len(screens) < 2:
        print('SKIP actual dual-screen test (fewer than two suitable displays)', flush=True)
        x, y = screens[0] if screens else (80, 100)
        return [(x, y), (x + 30, y + 20)], False
    return sorted(screens)[:2], True


def add_windows():
    (win,) = C.window_manager.windows
    with C.temp_override(window=win):
        done(bpy.ops.wm.window_new_main('EXEC_DEFAULT', False))
    yield from settle()
    (other,) = [w for w in C.window_manager.windows if w != win]
    with C.temp_override(window=other):
        done(bpy.ops.workspace.axismeld_workspace_profile('EXEC_DEFAULT', False, action='PRESET', target='UV'))
    yield from settle()
    assert win.workspace != other.workspace and any(a.ui_type == 'UV' for a in other.screen.areas)
    origins, dual = display_origins()
    for i, w in enumerate([win, other]):
        x, y = origins[i]
        if PHASE == 'retain':
            y += 20
        w.workspace.name = (
            ['保留窗口.01', '保留窗口.02'] if PHASE == 'retain' else ['Maya.Stage.001', 'Maya UV.资产']
        )[i]
        w.workspace['owner_marker'] = (67 if PHASE == 'retain' else 41) + i
        layout = dict(
            width=600,
            height=450,
            areas=[dict(x=0, y=0, w=600, h=450, spaces=[dict(type='TEXT_EDITOR', rank=2), dict(type='UV', rank=1)])],
        )
        with C.temp_override(window=w):
            done(
                bpy.ops.wm.axismeld_layout_window(
                    'EXEC_DEFAULT', False, x=x, y=y, width=601, height=455, layout=json.dumps(layout)
                )
            )
        yield from settle()
        (child,) = ws._children(C, w)
        assert (child.x, child.y) == (x, y), ((child.x, child.y), (x, y))
        (area,) = child.screen.areas
        active = area.spaces.active
        assert active.type == 'TEXT_EDITOR', active.type
        text = bpy.data.texts.new(f'Panel{i}')
        text.write(f'text for {i}')
        active.text = text
        (uv,) = [s for s in area.spaces if s.type == 'IMAGE_EDITOR']
        im = bpy.data.images.new(f'Image{i}', width=8, height=8)
        im.pack()
        uv.image = im
        uv.use_image_pin = True
    yield from settle()
    if dual:
        print('DUAL_SCREEN_OK', origins, flush=True)


def signature():
    rows = []
    for w in C.window_manager.windows:
        if w.parent:
            continue
        floating = []
        for c in ws._children(C, w):
            pages = []
            for a in c.screen.areas:
                for s in a.spaces:
                    if s.type == 'TEXT_EDITOR':
                        pages.append([s.type, s.text.name if s.text else '', s.text.as_string() if s.text else ''])
                    elif s.type == 'IMAGE_EDITOR':
                        pages.append([s.type, s.image.name if s.image else '', s.use_image_pin])
                    else:
                        pages.append([s.type])
            floating.append([c.x, c.y, c.width, c.height, c.workspace.name, pages])
        rows.append(
            [w.workspace.name, w.workspace.get('owner_marker'), sorted(a.ui_type for a in w.screen.areas), floating]
        )
    return sorted(rows)


def change(n):
    bpy.data.objects['Cube']['version'] = n
    bpy.data.objects['Cube'].data.vertices[1].co.z = n * 1.25
    bpy.data.objects['Cube'].data.update()


def verify(n):
    o = bpy.data.objects['Cube']
    assert o['version'] == n and o.data.vertices[1].co.z == n * 1.25
    m = bpy.data.objects['LinkedTriangle'].data
    assert len(m.polygons) == 1 and m.library and not m.is_missing
    assert Path(bpy.path.abspath(m.library.filepath)).resolve() == lib
    assert len(bpy.data.libraries) == 1 and not m.library.is_missing


def save():
    done(
        bpy.ops.wm.save_as_mainfile('EXEC_DEFAULT', False, filepath=str(project), compress=True, check_existing=False)
    )


def interrupt_self():
    # No external PID. Only this disposable process may exit, during its own partial write.
    if PHASE != 'interrupt' or pending.parent != ROOT or pending.name != '双屏工程.blend@':
        return
    end = time.monotonic() + 20
    while time.monotonic() < end:
        try:
            with pending.open('rb') as f:
                size = os.fstat(f.fileno()).st_size
            if 1024 * 1024 <= size < 32 * 1024 * 1024:
                print('INTERRUPTING_SELF', size, flush=True)
                os._exit(83)
        except OSError:
            pass
        time.sleep(0.0005)


def suite():
    global project, lib, pending
    if PHASE == 'create':
        assert not project.exists()
        add_link()
        yield from add_windows()
        shape = signature()
        print('INITIAL', shape, flush=True)
        assert len(shape) == 2 and all(len(r[3]) == 1 for r in shape)
        (ROOT / 'layout.json').write_text(json.dumps(shape, ensure_ascii=False), encoding='utf8')
        for rev in (1, 2):
            change(rev)
            verify(rev)
            save()
            yield from settle(6)
        return
    if PHASE == 'retain':
        yield from add_windows()
        before = signature()
    if PHASE in {'locked', 'retry'}:
        dst = ROOT / 'locked'
        if PHASE == 'locked':
            for src in (project, Path(str(project) + '1'), pending, lib):
                shutil.copyfile(src, dst / src.name)
        project = dst / project.name
        lib = dst / lib.name
        pending = dst / pending.name
    if PHASE == 'recover':
        done(bpy.ops.wm.recover_auto_save('EXEC_DEFAULT', filepath=str(auto), use_scripts=False))
        assert Path(bpy.data.filepath).resolve() == project
    else:
        path = Path(str(project) + '1') if PHASE == 'previous' else project
        done(
            bpy.ops.wm.open_mainfile('EXEC_DEFAULT', filepath=str(path), load_ui=PHASE != 'retain', use_scripts=False)
        )
    yield from settle(18)
    verify(3 if PHASE == 'recover' else (1 if PHASE == 'previous' else 2))
    print('DATA_OK', PHASE, flush=True)
    observed = signature()
    expected = json.loads((ROOT / 'layout.json').read_text(encoding='utf8'))
    print('ACTUAL', observed, flush=True)
    if PHASE == 'retain':
        assert len(observed) == 2 and all(len(r[3]) == 1 for r in observed)
        for a, b in zip(before, observed):
            assert a[:3] == b[:3] and a[3][0][:5] == b[3][0][:5]
        return
    if PHASE == 'locked':
        assert observed == expected
        backup = Path(str(project) + '1')
        original = tuple(map(digest, (project, backup, pending)))
        change(5)
        first = next(w for w in C.window_manager.windows if not w.parent)
        with C.temp_override(window=first):
            done(bpy.ops.ed.undo_push(message='Test lock'))
        assert bpy.data.is_dirty
        # The open handle prevents Windows from replacing the backup.
        with backup.open('rb'):
            try:
                result = bpy.ops.wm.save_as_mainfile(
                    'EXEC_DEFAULT', False, filepath=str(project), compress=True, check_existing=False
                )
                assert result == {'CANCELLED'}, result
                print('SAVE_CANCELLED', result, flush=True)
            except RuntimeError as e:
                assert 'backup' in str(e).lower() or '@' in str(e)
                print('SAVE_LOCKED', str(e), flush=True)
            assert tuple(map(digest, (project, backup))) == original[:2]
            assert digest(pending) != original[2]
            print('UNSAVED', bpy.data.is_dirty, 'partial', pending.stat().st_size, flush=True)
            assert bpy.data.is_dirty
            verify(5)
        return
    if PHASE == 'retry':
        assert observed == expected
        backup = Path(str(project) + '1')
        old = digest(project)
        done(bpy.ops.wm.open_mainfile('EXEC_DEFAULT', filepath=str(pending), load_ui=True, use_scripts=False))
        yield from settle(16)
        verify(5)
        assert signature() == expected
        save()
        yield from settle()
        assert digest(backup) == old and digest(project) != old and not pending.exists()
        done(bpy.ops.wm.open_mainfile('EXEC_DEFAULT', filepath=str(project), load_ui=True, use_scripts=False))
        yield from settle(16)
        verify(5)
        assert signature() == expected
        print('RETRY_OK', flush=True)
        return
    if PHASE != 'interrupt':
        assert observed == expected
        return
    import numpy as np

    assert not list(R.glob('*_autosave.blend')) and not pending.exists()
    change(3)
    done(bpy.ops.wm.save_auto_save('EXEC_DEFAULT', False))
    (local,) = R.glob(f'*_{os.getpid()}_autosave.blend')
    assert local.stat().st_size > 0
    verify(3)
    change(4)
    m = bpy.data.meshes.new('ScratchOnlyIncomplete')
    count = 3200000
    m.vertices.add(count)
    m.vertices.foreach_set('co', np.random.default_rng(12).random(count * 3, dtype=np.float32))
    m.use_fake_user = True
    assert PHASE == 'interrupt' and Path(bpy.data.filepath).resolve() == project and not pending.exists()
    print('STARTING_SAVE', flush=True)
    Thread(target=interrupt_self, daemon=True).start()
    save()
    raise AssertionError('save was not interrupted')


steps = suite()


def tick():
    try:
        next(steps)
        return 0.04
    except StopIteration:
        print('M5_OK', PHASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    return None


bpy.app.timers.register(tick, first_interval=0.9, persistent=True)
