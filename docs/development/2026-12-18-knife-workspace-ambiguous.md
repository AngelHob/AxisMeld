# 持刀时目标工作区有两块 3D 视图

现有 axismeld_knife_workspace 验证一对一切换，未验证目标视图不唯一时的保护。使用工作区菜单实际触发的 axismeld.choose_workspace，未模拟点击顶栏。space_axismeld_layout.py 的该操作器提交请求后即可返回 FINISHED，实际换页异步进行。不能把返回值当作屏幕已经切换或已拒绝。

1. 私有桌面单窗口中复制当前 Maya 工作区，目标页用原生 area_split 分成两个 3D 视区。保留两个区域的身份并确认均有各自的可用窗口与 RegionView3D。回到单视图源页进入编辑模式，选中待切四边面，先用菜单空载往返，核对页面、区域、场景、视层和几何。
2. 在源页三次落点，移动到未落刀位置后 Ctrl+D，核实未切副本存在、刀具仍活动。再请求同一目标。全过程采样实际页面和视区，等待超过当前异步恢复的正常重试时段。要求保留源区、唯一刀具、点边面、选择、会话身份、撤销边界和恢复保护。若误切换、模态丢失或区域改变，记录失败并停止，不向歧义页继续送键。
3. 在同一源视图按 Q，只允许原件生成预定的两张五边面，副本保持未切，合计一个历史步。用同一菜单实际进入原先的双视图页，确认未重建视区，随后在该页一次原生撤销回到原始未切原件并移除副本。

只覆盖两个 3D 视图的歧义，不覆盖零视图、同名工作区、物理鼠标点菜单或多系统窗口。运行 python -I -B -X utf8 axismeld_knife_workspace_ambiguous.py --blender <程序> --fixtures <仓库 tests/python> --output <全新目录>。保留 history.jsonl、states.jsonl、progress.jsonl、截图、events.log 和 result.json。
