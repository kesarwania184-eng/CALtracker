export type Nutrients = { kcal: number; protein_g: number; carbs_g: number; fat_g: number; fiber_g: number };
export type Row = { id: number; name: string; quantity: string; unit: string; prep_note: string };
export type Candidate = { name: string; quantity: number | null; unit: string | null; prep_note: string | null; original: string; issue: string | null };
export type ParseResult = { candidates: Candidate[]; unparsed_lines: string[]; parser: string };
export type AnalyzedRow = {
  input_name: string; grams: number | null; status: string; reason: string | null;
  match: { id: string; name: string; prep: string; source: string; verified: boolean } | null; nutrition: Nutrients | null;
  suggestions?: { id: string; name: string }[];
  candidates?: { id: string; name: string }[];
  conversion?: { from: string; grams: number; basis: string };
  adjustment?: { retention: Partial<Nutrients>; consumed_fraction: number; note: string | null };
};
export type Analysis = {
  recipe_name: string | null; servings: number; ingredients: AnalyzedRow[]; totals: Nutrients; per_serving: Nutrients;
  coverage: { matched: number; total: number; excluded: string[]; complete: boolean };
  dataset_version: string; calculation_version: string; limitations: string[];
  dish_comparison?: DishComparison;
  dish: DishWeight | null;
  energy_split?: { protein_pct: number; carbs_pct: number; fat_pct: number; note: string };
};

export type Proposal = { ingredient: string; retention: Partial<Nutrients>; consumed_fraction: number; note: string };
export type DishWeight = {
  final_weight_g: number; serving_weight_g: number; ingredient_weight_g: number; yield_ratio: number | null;
  per_100g: Nutrients; complete: boolean; warnings: string[];
};
export type LookupCandidate = { name: string; per_100g: Nutrients; source_url: string | null; note: string; verified: boolean };
export type Swap = {
  original: string; replacement: string; reason: string; grams: number | null; comparable: boolean;
  before?: Nutrients; after?: Nutrients; delta?: Nutrients; note?: string;
};
export type CustomIng = { name: string; per_100g: Nutrients; source_url: string | null };

export type DishOption = { id: string; name: string; category: string; serving: string };
export type DishComparison = {
  dish: { id: string; name: string; serving: string; serving_grams: number; source: string };
  rows: { key: string; label: string; unit: string; yours: number; dish: number | null; diff_pct: number | null }[];
  notes: string[];
};
