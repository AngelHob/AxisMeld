# Q/W/E/R 镜像选项

Maya 2026 commonReflectionOptionsPopup.mel 的北侧复选项控制 symmetricModelling 总开关，并在打开时执行对称选择。Blender 的 Mesh.use_mirror_x/y/z 是独立位，use_mirror_topology 是配对策略。这里保留各轴组合和当前选择，将北侧原有摘要明确标为“镜像选项…”，无总开关勾选。World 保持不可用。此处调整的是 Blender 网格编辑镜像，不处理雕刻、镜像修改器或自动对称选择。

原生 VIEW3D_PT_tools_meshedit_options_transform 同时显示自动合并、属性校正等无关设置，仅绑定活动网格。为保留现有多网格语义，复用该面板的实际 RNA 控件，由 wm.call_panel 打开仅含镜像的原生弹出面板。无常驻栏、快捷键、工作区切换或新数据。仅 VIEW_3D 编辑网格开放，按唯一网格数据各显示一行及数据名，局部 X/Y/Z 各自可切换，至少一轴打开后才可用拓扑匹配。共有网格数据的所有物体共享设置。弹窗每行只编辑对应网格，子环原有轴项仍批量切换。若有非本地可写数据则拒绝进入，刷新时重新读取目标并检查权限。

tools.{select,move,rotate,scale}.symmetry.options 绑定 symmetry.options，tool_actions 自动注册，状态摘要仍显示关闭、开启轴或混合。保留原摘要 ID 和北向，不回放成批量写操作。点开不写入，属性点击即时生效，关闭不回滚；沿用原生属性更新与撤销路径，不额外压栈，不承诺编辑模式的几何撤销栈会记录每个镜像位。

待统一验收四个环及原工具菜单、连续改轴与拓扑、子环勾选刷新、撤销实际行为、混合多网格和共享网格、只读、退出和切模式、中文窄窗与原位关闭。未执行验证。
