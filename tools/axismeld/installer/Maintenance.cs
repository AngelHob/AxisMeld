// SPDX-FileCopyrightText: 2026 AxisMeld Authors
// SPDX-License-Identifier: GPL-2.0-or-later
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using Microsoft.Win32;

internal static class Maintenance
{
    const string Manifest = "AxisMeld-build.json";
    internal const string Helper = "Uninstall.exe";
    const string Launcher = "AxisMeld.exe";
    const string ProductionKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\AxisMeld";
    static readonly StringComparer Paths = StringComparer.OrdinalIgnoreCase;
    static string TestId { get { return Environment.GetEnvironmentVariable("AXISMELD_INSTALL_TEST_ID"); } }
    static string Key {
        get {
            if (TestId == null) return ProductionKey;
            Require(Regex.IsMatch(TestId, @"\A[a-f0-9]{32}\z"), "无效的测试标识。");
            return @"Software\AxisMeldInstallerTests-" + TestId;
        }
    }

    internal static void Require(bool ok, string message)
    {
        if (!ok) throw new InvalidDataException(message);
    }

    internal static string Hash(Stream stream)
    {
        using (var hash = SHA256.Create())
            return BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
    }

    internal static string Digest(string path)
    {
        using (var file = File.OpenRead(path)) return Hash(file);
    }

    internal static void CheckPart(string part)
    {
        Require(part.Length != 0 && part.IndexOfAny(Path.GetInvalidFileNameChars()) < 0 &&
                part.TrimEnd(' ', '.') == part &&
                !Regex.IsMatch(part.Split('.')[0].TrimEnd().ToUpperInvariant(),
                               @"^(CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]|CONIN\$|CONOUT\$)$"),
                "路径中含有无效的文件名。");
    }

    internal static void CheckParent(string path)
    {
        for (var dir = new DirectoryInfo(path); dir != null; dir = dir.Parent)
            Require(dir.Exists && (dir.Attributes & FileAttributes.ReparsePoint) == 0,
                    "请选择已存在、可写且没有重定向的本机目录。");
    }

    internal static void CheckTarget(string dest)
    {
        Require(!String.IsNullOrEmpty(dest) && Regex.IsMatch(dest, @"^[A-Za-z]:\\") &&
                Path.GetFullPath(dest) == dest, @"请使用本机绝对路径，例如 D:\Apps\AxisMeld。");
        foreach (var part in dest.Substring(3).Split('\\')) CheckPart(part);
        if (TestId != null)
            Require(dest.StartsWith(Path.GetTempPath(), StringComparison.OrdinalIgnoreCase),
                    "测试安装只能使用测试临时目录。");
        CheckParent(Path.GetDirectoryName(dest));
        var drive = new DriveInfo(dest.Substring(0, 3));
        Require(drive.DriveType == DriveType.Fixed || drive.DriveType == DriveType.Removable,
                "请选择本机磁盘。");
        if (Directory.Exists(dest)) CheckParent(dest);
        Require(!File.Exists(dest), "目标不是目录。");
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateDirectory(string path, IntPtr attributes);

    internal static string TemporaryFolder(string parent)
    {
        CheckParent(parent);
        string path = Path.Combine(parent, ".am-" + Guid.NewGuid().ToString("N").Substring(0, 20));
        if (!CreateDirectory(path, IntPtr.Zero)) throw new IOException("无法创建临时目录。");
        return path;
    }

    internal static void Exclusive(Action job)
    {
        using (var mutex = new Mutex(false, @"Local\AxisMeld-Maintenance-" + TestId))
        {
            try { Require(mutex.WaitOne(0), "另一个安装或卸载操作正在进行。"); }
            catch (AbandonedMutexException) { }
            try { job(); }
            finally { mutex.ReleaseMutex(); }
        }
    }

    internal static string Registered(string name = "InstallLocation")
    {
        using (var key = Registry.CurrentUser.OpenSubKey(Key))
        {
            if (key == null) return null;
            Require((string)key.GetValue("DisplayName") == "AxisMeld" &&
                    !String.IsNullOrEmpty(key.GetValue("InstallLocation") as string) &&
                    key.GetValue("ManifestSha256") is string && key.GetValue("HelperSha256") is string,
                    "已有卸载登记与 AxisMeld 安装记录不一致。");
            return key.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames) as string;
        }
    }

