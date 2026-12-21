import type { Analysis, CustomIng, DishOption, LookupCandidate, ParseResult, Proposal, Row, Swap } from "./types";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  } catch {
    throw new Error("Can't reach the NutraFuel server. Start the backend and try again.");
  }
  if (!res.ok) {
    let detail = "";
    try {
      const body = await res.json();
      detail = Array.isArray(body.detail)
        ? body.detail.map((d: { loc: string[]; msg: string }) => `${d.loc.slice(1).join(" ")}: ${d.msg}`).join("; ")
        : String(body.detail ?? "");
    } catch { /* ignore */ }
    throw new Error(detail || `Request failed (${res.status}).`);
  }
  return res.json() as Promise<T>;
}

export const parseRecipe = (text: string) =>
  call<ParseResult>("/recipes/parse", { method: "POST", body: JSON.stringify({ text }) });

const payload = (rows: Row[]) =>
  rows.map((r) => ({ name: r.name, quantity: Number(r.quantity), unit: r.unit || "g", prep_note: r.prep_note || null }));

export const analyzeRecipe = (name: string, servings: number, rows: Row[], adjustments: Proposal[], custom: CustomIng[], dishId: string, finalWeight: number | null) =>
  call<Analysis>("/recipes/analyze", {
    method: "POST",
    body: JSON.stringify({
      recipe_name: name.trim() || null,
      servings,
      ingredients: payload(rows),
      adjustments: adjustments.map((a) => ({ ingredient: a.ingredient, retention: a.retention, consumed_fraction: a.consumed_fraction ?? 1, note: a.note || null })),
      custom_ingredients: custom,
      compare_dish_id: dishId || null,
      final_weight_g: finalWeight,
    }),
  });

export const cookingAssumptions = (method: string, rows: Row[]) =>
  call<{ proposals: Proposal[] }>("/ai/cooking-assumptions", { method: "POST", body: JSON.stringify({ method, ingredients: payload(rows) }) });

export const lookupFood = (ingredient: string) =>
  call<{ candidate: LookupCandidate }>("/ai/lookup", { method: "POST", body: JSON.stringify({ ingredient }) });

export const suggestSwaps = (rows: Row[]) =>
  call<{ swaps: Swap[] }>("/ai/suggest-swaps", { method: "POST", body: JSON.stringify({ ingredients: payload(rows) }) });

export const listDishes = () => call<{ dishes: DishOption[]; notice: string }>("/dishes");

export const searchIngredients = (q: string) =>
  call<{ results: { id: string; name: string; via: string | null }[] }>(`/ingredients/search?q=${encodeURIComponent(q)}`).then((r) => r.results.slice(0, 8));
