"""Project memory index (Windows build, phase 2 of BACKLOG.md): a local semantic index of what
was said in the project's meetings, for "Ask all your meetings" and Beautify's prior knowledge.

What is indexed, per project (projects/<P>/memory/):
  - every fact of sessions/<sid>/facts.md (insights.py): one entry per [Fnn] card
  - the summary of each session (summary.md), one entry per section
Only sessions from the setting memory_since on (default 2026-12-18: earlier recordings are a
closed phase). The index follows the files: search() first re-reads what changed (a new or edited
facts file, a moved or deleted session), so nothing has to call it at the right moment.

Embeddings: intfloat/multilingual-e5-small (Spanish and English, 384 dims), on the CPU with
transformers + torch, downloaded once to the Hugging Face cache (~470 MB). The text never leaves
the computer.

  memory/index.jsonl  one JSON line per entry: sid, kind, ref, text, meta
  memory/vectors.npy  float16 (N, 384), normalized, in the order of index.jsonl
  memory/state.json   {sid: signature of its files} to tell what changed

  python memindex.py <project> "<question>"      # search from the command line
"""

from __future__ import annotations

import json
import re
import sys
import threading
from pathlib import Path

import numpy as np

import sessions as S

MODEL_ID = "intfloat/multilingual-e5-small"
DIM = 384
MAX_TOKENS = 512
DEFAULT_SINCE = "2026-12-18"
_model = None
_lock = threading.Lock()
_index_locks: dict[str, threading.Lock] = {}

FACT_SPLIT = re.compile(r"^(?=## |### \[F\d+\])", re.M)
FIELD = lambda name, block: (re.search(rf"^- \*\*(?:{name}):\*\*\s*(.*)$", block, re.M | re.I) or [None, ""])[1].strip()  # noqa: E731


# ── model ────────────────────────────────────────────────────────────────────

def _load_model():
    global _model
    with _lock:
        if _model is None:
            import torch
            from transformers import AutoModel, AutoTokenizer
            torch.set_num_threads(max(1, min(4, (torch.get_num_threads() or 4))))
            tok = AutoTokenizer.from_pretrained(MODEL_ID)
            mdl = AutoModel.from_pretrained(MODEL_ID)
            mdl.eval()
            _model = (tok, mdl)
    return _model


def embed(texts: list[str], kind: str = "passage", batch: int = 16) -> np.ndarray:
    """Normalized embeddings; kind is "query" for questions, "passage" for what is searched."""
    if not texts:
        return np.zeros((0, DIM), np.float32)
    import torch
    tok, mdl = _load_model()
    out = []
    for i in range(0, len(texts), batch):
        chunk = [f"{kind}: {t}" for t in texts[i:i + batch]]
        enc = tok(chunk, padding=True, truncation=True, max_length=MAX_TOKENS, return_tensors="pt")
        with torch.no_grad():
            h = mdl(**enc).last_hidden_state
        m = enc["attention_mask"].unsqueeze(-1).float()
        v = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
        v = torch.nn.functional.normalize(v, dim=-1)
        out.append(v.numpy().astype(np.float32))
    return np.concatenate(out)


# ── what a session contributes ───────────────────────────────────────────────

def _since() -> str:
    return (S.load_settings().get("memory_since") or DEFAULT_SINCE).replace("-", "")


def _sessions(project: str) -> list[str]:
    root = S.project_dir(project) / "sessions"
    if not root.is_dir():
        return []
    since = _since()
    return sorted(d.name for d in root.iterdir()
                  if d.is_dir() and d.name[:8] >= since and ((d / "facts.md").exists() or (d / "summary.md").exists()))


def _signature(project: str, sid: str) -> str:
    d = S.session_dir(project, sid)
    parts = []
    for name in ("facts.md", "summary.md", "meta.json"):
        p = d / name
        parts.append(f"{p.stat().st_mtime_ns}:{p.stat().st_size}" if p.exists() else "-")
    return "|".join(parts)


def _session_label(project: str, sid: str) -> tuple[str, str]:
    dt = S.sid_datetime(sid)
    return (S.session_title(project, sid) or sid), (dt.strftime("%Y-%m-%d %H:%M") if dt else sid)


