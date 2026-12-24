import { useState } from 'react';
import {
  AlertCircle,
  Bot,
  Code2,
  FileText,
  Send,
  Sparkles,
  User,
} from 'lucide-react';
import { streamChat } from '@/api/client';
import type { CQSummary, ChatFactsPayload } from '@/api/client';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  cqId?: string;
  facts?: ChatFactsPayload;
  streaming?: boolean;
}

interface ChatPanelProps {
  cqs: CQSummary[];
  resolveAlias: boolean;
  onHighlightFromChat: (ids: string[], assetCode?: string | null) => void;
}

export default function ChatPanel({
  cqs,
  resolveAlias,
  onHighlightFromChat,
}: ChatPanelProps) {
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [expandedSparqlId, setExpandedSparqlId] = useState<string | null>(null);

  const sendQuestion = async (questionText: string) => {
    const q = questionText.trim();
    if (!q || busy) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      text: q,
    };
    const botId = `a-${Date.now() + 1}`;
    const botPlaceholder: ChatMessage = {
      id: botId,
      role: 'assistant',
      text: '',
      streaming: true,
    };

    setMessages((prev) => [...prev, userMsg, botPlaceholder]);
    setInput('');
    setBusy(true);

    let activeAssetHint: string | null | undefined = null;

    try {
      await streamChat(q, resolveAlias, {
        onMeta: (meta) => {
          activeAssetHint = meta.asset_code;
          setMessages((prev) =>
            prev.map((m) => (m.id === botId ? { ...m, cqId: meta.cq_id } : m))
          );
        },
        onFacts: (facts) => {
          setMessages((prev) =>
            prev.map((m) => (m.id === botId ? { ...m, facts } : m))
          );
          if (facts.found) {
            onHighlightFromChat(facts.highlight_ids, activeAssetHint);
          }
        },
        onToken: (tok) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === botId ? { ...m, text: m.text + tok } : m
            )
          );
        },
        onDone: () => {
          setMessages((prev) =>
            prev.map((m) => (m.id === botId ? { ...m, streaming: false } : m))
          );
        },
      });
    } catch (err) {
      const errMsg =
        err instanceof Error ? err.message : 'Gagal menghubungi backend';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botId
            ? { ...m, text: `Error: ${errMsg}`, streaming: false }
            : m
        )
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/50">
      <div className="flex items-center justify-between gap-2 border-b border-slate-800 px-5 py-3">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-teal-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Chatbot GraphRAG Lokal (CQ-03, CQ-05, CQ-09)
          </h2>
        </div>
        <span className="rounded-full border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] text-slate-400">
          Streaming SSE
        </span>
      </div>

      <div className="flex flex-col gap-4 p-5">
        {/* Quick CQ chips */}
        <div className="flex flex-wrap gap-1.5">
          {cqs.map((cq) => (
            <button
              key={cq.id}
              type="button"
              disabled={busy}
              onClick={() => void sendQuestion(cq.sample_question)}
              title={cq.sample_question}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-950/70 px-2.5 py-1 text-[11px] font-medium text-slate-300 transition-colors hover:border-teal-500/60 hover:text-teal-300 disabled:opacity-50"
            >
              <Sparkles className="h-3 w-3 text-teal-400" />
              <span className="font-mono text-teal-400">{cq.id}</span>
              <span>{cq.title}</span>
            </button>
          ))}
        </div>

        {/* Conversation feed */}
        <div className="flex max-h-[480px] min-h-[260px] flex-col gap-3 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950/50 p-4">
          {messages.length === 0 && (
            <div className="my-auto text-center text-xs text-slate-500">
              Ajukan pertanyaan terkait kegagalan berulang (CQ-03), tren bulanan
              per area (CQ-05), atau gejala sebelum gagal (CQ-09), atau klik
              salah satu tombol cepat di atas.
            </div>
          )}

          {messages.map((m) => (
            <div
              key={m.id}
              className={`flex flex-col gap-2 rounded-lg border p-3.5 text-xs ${
                m.role === 'user'
                  ? 'ml-8 border-teal-500/30 bg-teal-500/10 text-slate-100'
                  : m.facts && !m.facts.found
                    ? 'mr-4 border-amber-500/30 bg-amber-500/5 text-amber-100'
                    : 'mr-4 border-slate-800 bg-slate-900/90 text-slate-200'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold">
                  {m.role === 'user' ? (
                    <>
                      <User className="h-3.5 w-3.5 text-teal-400" />
                      Anda
                    </>
                  ) : (
                    <>
                      {m.facts && !m.facts.found ? (
                        <AlertCircle className="h-3.5 w-3.5 text-amber-400" />
                      ) : (
                        <Bot className="h-3.5 w-3.5 text-teal-400" />
                      )}
                      PetroOnto Assistant
                    </>
                  )}
                </span>
                {m.cqId && (
                  <span className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 font-mono text-[10px] text-teal-400">
                    {m.cqId}
                  </span>
                )}
              </div>

              <p className="whitespace-pre-wrap leading-relaxed">
                {m.text || (m.streaming ? 'Menyusun jawaban...' : '')}
              </p>

              {/* Facts Table */}
              {m.facts && m.facts.found && m.facts.rows.length > 0 && (
                <div className="mt-1 overflow-x-auto rounded border border-slate-800">
                  <table className="w-full text-left text-[11px]">
                    <thead className="bg-slate-950/80 text-slate-400">
                      <tr>
                        {m.facts.columns.map((c) => (
                          <th key={c} className="px-2.5 py-1.5 font-semibold">
                            {c}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {m.facts.rows.slice(0, 6).map((row, idx) => (
                        <tr
                          key={idx}
                          className="border-t border-slate-800/70 text-slate-200"
                        >
                          {Object.entries(row)
                            .filter(([k]) => k !== 'event_ids')
                            .map(([k, val]) => (
                              <td key={k} className="px-2.5 py-1.5">
                                {String(val)}
                              </td>
                            ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* SourceRecord Citations */}
              {m.facts && m.facts.sources.length > 0 && (
                <div className="mt-1 flex flex-wrap items-center gap-1.5">
                  <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-slate-400">
                    <FileText className="h-3 w-3 text-teal-400" />
                    SourceRecord:
                  </span>
                  {m.facts.sources.slice(0, 5).map((s) => (
                    <span
                      key={s.ref}
                      className="rounded border border-teal-500/30 bg-teal-500/10 px-1.5 py-0.5 font-mono text-[10px] text-teal-300"
                    >
                      {s.ref}
                    </span>
                  ))}
                </div>
              )}

              {/* Collapsible SPARQL */}
              {m.facts && m.facts.sparql_used && (
                <div>
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedSparqlId((prev) =>
                        prev === m.id ? null : m.id
                      )
                    }
                    className="inline-flex items-center gap-1 text-[10px] font-medium text-slate-400 hover:text-teal-300"
                  >
                    <Code2 className="h-3 w-3" />
                    {expandedSparqlId === m.id
                      ? 'Sembunyikan SPARQL'
                      : 'Lihat SPARQL yang dieksekusi'}
                  </button>
                  {expandedSparqlId === m.id && (
                    <pre className="mt-1.5 overflow-x-auto rounded border border-slate-800 bg-slate-950 p-2.5 font-mono text-[10px] text-teal-200/90">
                      <code>{m.facts.sparql_used}</code>
                    </pre>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Input box */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void sendQuestion(input);
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Tulis pertanyaan (mis. Peralatan mana yang gagal berulang?)..."
            className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:border-teal-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={busy || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-500 px-3.5 py-2 text-xs font-semibold text-slate-950 transition-colors hover:bg-teal-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            Kirim
          </button>
        </form>
      </div>
    </section>
  );
}
