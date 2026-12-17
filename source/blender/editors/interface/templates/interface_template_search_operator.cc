/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * Search available operators by scanning all and checking their poll function.
 * accessed via the #WM_OT_search_operator operator.
 */

#include <cstring>
#include <fmt/format.h>

#include "BLI_array.hh"
#include "BLI_math_vector_types.hh"
#include "BLI_string.hh"
#include "BLI_string_ref.hh"

#include "BLT_translation.hh"

#include "BKE_global.hh"

#include "DNA_userdef_types.h"

#include "WM_api.hh"
#include "WM_types.hh"

#include "UI_interface_layout.hh"
#include "interface_intern.hh"

namespace blender::ui {

/* -------------------------------------------------------------------- */
/** \name Operator Search Template Implementation
 * \{ */

static void operator_search_exec_fn(bContext *C, void * /*arg1*/, void *arg2)
{
  wmOperatorType *ot = static_cast<wmOperatorType *>(arg2);

  if (ot) {
    WM_operator_name_call_ptr(C, ot, wm::OpCallContext::InvokeDefault, nullptr, nullptr);
  }
}

static void operator_search_update_fn(const bContext *C,
                                      void * /*arg*/,
                                      const char *str,
                                      SearchItems *items,
                                      const bool /*is_first*/)
{
  const bool show_api = STREQ(U.keyconfigstr, "AxisMeld_Maya_2026");
  const StringRef query = StringRef(str).trim();
  StringRef identifier = query;
  wmOperatorType *exact = nullptr;
  if (show_api) {
    /* Accept a copied operator path, never arguments or expressions. Resolve complete
     * paths before prefix matches so Enter cannot choose a similarly named operator. */
    constexpr StringRef prefix = "bpy.ops.";
    const bool qualified = identifier.startswith(prefix);
    if (qualified) {
      identifier = identifier.drop_prefix(prefix.size());
    }
    /* A punctuation mark in a translated label (e.g. "Import Wavefront (.obj)")
     * is not an operator path. */
    const int64_t dot = identifier.find('.');
    const int64_t separator = dot != StringRef::not_found ? dot : identifier.find("_OT_");
    const bool has_category = separator > 0 &&
                              identifier.substr(0, separator).find_first_of(" (\t") ==
                                  StringRef::not_found;
    if (qualified || has_category) {
      const bool call = identifier.endswith(")");
      if (call) {
        identifier = identifier.drop_suffix(1).trim_right();
        if (!identifier.endswith("(")) {
          return;
        }
        identifier = identifier.drop_suffix(1).trim_right();
      }
      if (identifier.find_first_of("();\r\n") != StringRef::not_found ||
          identifier.size() >= OP_MAX_TYPENAME)
      {
        return;
      }
      exact = WM_operatortype_find(std::string(identifier).c_str(), true);
      if (call && !exact) {
        return;
      }
    }
  }

  /* Prepare BLI_string_all_words_matched. */
  const size_t str_len = strlen(str);
  const int words_max = BLI_string_max_possible_word_count(str_len);
  Array<int2> words(words_max);
  const int words_len = BLI_string_find_split_words(
      str, str_len, ' ', reinterpret_cast<int (*)[2]>(words.data()), words_max);

  const auto matches_label = [&](const char *name) {
    return BLI_string_all_words_matched(
        name, str, reinterpret_cast<int (*)[2]>(words.data()), words_len);
  };
  const Span<wmOperatorType *> operators = exact ? Span<wmOperatorType *>(&exact, 1) :
                                                  WM_operatortypes_registered_get();
  /* Keep Enter, arrow navigation and pagination stable for existing labels. Only
   * search aliases when the visible rows have not already been filled. */
  const auto add_matches = [&](const bool aliases) {
    for (wmOperatorType *ot : operators) {
      if ((ot->flag & OPTYPE_INTERNAL) && (G.debug & G_DEBUG_WM) == 0) {
        continue;
      }
      const char *ot_ui_name = CTX_IFACE_(ot->translation_context, ot->name);
      const bool primary = exact || matches_label(ot_ui_name);
      if (primary == aliases) {
        continue;
      }
      char py_id[OP_MAX_TYPENAME] = {};
      if (show_api) {
        WM_operator_py_idname(py_id, ot->idname);
      }
      if (aliases && !matches_label(ot->name) &&
          StringRef(ot_ui_name).find(query) == StringRef::not_found &&
          StringRef(ot->idname).find(identifier) == StringRef::not_found &&
          StringRef(py_id).find(identifier) == StringRef::not_found)
      {
        continue;
      }

      if (WM_operator_poll(const_cast<bContext *>(C), ot)) {
        std::string name = ot_ui_name;
        if (show_api) {
          name += fmt::format("  ({})", py_id);
        }
        if (const std::optional<std::string> kmi_str = WM_key_event_operator_string(
                C, ot->idname, wm::OpCallContext::ExecDefault, nullptr, true))
        {
          name += UI_SEP_CHAR;
          name += *kmi_str;
        }

        if (!search_item_add(items, name, ot, ICON_NONE, 0, 0)) {
          return false;
        }
      }
    }
    return true;
  };
  if (add_matches(false) && show_api && !exact && !query.is_empty()) {
    add_matches(true);
  }
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Operator Search Template API
 * \{ */

void button_func_operator_search(Button *but)
{
  button_func_search_set(but,
                         searchbox_create_operator,
                         operator_search_update_fn,
                         nullptr,
                         nullptr,
                         nullptr,
                         operator_search_exec_fn,
                         nullptr);
}

void uiTemplateOperatorSearch(Layout *layout)
{
  Block *block;
  Button *but;
  static char search[256] = "";

  block = layout->block();
  block_layout_set_current(block, layout);

  but = uiDefSearchBut(
      block, search, ICON_VIEWZOOM, sizeof(search), 0, 0, UI_UNIT_X * 6, UI_UNIT_Y, "");
  button_func_operator_search(but);
}

/** \} */

}  // namespace blender::ui
