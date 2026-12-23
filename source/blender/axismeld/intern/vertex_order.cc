/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "AXM_vertex_order.hh"

#include <algorithm>
#include <cstdint>
#include <unordered_map>
#include <utility>

namespace blender::axismeld {

namespace {
struct Side {
  int face;
  int corner;
};

using Sides = std::unordered_map<uint64_t, Side>;

uint64_t directed_edge(const int from, const int to)
{
  return (uint64_t(uint32_t(from)) << 32) | uint32_t(to);
}

bool identity(const std::vector<int> &rank)
{
  for (int i = 0; i < int(rank.size()); ++i) {
    if (rank[i] != i) {
      return false;
    }
  }
  return true;
}

const char *index_faces(const VertexOrderInput &input, Sides &sides)
{
  if (input.vertices < 3 || input.vertices > VertexOrderInput::max_vertices ||
      input.offsets.size() < 2 || input.offsets.size() > VertexOrderInput::max_faces + 1 ||
      input.corners.size() > VertexOrderInput::max_corners || input.offsets.front() != 0 ||
      input.offsets.back() != int(input.corners.size()))
  {
    return "Invalid vertex or face count";
  }
  const auto [a, b, c] = input.seed;
  if (std::min({a, b, c}) < 0 || std::max({a, b, c}) >= input.vertices || a == b || a == c ||
      b == c)
  {
    return "Enter three distinct vertex numbers on each mesh";
  }
  sides.reserve(input.corners.size());
  std::vector<int> last_face(input.vertices, -1);
  for (int f = 0; f < input.face_count(); ++f) {
    if (input.offsets[f + 1] < input.offsets[f] + 3 ||
        input.offsets[f + 1] > int(input.corners.size()))
    {
      return "Invalid vertex or face count";
    }
    const auto ring = input.face(f);
    for (int i = 0; i < int(ring.size()); ++i) {
      const int from = ring[i], to = ring[(i + 1) % ring.size()];
      if (from < 0 || from >= input.vertices) {
        return "Invalid vertex number";
      }
      if (last_face[from] == f) {
        return "Face repeats a vertex";
      }
      last_face[from] = f;
      if (!sides.emplace(directed_edge(from, to), Side{f, i}).second) {
        return "Ambiguous mesh winding";
      }
    }
  }
  return nullptr;
}

VertexOrderResult traverse(const VertexOrderInput &input, Sides &sides)
{
  if (const char *error = index_faces(input, sides)) {
    return {{}, error};
  }
  const auto [a, b, c] = input.seed;
  std::vector<Side> stack;
  int direction = 0;
  for (const int sign : {1, -1}) {
    const auto first = sides.find(sign > 0 ? directed_edge(a, b) : directed_edge(b, a));
    if (first == sides.end()) {
      continue;
    }
    const auto [face, corner] = first->second;
    const auto ring = input.face(face);
    const int size = int(ring.size()), base = corner + int(sign < 0);
    if (ring[(base + 2 * sign + size) % size] == c) {
      stack.push_back({face, base});
      direction = sign;
    }
  }
  if (stack.size() != 1) {
    return {{}, "Pick consecutive vertices along exactly one face"};
  }

  std::vector<bool> visited(input.face_count(), false);
  std::vector<int> rank(input.vertices, -1);
  int next = 0, visited_faces = 0;
  while (!stack.empty()) {
    const auto [face, corner] = stack.back();
    stack.pop_back();
    if (visited[face]) {
      continue;
    }
    visited[face] = true;
    ++visited_faces;
    const auto ring = input.face(face);
    const int n = int(ring.size());
    for (int step = 0; step < n; ++step) {
      const int index = ring[(corner + direction * step + n) % n];
      if (rank[index] == -1) {
        rank[index] = next++;
      }
    }
    /* Reverse push order keeps recursive depth-first order without depending on the call stack. */
    for (int step = n - 1; step >= 0; --step) {
      const int i = (corner + direction * step + n) % n;
      const int u = ring[i], v = ring[(i + direction + n) % n];
      const auto neighbor = sides.find(direction > 0 ? directed_edge(v, u) : directed_edge(u, v));
      if (neighbor != sides.end() && !visited[neighbor->second.face]) {
        stack.push_back({neighbor->second.face, neighbor->second.corner + int(direction < 0)});
      }
    }
  }
  if (visited_faces != input.face_count() || next != input.vertices) {
    return {{}, "Use one connected mesh shell"};
  }
  return {std::move(rank)};
}

/* Each directed side has exactly one face. A match must cover the entire ring,
 * never just its first edge. One global change in winding is permitted. */
bool matches_faces(const VertexOrderInput &reference,
                   const VertexOrderInput &target,
                   const Sides &ref_sides,
                   const std::vector<int> &mapped)
{
  std::vector<bool> used(reference.face_count(), false);
  int winding = 0;
  for (int f = 0; f < target.face_count(); ++f) {
    const auto ring = target.face(f);
    const int u = mapped[ring[0]], v = mapped[ring[1]], n = int(ring.size());
    int found = -1;
    for (const int sign : {1, -1}) {
      const auto match = ref_sides.find(sign > 0 ? directed_edge(u, v) : directed_edge(v, u));
      if (match == ref_sides.end()) {
        continue;
      }
      const auto [face, corner] = match->second;
      const auto ref = reference.face(face);
      if (ref.size() != ring.size()) {
        continue;
      }
      const int start = corner + int(sign < 0);
      int i = 2;
      for (; i < n && ref[(start + sign * i + n) % n] == mapped[ring[i]]; ++i) {
      }
      if (i == n) {
        if (found >= 0 || used[face] || (winding && winding != sign)) {
          return false;
        }
        winding = sign;
        found = face;
      }
    }
    if (found == -1) {
      return false;
    }
    used[found] = true;
  }
  return true;
}
}  // namespace

VertexOrderResult reorder_vertices(const VertexOrderInput &input, const bool allow_identity)
{
  Sides sides;
  auto result = traverse(input, sides);
  if (!result.error && !allow_identity && identity(result.rank)) {
    return {{}, "Vertices already have this order"};
  }
  return result;
}

VertexOrderResult transfer_vertex_order(const VertexOrderInput &reference,
                                        const VertexOrderInput &target)
{
  if (reference.vertices != target.vertices || reference.offsets.size() != target.offsets.size() ||
      reference.corners.size() != target.corners.size())
  {
    return {{}, "The selected triples do not match the full face topology"};
  }
  Sides ref_sides;
  auto ref = traverse(reference, ref_sides);
  if (ref.error) {
    return ref;
  }
  auto result = reorder_vertices(target, true);
  if (result.error) {
    return result;
  }
  std::vector<int> inverse(reference.vertices);
  for (int v = 0; v < reference.vertices; ++v) {
    inverse[ref.rank[v]] = v;
  }
  for (int &v : result.rank) {
    v = inverse[v];
  }
  if (!matches_faces(reference, target, ref_sides, result.rank)) {
    return {{}, "The selected triples do not match the full face topology"};
  }
  if (identity(result.rank)) {
    return {{}, "Target vertices already match the reference order"};
  }
  return result;
}

}  // namespace blender::axismeld
