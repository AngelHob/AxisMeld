# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-viewport display guides; never write mesh flags or selection from a draw callback."""
from dataclasses import dataclass, field

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty

from . import polygon_culling as culling
from . import polygon_attributes as attributes
from .polygon_display_keys import ATTRIBUTE_SAMPLES, EDGE_STYLE_ALIAS
from .polygon_display_keys import CULLING_ACTIONS, CULLING_FLAGS, LIMIT, POLYGON_ACTIONS, POLYGON_COMMANDS, RESET
from . import polygon_display_geometry as geometry


@dataclass
class _View:
    defaults: frozenset = frozenset()
    exceptions: dict = field(default_factory=dict)
    cache: dict = field(default_factory=dict)
    culling_cache: dict = field(default_factory=dict)
    tangent_cache: tuple | None = None
    limit: bool = True
    preset: tuple = ()
    revision: int = 0
    attribute_owner: tuple | None = None
    sample_settings: attributes.SampleSettings = attributes.DEFAULT

    @property
    def active(self):
        return bool(self.defaults or self.exceptions)

    def flags(self, uid):
        return self.exceptions.get(uid, self.defaults)

    def change(self, flag, objects, value=None):
        self.revision += 1
        self.culling_cache.clear()
        if not flag or (flag == 'tangents' and value is False):
            self.tangent_cache = None
        if value is None:
            value = not _checked(self, flag, objects)

        def adjust(flags):
            if not flag:
                return frozenset()
            if value and flag in {'keep_wire', 'keep_hard_edges'}:
                flags = flags.difference(('keep_wire', 'keep_hard_edges'))
            return flags.union((flag,)) if value else flags.difference((flag,))
        if objects:
            for uid in objects:
                self.exceptions[uid] = adjust(self.flags(uid))
                self.cache.pop(uid, None)
        else:
            self.defaults = adjust(self.defaults)
            self.exceptions = {uid: adjust(flags) for uid, flags in self.exceptions.items()}
            self.cache.clear()
        self.exceptions = {k: v for k, v in self.exceptions.items() if v != self.defaults}


_views = {}
_undo_layers = {}
_handle = None
_dash_shader = None
_colors = {
    'hole_faces': (1.0, 0.12, 0.44, 0.58),
    'tangents': (1.0, 0.12, 0.08, 1.0),
    'bitangents': (0.14, 1.0, 0.18, 1.0),
    'border_edges': (0.10, 0.87, 0.99, 1.0),
    'hard_edges': (1.0, 0.53, 0.08, 1.0),
    'soft_edges': (0.21, 0.35, 0.47, 0.80),
    'face_triangles': (0.70, 0.73, 0.79, 0.65),
    'face_centers': (0.41, 0.80, 1.0, 1.0),
    'vertex_dots': (0.20, 0.96, 0.75, 1.0),
    'face_normals': (0.12, 0.76, 1.0, 1.0),
    'vertex_normals': (0.36, 1.0, 0.23, 1.0),
}


def _key(context):
    return (context.screen.session_uid, context.space_data.as_pointer(),
            context.scene.session_uid, context.view_layer.as_pointer())


def limited(context):
    view = _views.get(_key(context))
    return view is None or view.limit


def _targets(context, scope='AUTO', cache=None):
    if cache is not None:
        key = ('polygon_display_targets', scope)
        if key not in cache:
            cache[key] = _targets(context, scope)
        return cache[key]
    if context.mode == 'EDIT_MESH':
        return tuple(o.session_uid for o in context.objects_in_mode if o.type == 'MESH') or None
    if scope == 'ALL' or (scope == 'AUTO' and not limited(context)):
        return ()
    return tuple(sorted(o.session_uid for o in context.selected_objects if o.type == 'MESH')) or None


def _checked(view, flag, targets):
    if not view or not flag or targets is None:
        return False
    if not targets:
        return flag in view.defaults and all(flag in flags for flags in view.exceptions.values())
    return all(flag in view.flags(uid) for uid in targets)


def _guide_flag(command):
    return 'soft_hard_edges' if command == EDGE_STYLE_ALIAS else command[8:]


