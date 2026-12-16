"""Remove path metadata from a new Tide 07 FBX with the installed FBX reader/writer."""
from pathlib import Path
from collections import Counter
from io_scene_fbx import encode_bin, parse_fbx

TYPES = dict(zip("BCZYILFDRSilfdbc", (
    "bool", "char", "int8", "int16", "int32", "int64", "float32", "float64", "bytes", "string",
    "int32_array", "int64_array", "float32_array", "float64_array", "bool_array", "byte_array",
)))


def portable(work):
    source = work / "raw/Tide07.fbx"
    target = work / "portable.fbx"
    assert not target.exists()
    substitutions = {
        str(work / "src/assets/Tide07.blend").encode(): b"../assets/Tide07.blend",
        str(work / "raw/Tide07.fbm/HullMark.png").encode(): b"Tide07.fbm/HullMark.png",
        b"/foobar.fbx": b"Tide07.fbx",
    }
    changes = Counter()

    def copy_node(node):
        dest = encode_bin.FBXElem(node.id)
        for index, (kind, value) in enumerate(zip(node.props_type, node.props, strict=True)):
            if kind == ord("S"):
                if value in substitutions:
                    changes[value] += 1
                    node.props[index] = value = substitutions[value]
                assert not Path(value.decode("utf8")).is_absolute(), (node.id, value)
            getattr(dest, "add_" + TYPES[chr(kind)])(value)
        dest.elems.extend(copy_node(child) for child in node.elems)
        return dest

    root, version = parse_fbx.parse(str(source))
    clean = copy_node(root)
    assert all(changes[name] for name in substitutions), changes
    encode_bin.write(str(target), clean, version)
    # All elements, property types, numeric values and embedded bytes must be identical.
    assert parse_fbx.parse(str(target)) == (root, version)
    print("PORTABLE_FBX", sum(changes.values()), target.stat().st_size)
