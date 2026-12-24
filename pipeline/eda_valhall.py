"""Exploratory Data Analysis (EDA) for Valhall tabular CSVs and text PDF."""

from pathlib import Path
import ast
import json

import fitz
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
RAW_TABULAR = ROOT / "data" / "raw" / "tabular"
RAW_PDF = ROOT / "data" / "raw" / "pdf_text"
OUT_MD = ROOT / "docs" / "eda_valhall.md"


def read_csv_auto(path: Path) -> tuple[pd.DataFrame, str]:
    with path.open("r", encoding="utf-8-sig", errors="replace") as fh:
        first_line = fh.readline()
    sep = ";" if first_line.count(";") > first_line.count(",") else ","
    df = pd.read_csv(path, sep=sep, encoding="utf-8-sig", low_memory=False)
    return df, sep


def parse_asset_ids(val: object) -> list[int]:
    if pd.isna(val):
        return []
    s = str(val).strip()
    if not s:
        return []
    try:
        parsed = ast.literal_eval(s)
        if isinstance(parsed, list):
            return [int(x) for x in parsed if str(x).isdigit()]
    except Exception:
        pass
    return []


def main() -> None:
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = ["# Laporan EDA Awal — Valhall (Aker BP Open Data)", ""]

    # 1. Tabular files
    lines.append("## 1. Ringkasan File Tabular (`data/raw/tabular/`)")
    lines.append("")
    dfs: dict[str, pd.DataFrame] = {}
    for csv_path in sorted(RAW_TABULAR.glob("*.csv")):
        df, sep = read_csv_auto(csv_path)
        dfs[csv_path.name] = df
        lines.append(f"### `{csv_path.name}` ({len(df):,} baris, {len(df.columns)} kolom, delimiter `{sep}`)")
        lines.append("")
        lines.append("| Kolom | Non-Null | % Kosong | Contoh Nilai |")
        lines.append("| --- | ---: | ---: | --- |")
        for col in df.columns:
            non_null = int(df[col].notna().sum())
            pct_null = (1 - non_null / max(len(df), 1)) * 100
            sample_series = df[col].dropna()
            sample = str(sample_series.iloc[0]) if not sample_series.empty else "—"
            sample = sample.replace("\n", " ").replace("|", "\\|")
            if len(sample) > 70:
                sample = sample[:67] + "..."
            lines.append(f"| `{col}` | {non_null:,} | {pct_null:.1f}% | `{sample}` |")
        lines.append("")

    # 2. Assets deep-dive (equipment types & areas)
    assets_df = dfs.get("assets.csv")
    events_df = dfs.get("events.csv")
    if assets_df is not None:
        lines.append("## 2. Analisis `assets.csv` (Kandidat Peralatan Berputar, Valve & Area)")
        lines.append("")
        text_col = (
            assets_df["name"].fillna("").astype(str)
            + " "
            + assets_df["description"].fillna("").astype(str)
        ).str.lower()
        pump_mask = text_col.str.contains(r"\bpump\b|pompa", regex=True)
        comp_mask = text_col.str.contains(r"\bcompressor\b|kompresor", regex=True)
        valve_mask = text_col.str.contains(r"\bvalve\b", regex=True)

        lines.append(f"- Total aset: **{len(assets_df):,}**")
        lines.append(f"- Kandidat **Pump**: **{int(pump_mask.sum())}**")
        lines.append(f"- Kandidat **Compressor**: **{int(comp_mask.sum())}**")
        lines.append(f"- Kandidat **Valve**: **{int(valve_mask.sum())}**")
        lines.append("")

        # Top-level / parent areas
        roots = assets_df[assets_df["parentId"].isna()][["id", "name", "description"]]
        lines.append(f"### Root / Parent Level Atas (`parentId` kosong: {len(roots)})")
        for _, r in roots.head(15).iterrows():
            lines.append(f"- `{r['id']}` — **{r['name']}**: {str(r['description'])[:100]}")
        lines.append("")

        # Sample equipment rows
        eq_df = assets_df[pump_mask | comp_mask | valve_mask].head(15)
        lines.append("### Sampel Aset Pompa / Kompresor / Valve (15 pertama)")
        lines.append("")
        lines.append("| ID | Name | ParentId | Description |")
        lines.append("| --- | --- | --- | --- |")
        for _, r in eq_df.iterrows():
            desc = str(r["description"]).replace("|", "\\|").replace("\n", " ")[:60]
            lines.append(f"| `{r['id']}` | `{r['name']}` | `{r['parentId']}` | {desc} |")
        lines.append("")

    # 3. Events deep-dive
    if events_df is not None:
        lines.append("## 3. Analisis `events.csv` (Tipe, Subtype, Tanggal & Relasi Aset)")
        lines.append("")
        lines.append("### Distribusi `type` (Top 10)")
        for k, v in events_df["type"].fillna("(kosong)").value_counts().head(10).items():
            lines.append(f"- `{k}`: {v:,}")
        lines.append("")

        lines.append("### Distribusi `subtype` (Top 15)")
        for k, v in events_df["subtype"].fillna("(kosong)").value_counts().head(15).items():
            lines.append(f"- `{k}`: {v:,}")
        lines.append("")

        lines.append("### Distribusi `source` (Top 10)")
        for k, v in events_df["source"].fillna("(kosong)").value_counts().head(10).items():
            lines.append(f"- `{k}`: {v:,}")
        lines.append("")

        # Date range check (epoch ms)
        start_num = pd.to_numeric(events_df["startTime"], errors="coerce").dropna()
        if not start_num.empty:
            min_dt = pd.to_datetime(start_num.min(), unit="ms", utc=True).strftime("%Y-%m-%d")
            max_dt = pd.to_datetime(start_num.max(), unit="ms", utc=True).strftime("%Y-%m-%d")
            lines.append(f"- Rentang `startTime` (epoch ms): **{min_dt}** s.d. **{max_dt}**")
        lines.append("")

        if assets_df is not None:
            known_ids = set(pd.to_numeric(assets_df["id"], errors="coerce").dropna().astype(int))
            linked_events = 0
            matched_known = 0
            for raw_ids in events_df["assetIds"]:
                ids = parse_asset_ids(raw_ids)
                if ids:
                    linked_events += 1
                    if any(i in known_ids for i in ids):
                        matched_known += 1
            lines.append(f"- Event dengan `assetIds` terisi: **{linked_events:,} / {len(events_df):,}**")
            lines.append(f"- Event yang `assetIds`-nya cocok ke `assets.csv`: **{matched_known:,}**")
            lines.append("")

    # 4. PDF Text check
    lines.append("## 4. Analisis PDF Teks (`data/raw/pdf_text/`)")
    lines.append("")
    for pdf_path in sorted(RAW_PDF.glob("*.pdf")):
        doc = fitz.open(pdf_path)
        non_empty_pages = 0
        sample_text = ""
        for i, page in enumerate(doc):
            txt = page.get_text("text").strip()
            if txt:
                non_empty_pages += 1
                if not sample_text and i >= 2:
                    sample_text = txt[:220].replace("\n", " ")
        lines.append(f"- File: `{pdf_path.name}`")
        lines.append(f"  - Total halaman: **{len(doc)}**, halaman berteks (*searchable*): **{non_empty_pages}**")
        lines.append(f"  - Cuplikan teks: `{sample_text}`")
        doc.close()

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote EDA report: {OUT_MD} ({OUT_MD.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
