"""Editable save model. Only Cash and WeaponStore are changed on export."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation
from pathlib import Path
import hashlib
import io
import marshal
import math
import os
import tempfile

from outer_codec import decode, encode
from steam_accounts import steam_accounts
from vault_codec import decode_vault, encode_vault, new_weapon


class SaveDocument:
    def __init__(self, path, raw, data, catalog):
        self.path = Path(path).resolve()
        self.original_bytes = raw
        self.original_data = deepcopy(data)
        self.data = data
        self.catalog = catalog
        self.weapons = {int(x['id']): x for x in catalog['weapons']}
        self.inscriptions = {int(x['id']): x for x in catalog['inscriptions']}
        self.prefixes = {int(x['id']): x for x in catalog['prefixes']}
        self.vault, self.vault_context = decode_vault(data, steam_accounts(self.path))
        self.original_vault = deepcopy(self.vault)
        self._cash = data['活动']['Cash']
        self.capacity = catalog.get('vault_capacity', catalog.get('limits', {}).get('vault_capacity', 16))
        self.last_export_path = None

    @classmethod
    def load(cls, path, catalog):
        path = Path(path).expanduser().resolve()
        with path.open('rb') as stream:
            raw = stream.read(64 * 1024 * 1024 + 1)
        try:
            payload = io.BytesIO(decode(raw))
            data = marshal.load(payload)
            if payload.read(1):
                raise ValueError('存档末尾包含无法识别的数据。')
        except (EOFError, TypeError) as error:
            raise ValueError('存档数据不完整或不是支持的 PC 存档。') from error
        if not isinstance(data, dict) or not isinstance(data.get('活动'), dict):
            raise ValueError('找不到灵玉和角色信息。')
        if type(data['活动'].get('Cash')) is not int:
            raise ValueError('存档的灵玉字段格式不受支持。')
        return cls(path, raw, data, catalog)

    def summary(self):
        base, active = self.data['基础'], self.data['活动']
        return {'name': str(base.get('Name', '未命名角色')),
                'level': active.get('Grade', '—'), 'soul': self._cash,
                'weapon_count': len(self.list_weapons()), 'capacity': self.capacity,
                'source_name': self.path.name,
                'online_time': active.get('OnlineTime'), 'quit_time': active.get('QuitTime')}

    def get_soul(self):
        return self._cash

    def set_soul(self, value):
        if type(value) is not int or not 0 <= value <= 2147483647:
            raise ValueError('灵玉请输入 0 至 2147483647 之间的整数。')
        self._cash = value

    def _prefix_fields(self, record):
        entries = record.get('Com', {}).get('Enhance', {}).get('EH', {})
        if not entries:
            return 0, None
        prefix_id = next(iter(entries))
        props = entries[prefix_id]
        known = self.prefixes.get(prefix_id)
        if known and known.get('stat_key') in props:
            pair = props[known['stat_key']]
            index = int(known.get('component_index', 0))
            return prefix_id, pair[index] / float(known.get('raw_scale', 1))
        # Preserve unknown prefixes and allow an explicit replacement/removal.
        if isinstance(props, dict) and props:
            pair = next(iter(props.values()))
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                return prefix_id, pair[0] or pair[1]
        return prefix_id, None

    def _dto(self, slot, record):
        prefix_id, prefix_value = self._prefix_fields(record)
        weapon_id = record['SID']
        return {'slot': slot, 'weapon_id': weapon_id,
                'name': self.weapons.get(weapon_id, {}).get('name', f'未知武器 #{weapon_id}'),
                'level': 0,
                'inscriptions': list(record.get('Com', {}).get('Inscription', {}).get('Inscription', [])),
                'prefix_id': prefix_id, 'prefix_value': prefix_value}

    def list_weapons(self):
        return [self._dto(slot, record) for slot, record in sorted(self.vault.items()) if record]

    def new_slot(self):
        limit = self.capacity if type(self.capacity) is int else max(12, max(self.vault, default=0) + 1)
        for slot in range(1, limit + 1):
            if not self.vault.get(slot):
                return slot
        raise ValueError(f'宝库的 {limit} 个槽位已满，请先删除或替换一把武器。')

    @staticmethod
    def _same_value(a, b):
        if a is None or b is None:
            return a is b
        try:
            return math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-9)
        except (TypeError, ValueError):
            return a == b

    def _unchanged(self, slot, weapon_id, inscriptions, prefix_id, prefix_value):
        current = self.vault.get(slot)
        if not current:
            return False
        dto = self._dto(slot, current)
        return (dto['weapon_id'] == weapon_id and dto['inscriptions'] == list(inscriptions)
                and dto['prefix_id'] == prefix_id and self._same_value(dto['prefix_value'], prefix_value))

    def _validate_inscription_compatibility(self, slot, weapon_id, inscriptions):
        # Unknown IDs from a newer save remain intact. Known invalid combinations
        # must be corrected explicitly, rather than silently discarded by the game.
        weapon = self.weapons.get(weapon_id)
        if weapon is None:
            return
        for inscription_id in inscriptions:
            info = self.inscriptions.get(inscription_id)
            if info is None:
                continue
            allowed = info.get('weapon_ids')
            if allowed is not None and weapon_id not in allowed:
                raise ValueError(
                    f"槽位 {slot} 的“{weapon['name']}”不适配词条 #{inscription_id}：\n"
                    f"{info.get('description') or info.get('name', inscription_id)}\n\n"
                    '游戏会移除这条词条，请在该槽位手动移除或替换后再保存。')

    def validate_weapon(self, slot, weapon_id, level, inscriptions, prefix_id, prefix_value):
        if type(slot) is not int or slot < 1 or slot > 10000:
            raise ValueError('宝库槽位无效。')
        if self.capacity is not None and slot > self.capacity and slot not in self.vault:
            raise ValueError('槽位超过当前宝库容量。')
        if type(weapon_id) is not int or weapon_id <= 0:
            raise ValueError('请选择有效的武器。')
        if not isinstance(inscriptions, (list, tuple)) or any(type(i) is not int for i in inscriptions):
            raise ValueError('词条格式无效。')
        self._validate_inscription_compatibility(slot, weapon_id, inscriptions)
        if self._unchanged(slot, weapon_id, inscriptions, prefix_id, prefix_value):
            return
        existing = self._dto(slot, self.vault[slot]) if self.vault.get(slot) else None
        if weapon_id not in self.weapons and (not existing or existing['weapon_id'] != weapon_id):
            raise ValueError('这把武器未收录，无法新增；原存档中的未知武器可以保留。')
        if len(inscriptions) > 6 or len(set(inscriptions)) != len(inscriptions):
            raise ValueError('每把武器最多 6 条词条，且不能重复。')
        if not existing or list(inscriptions) != existing['inscriptions'] or weapon_id != existing['weapon_id']:
            gemini = orange = 0
            for item in inscriptions:
                info = self.inscriptions.get(item)
                if info is None:
                    if not existing or item not in existing['inscriptions']:
                        raise ValueError(f'词条 #{item} 未收录，无法新增。')
                    continue
                quality = info.get('quality')
                gemini += int(quality == '双子' or info.get('is_gemini', False))
                orange += int(quality == '橙色')
                conflicts = set(info.get('exclude_ids', [])) & set(inscriptions)
                if conflicts:
                    name = info.get('name', str(item))
                    other = self.inscriptions.get(next(iter(conflicts)), {}).get('name', str(next(iter(conflicts))))
                    raise ValueError(f'“{name}”与“{other}”互斥，请保留其中一条。')
            if gemini > 1 or orange > 3:
                raise ValueError('每把武器最多 1 条双子词条、3 条橙色词条。')
        if type(prefix_id) is not int or prefix_id < 0:
            raise ValueError('前缀类型无效。')
        prefix_unchanged = (existing and weapon_id == existing['weapon_id']
                            and prefix_id == existing['prefix_id']
                            and self._same_value(prefix_value, existing['prefix_value']))
        if prefix_id and not prefix_unchanged:
            info = self.prefixes.get(prefix_id)
            if not info or not info.get('stat_key'):
                raise ValueError('该前缀的属性映射未收录，请保留原值或选择其他前缀。')
            try:
                number = Decimal(str(prefix_value))
            except (InvalidOperation, ValueError):
                raise ValueError('前缀数值无效。')
            if not number.is_finite() or not Decimal(str(info['min'])) <= number <= Decimal(str(info['max'])):
                raise ValueError(f"{info['name']}的范围为 {info['min']}–{info['max']}{info.get('unit', '')}。")
            raw = number * Decimal(str(info.get('raw_scale', 1)))
            if raw != raw.to_integral_value():
                raise ValueError('前缀数值的小数位过多，请按界面步长输入。')
            allowed = info.get('weapon_ids')
            if allowed is not None and weapon_id not in allowed:
                raise ValueError('此武器不适配所选前缀。')

    def upsert_weapon(self, slot, weapon_id, level, inscriptions, prefix_id, prefix_value):
        self.validate_weapon(slot, weapon_id, level, inscriptions, prefix_id, prefix_value)
        if self._unchanged(slot, weapon_id, inscriptions, prefix_id, prefix_value):
            return
        before = self.vault.get(slot)
        if before and before['SID'] == weapon_id:
            record = deepcopy(before)
        else:
            record = new_weapon(weapon_id)
        component = record.setdefault('Com', {})
        ins = component.setdefault('Inscription', {})
        old_inscriptions = ins.get('Inscription', [])
        if list(inscriptions) != old_inscriptions:
            ins['Inscription'] = list(inscriptions)
            # The game clears all sealed options when one becomes an active inscription.
            if set(inscriptions) & set(ins.get('SealedIns', [])):
                ins['SealedIns'] = []
        enhancement = component.setdefault('Enhance', {})
        old_prefix_id, old_prefix_value = self._prefix_fields(record)
        if prefix_id != old_prefix_id or not self._same_value(prefix_value, old_prefix_value):
            if not prefix_id:
                enhancement['EH'] = {}
            else:
                info = self.prefixes[prefix_id]
                value = int(Decimal(str(prefix_value)) * Decimal(str(info.get('raw_scale', 1))))
                # Editing one numerical property must preserve all other saved
                # properties, including fields added by a later game version.
                same_prefix = prefix_id == old_prefix_id
                entries = deepcopy(enhancement.get('EH', {})) if same_prefix else {}
                properties = deepcopy(entries.get(prefix_id, {}))
                pair = list(properties.get(info['stat_key'], (0, 0)))
                pair[int(info.get('component_index', 0))] = value
                properties[info['stat_key']] = tuple(pair)
                entries[prefix_id] = properties
                enhancement['EH'] = entries
        self.vault[slot] = record

    def delete_weapon(self, slot):
        if not self.vault.get(slot):
            raise ValueError('所选槽位没有武器。')
        del self.vault[slot]

    def duplicate_weapon(self, slot):
        if not self.vault.get(slot):
            raise ValueError('所选槽位没有武器。')
        target = self.new_slot()
        self.vault[target] = deepcopy(self.vault[slot])
        return target

    def export_bytes(self):
        # Also check untouched slots loaded from older editor versions.
        for slot, record in self.vault.items():
            if record:
                self._validate_inscription_compatibility(
                    slot, record['SID'],
                    record.get('Com', {}).get('Inscription', {}).get('Inscription', []))
        if self._cash == self.original_data['活动']['Cash'] and self.vault == self.original_vault:
            return self.original_bytes
        output_data = deepcopy(self.original_data)
        output_data['活动']['Cash'] = self._cash
        encode_vault(output_data, self.vault, self.vault_context)
        payload = marshal.dumps(output_data, 4)
        raw = encode(payload)
        verification = marshal.loads(decode(raw))
        checked_vault, _ = decode_vault(verification, steam_accounts(self.path))
        if verification != output_data or checked_vault != self.vault:
            raise ValueError('导出后的重新读取验证失败，文件未保存。')
        # Check every non-target field, including all other account-encrypted blocks.
        verification['活动']['Cash'] = self.original_data['活动']['Cash']
        if 'WeaponStore' in self.original_data['基础']:
            verification['基础']['WeaponStore'] = self.original_data['基础']['WeaponStore']
        else:
            verification['基础'].pop('WeaponStore', None)
        if verification != self.original_data:
            raise ValueError('检测到目标之外的数据发生变化，文件未保存。')
        return raw

    def save_as(self, path):
        target = Path(path).expanduser().resolve()
        raw = self.export_bytes()
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.save-', suffix='.tmp', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if temporary.read_bytes() != raw:
                raise ValueError('文件写入校验失败。')
            os.replace(temporary, target)
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        self.last_export_path = target
        return {'path': str(target), 'sha256': hashlib.sha256(raw).hexdigest()}
