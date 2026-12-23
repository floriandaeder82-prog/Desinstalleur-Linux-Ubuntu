#!/usr/bin/python3
"""Reconstruit le .deb sans droits administrateur à partir du dossier paquet."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import shutil
import subprocess

BASE = Path(__file__).resolve().parent
SOURCE = BASE / "paquet"
control = (SOURCE / "DEBIAN/control").read_text(encoding="utf-8")
version = re.search("^Version: (.+)$", control, re.MULTILINE).group(1)
destination = BASE / f"Desinstalleur-Linux-Ubuntu_{version}_all.deb"
with TemporaryDirectory(dir=BASE) as tmp:
    stage = Path(tmp) / "paquet"
    shutil.copytree(SOURCE, stage, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".*", "*~"))
    stage.chmod(0o755)
    copyright_file = stage / "usr/share/doc/desinstalleur-linux-ubuntu/copyright"
    copyright_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BASE / "LICENSE", copyright_file)
    size = 0
    for file in stage.rglob("*"):
        if file.is_dir() or file.parent == stage / "usr/bin":
            file.chmod(0o755)
        else:
            file.chmod(0o644)
        if "DEBIAN" not in file.parts:
            size += 1 if file.is_dir() else (file.stat().st_size + 1023) // 1024
    (stage / "DEBIAN/control").write_text(
        control.replace("Architecture: all\n", f"Architecture: all\nInstalled-Size: {size}\n"),
        encoding="utf-8")
    subprocess.run(["dpkg-deb", "--build", "-Zxz", "--root-owner-group", stage, destination],
                   check=True)
destination.chmod(0o644)
