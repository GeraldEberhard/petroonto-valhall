"""Three-layer deterministic asset alias resolver with human-review quarantine."""

from dataclasses import dataclass
from pathlib import Path
import csv
import re
from rapidfuzz import fuzz, process


def normalize_token(value: str) -> str:
    """Normalizes punctuation, spaces, and casing without conflating A/B suffixes."""
    return re.sub(r"[^a-z0-9]", "", value.strip().lower())


@dataclass(frozen=True)
class CanonicalAsset:
    canonical_code: str
    asset_name: str
    asset_type: str
    area: str
    sap_number: str
    variants: tuple[str, ...]


class AliasResolver:
    """Resolves raw asset identifiers deterministically and quarantines unknowns."""

    def __init__(self, aliases_csv: Path) -> None:
        self.assets: dict[str, CanonicalAsset] = {}
        self.exact_lookup: dict[str, CanonicalAsset] = {}
        self.norm_lookup: dict[str, CanonicalAsset] = {}
        self.unresolved: dict[str, dict[str, object]] = {}

        with aliases_csv.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                code = (row.get("canonical_code") or "").strip()
                if not code:
                    continue
                variants_raw = (row.get("variants") or "").strip()
                variants = tuple(
                    v.strip() for v in variants_raw.split(";") if v.strip()
                )
                entry = CanonicalAsset(
                    canonical_code=code,
                    asset_name=(row.get("asset_name") or "").strip(),
                    asset_type=(row.get("asset_type") or "Pump").strip(),
                    area=(row.get("area") or "VAL").strip(),
                    sap_number=(row.get("sap_number") or "").strip(),
                    variants=variants,
                )
                self.assets[code] = entry

                keys = [code, entry.asset_name, entry.sap_number, *variants]
                for key in keys:
                    if not key:
                        continue
                    self.exact_lookup[key.lower()] = entry
                    norm = normalize_token(key)
                    if norm and norm not in self.norm_lookup:
                        self.norm_lookup[norm] = entry

        self._candidate_strings = list(self.exact_lookup.keys())

    def resolve(
        self, raw_value: str, source_hint: str = ""
    ) -> tuple[CanonicalAsset | None, str]:
        """Resolves raw_value via Layer 1 exact/normalized match; else quarantines."""
        cleaned = raw_value.strip()
        if not cleaned:
            return None, "empty"

        # Layer 1a: Exact match (case-insensitive) on code, name, SAP, or variants
        hit = self.exact_lookup.get(cleaned.lower())
        if hit:
            return hit, "exact"

        # Layer 1b: Punctuation/space/case-normalized exact match
        norm = normalize_token(cleaned)
        hit = self.norm_lookup.get(norm)
        if hit:
            return hit, "normalized"

        # Layer 2: Quarantine for human review (never auto-merge fuzzy matches)
        self._record_unresolved(cleaned, source_hint)
        return None, "unresolved"

    def _record_unresolved(self, raw_value: str, source_hint: str) -> None:
        if raw_value in self.unresolved:
            self.unresolved[raw_value]["occurrence_count"] = (
                int(self.unresolved[raw_value]["occurrence_count"]) + 1
            )
            return

        suggested_code = ""
        score = 0.0
        if self._candidate_strings:
            match = process.extractOne(
                raw_value.lower(),
                self._candidate_strings,
                scorer=fuzz.WRatio,
            )
            if match:
                matched_key, score, _ = match
                suggested_code = self.exact_lookup[matched_key].canonical_code

        self.unresolved[raw_value] = {
            "raw_value": raw_value,
            "suggested_canonical": suggested_code,
            "similarity_score": round(float(score), 1),
            "occurrence_count": 1,
            "sample_source": source_hint,
            "approved_code": "",
        }

    def export_unresolved(self, out_csv: Path) -> int:
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        rows = sorted(
            self.unresolved.values(),
            key=lambda r: int(r["occurrence_count"]),
            reverse=True,
        )
        fieldnames = [
            "raw_value",
            "suggested_canonical",
            "similarity_score",
            "occurrence_count",
            "sample_source",
            "approved_code",
        ]
        with out_csv.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return len(rows)
