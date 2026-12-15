"""FastAPI app: the live UI. Uses the exact same Dossier.ask() as make eval."""
import json
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dossier.answer import Dossier, compare
from dossier.common import ROOT, eval_ids, queries

state = {}

@asynccontextmanager
async def lifespan(app):
    async with Dossier() as D:
        state["D"] = D
        yield

app = FastAPI(lifespan=lifespan)

class Ask(BaseModel):
    question: str
    as_of: str | None = None
    mode: str = "dossier"

@app.get("/api/mode")
def mode(): return {"live": True}

@app.post("/api/ask")
async def ask(a: Ask):
    D = state["D"]
    if a.mode == "compare": return await compare(D, a.question, a.as_of)
    return await D.ask(a.question, as_of=a.as_of, mode=a.mode)

@app.get("/api/examples")
def examples():
    q = queries()
    return [{"qid": i, "type": q[i]["question_type"], "query": q[i]["query"]} for i in eval_ids()[:60]]

@app.get("/api/summary")
def summary():
    f = ROOT / "results/summary.json"
    return json.loads(f.read_text()) if f.exists() else JSONResponse({}, 404)

@app.get("/")
def index(): return FileResponse(ROOT / "static/index.html")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
