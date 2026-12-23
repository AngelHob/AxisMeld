# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve only fixed workflow rows in the caller's original 3D View window."""

from . import menubar_native as native
from .workflows import animation, rendering


_UNAVAILABLE = 'Native operation is unavailable'
_OPTIONS = 'Maya option parameters are not adapted; this does not execute the main action'
_PLAYBACK = {'animation.play', 'animation.reverse', 'animation.stop'}
_RENDER_OPS = {'render.view_render', 'render.play_animation', 'render.mixdown'}


def _operator(identifier, *, invoke=True, **props):
    # Identifiers and all properties originate in this module or the fixed menubar tables.
    import bpy
    namespace, name = identifier.split('.')
    op = getattr(getattr(bpy.ops, namespace), name)
    if not op.poll():
        return None, _UNAVAILABLE
    execution = 'INVOKE_REGION_WIN' if invoke else 'EXEC_REGION_WIN'
    return lambda: op(execution, True, **props), ''


def _menu(context, host):
    import bpy
    cls = getattr(bpy.types, host, None)
    if not cls or (getattr(cls, 'poll', None) and not cls.poll(context)):
        return None, _UNAVAILABLE
    return _operator('wm.call_menu', name=host)


def _native(context, key):
    if key in native._ANIMATION:
        if key in _PLAYBACK and not native.playback_enabled(context, key):
            return None, _UNAVAILABLE
        operator, params = native._ANIMATION[key]
        return _operator(operator, **params)
    if key in native._RENDERS:
        sequence = key in {'render.sequence_image', 'render.sequence_animation'}
        if sequence and not native.sequence_available(context):
            return None, _UNAVAILABLE
        return _operator('render.render', use_viewport=True, write_still=False,
                         animation=key in {'render.animation', 'render.sequence_animation'},
                         use_sequencer_scene=sequence)
    if key in _RENDER_OPS:
        return _operator(native._OPERATORS[key])
    if key == 'render.lock_interface' and context.scene.is_editable:
        if not context.scene.render.is_property_readonly('use_lock_interface'):
            return _operator('wm.context_toggle', invoke=False, module='',
                             data_path='scene.render.use_lock_interface')
    return None, _UNAVAILABLE


def _skin(context, node, options):
    from .skin_weight_ops import context_error
    operation = node['skin_operation']
    if options:
        option = node.get('options') or {}
        if option.get('kind') != 'skin_weight_options' or option.get('skin_operation') != operation:
            return None, _OPTIONS
    reason = context_error(context)
    if reason:
        return None, reason
    if operation == 'NORMALIZE':
        return _operator('object.axismeld_skin_normalize_weights', invoke=options, show_options=options,
                         lock_active=False)
    if operation == 'PRUNE':
        return _operator('object.axismeld_skin_prune_weights', invoke=options, show_options=options,
                         threshold=.01, keep_strongest=True, normalize_after=True)
    return None, _UNAVAILABLE


def _group(context, node):
    from bl_ui import space_axismeld_native_modeling as modeling
    from .translations import iface, tip
    key = node['group_key']
    metadata = modeling.GROUPS[key]
    if metadata['root_id'] == 'modeling.uv':
        return None, _UNAVAILABLE
    errors = modeling._group_context_errors(context, metadata)
    if errors:
        return None, ' '.join(tip(error, 'Operator') for error in errors)
    selected = modeling._selected_items(key, node['include'])
    if not selected:
        return None, _UNAVAILABLE
    # A one-to-one native submenu keeps its registered append/prepend callbacks.
    host = metadata['source_menu']
    if host in modeling._HOSTED_SUBMENUS and getattr(context, 'edit_object', None):
        hosts = modeling._hosted_nodes(context, host, metadata['root_id'])
        if len(hosts) == 1 and hosts[0] == node:
            return _menu(context, host)

    def popup():
        def draw(menu, ctx):
            menu.layout.operator_context = 'INVOKE_REGION_WIN'
            # A hotbox leaf is one reviewed group, not the entire inline host.
            modeling._draw_group_content(menu.layout, ctx, key, selected)

        context.window_manager.popup_menu(draw, title=iface(metadata['label']), icon=metadata['icon'])
        return {'FINISHED'}

    return popup, ''


def _resolve(context, node, options):
    if not isinstance(node, dict) or type(options) is not bool:
        return None, _UNAVAILABLE
    if (getattr(getattr(context, 'area', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', None) != 'WINDOW'):
        return None, 'Use the source 3D View'
    from bl_ui import space_axismeld_menubar as bar
    kind = node.get('kind')
    if options and kind != 'skin_weight':
        return None, _OPTIONS
    if kind == 'engine_selector' and node == rendering.ENGINE_SELECTOR_ROW:
        return _menu(context, bar._MENU_NAMES[rendering.ENGINE_SELECTOR])
    if kind == 'animation_native':
        for modes, host, label, icon in animation.NATIVE_MENUS.values():
            if context.mode in modes and node == dict(kind=kind, host=host, label=label, icon=icon):
                return _menu(context, host)
        return None, _UNAVAILABLE
    if kind == 'native' and 'id' not in node:
        # The engine projection includes other native rows as well. _native rejects them.
        for rows in rendering.ENGINE_MENUS.values():
            for spec in rows:
                if spec == node:
                    return _native(context, spec['native_key'])
        return None, _UNAVAILABLE

    identifier = node.get('id')
    original = bar._NODES.get(identifier) if isinstance(identifier, str) else None
    if original is None or original != node:
        return None, _UNAVAILABLE
    if kind == 'native' and identifier.startswith(('maya.menubar.animation.', 'maya.menubar.rendering.',
                                                   'menubar.native.')):
        return _native(context, original['native_key'])
    if kind == 'skin_weight':
        return _skin(context, original, options)
    if kind == 'rigging_native':
        from bl_ui import space_axismeld_native_rigging as rigging
        from .translations import tip
        key = original['native_key']
        host, errors = rigging.resolve_entry(context, key)
        if errors:
            return None, ' '.join(tip(error, 'Operator') for error in errors)
        if host:
            return _menu(context, host)
        if key == 'skin.weight_paint':
            return _operator('paint.weight_paint_toggle')
    if kind == 'native_group':
        return _group(context, original)
    return None, _UNAVAILABLE


def available(context, node, *, options=False):
    try:
        action, reason = _resolve(context, node, options)
    except (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False, _UNAVAILABLE
    return action is not None, reason


def run(context, node, *, options=False):
    try:
        action, _reason = _resolve(context, node, options)
    except (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError):
        return {'CANCELLED'}
    return action() if action is not None else {'CANCELLED'}
