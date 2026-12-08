using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Numerics;
using GunfireReborn.Core;
using Map = System.Collections.Specialized.OrderedDictionary;

namespace GunfireReborn.Tests
{
    internal static class Program
    {
        private static Catalog catalog;
        private static string directory;
        private static string PathFor(string name) => Path.Combine(directory, name + ".dat");
        private static void Check(bool valid, string message) { if (!valid) throw new Exception(message); }
        private static void Reject<T>(Action action) where T : Exception
        {
            try { action(); }
            catch (T) { return; }
            throw new Exception("Expected " + typeof(T).Name);
        }
        private static Map Data() => new Map
        {
            ["基础"] = new Map
            {
                ["Name"] = "合成角色", ["BirAccount"] = 42424242, ["ArchiveBirthInfo"] = new Map { ["Creator"] = 42424242 },
                ["SyntheticMarker"] = new object[] { new byte[] { 0, 255, 16 }, 1, false }
            },
            ["活动"] = new Map { ["Cash"] = 22159, ["Grade"] = 42 },
            ["Future"] = new List<object> { 1.25, BigInteger.Parse("-1234567890123456789012345678901234567890"), "𐐷测试" }
        };
        private static Map Read(string path) => (Map)PythonMarshal.Read(ArchiveCodec.Decode(File.ReadAllBytes(path)));
        private static void Write(string path, Map data) => File.WriteAllBytes(path, ArchiveCodec.Encode(PythonMarshal.Write(data)));
        private static SaveDocument Load(string path) => SaveDocument.Load(path, catalog);
        private static byte[] Canon(object value) => PythonMarshal.Write(value);
        private static Map FixtureVault()
        {
            var vault = new Map();
            for (int i = 1; i <= 12; i++)
            {
                var weapon = VaultCodec.NewWeapon(1703);
                var com = weapon.Sub("Com");
                com.Sub("Inscription")["Inscription"] = new List<object> { 13087 };
                if (i == 1) com.Sub("Enhance")["EH"] = new Map { [(object)13804] = new Map { ["AttSpeed"] = new object[] { 3000, 77 }, ["Future"] = new object[] { 17, 18 } } };
                vault.Add(i, weapon);
            }
            return vault;
        }
        private static string MakeFixture()
        {
            var data = Data();
            var basic = data.Sub("基础");
            var context = VaultCodec.Load(basic);
            var sourceVault = FixtureVault();
            foreach (System.Collections.DictionaryEntry entry in sourceVault) context.WorkingVault.Add(entry.Key, entry.Value);
            context.Store(basic, Canon(context.WorkingVault));
            string path = PathFor("encrypted");
            Write(path, data);
            return path;
        }
        private static void MarshalTypes()
        {
            var data = Data();
            var cycle = new List<object>();
            cycle.Add(cycle);
            data["cycle"] = cycle;
            data["ref"] = cycle;
            var result = (Map)PythonMarshal.Read(Canon(data));
            var restored = (List<object>)result["cycle"];
            Check(ReferenceEquals(restored, restored[0]) && ReferenceEquals(restored, result["ref"]), "references were lost");
            Check(Canon(data).SequenceEqual(Canon(result)), "data-only marshal roundtrip");
            foreach (int bits in Enumerable.Range(0, 160))
            {
                BigInteger n = (BigInteger.One << bits) + bits;
                foreach (var signed in new[] { n, -n })
                {
                    var restoredNumber = PythonMarshal.Read(Canon(signed));
                    Check((restoredNumber is int i ? i : (BigInteger)restoredNumber) == signed, "arbitrary integer mismatch");
                }
            }
            Reject<InvalidDataException>(() => PythonMarshal.Read(new byte[] { (byte)'c' }));
            Reject<InvalidDataException>(() => PythonMarshal.Read(new byte[] { (byte)'r', 9, 0, 0, 0 }));
            Reject<InvalidDataException>(() => PythonMarshal.Read(new byte[] { (byte)'N', (byte)'N' }));
        }
        private static void UntouchedAndCash(string source)
        {
            var doc = Load(source);
            Check(catalog.Weapons.Count == 76 && catalog.Inscriptions.Count == 334 && catalog.Prefixes.Count == 8, "catalog mismatch");
            Check(doc.SlotNumbers.SequenceEqual(Enumerable.Range(1, 16)) && doc.WeaponCount == 12 && doc.CharacterName == "合成角色", "summary mismatch");
            Check(File.ReadAllBytes(source).SequenceEqual(doc.ExportBytes()), "unedited export was changed");
            Reject<ArgumentOutOfRangeException>(() => doc.SetSoul(-1));
            doc.SetSoul(36000);
            string path = PathFor("cash");
            doc.SaveAs(path);
            var original = Read(source);
            var changed = Read(path);
            Check(Load(path).Soul == 36000, "cash was not saved");
            changed.Sub("活动")["Cash"] = original.Sub("活动")["Cash"];
            Check(Canon(original).SequenceEqual(Canon(changed)), "cash-only export modified other fields or ciphertext");
        }
        private static void RulesAndSlots(string source)
        {
            var doc = Load(source);
            Reject<InvalidDataException>(() => doc.UpsertWeapon(13, 1521, new[] { 13087 }, 0, null));
            Reject<InvalidDataException>(() => doc.UpsertWeapon(13, 1703, new[] { 13087, 13087 }, 0, null));
            Reject<InvalidDataException>(() => doc.UpsertWeapon(13, 1703, new[] { 99999001 }, 0, null));
            Reject<InvalidDataException>(() => doc.UpsertWeapon(1, 1703, new[] { 13087 }, 13804, 20.001m));
            Check(doc.WeaponCount == 12, "validation mutated slots");
            Check(doc.DuplicateWeapon(1) == 13, "copy did not use first available slot");
            doc.UpsertWeapon(1, 1703, new[] { 13087 }, 13804, 20.01m);
            doc.DeleteWeapon(5);
            Check(doc.NewSlot() == 5, "deletion did not free slot");
            doc.UpsertWeapon(5, 1002, new[] { 4801 }, 0, null);
            foreach (int slot in new[] { 14, 15, 16 }) doc.UpsertWeapon(slot, 1003, Array.Empty<int>(), 0, null);
            Reject<InvalidOperationException>(() => doc.NewSlot());
            string target = PathFor("slots");
            doc.SaveAs(target);
            var vault = VaultCodec.Load(Read(target).Sub("基础")).WorkingVault;
            var properties = vault.Sub(1).Sub("Com").Sub("Enhance").Sub("EH").Sub(13804);
            Check(properties.Sequence("AttSpeed").SequenceEqual(new object[] { 2001, 77 }), "prefix values were changed incorrectly");
            Check(properties.Sequence("Future").SequenceEqual(new object[] { 17, 18 }), "unknown prefix field lost");
            var result = Load(target);
            Check(result.WeaponCount == 16 && result.GetWeapon(13).PrefixValue == 30m && result.GetWeapon(5).WeaponId == 1002, "slot edit/copy failed");
            Check(catalog.SortInscriptions(new[] { 4806, 4849, 4839, 4827, 4820, 4802 }).SequenceEqual(new[] { 4839, 4820, 4849, 4827, 4802, 4806 }), "display order mismatch");
        }
        private static void PrefixBounds(string source)
        {
            foreach (var prefix in catalog.Prefixes.Where(p => p.mapping_verified))
            foreach (decimal value in new[] { prefix.min, prefix.max })
            {
                var doc = Load(source);
                doc.UpsertWeapon(13, prefix.weapon_ids[0], Array.Empty<int>(), prefix.id, value);
                var data = (Map)PythonMarshal.Read(ArchiveCodec.Decode(doc.ExportBytes()));
                var raw = VaultCodec.Load(data.Sub("基础")).WorkingVault.Sub(13).Sub("Com").Sub("Enhance").Sub("EH").Sub(prefix.id).Sequence(prefix.stat_key);
                Check((int)raw[prefix.component_index] == value * prefix.raw_scale, "prefix boundary conversion failed: " + prefix.id);
            }
        }
        private static void PlainAbsentAndLegacy()
        {
            var data = Data();
            string path = PathFor("legacy");
            Write(path, data);
            var doc = Load(path);
            doc.SetSoul(11);
            doc.SaveAs(path);
            Check(!Read(path).Sub("基础").Contains("WeaponStore"), "a cash edit added a vault");
            doc.UpsertWeapon(16, 1002, Array.Empty<int>(), 0, null);
            doc.SaveAs(path);
            Check(Read(path).Sub("基础")["WeaponStore"] is byte[] && Load(path).GetWeapon(16).WeaponId == 1002, "absent vault not promoted to encrypted");
            var store = FixtureVault();
            store[(object)13] = VaultCodec.NewWeapon(1521);
            store.Sub(13).Sub("Com").Sub("Inscription")["Inscription"] = new List<object> { 13087 };
            store.Sub(13)["UnknownField"] = new object[] { new byte[] { 1, 2, 3 }, "保留" };
            store.Sub(1).Sub("Com").Sub("Inscription")["Inscription"] = new List<object> { 99999001 };
            data.Sub("基础")["WeaponStore"] = store;
            Write(path, data);
            doc = Load(path);
            var initial = File.ReadAllBytes(path);
            Reject<InvalidDataException>(() => doc.SaveAs(path));
            Check(initial.SequenceEqual(File.ReadAllBytes(path)), "legacy invalid edit overwrote input");
            doc.UpsertWeapon(13, 1521, Array.Empty<int>(), 0, null);
            doc.SaveAs(path);
            var saved = Read(path).Sub("基础").Sub("WeaponStore");
            Check(Canon(saved.Sub(13)["UnknownField"]).SequenceEqual(Canon(store.Sub(13)["UnknownField"])) && Load(path).GetWeapon(1).Inscriptions[0] == 99999001, "plain save lost unknown fields");
            var missing = Data();
            missing.Sub("基础").Remove("BirAccount");
            missing.Sub("基础").Remove("ArchiveBirthInfo");
            Write(path, missing);
            doc = Load(path);
            doc.UpsertWeapon(1, 1002, Array.Empty<int>(), 0, null);
            Reject<InvalidDataException>(() => doc.SaveAs(path));
        }
        private static void CorruptAndAtomic(string source)
        {
            var broken = File.ReadAllBytes(source);
            broken[100] ^= 1;
            string path = PathFor("locked");
            File.WriteAllBytes(path, broken);
            Reject<InvalidDataException>(() => Load(path));
            var doc = Load(source);
            doc.SetSoul(10);
            using (File.Open(path, FileMode.Open, FileAccess.Read, FileShare.Read)) Reject<IOException>(() => doc.SaveAs(path));
            Check(broken.SequenceEqual(File.ReadAllBytes(path)), "failed overwrite changed target");
            Check(!Directory.EnumerateFiles(directory, ".save-*.tmp").Any(), "failed overwrite leaked temp files");
            doc.SaveAs(path);
            Check(Load(path).Soul == 10, "overwrite did not publish result");
        }
        private static void Interop(string source, string targetDirectory)
        {
            var doc = Load(source);
            Check(File.ReadAllBytes(source).SequenceEqual(doc.ExportBytes()), "Python fixture no-op changed bytes");
            Check(doc.Soul == 22159 && doc.GetWeapon(1).PrefixValue == 30m, "Python fixture inputs were not read");
            doc.SetSoul(36000);
            doc.SaveAs(Path.Combine(targetDirectory, "cash.dat"));
            var item = doc.GetWeapon(1);
            doc.UpsertWeapon(1, item.WeaponId, item.Inscriptions, 13804, 20.01m);
            doc.DeleteWeapon(5);
            doc.UpsertWeapon(16, 1002, new[] { 4801 }, 0, null);
            doc.SaveAs(Path.Combine(targetDirectory, "interop.dat"));
        }
        private static int Main(string[] args)
        {
            try
            {
                catalog = Catalog.Load();
                if (args.Length == 3 && args[0] == "interop") { Interop(args[1], args[2]); return 0; }
                if (args.Length != 0) throw new ArgumentException("Usage: GunfireReborn.Tests [interop source.dat output-directory]");
                directory = Path.Combine(Path.GetTempPath(), "gunfire-wpf-tests-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(directory);
                try
                {
                    string source = MakeFixture();
                    var tests = new (string Name, Action Run)[]
                    {
                        (nameof(MarshalTypes), MarshalTypes), (nameof(UntouchedAndCash), () => UntouchedAndCash(source)),
                        (nameof(RulesAndSlots), () => RulesAndSlots(source)), (nameof(PrefixBounds), () => PrefixBounds(source)),
                        (nameof(PlainAbsentAndLegacy), PlainAbsentAndLegacy), (nameof(CorruptAndAtomic), () => CorruptAndAtomic(source))
                    };
                    foreach (var test in tests) { test.Run(); Console.WriteLine("PASS " + test.Name); }
                    Console.WriteLine($"{tests.Length} test groups passed.");
                }
                finally
                {
                    foreach (string file in Directory.EnumerateFiles(directory)) File.Delete(file);
                    Directory.Delete(directory);
                }
                return 0;
            }
            catch (Exception e) { Console.Error.WriteLine(e); return 1; }
        }
    }
}
