"""Live project state and the pre-call briefing (Windows build, phase 3 of BACKLOG.md).

G · projects/<P>/memory/estado.md: decisions in force, open commitments, risks, open questions
    and next steps of the project, rewritten after every meeting from the previous state plus
    that meeting's summary and key facts (insights.py). One Claude call, no tools. "Rebuild"
    writes it again from every meeting since memory_since.
C · briefing(project): what to have in mind before a call, in a second and without Claude:
    the state's short version and open items, the last meeting, and what the project's memory
    (memindex.py) holds about the meeting window's title.

  memory/estado.md     the state (Markdown, Spanish)
  memory/estado.json   {"applied": [sid…], "at", "cost", "model"}

  python project_state.py <project> [rebuild]
"""

from __future__ import annotations

import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path

import insights as I
import memindex
import sessions as S

KEY_TAGS = ("type/decision", "type/action-item", "type/open-question", "type/constraint", "type/pain-point",
            "type/requirement", "type/metric")
SYSTEM = ("You keep the living status document of a project from its meetings. "
          "Reply with the Markdown document only: no fences, no comments before or after it.")

STATE_FORMAT = """\
# Estado · {project}
*Actualizado: {now} · a partir de <N> reuniones (la última: «<título>», <fecha>)*

## En pocas palabras
<tres a cinco frases: de qué va el proyecto ahora, en qué punto está y qué es lo más urgente>

## Decisiones vigentes
- <decisión> — <quién decidió> · «<reunión>» <fecha>

## Acuerdos abiertos
| Quién | Qué | Para cuándo | Desde |
|---|---|---|---|
| <nombre> | <compromiso concreto> | <fecha o «sin fecha»> | «<reunión>» <fecha> |

## Riesgos y bloqueos
- <riesgo o bloqueo> — <por qué importa> · «<reunión>» <fecha>

## Preguntas abiertas
- <pregunta> — <a quién le toca> · «<reunión>» <fecha>

## Próximos pasos
- <paso> — <quién>

## Cerrado recientemente
- <acuerdo cumplido, pregunta respondida o decisión reemplazada> — <cómo se cerró> · «<reunión>» <fecha>
"""

RULES = """\
## Rules
- Write it in Spanish (names, terms and quotes as they were said).
- Keep what still holds; change what the new meeting changed; never drop an open item silently: \
when the new meeting closes it (done, answered, replaced, cancelled), move it to "Cerrado recientemente" \
saying how. Keep at most the last 10 closed items.
- A decision replaced by a newer one leaves "Decisiones vigentes" (it goes to "Cerrado recientemente").
- Every item names the meeting and date it comes from, as given below (the newest one that touched it).
- Only what the meetings said; nothing invented, no advice. Leave out a section that would be empty.
- Short lines; one item, one idea. Reply with the whole document."""

UPDATE_PROMPT = """\
Update the status document of the project "{project}" with the meeting below.

## Format
{format}
{rules}
{me_note}

## Current status document
{current}

## The new meeting: «{title}», {when}
### Summary
{summary}

### Key facts (decisions, commitments, open questions, risks, numbers)
{facts}
"""

REBUILD_PROMPT = """\
Write the status document of the project "{project}" from its meetings below, oldest first. Later \
meetings override earlier ones.

## Format
{format}
{rules}
{me_note}

## The meetings
{meetings}
"""


# ── files ────────────────────────────────────────────────────────────────────

def state_path(project: str) -> Path:
    return S.project_dir(project) / "memory" / "estado.md"


def _meta_path(project: str) -> Path:
    return S.project_dir(project) / "memory" / "estado.json"


def load(project: str) -> dict:
    p = state_path(project)
    meta = S._read_json(_meta_path(project), {})
    text = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
    pending = [sid for sid in _ready_sessions(project) if sid not in set(meta.get("applied", []))]
    return {"text": text, "at": meta.get("at", ""), "cost": meta.get("cost"), "applied": meta.get("applied", []),
            "pending": pending, "edited": bool(meta.get("edited"))}


