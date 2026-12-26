# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded, data-only construction recipes with mesh-local undo generations."""

from base64 import b64decode, b64encode
from hashlib import sha256
import json
import re
import zlib

import bpy

from . import component_tracking
from .custom_axis import text


PREFIX = '.axmh1_'
_HEADER = re.compile(r'\.axmh1_([sf])([012])_([0-9a-f]{32})')
_CHUNK = 240
_LIMIT = 4 * 1024 * 1024
_CACHE_LIMIT = 64 * 1024 * 1024
_cache = {}


def require(ok, en='Invalid or unsupported construction history', zh='建模历史无效或版本不支持'):
    if not ok:
        raise ValueError(text(bpy.context, en, zh))


@bpy.app.handlers.persistent
def clear_cache(*_args):
    _cache.clear()


def canonical(data):
    return json.dumps(data, allow_nan=False, sort_keys=True, separators=(',', ':')).encode('ascii')


def digest(data):
    return sha256(canonical(data)).hexdigest()


def header(bm):
    keys = [name for name in bm.verts.layers.float_vector.keys() if _HEADER.fullmatch(name)]
    require(len(keys) <= 1)
    return keys[0] if keys else ''


def unpack(name):
    match = _HEADER.fullmatch(name)
    require(match, 'Enable construction history first', '请先开启建模历史')
    mode, stage, token = match.groups()
    return mode == 'f', int(stage), token


def strip(bm, name):
    saved, _, token = unpack(name)
    layers = bm.verts.layers
    layers.float_vector.remove(layers.float_vector[name])
    if saved:
        data = layers.string.get(PREFIX + token)
        if data:
            layers.string.remove(data)


def _encode(recipe):
    raw = canonical(recipe)
    require(len(raw) <= _LIMIT, 'History exceeds 4 MiB', '建模历史超过 4 MiB')
    return b64encode(zlib.compress(raw, level=3))


def _decode(blob):
    require(0 < len(blob) <= _LIMIT)
    reader = zlib.decompressobj()
    raw = reader.decompress(b64decode(blob, validate=True), _LIMIT + 1)
    require(reader.eof and not reader.unused_data and len(raw) <= _LIMIT)
    data = json.loads(raw.decode('ascii'))
    require(type(data) is dict and set(data) == {'version', 'base', 'extrude', 'bevel', 'sources', 'result'}
            and type(data['version']) is int and data['version'] == 1 and canonical(data) == raw)
    return data


def load(mesh, bm, name):
    saved, stage, token = unpack(name)
    identity = bm.verts.layers.float_vector[name]
    require(all(component_tracking._decode(v[identity]) == i for i, v in enumerate(bm.verts)),
            'Vertex identity changed. Clear history to keep this mesh',
            '顶点来源已变化，请清除历史以保留当前网格')
    if saved:
        layer = bm.verts.layers.string.get(PREFIX + token)
        require(layer)
        blob = b''.join(v[layer] for v in bm.verts)
    else:
        blob = _cache.get((mesh.session_uid, token))
        require(blob, 'Session history unavailable on this mesh. Clear history to start again',
                '此网格没有对应的会话记录，请清除历史后重新开始')
    require(sha256(blob).hexdigest()[:32] == token)
    data = _decode(blob)
    require(stage == (2 if data['bevel'] else 1 if data['extrude'] else 0))
    return data


def attach(mesh, bm, recipe, saved):
    """Return a pending cache entry. No history is published until commit succeeds."""
    stage = 2 if recipe['bevel'] else 1 if recipe['extrude'] else 0
    blob = _encode(recipe)
    token = sha256(blob).hexdigest()[:32]
    name = PREFIX + ('f' if saved else 's') + str(stage) + '_' + token
    layers = bm.verts.layers
    identity = layers.float_vector.new(name)
    require(identity.name == name)
    for i, v in enumerate(bm.verts):
        v[identity] = component_tracking._encode(i)
    if saved:
        require(len(blob) <= _CHUNK * len(bm.verts),
                'History too large to embed. Keep it in this session',
                '配方超过网格可嵌入的容量，请仅在本次会话使用')
        layer = layers.string.new(PREFIX + token)
        require(layer.name == PREFIX + token)
        for i, v in enumerate(bm.verts):
            v[layer] = blob[i * _CHUNK:(i + 1) * _CHUNK]
        return {}
    key = mesh.session_uid, token
    require(key in _cache or (len(_cache) < 2048 and
            sum(map(len, _cache.values())) + len(blob) <= _CACHE_LIMIT),
            'Session history is full. Save existing histories before reopening',
            '会话历史已满，重新打开工程前请先保存需要保留的历史')
    return {key: blob}


def publish(pending):
    _cache.update(pending)


def available(mesh, token):
    return (mesh.session_uid, token) in _cache
