# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared set metadata and provider routing, independent of Blender."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import quick_sets, set_management as sets, view_isolation


class TestManagement(unittest.TestCase):
    def test_membership_order_and_deduplication(self):
        previous = (3, 1, 3, 2)
        selected = (2, 5, 1, 4, 5)
        self.assertEqual(sets.combine(iter(previous), iter(selected), 'ADD'), (3, 1, 2, 5, 4))
        self.assertEqual(sets.combine(iter(previous), iter(selected), 'REMOVE'), (3,))
        self.assertEqual(sets.combine(previous, (), 'ADD'), (3, 1, 2))
        self.assertEqual(sets.combine((), selected, 'ADD'), (2, 5, 1, 4))
        self.assertEqual(sets.combine((), selected, 'REMOVE'), ())
        self.assertEqual(sets.combine(previous, previous, 'REMOVE'), ())
        with self.assertRaisesRegex(sets.SetError, 'DATA'):
            sets.combine(previous, selected, 'UPDATE')

    def test_mode_routing(self):
        self.assertEqual(sets.route('OBJECT'), 'OBJECT')
        self.assertEqual(sets.route('EDIT_MESH'), 'COMPONENT')
        self.assertEqual(sets.route('POSE'), 'POSE')
        for mode in ('EDIT_ARMATURE', 'EDIT_CURVE', 'SCULPT', '', None):
            self.assertIsNone(sets.route(mode))

    def test_labels(self):
        record = [sets.new_token(), '面', []]
        self.assertEqual(sets.unique_name([record], ' 面 ', exclude=record), '面')
        self.assertEqual(sets.validate_name('边' * 80), '边' * 80)
        with self.assertRaisesRegex(quick_sets.SetError, 'DUPLICATE'):
            sets.unique_name([record], ' 面 ')
        for name in (None, 1, '', '   ', '点\n', '边' * 81):
            with self.assertRaisesRegex(sets.SetError, 'NAME'):
                sets.validate_name(name)

    def test_tokens_and_lookup(self):
        token = sets.new_token()
        self.assertRegex(token, '^[0-9a-f]{32}$')
        self.assertTrue(sets.valid_token(token))
        self.assertNotEqual(token, sets.new_token())
        for invalid in (None, 12, 'A' * 32, 'g' * 32, token[:-1], token + '\n'):
            self.assertFalse(sets.valid_token(invalid))
        record = [token, '面', []]
        self.assertIs(sets.find([record], token), record)
        with self.assertRaisesRegex(quick_sets.SetError, 'MISSING'):
            quick_sets.find([record], '面')

    def test_local_editable_only(self):
        owner = SimpleNamespace(is_editable=True, library=None, override_library=None)
        self.assertTrue(sets.writable(owner))
        for key, value in [('is_editable', False), ('library', object()), ('override_library', object())]:
            other = SimpleNamespace(**vars(owner))
            setattr(other, key, value)
            self.assertFalse(sets.writable(other))

    def test_reverse_rollback(self):
        class Owner:
            tags = ''

            def property_unset(self, key):
                delattr(self, key)

            @property
            def locked(self):
                return 'fixed'

        a, b = Owner(), Owner()
        b.tags = 'old'
        sets.replace([(a, 'locked', 'fixed')])
        with self.assertRaises(AttributeError):
            sets.replace([(a, 'tags', 'first'), (b, 'tags', ''), (a, 'tags', 'second'), (a, 'locked', 'new')])
        self.assertNotIn('tags', vars(a))
        self.assertEqual(b.tags, 'old')

    def test_readback_and_late_exception(self):
        original = sets._write
        for mode in ('before', 'after', 'silent'):
            obj = SimpleNamespace(a='old', b='old')
            calls = []
            failure = OverflowError('injected')

            def write(owner, key, value):
                calls.append((key, value))
                if key == 'b' and value == 'new':
                    if mode == 'silent':
                        return
                    if mode == 'after':
                        original(owner, key, value)
                    raise failure
                original(owner, key, value)

            with self.subTest(mode=mode), patch.object(sets, '_write', write):
                with self.assertRaises(RuntimeError if mode == 'silent' else OverflowError) as caught:
                    sets.replace((obj, key, 'new') for key in ('a', 'b'))
                self.assertEqual((obj.a, obj.b), ('old', 'old'))
                self.assertEqual(calls, [('a', 'new'), ('b', 'new')] +
                                 ([('b', 'old')] if mode == 'after' else []) + [('a', 'old')])
                if mode != 'silent':
                    self.assertIs(caught.exception, failure)
                self.assertFalse(getattr(caught.exception, 'rollback_incomplete', False))

    def test_default_after_unset(self):
        class Owner:
            tags = 'default'

            def property_unset(self, key):
                delattr(self, key)

        obj = Owner()
        obj.tags = 'original'
        with self.assertRaisesRegex(RuntimeError, 'write rejected') as caught:
            sets.replace([(obj, 'tags', '')])
        self.assertEqual(obj.tags, 'original')
        self.assertFalse(getattr(caught.exception, 'rollback_incomplete', False))

        # An explicit subsequent value is not an unset exposing the default.
        obj.property_unset = lambda key: setattr(obj, key, 'third party')
        with self.assertRaises(RuntimeError) as caught:
            sets.replace([(obj, 'tags', '')])
        self.assertTrue(caught.exception.rollback_incomplete)
        self.assertEqual(obj.tags, 'third party')

    def test_unset_then_raise_with_an_rna_default(self):
        class Owner:
            tags = 'default'

            def is_property_set(self, key):
                return key in vars(self)

            def property_unset(self, key):
                delattr(self, key)
                raise ReferenceError('late unset')

        obj = Owner()
        obj.tags = 'original'
        with self.assertRaisesRegex(ReferenceError, 'late unset') as caught:
            sets.replace([(obj, 'tags', '')])
        self.assertEqual(obj.tags, 'original')
        self.assertFalse(getattr(caught.exception, 'rollback_incomplete', False))

    def test_repeated_address_cannot_claim_an_independent_value(self):
        obj = SimpleNamespace(tags='old', directory='old')

        def write(owner, key, value):
            setattr(owner, key, value)
            if key == 'directory' and value == 'new':
                owner.tags = 'first'

        with patch.object(sets, '_write', write):
            with self.assertRaisesRegex(RuntimeError, 'changed') as caught:
                sets.replace([(obj, 'tags', 'first'), (obj, 'tags', 'second'),
                              (obj, 'tags', 'third'), (obj, 'directory', 'new')])
        self.assertTrue(caught.exception.rollback_incomplete)
        self.assertEqual((obj.tags, obj.directory), ('first', 'old'))

    def test_generator_and_repeated_address(self):
        obj = SimpleNamespace(tags='old')
        with patch.object(sets, '_write', wraps=sets._write) as write:
            sets.replace((obj, 'tags', v) for v in ('old', 'first', 'first', 'last'))
        self.assertEqual([c.args[2] for c in write.call_args_list], ['first', 'last'])
        self.assertEqual(obj.tags, 'last')

    def test_hook_conflict_does_not_overwrite(self):
        for position in ('earlier', 'later'):
            obj = SimpleNamespace(a='original', b='original')

            def write(owner, key, value):
                setattr(owner, key, value)
                if key == 'b' and value == 'new':
                    owner.a = 'third party'

            steps = [(obj, 'a', 'first'), (obj, 'b', 'new')]
            if position == 'later':
                steps.reverse()
            with self.subTest(position=position), patch.object(sets, '_write', write):
                with self.assertRaisesRegex(RuntimeError, 'changed') as caught:
                    sets.replace(steps)
                self.assertTrue(caught.exception.rollback_incomplete)
                self.assertEqual((obj.a, obj.b), ('third party', 'original'))

    def test_incomplete_rollback_preserves_failure_and_continues(self):
        for mode in ('ignore', 'before', 'after', 'disturb'):
            obj = SimpleNamespace(a='old', b='old', c='old')
            failure = AttributeError('locked')

            def write(owner, key, value):
                if key == 'c':
                    raise failure
                if key == 'b' and value == 'old':
                    if mode == 'ignore':
                        return
                    if mode == 'after':
                        owner.b = 'old'
                    if mode != 'disturb':
                        raise RuntimeError('rollback failed')
                if key == 'a' and value == 'old' and mode == 'disturb':
                    owner.b = 'third party'
                setattr(owner, key, value)

            with self.subTest(mode=mode), patch.object(sets, '_write', write):
                with self.assertRaises(AttributeError) as caught:
                    sets.replace((obj, key, 'new') for key in ('a', 'b', 'c'))
                self.assertIs(caught.exception, failure)
                self.assertEqual(obj.a, 'old')
                self.assertEqual(obj.b, {'after': 'old', 'disturb': 'third party'}.get(mode, 'new'))
                self.assertEqual(getattr(failure, 'rollback_incomplete', False), mode != 'after')
                self.assertTrue(failure.__notes__)

    def test_existing_data_and_errors(self):
        token = '0' * 32
        scene = SimpleNamespace(is_editable=True, library=None, override_library=None)
        for version, members in [(1, ['A']), (2, ['A', None])]:
            records = [[token, '面', members]]
            scene.axismeld_quick_sets = json.dumps([version, records])
            self.assertEqual(quick_sets.rows(scene), records)
        rows = [(token, ' 面 ', 0)]
        raw = json.dumps({'version': 1, 'sets': rows})
        scene.axismeld_isolate_bookmarks = raw
        self.assertEqual(view_isolation.bookmarks(scene), rows)
        with self.assertRaisesRegex(view_isolation.IsolationError, 'NAME'):
            view_isolation.edit(None, scene, 'RENAME', token=token, name=' ')
        self.assertEqual(scene.axismeld_isolate_bookmarks, raw)