def save_edit(project: str, text: str):
    p = state_path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.rstrip() + "\n", encoding="utf-8")
    meta = S._read_json(_meta_path(project), {})
    meta["edited"] = True
    S._write_json(_meta_path(project), meta)


def _ready_sessions(project: str) -> list[str]:
    """Sessions since memory_since with a summary (what the state is written from), oldest first."""
    return [sid for sid in memindex._sessions(project) if (S.session_dir(project, sid) / "summary.md").exists()]


def _key_facts(project: str, sid: str, limit: int = 40) -> str:
    out = []
    for e in memindex.session_entries(project, sid):
        if e["kind"] == "fact" and any(t in KEY_TAGS for t in e["meta"].get("tags", [])):
            out.append(f"- [{e['meta'].get('time', '')}] {e['text']}")
    facts = S.session_dir(project, sid) / "facts.md"
    if facts.exists():
        m = re.search(r"(?ms)^## Open items\s*\n(.*?)(?=^## |\Z)", facts.read_text(encoding="utf-8", errors="replace"))
        if m and m.group(1).strip():
            out.append("Open items table:\n" + m.group(1).strip())
    return "\n".join(out[:limit]) or "(none)"


def _meeting(project: str, sid: str) -> tuple[str, str, str]:
    title, when = memindex._session_label(project, sid)
    summary = (S.session_dir(project, sid) / "summary.md").read_text(encoding="utf-8", errors="replace").strip()
    return title, when, summary


# ── writing it ───────────────────────────────────────────────────────────────

