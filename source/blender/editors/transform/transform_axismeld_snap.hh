/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include "ED_axismeld_live.hh"
#include "ED_axismeld_snap_keys.hh"

namespace blender {
struct bContext;
struct wmOperator;
struct wmEvent;
}

namespace blender::ed::transform {

struct AxisMeldSlideSurface;

/** UV shortcuts have their own bindings and never write to the scene magnet. */
struct AxisMeldUVSnapState : AxisMeldSnapKeys {
  short grid_key, vertex_key, step_key;
  float move_step, angle_step, scale_step;

  bool enabled() const
  {
    return grid_key || vertex_key || step_key;
  }
};

struct AxisMeldSnapSettings {
  int mode;
  bool enabled;
  bool invert;
};

/* TransInfo uses MEM_new_zeroed: preserve a trivial, zero-initializable member. */
struct AxisMeldSnapState : AxisMeldSnapKeys {
  /** Borrowed only by the dedicated constrained mesh gesture. */
  AxisMeldSlideSurface *surface;
  /** Final per-axis world steps for Adjust Last Operation, not part of the temporary key stack. */
  float individual_grid[3];
  unsigned int live_target;
  AxisMeldMoveTargets move_group;
  /** An unavailable member disables snapping, but the others must not move with falloff. */
  bool group_registered;
  bool group_translate;
  bool live_applying;
  /** The standard edit-mesh translation owns the modal pointer for this gesture. */
  bool mesh_translate_cursor;
  bool absolute_rotate;
  bool absolute_scale;
  bool absolute_angle_applied;
  bool enabled;
  bool mode_reset_pending;
  bool refresh_on_motion;
  /** Only a mapped press inside this transform can become a tap on release. */
  short tap_action;
  int tap_xy[2];
  bool fallback_muted;
  /** A move-only target. Never add a fifth entry to the physical key stack. */
  bool projected_center;
  /** Signed per-tool mode. A negative value remembers a disabled step preference. */
  int step_mode;
  float step_size;
  bool step_scope;
  bool step_flip;
  bool step_channel;
  bool step_chord;
  AxisMeldSnapSettings base;
  bool temporary_target() const
  {
    return size && active() != AxisMeldSnapKey::Increment;
  }
  bool has_live() const
  {
    return live_target || group_translate;
  }
  bool step_pinned() const
  {
    return step_mode > 0 && !has_live() && !projected_center && fallback == AxisMeldSnapKey::None;
  }
  bool pinned() const
  {
    return projected_center || fallback != AxisMeldSnapKey::None || step_pinned();
  }
  bool engaged() const
  {
    return size || pinned();
  }
  bool press(const AxisMeldSnapKey key, const AxisMeldSnapSettings current)
  {
    if ((projected_center && key == AxisMeldSnapKey::Increment) || !AxisMeldSnapKeys::press(key)) {
      return false;
    }
    /* A view override already captured the native baseline before the first key. */
    if (size == 1 && !pinned()) {
      base = current;
    }
    return true;
  }
  void clear()
  {
    tap_action = 0;
    size = 0;
    fallback = AxisMeldSnapKey::None;
    fallback_muted = false;
    projected_center = false;
    step_mode = 0;
    step_size = 0.0f;
    step_scope = step_flip = step_channel = step_chord = false;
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
void axismeld_uv_snap_init(TransInfo *t, wmOperator *op, const wmEvent *event);
bool axismeld_uv_snap_event(TransInfo *t, const wmEvent *event);
bool axismeld_uv_snap_active(const TransInfo *t);
bool axismeld_uv_snap_apply(TransInfo *t, float *values);

/** Returns -1 when other gestures should handle this event. */
int axismeld_slide_mode(bContext *C, bool temporary_edge);
AxisMeldSlideSurface *axismeld_surface_begin(bContext *C,
                                              wmOperator *op,
                                              bool temporary_edge,
                                              int mode);
bool axismeld_surface_project(TransInfo *t);
int axismeld_transform_step_mode(const TransInfo *t);
float axismeld_transform_step_size(const TransInfo *t);
bool axismeld_channel_increment(const TransInfo *t, const float *rotation_axis, float *values);
void axismeld_transform_snap_init(TransInfo *t, wmOperator *op, const wmEvent *event);
bool axismeld_transform_snap_event(TransInfo *t,
                                   wmOperator *op,
                                   const wmEvent *event,
                                   short &r_tap_action);
void axismeld_transform_snap_after_event(TransInfo *t);
void axismeld_translate_cursor_update(const TransInfo *t);
void axismeld_transform_snap_finish(TransInfo *t);

}  // namespace blender::ed::transform
