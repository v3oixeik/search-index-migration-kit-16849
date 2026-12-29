import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "workspace"))
DATA = os.path.join(ROOT, "workspace", "data")


def load_docs():
    docs = []
    with open(os.path.join(DATA, "docs.jsonl"), encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                docs.append(json.loads(line))
    return docs


def load_json(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as handle:
        return json.load(handle)


def expected_bm25(tf, df, N, doc_len, avgdl):
    if tf <= 0 or avgdl <= 0:
        return 0.0
    idf = math.log(1.0 + (N - df + 0.5) / (df + 0.5))
    denom = tf + 1.5 * (1.0 - 0.75 + 0.75 * doc_len / avgdl)
    return idf * tf * 2.5 / denom
