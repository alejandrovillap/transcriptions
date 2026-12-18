"""Correct a name or term everywhere it was already written (Windows build).

The notes' '"heard" → "meant"' corrections fix the NEXT recordings and Beautify runs; this fixes
what is already on disk: transcripts, Beautified versions, minutes, summary, facts, chat, the
project status and the archived minutes in the vault. Whole words only, case kept
(hayat → hyatt, Hayat → Hyatt, HAYAT → HYATT). Then the project memory index catches up and,
if asked, the correction goes into the notes for the next calls.

  POST /api/projects/{p}/correct  {"wrong", "right", "sid": "" (all sessions), "apply": false,
                                   "remember": true}
       apply false → what would change: [{file, count, sample}], total
       apply true  → the same, done (sessions in use are skipped and listed)

Kept out of server.py so upstream merges stay easy; server.py only does
`app.include_router(corrections_api.router)`.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException

import sessions as S

router = APIRouter()
busy = lambda project, sid: ""   # noqa: E731 — server.py: reason a session can't be touched now

TEXT_EXT = {".txt", ".md", ".html", ".htm", ".json", ".jsonl"}
SID_RE = re.compile(r"(\d{8}_\d{6})")


def _pattern(wrong: str) -> re.Pattern:
    w = re.escape(" ".join(wrong.split())).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<![\w]){w}(?![\w])", re.I)


def _cased(found: str, right: str) -> str:
    if found.isupper() and len(found) > 1:
        return right.upper()
    if found.islower():
        return right.lower() if right[:1].isupper() and right[1:].islower() else right
    if found[:1].isupper():
        return right[:1].upper() + right[1:]
    return right


def _files(project: str, sid: str = "") -> list[Path]:
    pdir = S.project_dir(project)
    out: list[Path] = []
    roots = [pdir / "transcripts", pdir / "sessions", pdir / "docs", pdir / "memory"]
    try:
        import vault
        v = vault.project_dir(project)
        if v is not None:
            roots.append(v)
    except Exception:
        pass
    for root in roots:
        if root.is_dir():
            out += [f for f in root.rglob("*") if f.is_file() and f.suffix.lower() in TEXT_EXT
                    and f.name not in ("index.jsonl", "state.json")]
    if sid:     # that session's files, documents of that day, and the project status
        day = f"{sid[:4]}-{sid[4:6]}-{sid[6:8]}"
        out = [f for f in out if sid in f.as_posix() or f.name.startswith(day) or f.name == "estado.md"]
    return sorted(set(out))


def _sid_of(f: Path) -> str:
    m = SID_RE.search(f.as_posix())
    return m.group(1) if m else ""


def correct(project: str, wrong: str, right: str, sid: str = "", apply: bool = False) -> dict:
    wrong, right = wrong.strip(), right.strip()
    if not wrong or not right:
        raise ValueError("Escribe la palabra equivocada y la correcta")
    if wrong == right:
        raise ValueError("Son iguales")
    pat = _pattern(wrong)
    pdir = S.project_dir(project)
    changes, skipped, total = [], {}, 0
    for f in _files(project, sid):
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found = list(pat.finditer(text))
        if not found:
            continue
        s = _sid_of(f)
        if apply and s:
            reason = skipped.get(s) if s in skipped else busy(project, s)
            if reason:
                skipped[s] = reason
                continue
        m = found[0]
        sample = text[max(0, m.start() - 50):m.end() + 50].replace("\n", " ")
        try:
            rel = f.relative_to(pdir).as_posix()
        except ValueError:
            rel = "vault/" + f.name
        changes.append({"file": rel, "count": len(found), "sample": re.sub(r"<[^>]+>", "", sample)})
        total += len(found)
        if apply:
            new = pat.sub(lambda m: _cased(m.group(0), right), text)
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_text(new, encoding="utf-8")
            S.replace_file(tmp, f)
    # session_<sid>.pkl keeps the recognized words for "Continue this session": fixed in place when
    # every replacement has the same length in bytes (pickle stores string lengths), else reported
    bpat = re.compile(rb"(?<![\w])" + re.escape(" ".join(wrong.split()).encode()) + rb"(?![\w])", re.I)
    kept = []
    for f in sorted(pdir.glob("session_*.pkl")):
        s = _sid_of(f)
        if (sid and s != sid) or (apply and s in skipped):
            continue
        data = f.read_bytes()
        found = list(bpat.finditer(data))
        if not found:
            continue
        reps = {m.group(0): _cased(m.group(0).decode("utf-8", "replace"), right).encode() for m in found}
        if any(len(a) != len(b) for a, b in reps.items()):
            kept.append(f.name)
            continue
        if apply:
            reason = busy(project, s) if s else ""
            if reason:
                skipped[s] = reason
                continue
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_bytes(bpat.sub(lambda m: reps[m.group(0)], data))
            S.replace_file(tmp, f)
        changes.append({"file": f.name, "count": len(found), "sample": "(words kept to continue the recording)"})
    return {"wrong": wrong, "right": right, "total": total, "files": changes, "not_changed": kept,
            "skipped": [{"sid": k, "reason": v} for k, v in skipped.items()], "applied": apply}


@router.post("/api/projects/{project}/correct")
async def correct_api(project: str, data: dict = Body(...)):
    try:
        S.safe_name(project)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not S.project_dir(project).is_dir():
        raise HTTPException(404, "No such project")
    sid = str(data.get("sid") or "")
    if sid and not S.session_dir(project, sid).is_dir():
        raise HTTPException(404, "No such session")
    apply = bool(data.get("apply"))
    try:
        r = await asyncio.to_thread(correct, project, str(data.get("wrong") or ""), str(data.get("right") or ""),
                                    sid, apply)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if apply:
        if data.get("remember", True):
            notes = S.load_notes(project)
            if (r["wrong"], r["right"]) not in S.parse_corrections(notes):
                await asyncio.to_thread(S.add_correction, project, r["wrong"], r["right"])
            r["remembered"] = True
        if r["total"]:
            try:
                import memindex
                await asyncio.to_thread(memindex.update, project)
            except Exception:
                pass
    return r