    // Change only our own key. Restore previous values if writing a field fails.
    static void WriteRegistration(string dest, string version, long size)
    {
        if (version == null) { Registry.CurrentUser.DeleteSubKey(Key); return; }
        string exe = Path.Combine(dest, Launcher);
        string helper = Path.Combine(dest, Helper);
        string command = "\"" + helper + "\"";
        var fields = new Dictionary<string, object> {
            {"DisplayName", "AxisMeld"}, {"DisplayVersion", version}, {"Publisher", "AxisMeld"},
            {"InstallLocation", dest}, {"DisplayIcon", "\"" + exe + "\",0"},
            {"InstallDate", DateTime.Now.ToString("yyyyMMdd", CultureInfo.InvariantCulture)},
            {"EstimatedSize", (int)Math.Min(Int32.MaxValue, (size + 1023) / 1024)},
            {"UninstallString", command}, {"QuietUninstallString", command + " --quiet"},
            {"NoModify", 1}, {"NoRepair", 1}, {"ManifestSha256", Digest(Path.Combine(dest, Manifest))},
            {"HelperSha256", Digest(helper)}
        };
        bool fresh = Registered() == null;
        try
        {
            using (var key = Registry.CurrentUser.CreateSubKey(Key))
            {
                var old = fields.Keys.ToDictionary(n => n, n => key.GetValue(n));
                try { foreach (var f in fields) key.SetValue(f.Key, f.Value); }
                catch
                {
                    foreach (var f in old)
                        if (f.Value == null) key.DeleteValue(f.Key, false);
                        else key.SetValue(f.Key, f.Value);
                    throw;
                }
            }
        }
        catch
        {
            if (fresh) Registry.CurrentUser.DeleteSubKey(Key, false);
            throw;
        }
    }

    // Never follow a link in either an old inventory or a new destination.
    static string SafeFile(string root, string name, HashSet<string> checkedDirs)
    {
        Require(name.IndexOf('\\') < 0, "清单路径无效。");
        foreach (var part in name.Split('/')) CheckPart(part);
        string path = Path.GetFullPath(Path.Combine(root, name));
        Require(path.Length < 260 && path.StartsWith(root + "\\", StringComparison.OrdinalIgnoreCase),
                "路径过长或超出安装目录。");
        for (string dir = Path.GetDirectoryName(path); !Paths.Equals(dir, root); dir = Path.GetDirectoryName(dir))
        {
            if (!checkedDirs.Add(dir)) break;
            Require(!File.Exists(dir), "目录已被文件占用：" + dir);
            if (Directory.Exists(dir))
                Require((File.GetAttributes(dir) & FileAttributes.ReparsePoint) == 0, "目录含重定向：" + dir);
        }
        Require(!Directory.Exists(path) && (!File.Exists(path) ||
                (File.GetAttributes(path) & FileAttributes.ReparsePoint) == 0), "文件路径冲突：" + name);
        return path;
    }

    sealed class Build
    {
        public int schemaVersion { get; set; }
        public string executable { get; set; }
        public string buildId { get; set; }
        public string sourceCommit { get; set; }
        public string source { get; set; }
        public string binarySha256 { get; set; }
        public List<Entry> files { get; set; }
    }

    sealed class Entry
    {
        public string path { get; set; }
        public string sha256 { get; set; }
    }

    // Verified against the Selection release ZIP (docs/compatibility/2026-12-18-selection-acceptance.md).
    // Never infer ownership of obsolete ZIP files from a locally editable manifest alone.
    const string SelectionManifest = "f95dd686e00f6ab42ff0e2212499d4d511392c55a0a432c3ae81c59f40fe72b3";

    // Complete published manifest digests. Apply still checks every file before moving it.
    // See the corresponding versioned Windows receipts under docs/compatibility.
    const string Preview011Manifest = "b9fd4d98031f01f27270daf236df5456fae489ebd8a8dae8bc9c3b53a6571ddd";
    const string Preview012Manifest = "95db72df8ec8aaf78b5c80fa22a365ff06bc8164af59f5a9c3e9437c00af0c54";
    const string Preview013Manifest = "d4f47b1b1fa446e3f4f2a6b30e7180573d38073343bf5ec26ed9d2970baa5150";

