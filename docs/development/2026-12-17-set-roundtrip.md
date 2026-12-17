# 快速选择集直传往返验收

目的为验证实际安装件、Blender 文件持久化和原生 Maya 宿主三者一致。只读指定合成样本目录的 seed.ma 或 seed.mb，核对 seed 阶段摘要，复制到独立输出区后调用生产接口。串行运行，禁止用用户工程、交互桌面、界面渲染和持久配置。独立执行一个格式不要求另一个存在。

1. 由 native_scene.load 打开合成原件副本。读取两份公共目录，检查 Whole 的两个物体和 Parts 的三域。BoxA 的 e[2] 按样本文件实际端点 [4,5] 核对，另要求点 3 和 BoxB 面 1。Mixed 和 Unsupported 须明确警告，禁止拆组。记录几何、令牌和选集后保存 baseline.blend。
2. 另一进程重开 baseline.blend，核对令牌和成员。无变化 PATCH 的 SHA256 必须等于源。Whole 先 UPDATE 为只含 BoxA 再改名 WholeUpdated，Parts 改名 PartsUpdated。另存 edited.blend，要求旧新令牌接替经文件持久化。
3. 再独立重开 edited.blend，要求几何不变、全选只写两组，不回写对象。选择 BoxA 后跨原范围的更改均须跳过并告警。加入 BoxA 单独新组 PickA，再次只选 BoxA，仅新组写入。恢复 baseline.blend 后仅新建 PickB，独立检验只有新组且未删源组。
4. 在空场景用生产 load 分别重读全改、局部新增和独立新增的 Maya 副本。逐一核对公共目录和网格。最后以独立 mayapy 直接读取合成源和三份输出，检查原始 UUID、成员、节点类型、标记、两个网格的顶点和面环、未支持组及普通集合的原样保留。

输出目录必须不存在。每进程独立临时目录、配置和工作日志。控制器记录二进制哈希、执行状态、各阶段证据和输入输出 SHA。失败保留日志，不得使用旧结果代替新验收。

## 运行

普通 Windows Python 调用。--seed 指向由 axismeld_maya_quick_sets.py 新建的测试目录，含 result.json、seed/catalog.json 与指定的 seed.ma 或 seed.mb。推荐经 Maya 2026.2 实测成功的 maya-qs03。--fixtures 指向仓库 tests/python，若脚本已在该目录可省略。

    python -B -X utf8 axismeld_exchange_roundtrip.py --blender <AxisMeld.exe> --mayapy <2026.2/bin/mayapy.exe> --seed <maya-qs03> --fixtures <tests/python> --output <新目录> --extension ma

省略 --extension 时串行执行 ma 再 mb，可单独指定 mb。单格式执行 load、edit、patch、changed、partial、new 六个独立 AxisMeld 后台进程，最后运行一个独立 mayapy 审核进程。每次外层进程放在独立桌面，AxisMeld 由生产接口调用临时隔离的 Maya 直传进程。

查错先看结果目录 result.json 的最后阶段，再看对应格式和阶段目录中的 events.log、progress.json 或 checks.json。只在所有阶段退出码、进程隔离、文件哈希、成员、UUID 和几何核验都满足时记录 passed。控制器模拟调度仅验证参数及流程分支，不构成实际宿主通过证据。
