# On-site translation with LibreTranslate

A self-hosted English and Spanish photo essay for [Codesphere template issue #15](https://github.com/codesphere-community/templates/issues/15). Open `/es/` directly for translated HTML or choose **Comparar con el original** to read both languages together. Each language link works without JavaScript.

![Afterlight language switch and mountain lake](onsite-translation.webp)

Read the [build story and tutorial](GUIDE.md) or [verification notes](TESTING.md).

## Start the two services

Use Python 3.12 with venv, pip and Bash on Linux or macOS. The preparation step requires outbound access for packages and the English and Spanish models. Use a persistent folder and allow several GB for installation and caches.

```sh
cd onsite-translation
PYTHON=python3.12 bash workspace.sh prepare
bash workspace.sh test
WEB_HOST=127.0.0.1 bash workspace.sh run
```

Visit [the source](http://127.0.0.1:3000/en/) and [the translation](http://127.0.0.1:3000/es/). Stop with Ctrl+C. The tests start and stop a private LibreTranslate instance. Stop a running copy first or select another `LT_PORT`.

## Deploy on Codesphere

Use the template folder as the application root. If starting with the community monorepo, copy the contents of `onsite-translation/` into the workspace app root, including `.gitignore`. The project's `ci.yml` expects `workspace.sh` alongside it.

1. Select a CPU workspace with Python 3.12. The `boost` plan in the gallery metadata is a starting estimate. Check memory use during installation and first inference.
2. Set `PUBLIC_ORIGIN` to the externally accessible HTTPS origin of this app, for example `https://photos.example.org`. Set `PYTHON` to the path or command for Python 3.12 if `python3` is a different version.
3. Run **Prepare**, **Test**, then **Run**. Publish port 3000 only. The translator listens on loopback at port 5197.
4. Request `/es/` twice. On a fresh install, the second response should have `X-Translated-Segments: 0`. Confirm that `/sitemap.xml` lists both URLs with your domain.

The pipeline keeps the virtual environment in `.venv/` and downloads and SQLite cache in `.runtime/` under the application root. Preserve both between stages. The first request can take longer while the CPU loads the model. Visit both pages before sharing the link.

| Variable | Default | Purpose |
| --- | --- | --- |
| `PUBLIC_ORIGIN` | empty | Absolute canonical URLs, language links in the head and sitemap. An unset origin keeps previews out of the index. |
| `PORT` | `3000` | Site port |
| `WEB_HOST` | `0.0.0.0` | Site bind address |
| `LT_PORT` | `5197` | Private translator port on 127.0.0.1 |
| `MODEL_REVISION` | `1` | Bump after replacing a model to refresh generated translations. |
| `PYTHON` | `python3` | Interpreter used during preparation |

## Adapt an existing page

Replace `article.html` with a trusted, UTF-8 HTML document, preserving the language switch. Mark only individual plain-text elements. Keep nested markup around those elements. Put publicly readable files in `static/`.

```html
<nav data-languages></nav>
<a data-compare></a>
<h1 data-i18n>Photographing the blue hour</h1>
<p><strong data-i18n>Lake study</strong> <span translate="no">35 mm</span></p>
<img src="/static/lake.svg" data-i18n="alt" alt="The mountain lake">
```

The switch goes in the empty navigation element. The optional compare link shows the English source below Spanish paragraphs. Attribute markers support `alt`, `content`, `aria-label` and `title`. Add a marked text leaf for each translatable part of a sentence containing links or formatting. Only mark text suitable for the model, cache and service logs.

Edit `reviews.json` to supply terminology hints under `terms` and exact, case-sensitive replacements under `corrections`. Each replacement is keyed by the whole English string after trimming outside whitespace. Changes take effect on the next request. Invalid JSON produces a retryable Spanish error page while English remains available.

## Operational boundaries

This example serves a single source document and two language routes. It accepts no arbitrary translation requests and fetches no visitor-supplied URLs. The local model may log source text. Treat its workspace and logs as private. Review generated text before publication. A fully cached page can render when the translator is unreachable. A cache miss returns 503 with a link to the English edition. If a child process exits, the supervisor shuts down the pair so the runtime can restart them together.

Use one web worker as configured. The cold-request lock coordinates its threads and SQLite persists generated strings across restarts. To reclaim unused entries from old articles or glossaries, stop the site and archive `.runtime/translations.db` before starting with an empty cache. Keep the source and review files under version control.
