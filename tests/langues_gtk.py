"""GTK smoke tests. Private session data, no package manager and no removal."""
import os
from pathlib import Path
import sys
import subprocess
import tempfile

if os.geteuid() == 0:
    raise SystemExit("Use a regular desktop session.")

if __name__ == "__main__" and len(sys.argv) == 1:
    with tempfile.TemporaryDirectory() as home:
        for stage, language in (("first", "fr"), ("saved", "ru"), ("system", "bn")):
            env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home + "/.config",
                       XDG_CACHE_HOME=home + "/.cache", LANGUAGE=language,
                       GSETTINGS_BACKEND="memory")
            subprocess.run([sys.executable, "-B", __file__, stage], env=env, check=True, timeout=35)
    raise SystemExit(0)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "paquet/usr/lib/soft-uninstaller"))
import interface as ui
import i18n
from catalogue import App
from gi.repository import Gtk, GLib

stage = sys.argv[1]
ui.inventory = lambda: ([App("apt", "demo", "Demo", "1", desktop="demo")], [])
app = ui.SoftUninstaller()
app.set_application_id("org.local.TestSoftUninstaller")
steps = list(i18n.LANGUAGES) + ["ar"] if stage == "first" else []
previous = {"first": None, "saved": "ar", "system": "bn"}[stage]
success = False


def choose():
    assert app.chooser
    if stage == "first" and previous is None:
        assert app.chooser.setting == i18n.SYSTEM and i18n.current == "fr"
    code = steps.pop(0)
    app.chooser.choices[code].set_active(True)
    assert app.chooser.title_label.get_text() == i18n.messages(i18n.resolve(code))["choose"]
    app.chooser.accept.clicked()
    return False


def visit():
    global previous, success
    if app.busy or app.chooser or not app.win:
        return True
    if previous:
        assert i18n.current == previous, (previous, i18n.current)
    assert app.win.get_direction() == ui.direction(i18n.current)
    assert app.heading.get_text() == i18n.tr("heading")
    assert app.remove.get_label() == i18n.tr("remove") + "…"
    assert len(app.store) == 1
    if stage == "saved" and previous == "ar":
        steps.append(i18n.SYSTEM)
    if steps:
        previous = i18n.resolve(steps[0])
        GLib.timeout_add(40, choose)
        app.language_btn.clicked()
        return True
    assert i18n.preference() == ("ar" if stage == "first" else i18n.SYSTEM)
    print("OK", stage, i18n.current)
    success = True
    app.quit()
    return False


if stage == "first":
    GLib.timeout_add(100, choose)
GLib.timeout_add(120, visit)
GLib.timeout_add_seconds(25, lambda: app.quit())
app.run([sys.argv[0]])
assert success, stage
