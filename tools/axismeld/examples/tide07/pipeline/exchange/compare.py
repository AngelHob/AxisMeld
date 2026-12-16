"""Check named meshes, shape, topology, shading and timing before returning a package."""
import json
import os
from pathlib import Path
import re
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["TIDE_SCRIPT"])
from audit import analyze, scene, record, sha, aabb, geometry

assert bpy.app.background and not bpy.app.online_access
work = Path(os.environ["TIDE_WORK"])
frames = list(map(int, os.environ["TIDE_FRAMES"].split(",")))
g = work / "geometry"
src = scene(g / "source")
project = work / "delivery"
bounds = aabb(geometry(g / "source", 1))
times = {"start": 1, "end": 144, "fps": 24}
checks = {}
assert len(src["objects"]) == 170 and len(src["rig"]) == 7
assert len(src["shaders"]) == 12 and src["time"] == 24
assert not src["skins"]["Flexible hose"][0][1]
assert src["images"][0]["hash"] == sha(project / "sourceimages/HullMark.png")
for ext in ("ma", "mb", "fbx", "glb"):
    data = (project / ("Tide07." + ext)).read_bytes()
    assert not re.search(rb"[a-zA-Z]:[/\\][ -~]{15,}", data), ext
    assert b"/foobar.fbx" not in data
    if ext in ("ma", "mb"):
        assert b"sourceimages/HullMark.png" in data
for name in ("ma", "mb", "fbx", "blma", "blmb", "blfbx", "blglb"):
    p = g / name
    ext = name.removeprefix("bl")
    info = scene(p)
    assert info["sha"] == sha(project / ("Tide07." + ext))
    stats = analyze(p)
    assert [int(frame) for frame in stats["frames"]] == frames
    colors = stats["colors"]
    assert colors["baseTested"] == 11 and colors["maxBaseDelta"] < 1e-5
    assert colors["maxEmissionDelta"] < 1e-5
    if name.startswith("bl"):
        assert [1.0, 144.0] in info["actions"].values(), (name, info["actions"])
        if ext in ("glb", "fbx"):
            assert info["images"][0]["packed"]
    else:
        assert info["skins"]["skinCluster1"]["method"] in (-1, 0)
        assert set(info["rig"]) == set(info["skins"]["skinCluster1"]["bones"])
        assert stats["parentDelta"] == ["Flexible_hose"]
        if ext == "fbx":
            assert Path(info["images"][0]["resolved"]).resolve().is_relative_to(project)
    title = ("AxisMeld" if name.startswith("bl") else "Maya") + " / " + ext.upper()
    print(title, stats["worstMeters"], stats["maxUVDelta"], flush=True)
    checks[title] = stats
summary = dict(asset="TIDE07", space="meters / Z up / forward +X", firstFrameBounds=bounds,
               dimensionsMeters=(np.array(bounds[1])-bounds[0]).tolist(), timeline=times,
               frames=frames, sourceCounts=record(src["objects"]), rig=src["rig"],
               tolerances=dict(worldMeters=5e-5, uv=2e-5, colors=1e-5),
               fbxmaya=scene(g / "ma")["fbxmaya"], comparisons=checks)
(work / "measurements.json").write_text(json.dumps(summary, allow_nan=False), "utf8")
print("DCC_OK")