def session_entries(project: str, sid: str) -> list[dict]:
    d = S.session_dir(project, sid)
    title, when = _session_label(project, sid)
    entries = []
    facts = d / "facts.md"
    if facts.exists():
        text = re.sub(r"\A---\n.*?\n---\n?", "", facts.read_text(encoding="utf-8", errors="replace"), flags=re.S)
        topic = ""
        for block in FACT_SPLIT.split(text):
            h2 = re.match(r"## (.*)", block)
            if h2:
                topic = re.sub(r"^\d+\.\s*", "", h2.group(1)).strip()
                continue
            h3 = re.match(r"### \[(F\d+)\]\s*(.*)", block)
            if not h3:
                continue
            speaker = FIELD("Speaker|Hablante", block)
            statement = FIELD("Statement|Declaración", block)
            context = FIELD("Context|Contexto", block)
            quote = FIELD("Quote|Cita", block).strip("*\" ")
            ts = FIELD("Timestamp|Momento|Hora", block).replace("`", "")
            tags = re.findall(r"#((?:type|topic)/[a-z0-9][a-z0-9._-]*)", block)
            body = f"{h3.group(2).strip()}. {speaker}: {statement}"
            if context:
                body += f" (Contexto: {context})"
            entries.append({"sid": sid, "kind": "fact", "ref": h3.group(1), "text": body,
                            "meta": {"title": title, "when": when, "speaker": speaker, "time": ts, "topic": topic,
                                     "quote": quote, "tags": tags}})
    summ = d / "summary.md"
    if summ.exists():
        text = summ.read_text(encoding="utf-8", errors="replace")
        for sec in re.split(r"(?m)^(?=## )", text):
            m = re.match(r"## (.*)\n(.*)", sec, re.S)
            if not m or not m.group(2).strip():
                continue
            entries.append({"sid": sid, "kind": "summary", "ref": m.group(1).strip(),
                            "text": f"{m.group(1).strip()}: {' '.join(m.group(2).split())}"[:2000],
                            "meta": {"title": title, "when": when}})
    return entries


# ── the index ────────────────────────────────────────────────────────────────

def _dir(project: str) -> Path:
    return S.project_dir(project) / "memory"


