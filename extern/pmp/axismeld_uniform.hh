/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <array>
#include <vector>

namespace axismeld::pmp_bridge {

using Point = std::array<float, 3>;
using Triangle = std::array<int, 3>;

enum class Status { Success, InvalidInput, LimitExceeded, InvalidResult, Failed };

/** One oriented, connected triangle surface. Preserve both output buffers on failure. */
Status remesh(const std::vector<Point> &points,
              const std::vector<Triangle> &triangles,
              float target_length,
              unsigned int iterations,
              std::vector<Point> &output_points,
              std::vector<Triangle> &output_triangles) noexcept;

}  // namespace axismeld::pmp_bridge
