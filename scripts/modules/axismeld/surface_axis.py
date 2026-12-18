# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-view W and R handles for surface controls. Never change scene orientation slots."""

NORMAL = 'orientation.move.surface_normal'
UPDATE = 'orientation.move.update_triad'
SCALE = 'orientation.scale.surface_normal'
COMMANDS = (NORMAL, UPDATE, SCALE)


def _view(context):
    view = getattr(context, 'space_data', None)
    if (getattr(view, 'type', None) == 'VIEW_3D' and context.mode == 'EDIT_SURFACE' and
            getattr(getattr(context, 'region', None), 'type', None) == 'WINDOW' and
            hasattr(view, 'axismeld_surface_normal_supported')):
        return view
    return None


def state(context, command):
    view = _view(context)
    if command == SCALE:
        return 'radio', bool(getattr(view, 'axismeld_surface_scale', False))
    if command == NORMAL:
        return 'radio', bool(view and view.axismeld_surface_normal)
    if command == UPDATE:
        return 'checkbox', bool(view and view.axismeld_update_triad)
    return None


def available(context, command):
    view = _view(context)
    if not view or command not in COMMANDS:
        return False, ('Use Scale in Surface Edit Mode' if command == SCALE else
                       'Use Move in Surface Edit Mode')
    if command == SCALE:
        if (getattr(view, 'axismeld_surface_scale', False) or
                getattr(view, 'axismeld_surface_scale_supported', lambda: False)()):
            return True, ''
        return False, ('Use Scale with an active CV on a single open NURBS patch. '
                       'Select multiple CVs or use the 3D Cursor pivot. '
                       'Disable proportional editing, modifiers and scale locks.')
    if view.axismeld_surface_normal and command == NORMAL:
        return True, ''
    if command == UPDATE and not view.axismeld_surface_normal:
        return False, 'Enable Surface U/V/Normal first'
    if not view.axismeld_surface_normal_supported():
        return False, ('Use Move with one visible control on a single open NURBS patch. '
                       'Disable proportional editing, modifiers and location locks.')
    return True, ''


def clear(context, slot=1):
    view = getattr(context, 'space_data', None)
    prop = 'axismeld_surface_scale' if slot == 3 else 'axismeld_surface_normal'
    if getattr(view, prop, False):
        setattr(view, prop, False)
        context.area.tag_redraw()


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    view = _view(context)
    if command == SCALE:
        view.axismeld_surface_scale = not view.axismeld_surface_scale
    elif command == NORMAL:
        view.axismeld_surface_normal = not view.axismeld_surface_normal
    else:
        view.axismeld_update_triad = not view.axismeld_update_triad
    context.area.tag_redraw()
    return {'FINISHED'}


execute = run
