"""FastAPI backend for PetroOnto Valhall (100% local SSE GraphRAG + Fuseki + Qdrant)."""

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import requests
import yaml

from app.cq.templates import FusekiCQRunner, PREFIXES
from app.rag.merger import PetroRagEngine
from app.rag.router import HybridQueryRouter

ROOT = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load((ROOT / "configs" / "site.yaml").read_text(encoding="utf-8"))
SITE = CFG["site"]
PATHS = CFG["paths"]
SERVICES = CFG["services"]
VALID_AREAS: list[str] = CFG.get("domain", {}).get("valid_areas", [])

ROUTER = HybridQueryRouter(
    ollama_url=SERVICES["ollama_url"],
    llm_model=SERVICES["llm_model"],
    aliases_csv=ROOT / PATHS["aliases_csv"],
    valid_areas=VALID_AREAS,
)
CQ_RUNNER = FusekiCQRunner(
    fuseki_url=SERVICES["fuseki_url"],
    dataset=SERVICES["fuseki_dataset"],
)
RAG_ENGINE = PetroRagEngine(
    router=ROUTER,
    cq_runner=CQ_RUNNER,
    qdrant_url=SERVICES["qdrant_url"],
    qdrant_collection=SERVICES["qdrant_collection"],
    ollama_url=SERVICES["ollama_url"],
    llm_model=SERVICES["llm_model"],
    embed_model=SERVICES["embed_model"],
    valid_areas=VALID_AREAS,
)

