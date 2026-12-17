// SPDX-FileCopyrightText: 2026 AxisMeld Authors
// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using static Maintenance;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("AxisMeld 安装程序")]
[assembly: AssemblyProduct("AxisMeld")]

internal static class Setup
{
    const string Prefix = "AxisMeld-Preview/";
    internal static string Version;
    static string archiveHash;
    static long total;
    static int longest;
    static readonly Dictionary<string, string> Files = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);

    static Stream Resource(string name)
    {
        return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
    }

    static void Inventory()
    {
        using (var reader = new StreamReader(Resource("inventory"), Encoding.UTF8))
        {
            Version = reader.ReadLine();
            archiveHash = reader.ReadLine();
            string line;
            while ((line = reader.ReadLine()) != null)
            {
                string[] parts = line.Split('\t');
                Files.Add(parts[2], parts[0]);
                total = checked(total + long.Parse(parts[1]));
                longest = Math.Max(longest, parts[2].Length);
            }
        }
        Require(Files.ContainsKey("AxisMeld.exe") && Files.ContainsKey(Helper), "未找到启动程序。");
    }

    internal static string Folder { get { return "AxisMeld"; } }
    internal static long Megabytes { get { return (total + 1048575) / 1048576; } }

    static string MakeStage(string dest)
    {
        CheckTarget(dest);
        string parent = Path.GetDirectoryName(dest);
        var drive = new DriveInfo(dest.Substring(0, 3));
        string stage = Path.Combine(parent, ".am-" + new string('0', 20));
        Require(Math.Max(dest.Length, stage.Length) + longest + 1 < 250, "安装路径过长，请选择更短的目录。");
        Require(drive.AvailableFreeSpace >= total + 64L * 1024 * 1024, "磁盘空间不足，请更换目录。");
        return TemporaryFolder(parent);
    }

    static void ReadPayload(Stream stream, string stage, CancellationToken cancel, IProgress<int> progress)
    {
        Require(Hash(stream) == archiveHash, "安装包校验失败，请重新获取并核对 SHA-256。");
        stream.Position = 0;
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
        {
            Require(zip.Entries.Count == Files.Count - 1, "安装包文件数量不一致。");
            int last = -1;
            foreach (var entry in zip.Entries)
            {
                cancel.ThrowIfCancellationRequested();
                Require(entry.FullName.StartsWith(Prefix, StringComparison.Ordinal), "压缩包路径无效。");
                string name = entry.FullName.Substring(Prefix.Length);
                Require(name != Helper && Files.ContainsKey(name) && seen.Add(name), "安装清单不一致。");
                foreach (string part in name.Split('/')) CheckPart(part);
                string actual;
                using (Stream input = entry.Open())
                {
                    if (stage == null) actual = Hash(input);
                    else
                    {
                        string path = Path.GetFullPath(Path.Combine(stage, name));
                        Require(path.StartsWith(stage + "\\", StringComparison.OrdinalIgnoreCase), "安装路径超出范围。");
                        Directory.CreateDirectory(Path.GetDirectoryName(path));
                        using (var file = new FileStream(path, FileMode.CreateNew, FileAccess.ReadWrite,
                                                         FileShare.None, 131072, FileOptions.SequentialScan))
                        {
                            input.CopyTo(file);
                            file.Position = 0;
                            actual = Hash(file);
                        }
                    }
                }
                Require(actual == Files[name], "文件校验失败：" + name);
                int percent = seen.Count * 95 / zip.Entries.Count;
                if (progress != null && last != percent) progress.Report(last = percent);
            }
        }
    }

    static void Uninstaller(string stage)
    {
        using (var input = Resource("uninstaller"))
        {
            Require(Hash(input) == Files[Helper], "卸载程序校验失败。");
            if (stage == null) return;
            input.Position = 0;
            string path = Path.Combine(stage, Helper);
            using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write)) input.CopyTo(output);
            Require(Digest(path) == Files[Helper], "卸载程序写入失败。");
        }
    }

    internal static void Install(string dest, CancellationToken cancel, IProgress<int> progress)
    {
        Exclusive(() => {
            var location = Registered();
            Require(location == null || String.Equals(location, dest, StringComparison.OrdinalIgnoreCase),
                    "请在已登记的目录更新，或先卸载原版：" + location);
            string stage = MakeStage(dest);
            try
            {
                using (var payload = Resource("payload")) ReadPayload(payload, stage, cancel, progress);
                Uninstaller(stage);
                CheckParent(stage);
                Apply(dest, stage, Files, Version, total, cancel);
            }
            finally
            {
                if (Directory.Exists(stage))
                {
                    CheckParent(stage);
                    Directory.Delete(stage, true);
                }
            }
        });
    }

    internal static void Shortcut(string dest, string folder)
    {
        CheckTarget(folder);
        CheckParent(folder);
        string link = Path.Combine(folder, "AxisMeld.lnk");
        string tmp = Path.Combine(folder, ".am-" + Guid.NewGuid().ToString("N") + ".lnk");
        if (File.Exists(link))
        {
            if (Registered("Shortcut") == link && Registered("ShortcutSha256") == Digest(link)) return;
            throw new IOException("已保留现有同名快捷方式。");
        }
        try
        {
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            dynamic item = shell.CreateShortcut(tmp);
            item.TargetPath = Path.Combine(dest, "AxisMeld.exe");
            item.WorkingDirectory = dest;
            item.Description = "AxisMeld";
            item.Save();
            File.Move(tmp, link);
            RecordShortcut(dest, link);
        }
        finally
        {
            if (File.Exists(tmp)) File.Delete(tmp);
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        try
        {
            Inventory();
            if (args.Length == 1 && args[0] == "--verify")
            {
                using (var stream = Resource("payload")) ReadPayload(stream, null, CancellationToken.None, null);
                Uninstaller(null);
                return 0;
            }
            if ((args.Length == 2 || (args.Length == 4 && args[2] == "--shortcut-in")) && args[0] == "--install")
            {
                if (args.Length == 4) CheckTarget(args[3]);
                Install(args[1], CancellationToken.None, null);
                if (args.Length == 4) Shortcut(args[1], args[3]);
                return 0;
            }
            if (args.Length != 0) return 2;
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new InstallerForm());
            return 0;
        }
        catch (Exception error)
        {
            if (args.Length == 0) MessageBox.Show(error.Message, "AxisMeld 安装程序");
            return 1;
        }
    }
}

