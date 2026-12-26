import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package

LINK = 'tg://resolve?domain=telegram&post=42'
assets = Path('packages/TelegramHost').resolve()


def check(kind):
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve()
        home, data, config = root / 'Home', root / 'User data', root / 'Config'
        for d in home, data, config:
            d.mkdir()
        env = dict(HOME=str(home), PATH=os.defpath, LANG="C.UTF-8", XDG_DATA_HOME=str(data), XDG_CONFIG_HOME=str(config), XDG_CACHE_HOME=str(root / "cache"))
        old = root / 'Telegram Linux'
        moved = root / 'Приложения 100% готово'
        old.mkdir()
        (root / 'logo.png').touch()
        package.add_menu_entry(assets, {"entry": "telegram.desktop", "icon": str(root / "logo.png")}, old)
        shutil.copy2('/bin/echo', old / 'Telegram.bin')
        package.collect_libraries(old, ['Telegram.bin'], {})
        package.list_files(old)
        entry = data / 'applications/telegram.desktop'

        def run(*args):
            return subprocess.run(args, cwd=home, env=env, capture_output=True, text=True, timeout=6)

        def launch():
            result = run('gio', 'launch', entry, LINK)
            return result.returncode == 0 and result.stdout.strip() == LINK

        assert run(old / 'add-to-menu').returncode == 0 and launch()
        initial = entry.read_bytes()
        if kind in ('second-copy', 'failed-reinstall'):
            shutil.copytree(old, moved)
        else:
            old.rename(moved)
        if kind in ('directory', 'regular-file'):
            old.mkdir()
            if kind == 'directory':
                (old / 'Telegram').mkdir()
            else:
                (old / 'Telegram').write_text('Old installation notes\n')
        if kind.endswith('missing-template') or kind == 'failed-reinstall':
            (moved / 'telegram.desktop').rename(root / 'saved-template')
        if kind == 'failed-reinstall':
            result = run(moved / 'add-to-menu')
            assert result.returncode != 0
        else:
            result = run(moved / 'Telegram', LINK)
            assert result.returncode == 0 and result.stdout.strip() == LINK
        print(kind, 'initial intact:', entry.read_bytes() == initial, 'points to new:', f'TryExec={moved}/Telegram' in entry.read_text(), 'entry bytes:', entry.stat().st_size, 'gio launches:', launch())
        if kind in ('second-copy', 'failed-reinstall', 'move-missing-template'):
            assert entry.read_bytes() == initial
        else:
            assert f'TryExec={moved}/Telegram' in entry.read_text()
        if kind == 'move-missing-template':
            (root / 'saved-template').rename(moved / 'telegram.desktop')
            assert run(moved / 'Telegram', LINK).returncode == 0
            print('after restoring template and starting again:', launch())
        assert launch()
        if kind in ('second-copy', 'failed-reinstall'):
            assert run(moved / 'uninstall').returncode == 0 and not moved.exists()
            print('after removing only second copy, original still launches:', launch())
        else:
            assert run(moved / 'uninstall').returncode == 0 and not moved.exists()
            print(kind, 'entry left behind:', entry.exists())
            assert not entry.exists()


for kind in ('move', 'second-copy', 'directory', 'regular-file', 'failed-reinstall', 'move-missing-template'):
    check(kind)
