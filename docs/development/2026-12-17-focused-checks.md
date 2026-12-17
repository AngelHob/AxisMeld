# 按改动分配验证

在同一工作副本中，一人或一个进程负责一个场景的执行，其他开发者读取结果。记录功能、程序与实际加载脚本、场景来源、输入变体、宿主、结果和失败步骤。相同构建、相同场景与相同检查点的成功记录优先复用。只对失败、相关实现变更或缺少证据的部分复跑。原生窗口、文件重开与外部宿主各自记录真正新增的观察，不叠加统计同一份数据。使用以前的 Maya 观测数据时确认资产和脚本约束一致。

## 普通 Python

`python -B tools/axismeld/quickcheck.py` 保留全套入口。加 `--list` 查看所有独立检查名称，`--only` 后写一个或多个名称，使用文件名去掉 .py。按登记顺序运行，重复输入仍只执行一次。未知名称直接报错，不能退回全量。局部运行在输出中标明选中数与总数，不能写作全套通过。

```powershell
python -B tools/axismeld/quickcheck.py --only axismeld_view_isolation_test axismeld_isolation_source_test axismeld_isolation_consistency
```

每个检查仍用独立解释器。此工具不缓存成功、不推断测试依赖，也不在同事的工作目录中写入状态。每次发包对最终归档的入口与安装升级单独取证。多个图形宿主在同一台机器上串行调度。
