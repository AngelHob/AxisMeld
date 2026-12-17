# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with --background --factory-startup --offline-mode --disable-autoexec in a private cwd."""
import hashlib
import json
import os
from pathlib import Path
import struct


KEY = 'axismeld_face_bookmarks'
NAME = 'ExportPanel'
CONTROL = 'studio_export_control'
PRIVATE = 'InternalMask_46b1'
OTHER = 'UnselectedControl_6f21'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(pairs):
    mapping = dict(pairs)
    assert len(mapping) == len(pairs), 'Duplicate JSON key'
    return mapping


def glb_fields(raw):
    magic, version, total, length, chunk = struct.unpack_from('<4sIII4s', raw)
    assert (magic, version, total, chunk) == (b'glTF', 2, len(raw), b'JSON')
    assert length % 4 == 0 and 20 + length < total
    doc = json.loads(raw[20:20 + length], object_pairs_hook=unique)
    node, = doc['nodes']
    mesh, = doc['meshes']
    assert node['name'] == NAME and node['mesh'] == 0
    assert doc['scenes'][doc.get('scene', 0)]['nodes'] == [0]
    triangles = 0
    for part in mesh['primitives']:
        assert part.get('mode', 4) == 4 and 'POSITION' in part['attributes']
        triangles += doc['accessors'][part['indices']]['count']
    assert triangles == 12, triangles
    return {k: v for k, v in node.get('extras', {}).items() if k == CONTROL or k.startswith(KEY)}


def fbx_fields(tree):
    objects, = [e for e in tree.elems if e.id == b'Objects']
    model, = [e for e in objects.elems if e.id == b'Model' and e.props[2] == b'Mesh']
    assert model.props[1].split(b'\0\1')[0] == NAME.encode(), model.props[1]
    geometry, = [e for e in objects.elems if e.id == b'Geometry' and e.props[2] == b'Mesh']
    verts, = [e for e in geometry.elems if e.id == b'Vertices']
    indices, = [e for e in geometry.elems if e.id == b'PolygonVertexIndex']
    assert len(verts.props[0]) == 24 and len(indices.props[0]) == 8
    props, = [e for e in model.elems if e.id == b'Properties70']
    result = {}
    for prop in props.elems:
        if prop.id != b'P':
            continue
        key = prop.props[0].decode()
        if key == CONTROL or key.startswith(KEY):
            assert key not in result, key
            result[key] = prop.props[-1].decode()
    return result


def inspect_file(path, expected, markers):
    raw = path.read_bytes()
    if path.suffix == '.glb':
        actual = glb_fields(raw)
    else:
        from io_scene_fbx import parse_fbx
        tree, _ = parse_fbx.parse(str(path))
        actual = fbx_fields(tree)
    leaked = [text for text in markers if text.encode() in raw]
    return dict(passed=actual == expected and not leaked, actual=actual, expected=expected,
                leaked=leaked, sha256=sha(raw), bytes=len(raw))