class TestPublication(unittest.TestCase):
    def test_commit_cleans_only_the_proven_generation(self):
        from axismeld import component_sets as groups

        class Mesh:
            attributes = SimpleNamespace(active=None)

        class Owner:
            data = Mesh()

        for mode in ('success', 'restored', 'incomplete', 'late'):
            obj = Owner()
            setattr(obj, groups.DIRECTORY, 'original')
            bm = object()
            original_write, original_replace = sets._write, sets.replace
            failure = ValueError('injected after write')

            def write(owner, key, value):
                if mode == 'incomplete' and value == 'original':
                    return
                original_write(owner, key, value)
                if mode in ('incomplete', 'restored') and value != 'original':
                    raise failure

            def replace(changes):
                original_replace(changes)
                if mode == 'late':
                    raise failure

            def commit():
                return groups._commit({obj: []}, {}, {obj: {'POINT': (0,)}}, 'Example', {obj.data: bm})

            with (
                    self.subTest(mode=mode),
                    patch.object(groups.evidence, 'capture', return_value={'domain': 'POINT'}),
                    patch.object(groups.evidence, 'layers', return_value={'new'}),
                    patch.object(groups.component_local, 'stamp'),
                    patch.object(groups, '_discarded', return_value={obj.data: {'old'}}),
                    patch.object(groups, '_flush') as flush,
                    patch.object(groups.evidence, 'remove') as remove,
                    patch.object(sets, '_write', side_effect=write),
                    patch.object(sets, 'replace', side_effect=replace) as publish_fields):
                if mode == 'success':
                    self.assertTrue(sets.valid_token(commit()))
                    remove.assert_called_once_with(bm, {'old'})
                else:
                    with self.assertRaises(ValueError) as caught:
                        commit()
                    self.assertIs(caught.exception, failure)
                    self.assertEqual(getattr(failure, 'rollback_incomplete', False), mode == 'incomplete')
                    if mode == 'restored':
                        remove.assert_called_once_with(bm, {'new'})
                    else:
                        remove.assert_not_called()
                self.assertEqual(getattr(obj, groups.DIRECTORY) == 'original', mode == 'restored')
                publish_fields.assert_called_once()
                flush.assert_called_once_with(obj.data)

    def test_changed_proof_retains_layers_and_external_value(self):
        obj = SimpleNamespace(directory='old', proof='old')
        staged = {'new'}
        failure = RuntimeError('third party')

        def change_proof(changes):
            obj.proof = 'external'
            raise failure

        with patch.object(sets, 'replace', change_proof):
            with self.assertRaises(RuntimeError) as caught:
                sets.publish([(obj, 'directory', 'new'), (obj, 'proof', '')], staged=staged)
        self.assertIs(caught.exception, failure)
        self.assertEqual((obj.directory, obj.proof), ('old', 'external'))
        self.assertEqual(staged, set())

    def test_unreadable_owner_cannot_authorize_cleanup(self):
        class Owner:
            @property
            def tags(self):
                if not self.readable:
                    raise ReferenceError('unavailable')
                return 'old'

        obj = Owner()
        obj.readable = True
        staged = {'new'}
        failure = RuntimeError('late')

        def unavailable(changes):
            obj.readable = False
            raise failure

        with patch.object(sets, 'replace', unavailable):
            with self.assertRaises(RuntimeError) as caught:
                sets.publish([(obj, 'tags', 'new')], staged=staged)
        self.assertIs(caught.exception, failure)
        self.assertEqual(staged, set())


if __name__ == '__main__':
    unittest.main()