async def _write(project: str, prompt: str, applied: list[str], on_step=None, on_chars=None,
                 register_proc=None) -> dict:
    settings = S.load_settings()
    model = settings.get("beautify_model") or "sonnet"
    text, cost = await I._ask(prompt, model, on_chars, register_proc, system=SYSTEM)   # as insights.py
    text = I._strip_fences(text)
    if not text.strip().startswith("#"):
        raise RuntimeError("Claude did not return a status document")
    p = state_path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.strip() + "\n", encoding="utf-8")
    S._write_json(_meta_path(project), {"applied": applied, "at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                        "cost": round(cost, 4), "model": model})
    return {"cost": round(cost, 4), "applied": len(applied)}


async def update(project: str, sid: str | None = None, on_step=None, on_chars=None, register_proc=None) -> dict:
    """Apply the meetings not in the state yet (or `sid`), oldest first; without a state, rebuild."""
    step = on_step or (lambda _t: None)
    cur = load(project)
    if not cur["text"].strip():
        return await rebuild(project, on_step, on_chars, register_proc)
    todo = [sid] if sid else cur["pending"]
    applied, cost = list(cur["applied"]), 0.0
    for s in todo:
        title, when, summary = _meeting(project, s)
        step(f"Agregando «{title}» ({when}) al estado")
        prompt = UPDATE_PROMPT.format(project=project, format=STATE_FORMAT.format(project=project, now=datetime.now().strftime('%Y-%m-%d %H:%M')), rules=RULES,
                                      me_note=I._me_note(), current=load(project)["text"], title=title, when=when,
                                      summary=summary, facts=_key_facts(project, s))
        applied = applied + ([s] if s not in applied else [])
        cost += (await _write(project, prompt, applied, on_step, on_chars, register_proc))["cost"]
    return {"cost": round(cost, 4), "applied": len(applied)}


async def rebuild(project: str, on_step=None, on_chars=None, register_proc=None) -> dict:
    step = on_step or (lambda _t: None)
    sids = _ready_sessions(project)
    if not sids:
        raise ValueError("Aún no hay reuniones con resumen en este proyecto")
    step(f"Escribiendo el estado desde {len(sids)} reuniones")
    parts = []
    for s in sids:
        title, when, summary = _meeting(project, s)
        parts.append(f"### «{title}», {when}\n#### Summary\n{summary}\n#### Key facts\n{_key_facts(project, s, 25)}")
    prompt = REBUILD_PROMPT.format(project=project, format=STATE_FORMAT.format(project=project, now=datetime.now().strftime('%Y-%m-%d %H:%M')), rules=RULES,
                                   me_note=I._me_note(), meetings="\n\n".join(parts))
    return await _write(project, prompt, sids, on_step, on_chars, register_proc)


# ── briefing (no Claude: instant) ────────────────────────────────────────────

def _section(md: str, name: str) -> str:
    m = re.search(rf"(?ms)^## {re.escape(name)}\s*\n(.*?)(?=^## |\Z)", md)
    return m.group(1).strip() if m else ""


def meeting_window_title() -> str:
    """Title of the meeting window on screen (Teams / Zoom / Webex / Meet), cleaned; "" if none."""
    try:
        import call_window
        import screenshot_helper as sh
        wins = []
        for h in sh.visible_windows():
            l, t, r, b = sh.window_rect(h)
            wins.append({"id": h, "owner": sh._owner(h), "title": sh._title(h), "cls": sh.window_class(h),
                         "area": (r - l) * (b - t)})
        w = call_window.pick_call_window(wins, set())
    except Exception:
        return ""
    title = (w or {}).get("title", "")
    title = re.split(r"\s+[|\-–]\s+(?:Microsoft Teams|Zoom|Webex|Google Meet)\b", title)[0]
    title = re.sub(r"\s+[-–]\s+(?:Google Chrome|Microsoft\u200b? Edge|Mozilla Firefox|Brave|Opera)$", "", title.strip())
    title = re.sub(r"^(?:Meet|Meeting|Reunión|Zoom Meeting|Zoom)\s*[:|\-–]?\s*", "", title, flags=re.I)
    if re.fullmatch(r"[a-z]{3}-[a-z]{4}-[a-z]{3}", title):     # a bare Google Meet code
        return ""
    return "" if re.fullmatch(r"(?i)(zoom( meeting)?|meeting|reunión|microsoft teams)?", title) else title


def briefing(project: str, title: str | None = None) -> dict:
    state = load(project)
    md = state["text"]
    title = meeting_window_title() if title is None else title
    sids = memindex._sessions(project)
    last = None
    if sids:
        t, when = memindex._session_label(project, sids[-1])
        summ = S.session_dir(project, sids[-1]) / "summary.md"
        short = ""
        if summ.exists():
            txt = summ.read_text(encoding="utf-8", errors="replace")
            m = re.search(r"(?ms)^## [^\n]*\n(.*?)(?=^## |\Z)", txt)     # the first section: "In short"
            short = " ".join(m.group(1).split()) if m else ""
        last = {"sid": sids[-1], "title": t, "when": when, "short": short}
    related = []
    if title:
        try:
            related = [{"cite": memindex.cite(h), "text": h["text"], "quote": h["meta"].get("quote", ""),
                        "sid": h["sid"], "time": h["meta"].get("time", "")}
                       for h in memindex.search(project, title, k=8)]
        except Exception:
            related = []
    return {"project": project, "title": title, "state_at": state["at"], "has_state": bool(md.strip()),
            "short": _section(md, "En pocas palabras"), "open": _section(md, "Acuerdos abiertos"),
            "questions": _section(md, "Preguntas abiertas"), "risks": _section(md, "Riesgos y bloqueos"),
            "next": _section(md, "Próximos pasos"), "last": last, "related": related}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print("python project_state.py <project> [rebuild|briefing]")
        sys.exit(2)
    project, what = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "update")
    if what == "briefing":
        import json
        print(json.dumps(briefing(project, ""), ensure_ascii=False, indent=1))
        return
    fn = rebuild if what == "rebuild" else update
    print(asyncio.run(fn(project, on_step=lambda t: print(t, flush=True))))
    print(load(project)["text"])


if __name__ == "__main__":
    main()
