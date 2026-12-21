"""Live check of the OpenAI integration. Run this on YOUR machine, where the API key lives.

    cd backend
    python -m tools.live_check_openai            # all checks (the web lookup costs a little more than the others)
    python -m tools.live_check_openai --skip-lookup

It reads backend/.env (OPENAI_API_KEY, OPENAI_MODEL), makes 5 small real calls, prints PASS/FAIL for each and writes
live_check_report.txt. The report never contains your key or the full model text, so it is safe to paste into a chat.
Exit code: 0 all passed, 1 something failed, 2 not configured.
"""
import argparse
import os
import platform
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

REPORT = Path("live_check_report.txt")
RANGES = {"kcal": (0, 900), "protein_g": (0, 100), "carbs_g": (0, 100), "fat_g": (0, 100), "fiber_g": (0, 100)}


class Capture:
    """Wraps provider._post to record the SHAPE (not the text) of what OpenAI sent back."""

    def __init__(self, provider):
        self.shapes: dict[str, dict] = {}
        self.statuses: list[str] = []
        post = getattr(provider, "_post", None)
        if post is None:
            return

        def wrapped(path, body):
            data = post(path, body)
            self.shapes[path] = describe(data)
            return data

        provider._post = wrapped


def describe(data) -> dict:
    """Types and counts only: which item/part/annotation kinds came back, and how much text."""
    out = {"top_keys": sorted(data.keys()) if isinstance(data, dict) else type(data).__name__}
    items = data.get("output") if isinstance(data, dict) else None
    if isinstance(items, list):
        out["output_item_types"] = [i.get("type") for i in items if isinstance(i, dict)]
        parts, ann, chars = [], [], 0
        for i in items:
            for p in (i.get("content") or []) if isinstance(i, dict) else []:
                parts.append(p.get("type"))
                chars += len(p.get("text", "") or "")
                ann += [a.get("type") for a in (p.get("annotations") or [])]
        out["content_part_types"], out["annotation_types"], out["text_chars"] = parts, ann, chars
    choices = data.get("choices") if isinstance(data, dict) else None
    if isinstance(choices, list) and choices:
        msg = choices[0].get("message", {})
        out["chat_message_keys"] = sorted(msg.keys())
        out["text_chars"] = len(msg.get("content") or "")
    if isinstance(data, dict) and data.get("model"):
        out["model_reported"] = data["model"]
    return out


def energy_gap(per100: dict) -> float:
    est = 4 * per100["protein_g"] + 4 * per100["carbs_g"] + 9 * per100["fat_g"]
    return abs(per100["kcal"] - est)


