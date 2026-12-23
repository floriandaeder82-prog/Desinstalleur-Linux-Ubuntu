"""Essai graphique dans un HOME temporaire, seulement avec deux AppImage factices."""
import os
from pathlib import Path
import tempfile
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "paquet/usr/lib/soft-uninstaller"))

with tempfile.TemporaryDirectory() as directory:
    home = Path(directory)
    os.environ.update(HOME=directory, XDG_CONFIG_HOME=str(home / ".config"),
                      XDG_CACHE_HOME=str(home / ".cache"), XDG_DATA_HOME=str(home / ".local/share"),
                      GSETTINGS_BACKEND="memory")
    if os.geteuid() == 0:
        raise SystemExit("Cet essai requiert une session graphique sans privilèges.")
    import i18n
    i18n.save("fr")
    i18n.activate("fr")
    from catalogue import appimages
    import interface as ui
    from interface import Gtk, GLib
    folder = home / "Applications"
    folder.mkdir()
    for name in ("Alpha", "Bêta"):
        image = folder / (name + ".AppImage")
        image.write_text("données d’essai")
        Path(str(image) + ".config").mkdir()
    sample = folder / "Bêta.AppImage"
    portable = Path(str(sample) + ".config")
    (portable / "settings").write_text("réglage")
    ui.inventory = lambda: (appimages(), [])
    app = ui.SoftUninstaller()
    app.set_application_id("org.local.TestDesinstalleurLinuxUbuntu")
    app.register(None)
    app.activate()

    def wait(condition):
        start = time.monotonic()
        while time.monotonic() - start < 6:
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            if condition():
                return
            time.sleep(.02)
        raise AssertionError("Délai d’attente dépassé")

    def children(widget):
        yield widget
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                yield from children(child)

    def answer(confirm, choose):
        events = []
        def respond():
            box = next((w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog)
                        and w.get_visible()), None)
            if box is None:
                return GLib.SOURCE_CONTINUE
            events.append(box.get_title())
            if len(events) == 1:
                checks = [w for w in children(box) if isinstance(w, Gtk.CheckButton)]
                if choose and checks and not checks[0].get_active():
                    checks[0].set_active(True)
                    events.append("dossier validé")
                box.response(Gtk.ResponseType.OK if confirm else Gtk.ResponseType.CANCEL)
                return GLib.SOURCE_CONTINUE if confirm else GLib.SOURCE_REMOVE
            box.response(Gtk.ResponseType.CLOSE)
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(75, respond)
        app.remove.clicked()
        wait(lambda: events and not app.busy)
        expected = ["Confirmer la désinstallation"]
        if choose:
            expected.append("dossier validé")
        if confirm:
            expected.append("Désinstallation terminée")
        assert events == expected, events

    wait(lambda: not app.busy)
    assert len(app.store) == 2
    app.source.set_active_id("snap")
    assert not len(app.store) and not app.remove.get_sensitive()
    app.reset_filters()
    app.search.set_text("beta")
    wait(lambda: len(app.store) == 1)
    app.tree.get_selection().select_path(0)
    assert app.chosen.key == str(sample)
    app.grid_button.clicked()
    assert app.grid_mode and app.chosen.key == str(sample)
    assert app.simple.get_active()
    answer(False, False)
    assert sample.exists() and portable.exists()
    app.deep.set_active(True)
    answer(True, True)
    assert not sample.exists() and not portable.exists()
    trash = home / ".local/share/Trash/files"
    assert (trash / sample.name).is_file() and (trash / portable.name / "settings").is_file()
    app.reset_filters()
    wait(lambda: len(app.store) == 1)
    app.grid.select_path(Gtk.TreePath.new_from_indices([0]))
    assert app.chosen.key == str(folder / "Alpha.AppImage")
    assert app.simple.get_active()
    answer(True, False)
    assert (folder / "Alpha.AppImage.config").exists()
    assert (trash / "Alpha.AppImage").is_file()
    assert len(app.store) == 0
    print("OK — filtre, recherche, liste, grille, annulation, corbeille et deux modes.")
    app.quit()
