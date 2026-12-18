# layers 发布验收组

保留 isolation、join、active、points 的 56 项及 QUICK。--group layers 和 --all 追加 live-layer、live-layer-plain、layer-publish、sparse-user、owned-layer，共五个入口。普通复制只在 live-layer-plain 明确传入 --plain。发布与稀疏复制固定 --case all。owned-layer 只接受候选模式。五个入口显式传入 runner 解析后的 --fixtures，复用原有串行子进程和可执行文件、脚本摘要检查。

在 verify 中调用 verify_layers，沿用既有监控字段整数检查。发布四个子进程分别验收。verify_layer_files 独立核对宿主日志、无重复键的逐行状态、阶段顺序和分支、异常、保存的 blend 摘要及稀疏夹具摘要。检查用户替换值、重开状态、目录恢复、稀疏回退路径。普通复制没有保存工程，通过专属阶段和版本字段与常规模式区分。宿主模块摘要仅核对字段、格式及同次发布的跨进程一致性，不能代替安装包文件清单。

仅增加组常量、verify 分支及启动参数和回执校验入口。不改解析、续跑和锁策略。离线用例包括候选 CLI 契约、完整模拟证据和篡改检测。离线通过不表示 61 项已在宿主完成。
