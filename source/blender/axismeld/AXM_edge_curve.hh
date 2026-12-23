/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <unordered_map>
#include <vector>

#include "BLI_math_matrix.hh"
#include "bmesh.hh"

namespace blender::axismeld {

/* Preserve edge-iteration and endpoint order, including orientation of closed rings.
 * Each signed path count precedes its XYZ coordinates. Negative means cyclic. */
inline std::vector<float> edge_curve_paths(const BMesh &bm, const float3x3 &linear)
{
  if (bm.totedgesel <= 0 || bm.totedgesel > 32768) {
    return {};
  }
  struct Vertex {
    float3 co;
    int neighbors[2] = {-1, -1};
    int degree = 0;
    bool visited = false;
  };
  std::vector<Vertex> vertices;
  std::unordered_map<const BMVert *, int> index;
  BMIter iter;
  BMEdge *e;
  // BM_iter_new takes a mutable pointer even for read-only traversal.
  BM_ITER_MESH (e, &iter, const_cast<BMesh *>(&bm), BM_EDGES_OF_MESH) {
    if (!BM_elem_flag_test(e, BM_ELEM_SELECT)) {
      continue;
    }
    if (BM_elem_flag_test(e, BM_ELEM_HIDDEN) || BM_elem_flag_test(e->v1, BM_ELEM_HIDDEN) ||
        BM_elem_flag_test(e->v2, BM_ELEM_HIDDEN))
    {
      return {};
    }
    for (const BMVert *v : {e->v1, e->v2}) {
      if (index.emplace(v, int(vertices.size())).second) {
        const float3 co = linear * float3(v->co);
        if (!std::isfinite(co.x) || !std::isfinite(co.y) || !std::isfinite(co.z)) {
          return {};
        }
        vertices.push_back({co});
      }
    }
    const int first = index.at(e->v1), second = index.at(e->v2);
    Vertex &a = vertices[first], &b = vertices[second];
    if (a.co == b.co || a.degree == 2 || b.degree == 2 || a.neighbors[0] == second) {
      return {};
    }
    a.neighbors[a.degree++] = second;
    b.neighbors[b.degree++] = first;
  }
  std::vector<float> output;
  output.reserve(vertices.size() * 3 + 256);
  int paths = 0;
  for (const int degree : {1, 2}) {
    for (int start = 0; start < int(vertices.size()); start++) {
      if (vertices[start].visited || vertices[start].degree != degree) {
        continue;
      }
      if (++paths > 256) {
        return {};
      }
      const size_t offset = output.size();
      output.push_back(0);
      int current = start, previous = -1, length = 0;
      while (current != -1 && !vertices[current].visited) {
        Vertex &v = vertices[current];
        v.visited = true;
        output.insert(output.end(), {v.co.x, v.co.y, v.co.z});
        length++;
        const int next = v.neighbors[v.neighbors[0] == previous ? 1 : 0];
        previous = current;
        current = next;
      }
      if ((current != -1 && current != start) || length < (current == start ? 3 : 2)) {
        return {};
      }
      output[offset] = float(current == start ? -length : length);
    }
  }
  return output;
}

}  // namespace blender::axismeld
