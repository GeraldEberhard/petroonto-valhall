"""Offline HPC batch extractor for image-based P&ID PDFs/SVGs using local VLM (Ollama)."""

import argparse
import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

import pymupdf
from pydantic import BaseModel, Field
import rdflib
from rdflib.namespace import RDF, RDFS, XSD
import requests
import yaml

from alias_resolver import AliasResolver

PO = rdflib.Namespace("http://example.org/petroonto#")


class PidEdge(BaseModel):
    source_tag: str = Field(..., description="Tag aset asal pada P&ID, mis. 23-KA-9101")
    target_tag: str = Field(..., description="Tag aset tujuan/terhubung pada P&ID")
    note: str = Field(default="", description="Catatan singkat garis/proses")


class PidExtraction(BaseModel):
    tags_found: list[str] = Field(default_factory=list)
    connections: list[PidEdge] = Field(default_factory=list)
    design_notes: list[str] = Field(default_factory=list)


PROMPT_TEMPLATE = """Anda adalah engineer keandalan migas. Baca gambar P&ID ini dan ekstrak dalam JSON:
{{
  "tags_found": ["daftar tag peralatan/instrumen yang terbaca jelas, mis. 23-KA-9101"],
  "connections": [
    {{"source_tag": "tag A", "target_tag": "tag B", "note": "aliran atau koneksi singkat"}}
  ],
  "design_notes": ["catatan tekanan/batas operasi penting jika ada"]
}}
Hanya kembalikan JSON valid sesuai isi gambar. Jangan mengarang tag yang tidak terlihat."""


def render_to_png_b64(path: Path, dpi: int = 120) -> str | None:
    if path.suffix.lower() == ".pdf":
        doc = pymupdf.open(path)
        if len(doc) == 0:
            doc.close()
            return None
        page = doc[0]
        scale = dpi / 72.0
        # Cap max dimension around 2400px so huge A0/A1 P&IDs do not blow up VLM visual tokens
        max_dim = max(page.rect.width, page.rect.height) * scale
        if max_dim > 2400:
            scale = 2400.0 / max(page.rect.width, page.rect.height)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale))
        b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
        doc.close()
        return b64
    if path.suffix.lower() == ".svg":
        text = path.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'data:image/png;base64,([A-Za-z0-9+/=]+)', text)
        return m.group(1) if m else None
    return None


def call_vlm(
    session: requests.Session, ollama_url: str, model: str, img_b64: str, timeout_s: int = 0
) -> PidExtraction | None:
    req_timeout = None if timeout_s <= 0 else timeout_s
    resp = session.post(
        f"{ollama_url}/api/generate",
        json={
            "model": model,
            "prompt": PROMPT_TEMPLATE,
            "images": [img_b64],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.0},
        },
        timeout=req_timeout,
    )
    resp.raise_for_status()
    raw = resp.json().get("response", "{}")
    try:
        return PidExtraction.model_validate_json(raw)
    except Exception:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract P&ID topology using local VLM (HPC).")
    parser.add_argument("--ollama-url", default=None)
    parser.add_argument("--model", default="qwen2.5vl:7b")
    parser.add_argument("--limit", type=int, default=0, help="0 = process all P&ID files")
    parser.add_argument("--dpi", type=int, default=120)
    parser.add_argument("--timeout", type=int, default=0, help="Ollama timeout in seconds (0 = unlimited)")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    cfg = yaml.safe_load((root / "configs" / "site.yaml").read_text(encoding="utf-8"))
    paths = cfg["paths"]
    services = cfg["services"]

    ollama_url = args.ollama_url or services["ollama_url"]
    pid_dir = root / paths["raw_pid_later_dir"]
    aliases_path = root / paths["aliases_csv"]
    out_ttl = root / paths["processed_dir"] / "pid_vlm_raw.ttl"
    quarantine_jsonl = root / paths["processed_dir"] / "pid_vlm_quarantine.jsonl"

    resolver = AliasResolver(aliases_path)
    targets = sorted(pid_dir.glob("*PH-*.pdf"))
    if args.limit > 0:
        targets = targets[: args.limit]

    g = rdflib.Graph()
    g.bind("po", PO)
    g.bind("rdfs", RDFS)
    g.bind("xsd", XSD)
    session = requests.Session()
    extracted_now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    linked_edges = 0
    quarantined = 0

    for idx, pdf_path in enumerate(targets, start=1):
        img_b64 = render_to_png_b64(pdf_path, dpi=args.dpi)
        if not img_b64:
            continue
        print(f"[{idx}/{len(targets)}] Memproses {pdf_path.name} dengan {args.model}...")
        try:
            parsed = call_vlm(session, ollama_url, args.model, img_b64, timeout_s=args.timeout)
        except Exception as exc:
            quarantined += 1
            with quarantine_jsonl.open("a", encoding="utf-8") as qf:
                qf.write(json.dumps({"file": pdf_path.name, "reason": f"request_error: {exc}"}) + "\n")
            print(f"  [SKIP] Error pada {pdf_path.name}: {exc}")
            continue
        if parsed is None:
            quarantined += 1
            with quarantine_jsonl.open("a", encoding="utf-8") as qf:
                qf.write(json.dumps({"file": pdf_path.name, "reason": "invalid_json"}) + "\n")
            continue

        for edge in parsed.connections:
            src_asset, _ = resolver.resolve(edge.source_tag, source_hint=pdf_path.name)
            dst_asset, _ = resolver.resolve(edge.target_tag, source_hint=pdf_path.name)
            if src_asset and dst_asset and src_asset.canonical_code != dst_asset.canonical_code:
                u1 = PO[f"asset_{re.sub(r'[^a-zA-Z0-9]+', '_', src_asset.canonical_code)}"]
                u2 = PO[f"asset_{re.sub(r'[^a-zA-Z0-9]+', '_', dst_asset.canonical_code)}"]
                g.add((u1, PO.connectedTo, u2))
                linked_edges += 1
            else:
                quarantined += 1
                with quarantine_jsonl.open("a", encoding="utf-8") as qf:
                    qf.write(
                        json.dumps(
                            {
                                "file": pdf_path.name,
                                "source_tag": edge.source_tag,
                                "target_tag": edge.target_tag,
                                "note": edge.note,
                                "extracted_at": extracted_now,
                                "reason": "unresolved_asset_pair",
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )

    out_ttl.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=str(out_ttl), format="turtle")
    print(f"Selesai -> connectedTo_edges={linked_edges}, quarantined={quarantined}, output={out_ttl}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
