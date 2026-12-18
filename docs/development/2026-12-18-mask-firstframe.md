# 双视区副本首帧的可审计回读

masked44/copy-flip 的 coords-first 与 invalid-first 在 screen.screenshot 前为 [1,1]，截图返回时为 [2,2]，色标也进入热帧。首帧没有得到证实。原三次热帧仍然有效。保留原始回执。

## 捕获点

area.cc:613 的每区 POST_PIXEL 保留原计数和颜色，不直接取叠加层作为场景图。draw_context.cc:1625 绑定 overlay_fb，gpu_viewport.cc:446–481 才组合渲染色与叠加。wm_draw.cc:1172–1206 先将所有非重叠视区贴至窗口，再执行活动区域的绘制光标回调。使用 WindowManager.draw_cursor_add 注册只读回调，沿用原用例的鼠标留在左视区，不额外注入鼠标事件。窗口合成时从 active_framebuffer_get 读取一张完整窗口的 RGBA8，单次覆盖双视区。包括完整区域内容与标记，不承诺覆盖随后才画的浮层、软件光标或桌面界面。

- 每阶段只保留首个合格的原始窗口缓冲。首帧必须同时达到两区计数 [1,1]，热帧两区各至少 12。读前读后直接拷贝计数，不借用定时器时的数值。漏帧、回调缺失、尺寸错误、色标变化均不能通过。无需活动窗口以外的取图权限。
- 回调内无操作器、无写盘、无额外重绘。不持有 GPU 资源，使用独立字节副本。在原定时器中将缓存写成 PNG，保留 RGB，窗口 alpha 固定不透明。保持原布局、坐标、8 倍抗锯齿、坐标更新与等规模绕序翻转或网格替换。原来的五张 PNG 均重新从文件读回，校验全部 RGB，再用原 7×7 中位数、原阈值、逐视图 24 个采样点判断。
- 保持事件顺序、capture 字段、帧字段、原 verdict 及五个文件名。独立运行可从主树取 helpers，整批审计须使用本次实际运行脚本的哈希。回调不工作或两区没有共同首帧时直接记录失败，不回退到截图、第二帧或人工拼接。

运行 python -I -B -X utf8 axismeld_masked_validity.py --fixtures <tests/python> --blender <exe> --case flip --output <新目录>。另一个变体为 --case replace。两项均已在私有桌面的 Vulkan 窗口验证。两区第一帧计数均为 1，标记颜色、画面和 PNG 回读一致，进程正常退出。
