"use client";
import { useCallback, useEffect, useState } from "react";
import Chat from "@/components/Chat";
import Sidebar from "@/components/Sidebar";
import Sources from "@/components/Sources";
import { getHealth, Source } from "@/lib/api";

export default function Home() {
  const [health, setHealth] = useState<{ llm: string; chunks: number } | null>(null);
  const [sources, setSources] = useState<Source[]>([]);
  const [active, setActive] = useState<number | null>(null);

  const refresh = useCallback(() => getHealth().then(setHealth).catch(() => setHealth(null)), []);
  useEffect(() => { refresh(); }, [refresh]);

  return (
    <>
      <header>
        <div className="logo">R</div>
        <div><h1>Enterprise RAG</h1><small>Hybrid search · reranking · local LLM</small></div>
        <div className="pills">
          <span className={`pill ${health ? "ok" : ""}`}>{health ? health.llm : "backend offline"}</span>
          <span className="pill">{(health?.chunks ?? 0).toLocaleString()} chunks</span>
        </div>
      </header>
      <div className="layout">
        <Sidebar onChange={refresh} />
        <Chat onSources={(s) => { setSources(s); setActive(null); }} onCite={setActive} />
        <Sources sources={sources} active={active} />
      </div>
    </>
  );
}
