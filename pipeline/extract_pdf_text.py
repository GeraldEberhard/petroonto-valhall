"""Offline batch PDF text extractor using Ollama (designed for HPC RTX A6000 14B/32B)."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

from pydantic import BaseModel, Field
import pymupdf
import rdflib
from rdflib.namespace import RDF, RDFS, XSD
import requests
import yaml

from alias_resolver import AliasResolver

PO = rdflib.Namespace("http://example.org/petroonto#")


class ExtractedEvent(BaseModel):
    asset_raw: str = Field(description="Kode, nama, atau nomor SAP peralatan pada teks")
    event_date: str | None = Field(default=None, description="Tanggal YYYY-MM-DD jika ada")
    failure_mode: str = Field(description="Bentuk kegagalan yang terjadi")
    cause: str | None = Field(default=None, description="Penyebab kegagalan")
    symptom: str | None = Field(default=None, description="Gejala sebelum gagal")
    component: str | None = Field(default=None, description="Komponen yang diganti/terdampak")
    action: str | None = Field(default=None, description="Tindakan perbaikan")
    snippet: str = Field(description="Kutipan singkat kalimat asli dari PDF")


class PageExtraction(BaseModel):
    events: list[ExtractedEvent] = Field(default_factory=list)


PROMPT_TEMPLATE = """Anda adalah ekstraktor data keandalan peralatan migas (pompa, kompresor, valve).
Dari teks halaman laporan berikut, ekstrak HANYA kejadian kegagalan/perawatan nyata dalam format JSON:
{{
  "events": [
    {{
      "asset_raw": "kode/nama/SAP aset",
      "event_date": "YYYY-MM-DD atau null",
      "failure_mode": "mode kegagalan",
      "cause": "penyebab atau null",
      "symptom": "gejala atau null",
      "component": "komponen diganti atau null",
      "action": "tindakan atau null",
      "snippet": "kutipan kalimat asli maksimal 180 karakter"
    }}
  ]
}}
Jika halaman hanya berisi daftar isi, pengantar, atau definisi umum tanpa kejadian peralatan spesifik, kembalikan {{"events": []}}.
Teks halaman:
{page_text}
"""


def slug(text: str, prefix: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip()).strip("_")
    if not cleaned:
        cleaned = hashlib.md5(text.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}_{cleaned}"


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    cfg = yaml.safe_load((root / "configs" / "site.yaml").read_text(encoding="utf-8"))
    paths = cfg["paths"]
    services = cfg["services"]

    parser = argparse.ArgumentParser(description="Extract FailureEvents from text PDFs.")
    parser.add_argument("--ollama-url", default=services["ollama_url"])
    parser.add_argument("--model", default=services["llm_model"])
    parser.add_argument("--max-pages", type=int, default=0, help="0 = process all pages")
    args = parser.parse_args()

    pdf_dir = root / paths["raw_pdf_text_dir"]
    resolver = AliasResolver(root / paths["aliases_csv"])
    out_ttl = root / paths["processed_dir"] / f"{cfg['site']['id']}_pdf_extracted.ttl"
    quarantine_log = root / paths["processed_dir"] / "pdf_quarantine.jsonl"

    g = rdflib.Graph()
    g.bind("po", PO)
    g.bind("rdfs", RDFS)
    g.bind("xsd", XSD)

    extracted_now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    extracted_count = 0
    quarantine_rows: list[str] = []

    for pdf_path in sorted(pdf_dir.glob("*.pdf")):
        doc = pymupdf.open(pdf_path)
        limit = len(doc) if args.max_pages <= 0 else min(len(doc), args.max_pages)
        for page_num in range(1, limit + 1):
            text = doc[page_num - 1].get_text("text").strip()
            if len(text) < 80:
                continue
            try:
                resp = requests.post(
                    f"{args.ollama_url.rstrip('/')}/api/generate",
                    json={
                        "model": args.model,
                        "prompt": PROMPT_TEMPLATE.format(page_text=text[:3500]),
                        "format": "json",
                        "stream": False,
                        "options": {"temperature": 0.0, "num_predict": 600},
                    },
                    timeout=120,
                )
                resp.raise_for_status()
                parsed = PageExtraction.model_validate_json(resp.json().get("response", "{}"))
            except Exception as ex:
                quarantine_rows.append(
                    json.dumps({"file": pdf_path.name, "page": page_num, "error": str(ex)})
                )
                continue

            for idx, ev in enumerate(parsed.events, start=1):
                asset_obj, _ = resolver.resolve(
                    ev.asset_raw, source_hint=f"{pdf_path.name} hal {page_num}"
                )
                if asset_obj is None:
                    quarantine_rows.append(
                        json.dumps(
                            {
                                "file": pdf_path.name,
                                "page": page_num,
                                "reason": "unresolved_asset",
                                "asset_raw": ev.asset_raw,
                                "snippet": ev.snippet,
                            }
                        )
                    )
                    continue

                ev_id = f"PDF_{hashlib.md5(f'{pdf_path.name}:{page_num}:{idx}'.encode()).hexdigest()[:8]}"
                ev_uri = PO[slug(ev_id, "event")]
                src_uri = PO[slug(ev_id, "src")]
                asset_uri = PO[slug(asset_obj.canonical_code, "asset")]
                mode_uri = PO[slug(ev.failure_mode, "mode")]

                g.add((mode_uri, RDF.type, PO.FailureMode))
                g.add((mode_uri, RDFS.label, rdflib.Literal(ev.failure_mode)))
                g.add((src_uri, RDF.type, PO.SourceRecord))
                g.add((src_uri, PO.sourceFile, rdflib.Literal(pdf_path.name, datatype=XSD.string)))
                g.add((src_uri, PO.sourcePageOrRow, rdflib.Literal(f"halaman {page_num}", datatype=XSD.string)))
                g.add((src_uri, PO.sourceKind, rdflib.Literal("PDF Teks", datatype=XSD.string)))
                g.add((src_uri, PO.rawSnippet, rdflib.Literal(ev.snippet[:300], datatype=XSD.string)))
                g.add((src_uri, PO.extractedAt, rdflib.Literal(extracted_now, datatype=XSD.dateTime)))

                g.add((ev_uri, RDF.type, PO.FailureEvent))
                g.add((ev_uri, PO.eventId, rdflib.Literal(ev_id, datatype=XSD.string)))
                g.add((ev_uri, PO.rawAssetName, rdflib.Literal(ev.asset_raw, datatype=XSD.string)))
                if ev.event_date and re.match(r"^\d{4}-\d{2}-\d{2}$", ev.event_date):
                    g.add((ev_uri, PO.eventDate, rdflib.Literal(ev.event_date, datatype=XSD.date)))
                g.add((ev_uri, PO.hasFailureMode, mode_uri))
                g.add((ev_uri, PO.derivedFrom, src_uri))
                g.add((asset_uri, PO.hasEvent, ev_uri))

                if ev.cause:
                    c_uri = PO[slug(ev.cause, "cause")]
                    g.add((c_uri, RDF.type, PO.Cause))
                    g.add((c_uri, RDFS.label, rdflib.Literal(ev.cause)))
                    g.add((ev_uri, PO.hasCause, c_uri))
                if ev.symptom:
                    s_uri = PO[slug(ev.symptom, "symptom")]
                    g.add((s_uri, RDF.type, PO.Symptom))
                    g.add((s_uri, RDFS.label, rdflib.Literal(ev.symptom)))
                    g.add((ev_uri, PO.hadSymptom, s_uri))
                if ev.action:
                    a_uri = PO[slug(ev.action, "action")]
                    g.add((a_uri, RDF.type, PO.MaintenanceAction))
                    g.add((a_uri, RDFS.label, rdflib.Literal(ev.action)))
                    g.add((ev_uri, PO.resolvedBy, a_uri))

                extracted_count += 1
        doc.close()

    out_ttl.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=str(out_ttl), format="turtle")
    quarantine_log.write_text("\n".join(quarantine_rows), encoding="utf-8")
    resolver.export_unresolved(root / paths["unresolved_aliases_csv"])
    print(
        f"PDF extraction complete -> events={extracted_count}, quarantined={len(quarantine_rows)}, out={out_ttl}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
