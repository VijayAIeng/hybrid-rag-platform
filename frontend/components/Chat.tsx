"use client";
import { useEffect, useRef, useState } from "react";
import { Source, streamChat, Turn } from "@/lib/api";

type Msg = { role: "user" | "bot"; text: string; info?: string; pending?: boolean };

const EXAMPLES = [
  "Summarize the main points of the uploaded documents",
  "What are the key policies or rules mentioned?",
  "List any deadlines, dates or numbers I should know",
];

function Answer({ text, onCite }: { text: string; onCite: (n: number) => void }) {
  return (
    <>
      {text.split(/(\[\d+\])/g).map((part, i) => {
        const n = part.match(/^\[(\d+)\]$/);
        return n ? <button key={i} className="cite" onClick={() => onCite(+n[1])}>{n[1]}</button> : part;
      })}
    </>
  );
}

export default function Chat({ onSources, onCite }: { onSources: (s: Source[]) => void; onCite: (n: number) => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const history = useRef<Turn[]>([]);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs]);

  async function ask(text: string) {
    if (!text.trim() || busy) return;
    setBusy(true);
    setQ("");
    setMsgs((m) => [...m, { role: "user", text }, { role: "bot", text: "", pending: true }]);
    const patch = (p: Partial<Msg>) => setMsgs((m) => m.map((x, i) => (i === m.length - 1 ? { ...x, ...p } : x)));

    let answer = "", count = 0, retrieval = 0;
    try {
      await streamChat(text, history.current, {
        sources: (s) => { count = s.length; onSources(s); },
        meta: (d) => { retrieval = d.retrieval_ms; },
        token: (t) => { answer += t; patch({ text: answer, pending: false }); },
        done: (d) => patch({ info: `${count} sources · retrieved in ${retrieval} ms · answered in ${(d.total_ms / 1000).toFixed(1)} s` }),
      });
      history.current.push({ role: "user", content: text }, { role: "assistant", content: answer });
    } catch (e) {
      patch({ text: `Something went wrong: ${(e as Error).message}`, pending: false });
    }
    setBusy(false);
  }

  return (
    <main>
      <div className="chat">
        <div className="wrap">
          {msgs.length === 0 && (
            <div className="hero">
              <h2>Ask your documents anything</h2>
              <p>Answers are grounded in your files, with citations you can click.</p>
              <div className="chips">
                {EXAMPLES.map((e) => <button key={e} className="chip" onClick={() => ask(e)}>{e}</button>)}
              </div>
            </div>
          )}
          {msgs.map((m, i) =>
            m.role === "user" ? (
              <div key={i} className="msg user"><div className="bubble">{m.text}</div></div>
            ) : (
              <div key={i} className="msg bot">
                <div className="av">AI</div>
                <div>
                  <div className="bubble">
                    {m.pending ? <span className="dots"><span /><span /><span /></span> : <Answer text={m.text} onCite={onCite} />}
                  </div>
                  {m.info && (
                    <div className="meta">
                      <span>{m.info}</span>
                      <button onClick={() => navigator.clipboard.writeText(m.text)}>Copy</button>
                    </div>
                  )}
                </div>
              </div>
            )
          )}
          <div ref={end} />
        </div>
      </div>
      <form onSubmit={(e) => { e.preventDefault(); ask(q); }}>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask a question about your documents" />
        <button disabled={busy}>Send</button>
      </form>
    </main>
  );
}
