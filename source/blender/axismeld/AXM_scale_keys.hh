/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <cmath>
#include <vector>
#include "BLI_span.hh"

namespace blender::axismeld {

/* Interleaved frame and selection pairs are a value snapshot; dialog preview must
 * not dereference F-Curves from the original editor after an undo or an area split.
 * One-element replies signal range (-1) or order (-2) failures. */
inline std::vector<float> scale_key_times(const Span<float> keys, double pivot, double factor)
{
  if (keys.size() > 8192 || keys.size() % 2 || !std::isfinite(pivot) ||
      !(factor >= 0.001 && factor <= 1000.0)) {
    return {-1};
  }
  std::vector<float> changes;
  double last = -1e10, last_input = -1e10;
  for (int i = 0; i < keys.size(); i += 2) {
    const double frame = keys[i];
    const float selected = keys[i + 1];
    if (!(frame >= -1048574 && frame <= 1048574) || (selected != 0 && selected != 1)) {
      return {-1};
    }
    const float next = float(selected ? pivot + (frame - pivot) * factor : frame);
    if (!(next >= -1048574 && next <= 1048574)) {
      return {-1};
    }
    if (frame - last_input <= 0.01 || next - last <= 0.01) {
      return {-2};
    }
    if (selected) {
      changes.insert(changes.end(), {float(i / 2), float(frame), next});
    }
    last_input = frame;
    last = next;
  }
  return changes;
}

}  // namespace blender::axismeld
