import os

os.environ["AI_PROVIDER"] = "mock"
# Tests use a frozen dataset so editing the real data never breaks them.
os.environ["NUTRAFUEL_DATA_PATH"] = os.path.join(os.path.dirname(__file__), "fixtures", "ingredients_test.json")
