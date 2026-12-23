/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <algorithm>
#include <cmath>
#include <vector>
#include "BLI_math_geom_c.hh"
#include "BLI_math_vector.hh"
#include "BLI_span.hh"
#include "BKE_attribute_filter.hh"
#include "BKE_curves.hh"
#include "../geometry/GEO_fillet_curves.hh"

namespace blender::axismeld {

inline bool finite_point(const float3 &p)
{
  return std::isfinite(p.x) && std::isfinite(p.y) && std::isfinite(p.z);
}

/* Two open polylines in world space. Reject endpoints, duplicates and ambiguity
 * instead of arbitrarily selecting one crossing for a destructive-looking cut. */
inline std::vector<float> poly_crossing(const Span<float> a, const Span<float> b)
{
  for (const auto line : {a, b}) {
    if (line.size() < 6 || line.size() > 195 || line.size() % 3) {
      return {};
    }
    for (int i = 3; i < line.size(); i += 3) {
      const float length = math::distance(float3(line.data() + i), float3(line.data() + i - 3));
      if (!(length > 0) || !std::isfinite(length)) {
        return {-1};
      }
    }
  }
  std::vector<float> result;
  for (int i = 0; i + 3 < a.size(); i += 3) {
    const float3 start(a.data() + i), end(a.data() + i + 3);
    const float ab = math::distance(start, end);
    for (int j = 0; j + 3 < b.size(); j += 3) {
      const float3 c(b.data() + j), d(b.data() + j + 3);
      const float cd = math::distance(c, d);
      const float eps = 1e-6f * std::min({ab, cd, 10.0f});
      bool separate = false;
      for (int k = 0; k < 3; k++) {
        separate |= std::max(std::min(start[k], end[k]), std::min(c[k], d[k])) >
                    std::min(std::max(start[k], end[k]), std::max(c[k], d[k])) + eps;
      }
      if (separate) {
        continue;
      }
      const float scale = std::max(ab, cd);
      const float3 zero(0.0f), u = (end - start) / scale, v = (c - start) / scale,
                   w = (d - start) / scale;
      float3 hit_a, hit_b, p, q;
      if (math::length(math::cross(math::normalize(u), math::normalize(w - v))) < 1e-4f) {
        return {-1};
      }
      const int type = isect_line_line_v3(zero, u, v, w, hit_a, hit_b);
      if (type == 0) {
        return {-1};
      }
      if (type == 1) {
        closest_to_line_v3(hit_b, hit_a, v, w);
      }
      const float s = closest_to_line_v3(p, hit_a, zero, u);
      const float t = closest_to_line_v3(q, hit_b, v, w);
      const float distance = math::distance(p, q) * scale;
      if (!std::isfinite(s) || !std::isfinite(t) || !std::isfinite(distance)) {
        return {-1};
      }
      const float interior = std::min({s, t, 1 - s, 1 - t});
      if (distance > eps || interior < -1e-6f) {
        continue;
      }
      const float3 left = math::interpolate(start, end, s), right = math::interpolate(c, d, t);
      const float3 mid = (left + right) * 0.5f;
      if (!result.empty() || interior <= 1e-6f || math::distance(left, right) > eps ||
          !finite_point(mid) || mid == start || mid == end || mid == c || mid == d)
      {
        return {-1};
      }
      result = {mid.x, mid.y, mid.z, float(i / 3), s, float(j / 3), t, eps};
    }
  }
  return result;
}

inline std::vector<float> fillet_segments(const float3 &a, const float3 &b, const float radius)
{
  if (!finite_point(a) || !finite_point(b) || !std::isfinite(radius) || radius <= 0 ||
      !(math::length(math::cross(math::normalize(a), math::normalize(b))) > 1e-4f))
  {
    return {};
  }
  bke::CurvesGeometry src(3, 1);
  src.offsets_for_write()[0] = 0;
  src.offsets_for_write()[1] = 3;
  src.fill_curve_types(CURVE_TYPE_BEZIER);
  auto positions = src.positions_for_write();
  positions[0] = a;
  positions[1] = float3(0.0f);
  positions[2] = b;
  src.handle_types_left_for_write().fill(BEZIER_HANDLE_VECTOR);
  src.handle_types_right_for_write().fill(BEZIER_HANDLE_VECTOR);
  src.handle_positions_left_for_write().fill(float3(0.0f));
  src.handle_positions_right_for_write().fill(float3(0.0f));
  src.calculate_bezier_auto_handles();
  const auto arc = geometry::fillet_curves_bezier(
      src, IndexMask(src.curves_range()), VArray<float>::from_single(radius, 3), false, {});
  if (arc.points_num() != 4 || !arc.handle_positions_left() || !arc.handle_positions_right()) {
    return {};
  }
  const auto co = arc.positions(), left = *arc.handle_positions_left(), right = *arc.handle_positions_right();
  if (co[1] == co[2]) {
    return {};
  }
  std::vector<float> result;
  for (const int i : {1, 2}) {
    const float3 end = i == 1 ? a : b, handle = i == 1 ? right[i] : left[i];
    const float3 unit = math::normalize(end);
    const float length = math::length(end), eps = length * 1e-6f;
    if (!(math::distance(co[i == 1 ? 0 : 3], end) <= eps &&
          math::length(math::cross(co[i], unit)) <= eps && math::dot(co[i], unit) > eps &&
          math::dot(co[i], unit) < length - eps &&
          math::dot(math::normalize(handle - co[i]), unit) <= -0.99999f))
    {
      return {};
    }
    for (const float3 p : {co[i], left[i], right[i]}) {
      if (!finite_point(p)) {
        return {};
      }
      result.insert(result.end(), {p.x, p.y, p.z});
    }
  }
  return result;
}

/* Eight rational controls per section, ordered as the native circle primitive. */
inline std::vector<float> stroke_tube(const Span<float> xyz, const float radius)
{
  if (xyz.size() < 6 || xyz.size() > 6144 || xyz.size() % 3 || !std::isfinite(radius)) {
    return {};
  }
  float tol = 1e-7f;
  for (const float f : xyz) {
    if (!std::isfinite(f)) {
      return {};
    }
    tol = std::max(tol, std::abs(f) * 1e-6f);
  }
  const int n = int(xyz.size() / 3);
  const auto point = [&](int i) { return float3(xyz.data() + 3 * i); };
  if (radius <= tol || math::distance(point(0), point(n - 1)) <= tol) {
    return {};
  }
  std::vector<float> out(8 * n * 4);
  float3 normal, incoming;
  float previous_reach = 0.0f, previous_length = 0.0f;
  constexpr int offsets[8][2] = {{0,-1},{-1,-1},{-1,0},{-1,1},{0,1},{1,1},{1,0},{1,-1}};
  for (int i = 0; i < n; ++i) {
    const float3 delta = i + 1 < n ? point(i + 1) - point(i) : incoming;
    const float length = math::length(delta);
    if (!std::isfinite(length) || (i + 1 < n && length <= tol)) {
      return {};
    }
    const float3 outgoing = i + 1 < n ? delta / length : incoming;
    if (i == 0) {
      incoming = outgoing;
      const float3 lateral = math::cross(incoming, float3(0, 0, 1));
      normal = math::length(lateral) < 1e-7f ? float3(-1, 0, 0) : math::normalize(lateral);
    }
    const float3 bisector = incoming + outgoing;
    const float denom = math::dot(incoming, bisector);
    if (denom < 0.01f) {
      return {};
    }
    const float reach = radius * math::length(math::cross(incoming, outgoing)) / denom;
    if (i && previous_reach + reach + tol >= previous_length) {
      return {};
    }
    const float3 side = math::normalize(math::cross(incoming, normal));
    for (int j = 0; j < 8; j++) {
      const float3 offset = (normal * float(offsets[j][0]) + side * float(offsets[j][1])) * radius;
      const float3 co = point(i) + (offset - incoming * (math::dot(offset, bisector) / denom));
      if (!finite_point(co)) {
        return {};
      }
      const int index = (j * n + i) * 4;
      out[index] = co.x;
      out[index + 1] = co.y;
      out[index + 2] = co.z;
      out[index + 3] = (j % 2) ? 0.7071067811865475f : 1.0f;
    }
    // Parallel transport in the two-tangent plane. No trigonometric conversion.
    normal -= bisector * (math::dot(normal, outgoing) / denom);
    normal = math::normalize(normal - outgoing * math::dot(normal, outgoing));
    incoming = outgoing;
    previous_reach = reach;
    previous_length = length;
  }
  return out;
}

/* Input rows are boundary A, its tangent, boundary B and its tangent. */
inline std::vector<float> blend_net(const Span<float> input, const float strength, const float bias)
{
  if (input.size() < 24 || input.size() > 768 || input.size() % 12 ||
      !(strength >= 0.05f && strength <= 3.0f && bias >= 0.05f && bias <= 0.95f)) {
    return {};
  }
  const int n = int(input.size() / 12);
  const auto at = [&](int row, int i) { return float3(input.data() + 3 * (row * n + i)); };
  double gap = 0, scale_a = 0, scale_b = 0;
  for (int i = 0; i < n; ++i) {
    gap += math::distance(at(0, i), at(2, i));
    scale_a += math::length(at(1, i));
    scale_b += math::length(at(3, i));
  }
  if (!(gap >= n * 1e-6 && gap <= n * 1e7 && scale_a > n * 1e-9 && scale_b > n * 1e-9) ||
      !std::isfinite(scale_a) || !std::isfinite(scale_b))
  {
    return {};
  }
  const float fa = float(gap * strength * (2.0 / 3.0) * bias / scale_a);
  const float fb = float(gap * strength * (2.0 / 3.0) * (1.0 - bias) / scale_b);
  std::vector<float> output;
  output.reserve(n * 12);
  for (int row = 0; row < 4; row++) {
    for (int i = 0; i < n; i++) {
      float3 co = at(row < 2 ? 0 : 2, i);
      if (row == 1) {
        co += at(1, i) * fa;
      }
      if (row == 2) {
        co += at(3, i) * fb;
      }
      if (!finite_point(co)) {
        return {};
      }
      output.insert(output.end(), {co.x, co.y, co.z});
    }
  }
  return output;
}

}  // namespace blender::axismeld