def main():
    import bpy
    import addon_utils
    from axismeld import face_bookmarks as faces

    if not __debug__:
        raise RuntimeError('Assertions required')
    root = Path.cwd().resolve(strict=True)
    ctx = bpy.context
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(os.environ.get('AXISMELD_TEST_ROOT', root)).resolve(strict=True) == root
    assert Path(bpy.utils.user_resource('CONFIG')).resolve(strict=True).is_relative_to(root)
    assert Path(bpy.app.tempdir).resolve(strict=True).is_relative_to(root)
    phases = ('user-only', 'private', 'collision')
    output = root / 'result.json'
    for name in ['result.json', *(p + ext for p in phases for ext in ('.glb', '.fbx'))]:
        assert not os.path.lexists(root / name), name
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    ctx.preferences.use_preferences_save = False
    for addon in ('io_scene_gltf2', 'io_scene_fbx'):
        if not addon_utils.check(addon)[1]:
            assert addon_utils.enable(addon, default_set=False) is not None, addon
    from io_scene_fbx import export_fbx_bin
    from io_scene_gltf2.blender.com import extras

    assert faces.available() and faces.DIRECTORY == KEY
    prop = bpy.types.Object.bl_rna.properties[KEY]
    assert prop.type == 'STRING' and prop.is_runtime and prop.is_hidden
    report = dict(passed=False, exports={}, modules={
        m.__name__: sha(Path(m.__file__).read_bytes()) for m in (extras, export_fbx_bin, faces)})
    mesh = bpy.data.meshes.new('PanelGeometry')
    mesh.from_pydata([(i * 2 + x, y, 0) for i in range(2) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))],
                     [], [(0, 1, 2, 3), (4, 5, 6, 7)])
    obj = bpy.data.objects.new(NAME, mesh)
    other = bpy.data.objects.new(OTHER, mesh.copy())
    ctx.scene.collection.objects.link(obj)
    ctx.scene.collection.objects.link(other)
    ctx.view_layer.update()
    ctx.view_layer.objects.active = obj
    obj.select_set(True)
    assert list(ctx.selected_objects) == [obj] and not other.select_get()
    artist = faces.encode([['1' * 32, 'ArtistData', 0, 1, dict(
        domain='FACE', version=1, total=8, count=1, digest='2' * 64)]])
    assert artist.startswith('AMFB1:')
    obj[KEY] = artist
    assert not getattr(obj, KEY) and obj[KEY] == artist

    def snapshot():
        return (getattr(obj, KEY), (obj.bl_system_properties_get() or {}).get(KEY), dict(obj.items()),
                tuple(mesh.attributes.keys()), tuple(tuple(v.co) for v in mesh.vertices),
                tuple(tuple(p.vertices) for p in mesh.polygons),
                ctx.mode, ctx.active_object, tuple(ctx.selected_objects))

    def export(phase, user, *markers):
        expected = {CONTROL: 'Keep_' + phase, **user}
        obj[CONTROL] = expected[CONTROL]
        obj.update_tag()
        ctx.view_layer.update()
        before = snapshot()
        assert before[2] == expected and ctx.active_object == obj and list(ctx.selected_objects) == [obj]
        for ext in ('.glb', '.fbx'):
            path = root / (phase + ext)
            assert not os.path.lexists(path)
            if ext == '.glb':
                result = bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                                                  export_apply=False, export_attributes=True, export_extras=True)
            else:
                result = bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'MESH'},
                                                 use_custom_props=True, use_mesh_modifiers=False, bake_anim=False)
            assert result == {'FINISHED'} and path.is_file() and path.stat().st_size, path.name
            row = inspect_file(path, expected, (OTHER, PRIVATE, '.axm_', *markers))
            report['exports'][path.name] = row
            output.write_text(json.dumps(report, indent=2), encoding='utf8')
            print('BOOKMARK_FILE', path.name, row['passed'], row['sha256'], flush=True)
            assert snapshot() == before, 'Source changed during ' + path.name

    export('user-only', {KEY: artist})
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    key = faces.edit(ctx, 'CREATE', name=PRIVATE, visible_faces=(1,))
    assert faces.members(ctx, key) == {obj: {'FACE': (1,)}}
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    raw = getattr(obj, KEY)
    assert raw.startswith('AMFB1:') and PRIVATE in raw and key in raw
    assert obj.bl_system_properties_get()[KEY] == raw and obj[KEY] == artist
    assert any(attr.name.startswith('.axm_' + key) for attr in mesh.attributes)
    report['directorySha256'] = sha(raw.encode())
    del obj[KEY]
    assert getattr(obj, KEY) == raw and KEY not in obj.keys()
    export('private', {}, key)
    obj[KEY] = artist
    obj[KEY + '.001'] = 'ArtistSuffix'
    export('collision', {KEY: artist, KEY + '.001': 'ArtistSuffix'}, key)
    assert getattr(obj, KEY) == raw and obj[KEY] == artist
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert faces.members(ctx, key) == {obj: {'FACE': (1,)}}
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert getattr(obj, KEY) == raw
    report['passed'] = len(report['exports']) == 6 and all(v['passed'] for v in report['exports'].values())
    output.write_text(json.dumps(report, indent=2), encoding='utf8')
    assert report['passed'], [name for name, row in report['exports'].items() if not row['passed']]
    print('BOOKMARK_FILE_INTEROP_OK', flush=True)


if __name__ == '__main__':
    main()
