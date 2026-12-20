# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A bounded view of the active material's surface in the AxisMeld attribute sidebar."""

_TARGETS = {'BLENDER_EEVEE': 'EEVEE', 'CYCLES': 'CYCLES'}
_SHADERS = {
    'ShaderNodeBsdfPrincipled': (
        ('Principled BSDF', '原理化 BSDF'),
        ('Base Color', 'Metallic', 'Roughness', 'IOR', 'Alpha', 'Transmission Weight',
         'Coat Weight', 'Emission Color', 'Emission Strength', 'Normal')),
    'ShaderNodeEmission': (('Emission', '自发光'), ('Color', 'Strength')),
    'ShaderNodeBsdfDiffuse': (('Diffuse BSDF', '漫反射 BSDF'), ('Color', 'Roughness', 'Normal')),
    'ShaderNodeBsdfGlass': (('Glass BSDF', '玻璃 BSDF'), ('Color', 'Roughness', 'IOR', 'Normal')),
}
_LABELS = {
    'Base Color': ('Base Color', '基础色'),
    'Metallic': ('Metallic', '金属度'),
    'Roughness': ('Roughness', '粗糙度'),
    'IOR': ('IOR', '折射率'),
    'Alpha': ('Alpha', 'Alpha'),
    'Transmission Weight': ('Transmission', '透射权重'),
    'Coat Weight': ('Coat', '涂层权重'),
    'Emission Color': ('Emission', '自发光颜色'),
    'Emission Strength': ('Strength', '自发光强度'),
    'Color': ('Color', '颜色'),
    'Strength': ('Strength', '强度'),
    'Normal': ('Normal', '法线'),
}


def _output(tree, target):
    # Match ntreeShaderOutputNode without its node_tree_set_output side effects.
    best = None
    rank = None
    for node in tree.nodes:
        if node.bl_idname != 'ShaderNodeOutputMaterial' or node.target not in {target, 'ALL'}:
            continue
        score = (node.target == target, node.is_active_output)
        if rank is None or score > rank:
            best, rank = node, score
    return best


def _incoming(tree):
    # NodeSocket.links walks the whole tree for each socket. Keep one temporary index.
    incoming = {}
    for link in tree.links:
        dest = link.to_socket
        if dest in incoming or not link.is_valid or link.is_muted:
            incoming[dest] = None
            continue
        src = link.from_socket
        incoming[dest] = (src if src and src.enabled and not src.is_unavailable and
                          not link.from_node.mute else None)
    return incoming


def _surface(output, incoming):
    socket = next((s for s in output.inputs if s.identifier == 'Surface'), None)
    seen = set()
    while socket and socket.enabled and not socket.is_unavailable:
        src = incoming.get(socket)
        if not src or src.type != 'SHADER' or src.node in seen:
            break
        node = src.node
        if node.bl_idname != 'NodeReroute':
            return node
        if len(node.inputs) != 1:
            break
        seen.add(node)
        socket = node.inputs[0]
    return None


def draw(layout, context, material, *, pinned=False):
    from .space_axismeld_layout import _t

    obj = context.active_object
    if not material or (not pinned and (not obj or obj.active_material != material)):
        return

    def tr(en, zh):
        return _t(context, en, zh)

    column = layout.column(align=True)
    column.use_property_split = False
    column.use_property_decorate = False

    def note(text, icon='INFO'):
        column.label(text=text, translate=False, icon=icon)

    target = _TARGETS.get(context.scene.render.engine)
    if not target:
        note(tr('Surface requires EEVEE or Cycles', '表面参数需要 EEVEE 或 Cycles'))
        return
    tree = material.node_tree
    output = _output(tree, target) if tree else None
    if not output or output.mute:
        note(tr('No active material output', '没有可用的材质输出'))
        return
    incoming = _incoming(tree)
    node = _surface(output, incoming)
    if not node:
        note(tr('No active surface connection', '没有有效的表面连接'))
        return
    spec = _SHADERS.get(node.bl_idname)
    if not spec:
        note(tr('Surface · ', '表面 · ') + node.name, 'NODE')
        note(tr('Use the Shader Editor', '请在着色器编辑器中查看'))
        return

    title, fields = spec
    note(tr('Surface · ', '表面 · ') + tr(*title), 'NODE_MATERIAL')
    users = material.users - int(material.use_fake_user)
    if users > 1:
        note(tr('Shared material · {} users', '共享材质 · {} 个用户').format(users))
    if (not pinned and getattr(obj.data, 'users', 0) > 1 and obj.active_material_index < len(obj.material_slots)
            and obj.material_slots[obj.active_material_index].link == 'DATA'):
        note(tr('Shared object data slot', '此材质槽随物体数据共享'))

    writable = all(item.is_editable and not item.library and not item.override_library and
                   not item.is_evaluated for item in (material, tree))
    if not writable:
        note(tr('Read-only surface', '表面参数只读'), 'LOCKED')

    compact = context.region.width / context.preferences.system.ui_scale < 240
    inputs = {s.identifier: s for s in node.inputs if s.enabled and not s.is_unavailable}
    for identifier in fields:
        socket = inputs.get(identifier)
        if not socket:
            continue
        label = tr(*_LABELS[identifier])
        if socket in incoming or socket.is_linked:
            source = incoming.get(socket)
            name = source.node.name if source else tr('Inactive link', '无效或静音连接')
            if compact:
                column.label(text=label, translate=False)
                note(name, 'LINKED')
            else:
                note(f'{label} ← {name}', 'LINKED')
            continue
        if socket.type not in {'RGBA', 'VALUE'} or socket.hide_value:
            continue
        row = column.row(align=True)
        row.enabled = writable and not socket.is_property_readonly('default_value')
        if not row.enabled and writable:
            row.label(text='', icon='LOCKED')
        if compact and socket.type == 'VALUE':
            row.prop(socket, 'default_value', text=label, translate=False)
        else:
            split = row.split(factor=0.47, align=True)
            split.label(text=label, translate=False)
            split.prop(socket, 'default_value', text='')
