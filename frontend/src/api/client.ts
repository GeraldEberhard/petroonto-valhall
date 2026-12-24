export interface HealthInfo {
  status: string;
  site_id: string;
  site_label: string;
  data_badge: string;
  fuseki_triples: number;
  qdrant_points: number;
  llm_model: string;
  embed_model: string;
  valid_areas: string[];
}

export interface GraphAssetSummary {
  code: string;
  name: string;
  area: string;
  sap: string;
  event_count: number;
}

export interface GraphEventItem {
  id: string;
  asset: string;
  raw: string;
  date: string;
  mode: string;
  cause: string;
  symptom: string;
  action: string;
  source_file: string;
  source_row: string;
  snippet: string;
}

export interface GraphResponse {
  selected_asset: string | null;
  resolve_alias: boolean;
  assets: GraphAssetSummary[];
  events: GraphEventItem[];
}

export interface CQSummary {
  id: string;
  title: string;
  sample_question: string;
}

export interface ChatFactsPayload {
  found: boolean;
  cq_id?: string;
  columns: string[];
  rows: Record<string, unknown>[];
  sources: { ref: string }[];
  vector_contexts: {
    doc_type: string;
    source_file: string;
    source_page_or_row: string;
    text: string;
    score: string;
  }[];
  highlight_ids: string[];
  sparql_used: string;
}

export async function fetchHealth(): Promise<HealthInfo> {
  const res = await fetch('/api/health');
  if (!res.ok) throw new Error(`Health HTTP ${res.status}`);
  return res.json() as Promise<HealthInfo>;
}

export async function fetchGraph(
  asset: string | null,
  resolveAlias: boolean
): Promise<GraphResponse> {
  const params = new URLSearchParams({
    resolve_alias: String(resolveAlias),
    limit: '12',
  });
  if (asset) params.set('asset', asset);
  const res = await fetch(`/api/graph?${params.toString()}`);
  if (!res.ok) throw new Error(`Graph HTTP ${res.status}`);
  return res.json() as Promise<GraphResponse>;
}

export async function fetchCQs(): Promise<CQSummary[]> {
  const res = await fetch('/api/cqs');
  if (!res.ok) throw new Error(`CQs HTTP ${res.status}`);
  return res.json() as Promise<CQSummary[]>;
}

export interface StreamHandlers {
  onMeta?: (meta: { cq_id: string; asset_code?: string | null }) => void;
  onFacts?: (facts: ChatFactsPayload) => void;
  onToken?: (text: string) => void;
  onDone?: () => void;
}

export async function streamChat(
  question: string,
  resolveAlias: boolean,
  handlers: StreamHandlers
): Promise<void> {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, resolve_alias: resolveAlias }),
  });
  if (!res.ok || !res.body) {
    throw new Error(`Chat HTTP ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const dispatchBlock = (block: string) => {
    let eventName = 'message';
    const dataLines: string[] = [];
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    const payload = JSON.parse(dataLines.join('\n')) as Record<string, unknown>;
    if (eventName === 'meta') {
      handlers.onMeta?.(payload as { cq_id: string; asset_code?: string | null });
    } else if (eventName === 'facts') {
      handlers.onFacts?.(payload as unknown as ChatFactsPayload);
    } else if (eventName === 'token') {
      handlers.onToken?.(String(payload.text ?? ''));
    } else if (eventName === 'done') {
      handlers.onDone?.();
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split('\n\n');
    buffer = parts.pop() ?? '';
    for (const part of parts) {
      if (part.trim()) dispatchBlock(part);
    }
  }
  if (buffer.trim()) dispatchBlock(buffer);
}
