# File → View Image / View Sequence

Maya 2026 startup/FileMenu.mel 与 defaultRunTimeCommands.mel 第 653–667 行调用 launchImageViewer 0/1。launchImageViewer.mel 均让用户选一个文件。AxisMeld 保留菜单、热盒中两个源 ID，与原有数据预览和渲染播放分开。选择器只接已有静止图像或连续编号的静止图序列。不会读取 Maya 外部查看器设置，不调用系统关联。

使用 bl_operators/screen_play_rendered_anim.py 的 INTERNAL 路径，只允许本次 bpy.app.binary_path。creator_args.cc 的 -a 直接进入 WM_main_playanim 并退出，后续参数交给 wm_playanim.cc。沿用当前 GPU 后端，-m 按需从磁盘取图，-c 限制帧缓存，-f 使用当前工程帧率。单图 -s 1 -e 1 明确限制帧数。序列不传 -s/-e，唯一绝对文件名决定首帧，原生按扩展名前最后一段数字顺序前进，遇缺失停止。不查找起始编号之前的图片，不读取时间轴区间，不处理视频和非连续序列。只启动本程序独立播放进程，继承当前环境与桌面，不传 shell、工程、用户命令或外部程序。

选择器未确认、无来源执行、发起窗口或工程改变、后台、非支持后缀、过长路径、图像无效、序列缺下一帧均不启动。选定图片和序列下一帧经 imbuf.load 单独读入后立即释放，不申请 Image ID，不改任一图像、时间线或场景。仅校验入口，后续播放解码由原生播放器负责。热盒走现有同步文件选择器与指针释放保护，命令不得列入最近重放或携带路径。主菜单保留原 File 分组。

定向验收用相邻 0001、0002、0003 和间隔后的 0005。顶栏从 0002 查看单图，热盒从 0002 播序列只应见 0002、0003。取消、工程、伪装成图片的文本、最后一帧单独选序列均不启动。查看前后核对原 Image ID 与未保存编辑、工程路径、脏状态、当前帧和范围。既有 Data Previews 与 Render 播放入口保留。
