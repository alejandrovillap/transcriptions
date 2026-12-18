"""Facts and summary (insights.py / insights_api.py) on a scratch data folder; Claude is faked."""

import asyncio
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(tempfile.mkdtemp(prefix="insights-"))
sys.path.insert(0, str(ROOT))

import sessions as S  # noqa: E402

S.PROJECTS_DIR = DATA / "projects"
S.WEBUI_DIR = DATA / ".webui"

import insights as I  # noqa: E402
import insights_api as A  # noqa: E402

SHEET = """---
title: "T"
facts_count: 9
tags_used: []
---

# T

## 1. Topic

### [F03] First
- **Speaker:** Ana (X)
- **Tags:** `#type/decision` `#topic/budget`

### [F07] Second
- **Speaker:** Bo (Y)
- **Tags:** `#type/metric`

## Open items
| ID | Owner | Item | Timestamp |
|---|---|---|---|
| F07 | Bo | check | `00:01:00` |
"""


def make_session(project="P", sid="20261201_100000"):
    t = S.transcript_path(project, sid)
    t.parent.mkdir(parents=True, exist_ok=True)
    t.write_text("[10:00:00] [Speaker 1] hola\n[10:00:05] [Speaker 2] adiós\n", encoding="utf-8")
    return project, sid


def test_tidy_facts_renumbers_and_counts():
    out = I.tidy_facts(SHEET)
    assert "### [F01] First" in out and "### [F02] Second" in out
    assert "facts_count: 2" in out
    assert '"topic/budget"' in out and '"type/metric"' in out
    assert "| F02 | Bo |" in out            # open item follows its fact


def test_generate_writes_file_and_state(monkeypatch):
    project, sid = make_session()
    prompts = []

    async def fake_ask(prompt, model, on_chars=None, register_proc=None):
        prompts.append(prompt)
        return SHEET, 0.01
    monkeypatch.setattr(I, "_ask", fake_ask)
    r = asyncio.run(I.generate(project, sid, "facts", {"beautify_model": "sonnet"}))
    assert r["count"] == 2 and r["cost"] == 0.01
    assert "(transcripción)" in prompts[0] and "hola" in prompts[0]
    info = I.session_insights(project, sid)
    assert info["facts"]["count"] == 2 and not info["facts"]["stale"] and info["summary"] is None
    # new speech makes it out of date
    with S.transcript_path(project, sid).open("a", encoding="utf-8") as f:
        f.write("[10:00:09] [Speaker 1] más\n")
    assert I.session_insights(project, sid)["facts"]["stale"]
    I.write_insight(project, sid, "facts", "editado")
    assert I.session_insights(project, sid)["facts"]["edited"]
    I.delete_insight(project, sid, "facts")
    assert I.session_insights(project, sid)["facts"] is None


def test_auto_after_final_only(monkeypatch):
    started = []
    monkeypatch.setattr(A, "_auto", lambda p, s: asyncio.sleep(0, started.append((p, s))))
    monkeypatch.setattr(S, "load_settings", lambda: {"auto_insights": True})

    async def go():
        await A.on_beautify_finished("P", "1", "done", "update")
        await A.on_beautify_finished("P", "2", "failed", "final")
        await A.on_beautify_finished("P", "3", "done", "final")
        await asyncio.sleep(0.01)
    asyncio.run(go())
    assert started == [("P", "3")]
    monkeypatch.setattr(S, "load_settings", lambda: {"auto_insights": False})
    started.clear()

    async def go2():
        await A.on_beautify_finished("P", "4", "done", "final")
        await asyncio.sleep(0.01)
    asyncio.run(go2())
    assert started == []