def applies(context, command):
    if command == ATTRIBUTE_SAMPLES:
        return context.mode == 'OBJECT'
    if command in CULLING_ACTIONS:
        return context.mode == 'OBJECT'
    if command in {'display.tangents', 'display.hole_faces'}:
        return context.mode == 'EDIT_MESH'
    return (command in POLYGON_COMMANDS and
            (context.mode == 'OBJECT' or (context.mode == 'EDIT_MESH' and
             (command == EDGE_STYLE_ALIAS or command in POLYGON_ACTIONS))))


def in_maya(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    return (getattr(context.space_data, 'type', None) == 'VIEW_3D' and context.screen and
            context.view_layer and context.scene and is_maya_panel(context))


def can_draw(context):
    view = context.space_data
    return bool(not view.local_view and view.overlay.show_overlays and view.show_object_viewport_mesh)


def _tangent_problem(context):
    import bmesh
    obj = context.edit_object
    if (context.mode != 'EDIT_MESH' or obj is None or tuple(context.objects_in_mode) != (obj,) or
            not hasattr(bmesh.types.BMesh, '_axm_tangents')):
        return 'Tangent guides require a single mesh in Edit Mode.'
    if not obj.data.uv_layers.active:
        return 'Tangent guides require an active UV map.'
    if any(m.show_viewport and m.show_in_editmode for m in obj.modifiers):
        return 'Tangent guides require an unmodified edit cage.'
    if not context.region_data or context.region_data.use_clip_planes or not can_draw(context):
        return 'Tangent guides require overlays outside Local View and clipping regions.'
    return ''


def _tangent_batch(context, obj):
    import bmesh
    import gpu
    import numpy as np
    from gpu_extras.batch import batch_for_shader
    bm = bmesh.from_edit_mesh(obj.data)
    samples = np.frombuffer(bm._axm_tangents(), dtype=np.float32).reshape((-1, 3, 3))
    if not len(samples):
        raise ValueError('No visible corners for tangent guides.')
    matrix = obj.matrix_world.to_3x3()
    inverse = np.asarray(matrix.inverted(), dtype=np.float32)
    scale = np.asarray(matrix, dtype=np.float32)
    length = context.space_data.overlay.normals_length
    result = []
    for index, kind in ((1, 'tangents'), (2, 'bitangents')):
        world = samples[:, index] @ scale.T
        sizes = np.linalg.norm(world, axis=1, keepdims=True)
        if not np.isfinite(sizes).all() or not (sizes > 0).all() or length <= 0:
            raise ValueError('Tangents require valid directions and a positive normal display length.')
        lines = np.empty((len(samples) * 2, 3), dtype=np.float32)
        lines[::2] = samples[:, 0]
        lines[1::2] = samples[:, 0] + (world / sizes * length) @ inverse.T
        if not np.isfinite(lines).all():
            raise ValueError('Invalid tangent transforms.')
        shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        batch = batch_for_shader(shader, 'LINES', {'pos': lines})
        result.append((kind, False, shader, batch))
    return result


def _tangent_parts(context, view, obj, *, enabling=False):
    token = (obj.session_uid, obj.data.session_uid, obj.data.uv_layers.active.name,
             context.space_data.overlay.normals_length, tuple(map(tuple, obj.matrix_world.to_3x3())))
    if view.tangent_cache is None or view.tangent_cache[0] != token or enabling:
        try:
            parts = _tangent_batch(context, obj)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError, MemoryError):
            if enabling:
                raise
            parts = []
        view.tangent_cache = token, parts
    return view.tangent_cache[1]


def _hole_layer(context):
    """Use the actual editable mask, never infer holes from a name or a missing polygon."""
    import bmesh
    from . import subdiv_hole
    obj = context.edit_object
    if (context.mode != 'EDIT_MESH' or not obj or obj.type != 'MESH' or
            tuple(context.objects_in_mode) != (obj,) or obj.data.users != 1 or
            obj.display_type == 'BOUNDS' or not can_draw(context) or
            not context.region_data or context.region_data.use_clip_planes or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    try:
        mods = obj.modifiers
        if (len(mods) != 2 or mods[0].type != 'NODES' or mods[1].type != 'SUBSURF' or
                any(mod.show_in_editmode for mod in mods)):
            return None
        binding = subdiv_hole._binding(obj)
        if not binding:
            return None
        bm = bmesh.from_edit_mesh(obj.data)
        if (len(bm.faces) <= 65536 and len(bm.edges) <= 131072 and len(bm.verts) <= 65536 and
                bm.faces.layers.bool.get(binding[0]) is not None):
            return binding[0]
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError):
        pass
    return None


