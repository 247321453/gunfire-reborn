using System.Runtime.Serialization;

namespace GunfireReborn.Editor
{
    [DataContract]
    public class WeaponTransferFile
    {
        internal const string FormatName = "GR.Weapons";
        internal const int CurrentVersion = 1;
        [DataMember(Name = "t", Order = 0)]
        public string Format { get; set; }
        [DataMember(Name = "v", Order = 1)]
        public int Version { get; set; }
        [DataMember(Name = "items", Order = 2)]
        public WeaponTransfer[] Weapons { get; set; }
    }
}
