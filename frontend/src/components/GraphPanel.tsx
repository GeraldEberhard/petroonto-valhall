import { useMemo, useState } from 'react';
import { FileText, Network, X } from 'lucide-react';
import type { GraphResponse } from '@/api/client';

type NodeKind = 'asset' | 'event' | 'mode' | 'cause' | 'symptom' | 'action';

interface GraphNode {
  key: string;
  kind: NodeKind;
  label: string;
  subLabel?: string;
  matchIds: string[];
  properties: [string, string][];
  sourceRef?: { file: string; row: string; snippet: string };
}

interface GraphEdge {
  from: string;
  to: string;
}

const KIND_STYLE: Record<
  NodeKind,
  { fill: string; stroke: string; text: string; dot: string; label: string }
> = {
  asset: {
    fill: 'rgba(45,212,191,0.12)',
    stroke: '#2dd4bf',
    text: '#5eead4',
    dot: '#2dd4bf',
    label: 'Aset',
  },
  event: {
    fill: 'rgba(56,189,248,0.12)',
    stroke: '#38bdf8',
    text: '#7dd3fc',
    dot: '#38bdf8',
    label: 'Event Kegagalan',
  },
  mode: {
    fill: 'rgba(251,146,60,0.12)',
    stroke: '#fb923c',
    text: '#fdba74',
    dot: '#fb923c',
    label: 'Failure Mode',
  },
  cause: {
    fill: 'rgba(248,113,113,0.12)',
    stroke: '#f87171',
    text: '#fca5a5',
    dot: '#f87171',
    label: 'Penyebab',
  },
  symptom: {
    fill: 'rgba(250,204,21,0.12)',
    stroke: '#facc15',
    text: '#fde047',
    dot: '#facc15',
    label: 'Gejala',
  },
  action: {
    fill: 'rgba(52,211,153,0.12)',
    stroke: '#34d399',
    text: '#6ee7b7',
    dot: '#34d399',
    label: 'Tindakan',
  },
};

const NODE_W = 188;
const NODE_H = 36;
const COL_X = { 0: 16, 1: 256, 2: 496 };
const SVG_W = 700;

interface GraphPanelProps {
  graph: GraphResponse | null;
  selectedAsset: string | null;
  onSelectAsset: (code: string) => void;
  highlightIds: string[];
}

