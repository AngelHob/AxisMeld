/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edmesh
 */

#include <algorithm>
#include <cmath>

#include "BLI_math_matrix_c.hh"

#include "DNA_theme_types.h"
#include "DNA_userdef_types.h"

#include "GPU_immediate.hh"
#include "GPU_immediate_util.hh"
#include "GPU_matrix.hh"
#include "GPU_state.hh"

#include "editmesh_axismeld_weld_preview.hh"

namespace blender {

static void weld_centers_draw(const Span<AxisMeldWeldLine> lines,
                              const float width,
                              const float height)
{
  const float3 target = lines.first().to;
  const bool shared = lines.size() > 1 &&
                      std::all_of(lines.begin(), lines.end(), [&](const AxisMeldWeldLine &line) {
                        return line.to == target;
                      });

  float mvp[4][4];
  GPU_matrix_model_view_projection_get(mvp);
  GPU_matrix_push_projection();
  GPU_matrix_ortho_2d_set(0.0f, width, 0.0f, height);
  GPU_matrix_identity_set();

  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  const float radius = std::max(3.0f, 5.0f * UI_SCALE_FAC);
  for (const AxisMeldWeldLine &line : lines) {
    /* The common destination already includes the target vertex exactly once. */
    const float3 center = shared ? target : (line.from + line.to) * 0.5f;
    float clip[4];
    mul_v4_m4v3(clip, mvp, center);
    if (clip[3] > 0.0f && std::abs(clip[2]) <= clip[3]) {
      const float x = (clip[0] / clip[3] + 1.0f) * 0.5f * width;
      const float y = (clip[1] / clip[3] + 1.0f) * 0.5f * height;
      if (x >= -radius && x <= width + radius && y >= -radius && y <= height + radius) {
        immUniformColor3ub(18, 28, 18);
        imm_draw_circle_fill_2d(pos, x, y, radius, 16);
        immUniformColor3ub(105, 255, 92);
        imm_draw_circle_fill_2d(pos, x, y, radius - UI_SCALE_FAC, 16);
      }
    }
    if (shared) {
      break;
    }
  }
  immUnbindProgram();
  GPU_matrix_pop_projection();
}

void axismeld_weld_preview_draw(const Span<AxisMeldWeldLine> lines,
                                const float world[4][4],
                                const bool show_center)
{
  if (lines.is_empty()) {
    return;
  }
  float viewport[4];
  GPU_viewport_size_get_f(viewport);
  if (viewport[2] <= 0.0f || viewport[3] <= 0.0f) {
    return;
  }

  const GPUDepthTest depth = GPU_depth_test_get();
  const GPUBlend blend = GPU_blend_get();
  GPU_depth_test(GPU_DEPTH_NONE);
  GPU_blend(GPU_BLEND_ALPHA);
  GPU_matrix_push();
  GPU_matrix_mul(world);

  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_POLYLINE_UNIFORM_COLOR);
  immUniform2fv("viewportSize", &viewport[2]);
  immUniform1f("lineWidth", std::max(1.5f, 2.0f * UI_SCALE_FAC));
  if (lines.size() == 1) {
    immUniformColor3ub(255, 143, 28);
  }
  else {
    immUniformColor3ub(56, 244, 107);
  }
  immBegin(GPU_PRIM_LINES, uint(lines.size() * 2));
  for (const AxisMeldWeldLine &line : lines) {
    immVertex3fv(pos, line.from);
    immVertex3fv(pos, line.to);
  }
  immEnd();
  immUnbindProgram();

  if (show_center) {
    weld_centers_draw(lines, viewport[2], viewport[3]);
  }
  GPU_matrix_pop();
  GPU_blend(blend);
  GPU_depth_test(depth);
}

}  // namespace blender
