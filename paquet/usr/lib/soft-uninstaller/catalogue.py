"""Inventaire local de Soft Uninstaller. Ne lance jamais les applications."""
import gzip
import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from unicodedata import normalize, combining

from gi.repository import GLib
from i18n import tr, launcher_locale

SOURCES = {"apt": "APT / DEB", "snap": "Snap", "flatpak": "Flatpak",
           "appimage": "AppImage", "pipx": "Pipx"}
PROTECTED = set("""
apt dpkg sudo pkexec polkitd policykit-1 systemd systemd-sysv libc6 python3
python3-minimal ubuntu-desktop ubuntu-desktop-minimal ubuntu-minimal ubuntu-standard
gnome-shell gdm3 network-manager snapd grub-common grub2-common init initramfs-tools
linux-generic base-files base-passwd coreutils util-linux bash login passwd mount
libsystemd0 libpam0g zorin-os-desktop zorin-os-core ubuntu-session gnome-session
gnome-session-bin gnome-session-common gnome-settings-daemon gnome-control-center
nautilus gnome-terminal xorg xwayland mutter dbus dbus-user-session python3-gi
gir1.2-gtk-3.0 libgtk-3-0 libgtk-3-0t64 ubuntu-settings network-manager-gnome
xfce4-session xfce4-panel xfce4-settings xfdesktop4 xfwm4 libxfce4ui-utils thunar
ubuntu-release-upgrader-core gnome-software software-properties-gtk update-manager
""".split())
PREFIXES = ("linux-image-", "linux-modules-", "linux-headers-", "linux-generic-",
            "grub-", "systemd-", "xserver-xorg-core", "zorin-os-desktop-")
SNAP_BASES = {"bare", "snapd", "gtk-common-themes", "snapd-desktop-integration"}
DPKG = "/usr/bin/dpkg-query"
FLATPAK = "/usr/bin/flatpak"
SNAP = "/usr/bin/snap"
PKG_ID = re.compile(r"[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?")
SNAP_ID = re.compile(r"[a-z0-9][a-z0-9-]*(?:_[a-z0-9]+)?")
FLAT_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+){2,}")
PIP_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]*")


@dataclass(frozen=True)
class App:
    kind: str
    key: str
    name: str
    version: str = ""
    size: int = 0
    publisher: str = ""
    date: str = ""
    icon: str = ""
    scope: str = ""
    ref: str = ""
    aliases: tuple = ()
    desktop: str = ""
    stamp: tuple = ()

    @property
    def source(self):
        return SOURCES[self.kind]

    @property
    def identity(self):
        return self.kind, self.key, self.scope, self.ref

    @property
    def detail(self):
        if self.kind == "flatpak":
            scope = tr("scope_user" if self.scope == "user" else "scope_system")
            return f"{self.ref} · {scope}"
        return self.key

    def matches(self, query):
        return not query or query in folded(" ".join(
            (self.key, self.name, self.version, self.publisher, self.source,
             self.detail, *self.aliases)))


def folded(text):
    return "".join(c for c in normalize("NFKD", text.casefold()) if not combining(c))


def command(args, timeout=40):
    # L'inventaire et les simulations ont une limite de temps, pas les transactions.
    return subprocess.run(args, encoding="utf-8", errors="replace", capture_output=True,
                          stdin=subprocess.DEVNULL, timeout=timeout, check=False,
                          env=dict(os.environ, LC_ALL="C.UTF-8", LANGUAGE="C"))


def read(args):
    result = command(args)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or tr("inventory_error"))
    return result.stdout


def protected(name):
    base = name.partition(":")[0]
    return base in PROTECTED or base.startswith(PREFIXES)


def snap_protected(name):
    return (name in SNAP_BASES or re.fullmatch(r"core[0-9]*", name)
            or name.startswith(("gnome-", "gtk-", "kde-frameworks-", "kf5-", "kf6-")))


def launcher(path):
    """Lecture de métadonnées uniquement, sans exécuter Exec ni TryExec."""
    file = GLib.KeyFile()
    section = "Desktop Entry"
    try:
        if path.stat().st_size > 2_000_000:
            return None
        file.load_from_file(str(path), GLib.KeyFileFlags.KEEP_TRANSLATIONS)
        data = {}
        for key in ("Name", "Icon", "Type", "NoDisplay", "Hidden", "Exec", "X-SnapInstanceName"):
            try:
                data[key] = (file.get_locale_string(section, key, launcher_locale()) if key == "Name"
                             else file.get_string(section, key))
            except GLib.Error:
                data[key] = ""
        if (data["Type"] != "Application" or not data["Name"]
                or data["Hidden"].lower() == "true" or data["NoDisplay"].lower() == "true"):
            return None
        data["stem"] = path.stem
        return data
    except (OSError, GLib.Error, UnicodeError):
        return None