export default function GraphPanel({
  graph,
  selectedAsset,
  onSelectAsset,
  highlightIds,
}: GraphPanelProps) {
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);

  const model = useMemo(() => {
    const nodes: GraphNode[] = [];
    const edges: GraphEdge[] = [];
    if (!graph || !graph.selected_asset) return { nodes, edges };

    const activeAssetMeta = graph.assets.find(
      (a) => a.code === graph.selected_asset
    );

    // Column 1: Asset entity (or raw entities when alias resolution OFF)
    const assetKeyMap = new Map<string, string>();
    if (graph.resolve_alias) {
      const aKey = `asset:${graph.selected_asset}`;
      assetKeyMap.set(graph.selected_asset, aKey);
      nodes.push({
        key: aKey,
        kind: 'asset',
        label: graph.selected_asset,
        subLabel: activeAssetMeta?.name ?? '',
        matchIds: [graph.selected_asset],
        properties: [
          ['Kode Kanonis', graph.selected_asset],
          ['Nama Mesin', activeAssetMeta?.name ?? '—'],
          ['Area', activeAssetMeta?.area ?? '—'],
          ['ID Sumber / SAP', activeAssetMeta?.sap || '—'],
          ['Total Event di Fuseki', String(activeAssetMeta?.event_count ?? 0)],
        ],
      });
    } else {
      const rawSet = new Set(graph.events.map((e) => e.raw));
      if (rawSet.size === 0) rawSet.add(graph.selected_asset);
      for (const raw of rawSet) {
        const aKey = `raw:${raw}`;
        assetKeyMap.set(raw, aKey);
        nodes.push({
          key: aKey,
          kind: 'asset',
          label: raw,
          subLabel: 'Entitas mentah (Alias OFF)',
          matchIds: [raw],
          properties: [
            ['ID Mentah Sumber', raw],
            ['Resolusi Alias', 'OFF'],
          ],
        });
      }
    }

    const attrNodes = new Map<string, GraphNode>();
    const addAttr = (kind: NodeKind, value: string, evKey: string) => {
      if (!value) return;
      const aKey = `${kind}:${value}`;
      if (!attrNodes.has(aKey)) {
        attrNodes.set(aKey, {
          key: aKey,
          kind,
          label: value,
          matchIds: [],
          properties: [
            ['Kategori', KIND_STYLE[kind].label],
            ['Nilai', value],
          ],
        });
      }
      edges.push({ from: evKey, to: aKey });
    };

    for (const ev of graph.events) {
      const evKey = `event:${ev.id}`;
      const fromKey =
        assetKeyMap.get(graph.resolve_alias ? graph.selected_asset : ev.raw) ??
        `asset:${graph.selected_asset}`;

      nodes.push({
        key: evKey,
        kind: 'event',
        label: `Event ${ev.id.slice(-6)}`,
        subLabel: `${ev.date} · ${ev.mode}`,
        matchIds: [ev.id],
        properties: [
          ['Event ID', ev.id],
          ['Tanggal', ev.date],
          ['Nama Mentah', ev.raw],
          ['Failure Mode', ev.mode],
          ['Penyebab', ev.cause],
          ['Gejala', ev.symptom],
          ['Tindakan', ev.action],
        ],
        sourceRef: {
          file: ev.source_file,
          row: ev.source_row,
          snippet: ev.snippet,
        },
      });
      edges.push({ from: fromKey, to: evKey });

      addAttr('mode', ev.mode, evKey);
      addAttr('cause', ev.cause, evKey);
      addAttr('symptom', ev.symptom, evKey);
      addAttr('action', ev.action, evKey);
    }

    nodes.push(...attrNodes.values());
    return { nodes, edges };
  }, [graph]);

  const layout = useMemo(() => {
    const byCol: Record<number, GraphNode[]> = { 0: [], 1: [], 2: [] };
    for (const n of model.nodes) {
      if (n.kind === 'asset') byCol[0].push(n);
      else if (n.kind === 'event') byCol[1].push(n);
      else byCol[2].push(n);
    }
    const pos = new Map<string, { x: number; y: number }>();
    const GAP = 12;
    let maxH = 220;

    for (const col of [0, 1, 2] as const) {
      const list = byCol[col];
      let y = 16;
      for (const n of list) {
        pos.set(n.key, { x: COL_X[col], y });
        y += NODE_H + GAP;
      }
      maxH = Math.max(maxH, y + 10);
    }
    return { pos, height: maxH };
  }, [model.nodes]);

  const highlightSet = useMemo(() => {
    if (hoveredKey) {
      const related = new Set([hoveredKey]);
      for (const e of model.edges) {
        if (e.from === hoveredKey) related.add(e.to);
        if (e.to === hoveredKey) related.add(e.from);
      }
      return related;
    }
    if (highlightIds.length > 0) {
      const idSet = new Set(highlightIds);
      const matched = new Set<string>();
      for (const n of model.nodes) {
        if (n.matchIds.some((id) => idSet.has(id))) {
          matched.add(n.key);
        }
      }
      if (matched.size > 0) {
        for (const e of model.edges) {
          if (matched.has(e.from)) matched.add(e.to);
          if (matched.has(e.to)) matched.add(e.from);
        }
        return matched;
      }
    }
    return null;
  }, [hoveredKey, highlightIds, model]);

  return (
    <section className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/50">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-5 py-3">
        <div className="flex items-center gap-2">
          <Network className="h-4 w-4 text-teal-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Knowledge Graph (Fuseki /valhall)
          </h2>
        </div>

        <select
          value={selectedAsset ?? graph?.selected_asset ?? ''}
          onChange={(e) => {
            setSelectedNode(null);
            onSelectAsset(e.target.value);
          }}
          aria-label="Pilih aset pada graf"
          className="max-w-[290px] rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200 focus:border-teal-500 focus:outline-none"
        >
          {(graph?.assets ?? []).map((a) => (
            <option key={a.code} value={a.code}>
              {a.code} ({a.event_count} event) — {a.name}
            </option>
          ))}
        </select>
      </div>

      <div className="flex flex-col gap-4 p-5">
        {model.nodes.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-700 bg-slate-950/50 px-4 py-12 text-center text-xs text-slate-500">
            Memuat graf pengetahuan dari Apache Jena Fuseki...
          </div>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/60">
            <svg
              viewBox={`0 0 ${SVG_W} ${layout.height}`}
              className="block h-auto w-full min-w-[680px]"
            >
              {model.edges.map((e) => {
                const p1 = layout.pos.get(e.from);
                const p2 = layout.pos.get(e.to);
                if (!p1 || !p2) return null;
                const x1 = p1.x + NODE_W;
                const y1 = p1.y + NODE_H / 2;
                const x2 = p2.x;
                const y2 = p2.y + NODE_H / 2;
                const active =
                  !highlightSet ||
                  (highlightSet.has(e.from) && highlightSet.has(e.to));
                return (
                  <path
                    key={`${e.from}->${e.to}`}
                    d={`M ${x1} ${y1} C ${x1 + 36} ${y1}, ${x2 - 36} ${y2}, ${x2} ${y2}`}
                    fill="none"
                    stroke={active ? '#475569' : '#1e293b'}
                    strokeWidth={active ? 1.5 : 1}
                    opacity={active ? 1 : 0.25}
                  />
                );
              })}

              {model.nodes.map((n) => {
                const p = layout.pos.get(n.key);
                if (!p) return null;
                const style = KIND_STYLE[n.kind];
                const dimmed = !!highlightSet && !highlightSet.has(n.key);
                const isSelected = selectedNode?.key === n.key;
                return (
                  <g
                    key={n.key}
                    transform={`translate(${p.x}, ${p.y})`}
                    opacity={dimmed ? 0.2 : 1}
                    onMouseEnter={() => setHoveredKey(n.key)}
                    onMouseLeave={() => setHoveredKey(null)}
                    onClick={() => setSelectedNode(isSelected ? null : n)}
                    style={{ cursor: 'pointer' }}
                  >
                    <title>
                      {n.subLabel ? `${n.label} — ${n.subLabel}` : n.label}
                    </title>
                    <rect
                      width={NODE_W}
                      height={NODE_H}
                      rx={7}
                      fill={style.fill}
                      stroke={isSelected ? '#ffffff' : style.stroke}
                      strokeWidth={isSelected ? 2 : 1}
                    />
                    <circle cx={12} cy={NODE_H / 2} r={4} fill={style.dot} />
                    <text
                      x={22}
                      y={n.subLabel ? 14 : NODE_H / 2 + 3}
                      fontSize={10.5}
                      fontWeight={600}
                      fill={style.text}
                    >
                      {n.label.length > 22
                        ? `${n.label.slice(0, 21)}…`
                        : n.label}
                    </text>
                    {n.subLabel && (
                      <text x={22} y={27} fontSize={9} fill="#94a3b8">
                        {n.subLabel.length > 26
                          ? `${n.subLabel.slice(0, 25)}…`
                          : n.subLabel}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 px-1">
          {(Object.keys(KIND_STYLE) as NodeKind[]).map((kind) => (
            <span
              key={kind}
              className="flex items-center gap-1.5 text-[11px] text-slate-400"
            >
              <span
                className="inline-block h-2 w-2 rounded-full"
                style={{ backgroundColor: KIND_STYLE[kind].dot }}
              />
              {KIND_STYLE[kind].label}
            </span>
          ))}
          <span className="ml-auto text-[11px] text-slate-500">
            Menampilkan maks 12 event terbaru aset terpilih
          </span>
        </div>

        {selectedNode && (
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className="inline-block h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: KIND_STYLE[selectedNode.kind].dot }}
                />
                <span className="text-sm font-semibold text-slate-100">
                  {selectedNode.label}
                </span>
                <span className="rounded border border-slate-700 px-1.5 py-0.5 text-[10px] uppercase text-slate-400">
                  {KIND_STYLE[selectedNode.kind].label}
                </span>
              </div>
              <button
                type="button"
                onClick={() => setSelectedNode(null)}
                aria-label="Tutup inspector"
                className="rounded p-1 text-slate-500 hover:bg-slate-800 hover:text-slate-300"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-xs">
              {selectedNode.properties.map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="text-slate-500">{k}</dt>
                  <dd className="text-slate-200">{v}</dd>
                </div>
              ))}
            </dl>

            {selectedNode.sourceRef && (
              <div className="mt-3 rounded-md border border-teal-500/30 bg-teal-500/5 p-3 text-xs">
                <div className="mb-1 flex items-center gap-1.5 font-semibold text-teal-300">
                  <FileText className="h-3.5 w-3.5" />
                  SourceRecord: {selectedNode.sourceRef.file} (
                  {selectedNode.sourceRef.row})
                </div>
                <p className="font-mono text-[11px] text-slate-300">
                  {selectedNode.sourceRef.snippet}
                </p>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
