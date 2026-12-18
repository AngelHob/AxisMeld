# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Named 3D view states. No camera transform or camera data writes."""
import json
import math
import uuid


BOOKMARKS = 'axismeld_view_bookmarks'


class BookmarkError(ValueError):
    """Rejected without changing the requested view or bookmark."""


def writable(scene):
    return scene.is_editable and scene.library is None and scene.override_library is None


# Session-only viewport state, never part of the saved bookmark payload.
_ignored_frames = {}


def forget_camera_frame(space):
    if _ignored_frames:
        _ignored_frames.pop(space.as_pointer(), None)


def available(space):
    return (space is not None and space.type == 'VIEW_3D' and not space.region_quadviews and
            space.region_3d is not None and not space.region_3d.lock_rotation and
            not space.lock_camera and not space.lock_cursor and space.lock_object is None)


def _check_camera(context, camera):
    if camera is None or camera.type != 'CAMERA' or camera.data is None:
        raise BookmarkError('CAMERA')
    objects = context.view_layer.objects
    # Linked objects can share a name with a local camera in the same layer.
    if objects.get(camera.name) != camera and not any(obj == camera for obj in objects):
        raise BookmarkError('CAMERA')


def _validate(state):
    def number(x):
        return type(x) in (float, int) and -3.4e38 <= x <= 3.4e38

    def vector(v, size):
        return isinstance(v, list) and len(v) == size and all(map(number, v))

    if not isinstance(state, list) or len(state) != 9:
        raise BookmarkError('DATA')
    version, mode, location, rotation, distance, lens, zoom, offset, roll = state
    if not (type(version) is int and version == 1 and mode in ('PERSP', 'ORTHO', 'CAMERA') and
            vector(location, 3) and vector(rotation, 4) and abs(math.hypot(*rotation) - 1) < 1e-4 and
            number(distance) and distance >= 0 and number(lens) and 1 <= lens <= 250 and
            number(zoom) and -30 <= zoom <= 600 and vector(offset, 2) and
            number(roll) and abs(roll) <= math.pi + 1e-6):
        raise BookmarkError('DATA')
    return state


def _state(space):
    region = space.region_3d
    return _validate([1, region.view_perspective, list(region.view_location), list(region.view_rotation),
                      region.view_distance, space.lens, region.view_camera_zoom,
                      list(region.view_camera_offset), region.view_camera_roll])


def _capture(context):
    space = context.space_data
    if not available(space):
        raise BookmarkError('LOCK')
    state = _state(space)
    camera = None
    if state[1] == 'CAMERA':
        camera = space.camera
        _check_camera(context, camera)
        # IDP_AssignID would promote an indirect library link to a direct one.
        if camera.is_library_indirect:
            raise BookmarkError('INDIRECT')
    return json.dumps(state, separators=(',', ':')), camera


def find(rows, token):
    hits = [(i, row) for i, row in enumerate(rows) if row.token == token]
    if not token or len(hits) != 1:
        raise BookmarkError('MISSING')
    return hits[0]


def edit(context, action, *, token='', name=''):
    if not writable(context.scene):
        raise BookmarkError('READ_ONLY')
    rows = getattr(context.scene, BOOKMARKS)
    if action != 'CREATE':
        index, row = find(rows, token)
    if action == 'DELETE':
        rows.remove(index)
        return
    if action in {'CREATE', 'RENAME'}:
        name = name.strip()
        if not name or len(name) > 80 or not name.isprintable():
            raise BookmarkError('NAME')
        if any(item.title == name and (action == 'CREATE' or item.token != token) for item in rows):
            raise BookmarkError('DUPLICATE')
        if action == 'RENAME':
            row.title = name
            return
    if action not in {'CREATE', 'UPDATE'}:
        raise BookmarkError('DATA')
    payload, camera = _capture(context)
    if action == 'CREATE':
        row = rows.add()
        try:
            row.token = uuid.uuid4().hex
            row.title = name
            row.payload = payload
            if camera is not None:
                row.camera = camera
        except Exception:
            rows.remove(len(rows) - 1)
            raise
    else:
        old = row.payload, row.camera
        try:
            row.payload = payload
            row.camera = camera
        except Exception:
            row.payload, row.camera = old
            raise


def _apply(space, state, *, rollback=False):
    _, mode, location, rotation, distance, lens, zoom, offset, roll = state
    region = space.region_3d
    space.lens = lens
    region.view_location = location
    region.view_rotation = rotation
    region.view_distance = distance
    if rollback or mode == 'CAMERA':
        region.view_camera_zoom = zoom
        region.view_camera_offset = offset
        region.view_camera_roll = roll
    region.view_perspective = mode


def recall(context, token):
    space = context.space_data
    if not available(space):
        raise BookmarkError('LOCK')
    _, row = find(getattr(context.scene, BOOKMARKS), token)
    try:
        state = _validate(json.loads(row.payload))
    except (TypeError, ValueError, RecursionError) as error:
        raise BookmarkError('DATA') from error
    if state[1] == 'CAMERA':
        _check_camera(context, row.camera)
    before = _state(space)
    camera, local = space.camera, space.use_local_camera
    switch = state[1] == 'CAMERA' and camera != row.camera
    try:
        if switch:
            # Assigning camera while scene-locked would also replace Scene.camera.
            space.use_local_camera = True
            if not space.use_local_camera:
                raise BookmarkError('LOCK')
            space.camera = row.camera
        _apply(space, state)
    except Exception:
        if switch and space.use_local_camera:
            if local:
                space.camera = camera
            else:
                space.use_local_camera = False
        _apply(space, before, rollback=True)
        raise
    forget_camera_frame(space)
