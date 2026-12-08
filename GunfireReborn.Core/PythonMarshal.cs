using System;
using System.Collections;
using System.Collections.Generic;
using System.Collections.Specialized;
using System.Globalization;
using System.IO;
using System.Numerics;
using System.Runtime.CompilerServices;
using System.Text;
using Map = System.Collections.Specialized.OrderedDictionary;

namespace GunfireReborn.Core
{
    // Data-only CPython marshal reader/writer. Code objects and unknown tags fail closed.
    // List, tuple, set and frozenset remain distinct, and container references are retained.
    internal static class PythonMarshal
    {
        internal const int MaxBytes = 64 * 1024 * 1024;
        private const int MaxDepth = 400;
        private const int MaxItems = 4 * 1024 * 1024;
        private static readonly Encoding Utf8 = new UTF8Encoding(false, true);
        private static readonly object NullMarker = new object();
        private static readonly object StopIteration = new object();
        private static readonly object Ellipsis = new object();

        private sealed class PythonSet
        {
            internal readonly bool Frozen;
            internal readonly object[] Elements;
            internal PythonSet(bool frozen, int count) { Frozen = frozen; Elements = new object[count]; }
        }

        private sealed class IdentityComparer : IEqualityComparer<object>
        {
            internal static readonly IdentityComparer Instance = new IdentityComparer();
            bool IEqualityComparer<object>.Equals(object x, object y) => ReferenceEquals(x, y);
            public int GetHashCode(object obj) => RuntimeHelpers.GetHashCode(obj);
        }

        internal static object Read(byte[] bytes, int offset = 0, int? length = null)
        {
            using (var stream = new MemoryStream(bytes, offset, length ?? bytes.Length - offset, false))
            using (var binary = new BinaryReader(stream, Utf8))
            {
                try
                {
                    var result = new Reader(binary).Read(0);
                    if (stream.Position != stream.Length || result == NullMarker) throw Invalid();
                    return result;
                }
                catch (EndOfStreamException e) { throw new InvalidDataException("存档数据不完整。", e); }
                catch (DecoderFallbackException e) { throw new InvalidDataException("存档包含不支持的字符串编码。", e); }
            }
        }

        internal static byte[] Write(object value)
        {
            using (var stream = new MemoryStream())
            using (var binary = new BinaryWriter(stream, Utf8))
            {
                new Writer(binary).Write(value, 0);
                return stream.ToArray();
            }
        }

        internal static Map Clone(Map value) => (Map)Read(Write(value));
        private static InvalidDataException Invalid() => new InvalidDataException("存档包含无法识别或过于复杂的 marshal 数据。");

        private sealed class Reader
        {
            private readonly BinaryReader input;
            private readonly List<object> references = new List<object>();
            private int readCount;
            internal Reader(BinaryReader input) { this.input = input; }

            private int Count(int count, int unit = 1)
            {
                if (count < 0 || count > (input.BaseStream.Length - input.BaseStream.Position) / unit) throw Invalid();
                return count;
            }

            private byte[] Bytes(int count) => input.ReadBytes(Count(count));
            private object Required(int depth)
            {
                var value = Read(depth);
                if (value == NullMarker) throw Invalid();
                return value;
            }

            private object Store(int index, object value)
            {
                if (index >= 0) references[index] = value;
                return value;
            }

            private static object Normalize(BigInteger value) => value >= int.MinValue && value <= int.MaxValue ? (object)(int)value : value;

            private object ReadLong()
            {
                int signedCount = input.ReadInt32();
                if (signedCount == int.MinValue) throw Invalid();
                int digits = Count(Math.Abs(signedCount), 2);
                // Convert base 2^15 to two's-complement bytes without quadratic shifts.
                var bytes = new byte[(digits * 15L + 7) / 8 + 1];
                int accumulator = 0, bits = 0, position = 0;
                for (int i = 0; i < digits; i++)
                {
                    int digit = input.ReadUInt16();
                    if (digit >= 32768 || (i == digits - 1 && digit == 0)) throw Invalid();
                    accumulator |= digit << bits;
                    bits += 15;
                    while (bits >= 8)
                    {
                        bytes[position++] = (byte)accumulator;
                        bits -= 8;
                        accumulator >>= 8;
                    }
                }
                bytes[position] = (byte)accumulator;
                var number = new BigInteger(bytes);
                return Normalize(signedCount < 0 ? -number : number);
            }