def _hole_triangles(mesh, name):
    from array import array
    import bmesh
    import numpy as np
    bm = bmesh.from_edit_mesh(mesh)
    layer = bm.faces.layers.bool.get(name)
    values = array('f')
    if layer is not None:
        for tri in bm.calc_loop_triangles():
            face = tri[0].face
            if not face.hide and face[layer]:
                for loop in tri:
                    values.extend(loop.vert.co)
    return np.frombuffer(values, dtype=np.float32).reshape((-1, 3))


def allowed(context, command, scope='AUTO', *, cache=None):
    if not applies(context, command) or not in_maya(context):
        return False
    if command == ATTRIBUTE_SAMPLES:
        view = _views.get(_key(context))
        return bool((view and view.attribute_owner) or attributes.owner(context))
    targets = _targets(context, scope, cache)
    if targets is None:
        return False
    if command in CULLING_ACTIONS:
        return (_checked(_views.get(_key(context)), command[8:], targets) or
                bool(can_draw(context) and culling.enabled(context)))
    if command == 'display.hole_faces':
        return (_checked(_views.get(_key(context)), 'hole_faces', targets) or
                _hole_layer(context) is not None)
    if command == 'display.tangents':
        return _checked(_views.get(_key(context)), 'tangents', targets) or not _tangent_problem(context)
    if command == RESET:
        view = _views.get(_key(context))
        return bool(view and ((view.active and (not targets or any(view.flags(uid) for uid in targets))) or
                              (view.attribute_owner and (not targets or view.attribute_owner[0] in targets))))
    return can_draw(context)


def unavailable_reason(context, command, scope='AUTO', *, cache=None):
    if command == ATTRIBUTE_SAMPLES:
        return ('Choose a public point, edge or face float, integer or boolean on a selected unmodified '
                'solid mesh with overlays on and X-Ray, clipping and Local View off.')
    if command == 'display.hole_faces':
        return 'Edit one subdivision hole copy with overlays visible outside Local View and clipping regions.'
    if command == 'display.tangents' and in_maya(context):
        return _tangent_problem(context) or 'Tangent guides are unavailable here.'
    if in_maya(context) and _targets(context, scope, cache) is None:
        return 'Select a mesh or turn off Limit to Selected.'
    if command in CULLING_ACTIONS:
        return 'Use Solid Object Mode with overlays and back-face culling, without X-Ray, Local View or clipping.'
    if command == RESET:
        return 'No polygon guides to reset in this scope.'
    return 'Polygon guides require visible meshes and overlays outside Local View.'


def state(context, command, scope='AUTO', *, cache=None):
    if command == ATTRIBUTE_SAMPLES and in_maya(context):
        view = _views.get(_key(context))
        return 'checkbox', bool(view and view.attribute_owner)
    if command == LIMIT and context.mode == 'OBJECT' and in_maya(context):
        return 'checkbox', limited(context)
    if command != RESET and applies(context, command) and in_maya(context):
        return 'checkbox', _checked(_views.get(_key(context)), _guide_flag(command), _targets(context, scope, cache))
    return None


def _dashed_shader():
    """Interpolate the projected distance from each edge start, independent of mesh scale."""
    global _dash_shader
    if _dash_shader is not None:
        return _dash_shader
    import gpu
    interface = gpu.types.GPUStageInterfaceInfo('axismeld_soft_wire')
    interface.no_perspective('FLOAT', 'distance_px')
    info = gpu.types.GPUShaderCreateInfo()
    info.push_constant('MAT4', 'matrix')
    info.push_constant('VEC2', 'pixel_scale')
    info.push_constant('VEC4', 'color')
    info.vertex_in(0, 'VEC3', 'pos')
    info.vertex_in(1, 'VEC3', 'start_pos')
    info.vertex_out(interface)
    info.fragment_out(0, 'VEC4', 'out_color')
    info.vertex_source("""
        void main() {
            vec4 a = matrix * vec4(start_pos, 1.0);
            vec4 b = matrix * vec4(pos, 1.0);
            gl_Position = b;
            vec2 delta = a.xy / max(a.w, 1e-6) - b.xy / max(b.w, 1e-6);
            distance_px = length(delta * pixel_scale);
        }
    """)
    info.fragment_source("""
        void main() {
            out_color = color;
            if (fract(distance_px * 0.1) > 0.6) {
                out_color.a = 0.0;
            }
        }
    """)
    _dash_shader = gpu.shader.create_from_info(info)
    return _dash_shader


