"""Optional cross-language check. Only synthetic data is passed to the C# program."""
import copy
import marshal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from catalog import load_catalog
from outer_codec import decode, encode
from save_document import SaveDocument
from synthetic_fixture import make_synthetic_save
from vault_codec import decode_vault, encode_vault


def read(path):
    return marshal.loads(decode(path.read_bytes()))


def verify(executable):
    with tempfile.TemporaryDirectory(prefix="gunfire-interop-") as temp:
        directory = Path(temp)
        source = directory / "synthetic.dat"
        original = marshal.loads(decode(make_synthetic_save()))
        original_vault, context = decode_vault(original)
        original_vault[1]["Com"]["Enhance"]["EH"][13804]["FutureEffect"] = (17, 18)
        original_vault[2]["FutureWeaponData"] = {"seal": b"test-only", "value": -(1 << 90)}
        encode_vault(original, original_vault, context)
        original["基础"]["BirAccount"] = 777  # Original Creator still decrypts the vault.
        shared = []
        shared.append(shared)
        original["Graph"] = [shared, shared]
        original["Opaque"] = {
            None: {1, 26, 10002}, ("tuple-key",): frozenset({-25, 80}),
            b"null\x00key": [-(1 << 137), 1 << 70, complex(1.25, -5.5), "𐐷测试", ...],
        }
        source.write_bytes(encode(marshal.dumps(original, 4)))
        subprocess.run([str(executable), "interop", str(source), str(directory)], check=True)
        cash, edited = read(directory / "cash.dat"), read(directory / "interop.dat")
        assert cash["基础"]["WeaponStore"] == original["基础"]["WeaponStore"]
        found, _ = decode_vault(edited)
        assert 5 not in found and found[16]["SID"] == 1002
        expected = copy.deepcopy(original_vault)
        del expected[5]
        expected[16] = {"SID": 1002, "Com": {"Inscription": {"Inscription": [4801], "SealedIns": []},
                                              "Enhance": {"EH": {}, "TEHI": {}}}}
        expected[1]["Com"]["Enhance"]["EH"][13804]["AttSpeed"] = (2001, 0)
        assert expected == found
        reopened = SaveDocument.load(directory / "interop.dat", load_catalog())
        assert reopened.get_soul() == 36000 and reopened.list_weapons()[-1]["slot"] == 16
        for item in (cash, edited):
            graph = item.pop("Graph")
            assert graph[0] is graph[1] and graph[0][0] is graph[0]
            assert item["活动"]["Cash"] == 36000
            item["活动"]["Cash"] = original["活动"]["Cash"]
            item["基础"]["WeaponStore"] = original["基础"]["WeaponStore"]
            assert item == {key: val for key, val in original.items() if key != "Graph"}
        print("PASS Python -> C# -> Python (cash, vault, preservation, references, Creator fallback)")


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "wpf/GunfireReborn.Tests/bin/Release/net48/GunfireReborn.Tests.exe"
    verify(target.resolve(strict=True))
