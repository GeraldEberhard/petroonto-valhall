# Inventaris Data Mentah — Valhall

Terakhir diperbarui: `2026-12-21`

## Ringkasan

| Subfolder | Jumlah File | Cakupan MVP | Keterangan |
| --- | ---: | --- | --- |
| `tabular/` | 4 | Ya (Minggu 2) | Data aset, event, indeks file, dan time series (Cognite / Aker BP Open Data) |
| `pdf_text/` | 1 | Ya (Minggu 3) | Dokumen standar ISO 14224 berbasis teks |
| `pid_later/` | 24 | Tidak (Pasca-MVP) | 11 PDF P&ID, 11 SVG P&ID, dan 2 PDF standar API (scan/non-teks) |
| **Total** | **29** | — | — |

---

## 1. `tabular/` (4 File)

| Nama File | Ukuran | Jumlah Baris | Delimiter | Kolom Utama |
| --- | ---: | ---: | :---: | --- |
| `assets.csv` | 1.13 MB | 1,115 | `;` | `createdTime;description;externalId;id;lastUpdatedTime;metadata;name;parentExternalId;parentId;rootId` |
| `events.csv` | 681.2 KB | 5,000 | `,` | `assetIds`, `createdTime`, `description`, `endTime`, `externalId`, `id`, `lastUpdatedTime`, `metadata`, `source`, `startTime`, `subtype`, `type` |
| `files_index.csv` | 17.9 KB | 19 | `,` | `assetIds`, `createdTime`, `dataSetId`, `externalId`, `id`, `labels`, `lastUpdatedTime`, `metadata`, `mimeType`, `name`, `source`, `uploaded`, `uploadedTime` |
| `timeseries.csv` | 650.6 KB | 445 | `;` | `assetId;createdTime;dataSetId;description;externalId;id;isStep;isString;lastUpdatedTime;metadata;name;securityCategories;unit` |

> **Catatan Teknis (Penting untuk EDA & ETL):**
> - `assets.csv` dan `timeseries.csv` memakai pemisah titik koma (`;`), sedangkan `events.csv` dan `files_index.csv` memakai pemisah koma (`,`).
> - Folder `data/processed/` saat ini masih kosong (akan diisi output `.ttl` dan `unresolved_aliases.csv` pada Minggu 2–3).

---

## 2. `pdf_text/` (1 File)

| Nama File | Ukuran | Perkiraan Isi | Catatan |
| --- | ---: | --- | --- |
| `متن-انگلیسی-استاندارد-ISO-14224-www.systemkaran.org_970979.pdf` | 3.44 MB | Standar ISO 14224 (taksonomi peralatan, *failure mode*, *failure cause*, dan data keandalan migas) | Berbasis teks (*searchable*) |

---

## 3. `pid_later/` (24 File — Ditunda Pasca-MVP)

### A. PDF P&ID (11 File)

| Nama File | Ukuran | Kode Dokumen |
| --- | ---: | --- |
| `1173477928867194_PH-25578-P-4110119-001.pdf` | 529.6 KB | `PH-25578-P-4110119-001` |
| `1296220000699223_PH-ME-P-0152-001.pdf` | 465.9 KB | `PH-ME-P-0152-001` |
| `2240135229528595_PH-ME-P-0004-001.pdf` | 114.5 KB | `PH-ME-P-0004-001` |
| `230063753840368_PH-ME-P-0156-001.pdf` | 427.5 KB | `PH-ME-P-0156-001` |
| `2694497441923100_PH-ME-P-0156-002.pdf` | 571.6 KB | `PH-ME-P-0156-002` |
| `2760104005763148_PH-ME-P-0003-001.pdf` | 127.3 KB | `PH-ME-P-0003-001` |
| `3136055771416774_PH-ME-P-0160-001.pdf` | 436.8 KB | `PH-ME-P-0160-001` |
| `3926322677018213_PH-ME-P-0153-001.pdf` | 420.7 KB | `PH-ME-P-0153-001` |
| `5652847071145087_PH-25578-P-4110010-001.pdf` | 289.8 KB | `PH-25578-P-4110010-001` |
| `7041122402041587_PH-ME-P-0151-001.pdf` | 5.02 MB | `PH-ME-P-0151-001` |
| `8464982635913834_PH-25578-P-4110006-001.pdf` | 666.6 KB | `PH-25578-P-4110006-001` |

### B. SVG P&ID (11 File)

| Nama File | Ukuran | Pasangan Dokumen |
| --- | ---: | --- |
| `Converted-PH-25578-P-4110119-001.svg` | 155.2 KB | `PH-25578-P-4110119-001` |
| `Converted-PH-ME-P-0003-001.svg` | 958.8 KB | `PH-ME-P-0003-001` |
| `Converted-PH-ME-P-0004-001.svg` | 876.5 KB | `PH-ME-P-0004-001` |
| `Converted-PH-ME-P-0151-001.svg` | 6.09 MB | `PH-ME-P-0151-001` |
| `Processed-PH-25578-P-4110006-001.svg` | 757.0 KB | `PH-25578-P-4110006-001` |
| `Processed-PH-25578-P-4110010-001.svg` | 4.64 MB | `PH-25578-P-4110010-001` |
| `Processed-PH-ME-P-0152-001.svg` | 3.89 MB | `PH-ME-P-0152-001` |
| `Processed-PH-ME-P-0153-001.svg` | 3.47 MB | `PH-ME-P-0153-001` |
| `Processed-PH-ME-P-0156-001.svg` | 4.25 MB | `PH-ME-P-0156-001` |
| `Processed-PH-ME-P-0156-002.svg` | 4.37 MB | `PH-ME-P-0156-002` |
| `Processed-PH-ME-P-0160-001.svg` | 3.58 MB | `PH-ME-P-0160-001` |

### C. PDF Standar API Non-Teks / Scan (2 File)

| Nama File | Ukuran | Perkiraan Isi | Catatan |
| --- | ---: | --- | --- |
| `87149249-API-617-Centrifugal-Compressor.pdf` | 268.1 KB | Standar API 617 (*Axial and Centrifugal Compressors*) | Dipisahkan untuk OCR / pasca-MVP |
| `api-610-edn-xi-sep-2010.pdf` | 8.60 MB | Standar API 610 (*Centrifugal Pumps for Petroleum, Petrochemical and Natural Gas Industries*) | Dipisahkan untuk OCR / pasca-MVP |
