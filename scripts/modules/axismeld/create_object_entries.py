# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Create commands and option boxes. Importable without a running host."""
from types import MappingProxyType

from .menubar_actions import ACTIONS, HOTBOX_CREATES
from .modeling_schema import op


# A Create menu action and its settings have different dispatchers. Keep the existing
# native bodies and use the same modeling option command for the two menu surfaces.
ACTION_OPTIONS = MappingProxyType({
    body: 'object.' + body.replace('.', '_') + '.options' for body in HOTBOX_CREATES
    if ACTIONS[body].get('maya_command')
})
_OTHER = {
    'object.create_ambient_light': ('lights.ambient_light', 'CreateAmbientLight'),
    'object.create_volume_light': ('lights.volume_light', 'CreateVolumeLight'),
    'object.create_camera_aim': ('cameras.camera_and_aim', 'CreateCameraAim'),
    'object.create_camera_aim_up': ('cameras.camera_aim_and_up', 'CreateCameraAimUp'),
    'object.create_illustrator': ('adobe_r_illustrator_r_object', 'CreateIllustratorCurves'),
    'object.create_reference_image': ('free_image_plane', 'CreateImagePlane'),
    'object.create_collection': ('sets.set', 'CreateSet'),
}
OPTIONS = frozenset((*ACTION_OPTIONS.values(), *(key + '.options' for key in _OTHER)))


def resolve(reference, body):
    if body in ACTION_OPTIONS:
        row = HOTBOX_CREATES[body]
        rtc = ACTIONS[body]['maya_command']
        key = ACTION_OPTIONS[body]
    elif body in _OTHER:
        suffix, rtc = _OTHER[body]
        row = 'maya.common.create.' + suffix
        key = body + '.options'
    else:
        return None
    cell = reference.get('options') or {}
    if (reference.get('id') == row and reference.get('maya_command') == rtc and
            cell.get('id') == row + '.options' and cell.get('maya_command') == rtc + 'Options'):
        return key
    return None


def specs():
    for kind, label, operator, module, reason in (
            ('ambient', 'Ambient Light (World)', 'world_light', 'world_light',
             'Add a background shader to this scene. Lights the world and brightens the background.'),
            ('volume', 'Volume Light (Emissive Volume)', 'volume_light', 'volume_primitives',
             'Add a mesh filled with an emissive volume at the 3D cursor. Solid view shows the boundary.')):
        key = 'object.create_' + kind + '_light'
        rtc = _OTHER[key][1]
        for options in (False, True):
            yield op(key + ('.options' if options else ''), label + (' Options' if options else ''), 'Create',
                     'object.axismeld_' + operator, section=('Lights',), invoke=True, replayable=False,
                     kwargs={'show_options': options}, maya=(rtc + ('Options' if options else ''),),
                     source='scripts/modules/axismeld/' + module + '.py', difference=reason)

    for kind, title in (('SUN', 'Directional Light'), ('POINT', 'Point Light'),
                        ('SPOT', 'Spot Light'), ('AREA', 'Area Light')):
        body = 'create.light_' + kind.lower()
        yield op(ACTION_OPTIONS[body], title + ' Options', 'Create', 'object.axismeld_create_light_options',
                 section=('Lights',), invoke=True, replayable=False, kwargs={'kind': kind},
                 maya=(ACTIONS[body]['maya_command'] + 'Options',),
                 source='scripts/modules/axismeld/create_light.py',
                 difference='Set color, energy and dimensions for a new Blender light at the 3D cursor.')

    for kind, title, base, rtc in (
            ('CAMERA', 'Camera', 'object.create_camera', 'CreateCameraOnly'),
            ('AIM', 'Camera and Aim', 'object.create_camera_aim', 'CreateCameraAim'),
            ('AIM_UP', 'Camera, Aim and Up', 'object.create_camera_aim_up', 'CreateCameraAimUp')):
        for options in ((True,) if kind == 'CAMERA' else (False, True)):
            yield op(base + ('.options' if options else ''), title + (' Options' if options else ''),
                     'Create', 'object.axismeld_create_camera', section=('Cameras',), invoke=True, replayable=False,
                     kwargs={'kind': kind, 'show_options': options}, maya=(rtc + ('Options' if options else ''),),
                     source='scripts/modules/axismeld/create_camera.py',
                     difference=('Set focal length and clipping for a new camera without switching the view.'
                                 if kind == 'CAMERA' else
                                 'Use native camera constraints and separate, movable empty objects as controls.'))

    for options in (False, True):
        yield op('object.create_illustrator' + ('.options' if options else ''),
                 'Illustrator 8 Object Options' if options else 'Illustrator 8 Object…', 'Create',
                 'curve.axismeld_illustrator_object', section=('Objects',), invoke=True, replayable=False,
                 maya=('CreateIllustratorCurvesOptions' if options else 'CreateIllustratorCurves',),
                 kwargs={'show_options': options}, source='scripts/modules/axismeld/illustrator_create.py',
                 difference='Read Illustrator 8 paths as editable Bezier curves or beveled meshes. Convert text to outlines first.')
    yield op('object.create_reference_image.options', 'Free Image Plane Options', 'Create',
             'object.axismeld_free_image_plane_options', section=('Objects',), invoke=True, replayable=False,
             maya=('CreateImagePlaneOptions',), source='scripts/modules/axismeld/free_image_plane.py',
             difference='Choose the alignment, size, opacity and depth of a single local reference image.')
    yield op('object.create_collection.options', 'Set Options', 'Create', 'object.axismeld_create_set_options',
             section=('Object Collections',), invoke=True, replayable=False, maya=('CreateSetOptions',),
             source='scripts/modules/axismeld/create_set.py',
             difference='Name a Blender collection or create a disjoint object set in an existing partition.')
