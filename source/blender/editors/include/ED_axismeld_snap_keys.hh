/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

namespace blender {
struct bContext;
struct wmKeyMap;
struct wmOperator;
}

namespace blender::ed::transform {

enum class AxisMeldSnapKey { None, Grid, Vertex, Increment, Curve };

/** Snapshot an opt-in target without modifying native snapping settings. */
AxisMeldSnapKey axismeld_view_snap_target(bContext *C);

/** For an active Transform Modal Map only. Respect custom press and release bindings. */
bool axismeld_transform_snap_hint(const wmOperator *op, const wmKeyMap *map, int key);

/* Shared by the dedicated slide handler and its status display. */
bool axismeld_slide_blocks_modal_action(const wmOperator *op, int action);

/* The last key held wins. Auto-repeat must not reorder the keys or grow the stack.
 * Both placement and TransInfo store this in zero-initialized modal state. */
struct AxisMeldSnapKeys {
  AxisMeldSnapKey keys[4];
  int size;
  /** Outside the held-key stack. Zeroed instances retain the original behavior. */
  AxisMeldSnapKey fallback;

  AxisMeldSnapKey active() const
  {
    return size ? keys[size - 1] : fallback;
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