def _batches(mesh, flags, length, edit, matrix, hole_layer=None, *, style=False):
    import gpu
    from gpu_extras.batch import batch_for_shader
    parts = geometry.edit_guides(mesh, flags) if edit else geometry.object_guides(mesh, flags, length, matrix)
    result = []
    if edit and hole_layer:
        points = _hole_triangles(mesh, hole_layer)
        if len(points):
            shader = gpu.shader.from_builtin('UNIFORM_COLOR')
            result.append(('hole_faces', False, shader, batch_for_shader(shader, 'TRIS', {'pos': points})))
    return _guide_batches(parts, result, style=style)


def _guide_batches(parts, result, *, style=False):
    import gpu
    from gpu_extras.batch import batch_for_shader
    for kind, points, indices in parts:
        if not len(points) or (indices is not None and not len(indices)):
            continue
        if style and kind == 'soft_edges':
            # Expand only once per geometry change. No CPU screen projection while orbiting.
            endpoints = points[indices].reshape((-1, 3)) if indices is not None else points
            shader = _dashed_shader()
            batch = batch_for_shader(shader, 'LINES', {'pos': endpoints, 'start_pos': endpoints[::2].repeat(2, axis=0)})
            result.append(('wire_dashed', False, shader, batch))
            continue
        if style and kind == 'hard_edges':
            kind = 'wire_solid'
        dots = kind in {'vertex_dots', 'face_centers'}
        shader = gpu.shader.from_builtin('POINT_UNIFORM_COLOR' if dots else 'POLYLINE_UNIFORM_COLOR')
        batch = batch_for_shader(shader, 'POINTS' if dots else 'LINES', {'pos': points}, indices=indices)
        result.append((kind, dots, shader, batch))
    return result


def _draw_batch(context, obj, batches):
    import gpu
    ui_scale = context.preferences.system.ui_scale
    theme = context.preferences.themes[0].view_3d
    size = theme.vertex_size
    wire = None
    with gpu.matrix.push_pop():
        gpu.matrix.multiply_matrix(obj.matrix_world)
        for kind, dots, shader, batch in batches:
            shader.bind()
            if kind in {'wire_dashed', 'wire_solid'}:
                if wire is None:
                    wire = theme.wire
                    space = context.space_data
                    # When the outline cannot convey selection, keep the theme selection feedback.
                    if (space.shading.type == 'WIREFRAME' or obj.display_type == 'WIRE' or
                            (not space.overlay.show_outline_selected and
                             (space.overlay.show_wireframes or obj.show_wire))):
                        original = obj.original
                        if original.select_get(view_layer=context.view_layer):
                            wire = theme.object_active if original == context.active_object else theme.object_selected
                shader.uniform_float('color', (*wire[:3], 1.0))
            else:
                shader.uniform_float('color', _colors[kind])
            if kind == 'wire_dashed':
                shader.uniform_float('matrix', gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix())
                shader.uniform_float('pixel_scale', tuple(v * .5 / max(1.0, context.preferences.system.pixel_size)
                                                          for v in gpu.state.viewport_get()[2:]))
                width = gpu.state.line_width_get()
                try:
                    gpu.state.line_width_set(ui_scale * theme.edge_width)
                    batch.draw(shader)
                finally:
                    gpu.state.line_width_set(width)
            elif kind == 'hole_faces':
                batch.draw(shader)
            elif dots:
                shader.uniform_float('size', ui_scale * (max(2.0, 2.0 * size) if kind == 'vertex_dots' else 4.0))
                gpu.state.program_point_size_set(True)
                try:
                    batch.draw(shader)
                finally:
                    gpu.state.program_point_size_set(False)
            else:
                shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
                edge = theme.edge_width
                width = edge + 1 if kind in {'hard_edges', 'border_edges'} else edge if kind in {'soft_edges', 'wire_solid'} else 1.0
                shader.uniform_float('lineWidth', ui_scale * width)
                batch.draw(shader)


def _back_guides(context, view, obj, uid, flags):
    mesh = obj.data
    token = (flags, mesh.as_pointer())
    saved = view.culling_cache.get(uid)
    key = culling.viewpoint(context.region_data, obj)
    if saved is not None and token == saved[0] and key == saved[2]:
        return saved[3]
    data = saved[1] if saved is not None and token == saved[0] else culling.prepare(mesh, flags)
    result = _guide_batches(culling.parts(data, flags, key), [])
    view.culling_cache[uid] = token, data, key, result
    return result


