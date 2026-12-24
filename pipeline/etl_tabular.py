"""Deterministic ETL for Valhall tabular CSVs -> materialized & SHACL-validated RDF."""

import argparse
from datetime import datetime, timezone
from pathlib import Path
import ast
import hashlib
import re
import sys

import owlrl
import pandas as pd
import rdflib
from rdflib.namespace import RDF, RDFS, XSD
import requests
import yaml

from alias_resolver import AliasResolver, CanonicalAsset
from validate_shacl import validate_graph

PO = rdflib.Namespace("http://example.org/petroonto#")

CLASS_MAP = {
    "Pump": PO.Pump,
    "Compressor": PO.Compressor,
    "Valve": PO.Valve,
}


def slugify(text: str, prefix: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip()).strip("_")
    if not cleaned:
        cleaned = hashlib.md5(text.encode("utf-8")).hexdigest()[:8]
    return f"{prefix}_{cleaned}"


def parse_asset_ids(raw: object) -> list[str]:
    if pd.isna(raw):
        return []
    s = str(raw).strip()
    if not s:
        return []
    try:
        parsed = ast.literal_eval(s)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except Exception:
        pass
    return [s]


def normalize_cognite_id(val: object) -> str:
    if pd.isna(val):
        return ""
    s = str(val).strip()
    if s.endswith(",00"):
        s = s[:-3]
    return s.replace(",", ".")


