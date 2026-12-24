"""Generates a 40-row random sample of materialized triples for human quality audit."""

from pathlib import Path
import csv
import random
import sys

import rdflib
import yaml


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    cfg = yaml.safe_load((root / "configs" / "site.yaml").read_text(encoding="utf-8"))
    merged_ttl = root / cfg["paths"]["merged_ttl"]
    out_csv = root / "eval" / "triple_audit.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    g = rdflib.Graph()
    g.parse(str(merged_ttl), format="turtle")

    q = """PREFIX po: <http://example.org/petroonto#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT DISTINCT ?evId ?code ?assetName ?evDate ?modeLbl ?causeLbl ?symLbl ?srcFile ?srcRow ?snippet
WHERE {
  ?asset a po:Asset ;
         po:assetCode ?code ;
         po:assetName ?assetName ;
         po:hasEvent ?ev .
  ?ev po:eventId ?evId ;
      po:eventDate ?evDate ;
      po:hasFailureMode ?m ;
      po:hasCause ?c ;
      po:hadSymptom ?s ;
      po:derivedFrom ?src .
  ?m rdfs:label ?modeLbl .
  ?c rdfs:label ?causeLbl .
  ?s rdfs:label ?symLbl .
  ?src po:sourceFile ?srcFile ;
       po:sourcePageOrRow ?srcRow ;
       po:rawSnippet ?snippet .
}"""
    rows = list(g.query(q))
    random.Random(42).shuffle(rows)
    sample = rows[:40]

    fieldnames = [
        "audit_id",
        "event_id",
        "asset_code",
        "asset_name",
        "event_date",
        "failure_mode",
        "cause",
        "symptom",
        "source_file",
        "source_page_or_row",
        "raw_snippet",
        "status_cocok",
        "catatan_auditor",
    ]

    with out_csv.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for idx, r in enumerate(sample, start=1):
            writer.writerow(
                {
                    "audit_id": f"AUD-{idx:02d}",
                    "event_id": str(r.evId),
                    "asset_code": str(r.code),
                    "asset_name": str(r.assetName),
                    "event_date": str(r.evDate),
                    "failure_mode": str(r.modeLbl),
                    "cause": str(r.causeLbl),
                    "symptom": str(r.symLbl),
                    "source_file": str(r.srcFile),
                    "source_page_or_row": str(r.srcRow),
                    "raw_snippet": str(r.snippet),
                    "status_cocok": "",
                    "catatan_auditor": "",
                }
            )

    print(f"Generated {len(sample)} audit rows at: {out_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
