# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the two standalone glTF DLLs using a folded grid with a UV discontinuity."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import struct
import sys


SCRIPT = Path(__file__).resolve()
EXTENSION = {'draco': 'KHR_draco_mesh_compression', 'meshopt': 'EXT_meshopt_compression'}
NX, NY = 16, 12


def digest(file):
    with file.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def payload(path, codec):
    raw = path.read_bytes()
    assert struct.unpack_from('<4sII', raw) == (b'glTF', 2, len(raw))
    size, tag = struct.unpack_from('<I4s', raw, 12)
    assert tag == b'JSON'
    doc = json.loads(raw[20:20 + size])
    length, tag = struct.unpack_from('<I4s', raw, 20 + size)
    assert tag == b'BIN\x00' and 28 + size + length == len(raw)
    extension = EXTENSION[codec]
    assert extension in doc['extensionsUsed'] and extension in doc['extensionsRequired']
    mesh, = doc['meshes']
    prim, = mesh['primitives']
    assert {'POSITION', 'TEXCOORD_0'} <= prim['attributes'].keys()
    assert doc['accessors'][prim['indices']]['count'] == 6 * NX * NY
    if codec == 'draco':
        item = prim['extensions'][extension]
        assert {'POSITION', 'TEXCOORD_0'} <= item['attributes'].keys()
        chunks = [doc['bufferViews'][item['bufferView']]]
    else:
        chunks = [v['extensions'][extension] for v in doc['bufferViews'] if extension in v.get('extensions', {})]
        assert {'ATTRIBUTES', 'TRIANGLES'} <= {c['mode'] for c in chunks}
    for chunk in chunks:
        assert chunk['buffer'] == 0 and chunk['byteLength'] > 0
        offset = chunk.get('byteOffset', 0)
        assert 0 <= offset < offset + chunk['byteLength'] <= length
    return sum(c['byteLength'] for c in chunks)


def launch():
    from axismeld_monitor_runner import isolated_environment, run_private

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--codec', choices=EXTENSION, required=True)
    parser.add_argument('--input', type=Path, help='Read a previously exported sample only')
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    folder = args.output.resolve()
    assert not folder.is_relative_to(exe.parent) and __debug__
    folder.mkdir(parents=True)
    path = args.input.resolve(strict=True) if args.input else folder / (args.codec + '.glb')
    report = dict(binary=digest(exe), script=digest(SCRIPT), codec=args.codec, sessions=[])
    for stage in (('import',) if args.input else ('export', 'import')):
        if stage == 'import':
            report.update(compressedBytes=payload(path, args.codec), file=digest(path))
        lab = folder / stage
        lab.mkdir()
        env = isolated_environment(lab)
        env.update(AXM_GLB_STAGE=stage, AXM_GLB_FILE=str(path), AXM_GLB_CODEC=args.codec)
        log = lab / 'events.log'
        cmd = [str(exe), '--background', '--factory-startup', '--disable-autoexec', '--offline-mode',
               '--python-exit-code', '1', '--python', str(SCRIPT)]
        stage_info = run_private(cmd, env, log, timeout=150)
        text = log.read_text(encoding='utf8', errors='replace')
        print(text[-850:], flush=True)
        assert stage_info['returncode'] == stage_info['foreground'] == 0 and stage_info['samples'] > 0
        assert 'RC_GLB_OK ' + stage in text and 'Traceback' not in text and 'Blender quit' in text
        report['sessions'].append(dict(stage=stage, log=digest(log), **stage_info))
    assert report['file'] == digest(path) and report['binary'] == digest(exe)
    report.update(status='IMPORT_PASS' if args.input else 'PASS')
    (folder / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('RC_GLB', report['status'], args.codec, report['compressedBytes'])


def grid():
    points = [(i / 8, j / 8, ((i + j) % 4) / 32) for j in range(NY + 1) for i in range(NX + 1)]
    faces, uv = [], {}
    for j in range(NY):
        for i in range(NX):
            a = i + j * (NX + 1)
            b = a + NX + 1
            for tri in ((a, a + 1, b), (a + 1, b + 1, b)):
                faces.append(tri)
                for v in tri:
                    uv[tri, v] = ((v % (NX + 1)) / 32 + (0.5 if i >= NX // 2 else 0), (v // (NX + 1)) / 16)
    return points, faces, uv


def exercise():
    import addon_utils
    import bpy

    assert bpy.app.background and bpy.app.factory_startup and __debug__
    stage, codec = os.environ['AXM_GLB_STAGE'], os.environ['AXM_GLB_CODEC']
    path = Path(os.environ['AXM_GLB_FILE'])
    addon_utils.enable('io_scene_gltf2', default_set=False)
    from io_scene_gltf2.io.com.library import dll_path
    name = 'bf_intern_' + codec + '_bridge'
    bridge = Path(bpy.app.binary_path).parent / 'blender.shared' / (name + '.dll')
    assert dll_path(name, codec).samefile(bridge)
    print('RC_GLB_LIBRARY', name, digest(bridge), flush=True)
    points, faces, uv = grid()
    if stage == 'export':
        assert not path.exists() and path.parent == Path(os.environ['AXISMELD_TEST_ROOT']).parent
        assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
        mesh = bpy.data.meshes.new('Folded')
        mesh.from_pydata(points, [], faces)
        layer = mesh.uv_layers.new()
        for face in mesh.polygons:
            for loop in face.loop_indices:
                layer.uv[loop].vector = uv[faces[face.index], mesh.loops[loop].vertex_index]
        obj = bpy.data.objects.new('Folded', mesh)
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        options = ({'export_draco_mesh_compression_enable': True} if codec == 'draco'
                   else {'export_meshopt_compression_enable': True, 'export_meshopt_extension': EXTENSION[codec]})
        assert bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                                         export_texcoords=True, export_normals=True, **options) == {'FINISHED'}
    else:
        assert stage == 'import'
        old = set(bpy.context.scene.objects)
        assert bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False) == {'FINISHED'}
        obj, = set(bpy.context.scene.objects) - old
        mesh = obj.data
        assert len(mesh.polygons) == len(faces) and len(mesh.uv_layers) == 1
        corners = mesh.uv_layers.active.uv
        by_set = {frozenset(tri): tri for tri in faces}
        peak = tex = 0.0
        for face in mesh.polygons:
            ids = []
            for v in face.vertices:
                pos = obj.matrix_world @ mesh.vertices[v].co
                assert all(-0.001 <= c <= 3.0 for c in pos)
                ix = round(pos.x * 8) + round(pos.y * 8) * (NX + 1)
                peak = max(peak, *(abs(c - d) for c, d in zip(pos, points[ix])))
                ids.append(ix)
            tri = by_set.pop(frozenset(ids))
            offset = tri.index(ids[0])
            assert tuple(ids) == tri[offset:] + tri[:offset]
            for v, loop in zip(ids, face.loop_indices):
                tex = max(tex, *(abs(a - b) for a, b in zip(corners[loop].vector, uv[tri, v])))
        print('RC_GLB_MESH', len(faces), peak, tex, flush=True)
        assert not by_set and peak <= 0.001 and tex <= 0.001
    print('RC_GLB_OK', stage, codec, flush=True)


if __name__ == '__main__':
    exercise() if 'bpy' in sys.modules else launch()
