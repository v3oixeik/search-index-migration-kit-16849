"""Real HTTP service for search migration.

The service listens on a real TCP port through
ThreadingHTTPServer. GET /health reports live database and
cache health. POST /search runs the injected search entry
over the built index and returns ranked results. POST /build
builds a fresh index from a posted doc list. GET /summary
runs the same entry over an empty input. The search entry is
injected as a callback, so the alternative implementation
drives the same HTTP behavior through the same path.
"""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def health_payload(db_ok, cache_ok):
    return {"status": "ok" if (db_ok and cache_ok) else "degraded",
            "db_ok": bool(db_ok), "cache_ok": bool(cache_ok),
            "service": "search-migrate"}


def make_handler(process_search, process_build, health_check):
    class SearchHandler(BaseHTTPRequestHandler):
        def _send_json(self, status, payload):
            body = json.dumps(payload, sort_keys=True, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode())

        def do_GET(self):
            if self.path == "/health":
                self._send_json(200, health_check())
            elif self.path == "/summary":
                self._send_json(200, process_search({"query": "", "top_k": 0}))
            else:
                self._send_json(404, {"error": "not_found"})

        def do_POST(self):
            if self.path not in ("/search", "/build"):
                self._send_json(404, {"error": "not_found"})
                return
            try:
                payload = self._read_json()
            except Exception:
                self._send_json(400, {"error": "bad_json"})
                return
            if not isinstance(payload, dict):
                self._send_json(400, {"error": "bad_input"})
                return
            if self.path == "/search":
                self._send_json(200, process_search(payload))
            else:
                self._send_json(200, process_build(payload))

        def log_message(self, *args):
            pass

    return SearchHandler


def create_server(host, port, handler):
    return ThreadingHTTPServer((host, port), handler)


def main():
    from .cache_store import cache_health
    from .db_store import health_check_db
    from .index_v1 import load_docs, load_json_file
    from .migrate import build_v2
    from .query import search

    host = os.environ.get("API_HOST", "0.0.0.0")
    port = int(os.environ.get("API_PORT", "8080"))
    here = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(here, "..", "data")
    docs_path = os.path.join(data_dir, "docs.jsonl")
    syn_path = os.path.join(data_dir, "synonyms.json")
    docs = load_docs(docs_path) if os.path.exists(docs_path) else []
    synonyms = load_json_file(syn_path) if os.path.exists(syn_path) else {}
    state = {"index": build_v2(docs, synonyms), "docs": docs,
             "synonyms": synonyms}

    def process_search(payload):
        query = payload.get("query", "")
        top_k = int(payload.get("top_k", 10))
        facet = payload.get("facet")
        results = search(state["index"], query, top_k=top_k, facet=facet)
        return {"results": [[d, s] for d, s in results],
                "count": len(results), "query": query}

    def process_build(payload):
        posted = payload.get("docs", [])
        syn = payload.get("synonyms", state["synonyms"])
        state["index"] = build_v2(posted, syn)
        state["docs"] = posted
        return {"N": state["index"]["N"],
                "avgdl": state["index"]["avgdl"]}

    def health_check():
        return health_payload(health_check_db(), cache_health())

    handler = make_handler(process_search, process_build, health_check)
    server = create_server(host, port, handler)
    print("search-migrate listening on %s:%d" % (host, port), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
