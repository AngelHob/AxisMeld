/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <array>
#include <span>
#include <vector>

namespace blender::axismeld {

struct VertexOrderInput {
  static constexpr int max_vertices = 100000;
  static constexpr int max_faces = 200000;
  static constexpr int max_corners = 600000;

  int vertices = 0;
  std::array<int, 3> seed{};
  std::vector<int> offsets = {0};
  std::vector<int> corners;

  int face_count() const
  {
    return int(offsets.size()) - 1;
  }
  std::span<const int> face(const int index) const
  {
    return std::span(corners).subspan(offsets[index], offsets[index + 1] - offsets[index]);
  }
};

struct VertexOrderResult {
  /** Old vertex index to new index. Always empty on failure. */
  std::vector<int> rank;
  const char *error = nullptr;
};

VertexOrderResult reorder_vertices(const VertexOrderInput &input, bool allow_identity = false);
VertexOrderResult transfer_vertex_order(const VertexOrderInput &reference,
                                        const VertexOrderInput &target);

}  // namespace blender::axismeld
