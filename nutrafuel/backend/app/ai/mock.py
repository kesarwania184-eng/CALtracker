from .base import AIUnavailable, CookingProposal, LookupCandidate, SwapIdea


class MockProvider:
    """Offline sample provider so the whole flow can be tested without an API key."""

    name = "mock"

    def cooking_assumptions(self, method, ingredients):
        if method.strip().lower() in {"deep fry", "deep fried", "deep-fry"}:
            return [CookingProposal(ingredient=i["name"], consumed_fraction=0.15,
                                    note="Sample assumption: most frying oil stays in the pan.")
                    for i in ingredients if any(w in i["name"].lower() for w in ("oil", "ghee"))]
        if method.strip().lower() not in {"boil", "boiled", "pressure cook", "steam"}:
            return []
        return [CookingProposal(ingredient=i["name"], retention={"protein_g": 0.95, "carbs_g": 0.98},
                                note="Sample assumption from mock provider.") for i in ingredients]

    def lookup_nutrition(self, ingredient):
        if ingredient.strip().lower() != "dragonfruit":
            raise AIUnavailable("Mock provider only knows 'dragonfruit'.")
        return LookupCandidate(name="dragonfruit", per_100g={"kcal": 60, "protein_g": 1.2, "carbs_g": 13, "fat_g": 0.4, "fiber_g": 3},
                               source_url="https://example.com/mock", note="Sample value from mock provider.")

    def suggest_swaps(self, ingredients, goal):
        table = {"rice": ("wheat flour", "More fiber and protein per 100 g."), "potato": ("chickpeas", "More protein and fiber.")}
        out = []
        for i in ingredients:
            hit = table.get(i["name"].strip().lower())
            if hit:
                out.append(SwapIdea(original=i["name"], replacement=hit[0], reason=hit[1]))
        return out
