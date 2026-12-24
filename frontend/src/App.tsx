import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Database, Layers } from 'lucide-react';
import { fetchCQs, fetchGraph, fetchHealth } from '@/api/client';
import type { CQSummary, GraphResponse, HealthInfo } from '@/api/client';
import ChatPanel from '@/components/ChatPanel';
import GraphPanel from '@/components/GraphPanel';

export default function App() {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [cqs, setCqs] = useState<CQSummary[]>([]);
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [selectedAsset, setSelectedAsset] = useState<string | null>(null);
  const [resolveAlias, setResolveAlias] = useState(true);
  const [highlightIds, setHighlightIds] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([fetchHealth(), fetchCQs()])
      .then(([h, cqList]) => {
        setHealth(h);
        setCqs(cqList);
      })
      .catch((err: unknown) => {
        setError(
          err instanceof Error
            ? err.message
            : 'Gagal terhubung ke FastAPI backend (:8001)'
        );
      });
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchGraph(selectedAsset, resolveAlias)
      .then((g) => {
        if (!cancelled) {
          setGraph(g);
          if (!selectedAsset && g.selected_asset) {
            setSelectedAsset(g.selected_asset);
          }
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : 'Gagal memuat graf Fuseki'
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selectedAsset, resolveAlias]);

  const handleHighlightFromChat = useCallback(
    (ids: string[], assetCode?: string | null) => {
      setHighlightIds(ids);
      if (assetCode) {
        setSelectedAsset(assetCode);
      }
    },
    []
  );

  return (
    <div className="flex min-h-screen flex-col bg-slate-950">
      <header className="sticky top-0 z-20 border-b border-slate-800 bg-slate-900/90 backdrop-blur">
        <div className="flex w-full flex-wrap items-center justify-between gap-4 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-teal-500/10 ring-1 ring-teal-500/30">
              <Layers className="h-4 w-4 text-teal-400" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-base font-semibold text-slate-50">
                  {health?.site_label ?? 'PetroOnto — Valhall'}
                </h1>
                <span className="rounded-full border border-teal-500/40 bg-teal-500/10 px-2 py-0.5 text-[10px] font-semibold text-teal-300">
                  {health?.data_badge ?? 'Open Data Aker BP (Valhall)'}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                100% Lokal · Fuseki: {health?.fuseki_triples ?? '—'} triple ·
                Qdrant: {health?.qdrant_points ?? '—'} vektor · LLM:{' '}
                {health?.llm_model ?? 'qwen2.5:3b'}
              </p>
            </div>
          </div>

          <label className="flex cursor-pointer select-none items-center gap-2.5">
            <span className="text-xs font-medium text-slate-300">
              Resolusi alias
            </span>
            <button
              type="button"
              role="switch"
              aria-checked={resolveAlias}
              onClick={() => setResolveAlias((prev) => !prev)}
              className={`relative h-6 w-11 rounded-full transition-colors ${
                resolveAlias ? 'bg-teal-500' : 'bg-slate-700'
              }`}
            >
              <span
                className={`absolute top-0.5 left-0.5 h-5 w-5 rounded-full bg-white transition-transform ${
                  resolveAlias ? 'translate-x-5' : ''
                }`}
              />
            </button>
            <span
              className={`w-7 text-xs font-semibold ${
                resolveAlias ? 'text-teal-400' : 'text-slate-500'
              }`}
            >
              {resolveAlias ? 'ON' : 'OFF'}
            </span>
          </label>
        </div>
      </header>

      <main className="w-full flex-1 px-4 py-5">
        {error && (
          <div className="mb-4 flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            {error} — pastikan backend FastAPI berjalan di port 8001.
          </div>
        )}

        {!health && !error ? (
          <div className="flex h-64 items-center justify-center gap-2 text-xs text-slate-400">
            <Database className="h-4 w-4 animate-pulse text-teal-400" />
            Menghubungkan ke Backend FastAPI lokal...
          </div>
        ) : (
          <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[54fr_46fr]">
            <GraphPanel
              graph={graph}
              selectedAsset={selectedAsset}
              onSelectAsset={setSelectedAsset}
              highlightIds={highlightIds}
            />
            <ChatPanel
              cqs={cqs}
              resolveAlias={resolveAlias}
              onHighlightFromChat={handleHighlightFromChat}
            />
          </div>
        )}
      </main>
    </div>
  );
}
