# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Immutable Maya command metadata; Blender implementation lives in adapter.py."""
from dataclasses import dataclass
from types import MappingProxyType
from .tool_hotbox import CURRENT_TOOL_HOTBOX, ORIENTATIONS, TOOL_SETTINGS
from . import interaction_keys, manipulator_size, soft_selection
from .context_conversion_hotbox import CONVERSION_HOTBOX
from .creation_hotbox import CREATE_HOTBOX, PRIMITIVES, PLACEMENT, PLACEMENT_HINT
from .context_modeling_hotbox import MODEL_HOTBOX
from .object_modeling_hotbox import OBJECT_TOOLS, OBJECT_ACTION_COMMANDS, OBJECT_SURFACE_ACTIONS
from .modeling_registry import SPECS as MODELING_SPECS
from .viewport_actions import COMMANDS as PANEL_ACTIONS, PERSP_ORTHO, SCENE_LIGHTS, VIEW_BACK, VIEW_FORWARD
from .viewport_hud import COMMANDS as HUD_COMMANDS

PRESET_NAME = 'AxisMeld_Maya_2026'
_MENU_SET_KEYS = {'MODELING': 'F2', 'RIGGING': 'F3', 'ANIMATION': 'F4', 'FX': 'F5', 'RENDERING': 'F6'}
MENU_SET_COMMANDS = MappingProxyType({'view.menu_set_' + key.lower(): key for key in _MENU_SET_KEYS})
PANEL_DISPLAY_COMMANDS = frozenset({'view.maximize_panel', 'view.focus_panel'})
SHADING_KEYS = MappingProxyType({'view.material_preview': 'SIX', SCENE_LIGHTS: 'SEVEN'})
VIEW_STEP_KEYS = MappingProxyType({VIEW_BACK: 'LEFT_BRACKET', VIEW_FORWARD: 'RIGHT_BRACKET'})
VIEW_MODE_KEYS = MappingProxyType({**SHADING_KEYS, **VIEW_STEP_KEYS, PERSP_ORTHO: 'P',
                                   interaction_keys.VIEW_HOME: 'HOME'})
SOURCE_URL = ('https://help.autodesk.com/cloudhelp/2026/ENU/Maya-KeyboardShortcuts/files/'
              'GUID-30CACC9D-8FBE-4B85-8A8F-C5ADF32DDD4E.htm')


@dataclass(frozen=True)
class Command:
    id: str
    label: str
    key: str | None = None
    alt: bool = False
    ctrl: bool = False
    shift: bool = False
    oskey: bool = False
    status: str = 'adapted'
    difference: str = 'Uses Blender semantics; input lifecycle and context are verified separately.'


