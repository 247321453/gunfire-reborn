"""Minimal read-only UnityFS block decompressor for local resource inspection."""
import struct
import lzma


def lz4(data, expected):
    out = bytearray()
    pos = 0
    while pos < len(data):
        token = data[pos]; pos += 1
        length = token >> 4
        if length == 15:
            while True:
                extra = data[pos]; pos += 1; length += extra
                if extra != 255: break
        out += data[pos:pos+length]; pos += length
        if pos >= len(data): break
        distance = data[pos] | (data[pos+1] << 8); pos += 2
        if not distance or distance > len(out):
            raise ValueError('Invalid LZ4 match')
        length = token & 15
        if length == 15:
            while True:
                extra = data[pos]; pos += 1; length += extra
                if extra != 255: break
        length += 4
        start = len(out) - distance
        while length:
            count = min(length, distance)
            out += out[start:start+count]
            length -= count
    if len(out) != expected:
        raise ValueError(('LZ4 size', len(out), expected))
    return bytes(out)


def decompress(data, expected, flags):
    kind = flags & 63
    if kind == 0: return data
    if kind in (2, 3):
        try:
            from lz4 import block as lz4_block
        except ImportError:
            return lz4(data, expected)
        return lz4_block.decompress(data, uncompressed_size=expected)
    if kind == 1:
        return lzma.decompress(data, format=lzma.FORMAT_ALONE)
    raise ValueError(('Compression', kind))


def unpack(data, metadata_only=False):
    start = data.find(b'UnityFS\0', 0, 256)
    if start < 0: raise ValueError('Missing UnityFS header')
    data = data[start:]
    pos = 8
    version = struct.unpack_from('>I',data,pos)[0];pos += 4
    for _ in range(2): pos = data.index(b'\0',pos)+1
    total, packed, raw, flags = struct.unpack_from('>QIII',data,pos);pos += 20
    if version >= 7: pos = (pos+15)&~15
    info_at = total-packed if flags & 128 else pos
    info = decompress(data[info_at:info_at+packed],raw,flags)
    bodypos = pos if flags & 128 else pos+packed
    if flags & 512: bodypos = (bodypos+15)&~15
    n = struct.unpack_from('>I',info,16)[0];off = 20
    descriptors = []
    for _ in range(n):
        plain, compressed, blockflags = struct.unpack_from('>IIH',info,off);off += 10
        descriptors.append((bodypos, plain, compressed, blockflags))
        bodypos += compressed
    count = struct.unpack_from('>I',info,off)[0];off += 4
    nodes = []
    for _ in range(count):
        begin, size, nodeflags = struct.unpack_from('>QQI',info,off);off += 20
        end = info.index(b'\0',off);name = info[off:end].decode();off = end+1
        nodes.append((begin,size,nodeflags,name))
    if metadata_only:
        nodes=[r for r in nodes if not r[3].endswith(('.resS','.resource'))]
    need=max((begin+size for begin,size,flags,name in nodes),default=0)
    blocks=[];position=0
    for bodypos,plain,compressed,blockflags in descriptors:
        if position>=need:break
        blocks.append(decompress(data[bodypos:bodypos+compressed],plain,blockflags))
        position+=plain
    content=b''.join(blocks)
    return [(name,content[begin:begin+size]) for begin,size,flags,name in nodes]
