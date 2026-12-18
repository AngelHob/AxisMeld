/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include "AXM_hotbox_menu.hh"

#include <array>
#include <string>
#include <string_view>
#include <utility>

namespace blender::axismeld {

inline constexpr std::string_view history_root = "context.history";

struct HistoryAction {
  std::string_view suffix, direction, command;
  bool options = false;
};

inline constexpr std::array<HistoryAction, 8> history_actions = {{
    {"inputs", "W", "context.select_modifier_inputs"},
    {"outputs", "E", "context.select_modifier_outputs"},
    {"enable", "N", "context.enable_modifier_outputs"},
    {"disable", "S", "context.disable_modifier_outputs"},
    {"delete", "NW", "edit.bake_selected"},
    {"delete_non_deformer", "NE", "edit.bake_selected_non_deform"},
    {"freeze", "SE", "transform.apply_all", true},
    {"reset", "SW", "transform.reset_all", true},
}};

inline bool history_link_allowed(std::string_view id, const std::string_view command)
{
  if (!id.starts_with("context.history.") || !command.starts_with("context.")) {
    return false;
  }
  id.remove_prefix(history_root.size() + 1);
  for (const HistoryAction &entry : history_actions) {
    if (id == entry.suffix && command == entry.command) {
      return true;
    }
  }
  return false;
}

inline bool history_command_allowed(const std::string_view command)
{
  for (const HistoryAction &entry : history_actions) {
    if (entry.command == command ||
        (entry.options && command.ends_with(".options") &&
         command.substr(0, command.size() - std::string_view(".options").size()) == entry.command))
    {
      return true;
    }
  }
  return false;
}

struct HistorySelectionSignature {
  unsigned int active_uid = 0, active_data_uid = 0;
  std::vector<std::pair<unsigned int, unsigned int>> selected;

  bool operator==(const HistorySelectionSignature &) const = default;
};

/* Maya buildSelectAllMM: posting and choosing never execute; the trigger's
 * release commits. A posted-but-cancelled menu must never fall back to Frame All. */
class HistoryHoldState {
  bool posted_ = false;
  bool invalidated_ = false;
  std::string selected_;
  HistorySelectionSignature context_;

 public:
  void post(const HistorySelectionSignature &context)
  {
    posted_ = true;
    invalidated_ = false;
    selected_.clear();
    context_ = context;
  }
  bool validate_context(const HistorySelectionSignature &context)
  {
    if (posted_ && (invalidated_ || context_ != context)) {
      invalidated_ = true;
      selected_.clear();
      return false;
    }
    return true;
  }
  bool select(const std::string_view command, const HistorySelectionSignature &context)
  {
    selected_.clear();
    if (!posted_ || !validate_context(context) || !history_command_allowed(command)) {
      return false;
    }
    selected_ = command;
    return true;
  }
  std::string release_command(const HistorySelectionSignature &context)
  {
    validate_context(context);
    return posted_ ? selected_ : "view.frame_all";
  }
};

inline bool history_tree_allowed(const MenuNode &root)
{
  if (root.id != history_root || root.kind != MenuKind::Menu ||
      root.presentation != "radial" || root.children.size() != history_actions.size()) {
    return false;
  }
  for (size_t i = 0; i < history_actions.size(); i++) {
    const HistoryAction &entry = history_actions[i];
    const MenuNode &node = root.children[i];
    const std::string id = std::string(history_root) + "." + std::string(entry.suffix);
    if (node.id != id || node.direction != entry.direction || node.command != entry.command ||
        node.kind != MenuKind::Command || node.children.size() != size_t(entry.options))
    {
      return false;
    }
    if (entry.options) {
      const MenuNode &option = node.children.front();
      if (option.id != id + ".options" || option.kind != MenuKind::Command ||
          option.command != node.command + ".options" || !option.children.empty())
      {
        return false;
      }
    }
  }
  return true;
}

}  // namespace blender::axismeld
