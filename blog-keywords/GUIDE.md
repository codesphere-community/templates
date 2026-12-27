# Why publishing a new article can change yesterday’s keywords

Imagine a blog with a single article about rail passes. Every term appears
in every document, so relative frequency determines the ranking. Publish a
second story about baking and the rail terms become distinctive. Publish a
third story about trains and some of those terms become less distinctive
again. The first story did not change, yet its scores did.

This is why the [blog keywords template](README.md) updates earlier articles
each time a new post or edit arrives. You can reproduce the effect with
two short posts, then connect a publishing system through n8n.

## See the score change

Follow the local setup in the README but **skip the sample import**. Use an
empty database for this experiment. In a second shell with the same
`BLOG_TOKEN`, run the following commands.

```sh
base=http://127.0.0.1:3000
send_post() {
  curl -sS -H "Authorization: Bearer $BLOG_TOKEN" \
    -H 'Content-Type: application/json' --data "$1" "$base/posts"
}
read_quartz() {
  curl -sS -H "Authorization: Bearer $BLOG_TOKEN" "$base/posts/minerals/keywords"
}
send_post '{"id":"minerals","version":1,"title":"Quartz","content":"Quartz"}'
read_quartz
```

If the API returns `pending`, run `read_quartz` again after a second.
The only term, `quartz`, has a score of 1. Add an unrelated post.

```sh
send_post '{"id":"flowers","version":1,"title":"Violet","content":"Violet"}'
read_quartz
```

Once the new revision is ready, the quartz score rises to about 1.4055.
Now change the second article and retrieve the first one again.

```sh
send_post '{"id":"flowers","version":2,"title":"Quartz","content":"Quartz"}'
read_quartz
```

The score returns to 1. Resending the same edit yields `unchanged`.
Sending the original version 1 again yields `stale`. These checks let n8n
retry a delivery without counting an article twice.

## How Beam computes each ranking

The tokenizer combines the title and plain text body, normalizes Unicode,
folds case and keeps runs of two or more letters. It drops common English
words. For each remaining word, term frequency is its count divided by
the number of retained words in the post. Document frequency counts each
post containing that word once.

```text
score = term_frequency × (1 + ln((1 + number_of_posts) / (1 + document_frequency)))
```

For the two unrelated posts, the multiplier is `1 + ln(3/2)`. When both
posts contain quartz, the multiplier becomes `1 + ln(3/3)`. A post containing
only stop words receives an empty list. Ties are resolved alphabetically.

[Beam’s PeriodicImpulse](https://beam.apache.org/releases/pydoc/current/apache_beam.transforms.periodicsequence.html)
produces an unbounded sequence of ticks. The running pipeline checks SQLite
about once per second. A tick with no changes reads one row and emits
nothing. A pending revision produces one snapshot. The next transforms
count terms, compute document frequencies and select the top ten per post.
A single transaction publishes every ranking together.

SQLite holds the current post text and two revision numbers. Accepting a new
article increments the corpus revision before the API responds. If another
edit arrives during scoring, the final transaction rejects the superseded
snapshot. The next tick sees work pending. A restart uses those same persisted
revisions, so queued changes do not depend on an in-memory message.

## Connect the publisher through n8n

1. Start the Beam service on a reachable HTTPS endpoint. Keep its bearer
   token in a secret manager. Use a separate secret for incoming CMS events.
2. In your own n8n instance, [import the workflow JSON](https://docs.n8n.io/workflows/export-import/)
   from [n8n-workflow.json](n8n-workflow.json). Leave it inactive during setup.
3. In the [Webhook node](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/),
   select a Header Auth credential with the name `X-Publisher-Token` and
   the incoming CMS secret. The path is `published-article`.
4. In the [HTTP Request node](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest/),
   replace the example URL with your Beam endpoint ending in `/posts`.
   Select a different Header Auth credential named `Authorization` whose
   value is the word `Bearer`, a space and the Beam token. The JSON expression
   `={{ $json.body }}` forwards the parsed event and keeps the version numeric.
5. Start the webhook test listener and copy the test URL. Set
   `N8N_TEST_URL` and `PUBLISHER_TOKEN` locally, then send a test event.

```sh
curl -sS -H "X-Publisher-Token: $PUBLISHER_TOKEN" \
  -H 'Content-Type: application/json' \
  --data '{"id":"test-article","version":1,"title":"Coffee","content":"Coffee grows at altitude."}' \
  "$N8N_TEST_URL"
```

Check the final node’s result and retrieve `/posts/test-article/keywords`
from Beam with the bearer token. After verifying the result, publish the
workflow and configure the CMS to send publish and edit events to its
production webhook URL. If the CMS emits HTML, drafts or a different schema,
first filter to published events and map the payload to the four required
fields. Keep a stable post ID and increment the version on every edit.

## When this design fits

For a blog with a few hundred articles, recomputing the corpus keeps edits
and retries straightforward. Multiple rapid edits can share one refresh.
The whole corpus must fit in memory, and continuous writes can delay a
successful commit. Measure lag with `/health` and the revision on the
keywords endpoint. A high-volume publisher should move to incremental term
statistics and a distributed store before scaling the worker count.

The included stop list targets English. For other languages, adapt
`tokenize` in [pipeline.py](blog_keywords/pipeline.py) and evaluate the
results on representative articles. Review the privacy and retention
settings on both the n8n instance and the SQLite volume before routing
real content.
