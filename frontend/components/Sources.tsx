"use client";
import { useEffect, useState } from "react";
import { Source } from "@/lib/api";

export default function Sources({ sources, active }: { sources: Source[]; active: number | null }) {
  const [open, setOpen] = useState<number | null>(null);

  useEffect(() => {
    if (active) document.getElementById(`src-${active}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [active]);

  const scores = sources.map((s) => s.score);
  const lo = Math.min(...scores), hi = Math.max(...scores);

  return (
    <aside className="right">
      <h2>Retrieved sources</h2>
      {sources.length === 0 && <div className="empty">Sources for each answer appear here.</div>}
      {sources.map((s, i) => (
        <div key={i} id={`src-${i + 1}`} className={`src ${active === i + 1 ? "hl" : ""}`}>
          <div className="top">
            <span className="n">{i + 1}</span>
            <span className="file">{s.source}{s.page ? ` · p.${s.page}` : ""}</span>
          </div>
          <div className="bar"><i style={{ width: `${30 + ((s.score - lo) / (hi - lo || 1)) * 70}%` }} /></div>
          <p className={open === i ? "open" : ""} onClick={() => setOpen(open === i ? null : i)}>{s.text}</p>
        </div>
      ))}
    </aside>
  );
}
