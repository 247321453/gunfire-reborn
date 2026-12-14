"""Generate test-only archives from invented data, without reading user saves.

These fixtures exercise the editor's supported format and are not intended for
installation into a real game. No Steam account, path, or runtime dump is used.
"""
import marshal

from outer_codec import encode
from vault_codec import decode_vault, encode_vault, new_weapon


def make_synthetic_save() -> bytes:
    """Return a complete EF2S archive with an encrypted twelve-weapon vault."""
    fictional_account = 42424242
    data = {
        "基础": {
            "Name": "Synthetic test player",
            "BirAccount": fictional_account,
            "ArchiveBirthInfo": {"Creator": fictional_account},
            "SyntheticMarker": {"opaque": b"test-only", "version": (1, 1)},
        },
        "活动": {"Cash": 22159, "Grade": 42, "OnlineTime": 7200, "QuitTime": 0},
        "SyntheticPreservationFields": [None, True, -123, 1.25, ("test", b"payload")],
    }
    vault = {}
    for slot in range(1, 13):
        weapon = new_weapon(1703)
        # This inscription is compatible with weapon 1703 in the 1.1 catalogue.
        weapon["Com"]["Inscription"]["Inscription"] = [13087]
        if slot == 1:
            weapon["Com"]["Enhance"]["EH"] = {13804: {"AttSpeed": (3000, 0)}}
        vault[slot] = weapon
    _, context = decode_vault(data)
    encode_vault(data, vault, context)
    return encode(marshal.dumps(data, 4))
