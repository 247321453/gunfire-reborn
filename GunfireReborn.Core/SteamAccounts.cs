using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security;
using Microsoft.Win32;

namespace GunfireReborn.Core
{
    internal static class SteamAccounts
    {
        private const string AppId = "1217060";

        internal static IEnumerable<uint> Find(string path, IEnumerable<string> steamRoots = null)
        {
            var remote = new FileInfo(path).Directory;
            var game = remote?.Parent;
            var user = game?.Parent;
            if (game?.Name == AppId && IsNamed(remote, "remote") && IsNamed(user?.Parent, "userdata") &&
                TryAccount(user.Name, out uint pathAccount))
                yield return pathAccount;

            foreach (string root in (steamRoots ?? RegisteredRoots()).Distinct(StringComparer.OrdinalIgnoreCase))
                foreach (string directory in GameUserDirectories(root))
                    if (TryAccount(Path.GetFileName(directory), out uint account) &&
                        Directory.Exists(Path.Combine(directory, AppId, "remote")))
                        yield return account;
        }

        private static bool IsNamed(DirectoryInfo directory, string name) =>
            string.Equals(directory?.Name, name, StringComparison.OrdinalIgnoreCase);

        private static bool TryAccount(string name, out uint account)
        {
            account = 0;
            return name.Length >= 1 && name.Length <= 10 && name.All(ch => ch >= '0' && ch <= '9') &&
                uint.TryParse(name, NumberStyles.None, CultureInfo.InvariantCulture, out account) && account != 0;
        }

        private static string[] GameUserDirectories(string root)
        {
            try
            {
                // Ignore drive-relative or root-relative registry values rather than using the working directory.
                string drive = Path.GetPathRoot(root);
                if (drive == null || drive.Length < 3) return Array.Empty<string>();
                return Directory.GetDirectories(Path.Combine(root, "userdata"));
            }
            catch (Exception error) when (error is ArgumentException || error is IOException ||
                error is UnauthorizedAccessException || error is SecurityException || error is NotSupportedException)
            {
                return Array.Empty<string>();
            }
        }

        private static IEnumerable<string> RegisteredRoots()
        {
            var locations = new[]
            {
                (RegistryHive.CurrentUser, RegistryView.Default, "SteamPath"),
                (RegistryHive.LocalMachine, RegistryView.Registry32, "InstallPath"),
                (RegistryHive.LocalMachine, RegistryView.Registry64, "InstallPath")
            };
            foreach (var location in locations)
            {
                string root = ReadRoot(location.Item1, location.Item2, location.Item3);
                if (root != null) yield return root;
            }
        }

        private static string ReadRoot(RegistryHive hive, RegistryView view, string name)
        {
            try
            {
                using (var registry = RegistryKey.OpenBaseKey(hive, view))
                using (var steam = registry.OpenSubKey(@"Software\Valve\Steam"))
                    return steam?.GetValue(name, null, RegistryValueOptions.DoNotExpandEnvironmentNames) as string;
            }
            catch (Exception error) when (error is IOException || error is UnauthorizedAccessException || error is SecurityException)
            {
                return null;
            }
        }
    }
}
