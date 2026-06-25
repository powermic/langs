#!/usr/bin/env python3
"""Fetch ISO language list from TM-Town API and save as local JSON.

ISO 639-1 codes from the API (e.g. uk) are mapped to app codes (e.g. ua)
via language_codes before writing output files.

If all-langs.json already exists, it is reused and the API is not called;
only supported-langs.json is regenerated from supported-languages.md.
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from language_codes import to_app

API_URL = "https://tm-town.com/api/languages?query="
ALL_OUTPUT_FILE = "all-langs.json"
SUPPORTED_OUTPUT_FILE = "supported-langs.json"
SUPPORTED_LANGUAGES_FILE = "supported-languages.md"


def read_supported_language_codes(path: str = SUPPORTED_LANGUAGES_FILE) -> list[str]:
    codes = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        start = line.find("(")
        end = line.find(")", start + 1)
        if start != -1 and end != -1:
            codes.append(line[start + 1 : end].strip())
    return codes


def load_all_language_codes(path: str | Path) -> list[str]:
    with Path(path).open(encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict) or "langues" not in data:
        raise ValueError(f'Expected object with "langues" key in {path}')
    codes = data["langues"]
    if not isinstance(codes, list):
        raise ValueError(f'"langues" must be a list in {path}')
    return codes


def fetch_all_language_codes_from_api() -> list[str]:
    request = urllib.request.Request(
        API_URL,
        headers={"User-Agent": "lang-fetch/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)

    if not isinstance(data, list):
        raise ValueError(f"Unexpected API response type: {type(data).__name__}")

    all_codes: list[str] = []
    for item in data:
        code_iso = item.get("iso_639_1_code")
        if not code_iso:
            continue
        all_codes.append(to_app(code_iso))

    all_codes.sort()
    return all_codes


def load_or_fetch_all_language_codes(path: str | Path) -> tuple[list[str], bool]:
    """Return (all codes, fetched_from_api)."""
    path = Path(path)
    if path.is_file():
        return load_all_language_codes(path), False
    return fetch_all_language_codes_from_api(), True


def filter_supported_codes(supported_codes: list[str], all_codes: list[str]) -> list[str]:
    all_set = set(all_codes)
    return [code for code in supported_codes if code in all_set]


def save_languages(codes: list[str], path: str) -> None:
    with open(path, "w", encoding="utf-8") as file:
        json.dump({"langues": codes}, file, ensure_ascii=False, indent=2)
        file.write("\n")


def main() -> int:
    all_output = ALL_OUTPUT_FILE
    supported_output = SUPPORTED_OUTPUT_FILE
    if len(sys.argv) > 1:
        all_output = sys.argv[1]
    if len(sys.argv) > 2:
        supported_output = sys.argv[2]

    try:
        supported_codes = read_supported_language_codes()
        all_codes, fetched_all = load_or_fetch_all_language_codes(all_output)
        filtered_supported = filter_supported_codes(supported_codes, all_codes)
        if fetched_all:
            save_languages(all_codes, all_output)
        save_languages(filtered_supported, supported_output)
    except FileNotFoundError as exc:
        print(f"Missing supported languages file: {exc}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        print(f"Failed to fetch languages: {exc}", file=sys.stderr)
        return 1
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"Invalid language data: {exc}", file=sys.stderr)
        return 1

    if fetched_all:
        print(f"Saved {len(all_codes)} language codes to {all_output}")
    else:
        print(f"Using {len(all_codes)} language codes from {all_output}")
    print(f"Saved {len(filtered_supported)} supported language codes to {supported_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
