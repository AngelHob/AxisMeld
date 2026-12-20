# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Cache menu actions and separate option cells. Safe to import outside Blender."""

HISTORY = 'cache.fold_history'
PAINT = 'cache.paint_weights'
PAINT_COMMANDS = frozenset({PAINT, PAINT + '.options'})
REFRESH = 'cache.refresh_archives'
UNLINK = 'cache.unlink_geometry'
OPTIONS = UNLINK + '.options'
ARCHIVE_COMMANDS = frozenset({REFRESH, UNLINK, OPTIONS})
CREATE = 'cache.create_pc2'
REPLACE = 'cache.replace_pc2'
PC2_COMMANDS = frozenset({CREATE, CREATE + '.options', REPLACE, REPLACE + '.options'})
APPEND = 'cache.append_pc2'
TRIM = 'cache.trim_pc2_frames'
FRAME_REPLACE = 'cache.replace_pc2_frames'
MERGE = 'cache.merge_pc2'
EDIT_COMMANDS = frozenset(key + suffix for key in (APPEND, TRIM, FRAME_REPLACE, MERGE)
                          for suffix in ('', '.options'))
_ROOT = 'maya.menubar.cache.'
_GEOMETRY = _ROOT + 'geometry_cache.'
ROWS = {
    (_GEOMETRY + 'delete_history_ahead_of_cache', 'deleteHistoryAheadOfGeomCache'): HISTORY,
    (_GEOMETRY + 'paint_cache_weights_tool', 'PaintGeomCacheTool'): PAINT,
    (_GEOMETRY + 'paint_cache_weights_tool.options', 'PaintGeomCacheToolOptions'): PAINT + '.options',
    (_ROOT + 'gpu_cache.refresh_all', 'GpuCacheRefreshAll'): REFRESH,
    (_GEOMETRY + 'create_new_cache', 'geometryCache'): CREATE,
    (_GEOMETRY + 'create_new_cache.options', 'geometryCacheOpt'): CREATE + '.options',
    (_GEOMETRY + 'replace_cache', 'geometryReplaceCache'): REPLACE,
    (_GEOMETRY + 'replace_cache.options', 'geometryReplaceCacheOpt'): REPLACE + '.options',
    (_GEOMETRY + 'delete_cache', 'deleteGeometryCache'): UNLINK,
    (_GEOMETRY + 'delete_cache.options', 'geometryDeleteCacheOpt'): OPTIONS,
}
for _row, _rtc, _cmd in (('append_to_cache', 'geometryAppendCache', APPEND),
                         ('merge_caches', 'geometryMergeCache', MERGE),
                         ('delete_cache_frame', 'geometryDeleteCacheFrames', TRIM),
                         ('replace_cache_frame', 'geometryReplaceCacheFrames', FRAME_REPLACE)):
    ROWS[_GEOMETRY + _row, _rtc] = _cmd
    ROWS[_GEOMETRY + _row + '.options', _rtc + 'Opt'] = _cmd + '.options'
_OVERRIDE = {
    HISTORY: ('Fold Pre-Cache History on a Copy (PC2)…', 'MODIFIER',
              'Fold static modifiers before an Overwrite PC2 on a new mesh. Keep the original and file untouched'),
    PAINT: ('Paint Mesh Cache Weights', 'WPAINT_HLT',
            'Paint the vertex group bound to the Mesh Cache modifier without changing the cache file'),
    PAINT + '.options': ('Paint Mesh Cache Weights Options', 'PREFERENCES',
                         'Choose or create the cache group and open Tool Settings before painting'),
    APPEND: ('Save Appended PC2 Copy…', 'SEQ_STRIP_DUPLICATE',
             'Append the second selected mesh cache to the active cache in a new PC2 file'),
    APPEND + '.options': ('Append PC2 Samples', 'PREFERENCES', 'Choose a sample range from the second cache to append'),
    MERGE: ('Save Merged PC2 Copy…', 'SEQ_STRIP_DUPLICATE',
            'Combine two PC2 timelines without gaps. Average positions at shared sample times'),
    MERGE + '.options': ('Merge PC2 Samples', 'PREFERENCES',
                         'Choose the weight of the second cache at shared sample times'),
    TRIM: ('Save Trimmed PC2 Copy…', 'PREVIEW_RANGE',
           'Omit the current frame and shift later samples forward in a new PC2 file'),
    TRIM + '.options': ('Trim PC2 Samples', 'PREFERENCES', 'Choose a range of PC2 samples to omit from the copy'),
    FRAME_REPLACE: ('Save PC2 Copy with Replaced Frames…', 'ACTION_TWEAK',
                    'Replace the current sample with the second cache at the same time in a new PC2 file'),
    FRAME_REPLACE + '.options': ('Replace PC2 Samples', 'PREFERENCES',
                                 'Choose a range of matching PC2 samples to replace in the copy'),
    CREATE: ('Create Mesh Cache (PC2)…', 'FILE_NEW',
             'Sample the playback range on one mesh in local space. Only a new PC2 file can be created'),
    CREATE + '.options': ('PC2 Frame Range', 'PREFERENCES',
                          'Choose the integer frame range for a new local-space PC2 cache'),
    REPLACE: ('Reassign PC2 File…', 'FILE_FOLDER',
              'Choose an existing PC2 for the selected mesh cache. Both files stay unchanged'),
    REPLACE + '.options': ('Reassign PC2 Options', 'PREFERENCES',
                           'Choose whether to align cache timing with the PC2 header'),
    REFRESH: ('Request Archive Reload…', 'FILE_REFRESH',
              'Review local Alembic and USD archives used in this view layer. Request a reload without changing paths'),
    UNLINK: ('Detach Mesh Caches…', 'UNLINKED',
             'Review selected meshes. Detach cache sources in viewports and renders, keeping files and modifiers'),
    OPTIONS: ('Detach Mesh Cache Options', 'PREFERENCES',
              'Choose active or selected meshes and the cache modifier types to detach'),
}
ACTIONS = {key: dict(label=title, category='Cache',
                     section=('GPU Cache' if key == REFRESH else 'Geometry Cache',),
                     icon=icon, reason=description)
           for key, (title, icon, description) in _OVERRIDE.items()}
OPTION_ROWS = {key: row for (row, _), key in ROWS.items() if key.endswith('.options')}


def option(reference, key):
    child = reference.get('options') or {}
    if (key + '.options' in OPTION_ROWS and reference.get('kind') == 'item' and
            not reference.get('children') and child.get('kind') == 'item' and
            not child.get('children') and child.get('id') == reference['id'] + '.options' and
            ROWS.get((child['id'], child.get('maya_command'))) == key + '.options'):
        return key + '.options'
    return None
