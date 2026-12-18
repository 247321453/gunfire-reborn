using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Security.Cryptography;
using Map = System.Collections.Specialized.OrderedDictionary;

namespace GunfireReborn.Core
{
    public sealed class WeaponSlot
    {
        public int Slot { get; }
        public int WeaponId { get; }
        public IReadOnlyList<int> Inscriptions { get; }
        public int PrefixId { get; }
        public decimal? PrefixValue { get; }
        internal WeaponSlot(int slot, int weaponId, int[] inscriptions, int prefixId, decimal? prefixValue)
        {
            Slot = slot; WeaponId = weaponId; Inscriptions = Array.AsReadOnly(inscriptions); PrefixId = prefixId; PrefixValue = prefixValue;
        }
    }

    public sealed class SaveDocument
    {
        public const int MAX_SOUL = 25000;
        private readonly Catalog catalog;
        private readonly byte[] sourceBytes;
        private readonly Map original;
        private readonly VaultCodec vault;
        private Map Slots => vault.WorkingVault;
        private readonly BigInteger originalSoul;
        public BigInteger Soul { get; private set; }
        public string SourcePath { get; }
        public int Capacity => catalog.Capacity;
        public string CharacterName => Display(original.Sub("基础")["Name"], "未命名角色");
        public string CharacterGrade => Display(original.Sub("活动")["Grade"], "—");
        private static string Display(object value, string fallback) => value == null ? fallback : Convert.ToString(value, CultureInfo.InvariantCulture);

        private SaveDocument(string path, byte[] raw, Map data, Catalog catalog, IEnumerable<uint> fallbackAccounts)
        {
            SourcePath = path; sourceBytes = raw; original = data; this.catalog = catalog;
            var activity = data["活动"] as Map ?? throw new InvalidDataException("找不到灵玉和角色信息。");
            object cash = activity["Cash"];
            originalSoul = cash is int amount ? amount : cash is BigInteger big ? big : throw new InvalidDataException("存档的灵玉字段格式不受支持。");
            Soul = originalSoul;
            vault = VaultCodec.Load(data["基础"] as Map ?? throw new InvalidDataException("存档中没有有效的基础资料。"), fallbackAccounts);
        }

        public static SaveDocument Load(string path, Catalog catalog) => Load(path, catalog, null);