def developers():
    result = {}
    for base in ("/usr/share/metainfo", "/usr/share/appdata"):
        for path in Path(base).glob("*.xml"):
            try:
                if path.stat().st_size > 4_000_000:
                    continue
                doc = ET.parse(path).getroot()
                developer = (doc.findtext("developer/name") or doc.findtext("developer_name")
                             or doc.findtext("project_group"))
                if developer:
                    for tag in doc.findall("launchable") + doc.findall("id"):
                        if tag.text:
                            result[tag.text.removesuffix(".desktop")] = developer.strip()
            except (OSError, ET.ParseError, ValueError, LookupError):
                continue
    return result


def launchers_by_package():
    files = {}
    for directory in ("/usr/share/applications", "/usr/local/share/applications"):
        for path in sorted(Path(directory).glob("*.desktop")):
            data = launcher(path)
            if data:
                files[str(path)] = data
    owners = {}
    paths = list(files)
    for i in range(0, len(paths), 200):
        # dpkg-query renvoie 1 si un lanceur local n'a pas de propriétaire.
        res = command([DPKG, "-S", "--", *paths[i:i + 200]])
        if res.returncode not in (0, 1):
            raise RuntimeError(res.stderr.strip())
        for line in res.stdout.splitlines():
            pkgs, _, path = line.partition(": ")
            if path in files:
                for pkg in pkgs.split(", "):
                    owners.setdefault(pkg, []).append(files[path])
    return owners


def installation_dates():
    """Date d'installation consignée par dpkg, jamais la date du fichier .list."""
    result = {}
    for suffix in [".%d.gz" % n for n in range(12, 1, -1)] + [".1", ""]:
        path = "/var/log/dpkg.log" + suffix
        try:
            opener = gzip.open if suffix.endswith(".gz") else open
            with opener(path, "rt", encoding="utf-8", errors="replace") as log:
                for line in log:
                    if " install " in line:
                        parts = line.split()
                        if len(parts) >= 5 and parts[2] == "install" and parts[4] == "<none>":
                            result[parts[3]] = parts[0]
        except (OSError, EOFError):
            continue
    return result


def package_list():
    fmt = ("${binary:Package}\t${Architecture}\t${Version}\t${db:Status-Status}\t"
           "${Installed-Size}\t${Maintainer}\t${Essential}\t${Protected}\t${Priority}\n")
    data = read([DPKG, "-W", "-f=" + fmt])
    packages, blocked = [], set()
    for line in data.splitlines():
        fields = line.split("\t")
        if len(fields) != 9:
            continue
        key, arch, ver, state, size, manager, essential, critical, priority = fields
        if protected(key) or "yes" in (essential, critical) or priority == "required":
            blocked.add(key.partition(":")[0])
        elif state == "installed" and PKG_ID.fullmatch(key):
            packages.append((key, arch, ver, int(size or "0") * 1024,
                             manager.partition("<")[0].strip()))
    return packages, blocked


def apt_apps():
    packages, blocked = package_list()
    owners = launchers_by_package()
    publishers, dates = developers(), installation_dates()
    result = []
    for key, arch, ver, size, manager in packages:
        base = key.partition(":")[0]
        if base in blocked:
            continue
        links = owners.get(key) or owners.get(base + ":" + arch) or []
        # Un paquet peut installer plusieurs lanceurs. Le paquet reste la cible unique.
        def score(d):
            stem = d["stem"].lower()
            return (stem != base, not stem.endswith("." + base), not d["Icon"],
                    "settings" in stem, len(stem), stem)
        main = min(links, key=score) if links else {}
        stem = main.get("stem", "")
        result.append(App("apt", key, main.get("Name", key), ver, size,
                          publishers.get(stem, manager), dates.get(base + ":" + arch, ""),
                          main.get("Icon", ""), aliases=tuple(x["Name"] for x in links),
                          desktop=stem))
    return result


def decimal_size(text):
    m = re.search(r"([0-9]+(?:[.,][0-9]+)?)\s*([kmgt]?)(i?)B", text, re.I)
    if not m:
        return 0
    return int(float(m[1].replace(",", ".")) * (1024 if m[3] else 1000)
               ** (" kmgt".index(m[2].lower() or " ")))