def _draw_view(context, view):
    import gpu
    space = context.space_data
    if (space.local_view or not space.overlay.show_overlays or not space.show_object_viewport_mesh or
            not context.region_data or context.region_data.use_clip_planes or
            context.mode not in {'OBJECT', 'EDIT_MESH'}):
        return
    if context.mode != 'EDIT_MESH':
        view.tangent_cache = None
    depsgraph = context.view_layer.depsgraph
    if not depsgraph:
        return
    blend, depth, mask = gpu.state.blend_get(), gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    xray = (space.shading.show_xray_wireframe if space.shading.type == 'WIREFRAME' else
            space.shading.show_xray if space.shading.type == 'SOLID' else False)
    used = set()
    objects = context.visible_objects
    retained = set()
    if culling.enabled(context) and (view.defaults & CULLING_FLAGS or
                                     any(f & CULLING_FLAGS for f in view.exceptions.values())):
        try:
            retained = culling.scope(objects, depsgraph, lambda uid: view.flags(uid) & CULLING_FLAGS)
        except (ValueError, ReferenceError, RuntimeError):
            pass
    for uid in view.culling_cache.keys() - retained:
        del view.culling_cache[uid]
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE' if xray else 'LESS_EQUAL')
        # Lift coplanar edges slightly in clip space, independent of scene units.
        with gpu.matrix.push_pop_projection():
            projection = gpu.matrix.get_projection_matrix()
            for i in range(4):
                projection[2][i] -= 0.00001 * projection[3][i]
            gpu.matrix.load_projection_matrix(projection)
            for original in objects:
                if original.type != 'MESH' or original.display_type == 'BOUNDS':
                    continue
                uid = original.session_uid
                flags = view.flags(uid)
                if not flags:
                    continue
                if flags & CULLING_FLAGS:
                    if uid in retained:
                        evaluated = original.evaluated_get(depsgraph)
                        try:
                            guides = _back_guides(context, view, evaluated, uid, flags)
                        except (ValueError, ReferenceError, RuntimeError, OverflowError, MemoryError):
                            view.culling_cache.pop(uid, None)
                        else:
                            _draw_batch(context, evaluated, guides)
                    flags = flags.difference(CULLING_FLAGS)
                    if not flags:
                        continue
                edit = original.data.is_editmode
                style = 'soft_hard_edges' in flags and hasattr(space, 'axismeld_edge_style')
                if style and edit:
                    # Native edit wires own selection, hidden geometry, occlusion and dash spacing.
                    flags = flags.difference(('soft_hard_edges', 'hard_edges'))
                    if not flags:
                        continue
                hole_layer = None
                if 'hole_faces' in flags:
                    if edit and original == context.edit_object:
                        hole_layer = _hole_layer(context)
                    if not hole_layer:
                        flags = flags.difference(('hole_faces',))
                        if not flags:
                            continue
                if 'tangents' in flags:
                    if edit and original == context.edit_object and not _tangent_problem(context):
                        _draw_batch(context, original, _tangent_parts(context, view, original))
                    flags = flags.difference(('tangents',))
                    if not flags:
                        continue
                if edit:
                    # Normals and dots in Edit Mode still belong to Blender's overlay engine.
                    flags = flags.intersection({'border_edges', 'hard_edges', 'soft_hard_edges', 'face_triangles', 'hole_faces'})
                    if not flags or any(m.show_viewport and m.show_in_editmode and m.show_on_cage
                                        for m in original.modifiers):
                        continue
                obj = original.evaluated_get(depsgraph)
                mesh = original.data if edit else obj.data
                if mesh is None:
                    continue
                normals = flags.intersection({'face_normals', 'vertex_normals'})
                length = space.overlay.normals_length if normals else 0.0
                matrix = obj.matrix_world.to_3x3() if normals else None
                shape = tuple(map(tuple, matrix)) if normals else None
                token = (flags, edit, original.data.session_uid, mesh.as_pointer(), length, shape, hole_layer)
                current = view.cache.get(uid)
                if current is None or current[0] != token:
                    try:
                        parts = _batches(mesh, flags, length, edit, matrix, hole_layer, style=style)
                    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError):
                        # An unavailable evaluated mesh must not prevent drawing the remaining objects.
                        parts = []
                    view.cache[uid] = token, parts
                used.add(uid)
                _draw_batch(context, obj, view.cache[uid][1])
    finally:
        gpu.state.depth_mask_set(mask)
        gpu.state.depth_test_set(depth)
        gpu.state.blend_set(blend)
    for uid in view.cache.keys() - used:
        del view.cache[uid]


