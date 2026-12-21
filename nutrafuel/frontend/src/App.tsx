import { useEffect, useRef, useState } from "react";
import { analyzeRecipe, cookingAssumptions, listDishes, lookupFood, parseRecipe, suggestSwaps } from "./api";
import NameInput from "./NameInput";
import type { Analysis, CustomIng, DishOption, LookupCandidate, Nutrients, Proposal, Row, Swap } from "./types";

let nextId = 1;
const blank = (): Row => ({ id: nextId++, name: "", quantity: "", unit: "g", prep_note: "" });
const f1 = (n: number) => n.toFixed(1);
const key = (s: string) => s.trim().toLowerCase();
const METHODS = ["boil", "pressure cook", "steam", "deep fry", "fry", "roast", "saute", "bake"];

const LABELS: [keyof Nutrients, string, string][] = [
  ["kcal", "Energy", "kcal"], ["protein_g", "Protein", "g"], ["carbs_g", "Carbs", "g"], ["fat_g", "Fat", "g"], ["fiber_g", "Fiber", "g"],
];
const NAMES: Record<string, string> = { kcal: "energy", protein_g: "protein", carbs_g: "carbs", fat_g: "fat", fiber_g: "fiber" };

export default function App() {
  const [name, setName] = useState("");
  const [servings, setServings] = useState("2");
  const [finalWeight, setFinalWeight] = useState("");
  const [rows, setRows] = useState<Row[]>([blank()]);
  const [pasted, setPasted] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Analysis | null>(null);
  const [runId, setRunId] = useState(0);
  const resultRef = useRef<HTMLElement>(null);

  const [method, setMethod] = useState("");
  const [proposals, setProposals] = useState<Proposal[] | null>(null);
  const [accepted, setAccepted] = useState<Set<string>>(new Set());
  const [custom, setCustom] = useState<CustomIng[]>([]);
  const [lookups, setLookups] = useState<Record<string, { loading: boolean; cand?: LookupCandidate; err?: string }>>({});
  const [swaps, setSwaps] = useState<Swap[] | null>(null);
  const [aiError, setAiError] = useState("");
  const [aiBusy, setAiBusy] = useState("");
  const [dishes, setDishes] = useState<DishOption[]>([]);
  const [dishId, setDishId] = useState("");
  useEffect(() => { listDishes().then((d) => setDishes(d.dishes)).catch(() => setDishes([])); }, []);

  const update = (id: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  const filled = () => rows.filter((r) => r.name.trim() || r.quantity);

  function validate(src: Row[] = rows): Row[] | null {
    const count = Number(servings);
    if (!Number.isInteger(count) || count < 1) { setError("Servings must be a whole number of 1 or more."); return null; }
    const f = src.filter((r) => r.name.trim() || r.quantity);
    if (!f.length) { setError("Add at least one ingredient."); return null; }
    if (f.some((r) => !r.name.trim() || !(Number(r.quantity) > 0))) { setError("Every ingredient needs a name and an amount above 0."); return null; }
    if (finalWeight.trim() && !(Number(finalWeight) > 0)) { setError("Cooked weight must be a number above 0, or leave it empty."); return null; }
    return f;
  }

  async function onParse() {
    setError(""); setNote(""); setBusy(true);
    try {
      const out = await parseRecipe(pasted);
      const parsed: Row[] = out.candidates.map((c) => ({
        id: nextId++, name: c.name, quantity: c.quantity == null ? "" : String(c.quantity),
        unit: c.unit && c.unit !== "unspecified" ? c.unit : "g", prep_note: c.prep_note ?? "",
      }));
      if (parsed.length) setRows((rs) => [...rs.filter((r) => r.name || r.quantity), ...parsed]);
      const flagged = out.candidates.filter((c) => c.issue).length;
      setNote(
        `Added ${parsed.length} ingredient${parsed.length === 1 ? "" : "s"}.` +
          (flagged ? ` ${flagged} with a unit that isn't supported. Enter grams for those.` : "") +
          (out.unparsed_lines.length ? ` Couldn't read: ${out.unparsed_lines.join("; ")}.` : "")
      );
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function runAnalyze(customList: CustomIng[] = custom, src: Row[] = rows) {
    setError(""); setNote("");
    const f = validate(src);
    if (!f) return;
    const adj = (proposals ?? []).filter((p) => accepted.has(key(p.ingredient)));
    setBusy(true);
    try {
      setResult(await analyzeRecipe(name, Number(servings), f, adj, customList, dishId, finalWeight.trim() ? Number(finalWeight) : null));
      setRunId((n) => n + 1);
      setTimeout(() => resultRef.current?.focus(), 50);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function onSuggestCooking() {
    setAiError(""); setProposals(null); setAccepted(new Set());
    const f = validate();
    if (!f) return;
    setAiBusy("cooking");
    try {
      setProposals((await cookingAssumptions(method, f)).proposals);
    } catch (e) { setAiError((e as Error).message); } finally { setAiBusy(""); }
  }

  async function onLookup(ingredient: string) {
    setAiError("");
    setLookups((l) => ({ ...l, [ingredient]: { loading: true } }));
    try {
      const { candidate } = await lookupFood(ingredient);
      setLookups((l) => ({ ...l, [ingredient]: { loading: false, cand: candidate } }));
    } catch (e) {
      setLookups((l) => ({ ...l, [ingredient]: { loading: false, err: (e as Error).message } }));
    }
  }

  function acceptLookup(ingredient: string, c: LookupCandidate) {
    const next = [...custom.filter((x) => key(x.name) !== key(ingredient)), { name: ingredient, per_100g: c.per_100g, source_url: c.source_url }];
    setCustom(next);
    setLookups((l) => { const { [ingredient]: _drop, ...rest } = l; return rest; });
    void runAnalyze(next);
  }

  function pickFood(inputName: string, canonical: string) {
    const next = rows.map((r) => (key(r.name) === key(inputName) ? { ...r, name: canonical } : r));
    setRows(next);
    void runAnalyze(custom, next);
  }

  async function onSwaps() {
    setAiError(""); setSwaps(null);
    const f = validate();
    if (!f) return;
    setAiBusy("swaps");
    try {
      setSwaps((await suggestSwaps(f)).swaps);
    } catch (e) { setAiError((e as Error).message); } finally { setAiBusy(""); }
  }

  const maxKcal = result ? Math.max(1, ...result.ingredients.map((i) => i.nutrition?.kcal ?? 0)) : 1;

  return (
    <div className="shell">
      <header className="brand">
        <svg className="logo" viewBox="0 0 36 36" aria-hidden="true">
          <rect x="2" y="14" width="8" height="20" fill="var(--green)" />
          <rect x="14" y="4" width="8" height="30" fill="var(--amber)" />
          <rect x="26" y="20" width="8" height="14" fill="var(--crimson)" />
        </svg>
        <div>
          <h1>NutraFuel</h1>
          <p>Nutrition for home-cooked Indian meals, worked out from your own ingredients.</p>
        </div>
      </header>

      <main>
        <section className="panel" aria-labelledby="build">
          <h2 id="build">Your recipe</h2>
          <div className="grid2">
            <label>Recipe name (optional)<input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} /></label>
            <label>Servings<input inputMode="numeric" value={servings} onChange={(e) => setServings(e.target.value)} /></label>
          </div>
          <label className="finalw">Weight of the finished dish in grams (optional)
            <input inputMode="decimal" value={finalWeight} onChange={(e) => setFinalWeight(e.target.value)} aria-describedby="finalw-hint" />
          </label>
          <p id="finalw-hint" className="hint">Weigh the cooked dish, without the pot. It gives you nutrition per 100 g and the weight of one serving.</p>

          <details className="paste">
            <summary>Paste a recipe instead</summary>
            <label>One ingredient per line, like “200 g paneer”
              <textarea rows={5} value={pasted} onChange={(e) => setPasted(e.target.value)} maxLength={4000} />
            </label>
            <button type="button" className="ghost" onClick={onParse} disabled={busy || !pasted.trim()}>Add to ingredient list</button>
          </details>

          <datalist id="units">{["g", "kg", "tsp", "tbsp", "cup", "piece"].map((u) => <option key={u} value={u} />)}</datalist>
          <fieldset>
            <legend>Ingredients</legend>
            {rows.map((r, i) => (
              <div className="ing" key={r.id}>
                <NameInput id={`ing-${r.id}`} label="Name" ariaLabel={`Ingredient ${i + 1} name`} value={r.name} onChange={(v) => update(r.id, { name: v })} />
                <label>Amount<input aria-label={`Ingredient ${i + 1} amount`} inputMode="decimal" value={r.quantity} onChange={(e) => update(r.id, { quantity: e.target.value })} /></label>
                <label>Unit<input aria-label={`Ingredient ${i + 1} unit`} list="units" value={r.unit} onChange={(e) => update(r.id, { unit: e.target.value })} /></label>
                <button type="button" className="remove" aria-label={`Remove ingredient ${i + 1}`} onClick={() => setRows((rs) => (rs.length > 1 ? rs.filter((x) => x.id !== r.id) : [blank()]))}>Remove</button>
              </div>
            ))}
            <button type="button" className="ghost" onClick={() => setRows((rs) => [...rs, blank()])}>Add ingredient</button>
          </fieldset>

          <fieldset className="cook">
            <legend>Cooking method (optional)</legend>
            <p className="hint">The AI can propose how cooking changes nutrients. Nothing is applied unless you tick it.</p>
            <div className="cookrow">
              <label>Method
                <select value={method} onChange={(e) => { setMethod(e.target.value); setProposals(null); setAccepted(new Set()); }}>
                  <option value="">Choose a method</option>
                  {METHODS.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </label>
              <button type="button" className="ghost" onClick={onSuggestCooking} disabled={!method || aiBusy !== ""}>
                {aiBusy === "cooking" ? "Asking AI…" : "Suggest cooking effects"}
              </button>
            </div>
            {proposals && (proposals.length === 0
              ? <p className="hint">No adjustments suggested for this method.</p>
              : (
                <ul className="props">
                  {proposals.map((p) => (
                    <li key={p.ingredient}>
                      <label className="check">
                        <input type="checkbox" checked={accepted.has(key(p.ingredient))}
                          onChange={(e) => setAccepted((s) => { const n = new Set(s); e.target.checked ? n.add(key(p.ingredient)) : n.delete(key(p.ingredient)); return n; })} />
                        <span><strong>{p.ingredient}</strong>: {[
                          ...Object.entries(p.retention).map(([k, v]) => `${NAMES[k] ?? k} ×${v}`),
                          ...(p.consumed_fraction < 1 ? [`${Math.round(p.consumed_fraction * 100)}% ends up in the dish you eat`] : []),
                        ].join(", ") || "no change"}
                          {p.note && <em> {p.note}</em>}</span>
                      </label>
                    </li>
                  ))}
                </ul>
              ))}
          </fieldset>

          {dishes.length > 0 && (
            <fieldset className="cook">
              <legend>Compare with a known dish (optional)</legend>
              <p className="hint">Pick a dish to see how your recipe's per-serving numbers compare with a typical serving.</p>
              <label>Dish
                <select value={dishId} onChange={(e) => setDishId(e.target.value)}>
                  <option value="">No comparison</option>
                  {dishes.map((d) => <option key={d.id} value={d.id}>{d.name} ({d.serving})</option>)}
                </select>
              </label>
            </fieldset>
          )}

          <div role="status" aria-live="polite" className="msg">{note}</div>
          {error && <div role="alert" className="err"><strong>Fix this first:</strong> {error}</div>}
          <button type="button" className="primary" onClick={() => runAnalyze()} disabled={busy}>{busy ? "Working…" : "Analyse nutrition"}</button>
        </section>

        <section className="panel results" ref={resultRef} tabIndex={-1} aria-labelledby="res" aria-live="polite">
          <h2 id="res">{result?.recipe_name || "Nutrition estimate"}</h2>
          {!result ? (
            <p className="empty">Add your ingredients (grams work for everything; tsp, tbsp, cup and piece work for many common foods) and choose Analyse nutrition. Results appear here.</p>
          ) : (
            <>
              <div className="headline">
                <span className="big">{f1(result.per_serving.kcal)}</span>
                <span className="unit">kcal per serving</span>
              </div>
              {result.energy_split && (
                <div className="splitwrap">
                  <div key={runId} className="split" role="img"
                    aria-label={`Calories from protein ${result.energy_split.protein_pct.toFixed(0)} percent, carbs ${result.energy_split.carbs_pct.toFixed(0)} percent, fat ${result.energy_split.fat_pct.toFixed(0)} percent`}>
                    <span className="seg p" style={{ width: `${result.energy_split.protein_pct}%` }} />
                    <span className="seg c" style={{ width: `${result.energy_split.carbs_pct}%` }} />
                    <span className="seg f" style={{ width: `${result.energy_split.fat_pct}%` }} />
                  </div>
                  <ul className="legend">
                    <li><i className="sw p" aria-hidden="true" /><span>Protein</span><b>{f1(result.per_serving.protein_g)} g</b><em>{result.energy_split.protein_pct.toFixed(0)}% of calories</em></li>
                    <li><i className="sw c" aria-hidden="true" /><span>Carbs</span><b>{f1(result.per_serving.carbs_g)} g</b><em>{result.energy_split.carbs_pct.toFixed(0)}% of calories</em></li>
                    <li><i className="sw f" aria-hidden="true" /><span>Fat</span><b>{f1(result.per_serving.fat_g)} g</b><em>{result.energy_split.fat_pct.toFixed(0)}% of calories</em></li>
                  </ul>
                  <p className="hint">{result.energy_split.note}</p>
                </div>
              )}

              <div className={result.coverage.complete ? "cov ok" : "cov warn"}>
                <span className="ico" aria-hidden="true">{result.coverage.complete ? "✓" : "!"}</span>
                <strong>{result.coverage.complete ? "Complete:" : "Incomplete:"}</strong>{" "}
                {result.coverage.matched} of {result.coverage.total} ingredients counted.
                {!result.coverage.complete && <> Left out, not counted as zero: {result.coverage.excluded.join(", ")}.</>}
              </div>

              <table className="totals">
                <caption>Per serving and whole recipe ({result.servings} servings)</caption>
                <thead><tr><th scope="col">Nutrient</th><th scope="col">Per serving</th><th scope="col">Whole recipe</th></tr></thead>
                <tbody>
                  {LABELS.map(([k, label, unit]) => (
                    <tr key={k}><th scope="row">{label}</th><td>{f1(result.per_serving[k])} {unit}</td><td>{f1(result.totals[k])} {unit}</td></tr>
                  ))}
                </tbody>
              </table>

              {result.dish && (
                <>
                  <table className="totals">
                    <caption>Whole dish: {f1(result.dish.final_weight_g)} g cooked, {f1(result.dish.serving_weight_g)} g per serving</caption>
                    <thead><tr><th scope="col">Nutrient</th><th scope="col">Per 100 g of dish</th></tr></thead>
                    <tbody>
                      {LABELS.map(([k, label, unit]) => (
                        <tr key={k}><th scope="row">{label}</th><td>{f1(result.dish!.per_100g[k])} {unit}</td></tr>
                      ))}
                    </tbody>
                  </table>
                  {result.dish.warnings.length > 0 && <ul className="limits">{result.dish.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
                </>
              )}

              {result.dish_comparison && (
                <>
                  <h3>Compared with {result.dish_comparison.dish.name}</h3>
                  <table className="totals">
                    <caption>Your recipe per serving vs one typical serving ({result.dish_comparison.dish.serving})</caption>
                    <thead><tr><th scope="col">Nutrient</th><th scope="col">Yours</th><th scope="col">Dish</th><th scope="col">Difference</th></tr></thead>
                    <tbody>
                      {result.dish_comparison.rows.map((r) => (
                        <tr key={r.key}>
                          <th scope="row">{r.label}</th>
                          <td>{f1(r.yours)} {r.unit}</td>
                          <td>{r.dish === null ? "Not available" : `${f1(r.dish)} ${r.unit}`}</td>
                          <td>{r.diff_pct === null ? "n/a" : `${r.diff_pct >= 0 ? "+" : ""}${r.diff_pct.toFixed(0)}%`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <ul className="limits">{result.dish_comparison.notes.map((n) => <li key={n}>{n}</li>)}</ul>
                </>
              )}

              <h3>Where the energy comes from</h3>
              <ul className="contrib">
                {result.ingredients.map((i, idx) => {
                  const lk = lookups[i.input_name];
                  return (
                    <li key={idx}>
                      <div className="line">
                        <span>{i.match?.name ?? i.input_name}
                          {i.match && i.match.verified === false && <span className="tag"> Unverified</span>}
                          {i.adjustment && <span className="tag"> {i.adjustment.consumed_fraction < 1 ? `Cooking adjusted, ${Math.round(i.adjustment.consumed_fraction * 100)}% eaten` : "Cooking adjusted"}</span>}
                          {i.conversion && <span className="hint"> ({i.conversion.from} ≈ {f1(i.conversion.grams)} g)</span>}</span>
                        <span>{i.nutrition ? `${f1(i.nutrition.kcal)} kcal` : "Not counted"}</span>
                      </div>
                      {i.nutrition
                        ? <div className="bar" aria-hidden="true"><span style={{ width: `${(i.nutrition.kcal / maxKcal) * 100}%` }} /></div>
                        : (
                          <div className="why">
                            Excluded: {i.reason}
                            {i.candidates && i.candidates.length > 0 && (
                              <div className="picks">Choose one:{" "}
                                {i.candidates.map((c) => <button key={c.id} type="button" className="ghost small inline" onClick={() => pickFood(i.input_name, c.name)}>{c.name}</button>)}
                              </div>
                            )}
                            {i.suggestions && i.suggestions.length > 0 && (
                              <div className="picks">Did you mean:{" "}
                                {i.suggestions.map((c) => <button key={c.id} type="button" className="ghost small inline" onClick={() => pickFood(i.input_name, c.name)}>{c.name}</button>)}
                              </div>
                            )}
                            {i.status === "unmatched" && !lk?.cand && (
                              <button type="button" className="ghost small" disabled={lk?.loading} onClick={() => onLookup(i.input_name)}>
                                {lk?.loading ? "Looking up…" : "Look up with AI"}
                              </button>
                            )}
                            {lk?.err && <div className="why">{lk.err}</div>}
                            {lk?.cand && (
                              <div className="cand">
                                <strong>Unverified value per 100 g:</strong>{" "}
                                {LABELS.map(([k, l, u]) => `${l} ${f1(lk.cand!.per_100g[k])} ${u}`).join(", ")}.
                                {lk.cand.source_url && <> Source: <a href={lk.cand.source_url} target="_blank" rel="noreferrer">{lk.cand.source_url}</a>.</>}
                                {lk.cand.note && <> {lk.cand.note}</>}
                                <div><button type="button" className="ghost small" onClick={() => acceptLookup(i.input_name, lk.cand!)}>Use this value (unverified)</button></div>
                              </div>
                            )}
                          </div>
                        )}
                    </li>
                  );
                })}
              </ul>

              <h3>Better swaps</h3>
              <button type="button" className="ghost" onClick={onSwaps} disabled={aiBusy !== ""}>{aiBusy === "swaps" ? "Asking AI…" : "Suggest swaps"}</button>
              {aiError && <div role="alert" className="err"><strong>AI problem:</strong> {aiError}</div>}
              {swaps && (swaps.length === 0
                ? <p className="hint">No swaps suggested for this recipe.</p>
                : (
                  <ul className="swaps">
                    {swaps.map((s, idx) => (
                      <li key={idx}>
                        <strong>{s.original} → {s.replacement}</strong> <span className="hint">({s.reason})</span>
                        {s.comparable && s.delta
                          ? <div>At {f1(s.grams ?? 0)} g: {LABELS.map(([k, l, u]) => `${l} ${s.delta![k] >= 0 ? "+" : ""}${f1(s.delta![k])} ${u}`).join(", ")}</div>
                          : <div className="why">{s.note}</div>}
                      </li>
                    ))}
                  </ul>
                ))}

              <ul className="limits">{result.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
              <p className="ver">Data {result.dataset_version} · {result.calculation_version}</p>
            </>
          )}
        </section>
      </main>
    </div>
  );
}
