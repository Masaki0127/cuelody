"""Offline UI messages. Shared by the installer, CLI, queue and isolated ACE Python."""
import argparse
from functools import lru_cache
import json
import locale
import os
from pathlib import Path
import re
import sys

LANGUAGES = ("en", "ja", "zh-CN", "zh-TW")


def resolve(preferences):
    for tag in preferences:
        base, *parts = tag.lower().replace("_", "-").split("-")
        if base in ("en", "ja"):
            return base
        if base == "zh":
            traditional = "hans" not in parts and {"hant", "tw", "hk", "mo"}.intersection(parts)
            return "zh-TW" if traditional else "zh-CN"
    return "en"


@lru_cache(maxsize=1)
def system_language():
    # Match the user's preferred display languages, independent of date/number formats.
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        size, count = ctypes.c_ulong(), ctypes.c_ulong()
        get = kernel.GetUserPreferredUILanguages
        args = (8, ctypes.byref(count))  # MUI_LANGUAGE_NAME
        if get(*args, None, ctypes.byref(size)) and size.value:
            buffer = ctypes.create_unicode_buffer(size.value)
            if get(*args, buffer, ctypes.byref(size)):
                return resolve(buffer[:].split("\0"))
        return resolve([locale.windows_locale.get(kernel.GetUserDefaultUILanguage(), "en")])
    return resolve([locale.getlocale()[0] or "en"])


def language():
    tag = os.environ.get("CUELODY_LANG", "")
    return system_language() if not tag or tag.lower() == "auto" else resolve([tag])


@lru_cache(maxsize=3)
def catalog(lang):
    if lang not in LANGUAGES or lang == "ja":
        return {}
    try:
        return json.loads(Path(__file__).with_name("locales").joinpath(lang + ".json").read_text("utf8"))
    except (FileNotFoundError, ValueError):
        return {}


def tr(key, *values):
    """Only interpolate numbered slots. Leave schema braces and argument text untouched."""
    lang = language()
    text = key if lang == "ja" else catalog(lang).get(key) or catalog("en").get(key, key)
    return re.sub(r"\{(\d+)\}", lambda m: str(values[int(m[1])]), text) if values else text


class Parser(argparse.ArgumentParser):
    """Use the same language for argparse's built-in help and application messages."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs, add_help=False)
        self._positionals.title = tr("位置引数")
        self._optionals.title = tr("オプション")
        self.add_argument("-h", "--help", action="help", help=tr("このヘルプを表示して終了"))

    def format_usage(self):
        return super().format_usage().replace("usage:", tr("使い方") + ":", 1)

    def format_help(self):
        return super().format_help().replace("usage:", tr("使い方") + ":", 1)

    def error(self, message):
        if message.startswith("argument "):
            message = tr("引数") + message[len("argument"):]
        if message.startswith("one of the arguments ") and message.endswith(" is required") and language() != "en":
            message = tr("いずれかの引数が必要です") + " " + message[len("one of the arguments "):-len(" is required")]
        for original, key in (("the following arguments are required", "必須の引数がありません"),
                              ("invalid int value", "整数で指定してください"),
                              ("invalid float value", "数値で指定してください"),
                              ("not allowed with argument", "同時に指定できません"),
                              ("expected at least one argument", "少なくとも1件指定してください"),
                              ("unrecognized arguments", "認識できない引数"),
                              ("invalid choice", "選択肢にありません"),
                              ("choose from", "次から選択"),
                              ("expected one argument", "引数が1つ必要です")):
            message = message.replace(original, tr(key), 1)
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: {tr('エラー')}: {message}\n")
