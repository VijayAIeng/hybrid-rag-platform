export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Source = { source: string; page: number | null; score: number; text: string };
export type Turn = { role: "user" | "assistant"; content: string };
export type Doc = { source: string; chunks: number };

export const getHealth = (): Promise<{ llm: string; chunks: number }> =>
  fetch(`${API}/api/health`).then((r) => r.json());
export const listDocs = (): Promise<Doc[]> => fetch(`${API}/api/documents`).then((r) => r.json());
export const deleteDoc = (source: string) =>
  fetch(`${API}/api/documents?source=${encodeURIComponent(source)}`, { method: "DELETE" });

export async function uploadFile(file: File): Promise<{ chunks: number }> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch(`${API}/api/ingest`, { method: "POST", body: fd });
  const body = await res.json();
  if (!res.ok) throw new Error(body.detail ?? "upload failed");
  return body;
}

type Handlers = {
  sources: (s: Source[]) => void;
  meta: (m: { retrieval_ms: number }) => void;
  token: (t: string) => void;
  done: (d: { total_ms: number }) => void;
};

// reads the server-sent-event stream from /api/chat
export async function streamChat(message: string, history: Turn[], on: Handlers) {
  const res = await fetch(`${API}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, history }),
  });
  if (!res.ok || !res.body) throw new Error(`server returned ${res.status}`);

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const frames = buf.split("\n\n");
    buf = frames.pop() ?? "";
    for (const f of frames) {
      const event = f.match(/^event: (.*)$/m)?.[1] as keyof Handlers | undefined;
      const raw = f.match(/^data: (.*)$/m)?.[1];
      if (event && raw && on[event]) (on[event] as (d: unknown) => void)(JSON.parse(raw));
    }
  }
}
