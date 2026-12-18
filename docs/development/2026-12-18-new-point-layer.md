# 首次点身份写入的独立对照

现行 component_tracking.capture 在 POINT 单域中按 BMesh 迭代序给成员和非成员分别编号，再用 token 前六位作异或盐、_encode 写入 FLOAT_VECTOR。新入口仅在主线程、有效 wrapped 编辑网格、十万至一百万点、严格保留名及非空 0/1 bytes 时可成功。既有层即使域或类型不同也不能覆盖。旧版无入口继续走 Python。

## core

用十万点、一个三角面和普通用户标记，打乱一个顶点索引，令选择掩码独立于实际选择。对相同 token 先用不暴露新方法的转发对象执行 Python capture，再释放该新层，直接调用原生入口。逐点与 _encode 期望、旧层字节对照，另核实全选和高位盐。重复调用、跨域重名、同域错类型、错误名称与掩码、非主线程、未包裹 BMesh 都应无写入。比较保留层及用户数据、几何和选择状态。

真实 evidence.capture 在已生成新点层、尚未提交拓扑前注入一次 Python 异常。确认当时确有正确层，异常原样传播，旧层全部保留且无残留。另用真实未代理包装网格确认成功路径跳过 Python 逐点编码。只覆盖首次写层和上层异常清理，不触发内存不足，不重复增减、撤销或保存验收。

## bounds

按次建空边面点云并及时释放，验证 99,999 和 1,000,001 点拒绝、1,000,000 点允许。上界仅单个末点为成员，逐点校验。按需单独运行，避免重复占用内存。

```powershell
python -B -X utf8 "$stage/tests/python/axismeld_new_point_layer.py" --blender $exe --fixtures $t --output "$out/core"
python -B -X utf8 "$stage/tests/python/axismeld_new_point_layer.py" --blender $exe --fixtures $t --output "$out/bounds" --case bounds
```

$t 指向仓库 tests/python，$stage 为候选根。每次使用全新输出目录，私有桌面离线后台运行。记录 events.log 和 result.json，要求退出正常、无前台窗口且检查标记存在。
