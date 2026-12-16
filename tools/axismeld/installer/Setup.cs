// SPDX-FileCopyrightText: 2026 AxisMeld Authors
// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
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

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateDirectory(string path, IntPtr attributes);

    static Stream Resource(string name)
    {
        return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
    }

    static void Require(bool ok, string message)
    {
        if (!ok) throw new InvalidDataException(message);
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
        Require(Files.ContainsKey("AxisMeld.exe"), "未找到启动程序。");
    }

    internal static string Folder { get { return "AxisMeld-" + Version; } }
    internal static long Megabytes { get { return (total + 1048575) / 1048576; } }

    static string Hash(Stream stream)
    {
        using (var hash = SHA256.Create())
            return BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
    }

    static void CheckPart(string part)
    {
        Require(part.Length != 0 && part.IndexOfAny(Path.GetInvalidFileNameChars()) < 0 &&
                part.TrimEnd(' ', '.') == part &&
                !Regex.IsMatch(part.Split('.')[0].TrimEnd().ToUpperInvariant(),
                               @"^(CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]|CONIN\$|CONOUT\$)$"),
                "路径中含有无效的文件名。");
    }

    static void CheckParent(string path)
    {
        for (var dir = new DirectoryInfo(path); dir != null; dir = dir.Parent)
            Require(dir.Exists && (dir.Attributes & FileAttributes.ReparsePoint) == 0,
                    "请选择已存在、可写且没有重定向的本机目录。");
    }

    static string MakeStage(string dest)
    {
        Require(Regex.IsMatch(dest, @"^[A-Za-z]:\\") && Path.GetFullPath(dest) == dest,
                "请使用本机绝对路径，例如 D:\\Apps\\AxisMeld-Preview。");
        foreach (string part in dest.Substring(3).Split('\\')) CheckPart(part);
        string parent = Path.GetDirectoryName(dest);
        CheckParent(parent);
        var drive = new DriveInfo(dest.Substring(0, 3));
        Require(drive.DriveType == DriveType.Fixed || drive.DriveType == DriveType.Removable,
                "请选择本机磁盘。");
        Require(!Directory.Exists(dest) && !File.Exists(dest), "目标已存在。请给新版本另选目录，旧版会保留。");
        string stage = Path.Combine(parent, ".am-" + Guid.NewGuid().ToString("N").Substring(0, 20));
        Require(Math.Max(dest.Length, stage.Length) + longest + 1 < 250, "安装路径过长，请选择更短的目录。");
        Require(drive.AvailableFreeSpace >= total + 64L * 1024 * 1024, "磁盘空间不足，请更换目录。");
        if (!CreateDirectory(stage, IntPtr.Zero))
            throw new IOException("无法创建安装目录，请确认有写入权限。");
        return stage;
    }

    static void ReadPayload(Stream stream, string stage, CancellationToken cancel, IProgress<int> progress)
    {
        Require(Hash(stream) == archiveHash, "安装包校验失败，请重新获取并核对 SHA-256。");
        stream.Position = 0;
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
        {
            Require(zip.Entries.Count == Files.Count, "安装包文件数量不一致。");
            int last = -1;
            foreach (var entry in zip.Entries)
            {
                cancel.ThrowIfCancellationRequested();
                Require(entry.FullName.StartsWith(Prefix, StringComparison.Ordinal), "压缩包路径无效。");
                string name = entry.FullName.Substring(Prefix.Length);
                Require(Files.ContainsKey(name) && seen.Add(name), "安装清单不一致。");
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
                int percent = seen.Count * 100 / Files.Count;
                if (progress != null && last != percent) progress.Report(last = percent);
            }
        }
    }

    internal static void Install(string dest, CancellationToken cancel, IProgress<int> progress)
    {
        string stage = MakeStage(dest);
        try
        {
            using (var payload = Resource("payload")) ReadPayload(payload, stage, cancel, progress);
            cancel.ThrowIfCancellationRequested();
            CheckParent(stage);
            Directory.Move(stage, dest);
            stage = null;
        }
        finally
        {
            if (stage != null && Directory.Exists(stage))
            {
                CheckParent(stage);
                Directory.Delete(stage, true);
            }
        }
    }

    internal static void Shortcut(string dest, string folder)
    {
        CheckParent(folder);
        string link = Path.Combine(folder, "AxisMeld " + Version + ".lnk");
        string tmp = Path.Combine(folder, ".am-" + Guid.NewGuid().ToString("N") + ".lnk");
        if (File.Exists(link)) throw new IOException("已保留现有同名快捷方式。");
        try
        {
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            dynamic item = shell.CreateShortcut(tmp);
            item.TargetPath = Path.Combine(dest, "AxisMeld.exe");
            item.WorkingDirectory = dest;
            item.Description = "AxisMeld " + Version;
            item.Save();
            File.Move(tmp, link);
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
                return 0;
            }
            if ((args.Length == 2 || (args.Length == 4 && args[2] == "--shortcut-in")) && args[0] == "--install")
            {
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
        Controls.Add(new Label { Text = "安装到新目录", AutoSize = true, Left = 26, Top = 96 });
        target.SetBounds(28, 124, 449, 30);
        string home = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        target.Text = Path.Combine(home, Setup.Folder);
        target.Select(target.TextLength, 0);
        choose.SetBounds(486, 122, 90, 31);
        choose.Text = "浏览…";
        choose.Click += delegate {
            using (var dialog = new FolderBrowserDialog { Description = "选择父目录，安装程序将在其中新建版本目录。", SelectedPath = home })
                if (dialog.ShowDialog(this) == DialogResult.OK)
                    target.Text = Path.Combine(dialog.SelectedPath, Setup.Folder);
        };
        link.SetBounds(29, 164, 450, 28);
        link.Text = "在桌面创建 AxisMeld 快捷方式";
        status.SetBounds(26, 205, 550, 44);
        status.Text = "程序占用约 " + Setup.Megabytes + " MB。已有安装和个人设置将保留。";
        progress.SetBounds(28, 254, 548, 9);
        quit.SetBounds(345, 288, 99, 38);
        quit.Text = "取消";
        quit.Click += delegate { Close(); };
        next.SetBounds(454, 288, 122, 38);
        next.FlatStyle = FlatStyle.Flat;
        next.BackColor = Color.FromArgb(36, 80, 63);
        next.ForeColor = Color.White;
        next.Text = "安装";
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
                status.Text = "正在安装并校验文件    " + p + "%";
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
                target.Enabled = choose.Enabled = link.Enabled = true;
                progress.Value = 0;
            }
        }
    }
}
