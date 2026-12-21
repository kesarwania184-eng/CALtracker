import json
import os
import re

import httpx

from .base import AIUnavailable, CookingProposal, LookupCandidate, SwapIdea

BASE = "https://api.openai.com/v1"
NUTRIENTS = "kcal, protein_g, carbs_g, fat_g, fiber_g"


class OpenAIProvider:
    name = "openai"

    def __init__(self) -> None:
        self.key = os.getenv("OPENAI_API_KEY", "")
        self.model = os.getenv("OPENAI_MODEL", "gpt-4.1")
        if not self.key:
            raise AIUnavailable("OPENAI_API_KEY is not set.")

    def _post(self, path: str, body: dict) -> dict:
        try:
            r = httpx.post(f"{BASE}{path}", json=body, timeout=60,
                           headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"})
        except httpx.HTTPError as e:  # never include request content or the key
            raise AIUnavailable(f"Could not reach OpenAI ({type(e).__name__}). Check your internet connection.") from None
        if r.status_code >= 400:
            try:
                msg = str(r.json()["error"]["message"])[:200]
            except Exception:
                msg = "no details"
            raise AIUnavailable(f"OpenAI returned HTTP {r.status_code}: {msg}")
        try:
            return r.json()
        except ValueError:
            raise AIUnavailable("OpenAI returned a non-JSON response.") from None

    @staticmethod
    def _json_from(text: str) -> dict:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise AIUnavailable("AI returned no JSON.")
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            raise AIUnavailable("AI returned invalid JSON.") from None

    def _chat_json(self, system: str, user: str) -> dict:
        data = self._post("/chat/completions", {
            "model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        })
        try:
            return self._json_from(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError):
            raise AIUnavailable("Unexpected AI response shape.") from None

    def cooking_assumptions(self, method, ingredients):
        system = ("You propose cooking-effect assumptions for a nutrition calculator. Do NOT output nutrition totals. "
                  f"For each ingredient output retention factors (0 to 1.5) for any of: {NUTRIENTS}, only where cooking "
                  "meaningfully changes it; omit others. Also give consumed_fraction (0 to 1): the share of that ingredient that ends up "
                  "in the dish that is eaten. Use 1 unless the method means a large part is left behind, for example frying oil left in "
                  "the pan (typically a small fraction is absorbed) or cooking water that is drained. State your assumption in the note. "
                  "Reply JSON: {\"proposals\":[{\"ingredient\":str,\"retention\":{nutrient:factor},\"consumed_fraction\":number,\"note\":str}]}.")
        out = self._chat_json(system, json.dumps({"method": method, "ingredients": ingredients}))
        try:
            return [CookingProposal(**p) for p in out.get("proposals", [])]
        except (TypeError, ValueError):
            raise AIUnavailable("AI returned malformed proposals.") from None

    def lookup_nutrition(self, ingredient):
        prompt = (f"Search the web for the nutrition of '{ingredient}' per 100 g (raw/typical form). Prefer a reputable source. "
                  f"Reply with JSON only: {{\"name\":str,\"per_100g\":{{{NUTRIENTS} as numbers}},\"source_url\":str,\"note\":str}}.")
        data = self._post("/responses", {"model": self.model, "tools": [{"type": "web_search"}], "input": prompt})
        text, cite = "", None
        for item in data.get("output", []):
            for part in item.get("content", []) or []:
                if part.get("type") == "output_text":
                    text += part.get("text", "")
                    for a in part.get("annotations", []) or []:
                        cite = cite or a.get("url")
        out = self._json_from(text)
        try:
            return LookupCandidate(name=out.get("name") or ingredient, per_100g=out["per_100g"],
                                   source_url=out.get("source_url") or cite, note=out.get("note", ""))
        except (KeyError, TypeError, ValueError):
            raise AIUnavailable("AI returned an unusable nutrition value.") from None

    def suggest_swaps(self, ingredients, goal):
        system = ("Suggest healthier or more nutritious ingredient swaps for an Indian home recipe. Do NOT output nutrition numbers. "
                  "Use common ingredient names. Reply JSON: {\"swaps\":[{\"original\":str,\"replacement\":str,\"reason\":str}]} with at most 5 swaps.")
        out = self._chat_json(system, json.dumps({"goal": goal, "ingredients": ingredients}))
        try:
            return [SwapIdea(**s) for s in out.get("swaps", [])][:5]
        except (TypeError, ValueError):
            raise AIUnavailable("AI returned malformed swaps.") from None
