# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in a factory background instance. The same fixtures work with 0.1.5."""
from hashlib import sha256
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter

import bmesh
import bpy
import numpy as np

from axismeld import reorder_vertices, transfer_vertex_order
from axismeld.uv_editor import warp

ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
assert ART.is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True))
assert bpy.app.background and bpy.app.factory_startup and not bpy.data.filepath and not bpy.app.online_access
RESULT = {}


def measure(name, run):
    elapsed = []
    hashes = set()
    for _ in range(5):
        start = perf_counter()
        data = run()
        elapsed.append((perf_counter() - start) * 1000)
        hashes.add(sha256(np.asarray(data).tobytes()).hexdigest())
    assert len(hashes) == 1
    RESULT[name] = {'digest': hashes.pop(), 'first': elapsed[0], 'median': median(elapsed[1:])}
    return data


def reject(function, *args):
    try:
        function(*args)
    except (ValueError, TypeError, OverflowError, BufferError):
        return
    raise AssertionError('Accepted invalid input in ' + function.__name__)


def topology():
    side = 96
    count = side ** 2
    ref = tuple((a, a + 1, a + side + 1, a + side)
                for y in range(side - 1) for x in range(side - 1) for a in (x + y * side,))
    seed = (1, 0, side)
    order = reorder_vertices._order
    rank = measure('order', lambda: order(count, ref, seed))
    assert sorted(rank) == list(range(count)) and [rank[i] for i in seed] == [0, 1, 2]
    renumber = [(i * 5 + 23) % count for i in range(count)]
    target = tuple(tuple(renumber[i] for i in face[::-1]) for face in reversed(ref))
    anchors = tuple(renumber[i] for i in seed)
    transfer = transfer_vertex_order._transfer
    result = measure('transfer', lambda: transfer(count, ref, target, seed, anchors))
    assert all(result[renumber[i]] == i for i in range(count))
    single = ((0, 1, 2, 3),)
    reject(order, 4, single, (0, 1, 2))
    reject(order, 4, single, (0, 1, 3))
    reject(order, 4, single + single, (1, 2, 3))
    reject(order, 7, single + ((4, 5, 6),), (1, 2, 3))
    reject(transfer, 4, single, single, (0, 1, 2), (2, 2, 3))
    reject(transfer, 4, single, single, (0, 1, 2), (0, 1, 2))
    reject(transfer, 4, single, ((0, 1, 2), (2, 3, 0)), (1, 2, 3), (0, 1, 2))
    if hasattr(bmesh, 'axismeld_reorder_vertices'):
        for invalid in ((), ((0, 1),), ((0, 1, 4),), ((0, 1, -1),), ((0, 2, 1, 2),)):
            reject(order, 4, invalid, (0, 1, 2))
        reject(order, 4, single, (1, 2, 3, 0))


def image_warp():
    mesh = bpy.data.meshes.new('Surface')
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 1, 0)],
                     [], [(0, 1, 2, 3), (1, 4, 2)])
    obj = bpy.data.objects.new('Surface', mesh)
    bpy.context.collection.objects.link(obj)
    source = bpy.data.images.new('Source', 37, 29, alpha=True, float_buffer=True)
    texture = np.random.default_rng(83).random((29, 37, 4), dtype='f')
    source.pixels.foreach_set(texture.ravel())
    a = mesh.uv_layers.new(name='First')
    b = mesh.uv_layers.new(name='Last')
    a = mesh.uv_layers['First']
    base = ((.125, -.2), (1.4, .125), (.85, .95), (.05, 1.125), (0, 0), (.2, 1), (.4, 0))
    dest = ((.02, .1), (.96, .1), (.61, .63), (.24, .94), (.05, .5), (.95, .5), (.4, .98))
    for i, v in enumerate(base):
        a.uv[i].vector = v

    class Options:
        from_set = 'First'
        to_set = 'Last'
        width = 341
        height = 193
        only_selected = False
        background = (.1, .05, 0)
        background_alpha = .125

    options = Options()
    for i, flags in enumerate(((True, True, True, 3, 1001), (False, False, True, 0, 1013),
                               (False, True, False, 8, 1001), (True, False, False, 1, 1001))):
        options.tiled, options.bilinear, options.alpha, options.padding, options.tile = flags
        for index, (x, y) in enumerate(dest):
            b.uv[index].vector = x + (options.tile - 1001) % 10, y + (options.tile - 1001) // 10
        pixels = measure('warp' + str(i), lambda: warp.warp(bpy.context, source, obj, options))
        assert pixels.shape == (options.height, options.width, 4) and np.isfinite(pixels).all()
        if not options.alpha:
            assert (pixels[..., 3] == 1.).all()
        np.save(ART / f'warp{i}.npy', pixels, allow_pickle=False)
    for v in b.uv:
        v.vector = (0, 0)
    reject(warp.warp, bpy.context, source, obj, options)
    if hasattr(bmesh, 'axismeld_uv_warp'):
        triangles = np.zeros((1, 2, 3, 2), dtype='f')
        for wrong in (texture, texture[:, ::-1], texture[:, :, :3].copy(), texture.astype('d')):
            reject(bmesh.axismeld_uv_warp, texture, wrong, triangles, 1001, False, True, 0)
        reject(bmesh.axismeld_uv_warp, texture, texture.copy(), triangles, 1000, True, False, 0)
    bpy.data.images.remove(source)
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)


topology()
image_warp()
with (ART / 'order-warp.json').open('x', encoding='utf8') as output:
    json.dump(RESULT, output, indent=2)
print('ORDER_WARP_PASS', {key: round(row['median'], 3) for key, row in RESULT.items()})
