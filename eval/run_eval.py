"""Runs the 15-question Golden Set evaluation against live Fuseki, Qdrant, and Ollama."""

import json
from pathlib import Path
import sys
import time
import yaml

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.cq.templates import FusekiCQRunner  # noqa: E402
from app.rag.merger import PetroRagEngine  # noqa: E402
from app.rag.router import HybridQueryRouter  # noqa: E402


def main() -> int:
    cfg = yaml.safe_load((ROOT / "configs" / "site.yaml").read_text(encoding="utf-8"))
    services = cfg["services"]
    paths = cfg["paths"]
    valid_areas = cfg.get("domain", {}).get("valid_areas", [])

    router = HybridQueryRouter(
        ollama_url=services["ollama_url"],
        llm_model=services["llm_model"],
        aliases_csv=ROOT / paths["aliases_csv"],
        valid_areas=valid_areas,
    )
    cq_runner = FusekiCQRunner(
        fuseki_url=services["fuseki_url"],
        dataset=services["fuseki_dataset"],
    )
    engine = PetroRagEngine(
        router=router,
        cq_runner=cq_runner,
        qdrant_url=services["qdrant_url"],
        qdrant_collection=services["qdrant_collection"],
        ollama_url=services["ollama_url"],
        llm_model=services["llm_model"],
        embed_model=services["embed_model"],
        valid_areas=valid_areas,
    )

    golden = json.loads((ROOT / "eval" / "golden_set_15.json").read_text(encoding="utf-8"))

    passed = 0
    route_hits = 0
    source_ok = 0
    positive_total = 0
    negative_clean = 0
    negative_total = 0

    lines = [
        "# Laporan Evaluasi Golden Set (15 Pertanyaan) — Valhall",
        "",
        "| ID | Expected CQ | Actual CQ | Found | Expected Found | SourceRecord | Latency (s) | Status |",
        "| --- | --- | --- | --- | --- | ---: | ---: | --- |",
    ]

    for item in golden:
        t0 = time.perf_counter()
        ans = engine.answer(item["question"], resolve_alias=item["resolve_alias"])
        elapsed = time.perf_counter() - t0

        cq_ok = ans.cq_id == item["expected_cq"]
        if cq_ok:
            route_hits += 1

        found_ok = ans.found == item["expect_found"]
        has_source = len(ans.sources) > 0
        if item["expect_found"]:
            positive_total += 1
            if has_source:
                source_ok += 1
            ok = cq_ok and found_ok and has_source
        else:
            negative_total += 1
            no_hallucination = (not ans.found) and ("tidak ditemukan" in ans.answer_text.lower())
            if no_hallucination:
                negative_clean += 1
            ok = cq_ok and no_hallucination

        if ok:
            passed += 1

        status = "LULUS" if ok else "GAGAL"
        lines.append(
            f"| `{item['id']}` | `{item['expected_cq']}` | `{ans.cq_id}` | {ans.found} | {item['expect_found']} | {len(ans.sources)} | {elapsed:.2f} | **{status}** |"
        )
        print(f"{item['id']}: {status} (CQ={ans.cq_id}, found={ans.found}, sources={len(ans.sources)}, {elapsed:.2f}s)")

    lines.extend(
        [
            "",
            "## Ringkasan Metrik",
            f"- **Total Lulus:** {passed} / {len(golden)} ({passed / len(golden) * 100:.1f}%)",
            f"- **Akurasi Routing CQ:** {route_hits} / {len(golden)} ({route_hits / len(golden) * 100:.1f}%)",
            f"- **Kepatuhan SourceRecord (Kasus Positif):** {source_ok} / {positive_total}",
            f"- **Guardrail Anti-Halusinasi (Kasus Negatif):** {negative_clean} / {negative_total}",
        ]
    )

    report_path = ROOT / "eval" / "report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport written to: {report_path}")
    return 0 if passed >= 13 else 1


if __name__ == "__main__":
    sys.exit(main())
