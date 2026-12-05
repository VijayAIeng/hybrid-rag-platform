"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { deleteDoc, Doc, listDocs, uploadFile } from "@/lib/api";

type Item = { id: string; name: string; state: "busy" | "ok" | "err"; msg: string };

export default function Sidebar({ onChange }: { onChange: () => void }) {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [queue, setQueue] = useState<Item[]>([]);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const load = useCallback(() => listDocs().then(setDocs).catch(() => setDocs([])), []);
  useEffect(() => { load(); }, [load]);

  async function upload(files: File[]) {
    for (const f of files) {
      const id = `${Date.now()}-${f.name}`;
      const set = (p: Partial<Item>) => setQueue((q) => q.map((x) => (x.id === id ? { ...x, ...p } : x)));
      setQueue((q) => [{ id, name: f.name, state: "busy", msg: "Indexing..." }, ...q]);
      try {
        const r = await uploadFile(f);
        set({ state: "ok", msg: `✓ ${r.chunks} chunks indexed` });
      } catch (e) {
        set({ state: "err", msg: (e as Error).message });
      }
      load();
      onChange();
    }
  }

  return (
    <aside className="left">
      <h2>Upload documents</h2>
      <div
        className={`drop ${over ? "over" : ""}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); upload([...e.dataTransfer.files]); }}
      >
        <b>Drop files here</b>or click to browse<br /><small>PDF, DOCX, TXT, MD</small>
      </div>
      <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.txt,.md"
        onChange={(e) => { upload([...(e.target.files ?? [])]); e.target.value = ""; }} />

      {queue.map((q) => (
        <div key={q.id} className={`row ${q.state}`}>
          <div className="name"><div>{q.name}</div><div className="sub">{q.msg}</div></div>
        </div>
      ))}

      <h2 style={{ marginTop: 22 }}>Library</h2>
      {docs.length === 0 && <div className="empty">No documents yet.</div>}
      {docs.map((d) => (
        <div key={d.source} className="row">
          <div className="name"><div>{d.source}</div><div className="sub">{d.chunks} chunks</div></div>
          <button className="x" title="Delete" onClick={async () => { await deleteDoc(d.source); load(); onChange(); }}>×</button>
        </div>
      ))}
    </aside>
  );
}
