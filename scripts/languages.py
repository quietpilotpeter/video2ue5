"""Share language options across the offline viewers. User text stays untouched."""
import locale
import os
from pathlib import Path

LANGUAGES = ("auto", "en", "zh-CN")


def add_language(parser):
    parser.add_argument("--lang", choices=LANGUAGES, default="auto",
                        help="Initial language / 初始语言. Auto follows the browser for HTML.")


def is_chinese(lang):
    if lang == "auto":
        lang = locale.getlocale()[0] or os.environ.get("LANG", "")
    return lang.lower().startswith(("zh", "chinese"))


def localize_template(template, lang):
    """Inline the switch so local pages also work without a server or a shared JS file."""
    if lang not in LANGUAGES or template.count("/*LANGUAGE*/") != 1:
        raise ValueError("Invalid language or missing language switch")
    source = (Path(__file__).resolve().parents[1]/"assets/language.js").read_text(encoding="utf8")
    return template.replace("/*LANGUAGE*/", source.replace("/*INITIAL*/'auto'", repr(lang)))
