# Local verification and development notes

The template ran on Apple Silicon with Python 3.12.16, LibreTranslate 1.11.0, the English to Spanish Argos model 1.0 and the reverse model 1.9. Tests used a temporary copy of the template, with loopback ports 5197 and 3187. No hosted Codesphere workspace, browser test or physical device was used.

## Development record

1. The first prototype sent an English title and a sentence to a private LibreTranslate endpoint. The glossary translated “The blue hour” as “La hora azul”. A second request included all the unreviewed fields on the article.
2. The first version used two editorial corrections. The model processed ten distinct fields on a cold Spanish page and zero on a repeated request. Its literal use of “marcos” for photographic frames led to five more editorial corrections. The final example has seven exact corrections.
3. The route test caught a 308 redirect for an unrelated path. Restricting the language route to English and Spanish made unknown paths return 404 directly.
4. A clean copy ran all three commands from `ci.yml`. Prepare created the virtual environment and downloaded two translation models and sentence splitters. Test passed all 12 isolated tests, then sent two sentences through the actual model. Run served the pages with Gunicorn.

## Reproduce the checks

Follow the [startup guide](README.md). Stop the site before running `bash workspace.sh test`. To run just the isolated suite after preparation, use `.venv/bin/python -m unittest discover -s tests -v`. The suite substitutes a deterministic engine so it can check exactly which text was sent. The second half of the test stage starts LibreTranslate and checks live model output.

The following results came from HTTP requests to the running app with a fresh database and a sample public origin configured. Each count is the number of distinct source strings sent to the model during that request.

| Action | HTTP status | Strings sent | What to inspect |
| --- | --- | --- | --- |
| Open `/en/` | 200 | 0 | English HTML and direct language links |
| Open `/es/` for the first time | 200 | 5 | “Fotografía de la hora azul” and the reviewed heading “Elige el encuadre antes de que oscurezca” |
| Reload `/es/` | 200 | 0 | Same translated markup |
| Open `/es/?compare=1` | 200 | 0 | Five English source notes |
| Change “Lake study” to “The mountain lake” in a test copy | 200 | 1 | The old caption correction no longer applies |
| Add an exact correction for “The mountain lake” in the test copy | 200 | 0 | “El lago de la montaña” appears immediately |
| Restore both files and restart both processes | 200 | 0 | SQLite reuses the original cached translations |
| Request `/reviews.json` | 404 | — | The editor file is outside the public assets folder |

The site also returned HTTP 200 for the illustration, stylesheet and sitemap. The cover passed WebP validation at 1280 × 720. The failure-path tests simulated an unavailable model, invalid payloads and concurrent cache misses. The local test used generated HTML responses directly and ran no client scripts.

## Hosted checks still needed

Verify the selected plan has enough memory for a cold translation, set the real `PUBLIC_ORIGIN`, and run the pipeline on Codesphere. Check the domain in the sitemap, both layouts on a phone, and the keyboard focus order. Only the site port should be public. The blog link in the gallery metadata assumes the documented GitHub branch is published.
