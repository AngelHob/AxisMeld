# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review selected native simulation viewport switches, with cache protection."""

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, EnumProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup as layer, menubar_runtime
from .cleanup_selection import _text


FLUIDS = 'modify.fluids'
CLOTH = 'modify.ncloths'
PARTICLES = 'modify.particles'
COLLISION = 'modify.nrigids'
SPH = 'modify.nparticles'
SOLVERS = 'modify.nucleuses'
_TYPES = {FLUIDS: 'FLUID', CLOTH: 'CLOTH', PARTICLES: 'PARTICLE_SYSTEM',
          COLLISION: 'COLLISION', SPH: 'PARTICLE_SYSTEM'}
COMMANDS = frozenset((*_TYPES, SOLVERS))
_NAMES = {FLUIDS: ('Fluid', '流体'), CLOTH: ('Cloth', '布料'), PARTICLES: ('Legacy Particles', '传统粒子'),
          COLLISION: ('Physics Colliders', '物理碰撞体'), SPH: ('SPH Emitters', 'SPH 发射器'),
          SOLVERS: ('Visible Cloth and SPH', '可见布料与 SPH')}
_LIMIT = 32
_PAGE = 5
_ERRORS = layer._ERRORS + (LookupError, ArithmeticError)
_MISSING = ('Cache state unavailable', '缓存状态不可用')
_BAKED = ('Baked or baking', '已烘焙或正在烘焙')
_DISK = ('Disk or external cache', '磁盘或外部缓存')
_START = ('Return to the simulation start frame or earlier', '请回到模拟起始帧或更早')
_UNSAFE = ('Other simulation or instance dependencies', '其它模拟或实例依赖')
_PARTICLE = ('Edited, shared or unsupported particles', '已编辑、共享或不支持的粒子系统')
_OWNER = ('Shared, linked, protected or animated owner', '共享、链接、受保护或带动画的物体')
_PICK = 'Select visible meshes with matching simulation modifiers'
_EMPTY = 'No visible selectable cloth or SPH emitter mesh in this viewport'
_MANY = 'More than 32 visible solvers. Use the selected modifier commands instead'


def sph_emitter(mod):
    ps = mod.particle_system if mod.type == 'PARTICLE_SYSTEM' else None
    settings = ps.settings if ps else None
    return bool(settings and settings.type == 'EMITTER' and settings.physics_type == 'FLUID' and
                settings.fluid)


def _flag(mod):
    # Collision is always evaluated in the modifier stack. Its physics setting is separate.
    return mod.settings.use if mod.type == 'COLLISION' else mod.show_viewport


def _set_flag(mod, enabled):
    if mod.type == 'COLLISION':
        if not mod.settings or mod.settings.is_property_readonly('use'):
            raise ValueError
        mod.settings.use = enabled
    else:
        mod.show_viewport = enabled


def _scope(context, command, *, menu=False):
    reason = layer._reason(context, layer.PATHS)
    if command not in COMMANDS or reason:
        raise ValueError(reason or _PICK)
    if (context.tool_settings.use_keyframe_insert_auto or context.screen.is_scrubbing or
            bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError('Stop rendering, baking, scrubbing and Auto Keying first')
    if command == SOLVERS:
        # Keep menu drawing independent of scene size. Build the list on demand.
        if menu:
            return (), ()
        view = context.space_data
        entries = []
        owners = []
        for obj in context_view.selectable(context):
            if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.hide_select or
                    not obj.visible_get(view_layer=context.view_layer, viewport=view)):
                continue
            matching = [(obj, mod) for mod in obj.modifiers if mod.type == 'CLOTH' or sph_emitter(mod)]
            if matching:
                owners.append(obj)
                entries.extend(matching)
                if len(entries) > _LIMIT:
                    raise ValueError(_MANY)
        if not entries:
            raise ValueError(_EMPTY)
        entries.sort(key=lambda item: (item[0].name.casefold(), item[0].session_uid))
        return tuple(owners), entries
    selected = tuple(context.selected_objects)
    if (not selected or context.active_object not in selected or
            any(obj.type != 'MESH' or obj.mode != 'OBJECT' for obj in selected)):
        raise ValueError(_PICK)
    entries = []
    for obj in sorted(selected, key=lambda o: o.session_uid):
        for mod in obj.modifiers:
            if mod.type == _TYPES[command] and (command != SPH or sph_emitter(mod)):
                entries.append((obj, mod))
                if len(entries) > _LIMIT:
                    raise ValueError('Select at most 32 matching simulation modifiers')
    if not entries:
        raise ValueError(_PICK)
    return selected, entries


