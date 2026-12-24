# PetroOnto — Valhall (Local Ontology-Driven GraphRAG)

Aplikasi web **100% lokal** (tanpa API LLM cloud) untuk eksplorasi graf pengetahuan pemeliharaan peralatan migas dan tanya-jawab **Competency Questions** (`CQ-03`, `CQ-05`, `CQ-09`) pada dataset terbuka **Valhall (Aker BP)**.

---

## Arsitektur Lokal

- **Apache Jena Fuseki 6.4.0 (`127.0.0.1:3030`, dataset `/valhall`)**: Menyimpan graf RDF hasil materialisasi OWL & validasi SHACL (`32.320` triple).
- **Qdrant (`127.0.0.1:6333`, koleksi `petroonto_valhall`)**: Menyimpan vektor teks standar & event (`2.658` poin).
- **Ollama (`127.0.0.1:11434`)**: `qwen2.5:3b` (routing + sintesis jawaban) dan `nomic-embed-text` (embedding).
- **FastAPI (`127.0.0.1:8001`)**: Query Router hibrida, template SPARQL deterministik, Context Merger, guardrail *"tidak ditemukan"*, dan SSE streaming.
- **React + Vite + Tailwind (`http://localhost:5173`)**: Knowledge Graph interaktif, Inspector `SourceRecord`, toggle **Resolusi alias**, dan Chatbot SSE.

---

## Setup Pertama Kali (Setelah `git clone`)

1. **Siapkan Python & Frontend Dependencies**
   ```powershell
   pip install -r requirements.txt
   cd frontend
   npm install
   cd ..
   ```

2. **Siapkan Model Ollama Lokal**
   ```powershell
   ollama pull qwen2.5:3b
   ollama pull nomic-embed-text
   ```

3. **Siapkan Binary Resmi Apache Jena Fuseki `6.4.0` (Sekali Saja)**
   Unduh `apache-jena-fuseki-6.4.0.tar.gz` dari situs resmi Apache Jena lalu taruh di `infra_data/apache-jena-fuseki-6.4.0.tar.gz`, kemudian bangun image Docker:
   ```powershell
   copy .env.example .env
   docker compose up -d --build
   ```

4. **Jalankan Aplikasi (1 Klik + Auto-Seed)**
   ```powershell
   .\start_valhall.ps1
   ```
   Jika Fuseki/Qdrant masih kosong, `pipeline/seed_local.py` akan otomatis mengunggah `data/processed/valhall_merged.ttl` dan mengindeks ulang Qdrant. Lalu buka **`http://localhost:5173`** di browser.

---

## Perintah Pipeline & Evaluasi

```powershell
# 1. Jalankan ulang ETL Tabular + Materialisasi OWL + SHACL + Upload Fuseki
python pipeline/etl_tabular.py

# 2. Jalankan ulang Indexing Qdrant
python pipeline/index_qdrant.py

# 3. (Di HPC RTX A6000) Ekstraksi PDF teks naratif atau P&ID VLM
python pipeline/extract_pdf_text.py --model qwen2.5:14b
python pipeline/extract_pid_vlm.py --model qwen2.5vl:7b

# 4. Jalankan Evaluasi Golden Set 15 Pertanyaan
python eval/run_eval.py
```
