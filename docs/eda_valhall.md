# Laporan EDA Awal — Valhall (Aker BP Open Data)

## 1. Ringkasan File Tabular (`data/raw/tabular/`)

### `assets.csv` (1,115 baris, 10 kolom, delimiter `;`)

| Kolom | Non-Null | % Kosong | Contoh Nilai |
| --- | ---: | ---: | --- |
| `createdTime` | 1,115 | 0.0% | `0` |
| `description` | 1,110 | 0.4% | `VRD - PH 1STSTGGEAR THRUST BRG OUT` |
| `externalId` | 1,114 | 0.1% | `WMT:23-TE-96116-04` |
| `id` | 1,115 | 0.0% | `702630644612,00` |
| `lastUpdatedTime` | 1,115 | 0.0% | `1659105542151,00` |
| `metadata` | 1,115 | 0.0% | `{"ELC_STATUS_ID": "1211", "RES_ID": "525283", "SOURCE_DB": "workmat...` |
| `name` | 1,115 | 0.0% | `23-TE-96116-04` |
| `parentExternalId` | 1,112 | 0.3% | `WMT:23-DB-9101` |
| `parentId` | 1,112 | 0.3% | `3117826349444490,00` |
| `rootId` | 1,115 | 0.0% | `6687602007296940,00` |

### `events.csv` (5,000 baris, 12 kolom, delimiter `,`)

| Kolom | Non-Null | % Kosong | Contoh Nilai |
| --- | ---: | ---: | --- |
| `assetIds` | 5,000 | 0.0% | `[8477639309770579]` |
| `createdTime` | 5,000 | 0.0% | `1598339792121` |
| `description` | 3,782 | 24.4% | `Rule Test rule broken.` |
| `endTime` | 40 | 99.2% | `0.0` |
| `externalId` | 1,158 | 76.8% | `ed9419d4-aac7-4ba7-a913-127af8ae6c73` |
| `id` | 5,000 | 0.0% | `51548960196` |
| `lastUpdatedTime` | 5,000 | 0.0% | `1598339792121` |
| `metadata` | 1,218 | 75.6% | `{"source": "akerbp-cdp", "sourceId": "7692795660604551"}` |
| `source` | 1,218 | 75.6% | `akerbp-cdp` |
| `startTime` | 5,000 | 0.0% | `0` |
| `subtype` | 3,869 | 22.6% | `-MB9-77Z1a8Na44PygcZ` |
| `type` | 5,000 | 0.0% | `RULE_BROKEN` |

### `files_index.csv` (19 baris, 13 kolom, delimiter `,`)

| Kolom | Non-Null | % Kosong | Contoh Nilai |
| --- | ---: | ---: | --- |
| `assetIds` | 15 | 21.1% | `[702630644612, 8019487489463, 40737621439156, 77924551600527, 12195...` |
| `createdTime` | 19 | 0.0% | `1586949728738` |
| `dataSetId` | 19 | 0.0% | `2452112635370053` |
| `externalId` | 7 | 63.2% | `processed-8464982635913834` |
| `id` | 19 | 0.0% | `230063753840368` |
| `labels` | 8 | 57.9% | `[{"externalId": "Interactive engineering diagram"}]` |
| `lastUpdatedTime` | 19 | 0.0% | `1659342190706` |
| `metadata` | 17 | 10.5% | `{"__COGNITE_PNID": "true", "__COGNITE_PNID_PARSING_JOB_ID": "113662...` |
| `mimeType` | 19 | 0.0% | `application/pdf` |
| `name` | 19 | 0.0% | `PH-ME-P-0156-001.pdf` |
| `source` | 12 | 36.8% | `Discovery` |
| `uploaded` | 19 | 0.0% | `True` |
| `uploadedTime` | 19 | 0.0% | `1586949730690` |

### `timeseries.csv` (445 baris, 13 kolom, delimiter `;`)

| Kolom | Non-Null | % Kosong | Contoh Nilai |
| --- | ---: | ---: | --- |
| `assetId` | 408 | 8.3% | `5,55293E+15` |
| `createdTime` | 445 | 0.0% | `1,59302E+12` |
| `dataSetId` | 20 | 95.5% | `6,97383E+15` |
| `description` | 401 | 9.9% | `PH 1stStgSuctCool Gas In ESDV` |
| `externalId` | 445 | 0.0% | `VAL_23-PDT-92501:X.Value` |
| `id` | 445 | 0.0% | `6,19096E+12` |
| `isStep` | 445 | 0.0% | `False` |
| `isString` | 445 | 0.0% | `False` |
| `lastUpdatedTime` | 445 | 0.0% | `1,77427E+12` |
| `metadata` | 445 | 0.0% | `{"compdev": "0", "location5": "2", "pointtype": "Float32", "convers...` |
| `name` | 445 | 0.0% | `VAL_23-PDT-92501:X.Value` |
| `securityCategories` | 445 | 0.0% | `[]` |
| `unit` | 184 | 58.7% | `bar` |