    static bool RuntimeFile(string name)
    {
        return Regex.IsMatch(name,
            @"\A(?:[0-9]+\.[0-9]+|blender\.(?:shared|crt))/|\Aoculus\.json\z|\.(?:exe|dll|pyd|py|pyc|pyo)\z",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
    }

    static Dictionary<string, string> Inventory(string dest, bool registered, bool uninstall,
                                                out bool trusted)
    {
        trusted = registered;
        var entries = new Dictionary<string, string>(Paths);
        if (!Directory.Exists(dest)) {
            Require(!registered, "找不到已登记的安装目录。");
            return entries;
        }
        var dirs = new HashSet<string>(Paths);
        string manifest = SafeFile(dest, Manifest, dirs);
        if (!registered && !File.Exists(manifest) && Directory.Exists(Path.Combine(dest, "portable", "config")) &&
            !File.Exists(Path.Combine(dest, Launcher)) && !File.Exists(Path.Combine(dest, Helper)))
            return entries;
        const int limit = 32 * 1024 * 1024;
        Require(File.Exists(manifest), "该目录没有可识别的 AxisMeld 发行清单，请选择其他目录。");
        string digest;
        Build build;
        using (var input = File.OpenRead(manifest))
        {
            Require(input.Length < limit, "旧版安装清单过大。");
            digest = Hash(input);
            if (registered) Require(Registered("ManifestSha256") == digest, "安装清单已被修改，未更改任何文件。");
            else trusted = digest == SelectionManifest || digest == Preview011Manifest ||
                           digest == Preview012Manifest || digest == Preview013Manifest;
            input.Position = 0;
            var json = new JavaScriptSerializer { MaxJsonLength = limit };
            using (var reader = new StreamReader(input)) build = json.Deserialize<Build>(reader.ReadToEnd());
        }
        Require(build.schemaVersion == 1 && build.executable == Launcher && build.buildId.StartsWith("axismeld-") &&
                Regex.IsMatch(build.sourceCommit, "^[0-9a-f]{40}$") &&
                build.source == "https://github.com/AngelHob/AxisMeld/tree/" + build.sourceCommit,
                "无法识别已有安装。");
        foreach (var item in build.files)
        {
            Require(Regex.IsMatch(item.sha256, "^[0-9a-f]{64}$"), "旧文件摘要无效。");
            entries.Add(item.path, item.sha256);
        }
        Require(entries.ContainsKey(Launcher) && entries[Launcher] == build.binarySha256, "启动程序记录无效。");
        string exe = SafeFile(dest, Launcher, dirs);
        if (!uninstall) Require(File.Exists(exe) && Digest(exe) == build.binarySha256,
                                "启动程序已修改或缺失，未覆盖原目录。");
        entries.Add(Manifest, digest);
        if (registered) entries.Add(Helper, Registered("HelperSha256"));
        return entries;
    }

    static void Move(string from, string to, string name)
    {
        string path = Path.GetFullPath(Path.Combine(to, name));
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        File.Move(Path.Combine(from, name), path);
    }

    static void Prune(string root, IEnumerable<string> names)
    {
        var dirs = new HashSet<string>(Paths);
        foreach (string name in names)
            for (string dir = Path.GetDirectoryName(Path.GetFullPath(Path.Combine(root, name)));
                 dir != null && !Paths.Equals(dir, root); dir = Path.GetDirectoryName(dir))
                if (!dirs.Add(dir)) break;
        dirs.Add(root);
        foreach (var dir in dirs.OrderByDescending(x => x.Length))
        {
            try
            {
                if (Directory.Exists(dir) && (File.GetAttributes(dir) & FileAttributes.ReparsePoint) == 0 &&
                    !Directory.EnumerateFileSystemEntries(dir).Any()) Directory.Delete(dir);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    // Setup always deletes stage. Take the file out of the live tree before hashing it:
    // an editor can replace a pathname while a delete-sharing read handle is still open.
    static void UndoAddition(string dest, string backup, string name, string expected, Func<Stream, string> hash)
    {
        string path = Path.Combine(dest, name);
        string held = Path.Combine(backup, ".am-" + Guid.NewGuid().ToString("N").Substring(0, 20));
        File.Move(path, held);
        try
        {
            using (var file = File.OpenRead(held))
                if (hash(file) != expected) throw new IOException("文件已被修改。");
            File.Delete(held);
        }
        catch
        {
            // File.Move never replaces a concurrent save. Keep both versions if necessary.
            try { File.Move(held, path); }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
            {
                throw new IOException("原位恢复失败，文件保留在 " + held, e);
            }
            throw;
        }
        if (File.Exists(path)) throw new IOException("回退期间文件被重新保存。");
    }

    internal static void Rollback(string dest, string backup, List<string> added, List<string> removed,
                                  Dictionary<string, string> incoming, Func<Stream, string> hash)
    {
        string conflict = null;
        void Restore(string name, bool undoAddition)
        {
            try
            {
                if (undoAddition) UndoAddition(dest, backup, name, incoming[name], hash);
                else Move(backup, dest, name);
            }
            catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
            {
                if (conflict == null) conflict = name + " (" + e.Message + ")";
            }
        }
        // Apply installs the new launcher last. If it stays live, leave its runtime intact.
        int next = added.Count - 1;
        if (next >= 0 && Paths.Equals(added[next], Launcher)) Restore(added[next--], true);
        if (conflict == null)
        {
            for (int i = next; i >= 0; i--) Restore(added[i], true);
            // Launcher was removed first. Keep it in backup if the runtime is incomplete.
            for (int i = removed.Count - 1; i >= 0; i--)
                if (conflict == null || !Paths.Equals(removed[i], Launcher)) Restore(removed[i], false);
        }
        if (conflict != null)
            throw new IOException("回退未完成，请勿启动程序。请先备份安装目录并检查冲突文件：" +
                                  conflict + "\n回退备份目录：" + backup);
    }

    // Do not recursively remove the destination, even on rollback. The only files moved
    // out of it are those present and identical to the previous shipping inventory.
    internal static void Apply(string dest, string stage, Dictionary<string, string> incoming,
                               string version, long bytes, CancellationToken cancel)
    {
        CheckTarget(dest);
        bool uninstall = stage == null;
        string installed = Registered();
        Require(installed == null ? !uninstall : Paths.Equals(installed, dest),
                "请在已登记的目录更新，或先卸载原版：" + installed);
        bool trusted;
        var previously = Inventory(dest, installed != null, uninstall, out trusted);
        var outgoing = new List<string>();
        var dirs = new HashSet<string>(Paths);
        foreach (var row in previously)
        {
            cancel.ThrowIfCancellationRequested();
            bool obsolete = !uninstall && !incoming.ContainsKey(row.Key);
            bool runtime = obsolete && RuntimeFile(row.Key);
            if (obsolete && !trusted && !runtime) continue;
            string path = SafeFile(dest, row.Key, dirs);
            if (!File.Exists(path)) continue;
            if ((!obsolete || trusted) && Digest(path) == row.Value)
                outgoing.Add(row.Key);
            else if (runtime)
                throw new InvalidDataException("发现无法安全移除的旧版程序文件：" + row.Key +
                    (installed == null ? "。请选择全新的安装目录，或先备份并移开该文件。" : "。请先备份并移开该文件。"));
        }
        var replaceable = new HashSet<string>(outgoing, Paths);
        foreach (var name in incoming.Keys)
        {
            string path = SafeFile(dest, name, dirs);
            Require(!File.Exists(path) || replaceable.Contains(name), "请先备份并移开有冲突的文件：" + name);
        }
        string shortcut = Registered("Shortcut");
        string linkHash = Registered("ShortcutSha256");
        string backup = TemporaryFolder(Path.GetDirectoryName(dest));
        var removed = new List<string>();
        var added = new List<string>();
        bool existed = Directory.Exists(dest);
        try
        {
            cancel.ThrowIfCancellationRequested();
            if (!existed && !CreateDirectory(dest, IntPtr.Zero))
                throw new IOException("无法创建安装目录。");
            foreach (var name in outgoing.OrderBy(n => Paths.Equals(n, Launcher) ? 0 : 1))
            {
                Move(dest, backup, name);
                removed.Add(name);
                Require(Digest(Path.Combine(backup, name)) == previously[name], "文件在更新期间发生变化：" + name);
            }
            foreach (var name in incoming.Keys.OrderBy(n => Paths.Equals(n, Launcher) ? 1 : 0))
            {
                Move(stage, dest, name);
                added.Add(name);
            }
            WriteRegistration(dest, version, bytes);
        }
        catch
        {
            Rollback(dest, backup, added, removed, incoming, Hash);
            if (!existed) Prune(dest, added);
            Prune(backup, outgoing);
            throw;
        }
        if (uninstall)
        {
            try
            {
                if (shortcut != null) CheckTarget(Path.GetDirectoryName(shortcut));
                if (shortcut != null && Paths.Equals(Path.GetFileName(shortcut), "AxisMeld.lnk") &&
                    File.Exists(shortcut) && Digest(shortcut) == linkHash)
                {
                    File.Delete(shortcut);
                }
            }
            catch (Exception) { /* Never delete an inaccessible or customized link. */ }
        }
        foreach (var name in removed)
        {
            try { File.Delete(Path.Combine(backup, name)); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
        Prune(backup, removed);
        Prune(dest, removed);
    }

    internal static void RecordShortcut(string dest, string link)
    {
        Require(Paths.Equals(Registered(), dest), "安装位置已改变。");
        using (var key = Registry.CurrentUser.OpenSubKey(Key, true))
        {
            key.SetValue("Shortcut", link);
            key.SetValue("ShortcutSha256", Digest(link));
        }
    }
}
