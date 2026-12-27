"""TF-IDF over the latest version of every post, refreshed on a Beam stream."""
import heapq
import math
import re
import unicodedata
from collections import Counter

import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions
from apache_beam.transforms.periodicsequence import PeriodicImpulse
from apache_beam.utils.timestamp import MAX_TIMESTAMP, Timestamp

from .store import pending_snapshot, publish


STOP = frozenset("""
a an and are as at be by can for from has have how in into is it of on or our
that the their this to was we were what when where which will with you your
""".split())


def tokenize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return Counter(word for word in re.findall(r"[^\W\d_]{2,}", text) if word not in STOP)


def term_counts(snapshot):
    revision, posts = snapshot
    counts = {key: tokenize(title + " " + content) for key, title, content in posts}
    frequencies = Counter(word for terms in counts.values() for word in terms)
    return revision, counts, frequencies


def rank_terms(features, limit=10):
    revision, counts, frequencies = features
    rows = []
    for key, counts_by_term in counts.items():
        total = counts_by_term.total()
        scores = (
            (word, count / total * (1 + math.log((1 + len(counts)) / (1 + frequencies[word]))))
            for word, count in counts_by_term.items()
        )
        best = heapq.nsmallest(limit, scores, key=lambda item: (-item[1], item[0]))
        rows.extend((key, word, score) for word, score in best)
    return revision, rows


def build(pipeline, path, *, once=False, interval=1, stop=MAX_TIMESTAMP):
    if once:
        ticks = pipeline | "Import tick" >> beam.Create([0])
    else:
        ticks = pipeline | "Poll SQLite" >> PeriodicImpulse(
            start_timestamp=Timestamp.now(), stop_timestamp=stop, fire_interval=interval,
        )
    return (
        ticks
        | "Read pending corpus" >> beam.FlatMap(pending_snapshot, path)
        | "Tokenize and count documents" >> beam.Map(term_counts)
        | "Rank TF-IDF" >> beam.Map(rank_terms)
        | "Commit current ranking" >> beam.Map(publish, path)
    )


def run(path, *, once=False):
    options = PipelineOptions([], runner="DirectRunner", streaming=not once, direct_num_workers=1)
    with beam.Pipeline(options=options) as pipeline:
        build(pipeline, path, once=once)
