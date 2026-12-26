# SPDX-FileCopyrightText: 2023 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

set(INC
  ../asset
  ../include
  ../../makesrna
  ../../modifiers
  ../../../../intern/mantaflow/extern

  # RNA_prototypes.hh
  ${CMAKE_BINARY_DIR}/source/blender/makesrna
)

set(INC_SYS
)

set(SRC
  drawobject.cc
  space_view3d.cc
  view3d_axismeld_camera_visibility.cc
  view3d_axismeld_components.cc
  view3d_axismeld_control_walk.cc
  view3d_axismeld_copy_intern.hh
  view3d_axismeld_drag.cc
  view3d_axismeld_masked_copy.cc
  view3d_axismeld_hotbox.cc
  view3d_axismeld_hotbox_draw.cc
  view3d_axismeld_hotbox_icons.cc
  view3d_axismeld_hotbox_model.cc
  view3d_axismeld_hotbox_release.cc
  view3d_axismeld_mesh_menus.cc
  view3d_axismeld_preselection.cc
  view3d_axismeld_soft_profile.cc
  view3d_axismeld_soft_profile.hh
  view3d_axismeld_soft_selection.cc
  view3d_axismeld_component_axes.cc
  view3d_axismeld_component_pivot.cc
  view3d_axismeld_pivot.cc
  view3d_axismeld_views.cc
  view3d_buttons.cc
  view3d_camera_control.cc
  view3d_context.cc
  view3d_cursor_snap.cc
  view3d_draw.cc
  view3d_dropboxes.cc
  view3d_edit.cc
  view3d_gizmo_armature.cc
  view3d_gizmo_camera.cc
  view3d_gizmo_empty.cc
  view3d_gizmo_forcefield.cc
  view3d_gizmo_geometry_nodes.cc
  view3d_gizmo_light.cc
  view3d_gizmo_navigate.cc
  view3d_gizmo_navigate_type.cc
  view3d_gizmo_preselect.cc
  view3d_gizmo_preselect_type.cc
  view3d_gizmo_ruler.cc
  view3d_curve_measure.cc
  view3d_gizmo_tool_generic.cc
  view3d_header.cc
  view3d_iterators.cc
  view3d_navigate.cc
  view3d_navigate_fly.cc
  view3d_navigate_smoothview.cc
  view3d_navigate_view_all.cc
  view3d_navigate_view_axis.cc
  view3d_navigate_view_camera.cc
  view3d_navigate_view_center_cursor.cc
  view3d_navigate_view_center_pick.cc
  view3d_navigate_view_dolly.cc
  view3d_navigate_view_move.cc
  view3d_navigate_view_ndof.cc
  view3d_navigate_view_orbit.cc
  view3d_navigate_view_pan.cc
  view3d_navigate_view_roll.cc
  view3d_navigate_view_rotate.cc
  view3d_navigate_view_zoom.cc
  view3d_navigate_walk.cc
  view3d_navigate_zoom_border.cc
  view3d_ops.cc
  view3d_placement.cc
  view3d_project.cc
  view3d_select.cc
  view3d_snap.cc
  view3d_utils.cc
  view3d_view.cc
  view3d_vr_location_scouting.cc

  view3d_intern.hh
  view3d_axismeld.hh
  view3d_axismeld_drag.hh
  view3d_axismeld_hotbox_drag.hh
  view3d_axismeld_hotbox_internal.hh
  view3d_axismeld_hotbox_icons.hh
  view3d_axismeld_mesh_menus.hh
  view3d_navigate.hh
)

set(LIB
  PRIVATE bf::axismeld
  PRIVATE bf::animrig
  PRIVATE bf::asset_system
  PRIVATE bf::blenfont
  PRIVATE bf::blenkernel
  PRIVATE bf::blenlib
  PRIVATE bf::blenloader
  PRIVATE bf::blentranslation
  PRIVATE bf::bmesh
  PRIVATE bf::depsgraph
  PRIVATE bf::dna
  PRIVATE bf::draw
  bf_editor_curves
  bf_editor_lattice
  bf_editor_mesh
  PRIVATE bf::functions
  PRIVATE bf::gpu
  PRIVATE bf::imbuf
  PRIVATE bf::intern::guardedalloc
  PRIVATE bf::nodes
  PRIVATE bf::render
  PRIVATE bf::windowmanager
)

if(WITH_PYTHON)
  list(APPEND INC ../../python)
  add_definitions(-DWITH_PYTHON)
endif()

if(WITH_FREESTYLE)
  add_definitions(-DWITH_FREESTYLE)
endif()

if(WITH_XR_OPENXR)
  add_definitions(-DWITH_XR_OPENXR)

  list(APPEND INC
    ../../windowmanager/xr/
  )
endif()

if(WITH_INPUT_IME)
  add_definitions(-DWITH_INPUT_IME)
endif()

# The Win32 capture bridge calls GHOST_IWindow, whose vtable depends on Vulkan.
# Match GHOST and the window manager even when the active context is OpenGL.
if(WIN32 AND WITH_VULKAN_BACKEND)
  set_property(SOURCE view3d_axismeld_hotbox.cc APPEND PROPERTY COMPILE_DEFINITIONS WITH_VULKAN_BACKEND)
endif()

blender_add_lib(bf_editor_space_view3d "${SRC}" "${INC}" "${INC_SYS}" "${LIB}")

# RNA_prototypes.hh
add_dependencies(bf_editor_space_view3d bf_rna)

if(WITH_GTESTS)
  blender_add_test_suite_lib(editor_masked_copy
    "tests/axismeld_masked_copy_test.cc"
    "${CMAKE_CURRENT_SOURCE_DIR}" "" "bf::blenlib;bf::intern::guardedalloc")
  blender_add_test_suite_lib(editor_hotbox_icons
    "tests/hotbox_icons_test.cc"
    ".;../include;../../axismeld;${CMAKE_BINARY_DIR}/source/blender/axismeld"
    "" "bf::blenlib"
    "view3d_axismeld_hotbox_icons.cc")
  if(WITH_TESTS_SINGLE_BINARY)
    add_dependencies(editor_hotbox_icons_tests axismeld_menu_fixture)
  else()
    add_dependencies(editor_hotbox_icons_hotbox_icons_test axismeld_menu_fixture)
  endif()
  blender_add_test_suite_lib(editor_hotbox
    "tests/hotbox_model_test.cc"
    "../../axismeld;${CMAKE_BINARY_DIR}/source/blender/axismeld" "" "bf::blenlib;bf::axismeld;bf::intern::guardedalloc"
    "view3d_axismeld_hotbox_model.cc")
  if(WITH_TESTS_SINGLE_BINARY)
    add_dependencies(editor_hotbox_tests axismeld_menu_fixture)
  else()
    add_dependencies(editor_hotbox_hotbox_model_test axismeld_menu_fixture)
  endif()
endif()
