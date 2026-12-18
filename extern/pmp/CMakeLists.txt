# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

# pmp-library df26b0dba36ffb9f9517945aa2033b03441c9176 (MIT).
# Deliberately avoid upstream optional targets and the bundled Eigen.
set(SRC
  axismeld_uniform.cc
  axismeld_uniform.hh
  src/pmp/algorithms/barycentric_coordinates.h
  src/pmp/algorithms/curvature.cpp
  src/pmp/algorithms/curvature.h
  src/pmp/algorithms/differential_geometry.cpp
  src/pmp/algorithms/differential_geometry.h
  src/pmp/algorithms/distance_point_triangle.cpp
  src/pmp/algorithms/distance_point_triangle.h
  src/pmp/algorithms/laplace.cpp
  src/pmp/algorithms/laplace.h
  src/pmp/algorithms/normals.cpp
  src/pmp/algorithms/normals.h
  src/pmp/algorithms/numerics.cpp
  src/pmp/algorithms/numerics.h
  src/pmp/algorithms/remeshing.cpp
  src/pmp/algorithms/remeshing.h
  src/pmp/bounding_box.h
  src/pmp/exceptions.h
  src/pmp/mat_vec.h
  src/pmp/properties.h
  src/pmp/surface_mesh.cpp
  src/pmp/surface_mesh.h
  src/pmp/types.h
)

add_library(extern_pmp STATIC ${SRC})
set_target_properties(extern_pmp PROPERTIES
  UNITY_BUILD OFF
  POSITION_INDEPENDENT_CODE ON
  VS_GLOBAL_VcpkgEnabled OFF
)
target_include_directories(extern_pmp PUBLIC . PRIVATE src)
target_link_libraries(extern_pmp PRIVATE bf::dependencies::eigen)
target_compile_features(extern_pmp PRIVATE cxx_std_20)
if(MSVC)
  target_compile_options(extern_pmp PRIVATE /EHsc /fp:precise /bigobj)
else()
  target_compile_options(extern_pmp PRIVATE -fexceptions -fno-fast-math)
endif()
