/* SPDX-FileCopyrightText: 2020-2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "gpu_shader_compat.hh"
#include "gpu_shader_math_vector_safe.bsl.hh"

namespace workbench::color {

struct Materials {
  [[storage(WB_MATERIAL_SLOT, read)]] const float4 (&materials_data)[];

  void material_data_get(int handle,
                         float3 vertex_color,
                         float3 &color,
                         float &alpha,
                         float &roughness,
                         float &metallic) const
  {
    float4 data = materials_data[handle];
    color = (data.r == -1) ? vertex_color : data.rgb;

    uint encoded_data = floatBitsToUint(data.w);
    /* A zero high byte preserves the native vertex sentinel and all non-mesh paths. */
    uint blend_mode = encoded_data >> 24u;
    if (blend_mode != 0u) {
      if (blend_mode == 1u) {
        color = data.rgb + vertex_color;
      }
      else if (blend_mode == 2u) {
        color = data.rgb - vertex_color;
      }
      else if (blend_mode == 3u) {
        color = data.rgb * vertex_color;
      }
      else if (blend_mode == 4u) {
        color = safe_divide(data.rgb, vertex_color);
      }
      else if (blend_mode == 5u) {
        color = (data.rgb + vertex_color) * 0.5f;
      }
      else if (blend_mode == 6u) {
        color = data.rgb * vertex_color * 2.0f;
      }
      color = clamp(color, float3(0.0f), float3(1.0f));
    }

    alpha = float((encoded_data >> 16u) & 0xFFu) * (1.0f / 255.0f);
    roughness = float((encoded_data >> 8u) & 0xFFu) * (1.0f / 255.0f);
    metallic = float(encoded_data & 0xFFu) * (1.0f / 255.0f);
  }
};

}  // namespace workbench::color
