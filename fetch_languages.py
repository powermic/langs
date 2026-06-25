#!/usr/bin/env python3
"""Fetch ISO language list from TM-Town API and save as local JSON.

ISO 639-1 codes from the API (e.g. uk) are mapped to app codes (e.g. ua)
via language_codes before writing output files.
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from language_codes import to_app, to_iso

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


def fetch_language_codes(
    supported_codes: list[str],
) -> tuple[list[str], list[str]]:
    supported_set_iso = {to_iso(code) for code in supported_codes}
    request = urllib.request.Request(
        API_URL,
        headers={"User-Agent": "lang-fetch/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)

    if not isinstance(data, list):
        raise ValueError(f"Unexpected API response type: {type(data).__name__}")

    all_codes: list[str] = []
    supported_found: set[str] = set()

    for item in data:
        code_iso = item.get("iso_639_1_code")
        if not code_iso:
            continue
        code_app = to_app(code_iso)
        all_codes.append(code_app)
        if code_iso in supported_set_iso:
            supported_found.add(code_app)

    all_codes.sort()
    filtered_supported = [code for code in supported_codes if code in supported_found]
    return all_codes, filtered_supported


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
        all_codes, filtered_supported = fetch_language_codes(supported_codes)
        save_languages(all_codes, all_output)
        save_languages(filtered_supported, supported_output)
    except FileNotFoundError as exc:
        print(f"Missing supported languages file: {exc}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        print(f"Failed to fetch languages: {exc}", file=sys.stderr)
        return 1
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"Invalid API response: {exc}", file=sys.stderr)
        return 1

    print(f"Saved {len(all_codes)} language codes to {all_output}")
    print(f"Saved {len(filtered_supported)} supported language codes to {supported_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
