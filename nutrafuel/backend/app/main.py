import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from . import dishes, matcher
from .calculator import CALC_VERSION, calculate
from .data import load_dataset
from .parser import get_parser
from .ai.routes import provider_name, router as ai_router
from .schemas import AnalyzeRequest, ParseRequest, ParseResponse

load_dotenv()  # reads backend/.env if present; real environment variables win

app = FastAPI(title="NutraFuel API", version="0.1.0")

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


app.include_router(ai_router, prefix="/api/v1/ai")


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "version": app.version, "ai_provider": provider_name(), "dataset_version": load_dataset()["dataset_version"], "calculation_version": CALC_VERSION}


@app.post("/api/v1/recipes/parse", response_model=ParseResponse)
def parse(req: ParseRequest):
    return get_parser().parse(req.text)


@app.post("/api/v1/recipes/analyze")
def analyze(req: AnalyzeRequest):
    result = calculate(load_dataset(), req.servings, [i.model_dump() for i in req.ingredients],
                       [a.model_dump() for a in req.adjustments], [c.model_dump() for c in req.custom_ingredients],
                       req.final_weight_g)
    result["recipe_name"] = req.recipe_name
    if req.compare_dish_id:
        dish = dishes.get_dish(req.compare_dish_id)
        if dish is None:
            raise HTTPException(422, "Unknown dish. Choose one from /api/v1/dishes.")
        result["dish_comparison"] = dishes.compare(result["per_serving"], dish)
    return result


@app.get("/api/v1/dishes")
def list_dishes():
    return {"dishes": dishes.list_dishes(), "notice": dishes.load_dishes()["notice"]}


@app.get("/api/v1/ingredients/search")
def search_ingredients(q: str = Query(min_length=1, max_length=80)):
    return {"results": matcher.search(q, load_dataset())}
