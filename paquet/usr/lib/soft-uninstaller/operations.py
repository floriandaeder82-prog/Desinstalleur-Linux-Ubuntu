"""Planification, vérification avant exécution et nettoyage facultatif du compte."""
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from gi.repository import Gio, GLib
from i18n import tr

from catalogue import (App, FLAT_ID, FLATPAK, PIP_ID, PKG_ID, SNAP_ID, SNAP, command,
                       flatpaks, image_directories, image_links, package_list, pipx_apps,
                       protected, snap_protected, snaps, stamp)

AUTH = ("/usr/bin/pkexec", "--disable-internal-agent")
APT = "/usr/bin/apt-get"


def description(kind, deep):
    return tr(kind + ("_deep" if deep else "_simple"))


@dataclass(frozen=True)
class Candidate:
    path: Path
    identity: tuple


@dataclass(frozen=True)
class Plan:
    app: App
    deep: bool
    args: tuple
    removals: tuple = ()
    optional: tuple = ()

    @property
    def explanation(self):
        return description(self.app.kind, self.deep)


def fail(message):
    raise RuntimeError(message)


def simulate(app, deep):
    if not PKG_ID.fullmatch(app.key) or protected(app.key):
        fail(tr("invalid"))
    installed, blocked = package_list()
    if not any(key == app.key and version == app.version for key, _, version, *_ in installed):
        fail(tr("changed"))
    action = "purge" if deep else "remove"
    options = ("-y", "-o", "APT::Get::AutomaticRemove=false", "-o",
               "APT::Get::Purge=" + ("true" if deep else "false"), action, "--", app.key)
    result = command([APT, "-s", *options], timeout=60)
    if result.returncode:
        fail(tr("simulation") + "\n" + (result.stderr or result.stdout).strip()[-2400:])
    if re.search(r"^(?:Inst|Conf)\s", result.stdout, re.M):
        fail(tr("unplanned"))
    changes = re.findall(r"^(Remv|Purg)\s+(\S+)", result.stdout, re.M)
    names = tuple(name for _, name in changes)
    if not names or not any(name.partition(":")[0] == app.key.partition(":")[0] for name in names):
        fail(tr("simulation"))
    if not deep and any(op == "Purg" for op, _ in changes):
        fail(tr("simulation"))
    if deep and not any(op == "Purg" and n.partition(":")[0] == app.key.partition(":")[0]
                        for op, n in changes):
        fail(tr("simulation"))
    if any(not PKG_ID.fullmatch(n) or protected(n) or n.partition(":")[0] in blocked for n in names):
        fail(tr("protected") + "\n" + ", ".join(names))
    if len(names) > 8:
        fail(tr("limit"))
    return (*AUTH, APT, *options), names


def safe_local_file(path):
    """L'objet doit être personnel, ordinaire et sans lien symbolique sur le trajet."""
    try:
        prop = path.lstat()
        return (path.is_absolute() and path != Path.home() and path.is_relative_to(Path.home())
                and path.resolve(strict=True) == path and not path.is_mount()
                and prop.st_uid == os.getuid()
                and (stat.S_ISREG(prop.st_mode) or stat.S_ISDIR(prop.st_mode)))
    except (OSError, RuntimeError):
        return False


def check_image(app):
    path = Path(app.key)
    if (path.suffix.lower() != ".appimage" or path.parent not in image_directories()
            or not path.is_file() or not safe_local_file(path) or stamp(path) != app.stamp):
        fail(tr("unsafe_image"))


