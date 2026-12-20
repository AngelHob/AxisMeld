/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {
struct ARegion;
struct bContext;
struct wmOperator;
namespace ui {
struct Button;
struct Layout;

namespace axismeld_inview {

void register_operators();
void draw_header(const bContext *C, wmOperator &op, Layout &layout);
bool draw_properties(const bContext *C, wmOperator &op, Layout &layout);
void draw_menu(bContext *C, Layout *layout, void *arg);
void context_menu(const bContext *C, Layout &layout, const Button &button);
/* Only called when Blender assigns a new operation to the HUD, never on redraw. */
bool initial_expansion(const bContext *C, ARegion &region, bool &restore, bool &was_closed);

}  // namespace axismeld_inview
}  // namespace ui
}  // namespace blender
