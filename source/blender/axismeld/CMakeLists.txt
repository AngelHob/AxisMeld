# SPDX-FileCopyrightText: 2026 AxisMeld contributors
#
# SPDX-License-Identifier: GPL-2.0-or-later

set(INC
  PUBLIC .
)
set(INC_SYS
)
set(SRC
  intern/identity.cc
  intern/hotbox_menu.cc
  intern/uv_warp.cc
  intern/vertex_order.cc
  AXM_hotbox_menu.hh
  AXM_context_modeling.hh
  AXM_history_hold.hh
  AXM_hotbox_state.hh
  AXM_identity.hh
  AXM_transform_axis.hh
  AXM_uv_warp.hh
  AXM_vertex_order.hh
)
set(LIB
)

blender_add_lib(bf_axismeld "${SRC}" "${INC}" "${INC_SYS}" "${LIB}")
add_library(bf::axismeld ALIAS bf_axismeld)

if(WITH_GTESTS)
  set(menu_fixture "${CMAKE_CURRENT_BINARY_DIR}/hotbox_menu_fixture.hh")
  add_custom_command(
    OUTPUT ${menu_fixture}
    # A missing command rejects the whole snapshot. Report registry drift before building tests.
    COMMAND ${PYTHON_EXECUTABLE} -B ${CMAKE_SOURCE_DIR}/tools/axismeld/generate_modeling_allowlist.py --check
    COMMAND ${PYTHON_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/tests/hotbox_menu_fixture.py ${menu_fixture}
    DEPENDS
      tests/hotbox_menu_fixture.py
      ${CMAKE_SOURCE_DIR}/tools/axismeld/generate_modeling_allowlist.py
      ${CMAKE_SOURCE_DIR}/source/blender/editors/space_view3d/view3d_axismeld_modeling_commands.inc
      ${CMAKE_SOURCE_DIR}/source/blender/editors/space_view3d/view3d_axismeld_mask_rows.inc
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/mask_menu.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/hotbox_catalog.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/hotbox_runtime.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/context_hotbox.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/maya_menu_catalog.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/maya_menu_reference.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/tool_hotbox.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/history_hotbox.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/creation_hotbox.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/context_modeling_hotbox.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/object_modeling_hotbox.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/modeling_schema.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/modeling_registry.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/modeling_catalog.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/modeling_common.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/modeling_mesh.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/edit_keys.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/viewport_actions.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/menubar_actions.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/modeling_shapes.py
      ${CMAKE_SOURCE_DIR}/scripts/modules/axismeld/modeling_gaps.py
    VERBATIM
  )
  add_custom_target(axismeld_menu_fixture DEPENDS ${menu_fixture})
  list(APPEND INC ${CMAKE_CURRENT_BINARY_DIR})
  set(TEST_SRC
    tests/hotbox_menu_test.cc
    tests/hotbox_state_test.cc
    tests/identity_test.cc
    tests/transform_axis_test.cc
  )
  blender_add_test_suite_lib(axismeld "${TEST_SRC}" "${INC}" "${INC_SYS}" "bf::axismeld")
  if(WITH_TESTS_SINGLE_BINARY)
    add_dependencies(axismeld_tests axismeld_menu_fixture)
  else()
    add_dependencies(axismeld_hotbox_menu_test axismeld_menu_fixture)
  endif()
endif()