def candidates(app):
    paths = []
    if app.kind == "appimage":
        paths.extend(Path(app.key + tail) for tail in (".config", ".home"))
        paths.extend(p for key, p, _ in image_links() if key == app.key)
    elif app.kind == "pipx" or (app.kind == "apt" and app.desktop):
        # Aucun préfixe, joker, nom traduit, dossier de documents ou nettoyage global.
        names = {app.key.partition(":")[0].casefold(), app.desktop.casefold()}
        shared = {"gnome", "gtk", "gtk-3.0", "gtk-4.0", "kde", "xfce4", "pip", "pipx",
                  "python", "fontconfig", "systemd", "dconf", "autostart", "applications",
                  "mesa", "snap", "flatpak", "mozilla", "gstreamer-1.0", "pulse", "dbus"}
        names = {s for s in names if len(s) >= 3 and s not in shared}
        for base in (GLib.get_user_config_dir(), GLib.get_user_cache_dir()):
            root = Path(base)
            if not root.is_relative_to(Path.home()) or root == Path.home():
                continue
            try:
                paths.extend(p for p in root.iterdir() if p.name.casefold() in names)
            except OSError:
                continue
    return tuple(Candidate(p, stamp(p)) for p in sorted(set(paths)) if safe_local_file(p))


def prepare(app, deep):
    key = app.key
    removals = ()
    if app.kind == "apt":
        args, removals = simulate(app, deep)
    elif app.kind == "snap" and SNAP_ID.fullmatch(key) and not snap_protected(key):
        if not any(other.identity == app.identity for other in snaps()):
            fail(tr("changed"))
        args = (*AUTH, SNAP, "remove") + (("--purge",) if deep else ()) + (key,)
    elif app.kind == "flatpak" and FLAT_ID.fullmatch(key) and app.scope in ("system", "user"):
        if not re.fullmatch(re.escape(key) + r"/[A-Za-z0-9_-]+/[A-Za-z0-9._-]+", app.ref):
            fail(tr("invalid"))
        same_id = [other for other in flatpaks() if other.key == key]
        if not any(other.identity == app.identity and other.version == app.version for other in same_id):
            fail(tr("changed"))
        if deep:
            if len(same_id) != 1:
                fail(tr("shared"))
            profile = Path.home() / ".var/app" / key
            if profile.resolve() != profile or (profile.exists() and not safe_local_file(profile)):
                fail(tr("shared"))
        # Flatpak appelle lui-même Polkit, même pour le système. Garder le bon HOME.
        args = (FLATPAK, "uninstall", "--" + app.scope, "-y", "--noninteractive")
        args += (("--delete-data",) if deep else ()) + ("app/" + app.ref,)
    elif app.kind == "pipx" and PIP_ID.fullmatch(key):
        if app not in pipx_apps():
            fail(tr("changed"))
        args = ("pipx", "uninstall", key)
    elif app.kind == "appimage":
        check_image(app)
        args = ()
    else:
        fail(tr("invalid"))
    return Plan(app, bool(deep), args, removals, candidates(app) if deep else ())


def trash(path):
    if not Gio.File.new_for_path(str(path)).trash(None):
        fail(tr("trash_error"))


def execute(plan, selected):
    # Recalcul après le dialogue. Ne jamais exécuter une liste modifiée.
    fresh = prepare(plan.app, plan.deep)
    if (fresh.args != plan.args or fresh.removals != plan.removals
            or not set(selected) <= set(plan.optional) & set(fresh.optional)):
        fail(tr("changed"))
    if not plan.args:
        trash(Path(plan.app.key))
    else:
        if not shutil.which(plan.args[0]):
            if plan.args[0] == AUTH[0]:
                fail(tr("missing") + " — pkexec")
            fail(tr("missing") + " — " + plan.args[0])
        result = command(plan.args, timeout=None)
        if result.returncode:
            if plan.args[0] == AUTH[0] and result.returncode in (126, 127):
                fail(tr("auth"))
            fail(tr("cant_remove") + "\n" + (result.stderr.strip() or result.stdout.strip())[-3000:])
    skipped = []
    for item in selected:
        try:
            if not safe_local_file(item.path) or stamp(item.path) != item.identity:
                skipped.append(str(item.path))
            else:
                trash(item.path)
        except (GLib.Error, RuntimeError, OSError):
            skipped.append(str(item.path))
    return skipped
