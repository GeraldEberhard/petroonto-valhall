# Laporan Evaluasi Golden Set (15 Pertanyaan) — Valhall

| ID | Expected CQ | Actual CQ | Found | Expected Found | SourceRecord | Latency (s) | Status |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| `GS-01` | `CQ-03` | `CQ-03` | True | True | 10 | 12.90 | **LULUS** |
| `GS-02` | `CQ-03` | `CQ-03` | True | True | 10 | 7.25 | **LULUS** |
| `GS-03` | `CQ-03` | `CQ-03` | True | True | 10 | 8.94 | **LULUS** |
| `GS-04` | `CQ-03` | `CQ-03` | True | True | 10 | 6.40 | **LULUS** |
| `GS-05` | `CQ-05` | `CQ-05` | True | True | 10 | 10.69 | **LULUS** |
| `GS-06` | `CQ-05` | `CQ-05` | True | True | 10 | 11.74 | **LULUS** |
| `GS-07` | `CQ-05` | `CQ-05` | True | True | 2 | 7.37 | **LULUS** |
| `GS-08` | `CQ-05` | `CQ-05` | False | False | 0 | 3.20 | **LULUS** |
| `GS-09` | `CQ-09` | `CQ-09` | True | True | 10 | 6.11 | **LULUS** |
| `GS-10` | `CQ-09` | `CQ-09` | True | True | 10 | 5.86 | **LULUS** |
| `GS-11` | `CQ-09` | `CQ-09` | True | True | 10 | 7.89 | **LULUS** |
| `GS-12` | `CQ-09` | `CQ-09` | True | True | 2 | 7.22 | **LULUS** |
| `GS-13` | `CQ-05` | `CQ-05` | False | False | 0 | 2.93 | **LULUS** |
| `GS-14` | `CQ-09` | `CQ-09` | False | False | 0 | 2.80 | **LULUS** |
| `GS-15` | `OUT_OF_SCOPE` | `OUT_OF_SCOPE` | False | False | 0 | 2.35 | **LULUS** |

## Ringkasan Metrik
- **Total Lulus:** 15 / 15 (100.0%)
- **Akurasi Routing CQ:** 15 / 15 (100.0%)
- **Kepatuhan SourceRecord (Kasus Positif):** 11 / 11
- **Guardrail Anti-Halusinasi (Kasus Negatif):** 4 / 4