COMMANDS = MappingProxyType({command.id: command for command in (
    *(Command(key, label, difference=reason) for key, (_, label, reason) in HUD_COMMANDS.items()),
    *(Command(key, interaction_keys.marking_profile.MENU_LABELS[root],
              difference='Hold the assigned key and drag with the left mouse button to choose a direction.')
      for key, root in interaction_keys.PERSONAL.items()),
    Command(interaction_keys.WALK_TOOL, 'Walk Tool', 'X', alt=True,
            difference='Requires a single unlocked perspective view in Object Mode.'),
    *(Command(key, label, bracket, shift=True, difference=('Return from the original unsplit pane with the same layout.'
                                     if key == 'panel.previous_arrangement' else
                                     'Requires a previous merge in this unchanged, unlocked layout.'))
      for key, (bracket, label, _) in interaction_keys.ARRANGEMENTS.items()),
    *(Command(key, label, difference='Activate this tool and show its settings in the sidebar')
      for key, label in (
          ('transform.move.options', 'Move Tool Options'),
          ('transform.rotate.options', 'Rotate Tool Options'),
          ('transform.scale.options', 'Scale Tool Options'),
      )),
    *(Command(key, 'Cycle Bone Display' if key == interaction_keys.CYCLE_RIG else path[-1],
              'A' if key == interaction_keys.CYCLE_RIG else 'BACK_SLASH' if key == interaction_keys.CAMERA_FRAME
              else interaction_keys.PANEL_CHORDS.get(key, VIEW_MODE_KEYS.get(key)),
              ctrl=key in interaction_keys.PANEL_CHORDS, shift=key in interaction_keys.PANEL_CHORDS,
              alt=key in {PERSP_ORTHO, interaction_keys.CYCLE_RIG}, difference=reason)
      for key, (_, path, reason) in PANEL_ACTIONS.items()),
    *(Command(key, label, shortcut, alt=alt, shift=shift, difference=interaction_keys.viewport_time.HINT)
      for key, _rtc, _action, shortcut, alt, shift, label in interaction_keys.viewport_time.BINDINGS),
    *(Command(key, label, difference='Open the native Blender pie menu in this viewport.')
      for key, (_menu, label, _icon) in interaction_keys.viewport_time.PIES.items()),
    *(Command(key, 'Pick Walk ' + direction.title(), direction + '_ARROW',
              difference='Walk visible, selectable parents, children or siblings in view layer order.')
      for key, direction in interaction_keys.WALK.items()),
    Command(interaction_keys.repeat_pointer.KEY, 'Repeat Mesh Primitive at Pointer', 'G', shift=True,
            difference=interaction_keys.repeat_pointer.HINT),
    Command(interaction_keys.step_selected_key.PREVIOUS, 'Select Previous Key', 'COMMA', ctrl=True, alt=True,
            difference='Step from selected keys at one time in the open Graph Editor or Dope Sheet.'),
    Command(interaction_keys.step_selected_key.NEXT, 'Select Next Key', 'PERIOD', ctrl=True, alt=True,
            difference='Step from selected keys at one time in the open Graph Editor or Dope Sheet.'),
    Command(interaction_keys.ASSIGN_MATERIAL, 'Assign New Material', 'T', shift=True,
            difference='Choose a new material for selected meshes or selected faces.'),
    Command(interaction_keys.SEARCH, 'Menu Search...', 'F', ctrl=True,
            difference='Search menu commands in the current 3D viewport.'),
    Command('file.create_reference', 'Create Reference (Link)...', 'R', ctrl=True,
            difference='Open the Blender library selector in Object Mode.'),
    Command('window.main_menubar', 'Show Main Menubar', 'M', ctrl=True,
            difference='Toggle the main menu titles for the current Maya workspace.'),
    Command('window.pane_menubars', 'Show Pane Menubars', 'M', shift=True,
            difference='Toggle the menus above the viewport buttons in this window and its floating panels.'),
    Command('window.model_bars', 'Show Model Editor Icon Bars', 'M', ctrl=True, shift=True,
            difference='Toggle only the button row in the current workspace model views.'),
    Command('hotbox.display_rows', 'Hotbox Zones and Menu Rows', 'M', alt=True,
            difference='Show the existing menu rows without changing which rows are enabled.'),
    Command('file.import_svg', 'Import SVG…',
            difference='Use the registered SVG curve importer or Grease Pencil file selector'),
    Command('file.open', 'Open Scene',
            difference='Open Blender native file selection; no file is loaded before explicit confirmation.'),
    Command('file.save_as', 'Save Scene As',
            difference='Open Blender native Save As selection; no file is written before explicit confirmation.'),
    Command(CONVERSION_HOTBOX, 'Convert Selection Hotbox', 'RIGHTMOUSE', ctrl=True,
            difference='Maya polygon conversion menu; existing Blender adapters retain their mode restrictions.'),
    Command(CURRENT_TOOL_HOTBOX, 'Current Tool Hotbox', 'RIGHTMOUSE', ctrl=True, shift=True,
            difference='Open the active supported tool menu without changing the active tool.'),
    *(Command(identifier, identifier.replace('object.modeling_', '').replace('_', ' ').title(),
              difference=('Only the captured mesh or the single selected mesh is affected.'
                          if identifier in OBJECT_SURFACE_ACTIONS else
                          'Active Mesh modifier adaptation; options open without scene changes, confirmation owns one undo step.'))
      for identifier in sorted(OBJECT_ACTION_COMMANDS)),
    *(Command(identifier, 'Quad Draw' if identifier == 'tool.object_mesh_poly_build' else
              'Append to Polygon' if identifier == 'tool.object_mesh_append' else
              tool.replace('builtin.', '').replace('_', ' ').title(),
              difference='Enter native Mesh Edit Mode and activate a persistent tool; its next stroke owns geometry undo.')
      for identifier, tool in OBJECT_TOOLS.items()),
    *(Command(spec.id, spec.label, spec.key, alt=spec.alt, ctrl=spec.ctrl, shift=spec.shift,
              status=spec.classification, difference=spec.difference)
      for spec in MODELING_SPECS.values()),
    *(Command('mesh.create_' + name, label,
              difference=PLACEMENT_HINT if 'mesh.create_' + name in PLACEMENT else (
                          'Creates a native Blender primitive at the 3D Cursor with Blender dimensions, '
                          'Z-up and topology; Maya interactive placement is not reproduced.' +
                          (' Disc is a filled NGON circle.' if name == 'disc' else '')))
      for name, label, _direction, _operator, _properties in PRIMITIVES),
    Command('tool.empty_poly_build', 'Quad Draw on New Mesh',
            difference='Start Quad Draw on a new empty mesh'),
    Command('tool.empty_poly_build.options', 'Quad Draw on New Mesh Options',
            difference='Start Quad Draw on a new empty mesh and show Tool Settings'),
    Command(CREATE_HOTBOX, 'Empty Context Create Hotbox', 'RIGHTMOUSE', shift=True,
            difference='Object-only empty-selection creation menu; direct mouse entry requires empty pointer space.'),
    Command(MODEL_HOTBOX, 'Context Modeling Hotbox', 'RIGHTMOUSE', shift=True,
            difference='Context modeling on meshes or selected Bezier anchors and handles.'),
    *(Command(identifier, label,
              difference='Uses a persistent Blender selection tool; Paint is circle selection, not Maya brush semantics.')
      for identifier, label in (('selection.marquee', 'Marquee Select'),
                                 ('selection.lasso', 'Lasso Select'),
                                 ('selection.paint', 'Paint Selection'))),
    Command(interaction_keys.mask_menu.COMPONENT, 'Select Tool with Component Mask Menu', 'Q', shift=True,
            difference='Hold and press the left mouse button to pick an available component type.'),
    Command(interaction_keys.mask_menu.POLYGON, 'Select Tool with Polygon Mask Menu', 'Q', alt=True,
            difference='Hold and press the left mouse button for vertices, edges or faces. Clear component selection.'),
    Command('selection.clear', 'Clear Selection', 'D', alt=True,
            difference='Use native deselection for objects, mesh components, control points or bones in the current mode.'),
    *(Command(identifier, orientation.title(),
              difference='Blender per-tool transform orientation; Normal uses Blender selection normals and Gimbal uses Euler semantics.')
      for identifier, (_, orientation) in ORIENTATIONS.items()),
    Command(interaction_keys.ISOLATE_SELECTED, 'Isolate Current Selection', 'I', shift=True,
            difference='Isolate or reload selected objects or faces in this view. Clear the selection to leave isolation.'),
    Command(interaction_keys.displacement_preview.KEY, 'Toggle Displace Modifiers in Viewports', 'THREE', alt=True,
            difference='Invert each selected mesh Displace viewport switch. Saved on the object. Rendering is unchanged.'),
    Command(interaction_keys.CYCLE_BACKGROUND, 'Cycle Viewport Background Color', 'B', alt=True,
            difference='Cycle black, gray, light gray and the original background in this Solid or Wireframe view.'),
    Command(interaction_keys.RECENT_TOOL, 'Last Used Tool', 'Y',
            difference='Activate the recent built-in tool for this workspace and mode. Keep tool history separate from Repeat.'),
    Command(interaction_keys.VIRTUAL_TIME, 'Virtual Time Slider', 'K',
            difference='Hold the shortcut and middle-drag horizontally to scrub time. Esc restores the starting frame'),
    Command(interaction_keys.TOGGLE_PIVOT, 'Toggle Edit Pivot', 'INSERT',
            difference='Toggle pivot editing for one static mesh or selected mesh components.'),
    Command(manipulator_size.LARGER, 'Increase Manipulator Size', 'EQUAL',
            difference='Enlarge transform handles in this viewport only.'),
    Command(manipulator_size.SMALLER, 'Decrease Manipulator Size', 'MINUS',
            difference='Shrink transform handles in this viewport only.'),
    Command('tool.select', 'Select Tool', 'Q', difference='Native box select. Hold the Select Tool shortcut and press LMB for four directions. Marquee and Clear Selection are under Select.'),
    Command('transform.move', 'Move Tool', 'W', difference='Native Move tool with classic held-LMB menu; same-tool tap does not reset the active axis.'),
    Command('transform.rotate', 'Rotate Tool', 'E', difference='Native Rotate tool with classic held-LMB menu; same-tool tap does not reset the active axis.'),
    Command('transform.scale', 'Scale Tool', 'R', difference='Native Scale tool with classic held-LMB menu; global object-scale difference remains deferred.'),
    Command('context.component_hotbox', 'Active Mesh Component Hotbox', 'RIGHTMOUSE',
            difference='Context component menu with Object-mode pointer targeting; unsupported entries remain disabled.'),
    Command('mode.object', 'Object Mode',
            difference='Idempotently exits mesh Edit Mode on the active selected editable mesh.'),
    Command(soft_selection.TOGGLE, 'Soft Select', 'B', difference=soft_selection.COMMANDS[soft_selection.TOGGLE][1]),
    Command('transform.edit_pivot', 'Edit Pivot Position', 'D',
            difference='Hold and drag to move a static mesh origin or set the temporary pivot of selected mesh components.'),
    Command('selection.toggle_component', 'Object / Component', 'F8'),
    Command('selection.vertex_mode', 'Vertex', 'F9'),
    Command('selection.edge_mode', 'Edge', 'F10'),
    Command('selection.face_mode', 'Face', 'F11'),
    Command('view.swap_attribute_channel', 'Swap Attribute Editor and Channel Box', 'A', ctrl=True,
            difference='Uses the existing Properties editor and the 3D View Item sidebar.'),
    Command('selection.select_all', 'Select All', 'A', ctrl=True, shift=True,
            difference=('Blender selects eligible objects, mesh components, curve, surface or lattice points, '
                        'edit bones or pose bones. '
                        'Maya DAG/UFE rules are not reproduced.')),
    Command('selection.grow', 'Grow Selection', 'PERIOD', shift=True,
            difference=('Uses Blender native topology traversal; Maya '
                        'GrowPolygonSelectionRegion equivalence is not claimed.')),
    Command('selection.shrink', 'Shrink Selection', 'COMMA', shift=True,
            difference=('Uses Blender native topology traversal; Maya '
                        'ShrinkPolygonSelectionRegion equivalence is not claimed.')),
    Command('view.focus_selected', 'Frame Selected', 'F'),
    Command('view.frame_all', 'Frame All', 'A',
            difference='Keyboard release frames the view only when no A + LMB History Operations menu was posted; menu calls frame immediately.'),
    Command('view.orbit', 'Tumble', 'LEFTMOUSE', alt=True),
    Command('view.pan', 'Track', 'MIDDLEMOUSE', alt=True),
    Command('view.dolly', 'Dolly', 'RIGHTMOUSE', alt=True),
    Command('view.wireframe', 'Wireframe', 'FOUR'),
    Command('view.shaded', 'Shaded', 'FIVE'),
    Command('view.material_preview', 'Material Preview', SHADING_KEYS['view.material_preview'],
            difference='Use Eevee Material Preview without scene lights in this viewport.'),
    *(Command(identifier, ('FX' if key == 'FX' else key.title()) + ' Menu Set', _MENU_SET_KEYS[key],
              difference='Select the menu set for this session without changing the workspace or view.')
      for identifier, key in MENU_SET_COMMANDS.items()),
    Command('hotbox.open', 'View Hotbox', 'SPACE',
            difference='Hold for the hotbox and configurable center menus (Views by default). Tap to switch views in modeling modes unless disabled in Keymap preferences. Use Alt+V for playback.'),
    Command('view.maximize_panel', 'Maximize Panel', 'SPACE', shift=True,
            difference='Maximize the current 3D View area with its panels. Press again to restore.'),
    Command('view.focus_panel', 'Focus Panel', 'SPACE', ctrl=True,
            difference='Hide surrounding panels in the current 3D View without changing the OS window. Press again to restore.'),
    Command('view.toggle_quad', 'Toggle Single / Quad View',
            difference='Uses AxisMeld session view slots; hidden slots are not saved across restart.'),
    Command(TOOL_SETTINGS, 'Tool Settings',
            difference='Toggle the active transform tool settings in the current 3D View sidebar.'),
    Command('view.perspective', 'Perspective View',
            difference='Restores the current pane perspective history with Blender navigation semantics.'),
    Command('view.side', 'Side View',
            difference='Uses the AxisMeld right-side orthographic view.'),
    Command('view.front', 'Front View',
            difference='Uses the AxisMeld front orthographic view.'),
    Command('view.top', 'Top View',
            difference='Uses the AxisMeld top orthographic view.'),
    Command('view.left', 'Left View',
            difference='Uses the AxisMeld left orthographic view.'),
    Command('view.back', 'Back View',
            difference='Uses the AxisMeld back orthographic view.'),
    Command('view.bottom', 'Bottom View',
            difference='Uses the AxisMeld bottom orthographic view.'),
)})

