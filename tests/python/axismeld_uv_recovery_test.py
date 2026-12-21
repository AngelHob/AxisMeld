# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise UV save callback ordering and recovery without a running host."""
from array import array
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch


SOURCE = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/uv_editor/save.py'
MAIN = str(Path(__file__).with_name('main.blend'))
COPY = str(Path(__file__).with_name('copy.blend'))


class Values(list):
    def foreach_get(self, key, target):
        assert key == 'value' and len(target) == len(self)
        target[:] = array('b', self)

    def foreach_set(self, key, values):
        assert key == 'value' and len(values) == len(self)
        self[:] = values


class Attributes(dict):
    active = None

    def new(self, name, data_type, domain):
        assert name not in self
        self[name] = NS(name=name, data_type=data_type, domain=domain, data=Values([0, 0, 0]))
        return self[name]

    def remove(self, layer):
        del self[layer.name]


class Edges(list):
    def foreach_get(self, key, target):
        assert key == 'vertices' and len(target) == 2 * len(self)
        target[:] = array('i', (v.index for edge in self for v in edge.verts))


class Verts(list):
    def index_update(self):
        for i, vert in enumerate(self):
            vert.index = i


class Mesh:
    is_editable, library, uv_layers = True, None, ('UV',)

    def __init__(self, name, edit=False):
        self.name, self.is_editmode = name, edit
        self.vertices = self.verts = Verts(NS(index=i) for i in range(4))
        self.attributes = Attributes()
        self.edges = Edges()
        self.update = Mock()
        self.order((0, 1), (1, 2), (2, 3))
        self.mark(0)

    def order(self, *pairs):
        self.edges[:] = [NS(verts=(self.verts[a], self.verts[b]), seam=False) for a, b in pairs]

    def mark(self, index):
        if self.is_editmode:
            self.edges[index].seam = True
        else:
            layer = self.attributes.get('uv_seam') or self.attributes.new('uv_seam', 'BOOLEAN', 'EDGE')
            layer.data[index] = 1

    def flags(self):
        if self.is_editmode:
            return tuple(edge.seam for edge in self.edges)
        layer = self.attributes.get('uv_seam')
        return tuple(layer.data) if layer else (0,) * len(self.edges)


