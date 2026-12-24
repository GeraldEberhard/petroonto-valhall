"""Hybrid Intent Router & Slot Extractor (LLM JSON + deterministic alias normalization)."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys

from pydantic import BaseModel, Field
from rapidfuzz import fuzz, process
import requests

PIPELINE_DIR = Path(__file__).resolve().parents[3] / "pipeline"
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from alias_resolver import AliasResolver  # noqa: E402


class ExtractedRoute(BaseModel):
    cq_id: str = Field(description="One of CQ-03, CQ-05, CQ-09, OUT_OF_SCOPE")
    asset_mention: str | None = None
    asset_type: str | None = None
    area_mention: str | None = None
    mode_mention: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    resolve_alias: bool | None = None


@dataclass
class RoutedQuery:
    cq_id: str
    asset_code: str | None
    asset_type: str | None
    area: str | None
    mode: str | None
    date_from: str | None
    date_to: str | None
    resolve_alias: bool
    unknown_asset: str | None = None
    unknown_area: str | None = None
    raw_llm_route: dict | None = None


SYSTEM_PROMPT = """Anda adalah Query Router untuk sistem ontologi pemeliharaan peralatan migas PetroOnto.
Tugas Anda HANYA mengklasifikasikan pertanyaan ke salah satu dari 4 intent dan mengekstrak parameter dalam JSON valid.
DILARANG mengarang data atau menulis query SPARQL.

Daftar intent:
- "CQ-03": Peralatan yang mengalami kegagalan berulang (repeat failure / failure mode sama >= 2 kali), atau cek apakah suatu aset/kode/nomor SAP sering gagal berulang.
- "CQ-05": Tren jumlah kegagalan per bulan / bulanan (monthly failure trend), per unit/area atau rentang tanggal.
- "CQ-09": Gejala (symptom / indikasi awal) yang muncul sebelum suatu kegagalan terjadi.
- "OUT_OF_SCOPE": Pertanyaan di luar ketiga topik di atas (mis. biaya, pengadaan, jadwal shift, cuaca, umum).

