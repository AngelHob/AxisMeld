/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

/** \file
 * \ingroup spview3d
 */

#include "DNA_colorband_types.h"

namespace blender {

struct CurveMapping;

/** Runtime-only mapping and ramp. Editors may borrow their addresses for the profile lifetime. */
class AxisMeldSoftProfile {
 private:
  CurveMapping *curve_;
  ColorBand ramp_{};

 public:
  bool custom_curve = false;
  bool custom_ramp = false;

  AxisMeldSoftProfile();
  ~AxisMeldSoftProfile();
  AxisMeldSoftProfile(const AxisMeldSoftProfile &) = delete;
  AxisMeldSoftProfile &operator=(const AxisMeldSoftProfile &) = delete;
  AxisMeldSoftProfile(AxisMeldSoftProfile &&) = delete;
  AxisMeldSoftProfile &operator=(AxisMeldSoftProfile &&) = delete;

  CurveMapping *curve()
  {
    return curve_;
  }

  ColorBand *ramp()
  {
    return &ramp_;
  }

  void reset_curve();
  void reset_ramp();

  float weight(float normalized_distance) const;
  void color(float weight, float rgba[4]) const;
};

}  // namespace blender
