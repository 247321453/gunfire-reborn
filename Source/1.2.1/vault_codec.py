"""Account-derived, offline codec for the PC game's encrypted WeaponStore.

The outer save is already a decoded Python dictionary when passed here. This
module modifies only 基础.WeaponStore and never opens files or contacts the game.
Unchanged vaults retain their exact original ciphertext; unknown vault fields
are retained by returning the complete dictionary rather than a projection.
"""

from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import hmac
import io
from itertools import chain
import marshal
import zlib

from Crypto.Cipher import DES
from Crypto.Util.Padding import pad, unpad


_FIXED_IV = hashlib.md5(b"QIANGHUO").hexdigest()[-8:].encode("ascii")
_MISSING = object()


class VaultError(ValueError):
    """The vault cannot be decoded or safely serialized."""


@dataclass
class VaultContext:
    storage_kind: str
    account_key: bytes | None = field(default=None, repr=False)
    original_value: object = field(default=None, repr=False)
    original_vault: dict = field(default_factory=dict, repr=False)


def _basic(data):
    if not isinstance(data, dict) or not isinstance(data.get("基础"), dict):
        raise VaultError("存档中没有有效的基础资料。")
    return data["基础"]


def _account_keys(basic, fallback_accounts=()):
    # Try the original fields first. Only encrypted vaults request local IDs.
    candidates = [basic.get("BirAccount")]
    birth = basic.get("ArchiveBirthInfo")
    if isinstance(birth, dict):
        candidates.append(birth.get("Creator"))
    seen = set()
    for account in chain(candidates, fallback_accounts):
        if isinstance(account, bool):
            continue
        if isinstance(account, str):
            if not account.isascii() or not account.isdecimal():
                continue
            account = int(account)
        if not isinstance(account, int) or account <= 0:
            continue
        key = ("GUNFIRE%d" % account).encode("ascii")
        if key not in seen:
            seen.add(key)
            yield key


def _checksum(payload, account_key):
    value = zlib.crc32(account_key, zlib.crc32(payload)) & 0xffffffff
    return ("%08x" % value).encode("ascii")


def _des(account_key):
    key = hashlib.md5(account_key).hexdigest()[:8].encode("ascii")
    return DES.new(key, DES.MODE_CBC, _FIXED_IV)


def _validate_vault(vault):
    if not isinstance(vault, dict):
        raise VaultError("宝库数据不是支持的槽位字典。")
    for slot, weapon in vault.items():
        if type(slot) is not int or slot < 1 or not isinstance(weapon, dict):
            raise VaultError("宝库中存在无法识别的槽位数据；已停止修改。")
        # An empty slot dictionary is a valid absence marker in game messages.
        if weapon and (type(weapon.get("SID")) is not int
                       or not isinstance(weapon.get("Com"), dict)):
            raise VaultError("宝库中存在无法识别的武器数据；已停止修改。")
    return vault


def _decrypt(blob, account_key):
    if not isinstance(blob, bytes) or not blob or len(blob) % 8:
        raise VaultError("宝库加密数据不完整。")
    try:
        body = unpad(_des(account_key).decrypt(blob), 8)
    except ValueError as error:
        raise VaultError("宝库密钥或加密格式不匹配。") from error
    if len(body) < 9 or not hmac.compare_digest(
            body[-8:], _checksum(body[:-8], account_key)):
        raise VaultError("宝库数据校验失败。")
    try:
        stream = io.BytesIO(body[:-8])
        vault = marshal.load(stream)
        if stream.read(1):
            raise VaultError("宝库数据含有不受支持的额外内容。")
    except (EOFError, TypeError, ValueError) as error:
        raise VaultError("无法解析此版本的宝库。") from error
    return _validate_vault(vault)


def _encrypt(vault, account_key):
    _validate_vault(vault)
    try:
        # v4 is supported by the game's embedded Python 3.6 marshal reader.
        payload = marshal.dumps(vault, 4)
    except (TypeError, ValueError) as error:
        raise VaultError("宝库中存在无法保存的数据类型。") from error
    blob = _des(account_key).encrypt(pad(payload + _checksum(payload, account_key), 8))
    if _decrypt(blob, account_key) != vault:
        raise VaultError("宝库重新读取校验未通过，未写入存档。")
    return blob


def decode_vault(data, fallback_accounts=()):
    """Return the full vault and an opaque context, without mutating data.

    A historical DecryptFail entry is intentionally ignored: it may survive
    after a previous failure even when the current encrypted vault is valid.
    """
    basic = _basic(data)
    value = basic.get("WeaponStore", _MISSING)
    if value is _MISSING or isinstance(value, dict):
        key = next(_account_keys(basic), None)
        if value is _MISSING:
            return {}, VaultContext("absent", key)
        vault = deepcopy(_validate_vault(value))
        return vault, VaultContext("plain", key,
                                   deepcopy(value), deepcopy(vault))
    if not isinstance(value, bytes):
        raise VaultError("此存档的宝库储存格式暂不支持。")
    if not value or len(value) % 8:
        raise VaultError("宝库加密数据不完整。")
    attempted = False
    for key in _account_keys(basic, fallback_accounts):
        attempted = True
        try:
            vault = _decrypt(value, key)
        except VaultError:
            continue
        return vault, VaultContext("encrypted", key, value, deepcopy(vault))
    if not attempted:
        raise VaultError("未找到宝库账号标识。请在保存这份存档的 Steam 电脑上打开。")
    raise VaultError("宝库未通过解密校验。请确认本机有对应的 Steam 存档目录，或检查存档是否完整、版本是否兼容。")


def encode_vault(data, vault, context):
    """Write only WeaponStore back into data and return that same data object."""
    basic = _basic(data)
    _validate_vault(vault)
    if not isinstance(context, VaultContext):
        raise VaultError("缺少原始宝库上下文，请重新打开存档。")
    if vault == context.original_vault:
        if context.storage_kind == "absent":
            basic.pop("WeaponStore", None)
        else:
            basic["WeaponStore"] = deepcopy(context.original_value)
        return data
    if context.storage_kind == "plain":
        basic["WeaponStore"] = deepcopy(vault)
        return data
    if context.storage_kind not in ("absent", "encrypted") or not context.account_key:
        raise VaultError("缺少宝库加密信息，无法安全写入武器。")
    # Compute and verify before changing the caller's dictionary.
    encrypted = _encrypt(vault, context.account_key)
    basic["WeaponStore"] = encrypted
    return data


def new_weapon(weapon_id):
    """Minimum persistent shape used by GetWeaponItemSaveInfo in the game."""
    if type(weapon_id) is not int or weapon_id <= 0:
        raise VaultError("武器 ID 必须是正整数。")
    return {"SID": weapon_id,
            "Com": {"Enhance": {"EH": {}, "TEHI": {}},
                    "Inscription": {"Inscription": [], "SealedIns": []}}}
