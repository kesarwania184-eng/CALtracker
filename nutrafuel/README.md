# NutraFuel

AI-assisted nutrition estimator for home-cooked Indian meals.
Trust rule: the backend computes all final totals deterministically from reference data. AI only proposes (parsing, cooking assumptions, unverified web-sourced values, swap ideas).

## Run the backend (no PostgreSQL or AI credentials needed)
    cd nutrafuel/backend
    python -m venv .venv
    pip install -r requirements.txt
    python -m pytest
    python -m uvicorn app.main:app --reload

API docs: http://localhost:8000/docs
Endpoints: POST /api/v1/recipes/parse, POST /api/v1/recipes/analyze, GET /api/v1/ingredients/search?q=, GET /api/v1/health

## Run the frontend (Node.js 20+)
    cd nutrafuel/frontend
    npm install
    npm run dev

Open http://localhost:5173 (it proxies /api to the backend on port 8000).

## AI layer (OpenAI or offline mock)
Copy `backend/.env.example` to `backend/.env`. Set `OPENAI_API_KEY` (and optionally `OPENAI_MODEL`) to use OpenAI.
With no key the offline mock provider is used, so the flow can be tested without one. Never put the key in frontend code.
Endpoints: POST /api/v1/ai/cooking-assumptions, /ai/lookup, /ai/suggest-swaps.
AI proposals are labelled, validated and bounded; `/recipes/analyze` accepts `adjustments` and user-accepted `custom_ingredients` and does all the math.

## Replacing the starter data with your own foods
1. Open `backend/data/foods.csv` in Excel or Google Sheets (it already holds the 15 starter foods as examples).
2. Add one row per food. Columns: `id` (lowercase, underscores), `name`, `aliases` (separated by `;`), `prep` (raw/cooked...), `kcal`, `protein_g`, `carbs_g`, `fat_g`, `fiber_g` (all per 100 g), `unit_grams` (like `tbsp:14;cup:185`, optional) and `source` (required: where the numbers came from).
3. Save as CSV (UTF-8), then from the `backend` folder run:
       python -m tools.import_csv data/foods.csv --version mydata-0.1
4. Fix any errors it lists. Missing values are never filled in automatically. Warnings (odd calories, shared aliases) are worth a look. Your previous `ingredients.json` is saved as `ingredients.json.bak`.
5. Restart the server. The new version shows up in `/api/v1/health` and in results.
Check each source's license and terms before using it publicly.

## Cooking and dish weight (calc-1.2)
- **Retention** (existing): multiplies one ingredient's nutrients, for example vitamin-style losses from boiling.
- **Share eaten** (`consumed_fraction`, 0 to 1): the part of an ingredient that ends up in the dish you eat. Use it for frying oil left in the pan or drained cooking water. Applied to all nutrients of that ingredient after retention.
- **Finished dish weight** (`final_weight_g`, optional): weigh the cooked dish. The result then includes `dish`: per 100 g of dish, serving weight, yield ratio (cooked weight / eaten ingredient weight) and warnings. Per-serving nutrients do not depend on it.
- The AI only proposes retention and share eaten, labelled as assumptions, and the user ticks which to apply. The backend does all the arithmetic.

## Current dataset (user-0.2)
`backend/data/foods.csv` = 15 starter foods + the usable rows of your `food.csv` (per 100 g). Original files are kept in `backend/data/source/`.
Rebuild (from the backend folder):
```
python -m tools.merge_food_csv
python -m tools.merge_ifct
python -m tools.import_csv data/foods.csv --version user-0.2
```
- IFCT 2017 (ICMR-NIN): 494 Indian foods added and 19 older rows replaced with measured values (`data/source/ifct/`, see `SOURCE.md` there). `tools/merge_ifct.py` holds the reviewed everyday-name list (rajma, garlic, jaggery, sooji...). Names shared by several foods (rajma, methi, coriander, lobia) are deliberately ambiguous so the app asks the user. One IFCT row (N001 chicken leg) is not imported because its energy disagrees with its own protein and fat; check the book and add it by hand.
- Still missing from any source: besan, refined/sunflower-blend oil, sugar, tea, garam masala (the existing garam masala row is an unsourced starter value). Use the AI lookup or add them from a licensed source.
- IFCT licence: the npm packages are MIT but the data belongs to ICMR-NIN. Confirm permission before any public launch.
- Tests use a frozen copy (`tests/fixtures/ingredients_test.json`); `tests/test_dataset.py` checks the real dataset.
- `food.csv`: imported (1 row skipped: goat meat has an impossible carbs value). Downloaded from Kaggle; record the dataset title, author and license in the source column, and verify before public use.
- `Data.csv`: NOT imported. Values are per serving with no serving size, so they can't be converted to per 100 g.
- `indian_food_nutrition_dataset.csv`: used as 96 reference dishes (`data/dishes.json`, rebuilt with `python -m tools.import_dishes`), not as ingredients. Fiber is stored as null, never zero. The app can compare a recipe's per-serving numbers with a dish. Two ml-based drinks were skipped.

## Status
- Done: calculation core, alias matching, rule-based parser, API, tests, SQL draft, React + Vite frontend (recipe entry, paste-to-parse, results with coverage).
- Done: AI proposal layer (OpenAI + mock) and its frontend screens (cooking effects, AI lookup for unknown foods, swap suggestions). OpenAI calls are not yet tested against the live API.
- Done: household units (tsp, tbsp, cup, piece) for foods with documented conversions.
- Done: CSV importer (`python -m tools.import_csv`) with validation and provenance.
- Next: fill the dataset from a real, licensed source; swaps for AI-looked-up foods.
- Starter data in backend/data/ingredients.json is illustrative only.

## Live OpenAI check
Copy `backend/.env.example` to `backend/.env`, set `OPENAI_API_KEY` (and `OPENAI_MODEL` if your account needs a different model), then from `backend/`:
```
python -m tools.live_check_openai              # 5 real calls: key/model, deep-fry oil absorption, pressure cook, web lookup, swaps
python -m tools.live_check_openai --skip-lookup
```
It prints PASS/FAIL per check and writes `live_check_report.txt` (no key, no full model text). `.env` is in `.gitignore`.
