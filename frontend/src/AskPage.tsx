import { useEffect, useRef, useState } from "react";
import { call } from "./native";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Search, AlertCircle, MessageSquare, Loader2 } from "lucide-react";

type Hit = {
  chat: string;
  sender: string;
  time: string;
  text: string;
  self: boolean;
  type: number;
};

type Answer = {
  ok: boolean;
  query: string;
  count: number;
  has_more: boolean;
  elapsed_ms: number;
  messages: Hit[];
  decode_errors: number;
};

type Sidecar = {
  available: boolean;
  ready?: boolean;
  path?: string;
  data_dir?: string;
  wxid?: string;
  key_state?: string;
  readable?: number;
  total?: number;
  reason?: string;
};

const SUGGESTIONS = ['付款', '快递', '合同', '地址'];

/**
 * Local retrieval page. Talks to an optional wxkit sidecar over the native
 * bridge. No network calls and no model calls: the query runs against the
 * user's own local database through the child process only.
 */
export function AskPage({ onError }: { onError: (error: unknown) => void }) {
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState(false);
  const [sidecar, setSidecar] = useState<Sidecar | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const sequence = useRef(0);
  const input = useRef<HTMLInputElement>(null);

  const check = () => {
    return call('ask_status')
      .then((result: Sidecar) => setSidecar(result))
      .catch(() => setSidecar({ available: false, reason: '无法读取检索组件状态' }));
  };

  useEffect(() => {
    void check();
    const focus = window.setTimeout(() => input.current?.focus(), 120);
    return () => window.clearTimeout(focus);
  }, []);

  const submit = (event?: React.FormEvent) => {
    event?.preventDefault();
    const text = query.trim();
    if (!text || busy) return;
    const ticket = ++sequence.current;
    setBusy(true);
    setAnswer(null);
    call('ask', { query: text, limit: 30 })
      .then((result: Answer) => {
        if (ticket === sequence.current) setAnswer(result);
      })
      .catch((error: unknown) => {
        if (ticket === sequence.current) onError(error);
      })
      .finally(() => {
        if (ticket === sequence.current) setBusy(false);
      });
  };

  const unusable = sidecar && (!sidecar.available || !sidecar.ready);
  const reason = sidecar?.reason || '';

  return (
    <section className="settings-stack">
      <header className="settings-card-heading">
        <h3>
          <Search />
          本地问一问
        </h3>
      </header>
      <p className="text-xs leading-relaxed text-muted-foreground">
        在你自己机器的聊天记录里找内容。检索全程在本机完成，不联网、不调用任何大模型，
        结果只给你看，不会被上传。
      </p>

      {sidecar && (
        <div className="grid gap-1 rounded-xl bg-muted/30 p-3 text-[11px] text-muted-foreground">
          {sidecar.available && sidecar.ready ? (
            <span>
              检索组件就绪 · 已读取 {sidecar.readable}/{sidecar.total} 个库
              {sidecar.wxid ? ` · ${sidecar.wxid}` : ''}
            </span>
          ) : (
            <span className="flex items-start gap-1.5 text-amber-700 dark:text-amber-300">
              <AlertCircle className="mt-0.5 h-3 w-3 shrink-0" />
              <span>
                {sidecar.available ? '检索组件在，但还不能读你的数据' : '没有找到检索组件'}
                {reason ? `：${reason}` : ''}
              </span>
            </span>
          )}
          {sidecar.available && sidecar.path && (
            <span className="break-all text-[10px] opacity-70">{sidecar.path}</span>
          )}
        </div>
      )}

      <form className="flex gap-2" onSubmit={submit}>
        <input
          ref={input}
          value={query}
          onChange={event => setQuery(event.target.value)}
          placeholder="输入关键词，比如「付款」「快递」「上周的合同」"
          aria-label="检索关键词"
          disabled={busy}
          className="min-w-0 flex-1 rounded-full border border-input bg-background px-4 py-2 text-sm outline-none transition focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-primary/20 disabled:opacity-60"
        />
        <Button
          type="submit"
          className="rounded-full"
          disabled={busy || !query.trim() || Boolean(unusable)}
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
          <span className="ml-1.5">检索</span>
        </Button>
      </form>

      {!answer && !busy && (
        <div className="flex flex-wrap gap-1.5">
          {SUGGESTIONS.map(word => (
            <button
              key={word}
              type="button"
              onClick={() => setQuery(word)}
              className="rounded-full border border-border px-2.5 py-1 text-[11px] text-muted-foreground transition hover:border-primary hover:text-primary"
            >
              {word}
            </button>
          ))}
        </div>
      )}

      {answer && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
            <Badge variant="secondary">{answer.count} 条</Badge>
            <span>用时 {(answer.elapsed_ms / 1000).toFixed(1)} 秒</span>
            {answer.has_more && <span>· 还有更多，可以换个更具体的关键词</span>}
            {answer.decode_errors > 0 && <span>· {answer.decode_errors} 条正文无法解析</span>}
          </div>
          {answer.count === 0 ? (
            <p className="rounded-xl bg-muted/30 p-4 text-xs text-muted-foreground">
              没有找到包含「{answer.query}」的消息。可以试试更短的词，或者只输一部分。
            </p>
          ) : (
            <ul className="space-y-2">
              {answer.messages.map((hit, index) => (
                <li key={index} className="rounded-xl border border-border/60 bg-muted/20 p-3">
                  <div className="mb-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground">
                    <MessageSquare className="h-3 w-3 shrink-0" />
                    <span className="font-medium text-foreground">{hit.chat || '未知会话'}</span>
                    {hit.sender && <span>· {hit.sender}</span>}
                    {hit.time && <span>· {hit.time}</span>}
                  </div>
                  <p className="whitespace-pre-wrap break-words text-[13px] leading-relaxed">
                    {hit.text}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
