"""Gunfire Reborn EF2S v1 save container, entirely offline."""
from pathlib import Path
import json
import struct
import sys

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad


def resource_path(name):
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / name


def _constants():
    data = json.loads(resource_path('resources/archive_constants.json').read_text(encoding='utf-8'))
    key = data['key_string'].ljust(32, ' ').encode('utf-8')
    iv = data['iv_string'].ljust(16, ' ').encode('utf-8')
    if len(key) != 32 or len(iv) != 16:
        raise ValueError('编辑器内置的存档参数不完整。')
    return key, iv


def _make_crc_table():
    table = []
    for byte in range(256):
        crc = byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA002 if crc & 1 else 0)
        table.append(crc)
    return tuple(table)


_CRC_TABLE = _make_crc_table()


def checksum(data):
    crc = 0
    for byte in data:
        crc = (crc >> 8) ^ _CRC_TABLE[(crc ^ byte) & 255]
    return crc


def decode(data):
    if len(data) > 64 * 1024 * 1024:
        raise ValueError('存档超过 64 MB，暂不支持此文件。')
    if data[:4] != b'EF2S':
        raise ValueError('不是支持的枪火重生 PC 存档（EF2S）。请选择 user_*.dat。')
    if len(data) < 23 or data[4] != 1 or (len(data) - 7) % 16:
        raise ValueError('存档版本不受支持，或文件不完整。')
    encrypted = data[7:]
    if struct.unpack_from('<H', data, 5)[0] != checksum(encrypted):
        raise ValueError('存档校验失败。请重新复制完整的存档文件。')
    key, iv = _constants()
    try:
        return unpad(AES.new(key, AES.MODE_CBC, iv).decrypt(encrypted), 16)
    except ValueError as error:
        raise ValueError('无法解密此版本的存档。') from error


def encode(plain):
    key, iv = _constants()
    encrypted = AES.new(key, AES.MODE_CBC, iv).encrypt(pad(plain, 16))
    return b'EF2S\x01' + struct.pack('<H', checksum(encrypted)) + encrypted
