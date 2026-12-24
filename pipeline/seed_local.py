"""Auto-seed Fuseki and Qdrant from local repository data if databases are empty."""

import os
from pathlib import Path
import subprocess
import sys
import time

import requests
import yaml


def wait_for_fuseki(fuseki_url: str, timeout_s: int = 20) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            r = requests.get(f"{fuseki_url}/$/ping", timeout=2)
            if r.ok:
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


def ensure_fuseki_dataset(fuseki_url: str, dataset: str, admin_password: str) -> None:
    check = requests.post(
        f"{fuseki_url}/{dataset}/sparql",
        data={"query": "SELECT (COUNT(*) AS ?c) WHERE { ?s ?p ?o }"},
        headers={"Accept": "application/sparql-results+json"},
        timeout=5,
    )
    if check.status_code == 404:
        print(f"[seed] Membuat dataset Fuseki '/{dataset}' (tdb2)...")
        create = requests.post(
            f"{fuseki_url}/$/datasets",
            data={"dbName": dataset, "dbType": "tdb2"},
            auth=("admin", admin_password),
            timeout=15,
        )
        create.raise_for_status()


def get_fuseki_triples(fuseki_url: str, dataset: str) -> int:
    r = requests.post(
        f"{fuseki_url}/{dataset}/sparql",
        data={"query": "SELECT (COUNT(*) AS ?c) WHERE { ?s ?p ?o }"},
        headers={"Accept": "application/sparql-results+json"},
        timeout=10,
    )
    r.raise_for_status()
    return int(r.json()["results"]["bindings"][0]["c"]["value"])


def get_qdrant_points(qdrant_url: str, collection: str) -> int:
    try:
        r = requests.get(f"{qdrant_url}/collections/{collection}", timeout=5)
        if r.status_code == 404:
            return 0
        r.raise_for_status()
        return int(r.json()["result"]["points_count"])
    except Exception:
        return 0


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    cfg = yaml.safe_load((root / "configs" / "site.yaml").read_text(encoding="utf-8"))
    paths = cfg["paths"]
    services = cfg["services"]

    fuseki_url = services["fuseki_url"].rstrip("/")
    dataset = services["fuseki_dataset"]
    qdrant_url = services["qdrant_url"].rstrip("/")
    collection = services["qdrant_collection"]
    ollama_url = services["ollama_url"].rstrip("/")
    admin_password = os.environ.get("FUSEKI_ADMIN_PASSWORD", "admin")

    if not wait_for_fuseki(fuseki_url):
        print(f"[seed] PERINGATAN: Fuseki tidak merespons di {fuseki_url}.")
        return 1

    ensure_fuseki_dataset(fuseki_url, dataset, admin_password)
    triples = get_fuseki_triples(fuseki_url, dataset)
    merged_ttl = root / paths["processed_dir"] / "valhall_merged.ttl"

    if triples == 0:
        if merged_ttl.exists():
            print(f"[seed] Fuseki '/{dataset}' kosong. Mengunggah {merged_ttl.name}...")
            resp = requests.put(
                f"{fuseki_url}/{dataset}/data?default",
                data=merged_ttl.read_bytes(),
                headers={"Content-Type": "text/turtle; charset=utf-8"},
                timeout=60,
            )
            resp.raise_for_status()
            triples = get_fuseki_triples(fuseki_url, dataset)
            print(f"[seed] Fuseki '/{dataset}' siap: {triples} triple.")
        else:
            print(f"[seed] Fuseki kosong dan {merged_ttl} tidak ditemukan. Jalankan etl_tabular.py.")
    else:
        print(f"[seed] Fuseki '/{dataset}' sudah terisi ({triples} triple).")

    points = get_qdrant_points(qdrant_url, collection)
    if points == 0:
        try:
            ol = requests.get(f"{ollama_url}/api/tags", timeout=3)
            ollama_up = ol.ok
        except Exception:
            ollama_up = False
        if ollama_up and merged_ttl.exists():
            print(f"[seed] Qdrant '{collection}' kosong. Menjalankan index_qdrant.py...")
            res = subprocess.run([sys.executable, str(root / "pipeline" / "index_qdrant.py")], check=False)
            if res.returncode != 0:
                print("[seed] PERINGATAN: index_qdrant.py selesai dengan kode non-zero.")
        else:
            print(f"[seed] Qdrant '{collection}' kosong (Ollama belum aktif atau data TTL belum ada).")
    else:
        print(f"[seed] Qdrant '{collection}' sudah terisi ({points} poin).")

    return 0


if __name__ == "__main__":
    sys.exit(main())