# Inputs still reserved outside the regular command bindings.
RESERVED_KEYS = ('X', 'C', 'V', 'J', 'F12')


def baseline_bindings():
    return {key: {'type': command.key, 'value': 'PRESS', 'alt': command.alt,
                  'ctrl': command.ctrl, 'shift': command.shift, 'oskey': command.oskey}
            for key, command in COMMANDS.items() if command.key is not None}


# Maya redo and view navigation aliases from hotkeySetup.mel. Remapping or
# disabling the primary also removes these aliases. Native Screen Ctrl+Z/G stay native.
DEFAULT_ALIASES = {
    manipulator_size.LARGER: ({'type': 'EQUAL', 'value': 'PRESS', 'shift': True},),
    'edit.redo': ({'type': 'Y', 'value': 'PRESS', 'ctrl': True},),
    VIEW_BACK: ({'type': 'Z', 'value': 'PRESS', 'alt': True},),
    VIEW_FORWARD: ({'type': 'Y', 'value': 'PRESS', 'alt': True},),
}


def binding_events(bindings):
    """One input source for profile collision checks, keymaps and diagnostics."""
    defaults = baseline_bindings()
    for command, event in bindings.items():
        yield command, event
        if event is not None and event == defaults.get(command):
            for alias in DEFAULT_ALIASES.get(command, ()):
                event = {'ctrl': False, 'shift': False, 'alt': False, 'oskey': False} | alias
                # A saved primary chord can predate the secondary view shortcuts.
                if (command in VIEW_STEP_KEYS or command in interaction_keys.SIZE_KEYS) and event in bindings.values():
                    continue
                yield command, event
