# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only NLA strip selection plans, grouped by the shared Action ID."""


def _local(block):
    return block.is_editable and not (block.library or block.override_library or block.is_evaluated)


def _source(strip, slots):
    action = strip.action
    if not action or not _local(action):
        return None
    slot = strip.action_slot
    if (not slot or slot.id_data != action or slot.target_id_type != 'OBJECT' or
            slot.handle != strip.action_slot_handle):
        return None
    uid = action.session_uid
    if uid not in slots:
        # Read each Action once, without ensuring any new layers, slots or channel bags.
        slots[uid] = {bag.slot_handle
                      for layer in action.layers
                      for keys in layer.strips if keys.type == 'KEYFRAME'
                      for bag in keys.channelbags if any(not fc.is_empty for fc in bag.fcurves)}
    return uid if slot.handle in slots[uid] else None


def _matches(owners, requested, match):
    if match == 'exact':
        return owners == requested
    if match == 'all':
        return requested <= owners
    if match == 'any':
        return not requested.isdisjoint(owners)
    return requested.isdisjoint(owners)


def plan(context, objects, match, parents):
    """Return (object, track, strip, desired_select) entries for immediate use by the caller."""
    import bpy

    scene = context.scene
    if (not objects or match not in {'exact', 'all', 'any', 'none'} or type(parents) is not bool or
            context.mode != 'OBJECT' or not scene or not _local(scene) or scene.is_nla_tweakmode or
            getattr(context.space_data, 'type', None) != 'VIEW_3D'):
        return ()

    requested = set(objects)
    view = context.space_data
    selectable = {obj for obj in context.selectable_objects
                  if not view.axismeld_camera_hidden(obj)}
    if not requested <= selectable or not requested.issubset(context.selected_objects):
        return ()

    elsewhere = {obj for other in bpy.data.scenes if other != scene for obj in other.objects}
    owners = {}
    slots = {}
    rows = []
    for obj in context.view_layer.objects:
        data = obj.animation_data
        if (not data or not data.use_nla or data.use_tweak_mode or obj.mode != 'OBJECT' or
                obj not in selectable or obj in elsewhere or not _local(obj)):
            continue
        for track in data.nla_tracks:
            if track.lock:
                continue
            pending = [(strip, None) for strip in reversed(tuple(track.strips))]
            while pending:
                strip, parent = pending.pop()
                if strip.is_property_readonly('select'):
                    continue
                if strip.type == 'META':
                    if parents:
                        index = len(rows)
                        rows.append((obj, track, strip, parent, None))
                        parent = index
                    pending.extend((child, parent) for child in reversed(tuple(strip.strips)))
                elif strip.type == 'CLIP':
                    source = _source(strip, slots)
                    if source is not None:
                        owners.setdefault(source, set()).add(obj)
                        rows.append((obj, track, strip, parent, source))

    hits = {uid for uid, group in owners.items() if _matches(group, requested, match)}
    if not hits:
        return ()

    # Walk backwards so all descendants contribute before their parent is visited.
    # None means a META without any eligible source. Preserve its existing selection.
    desired = [None] * len(rows)
    result = []
    for index in reversed(range(len(rows))):
        obj, track, strip, parent, source = rows[index]
        selected = source in hits if source is not None else desired[index]
        if selected is None:
            continue
        if parent is not None:
            desired[parent] = selected or desired[parent] is True
        if selected or strip.select:
            result.append((obj, track, strip, selected))
    return tuple(reversed(result))
