# One story, three URLs. Building a multilingual blog on Codesphere

A reader shares a German article with a colleague. The colleague opens the link on a phone and sees the English original. The first reader changed the text inside a browser tab, but the URL never changed.

Folio gives each edition a permanent address. Copy a link to `/de/` and the next person receives the German page, even if their browser prefers another language. The sample includes a working guide in English, German and Spanish. Its language selector consists entirely of links.

## Put the model in the build

The [Codesphere pipeline](https://docs.codesphere.com/workspace-toolkit/deployment/configuring-ci-pipeline) gives us a useful separation. Prepare can install a model and generate pages on the workspace filesystem. Run can serve the resulting files without keeping that model in memory between visits.

Start with the [Folio template](README.md) at the workspace root. Run the sample pipeline first. Each language opens directly from the address bar. The sample uses bundled editorial copy, so it also works before there is a translation service.

To translate an English article in the workspace, set these environment variables for preparation.

```text
MODE=local
LANGUAGES=de,es
```

The prepare script installs [LibreTranslate](https://docs.libretranslate.com/guides/installation/) in its own Python environment. The builder starts the worker on a private loopback port, checks the available language pairs and sends batches of plain text to [the translation endpoint](https://docs.libretranslate.com/api/operations/translate/). It stops the worker after processing. The first build may need more memory, disk space and time than the sample because it downloads language models.

For a team that already hosts LibreTranslate, set `MODE=service` and provide the service base URL as `LT_URL`. The optional API key belongs in the workspace's build environment. The reader's browser never needs it.

## Save one edit, translate one edit

The source document is parsed into text and attribute values. Repeated phrases share a translation, while code blocks keep their original punctuation. A SQLite database stores translations by engine, model revision, language and source text.

In a local test with a LibreTranslate-compatible stand-in, the included article had 25 unique phrases. The column name already had an editorial correction in both target languages. That left 24 phrases per language, or 48 translations in four batched HTTP requests. Building the same article a second time sent zero requests. Changing the headline alone required one new translation per language. These figures measure cache behavior, not translation quality or hosted performance.

Here is how to correct a recurring column name. Put this entry in `corrections.json`, keeping any other language entries you need.

```json
{
  "de": {"Field notes": "Feldnotizen"},
  "es": {"Field notes": "Notas de campo"}
}
```

The build checks corrections first. The change applies to every matching text segment. A product name that should stay unchanged can instead use the HTML attribute `translate="no"`.

## Check the link a reader would share

Open a localized page and copy its URL into a fresh browser session. The translated heading should be present in the HTML source before a script can run. Check code samples and ask a fluent reader to review the wording, especially around sentences split by inline formatting.

Previews carry a `noindex` directive. When the copy is ready, set `PUBLIC_ORIGIN` to your real site origin, such as `https://journal.example`, and rerun Prepare and Run. Each edition then points to itself as canonical and lists the entire set of [language alternatives](https://developers.google.com/search/docs/specialty/international/localized-versions). The English edition is the fallback. The sitemap includes every published URL.

Finally, visit `/robots.txt` and follow its sitemap link. That small check catches a surprisingly easy mistake, publishing the right words under the wrong domain.

*OpenAI Codex assisted with the implementation, examples and article. The local checks used sample content and a translation test double. A hosted Codesphere run with real model weights remains unverified.*
