# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare first-write point identities with Python capture on an isolated edit mesh."""

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
from struct import pack
import sys
from threading import Thread
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
TOKEN = 'fcbe12' + '1234567890abcdef' + '1234567890'
NAME = '.axm_' + TOKEN + '_p'


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('core', 'bounds'), default='core')
    args = parser.parse_args()
    root, exe = args.output.resolve(), args.blender.resolve(strict=True)
    fixtures = args.fixtures.resolve(strict=True)
    if (sys.platform != 'win32' or not __debug__ or os.path.lexists(args.output)
            or any(root.is_relative_to(p) for p in (exe.parent, fixtures, SCRIPT.parent))):
        parser.error('Use Windows with assertions and a new external directory')
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    root.mkdir(parents=True)
    cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--threads', '1', '--python-exit-code', '1', '--python', str(SCRIPT), '--', args.case]
    log = root / 'events.log'
    report = dict(case=args.case, passed=False, script=digest(SCRIPT), binary=digest(exe))
    try:
        result = report['process'] = run_private(cmd, isolated_environment(root), log, timeout=240)
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2400:])
        assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
        assert data.rstrip().endswith(b'Blender quit') and b'NEW_POINTS_OK' in data
        assert not any(k in data for k in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed'))
        report['checks'] = json.loads((root / 'checks.json').read_text('utf8'))
        assert digest(exe) == report['binary'] and digest(SCRIPT) == report['script']
        report['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


class Legacy:
    """Expose the same BMesh sequences but no native writer."""
    def __init__(self, bm):
        self.verts, self.edges, self.faces, self.loops = bm.verts, bm.edges, bm.faces, bm.loops


def fixture(n, triangle=False):
    mesh = bpy.data.meshes.new('Point identity')
    if triangle:
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh.vertices.add(n - len(mesh.vertices))
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    assert bm.is_wrapped and len(bm.verts) == n
    return obj, bm


def release(obj):
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)


def compare(bm, token, mask):
    name, = tracking.layer_names(token, 'POINT')
    layer = bm.verts.layers.float_vector[name]
    salt = int(token[:6], 16)
    offsets = [mask.count(1), 0]
    digest = sha256()
    for i, (vert, flag) in enumerate(zip(bm.verts, mask, strict=True)):
        expected = tracking._encode(offsets[flag] ^ salt)
        actual = tuple(vert[layer])
        assert actual == expected, (i, flag, actual, expected)
        offsets[flag] += 1
        digest.update(pack('<3f', *actual))
    raw = bm._axm_read_v1(name)
    assert type(raw) is bytes and digest.digest() == sha256(raw).digest()
    return digest.hexdigest()


def catalog(bm):
    return tuple((d, attr, tuple(getattr(seq.layers, attr).keys()))
                 for d, seq in enumerate((bm.verts, bm.edges, bm.faces, bm.loops))
                 for attr in dir(seq.layers) if not attr.startswith('_'))


def protected(bm):
    artist = bm.verts.layers.int['Artist']
    digest = sha256()
    for v in bm.verts:
        digest.update(pack('<ii??3f', v.index, v[artist], v.select, v.hide, *v.co))
    for seq in (bm.edges, bm.faces):
        for e in seq:
            digest.update(pack('<i??', e.index, e.select, e.hide))
            digest.update(pack('<' + 'i' * len(e.verts), *(v.index for v in e.verts)))
    return digest.hexdigest()


def reject(bm, mask):
    class Text(str):
        pass

    class Buffer(bytes):
        pass

    write = bm._axm_new_points_v1
    before = catalog(bm)
    invalid_names = (None, 42, NAME.encode(), Text(NAME), NAME + '\0', NAME[:-1], NAME + '0',
                     NAME[:5] + 'F' + NAME[6:], NAME[:8] + 'g' + NAME[9:], NAME[:-1] + 'f',
                     NAME.replace('x', 'X'), NAME.replace('f', '零', 1), NAME.replace('f', '\0', 1))
    invalid_values = (None, 42, bytearray(mask), memoryview(mask), Buffer(mask), b'', mask[:-1],
                      mask + b'\0', bytes(len(mask)), mask[:-1] + b'\2', b'\xff' + mask[1:])
    for name in invalid_names:
        assert write(name, mask) is None, repr(name)
    for value in invalid_values:
        assert write(NAME, value) is None, type(value)
    replies = []
    worker = Thread(target=lambda: replies.append(write(NAME, mask)))
    worker.start()
    worker.join()
    assert replies == [None] and catalog(bm) == before
    for domain, seq in enumerate((bm.verts, bm.edges, bm.faces, bm.loops)):
        store = seq.layers.int
        assert store.new(NAME).name == NAME
        elem = next(iter(seq)) if domain != 3 else next(iter(bm.faces)).loops[0]
        elem[store[NAME]] = -761
        previous = catalog(bm)
        assert write(NAME, mask) is None and catalog(bm) == previous
        assert elem[store[NAME]] == -761
        del elem
        store.remove(store[NAME])
    assert catalog(bm) == before
    return len(invalid_names) + len(invalid_values) + 6


def rollback(bm, indices, mask, expected):
    token = 'ab1234' + '7' * 26
    before = catalog(bm)
    seen = []

    def fail(*args, **kwargs):
        seen.append(compare(bm, token, mask))
        raise RuntimeError('injected after point write')

    with patch.object(evidence, '_identities', fail):
        try:
            evidence.capture(bm, token, {'POINT': indices})
        except RuntimeError as ex:
            assert str(ex) == 'injected after point write'
        else:
            raise AssertionError('capture swallowed failure')
    assert len(seen) == 1 and catalog(bm) == before
    assert compare(bm, TOKEN, mask) == expected


def core():
    obj, bm = fixture(100_000, triangle=True)
    mask = bytes(int((i * 7919) % 101 < 71) for i in range(len(bm.verts)))
    # BMesh.copy may reindex its source. Take the preservation snapshot only afterwards.
    temp = bm.copy()
    try:
        assert not temp.is_wrapped and len(temp.verts) == len(mask)
        assert temp._axm_new_points_v1(NAME, mask) is None and NAME not in temp.verts.layers.float_vector
    finally:
        temp.free()
    layer = bm.verts.layers.int.new('Artist')
    for i, vert in enumerate(bm.verts):
        vert[layer] = 300_000 - 7 * i
    next(iter(bm.verts)).index = -17
    del vert, layer
    indices = [i for i in reversed(range(len(mask))) if mask[i]]
    assert mask.count(1) > 65_536
    original = protected(bm)
    refused = reject(bm, mask)
    assert protected(bm) == original
    before = catalog(bm)
    record = tracking.capture(Legacy(bm), TOKEN, 'POINT', indices)
    expected = compare(bm, TOKEN, mask)
    tracking.remove(bm, TOKEN)
    assert catalog(bm) == before and protected(bm) == original
    assert bm._axm_new_points_v1(NAME, mask) is True
    assert compare(bm, TOKEN, mask) == expected and protected(bm) == original
    after = catalog(bm)
    full = b'\1' * len(mask)
    assert bm._axm_new_points_v1(NAME, full) is None and catalog(bm) == after
    assert compare(bm, TOKEN, mask) == expected
    rollback(bm, indices, mask, expected)
    assert protected(bm) == original
    tracking.remove(bm, TOKEN)
    with patch.object(tracking, '_encode', side_effect=AssertionError('unexpected Python fallback')):
        assert tracking.capture(bm, TOKEN, 'POINT', indices) == record
    assert compare(bm, TOKEN, mask) == expected
    token = 'f' * 32
    assert bm._axm_new_points_v1(tracking.layer_names(token, 'POINT')[0], full) is True
    all_hash = compare(bm, token, full)
    assert compare(bm, TOKEN, mask) == expected and protected(bm) == original
    release(obj)
    return dict(members=len(indices), refused=refused, mixed=expected, full=all_hash, rollback=True)


def bounds():
    rows = {}
    for n in (99_999, 1_000_000, 1_000_001):
        obj, bm = fixture(n)
        mask = bytes(n - 1) + b'\1'
        before = catalog(bm)
        result = bm._axm_new_points_v1(NAME, mask)
        if n == 1_000_000:
            assert result is True
            rows[n] = compare(bm, TOKEN, mask)
        else:
            assert result is None and catalog(bm) == before
            rows[n] = 'refused'
        release(obj)
    return rows


def run():
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for folder in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(folder).resolve().is_relative_to(root)
    runtime = Path(bpy.app.binary_path).resolve().parent
    assert all(Path(m.__file__).resolve(strict=True).is_relative_to(runtime) for m in (tracking, evidence))
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    checks = {'core': core, 'bounds': bounds}[sys.argv[-1]]()
    (root / 'checks.json').write_text(json.dumps(checks), encoding='utf8')
    print('NEW_POINTS_OK', checks, flush=True)


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        import bpy
        import bmesh
        from axismeld import component_tracking as tracking, component_evidence as evidence
        C = bpy.context
        run()
    else:
        launch()