def test_memory_index_entries_and_prior(monkeypatch):
    import numpy as np
    import memindex as M
    project = "Mem"
    for sid, fact in (("20261220_100000", "El presupuesto se aprobó en 50 mil"), ("20261221_100000", "Se pospone el piloto")):
        d = S.session_dir(project, sid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "facts.md").write_text(f"## 1. Tema\n\n### [F01] {fact}\n- **Speaker:** Ana (X)\n- **Timestamp:** `10:00:05`\n"
                                    f"- **Statement:** {fact}.\n- **Tags:** `#type/decision` `#topic/budget`\n", encoding="utf-8")
    old = S.session_dir(project, "20261101_100000")          # before memory_since: left out
    old.mkdir(parents=True, exist_ok=True)
    (old / "facts.md").write_text("### [F01] Viejo\n- **Statement:** viejo.\n", encoding="utf-8")

    def fake_embed(texts, kind="passage", batch=16):     # deterministic: one dim per known word
        words = ["presupuesto", "piloto", "viejo"]
        v = np.array([[1.0 if w in t.lower() else 0.01 for w in words] + [0.0] * (M.DIM - 3) for t in texts], np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)
    monkeypatch.setattr(M, "embed", fake_embed)
    monkeypatch.setattr(S, "load_settings", lambda: {})
    r = M.update(project)
    assert r == {"entries": 2, "sessions": 2, "changed": 2}
    assert M.update(project)["changed"] == 0
    hits = M.search(project, "¿y el presupuesto?")
    assert hits[0]["ref"] == "F01" and hits[0]["sid"] == "20261220_100000"
    assert "10:00:05" in M.cite(hits[0]) and "presupuesto" in M.ask_block(project, "x", "presupuesto")
    # Beautify of the later meeting sees the earlier one, never itself or later ones
    assert "presupuesto" in M.prior_block(project, "20261221_100000", "[10:00:00] [Ana] el presupuesto")
    assert M.prior_block(project, "20261220_100000", "[10:00:00] [Ana] el presupuesto") == ""
    # a deleted facts file leaves the index
    (S.session_dir(project, "20261221_100000") / "facts.md").unlink()
    assert M.update(project)["entries"] == 1


def test_project_state_update_and_briefing(monkeypatch):
    import numpy as np
    import memindex as M
    import project_state as PS
    project = "Estado"
    for sid, fact in (("20261220_100000", "Ana enviará el presupuesto"), ("20261221_100000", "Se pospone el piloto")):
        d = S.session_dir(project, sid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "facts.md").write_text(f"### [F01] {fact}\n- **Speaker:** Ana (X)\n- **Timestamp:** `10:00:05`\n"
                                    f"- **Statement:** {fact}.\n- **Tags:** `#type/action-item`\n", encoding="utf-8")
        (d / "summary.md").write_text(f"## En pocas palabras\n{fact}.\n", encoding="utf-8")

    def fake_embed(texts, kind="passage", batch=16):
        words = ["presupuesto", "piloto"]
        v = np.array([[1.0 if w in t.lower() else 0.01 for w in words] + [0.0] * (M.DIM - 2) for t in texts], np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)
    prompts = []

    async def fake_ask(prompt, model, on_chars=None, register_proc=None, system=""):
        prompts.append((prompt, system))
        n = len(prompts)
        return (f"# Estado · {project}\n\n## En pocas palabras\nVersión {n}.\n\n## Acuerdos abiertos\n- Ana: presupuesto\n", 0.01)
    monkeypatch.setattr(M, "embed", fake_embed)
    monkeypatch.setattr(S, "load_settings", lambda: {})
    monkeypatch.setattr(I, "_ask", fake_ask)
    monkeypatch.setattr(I, "_me_note", lambda: "")

    assert PS.load(project)["pending"] == ["20261220_100000", "20261221_100000"]
    asyncio.run(PS.update(project))                      # no state yet: rebuilt from both meetings
    assert len(prompts) == 1 and "piloto" in prompts[0][0] and "presupuesto" in prompts[0][0]
    assert prompts[0][1] == PS.SYSTEM and PS.load(project)["pending"] == []
    # a new meeting is added on top of the current state
    d = S.session_dir(project, "20261222_100000")
    d.mkdir(parents=True, exist_ok=True)
    (d / "summary.md").write_text("## En pocas palabras\nSe cerró el piloto.\n", encoding="utf-8")
    assert PS.load(project)["pending"] == ["20261222_100000"]
    asyncio.run(PS.update(project))
    assert "Versión 1." in prompts[1][0] and "Se cerró el piloto" in prompts[1][0]
    assert PS.load(project)["text"].count("Versión 2.") == 1 and PS.load(project)["pending"] == []
    # briefing: instant, from the state, the last meeting and the memory
    b = PS.briefing(project, "Revisión del presupuesto")
    assert b["short"] == "Versión 2." and "presupuesto" in b["open"]
    assert b["last"]["sid"] == "20261222_100000" and "Se cerró el piloto" in b["last"]["short"]
    assert b["related"] and "presupuesto" in b["related"][0]["text"]


