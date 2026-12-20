/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

namespace blender {

struct bContext;
struct bScreen;
struct ARegion;
struct View3D;
struct wmWindow;
struct wmWindowManager;
struct PointerRNA;
struct wmEvent;
struct wmKeyMapItem;
struct wmOperatorType;
struct wmOperator;
struct wmEventHandler_Op;

/* Most undoable modal operators need no callback: WM resolves their CONFIRM action.
 * A tool can protect a sub-state or explicitly abandon a preview with no edits.
 * The callback only inspects the current step and its modal action, never the target. */
enum class wmToolHandoff {
  Keep,    /* Run the old operator's normal key handling. */
  Consume, /* Keep the edit live without interpreting or replaying the tool key. */
  Handle,  /* Deliver a private action to the active edit without replaying the shortcut. */
  Confirm,
  Discard,
};
using wmToolHandoffPolicy = wmToolHandoff (*)(wmOperator *op, int modal_action);

/* Optionally translate a live, available destination into a local modal action. The
 * resolver must be read-only. Only the modal callback owns execution and undo. */
using wmToolActionMap = short (*)(const wmOperator *op, const wmKeyMapItem &target);
/* An opt-in tool can follow a uniquely identified viewport on the same window.
 * Return false without mutation when the original preview cannot be transferred.
 * When apply is false, validate only, even if the target is compatible. */
struct wmToolWorkspaceChange {
  bool (*rebind)(wmOperator *op, wmWindow *win, View3D *view, ARegion *region, bool apply);
  void (*refresh)(bContext *C, wmOperator *op);
};
bool WM_modal_tool_workspace_change(wmWindowManager *wm,
                                    wmWindow *win,
                                    bScreen *target,
                                    bool changes_mode,
                                    bool changes_scene,
                                    bool apply);
void WM_modal_tool_workspace_refresh(bContext *C);

void WM_modal_tool_handoff_set(wmEventHandler_Op *handler,
                               wmToolHandoffPolicy policy,
                               wmToolActionMap action_map = nullptr,
                               wmToolWorkspaceChange workspace_change = {});

/* A nested edit survives cancellation of its preview. Pass a static operator ID,
 * or nullptr when confirming the combined edit. The handler owns the lifetime. */
void WM_modal_tool_retained_undo_set(const bContext *C,
                                     const wmOperator *op,
                                     const char *static_idname);
const char *WM_modal_tool_retained_undo_get(const bContext *C, const wmOperator *op);

/** Resolve the effective live binding, substituting the tool's own availability for the
 * named local operator only. For private modal history. Never execute or retain this item. */
const wmKeyMapItem *WM_modal_tool_keymap_item(bContext *C,
                                              const wmEvent *event,
                                              const char *local_operator);

/* Read the winning binding only. The caller remains responsible for its own modal action. */
bool WM_modal_tool_command_matches(bContext *C,
                                   const wmEvent *event,
                                   const char *operator_id,
                                   const char *command);

/* A live menu binding may browse over this edit, without ending it. */
bool WM_modal_tool_browse(bContext *C, const wmEventHandler_Op *handler, const wmEvent *event);

/* Finish an edit only for a chosen, available tool. A null target tests whether
 * unrelated menu actions are safe without running or committing anything. */
bool WM_modal_tool_dispatch(bContext *C, wmOperatorType *target, PointerRNA *properties);

/* For handlers without a named terminal action, only sent to explicit participants. */
constexpr short WM_TOOL_CONFIRM = -1;
constexpr short WM_TOOL_DISCARD = -2;
constexpr short WM_TOOL_BROWSE = -3;
/* An unmapped key supplied a numeric character. Only an active input may claim it. */
constexpr short WM_TOOL_NUMERIC_INPUT = -4;

}  // namespace blender
