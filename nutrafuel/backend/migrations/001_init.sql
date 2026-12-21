-- PostgreSQL 15+ draft schema (not used by the MVP, which runs on bundled JSON).
CREATE TABLE ingredient_reference (
  id TEXT PRIMARY KEY,
  canonical_name TEXT NOT NULL,
  aliases TEXT[] NOT NULL DEFAULT '{}',
  kcal_per_100g NUMERIC NOT NULL,
  protein_g_per_100g NUMERIC NOT NULL,
  carbs_g_per_100g NUMERIC NOT NULL,
  fat_g_per_100g NUMERIC NOT NULL,
  fiber_g_per_100g NUMERIC NOT NULL,
  prep_state TEXT NOT NULL DEFAULT 'raw',
  source TEXT NOT NULL,
  dataset_version TEXT NOT NULL,
  verified BOOLEAN NOT NULL DEFAULT FALSE,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE recipe (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id UUID,
  name TEXT,
  servings INT NOT NULL CHECK (servings > 0),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE recipe_ingredient (
  recipe_id UUID NOT NULL REFERENCES recipe(id) ON DELETE CASCADE,
  position INT NOT NULL,
  ingredient_id TEXT REFERENCES ingredient_reference(id),
  unresolved_text TEXT,
  original_quantity NUMERIC NOT NULL,
  original_unit TEXT NOT NULL,
  grams NUMERIC,
  prep_note TEXT,
  PRIMARY KEY (recipe_id, position)
);
