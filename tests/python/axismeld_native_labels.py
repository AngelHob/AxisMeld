# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check signed label transfer and refusal boundaries on an isolated edit BMesh."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
from struct import pack
import subprocess
import sys
from threading import Thread

SCRIPT = Path(__file__).resolve()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT)]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, cwd=root, env=isolated_environment(root), stdout=stream,
                              stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-3000:])
    assert not proc.returncode and data.rstrip().endswith(b'Blender quit') and b'NATIVE_LABELS_OK' in data
    assert b'Traceback' not in data and b'Not freed memory blocks' not in data


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bmesh
import bpy

BASE = '.axm_' + '0123456789abcdef' * 2
EDGE, FACE, WITNESS = (BASE + suffix for suffix in ('_e', '_f', '_w'))


def removed(read):
    try:
        read(EDGE)
    except ReferenceError:
        return
    raise AssertionError('Removed BMesh accepted')


def fixture():
    temp = bmesh.new()
    bmesh.ops.create_grid(temp, x_segments=399, y_segments=249, size=10)
    temp.edges.layers.int.new(EDGE)
    temp.faces.layers.int.new(FACE)
    temp.faces.layers.int.new(WITNESS)
    assert temp._axm_labels_v1(EDGE) is None
    data = bpy.data.meshes.new('Label Grid')
    temp.to_mesh(data)
    stale = temp._axm_labels_v1
    temp.free()
    removed(stale)
    obj = bpy.data.objects.new('Label Grid', data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(data)
    assert bm.is_wrapped and len(bm.verts) == 100_000
    return bm


def decoys(bm):
    # Give malformed names real storage. A missing-layer result alone would prove nothing.
    wrong = BASE.replace('0', 'a')
    names = []
    for layers, name in (
        (bm.edges.layers.int, 'UserLabel'),
        (bm.edges.layers.int, EDGE.replace('a', 'A', 1)),
        (bm.edges.layers.int, EDGE.replace('f', 'F', 1)),
        (bm.edges.layers.int, EDGE.replace('f', 'g', 1)),
        (bm.edges.layers.int, EDGE.replace('0', '零', 1)),
        (bm.edges.layers.int, BASE + '-e'),
        (bm.edges.layers.int, BASE + '_e0'),
        (bm.edges.layers.int, BASE[:-1] + '_e'),
        (bm.faces.layers.int, BASE + '_p'),
        (bm.faces.layers.int, wrong + '_e'),
        (bm.edges.layers.int, wrong + '_f'),
        (bm.verts.layers.int, wrong + '_w'),
        (bm.faces.layers.float, '.axm_' + 'b' * 32 + '_w'),
        (bm.edges.layers.float, '.axm_' + 'b' * 32 + '_e'),
    ):
        assert layers.new(name).name == name
        names.append(name)
    return names


def snapshot(bm):
    return tuple((tuple(elem.index for elem in seq), bytes(elem.select | elem.hide << 1 for elem in seq),
                  tuple(seq.layers.int.keys())) for seq in (bm.verts, bm.edges, bm.faces))


def check():
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    bm = fixture()
    rejected = decoys(bm)
    read = bm._axm_labels_v1
    user = bm.edges.layers.int['UserLabel']
    next(iter(bm.edges))[user] = -123
    layers = ((bm.edges, EDGE), (bm.faces, FACE), (bm.faces, WITNESS))
    pattern = (-2147483648, 2147483647, -1, 0, 1, 0x12345678, -1234567)
    for shift, (seq, name) in enumerate(layers):
        layer = seq.layers.int[name]
        for index, elem in enumerate(seq):
            elem[layer] = pattern[(index + shift) % len(pattern)] if index < len(pattern) else index + shift
    for seq in (bm.verts, bm.edges, bm.faces):
        next(iter(seq)).index = -17
    before = snapshot(bm)
    assert all(indices[0] == -17 for indices, _, _ in before)
    for seq, name in layers:
        layer = seq.layers.int[name]
        expected = b''.join(pack('<i', elem[layer]) for elem in seq)
        raw = read(name)
        assert type(raw) is bytes and len(raw) == 4 * len(seq) and raw == expected, name
        assert read(name) == raw and bm._axm_read_v1(name) is None
        print(name[-1], len(seq), sha256(raw).hexdigest(), flush=True)

    class OtherString(str):
        pass

    for name in [*rejected, None, 42, EDGE.encode(), OtherString(EDGE), EDGE + '\0',
                 EDGE.replace('0', '\0', 1), '.axm_' + 'c' * 32 + '_e']:
        assert read(name) is None, repr(name)
    # Bind on the main thread. The C entry point must reject before inspecting self.
    results = []
    worker = Thread(target=lambda: results.append(read(EDGE)))
    worker.start()
    worker.join()
    assert results == [None]
    assert snapshot(bm) == before
    assert next(iter(bm.edges))[user] == -123
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    removed(read)
    print('NATIVE_LABELS_OK', flush=True)


check()
