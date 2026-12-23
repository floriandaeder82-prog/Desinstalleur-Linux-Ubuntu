"""Local translations independent of the language packs installed on the desktop."""
import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path

LANGUAGES = {
    "en": ("English", "en_US"),
    "zh": ("简体中文", "zh_CN"),
    "hi": ("हिन्दी", "hi_IN"),
    "es": ("Español", "es_ES"),
    "ar": ("العربية", "ar"),
    "fr": ("Français", "fr_FR"),
    "bn": ("বাংলা", "bn_BD"),
    "pt": ("Português (Brasil)", "pt_BR"),
    "ru": ("Русский", "ru_RU"),
    "id": ("Bahasa Indonesia", "id_ID"),
}
LOCALES = Path(__file__).resolve().with_name("locales")
SYSTEM = "system"


def system_language(env=None):
    env = os.environ if env is None else env
    locale = env.get("LC_ALL") or env.get("LC_MESSAGES") or env.get("LANG") or "C"
    for value in [*env.get("LANGUAGE", "").split(":"), locale]:
        code = value.strip().lower().split(".")[0].split("@")[0].replace("-", "_").split("_")[0]
        code = {"in": "id", "cmn": "zh", "c": "en", "posix": "en"}.get(code, code)
        if code in LANGUAGES:
            return code
    return "en"


def settings_file():
    root = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    if not root.is_absolute():
        root = Path.home() / ".config"
    return root / "soft-uninstaller" / "language"


def preference():
    try:
        with settings_file().open(encoding="utf-8") as f:
            choice = f.read(32).strip()
        if choice in LANGUAGES or choice == SYSTEM:
            return choice
    except (OSError, UnicodeError):
        pass
    return None


def save(choice):
    if choice not in LANGUAGES and choice != SYSTEM:
        raise ValueError(choice)
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        try:
            f.write(choice + "\n")
            f.flush()
            os.replace(f.name, path)
        except OSError:
            Path(f.name).unlink(missing_ok=True)
            raise


def resolve(choice):
    return choice if choice in LANGUAGES else system_language()


current = resolve(preference())


def activate(choice):
    global current
    current = resolve(choice)


@lru_cache(maxsize=10)
def messages(code):
    if code not in LANGUAGES:
        raise ValueError(code)
    return json.loads((LOCALES / (code + ".json")).read_text(encoding="utf-8"))


def tr(key, **values):
    value = messages(current)[key]
    return value.format(**values) if values else value


def launcher_locale():
    return LANGUAGES[current][1]


def format_date(value):
    if not value:
        return "—"
    parts = value.split("-")
    if len(parts) != 3 or current == "en":
        return value
    if current == "zh":
        return "/".join(parts)
    return ("." if current == "ru" else "/").join(reversed(parts))


def format_size(value):
    if not value:
        return "—"
    units = {"fr": "o ko Mo Go To", "ru": "Б КБ МБ ГБ ТБ",
             "ar": "بايت ك.ب م.ب غ.ب ت.ب"}.get(current, "B kB MB GB TB").split()
    separator = "," if current in ("fr", "ru", "pt", "es", "id") else "٫" if current == "ar" else "."
    for n, unit in enumerate(units):
        if value < 1000 or n == len(units) - 1:
            number = f"{value:.1f}".removesuffix(".0").replace(".", separator)
            return f"{number} {unit}"
        value /= 1000


def format_count(count, packages=False):
    """Plural forms for whole numbers in the supported languages."""
    key = "packages_count" if packages else "apps_count"
    if current == "ar":
        form = ("zero" if count == 0 else "one" if count == 1 else "two" if count == 2
                else "few" if 3 <= count % 100 <= 10 else "many" if 11 <= count % 100 <= 99 else "other")
    elif current == "ru":
        form = ("one" if count % 10 == 1 and count % 100 != 11 else "few"
                if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14) else "many")
    elif count == 1 or (count == 0 and current in ("fr", "pt")):
        form = "one"
    else:
        form = "other"
    forms = messages(current)[key]
    return forms.get(form, forms["other"]).format(n=count)
