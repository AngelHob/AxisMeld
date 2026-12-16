# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with a fresh, isolated --background --factory-startup --offline-mode process."""
from pathlib import Path
import tempfile
from types import SimpleNamespace

import bpy
from io_scene_fbx import encode_bin, import_fbx, parse_fbx

assert __debug__ and bpy.app.background and not bpy.app.online_access


def child(parent, name):
    elem = encode_bin.FBXElem(name)
    parent.elems.append(elem)
    return elem


root = encode_bin.FBXElem(b'')
child(root, b'FileId').add_bytes(bytes(16))
child(root, b'CreationTime').add_string(b'')
props = child(child(root, b'Model'), b'Properties70')
expected = {}
for i, value in enumerate((-32768, -1, 0, 5, 32767, 65536, 7)):
    prop = child(props, b'P')
    label = 'filmboxTypeID' if value == 5 else f'number{i}'
    for field in (label.encode(), b'Integer' if value == 65536 else b'Short',
                  b'', b'A' if value == 7 else b'A+UH'):
        prop.add_string(field)
    if value == 65536:
        prop.add_int32(value)
    else:
        prop.add_int16(value)
    if value != 7:
        expected[label] = value

with tempfile.TemporaryDirectory() as tmp:
    path = str(Path(tmp) / 'signed.fbx')
    encode_bin.write(path, root, 7400)
    parsed, version = parse_fbx.parse(path)
    assert version == 7400
    model, = [element for element in parsed.elems if element.id == b'Model']
    obj = bpy.data.objects.new('Custom property check', None)
    import_fbx.blen_read_custom_properties(model, obj, SimpleNamespace())
    assert dict(obj.items()) == expected, dict(obj.items())
    assert all(type(obj[key]) is int for key in expected)
    bpy.data.objects.remove(obj)
print('AXISMELD_FBX_SHORT_PASS')
