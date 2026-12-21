// SPDX-FileCopyrightText: 2026 AxisMeld Authors
// SPDX-License-Identifier: GPL-2.0-or-later
// Compile with Maintenance.cs only. No setup, uninstall or registry calls.
using System;
using System.Collections.Generic;
using System.IO;
using static Maintenance;

internal static class TestRollback
{
    static void Check(string mode)
    {
        string root = TemporaryFolder(Path.GetTempPath());
        string dest = TemporaryFolder(root), backup = TemporaryFolder(root), stage = TemporaryFolder(root);
        const string launcher = "AxisMeld.exe", first = "first.txt", last = "last.txt";
        var removed = new List<string> { launcher, first, last };
        var added = new List<string>();
        var incoming = new Dictionary<string, string>();
        foreach (string name in removed) File.WriteAllText(Path.Combine(backup, name), "old");
        string target = Path.Combine(dest, last);
        bool uninstall = mode == "uninstall";
        if (!uninstall)
        {
            foreach (string name in new[] { first, last, launcher })
            {
                string path = Path.Combine(dest, name);
                File.WriteAllText(path, "new");
                incoming.Add(name, Digest(path));
                added.Add(name);
            }
        }
        bool saving = mode == "save" || mode == "two-edits";
        if (mode == "edit" || mode == "two-edits" || uninstall) File.WriteAllText(target, "user");
        bool complete = mode == "normal";
        bool lockedLauncher = mode == "launcher";
        int checks = 0;
        string SaveDuringHash(Stream stream)
        {
            // Rollback reads the newly installed launcher first, then last.txt.
            if (++checks == 2)
            {
                string save = Path.Combine(root, "editor.tmp");
                File.WriteAllText(save, "second edit");
                if (File.Exists(target)) File.Replace(save, target, null);
                else File.Move(save, target);
            }
            return Hash(stream);
        }
        Func<Stream, string> digest = Hash;
        if (saving) digest = SaveDuringHash;
        using (var handle = lockedLauncher ? File.OpenRead(Path.Combine(dest, launcher)) :
                            mode == "lock" ? File.OpenRead(target) : null)
        {
            try
            {
                Rollback(dest, backup, added, removed, incoming, digest);
                Require(complete, "Conflict not reported");
            }
            catch (IOException error)
            {
                Require(!complete && error.Message.Contains(backup) &&
                        error.Message.Contains(lockedLauncher ? launcher : last), error.Message);
            }
        }
        Require(Directory.GetFileSystemEntries(stage).Length == 0, "Rollback cannot rely on staging");
        Directory.Delete(stage);
        Require(File.ReadAllText(Path.Combine(dest, first)) == (lockedLauncher ? "new" : "old"),
                "Unrelated file has wrong version");
        Require(File.ReadAllText(Path.Combine(complete ? dest : backup, launcher)) == "old", "Wrong launcher");
        Require(File.Exists(Path.Combine(dest, launcher)) == (complete || lockedLauncher), "Mixed installation can launch");
        if (lockedLauncher)
        {
            Require(File.ReadAllText(Path.Combine(dest, launcher)) == "new", "Changed live launcher");
            Require(File.ReadAllText(Path.Combine(backup, first)) == "old", "Incomplete backup");
        }
        string expected = saving ? "second edit" : complete ? "old" : mode == "lock" || lockedLauncher ? "new" : "user";
        Require(File.ReadAllText(target) == expected, "Lost data");
        if (!complete) Require(File.ReadAllText(Path.Combine(backup, last)) == "old", "Backup lost");
        var retained = Directory.GetFiles(backup, ".am-*");
        Require(retained.Length == (mode == "two-edits" ? 1 : 0), "Unexpected recovery files");
        if (mode == "two-edits") Require(File.ReadAllText(retained[0]) == "user", "Original edit lost");
        Directory.Delete(root, true);
        Console.WriteLine(mode + " passed");
    }

    static void Main()
    {
        foreach (string mode in new[] { "normal", "lock", "edit", "uninstall", "launcher", "save", "two-edits" })
            Check(mode);
    }
}
