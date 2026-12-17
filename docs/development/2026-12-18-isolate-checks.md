# Windows 独显和分离串行验收

在仓库根目录运行。每次使用程序目录以外的新输出目录。

```powershell
$check = 'tools/axismeld/check_isolation.py'
python -I -B -X utf8 $check --list
python -I -B -X utf8 $check --blender $exe --output $quick
python -I -B -X utf8 $check --blender $exe --output $subset --only scope knife-through --only scope knife-control
python -I -B -X utf8 $check --blender $exe --output $full --all
```

默认四项为 defaults-switch、scope、directories-data、partition-boundary。--only 按首次出现顺序去重。--all 包含关闭组件隔离的对照、书签、拾取、编辑工具、两种图形后端与分离。--shared 只传给目录的 data 和 window。分离各模式分别调用，保存重开保留原脚本内的前后依赖。

同一 Windows 会话内同一时间只允许一批。只顺序启动已有 Python 夹具，宿主由 run_private 放在私有桌面，禁止回退当前桌面。检查脚本退出码、result.json 中的 passed、程序及脚本 SHA-256，并按单进程、stages、runs 或 cases 核对宿主退出码、前台次数与采样。失败即停，查看总 result.json、对应 .log 和同名目录。没有自动重试、断点续跑或旧结果导入。纯测命令为 python -I -B -X utf8 tests/python/axismeld_check_isolation_test.py。
