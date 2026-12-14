"""Self-contained integration checks using invented data and temporary files."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import json
import marshal
import tempfile
import unittest
from unittest.mock import Mock, patch

from catalog import load_catalog
from outer_codec import decode, encode
from save_document import SaveDocument
from synthetic_fixture import make_synthetic_save
from vault_codec import decode_vault, encode_vault


class EditorIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()
        cls.fixture_directory = tempfile.TemporaryDirectory(prefix='gunfire-editor-tests-')
        cls.addClassCleanup(cls.fixture_directory.cleanup)
        cls.fixture = Path(cls.fixture_directory.name) / 'user_1.dat'
        cls.source_bytes = make_synthetic_save()
        cls.fixture.write_bytes(cls.source_bytes)

    def doc(self):
        return SaveDocument.load(self.fixture, self.catalog)

    def open_editor(self, path):
        from editor_ui import EditorApp
        app = EditorApp(catalog=self.catalog)
        self.addCleanup(app.destroy)
        app.withdraw()
        app.open_document(path)
        app.update()
        return app

    def test_edit_selected_slot_and_refill_deleted_slot(self):
        app = self.open_editor(self.fixture)
        slots = tuple(str(i) for i in range(1, 17))
        original = deepcopy(app.document.vault)
        self.assertEqual(app.weapon_tree.get_children(), slots)
        app.weapon_tree.selection_set("5")
        app.update()
        with patch("editor_ui.messagebox.askyesno", return_value=True):
            app.delete_button.invoke()
        self.assertEqual(app.weapon_tree.get_children(), slots)
        self.assertEqual(app.weapon_tree.selection(), ("5",))
        self.assertEqual(app.weapon_tree.set("5", "name"), "空槽位")
        self.assertTrue(app.copy_button.instate(["disabled"]))
        self.assertEqual(app.document.vault[6], original[6])

        app._search.set("16")
        app.update()
        self.assertEqual(app.weapon_tree.selection(), ("16",))
        with patch.object(app, "_pick_weapon", return_value=None):
            app.replace_button.invoke()
        self.assertNotIn(16, app.document.vault)
        with patch.object(app, "_pick_weapon", return_value=1002):
            app.replace_button.invoke()
        self.assertNotIn(5, app.document.vault)
        self.assertNotIn(13, app.document.vault)
        self.assertEqual(app.weapon_tree.get_children(), slots)
        self.assertEqual(app.weapon_tree.selection(), ("16",))
        app.weapon_tree.selection_set("5")
        app.update()
        with patch.object(app, "_pick_weapon", return_value=1003):
            app.add_button.invoke()
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "slots.dat"
            app.document.save_as(target)
            after = SaveDocument.load(target, self.catalog).vault
        self.assertEqual(after[5]["SID"], 1003)
        self.assertEqual(after[16]["SID"], 1002)
        self.assertEqual({k: v for k, v in after.items() if k not in (5, 16)},
                         {k: v for k, v in original.items() if k != 5})

    def test_sorted_inscriptions_in_picker_details_and_saved_edit(self):
        original = [4806, 4849, 4839, 4827, 4820, 4802]
        doc = self.doc()
        doc.upsert_weapon(1, 1703, 0, original, 13804, 30)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "effects.dat"
            doc.save_as(path)
            app = self.open_editor(path)
            view_order = [4839, 4820, 4849, 4827, 4802, 4806]
            tree = app.inscription_tree
            effects = [tree.set(row, "description") for row in tree.get_children()]
            self.assertEqual(effects, [app.catalog.description(iid) for iid in view_order])
            self.assertEqual(app.document.export_bytes(), path.read_bytes())
            app._prefix_value.set("25")
            app.apply_button.invoke()
            self.assertEqual(app.document.list_weapons()[0]["inscriptions"], original)
            tree.selection_set("2")  # Remove 4849 from the sorted list.
            app.remove_ins_button.invoke()
            with patch("editor_ui.ItemPicker", return_value=SimpleNamespace(result=4891)) as picker:
                app.add_ins_button.invoke()
            rows = picker.call_args.args[2]
            self.assertEqual(list(dict.fromkeys(row[2] for row in rows)), ["橙色", "蓝色", "绿色"])
            for quality in ("橙色", "蓝色", "绿色"):
                offered = [row[0] for row in rows if row[2] == quality]
                self.assertEqual(offered, [r["id"] for r in self.catalog["inscriptions"] if r["id"] in set(offered)])
            self.assertEqual(tree.set(tree.selection()[0], "description"), app.catalog.description(4891))
            with patch("editor_ui.filedialog.asksaveasfilename", return_value=str(path)), patch("editor_ui.messagebox.showinfo"):
                self.assertTrue(app.export_document())
            self.assertEqual(SaveDocument.load(path, self.catalog).list_weapons()[0]["inscriptions"],
                             [4839, 4820, 4891, 4827, 4802, 4806])

    def test_picker_order_with_nonsequential_ids_and_unknown_effects(self):
        from editor_ui import CatalogView
        catalog = CatalogView({"inscriptions": [{"id": 42, "quality": "蓝色"}, {"id": 6, "quality": "绿色"},
                                                {"id": 29, "quality": "橙色"}, {"id": 3, "quality": "蓝色"},
                                                {"id": 88, "quality": "双子"}]})
        self.assertEqual(catalog.sorted_inscriptions([3, 999, 6, 998, 88, 42, 29]),
                         [88, 29, 42, 3, 6, 999, 998])

    def assert_other_fields(self, document, exported):
        actual = marshal.loads(decode(exported))
        actual['活动']['Cash'] = document.original_data['活动']['Cash']
        actual['基础']['WeaponStore'] = document.original_data['基础']['WeaponStore']
        self.assertEqual(actual, document.original_data)

    def test_unedited_export_is_byte_identical(self):
        document = self.doc()
        self.assertEqual(document.export_bytes(), self.source_bytes)
        self.assertEqual(len(document.list_weapons()), 12)
        for item in document.list_weapons():
            document.upsert_weapon(item['slot'], item['weapon_id'], 0, item['inscriptions'],
                                   item['prefix_id'], item['prefix_value'])
        self.assertEqual(document.export_bytes(), self.source_bytes)

    def test_cash_changes_only_cash(self):
        document = self.doc()
        document.set_soul(36000)
        raw = document.export_bytes()
        data = marshal.loads(decode(raw))
        vault, _ = decode_vault(data)
        self.assertEqual(data['活动']['Cash'], 36000)
        self.assertEqual(data['基础']['WeaponStore'], document.original_data['基础']['WeaponStore'])
        self.assertEqual(vault, document.original_vault)
        self.assert_other_fields(document, raw)

    def test_prefix_display_units_write_expected_raw_integer(self):
        document = self.doc()
        item = document.list_weapons()[0]
        document.upsert_weapon(1, item['weapon_id'], 0, item['inscriptions'], 13804, 20.01)
        raw = document.export_bytes()
        vault, _ = decode_vault(marshal.loads(decode(raw)))
        self.assertEqual(vault[1]['Com']['Enhance']['EH'][13804]['AttSpeed'], (2001, 0))
        expected = deepcopy(document.original_vault)
        expected[1]['Com']['Enhance']['EH'][13804]['AttSpeed'] = (2001, 0)
        self.assertEqual(vault, expected)
        self.assert_other_fields(document, raw)

    def test_every_configured_prefix_minimum_and_maximum(self):
        for prefix in self.catalog['prefixes']:
            if not prefix.get('mapping_verified'):
                continue
            for value in (prefix['min'], prefix['max']):
                with self.subTest(prefix=prefix['id'], value=value):
                    document = self.doc()
                    weapon_id = prefix['weapon_ids'][0]
                    document.upsert_weapon(13, weapon_id, 0, [], prefix['id'], value)
                    vault, _ = decode_vault(marshal.loads(decode(document.export_bytes())))
                    pair = vault[13]['Com']['Enhance']['EH'][prefix['id']][prefix['stat_key']]
                    expected = round(value * prefix['raw_scale'])
                    self.assertEqual(pair[prefix['component_index']], expected)

    def test_new_weapon_inscription_and_duplicate_independence(self):
        document = self.doc()
        document.upsert_weapon(13, 1002, 0, [4801], 0, None)
        copied = document.duplicate_weapon(13)
        document.upsert_weapon(13, 1003, 0, [], 0, None)
        self.assertEqual(document.vault[copied]['SID'], 1002)
        self.assertEqual(document.vault[copied]['Com']['Inscription']['Inscription'], [4801])
        raw = document.export_bytes()
        vault, _ = decode_vault(marshal.loads(decode(raw)))
        self.assertEqual(vault, document.vault)
        self.assert_other_fields(document, raw)

    def test_capacity_and_invalid_edits_do_not_mutate(self):
        document = self.doc()
        while len(document.list_weapons()) < 16:
            document.duplicate_weapon(1)
        with self.assertRaises(ValueError):
            document.duplicate_weapon(1)
        before = deepcopy(document.vault)
        for amount in (-1, 3.4, True, 2147483648):
            with self.assertRaises(ValueError):
                document.set_soul(amount)
        with self.assertRaises(ValueError):
            document.upsert_weapon(1, 1703, 0, [4801]*7, 0, None)
        with self.assertRaises(ValueError):
            document.upsert_weapon(1, 1703, 0, [], 13804, float('nan'))
        self.assertEqual(before, document.vault)

    def test_chiqing_rejects_invalid_skill_inscription_without_changes(self):
        document = self.doc()
        before = deepcopy(document.vault)
        with self.assertRaisesRegex(ValueError, '13087'):
            document.upsert_weapon(13, 1521, 0, [13094, 4849, 13146, 4975, 4988, 13087], 13806, 30)
        self.assertEqual(document.vault, before)
        document.upsert_weapon(13, 1521, 0, [13094, 4849, 13146, 4975, 4988], 13806, 30)
        vault, _ = decode_vault(marshal.loads(decode(document.export_bytes())))
        self.assertEqual(vault[13]['Com']['Inscription']['Inscription'], [13094, 4849, 13146, 4975, 4988])

    def test_skill_inscription_remains_available_on_supported_weapons(self):
        for weapon in (1701, 1703, 1711):
            with self.subTest(weapon=weapon):
                document = self.doc()
                document.upsert_weapon(13, weapon, 0, [13087], 0, None)
                vault, _ = decode_vault(marshal.loads(decode(document.export_bytes())))
                self.assertEqual(vault[13]['Com']['Inscription']['Inscription'], [13087])

    def test_old_invalid_slot_blocks_export_until_user_corrects_it(self):
        document = self.doc()
        document.upsert_weapon(13, 1521, 0, [13094, 4849, 13146, 4975, 4988], 13806, 30)
        document.vault[13]['Com']['Inscription']['Inscription'].append(13087)
        # Create an old-version fixture directly, without using the new validator.
        data = deepcopy(document.original_data)
        encode_vault(data, document.vault, document.vault_context)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'old-editor.dat'
            original = encode(marshal.dumps(data, 4))
            source.write_bytes(original)
            loaded = SaveDocument.load(source, self.catalog)
            loaded.set_soul(36000)
            with self.assertRaisesRegex(ValueError, '13087'):
                loaded.save_as(source)
            self.assertEqual(source.read_bytes(), original)
            self.assertIn(13087, loaded.vault[13]['Com']['Inscription']['Inscription'])
            self.assertEqual(list(source.parent.iterdir()), [source])
            loaded.upsert_weapon(13, 1521, 0, [13094, 4849, 13146, 4975, 4988], 13806, 30)
            loaded.save_as(source)
            self.assertEqual(SaveDocument.load(source, self.catalog).list_weapons()[-1]['inscriptions'],
                             [13094, 4849, 13146, 4975, 4988])

    def test_unknown_fields_and_ids_survive(self):
        document = self.doc()
        data = deepcopy(document.original_data)
        vault = deepcopy(document.vault)
        vault[1]['FutureField'] = {'opaque': b'untouched', 'version': (7, 8)}
        vault[1]['Com']['Inscription']['Inscription'][0] = 99999001
        vault[1]['Com']['Enhance']['EH'] = {99999002: {'FutureStat': (123, 0)}}
        encode_vault(data, vault, document.vault_context)
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'unknown.dat'
            file.write_bytes(encode(marshal.dumps(data, 4)))
            loaded = SaveDocument.load(file, self.catalog)
            item = loaded.list_weapons()[0]
            loaded.upsert_weapon(1, item['weapon_id'], 0, item['inscriptions'], item['prefix_id'], item['prefix_value'])
            loaded.set_soul(36000)
            after, _ = decode_vault(marshal.loads(decode(loaded.export_bytes())))
            self.assertEqual(after, vault)

    def test_export_overwrites_existing_target_without_extra_folders(self):
        document = self.doc()
        document.set_soul(36000)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'user_1.dat'
            target.write_bytes(self.source_bytes)
            result = document.save_as(target)
            self.assertEqual(Path(result['path']), target)
            self.assertEqual(SaveDocument.load(target, self.catalog).get_soul(), 36000)
            document.set_soul(37000)
            document.save_as(target)
            self.assertEqual(SaveDocument.load(target, self.catalog).get_soul(), 37000)
            self.assertEqual(list(target.parent.iterdir()), [target])
        self.assertEqual(self.fixture.read_bytes(), self.source_bytes)

    def test_export_can_overwrite_opened_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'user_1.dat'
            source.write_bytes(self.source_bytes)
            document = SaveDocument.load(source, self.catalog)
            document.set_soul(36000)
            document.save_as(source)
            self.assertEqual(SaveDocument.load(source, self.catalog).get_soul(), 36000)
            document.set_soul(37000)
            document.save_as(source)
            self.assertEqual(SaveDocument.load(source, self.catalog).get_soul(), 37000)
            self.assertEqual(list(source.parent.iterdir()), [source])
        self.assertEqual(self.fixture.read_bytes(), self.source_bytes)

    def test_failed_overwrite_preserves_target_and_cleans_temporary_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'user_1.dat'
            source.write_bytes(self.source_bytes)
            document = SaveDocument.load(source, self.catalog)
            document.set_soul(36000)
            with patch('save_document.os.replace', side_effect=PermissionError('test')):
                with self.assertRaises(PermissionError):
                    document.save_as(source)
            self.assertEqual(source.read_bytes(), self.source_bytes)
            self.assertEqual(list(source.parent.iterdir()), [source])

    def test_save_dialog_defaults_to_program_directory_and_allows_source(self):
        from editor_ui import EditorApp
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'user_1.dat'
            source.write_bytes(self.source_bytes)
            document = SaveDocument.load(source, self.catalog)
            document.set_soul(36000)
            view = SimpleNamespace(document=document, _source_path=source, _changed=True,
                                   _apply_soul=Mock(return_value=True), _apply_weapon=Mock(return_value=True),
                                   _show_error=Mock(), _change_text=Mock(), _status=Mock())
            with patch('editor_ui.application_directory', return_value=Path(directory)), \
                 patch('editor_ui.filedialog.asksaveasfilename', return_value=str(source)) as dialog, \
                 patch('editor_ui.messagebox.showinfo'):
                self.assertTrue(EditorApp.export_document(view))
                self.assertEqual(dialog.call_args.kwargs['initialdir'], directory)
                view._show_error.assert_not_called()
            self.assertEqual(SaveDocument.load(source, self.catalog).get_soul(), 36000)
            self.assertEqual(list(source.parent.iterdir()), [source])

    def test_changing_prefix_value_preserves_unknown_properties(self):
        document = self.doc()
        properties = document.vault[1]['Com']['Enhance']['EH'][13804]
        properties['FutureEffect'] = (17, 18)
        properties['AttSpeed'] = (3000, 77)
        item = document.list_weapons()[0]
        document.upsert_weapon(1, item['weapon_id'], 0, item['inscriptions'], 13804, 25)
        vault, _ = decode_vault(marshal.loads(decode(document.export_bytes())))
        changed = vault[1]['Com']['Enhance']['EH'][13804]
        self.assertEqual(changed['AttSpeed'], (2500, 77))
        self.assertEqual(changed['FutureEffect'], (17, 18))

    def test_corrupt_container_is_rejected(self):
        corrupted = bytearray(self.source_bytes)
        corrupted[100] ^= 1
        with self.assertRaises(ValueError):
            decode(corrupted)

    def test_desktop_archive_with_different_birth_account(self):
        data = marshal.loads(decode(self.source_bytes))
        account = data['基础']['BirAccount']
        data['基础']['BirAccount'] = 12345678
        del data['基础']['ArchiveBirthInfo']
        raw = encode(marshal.dumps(data, 4))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'user_3.dat'
            source.write_bytes(raw)
            for user in (999999, account):
                (root / 'userdata' / str(user) / '1217060' / 'remote').mkdir(parents=True)
            with patch('steam_accounts._steam_roots', return_value=[root]):
                doc = SaveDocument.load(source, self.catalog)
                self.assertEqual(doc.export_bytes(), raw)
                doc.duplicate_weapon(1)
                target = root / 'edited.dat'
                doc.save_as(target)
                saved = SaveDocument.load(target, self.catalog)
                self.assertEqual(saved.vault, doc.vault)
                self.assertEqual(saved.data['基础']['BirAccount'], 12345678)
                self.assertEqual(source.read_bytes(), raw)

    def test_path_fallback_and_integrity(self):
        data = marshal.loads(decode(self.source_bytes))
        account = data['基础'].pop('BirAccount')
        del data['基础']['ArchiveBirthInfo']
        with self.assertRaises(ValueError):
            decode_vault(data, [111111])
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'userdata' / str(account) / '1217060' / 'remote' / 'user_3.dat'
            source.parent.mkdir(parents=True)
            source.write_bytes(encode(marshal.dumps(data, 4)))
            with patch('steam_accounts._steam_roots', side_effect=AssertionError):
                doc = SaveDocument.load(source, self.catalog)
                self.assertEqual(len(doc.vault), 12)
        blob = bytearray(data['基础']['WeaponStore'])
        blob[0] ^= 1
        data['基础']['WeaponStore'] = bytes(blob)
        with self.assertRaises(ValueError):
            decode_vault(data, [account])

    def test_local_lookup_only_after_embedded_keys_fail(self):
        with patch('steam_accounts._steam_roots', side_effect=AssertionError):
            self.assertEqual(self.doc().export_bytes(), self.source_bytes)

    def test_catalogue_chinese_is_not_corrupted(self):
        self.assertNotIn('\ufffd', json.dumps(self.catalog, ensure_ascii=False))

    def test_current_catalogue_has_complete_editable_data(self):
        self.assertEqual(self.catalog['metadata'].get('missing_description_ids'), [])
        for prefix in self.catalog['prefixes']:
            self.assertTrue(prefix.get('mapping_verified'), prefix['id'])
            self.assertTrue(prefix.get('stat_key'), prefix['id'])
        for inscription in self.catalog['inscriptions']:
            self.assertTrue(inscription.get('description', '').strip(), inscription['id'])
            self.assertNotIn('尚未提取', inscription['description'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
