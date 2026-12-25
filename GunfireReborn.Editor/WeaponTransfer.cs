using GunfireReborn.Core;
using System;
using System.Linq;
using System.Runtime.Serialization;

namespace GunfireReborn.Editor
{
    [DataContract]
    public class WeaponTransfer
    {
        [DataMember(Name = "id", Order = 0)]
        public int WeaponId { get; set; }
        [DataMember(Name = "list", Order = 1)]
        public int[] Inscriptions { get; set; }
        [DataMember(Name = "pid", Order = 2, EmitDefaultValue = false)]
        public int PrefixId { get; set; }
        [DataMember(Name = "pval", Order = 3, EmitDefaultValue = false)]
        public decimal? PrefixValue { get; set; }

        public WeaponTransfer Clone() => new WeaponTransfer
        {
            WeaponId = WeaponId,
            Inscriptions = (Inscriptions ?? Array.Empty<int>()).ToArray(),
            PrefixId = PrefixId,
            PrefixValue = PrefixValue
        };

        public static WeaponTransfer From(WeaponSlot weapon) => new WeaponTransfer
        {
            WeaponId = weapon.WeaponId,
            Inscriptions = weapon.Inscriptions.ToArray(),
            PrefixId = weapon.PrefixId,
            PrefixValue = weapon.PrefixValue
        };
    }
}