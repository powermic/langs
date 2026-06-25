#!/usr/bin/env python3
"""Generate i18n/*.json language-name dictionaries from trusted online sources.

Sources (in priority order):
  1. Unicode CLDR locale display names (cldr-localenames-full)
  2. CLDR locale aliases (e.g. sh -> sr-Latn, tl -> fil)
  3. umpirsky/language-list (Wikipedia-based, MIT)
  4. Wikidata labels for non-standard / deprecated ISO codes (bh, dr)
  5. CLDR English as last-resort fallback for untranslated locales

App codes that differ from ISO 639-1 (e.g. ua -> uk) are normalized via language_codes.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from language_codes import to_iso

ALL_LANGS_FILE = "all-langs.json"
OUTPUT_DIR = "i18n"
USER_AGENT = "lang-i18n-generator/1.0"

CLDR_LANG_URL = (
    "https://raw.githubusercontent.com/unicode-org/cldr-json/main/"
    "cldr-json/cldr-localenames-full/main/{locale}/languages.json"
)
CLDR_ALIASES_URL = (
    "https://raw.githubusercontent.com/unicode-org/cldr-json/main/"
    "cldr-json/cldr-core/supplemental/aliases.json"
)
UMPIRSKY_URL = (
    "https://raw.githubusercontent.com/umpirsky/language-list/master/"
    "data/{locale}/language.json"
)

# Non-standard app/TM-Town code -> CLDR language key
CODE_ALIASES: dict[str, str] = {
    "dr": "fa-AF",  # Dari (TM-Town uses "dr"; CLDR uses fa-AF)
}

# ISO 639-1 codes absent from CLDR -> Wikidata entity QID
WIKIDATA_ENTITIES: dict[str, str] = {
    "bh": "Q135305",  # Bihari languages
}

# Locale files missing in CLDR -> alternate locale with translations
LOCALE_ALIASES: dict[str, str] = {
    "sh": "sr-Latn",
    "tl": "fil",
    "dr": "fa-AF",  # Dari
}

# Per-locale display-name fixes applied after lookup (app code -> callable)
LOCALE_NAME_RULES: dict[str, list] = {
    # Kazakh: CLDR uses "Қазақ тілі"; native UI expects bare adjective ("Қазақ", "Орыс", …)
    "kz": [lambda name: name.removesuffix(" тілі")],
}


def fetch_json(url: str) -> dict | None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.load(response)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
        return None


def load_cldr_aliases() -> dict[str, str]:
    data = fetch_json(CLDR_ALIASES_URL)
    if not data:
        return {}
    aliases: dict[str, str] = {}
    alias_root = data.get("supplemental", {}).get("metadata", {}).get("alias", {})
    for code, info in alias_root.get("languageAlias", {}).items():
        if not isinstance(info, dict):
            continue
        replacement = info.get("_replacement")
        if replacement:
            aliases[code] = replacement
    return aliases


def load_cldr_languages(locale: str) -> dict[str, str] | None:
    data = fetch_json(CLDR_LANG_URL.format(locale=locale))
    if not data:
        return None
    main = data.get("main", {})
    if locale in main:
        return main[locale]["localeDisplayNames"]["languages"]
    # sr-Latn and similar use the replacement as the main key sometimes
    for key, value in main.items():
        languages = value.get("localeDisplayNames", {}).get("languages")
        if languages:
            return languages
    return None


def load_umpirsky_languages(locale: str) -> dict[str, str] | None:
    data = fetch_json(UMPIRSKY_URL.format(locale=locale))
    if not data or not isinstance(data, dict):
        return None
    return data


def wikidata_label(qid: str, locale: str) -> str | None:
    url = f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
    data = fetch_json(url)
    if not data:
        return None
    entity = data.get("entities", {}).get(qid, {})
    labels = entity.get("labels", {})
    if locale in labels:
        return labels[locale]["value"]
    base = locale.split("-")[0]
    if base in labels:
        return labels[base]["value"]
    # fa-AF often falls back to fa
    if locale == "fa-AF" and "fa" in labels:
        return labels["fa"]["value"]
    if "en" in labels:
        return labels["en"]["value"]
    return None


def resolve_locale_sources(
    locale: str,
    cldr_aliases: dict[str, str],
    cache: dict[str, dict[str, str] | None],
) -> tuple[dict[str, str], str]:
    """Return (language map, source description) for a display locale."""
    candidates: list[str] = []
    seen: set[str] = set()

    def add(code: str) -> None:
        if code not in seen:
            seen.add(code)
            candidates.append(code)

    add(locale)
    if locale in LOCALE_ALIASES:
        add(LOCALE_ALIASES[locale])
    if locale in cldr_aliases:
        add(cldr_aliases[locale])

    for candidate in candidates:
        if candidate not in cache:
            cache[candidate] = load_cldr_languages(candidate)
        if cache[candidate]:
            return cache[candidate], f"CLDR/{candidate}"

    ump = load_umpirsky_languages(locale)
    if ump:
        return ump, f"umpirsky/{locale}"

    for candidate in candidates[1:]:
        ump = load_umpirsky_languages(candidate)
        if ump:
            return ump, f"umpirsky/{candidate}"

    if "en" not in cache:
        cache["en"] = load_cldr_languages("en")
    en = cache["en"] or {}
    return en, "CLDR/en (fallback)"


def capitalize_name(name: str) -> str:
    """Uppercase the first character (Unicode-aware)."""
    if not name:
        return name
    return name[0].upper() + name[1:]


def postprocess_name(locale: str, name: str) -> str:
    """Apply locale-specific display-name fixes."""
    for rule in LOCALE_NAME_RULES.get(locale, []):
        name = rule(name)
    return name


def lookup_name(
    languages: dict[str, str],
    code: str,
    cldr_aliases: dict[str, str],
    display_locale: str,
    wikidata_cache: dict[tuple[str, str], str | None],
) -> str | None:
    if code in languages:
        return languages[code]

    if code in WIKIDATA_ENTITIES:
        key = (WIKIDATA_ENTITIES[code], display_locale)
        if key not in wikidata_cache:
            wikidata_cache[key] = wikidata_label(WIKIDATA_ENTITIES[code], display_locale)
        if wikidata_cache[key]:
            return wikidata_cache[key]

    if code in CODE_ALIASES:
        alias = CODE_ALIASES[code]
        if alias in languages:
            return languages[alias]

    if code in cldr_aliases:
        alias = cldr_aliases[code]
        if alias in languages:
            return languages[alias]

    # Strip region/script suffixes: zh-Hans -> zh
    base = re.split(r"[-_]", code)[0]
    if base != code and base in languages:
        return languages[base]

    return None


def generate(all_langs_path: str = ALL_LANGS_FILE, output_dir: str = OUTPUT_DIR) -> int:
    codes: list[str] = json.loads(Path(all_langs_path).read_text(encoding="utf-8"))["langues"]
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("Loading CLDR aliases...")
    cldr_aliases = load_cldr_aliases()

    locale_cache: dict[str, dict[str, str] | None] = {}
    wikidata_cache: dict[tuple[str, str], str | None] = {}

    if "en" not in locale_cache:
        locale_cache["en"] = load_cldr_languages("en")
    english = locale_cache["en"] or {}

    sources_used: dict[str, str] = {}
    fallback_locales: list[str] = []

    for locale in codes:
        locale_iso = to_iso(locale)
        languages, source = resolve_locale_sources(locale_iso, cldr_aliases, locale_cache)
        sources_used[locale] = source
        if source == "CLDR/en (fallback)":
            fallback_locales.append(locale)

        result: dict[str, str] = {}
        for code in codes:
            code_iso = to_iso(code)
            name = lookup_name(languages, code_iso, cldr_aliases, locale_iso, wikidata_cache)
            if not name:
                name = lookup_name(english, code_iso, cldr_aliases, "en", wikidata_cache)
            if not name:
                name = code
            result[code] = postprocess_name(locale, capitalize_name(name))

        out_file = out / f"{locale}.json"
        with out_file.open("w", encoding="utf-8") as file:
            json.dump(result, file, ensure_ascii=False, indent=2, sort_keys=True)
            file.write("\n")

    meta = {
        "sources": {
            "primary": "Unicode CLDR (https://cldr.unicode.org)",
            "secondary": "umpirsky/language-list (https://github.com/umpirsky/language-list)",
            "supplemental": "Wikidata (https://www.wikidata.org) for bh, dr",
        },
        "locale_sources": sources_used,
        "english_fallback_locales": fallback_locales,
    }
    (out / "_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Generated {len(codes)} files in {output_dir}/")
    print(f"Locales with English fallback: {len(fallback_locales)}")
    if fallback_locales:
        print("  ", ", ".join(fallback_locales))
    return 0


def main() -> int:
    all_langs = ALL_LANGS_FILE
    output = OUTPUT_DIR
    if len(sys.argv) > 1:
        all_langs = sys.argv[1]
    if len(sys.argv) > 2:
        output = sys.argv[2]
    return generate(all_langs, output)


if __name__ == "__main__":
    raise SystemExit(main())