def available(context, command):
    try:
        _scope(context, command, menu=True)
        return True, ''
    except ValueError as exc:
        return False, str(exc)
    except _ERRORS:
        return False, _PICK


def _system(mod, frame):
    if mod.type == 'COLLISION':
        settings = mod.settings
        return ((settings.as_pointer(), settings.use), ()) if settings else ((), _MISSING)
    if mod.type == 'FLUID':
        if mod.fluid_type in {'FLOW', 'EFFECTOR'}:
            part = mod.flow_settings if mod.fluid_type == 'FLOW' else mod.effector_settings
            return ((mod.fluid_type, part.as_pointer()), ()) if part else ((), _MISSING)
        domain = mod.domain_settings
        if not domain or mod.fluid_type != 'DOMAIN':
            return (), _MISSING
        paused = tuple(getattr(domain, 'cache_frame_pause_' + name)
                       for name in ('data', 'noise', 'mesh', 'particles', 'guide'))
        state = (mod.fluid_type, domain.as_pointer(), domain.cache_type, domain.cache_directory,
                 domain.cache_frame_start, domain.cache_frame_end, domain.cache_frame_offset,
                 domain.has_cache_baked_any, domain.is_cache_baking_any, paused)
        if domain.has_cache_baked_any or domain.is_cache_baking_any or any(paused):
            return state, _BAKED
        if domain.cache_type not in {'MODULAR', 'ALL'}:
            return state, ('Fluid replay can write cache files', '流体回放可能写入缓存文件')
        return state, ()

    if mod.type == 'CLOTH':
        if not mod.settings:
            return (), _MISSING
        cache = mod.point_cache
        system = (mod.settings.as_pointer(),)
    else:
        ps = mod.particle_system
        if not ps or not ps.settings:
            return (), _MISSING
        settings = ps.settings
        system = (ps.as_pointer(), ps.name, settings.session_uid, settings.type, ps.is_edited,
                  settings.physics_type, settings.fluid.as_pointer() if sph_emitter(mod) else 0)
        if (settings.type not in {'HAIR', 'EMITTER'} or ps.is_edited or ps.use_hair_dynamics or
                settings.users != 1 or settings.library or settings.override_library):
            return system, _PARTICLE
        cache = ps.point_cache
    if not cache:
        return system, _MISSING
    values = []
    reason = ()
    for item in (cache, *cache.point_caches):
        values.append((item.as_pointer(), item.frame_start, item.frame_end, item.use_external,
                       item.use_disk_cache, item.is_baking, item.is_baked))
        if item.is_baking or item.is_baked:
            reason = _BAKED
        elif not reason and (item.use_external or item.use_disk_cache):
            reason = _DISK
        elif not reason and frame > item.frame_start:
            reason = _START
    return (system, tuple(values)), reason


def _guard(scene):
    # A collision or upstream geometry change can invalidate another owner's
    # point cache. Do this once per plan, never while drawing menu rows.
    if scene.rigidbody_world or scene.background_set:
        return (), (scene.name, _UNSAFE)
    cache = []
    for obj in scene.objects:
        if obj.instance_collection:
            return (), (obj.name, _UNSAFE)
        for mod in obj.modifiers:
            if mod.type in {'DYNAMIC_PAINT', 'SOFT_BODY'} or (mod.type == 'NODES' and mod.bakes):
                return (), (obj.name, _UNSAFE)
            if mod.type not in _TYPES.values():
                continue
            state, reason = _system(mod, scene.frame_current_final)
            cache.append((obj.session_uid, mod.as_pointer(), mod.type, state))
            if reason:
                return (), (obj.name, reason)
    return tuple(cache), ()


