# SPDX-FileCopyrightText: 2023 Blender Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

set(INC
  ../include
  ../uvedit
  ../../makesrna
  ../../python
  # RNA_prototypes.hh
  ${CMAKE_BINARY_DIR}/source/blender/makesrna
)

set(INC_SYS
)

set(SRC
  axismeld_isolate.cc
  editface.cc
  editmesh_add.cc
  editmesh_add_gizmo.cc
  editmesh_attribute.cc
  editmesh_automerge.cc
  editmesh_axismeld_merge.cc
  editmesh_axismeld_partition.cc
  editmesh_axismeld_slice.cc
  editmesh_axismeld_connect.cc
  editmesh_axismeld_extrude.cc
  editmesh_axismeld_loop.cc
  editmesh_axismeld_loop_distance.cc
  editmesh_axismeld_loop_offset.cc
  editmesh_axismeld_loop_path.cc
  editmesh_axismeld_topology.cc
  editmesh_axismeld_vertex_extrude.cc
  editmesh_axismeld_walk.cc
  editmesh_axismeld_shift_border.cc
  editmesh_axismeld_shift_region.cc
  editmesh_axismeld_weld.cc
  editmesh_axismeld_weld_path.cc
  editmesh_axismeld_weld_plan.cc
  editmesh_axismeld_weld_preview.cc
  editmesh_axismeld_weld_uv.cc
  editmesh_axismeld_face_bevel.cc
  editmesh_axismeld_mirror_faces.cc
  editmesh_bevel.cc
  editmesh_bisect.cc
  editmesh_circularize.cc
  editmesh_curve_edge_loops_between_selected.cc
  editmesh_extrude.cc
  editmesh_extrude_screw.cc
  editmesh_extrude_spin.cc
  editmesh_extrude_spin_gizmo.cc
  editmesh_flatten.cc
  editmesh_inset.cc
  editmesh_intersect.cc
  editmesh_knife.cc
  editmesh_knife_project.cc
  editmesh_loopcut.cc
  editmesh_normal_edit.cc
  editmesh_path.cc
  editmesh_polybuild.cc
  editmesh_preselect_edgering.cc
  editmesh_preselect_elem.cc
  editmesh_axismeld_modeling.cc
  editmesh_axismeld_modeling_ops.cc
  editmesh_relax_edge_loops.cc
  editmesh_rip.cc
  editmesh_rip_edge.cc
  editmesh_select.cc
  editmesh_select_similar.cc
  editmesh_set_sharpness_by_angle.cc
  editmesh_space_edge_loops_evenly.cc
  editmesh_fit_edge_loops_to_annotation.cc
  editmesh_tools.cc
  editmesh_undo.cc
  editmesh_utils.cc
  mesh_data.cc
  mesh_axismeld_join.cc
  mesh_axismeld_uniform_copy.cc
  mesh_axismeld_split_edges.cc
  mesh_join.cc
  mesh_mirror.cc
  mesh_ops.cc
  meshtools.cc

  editmesh_axismeld_complete.hh
  editmesh_axismeld_loop_distance.hh
  editmesh_axismeld_loop_offset.hh
  editmesh_axismeld_loop_path.hh
  editmesh_axismeld_modeling.hh
  editmesh_axismeld_partition.hh
  editmesh_axismeld_slice.hh
  editmesh_axismeld_topology.hh
  mesh_axismeld_join.hh
  mesh_axismeld_span.hh
  editmesh_axismeld_shift_border.hh
  editmesh_axismeld_shift_region.hh
  editmesh_axismeld_weld_path.hh
  editmesh_axismeld_weld_plan.hh
  editmesh_axismeld_weld_preview.hh
  editmesh_axismeld_weld_uv.hh
  mesh_intern.hh
)

set(LIB
  PRIVATE bf::animrig
  PRIVATE bf::blenfont
  PRIVATE bf::blenkernel
  PRIVATE bf::blenlib
  PRIVATE bf::blentranslation
  PRIVATE bf::bmesh
  PRIVATE bf::depsgraph
  PRIVATE bf::dna
  PRIVATE bf::draw
  PRIVATE bf::functions
  PRIVATE bf::geometry
  PRIVATE bf::gpu
  PRIVATE bf::imbuf
  PRIVATE bf::intern::clog
  PRIVATE bf::intern::guardedalloc
  PRIVATE bf::render
  PRIVATE bf::windowmanager
  PRIVATE extern_pmp
)

if(WITH_FREESTYLE)
  add_definitions(-DWITH_FREESTYLE)
endif()

if(WITH_BULLET)
  add_definitions(-DWITH_BULLET)
endif()

if(WITH_PYTHON)
  add_definitions(-DWITH_PYTHON)
endif()

if(WITH_GMP)
  add_definitions(-DWITH_GMP)
endif()

blender_add_lib(bf_editor_mesh "${SRC}" "${INC}" "${INC_SYS}" "${LIB}")

# RNA_prototypes.hh
add_dependencies(bf_editor_mesh bf_rna)

if(WITH_GTESTS)
  blender_add_test_suite_lib(editor_isolate
    "tests/axismeld_isolate_test.cc" "${INC}" "${INC_SYS}" "${LIB};bf_editor_mesh")
endif()