class Recovery(unittest.TestCase):
    def setUp(self):
        handlers = NS(persistent=lambda fn: fn, save_pre=[], save_post=[], save_post_fail=[])
        self.app = NS(handlers=handlers, _axismeld_save_as_copy=True)
        self.data = NS(filepath=MAIN, meshes=[])
        bpy = NS(app=self.app, data=self.data, context=None)
        bmesh = NS(from_edit_mesh=lambda mesh: mesh, update_edit_mesh=lambda mesh, **kw: mesh.update())
        spec = spec_from_file_location('uv_save_under_test', SOURCE)
        self.save = module_from_spec(spec)
        with patch.dict(sys.modules, {'bpy': bpy, 'bpy.app.handlers': handlers, 'bmesh': bmesh}):
            spec.loader.exec_module(self.save)
        self.save._enabled = lambda ctx: True
        self.save.register()
        self.save.register()
        self.groups = handlers.save_pre, handlers.save_post, handlers.save_post_fail
        self.pre, self.post, self.fail = self.save.before_save, self.save.after_save, self.save.restore
        self.assertEqual(self.groups, ([self.pre], [self.post], [self.fail]))

    def tearDown(self):
        self.assertFalse(self.save._pending)

    def test_reordered_and_reversed_edges_merge_later_marks(self):
        for edit in (False, True):
            with self.subTest(edit=edit):
                mesh = Mesh('reordered', edit)
                self.data.meshes = [mesh]
                self.pre(MAIN)
                self.assertEqual(mesh.flags(), (0, 0, 0))
                mesh.order((2, 3), (1, 2), (1, 0))
                mesh.mark(1)
                self.post(MAIN)
                self.assertEqual(mesh.flags(), (0, 1, 1))

    def test_reject_ambiguous_or_missing_pairs_before_writing(self):
        for reason, pairs in (
                ('Duplicate', ((2, 3), (1, 2), (1, 0))),
                ('Ambiguous', ((2, 3), (0, 1), (1, 0))),
                ('missing', ((2, 3), (1, 2), (1, 3)))):
            with self.subTest(reason=reason):
                mesh = Mesh(reason)
                if reason == 'Duplicate':
                    mesh.order((0, 1), (1, 0), (2, 3))
                    mesh.mark(1)
                self.data.meshes = [mesh]
                self.pre(COPY)
                mesh.order(*pairs)
                mesh.mark(0)
                with self.assertRaises(ExceptionGroup) as caught:
                    self.post(COPY)
                error, = caught.exception.exceptions
                self.assertRegex(str(error), reason)
                self.assertEqual(mesh.flags(), (1, 0, 0))

    def test_all_failures_reported_after_other_meshes_restored(self):
        stable, edit = Mesh('stable'), Mesh('edit', True)
        mode, edges, verts = Mesh('mode'), Mesh('edges', True), Mesh('verts')
        self.data.meshes = [stable, mode, edit, edges, verts]
        self.pre(MAIN)
        mode.is_editmode = True
        edges.edges.pop()
        verts.vertices.pop()
        with self.assertRaises(ExceptionGroup) as caught:
            self.fail(MAIN)
        errors = caught.exception.exceptions
        self.assertCountEqual([str(e) for e in errors], ['Mesh mode changed during save'] +
                              ['Mesh size changed during save'] * 2)
        self.assertCountEqual([e.__notes__[0] for e in errors],
                              [f'While restoring UV seams on mesh {m.name!r}' for m in (mode, edges, verts)])
        for mesh in (stable, edit):
            self.assertEqual(mesh.flags(), (1, 0, 0))

    def test_nested_empty_and_failed_pre_keep_outer_frame(self):
        outer = Mesh('outer')
        self.data.meshes = [outer]
        self.pre(MAIN)
        inner = Mesh('inner')
        self.data.meshes = [inner]
        self.pre(COPY)
        self.assertEqual(inner.flags(), (0, 0, 0))
        self.post(COPY)
        self.assertEqual(inner.flags(), (1, 0, 0))
        self.assertEqual(outer.flags(), (0, 0, 0))
        self.pre('')
        self.assertEqual(inner.flags(), (1, 0, 0))
        self.fail('')
        self.save._enabled = lambda ctx: False
        self.pre(COPY)
        self.assertEqual(inner.flags(), (1, 0, 0))
        self.post(COPY)
        self.save._enabled = lambda ctx: True
        for finish in (self.post, self.fail):
            inner.update.side_effect = [RuntimeError('strip failed'), None]
            with self.assertRaisesRegex(RuntimeError, 'strip failed'):
                self.pre(COPY)
            self.assertEqual(inner.flags(), (1, 0, 0))
            finish(COPY)
            self.assertEqual(outer.flags(), (0, 0, 0))
        self.post(MAIN)
        self.assertEqual(outer.flags(), (1, 0, 0))

    def test_copy_flag_precedes_legacy_path_fallback(self):
        for flag, path, restored in ((False, COPY, False), (True, MAIN, True),
                                     (None, COPY, True), (None, MAIN, False)):
            with self.subTest(flag=flag, path=path):
                mesh = Mesh('mesh')
                self.data.meshes = [mesh]
                if flag is None:
                    vars(self.app).pop('_axismeld_save_as_copy', None)
                else:
                    self.app._axismeld_save_as_copy = flag
                self.pre(path)
                self.post(path)
                self.assertEqual(mesh.flags(), (restored, 0, 0))

    def test_unregister_drains_both_frames_even_on_error(self):
        outer, inner = Mesh('outer'), Mesh('inner')
        for mesh in (outer, inner):
            self.data.meshes = [mesh]
            self.pre(MAIN)
        inner.edges.pop()
        with self.assertRaises(ExceptionGroup):
            self.save.unregister()
        self.assertEqual(outer.flags(), (1, 0, 0))
        self.assertEqual(self.groups, ([], [], []))
        self.save.unregister()


if __name__ == '__main__':
    unittest.main()
