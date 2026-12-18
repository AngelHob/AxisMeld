/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

namespace blender {
struct bContext;
struct wmOperator;
struct wmEvent;
}

namespace blender::ed::transform {

struct AxisMeldSlideSurface;

enum class AxisMeldSnapKey { None, Grid, Vertex, Increment, Curve };

struct AxisMeldSnapSettings {
  int mode;
  bool enabled;
  bool invert;
};

/* TransInfo uses MEM_new_zeroed: preserve a trivial, zero-initializable member. */
struct AxisMeldSnapState {
  /** Borrowed only by the dedicated constrained mesh gesture. */
  AxisMeldSlideSurface *surface;
  /** Final per-axis world steps for Adjust Last Operation, not part of the temporary key stack. */
  float individual_grid[3];
  unsigned int live_target;
  bool live_applying;
  bool absolute_rotate;
  bool absolute_scale;
  bool absolute_angle_applied;
  bool enabled;
  bool mode_reset_pending;
  bool refresh_on_motion;
  AxisMeldSnapSettings base;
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
  bool press(const AxisMeldSnapKey key, const AxisMeldSnapSettings current)
  {
    if (key == AxisMeldSnapKey::None || held(key)) {
      return false;
    }
    if (size == 0) {
      base = current;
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
  void clear()
  {
    size = 0;
    mode_reset_pending = false;
  }
  AxisMeldSnapSettings effective(const int grid, const int vertex, const int increment) const
  {
    switch (active()) {
      case AxisMeldSnapKey::Grid:
        return {grid, true, false};
      case AxisMeldSnapKey::Vertex:
      case AxisMeldSnapKey::Curve:
        return {vertex, true, false};
      case AxisMeldSnapKey::Increment:
        return {increment, !(base.enabled != base.invert), false};
      case AxisMeldSnapKey::None:
        return base;
    }
    return base;
  }
};

struct TransInfo;
/** Returns -1 when other gestures should handle this event. */
int axismeld_slide_mode(bContext *C, bool temporary_edge);
AxisMeldSlideSurface *axismeld_surface_begin(bContext *C,
                                              wmOperator *op,
                                              bool temporary_edge,
                                              int mode);
bool axismeld_surface_project(TransInfo *t);
bool axismeld_absolute_increment(const TransInfo *t, const float *rotation_axis, float *values);
void axismeld_transform_snap_init(TransInfo *t, const wmEvent *event);
bool axismeld_transform_snap_event(TransInfo *t, const wmEvent *event);
void axismeld_transform_snap_after_event(TransInfo *t);
void axismeld_transform_snap_finish(TransInfo *t);

}  // namespace blender::ed::transform