internal sealed class InstallerForm : Form
{
    readonly TextBox target = new TextBox();
    readonly CheckBox link = new CheckBox();
    readonly Button choose = new Button(), next = new Button(), quit = new Button();
    readonly Label status = new Label();
    readonly ProgressBar progress = new ProgressBar();
    CancellationTokenSource job;
    string installed;

    public InstallerForm()
    {
        SuspendLayout();
        Font = new Font("Microsoft YaHei UI", 10F);
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        Text = "安装 AxisMeld";
        StartPosition = FormStartPosition.CenterScreen;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        ClientSize = new Size(604, 352);
        BackColor = Color.White;
        ForeColor = Color.FromArgb(36, 60, 50);
        var head = new Label { Text = "   AxisMeld", Font = new Font("Segoe UI", 21F, FontStyle.Bold),
                               TextAlign = ContentAlignment.MiddleLeft, Width = 604, Height = 72,
                               ForeColor = Color.FromArgb(220, 239, 201), BackColor = ForeColor };
        Controls.Add(head);
        head.Controls.Add(new Label { Text = Setup.Version + "    /    Windows x64", Left = 245, Top = 22,
                                       Width = 330, Height = 30, Font = Font, TextAlign = ContentAlignment.MiddleRight });
        string current = Registered();
        Controls.Add(new Label { Text = current == null ? "安装目录" : "更新已安装的 AxisMeld", AutoSize = true, Left = 26, Top = 96 });
        target.SetBounds(28, 124, 449, 30);
        string home = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        target.Text = current ?? Path.Combine(home, Setup.Folder);
        target.ReadOnly = current != null;
        choose.Enabled = current == null;
        target.Select(target.TextLength, 0);
        choose.SetBounds(486, 122, 90, 31);
        choose.Text = "浏览…";
        choose.Click += delegate {
            using (var dialog = new FolderBrowserDialog { Description = "选择安装位置，也可直接选择已有的 AxisMeld 目录。", SelectedPath = home })
                if (dialog.ShowDialog(this) == DialogResult.OK)
                    target.Text = String.Equals(Path.GetFileName(dialog.SelectedPath), Setup.Folder,
                                                StringComparison.OrdinalIgnoreCase) ||
                                  File.Exists(Path.Combine(dialog.SelectedPath, "AxisMeld-build.json"))
                                  ? dialog.SelectedPath : Path.Combine(dialog.SelectedPath, Setup.Folder);
        };
        link.SetBounds(29, 164, 450, 28);
        link.Text = "在桌面创建 AxisMeld 快捷方式";
        status.SetBounds(26, 205, 550, 44);
        status.Text = "程序占用约 " + Setup.Megabytes + " MB。更新会保留个人设置、插件和工程。";
        progress.SetBounds(28, 254, 548, 9);
        quit.SetBounds(345, 288, 99, 38);
        quit.Text = "取消";
        quit.Click += delegate { Close(); };
        next.SetBounds(454, 288, 122, 38);
        next.FlatStyle = FlatStyle.Flat;
        next.BackColor = Color.FromArgb(36, 80, 63);
        next.ForeColor = Color.White;
        next.Text = current == null ? "安装" : "更新";
        next.Click += Run;
        Controls.AddRange(new Control[] { target, choose, link, status, progress, quit, next });
        AcceptButton = next;
        CancelButton = quit;
        FormClosing += delegate(object sender, FormClosingEventArgs e) {
            if (job != null)
            {
                e.Cancel = true;
                job.Cancel();
                status.Text = "正在取消并清理临时文件…";
            }
        };
        ResumeLayout(true);
    }

