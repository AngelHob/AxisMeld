/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <numbers>
#include <utility>
#include <vector>

namespace blender::axismeld {

/* Each candidate comes from one of the adjacent screen cells. Resolve coincident
 * points by depth first, then by the caller's stable corner ordering. */
struct CornerPick {
  double x, y, distance_squared;
  double depth = 0;
  bool found = false;
};

template<typename PreferKey>
inline bool pick_corner(CornerPick &best,
                        const double x,
                        const double y,
                        const double depth,
                        PreferKey prefer_key)
{
  const double dx = x - best.x, dy = y - best.y;
  const double d = dx * dx + dy * dy;
  if (d < best.distance_squared ||
      (d == best.distance_squared &&
       (!best.found || depth < best.depth || (depth == best.depth && prefer_key()))))
  {
    best.distance_squared = d;
    best.depth = depth;
    best.found = true;
    return true;
  }
  return false;
}

inline bool box_corner(const std::pair<double, double> &x,
                       const std::pair<double, double> &y,
                       const double px,
                       const double py)
{
  return x.first <= px && px <= x.second && y.first <= py && py <= y.second;
}

/* Screen coordinates and the clipped direction towards the owning vertex. */
struct CornerGlyph {
  double x, y, dx, dy;
};

struct CornerGlyphMesh {
  std::vector<std::array<float, 3>> vertices;
  std::vector<std::array<uint32_t, 3>> triangles;
};

inline constexpr int corner_glyph_limit = 16384;

/* Generate the same indexed triangles for the viewport and for callers without a GPU.
 * Positions round to float only at the GPU input boundary. */
inline bool corner_glyphs(const std::vector<CornerGlyph> &markers,
                          const double radius,
                          const double scale,
                          const bool outline,
                          CornerGlyphMesh &result)
{
  if (markers.size() > corner_glyph_limit || !(radius > 0 && scale > 0) ||
      !std::isfinite(radius * scale))
  {
    return false;
  }
  static const auto ring = [] {
    std::array<std::array<double, 2>, 12> points;
    for (int i = 0; i < 12; i++) {
      const double angle = i * (2 * std::numbers::pi) / 12;
      points[i] = {std::cos(angle), std::sin(angle)};
    }
    return points;
  }();
  CornerGlyphMesh mesh;
  mesh.vertices.reserve(15 * markers.size());
  mesh.triangles.reserve(11 * markers.size());
  const double size = radius * scale;
  for (const auto &[x, y, dx, dy] : markers) {
    const double length = std::hypot(dx, dy);
    /* Also bound the additions below before narrowing the resulting coordinates. */
    constexpr double limit = std::numeric_limits<float>::max();
    const double extent = size + length + 3 * scale;
    if (!(std::abs(x) + extent <= limit && std::abs(y) + extent <= limit)) {
      return false;
    }
    if (length > 6 * scale) {
      const double width = (outline ? 2.9 : 1.7) * scale / length;
      const double tip = outline ? 1.0 : 0.78;
      const uint32_t i = uint32_t(mesh.vertices.size());
      mesh.vertices.push_back({float(x + dx * tip), float(y + dy * tip), 0});
      mesh.vertices.push_back({float(x - dy * width), float(y + dx * width), 0});
      mesh.vertices.push_back({float(x + dy * width), float(y - dx * width), 0});
      mesh.triangles.push_back({i, i + 1, i + 2});
    }
    const uint32_t i = uint32_t(mesh.vertices.size());
    for (const auto &[cx, cy] : ring) {
      mesh.vertices.push_back({float(x + cx * size), float(y + cy * size), 0});
    }
    for (uint32_t j = 1; j < 11; j++) {
      mesh.triangles.push_back({i, i + j, i + j + 1});
    }
  }
  result = std::move(mesh);
  return true;
}

}  // namespace blender::axismeld
