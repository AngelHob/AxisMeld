// SPDX-FileCopyrightText: 2026 AxisMeld Authors
// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using static Maintenance;

internal static class Uninstall
{
    [STAThread]
    static int Main(string[] args)
    {
        bool quiet = args.Length > 0 && args[0] == "--quiet";
        try
        {
            string dest = Registered();
            CheckTarget(dest);
            string helper = Path.Combine(dest, Helper);
            string self = Assembly.GetExecutingAssembly().Location;
            string digest = Registered("HelperSha256");
            Require(Digest(self) == digest && Digest(helper) == digest, "卸载程序与已登记的版本不符。");
            if (args.Length == 0 || (args.Length == 1 && quiet))
            {
                Require(String.Equals(self, helper, StringComparison.OrdinalIgnoreCase), "请从原安装目录卸载。");
                if (!quiet && MessageBox.Show("从以下目录卸载 AxisMeld？\n\n" + dest +
                        "\n\n个人设置、插件、工程和修改过的文件将保留。", "卸载 AxisMeld",
                        MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2)
                        != DialogResult.Yes) return 0;
                // The installed executable must exit before Windows can remove it.
                string temp = Path.GetTempPath();
                CheckParent(temp);
                string copy = Path.Combine(temp, "AxisMeld-Uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
                File.Copy(self, copy, false);
                Require(Digest(copy) == digest, "卸载程序校验失败。");
                Process.Start(new ProcessStartInfo(copy, (quiet ? "--quiet" : "--confirmed") +
                              " " + Process.GetCurrentProcess().Id + " " + Registered("ManifestSha256"))
                              { WorkingDirectory = temp, UseShellExecute = false });
                return 0;
            }
            if (args.Length != 3 || (!quiet && args[0] != "--confirmed") ||
                !String.Equals(Path.GetDirectoryName(self), Path.GetTempPath().TrimEnd('\\'),
                               StringComparison.OrdinalIgnoreCase)) return 2;
            try
            {
                using (var parent = Process.GetProcessById(int.Parse(args[1])))
                    Require(parent.WaitForExit(15000), "卸载程序正在运行，请稍后重试。");
            }
            catch (ArgumentException) { /* The original process already exited. */ }
            Exclusive(() => {
                Require(Registered("HelperSha256") == digest && Registered("ManifestSha256") == args[2] &&
                        Registered() == dest, "程序版本已变化，请重试。");
                Apply(dest, null, new Dictionary<string, string>(), null, 0, CancellationToken.None);
            });
            if (!quiet) MessageBox.Show(Directory.Exists(dest) ? "已卸载。保留的文件位于\n" + dest :
                                        "已卸载 AxisMeld。", "AxisMeld");
            return 0;
        }
        catch (Exception e)
        {
            if (!quiet) MessageBox.Show("卸载未完成。请先关闭 AxisMeld 并重试。\n" + e.Message, "AxisMeld");
            return 1;
        }
    }
}
