"""Export only the vehicle. The loaded file is never overwritten."""
import os
import sys

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["TIDE_SCRIPT"])
from portable_fbx import portable
from scene_utils import load, staging, w

scene, rig, objects = load()
staging(scene, rig, objects)
assert len(rig.data.bones) == 7 and len(objects) == 171
assert all(not mod.use_deform_preserve_volume for obj in objects
           for mod in obj.modifiers if mod.type == "ARMATURE")

# The view-dependent ramp is not portable. Keep the author's blue socket
# value on the exchange copy. Otherwise the glTF exporter uses plain white.
glass = bpy.data.materials["M09_Acrylic_viewport"].node_tree
socket = next(n for n in glass.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"]
link, = socket.links
assert link.from_node.type == "VALTORGB" and socket.default_value[2] > socket.default_value[0]
glass.links.remove(link)
bpy.context.view_layer.update()

out = w / "raw"
out.mkdir()


def write(extension, operator, **options):
    path = out / ("Tide07." + extension)
    status = operator("EXEC_DEFAULT", False, filepath=str(path), use_selection=True, **options)
    assert status == {"FINISHED"} and path.stat().st_size > 100
    assert scene.frame_current == 1
    print(extension, path.stat().st_size, flush=True)


write("ma", bpy.ops.export_scene.axismeld_export_maya)
write("mb", bpy.ops.export_scene.axismeld_export_maya)
write("fbx", bpy.ops.export_scene.fbx, add_leaf_bones=False, apply_unit_scale=True,
      axis_forward="-Z", axis_up="Y", path_mode="COPY", embed_textures=True, bake_anim=True,
      bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False, bake_anim_simplify_factor=0)
portable(w)
write("glb", bpy.ops.export_scene.gltf, export_format="GLB", export_apply=True,
      export_animations=True, export_frame_range=True, export_force_sampling=True,
      export_animation_mode="SCENE")
print("DCC_OK")
