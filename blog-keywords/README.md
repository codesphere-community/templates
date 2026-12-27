# Live blog keywords

Send a published post through n8n and retrieve its ten highest-scoring terms.
One local Apache Beam pipeline watches for changes in SQLite. When the corpus
changes, the pipeline recomputes TF-IDF scores across the latest version of
every article. The API returns a pending response until the new ranking commits.

[Walk through the design and connect n8n](GUIDE.md)

## Run locally

Use Python 3.12. Start in the directory containing this README. Install the
dependencies, load the **three original examples** and run the service.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m blog_keywords seed sample.jsonl
export BLOG_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m blog_keywords serve
```

Save the generated token in a secret manager before using another shell.
Set the same `BLOG_TOKEN` in the client shell. The HTTP listener defaults to
`127.0.0.1:3000`. The Beam DirectRunner may download its local Prism runtime
on first use. A live n8n instance is only needed for the CMS integration.

```sh
curl -sS -H "Authorization: Bearer $BLOG_TOKEN" \
  -H 'Content-Type: application/json' \
  --data '{"id":"rails","version":1,"title":"Rail passes","content":"Rail passes cover regional trains. Compare rail fares."}' \
  http://127.0.0.1:3000/posts

curl -sS -H "Authorization: Bearer $BLOG_TOKEN" \
  http://127.0.0.1:3000/posts/rails/keywords
```

Repeat the GET after a second if the result says `pending`. The public
`GET /health` reports whether work is pending. It does not disclose post content.

| Request | Result |
| --- | --- |
| POST a new ID or higher version | 202 queued |
| POST the same version and contents | 200 unchanged |
| POST an older version | 200 stale |
| POST the same version with different contents | 409 conflict |
| GET a known post | 202 pending or 200 with keywords and corpus revision |
| GET an unknown post | 404 |
| Missing or incorrect bearer token on either post endpoint | 401 |

Send exactly four fields. Use a stable ASCII ID of up to 100 letters, digits,
hyphens or underscores, a positive integer version, a nonempty title up to 500
characters and plain text content up to 200,000 characters. The HTTP body limit
is 1 MB. Increase the version for every edit. A malformed post returns 400.

## Import your own corpus

Start with a fresh database for actual posts. The sample file is optional and
no publisher dataset is bundled. Write one post per line in the same JSON
format as `sample.jsonl`. The entire import rolls back on a bad row. Use
`--db` before the command to select a database. The default is `data/blog.db`.

```sh
python -m blog_keywords --db data/publisher.db seed posts.jsonl
python -m blog_keywords --db data/publisher.db once
python -m blog_keywords --db data/publisher.db serve
```

The optional `once` command indexes pending work and exits. The server handles
pending changes automatically, including after a restart.

## Codesphere

Use this directory as the application root at `/home/user/app` with Python
3.12 and venv available. Set `BLOG_TOKEN` in workspace secrets to a random
ASCII token of at least 24 characters. Run the Prepare, Test and Run stages in
`ci.yml`. They use the local `.venv`, `.runtime` and `data` directories. The
server listens on port 3000 behind the workspace HTTPS endpoint. Keep a single
worker and one persistent filesystem. The metadata lists a starting workspace
choice. Verify actual memory and availability requirements before production.

Use a separate n8n instance. Import [the workflow](n8n-workflow.json), configure
both Header Auth credentials and replace the example destination URL as
described in [the guide](GUIDE.md). No secrets or deployed URLs are bundled.

## Test

```sh
python -m unittest discover -s tests -v
```

Tests use temporary databases and include a local HTTP integration test.
It runs one unbounded pipeline while publishing and editing articles.
The 200-record fixture is generated in memory for testing and contains
synthetic text only.
