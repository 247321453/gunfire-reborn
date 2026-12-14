"""Find local Steam account numbers without reading any other save or login file."""
from pathlib import Path
import os


def _steam_roots():
    if os.name != 'nt':
        return
    import winreg
    for hive, field, flags in (
        (winreg.HKEY_CURRENT_USER, 'SteamPath', 0),
        (winreg.HKEY_LOCAL_MACHINE, 'InstallPath', winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_LOCAL_MACHINE, 'InstallPath', winreg.KEY_WOW64_64KEY),
    ):
        try:
            with winreg.OpenKey(hive, r'Software\Valve\Steam', 0, winreg.KEY_READ | flags) as key:
                root, _ = winreg.QueryValueEx(key, field)
            if isinstance(root, str) and Path(root).is_absolute():
                yield Path(root)
        except OSError:
            continue


def _account_number(name):
    if 1 <= len(name) <= 10 and name.isascii() and name.isdecimal():
        number = int(name)
        if 0 < number <= 0xffffffff:
            return number
    return None


def steam_accounts(path):
    """Lazy fallback, restricted to Gunfire Reborn (1217060)."""
    remote = Path(path).parent
    if (remote.name.lower() == 'remote' and remote.parent.name == '1217060'
            and remote.parent.parent.parent.name.lower() == 'userdata'):
        account = _account_number(remote.parent.parent.name)
        if account:
            yield account
    visited = set()
    for root in _steam_roots():
        if root in visited:
            continue
        visited.add(root)
        try:
            for directory in (root / 'userdata').iterdir():
                account = _account_number(directory.name)
                if account:
                    try:
                        if (directory / '1217060' / 'remote').is_dir():
                            yield account
                    except OSError:
                        continue
        except OSError:
            continue
