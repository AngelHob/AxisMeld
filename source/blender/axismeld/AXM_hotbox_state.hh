/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <algorithm>
#include <cmath>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace blender::axismeld {

enum class HotboxPhase { Idle, Pending, Held, Marking, Cancelled };
enum class HotboxAction {
  None,
  ToggleQuad,
  Perspective,
  Side,
  Front,
  Top,
  Close,
  Left,
  Back,
  Bottom,
  ToolSettings,
};

struct SidebarTarget {
  bool visible;
  std::string category;
  /* Original logical width when only the category strip was visible. */
  short tabs_width = 0;
  bool operator==(const SidebarTarget &) const = default;
};

/* Apply the workspace default once per visible toolbox, never on every redraw.
 * An explicit toolbar toggle takes precedence until the toolbox goes away. */
class ViewToolbarState {
 private:
  enum class State { Inactive, AutoHidden, Manual };
  State state_ = State::Inactive;

 public:
  constexpr bool visible(const bool toolbox, const bool toolbar)
  {
    if (!toolbox) {
      const bool restore = state_ == State::AutoHidden;
      state_ = State::Inactive;
      return restore || toolbar;
    }
    if (state_ == State::Inactive) {
      state_ = toolbar ? State::AutoHidden : State::Manual;
      return false;
    }
    if (toolbar) {
      state_ = State::Manual;
    }
    return toolbar;
  }
};

/* The return target belongs to one View3D. Keep no panel or region pointers. */
class ToolSidebarState {
 private:
  std::optional<SidebarTarget> previous_;

 public:
  void observe(const bool visible, const std::string_view category, const short tabs_width = 0)
  {
    if (!visible || tabs_width || (!category.empty() && category != "Tool")) {
      previous_.reset();
    }
  }

  SidebarTarget toggle(const bool visible,
                       const std::string_view category,
                       const short tabs_width = 0)
  {
    observe(visible, category, tabs_width);
    if (visible && !tabs_width && category == "Tool") {
      const SidebarTarget target = previous_.value_or(SidebarTarget{false, "Tool"});
      previous_.reset();
      return target;
    }
    previous_ = SidebarTarget{visible, std::string(category), tabs_width};
    return {true, "Tool"};
  }
};

inline HotboxAction hotbox_direction(const float dx, const float dy, const float dead_zone)
{
  if (!std::isfinite(dx) || !std::isfinite(dy) || !std::isfinite(dead_zone) || dead_zone < 0.0f) {
    return HotboxAction::None;
  }

  if (std::hypot(dx, dy) <= dead_zone) {
    return HotboxAction::None;
  }

  constexpr double sector_angle = 3.14159265358979323846 / 4.0;
  const double angle = std::atan2(double(dy), double(dx));
  const double nearest = std::round(angle / sector_angle);
  if (std::abs(std::abs(angle - nearest * sector_angle) - sector_angle / 2.0) < 1e-6) {
    return HotboxAction::None;
  }
  constexpr HotboxAction sectors[] = {HotboxAction::Side,
                                      HotboxAction::None,
                                      HotboxAction::Perspective,
                                      HotboxAction::Left,
                                      HotboxAction::Top,
                                      HotboxAction::Back,
                                      HotboxAction::Front,
                                      HotboxAction::Bottom};
  return sectors[(int(nearest) + 8) % 8];
}

/* A motion sample can arm a directory, but only a timer can open it. Use a fixed
 * anchor so a stream of tiny movements across a label never counts as resting. */
class RadialDwell {
 private:
  static constexpr double delay_seconds = 0.140;
  static constexpr float radius = 3.0f;
  std::string id_;
  int depth_ = -1;
  float x_ = 0, y_ = 0;
  double deadline_ = 0;
  bool parked_ = false;

  bool moved(const float x, const float y) const
  {
    const float dx = x - x_, dy = y - y_;
    return dx * dx + dy * dy > radius * radius;
  }

 public:
  void clear()
  {
    id_.clear();
    parked_ = false;
  }

  /* A newly exposed direction can cover the original stroke's tail. */
  void park(const float x, const float y)
  {
    clear();
    x_ = x;
    y_ = y;
    parked_ = true;
  }

