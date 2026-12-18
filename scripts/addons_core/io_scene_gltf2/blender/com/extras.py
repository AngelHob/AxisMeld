# SPDX-FileCopyrightText: 2018-2021 The glTF-Blender-IO authors
#
# SPDX-License-Identifier: Apache-2.0


import re

import bpy
from .json_util import is_json_convertible
from .gltf2_blender_utils import find_unused_name


# Custom properties, which are in most cases present and should not be imported/exported.
BLACK_LIST = [
    'cycles',
    'cycles_visibility',
    'cycles_curves',
    'glTF2ExportSettings']


def _is_axismeld_set_metadata(owner, key, value):
    """Only match private system fields. User properties may have identical names and values."""
    if not isinstance(value, str):
        return False
    if isinstance(owner, bpy.types.Mesh) and key == 'axismeld_merge_proof':
        return value.startswith('AMMP1:')
    if isinstance(owner, bpy.types.Object):
        if key == 'axismeld_quick_manifest':
            return value.startswith('AMQM1:')
        if key == 'axismeld_face_bookmarks':
            return value.startswith('AMFB1:')
        if key == 'axismeld_component_sets':
            return value.startswith('AMCS1:')
        if key == 'axismeld_quick_members':
            return re.match(r'\s*[0-9a-f]{32}:[0-9]+(?:\s|$)', value) is not None
    if isinstance(owner, bpy.types.Scene) and key == 'axismeld_quick_origins':
        return value.startswith('AMQO1:')
    if isinstance(owner, bpy.types.Scene) and key == 'axismeld_quick_sets':
        # v1/v2 scene directories can include hidden or unselected object names.
        return re.match(r'\s*\[\s*[12]\s*,\s*\[\s*\[\s*"[0-9a-f]{32}"', value) is not None
    return False


def generate_extras(blender_element, blender_data_type, export_settings):
    """Filter and create a custom property, which is stored in the glTF extra field."""
    if not blender_element:
        return None

    # Warning for devs: there is another dict in anim_extra_utils.py
    # Please keep them in sync for new entries
    gltf_data_type = {
        'objects': 'nodes',
        'bones': 'nodes',
        'meshes': 'meshes',
        'materials': 'materials',
        'lights': 'extensions/KHR_lights_punctual/lights'}.get(
        blender_data_type,
        blender_data_type)

    extras = {}

    if export_settings['gltf_export_anim_pointer'] is True:
        export_settings['KHR_animation_pointer']['extras'][blender_data_type][id(blender_element)] = {}
        export_settings['KHR_animation_pointer']['extras'][blender_data_type][id(blender_element)]['paths'] = {}

    # Custom properties
    for custom_property in blender_element.keys():
        if custom_property in BLACK_LIST or custom_property.startswith("gltf"):
            continue

        if custom_property == '_axismeld_source_v1' and isinstance(blender_element, bpy.types.Object):
            from axismeld.exchange.direct import is_source_tag
            if is_source_tag(blender_element[custom_property]):
                continue

        value = __to_json_compatible(blender_element[custom_property])

        if value is not None:
            extras[custom_property] = value

            if export_settings['gltf_export_anim_pointer'] is True:
                # We are supporting only 1 item custom properties for now
                if not isinstance(value, (int, float, bool)):
                    continue

                # Store the path of the custom property for KHR_animation_pointer
                path_ = {}
                path_['length'] = 1
                path_['path'] = "/" + gltf_data_type + "/XXX/extras/" + custom_property

                export_settings['KHR_animation_pointer']['extras'][blender_data_type][id(
                    blender_element)]['paths']["[\"" + custom_property + "\"]"] = path_

    # System Custom Properties (ID properties)
    blender_element_reference = blender_element['gltf2_original_mesh'] \
        if 'gltf2_original_mesh' in blender_element.keys() else blender_element
    properties = blender_element_reference.bl_system_properties_get() or {}
    for sys_property in properties.keys():
        if sys_property in BLACK_LIST or sys_property.startswith("gltf"):
            continue

        # Private viewport state can include hidden members and camera pointers.
        # This loop contains only system properties. Keep same-name user extras above.
        if ((isinstance(blender_element_reference, bpy.types.Scene) and
             sys_property in {'axismeld_isolate_bookmarks', 'axismeld_view_bookmarks', 'axismeld_lod_groups',
                              'axismeld_quick_partitions'}) or
                (isinstance(blender_element_reference, bpy.types.Object) and sys_property in {'axismeld_isolate_tags', 'axismeld_lod_member'})):
            continue

        value = __to_json_compatible(properties[sys_property])

        if _is_axismeld_set_metadata(blender_element_reference, sys_property, value):
            continue

        if value is not None:
            if sys_property in extras.keys():
                # If already present in extras, it means a custom property with the same name exists
                # We are going to make the name unique
                unique_name = find_unused_name(extras, sys_property)
            else:
                unique_name = sys_property
            extras[unique_name] = value

    if not extras:
        return None

    return extras


def __to_json_compatible(value):
    """Make a value (usually a custom property) compatible with json"""

    if isinstance(value, bpy.types.ID):
        return value

    elif isinstance(value, str):
        return value

    elif isinstance(value, (int, float)):
        return value

    # for list classes
    elif isinstance(value, list):
        value = list(value)
        # make sure contents are json-compatible too
        for index in range(len(value)):
            value[index] = __to_json_compatible(value[index])
        return value

    # for IDPropertyArray classes
    elif hasattr(value, "to_list"):
        value = value.to_list()
        return value

    elif hasattr(value, "to_dict"):
        value = value.to_dict()
        if is_json_convertible(value):
            return value

    return None


def set_extras(blender_element, extras, exclude=[]):
    """Copy extras onto a Blender object."""
    if not extras or not isinstance(extras, dict):
        return

    for custom_property, value in extras.items():
        if custom_property in BLACK_LIST + ["gltf_tmp_data_animations"]:
            continue
        if custom_property in exclude:
            continue

        try:
            blender_element[custom_property] = value
        except Exception:
            # Try to convert to string
            try:
                blender_element[custom_property] = str(value)
            except Exception:
                print('Error setting property %s to value of type %s' % (custom_property, type(value)))
