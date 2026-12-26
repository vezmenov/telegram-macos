import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    home, config, data, app = root / "home", root / "config", root / "data", root / "Telegram Linux"
    for path in home, config, data, app:
        path.mkdir()
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(config), XDG_DATA_HOME=str(data))
    tree = Path("packages/TelegramHost")
    (root / "logo.png").touch()
    package.add_menu_entry(tree, {"entry":"telegram.desktop", "icon":str(root / "logo.png")}, app)
    (app / "Telegram").write_text("#!/bin/sh\nexit 0\n")
    (app / "Telegram").chmod(0o755)
    package.list_files(app)
    subprocess.run([app / 'add-to-menu'],env=env,check=True)
    ours, other = 'org.telegram.LinkHandler.tg.desktop','org.telegram.LinkHandler-tg.desktop'
    for name, exe in ((ours, app / 'Telegram'),(other,'/usr/bin/true')):
        (data / 'applications' / name).write_text(f'[Desktop Entry]\nName={name}\nType=Application\nTryExec={exe}\nExec="{exe}" %u\nMimeType=x-scheme-handler/tg;\n')
    tg='x-scheme-handler/tg='
    links=config / 'mimeapps.list'
    links.write_text(f'[Default Applications]\n{tg}{other};{ours};\n[Added Associations]\n{tg}{ours};{ours};{other};\n[Removed Associations]\n{tg}telegram.desktop;\n')
    print('Before',links.read_text(),sep='\n',flush=True)
    subprocess.run([app / 'uninstall'],env=env,check=True)
    print('After',links.read_text(),sep='\n',flush=True)
    assert not app.exists() and (data / 'applications' / other).is_file()
    assert links.read_text() == f'[Default Applications]\n{tg}{other};\n[Added Associations]\n{tg}{other};\n[Removed Associations]\n{tg}telegram.desktop;\n'
