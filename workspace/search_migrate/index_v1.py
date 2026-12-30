"""Legacy v1 index loader. v1 stores raw term frequencies with no
stemming and no stopword removal. Loading is kept simple and correct
for v1 semantics; the migration layer is where v2 fixes live.
"""
import json


def load_legacy(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("legacy index must be a JSON object")
    out = {}
    for doc_id, terms in data.items():
        if not isinstance(terms, dict):
            raise ValueError("legacy terms must be an object for " + str(doc_id))
        out[str(doc_id)] = {str(k): int(v) for k, v in terms.items()}
    return out


def load_json_file(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def load_docs(path):
    docs = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                docs.append(json.loads(line))
    return docs


def raw_term_frequencies(text):
    freq = {}
    if not text:
        return freq
    for tok in str(text).lower().split():
        freq[tok] = freq.get(tok, 0) + 1
    return freq
