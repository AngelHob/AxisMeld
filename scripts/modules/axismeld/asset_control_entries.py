# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared menu entries for file-local collection asset controls. Keep host imports out of this table."""

from .modeling_schema import op

_PUBLISH = 'advanced_assets.node_publishing.'
_REMOVE = 'advanced_assets.node_unpublishing.'
_DETAILS = (
    ('publish_node', 'Publish Asset Node…', 'PublishNode', 'asset_nodes', 'asset_node', 'PINNED',
     'Save a named reference to one member on the current collection asset'),
    ('unpublish_node', 'Unpublish Asset Node…', 'UnpublishNode', 'asset_nodes', 'asset_node', 'UNPINNED',
     'Remove a public object reference without deleting the object'),
    ('publish_parent_anchor', 'Publish Parent Anchor…', 'PublishParentAnchor', 'asset_nodes', 'asset_node',
     'ORIENTATION_PARENT', 'Expose a parent attachment point on the current collection asset'),
    ('publish_child_anchor', 'Publish Child Anchor…', 'PublishChildAnchor', 'asset_nodes', 'asset_node',
     'CON_CHILDOF', 'Expose a child attachment point on the current collection asset'),
    ('publish_as_selection_transform', 'Publish Selection Transform…', 'PublishRootTransform', 'asset_nodes',
     'asset_node', 'OBJECT_ORIGIN', 'Publish the selection target and a two-way anchor for this asset'),
    ('unpublish_parent_anchor', 'Unpublish Parent Anchor…', 'UnpublishParentAnchor', 'asset_nodes', 'asset_node',
     'FILE_PARENT', 'Remove a parent anchor entry without changing existing parent relationships'),
    ('unpublish_child_anchor', 'Unpublish Child Anchor…', 'UnpublishChildAnchor', 'asset_nodes', 'asset_node',
     'UNLINKED', 'Remove a child anchor entry without changing existing parent relationships'),
    ('unpublish_selection_transform', 'Unpublish Selection Transform…', 'UnpublishRootTransform', 'asset_nodes',
     'asset_node', 'SELECT_SUBTRACT', 'Clear the selection target without altering object transforms'),
    ('publish_attributes', 'Publish Asset Attributes…', 'PublishAttributes', 'asset_fields', 'asset_fields',
     'RNA', 'Expose a member transform channel or numeric custom property on the current collection asset'),
    ('unpublish_attributes', 'Unpublish Asset Attributes…', 'UnpublishAttributes', 'asset_fields', 'asset_fields',
     'X', 'Remove an exposed field without deleting the underlying property'),
    ('publish_connections', 'Publish Driver Connections…', 'PublishConnections', 'asset_fields', 'asset_fields',
     'DRIVER', 'Expose supported cross-boundary driver properties without changing connections'),
    ('lock_unpublished', 'Lock Unpublished Transform Axes…', 'LockContainer', 'asset_locks', 'asset_locks',
     'LOCKED', 'Review native transform locks on selected asset members. All views are affected'),
    ('unlock_unpublished', 'Restore Asset Transform Locks…', 'UnlockContainer', 'asset_locks', 'asset_locks',
     'UNLOCKED', 'Restore only transform locks recorded by this collection asset'),
    ('assign_template', 'Assign Published Layout…', 'AssignTemplate', 'asset_templates', 'asset_template',
     'PRESET', 'Copy the names and roles from another local asset. Keep values and existing references'),
    ('controls', 'Published Asset Controls…', '', 'asset_controls', 'asset_controls',
     'PROPERTIES', 'Locate a published node, use an anchor or edit an exposed property of the current asset'),
)
_OPTIONS = {
    'publish_as_selection_transform': 'Choose a name for the selection transform',
    'publish_parent_anchor': 'Choose a name for the parent anchor',
    'publish_child_anchor': 'Choose a name for the child anchor',
    'publish_attributes': 'Choose a member attribute and a public name',
    'publish_connections': 'Choose a connected property and a public name',
    'assign_template': 'Include nodes, attributes or both in the assigned layout',
}

SPECS = []
BOXES = {}
ICONS = {}
BACKENDS = {}
for _leaf, _label, _rtc, _module, _operator, _icon, _hint in _DETAILS:
    _body = 'asset.' + _leaf
    ICONS[_body] = _icon
    _prefix = ''
    _section = ('Asset',)
    if _leaf.endswith(('_anchor', '_transform')):
        _adding = _leaf.startswith('publish_')
        _prefix = _PUBLISH if _adding else _REMOVE
        _section += ('Advanced Assets', 'Node Publishing' if _adding else 'Node Unpublishing')
    if _leaf in _OPTIONS:
        BOXES[_body] = ('asset.' + _prefix + _leaf, _rtc)
    for _opts in ((False, True) if _leaf in _OPTIONS else (False,)):
        _command = _body + ('.options' if _opts else '')
        BACKENDS[_command] = _module
        SPECS.append(op(_command, _label.rstrip('…') + ' Options' if _opts else _label,
                        'Modify', 'object.axismeld_' + _operator, modes=('OBJECT',), section=_section,
                        kwargs={'command': _command}, invoke=True, replayable=False,
                        undo=_module != 'asset_controls', maya=(_rtc + ('Options' if _opts else ''),) if _rtc else (),
                        difference=_OPTIONS[_leaf] if _opts else _hint,
                        source='scripts/modules/axismeld/' + _module + '.py'))
SPECS = tuple(SPECS)
