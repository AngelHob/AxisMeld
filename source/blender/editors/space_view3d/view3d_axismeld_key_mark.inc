/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

/* The gesture uses the native hotbox window and dwell logic, with no expansion of
 * the 3D menu parser or the set of commands accepted by ordinary snapshots. */
static constexpr const char *key_mark_root = "keys.marking";

static bool key_mark_poll(bContext *C)
{
  wmWindow *window = CTX_wm_window(C);
  const ScrArea *area = CTX_wm_area(C);
  const ARegion *region = CTX_wm_region(C);
  if (!window || !screen_maya_layout(window) || !CTX_wm_workspace(C) || !area || !region ||
      region->regiontype != RGN_TYPE_WINDOW || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
      CTX_data_mode_enum(C) != CTX_MODE_OBJECT || ED_screen_animation_playing(CTX_wm_manager(C)))
  {
    return false;
  }
  if (area->spacetype == SPACE_GRAPH) {
    const SpaceGraph *graph = CTX_wm_space_graph(C);
    return graph && graph->mode == SIPO_MODE_ANIMATION;
  }
  return area->spacetype == SPACE_VIEW3D && CTX_wm_region_view3d(C);
}

struct KeyMarkItem {
  const char *action;
  const char *direction;
  const char *en;
  const char *zh;
};

static constexpr KeyMarkItem key_actions[] = {
    {"DELETE", "N", "Delete Keys", "删除关键帧"},
    {"KEYFRAME", "NE", "Convert to Key", "转为关键帧"},
    {"PASTE", "E", "Paste Keys", "粘贴关键帧"},
    {"ADD_INBETWEEN", "SE", "Add Inbetween", "添加中间帧"},
    {"COPY", "S", "Copy Keys", "复制关键帧"},
    {"REMOVE_INBETWEEN", "SW", "Remove Inbetween", "移除中间帧"},
    {"CUT", "W", "Cut Keys", "剪切关键帧"},
    {"BREAKDOWN", "NW", "Convert to Breakdown", "转为过渡帧"},
};

static constexpr KeyMarkItem tangent_actions[] = {
    {"SPLINE", "N", "Spline (Auto)", "样条线（自动）"},
    {"FIXED", "NE", "Fixed (Free Handles)", "固定（自由手柄）"},
    {"FLAT", "E", "Flat", "平坦"},
    {"PLATEAU", "SE", "Plateau", "平台"},
    {"LINEAR", "S", "Linear Out", "线性出切线"},
    {"STEP_NEXT", "SW", "Step Next", "下一阶梯"},
    {"CLAMPED", "W", "Auto Clamped", "自动钳制"},
    {"STEP", "NW", "Step Out", "阶梯出切线"},
};

static wmOperatorStatus key_mark_call(bContext *C, const std::string &action, const std::string &origin)
{
  const bool request = action == "POST" || action == "TAP" || action == "COPY";
  const char *id = request ? "ANIM_OT_axismeld_key_mark_request" : "ANIM_OT_axismeld_key_mark_apply";
  wmOperatorType *type = WM_operatortype_find(id, true);
  if (!type || origin.empty() || !key_mark_poll(C)) {
    return OPERATOR_CANCELLED;
  }
  PointerRNA props = WM_operator_properties_create(id);
  RNA_string_set(&props, "action", action.c_str());
  RNA_string_set(&props, "origin", origin.c_str());
  const wmOperatorStatus result = WM_operator_name_call_ptr(
      C, type, wm::OpCallContext::ExecDefault, &props, nullptr);
  WM_operator_properties_free(&props);
  return result;
}

static bool post_key_mark(bContext *C, HotboxData &data, MenuSnapshot &next)
{
  /* The Python response contains only an opaque origin and a reason per item.
   * Labels, directions, action IDs and the two-level structure are fixed here. */
  PointerRNA ptr = RNA_id_pointer_create(&CTX_wm_manager(C)->id);
  if (!RNA_struct_find_property(&ptr, "axismeld_hotbox_snapshot")) {
    return false;
  }
  RNA_string_set(&ptr, "axismeld_hotbox_snapshot", "");
  if (key_mark_call(C, "POST", data.key_origin) != OPERATOR_FINISHED) {
    return false;
  }
  const std::string json = RNA_string_get(&ptr, "axismeld_hotbox_snapshot");
  RNA_string_set(&ptr, "axismeld_hotbox_snapshot", "");
  if (json.empty() || json.size() > 16384) {
    return false;
  }
  std::istringstream stream(json);
  io::serialize::JsonFormatter formatter;
  auto parsed = formatter.deserialize(stream);
  const auto *dict = parsed ? parsed->as_dictionary_value() : nullptr;
  if (!dict) {
    return false;
  }
  const auto origin = dict->lookup_str("origin");
  if (!origin || origin->size() > 96 || !std::string_view(origin->c_str()).starts_with(data.key_origin + "/")) {
    return false;
  }
  data.key_targets = *origin;
  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  MenuNode root{};
  root.id = key_mark_root;
  root.kind = MenuKind::Menu;
  root.presentation = "radial";
  root.enabled = true;

  const auto submenu = [&](const char *suffix,
                           const char *direction,
                           const char *label,
                           const Span<KeyMarkItem> items) {
    MenuNode menu{};
    menu.id = root.id + suffix;
    menu.kind = MenuKind::Menu;
    menu.presentation = "radial";
    menu.label = label;
    menu.direction = direction;
    menu.enabled = true;
    for (const KeyMarkItem &choice : items) {
      const auto reason = dict->lookup_str(choice.action);
      if (!reason) {
        return false;
      }
      MenuNode leaf{};
      leaf.id = menu.id + "." + choice.direction;
      leaf.direction = choice.direction;
      leaf.label = zh ? choice.zh : choice.en;
      leaf.enabled = reason->is_empty();
      leaf.kind = leaf.enabled ? MenuKind::Command : MenuKind::Disabled;
      if (leaf.enabled) {
        leaf.command = choice.action;
      }
      else {
        leaf.reason = *reason;
      }
      menu.children.push_back(std::move(leaf));
    }
    root.children.push_back(std::move(menu));
    return true;
  };
  if (!submenu(".keys", "W", zh ? "关键帧" : "Keys", hotbox_choices(key_actions)) ||
      !submenu(".tangents", "E", zh ? "切线" : "Tangents", hotbox_choices(tangent_actions)))
  {
    return false;
  }
  next.menus.push_back(std::move(root));
  return true;
}