    async void Run(object sender, EventArgs args)
    {
        if (installed != null)
        {
            try
            {
                System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(
                    Path.Combine(installed, "AxisMeld.exe")) { WorkingDirectory = installed, UseShellExecute = false });
                Close();
            }
            catch (Exception e) { MessageBox.Show(this, e.Message, "启动失败"); }
            return;
        }
        string dest = target.Text;
        target.Enabled = choose.Enabled = link.Enabled = next.Enabled = false;
        status.Text = "正在校验安装包…";
        job = new CancellationTokenSource();
        var report = new Progress<int>(p => {
            if (job != null && !job.IsCancellationRequested)
            {
                progress.Value = p;
                status.Text = p >= 95 ? "正在核对旧文件和登记卸载信息…" : "正在安装并校验文件    " + p + "%";
            }
        });
        try
        {
            await Task.Run(() => Setup.Install(dest, job.Token, report));
            installed = dest;
            status.Text = "安装完成。";
            if (link.Checked)
            {
                try { Setup.Shortcut(dest, Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory)); }
                catch (Exception e) { status.Text = "安装完成。未新建快捷方式。" + e.Message; }
            }
            next.Text = "启动 AxisMeld";
            quit.Text = "关闭";
            progress.Value = 100;
        }
        catch (OperationCanceledException) { status.Text = "安装已取消。"; }
        catch (Exception e) { status.Text = "安装失败。"; MessageBox.Show(this, e.Message, Text); }
        finally
        {
            job.Dispose();
            job = null;
            next.Enabled = true;
            if (installed == null)
            {
                target.Enabled = link.Enabled = true;
                choose.Enabled = !target.ReadOnly;
                progress.Value = 0;
            }
        }
    }
}
