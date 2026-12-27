# A bilingual photo essay on Codesphere, one paragraph at a time

![English and Spanish language buttons above a lake at dusk](onsite-translation.webp)

A translator once gave our example photography lesson a surprisingly literal ending. The instruction to compare two frames became “Compare los primeros y últimos marcos.” A photographer comparing two images would say “Compara la primera toma con la última.”

That small mistake shaped this template. An editor can correct one sentence, a reader can check the original, and the next visitor can open a Spanish link without waiting for another translation of the entire essay.

## Give a reader a link worth saving

The [demo article](article.html) follows the light over a mountain lake. Its English address ends in `/en/`. Its Spanish address ends in `/es/`. The language switch uses ordinary links. A request for either address returns the whole document, including its title, description, heading and image description.

A reader who wants both languages can choose **Comparar con el original**. The server adds the English source below each Spanish paragraph, marked with `lang="en"` for assistive technology. This reading view has a canonical link to the Spanish edition and a `noindex` response header.

## Keep the translator beside the site

[The Codesphere pipeline](ci.yml) has three small steps. Prepare installs Python packages and English and Spanish Argos models into the application directory. Test checks both the publishing logic and a live translation. Run starts LibreTranslate on a loopback port and Gunicorn on the site's public port. The two services share one workspace.

The browser only asks for a page. On a cold Spanish request, [the server](site_translation.py) collects the marked text, removes duplicates and checks editor corrections. It then batches the remaining cache misses for the private model. You can try that endpoint from inside a running workspace.

```sh
curl -sS http://127.0.0.1:5197/translate \
  -H 'Content-Type: application/json' \
  -d '{"source":"en","target":"es","format":"text","q":["The blue hour"],"glossary":{"blue hour":"hora azul"}}'
```

The local model returned “La hora azul.” The public site does not expose the translator port. Keep the article free of sensitive content because machine translations live in SQLite and the translator can log the text it sees.

## Give editors the last word

In [reviews.json](reviews.json), a term such as `blue hour` suggests a consistent Spanish equivalent wherever it appears. For a sentence that must read a particular way, add an exact correction. Here is a short example.

```json
{
  "terms": { "blue hour": "hora azul" },
  "corrections": { "Lake study": "Estudio del lago" }
}
```

Reload the page after changing an entry. A correction wins even if SQLite holds an older machine translation. If the editor later changes the English caption to “The mountain lake”, the old correction no longer matches. The site sends just the new caption to the translator. That prevents stale wording from silently following a different source.

The cache also includes the language pair, model revision and glossary. A glossary change can affect every paragraph. Changing one exact correction leaves the rest of the cache intact.

## Check the results from a terminal

After following the [setup instructions](README.md), read the response headers twice.

```sh
curl -sS -D - -o /dev/null http://127.0.0.1:3000/es/
curl -sS -D - -o /dev/null http://127.0.0.1:3000/es/
```

Look for `X-Translated-Segments`. In the initial local trial, ten distinct strings went to the engine. The next request sent zero. Reading the result exposed “marcos” and a few other awkward passages. Five more editorial corrections now cover those cases. The machine still supplies the headline, introduction, image description, page description and one section heading.

When the public domain is ready, set `PUBLIC_ORIGIN` in the Codesphere workspace and restart the site. Check the reciprocal language links and the sitemap against the address visitors use. Until then the preview sends a `noindex` header.

## What the exercise taught us

The useful unit of work was one piece of text. It made a correction visible immediately, made a source change inexpensive, and left a clear way to compare the two editions. The [test notes](TESTING.md) describe the local model run and what remains to check on a hosted workspace.

This template and article were created with AI assistance.
