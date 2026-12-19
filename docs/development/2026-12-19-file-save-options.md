# 保存场景与另存场景的本次选项

Maya 2026 的 FileMenu.mel 与 defaultRunTimeCommands.mel 分别把两个选项格交给 fileOptions2 的 Save 和 SaveAs。others/fileOptions.mel 中 Save 涉及增量和压缩，SaveAs 还有默认扩展名、纹理等选项。这里保留先设参数再选文件的流程，只提供本机 .blend 保存选项。保留原保存、另存、保存副本、增量保存及键位，不改偏好或复制外部资源。

| 菜单选项 ID | RTC | 命令 |
| --- | --- | --- |
| maya.common.file.save_scene.options | SaveSceneOptions | file.save.options |
| maya.common.file.save_scene_as.options | SaveSceneAsOptions | file.save_as.options |

共用内部对话框，公共层负责热盒释放。打开时记住源窗口、工作区、屏幕、场景和文件名，继续时重查。选项不跨调用保存。压缩默认不传值，按 wm_files.cc 的 save_set_compress 沿用已有文件标志或新文件偏好。重映射初值读取原生相对路径偏好。保存副本默认关闭，开启仅保留当前工作文件身份，并不防止覆盖同名文件。

继续仅以 INVOKE_DEFAULT 调用 wm.save_as_mainfile，保留修改图像提示、原生文件选择和已有文件警示。保存选项对已保存的普通 .blend 预填当前路径，另存、首次保存和资产文件均由原生 save_set_filepath 建议路径，可能仍显示原名。副本应另选名称。check_existing 用于原生已有文件提示，不能视作防覆盖锁。对话框完成只代表已交接，用户在文件浏览器确认前不会自动写入工程。若用户在原生图像提示中主动保存图像，后续取消浏览器不撤销其图像操作。

集中验收时分别检查取消、已有名称与副本改名、修改过的图像、首次保存、外部切换场景和两次调用间的参数隔离。
