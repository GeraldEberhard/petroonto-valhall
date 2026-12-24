"""Context Merger (Fuseki + Qdrant) and Grounded Answer Synthesizer with Guardrail."""

from dataclasses import dataclass
import json
from typing import Any, Iterator
from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue
import requests

from app.cq.templates import FusekiCQRunner, SPARQLResult
from app.rag.router import HybridQueryRouter, RoutedQuery


@dataclass
class RagAnswer:
    found: bool
    cq_id: str
    answer_text: str
    table_columns: list[str]
    table_rows: list[dict[str, Any]]
    sources: list[dict[str, str]]
    vector_contexts: list[dict[str, str]]
    highlight_ids: list[str]
    sparql_used: str
    routed: RoutedQuery


class PetroRagEngine:
    """Orchestrates Hybrid GraphRAG: Router -> Fuseki + Qdrant -> Merger -> Guardrail/LLM."""

    def __init__(
        self,
        router: HybridQueryRouter,
        cq_runner: FusekiCQRunner,
        qdrant_url: str,
        qdrant_collection: str,
        ollama_url: str,
        llm_model: str,
        embed_model: str,
        valid_areas: list[str],
    ) -> None:
        self.router = router
        self.cq_runner = cq_runner
        self.qdrant = QdrantClient(url=qdrant_url, timeout=30)
        self.collection = qdrant_collection
        self.ollama_url = ollama_url.rstrip("/")
        self.llm_model = llm_model
        self.embed_model = embed_model
        self.valid_areas = valid_areas

    def _search_vector_context(
        self, question: str, asset_code: str | None = None, limit: int = 3
    ) -> list[dict[str, str]]:
        try:
            emb_resp = requests.post(
                f"{self.ollama_url}/api/embeddings",
                json={"model": self.embed_model, "prompt": question},
                timeout=30,
            )
            emb_resp.raise_for_status()
            vec = emb_resp.json()["embedding"]

            q_filter = None
            if asset_code:
                q_filter = Filter(
                    must=[
                        FieldCondition(
                            key="asset_code", match=MatchValue(value=asset_code)
                        )
                    ]
                )

            hits = self.qdrant.query_points(
                collection_name=self.collection,
                query=vec,
                query_filter=q_filter,
                limit=limit,
            ).points

            contexts: list[dict[str, str]] = []
            for h in hits:
                p = h.payload or {}
                contexts.append(
                    {
                        "doc_type": str(p.get("doc_type", "")),
                        "source_file": str(p.get("source_file", "")),
                        "source_page_or_row": str(p.get("source_page_or_row", "")),
                        "text": str(p.get("text", ""))[:320],
                        "score": f"{h.score:.3f}",
                    }
                )
            return contexts
        except Exception:
            return []

    def _not_found_response(self, routed: RoutedQuery, reason: str) -> RagAnswer:
        sample_assets = ", ".join(list(self.router.resolver.assets.keys())[:5])
        areas_str = ", ".join(self.valid_areas) if self.valid_areas else "—"
        if routed.cq_id == "OUT_OF_SCOPE":
            msg = (
                "Tidak ditemukan: pertanyaan tersebut berada di luar cakupan data ontologi "
                "saat ini.\n\nLangkah konkret berikutnya:\n"
                "1. Ajukan pertanyaan terkait 3 fokus MVP: kegagalan berulang (CQ-03), "
                "tren kegagalan bulanan per area (CQ-05), atau gejala sebelum gagal (CQ-09).\n"
                f"2. Contoh aset terdaftar: {sample_assets}.\n"
                f"3. Contoh area terdaftar: {areas_str}."
            )
        else:
            msg = (
                f"Tidak ditemukan data yang cocok di Knowledge Graph ({reason}).\n\n"
                "Langkah konkret berikutnya:\n"
                f"1. Periksa kembali penulisan kode/nama aset (contoh terdaftar: {sample_assets}) "
                f"atau area valid ({areas_str}).\n"
                "2. Coba ubah rentang tanggal (data Valhall tersedia pada Mei–Desember 2020) "
                "atau periksa apakah entitas terkait masih berada di daftar review unresolved_aliases.csv.\n"
                "3. Coba nyalakan/matikan toggle 'Resolusi alias' untuk melihat apakah data terpecah di nama mentah."
            )
        return RagAnswer(
            found=False,
            cq_id=routed.cq_id,
            answer_text=msg,
            table_columns=[],
            table_rows=[],
            sources=[],
            vector_contexts=[],
            highlight_ids=[],
            sparql_used="",
            routed=routed,
        )

    def _synthesize(
        self,
        question: str,
        sparql_res: SPARQLResult,
        vector_contexts: list[dict[str, str]],
    ) -> str:
        facts_compact = [
            {
                k: (v[:3] if k == "event_ids" and isinstance(v, list) else v)
                for k, v in row.items()
            }
            for row in sparql_res.rows[:8]
        ]
        sources_txt = "; ".join(s["ref"] for s in sparql_res.sources[:5])
        vec_txt = "\n".join(
            f"- [{v['source_file']} {v['source_page_or_row']}] {v['text'][:200]}"
            for v in vector_contexts[:2]
        )

        prompt = (
            "Jawab pertanyaan pengguna secara ringkas dan akurat dalam bahasa Indonesia HANYA berdasarkan FAKTA SPARQL berikut.\n"
            "Aturan ketat:\n"
            "1. Sebutkan angka jumlah kejadian, bulan/tanggal, nama aset, failure mode, atau gejala persis seperti di FAKTA SPARQL.\n"
            "2. WAJIB sebutkan minimal satu sumber dari SUMBER (SourceRecord).\n"
            "3. Abaikan konteks tambahan jika tidak relevan dengan angka di FAKTA SPARQL. Jangan mengarang.\n\n"
            f"Pertanyaan: {question}\n"
            f"CQ Terpilih: {sparql_res.cq_id}\n"
            f"FAKTA SPARQL ({len(sparql_res.rows)} baris):\n{facts_compact}\n"
            f"SUMBER (SourceRecord): {sources_txt}\n"
            f"KONTEKS PENDUKUNG (opsional):\n{vec_txt}\n\n"
            "Jawaban ringkas:"
        )
        try:
            resp = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.llm_model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": 360},
                },
                timeout=60,
            )
            resp.raise_for_status()
            text = resp.json().get("response", "").strip()
            if text:
                return text
        except Exception:
            pass

        # Deterministic fallback summary if LLM times out
        return (
            f"Ditemukan {len(sparql_res.rows)} hasil untuk {sparql_res.cq_id}. "
            f"Sumber: {sources_txt}."
        )

    def answer(self, question: str, resolve_alias: bool = True) -> RagAnswer:
        routed = self.router.route(question, default_resolve_alias=resolve_alias)

        if routed.cq_id == "OUT_OF_SCOPE":
            return self._not_found_response(routed, "pertanyaan di luar cakupan MVP")
        if routed.unknown_asset:
            return self._not_found_response(
                routed, f"aset '{routed.unknown_asset}' tidak terdaftar di ontologi"
            )
        if routed.unknown_area:
            return self._not_found_response(
                routed, f"area '{routed.unknown_area}' tidak ditemukan di ontologi"
            )

        if routed.cq_id == "CQ-03":
            sparql_res = self.cq_runner.run_cq03(
                resolve_alias=routed.resolve_alias,
                asset_code=routed.asset_code,
                asset_type=routed.asset_type,
                mode=routed.mode,
            )
        elif routed.cq_id == "CQ-05":
            sparql_res = self.cq_runner.run_cq05(
                area=routed.area,
                asset_code=routed.asset_code,
                date_from=routed.date_from,
                date_to=routed.date_to,
            )
        else:
            sparql_res = self.cq_runner.run_cq09(
                asset_code=routed.asset_code,
                asset_type=routed.asset_type,
                mode=routed.mode,
            )

        if not sparql_res.rows:
            return self._not_found_response(
                routed, f"query {routed.cq_id} mengembalikan 0 hasil"
            )

        vec_contexts = self._search_vector_context(
            question, asset_code=routed.asset_code, limit=3
        )
        answer_text = self._synthesize(question, sparql_res, vec_contexts)

        return RagAnswer(
            found=True,
            cq_id=sparql_res.cq_id,
            answer_text=answer_text,
            table_columns=sparql_res.columns,
            table_rows=sparql_res.rows,
            sources=sparql_res.sources,
            vector_contexts=vec_contexts,
            highlight_ids=sparql_res.highlight_ids,
            sparql_used=sparql_res.sparql_used,
            routed=routed,
        )

    def stream_answer(
        self, question: str, resolve_alias: bool = True
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        """Yields (event_name, payload_dict) tuples for SSE streaming."""
        routed = self.router.route(question, default_resolve_alias=resolve_alias)
        yield (
            "meta",
            {
                "cq_id": routed.cq_id,
                "asset_code": routed.asset_code,
                "area": routed.area,
                "resolve_alias": routed.resolve_alias,
            },
        )

        if routed.cq_id == "OUT_OF_SCOPE":
            nf = self._not_found_response(routed, "pertanyaan di luar cakupan MVP")
            yield ("facts", {"found": False, "columns": [], "rows": [], "sources": [], "vector_contexts": [], "highlight_ids": [], "sparql_used": ""})
            yield ("token", {"text": nf.answer_text})
            yield ("done", {"found": False})
            return

        if routed.unknown_asset:
            nf = self._not_found_response(routed, f"aset '{routed.unknown_asset}' tidak terdaftar di ontologi")
            yield ("facts", {"found": False, "columns": [], "rows": [], "sources": [], "vector_contexts": [], "highlight_ids": [], "sparql_used": ""})
            yield ("token", {"text": nf.answer_text})
            yield ("done", {"found": False})
            return

        if routed.unknown_area:
            nf = self._not_found_response(routed, f"area '{routed.unknown_area}' tidak ditemukan di ontologi")
            yield ("facts", {"found": False, "columns": [], "rows": [], "sources": [], "vector_contexts": [], "highlight_ids": [], "sparql_used": ""})
            yield ("token", {"text": nf.answer_text})
            yield ("done", {"found": False})
            return

        if routed.cq_id == "CQ-03":
            sparql_res = self.cq_runner.run_cq03(
                resolve_alias=routed.resolve_alias,
                asset_code=routed.asset_code,
                asset_type=routed.asset_type,
                mode=routed.mode,
            )
        elif routed.cq_id == "CQ-05":
            sparql_res = self.cq_runner.run_cq05(
                area=routed.area,
                asset_code=routed.asset_code,
                date_from=routed.date_from,
                date_to=routed.date_to,
            )
        else:
            sparql_res = self.cq_runner.run_cq09(
                asset_code=routed.asset_code,
                asset_type=routed.asset_type,
                mode=routed.mode,
            )

        if not sparql_res.rows:
            nf = self._not_found_response(routed, f"query {routed.cq_id} mengembalikan 0 hasil")
            yield ("facts", {"found": False, "columns": [], "rows": [], "sources": [], "vector_contexts": [], "highlight_ids": [], "sparql_used": sparql_res.sparql_used})
            yield ("token", {"text": nf.answer_text})
            yield ("done", {"found": False})
            return

        vec_contexts = self._search_vector_context(
            question, asset_code=routed.asset_code, limit=3
        )
        yield (
            "facts",
            {
                "found": True,
                "cq_id": sparql_res.cq_id,
                "columns": sparql_res.columns,
                "rows": sparql_res.rows,
                "sources": sparql_res.sources,
                "vector_contexts": vec_contexts,
                "highlight_ids": sparql_res.highlight_ids,
                "sparql_used": sparql_res.sparql_used,
            },
        )

        facts_compact = [
            {
                k: (v[:3] if k == "event_ids" and isinstance(v, list) else v)
                for k, v in row.items()
            }
            for row in sparql_res.rows[:8]
        ]
        sources_txt = "; ".join(s["ref"] for s in sparql_res.sources[:5])
        vec_txt = "\n".join(
            f"- [{v['source_file']} {v['source_page_or_row']}] {v['text'][:200]}"
            for v in vec_contexts[:2]
        )
        prompt = (
            "Jawab pertanyaan pengguna secara ringkas dan akurat dalam bahasa Indonesia HANYA berdasarkan FAKTA SPARQL berikut.\n"
            "Aturan ketat:\n"
            "1. Sebutkan angka jumlah kejadian, bulan/tanggal, nama aset, failure mode, atau gejala persis seperti di FAKTA SPARQL.\n"
            "2. WAJIB sebutkan minimal satu sumber dari SUMBER (SourceRecord).\n"
            "3. Abaikan konteks tambahan jika tidak relevan dengan angka di FAKTA SPARQL. Jangan mengarang.\n\n"
            f"Pertanyaan: {question}\n"
            f"CQ Terpilih: {sparql_res.cq_id}\n"
            f"FAKTA SPARQL ({len(sparql_res.rows)} baris):\n{facts_compact}\n"
            f"SUMBER (SourceRecord): {sources_txt}\n"
            f"KONTEKS PENDUKUNG (opsional):\n{vec_txt}\n\n"
            "Jawaban ringkas:"
        )

        try:
            with requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.llm_model,
                    "prompt": prompt,
                    "stream": True,
                    "options": {"temperature": 0.1, "num_predict": 360},
                },
                stream=True,
                timeout=90,
            ) as resp:
                resp.raise_for_status()
                for raw_line in resp.iter_lines(decode_unicode=True):
                    if not raw_line:
                        continue
                    chunk = json.loads(raw_line)
                    tok = chunk.get("response", "")
                    if tok:
                        yield ("token", {"text": tok})
                    if chunk.get("done"):
                        break
        except Exception:
            yield (
                "token",
                {
                    "text": f"Ditemukan {len(sparql_res.rows)} hasil untuk {sparql_res.cq_id}. Sumber: {sources_txt}."
                },
            )

        yield ("done", {"found": True})
