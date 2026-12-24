"""Deterministic SPARQL 1.1 templates and runner against Apache Jena Fuseki."""

from dataclasses import dataclass
from typing import Any
import requests


PREFIXES = """PREFIX po:   <http://example.org/petroonto#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""


def _esc(val: str) -> str:
    return val.replace("\\", "\\\\").replace('"', '\\"')


@dataclass
class SPARQLResult:
    cq_id: str
    columns: list[str]
    rows: list[dict[str, Any]]
    sources: list[dict[str, str]]
    highlight_ids: list[str]
    sparql_used: str


class FusekiCQRunner:
    """Executes parameterized CQ SPARQL templates against a Fuseki endpoint."""

    def __init__(self, fuseki_url: str, dataset: str) -> None:
        self.endpoint = f"{fuseki_url.rstrip('/')}/{dataset}/sparql"

    def _query(self, sparql: str) -> list[dict[str, Any]]:
        resp = requests.post(
            self.endpoint,
            data={"query": sparql},
            headers={"Accept": "application/sparql-results+json"},
            timeout=20,
        )
        resp.raise_for_status()
        bindings = resp.json().get("results", {}).get("bindings", [])
        out: list[dict[str, Any]] = []
        for b in bindings:
            out.append({k: v.get("value", "") for k, v in b.items()})
        return out

    def run_cq03(
        self,
        resolve_alias: bool = True,
        asset_code: str | None = None,
        asset_type: str | None = None,
        mode: str | None = None,
    ) -> SPARQLResult:
        """CQ-03: Equipment with repeated failures of the same failure mode (>= 2)."""
        cls_uri = f"po:{asset_type}" if asset_type in {"Pump", "Compressor", "Valve"} else "po:Asset"
        filters: list[str] = []
        if asset_code:
            filters.append(f'FILTER (?code = "{_esc(asset_code)}")')
        if mode:
            filters.append(f'FILTER (CONTAINS(LCASE(?modeLabel), LCASE("{_esc(mode)}")))')
        filter_block = "\n  ".join(filters)

        entity_expr = "?code" if resolve_alias else "?rawName"
        entity_var = "?entityKey"

        sparql = f"""{PREFIXES}
SELECT ({entity_expr} AS {entity_var})
       (SAMPLE(?aName) AS ?assetName)
       ?modeLabel
       (COUNT(DISTINCT ?ev) AS ?eventCount)
       (GROUP_CONCAT(DISTINCT ?evId; separator=", ") AS ?eventIds)
       (GROUP_CONCAT(DISTINCT CONCAT(?srcFile, " (", ?srcRow, ")"); separator=" | ") AS ?sourceRefs)
WHERE {{
  ?asset a {cls_uri} ;
         po:assetCode ?code ;
         po:assetName ?aName ;
         po:hasEvent ?ev .
  ?ev po:eventId ?evId ;
      po:rawAssetName ?rawName ;
      po:hasFailureMode ?m ;
      po:derivedFrom ?src .
  ?m rdfs:label ?modeLabel .
  ?src po:sourceFile ?srcFile ;
       po:sourcePageOrRow ?srcRow .
  {filter_block}
}}
GROUP BY {entity_expr} ?modeLabel
HAVING (COUNT(DISTINCT ?ev) >= 2)
ORDER BY DESC(?eventCount) {entity_var}
"""
        raw_rows = self._query(sparql)
        rows: list[dict[str, Any]] = []
        sources: list[dict[str, str]] = []
        highlights: list[str] = []
        seen_src: set[str] = set()

        for r in raw_rows:
            ev_ids = [x.strip() for x in r.get("eventIds", "").split(",") if x.strip()]
            highlights.extend(ev_ids[:15])
            if resolve_alias:
                highlights.append(r["entityKey"])
            rows.append(
                {
                    "entity": r["entityKey"],
                    "asset_name": r.get("assetName", ""),
                    "failure_mode": r["modeLabel"],
                    "count": int(r["eventCount"]),
                    "event_ids": ev_ids,
                }
            )
            for sref in r.get("sourceRefs", "").split(" | "):
                sref = sref.strip()
                if sref and sref not in seen_src:
                    seen_src.add(sref)
                    sources.append({"ref": sref})

        return SPARQLResult(
            cq_id="CQ-03",
            columns=["Entitas Aset", "Nama Mesin", "Failure Mode", "Jumlah Kejadian"],
            rows=rows,
            sources=sources[:10],
            highlight_ids=list(dict.fromkeys(highlights)),
            sparql_used=sparql.strip(),
        )

    def run_cq05(
        self,
        area: str | None = None,
        asset_code: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> SPARQLResult:
        """CQ-05: Monthly failure event trend optionally filtered by area/date/asset."""
        filters: list[str] = []
        if area and area.lower() != "semua":
            filters.append(f'FILTER (CONTAINS(LCASE(?areaName), LCASE("{_esc(area)}")))')
        if asset_code:
            filters.append(f'FILTER (?code = "{_esc(asset_code)}")')
        if date_from:
            filters.append(f'FILTER (?evDate >= "{_esc(date_from)}"^^xsd:date)')
        if date_to:
            filters.append(f'FILTER (?evDate <= "{_esc(date_to)}"^^xsd:date)')
        filter_block = "\n  ".join(filters)

        sparql = f"""{PREFIXES}
