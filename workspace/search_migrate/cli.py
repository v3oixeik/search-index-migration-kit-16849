"""Baseline CLI. Incomplete on purpose: verify always passes and
search prints raw TF order. The reference fix makes verify strict
and wires every command to the corrected modules.
"""
import argparse
import json
import sys

from .index_v1 import load_docs
from .migrate import build_v2, checkpoint, upsert, delete, verify_index
from .query import search


def _load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _load_synonyms(path):
    if not path:
        return {}
    return _load_json(path)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="search-migrate")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_build = sub.add_parser("build")
    p_build.add_argument("docs")
    p_build.add_argument("out")
    p_build.add_argument("--synonyms")
    p_search = sub.add_parser("search")
    p_search.add_argument("index")
    p_search.add_argument("query")
    p_search.add_argument("--top-k", type=int, default=10)
    p_search.add_argument("--facet")
    p_up = sub.add_parser("upsert")
    p_up.add_argument("index")
    p_up.add_argument("doc")
    p_del = sub.add_parser("delete")
    p_del.add_argument("index")
    p_del.add_argument("doc_id")
    p_ver = sub.add_parser("verify")
    p_ver.add_argument("index")
    p_rb = sub.add_parser("rollback")
    p_rb.add_argument("checkpoint")
    p_rb.add_argument("out")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "build":
            docs = load_docs(args.docs)
            syn = _load_synonyms(args.synonyms)
            index = build_v2(docs, syn)
            with open(args.out, "w", encoding="utf-8") as handle:
                json.dump(index, handle, sort_keys=True)
            return 0
        if args.cmd == "search":
            index = _load_json(args.index)
            facet = None
            if args.facet:
                key, _, val = args.facet.partition(":")
                facet = {key: val}
            for doc_id, score in search(index, args.query, top_k=args.top_k, facet=facet):
                print(doc_id + "\t" + str(score))
            return 0
        if args.cmd == "upsert":
            index = _load_json(args.index)
            doc = _load_json(args.doc)
            upsert(index, doc)
            with open(args.index, "w", encoding="utf-8") as handle:
                json.dump(index, handle, sort_keys=True)
            return 0
        if args.cmd == "delete":
            index = _load_json(args.index)
            delete(index, args.doc_id)
            with open(args.index, "w", encoding="utf-8") as handle:
                json.dump(index, handle, sort_keys=True)
            return 0
        if args.cmd == "verify":
            _load_json(args.index)
            return 0
        if args.cmd == "rollback":
            data = _load_json(args.checkpoint)
            with open(args.out, "w", encoding="utf-8") as handle:
                json.dump(data, handle, sort_keys=True)
            return 0
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
        print("error: " + str(exc), file=sys.stderr)
        return 2
    return 2
