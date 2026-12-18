# 停靠交互证据复核

在 axismeld_interaction_audit.observations 的普通分支之前按键转发，使用相同 fetch、decode、image 回调，返回原始 result。程序、入口、外层启动命令和证据清单由 check_interactions 统一校验。在工具 helpers 针对三个键额外绑定 docking_events、bar_controls_events、dock_audit。原始启动器未上报 helpers，不填充该字段。

1. dockRight 和 dockStale 使用 dock_popup_target，分别传 --case right 与 --case stale。要求 candidate 完成标志、未复现、各阶段与 POPUP 输出、命令顺序、实际 CLOSE 参数和 Started 与 Finished 或 Cancelled 配对均正确。核对控制菜单的探针、朝向、坐标、活动页与页签身份。旧菜单场景先显式移除原 35，旧菜单以三页签签名被取消并保留替位 52，新菜单使用两页签签名可关闭 52。仅测试时在内存复核早期 right47 无签名边界，正式所有菜单必须有签名。
2. dockBoundary 使用 dock_boundary，不加开关。核对六次右键的原生操作器序列与锁切换、真实分区菜单、锁定页签、视区热盒和物体菜单。核对锁状态与原生操作 poll、变化计数和模态记录，不把状态栏变化当成菜单。
3. 检查每次截图的实际文件名、日志顺序、统一图幅、PNG 结构及图像摘要关系。允许菜单首次高亮等于第一项，末项与悬停应一致。边界比较使用启动器记录的区域差异计数，原图摘要交给外层，不在审计器重写 PNG 解码器。原脚本未独立记录鼠标点击底层原始报文和运行参数，只核对实际已执行的操作、截图和导出的状态。
4. 在内存中篡改单个记录或替换截图，另用旧红灯与原始记录做离线对照。保持实机结果只读。
