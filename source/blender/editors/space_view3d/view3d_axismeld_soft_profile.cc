/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spview3d
 */

#include <algorithm>
#include <cmath>

#include "BLI_rect.hh"

#include "DNA_color_types.h"

#include "BKE_colorband.hh"
#include "BKE_colortools.hh"

#include "view3d_axismeld_soft_profile.hh"

namespace blender {

AxisMeldSoftProfile::AxisMeldSoftProfile()
    : curve_(BKE_curvemapping_add(1, 0.0f, 0.0f, 1.0f, 1.0f))
{
  reset_curve();
  reset_ramp();
}

AxisMeldSoftProfile::~AxisMeldSoftProfile()
{
  BKE_curvemapping_free(curve_);
}

void AxisMeldSoftProfile::reset_curve()
{
  /* Match Blender's brush distance preset without touching a brush or its asset. */
  curve_->cur = 0;
  curve_->flag = CUMA_DO_CLIP;
  curve_->preset = CURVE_PRESET_SMOOTH;
  BLI_rctf_init(&curve_->clipr, 0.0f, 1.0f, 0.0f, 1.0f);
  BKE_curvemapping_reset_view(curve_);
  BKE_curvemap_reset(curve_->cm, &curve_->clipr, curve_->preset, CurveMapSlopeType::Negative);
  BKE_curvemapping_changed(curve_, false);
}

void AxisMeldSoftProfile::reset_ramp()
{
  ramp_ = ColorBand{};
  BKE_colorband_init(&ramp_, true);
  ramp_.data[0].b = 1.0f;
  ramp_.data[1].g = ramp_.data[1].b = 0.0f;
  CBData *middle = BKE_colorband_element_add(&ramp_, 0.5f);
  middle->r = middle->g = 1.0f;
  middle->b = 0.0f;
  middle->a = 1.0f;
}

float AxisMeldSoftProfile::weight(const float normalized_distance) const
{
  if (!std::isfinite(normalized_distance) || !curve_->cm[0].table) {
    return 0.0f;
  }
  const float distance = std::clamp(normalized_distance, 0.0f, 1.0f);
  const float value = BKE_curvemapping_evaluateF(curve_, 0, distance);
  return std::isfinite(value) ? std::clamp(value, 0.0f, 1.0f) : 0.0f;
}

void AxisMeldSoftProfile::color(const float weight, float rgba[4]) const
{
  const bool valid = std::isfinite(weight);
  const float w = valid ? std::clamp(weight, 0.0f, 1.0f) : 0.0f;
  if (valid && BKE_colorband_evaluate(&ramp_, w, rgba) && std::isfinite(rgba[0]) &&
      std::isfinite(rgba[1]) && std::isfinite(rgba[2]) && std::isfinite(rgba[3]))
  {
    return;
  }
  rgba[0] = std::min(2.0f * w, 1.0f);
  rgba[1] = 1.0f - std::abs(2.0f * w - 1.0f);
  rgba[2] = 1.0f - rgba[0];
  rgba[3] = 1.0f;
}

}  // namespace blender