def _draw():
    if not _views:
        return
    context = bpy.context
    if in_maya(context):
        view = _views.get(_key(context))
        if view and view.active:
            _draw_view(context, view)


@persistent
def _changed(scene, depsgraph):
    if not _views:
        return
    changed = set()
    for item in depsgraph.updates:
        if item.is_updated_geometry:
            data = item.id.original
            if isinstance(data, (bpy.types.Object, bpy.types.Mesh)):
                changed.add(data.session_uid)
    if changed:
        for key, view in _views.items():
            if view.tangent_cache and not changed.isdisjoint(view.tangent_cache[0][:2]):
                view.tangent_cache = None
            if key[2] == scene.session_uid:
                view.culling_cache.clear()
                for uid, (token, _) in tuple(view.cache.items()):
                    if uid in changed or token[2] in changed:
                        del view.cache[uid]


def _listen():
    global _handle
    attributes.listen(any(view.attribute_owner for view in _views.values()))
    active = any(view.active for view in _views.values())
    if active and _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')
        bpy.app.handlers.depsgraph_update_post.append(_changed)
    elif not active and _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
        if _changed in bpy.app.handlers.depsgraph_update_post:
            bpy.app.handlers.depsgraph_update_post.remove(_changed)


def _edge_settings(view):
    """Represent a global toggle plus object exceptions without enumerating the scene."""
    default = 'soft_hard_edges' in view.defaults
    return (int(default), *(uid for uid, flags in view.exceptions.items()
                            if ('soft_hard_edges' in flags) != default))


def _sync_edge_styles(*, clear):
    if not _views:
        return
    spaces = {(screen.session_uid, space.as_pointer()): space
              for screen in bpy.data.screens for area in screen.areas for space in area.spaces
              if space.type == 'VIEW_3D' and hasattr(space, 'axismeld_edge_style')}
    if clear:
        for key in {key[:2] for key in _views}:
            if key in spaces:
                spaces[key].axismeld_edge_style(None, None, (0,))
        return
    layers = {(scene.session_uid, layer.as_pointer()): (scene, layer)
              for scene in bpy.data.scenes for layer in scene.view_layers}
    for key, view in _views.items():
        if key[:2] in spaces and key[2:] in layers:
            spaces[key[:2]].axismeld_edge_style(*layers[key[2:]], _edge_settings(view))


@persistent
def _reset(_unused):
    global _dash_shader
    _dash_shader = None
    _sync_edge_styles(clear=True)
    _undo_layers.clear()
    _views.clear()
    _listen()


@persistent
def _forget_geometry(_unused):
    # A memfile undo can recreate a Scene's ViewLayer at a different address.
    # Keep only scalar identities across undo, never an RNA reference.
    _undo_layers.clear()
    if not _views:
        return
    _sync_edge_styles(clear=True)
    tracked = {key[2:] for key in _views}
    scenes = {uid for uid, _ in tracked}
    for scene in bpy.data.scenes:
        if scene.session_uid in scenes:
            for layer in scene.view_layers:
                layer_key = scene.session_uid, layer.as_pointer()
                if layer_key in tracked:
                    _undo_layers[layer_key] = layer.name
    for view in _views.values():
        if view.sample_settings.mode == 'MANUAL':
            settings = view.sample_settings
            view.sample_settings = attributes.SampleSettings(settings.limit, settings.size)
        view.revision += 1
        view.cache.clear()
        view.culling_cache.clear()
        view.tangent_cache = None


@persistent
def _restore_layers(_unused):
    if not _undo_layers:
        return
    scenes = {uid for uid, _ in _undo_layers}
    layers = {(s.session_uid, v.name): v.as_pointer() for s in bpy.data.scenes
              if s.session_uid in scenes for v in s.view_layers}
    # Remove the old keys together. Pointers can be exchanged by the allocator.
    saved = [(key, _views.pop(key)) for key in tuple(_views) if key[2:] in _undo_layers]
    for key, view in saved:
        pointer = layers.get((key[2], _undo_layers[key[2:]]))
        if pointer:
            _views.setdefault((*key[:3], pointer), view)
    _undo_layers.clear()
    _sync_edge_styles(clear=False)
    _listen()