            private double TextFloat()
            {
                string value = Utf8.GetString(Bytes(input.ReadByte()));
                if (value == "nan" || value == "-nan") return double.NaN;
                if (value == "inf") return double.PositiveInfinity;
                if (value == "-inf") return double.NegativeInfinity;
                if (!double.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out var result)) throw Invalid();
                return result == 0 && value.StartsWith("-", StringComparison.Ordinal) ? BitConverter.Int64BitsToDouble(long.MinValue) : result;
            }

            internal object Read(int depth)
            {
                if (depth > MaxDepth || ++readCount > MaxItems) throw Invalid();
                int tag = input.ReadByte();
                bool flagged = (tag & 128) != 0;
                tag &= 127;
                int index = -1;
                if (flagged)
                {
                    if (tag == 'r' || tag == '0') throw Invalid();
                    index = references.Count;
                    references.Add(NullMarker);
                }
                object value;
                int size;
                switch ((char)tag)
                {
                    case '0': return NullMarker;
                    case 'N': value = null; break;
                    case 'F': value = false; break;
                    case 'T': value = true; break;
                    case 'S': value = StopIteration; break;
                    case '.': value = Ellipsis; break;
                    case 'i': value = input.ReadInt32(); break;
                    case 'I': value = Normalize(input.ReadInt64()); break;
                    case 'l': value = ReadLong(); break;
                    case 'g': value = input.ReadDouble(); break;
                    case 'f': value = TextFloat(); break;
                    case 'y': value = new Complex(input.ReadDouble(), input.ReadDouble()); break;
                    case 'x': value = new Complex(TextFloat(), TextFloat()); break;
                    case 's': value = Bytes(input.ReadInt32()); break;
                    case 'u': case 't': case 'a': case 'A': value = Utf8.GetString(Bytes(input.ReadInt32())); break;
                    case 'z': case 'Z': value = Utf8.GetString(Bytes(input.ReadByte())); break;
                    case 'r':
                        int target = input.ReadInt32();
                        if (target < 0 || target >= references.Count || references[target] == NullMarker) throw Invalid();
                        return references[target];
                    case '{':
                        var map = new Map();
                        Store(index, map);
                        while (true)
                        {
                            var key = Read(depth + 1);
                            if (key == NullMarker) break;
                            // OrderedDictionary does not allow null keys; represent Python None with a sentinel.
                            key = key ?? NoneKey;
                            if (key is Map || key is List<object> || (key is PythonSet setKey && !setKey.Frozen) || map.Contains(key)) throw Invalid();
                            map.Add(key, Required(depth + 1));
                        }
                        return map;
                    case '[':
                        size = Count(input.ReadInt32());
                        if (size > MaxItems - readCount) throw Invalid();
                        var list = new List<object>(size);
                        Store(index, list);
                        for (int i = 0; i < size; i++) list.Add(Required(depth + 1));
                        return list;
                    case '(': case ')':
                        size = Count(tag == ')' ? input.ReadByte() : input.ReadInt32());
                        if (size > MaxItems - readCount) throw Invalid();
                        var tuple = new object[size];
                        Store(index, tuple);
                        for (int i = 0; i < size; i++) tuple[i] = Required(depth + 1);
                        return tuple;
                    case '<': case '>':
                        size = Count(input.ReadInt32());
                        if (size > MaxItems - readCount) throw Invalid();
                        var set = new PythonSet(tag == '>', size);
                        for (int i = 0; i < size; i++) set.Elements[i] = Required(depth + 1);
                        value = set;
                        break;
                    default: throw Invalid();
                }
                return Store(index, value);
            }
        }

