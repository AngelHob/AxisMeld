/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "BLI_math_vector.hh"
#include "BLI_vector.hh"
#include <cmath>

namespace blender::axismeld {
struct CircularArc {
  float3 center, radial, tangent;
  float sweep;

  float3 offset(const float angle) const
  {
    return radial * std::cos(angle) + tangent * std::sin(angle);
  }
};

bool fit_arc(Span<float3> points,
             const float3 &normal,
             float center_offset,
             bool flipped,
             CircularArc &arc);
Vector<float3> ep_controls(Span<float3> points);
}  // namespace blender::axismeld
