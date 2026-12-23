# 命令叠加阶段的键位对照（自动生成）

由 `tools/utils/axismeld_input_audit.py` 从当前源码生成。运行 `--check` 检查漂移。

此页记录最终过滤前的差异，仍含将被移除的原生入口和待启用的模板。查询实际出厂键位请看[最终键图](2026-12-23-017-keyboard.md)。本轮人工状态为 **not_reassessed**，原有人工结果保持不变。

JSON 同名文件保留事件值、实际 keymap/区域/顺序/操作属性、来源、差异以及原生继承/移除项完整清单。个人配置不读取。

默认命令 135；含别名输入 139；生成 keymap 286；检查未改动的受保护 keymap 172。

| 输入 | 命令 | 生成到的 keymap | 已存参考身份/输入 | 参考比较 |
|---|---|---|---|---|
| Alt+X | view.walk | Object Mode | WalkTool: Alt+X | same_event_definition |
| Shift+LEFT_BRACKET | panel.previous_arrangement | Object Mode | PreviousViewArrangement: Shift+[ | same_event_definition |
| Shift+RIGHT_BRACKET | panel.next_arrangement | Object Mode | NextViewArrangement: Shift+] | same_event_definition |
| Ctrl+Shift+5 | view.use_default_material | 3D View | ToggleUseDefaultMaterial: Ctrl+Shift+5 | same_event_definition |
| Alt+A | view.cycle_rig_display | Pose | CycleDisplayMode: Alt+A | same_event_definition |
| SEVEN | view.scene_lights | 3D View | DisplayLight: 7 | same_event_definition |
| Ctrl+Shift+C | view.create_camera_from_view | Object Mode | CreateCameraFromView: Ctrl+Shift+C | same_event_definition |
| Alt+P | view.persportho | 3D View | CameraModeToggle: Alt+P | same_event_definition |
| BACK_SLASH | view.camera_pan_zoom | Object Mode | TogglePanZoomPress: \ | same_event_definition |
| LEFT_BRACKET | view.undo_view_change | 3D View | UndoViewChange: [, Alt+Z | same_event_definition |
| Alt+Z（别名） | view.undo_view_change | 3D View | UndoViewChange: [, Alt+Z | same_event_definition |
| RIGHT_BRACKET | view.redo_view_change | 3D View | RedoViewChange: ], Alt+Y | same_event_definition |
| Alt+Y（别名） | view.redo_view_change | 3D View | RedoViewChange: ], Alt+Y | same_event_definition |
| HOME | view.default_view | 3D View | GoToDefaultView: Home | same_event_definition |
| , | time.prev_key | 3D View, Pose | PreviousKey: , | same_event_definition |
| . | time.next_key | 3D View, Pose | NextKey: . | same_event_definition |
| Alt+, | time.prev_frame | 3D View, Pose | PreviousFrame: Alt+, | same_event_definition |
| Alt+. | time.next_frame | 3D View, Pose | NextFrame: Alt+. | same_event_definition |
| Alt+V | time.play_pause | 3D View, Pose | PlaybackToggle: Alt+V | same_event_definition |
| Alt+Shift+V | time.start | 3D View, Pose | GoToMinFrame: Alt+Shift+V | same_event_definition |
| UP_ARROW | selection.walk_up | Object Mode | PickWalkUp: Up | same_event_definition |
| DOWN_ARROW | selection.walk_down | Object Mode | PickWalkDown: Down | same_event_definition |
| Left | selection.walk_left | Object Mode | PickWalkLeft: Left | same_event_definition |
| Right | selection.walk_right | Object Mode | PickWalkRight: Right | same_event_definition |
| Shift+G | create.repeat_under_mouse | Object Mode | RepeatLastActionAtMousePosition: Shift+G | same_event_definition |
| Ctrl+Alt+, | time.select_prev_key | Object Mode | SelectPreviousKey: Ctrl+Alt+, | same_event_definition |
| Ctrl+Alt+. | time.select_next_key | Object Mode | SelectNextKey: Ctrl+Alt+. | same_event_definition |
| Shift+T | material.assign_new | 3D View | AssignNewMaterial: Shift+T | same_event_definition |
| Ctrl+F | view.search_commands | 3D View | SearchEngine: Ctrl+F | same_event_definition |
| Ctrl+R | file.create_reference | Object Mode | CreateReference: Ctrl+R | same_event_definition |
| Ctrl+M | window.main_menubar | 3D View | ToggleMainMenubar: Ctrl+M | same_event_definition |
| Shift+M | window.pane_menubars | 3D View | TogglePanelMenubar: Shift+M | same_event_definition |
| Ctrl+Shift+M | window.model_bars | 3D View | ToggleModelEditorBars: Ctrl+Shift+M | same_event_definition |
| Alt+M | hotbox.display_rows | 3D View | FullHotboxDisplay: Alt+M | same_event_definition |
| Ctrl+RMB | context.conversion_hotbox | Mesh, Object Mode | buildConvertMM: Ctrl+RMB | same_event_definition |
| Ctrl+Shift+RMB | context.tool_hotbox | Curve, Lattice, Mesh, Object Mode | buildToolOptionsMM: Ctrl+Shift+RMB | same_event_definition |
| Ctrl+Shift+I | selection.invert | Armature, Curve, Lattice, Mesh, Object Mode, Pose | InvertSelection: Ctrl+Shift+I | same_notation |
| Ctrl+Shift+. | selection.grow_along_loop | Mesh | GrowLoopPolygonSelectionRegion: Ctrl+> (Shift+逗号/句号，US布局); GrowLoopPolygonSelectionRegion: Ctrl+Shift+. | same_event_definition |
| Ctrl+Shift+, | selection.shrink_along_loop | Mesh | ShrinkLoopPolygonSelectionRegion: Ctrl+< (Shift+逗号/句号，US布局); ShrinkLoopPolygonSelectionRegion: Ctrl+Shift+, | same_event_definition |
| Ctrl+F9 | selection.convert_vert | Mesh | ConvertSelectionToVertices: Ctrl+F9 | same_notation |
| Ctrl+F10 | selection.convert_edge | Mesh | ConvertSelectionToEdges: Ctrl+F10 | same_notation |
| Ctrl+F11 | selection.convert_face | Mesh | ConvertSelectionToFaces: Ctrl+F11 | same_notation |
| Alt+5 | display.wire_overlay | Curve, Lattice, Mesh, Object Mode | ToggleWireframeOnShadedCmd: Alt+5 | same_event_definition |
| Z | edit.undo | Curve, Lattice, Mesh, Object Mode | Undo: Z, Ctrl+Z | same_notation |
| Shift+Z | edit.redo | Curve, Lattice, Mesh, Object Mode | Redo: Shift+Z, Ctrl+Y | same_notation |
| Ctrl+Y（别名） | edit.redo | Curve, Lattice, Mesh, Object Mode | Redo: Shift+Z, Ctrl+Y | same_notation |
| Ctrl+C | edit.copy_objects | Object Mode | CopySelected: Ctrl+C | same_notation |
| Ctrl+V | edit.paste_objects | Object Mode | PasteSelected: Ctrl+V | same_notation |
| Ctrl+X | edit.cut_objects | Object Mode | CutSelected: Ctrl+X | same_notation |
| Ctrl+G | edit.group | Object Mode | Group: Ctrl+G | same_notation |
| P | edit.parent | Object Mode | Parent: P | same_notation |
| Shift+P | edit.unparent | Object Mode | Unparent: Shift+P | same_notation |
| Ctrl+D | edit.duplicate | Curve, Mesh, Object Mode | Duplicate: Ctrl+D | same_notation |
| Ctrl+Shift+D | edit.duplicate_special | Object Mode | DuplicateSpecial: Ctrl+Shift+D | same_notation |
| Shift+D | edit.duplicate_repeat_transform | Object Mode | DuplicateWithTransform: Shift+D | same_notation |
| Delete | edit.delete | Curve, Mesh, Object Mode | Delete: Delete | same_event_definition |
| Ctrl+H | display.hide_selected | Object Mode | HideSelectedObjects: Ctrl+H | same_notation |
| Alt+H | display.hide_unselected | Object Mode | HideUnselectedObjects: Alt+H | same_notation |
| Shift+H | display.show_selected | Object Mode | ShowSelectedObjects: Shift+H | same_notation |
| Ctrl+Shift+H | display.show_last_hidden | Object Mode | ShowLastHidden: Ctrl+Shift+H | same_notation |
| H | display.toggle_visibility | Mesh, Object Mode | ToggleVisibilityAndKeepSelection: H | same_notation |
| Ctrl+Alt+H | display.show_components | Curve, Mesh | ShowAllPolyComponents: Ctrl+Alt+H | same_notation |
| Alt+2 | display.viewport_mesh | Curve, Lattice, Mesh, Object Mode | TogglePolygonsOptionCmd: Alt+2 | same_event_definition |
| Alt+1 | display.viewport_curve | Curve, Lattice, Mesh, Object Mode | ToggleNurbsCurvesOptionCmd: Alt+1 | same_event_definition |
| Alt+4 | display.viewport_image_planes | Curve, Lattice, Mesh, Object Mode | ToggleImagePlaneOptionCmd: Alt+4 | same_event_definition |
| Ctrl+1 | display.isolate | Curve, Lattice, Mesh, Object Mode | ToggleIsolateSelect: Ctrl+1 | same_event_definition |
| Shift+F | display.frame_selected_all | Curve, Lattice, Mesh, Object Mode | FrameSelectedWithoutChildrenInAllViews: Shift+F; FrameSelectedInAllViews: Ctrl+Shift+F | same_notation |
| Ctrl+Shift+F | display.frame_children_all | Curve, Lattice, Mesh, Object Mode | FrameSelectedInAllViews: Ctrl+Shift+F | same_notation |
| Shift+A | display.frame_all_panes | Curve, Lattice, Mesh, Object Mode | FrameAllInAllViews: Shift+A | same_notation |
| Alt+F9 | selection.vertex_face_pick | Mesh, Object Mode | SelectVertexFaceMask: Alt+F9 | same_notation |
| F7 | selection.multi_component | Mesh, Object Mode | SelectMultiComponentMask: F7 | same_notation |
| T | transform.show_manipulator | Mesh, Object Mode | ShowManipulators: T | same_event_definition |
| Ctrl+T | transform.universal_tool | Curve, Lattice, Mesh, Object Mode | UniversalManip: Ctrl+T | same_notation |
| Alt+Shift+D | edit.bake_selected | Object Mode | DeleteHistory: Alt+Shift+D | same_notation |
| Alt+UP_ARROW | transform.pixel_up | Mesh, Object Mode | MoveUp: Alt+Up | same_event_definition |
| Alt+DOWN_ARROW | transform.pixel_down | Mesh, Object Mode | MoveDown: Alt+Down | same_event_definition |
| Alt+Left | transform.pixel_left | Mesh, Object Mode | MoveLeft: Alt+Left | same_event_definition |
| Alt+Right | transform.pixel_right | Mesh, Object Mode | MoveRight: Alt+Right | same_event_definition |
| 1 | mesh.preview_base | Mesh, Object Mode | LowQualityDisplay: 1 | same_event_definition |
| 2 | mesh.preview_both | Mesh, Object Mode | MediumQualityDisplay: 2 | same_event_definition |
| 3 | mesh.preview_smooth | Mesh, Object Mode | HighQualityDisplay: 3 | same_event_definition |
| PAGE_UP | display.preview_level_up | Mesh, Object Mode | SmoothingLevelIncrease: Page Up | same_event_definition |
| PAGE_DOWN | display.preview_level_down | Mesh, Object Mode | SmoothingLevelDecrease: Page Down | same_event_definition |
| Ctrl+ACCENT_GRAVE | mesh.toggle_smooth_proxy | Object Mode | SmoothingDisplayToggle: Ctrl+` | same_event_definition |
| Shift+ACCENT_GRAVE | mesh.show_smooth_proxy | Object Mode | SmoothingDisplayShowBoth: Shift+` | same_event_definition |
| Ctrl+Shift+ACCENT_GRAVE | mesh.smooth_proxy.options | Object Mode | SmoothProxy: Ctrl+Shift+` | same_event_definition |
| Ctrl+E | mesh.extrude_region | Mesh | PolyExtrude: Ctrl+E | same_notation |
| Ctrl+B | mesh.bevel_edges | Mesh | BevelPolygon: Ctrl+B | same_notation |
| Ctrl+Alt+Right | mesh.edge_rotate_cw | Mesh | PolySpinEdgeForward: Ctrl+Alt+Right | same_notation |
| Ctrl+Alt+Left | mesh.edge_rotate_ccw | Mesh | PolySpinEdgeBackward: Ctrl+Alt+Left | same_notation |
| Ctrl+Shift+Q | tool.mesh_poly_build | Mesh, Object Mode | QuadDrawTool: Ctrl+Shift+Q | same_event_definition |
| Ctrl+Shift+X | tool.mesh_knife | Mesh, Object Mode | MultiCutTool: Ctrl+Shift+X | same_event_definition |
| Alt+ACCENT_GRAVE | surface.subdiv_copy | Object Mode | CreateSubdivSurface: Alt+` | same_event_definition |
| Alt+Shift+ACCENT_GRAVE | surface.subdiv_copy.options | Object Mode | CreateSubdivSurfaceOptions: Alt+Shift+` | same_event_definition |
| Shift+RMB | context.create_hotbox | Object Mode | contextToolsMM.empty: Shift+RMB | same_event_definition |
| Shift+RMB | context.modeling_hotbox | Curve, Mesh, Object Mode | contextToolsMM.selection: Shift+RMB | same_event_definition |
| Shift+Q | tool.component_mask | Curve, Mesh, Object Mode | SelectComponentToolMarkingMenu: Shift+Q | same_event_definition |
| Alt+Q | tool.polygon_mask | Mesh, Object Mode | SelectPolygonToolMarkingMenu: Alt+Q | same_event_definition |
| Alt+D | selection.clear | Curve, Lattice, Mesh, Object Mode | SelectNone: Alt+D | same_notation |
| Shift+I | display.isolate_selected | Mesh, Object Mode | SelectIsolate: Shift+I | same_event_definition |
| Alt+3 | display.displacement_preview | Object Mode | ToggleDisplacement: Alt+3 | same_event_definition |
| Alt+B | view.cycle_background | 3D View | CycleBackgroundColor: Alt+B | same_event_definition |
| Y | tool.recent | Curve, Lattice, Mesh, Object Mode | NonSacredTool: Y | same_event_definition |
| K | time.virtual_slider | Armature, Curve, Lattice, Mesh, Object Mode, Pose | TimeDraggerToolActivate: K | same_event_definition |
| INSERT | transform.toggle_pivot | Mesh, Object Mode | EnterEditMode: Insert | same_event_definition |
| EQUAL | view.manipulator_larger | 3D View | IncreaseManipulatorSize: =, Shift+= | same_event_definition |
| Shift+EQUAL（别名） | view.manipulator_larger | 3D View | IncreaseManipulatorSize: =, Shift+= | same_event_definition |
| MINUS | view.manipulator_smaller | 3D View | DecreaseManipulatorSize: - | same_event_definition |
| Q | tool.select | Curve, Lattice, Mesh, Object Mode | SelectToolOptions: Q | same_event_definition |
| W | transform.move | Curve, Lattice, Mesh, Object Mode | TranslateToolWithSnapMarkingMenu: W | same_event_definition |
| E | transform.rotate | Curve, Lattice, Mesh, Object Mode | RotateToolWithSnapMarkingMenu: E | same_event_definition |
| R | transform.scale | Curve, Lattice, Mesh, Object Mode | ScaleToolWithSnapMarkingMenu: R | same_event_definition |
| RMB | context.component_hotbox | Curve, Lattice, Mesh, Object Mode | buildObjectMenuItemsNow: RMB | same_event_definition |
| B | selection.soft | Curve, Lattice, Mesh, Object Mode | useBrushResizeKeys: B | conditional_binding |
| D | transform.edit_pivot | Mesh, Object Mode | EnterEditModePress: D | same_event_definition |
| F8 | selection.toggle_component | Armature, Curve, Lattice, Mesh, Object Mode, Particle | SelectToggleMode: F8 | same_notation |
| F9 | selection.vertex_mode | Mesh, Object Mode | SelectVertexMask: F9 | same_notation |
| F10 | selection.edge_mode | Mesh, Object Mode | SelectEdgeMask: F10 | same_notation |
| F11 | selection.face_mode | Mesh, Object Mode | SelectFacetMask: F11 | same_notation |
| Ctrl+A | view.swap_attribute_channel | Armature, Mesh, Object Mode, Pose | ShowAttributeEditorOrChannelBox: Ctrl+A | same_event_definition |
| Ctrl+Shift+A | selection.select_all | Armature, Curve, Lattice, Mesh, Object Mode, Pose | SelectAll: Ctrl+Shift+A; SelectAll: Ctrl+Shift+A | same_event_definition |
| Shift+. | selection.grow | Curve, Mesh, Object Mode | GrowPolygonSelectionRegion: > (Shift+逗号/句号，US布局); GrowPolygonSelectionRegion: Shift+. | same_event_definition |
| Shift+, | selection.shrink | Curve, Mesh, Object Mode | ShrinkPolygonSelectionRegion: < (Shift+逗号/句号，US布局); ShrinkPolygonSelectionRegion: Shift+, | same_event_definition |
| F | view.focus_selected | 3D View | FitSelectedWithoutChildren: F | same_event_definition |
| A | view.frame_all | 3D View | FitAllInActivePanelMMenu: A | same_event_definition |
| Alt+LMB | view.orbit | 3D View | Tumble: Alt+LMB | same_event_definition |
| Alt+MMB | view.pan | 3D View | Track: Alt+MMB | same_event_definition |
| Alt+RMB | view.dolly | 3D View | Dolly: Alt+RMB | same_event_definition |
| 4 | view.wireframe | 3D View | WireframeDisplay: 4 | same_event_definition |
| 5 | view.shaded | 3D View | ShadedDisplay: 5 | same_event_definition |
| SIX | view.material_preview | 3D View | DisplayShadedAndTextured: 6 | same_event_definition |
| F2 | view.menu_set_modeling | 3D View | ShowModelingUI: F2 | same_event_definition |
| F3 | view.menu_set_rigging | 3D View | ShowRiggingUI: F3 | same_event_definition |
| F4 | view.menu_set_animation | 3D View | ShowAnimationUI: F4 | same_event_definition |
| F5 | view.menu_set_fx | 3D View | ShowDynamicsUI: F5 | same_event_definition |
| F6 | view.menu_set_rendering | 3D View | ShowRenderingUI: F6 | same_event_definition |
| Space | hotbox.open | AxisMeld Hotbox | PopHotbox: Space | same_event_definition |
| Shift+Space | view.maximize_panel | 3D View Generic | ToggleZoomInMode: Shift+Space | same_event_definition |
| Ctrl+Space | view.focus_panel | 3D View Generic | ToggleFullScreenMode: Ctrl+Space | same_event_definition |

`same_event_definition` 仅表示与已核实的按键/修饰键/事件值相同；松键说明单独保留。`same_notation` 仅表示与已存输入文本相同；`review_notation_or_difference` 需要核对写法或差异；`conditional_binding` 受 Maya 运行时选项影响。`prose_reference_review` 需要查阅对应文档。

## 操纵器、建模工具与其他编辑器的附加输入

时间轴输入仅在对应区域生效。普通左键清除高亮后继续原生拖帧。键位依据见[时间滑块](../development/2026-12-17-time-slider.md)。

| 输入 | 操作 | keymap |
|---|---|---|
| Ctrl+Alt+MMB / PRESS | view2d.axismeld_fast_pan | View2D Buttons List |
| F / PRESS | outliner.show_active | Outliner |
| Ctrl+Alt+MMB / PRESS | view2d.axismeld_fast_pan | Outliner |
| MMB / CLICK_DRAG | outliner.axismeld_hierarchy | Outliner |
| Shift+LMB / CLICK | view3d.select | 3D View |
| MMB / CLICK_DRAG | anim.axismeld_channel_scrub | 3D View |
| Alt+V / PRESS | anim.axismeld_playback_fallback | 3D View |
| I / PRESS | graph.axismeld_graph_insert | Graph Editor |
| Shift+S / PRESS | anim.axismeld_key_mark_menu | Graph Editor |
| K / PRESS | anim.axismeld_editor_scrub | Graph Editor |
| Ctrl+Left / PRESS | render.axismeld_previous_render_slot | Image |
| Ctrl+Right / PRESS | render.axismeld_next_render_slot | Image |
| 1 / PRESS | node.axismeld_node_collapse | Node Editor |
| 2 / PRESS | node.axismeld_node_connected | Node Editor |
| 3 / PRESS | node.axismeld_node_all | Node Editor |
| , / PRESS | node.axismeld_node_upstream | Node Editor |
| . / PRESS | node.axismeld_node_downstream | Node Editor |
| SLASH / PRESS | node.axismeld_node_both | Node Editor |
| EQUAL / PRESS | node.axismeld_node_zoom_in | Node Editor |
| MINUS / PRESS | node.axismeld_node_zoom_out | Node Editor |
| C / PRESS | node.axismeld_node_link | Node Editor |
| K / PRESS | anim.axismeld_editor_scrub | Dopesheet |
| Alt+BACK_SLASH / PRESS | action.axismeld_reset_playback_range | Dopesheet |
| , / PRESS | action.axismeld_time_navigation PREV_KEY | Dopesheet |
| . / PRESS | action.axismeld_time_navigation NEXT_KEY | Dopesheet |
| Alt+, / PRESS | action.axismeld_time_navigation PREV_FRAME | Dopesheet |
| Alt+. / PRESS | action.axismeld_time_navigation NEXT_FRAME | Dopesheet |
| Alt+V / PRESS | action.axismeld_time_navigation PLAY | Dopesheet |
| Alt+Shift+V / PRESS | action.axismeld_time_navigation START | Dopesheet |
| Alt+T / PRESS | action.axismeld_add_bookmark | Dopesheet |
| Alt+Shift+T / PRESS | action.axismeld_add_bookmark | Dopesheet |
| SEMI_COLON / PRESS | action.axismeld_jump_bookmark | Dopesheet |
| QUOTE / PRESS | action.axismeld_jump_bookmark | Dopesheet |
| Shift+BACK_SLASH / PRESS | action.axismeld_frame_bookmark | Dopesheet |
| Shift+SEMI_COLON / PRESS | action.axismeld_frame_bookmark | Dopesheet |
| Shift+QUOTE / PRESS | action.axismeld_frame_bookmark | Dopesheet |
| Shift+S / PRESS | anim.axismeld_key_mark_menu | Object Mode |
| UP_ARROW / PRESS | view3d.axismeld_walk_control_up | Curve |
| DOWN_ARROW / PRESS | view3d.axismeld_walk_control_down | Curve |
| L / PRESS | transform.axismeld_hold_hull_length | Curve |
| Left / PRESS | view3d.axismeld_walk_control_left | Curve |
| Right / PRESS | view3d.axismeld_walk_control_right | Curve |
| Q / PRESS | view3d.axismeld_return_tool tool.select | Vertex Paint |
| W / PRESS | view3d.axismeld_return_tool transform.move | Vertex Paint |
| E / PRESS | view3d.axismeld_return_tool transform.rotate | Vertex Paint |
| R / PRESS | view3d.axismeld_return_tool transform.scale | Vertex Paint |
| W / PRESS | view3d.axismeld_return_tool transform.move | Weight Paint |
| E / PRESS | view3d.axismeld_return_tool transform.rotate | Weight Paint |
| R / PRESS | view3d.axismeld_return_tool transform.scale | Weight Paint |
| Q / PRESS | view3d.axismeld_return_tool tool.select | Weight Paint |
| Q / PRESS | view3d.axismeld_return_tool tool.select | Sculpt |
| W / PRESS | view3d.axismeld_return_tool transform.move | Sculpt |
| E / PRESS | view3d.axismeld_return_tool transform.rotate | Sculpt |
| R / PRESS | view3d.axismeld_return_tool transform.scale | Sculpt |
| UP_ARROW / PRESS | mesh.axismeld_pick_walk_loop | Mesh |
| DOWN_ARROW / PRESS | mesh.axismeld_pick_walk_loop | Mesh |
| RET / PRESS | mesh.axismeld_connect_tool_commit | Mesh |
| NUMPAD_ENTER / PRESS | mesh.axismeld_connect_tool_commit | Mesh |
| Left / PRESS | mesh.axismeld_pick_walk_loop | Mesh |
| Right / PRESS | mesh.axismeld_pick_walk_loop | Mesh |
| UP_ARROW / PRESS | view3d.axismeld_walk_control_up | Lattice |
| DOWN_ARROW / PRESS | view3d.axismeld_walk_control_down | Lattice |
| Left / PRESS | view3d.axismeld_walk_control_left | Lattice |
| Right / PRESS | view3d.axismeld_walk_control_right | Lattice |
| ACCENT_GRAVE / PRESS | transform.axismeld_tweak_hold | Object Non-modal |
| MMB / CLICK_DRAG | transform.axismeld_tweak_move | Object Non-modal |
| LMB / CLICK | transform.axismeld_axis_select | Generic Gizmo Maybe Drag |
| Shift+LMB / CLICK_DRAG | transform.axismeld_shift_drag | Generic Gizmo Maybe Drag |
| LMB / CLICK_DRAG | transform.axismeld_move_surface_slide | Generic Gizmo Maybe Drag |
| Ctrl+Shift+LMB / CLICK_DRAG | transform.axismeld_move_surface_slide | Generic Gizmo Maybe Drag |
| LMB / PRESS | action.axismeld_clear_time_selection | Time Scrub |
| Shift+LMB / PRESS | action.axismeld_select_time | Time Scrub |
| Alt+Shift+LMB / PRESS | action.axismeld_select_time | Time Scrub |
| R / PRESS | view3d.axismeld_return_tool transform.scale | Grease Pencil Draw Mode |
| Q / PRESS | view3d.axismeld_return_tool tool.select | Grease Pencil Draw Mode |
| W / PRESS | view3d.axismeld_return_tool transform.move | Grease Pencil Draw Mode |
| E / PRESS | view3d.axismeld_return_tool transform.rotate | Grease Pencil Draw Mode |
| MMB / CLICK_DRAG | mesh.axismeld_connect_drag | 3D View Tool: Select Box |
| TAB / PRESS | screen.axismeld_tab_stroke | 3D View Tool: Select Box |
| TAB / PRESS | screen.axismeld_tab_stroke | 3D View Tool: Select Box (fallback) |
| MMB / PRESS | transform.axismeld_axis_drag | 3D View Tool: Move |
| Ctrl+Shift+MMB / PRESS | transform.axismeld_edge_drag | 3D View Tool: Move |
| ESC / PRESS | transform.axismeld_axis_clear | 3D View Tool: Move |
| MMB / PRESS | transform.axismeld_axis_drag | 3D View Tool: Rotate |
| Ctrl+Shift+MMB / PRESS | transform.axismeld_edge_drag | 3D View Tool: Rotate |
| ESC / PRESS | transform.axismeld_axis_clear | 3D View Tool: Rotate |
| MMB / PRESS | transform.axismeld_axis_drag | 3D View Tool: Scale |
| Ctrl+Shift+MMB / PRESS | transform.axismeld_edge_drag | 3D View Tool: Scale |
| ESC / PRESS | transform.axismeld_axis_clear | 3D View Tool: Scale |
| LMB / PRESS | mesh.loopcut | 3D View Tool: Edit Mesh, Loop Cut |
| Shift+LMB / PRESS | mesh.loopcut | 3D View Tool: Edit Mesh, Loop Cut |
| LMB / PRESS | mesh.loopcut | 3D View Tool: Edit Mesh, Offset Edge Loop Cut |
| Shift+LMB / PRESS | mesh.loopcut | 3D View Tool: Edit Mesh, Offset Edge Loop Cut |
| Ctrl+LMB / PRESS | mesh.knife_tool | 3D View Tool: Edit Mesh, Knife |
| Ctrl+MMB / PRESS | mesh.knife_tool | 3D View Tool: Edit Mesh, Knife |
| Ctrl+Shift+LMB / PRESS | mesh.knife_tool | 3D View Tool: Edit Mesh, Knife |
| MMB / CLICK_DRAG | mesh.knife_tool | 3D View Tool: Edit Mesh, Knife |
| Shift+LMB / CLICK_DRAG | mesh.knife_tool | 3D View Tool: Edit Mesh, Knife |
| BACK_SPACE / PRESS | mesh.axismeld_knife_dissolve | 3D View Tool: Edit Mesh, Knife |
| Delete / PRESS | mesh.axismeld_knife_dissolve | 3D View Tool: Edit Mesh, Knife |
| LMB / CLICK_DRAG | mesh.axismeld_empty_tool_select | 3D View Tool: Edit Mesh, Bisect |
| LMB / CLICK_DRAG | mesh.axismeld_empty_tool_lasso | 3D View Tool: Edit Mesh, Bisect |
| LMB / CLICK_DRAG | mesh.axismeld_target_weld | 3D View Tool: Edit Mesh, Target Weld |
| MMB / CLICK_DRAG | mesh.axismeld_crease_drag | 3D View Tool: Edit Mesh, Crease Tool |
| LMB / PRESS | mesh.axismeld_append_polygon | 3D View Tool: Edit Mesh, Append to Polygon |
| MOUSEMOVE / ANY | mesh.axismeld_append_hover | 3D View Tool: Edit Mesh, Append to Polygon |
| LMB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| Shift+LMB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| Ctrl+LMB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| Ctrl+Shift+LMB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| MMB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| Shift+MMB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| Ctrl+MMB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| Ctrl+Shift+MMB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| TAB / PRESS | mesh.axismeld_quad_draw | 3D View Tool: Edit Mesh, Quad Draw |
| MOUSEMOVE / ANY | mesh.axismeld_quad_hover | 3D View Tool: Edit Mesh, Quad Draw |
| LEFT_SHIFT / ANY | mesh.axismeld_quad_hover | 3D View Tool: Edit Mesh, Quad Draw |
| RIGHT_SHIFT / ANY | mesh.axismeld_quad_hover | 3D View Tool: Edit Mesh, Quad Draw |
| LEFT_CTRL / ANY | mesh.axismeld_quad_hover | 3D View Tool: Edit Mesh, Quad Draw |
| RIGHT_CTRL / ANY | mesh.axismeld_quad_hover | 3D View Tool: Edit Mesh, Quad Draw |
| LEFT_ALT / ANY | mesh.axismeld_quad_hover | 3D View Tool: Edit Mesh, Quad Draw |
| RIGHT_ALT / ANY | mesh.axismeld_quad_hover | 3D View Tool: Edit Mesh, Quad Draw |

## 未启用的快捷键模板

这些按键只在首选项中提供配置入口。NONE 表示尚未分配按键。

| 建议按键 | 操作 | keymap |
|---|---|---|
| NONE | transform.move.options | 3D View |
| NONE | transform.rotate.options | 3D View |
| NONE | transform.scale.options | 3D View |
| NONE | hotbox.personal_1 | 3D View |
| NONE | hotbox.personal_2 | 3D View |
| NONE | hotbox.personal_3 | 3D View |
| NONE | hotbox.personal_4 | 3D View |
| Ctrl+Left | anim.axismeld_previous_camera_cut | 3D View |
| Ctrl+Right | anim.axismeld_next_camera_cut | 3D View |
| Ctrl+Left | anim.axismeld_previous_camera_cut | Dopesheet |
| Ctrl+Right | anim.axismeld_next_camera_cut | Dopesheet |
| NONE | view.cycle_through_cameras | Object Mode |
| NONE | view.select_camera | Object Mode |
| Ctrl+PAGE_UP | view3d.axismeld_walk_control_in | Lattice |
| Ctrl+PAGE_DOWN | view3d.axismeld_walk_control_out | Lattice |

## 原生变换中的持键输入

这些按键没有全局 PRESS 命令；仅由原生变换会话拥有，单独按键不修改场景设置。

| 持键 | 原生吸附 | 生效范围 |
|---|---|---|
| X | GRID | AxisMeld preset; Object or Mesh Edit; VIEW_3D WINDOW; Translate/Rotate/Scale; excluding camera-view, cursor and texture-space transforms |
| V | VERTEX | AxisMeld preset; Object or Mesh Edit; VIEW_3D WINDOW; Translate/Rotate/Scale; excluding camera-view, cursor and texture-space transforms |
| J | INCREMENT | AxisMeld preset; Object or Mesh Edit; VIEW_3D WINDOW; Translate/Rotate/Scale; excluding camera-view, cursor and texture-space transforms |

## 按住、松开与人工入口

- PRESS dispatches declared command; result/poll/Undo remain native or adapted; see M3 and input acceptance.
- RMB context session; pointer target/selection/domain choose branch; commit or cancel on release: P/C/K/D/O groups.
- K temporarily scrubs time. Tapping K leaves the current tool unchanged.
- Hold D or toggle Insert for pivot editing. The registered preset removes D annotation shortcuts.
- QWER press selects tool; held key + repeated LMB opens marking menu; owned release/cancel: G-03/G-04/G-07.
- Ctrl+A switches the active attribute and channel views in Object, Mesh Edit, Armature Edit and Pose.
- Ctrl+Shift+A selects objects, components, controls or bones. Pose retains Weight Paint fallbacks.
- Alt + mouse press starts native navigation; drag/release handled by native modal operator.
- PRESS in the 3D View selects a Maya menu set for this session. View and workspace stay unchanged.
- Tap toggles quad; hold opens main menu; center mouse dispatches Views; Space/owned release/cancel: G/MT groups.
- PRESS in the 3D View toggles the matching display mode. Plain Space still belongs to the view hotbox.

[统一人工清单](2026-09-14-manual-test-ledger.md) · [当前 UI/输入阶段](../development/2026-09-29-ui-interaction-shortcuts.md)

## 预留、继承与待核实

预留裸键：X、C、V、J、F12。按逐项原因区分临时交互和缺失能力。

原生继承项标为 `native_inherited_not_maya_verified`；移除项保留原事件值，便于发现 PRESS/双击等差异。

- X / `native_modal_input`：Existing Blender GRID snapping can be held temporarily. Maya sets grid on then off; restoration of prior Blender settings is an explicit adaptation.
- C / `deferred_capability`：Blender EDGE snapping follows mesh edges and is not Maya closest point on arbitrary parametric curves. No equivalent curve-target solver is implemented; do not relabel EDGE as curve snap.
- V / `native_modal_input`：Existing Blender VERTEX snapping can be held temporarily. Target and transform behavior remain native.
- J / `native_modal_input`：Maya toggles incremental snapping on both press/release; Shift+J additionally toggles relative mode. Blender increment settings and units differ.
- F12 / `deferred_capability`：UV selection domain and synchronized viewport UV editing are deferred; mapping F12 to face selection or opening UV Editor would not implement the Maya selection mask.

[输入参考复核说明](../development/2026-10-11-input-reference-review.md)

- Shift+Space still toggles the asset shelf where the 3D View content-region poll rejects Maximize Panel.
- Pose retains the ordered native keymap after its scoped overrides, including Weight Paint fallbacks.
- Same-map RMB native fallback and Shift+RMB create/model dispatch are intentional; verify runtime predicates.
- Frames Space playback stays inactive. Mode/3D View overlaps need handler order and poll.
- Alt+LMB DOUBLE_CLICK edgering_select is removed by current PRESS ownership; requires modal event verification.
- Measure X ruler_remove is removed by reserved-X ownership; DEL remains. Classify before changing.
- Reference same_notation/event_definition compares inputs only, not operation equivalence or release behavior.

## 生成一致性错误

无。仅表示当前绑定位置及受保护 keymap 检查通过。