SELECT ?month
       (COUNT(DISTINCT ?ev) AS ?eventCount)
       (GROUP_CONCAT(DISTINCT ?code; separator=", ") AS ?assets)
       (GROUP_CONCAT(DISTINCT ?evId; separator=", ") AS ?eventIds)
       (GROUP_CONCAT(DISTINCT CONCAT(?srcFile, " (", ?srcRow, ")"); separator=" | ") AS ?sourceRefs)
WHERE {{
  ?asset a po:Asset ;
         po:assetCode ?code ;
         po:inArea ?area ;
         po:hasEvent ?ev .
  ?area po:areaName ?areaName .
  ?ev po:eventId ?evId ;
      po:eventDate ?evDate ;
      po:derivedFrom ?src .
  ?src po:sourceFile ?srcFile ;
       po:sourcePageOrRow ?srcRow .
  BIND(SUBSTR(STR(?evDate), 1, 7) AS ?month)
  {filter_block}
}}
GROUP BY ?month
ORDER BY ?month
"""
        raw_rows = self._query(sparql)
        rows: list[dict[str, Any]] = []
        sources: list[dict[str, str]] = []
        highlights: list[str] = []
        seen_src: set[str] = set()

        for r in raw_rows:
            ev_ids = [x.strip() for x in r.get("eventIds", "").split(",") if x.strip()]
            asset_list = [x.strip() for x in r.get("assets", "").split(",") if x.strip()]
            highlights.extend(asset_list)
            highlights.extend(ev_ids[:10])
            rows.append(
                {
                    "month": r["month"],
                    "count": int(r["eventCount"]),
                    "assets": r.get("assets", ""),
                    "event_ids": ev_ids,
                }
            )
            for sref in r.get("sourceRefs", "").split(" | "):
                sref = sref.strip()
                if sref and sref not in seen_src:
                    seen_src.add(sref)
                    sources.append({"ref": sref})

        return SPARQLResult(
            cq_id="CQ-05",
            columns=["Bulan", "Jumlah Kejadian", "Aset Terdampak"],
            rows=rows,
            sources=sources[:10],
            highlight_ids=list(dict.fromkeys(highlights)),
            sparql_used=sparql.strip(),
        )

    def run_cq09(
        self,
        asset_code: str | None = None,
        asset_type: str | None = None,
        mode: str | None = None,
    ) -> SPARQLResult:
        """CQ-09: Symptoms occurring prior to / accompanying failure events."""
        cls_uri = f"po:{asset_type}" if asset_type in {"Pump", "Compressor", "Valve"} else "po:Asset"
        filters: list[str] = []
        if asset_code:
            filters.append(f'FILTER (?code = "{_esc(asset_code)}")')
        if mode:
            filters.append(f'FILTER (CONTAINS(LCASE(?modeLabel), LCASE("{_esc(mode)}")))')
        filter_block = "\n  ".join(filters)

        sparql = f"""{PREFIXES}
SELECT ?symptomLabel
       (COUNT(DISTINCT ?ev) AS ?eventCount)
       (GROUP_CONCAT(DISTINCT ?code; separator=", ") AS ?assets)
       (GROUP_CONCAT(DISTINCT ?modeLabel; separator=", ") AS ?modes)
       (GROUP_CONCAT(DISTINCT ?evId; separator=", ") AS ?eventIds)
       (GROUP_CONCAT(DISTINCT CONCAT(?srcFile, " (", ?srcRow, ")"); separator=" | ") AS ?sourceRefs)
WHERE {{
  ?asset a {cls_uri} ;
         po:assetCode ?code ;
         po:hasEvent ?ev .
  ?ev po:eventId ?evId ;
      po:hasFailureMode ?m ;
      po:hadSymptom ?s ;
      po:derivedFrom ?src .
  ?m rdfs:label ?modeLabel .
  ?s rdfs:label ?symptomLabel .
  ?src po:sourceFile ?srcFile ;
       po:sourcePageOrRow ?srcRow .
  {filter_block}
}}
GROUP BY ?symptomLabel
ORDER BY DESC(?eventCount)
"""
        raw_rows = self._query(sparql)
        rows: list[dict[str, Any]] = []
        sources: list[dict[str, str]] = []
        highlights: list[str] = []
        seen_src: set[str] = set()

        for r in raw_rows:
            ev_ids = [x.strip() for x in r.get("eventIds", "").split(",") if x.strip()]
            asset_list = [x.strip() for x in r.get("assets", "").split(",") if x.strip()]
            highlights.extend(asset_list)
            highlights.extend(ev_ids[:10])
            rows.append(
                {
                    "symptom": r["symptomLabel"],
                    "count": int(r["eventCount"]),
                    "assets": r.get("assets", ""),
                    "modes": r.get("modes", ""),
                    "event_ids": ev_ids,
                }
            )
            for sref in r.get("sourceRefs", "").split(" | "):
                sref = sref.strip()
                if sref and sref not in seen_src:
                    seen_src.add(sref)
                    sources.append({"ref": sref})

        return SPARQLResult(
            cq_id="CQ-09",
            columns=["Gejala", "Jumlah Kejadian", "Aset", "Failure Mode"],
            rows=rows,
            sources=sources[:10],
            highlight_ids=list(dict.fromkeys(highlights)),
            sparql_used=sparql.strip(),
        )
