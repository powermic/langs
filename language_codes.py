"""App language codes vs ISO 639-1 codes used by external APIs."""

ISO_TO_APP: dict[str, str] = {
    "uk": "ua",
    "kk": "kz",
}

APP_TO_ISO: dict[str, str] = {app: iso for iso, app in ISO_TO_APP.items()}


def to_iso(code: str) -> str:
    """Map app code to ISO 639-1 for API/CLDR lookups."""
    return APP_TO_ISO.get(code, code)


def to_app(code: str) -> str:
    """Map ISO 639-1 code to app code for local storage."""
    return ISO_TO_APP.get(code, code)
