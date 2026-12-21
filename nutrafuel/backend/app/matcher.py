"""Exact matching on canonical names and reviewed aliases only (no fuzzy matching)."""
import re


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def build_index(dataset: dict) -> dict[str, list[dict]]:
    index: dict[str, list[dict]] = {}
    for item in dataset["ingredients"]:
        for key in [item["name"], *item.get("aliases", [])]:
            bucket = index.setdefault(normalize(key), [])
            if item not in bucket:
                bucket.append(item)
    return index


def resolve(name: str, index: dict[str, list[dict]]) -> tuple[str, dict | None]:
    """Returns (status, item). status: matched | ambiguous | unmatched."""
    hits = index.get(normalize(name), [])
    if len(hits) == 1:
        return "matched", hits[0]
    if len(hits) > 1:
        return "ambiguous", None
    return "unmatched", None


def _rank(key: str, q: str, tokens: list[str]) -> int | None:
    if key == q:
        return 0
    if key.startswith(q):
        return 1
    if any(w.startswith(q) for w in re.split(r"[ ,()/-]+", key)):
        return 2
    if all(t in key for t in tokens):
        return 3
    return None


def search(query: str, dataset: dict, limit: int = 10) -> list[dict]:
    """Strict search: every word of the query must appear in a food's name or alias. Best matches first."""
    q = normalize(query)
    if not q:
        return []
    tokens = q.split()
    scored = []
    for item in dataset["ingredients"]:
        best = None
        for key in [item["name"], *item.get("aliases", [])]:
            r = _rank(normalize(key), q, tokens)
            if r is not None and (best is None or r < best[0]):
                best = (r, key)
        if best:
            via = best[1] if normalize(best[1]) != normalize(item["name"]) else None
            scored.append((best[0], len(item["name"]), {"id": item["id"], "name": item["name"], "aliases": item.get("aliases", []), "via": via}))
    scored.sort(key=lambda x: (x[0], x[1], x[2]["name"]))
    return [x[2] for x in scored[:limit]]


def suggest(query: str, dataset: dict, limit: int = 4) -> list[dict]:
    """Ideas for an unrecognised name. Strict matches first; otherwise foods sharing at least one word.
    These are only suggestions: the user must pick one, nothing is matched automatically."""
    strict = search(query, dataset, limit)
    if strict:
        return [{"id": r["id"], "name": r["name"]} for r in strict]
    tokens = [t for t in normalize(query).split() if len(t) >= 3]
    scored = []
    for item in dataset["ingredients"]:
        keys = [normalize(k) for k in [item["name"], *item.get("aliases", [])]]
        hits = sum(1 for t in tokens if any(t in k for k in keys))
        if hits:
            scored.append((-hits, len(item["name"]), {"id": item["id"], "name": item["name"]}))
    scored.sort(key=lambda x: (x[0], x[1], x[2]["name"]))
    return [x[2] for x in scored[:limit]]