        internal static SaveDocument Load(string path, Catalog catalog, IEnumerable<string> steamRoots)
        {
            path = Path.GetFullPath(path);
            byte[] raw;
            using (var stream = File.OpenRead(path))
            using (var reader = new BinaryReader(stream))
            {
                if (stream.Length > PythonMarshal.MaxBytes) throw new InvalidDataException("存档超过 64 MB，暂不支持此文件。");
                raw = reader.ReadBytes((int)stream.Length);
            }
            var data = PythonMarshal.Read(ArchiveCodec.Decode(raw)) as Map ?? throw new InvalidDataException("不是支持的 PC 存档。");
            return new SaveDocument(path, raw, data, catalog ?? throw new ArgumentNullException(nameof(catalog)), SteamAccounts.Find(path, steamRoots));
        }
        public void SetSoul(int value)
        {
            if (value < 0 || value > 25000) throw new ArgumentOutOfRangeException(nameof(value), $"精魄请输入 0 至 {MAX_SOUL} 之间的整数。");
            Soul = value;
        }
        private Map Record(int slot) => Slots[(object)slot] is Map data && data.Count != 0 ? data : null;
        private static decimal? Number(object value)
        {
            try
            {
                if (value is int integer) return integer;
                if (value is BigInteger big) return (decimal)big;
                if (value is double number) return (decimal)number;
            }
            catch (OverflowException) { }
            return null;
        }
        private static int[] InscriptionIds(Map record) => record.Sub("Com").Sub("Inscription").Sequence("Inscription").Select(SaveData.Int).ToArray();
        private (int Id, decimal? Value) PrefixFields(Map record)
        {
            var entries = record.Sub("Com").Sub("Enhance").Sub("EH");
            if (entries.Count == 0) return (0, null);
            var prefix = entries.Cast<DictionaryEntry>().First();
            int id = SaveData.Int(prefix.Key);
            if (prefix.Value is Map properties)
            {
                var info = catalog.Prefix(id);
                if (info?.stat_key != null && info.raw_scale != 0 && properties[info.stat_key] is IList<object> match &&
                    info.component_index >= 0 && info.component_index < match.Count)
                    return (id, Number(match[info.component_index]) / info.raw_scale);
                if (properties.Count != 0 && properties[0] is IList<object> pair && pair.Count == 2)
                {
                    var first = Number(pair[0]);
                    return (id, first != 0 ? first : Number(pair[1]));
                }
            }
            return (id, null);
        }
        public WeaponSlot GetWeapon(int slot)
        {
            var record = Record(slot);
            if (record == null) return null;
            var prefix = PrefixFields(record);
            return new WeaponSlot(slot, SaveData.Int(record["SID"]), InscriptionIds(record), prefix.Id, prefix.Value);
        }
        public IReadOnlyList<int> SlotNumbers => Enumerable.Range(1, Capacity)
            .Concat(Slots.Keys.Cast<int>().Where(id => id > Capacity)).OrderBy(id => id).ToArray();
        public int WeaponCount => Slots.Values.Cast<Map>().Count(slot => slot.Count != 0);
        public int NewSlot()
        {
            for (int index = 1; index <= Capacity; index++) if (Record(index) == null) return index;
            throw new InvalidOperationException($"宝库的 {Capacity} 个槽位已满，请先删除或替换一把武器。");
        }
        private void ValidateCompatibility(int slot, int weaponId, IReadOnlyList<int> inscriptions)
        {
            var weapon = catalog.Weapon(weaponId);
            if (weapon == null) return;
            foreach (int id in inscriptions)
            {
                var entry = catalog.Inscription(id);
                if (entry != null && !entry.Allows(weaponId))
                    throw new InvalidDataException($"槽位 {slot} 的“{weapon.name}”不适配词条 #{id}：\n{entry.description ?? entry.name}\n\n请在该槽位手动移除或替换后再保存。");
            }
        }
        private void ValidateWeapon(int slot, int weaponId, int[] inscriptions, int prefixId, decimal? value, WeaponSlot old)
        {
            if (slot < 1 || slot > 10000 || (slot > Capacity && !Slots.Contains(slot))) throw new InvalidDataException("宝库槽位无效。");
            if (weaponId <= 0) throw new InvalidDataException("请选择有效的武器。");
            ValidateCompatibility(slot, weaponId, inscriptions);
            if (Same(old, weaponId, inscriptions, prefixId, value)) return;
            if (catalog.Weapon(weaponId) == null && old?.WeaponId != weaponId) throw new InvalidDataException("这把武器未收录，无法新增。");
            if (inscriptions.Length > 6 || inscriptions.Distinct().Count() != inscriptions.Length) throw new InvalidDataException("每把武器最多 6 条词条，且不能重复。");
            if (old?.WeaponId != weaponId || !old.Inscriptions.SequenceEqual(inscriptions))
            {
                int gemini = 0, orange = 0;
                foreach (int id in inscriptions)
                {
                    var entry = catalog.Inscription(id);
                    if (entry == null)
                    {
                        if (old == null || !old.Inscriptions.Contains(id)) throw new InvalidDataException($"词条 #{id} 未收录，无法新增。");
                        continue;
                    }
                    if (entry.Gemini) gemini++;
                    if (entry.quality == "橙色") orange++;
                    var conflict = (entry.exclude_ids ?? Array.Empty<int>()).Intersect(inscriptions).Cast<int?>().FirstOrDefault();
                    if (conflict.HasValue) throw new InvalidDataException($"“{entry.name}”与“{catalog.InscriptionOrUnknown(conflict.Value).name}”互斥，请保留其中一条。");
                }
                if (gemini > 1 || orange > 3) throw new InvalidDataException("每把武器最多 1 条双子词条、3 条橙色词条。");
            }
            if (prefixId < 0) throw new InvalidDataException("前缀类型无效。");
            if (prefixId == 0 || (old?.WeaponId == weaponId && old.PrefixId == prefixId && old.PrefixValue == value)) return;
            var prefix = catalog.Prefix(prefixId);
            if (string.IsNullOrEmpty(prefix?.stat_key) || !prefix.mapping_verified || prefix.raw_scale == 0) throw new InvalidDataException("该前缀的属性映射未收录，请保留原值或选择其他前缀。");
            if (!value.HasValue || value.Value < prefix.min || value.Value > prefix.max) throw new InvalidDataException($"{prefix.name}：{prefix.RangeHint}。");
            decimal raw = value.Value * prefix.raw_scale;
            if (decimal.Truncate(raw) != raw) throw new InvalidDataException("前缀数值的小数位过多，请按界面步长输入。");
            if (!prefix.Allows(weaponId)) throw new InvalidDataException("此武器不适配所选前缀。");
        }
        private static bool Same(WeaponSlot old, int id, int[] inscriptions, int prefixId, decimal? value) =>
            old?.WeaponId == id && old.Inscriptions.SequenceEqual(inscriptions) && old.PrefixId == prefixId && old.PrefixValue == value;

