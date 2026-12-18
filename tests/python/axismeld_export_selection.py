# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise native selection presets in one disposable background process."""
from pathlib import Path
import argparse
import sys
import tempfile

import bpy
from axismeld import export_selection

FORMATS = {
    'obj': ('wm.obj_export', 'wm.obj_import'),
    'stl': ('wm.stl_export', 'wm.stl_import'),
    'ply': ('wm.ply_export', 'wm.ply_import'),
    'abc': ('wm.alembic_export', 'wm.alembic_import'),
    'usdc': ('wm.usd_export', 'wm.usd_import'),
    'fbx': ('export_scene.fbx', 'import_scene.fbx'),
    'glb': ('export_scene.gltf', 'import_scene.gltf'),
}


def call(name, path, **kwargs):
    group, action = name.split('.')
    op = getattr(getattr(bpy.ops, group), action)
    if 'as_background_job' in op.get_rna_type().properties:
        kwargs['as_background_job'] = False
    assert op(filepath=str(path), **kwargs) == {'FINISHED'}, name


def round_trip(ext, root):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    assert not export_selection.available(ctx)
    bpy.ops.mesh.primitive_cube_add(size=6, location=(80, 0, 0))
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
    assert len(ctx.selected_objects) == 1 and export_selection.available(ctx)
    values = {key: preset for key, _, preset in export_selection.formats(ctx, bpy.ops)}
    exporter, importer = FORMATS[ext]
    if exporter not in values:
        print('SKIP unavailable', exporter, flush=True)
        return False
    props = values[exporter]
    assert props and props['check_existing'] and not props['collection']
    if ext == 'glb':
        ctx.scene['glTF2ExportSettings'] = {'use_selection': False}
        saved = {key: p for key, _, p in export_selection.formats(ctx, bpy.ops)}
        assert saved[exporter] is None and not ctx.scene['glTF2ExportSettings']['use_selection']
        del ctx.scene['glTF2ExportSettings']
    if ext == 'abc':
        props.update(start=1, end=1)
    path = root / ('选中.' + ext)
    call(exporter, path, **props)
    assert path.stat().st_size and len(ctx.scene.objects) == 2 and len(ctx.selected_objects) == 1
    bpy.ops.wm.read_factory_settings(use_empty=True)
    call(importer, path)
    ctx.view_layer.update()
    meshes = [obj for obj in ctx.scene.objects if obj.type == 'MESH']
    assert len(meshes) == 1, (ext, [o.name for o in meshes])
    item, = meshes
    assert all(abs(d - 2) < .001 for d in item.dimensions), (ext, tuple(item.dimensions))
    assert item.matrix_world.translation.length < .001, ext
    print('SELECTION_EXPORT_ROUNDTRIP', ext, path.stat().st_size, tuple(item.dimensions), flush=True)
    return True


def main():
    if not bpy.app.background or bpy.data.filepath or bpy.data.is_dirty:
        raise SystemExit('Use a fresh isolated background process')
    parser = argparse.ArgumentParser()
    parser.add_argument('--only', nargs='+', choices=FORMATS, default=list(FORMATS))
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    with tempfile.TemporaryDirectory() as temp:
        done = [ext for ext in args.only if round_trip(ext, Path(temp))]
        assert done
        print('AXISMELD_EXPORT_SELECTION_PASS', done, flush=True)


if __name__ == '__main__':
    main()
