# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
import json
import os
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def launch():
    import argparse
    import hashlib
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('A private Windows desktop is required')
    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with binary.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    env = isolated_environment(output)
    env['LOCALAPPDATA'] = str(output / 'local')
    command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--window-border', '--window-geometry', '30', '30', '1480', '900',
               '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    import time
    result = dict(binarySha256=digest, cases=[], foreground=0, returncode=0, passed=False)
    reports = output / 'local' / 'AxisMeld' / 'CrashReports'
    for case in ('normal', 'terminated', 'failfast', 'abort'):
        log = output / (case + '.log')
        env['AXISMELD_EXIT_TEST'] = case
        status = run_private(command, env, log, timeout=60)
        text = log.read_text(encoding='utf8', errors='replace')
        print(case, status, text[-900:], flush=True)
        assert 'OBSERVER_READY' in text and 'Traceback' not in text and not status['foreground']
        result['foreground'] += status['foreground']
        if case in ('normal', 'terminated'):
            assert status['returncode'] == (0 if case == 'normal' else 1)
            time.sleep(.5)
            assert not list(reports.glob('crash-*.json'))
        else:
            assert status['returncode']
            for _ in range(80):
                files = list(reports.glob('crash-*.json'))
                if len(files) == (1 if case == 'failfast' else 2):
                    break
                time.sleep(.1)
            assert len(files) == (1 if case == 'failfast' else 2), files
            path = sorted(files)[-1]
            data = json.loads(path.read_text('ascii'))
            print('LOCAL', data, flush=True)
            assert data['state'] == 'local' and not data['grant']
            assert data['build'] != 'unknown'
            if len(data['build']) == 16:
                assert digest.startswith(data['build'])
            assert data['fault'] in {'STATUS_FATAL_APP_EXIT', 'FAIL_FAST'}
            assert 'MESH_OT_primitive_cube_add' in data['steps']
            assert 'TRANSFORM_OT_translate' in data['steps']
            assert 'PRIVATE' not in str(data) and str(output) not in str(data)
        result['cases'].append(case)

    modules, = binary.parent.glob('*/scripts/modules/axismeld/crash_report.py')
    sys.path.insert(0, str(modules.parents[1]))
    from axismeld import crash_report as report
    os.environ['LOCALAPPDATA'] = str(output / 'synthetic')
    check_transport(report, result['cases'])
    result['passed'] = True
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print('AXISMELD_CRASH_REPORT_PASS', flush=True)


def check_transport(r, cases):
    import http.client
    from unittest.mock import patch
    r.root().mkdir(parents=True)
    # A one-time test credential with an independent random target, no real API token.
    import ctypes as ct
    import uuid

    def prompt(*args):
        args[6].value = 'github_pat_' + ('x' * 36)
        return 0

    with patch.object(r, 'TARGET', 'AxisMeld/TestOnly/' + uuid.uuid4().hex), patch.object(
            ct.windll.credui, 'CredUIPromptForCredentialsW', side_effect=prompt):
        try:
            assert r.authorize(True)
            temporary = r.grant_id()
            assert temporary and r.token_for(temporary) == 'github_pat_' + ('x' * 36)
            assert not r.token_for('other')
        finally:
            r.revoke()
        assert not r.grant_id() and not r.token_for(temporary)
    cases.append('temporary-credential')
    consent = r.root() / 'consent'
    grant = 'a' * 32
    fields = [0x41584d31, 0xC0000005, 0, 66] + [r.key('PRIVATE_OT_unsafe')] * 64
    fields[4:6] = [r.key('MESH_OT_knife_tool'), r.key('RENDER_OT_render')]
    offline = r.JOURNAL.pack(*fields)
    fake = 'synthetic-test-only'
    with patch.object(http.client, 'HTTPSConnection') as conn, patch.object(
            r, 'token_for', return_value=fake):
        prec = r.record(offline, 0, '5.4.0', 'abcdef12')
        consent.write_text(grant, encoding='ascii')
        r.deliver(prec)
        pending = r.record(offline, 0, '5.4.0', 'abcdef12')
        conn.assert_not_called()
        cases.extend(('no-retroactive', 'offline'))
        consent.unlink()
        r.deliver(pending)
        conn.assert_not_called()
        consent.write_text('b' * 32, encoding='ascii')
        r.deliver(pending)
        conn.assert_not_called()
        cases.append('revoke-and-regrant')
        consent.write_text(grant, encoding='ascii')
        report = json.loads(pending.read_text('ascii'))
        assert report['steps'] == ['MESH_OT_knife_tool', 'RENDER_OT_render']
        report['note'] = 'PRIVATE data'
        tampered = dict(report, steps=['PRIVATE'])
        try:
            r.payload(tampered)
        except ValueError:
            pass
        else:
            raise AssertionError('Unsafe command transmitted')
        r.save(pending, report)
        cases.extend(('allowlist', 'ring-wrap'))
        response = conn.return_value.getresponse.return_value
        response.status = 201
        response.read.return_value = b'{"number": 17}'
        r.deliver(pending)
        conn.assert_called_once_with('api.github.com', timeout=12)
        request = conn.return_value.request
        method, route, raw, headers = request.call_args.args
        assert method == 'POST' and route == '/repos/AngelHob/AxisMeld/issues'
        assert b'PRIVATE' not in raw and fake.encode() not in raw and grant.encode() not in raw
        assert headers['Authorization'] == 'Bearer ' + fake
        assert json.loads(pending.read_text('ascii'))['issue'] == 17
        cases.append('mock-created')
        r.deliver(pending)
        fields[2] = 1
        duplicate = r.record(r.JOURNAL.pack(*fields), 0, '5.4.0', 'abcdef12')
        assert json.loads(duplicate.read_text('ascii'))['state'] == 'suppressed'
        request.assert_called_once()
        cases.append('deduplication')
        response.status = 307
        assert r.post_issue({}, fake) == ('rejected', None)
        assert request.call_count == 2
        response.status = 201
        response.read.side_effect = TimeoutError()
        assert r.post_issue({}, fake) == ('unknown', None) and request.call_count == 3
        cases.extend(('no-redirect', 'timeout'))
        consent.unlink()
        for _ in range(22):
            r.record(offline, 0, '5.4.0', 'abcdef12')
        assert len(r.recent()) == 20 and request.call_count == 3
        cases.append('retention')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy

root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
import ctypes
from axismeld import crash_ui

case = os.environ['AXISMELD_EXIT_TEST']
assert Path(os.environ['LOCALAPPDATA']).resolve().is_relative_to(root)
assert not crash_ui.report.grant_id()


def exit_test():
    try:
        observer = crash_ui._observer
        print('OBSERVER', observer, bpy.app.build_hash, flush=True)
        assert observer and observer.poll() is None
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        bpy.context.object.name = 'PRIVATE'
        assert bpy.ops.transform.translate(value=(1, 2, 3)) == {'FINISHED'}
        print('OBSERVER_READY', flush=True)
        if case == 'normal':
            bpy.ops.wm.quit_blender()
        elif case == 'terminated':
            os._exit(1)
        elif case == 'failfast':
            # Only this throw-away process, no exception dialogs on a private desktop.
            ctypes.windll.kernel32.TerminateProcess(ctypes.c_void_p(-1), ctypes.c_uint32(0xc0000409))
        elif case == 'abort':
            os.abort()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(2)
    return None


bpy.app.timers.register(exit_test, first_interval=1.0)
