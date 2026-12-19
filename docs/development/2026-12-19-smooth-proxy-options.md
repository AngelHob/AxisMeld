# 独立平滑线框代理的创建选项

Maya 2026 的 performSmoothProxy.mel 包含细分次数及镜像选择。将 `maya.modeling.mesh.smooth_proxy.subdiv_proxy.options` / `SmoothProxyOptions` 接到 `mesh.smooth_proxy.options`，由原有 axismeld.smooth_proxy 的 CREATE_OPTIONS 模式打开对话框。正文 CREATE 仍是二级、无镜像。选项只为新建代理设置视口细分 1 至 3 级，以及可选的局部原点 X/Y/Z 镜像，沿用原生非渲染 Mirror，不合并、不裁剪、不切开原件。仅显示预览，不替换渲染网格。

沿用原生 Geometry Nodes 连接和 Subsurf。登记结构不变，已有 smooth_display 签名包含层级，不认领后来由用户改级的代理。创建和再次打开镜像采用对应等级的网格上限，镜像时减半。场景简化限制按实际层级判断，不改用户设置。确认前重查原视区、视层、网格、集合及选择。创建、镜像、求值与登记共用一次事务，异常清理新建数据及临时镜像记录。保留原切换、同时显示和代理显隐管理。

Maya 的 performUnmirrorSmoothProxy.mel 提供正负三个方向共六项。polyUnmirrorSmoothProxy.mel 会删除高模和历史，重新镜像低模。现有代理是附加显示，移除镜像仅关闭已登记的第三个修改器，不存在可安全保留的正负半边。保留 UnmirrorSmoothProxy 正文，不接 UnmirrorSmoothProxyOptions。
