/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "axismeld_uniform.hh"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <map>
#include <new>
#include <set>
#include <utility>

#include "pmp/algorithms/remeshing.h"
#include "pmp/exceptions.h"

namespace axismeld::pmp_bridge {
namespace {

using Edge = std::pair<int, int>;
struct Surface {
  /* Boundary points must remain exactly where they were, in the same directed loops. */
  std::map<Point, Point> boundary;
  int euler = 0;
};

constexpr std::size_t max_input_points = 50000;
constexpr std::size_t max_input_faces = 80000;
constexpr std::size_t max_output_points = 150000;
constexpr std::size_t max_output_faces = 250000;

/* Validate before entering PMP, and independently on the exported float geometry. */
Status inspect(const std::vector<Point> &points,
               const std::vector<Triangle> &triangles,
               const double target,
               const bool input,
               Surface &surface)
{
  const Status invalid = input ? Status::InvalidInput : Status::InvalidResult;
  const int n = int(points.size());
  if (n == 0 || triangles.empty()) {
    return invalid;
  }
  std::set<Point> unique;
  for (const Point &p : points) {
    if (!std::isfinite(p[0]) || !std::isfinite(p[1]) || !std::isfinite(p[2]) ||
        !unique.insert(p).second)
    {
      return invalid;
    }
  }

  /* (center, first neighbor) -> next neighbor around this vertex.
   * Repeated directed half-edges imply inconsistent winding or a third incident face. */
  std::map<Edge, int> fan;
  std::vector<int> first(n, -1), degree(n, 0);
  std::set<Triangle> faces;
  double area = 0.0, cost = 0.0;
  for (const Triangle &tri : triangles) {
    Triangle sorted = tri;
    std::sort(sorted.begin(), sorted.end());
    if (sorted[0] < 0 || sorted[2] >= n || sorted[0] == sorted[1] || sorted[1] == sorted[2] ||
        !faces.insert(sorted).second)
    {
      return invalid;
    }

    double delta[3][3];
    double longest_squared = 0.0;
    for (int i = 0; i < 3; i++) {
      const int a = tri[i], b = tri[(i + 1) % 3];
      if (!fan.emplace(Edge{a, b}, tri[(i + 2) % 3]).second) {
        return invalid;
      }
      if (++degree[a] > 256) {
        return Status::LimitExceeded;
      }
      first[a] = b;
      double squared = 0.0;
      for (int j = 0; j < 3; j++) {
        const double d = (double(points[b][j]) - points[a][j]) / target;
        delta[i][j] = d;
        squared += d * d;
      }
      if (squared <= 1e-10) {
        return invalid;
      }
      longest_squared = std::max(longest_squared, squared);
      cost += squared;
    }
    const auto &u = delta[0];
    const auto &v = delta[1];
    const double twice_area = std::hypot(u[1] * v[2] - u[2] * v[1],
                                         u[2] * v[0] - u[0] * v[2],
                                         u[0] * v[1] - u[1] * v[0]);
    if (twice_area <= longest_squared * 1e-6) {
      return invalid;
    }
    area += twice_area * 0.5;
    if (input && (longest_squared > 64.0 || area > 80000.0 || cost > 900000.0)) {
      return Status::LimitExceeded;
    }
  }

  std::vector<bool> open(n, false);
  for (const auto &entry : fan) {
    const auto [a, b] = entry.first;
    if (!fan.contains({b, a})) {
      if (open[a]) {
        return invalid;
      }
      open[a] = true;
      first[a] = b;
      surface.boundary.emplace(points[a], points[b]);
    }
  }

  /* A single fan per vertex is necessary even if every edge passed the incidence check.
   * Traverse all triangle cycles from one seed to reject disconnected projection targets. */
  std::vector<bool> seen(n, false);
  std::vector<int> queue{0};
  seen[0] = true;
  for (std::size_t i = 0; i < queue.size(); i++) {
    const int a = queue[i];
    int b = first[a];
    if (b < 0) {
      return invalid;
    }
    for (int count = 0; count < degree[a]; count++) {
      auto it = fan.find({a, b});
      if (it == fan.end() || (count && b == first[a])) {
        return invalid;
      }
      if (!seen[b]) {
        seen[b] = true;
        queue.push_back(b);
      }
      b = it->second;
    }
    if (open[a] ? fan.contains({a, b}) : b != first[a]) {
      return invalid;
    }
  }
  if (queue.size() != points.size() || (input && surface.boundary.size() == points.size())) {
    return invalid;
  }
  surface.euler = n - int((fan.size() + surface.boundary.size()) / 2) + int(faces.size());
  return Status::Success;
}

}  // namespace

Status remesh(const std::vector<Point> &points,
              const std::vector<Triangle> &triangles,
              const float target_length,
              const unsigned int iterations,
              std::vector<Point> &output_points,
              std::vector<Triangle> &output_triangles) noexcept
{
  if (points.size() > max_input_points || triangles.size() > max_input_faces || iterations > 5) {
    return Status::LimitExceeded;
  }
  if (&points == &output_points || &triangles == &output_triangles || iterations == 0 ||
      !std::isfinite(target_length) || target_length <= 0.0f)
  {
    return Status::InvalidInput;
  }
  bool building = true;
  try {
    Surface before;
    const Status check = inspect(points, triangles, target_length, true, before);
    if (check != Status::Success) {
      return check;
    }

    /* A power of two is reversible even for an unmoved boundary at non-unit scale. */
    int exponent;
    const float length = std::frexp(target_length, &exponent);
    pmp::SurfaceMesh mesh;
    mesh.reserve(points.size(), triangles.size() * 3, triangles.size());
    auto selected = mesh.add_vertex_property<bool>("v:selected", false);
    for (const Point &p : points) {
      pmp::Point q;
      for (int j = 0; j < 3; j++) {
        q[j] = std::ldexp(p[j], -exponent);
        if (std::abs(q[j]) > 8192.0f || std::ldexp(q[j], exponent) != p[j]) {
          return Status::LimitExceeded;
        }
      }
      const auto vertex = mesh.add_vertex(q);
      selected[vertex] = !before.boundary.contains(p);
    }
    for (const Triangle &t : triangles) {
      mesh.add_triangle(pmp::Vertex(t[0]), pmp::Vertex(t[1]), pmp::Vertex(t[2]));
    }
    for (const auto v : mesh.vertices()) {
      if (mesh.is_isolated(v) || !mesh.is_manifold(v)) {
        return Status::InvalidInput;
      }
    }
    building = false;
    pmp::uniform_remeshing(mesh, length, iterations, true);

    if (mesh.n_vertices() > max_output_points || mesh.n_faces() > max_output_faces) {
      return Status::LimitExceeded;
    }
    if (mesh.vertices_size() != mesh.n_vertices() || !mesh.is_triangle_mesh()) {
      return Status::InvalidResult;
    }
    std::vector<Point> vertices;
    std::vector<Triangle> faces;
    vertices.reserve(mesh.n_vertices());
    faces.reserve(mesh.n_faces());
    for (const auto v : mesh.vertices()) {
      const auto &p = mesh.position(v);
      vertices.push_back({std::ldexp(p[0], exponent),
                          std::ldexp(p[1], exponent),
                          std::ldexp(p[2], exponent)});
    }
    for (const auto f : mesh.faces()) {
      Triangle tri{};
      int i = 0;
      for (const auto v : mesh.vertices(f)) {
        if (i >= 3 || v.idx() >= vertices.size()) {
          return Status::InvalidResult;
        }
        tri[i++] = int(v.idx());
      }
      if (i != 3) {
        return Status::InvalidResult;
      }
      faces.push_back(tri);
    }
    Surface after;
    const Status result = inspect(vertices, faces, target_length, false, after);
    if (result != Status::Success) {
      return result;
    }
    if (before.euler != after.euler || before.boundary != after.boundary) {
      return Status::InvalidResult;
    }
    output_points.swap(vertices);
    output_triangles.swap(faces);
    return Status::Success;
  }
  catch (const pmp::AllocationException &) {
    return Status::LimitExceeded;
  }
  catch (const std::bad_alloc &) {
    return Status::LimitExceeded;
  }
  catch (const pmp::TopologyException &) {
    return building ? Status::InvalidInput : Status::InvalidResult;
  }
  catch (const pmp::InvalidInputException &) {
    return building ? Status::InvalidInput : Status::InvalidResult;
  }
  catch (...) {
    return Status::Failed;
  }
}

}  // namespace axismeld::pmp_bridge
