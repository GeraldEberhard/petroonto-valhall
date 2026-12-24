# Checklist Uji End-to-End (E2E) & UAT — ValhallWebsite

## 1. Audit Jaringan (Zero Cloud Traffic)
- [ ] Buka `http://localhost:5173` di browser dan buka **DevTools → Tab Network**.
- [ ] Muat ulang halaman (`Ctrl+R`) dan kirim pertanyaan di Chatbot.
- [ ] Pastikan **seluruh request hanya menuju `localhost` / `127.0.0.1`** (`0` request ke API cloud atau font eksternal).

## 2. Uji Fungsionalitas Inti MVP
- [ ] **Header:** Menampilkan badge `Open Data Aker BP (Valhall)`, jumlah triple Fuseki (`32.143`), jumlah vektor Qdrant (`2.523`), dan toggle `Resolusi alias: ON/OFF`.
- [ ] **CQ-03 (Kegagalan Berulang):** Klik chip `CQ-03` → tabel & narasi menampilkan peralatan berulang beserta badge `SourceRecord`. Matikan `Resolusi alias: OFF` → hasil pengelompokan berubah sesuai ID mentah.
- [ ] **CQ-05 (Tren Bulanan):** Klik chip `CQ-05` → menampilkan tren `2020-05` s.d. `2020-12` beserta sumber `events.csv`.
- [ ] **CQ-09 (Gejala Sebelum Gagal):** Klik chip `CQ-09` → menampilkan `Sensor Threshold Triggered` & `Abnormal Equipment Condition`.
- [ ] **Guardrail "Tidak Ditemukan":** Ketik *"Berapa biaya pengadaan pompa baru?"* atau *"Tren area Area-Z99"* → sistem menjawab **Tidak ditemukan** + saran langkah konkret tanpa mengarang.
- [ ] **Knowledge Graph & Inspector:** Klik salah satu simpul event pada graf kiri → panel Inspector menampilkan detail event dan kotak `SourceRecord` (`sourceFile`, `sourcePageOrRow`, `rawSnippet`).

## 3. Audit Kualitas Data (Manual)
- [ ] Periksa `eval/triple_audit.csv` (`40` sampel acak) terhadap `data/raw/tabular/events.csv`.
- [ ] Periksa `data/processed/unresolved_aliases.csv` untuk memastikan tidak ada aset kritis yang terlewat.