app = FastAPI(title=SITE["label"], version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        f"http://localhost:{CFG['runtime']['frontend_port']}",
        f"http://127.0.0.1:{CFG['runtime']['frontend_port']}",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    question: str
    resolve_alias: bool = True


class CQRunRequest(BaseModel):
    cq_id: str
    resolve_alias: bool = True
    area: str | None = None
    asset_code: str | None = None


def _sse_format(event_name: str, data: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/api/health")
def health() -> dict[str, Any]:
    triples = 0
    qdrant_points = 0
    try:
        r = requests.post(
            f"{SERVICES['fuseki_url']}/{SERVICES['fuseki_dataset']}/sparql",
            data={"query": "SELECT (COUNT(*) AS ?c) WHERE { ?s ?p ?o }"},
            headers={"Accept": "application/sparql-results+json"},
            timeout=5,
        )
        if r.ok:
            triples = int(r.json()["results"]["bindings"][0]["c"]["value"])
    except Exception:
        pass
    try:
        q = requests.get(
            f"{SERVICES['qdrant_url']}/collections/{SERVICES['qdrant_collection']}",
            timeout=5,
        )
        if q.ok:
            qdrant_points = int(q.json()["result"]["points_count"])
    except Exception:
        pass

    return {
        "status": "ok",
        "site_id": SITE["id"],
        "site_label": SITE["label"],
        "data_badge": SITE["data_badge"],
        "fuseki_triples": triples,
        "qdrant_points": qdrant_points,
        "llm_model": SERVICES["llm_model"],
        "embed_model": SERVICES["embed_model"],
        "valid_areas": VALID_AREAS,
    }


@app.get("/api/graph")
def get_graph(
    asset: str | None = Query(default=None),
    resolve_alias: bool = Query(default=True),
    limit: int = Query(default=15, ge=1, le=50),
) -> dict[str, Any]:
    assets_q = f"""{PREFIXES}
SELECT ?code ?name ?areaName ?sap (COUNT(DISTINCT ?ev) AS ?eventCount)
WHERE {{
  ?a a po:Asset ;
     po:assetCode ?code ;
     po:assetName ?name ;
     po:inArea ?area .
  ?area po:areaName ?areaName .
  OPTIONAL {{ ?a po:sapNumber ?sap . }}
  OPTIONAL {{ ?a po:hasEvent ?ev . }}
}}
GROUP BY ?code ?name ?areaName ?sap
ORDER BY DESC(?eventCount) ?code
"""
    asset_rows = CQ_RUNNER._query(assets_q)
    assets = [
        {
            "code": r["code"],
            "name": r["name"],
            "area": r["areaName"],
            "sap": r.get("sap", ""),
            "event_count": int(r.get("eventCount", "0")),
        }
        for r in asset_rows
    ]

    selected_code = asset
    if not selected_code and assets:
        selected_code = assets[0]["code"]

    events: list[dict[str, str]] = []
    if selected_code:
        ev_q = f"""{PREFIXES}
SELECT ?evId ?rawName ?evDate ?modeLbl ?causeLbl ?symLbl ?actLbl ?srcFile ?srcRow ?snippet
WHERE {{
  ?a a po:Asset ;
     po:assetCode "{selected_code}" ;
     po:hasEvent ?ev .
  ?ev po:eventId ?evId ;
      po:rawAssetName ?rawName ;
      po:eventDate ?evDate ;
      po:hasFailureMode ?m ;
      po:hasCause ?c ;
      po:hadSymptom ?s ;
      po:resolvedBy ?act ;
      po:derivedFrom ?src .
  ?m rdfs:label ?modeLbl .
  ?c rdfs:label ?causeLbl .
  ?s rdfs:label ?symLbl .
  ?act rdfs:label ?actLbl .
  ?src po:sourceFile ?srcFile ;
       po:sourcePageOrRow ?srcRow ;
       po:rawSnippet ?snippet .
}}
ORDER BY DESC(?evDate) ?evId
LIMIT {limit}
"""
        for r in CQ_RUNNER._query(ev_q):
            events.append(
                {
                    "id": r["evId"],
                    "asset": selected_code if resolve_alias else r["rawName"],
                    "raw": r["rawName"],
                    "date": r["evDate"],
                    "mode": r["modeLbl"],
                    "cause": r["causeLbl"],
                    "symptom": r["symLbl"],
                    "action": r["actLbl"],
                    "source_file": r["srcFile"],
                    "source_row": r["srcRow"],
                    "snippet": r["snippet"],
                }
            )

    return {
        "selected_asset": selected_code,
        "resolve_alias": resolve_alias,
        "assets": assets,
        "events": events,
    }


@app.get("/api/cqs")
def list_cqs() -> list[dict[str, str]]:
    return [
        {
            "id": "CQ-03",
            "title": "Peralatan dengan kegagalan berulang",
            "sample_question": "Peralatan mana saja yang mengalami kegagalan berulang dengan failure mode yang sama?",
        },
        {
            "id": "CQ-05",
            "title": "Tren jumlah kegagalan per bulan",
            "sample_question": "Bagaimana tren jumlah kegagalan per bulan pada unit 23 - GAS COMPRESSION AND RE-INJECTION (PH)?",
        },
        {
            "id": "CQ-09",
            "title": "Gejala sebelum kegagalan terjadi",
            "sample_question": "Gejala apa yang paling sering muncul sebelum suatu kegagalan terjadi?",
        },
    ]


@app.post("/api/cq/run")
def run_cq(req: CQRunRequest) -> dict[str, Any]:
    if req.cq_id == "CQ-03":
        res = CQ_RUNNER.run_cq03(
            resolve_alias=req.resolve_alias, asset_code=req.asset_code
        )
    elif req.cq_id == "CQ-05":
        res = CQ_RUNNER.run_cq05(area=req.area, asset_code=req.asset_code)
    else:
        res = CQ_RUNNER.run_cq09(asset_code=req.asset_code)
    return {
        "cq_id": res.cq_id,
        "columns": res.columns,
        "rows": res.rows,
        "sources": res.sources,
        "highlight_ids": res.highlight_ids,
        "sparql_used": res.sparql_used,
    }


@app.post("/api/chat")
def chat_sse(req: ChatRequest) -> StreamingResponse:
    def event_stream():
        for ev_name, payload in RAG_ENGINE.stream_answer(
            req.question, resolve_alias=req.resolve_alias
        ):
            yield _sse_format(ev_name, payload)

    return StreamingResponse(event_stream(), media_type="text/event-stream")