def run_checks(provider, skip_lookup: bool = False) -> list[dict]:
    cap = Capture(provider)
    results: list[dict] = []

    def check(name: str, fn):
        t0 = time.time()
        try:
            detail, problems = fn()
            results.append({"name": name, "ok": not problems, "secs": round(time.time() - t0, 1), "detail": detail, "problems": problems})
        except Exception as e:  # report the kind of failure and the provider's own safe message
            results.append({"name": name, "ok": False, "secs": round(time.time() - t0, 1), "detail": {},
                            "problems": [f"{type(e).__name__}: {str(e)[:240]}"]})

    def ping():
        provider._post("/chat/completions", {"model": provider.model, "max_tokens": 5,
                                              "messages": [{"role": "user", "content": "Reply with the word ok."}]})
        return {"model": provider.model, "shape": cap.shapes.get("/chat/completions")}, []

    def cooking_fry():
        props = provider.cooking_assumptions("deep fry", [{"name": "ghee", "grams": 500}, {"name": "potato", "grams": 200}])
        problems = []
        ghee = [p for p in props if p.ingredient.lower() == "ghee"]
        if not ghee:
            problems.append("No proposal for the frying fat (ghee). The prompt may need to be stronger.")
        elif ghee[0].consumed_fraction >= 1:
            problems.append("Ghee consumed_fraction is 1, so oil absorption is not being proposed.")
        for p in props:
            if not p.note:
                problems.append(f"Proposal for {p.ingredient} has no note stating the assumption.")
        return {"proposals": [{"ingredient": p.ingredient, "retention": p.retention, "consumed_fraction": p.consumed_fraction,
                               "note_chars": len(p.note)} for p in props]}, problems

    def cooking_boil():
        props = provider.cooking_assumptions("pressure cook", [{"name": "toor dal", "grams": 100}, {"name": "rice", "grams": 100}])
        problems = [f"{p.ingredient}: consumed_fraction {p.consumed_fraction} for pressure cooking (expected about 1)"
                    for p in props if p.consumed_fraction < 0.8]
        return {"proposals": [{"ingredient": p.ingredient, "retention": p.retention, "consumed_fraction": p.consumed_fraction}
                              for p in props]}, problems

    def lookup():
        c = provider.lookup_nutrition("besan (gram flour)")
        problems = []
        for k, (lo, hi) in RANGES.items():
            if not lo <= c.per_100g[k] <= hi:
                problems.append(f"{k} out of range: {c.per_100g[k]}")
        gap = energy_gap(c.per_100g)
        if gap > max(40, 0.25 * c.per_100g["kcal"]):
            problems.append(f"Energy does not match protein/carbs/fat (gap {gap:.0f} kcal).")
        if not c.source_url:
            problems.append("No source link returned. Unverified values must show where they came from.")
        elif urlparse(c.source_url).scheme not in ("http", "https"):
            problems.append("Source is not an http(s) link.")
        shape = cap.shapes.get("/responses", {})
        if shape and not shape.get("annotation_types"):
            problems.append("Response had no url_citation annotations; the link may have come only from the model's text.")
        return {"name": c.name, "per_100g": c.per_100g, "source_host": urlparse(c.source_url or "").netloc or None,
                "energy_gap_kcal": round(gap), "shape": shape}, problems

    def swaps():
        ideas = provider.suggest_swaps([{"name": "rice", "grams": 200}, {"name": "potato", "grams": 150}], "more protein and fiber")
        problems = []
        if not ideas:
            problems.append("No swaps returned.")
        if len(ideas) > 5:
            problems.append("More than 5 swaps returned.")
        return {"swaps": [{"original": s.original, "replacement": s.replacement} for s in ideas]}, problems

    check("1. Key and model reach OpenAI", ping)
    check("2. Cooking: deep fry proposes oil absorption", cooking_fry)
    check("3. Cooking: pressure cook is sensible", cooking_boil)
    if skip_lookup:
        results.append({"name": "4. Web lookup of a missing food", "ok": None, "secs": 0, "detail": {}, "problems": ["skipped"]})
    else:
        check("4. Web lookup of a missing food", lookup)
    check("5. Swap suggestions", swaps)
    return results


def render(results: list[dict], model: str) -> str:
    lines = [f"NutraFuel live OpenAI check", f"python {platform.python_version()} on {platform.system()}, model {model}", ""]
    for r in results:
        status = "SKIP" if r["ok"] is None else "PASS" if r["ok"] else "FAIL"
        lines.append(f"[{status}] {r['name']} ({r['secs']}s)")
        for p in r["problems"]:
            lines.append(f"    problem: {p}")
        if r["detail"]:
            lines.append(f"    detail: {r['detail']}")
    failed = [r for r in results if r["ok"] is False]
    lines += ["", f"{sum(1 for r in results if r['ok'])} passed, {len(failed)} failed."]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-lookup", action="store_true", help="skip the web-search check (the most expensive call)")
    args = ap.parse_args()
    load_dotenv()
    key = os.getenv("OPENAI_API_KEY", "")
    if not key:
        print("OPENAI_API_KEY is not set. Copy .env.example to .env in the backend folder and fill it in.")
        return 2
    from app.ai.openai_provider import OpenAIProvider
    provider = OpenAIProvider()
    results = run_checks(provider, args.skip_lookup)
    text = render(results, provider.model)
    assert key not in text  # the report must never contain the key
    print(text)
    REPORT.write_text(text + "\n", encoding="utf-8")
    print(f"\nReport written to {REPORT.resolve()} (safe to share: no key, no full model text).")
    return 0 if all(r["ok"] in (True, None) for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