def flatpaks():
    if not Path(FLATPAK).is_file():
        return []
    apps = []
    for scope in ("user", "system"):
        base = (Path(GLib.get_user_data_dir()) / "flatpak" if scope == "user"
                else Path("/var/lib/flatpak"))
        data = read([FLATPAK, "list", "--app", "--" + scope,
                     "--columns=ref,name,version,size,origin"])
        for line in data.splitlines():
            parts = line.split("\t")
            if len(parts) != 5:
                continue
            ref, name, version, size, origin = (x.strip() for x in parts)
            ref = ref.removeprefix("app/")
            key = ref.partition("/")[0]
            if not FLAT_ID.fullmatch(key) or ref.count("/") != 2:
                continue
            link = launcher(base / "exports/share/applications" / (key + ".desktop")) or {}
            apps.append(App("flatpak", key, link.get("Name", name or key), version,
                            decimal_size(size), icon=link.get("Icon") or key, scope=scope,
                            ref=ref, aliases=(origin, name)))
    return apps


def snaps():
    if not Path(SNAP).is_file():
        return []
    links = {}
    for path in sorted(Path("/var/lib/snapd/desktop/applications").glob("*.desktop")):
        data = launcher(path)
        if data:
            name = data["X-SnapInstanceName"] or path.stem.partition("_")[0]
            if name not in links or path.stem == name + "_" + name:
                links[name] = data
    result = []
    for line in read([SNAP, "list"]).splitlines()[1:]:
        cols = line.split()
        if len(cols) < 5:
            continue
        key, version, rev, channel, publisher = cols[:5]
        if (not SNAP_ID.fullmatch(key) or snap_protected(key) or
                {"base", "snapd"} & set(cols[-1].split(","))):
            continue
        link = links.get(key, {})
        try:
            size = (Path("/var/lib/snapd/snaps") / (key + "_" + rev + ".snap")).stat().st_size
        except OSError:
            size = 0
        result.append(App("snap", key, link.get("Name", key), version, size,
                          publisher.rstrip("✓✪-"), icon=link.get("Icon", ""), ref=rev,
                          aliases=(channel,)))
    return result


def image_directories():
    home = Path.home()
    paths = [home / s for s in ("Applications", "Téléchargements", "Downloads", ".local/bin")]
    folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
    if folder:
        paths.append(Path(folder))
    dirs = set()
    for p in paths:
        try:
            if p != home and p.is_relative_to(home) and p.resolve() == p:
                dirs.add(p)
        except (OSError, RuntimeError):
            continue
    return dirs


def stamp(path):
    stat = path.lstat()
    return stat.st_dev, stat.st_ino, stat.st_ctime_ns


def image_links():
    root = Path(GLib.get_user_data_dir()) / "applications"
    for path in root.glob("*.desktop"):
        data = launcher(path)
        if data and data["Exec"]:
            try:
                ok, argv = GLib.shell_parse_argv(data["Exec"])
            except GLib.Error:
                continue
            if ok and argv and argv[0].lower().endswith(".appimage"):
                yield argv[0], path, data


def appimages():
    links = {name: data for name, _, data in image_links()}
    result = []
    for directory in image_directories():
        for path in directory.glob("*"):
            try:
                if path.suffix.lower() != ".appimage" or path.is_symlink() or not path.is_file():
                    continue
                key = str(path)
                key.encode("utf-8")
                link = links.get(key, {})
                result.append(App("appimage", key, link.get("Name", path.stem),
                                  size=path.stat().st_size, icon=link.get("Icon", ""),
                                  stamp=stamp(path)))
            except (OSError, UnicodeError):
                continue
    return result


def pipx_apps():
    if not shutil.which("pipx"):
        return []
    data = json.loads(read(["pipx", "list", "--json"]))
    result = []
    for key, val in data.get("venvs", {}).items():
        if PIP_ID.fullmatch(key):
            meta = val.get("metadata", {}).get("main_package", {})
            result.append(App("pipx", key, key, meta.get("package_version") or "",
                              icon="text-x-python"))
    return result


def inventory():
    apps, errors = [], []
    for kind, collect in (("apt", apt_apps), ("snap", snaps), ("flatpak", flatpaks),
                          ("appimage", appimages), ("pipx", pipx_apps)):
        try:
            apps.extend(collect())
        except Exception as exc:
            errors.append(SOURCES[kind] + " — " + str(exc)[:800])
    return apps, errors
