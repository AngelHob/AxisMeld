/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <span>

namespace blender::axismeld {

struct WarpImage {
  int width;
  int height;
};

struct UVWarpOptions {
  int tile;
  bool repeat;
  bool bilinear;
  int padding;
};

/** For each native loop triangle: source UV triplet followed by destination UV triplet.
 * The destination must be initialized with the background, and must not alias an input. */
bool uv_warp(std::span<const float> source,
             WarpImage input,
             std::span<float> destination,
             WarpImage output,
             std::span<const float> triangles,
             UVWarpOptions options);

}  // namespace blender::axismeld
