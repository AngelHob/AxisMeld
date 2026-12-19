/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

namespace blender::ed::transform {

enum class AxisMeldSnapKey { None, Grid, Vertex, Increment, Curve };

/* The last key held wins. Auto-repeat must not reorder the keys or grow the stack.
 * Both placement and TransInfo store this in zero-initialized modal state. */
struct AxisMeldSnapKeys {
  AxisMeldSnapKey keys[4];
  int size;

  AxisMeldSnapKey active() const
  {
    return size ? keys[size - 1] : AxisMeldSnapKey::None;
  }
  bool held(const AxisMeldSnapKey key) const
  {
    for (int i = 0; i < size; i++) {
      if (keys[i] == key) {
        return true;
      }
    }
    return false;
  }
  bool press(const AxisMeldSnapKey key)
  {
    if (key == AxisMeldSnapKey::None || held(key)) {
      return false;
    }
    keys[size++] = key;
    return true;
  }
  bool release(const AxisMeldSnapKey key)
  {
    for (int i = 0; i < size; i++) {
      if (keys[i] == key) {
        for (int j = i + 1; j < size; j++) {
          keys[j - 1] = keys[j];
        }
        size--;
        return true;
      }
    }
    return false;
  }
};

}  // namespace blender::ed::transform
