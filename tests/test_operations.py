"""Tests sans autorisation, installation ou suppression de logiciels réels."""
from dataclasses import replace
from pathlib import Path
from subprocess import CompletedProcess
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "paquet/usr/lib/soft-uninstaller"))
import i18n
i18n.activate("fr")
import catalogue as cat
import operations as op
from catalogue import App


def result(output, rc=0):
    return CompletedProcess([], rc, output, "")


class InventoryTests(unittest.TestCase):
    def test_desktop(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "alpha.desktop"
            path.write_text("[Desktop Entry]\nType=Application\nIcon=alpha\nName=Alpha\n"
                            "Name[fr]=Éditeur Alpha\nExec=alpha %F\n")
            self.assertEqual(cat.launcher(path)["Name"], "Éditeur Alpha")
            self.assertEqual(cat.launcher(path)["Icon"], "alpha")
            self.assertTrue(App("apt", "alpha", "Éditeur Alpha").matches("editeur"))
            path.write_text(path.read_text() + "NoDisplay=true\n")
            self.assertIsNone(cat.launcher(path))

    @patch("catalogue.read")
    def test_apt_protected(self, read):
        read.return_value = ("safe\tamd64\t1\tinstalled\t1024\tA <a@a>\tno\tno\toptional\n"
                             "guard\tamd64\t2\tinstalled\t12\tB\tno\tyes\toptional\n"
                             "base\tamd64\t1\tinstalled\t12\tB\tyes\tno\trequired\n"
                             "old\tamd64\t1\tconfig-files\t12\tB\tno\tno\toptional\n")
        apps, blocked = cat.package_list()
        self.assertEqual(blocked, {"guard", "base"})
        self.assertEqual(apps, [("safe", "amd64", "1", 1048576, "A")])

    @patch("catalogue.read")
    @patch("pathlib.Path.is_file", return_value=True)
    def test_flatpak(self, _, read):
        read.side_effect = ["org.demo.Test/x86_64/stable\tDemo\t2.1\t62.4 MB\tflathub\n", ""]
        app, = cat.flatpaks()
        self.assertEqual(app.version, "2.1")
        self.assertEqual(app.size, 62400000)
        self.assertEqual(app.scope, "user")

    @patch("catalogue.read")
    @patch("pathlib.Path.is_file", return_value=True)
    def test_snap(self, _, read):
        read.return_value = ("Name Version Rev Tracking Publisher Notes\n"
                             "core24 1 3 latest canonical✓ base\n"
                             "example 2 123 latest demo✓ -\n")
        app, = cat.snaps()
        self.assertEqual((app.key, app.ref, app.publisher), ("example", "123", "demo"))

    @patch("catalogue.read", return_value='{"venvs":{"outil":{"metadata":'
           '{"main_package":{"package_version":"4.2"}}}}}')
    @patch("catalogue.shutil.which", return_value="/usr/bin/pipx")
    def test_pipx(self, *_):
        self.assertEqual(cat.pipx_apps()[0].version, "4.2")

    @patch("catalogue.apt_apps", side_effect=RuntimeError("échec"))
    @patch("catalogue.snaps", return_value=[App("snap", "demo", "Demo")])
    @patch("catalogue.flatpaks", return_value=[])
    @patch("catalogue.appimages", return_value=[])
    @patch("catalogue.pipx_apps", return_value=[])
    def test_sources_independent(self, *_):
        apps, errors = cat.inventory()
        self.assertEqual(len(errors), 1)
        self.assertEqual(apps[0].kind, "snap")


class AptTests(unittest.TestCase):
    app = App("apt", "testapp", "Éditeur", "1")

    def setUp(self):
        pkg = patch("operations.package_list", return_value=(
            [("testapp", "amd64", "1", 32000, "Test")], {"essential"}))
        pkg.start()
        self.addCleanup(pkg.stop)
        mock = patch("operations.command")
        self.command = mock.start()
        self.addCleanup(mock.stop)

    def test_simple_and_deep(self):
        for mode, simulation, action in ((False, "Remv", "remove"), (True, "Purg", "purge")):
            self.command.return_value = result(simulation + " testapp [1]\n")
            plan = op.prepare(self.app, mode)
            self.assertEqual(plan.removals, ("testapp",))
            self.assertEqual(plan.args[-3:], (action, "--", "testapp"))
            self.assertNotIn("autoremove", plan.args)
            self.assertIn("-s", self.command.call_args.args[0])
            self.assertEqual(plan.args[:2], op.AUTH)

    def test_bad_identifier(self):
        for name in ("apt", "linux-image-6.8", "libc6:amd64", "--force", "x; command"):
            with self.assertRaises(RuntimeError):
                op.prepare(replace(self.app, key=name), True)
        self.command.assert_not_called()

    def test_block(self):
        for output in ("", "Remv testapp\nRemv gnome-shell", "Remv testapp\nInst other",
                       "Remv testapp\nRemv essential:amd64", "Remv other", "Purg testapp",
                       "Remv testapp\n" + "Remv x\n" * 8):
            self.command.return_value = result(output)
            with self.subTest(output=output), self.assertRaises(RuntimeError):
                op.prepare(self.app, False)

    def test_failed_simulation(self):
        self.command.return_value = result("Erreur", 100)
        with self.assertRaises(RuntimeError):
            op.prepare(self.app, False)

    def test_plan_changed(self):
        self.command.side_effect = [result("Purg testapp"), result("Purg testapp\nPurg other")]
        plan = op.prepare(self.app, True)
        with self.assertRaisesRegex(RuntimeError, "changé"):
            op.execute(plan, ())
        self.assertEqual(self.command.call_count, 2)
        self.assertTrue(all("-s" in r.args[0] for r in self.command.call_args_list))

    @patch("operations.trash")
    @patch("operations.candidates", return_value=(op.Candidate(Path("/unused"), (1, 2, 3)),))
    @patch("operations.shutil.which", return_value="/usr/bin/pkexec")
    def test_cancel_auth_no_cleanup(self, _which, _candidates, trash):
        self.command.side_effect = [result("Purg testapp"), result("Purg testapp"), result("", 126)]
        plan = op.prepare(self.app, True)
        with self.assertRaisesRegex(RuntimeError, "Autorisation"):
            op.execute(plan, plan.optional)
        trash.assert_not_called()


class OtherTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.home = Path(directory.name)
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        for method, value in (("get_user_data_dir", ".local/share"), ("get_user_config_dir", ".config"),
                              ("get_user_cache_dir", ".cache")):
            m = patch.object(cat.GLib, method, return_value=str(self.home / value))
            m.start()
            self.addCleanup(m.stop)

    @patch("operations.snaps")
    def test_snap(self, snaps):
        app = App("snap", "music", "Music")
        snaps.return_value = [app]
        self.assertNotIn("--purge", op.prepare(app, False).args)
        self.assertIn("--purge", op.prepare(app, True).args)
        for key in ("core", "core24", "snapd", "--help"):
            with self.assertRaises(RuntimeError):
                op.prepare(replace(app, key=key), True)

    @patch("operations.flatpaks")
    def test_flatpak(self, apps):
        app = App("flatpak", "org.demo.Test", "Demo", scope="system",
                  ref="org.demo.Test/x86_64/stable")
        apps.return_value = [app]
        plan = op.prepare(app, True)
        self.assertIn("--system", plan.args)
        self.assertNotIn(op.AUTH[0], plan.args)
        self.assertIn("--delete-data", plan.args)
        self.assertEqual(plan.args[-1], "app/" + app.ref)
        apps.return_value.append(replace(app, scope="user"))
        self.assertNotIn("--delete-data", op.prepare(app, False).args)
        with self.assertRaisesRegex(RuntimeError, "partagé"):
            op.prepare(app, True)
        with self.assertRaises(RuntimeError):
            op.prepare(replace(app, ref="--bad"), False)

    @patch("operations.pipx_apps")
    def test_user_only(self, apps):
        app = App("pipx", "demo", "demo")
        apps.return_value = [app]
        for path in (".config/Demo", ".config/demo2", ".cache", "Documents"):
            (self.home / path).mkdir(parents=True)
        (self.home / ".cache/demo").symlink_to(self.home / "Documents")
        self.assertFalse(op.prepare(app, False).optional)
        plan = op.prepare(app, True)
        self.assertEqual(plan.args, ("pipx", "uninstall", "demo"))
        self.assertEqual([item.path for item in plan.optional], [self.home / ".config/Demo"])

    def image(self):
        path = self.home / "Applications/Mon test.AppImage"
        path.parent.mkdir()
        path.write_text("fichier test")
        Path(str(path) + ".home").mkdir()
        links = self.home / ".local/share/applications"
        links.mkdir(parents=True)
        (links / "demo.desktop").write_text(
            f'[Desktop Entry]\nType=Application\nName=Démo\nExec="{path}" %U\nIcon=demo\n')
        return path, cat.appimages()[0]

    @patch("operations.trash")
    def test_image_selected_only(self, trash):
        path, app = self.image()
        self.assertEqual(app.name, "Démo")
        self.assertEqual(op.prepare(app, False).optional, ())
        plan = op.prepare(app, True)
        self.assertEqual(len(plan.optional), 2)
        op.execute(plan, plan.optional[:1])
        self.assertEqual([c.args[0] for c in trash.call_args_list], [path, plan.optional[0].path])

    @patch("operations.trash")
    def test_image_replaced(self, trash):
        path, app = self.image()
        plan = op.prepare(app, True)
        path.rename(self.home / "old")
        path.symlink_to(self.home / "old")
        with self.assertRaises(RuntimeError):
            op.execute(plan, plan.optional)
        trash.assert_not_called()

    @patch("operations.trash")
    def test_no_arbitrary_target(self, trash):
        path, app = self.image()
        plan = op.prepare(app, False)
        with self.assertRaises(RuntimeError):
            op.execute(plan, (op.Candidate(self.home, cat.stamp(self.home)),))
        trash.assert_not_called()


if __name__ == "__main__":
    unittest.main()
