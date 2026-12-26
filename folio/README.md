# Folio

Publish an English blog in German and Spanish on Codesphere. Folio builds a complete HTML page for each language. Readers can change language with ordinary links, even with JavaScript disabled. The web server serves static files. The optional LibreTranslate worker only runs during a build that needs translations.

![Folio cover with three landscape postcards](folio.webp)

[Read the deployment article](ARTICLE.md) · [LibreTranslate installation](https://docs.libretranslate.com/guides/installation/) · [Codesphere pipelines](https://docs.codesphere.com/workspace-toolkit/deployment/configuring-ci-pipeline)

## Quick start

Use Python 3.12. Run these commands from the folder containing this README.

```sh
sh prepare.sh
.venv/bin/python -m uvicorn serve:app --factory --host 127.0.0.1 --port 3000
```

Visit [the English edition](http://127.0.0.1:3000/en/), [the German edition](http://127.0.0.1:3000/de/) or [the Spanish edition](http://127.0.0.1:3000/es/). The first install needs internet access. Sample mode uses the included translations and requires no API key or model downloads.

## Deploy on Codesphere

Use the template as the workspace root so that `ci.yml` sits at the top level. If starting from the templates monorepo, copy just the contents of `folio/` into your workspace. The configuration follows the single-service layout used in this collection.

1. Start with sample mode. Sync the pipeline, run **Prepare** and then **Run**. The web service listens on port 3000. The metadata's micro plan is a starting point for the sample.
2. For machine translation in the same workspace, set `MODE=local` in the build environment. Set `LANGUAGES=de` to start with a single target. Allow additional disk, memory, preparation time and network access for the translation packages and models. Select compute appropriate to the build before running it.
3. Rerun **Prepare**. It installs LibreTranslate into a separate environment and starts a temporary loopback worker when there is uncached text. Check the build output, then run the service and review the translations. The web service never exposes the worker.
4. Set `PUBLIC_ORIGIN` to the externally reachable site origin and rebuild when ready to allow indexing. Check the canonical links, reciprocal language links and `/sitemap.xml` on your domain.

| Setting | Meaning |
| --- | --- |
| `MODE` | `sample` (default), `local` for the bundled worker recipe, or `service` for your existing LibreTranslate instance |
| `LANGUAGES` | `de,es` by default, or either code. English is always included. |
| `PUBLIC_ORIGIN` | For example `https://journal.example`. Leave unset for a preview with `noindex` and no canonical URLs or sitemap. |
| `LT_URL` | Service mode only. Use an HTTPS base URL or loopback HTTP, without the final `/translate`. |
| `LT_API_KEY` | Optional service credential. Set it privately in the build environment. |
| `MODEL_REVISION` | Cache namespace. Increment it to regenerate translations after a model upgrade. |

## Add an article

Put a UTF-8 document in `pages/my-story/index.html`. Keep a homepage at `pages/index.html`. Use lowercase slugs with letters, numbers, hyphens or underscores. Link to internal pages with root-relative paths such as `/my-story/`. Place styles and images in `assets/` and use root-relative URLs. A minimal document follows.

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Our first field trip</title>
  <meta name="description" content="A walk through the valley.">
  <link rel="stylesheet" href="/assets/folio.css">
</head>
<body>
  <header><a href="/">Home</a><nav data-language-switch aria-label="Language"></nav></header>
  <main><h1>Our first field trip</h1><p translate="no">Folio</p></main>
</body>
</html>
```

The build replaces the contents of each `data-language-switch` element with links to the same page in each edition. It translates text nodes individually, including the document title, description and common accessibility attributes. Keep sentences together where possible. Mark names or code samples with `translate="no"`. Scripts, styles, code blocks, SVGs and templates are skipped.

Use local or service mode for new text. Sample mode stops on an unknown phrase so a missing translation cannot silently become an English page under a foreign URL. The included sample copy is editable in `sample.json`.

For an exact phrase correction, put the entire English text node, trimmed of surrounding spaces, under the target language in `corrections.json`. The example sets the German and Spanish names of the column. A correction wins over a cached translation. It applies to every matching segment. Rebuild after editing.

## Verification and boundaries

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python build.py
```

The tests use isolated articles, a loopback translation test double and a real Uvicorn server. They cover the API contract, failure recovery, cache reuse, corrections, metadata, link rewrites and the static file boundary. They do not measure model quality.

Only use trusted HTML and assets you are authorized to publish. This is a static publisher for sites served at the domain root. It does not scrape other websites or sanitize author-supplied HTML. Anyone with the preview URL can read it. Keep private content out of the source. The SQLite cache contains source text and translations and should stay private. Run one build at a time. A translation or rendering failure leaves the previous editions available.
