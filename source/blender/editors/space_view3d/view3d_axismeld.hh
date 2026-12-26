/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include "BLI_set.hh"
#include "DNA_windowmanager_enums.h"
#include "AXM_hotbox_menu.hh"
#include "AXM_hotbox_state.hh"

namespace blender {
struct ARegion;
struct bContext;
struct ScrArea;
struct Base;
struct Object;
struct View3D;
bool axismeld_skip_empty(const View3D &view, const Object &object);
bool axismeld_image_empty(const Object &object);
constexpr int AXISMELD_HANDLE_LIMIT = 128;
const Set<unsigned int> *axismeld_selection_handles(const bContext *C);
Base *axismeld_pick_selection_handle(const bContext *C, const int mval[2]);
namespace bke::id {
class IDRemapper;
}
void axismeld_object_colors_remap(View3D *view, const bke::id::IDRemapper &mappings);
void VIEW3D_OT_axismeld_object_color_preview(wmOperatorType *ot);
void VIEW3D_OT_axismeld_restore_material_color(wmOperatorType *ot);
void VIEW3D_OT_axismeld_selection_handles(wmOperatorType *ot);
void VIEW3D_OT_axismeld_camera_visibility(wmOperatorType *ot);
struct wmWindow;
struct wmOperator;
struct wmOperatorType;
bool axismeld_hover_tool(const char *idname);
Base *axismeld_hover_base_under_cursor(bContext *C, const int mval[2]);
void axismeld_preselection_init(ARegion *region);
void axismeld_preselection_clear(wmWindow *win, ARegion *region);
void axismeld_preselection_draw(const bContext *C, ARegion *region);
struct wmEvent;
bool axismeld_adjust_gesture_ready(bContext *C, const wmEvent *event);
/** Only after the originating menu and its release guard have retired. */
bool axismeld_adjust_menu_ready(bContext *C, const wmEvent *event);
void axismeld_clear_gesture_prompt(bContext *C, unsigned int owner, const char *message);
void VIEW3D_OT_axismeld_pivot(wmOperatorType *ot);
wmOperatorStatus axismeld_pivot_invoke(bContext *C, wmOperator *op, const wmEvent *event);
wmOperatorStatus axismeld_pivot_modal(bContext *C, wmOperator *op, const wmEvent *event);
void axismeld_pivot_cancel(bContext *C, wmOperator *op);
enum eSnapMode : short;
bool axismeld_component_pivot_axes(const bContext *C,
                                   bool aim,
                                   eSnapMode hit,
                                   const float origin[3],
                                   const float point[3],
                                   const float normal[3],
                                   const float obmat[4][4],
                                   const float ref[3][3],
                                   const float surface_normal[3],
                                   float r_axes[3][3]);
void VIEW3D_OT_axismeld_pin_component_pivot(wmOperatorType *ot);
void VIEW3D_OT_axismeld_unpin_component_pivot(wmOperatorType *ot);
void VIEW3D_OT_axismeld_reset_component_axes(wmOperatorType *ot);
void VIEW3D_OT_axismeld_component_pivot(wmOperatorType *ot);
void VIEW3D_OT_axismeld_reset_component_pivot(wmOperatorType *ot);
void VIEW3D_OT_axismeld_camera_tool(wmOperatorType *ot);
void VIEW3D_OT_axismeld_camera_angle(wmOperatorType *ot);
void VIEW3D_OT_axismeld_camera_attributes(wmOperatorType *ot);
void VIEW3D_OT_axismeld_control_walk(wmOperatorType *ot);
void VIEW3D_OT_axismeld_hotbox(wmOperatorType *ot);
void ANIM_OT_axismeld_key_mark(wmOperatorType *ot);
void VIEW3D_OT_axismeld_hotbox_release_guard(wmOperatorType *ot);
void VIEW3D_OT_axismeld_view(wmOperatorType *ot);
void VIEW3D_OT_axismeld_snap_together(wmOperatorType *ot);
void VIEW3D_OT_axismeld_soft_selection(wmOperatorType *ot);
void VIEW3D_OT_axismeld_surface_cage(wmOperatorType *ot);
void VIEW3D_OT_axismeld_surface_cage_clear(wmOperatorType *ot);
void VIEW3D_OT_axismeld_live(wmOperatorType *ot);
void VIEW3D_OT_axismeld_live_clear(wmOperatorType *ot);
void VIEW3D_OT_axismeld_view_back(wmOperatorType *ot);
void VIEW3D_OT_axismeld_view_along_axis(wmOperatorType *ot);
void VIEW3D_OT_axismeld_look_at_selection(wmOperatorType *ot);
void VIEW3D_OT_axismeld_align_to_face(wmOperatorType *ot);
void VIEW3D_OT_axismeld_view_forward(wmOperatorType *ot);
void VIEW3D_OT_axismeld_view_home(wmOperatorType *ot);
void VIEW3D_OT_axismeld_solid_color(wmOperatorType *ot);
void VIEW3D_OT_axismeld_north_shader(wmOperatorType *ot);
void VIEW3D_OT_axismeld_north_shader_render(wmOperatorType *ot);
void VIEW3D_OT_axismeld_north_shader_outliner(wmOperatorType *ot);
void VIEW3D_OT_axismeld_north_graph(wmOperatorType *ot);
void VIEW3D_OT_axismeld_north_graph_outliner(wmOperatorType *ot);
void VIEW3D_OT_axismeld_north_relationships(wmOperatorType *ot);
void VIEW3D_OT_axismeld_north_membership(wmOperatorType *ot);
void VIEW3D_OT_axismeld_north_pending(wmOperatorType *ot);
void VIEW3D_OT_axismeld_side_by_side(wmOperatorType *ot);
void VIEW3D_OT_axismeld_stacked(wmOperatorType *ot);
void VIEW3D_OT_axismeld_split_top(wmOperatorType *ot);
void VIEW3D_OT_axismeld_split_bottom(wmOperatorType *ot);
void VIEW3D_OT_axismeld_split_left(wmOperatorType *ot);
void VIEW3D_OT_axismeld_split_right(wmOperatorType *ot);
void VIEW3D_OT_axismeld_next_arrangement(wmOperatorType *ot);
void VIEW3D_OT_axismeld_detach_panel(wmOperatorType *ot);
void VIEW3D_OT_axismeld_return_panel(wmOperatorType *ot);
void VIEW3D_OT_axismeld_previous_arrangement(wmOperatorType *ot);
void axismeld_view_history_draw(const bContext *C, const ARegion *region);
bool axismeld_view_context_poll(bContext *C);
bool axismeld_view_action(bContext *C, wmOperator *op, axismeld::HotboxAction action);
void axismeld_view_cache_free(void *cache);
void axismeld_view_cache_undo(View3D &view, ScrArea &area, unsigned int scene_uid);
void axismeld_view_local_exit(View3D &view, ScrArea &area, bool restore);
/* Only AxisMeld-owned topology may retain an incomplete quad's last valid clip volume. */
bool axismeld_boxview_clip_preserve(const ScrArea *area);
}  // namespace blender
