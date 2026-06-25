# Problem statement

Sometimes it's hard to keep up with the language packs added every couple of months (aka Supported Languages) and get the right names for each of them in all 186 languages.

# Solution

What if there were a simple API endpoint (GET) that you trigger programmatically and that returns:
- a list of supported languages
- localized results — e.g. the language list in German or Chinese
- filtering by app — one app may support 2 languages, another 5
- bilingual language names like `German — Deutsch`, so users can find the name faster regardless of the currently selected app language

## How to edit the supported language list

Open `supported-languages.md` and add or delete languages. Each one is a new line. The language code comes in brackets like `(de)` or `(en)` and this is what defines the language, not the full name — when `fetch_languages.py` is called to form `supported-langs.json`, it looks solely at `(de)`, `(en)`, not at `English`, `German`.

Therefore, after editing `supported-languages.md`, you have to run:

```bash
python3 fetch_languages.py
```

and in a single run it will fetch all **186** ISO language codes from a trusted source on the Internet (forming `all-langs.json`), read `supported-languages.md`, and create `supported-langs.json`.

Important note:
ISO prescribes Ukrainian to be `uk` instead of `ua` and Kazakh to be `kk` instead of `kz`, which may not match your conventions, so `language_codes.py` fixes that — Ukrainian is `ua` and Kazakh is `kz` downstream.

## Internationalization (i18n)

When you open the `i18n` folder, you'll see a file for each of the 186 languages that defines how languages are named in that language.

This list of files should be read-only, since `generate_i18n.py` builds them from trusted sources with a few additional rules. You can run:

```bash
python3 generate_i18n.py
```

occasionally / once.

## Serve / API endpoint

### Server start

```bash
python3 serve_languages.py    # http://127.0.0.1:8000
```

This relies on the existing `i18n` folder and `supported-langs.json`, so make sure you run:

```bash
python3 fetch_languages.py
python3 generate_i18n.py
```

before that.

NB: I think you run `generate_i18n.py` only once, not every time you edit `supported-languages.md`.

### Usage / Query params

#### Main use case (JSON response)

```bash
curl "http://127.0.0.1:8000/languages?lang=ua"
```

where `lang` (single value) is the selected user interface language. If omitted, the default is English (`lang=en`).

Since there's no additional filter (see below), it will return all supported languages.

#### Filter by app's used languages (JSON response)

```bash
curl "http://127.0.0.1:8000/languages?lang=de&app-lang=en,fr,ro"
```

where the optional `app-lang` (comma-separated list) narrows down the supported languages, since each app has only a few of them enabled.

NB: `lang` and `app-lang` are completely independent — you can filter with `app-lang` and return the names in any of the 186 languages, even rare ones, using the `lang` param.

#### Bilingual names (JSON response)

Sometimes you need to show language names for `lang` and, at the same time, how each language is named in its mother tongue. Therefore, the boolean param `bi` can be used.

```bash
curl "http://127.0.0.1:8000/languages?lang=de&app-lang=en,fr,ro&bi=1"
```

It is false by default, but when enabled it returns both, like below:

```json
{
  "en": "English - English",
  "fr": "French - Français",
  "ro": "Romanian - Română",
  "ua": "Ukrainian - Українська"
}
```

#### Simple for marketing (TXT response)

Sometimes you just need a simple list like:

```text
English, Spanish, French, German, Italian, Portuguese, Russian, Hebrew, Romanian, Ukrainian, Slovak, Czech, Slovenian, Dutch, Bulgarian, Estonian, Greek, Serbian, Azerbaijani, Latvian, Kazakh, Indonesian, Swedish
```

You can run it without any params to achieve that:

```bash
curl http://127.0.0.1:8000/
```