## 2. Analisis `assets.csv` (Kandidat Peralatan Berputar, Valve & Area)

- Total aset: **1,115**
- Kandidat **Pump**: **13**
- Kandidat **Compressor**: **59**
- Kandidat **Valve**: **12**

### Root / Parent Level Atas (`parentId` kosong: 3)
- `4093404255107240,00` — **Vulkan Control Room**: nan
- `5072327905985770,00` — **Reverse osmosis**: nan
- `6687602007296940,00` — **Aker BP**: Aker BP

### Sampel Aset Pompa / Kompresor / Valve (15 pertama)

| ID | Name | ParentId | Description |
| --- | --- | --- | --- |
| `243723133129244,00` | `23-FE-9106A` | `2357112351749640,00` | VRD - 1ST STAGE COMPRESSOR LUBE OIL HEATER |
| `296977167799997,00` | `23-PSV-96192` | `2357112351749640,00` | VRD - PH 1STSTG COMP MAIN OIL PUMP |
| `379497117972793,00` | `23-CB-9103B` | `2137557577165470,00` | VRD - 1ST STAGE COMPRESSOR LUBE OIL FILTER B |
| `650646241084062,00` | `23-TSHH-96147` | `2539007469802780,00` | VRD - COMPRESSOR SEAL GAS HEATER OVERTEMPERATURE |
| `928299407571359,00` | `23-CB-9129B` | `3904753668320840,00` | VRD - 1ST STAGE COMPRESSOR NITROGEN FILTER B |
| `1121530040148170,00` | `23-PSV-96191` | `2357112351749640,00` | VRD - PH 1STSTG COMP MAIN OIL PUMP |
| `1267981251251960,00` | `23-FO-96127` | `3869476400931930,00` | VRD - PH 1STSTG LUBE OIL PUMP FILTER |
| `1439287363529860,00` | `23-PC-9109-H01` | `7480049662945470,00` | VRD - 1ST STAGE COMPRESSOR BACKUP L.O. PUMP SPACE HEATER |
| `1510541513998130,00` | `23-CB-9104A` | `3904753668320840,00` | VRD - 1ST STAGE COMPRESSOR GAS SEAL FILTER A |
| `1518690172640280,00` | `23-ZT-92543-MB` | `1025718354341570,00` | SOFT TAG VRD - PH 1STSTGCOMP VALVE POSITION |
| `1594692044425210,00` | `23-ESDV-92521-J01` | `8605687264688560,00` | EMERGENCY SHUTDOWN VALVE-JUNCTION BOX |
| `1628123687639760,00` | `23-GK-9107A-A01` | `6274025936172610,00` | VRD - 1ST STAGE COMPRESSOR ENCLOSURE COOLING UNIT |
| `1843088354536770,00` | `23-CB-9170` | `3047932288982460,00` | VRD - DRIVE-AIR FILTER SEAL GAS  STAGE 1 COMPRESSOR |
| `2083333183637270,00` | `23-FE-9106` | `2357112351749640,00` | VRD - 1ST STAGE COMPRESSOR LUBE OIL HEATER |
| `2152173685593380,00` | `23-PC-9109-M01` | `7480049662945470,00` | VRD - 1ST STAGE COMPRESSOR BACKUP L.O. PUMP |

## 3. Analisis `events.csv` (Tipe, Subtype, Tanggal & Relasi Aset)

### Distribusi `type` (Top 10)
- `RULE_BROKEN`: 3,782
- `***`: 1,089
- `Condition`: 91
- `***.***`: 37
- `Workitem`: 1

### Distribusi `subtype` (Top 15)
- `-MB9-77Z1a8Na44PygcZ`: 2,222
- `-MFVG1dWU2PmZxSTlUL5`: 1,560
- `(kosong)`: 1,131
- `VAL`: 49
- `*** *** ***`: 37
- `-***`: 1

### Distribusi `source` (Top 10)
- `(kosong)`: 3,782
- `akerbp-cdp`: 1,218

- Rentang `startTime` (epoch ms): **1970-01-01** s.d. **1970-01-01**

- Event dengan `assetIds` terisi: **5,000 / 5,000**
- Event yang `assetIds`-nya cocok ke `assets.csv`: **0**

## 4. Analisis PDF Teks (`data/raw/pdf_text/`)

- File: `متن-انگلیسی-استاندارد-ISO-14224-www.systemkaran.org_970979.pdf`
  - Total halaman: **280**, halaman berteks (*searchable*): **280**
  - Cuplikan teks: `﻿ ISO 14224:2016(E) ﻿ Foreword..............................................................................................................................................................................................`