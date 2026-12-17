/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include <limits>

#include "AXM_hotbox_state.hh"
#include "AXM_history_hold.hh"
#include "testing/testing.h"

namespace blender::axismeld::tests {

TEST(axismeld_hotbox_state, ViewToolbarDefaultPerArea)
{
  ViewToolbarState left, right;
  EXPECT_TRUE(left.visible(false, true));
  EXPECT_FALSE(left.visible(true, true));   /* Loaded a previously open toolbar. */
  EXPECT_FALSE(right.visible(true, false)); /* Another view already had it closed. */
  EXPECT_FALSE(left.visible(true, false));
  EXPECT_TRUE(left.visible(false, false)); /* Only the automatically hidden one returns. */
  EXPECT_FALSE(right.visible(false, false));
  EXPECT_FALSE(left.visible(true, true)); /* Left toolbox is available again. */
}

TEST(axismeld_hotbox_state, ViewToolbarKeepsExplicitChoices)
{
  ViewToolbarState view;
  EXPECT_FALSE(view.visible(true, true));
  EXPECT_TRUE(view.visible(true, true)); /* The user opened Blender's toolbar. */
  EXPECT_TRUE(view.visible(true, true));
  EXPECT_FALSE(view.visible(true, false)); /* And then closed it. */
  EXPECT_FALSE(view.visible(false, false));
  EXPECT_TRUE(view.visible(false, true));
}

TEST(axismeld_hotbox_state, ToolSidebarRestoresVisibilityAndCategoryPerArea)
{
  ToolSidebarState left, right;
  EXPECT_EQ(left.toggle(false, "View"), (SidebarTarget{true, "Tool"}));
  EXPECT_EQ(right.toggle(true, "Item"), (SidebarTarget{true, "Tool"}));
  EXPECT_EQ(left.toggle(true, "Tool"), (SidebarTarget{false, "View"}));
  EXPECT_EQ(right.toggle(true, "Tool"), (SidebarTarget{true, "Item"}));
  EXPECT_EQ(right.toggle(true, "Tool"), (SidebarTarget{false, "Tool"}));
  EXPECT_EQ(left.toggle(false, ""), (SidebarTarget{true, "Tool"}));
  EXPECT_EQ(left.toggle(true, "Tool"), (SidebarTarget{false, ""}));
}

TEST(axismeld_hotbox_state, ToolSidebarDefersToManualChoices)
{
  ToolSidebarState sidebar;
  sidebar.toggle(true, "View");
  sidebar.observe(true, "Item");
  EXPECT_EQ(sidebar.toggle(true, "Tool"), (SidebarTarget{false, "Tool"}));
  sidebar.toggle(true, "Item");
  sidebar.observe(false, "Tool");
  EXPECT_EQ(sidebar.toggle(false, "View"), (SidebarTarget{true, "Tool"}));
  EXPECT_EQ(sidebar.toggle(true, "Tool"), (SidebarTarget{false, "View"}));
  sidebar.toggle(true, "OldExtension");
  EXPECT_EQ(sidebar.toggle(true, "NewExtension"), (SidebarTarget{true, "Tool"}));
  EXPECT_EQ(sidebar.toggle(true, "Tool"), (SidebarTarget{true, "NewExtension"}));
}

TEST(axismeld_hotbox_state, ToolSidebarExpandsAndRestoresTabsOnly)
{
  ToolSidebarState sidebar;
  EXPECT_EQ(sidebar.toggle(true, "View", 26), (SidebarTarget{true, "Tool"}));
  EXPECT_EQ(sidebar.toggle(true, "Tool"), (SidebarTarget{true, "View", 26}));
  EXPECT_EQ(sidebar.toggle(true, "Tool", 32), (SidebarTarget{true, "Tool"}));
  EXPECT_EQ(sidebar.toggle(true, "Tool"), (SidebarTarget{true, "Tool", 32}));
}

TEST(axismeld_hotbox_state, ManualCollapseOverridesPendingSidebarRestore)
{
  ToolSidebarState sidebar;
  sidebar.toggle(true, "View");
  sidebar.observe(true, "Tool", 26);
  /* Even if the user manually expands Tool again, the old View target is gone. */
  EXPECT_EQ(sidebar.toggle(true, "Tool"), (SidebarTarget{false, "Tool"}));
  sidebar.toggle(true, "Item");
  EXPECT_EQ(sidebar.toggle(true, "Tool", 26), (SidebarTarget{true, "Tool"}));
  EXPECT_EQ(sidebar.toggle(true, "Tool"), (SidebarTarget{true, "Tool", 26}));
}

TEST(axismeld_hotbox_state, HistoryFramesOnlyOnTriggerReleaseWithoutPosting)
{
  HistoryHoldState state;
  EXPECT_EQ(state.release_command({}), "view.frame_all");
  EXPECT_FALSE(state.select("transform.reset_all", {}));
  EXPECT_EQ(state.release_command({}), "view.frame_all");
  state.post({});
  EXPECT_TRUE(state.release_command({}).empty());
}

TEST(axismeld_hotbox_state, HistoryRecordsOnlyAllowedChoicesAndRepostingClearsThem)
{
  HistoryHoldState state;
  state.post({});
  EXPECT_TRUE(state.select("transform.reset_all", {}));
  EXPECT_EQ(state.release_command({}), "transform.reset_all");
  state.post({});
  EXPECT_TRUE(state.release_command({}).empty());
  EXPECT_FALSE(state.select("view.frame_all", {}));
  EXPECT_TRUE(state.release_command({}).empty());
  EXPECT_TRUE(state.select("edit.bake_selected_non_deform", {}));
  EXPECT_EQ(state.release_command({}), "edit.bake_selected_non_deform");
  EXPECT_FALSE(state.select("wm.open_mainfile", {}));
  EXPECT_TRUE(state.release_command({}).empty());
}

TEST(axismeld_hotbox_state, HistoryNeverRetargetsPendingActionAfterSelectionOrDataChanges)
{
  const HistorySelectionSignature original{10, 100, {{10, 100}, {20, 200}}};
  for (const HistorySelectionSignature &changed : {
           HistorySelectionSignature{20, 200, {{10, 100}, {20, 200}}},
           HistorySelectionSignature{10, 100, {{10, 100}}},
           HistorySelectionSignature{10, 100, {{10, 100}, {20, 201}}},
           HistorySelectionSignature{10, 101, {{10, 100}, {20, 200}}},
           HistorySelectionSignature{30, 300, {{30, 300}}}})
  {
    HistoryHoldState state;
    state.post(original);
    EXPECT_TRUE(state.select("edit.bake_selected", original));
    EXPECT_TRUE(state.release_command(changed).empty());
    EXPECT_TRUE(state.release_command(original).empty());
    EXPECT_FALSE(state.select("transform.reset_all", original));
    state.post(changed);
    EXPECT_TRUE(state.select("transform.reset_all", changed));
    EXPECT_EQ(state.release_command(changed), "transform.reset_all");
  }
}

TEST(axismeld_hotbox_state, HistoryInvalidatesChangedContextBeforeQueueAndBetweenEvents)
{
  const HistorySelectionSignature original{10, 100, {{10, 100}}};
  const HistorySelectionSignature changed{10, 100, {{10, 100}, {20, 200}}};
  HistoryHoldState state;
  state.post(original);
  EXPECT_FALSE(state.select("transform.reset_all", changed));
  EXPECT_TRUE(state.release_command(original).empty());
  state.post(original);
  EXPECT_TRUE(state.select("transform.reset_all", original));
  EXPECT_FALSE(state.validate_context(changed));
  EXPECT_TRUE(state.release_command(original).empty());
}

TEST(axismeld_hotbox_state, ShortTapTogglesExactlyOnce)
{
  HotboxState state;
  EXPECT_TRUE(state.begin(10.0, 0.4));
  EXPECT_EQ(state.release_trigger(10.2), HotboxAction::ToggleQuad);
  EXPECT_EQ(state.release_trigger(10.21), HotboxAction::None);
}

TEST(axismeld_hotbox_state, EqualityAtTapThresholdCountsAsHold)
{
  HotboxState before;
  EXPECT_TRUE(before.begin(0.0, 0.4));
  EXPECT_EQ(before.release_trigger(0.399), HotboxAction::ToggleQuad);

  HotboxState equal;
  EXPECT_TRUE(equal.begin(0.0, 0.4));
  EXPECT_EQ(equal.release_trigger(0.4), HotboxAction::Close);

  HotboxState after;
  EXPECT_TRUE(after.begin(0.0, 0.4));
  EXPECT_EQ(after.release_trigger(0.401), HotboxAction::Close);
}

TEST(axismeld_hotbox_state, RepeatAndActivePressesDoNotStartOrResetTiming)
{
  HotboxState idle;
  EXPECT_FALSE(idle.begin(0.0, 0.4, true));
  EXPECT_EQ(idle.phase(), HotboxPhase::Idle);

  HotboxState state;
  EXPECT_TRUE(state.begin(10.0, 0.4));
  EXPECT_FALSE(state.begin(10.3, 1.0, true));
  EXPECT_FALSE(state.begin(10.35, 1.0));
  EXPECT_EQ(state.release_trigger(10.5), HotboxAction::Close);
}

TEST(axismeld_hotbox_state, MarkingCanCommitBeforeTapThreshold)
{
  HotboxState state;
  EXPECT_TRUE(state.begin(0.0, 0.4));
  state.begin_marking();
  EXPECT_EQ(state.phase(), HotboxPhase::Marking);
  state.motion(0.0f, 40.0f, 12.0f);
  EXPECT_EQ(state.candidate(), HotboxAction::Perspective);
  EXPECT_EQ(state.release_mouse(), HotboxAction::Perspective);
  EXPECT_EQ(state.phase(), HotboxPhase::Held);
  EXPECT_EQ(state.release_trigger(0.1), HotboxAction::Close);
}

TEST(axismeld_hotbox_state, DeadZoneGestureConsumesTapEligibility)
{
  HotboxState state;
  EXPECT_TRUE(state.begin(0.0, 0.4));
  state.begin_marking();
  state.motion(3.0f, 4.0f, 5.0f);
  EXPECT_EQ(state.candidate(), HotboxAction::None);
  EXPECT_EQ(state.release_mouse(), HotboxAction::None);
  EXPECT_EQ(state.phase(), HotboxPhase::Held);
  EXPECT_EQ(state.release_trigger(0.2), HotboxAction::Close);
}

TEST(axismeld_hotbox_state, TriggerReleaseCancelsUnreleasedMouseCandidate)
{
  HotboxState state;
  EXPECT_TRUE(state.begin(0.0, 0.4));
  state.begin_marking();
  state.motion(40.0f, 0.0f, 12.0f);
  EXPECT_EQ(state.release_trigger(0.1), HotboxAction::Close);
  EXPECT_EQ(state.phase(), HotboxPhase::Idle);
  EXPECT_EQ(state.candidate(), HotboxAction::None);
  EXPECT_EQ(state.release_mouse(), HotboxAction::None);
}

TEST(axismeld_hotbox_state, CancelConsumesReleaseAndAllowsFreshRepress)
{
  HotboxState state;
  EXPECT_TRUE(state.begin(0.0, 0.4));
  state.begin_marking();
  state.motion(40.0f, 0.0f, 12.0f);
  ASSERT_EQ(state.candidate(), HotboxAction::Side);
  state.cancel();
  EXPECT_EQ(state.phase(), HotboxPhase::Cancelled);
  EXPECT_EQ(state.candidate(), HotboxAction::None);
  EXPECT_FALSE(state.begin(0.1, 0.4, true));
  EXPECT_EQ(state.release_trigger(0.2), HotboxAction::None);
  EXPECT_EQ(state.phase(), HotboxPhase::Idle);

  EXPECT_TRUE(state.begin(1.0, 0.4));
  state.cancel();
  EXPECT_TRUE(state.begin(2.0, 0.4));
  EXPECT_EQ(state.release_trigger(2.1), HotboxAction::ToggleQuad);
}

TEST(axismeld_hotbox_state, SeparateMouseGesturesCommitOnceEach)
{
  HotboxState state;
  EXPECT_TRUE(state.begin(0.0, 0.4));
  state.begin_marking();
  state.motion(0.0f, 40.0f, 12.0f);
  EXPECT_EQ(state.release_mouse(), HotboxAction::Perspective);
  EXPECT_EQ(state.release_mouse(), HotboxAction::None);
  EXPECT_EQ(state.candidate(), HotboxAction::None);

  state.begin_marking();
  state.motion(40.0f, 0.0f, 12.0f);
  EXPECT_EQ(state.release_mouse(), HotboxAction::Side);
  EXPECT_EQ(state.release_mouse(), HotboxAction::None);
  EXPECT_EQ(state.release_trigger(0.2), HotboxAction::Close);
}

TEST(axismeld_hotbox_state, CardinalDirectionsUseFixedViewMapping)
{
  EXPECT_EQ(hotbox_direction(0.0f, 40.0f, 12.0f), HotboxAction::Perspective);
  EXPECT_EQ(hotbox_direction(40.0f, 0.0f, 12.0f), HotboxAction::Side);
  EXPECT_EQ(hotbox_direction(0.0f, -40.0f, 12.0f), HotboxAction::Front);
  EXPECT_EQ(hotbox_direction(-40.0f, 0.0f, 12.0f), HotboxAction::Top);
}

TEST(axismeld_hotbox_state, SevenDirections)
{
  EXPECT_EQ(hotbox_direction(3.0f, 4.0f, 5.0f), HotboxAction::None);
  EXPECT_EQ(hotbox_direction(40.0f, 40.0f, 12.0f), HotboxAction::None);
  EXPECT_EQ(hotbox_direction(-40.0f, 40.0f, 12.0f), HotboxAction::Left);
  EXPECT_EQ(hotbox_direction(40.0f, -40.0f, 12.0f), HotboxAction::Bottom);
  EXPECT_EQ(hotbox_direction(-40.0f, -40.0f, 12.0f), HotboxAction::Back);
  EXPECT_EQ(hotbox_direction(0.0f, 12.0f, 12.0f), HotboxAction::None);
}

TEST(axismeld_hotbox_state, EightSectorBoundariesAreEmptyWithinTolerance)
{
  constexpr double pi = 3.14159265358979323846;
  const HotboxAction sectors[] = {HotboxAction::Side,
                                  HotboxAction::None,
                                  HotboxAction::Perspective,
                                  HotboxAction::Left,
                                  HotboxAction::Top,
                                  HotboxAction::Back,
                                  HotboxAction::Front,
                                  HotboxAction::Bottom};
  for (int i = 0; i < 8; i++) {
    const double boundary = (i + 0.5) * pi / 4.0;
    for (const double offset : {-0.0000005, 0.0, 0.0000005}) {
      EXPECT_EQ(hotbox_direction(
                    100 * std::cos(boundary + offset), 100 * std::sin(boundary + offset), 12),
                HotboxAction::None);
    }
    EXPECT_EQ(hotbox_direction(
                  100 * std::cos(boundary - 0.00001), 100 * std::sin(boundary - 0.00001), 12),
              sectors[i]);
    EXPECT_EQ(hotbox_direction(
                  100 * std::cos(boundary + 0.00001), 100 * std::sin(boundary + 0.00001), 12),
              sectors[(i + 1) % 8]);
  }
}

TEST(axismeld_hotbox_state, LogicalDeadZoneSupportsDpiScaledCoordinates)
{
  EXPECT_EQ(hotbox_direction(0.0f, 30.0f, 24.0f), HotboxAction::Perspective);
  EXPECT_EQ(hotbox_direction(0.0f, 20.0f, 24.0f), HotboxAction::None);
}

TEST(axismeld_hotbox_state, NonFiniteInputNeverSelectsOrToggles)
{
  const double double_nan = std::numeric_limits<double>::quiet_NaN();
  const double double_inf = std::numeric_limits<double>::infinity();
  const float float_nan = std::numeric_limits<float>::quiet_NaN();
  const float float_inf = std::numeric_limits<float>::infinity();

  HotboxState invalid;
  EXPECT_FALSE(invalid.begin(double_nan, 0.4));
  EXPECT_FALSE(invalid.begin(0.0, double_inf));
  EXPECT_EQ(invalid.phase(), HotboxPhase::Idle);
  EXPECT_EQ(hotbox_direction(float_nan, 40.0f, 12.0f), HotboxAction::None);
  EXPECT_EQ(hotbox_direction(0.0f, float_inf, 12.0f), HotboxAction::None);
  EXPECT_EQ(hotbox_direction(0.0f, 40.0f, float_nan), HotboxAction::None);

  HotboxState state;
  EXPECT_TRUE(state.begin(0.0, 0.4));
  state.advance(double_nan);
  EXPECT_EQ(state.phase(), HotboxPhase::Pending);
  state.begin_marking();
  state.motion(0.0f, 40.0f, 12.0f);
  EXPECT_EQ(state.candidate(), HotboxAction::Perspective);
  state.motion(float_inf, 0.0f, 12.0f);
  EXPECT_EQ(state.candidate(), HotboxAction::None);

  HotboxState release;
  EXPECT_TRUE(release.begin(0.0, 0.4));
  EXPECT_EQ(release.release_trigger(double_nan), HotboxAction::Close);
}

TEST(axismeld_hotbox_state, AdvanceAtThresholdOnlyMovesToHeld)
{
  HotboxState state;
  EXPECT_TRUE(state.begin(0.0, 0.4));
  state.advance(0.399);
  EXPECT_EQ(state.phase(), HotboxPhase::Pending);
  EXPECT_EQ(state.candidate(), HotboxAction::None);
  state.advance(0.4);
  EXPECT_EQ(state.phase(), HotboxPhase::Held);
  EXPECT_EQ(state.candidate(), HotboxAction::None);
  EXPECT_EQ(state.release_trigger(0.4), HotboxAction::Close);
}

TEST(axismeld_hotbox_state, RadialCrossingToCompanionCancelsPendingOpen)
{
  RadialDwell dwell;
  dwell.track("tools.move.select", 1, 0, -45, 0.0);
  dwell.track("tools.move.select", 1, 0, -60, 0.025);
  EXPECT_FALSE(dwell.consume("tools.move.select", 1, 0.050));
  dwell.clear();  // The pointer reached Selection Constraints.
  EXPECT_FALSE(dwell.consume("tools.move.select", 1, 1.0));
}

TEST(axismeld_hotbox_state, RadialStationaryTimerOpensOnceDespiteJitter)
{
  RadialDwell dwell;
  dwell.track("select", 1, 300, 150, 0.0);
  dwell.track("select", 1, 303, 150, 0.060);
  dwell.track("select", 1, 298, 148, 0.120);
  EXPECT_FALSE(dwell.consume("select", 1, 0.139));
  EXPECT_TRUE(dwell.consume("select", 1, 0.140));
  EXPECT_FALSE(dwell.consume("select", 1, 1.0));
}

TEST(axismeld_hotbox_state, RadialSlowDriftAccumulatesFromOriginalAnchor)
{
  RadialDwell dwell;
  dwell.track("axis", 1, 0, 0, 0.0);
  dwell.track("axis", 1, 2, 0, 0.065);
  dwell.track("axis", 1, 3, 1, 0.120);
  EXPECT_FALSE(dwell.consume("axis", 1, 0.160));
  EXPECT_TRUE(dwell.consume("axis", 1, 0.270));
}

TEST(axismeld_hotbox_state, RadialOpeningUnderPointerNeedsANewStrokeBeforeSelection)
{
  RadialDwell dwell;
  EXPECT_FALSE(dwell.blocks_hit(758, 503));
  dwell.track("select", 1, 756, 503, 0.0);
  EXPECT_TRUE(dwell.consume("select", 1, 0.150));
  dwell.park(758, 503);
  EXPECT_TRUE(dwell.blocks_hit(758, 503));
  EXPECT_TRUE(dwell.blocks_hit(761, 503));
  EXPECT_FALSE(dwell.blocks_hit(761, 504));
  EXPECT_FALSE(dwell.blocks_hit(758, 503));
  dwell.park(758, 503);
  dwell.clear();
  EXPECT_FALSE(dwell.blocks_hit(758, 503));
}

TEST(axismeld_hotbox_state, RadialCornerSwitchAndDifferentDepthRestartDwell)
{
  RadialDwell dwell;
  dwell.track("axis", 1, 50, 50, 0.0);
  dwell.track("select", 1, 51, 51, 0.100);
  EXPECT_FALSE(dwell.consume("select", 1, 0.150));
  dwell.track("select", 2, 51, 51, 0.200);
  EXPECT_FALSE(dwell.consume("select", 2, 0.300));
  EXPECT_TRUE(dwell.consume("select", 2, 0.350));
}

TEST(axismeld_hotbox_state, RadialRepostAndStaleHitsCannotReuseElapsedTime)
{
  RadialDwell dwell;
  dwell.track("axis", 1, 40, 40, 0.0);
  dwell.clear();
  dwell.track("axis", 1, 40, 40, 0.130);
  EXPECT_FALSE(dwell.consume("axis", 1, 0.200));
  EXPECT_FALSE(dwell.consume("other", 1, 0.300));
  EXPECT_FALSE(dwell.consume("axis", 1, 0.400));
  dwell.track("axis", 1, 40, 40, 0.500);
  EXPECT_FALSE(dwell.consume("axis", 2, 0.700));
  EXPECT_FALSE(dwell.consume("axis", 1, 0.800));
}

}  // namespace blender::axismeld::tests
