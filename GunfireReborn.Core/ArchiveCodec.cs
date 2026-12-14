using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using Map = System.Collections.Specialized.OrderedDictionary;

namespace GunfireReborn.Core
{
    internal static class SaveData
    {
        internal static string Resource(string name)
        {
            // Optional overrides live beside the executable, independent of the working directory.
            string path = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, name);
            if (File.Exists(path)) return File.ReadAllText(path, Encoding.UTF8);
            using (var stream = typeof(SaveData).Assembly.GetManifestResourceStream(name))
            using (var reader = new StreamReader(stream ?? throw new InvalidDataException("编辑器缺少内置资源：" + name)))
                return reader.ReadToEnd();
        }
        internal static T Json<T>(string name) => new JavaScriptSerializer { MaxJsonLength = PythonMarshal.MaxBytes }.Deserialize<T>(Resource(name));
        internal static Map Copy(Map source)
        {
            var result = new Map();
            foreach (DictionaryEntry entry in source) result.Add(entry.Key, entry.Value);
            return result;
        }
        internal static Map Sub(this Map parent, object key)
        {
            if (!parent.Contains(key)) return new Map();
            return parent[key] as Map ?? throw new InvalidDataException("无法识别的存档字段：" + key);
        }
        internal static IList<object> Sequence(this Map map, string key)
        {
            if (!map.Contains(key)) return Array.Empty<object>();
            return map[key] as IList<object> ?? throw new InvalidDataException("无法识别的存档列表：" + key);
        }
        internal static int Int(object value) => value is int i ? i : throw new InvalidDataException("无法识别的存档编号。");
        internal static string Hex(byte[] bytes) => BitConverter.ToString(bytes).Replace("-", "").ToLowerInvariant();
    }

    internal static class ArchiveCodec
    {
        private static readonly byte[] Header = { (byte)'E', (byte)'F', (byte)'2', (byte)'S', 1 };
        private static readonly uint[] Crc16 = Table(0xA002);
        internal static uint[] Table(uint polynomial)
        {
            return Enumerable.Range(0, 256).Select(i =>
            {
                uint value = (uint)i;
                for (int bit = 0; bit < 8; bit++) value = (value >> 1) ^ ((value & 1) == 1 ? polynomial : 0);
                return value;
            }).ToArray();
        }
        internal static uint Crc(byte[] bytes, int offset, int length, uint[] table, uint seed)
        {
            for (int i = offset; i < offset + length; i++) seed = (seed >> 8) ^ table[(seed ^ bytes[i]) & 255];
            return seed;
        }
        private static readonly Lazy<KeyValuePair<byte[], byte[]>> Constants = new Lazy<KeyValuePair<byte[], byte[]>>(() =>
        {
            var data = SaveData.Json<Dictionary<string, string>>("archive_constants.json");
            var key = Encoding.UTF8.GetBytes(data["key_string"].PadRight(32));
            var iv = Encoding.UTF8.GetBytes(data["iv_string"].PadRight(16));
            if (key.Length != 32 || iv.Length != 16) throw new InvalidDataException("编辑器内置的存档参数不完整。");
            return new KeyValuePair<byte[], byte[]>(key, iv);
        });
        internal static byte[] Transform(SymmetricAlgorithm cipher, byte[] key, byte[] iv, bool encrypt, byte[] bytes, int offset = 0)
        {
            cipher.Mode = CipherMode.CBC;
            cipher.Padding = PaddingMode.PKCS7;
            using (var transform = encrypt ? cipher.CreateEncryptor(key, iv) : cipher.CreateDecryptor(key, iv))
                return transform.TransformFinalBlock(bytes, offset, bytes.Length - offset);
        }
        internal static byte[] Decode(byte[] raw)
        {
            if (raw.Length > PythonMarshal.MaxBytes) throw new InvalidDataException("存档超过 64 MB，暂不支持此文件。");
            if (raw.Length < 4 || !Header.Take(4).SequenceEqual(raw.Take(4)))
                throw new InvalidDataException("不是支持的枪火重生 PC 存档（EF2S）。请选择 user_*.dat。");
            if (raw.Length < 23 || raw[4] != 1 || (raw.Length - 7) % 16 != 0)
                throw new InvalidDataException("存档版本不受支持，或文件不完整。");
            if ((raw[5] | raw[6] << 8) != Crc(raw, 7, raw.Length - 7, Crc16, 0))
                throw new InvalidDataException("存档校验失败。请重新复制完整的存档文件。");
            try { using (var aes = Aes.Create()) return Transform(aes, Constants.Value.Key, Constants.Value.Value, false, raw, 7); }
            catch (CryptographicException e) { throw new InvalidDataException("无法解密此版本的存档。", e); }
        }
        internal static byte[] Encode(byte[] plain)
        {
            byte[] encrypted;
            using (var aes = Aes.Create()) encrypted = Transform(aes, Constants.Value.Key, Constants.Value.Value, true, plain);
            if (encrypted.Length + 7 > PythonMarshal.MaxBytes) throw new InvalidDataException("导出的存档超过 64 MB。");
            var raw = new byte[encrypted.Length + 7];
            Buffer.BlockCopy(Header, 0, raw, 0, Header.Length);
            uint crc = Crc(encrypted, 0, encrypted.Length, Crc16, 0);
            raw[5] = (byte)crc; raw[6] = (byte)(crc >> 8);
            Buffer.BlockCopy(encrypted, 0, raw, 7, encrypted.Length);
            return raw;
        }
    }

    internal sealed class VaultCodec
    {
        private static readonly uint[] Crc32 = ArchiveCodec.Table(0xEDB88320);
        private static readonly byte[] Iv = Encoding.ASCII.GetBytes(Md5Hex(Encoding.ASCII.GetBytes("QIANGHUO")).Substring(24));
        private readonly byte[] accountKey;
        private readonly object original;
        private readonly byte[] originalVault;
        internal Map WorkingVault { get; }
        private VaultCodec(object original, byte[] accountKey, Map vault)
        {
            this.original = original;
            this.accountKey = accountKey;
            WorkingVault = vault;
            originalVault = PythonMarshal.Write(vault);
        }
        private static string Md5Hex(byte[] input) { using (var hash = MD5.Create()) return SaveData.Hex(hash.ComputeHash(input)); }
        private static IEnumerable<byte[]> AccountKeys(Map basic, IEnumerable<uint> fallbackAccounts = null)
        {
            var birth = basic["ArchiveBirthInfo"] as Map;
            var seen = new HashSet<BigInteger>();
            // Concat only starts enumerating local accounts after the embedded candidates are exhausted.
            var candidates = new[] { basic["BirAccount"], birth?["Creator"] };
            foreach (object item in candidates.Concat(fallbackAccounts?.Cast<object>() ?? Enumerable.Empty<object>()))
            {
                BigInteger account;
                if (item is int number) account = number;
                else if (item is BigInteger big) account = big;
                else if (item is uint local) account = local;
                else if (!(item is string text) || text.Length == 0 || text.Length > 4096 || text.Any(ch => ch < '0' || ch > '9') ||
                         !BigInteger.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out account)) continue;
                if (account > 0 && seen.Add(account)) yield return Encoding.ASCII.GetBytes("GUNFIRE" + account.ToString(CultureInfo.InvariantCulture));
            }
        }
        private static byte[] Checksum(byte[] payload, int length, byte[] key)
        {
            uint value = ArchiveCodec.Crc(payload, 0, length, Crc32, uint.MaxValue);
            value = ~ArchiveCodec.Crc(key, 0, key.Length, Crc32, value);
            return Encoding.ASCII.GetBytes(value.ToString("x8", CultureInfo.InvariantCulture));
        }
        private static byte[] Cipher(byte[] blob, byte[] account, bool encrypt)
        {
            byte[] key = Encoding.ASCII.GetBytes(Md5Hex(account).Substring(0, 8));
            using (var des = DES.Create()) return ArchiveCodec.Transform(des, key, Iv, encrypt, blob);
        }
        internal static Map Validate(object value)
        {
            if (!(value is Map vault)) throw new InvalidDataException("宝库数据不是支持的槽位字典。");
            foreach (DictionaryEntry slot in vault)
            {
                if (!(slot.Key is int id) || id < 1 || !(slot.Value is Map weapon))
                    throw new InvalidDataException("宝库中存在无法识别的槽位数据；已停止修改。");
                if (weapon.Count != 0 && (!(weapon["SID"] is int) || !(weapon["Com"] is Map)))
                    throw new InvalidDataException("宝库中存在无法识别的武器数据；已停止修改。");
            }
            return vault;
        }
        private static Map Decrypt(byte[] blob, byte[] key)
        {
            if (blob.Length == 0 || blob.Length % 8 != 0) throw new InvalidDataException("宝库加密数据不完整。");
            byte[] body = Cipher(blob, key, false);
            int length = body.Length - 8;
            if (length < 1 || !body.Skip(length).SequenceEqual(Checksum(body, length, key)))
                throw new InvalidDataException("宝库数据校验失败。");
            return Validate(PythonMarshal.Read(body, 0, length));
        }
        internal static VaultCodec Load(Map basic, IEnumerable<uint> fallbackAccounts = null)
        {
            if (!basic.Contains("WeaponStore")) return new VaultCodec(null, AccountKeys(basic).FirstOrDefault(), new Map());
            object storage = basic["WeaponStore"];
            if (storage is Map plain) return new VaultCodec(plain, AccountKeys(basic).FirstOrDefault(), SaveData.Copy(Validate(plain)));
            if (!(storage is byte[] blob)) throw new InvalidDataException("此存档的宝库储存格式暂不支持。");
            if (blob.Length == 0 || blob.Length % 8 != 0) throw new InvalidDataException("宝库加密数据不完整。");
            bool attempted = false;
            foreach (byte[] key in AccountKeys(basic, fallbackAccounts))
            {
                attempted = true;
                try { return new VaultCodec(blob, key, Decrypt(blob, key)); }
                catch (InvalidDataException) { }
                catch (CryptographicException) { }
            }
            if (!attempted) throw new InvalidDataException("未找到宝库账号标识。请在保存这份存档的 Steam 电脑上打开。");
            throw new InvalidDataException("宝库未通过解密校验。请确认本机有对应的 Steam 存档目录，或检查存档是否完整、版本是否兼容。");
        }
        internal Map ReadBack(Map basic)
        {
            // Verify with the same key used to read or write the vault, without re-scanning the machine.
            if (!(basic["WeaponStore"] is byte[] blob)) return Load(basic).WorkingVault;
            if (accountKey == null) throw new InvalidDataException("缺少宝库加密信息，无法验证导出结果。");
            return Decrypt(blob, accountKey);
        }
        internal bool IsUnchanged(byte[] payload) => payload.SequenceEqual(originalVault);
        internal void Store(Map basic, byte[] payload)
        {
            if (IsUnchanged(payload)) return; // Preserve absent, plain or encrypted storage exactly.
            if (original is Map) { basic["WeaponStore"] = WorkingVault; return; }
            if (accountKey == null) throw new InvalidDataException("缺少宝库加密信息，无法安全写入武器。");
            byte[] checksum = Checksum(payload, payload.Length, accountKey);
            var body = new byte[payload.Length + checksum.Length];
            Buffer.BlockCopy(payload, 0, body, 0, payload.Length);
            Buffer.BlockCopy(checksum, 0, body, payload.Length, checksum.Length);
            var blob = Cipher(body, accountKey, true);
            if (!PythonMarshal.Write(Decrypt(blob, accountKey)).SequenceEqual(payload)) throw new InvalidDataException("宝库重新读取校验未通过，未写入存档。");
            basic["WeaponStore"] = blob;
        }
        internal static Map NewWeapon(int id) => new Map
        {
            ["SID"] = id,
            ["Com"] = new Map
            {
                ["Enhance"] = new Map { ["EH"] = new Map(), ["TEHI"] = new Map() },
                ["Inscription"] = new Map { ["Inscription"] = new List<object>(), ["SealedIns"] = new List<object>() }
            }
        };
    }
}