  bool blocks_hit(const float x, const float y)
  {
    if (parked_ && moved(x, y)) {
      parked_ = false;
    }
    return parked_;
  }

  bool pending() const
  {
    return !id_.empty();
  }

  void track(const std::string_view id, const int depth, const float x, const float y,
             const double now)
  {
    if (id != id_ || depth != depth_ || moved(x, y)) {
      id_ = id;
      depth_ = depth;
      x_ = x;
      y_ = y;
      deadline_ = now + delay_seconds;
    }
  }

  bool consume(const std::string_view id, const int depth, const double now)
  {
    if (!pending() || id_ != id || depth_ != depth) {
      clear();
      return false;
    }
    if (now < deadline_) {
      return false;
    }
    clear();
    return true;
  }
};

/* A center return can move the restored ring under a stationary pointer, even
 * when only a list was closed. A stroke directly to a sibling bypasses this. */
inline bool retract_to_center(std::vector<std::string> &path,
                              const std::string_view target,
                              RadialDwell &dwell,
                              const bool motion,
                              const float x,
                              const float y)
{
  const auto begin = path.begin() + (!path.empty() && path.front() == "center" ? 1 : 0);
  const auto owner = std::find(begin, path.end(), target);
  if (owner == path.end() || owner + 1 == path.end()) {
    return false;
  }
  path.erase(owner + 1, path.end());
  if (motion) {
    dwell.park(x, y);
  }
  return true;
}

class HotboxState {
 private:
  HotboxPhase phase_ = HotboxPhase::Idle;
  HotboxAction candidate_ = HotboxAction::None;
  double start_time_ = 0.0;
  double tap_seconds_ = 0.0;

 public:
  bool begin(const double now, const double tap_seconds, const bool is_repeat = false)
  {
    if (is_repeat || (phase_ != HotboxPhase::Idle && phase_ != HotboxPhase::Cancelled) ||
        !std::isfinite(now) || !std::isfinite(tap_seconds) || tap_seconds < 0.0)
    {
      return false;
    }

    phase_ = HotboxPhase::Pending;
    candidate_ = HotboxAction::None;
    start_time_ = now;
    tap_seconds_ = tap_seconds;
    return true;
  }
  void advance(const double now)
  {
    if (phase_ == HotboxPhase::Pending && std::isfinite(now) && now >= start_time_ &&
        now - start_time_ >= tap_seconds_)
    {
      phase_ = HotboxPhase::Held;
    }
  }
  void begin_marking()
  {
    if (phase_ == HotboxPhase::Pending || phase_ == HotboxPhase::Held) {
      phase_ = HotboxPhase::Marking;
      candidate_ = HotboxAction::None;
    }
  }
  void motion(const float dx, const float dy, const float dead_zone)
  {
    if (phase_ == HotboxPhase::Marking) {
      candidate_ = hotbox_direction(dx, dy, dead_zone);
    }
  }
  HotboxAction release_mouse()
  {
    if (phase_ != HotboxPhase::Marking) {
      return HotboxAction::None;
    }

    const HotboxAction action = candidate_;
    candidate_ = HotboxAction::None;
    phase_ = HotboxPhase::Held;
    return action;
  }
  HotboxAction release_trigger(const double now)
  {
    if (phase_ == HotboxPhase::Idle) {
      return HotboxAction::None;
    }
    if (phase_ == HotboxPhase::Cancelled) {
      phase_ = HotboxPhase::Idle;
      candidate_ = HotboxAction::None;
      return HotboxAction::None;
    }

    const bool is_tap = phase_ == HotboxPhase::Pending && std::isfinite(now) &&
                        now >= start_time_ && now - start_time_ < tap_seconds_;
    phase_ = HotboxPhase::Idle;
    candidate_ = HotboxAction::None;
    return is_tap ? HotboxAction::ToggleQuad : HotboxAction::Close;
  }
  void cancel()
  {
    candidate_ = HotboxAction::None;
    if (phase_ != HotboxPhase::Idle) {
      phase_ = HotboxPhase::Cancelled;
    }
  }
  HotboxPhase phase() const
  {
    return phase_;
  }
  HotboxAction candidate() const
  {
    return candidate_;
  }
};

}  // namespace blender::axismeld