def _plan(context, command):
    selected, entries = _scope(context, command)
    owners = set(selected)
    if command != SOLVERS:
        selectable = context_view.selectable(context)
        if (not owners.issubset(selectable) or
                owners != {obj for obj in context.view_layer.objects if obj.select_get(view_layer=context.view_layer)}):
            raise ValueError(_PICK)
    shared = layer._shared(context, owners)
    scene = context.scene
    caches, blocker = _guard(scene)
    if command in {COLLISION, SOLVERS} and not blocker and any(s.background_set == scene for s in bpy.data.scenes):
        blocker = (scene.name, _UNSAFE)
    rows = []
    for obj, mod in entries:
        state, reason = _system(mod, scene.frame_current_final)
        if command == COLLISION and not mod.settings:
            raise ValueError(_PICK)
        read_only = (mod.settings.is_property_readonly('use') if command == COLLISION else
                     mod.is_property_readonly('show_viewport'))
        if command in {SPH, SOLVERS} and mod.type == 'PARTICLE_SYSTEM':
            ps = mod.particle_system
            settings = ps.settings
            if (settings.animation_data or not settings.is_editable or ps.targets or
                    settings.instance_object or settings.instance_collection):
                reason = _PARTICLE
        if (obj in shared or obj.is_evaluated or obj.hide_select or obj.is_instancer or
                obj.asset_data or obj.data.users != 1 or read_only or
                any(not id_.is_editable or id_.library or id_.override_library or id_.animation_data
                    for id_ in (obj, obj.data))):
            reason = _OWNER
        rows.append((obj.name, mod.name, _flag(mod), reason, layer._id(obj), layer._id(obj.data),
                     mod.as_pointer(), mod.persistent_uid, mod.show_render, state, mod.type))
    stamp = (command, context.workspace.session_uid, scene.session_uid, scene.frame_current_final,
             context.view_layer.as_pointer(), context.space_data.as_pointer(),
             context.active_object.session_uid if context.active_object else 0,
             tuple(sorted(layer._id(o) for o in selected)), caches, blocker, tuple(rows))
    return stamp, [mod for _, mod in entries]


def _reset(self, context):
    self.confirmed = False


def _preset(self, context):
    if self.command != SOLVERS or not hasattr(self, '_rows') or self._blocker or self.preset == 'CUSTOM':
        return
    flags = list(self.flags)
    for i, row in enumerate(self._rows):
        if not row[3]:
            flags[i] = row[2] if self.preset == 'ORIGINAL' else self.preset == 'ALL_ON'
    self.flags = tuple(flags)
    self.confirmed = False
    self.preset = 'CUSTOM'


def _commit(op, context, changes):
    touched = []
    try:
        for mod, before, after in changes:
            if _flag(mod) != before:
                raise ValueError
            touched.append((mod, before))
            _set_flag(mod, after)
        if any(_flag(mod) != after for mod, _, after in changes):
            raise ValueError
    except Exception:
        incomplete = False
        for mod, before in reversed(touched):
            try:
                _set_flag(mod, before)
                incomplete |= _flag(mod) != before
            except Exception:
                incomplete = True
        if incomplete:
            op.report({'WARNING'}, _text(context, 'Incomplete restoration. Undo this operation.',
                                         '恢复不完整，请撤销本次操作。'))
            return {'FINISHED'}
        return op.reject(context)
    return {'FINISHED'}


