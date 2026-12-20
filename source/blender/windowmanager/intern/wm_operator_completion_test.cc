/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include "BKE_context.hh"
#include "CLG_log.h"
#include "DNA_windowmanager_types.h"
#include "MEM_guardedalloc.h"
#include "WM_api.hh"
#include "testing/testing.h"

namespace blender::tests {
struct CompletionCounts {
  int finished = 0, cancelled = 0, freed = 0;
};
static void complete(bContext *, void *data, bool finished)
{
  auto &counts = *static_cast<CompletionCounts *>(data);
  (finished ? counts.finished : counts.cancelled)++;
}
static void release(void *data)
{
  static_cast<CompletionCounts *>(data)->freed++;
}
TEST(wm_operator_completion, TerminalCallbackRunsOnceAndDoesNotSurviveRedo)
{
  wmOperator op;
  CompletionCounts counts;
  EXPECT_TRUE(WM_operator_completion_callback_set(&op, complete, &counts, release));
  EXPECT_FALSE(WM_operator_completion_callback_set(&op, complete, &counts, release));
  WM_operator_completion_callback_call(nullptr, &op, true);
  WM_operator_completion_callback_call(nullptr, &op, false);
  EXPECT_EQ(counts.finished, 1);
  EXPECT_EQ(counts.cancelled, 0);
  EXPECT_EQ(counts.freed, 1);
}
TEST(wm_operator_completion, CancelAndContextlessFreeHaveDifferentSemantics)
{
  CompletionCounts counts;
  wmOperator *cancelled = MEM_new<wmOperator>(__func__);
  EXPECT_TRUE(WM_operator_completion_callback_set(cancelled, complete, &counts, release));
  WM_operator_completion_callback_call(nullptr, cancelled, false);
  WM_operator_free(cancelled);
  EXPECT_EQ(counts.cancelled, 1);
  EXPECT_EQ(counts.freed, 1);
  wmOperator *abandoned = MEM_new<wmOperator>(__func__);
  EXPECT_TRUE(WM_operator_completion_callback_set(abandoned, complete, &counts, release));
  WM_operator_free(abandoned);
  EXPECT_EQ(counts.cancelled, 1);
  EXPECT_EQ(counts.finished, 0);
  EXPECT_EQ(counts.freed, 2);
}

/* A panel drag frees its payload on mouse release. The list node can survive
 * until the next dispatch, or the window may close before then. */
TEST(wm_operator_completion, DeferredUiRemovalCannotReleaseThePayloadAgain)
{
  const auto handle = [](bContext *, const wmEvent *, void *) -> int { return 0; };
  const auto remove = [](bContext *, void *data) { ++*static_cast<int *>(data); };
  CLG_init();
  bContext *C = CTX_create();
  for (const bool all_handlers : {true, false}) {
    ListBaseT<wmEventHandler> handlers{};
    int pending = 0;
    int active = 0;
    WM_event_add_ui_handler(C, &handlers, handle, remove, &active, eWM_EventHandlerFlag(0));
    WM_event_add_ui_handler(C, &handlers, handle, remove, &pending, eWM_EventHandlerFlag(0));
    WM_event_remove_ui_handler(&handlers, handle, remove, &pending, true);
    remove(C, &pending);
    if (all_handlers) {
      WM_event_remove_handlers(C, &handlers);
    }
    else {
      WM_event_free_ui_handler_all(C, &handlers, handle, remove);
    }
    EXPECT_TRUE(handlers.is_empty());
    EXPECT_EQ(pending, 1);
    EXPECT_EQ(active, 1);
  }
  CTX_free(C);
  CLG_exit();
}
}  // namespace blender::tests