def epoch_ms_to_iso_date(val: object) -> str:
    num = pd.to_numeric(val, errors="coerce")
    if pd.isna(num) or num <= 0:
        return "2020-01-01"
    dt = datetime.fromtimestamp(float(num) / 1000.0, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d")


def map_event_semantics(
    ev_type: str, subtype: str, description: str
) -> tuple[str, str, str, str]:
    """Maps Valhall event attributes into (mode, cause, symptom, action)."""
    t = ev_type.strip()
    st = subtype.strip()
    desc = description.strip()

    if t == "RULE_BROKEN":
        mode = "Rule Violation (RTEST)" if "RTEST" in desc else "Rule Violation"
        cause = f"Rule {st}" if st else "Operational Threshold Exceeded"
        symptom = "Sensor Threshold Triggered"
        action = "Review Rule & Sensor Condition"
        return mode, cause, symptom, action

    if t == "Condition":
        return (
            "Condition Anomaly",
            "Condition Monitoring Alert",
            "Abnormal Equipment Condition",
            "Inspect Equipment Condition",
        )

    return (
        t or "Unknown Event",
        st or "Unspecified Cause",
        desc or "Alert Reported",
        "Investigate Event",
    )


def add_canonical_asset(
    g: rdflib.Graph, asset: CanonicalAsset, area_uris: dict[str, rdflib.URIRef]
) -> rdflib.URIRef:
    asset_uri = PO[slugify(asset.canonical_code, "asset")]
    cls = CLASS_MAP.get(asset.asset_type, PO.RotatingEquipment)
    g.add((asset_uri, RDF.type, cls))
    g.add((asset_uri, PO.assetCode, rdflib.Literal(asset.canonical_code, datatype=XSD.string)))
    g.add((asset_uri, PO.assetName, rdflib.Literal(asset.asset_name, datatype=XSD.string)))
    g.add((asset_uri, RDFS.label, rdflib.Literal(f"{asset.canonical_code} - {asset.asset_name}")))
    if asset.sap_number:
        g.add((asset_uri, PO.sapNumber, rdflib.Literal(asset.sap_number, datatype=XSD.string)))
        g.add((asset_uri, PO.alias, rdflib.Literal(asset.sap_number, datatype=XSD.string)))
    for v in asset.variants:
        g.add((asset_uri, PO.alias, rdflib.Literal(v, datatype=XSD.string)))

    area_uri = area_uris.get(asset.area)
    if area_uri is None:
        area_uri = PO[slugify(asset.area, "area")]
        g.add((area_uri, RDF.type, PO.Area))
        g.add((area_uri, PO.areaName, rdflib.Literal(asset.area, datatype=XSD.string)))
        g.add((area_uri, RDFS.label, rdflib.Literal(asset.area)))
        area_uris[asset.area] = area_uri

    g.add((asset_uri, PO.inArea, area_uri))
    return asset_uri


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Valhall tabular ETL pipeline.")
    parser.add_argument(
        "--skip-upload",
        action="store_true",
        help="Generate and validate TTL without uploading to Fuseki.",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    cfg = yaml.safe_load((root / "configs" / "site.yaml").read_text(encoding="utf-8"))
    paths = cfg["paths"]
    services = cfg["services"]

    aliases_path = root / paths["aliases_csv"]
    assets_csv = root / paths["raw_tabular_dir"] / "assets.csv"
    events_csv = root / paths["raw_tabular_dir"] / "events.csv"
    schema_ttl = root / paths["schema_ttl"]
    shacl_ttl = root / paths["shacl_ttl"]
    unresolved_csv = root / paths["unresolved_aliases_csv"]
    raw_out_ttl = root / paths["processed_dir"] / "valhall_tabular_raw.ttl"
    merged_out_ttl = root / paths["merged_ttl"]

    resolver = AliasResolver(aliases_path)

    # Load assets.csv lookup to enrich unresolved hints with human names
    assets_df = pd.read_csv(assets_csv, sep=";", encoding="utf-8-sig")
    raw_asset_names: dict[str, str] = {}
    for _, row in assets_df.iterrows():
        cid = normalize_cognite_id(row.get("id"))
        if cid:
            raw_asset_names[cid] = str(row.get("name") or cid).strip()

    events_df = pd.read_csv(events_csv, sep=",", encoding="utf-8-sig", low_memory=False)

    g = rdflib.Graph()
    g.bind("po", PO)
    g.bind("rdfs", RDFS)
    g.bind("xsd", XSD)

    area_uris: dict[str, rdflib.URIRef] = {}
    asset_uris: dict[str, rdflib.URIRef] = {}
    for code, entry in resolver.assets.items():
        asset_uris[code] = add_canonical_asset(g, entry, area_uris)

    extracted_now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    skipped_masked = 0
    skipped_unresolved = 0
    loaded_events = 0

    for row_idx, row in events_df.iterrows():
        ev_type = "" if pd.isna(row.get("type")) else str(row.get("type")).strip()
        if ev_type in ("***", "***.***", ""):
            skipped_masked += 1
            continue

        ev_id = str(row.get("id") or f"row_{row_idx + 2}").strip()
        subtype = "" if pd.isna(row.get("subtype")) else str(row.get("subtype")).strip()
        description = "" if pd.isna(row.get("description")) else str(row.get("description")).strip()
        raw_ids = parse_asset_ids(row.get("assetIds"))

        resolved_assets: list[tuple[CanonicalAsset, str]] = []
        for raw_id in raw_ids:
            lookup_key = raw_asset_names.get(raw_id, raw_id)
            asset_obj, method = resolver.resolve(
                raw_id, source_hint=f"events.csv baris {row_idx + 2} ({lookup_key})"
            )
            if asset_obj is None and lookup_key != raw_id:
                asset_obj, method = resolver.resolve(
                    lookup_key, source_hint=f"events.csv baris {row_idx + 2}"
                )
            if asset_obj is not None:
                resolved_assets.append((asset_obj, raw_id))

        if not resolved_assets:
            skipped_unresolved += 1
            continue

        mode_lbl, cause_lbl, symptom_lbl, action_lbl = map_event_semantics(
            ev_type, subtype, description
        )
        ev_date = epoch_ms_to_iso_date(row.get("createdTime"))

        ev_uri = PO[slugify(ev_id, "event")]
        mode_uri = PO[slugify(mode_lbl, "mode")]
        cause_uri = PO[slugify(cause_lbl, "cause")]
        sym_uri = PO[slugify(symptom_lbl, "symptom")]
        act_uri = PO[slugify(action_lbl, "action")]
        src_uri = PO[slugify(ev_id, "src")]

        g.add((mode_uri, RDF.type, PO.FailureMode))
        g.add((mode_uri, RDFS.label, rdflib.Literal(mode_lbl)))
        g.add((cause_uri, RDF.type, PO.Cause))
        g.add((cause_uri, RDFS.label, rdflib.Literal(cause_lbl)))
        g.add((sym_uri, RDF.type, PO.Symptom))
        g.add((sym_uri, RDFS.label, rdflib.Literal(symptom_lbl)))
        g.add((act_uri, RDF.type, PO.MaintenanceAction))
        g.add((act_uri, RDFS.label, rdflib.Literal(action_lbl)))

        snippet = (
            f"type={ev_type}; subtype={subtype or '-'}; "
            f"desc={description or '-'}; assetIds={raw_ids}"
        )
        g.add((src_uri, RDF.type, PO.SourceRecord))
        g.add((src_uri, PO.sourceFile, rdflib.Literal("events.csv", datatype=XSD.string)))
        g.add((src_uri, PO.sourcePageOrRow, rdflib.Literal(f"baris {row_idx + 2}", datatype=XSD.string)))
        g.add((src_uri, PO.sourceKind, rdflib.Literal("Tabular Event Log", datatype=XSD.string)))
        g.add((src_uri, PO.rawSnippet, rdflib.Literal(snippet, datatype=XSD.string)))
        g.add((src_uri, PO.extractedAt, rdflib.Literal(extracted_now, datatype=XSD.dateTime)))

        g.add((ev_uri, RDF.type, PO.FailureEvent))
        g.add((ev_uri, PO.eventId, rdflib.Literal(ev_id, datatype=XSD.string)))
        g.add((ev_uri, PO.rawAssetName, rdflib.Literal(resolved_assets[0][1], datatype=XSD.string)))
        g.add((ev_uri, PO.eventDate, rdflib.Literal(ev_date, datatype=XSD.date)))
        g.add((ev_uri, PO.hasFailureMode, mode_uri))
        g.add((ev_uri, PO.hasCause, cause_uri))
        g.add((ev_uri, PO.hadSymptom, sym_uri))
        g.add((ev_uri, PO.resolvedBy, act_uri))
        g.add((ev_uri, PO.derivedFrom, src_uri))

        for asset_obj, _ in resolved_assets:
            g.add((asset_uris[asset_obj.canonical_code], PO.hasEvent, ev_uri))

        loaded_events += 1

    # Link canonical assets to P&ID documents from files_index.csv
    files_index_csv = assets_csv.parent / "files_index.csv"
    pid_links = 0
    if files_index_csv.exists():
        files_df = pd.read_csv(files_index_csv, sep=",", encoding="utf-8-sig", low_memory=False)
        for row_idx, row in files_df.iterrows():
            doc_id = normalize_cognite_id(row.get("id"))
            doc_name = "" if pd.isna(row.get("name")) else str(row.get("name")).strip()
            if not doc_id or not doc_name:
                continue
            raw_ids = parse_asset_ids(row.get("assetIds"))
            matched_assets: list[CanonicalAsset] = []
            for raw_id in raw_ids:
                asset_obj, _ = resolver.resolve(raw_id, source_hint=f"files_index.csv baris {row_idx + 2}")
                if asset_obj is not None:
                    matched_assets.append(asset_obj)
            if not matched_assets:
                continue
            doc_uri = PO[slugify(f"{doc_id}_{doc_name}", "pid")]
            src_uri = PO[slugify(f"file_{doc_id}", "src")]
            g.add((doc_uri, RDF.type, PO.PIDDocument))
            g.add((doc_uri, RDFS.label, rdflib.Literal(doc_name)))
            g.add((doc_uri, PO.documentId, rdflib.Literal(doc_id, datatype=XSD.string)))
            g.add((doc_uri, PO.documentName, rdflib.Literal(doc_name, datatype=XSD.string)))
            g.add((src_uri, RDF.type, PO.SourceRecord))
            g.add((src_uri, PO.sourceFile, rdflib.Literal("files_index.csv", datatype=XSD.string)))
            g.add((src_uri, PO.sourcePageOrRow, rdflib.Literal(f"baris {row_idx + 2}", datatype=XSD.string)))
            g.add((src_uri, PO.sourceKind, rdflib.Literal("P&ID Metadata Index", datatype=XSD.string)))
            g.add((src_uri, PO.rawSnippet, rdflib.Literal(f"file={doc_name}; id={doc_id}", datatype=XSD.string)))
            g.add((src_uri, PO.extractedAt, rdflib.Literal(extracted_now, datatype=XSD.dateTime)))
            g.add((doc_uri, PO.derivedFrom, src_uri))
            for asset_obj in matched_assets:
                g.add((asset_uris[asset_obj.canonical_code], PO.depictedIn, doc_uri))
                pid_links += 1

    raw_out_ttl.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=str(raw_out_ttl), format="turtle")
    unresolved_count = resolver.export_unresolved(unresolved_csv)

    print(
        f"ETL summary -> loaded_events={loaded_events}, pid_links={pid_links}, "
        f"skipped_masked={skipped_masked}, skipped_unresolved={skipped_unresolved}, "
        f"unresolved_unique_ids={unresolved_count}"
    )

    # Materialize with schema + OWLRL (filtering literal subjects)
    full = rdflib.Graph()
    full.bind("po", PO)
    full.bind("rdfs", RDFS)
    full.bind("xsd", XSD)
    full.parse(str(schema_ttl), format="turtle")
    for triple in g:
        full.add(triple)
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(full)

    clean = rdflib.Graph()
    clean.bind("po", PO)
    clean.bind("rdfs", RDFS)
    clean.bind("xsd", XSD)
    for s, p, o in full:
        if not isinstance(s, rdflib.Literal):
            clean.add((s, p, o))

    clean.serialize(destination=str(merged_out_ttl), format="turtle")
    print(f"Materialized graph saved: {merged_out_ttl} ({len(clean)} triples)")

    # Validate with SHACL
    conforms, report = validate_graph(raw_out_ttl, schema_ttl, shacl_ttl, materialize=True)
    print(f"SHACL conforms: {conforms}")
    if not conforms:
        print(report)
        return 1

    if args.skip_upload:
        print("Skipped Fuseki upload (--skip-upload).")
        return 0

    # Upload to Fuseki
    fuseki_endpoint = f"{services['fuseki_url']}/{services['fuseki_dataset']}/data?default"
    ttl_bytes = merged_out_ttl.read_bytes()
    resp = requests.put(
        fuseki_endpoint,
        data=ttl_bytes,
        headers={"Content-Type": "text/turtle; charset=utf-8"},
        timeout=30,
    )
    print(f"Fuseki upload ({fuseki_endpoint}): HTTP {resp.status_code} {resp.text.strip()}")
    return 0 if resp.ok else 1


if __name__ == "__main__":
    sys.exit(main())