class OBJECT_OT_axismeld_simulation_view(bpy.types.Operator):
    bl_idname = 'object.axismeld_simulation_view'
    bl_label = 'Simulation Viewport Modifiers'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    flags: BoolVectorProperty(size=_LIMIT, options={'SKIP_SAVE'}, update=_reset)
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    preset: EnumProperty(items=(
        ('CUSTOM', 'Set Listed Solvers', 'Change the proposed switches on every page'),
        ('ALL_ON', 'Enable All Editable', 'Include visible unselected meshes'),
        ('ALL_OFF', 'Disable All Editable', 'Include visible unselected meshes'),
        ('ORIGINAL', 'Restore Initial Switches', 'Discard the current proposals'),
    ), default='CUSTOM', options={'SKIP_SAVE'}, update=_preset)

    def reject(self, context):
        self.report({'WARNING'}, _text(context, 'Selection, simulation or cache state changed or unavailable.',
                                       '选择、模拟或缓存状态已变化或不可用。'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return self.reject(context)
        try:
            self._stamp, _ = _plan(context, self.command)
            self._blocker, self._rows = self._stamp[-2:]
            self._pages = (len(self._rows) + _PAGE - 1) // _PAGE
            self.flags = tuple(r[2] for r in self._rows) + (False,) * (_LIMIT - len(self._rows))
            self.page = 1
            self.confirmed = False
            readonly = self._blocker or all(row[3] for row in self._rows)
            title = _text(context, *_NAMES[self.command])
            if self.command != COLLISION:
                title += _text(context, ' · Viewport Modifiers', ' · 视窗修改器')
            return context.window_manager.invoke_props_dialog(
                self, width=525, title=title, translate=False, confirm_text=(
                    _text(context, 'Close', '关闭') if readonly else _text(context, 'Apply', '应用')))
        except ValueError as exc:
            if str(exc) in {_EMPTY, _MANY}:
                from .translations import iface
                self.report({'WARNING'}, iface(str(exc)))
                return {'CANCELLED'}
            return self.reject(context)
        except _ERRORS:
            return self.reject(context)

    def check(self, context):
        self.page = min(self.page, self._pages)
        return True

    def draw(self, context):
        layout = self.layout
        if self.command == COLLISION:
            layout.label(text=_text(context, 'Physics collisions affect simulations and rendering. Saved in the file.',
                                    '物理碰撞影响场景模拟与渲染，随工程保存。'), icon='ERROR', translate=False)
        else:
            layout.label(text=_text(context, 'All viewports. Saved in the file. Render switches stay unchanged.',
                                    '影响所有视窗，随工程保存。'), translate=False)
        if self._blocker:
            obj, reason = self._blocker
            layout.label(text=_text(context, 'Read only', '只读') + ' · ' + obj, icon='LOCKED', translate=False)
            layout.label(text=_text(context, *reason), translate=False)
        else:
            layout.label(text=_text(context, 'In-memory simulation may be recalculated.',
                                    '内存中的模拟可能重新计算。'), icon='INFO', translate=False)
        if self.command == SOLVERS:
            layout.label(text=_text(context, 'Includes unselected meshes in this viewport. Edit all pages below.',
                                    '包含本视区未选中的可拾取网格。批量调整作用于所有页。'), icon='INFO', translate=False)
            if not self._blocker and any(not r[3] for r in self._rows):
                layout.prop(self, 'preset', text='')
        if self._pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' / {self._pages}', translate=False)
        first = (min(self.page, self._pages) - 1) * _PAGE
        for i in range(first, min(first + _PAGE, len(self._rows))):
            owner, name, before, reason = self._rows[i][:4]
            row = layout.row(align=True)
            row.enabled = not reason and not self._blocker
            row.prop(self, 'flags', index=i, text=owner, translate=False)
            if self.command == SOLVERS:
                kind = CLOTH if self._rows[i][-1] == 'CLOTH' else SPH
                name = _text(context, *_NAMES[kind]) + ' · ' + name
            row.label(text=name, translate=False)
            row.label(text=_text(context, 'Was on', '原开启') if before else _text(context, 'Was off', '原关闭'),
                      translate=False)
            if reason:
                layout.label(text=_text(context, *reason), translate=False, icon='LOCKED')
        count = sum(self.flags[i] != row[2] for i, row in enumerate(self._rows))
        if count and not self._blocker:
            layout.prop(self, 'confirmed', text=_text(context, f'Confirm {count} changes',
                                                       f'确认更改 {count} 项'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source or not self.confirmed or not hasattr(self, '_stamp') or self._blocker:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, mods = _plan(ctx, self.command)
                if stamp != self._stamp:
                    return self.reject(ctx)
                changes = []
                for i, row in enumerate(self._rows):
                    if self.flags[i] != row[2]:
                        if row[3]:
                            return self.reject(ctx)
                        changes.append((mods[i], row[2], self.flags[i]))
                if changes:
                    return _commit(self, ctx, changes)
        except _ERRORS:
            return self.reject(context)
        return {'CANCELLED'}


COMMAND_POLLS = {key: (lambda context, command=key: available(context, command)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_simulation_view,)