def test_correct_term_everywhere(monkeypatch):
    import pickle
    import corrections_api as C
    project, sid = "Corr", "20261220_100000"
    monkeypatch.setattr(S, "load_settings", lambda: {})
    d = S.session_dir(project, sid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "summary.md").write_text("The Hayat chatbot; HAYAT; hayat; Hayatten stays.\n", encoding="utf-8")
    tdir = S.project_dir(project) / "transcripts"
    tdir.mkdir(parents=True, exist_ok=True)
    (tdir / f"transcript_{sid}.txt").write_text("[10:00:00] [Ana] with Hayat.\n", encoding="utf-8")
    pk = S.project_dir(project) / f"session_{sid}.pkl"
    pk.write_bytes(pickle.dumps({"words": ["with", "Hayat."]}))
    r = C.correct(project, "Hayat", "Hyatt")
    assert r["total"] == 4 and not r["applied"] and "Hayat" in (d / "summary.md").read_text(encoding="utf-8")
    r = C.correct(project, "Hayat", "Hyatt", apply=True)
    assert (d / "summary.md").read_text(encoding="utf-8") == "The Hyatt chatbot; HYATT; hyatt; Hayatten stays.\n"
    assert "with Hyatt." in (tdir / f"transcript_{sid}.txt").read_text(encoding="utf-8")
    assert pickle.loads(pk.read_bytes()) == {"words": ["with", "Hyatt."]}
    # a different length is never forced into the pickle
    r = C.correct(project, "Hyatt", "Hyatt Hotels", apply=True)
    assert r["not_changed"] == [pk.name] and pickle.loads(pk.read_bytes()) == {"words": ["with", "Hyatt."]}
    # a session in use is left alone
    monkeypatch.setattr(C, "busy", lambda p, s: "recording")
    r = C.correct(project, "chatbot", "bot", apply=True)
    assert r["skipped"] == [{"sid": sid, "reason": "recording"}] and "chatbot" in (d / "summary.md").read_text(encoding="utf-8")


def test_new_recording_named_after_meeting_window(monkeypatch):
    import project_state as PS
    import session_admin_api as SA
    project, sid = "Titulo", "20261220_100000"
    d = S.session_dir(project, sid)
    d.mkdir(parents=True, exist_ok=True)
    titles = iter(["", "Seguimiento Hyatt"])             # the window shows up on the second look
    monkeypatch.setattr(PS, "meeting_window_title", lambda: next(titles))
    sent = []
    monkeypatch.setattr(SA, "hub", type("H", (), {"emit": lambda self, m: sent.append(m)})())
    asyncio.run(SA.auto_title(project, sid, waits=(0, 0, 0)))
    assert S._read_json(d / "meta.json", {})["title"] == "Seguimiento Hyatt"
    assert sent == [{"type": "session_title", "project": project, "sid": sid, "title": "Seguimiento Hyatt"}]
    # a name the user gave is never replaced
    monkeypatch.setattr(PS, "meeting_window_title", lambda: "Otra")
    asyncio.run(SA.auto_title(project, sid, waits=(0,)))
    assert S._read_json(d / "meta.json", {})["title"] == "Seguimiento Hyatt"
