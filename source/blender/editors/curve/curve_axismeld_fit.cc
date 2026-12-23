/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "curve_axismeld_fit.hh"
#include "BLI_array.hh"
#include "BLI_math_solvers.hh"
#include <algorithm>
#include <numbers>

namespace blender::axismeld {
bool fit_arc(
    Span<float3> points, const float3 &normal, float center_offset, bool flipped, CircularArc &arc)
{
  if (points.size() != 2 && points.size() != 3) {
    return false;
  }
  const float3 first = points[0];
  const float3 chord = points[points.size() - 1] - first;
  const float length = math::length(chord);
  if (!(length > 1e-6f && length < 1e8f)) {
    return false;
  }
  const float3 along = chord / length;
  const float3 left = math::cross(normal, along);
  const float half = length * 0.5f;
  float height = center_offset;
  bool complement = flipped;
  if (points.size() == 3) {
    const float3 middle = points[1] - first;
    const float x = math::dot(middle, along);
    const float y = math::dot(middle, left);
    if (!(std::abs(y) > length * 1e-5f)) {
      return false;
    }
    height = (x * (x - length) + y * y) / (2 * y);
    /* A positive sweep travels on the right-hand side of the directed chord. */
    complement = y > 0;
  }
  if (!(std::abs(height) <= length * 1000.0f)) {
    return false;
  }
  arc.center = first + chord * 0.5f + left * height;
  arc.radial = first - arc.center;
  arc.tangent = math::cross(normal, arc.radial);
  arc.sweep = 2 * std::atan2(half, height) - (complement ? 2 * std::numbers::pi_v<float> : 0);
  const float radius = math::length(arc.radial);
  return radius > 0 && radius < 1e8f && std::abs(arc.sweep) > 1e-5f &&
         math::length(arc.offset(arc.sweep) - arc.radial - chord) <= length * 0.001f;
}

/* One third of the natural cubic derivatives gives the two handle offsets on
 * either side of every edit point. The uniform system has natural ends and
 * continuity of the second derivative at every interior point. */
Vector<float3> ep_controls(const Span<float3> points)
{
  const int n = int(points.size());
  if (n < 2) {
    return {};
  }
  for (int i = 1; i < n; i++) {
    const float gap = math::distance(points[i], points[i - 1]);
    if (!(gap > 1e-6f && gap < 1e8f)) {
      return {};
    }
  }
  Array<float, 32> off(n, 1.0f);
  Array<float, 32> diag(n, 4.0f);
  diag[0] = diag[n - 1] = 2.0f;
  Array<float, 32> rhs(n);
  Array<float3, 32> handle(n);
  for (int axis = 0; axis < 3; axis++) {
    for (int i = 0; i < n; i++) {
      rhs[i] = points[std::min(i + 1, n - 1)][axis] - points[std::max(i - 1, 0)][axis];
    }
    if (!BLI_tridiagonal_solve(off.data(), diag.data(), off.data(), rhs.data(), rhs.data(), n)) {
      return {};
    }
    for (int i = 0; i < n; i++) {
      handle[i][axis] = rhs[i];
    }
  }
  Vector<float3> controls;
  controls.reserve(3 * n - 2);
  controls.append(points[0]);
  for (int i = 1; i < n; i++) {
    controls.append(points[i - 1] + handle[i - 1]);
    controls.append(points[i] - handle[i]);
    controls.append(points[i]);
  }
  return controls;
}

}  // namespace blender::axismeld
