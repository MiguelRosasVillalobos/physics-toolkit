"""Install the launcher in the current user's Linux application menu."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    executable = Path(sys.executable).absolute()
    project = Path(__file__).resolve().parents[1]
    template = (project / "desktop" / "physics-toolkit.desktop").read_text(encoding="utf-8")
    quoted = str(executable)
    for character in ("\\", '"', "$", "`"):
        quoted = quoted.replace(character, "\\" + character)
    contents = template.replace("Exec=physics-toolkit", f'Exec="{quoted}" -m phystools.gui.launcher')
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    applications = data_home / "applications"
    applications.mkdir(parents=True, exist_ok=True)
    target = applications / "physics-toolkit.desktop"
    target.write_text(contents, encoding="utf-8")
    if updater := shutil.which("update-desktop-database"):
        subprocess.run([updater, str(applications)], check=True)
    print(target)


if __name__ == "__main__":
    main()