Aturan ekstraksi JSON:
{
  "cq_id": "CQ-03 | CQ-05 | CQ-09 | OUT_OF_SCOPE",
  "asset_mention": "kode/nama/SAP aset jika disebut eksplisit, else null",
  "asset_type": "Pump | Compressor | Valve | null",
  "area_mention": "nama unit/area jika disebut eksplisit, else null",
  "mode_mention": "failure mode jika disebut (mis. Rule Violation, Condition Anomaly, Kebocoran seal), else null",
  "date_from": "YYYY-MM-DD jika disebut rentang awal, else null",
  "date_to": "YYYY-MM-DD jika disebut rentang akhir, else null",
  "resolve_alias": false jika user meminta matikan resolusi alias, else null
}
"""

EQUIPMENT_SYNONYMS = {
    "pompa": "Pump",
    "pump": "Pump",
    "kompresor": "Compressor",
    "compressor": "Compressor",
    "valve": "Valve",
    "katup": "Valve",
}


class HybridQueryRouter:
    """Routes Indonesian/English questions to CQ-03/05/09 with deterministic slot normalization."""

    def __init__(
        self,
        ollama_url: str,
        llm_model: str,
        aliases_csv: Path,
        valid_areas: list[str],
    ) -> None:
        self.ollama_url = ollama_url.rstrip("/")
        self.llm_model = llm_model
        self.resolver = AliasResolver(aliases_csv)
        self.valid_areas = valid_areas

    def _clean_null(self, val: str | None) -> str | None:
        if val is None:
            return None
        s = val.strip()
        if not s or s.lower() in {"null", "none", "n/a", "-", "tidak ada"}:
            return None
        return s

    def _call_llm_router(self, question: str) -> ExtractedRoute:
        payload = {
            "model": self.llm_model,
            "system": SYSTEM_PROMPT,
            "prompt": f"Pertanyaan pengguna: {question}",
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.0, "num_predict": 220},
        }
        try:
            resp = requests.post(
                f"{self.ollama_url}/api/generate", json=payload, timeout=45
            )
            resp.raise_for_status()
            raw_json = resp.json().get("response", "{}")
            data = json.loads(raw_json)
            route = ExtractedRoute.model_validate(data)
            route.asset_mention = self._clean_null(route.asset_mention)
            route.asset_type = self._clean_null(route.asset_type)
            route.area_mention = self._clean_null(route.area_mention)
            route.mode_mention = self._clean_null(route.mode_mention)
            route.date_from = self._clean_null(route.date_from)
            route.date_to = self._clean_null(route.date_to)
            if route.cq_id not in {"CQ-03", "CQ-05", "CQ-09", "OUT_OF_SCOPE"}:
                route.cq_id = self._fallback_intent(question)
            return route
        except Exception:
            return ExtractedRoute(cq_id=self._fallback_intent(question))

    def _fallback_intent(self, question: str) -> str:
        q = question.lower()
        if any(k in q for k in ("biaya", "harga", "pengadaan", "anggaran", "gaji")):
            return "OUT_OF_SCOPE"
        if any(k in q for k in ("gejala", "symptom", "indikasi awal", "sebelum gagal", "sebelum kerusakan")):
            return "CQ-09"
        if any(k in q for k in ("tren", "trend", "per bulan", "bulanan", "monthly", "kuartal")):
            return "CQ-05"
        if any(k in q for k in ("berulang", "repeat", "sering gagal", "failure mode sama", "resolusi alias")):
            return "CQ-03"
        return "OUT_OF_SCOPE"

    def _normalize_asset(
        self, mention: str | None, question: str
    ) -> tuple[str | None, str | None]:
        candidates: list[str] = []
        if mention:
            cleaned_m = re.sub(r"^(?:nomor\s+)?sap\s+", "", mention.strip(), flags=re.IGNORECASE)
            candidates.append(cleaned_m)
            candidates.append(mention.strip())
        # Extract explicit tag/SAP tokens from question (excluding ISO dates like 2020-05-01)
        for tag in re.findall(r"\b[A-Z0-9]{1,5}-[A-Z0-9-]{2,}\b", question):
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", tag) and not tag.lower().startswith("area-"):
                candidates.append(tag)
        candidates.extend(re.findall(r"\b\d{6,}\b", question))

        for cand in candidates:
            entry, _ = self.resolver.resolve(cand)
            if entry is not None:
                return entry.canonical_code, None

        generic_words = {
            "semua", "all", "seluruh", "pompa", "pump", "kompresor", "compressor",
            "valve", "katup", "peralatan", "aset", "asset", "mesin", "equipment",
        }
        if mention:
            m_low = mention.strip().lower()
            is_date = bool(re.match(r"^\d{4}-\d{2}-\d{2}$", m_low))
            if m_low not in generic_words and not is_date:
                return None, mention
        explicit_tags = [
            t for t in re.findall(r"\b[A-Z]{1,4}-\d[\w-]*\b", question)
            if not t.lower().startswith("area-")
        ]
        if explicit_tags:
            return None, explicit_tags[0]
        return None, None

    def _normalize_area(
        self, mention: str | None, question: str
    ) -> tuple[str | None, str | None]:
        q_lower = question.lower()
        for va in self.valid_areas:
            if va.lower() in q_lower:
                return va, None

        if not mention:
            m = re.search(r"\b(area-[a-z0-9-]+)\b", question, re.IGNORECASE)
            if m:
                mention = m.group(1)

        if not mention:
            return None, None

        m_clean = re.sub(r"^(?:unit|area)\s+", "", mention.strip(), flags=re.IGNORECASE).strip()
        if m_clean.lower() in {"semua", "all", "seluruh", "seluruh area", "semua area"}:
            return None, None
        if re.match(r"^\d{4}-\d{2}-\d{2}$", m_clean):
            return None, None

        for va in self.valid_areas:
            if va.lower() == m_clean.lower() or m_clean.lower() in va.lower():
                return va, None

        if self.valid_areas:
            best = process.extractOne(
                m_clean.lower(),
                [v.lower() for v in self.valid_areas],
                scorer=fuzz.WRatio,
            )
            if best and best[1] >= 75:
                idx = [v.lower() for v in self.valid_areas].index(best[0])
                return self.valid_areas[idx], None

        return None, m_clean

    def _normalize_asset_type(
        self, llm_type: str | None, question: str
    ) -> str | None:
        if llm_type in {"Pump", "Compressor", "Valve"}:
            return llm_type
        q_lower = question.lower()
        for word, mapped in EQUIPMENT_SYNONYMS.items():
            if re.search(rf"\b{re.escape(word)}\b", q_lower):
                return mapped
        return None

    def route(self, question: str, default_resolve_alias: bool = True) -> RoutedQuery:
        llm_res = self._call_llm_router(question)

        # Deterministic intent override if keywords are unambiguous
        q_lower = question.lower()
        if any(k in q_lower for k in ("biaya", "harga", "pengadaan", "anggaran")):
            llm_res.cq_id = "OUT_OF_SCOPE"
        elif any(k in q_lower for k in ("tren", "per bulan", "bulanan", "monthly")) and llm_res.cq_id != "CQ-05":
            llm_res.cq_id = "CQ-05"
        elif any(k in q_lower for k in ("gejala", "symptom", "indikasi awal")) and llm_res.cq_id != "CQ-09":
            llm_res.cq_id = "CQ-09"
        elif any(k in q_lower for k in ("berulang", "repeat failure")) and llm_res.cq_id != "CQ-03":
            llm_res.cq_id = "CQ-03"

        area, unknown_area = self._normalize_area(llm_res.area_mention, question)
        asset_mention = llm_res.asset_mention
        if area and asset_mention and asset_mention.lower() in area.lower():
            asset_mention = None

        asset_code, unknown_asset = self._normalize_asset(
            asset_mention, question
        )
        asset_type = self._normalize_asset_type(llm_res.asset_type, question)
        if asset_code is not None:
            # Specific asset takes precedence over generic type filter
            asset_type = None

        mode = llm_res.mode_mention
        if mode and mode.lower() in {
            "failure mode",
            "failure mode sama",
            "kegagalan",
            "kerusakan",
            "any",
            "semua",
        }:
            mode = None

        resolve_alias = default_resolve_alias
        if any(
            k in q_lower
            for k in (
                "resolusi alias dimatikan",
                "alias dimatikan",
                "alias off",
                "tanpa alias",
            )
        ):
            resolve_alias = False
        elif any(k in q_lower for k in ("alias on", "resolusi alias aktif")):
            resolve_alias = True

        return RoutedQuery(
            cq_id=llm_res.cq_id,
            asset_code=asset_code,
            asset_type=asset_type,
            area=area,
            mode=mode,
            date_from=llm_res.date_from,
            date_to=llm_res.date_to,
            resolve_alias=resolve_alias,
            unknown_asset=unknown_asset,
            unknown_area=unknown_area,
            raw_llm_route=llm_res.model_dump(),
        )
