# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read back seven distinct custom corner normals from one native Max mesh."""

import argparse
import json
import math
from pathlib import Path
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exchange', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_max_shared_transfer import load_direct
    direct = load_direct(args.exchange.resolve(strict=True))
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    tempfile.tempdir = str(folder)
    target = folder / 'custom.max'
    vertices = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [2, .5, 0]]
    faces = [[0, 1, 2, 3], [1, 4, 2]]
    normals = []
    for i in range(7):
        value = (i * .05 - .15, .16 if i < 4 else -.19, 1.)
        normals.append([x / math.hypot(*value) for x in value])
    mesh = dict(vertices=vertices, faces=faces, normals=normals, materials=[],
                material_indices=[0, 0], uvs=[])
    matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    node = dict(type='MESH', id='probe', parent=None, name='NormalProbe', samples=[], matrix=matrix, mesh=mesh)
    data = dict(version=1, start=1, end=5, fps=30, materials={}, nodes=[node])
    created = direct.write(target, data)
    _, digest, restored = direct.read(target)
    obj, = restored['nodes']
    result = obj['mesh']
    checks = dict(source=direct.digest(target) == digest,
                  topology=faces == result['faces'] and len(vertices) == len(result['vertices']),
                  corners=len(normals) == len(result['normals']),
                  warnings=not created.get('warnings') and not restored.get('warnings'))
    errors = [math.dist(x, y) for x, y in zip(normals, result['normals'])]
    checks['directions'] = max(errors, default=1) < 1e-5
    report = dict(sha256=digest, checks=checks, created=created, expected=data, restored=restored, errors=errors)
    with (folder / 'result.json').open('x', encoding='utf8') as out:
        json.dump(report, out, ensure_ascii=False, allow_nan=False, indent=2)
    print(checks, errors, flush=True)
    if not all(checks.values()):
        raise RuntimeError('Custom normal transfer mismatch')


if __name__ == '__main__':
    main()
