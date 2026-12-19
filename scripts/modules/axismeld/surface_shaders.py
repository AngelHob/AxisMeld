# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed surface nodes for newly allocated, not yet assigned materials."""

# Numeric values are RNA identities, independent of translation and display order.
_PRESETS = (
    (0, 'DIFFUSE', 'Diffuse BSDF', '漫射 BSDF', 'ShaderNodeBsdfDiffuse'),
    # ShaderNodeBsdfGlossy is the menu alias for this registered node type.
    (1, 'GLOSSY', 'Glossy BSDF', '光泽 BSDF', 'ShaderNodeBsdfAnisotropic'),
    (2, 'GLASS', 'Glass BSDF', '玻璃 BSDF', 'ShaderNodeBsdfGlass'),
    (3, 'EMISSION', 'Emission', '自发光', 'ShaderNodeEmission'),
    (4, 'METALLIC', 'Metallic BSDF', '金属 BSDF', 'ShaderNodeBsdfMetallic'),
    (5, 'TRANSLUCENT', 'Translucent BSDF', '半透 BSDF', 'ShaderNodeBsdfTranslucent'),
    (6, 'TRANSPARENT', 'Transparent BSDF', '透明 BSDF', 'ShaderNodeBsdfTransparent'),
)
_EN = tuple((key, en, '', number) for number, key, en, _, _ in _PRESETS)
_ZH = tuple((key, zh, '', number) for number, key, _, zh, _ in _PRESETS)
_NODES = {key: node for _, key, _, _, node in _PRESETS}
# Keep the original shader enum and its numeric identities intact for the RMB preset dialog.
_ASSIGN_EN = (('PRINCIPLED', 'Principled BSDF', '', 100), *_EN)
_ASSIGN_ZH = (('PRINCIPLED', '原理化 BSDF', '', 100), *_ZH)


def supported(engine):
    return engine in ('BLENDER_EEVEE', 'CYCLES')


def items(self, context):
    """EnumProperty callback. Both sets of strings must outlive every popup."""
    if context is not None:
        view = context.preferences.view
        if view.use_translate_interface and view.language.startswith('zh'):
            return _ZH
    return _EN


def assign_items(self, context):
    return _ASSIGN_ZH if items(self, context) is _ZH else _ASSIGN_EN


def _replace(mat, node_type, socket_id):
    if (not mat or mat.users or not mat.is_editable or mat.library or mat.override_library or
            mat.is_evaluated or mat.asset_data or mat.animation_data):
        raise ValueError
    tree = mat.node_tree
    if (not tree or tree.bl_idname != 'ShaderNodeTree' or tree.animation_data or
            len(tree.nodes) != 2 or len(tree.links) != 1):
        raise ValueError
    link = tree.links[0]
    old, output = link.from_node, link.to_node
    if (old.bl_idname != 'ShaderNodeBsdfPrincipled' or link.from_socket.identifier != 'BSDF' or
            output.bl_idname != 'ShaderNodeOutputMaterial' or link.to_socket.identifier != 'Surface'):
        raise ValueError

    surface = link.to_socket
    shader = tree.nodes.new(node_type)
    shader.location = old.location
    source = next(socket for socket in shader.outputs if socket.identifier == socket_id)
    # The native single-input link limit replaces only the default Surface connection.
    connected = tree.links.new(source, surface, verify_limits=True)
    if not connected or connected.from_node != shader or connected.to_node != output:
        raise ValueError
    tree.nodes.remove(old)
    tree.nodes.active = shader


def configure(mat, engine, key):
    """Call immediately after materials.new. On failure the owner discards this new ID."""
    if not supported(engine) or not isinstance(key, str) or key not in _NODES:
        raise ValueError('Unsupported render engine or shader / 不支持的渲染引擎或着色器')
    try:
        _replace(mat, _NODES[key], 'Emission' if key == 'EMISSION' else 'BSDF')
    except (AttributeError, IndexError, ReferenceError, RuntimeError, StopIteration, TypeError, ValueError) as exc:
        raise ValueError('Could not configure the new surface material / 无法设置新建材质的表面着色器') from exc