def _load(project: str) -> tuple[list[dict], np.ndarray, dict]:
    d = _dir(project)
    rows = []
    if (d / "index.jsonl").exists():
        rows = [json.loads(l) for l in (d / "index.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    vec = np.load(d / "vectors.npy").astype(np.float32) if (d / "vectors.npy").exists() and rows else np.zeros((0, DIM), np.float32)
    if len(vec) != len(rows):
        rows, vec = [], np.zeros((0, DIM), np.float32)
    state = S._read_json(d / "state.json", {}) if rows else {}
    return rows, vec, state


def _save(project: str, rows: list[dict], vec: np.ndarray, state: dict):
    d = _dir(project)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "index.jsonl.tmp"
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    S.replace_file(tmp, d / "index.jsonl")
    tmpv = d / "vectors.tmp.npy"
    np.save(tmpv, vec.astype(np.float16))
    S.replace_file(tmpv, d / "vectors.npy")
    S._write_json(d / "state.json", state)


def update(project: str) -> dict:
    """Bring the project's index up to date with its sessions' facts and summaries."""
    lock = _index_locks.setdefault(project, threading.Lock())
    with lock:
        rows, vec, state = _load(project)
        want = {sid: _signature(project, sid) for sid in _sessions(project)}
        stale = {sid for sid in set(state) | set(want) if state.get(sid) != want.get(sid)}
        if not stale:
            return {"entries": len(rows), "sessions": len(want), "changed": 0}
        keep = [i for i, r in enumerate(rows) if r["sid"] not in stale]
        rows, vec = [rows[i] for i in keep], vec[keep] if len(keep) else np.zeros((0, DIM), np.float32)
        new = [e for sid in sorted(stale & set(want)) for e in session_entries(project, sid)]
        if new:
            nv = embed([e["text"] for e in new])
            rows += new
            vec = np.concatenate([vec, nv]) if len(vec) else nv
        _save(project, rows, vec, want)
        return {"entries": len(rows), "sessions": len(want), "changed": len(stale)}


def search(project: str, queries: list[str] | str, k: int = 12, exclude_sid: str = "",
           min_score: float = 0.75, spread: float = 0.07, kinds: tuple = ("fact", "summary")) -> list[dict]:
    """Best entries for the queries (max over the queries), most similar first: at most k, above
    min_score and within `spread` of the best one (e5 scores sit close together)."""
    if isinstance(queries, str):
        queries = [queries]
    queries = [q for q in queries if q and q.strip()]
    update(project)
    rows, vec, _ = _load(project)
    if not rows or not queries:
        return []
    qv = embed(queries, "query")
    scores = (vec @ qv.T).max(axis=1)
    order = np.argsort(-scores)
    floor = max(min_score, float(scores[order[0]]) - spread)
    out = []
    for i in order:
        r = rows[i]
        if scores[i] < floor or len(out) >= k:
            break
        if (exclude_sid and r["sid"] == exclude_sid) or r["kind"] not in kinds:
            continue
        out.append({**r, "score": round(float(scores[i]), 3)})
    return out


def cite(hit: dict) -> str:
    m = hit["meta"]
    where = f'«{m["title"]}» ({m["when"]}'
    if hit["kind"] == "fact":
        where += f', {m["time"]}' if m.get("time") else ""
        where += f', {hit["ref"]})'
    else:
        where += f', resumen: {hit["ref"]})'
    return where


def prompt_block(hits: list[dict]) -> str:
    """Hits as prompt lines: where it was said, then what."""
    lines = []
    for h in hits:
        line = f"- {cite(h)}: {h['text']}"
        if h["kind"] == "fact" and h["meta"].get("quote"):
            line += f' — cita: "{h["meta"]["quote"]}"'
        lines.append(line)
    return "\n".join(lines)


def ask_block(project: str, sid: str, question: str, k: int = 12) -> str:
    """For Ask: what the project's meetings (this one included) said about the question, as a prompt
    section; "" when the index has nothing or fails (Ask then works as before)."""
    try:
        hits = search(project, question, k=k)
    except Exception as e:                      # the model can't load, a file is busy…
        print(f"[memory] search failed for {project}: {e}", file=sys.stderr)
        return ""
    if not hits:
        return ""
    return ("\n\n<project_memory>\nWhat the meetings of this project said that relates to the question (local "
            "search over each meeting's facts and summary; \"this meeting\" is " + sid + "). When the question is "
            "about earlier meetings or the project as a whole, answer from these and cite each point with its "
            "meeting, date and time as given; say when they don't answer it. Don't mention this search.\n"
            + prompt_block(hits) + "\n</project_memory>")


def prior_block(project: str, sid: str, transcript: str, k: int = 30) -> str:
    """For Beautify: what EARLIER meetings of the project said about this meeting's topics, so the
    NEW / CONFIRMS / UPDATES callouts can name the meeting and date. "" when there is nothing."""
    try:
        hits = search(project, transcript_queries(transcript), k=k * 3, min_score=0.78, spread=0.12)
    except Exception as e:
        print(f"[memory] prior search failed for {project}/{sid}: {e}", file=sys.stderr)
        return ""
    hits = [h for h in hits if h["sid"] < sid][:k]
    return prompt_block(hits) if hits else ""


def transcript_queries(text: str, n: int = 12, size: int = 900) -> list[str]:
    """Spread the transcript into n pieces to search with (Beautify's prior knowledge)."""
    body = re.sub(r"(?m)^\[\d{2}:\d{2}:\d{2}\]\s*(\[[^\]]+\]\s*)?", "", text)
    body = re.sub(r"\[screenshot:[^\]]*\]", "", body)
    body = " ".join(body.split())
    if not body:
        return []
    step = max(size, len(body) // n)
    return [body[i:i + size] for i in range(0, len(body), step)][:n]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 3:
        print('python memindex.py <project> "<question>"')
        sys.exit(2)
    print(update(sys.argv[1]))
    for h in search(sys.argv[1], sys.argv[2]):
        print(f"{h['score']:.3f}  {cite(h)}  {h['text'][:140]}")


if __name__ == "__main__":
    main()
