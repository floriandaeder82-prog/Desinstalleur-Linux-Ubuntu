"""Offline tests for all ten catalogs, launcher names and language selection."""
import ast
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from string import Formatter
from unittest.mock import patch

LIB = Path(__file__).resolve().parents[1] / "paquet/usr/lib/soft-uninstaller"
sys.path.insert(0, str(LIB))
import i18n
import catalogue
import operations


class Languages(unittest.TestCase):
    def setUp(self):
        self.original = i18n.current
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.env = patch.dict(os.environ, HOME=directory.name, XDG_CONFIG_HOME=str(self.home / "config"))
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(i18n.activate, self.original)

    def test_supported_locales(self):
        expected = {"en", "zh", "hi", "es", "ar", "fr", "bn", "pt", "ru", "id"}
        self.assertEqual(set(i18n.LANGUAGES), expected)
        for code, (_, locale) in i18n.LANGUAGES.items():
            self.assertEqual(i18n.system_language({"LANG": locale + ".UTF-8"}), code)
        self.assertEqual(i18n.system_language({"LANG": "zh-Hans-CN"}), "zh")
        self.assertEqual(i18n.system_language({"LANG": "pt_PT.utf8"}), "pt")
        self.assertEqual(i18n.system_language({"LANG": "in_ID"}), "id")
        self.assertEqual(i18n.system_language({"LANG": "cmn_CN"}), "zh")
        self.assertEqual(i18n.system_language({"LANG": "de_DE.UTF-8"}), "en")
        self.assertEqual(i18n.system_language({}), "en")

    def test_priority(self):
        env = {"LANGUAGE": "nl:bn_BD:ru", "LC_ALL": "ar_EG", "LC_MESSAGES": "hi_IN", "LANG": "pt_BR"}
        self.assertEqual(i18n.system_language(env), "bn")
        del env["LANGUAGE"]
        self.assertEqual(i18n.system_language(env), "ar")
        del env["LC_ALL"]
        self.assertEqual(i18n.system_language(env), "hi")

    def test_preferences(self):
        self.assertIsNone(i18n.preference())
        i18n.save("zh")
        with patch.dict(os.environ, LANGUAGE="es"):
            self.assertEqual(i18n.resolve(i18n.preference()), "zh")
            i18n.save(i18n.SYSTEM)
            self.assertEqual(i18n.resolve(i18n.preference()), "es")
        with patch.dict(os.environ, LANGUAGE="id"):
            self.assertEqual(i18n.resolve(i18n.preference()), "id")
        self.assertEqual(i18n.settings_file().stat().st_mode & 0o777, 0o600)
        i18n.settings_file().write_bytes(b"\xff")
        self.assertIsNone(i18n.preference())
        with self.assertRaises(ValueError):
            i18n.save("../../bad")

    def test_catalogs(self):
        en = i18n.messages("en")
        for lang in i18n.LANGUAGES:
            i18n.activate(lang)
            data = i18n.messages(lang)
            self.assertEqual(en.keys(), data.keys())
            for key, value in en.items():
                if isinstance(value, str):
                    self.assertTrue(data[key].strip(), (lang, key))
                    fields = lambda s: [x[1] for x in Formatter().parse(s) if x[1] is not None]
                    self.assertEqual(fields(value), fields(data[key]), (lang, key))
            self.assertIn("ABC", i18n.tr("removed", name="ABC"))
            for kind in catalogue.SOURCES:
                self.assertNotEqual(operations.description(kind, True), operations.description(kind, False))
            for n in (0, 1, 2, 3, 8, 11, 14, 20, 21, 22, 100, 200):
                for advanced in (False, True):
                    self.assertTrue(i18n.format_count(n, advanced))

    def test_key_coverage(self):
        keys = set(i18n.messages("en"))
        for path in LIB.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == "tr" and isinstance(node.args[0], ast.Constant)):
                    self.assertIn(node.args[0].value, keys, path.name)

    def test_formats(self):
        i18n.activate("ru")
        self.assertEqual(i18n.format_count(11), "11 приложений")
        self.assertEqual(i18n.format_count(21), "21 приложение")
        self.assertEqual(i18n.format_count(32, True), "32 пакета")
        i18n.activate("ar")
        self.assertEqual(i18n.format_count(2), "تطبيقان")
        i18n.activate("fr")
        self.assertEqual(i18n.format_size(1500000), "1,5 Mo")
        i18n.activate("zh")
        self.assertEqual(i18n.format_date("2026-01-31"), "2026/01/31")

    def test_localized_desktop_name(self):
        path = self.home / "test.desktop"
        path.write_text("[Desktop Entry]\nType=Application\nName=Demo\nName[fr]=Démo\n"
                        "Name[pt_BR]=Exemplo\nName[zh_CN]=示例\nExec=demo\n", encoding="utf-8")
        for code, expected in (("en", "Demo"), ("zh", "示例"), ("pt", "Exemplo"),
                               ("fr", "Démo"), ("ru", "Demo")):
            i18n.activate(code)
            self.assertEqual(catalogue.launcher(path)["Name"], expected)


if __name__ == "__main__":
    unittest.main()