def _hooks():
    return ((bpy.app.handlers.load_pre, _reset),
            (bpy.app.handlers.undo_pre, _forget_geometry),
            (bpy.app.handlers.redo_pre, _forget_geometry),
            (bpy.app.handlers.undo_post, _restore_layers),
            (bpy.app.handlers.redo_post, _restore_layers))


def commit(context, view):
    key = _key(context)
    if hasattr(context.space_data, 'axismeld_edge_style'):
        context.space_data.axismeld_edge_style(context.scene, context.view_layer, _edge_settings(view))
    if (view.active or view.attribute_owner or not view.limit or view.preset or
            view.sample_settings != attributes.DEFAULT):
        _views[key] = view
    else:
        _views.pop(key, None)
    _listen()
    context.area.tag_redraw()


def toggle_object_edges(context, obj):
    """Scoped display change for a captured target. Never commit hover selection."""
    view = _views.get(_key(context)) or _View()
    view.change('soft_hard_edges', (obj.session_uid,))
    commit(context, view)


class VIEW3D_OT_axismeld_polygon_guides(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_polygon_guides'
    bl_label = 'Polygon Display'
    bl_options = {'INTERNAL'}
    command: EnumProperty(items=[(key, key[8:].replace('_', ' ').title(), '') for key in sorted(POLYGON_COMMANDS)],
                          options={'HIDDEN', 'SKIP_SAVE'})

    scope: EnumProperty(items=(('AUTO', 'Menu', ''), ('SELECTED', 'Selected', ''), ('ALL', 'All', '')),
                        default='AUTO', options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for hooks, fn in _hooks():
            if fn not in hooks:
                hooks.append(fn)

    @classmethod
    def unregister(cls):
        _reset(None)
        for hooks, fn in _hooks():
            if fn in hooks:
                hooks.remove(fn)

    def execute(self, context):
        if not allowed(context, self.command, self.scope):
            return {'CANCELLED'}
        view = _views.get(_key(context)) or _View()
        targets = _targets(context, self.scope)
        if self.command == ATTRIBUTE_SAMPLES:
            view.attribute_owner = None if view.attribute_owner else attributes.owner(context)
            view.revision += 1
        elif self.command in CULLING_ACTIONS:
            flag = self.command[8:]
            enable = not _checked(view, flag, targets)
            if enable:
                selected = set(targets)
                try:
                    visible = culling.scope(
                        context.visible_objects, context.view_layer.depsgraph,
                        lambda uid: not selected or uid in selected or view.flags(uid) & CULLING_FLAGS)
                except (ValueError, ReferenceError, RuntimeError) as error:
                    self.report({'WARNING'}, str(error))
                    return {'CANCELLED'}
                if not visible or (selected and not visible.intersection(selected)):
                    self.report({'WARNING'}, 'Use a visible solid mesh with faces and In Front turned off.')
                    return {'CANCELLED'}
            view.change(flag, targets, enable)
        elif self.command == 'display.hole_faces':
            enable = not _checked(view, 'hole_faces', targets)
            if enable:
                import bmesh
                name = _hole_layer(context)
                bm = bmesh.from_edit_mesh(context.edit_object.data)
                layer = bm.faces.layers.bool.get(name) if name else None
                if layer is None or not any(not face.hide and face[layer] for face in bm.faces):
                    self.report({'WARNING'}, 'No visible marked hole faces on this edit cage')
                    return {'CANCELLED'}
            view.change('hole_faces', targets, enable)
        elif self.command == 'display.tangents':
            enable = not _checked(view, 'tangents', targets)
            if enable:
                try:
                    _tangent_parts(context, view, context.edit_object, enabling=True)
                except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError,
                        OverflowError, MemoryError) as error:
                    self.report({'WARNING'}, str(error) or 'Unable to build tangent guides.')
                    return {'CANCELLED'}
            view.change('tangents', targets, enable)
        else:
            if self.command == RESET and view.attribute_owner and (
                    not targets or view.attribute_owner[0] in targets):
                view.attribute_owner = None
            view.change(None if self.command == RESET else _guide_flag(self.command), targets)
        commit(context, view)
        return {'FINISHED'}
