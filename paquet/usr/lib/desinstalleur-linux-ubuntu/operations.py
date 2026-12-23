"""Planification, vérification avant exécution et nettoyage facultatif du compte."""
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from gi.repository import Gio, GLib

from catalogue import (App, FLAT_ID, FLATPAK, PIP_ID, PKG_ID, SNAP_ID, SNAP, command,
                       flatpaks, image_directories, image_links, package_list, pipx_apps,
                       protected, snap_protected, snaps, stamp)

AUTH = ("/usr/bin/pkexec", "--disable-internal-agent")
APT = "/usr/bin/apt-get"
DESCRIPTIONS = {
    "apt": (
        "APT retire le logiciel et conserve les fichiers de configuration gérés par le paquet.",
        "APT purge le logiciel et les fichiers de configuration des paquets indiqués. "
        "Les autres dépendances inutilisées restent en place."),
    "snap": (
        "Snap retire toutes les révisions et leurs données actives pour tous les comptes. Une sauvegarde "
        "temporaire est normalement créée si les instantanés sont activés.",
        "Snap retire toutes les révisions et leurs données pour tous les comptes, "
        "sans créer de sauvegarde. Les anciennes sauvegardes sont conservées."),
    "flatpak": (
        "Flatpak désinstalle cette version et conserve le profil de votre compte.",
        "Flatpak désinstalle cette version et efface définitivement le profil de votre "
        "compte, y compris ses réglages, ses autorisations et les fichiers qu’il contient."),
    "appimage": (
        "Le fichier AppImage ira dans la corbeille. Les réglages et les raccourcis resteront en place.",
        "Le fichier AppImage ira dans la corbeille. Vous pouvez y joindre les dossiers "
        "portables et les raccourcis qui pointent directement vers ce fichier."),
    "pipx": (
        "Pipx retire l’environnement Python de cet outil et ses commandes. "
        "Les réglages et le cache personnels sont conservés.",
        "Pipx retire l’environnement Python et ses commandes. Vous pouvez aussi "
        "mettre à la corbeille le cache et les réglages repérés pour cet outil."),
}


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
        return DESCRIPTIONS[self.app.kind][int(self.deep)]


def fail(message):
    raise RuntimeError(message)


def simulate(app, deep):
    if not PKG_ID.fullmatch(app.key) or protected(app.key):
        fail("Ce paquet est protégé ou son identifiant est invalide.")
    installed, blocked = package_list()
    if not any(key == app.key and version == app.version for key, _, version, *_ in installed):
        fail("Ce paquet a changé ou n’est plus installé. Actualisez la liste.")
    action = "purge" if deep else "remove"
    options = ("-y", "-o", "APT::Get::AutomaticRemove=false", "-o",
               "APT::Get::Purge=" + ("true" if deep else "false"), action, "--", app.key)
    result = command([APT, "-s", *options], timeout=60)
    if result.returncode:
        fail((result.stderr or result.stdout).strip() or "Échec de la simulation APT.")
    if re.search(r"^(?:Inst|Conf)\s", result.stdout, re.M):
        fail("APT prévoit aussi des installations ou des reconfigurations. "
             "Aucune modification ne sera effectuée.")
    changes = re.findall(r"^(Remv|Purg)\s+(\S+)", result.stdout, re.M)
    names = tuple(name for _, name in changes)
    if not names or not any(name.partition(":")[0] == app.key.partition(":")[0] for name in names):
        fail("APT ne prévoit pas le retrait du paquet demandé.")
    if not deep and any(op == "Purg" for op, _ in changes):
        fail("La simulation prévoit une purge en mode simple.")
    if deep and not any(op == "Purg" and n.partition(":")[0] == app.key.partition(":")[0]
                        for op, n in changes):
        fail("La purge du paquet demandé n’a pas pu être vérifiée.")
    if any(not PKG_ID.fullmatch(n) or protected(n) or n.partition(":")[0] in blocked for n in names):
        fail("La désinstallation toucherait un composant système protégé.\n" + ", ".join(names))
    if len(names) > 8:
        fail("Plus de huit paquets seraient retirés. Par sécurité, l’opération est bloquée.")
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
        fail("Le fichier AppImage a changé ou son emplacement n’est pas sûr.")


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
            fail("Cette application Snap a changé. Actualisez la liste.")
        args = (*AUTH, SNAP, "remove") + (("--purge",) if deep else ()) + (key,)
    elif app.kind == "flatpak" and FLAT_ID.fullmatch(key) and app.scope in ("system", "user"):
        if not re.fullmatch(re.escape(key) + r"/[A-Za-z0-9_-]+/[A-Za-z0-9._-]+", app.ref):
            fail("Référence Flatpak invalide.")
        same_id = [other for other in flatpaks() if other.key == key]
        if not any(other.identity == app.identity and other.version == app.version for other in same_id):
            fail("Cette installation Flatpak a changé. Actualisez la liste.")
        if deep:
            if len(same_id) != 1:
                fail("Profil Flatpak partagé ou installation modifiée. Utilisez le mode simple.")
            profile = Path.home() / ".var/app" / key
            if profile.resolve() != profile or (profile.exists() and not safe_local_file(profile)):
                fail("Le profil Flatpak n’est pas un dossier personnel sûr. Utilisez le mode simple.")
        # Flatpak appelle lui-même Polkit, même pour le système. Garder le bon HOME.
        args = (FLATPAK, "uninstall", "--" + app.scope, "-y", "--noninteractive")
        args += (("--delete-data",) if deep else ()) + ("app/" + app.ref,)
    elif app.kind == "pipx" and PIP_ID.fullmatch(key):
        if app not in pipx_apps():
            fail("Cet outil Pipx a changé. Actualisez la liste.")
        args = ("pipx", "uninstall", key)
    elif app.kind == "appimage":
        check_image(app)
        args = ()
    else:
        fail("Ce logiciel est protégé ou son identifiant est invalide.")
    return Plan(app, bool(deep), args, removals, candidates(app) if deep else ())


def trash(path):
    if not Gio.File.new_for_path(str(path)).trash(None):
        fail("La corbeille est indisponible.")


def execute(plan, selected):
    # Recalcul après le dialogue. Ne jamais exécuter une liste modifiée.
    fresh = prepare(plan.app, plan.deep)
    if (fresh.args != plan.args or fresh.removals != plan.removals
            or not set(selected) <= set(plan.optional) & set(fresh.optional)):
        fail("Le contenu de la désinstallation a changé. Actualisez la liste et recommencez.")
    if not plan.args:
        trash(Path(plan.app.key))
    else:
        if not shutil.which(plan.args[0]):
            if plan.args[0] == AUTH[0]:
                fail("Le service d’autorisation graphique pkexec est indisponible.")
            fail("Outil indisponible — " + plan.args[0])
        result = command(plan.args, timeout=None)
        if result.returncode:
            if plan.args[0] == AUTH[0] and result.returncode in (126, 127):
                fail("Autorisation annulée ou refusée. Vérifiez que l’agent Polkit du bureau est actif.")
            fail((result.stderr.strip() or result.stdout.strip())[-3000:]
                 or "L’outil de désinstallation n’a pas pu terminer l’opération.")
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