        private static Map EditChild(Map parent, object key)
        {
            var copy = SaveData.Copy(parent.Sub(key));
            parent[key] = copy;
            return copy;
        }
        public bool UpsertWeapon(int slot, int weaponId, IEnumerable<int> ids, int prefixId, decimal? prefixValue)
        {
            var inscriptions = ids.ToArray();
            var before = GetWeapon(slot);
            ValidateWeapon(slot, weaponId, inscriptions, prefixId, prefixValue, before);
            if (Same(before, weaponId, inscriptions, prefixId, prefixValue)) return false;
            bool sameWeapon = before?.WeaponId == weaponId;
            var record = sameWeapon ? SaveData.Copy(Record(slot)) : VaultCodec.NewWeapon(weaponId);
            var component = EditChild(record, "Com");
            if (!sameWeapon || !before.Inscriptions.SequenceEqual(inscriptions))
            {
                var ins = EditChild(component, "Inscription");
                ins["Inscription"] = inscriptions.Cast<object>().ToList();
                if (ins.Sequence("SealedIns").OfType<int>().Intersect(inscriptions).Any()) ins["SealedIns"] = new List<object>();
            }
            var old = PrefixFields(record);
            if (old.Id != prefixId || old.Value != prefixValue)
            {
                var enhance = EditChild(component, "Enhance");
                var entries = prefixId != 0 && prefixId == old.Id ? SaveData.Copy(enhance.Sub("EH")) : new Map();
                if (prefixId != 0)
                {
                    var prefix = catalog.Prefix(prefixId);
                    var properties = EditChild(entries, prefixId);
                    var pair = properties.Contains(prefix.stat_key) ? properties.Sequence(prefix.stat_key).ToArray() : new object[] { 0, 0 };
                    if (prefix.component_index < 0 || prefix.component_index >= pair.Length) throw new InvalidDataException("前缀存档字段不完整，未应用修改。");
                    pair[prefix.component_index] = checked((int)(prefixValue.Value * prefix.raw_scale));
                    properties[prefix.stat_key] = pair;
                }
                enhance["EH"] = entries;
            }
            Slots[(object)slot] = record;
            return true;
        }
        public void DeleteWeapon(int slot)
        {
            if (Record(slot) == null) throw new InvalidOperationException("所选槽位没有武器。");
            Slots.Remove(slot);
        }
        public int DuplicateWeapon(int slot)
        {
            var record = Record(slot) ?? throw new InvalidOperationException("所选槽位没有武器。");
            int target = NewSlot();
            Slots[(object)target] = PythonMarshal.Clone(record);
            return target;
        }
        private static byte[] WithoutTargets(Map data)
        {
            var copy = SaveData.Copy(data);
            EditChild(copy, "活动").Remove("Cash");
            EditChild(copy, "基础").Remove("WeaponStore");
            return PythonMarshal.Write(copy);
        }
        public byte[] ExportBytes()
        {
            foreach (int slot in SlotNumbers)
            {
                var record = Record(slot);
                if (record != null) ValidateCompatibility(slot, SaveData.Int(record["SID"]), InscriptionIds(record));
            }
            var payload = PythonMarshal.Write(VaultCodec.Validate(Slots));
            if (Soul == originalSoul && vault.IsUnchanged(payload)) return (byte[])sourceBytes.Clone();
            var data = SaveData.Copy(original);
            if (Soul != originalSoul) EditChild(data, "活动")["Cash"] = (int)Soul;
            if (!vault.IsUnchanged(payload)) vault.Store(EditChild(data, "基础"), payload);
            var serialized = PythonMarshal.Write(data);
            var raw = ArchiveCodec.Encode(serialized);
            var reopened = (Map)PythonMarshal.Read(ArchiveCodec.Decode(raw));
            if (!PythonMarshal.Write(reopened).SequenceEqual(serialized) ||
                !PythonMarshal.Write(vault.ReadBack(reopened.Sub("基础"))).SequenceEqual(payload))
                throw new InvalidDataException("导出后的重新读取验证失败，文件未保存。");
            if (!WithoutTargets(reopened).SequenceEqual(WithoutTargets(original)))
                throw new InvalidDataException("检测到目标之外的数据发生变化，文件未保存。");
            return raw;
        }
        public string SaveAs(string path)
        {
            string target = Path.GetFullPath(path);
            //if (File.Exists(target))
            //{
            //    File.Copy(target, target+".bak", true);
            //}
            byte[] raw = ExportBytes();
            string directory = Path.GetDirectoryName(target);
            Directory.CreateDirectory(directory);
            string temporary = Path.Combine(directory, ".save-" + Guid.NewGuid().ToString("N") + ".tmp");
            bool created = false;
            try
            {
                using (var stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    created = true;
                    stream.Write(raw, 0, raw.Length);
                    stream.Flush(true);
                }
                if (!File.ReadAllBytes(temporary).SequenceEqual(raw)) throw new IOException("文件写入校验失败。");
                if (File.Exists(target)) File.Replace(temporary, target, null);
                else File.Move(temporary, target);
                created = false;
            }
            finally { if (created && File.Exists(temporary)) File.Delete(temporary); }
            using (var sha = SHA256.Create()) return SaveData.Hex(sha.ComputeHash(raw));
        }
    }
}
