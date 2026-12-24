"""Indexes ISO 14224 text PDF and Valhall tabular FailureEvents into Qdrant."""

from pathlib import Path
import sys
import uuid

import pymupdf
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams
import rdflib
import requests
import yaml


def embed_batch(
    session: requests.Session, ollama_url: str, model: str, texts: list[str]
) -> list[list[float]]:
    resp = session.post(
        f"{ollama_url}/api/embed",
        json={"model": model, "input": texts},
        timeout=180,
    )
    resp.raise_for_status()
    return resp.json()["embeddings"]


def chunk_text(text: str, max_chars: int = 900, overlap: int = 150) -> list[str]:
    clean = " ".join(text.split())
    if len(clean) < 60:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = start + max_chars
        chunk = clean[start:end].strip()
        if len(chunk) >= 60:
            chunks.append(chunk)
        if end >= len(clean):
            break
        start = max(end - overlap, start + 1)
    return chunks


def extract_pdf_records(pdf_dir: Path, doc_type_default: str = "iso_standard") -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    if not pdf_dir.exists():
        return records
    for pdf_path in sorted(pdf_dir.glob("*.pdf")):
        doc = pymupdf.open(pdf_path)
        name_lower = pdf_path.name.lower()
        if "api-" in name_lower or "api_" in name_lower:
            doc_type = "api_standard"
        elif "ph-" in name_lower:
            doc_type = "pid_text"
        else:
            doc_type = doc_type_default
        for page_idx, page in enumerate(doc, start=1):
            page_text = page.get_text("text")
            for chunk_idx, chunk in enumerate(chunk_text(page_text), start=1):
                records.append(
                    {
                        "point_key": f"pdf:{pdf_path.name}:p{page_idx}:c{chunk_idx}",
                        "doc_type": doc_type,
                        "source_record_id": "",
                        "source_file": pdf_path.name,
                        "source_page_or_row": f"halaman {page_idx}",
                        "asset_code": "",
                        "event_id": "",
                        "event_date": "",
                        "text": chunk,
                    }
                )
        doc.close()
    return records


def extract_event_records(raw_ttl_path: Path) -> list[dict[str, str]]:
    g = rdflib.Graph()
    g.parse(str(raw_ttl_path), format="turtle")
    q = """PREFIX po: <http://example.org/petroonto#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?evId ?code ?assetName ?areaName ?evDate ?modeLbl ?causeLbl ?symLbl ?actLbl ?srcUri ?srcFile ?srcRow ?snippet
WHERE {
  ?asset a ?cls ;
         po:assetCode ?code ;
         po:assetName ?assetName ;
         po:inArea ?area ;
         po:hasEvent ?ev .
  ?area po:areaName ?areaName .
  ?ev po:eventId ?evId ;
      po:eventDate ?evDate ;
      po:hasFailureMode ?m ;
      po:hasCause ?c ;
      po:hadSymptom ?s ;
      po:resolvedBy ?a ;
      po:derivedFrom ?srcUri .
  ?m rdfs:label ?modeLbl .
  ?c rdfs:label ?causeLbl .
  ?s rdfs:label ?symLbl .
  ?a rdfs:label ?actLbl .
  ?srcUri po:sourceFile ?srcFile ;
          po:sourcePageOrRow ?srcRow ;
          po:rawSnippet ?snippet .
}"""
    records: list[dict[str, str]] = []
    for row in g.query(q):
        ev_id = str(row.evId)
        code = str(row.code)
        asset_name = str(row.assetName)
        area_name = str(row.areaName)
        ev_date = str(row.evDate)
        mode_lbl = str(row.modeLbl)
        cause_lbl = str(row.causeLbl)
        sym_lbl = str(row.symLbl)
        act_lbl = str(row.actLbl)
        src_uri = str(row.srcUri)
        src_file = str(row.srcFile)
        src_row = str(row.srcRow)
        snippet = str(row.snippet)

        summary = (
            f"Event {ev_id} pada {code} ({asset_name}) di area {area_name} "
            f"tanggal {ev_date}: failure mode {mode_lbl}, penyebab {cause_lbl}, "
            f"gejala {sym_lbl}, tindakan {act_lbl}. Sumber: {snippet}"
        )
        records.append(
            {
                "point_key": f"event:{ev_id}",
                "doc_type": "failure_event",
                "source_record_id": src_uri,
                "source_file": src_file,
                "source_page_or_row": src_row,
                "asset_code": code,
                "event_id": ev_id,
                "event_date": ev_date,
                "text": summary,
            }
        )
    return records


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    cfg = yaml.safe_load((root / "configs" / "site.yaml").read_text(encoding="utf-8"))
    paths = cfg["paths"]
    services = cfg["services"]

    pdf_dir = root / paths["raw_pdf_text_dir"]
    pid_dir = root / paths["raw_pid_later_dir"]
    raw_ttl = root / paths["processed_dir"] / "valhall_tabular_raw.ttl"
    if not raw_ttl.exists():
        raw_ttl = root / paths["processed_dir"] / "valhall_merged.ttl"

    pdf_records = extract_pdf_records(pdf_dir, "iso_standard")
    pid_text_records = extract_pdf_records(pid_dir, "pid_text")
    event_records = extract_event_records(raw_ttl)
    all_records = pdf_records + pid_text_records + event_records
    print(
        f"Prepared records -> iso_chunks={len(pdf_records)}, "
        f"pid_and_api_chunks={len(pid_text_records)}, events={len(event_records)}, total={len(all_records)}"
    )

    if not all_records:
        print("No records to index.")
        return 1

    ollama_url = services["ollama_url"]
    embed_model = services["embed_model"]
    qdrant_url = services["qdrant_url"]
    collection = services["qdrant_collection"]

    session = requests.Session()
    first_vec = embed_batch(session, ollama_url, embed_model, [all_records[0]["text"]])[0]
    dim = len(first_vec)
    print(f"Embedding dimension ({embed_model}): {dim}")

    client = QdrantClient(url=qdrant_url, timeout=60)
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
    )

    batch_size = 32
    for start in range(0, len(all_records), batch_size):
        chunk_recs = all_records[start : start + batch_size]
        vecs = embed_batch(
            session, ollama_url, embed_model, [r["text"] for r in chunk_recs]
        )
        points = [
            PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, rec["point_key"])),
                vector=vec,
                payload=rec,
            )
            for rec, vec in zip(chunk_recs, vecs)
        ]
        client.upsert(collection_name=collection, points=points)
        done = start + len(chunk_recs)
        if done % 320 < batch_size or done == len(all_records):
            print(f"Indexed {done}/{len(all_records)} records...")

    info = client.get_collection(collection)
    print(f"Qdrant collection '{collection}' ready: points_count={info.points_count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
