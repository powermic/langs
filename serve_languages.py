#!/usr/bin/env python3
"""Serve localized language names from i18n/*.json as a JSON API."""

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SUPPORTED_LANGS_FILE = "supported-langs.json"
I18N_DIR = "i18n"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_LANG = "en"
LANG_CODE_RE = re.compile(r"^[a-z]{2}$")


def load_supported_codes(path: Path) -> list[str]:
    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict) or "langues" not in data:
        raise ValueError(f'Expected object with "langues" key in {path}')
    codes = data["langues"]
    if not isinstance(codes, list):
        raise ValueError(f'"langues" must be a list in {path}')
    return codes


def load_i18n_file(i18n_dir: Path, lang: str) -> dict[str, str]:
    if not LANG_CODE_RE.fullmatch(lang):
        raise ValueError(f'Invalid language code: "{lang}"')

    path = (i18n_dir / f"{lang}.json").resolve()
    if not path.is_file() or i18n_dir.resolve() not in path.parents:
        raise FileNotFoundError(f'No i18n file for language "{lang}"')

    with path.open(encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError(f"Expected object in {path}")
    return data


def filter_translations(translations: dict[str, str], supported_codes: list[str]) -> dict[str, str]:
    return {code: translations[code] for code in supported_codes if code in translations}


def parse_bi_param(path: str) -> bool:
    query = parse_qs(urlparse(path).query)
    values = query.get("bi")
    if not values:
        return False
    return values[0].strip().lower() in ("1", "true", "yes")


def get_native_language_name(i18n_dir: Path, code: str) -> str | None:
    try:
        translations = load_i18n_file(i18n_dir, code)
    except (FileNotFoundError, ValueError):
        return None
    return translations.get(code)


def apply_bilingual_labels(
    translations: dict[str, str],
    i18n_dir: Path,
    supported_codes: list[str],
) -> dict[str, str]:
    result: dict[str, str] = {}
    for code in supported_codes:
        if code not in translations:
            continue
        label = translations[code]
        native = get_native_language_name(i18n_dir, code)
        if native:
            label = f"{label} - {native}"
        result[code] = label
    return result


def intersect_supported_codes(supported_codes: list[str], app_lang_codes: list[str]) -> list[str]:
    supported_set = set(supported_codes)
    seen: set[str] = set()
    result: list[str] = []
    for code in app_lang_codes:
        if code in supported_set and code not in seen:
            seen.add(code)
            result.append(code)
    return result


def parse_lang_param(path: str) -> str:
    query = parse_qs(urlparse(path).query)
    values = query.get("lang")
    if not values:
        return DEFAULT_LANG
    return values[0]


def parse_app_lang_param(path: str) -> list[str] | None:
    query = parse_qs(urlparse(path).query)
    values = query.get("app-lang")
    if not values:
        return None
    return [part.strip() for part in values[0].split(",") if part.strip()]


def wants_plain_text_root(path: str) -> bool:
    parsed = urlparse(path)
    return parsed.path == "/" and not parsed.query


def make_handler(supported_path: Path, i18n_dir: Path):
    class LanguagesHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, payload: dict | list | str) -> None:
            if isinstance(payload, str):
                body = payload.encode("utf-8")
            else:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_text(self, status: int, text: str) -> None:
            body = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path not in ("/", "/languages"):
                self.send_error(404, "Not Found")
                return

            lang = parse_lang_param(self.path)
            bilingual = parse_bi_param(self.path)

            try:
                supported_codes = load_supported_codes(supported_path)
                app_lang_codes = parse_app_lang_param(self.path)
                if app_lang_codes is not None:
                    supported_codes = intersect_supported_codes(supported_codes, app_lang_codes)
                translations = load_i18n_file(i18n_dir, lang)
                payload = filter_translations(translations, supported_codes)
                if bilingual:
                    payload = apply_bilingual_labels(translations, i18n_dir, supported_codes)
            except FileNotFoundError as exc:
                self._send_json(404, {"error": str(exc)})
                return
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                self._send_json(500, {"error": str(exc)})
                return

            if wants_plain_text_root(self.path):
                names = [payload[code] for code in supported_codes if code in payload]
                self._send_text(200, ", ".join(names))
                return

            self._send_json(200, payload)

        def log_message(self, format: str, *args) -> None:
            sys.stderr.write("%s - %s\n" % (self.address_string(), format % args))

    return LanguagesHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve localized language names as JSON API")
    parser.add_argument(
        "--file",
        default=SUPPORTED_LANGS_FILE,
        help=f"Path to supported languages JSON (default: {SUPPORTED_LANGS_FILE})",
    )
    parser.add_argument(
        "--i18n-dir",
        default=I18N_DIR,
        help=f"Directory with per-locale i18n JSON files (default: {I18N_DIR})",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"Bind host (default: {DEFAULT_HOST})")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Bind port (default: {DEFAULT_PORT})")
    args = parser.parse_args()

    supported_path = Path(args.file)
    i18n_dir = Path(args.i18n_dir)
    if not supported_path.is_file():
        print(f"Missing supported languages file: {supported_path}", file=sys.stderr)
        return 1
    if not i18n_dir.is_dir():
        print(f"Missing i18n directory: {i18n_dir}", file=sys.stderr)
        return 1

    try:
        load_supported_codes(supported_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Invalid supported languages file: {exc}", file=sys.stderr)
        return 1

    server = ThreadingHTTPServer((args.host, args.port), make_handler(supported_path, i18n_dir))
    print(
        f"Serving i18n from {i18n_dir} at "
        f"http://{args.host}:{args.port}/languages?lang=<code>&app-lang=<code,code,...>&bi=1 "
        f"(lang defaults to {DEFAULT_LANG}, bi appends native language names)"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