        private static readonly object NoneKey = new object();

        private sealed class Writer
        {
            private readonly BinaryWriter output;
            private readonly Dictionary<object, int> references = new Dictionary<object, int>(IdentityComparer.Instance);
            private int writtenCount;
            internal Writer(BinaryWriter output) { this.output = output; }
            private void Tag(char tag) => output.Write((byte)tag);
            private bool First(object value, char tag)
            {
                if (references.TryGetValue(value, out int index))
                {
                    Tag('r'); output.Write(index); return false;
                }
                references.Add(value, references.Count);
                output.Write((byte)(tag | 128));
                return true;
            }
            private void Reserve(long size)
            {
                if (output.BaseStream.Position + size > MaxBytes) throw Invalid();
            }
            private void Elements(IEnumerable values, int depth)
            {
                foreach (var element in values) Write(element, depth + 1);
            }
            private void Long(BigInteger value)
            {
                if (value >= int.MinValue && value <= int.MaxValue) { Tag('i'); output.Write((int)value); return; }
                var bytes = BigInteger.Abs(value).ToByteArray();
                int size = bytes.Length;
                while (size > 0 && bytes[size - 1] == 0) size--;
                int last = bytes[size - 1], bitCount = (size - 1) * 8;
                while (last > 0) { bitCount++; last >>= 1; }
                int count = (bitCount + 14) / 15;
                Reserve(5L + count * 2L);
                Tag('l'); output.Write(value.Sign * count);
                int buffer = 0, bits = 0, position = 0;
                for (int i = 0; i < count; i++)
                {
                    while (bits < 15 && position < size)
                    {
                        buffer |= bytes[position++] << bits;
                        bits += 8;
                    }
                    output.Write((ushort)(buffer & 32767));
                    buffer >>= 15;
                    bits -= 15;
                }
            }

            internal void Write(object value, int depth)
            {
                if (depth > MaxDepth || ++writtenCount > MaxItems) throw Invalid();
                // Fixed-width values can cross the limit by at most one primitive; check after writing as well.
                if (value == null || value == NoneKey) Tag('N');
                else if (value == StopIteration) Tag('S');
                else if (value == Ellipsis) Tag('.');
                else if (value is bool boolean) Tag(boolean ? 'T' : 'F');
                else if (value is int integer) { Tag('i'); output.Write(integer); }
                else if (value is BigInteger big) Long(big);
                else if (value is double number) { Tag('g'); output.Write(number); }
                else if (value is Complex complex) { Tag('y'); output.Write(complex.Real); output.Write(complex.Imaginary); }
                else if (value is byte[] bytes)
                {
                    if (First(value, 's')) { Reserve(4L + bytes.Length); output.Write(bytes.Length); output.Write(bytes); }
                }
                else if (value is string text)
                {
                    if (First(value, 'u')) { int length = Utf8.GetByteCount(text); Reserve(4L + length); output.Write(length); output.Write(Utf8.GetBytes(text)); }
                }
                else if (value is Map map)
                {
                    if (First(value, '{'))
                    {
                        foreach (DictionaryEntry entry in map) { Write(entry.Key, depth + 1); Write(entry.Value, depth + 1); }
                        Tag('0');
                    }
                }
                else if (value is List<object> list)
                {
                    if (First(value, '[')) { output.Write(list.Count); Elements(list, depth); }
                }
                else if (value is object[] tuple)
                {
                    if (First(value, '(')) { output.Write(tuple.Length); Elements(tuple, depth); }
                }
                else if (value is PythonSet set)
                {
                    if (First(value, set.Frozen ? '>' : '<')) { output.Write(set.Elements.Length); Elements(set.Elements, depth); }
                }
                else throw Invalid();
                Reserve(0);
            }
        }
    }
}
