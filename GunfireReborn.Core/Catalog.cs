using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;

namespace GunfireReborn.Core
{
    public sealed class CatalogEntry
    {
        public int id { get; set; }
        public string name { get; set; }
        public string description { get; set; }
        public object type { get; set; }
        public string quality { get; set; }
        public bool available { get; set; } = true;
        public bool is_gemini { get; set; }
        public int[] weapon_ids { get; set; }
        public int[] exclude_ids { get; set; } = Array.Empty<int>();
        public string stat_key { get; set; }
        public int component_index { get; set; }
        public bool mapping_verified { get; set; } = true;
        public decimal min { get; set; }
        public decimal max { get; set; }
        public decimal step { get; set; }
        public decimal raw_scale { get; set; } = 1;
        public string unit { get; set; }
        public string Label => id == 0 ? name : $"{name}  ·  #{id}";
        public string PrefixLabel
        {
            get
            {
                if (id == 0) return name;
                string label = string.IsNullOrWhiteSpace(description) || description == name ? name : $"{name}  ·  {description}";
                return mapping_verified && !string.IsNullOrEmpty(stat_key) ? $"{label}  ·  {RangeHint}" : label;
            }
        }
        public string Category => quality ?? type?.ToString() ?? "";
        public string SearchText => $"{id} {name} {description} {Category}";
        public bool Allows(int weaponId) => weapon_ids == null || weapon_ids.Contains(weaponId);
        public bool Gemini => is_gemini || quality == "双子";
        public string RangeHint => $" {Format(min)}–{Format(max)}{unit}  ·  射程 {Format(step)}";
        public static string Format(decimal value) => value.ToString("0.############################", CultureInfo.InvariantCulture);
    }

    public sealed class Catalog
    {
        public sealed class CatalogFile
        {
            public CatalogEntry[] weapons { get; set; }
            public CatalogEntry[] inscriptions { get; set; }
            public CatalogEntry[] prefixes { get; set; }
            public int? vault_capacity { get; set; }
            public Dictionary<string, int> limits { get; set; }
        }
        public IReadOnlyList<CatalogEntry> Weapons { get; }
        public IReadOnlyList<CatalogEntry> Inscriptions { get; }
        public IReadOnlyList<CatalogEntry> Prefixes { get; }
        public int Capacity { get; }
        private readonly Dictionary<int, CatalogEntry> weapons, inscriptions, prefixes;
        private readonly Dictionary<int, int> rank;
        private Catalog(CatalogFile data)
        {
            Weapons = Array.AsReadOnly(data.weapons ?? throw new InvalidDataException("武器资料缺失。"));
            Inscriptions = Array.AsReadOnly((data.inscriptions ?? throw new InvalidDataException("词条资料缺失。")).OrderBy(entry => QualityRank(entry.quality)).ToArray());
            Prefixes = Array.AsReadOnly(data.prefixes ?? throw new InvalidDataException("前缀资料缺失。"));
            Capacity = data.vault_capacity ?? (data.limits != null && data.limits.TryGetValue("vault_capacity", out int limit) ? limit : 16);
            weapons = Weapons.ToDictionary(x => x.id);
            inscriptions = Inscriptions.ToDictionary(x => x.id);
            prefixes = Prefixes.ToDictionary(x => x.id);
            rank = Inscriptions.Select((entry, index) => new { entry.id, index }).ToDictionary(x => x.id, x => x.index);
        }
        public static Catalog Load() => new Catalog(SaveData.Json<CatalogFile>("catalog.json"));
        private static int QualityRank(string quality)
        {
            switch (quality) { case "双子": return 0; case "橙色": return 1; case "蓝色": return 2; case "绿色": return 3; default: return 4; }
        }
        public CatalogEntry Weapon(int id) => weapons.TryGetValue(id, out var entry) ? entry : null;
        public CatalogEntry Inscription(int id) => inscriptions.TryGetValue(id, out var entry) ? entry : null;
        public CatalogEntry Prefix(int id) => prefixes.TryGetValue(id, out var entry) ? entry : null;
        public string WeaponName(int id) => Weapon(id)?.name ?? $"未知武器 #{id}";

        public string WeaponDesc(int id) => Weapon(id)?.description ?? "";

        public string WeaponType(int id) => Weapon(id)?.Category ?? "";

        public CatalogEntry InscriptionOrUnknown(int id) => Inscription(id) ?? new CatalogEntry
        { id = id, name = "未知词条", quality = "未收录", description = "此词条未收录；保留原存档数据。" };
        public int[] SortInscriptions(IEnumerable<int> ids) => ids.OrderBy(id => rank.TryGetValue(id, out int index) ? index : int.MaxValue).ToArray();
    }
}
