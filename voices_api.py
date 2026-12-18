"""Voice bank web API (Windows build), ported from the author's server.py (b2d736f).

Kept out of server.py so upstream merges stay easy; server.py only does
`app.include_router(voices_api.router)`, sets `voices_api.hub` / `voices_api.busy` and calls
`voices_api.recorder_args()` / `voices_api.after_beautify()`.

Here a project is a name under projects/; its bank is projects/<PROJECT>/voices and the
personal bank (yours and the people you meet everywhere) is .webui/personal-voices.

  GET  /api/projects/{p}/sessions/{sid}/speakers            who spoke, names, people, clips
  POST /api/projects/{p}/sessions/{sid}/speakers            naming ops (voiceid.apply_op)
  POST /api/projects/{p}/sessions/{sid}/speakers/identify   name again from the current banks
  GET  /api/projects/{p}/sessions/{sid}/speakers/clip/{f}   a speaker's voice clip
  GET  /api/voices?project=P                                both banks of a project
  POST /api/voices/people?project=P                         create/rename/merge/split/delete/me/move
  DELETE /api/voices/samples?project=P                      forget a meeting's samples
  GET  /api/voices/clip | /api/voices/person                listen / what a voice said
  GET  /api/voices/export, PUT /api/voices/import, POST /api/voices/import/apply
  POST /api/voices/rebuild?project=P                        learn from (or rename) all past meetings
  GET  /api/voices/eval?project=P                           quality check of the banks
"""

from __future__ import annotations

import asyncio
import os
import re
import sys
import threading
import time
import uuid

import numpy as np
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse, Response

import sessions as S
import voicebank as VB
import voiceid as VI

router = APIRouter()
hub = None                                   # server.Hub, set by server.py
busy = lambda project, sid: ""               # noqa: E731 — server.py: why a session can't be changed now


def _err(e: Exception, code: int = 400):
    raise HTTPException(code, str(e))


def _emit_threadsafe(loop, msg: dict):
    if hub is None:
        return
    try:
        loop.call_soon_threadsafe(hub.emit, msg)
    except RuntimeError:
        pass


def _project(project: str) -> str:
    project = project or S.load_settings().get("last_project") or ""
    try:
        S.safe_name(project)
    except ValueError:
        _err(ValueError("Choose a project"))
    if not S.project_dir(project).is_dir():
        _err(ValueError(f"No project {project!r}"), 404)
    return project


def _banks(project: str) -> list:
    try:
        return VI.banks_for(_project(project))
    except (ValueError, VB.BankError) as e:
        _err(e)


def _bank(project: str, bank: str):
    banks = _banks(project)
    return banks[1] if bank == "personal" else banks[0]


def _trust_beautify() -> bool:
    return bool(S.load_settings().get("voice_learn_beautify"))


# ── recorder ──────────────────────────────────────────────────────────────

def recorder_args(project: str, settings: dict) -> list[str]:
    """main.py flags: the project's bank, then the personal one (only with Speakers on)."""
    if not settings.get("voice_bank", True):
        return []
    args = ["--voice-bank", str(VI.project_bank_dir(S.project_dir(project)).resolve()),
            "--voice-bank", str(VB.personal_bank_dir().resolve())]
    if not settings.get("voice_learn", True):
        args.append("--no-voice-learn")
    return args


def after_beautify(project: str, sid: str):
    """Beautify named the speakers by content: offer those names on the session's speakers
    (they teach the bank on Confirm, or by themselves when backed by another signal)."""
    if not S.load_settings().get("voice_bank", True):
        return
    pdir = S.project_dir(project)
    if not VI.pickle_path(pdir, sid).exists():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    def work():
        try:
            banks = VI.banks_for(project)
            side = VI.identify(pdir, sid, banks, trust_beautify=_trust_beautify())
            if side:
                if S.load_settings().get("voice_learn", True):
                    VI.learn(pdir, sid, banks, side=side, trust_beautify=_trust_beautify())
                if loop:
                    _emit_threadsafe(loop, {"type": "speakers", "project": project, "sid": sid})
        except Exception as e:
            print(f"[voices] after Beautify {project}/{sid}: {e}", file=sys.stderr)
    threading.Thread(target=work, daemon=True).start()


def on_session_moved(old: str, new: str, sid: str) -> dict:
    """A session moved from project `old` to `new` (session_admin_api.move_session): its voices
    leave the old project's bank and are learned again in the new one, keeping the names the
    user gave. People the old bank knew only from this meeting are removed from it; names that
    live in the personal bank stay there."""
    old_key, new_key = f"{old}/{sid}", f"{new}/{sid}"
    pdir = S.project_dir(new)
    side = VI.load_sidecar(pdir, sid) or {}
    old_banks = VI.banks_for(old)
    old_proj, personal = old_banks[0], old_banks[1]

    # The names the user gave: (cluster, person name, was it in the personal bank)
    manual = []
    for c, e in (side.get("clusters") or {}).items():
        pid = e.get("person")
        if not (e.get("manual") and pid):
            continue
        b = next((b for b in old_banks if b.resolve(pid) in b.people), None)
        if b is not None and b.people[b.resolve(pid)]["kind"] == "named":
            manual.append((c, b.people[b.resolve(pid)]["name"], b is personal))

    removed = []
    if old_proj.exists and any(s["session"] == old_key for s in old_proj.samples):
        with old_proj.edit():
            before = {}
            for s in old_proj.samples:
                before[s["person"]] = before.get(s["person"], 0) + 1
            only_here = {s["person"] for s in old_proj.samples if s["session"] == old_key} - \
                        {s["person"] for s in old_proj.samples if s["session"] != old_key}
            old_proj.forget(session=old_key)
            for pid in only_here:
                if pid in old_proj.people and before.get(pid):
                    removed.append(old_proj.people[pid]["name"])
                    old_proj.delete_person(pid)
    if personal.exists and any(s["session"] == old_key for s in personal.samples):
        with personal.edit():                     # samples stay; they now point at the new place
            for s in personal.samples:
                if s["session"] == old_key:
                    s["session"] = new_key

    # Start the meeting's speakers over in the new project, then give back the names
    if side:
        for e in side.get("clusters", {}).values():
            for k in ("person", "manual", "confirmed", "voice", "name", "kind"):
                e.pop(k, None)
        side.update(session=new_key, learned={})
        VI.save_sidecar(pdir, sid, side)
    banks = VI.banks_for(new)
    if VI.pickle_path(pdir, sid).exists():
        VI.identify(pdir, sid, banks, trust_beautify=_trust_beautify())
        for c, name, in_personal in manual:
            p = banks[1].find_by_name(name) if in_personal else None
            if p:
                VI.apply_op(pdir, sid, banks, {"op": "assign", "cluster": c, "person": p["id"]})
            else:
                VI.apply_op(pdir, sid, banks, {"op": "new_person", "cluster": c, "name": name, "bank": "project"})
        if not manual and S.load_settings().get("voice_learn", True):
            VI.learn(pdir, sid, banks, trust_beautify=_trust_beautify())
    return {"removed_people": removed, "names_kept": [m[1] for m in manual]}


# ── one session ───────────────────────────────────────────────────────────

def session_speakers(project: str, sid: str) -> dict:
    pdir = S.project_dir(project)
    banks = VI.banks_for(project)
    side = VI.load_sidecar(pdir, sid)
    has_data = VI.pickle_path(pdir, sid).exists()
    if (not side or not side.get("clusters")) and has_data:
        side = VI.identify(pdir, sid, banks)
    people = [{"id": p["id"], "name": p["name"], "kind": p["kind"], "bank": b.kind, "me": p.get("me", False),
               "aliases": p.get("aliases", [])}
              for b in banks for p in b.people.values()]
    clips = {}
    cdir = VI.session_dir(pdir, sid) / "voice_clips"
    if cdir.is_dir():
        for f in sorted(cdir.glob("*.wav")):
            clips.setdefault(f.stem.split("_")[0], []).append(f.name)
    # seconds of speech per speaker number, for the "Who spoke" bar
    return {"available": has_data, "sidecar": side,
            "names": {str(k): v for k, v in VI.names_for(side, banks).items()},
            "people": people, "clips": clips,
            "banks": {b.kind: {"path": str(b.root), "people": sum(1 for p in b.people.values() if p["kind"] == "named")}
                      for b in banks}}


def names_map(project: str, sid: str) -> dict:
    """Speaker number → shown name ("" when unnamed), for the transcript view. Never fails."""
    try:
        side = VI.load_sidecar(S.project_dir(project), sid)
        if not side:
            return {}
        out = {}
        for c, n in VI.names_for(side, VI.banks_for(project)).items():
            if n.get("name"):
                out[str(c)] = {"name": n["name"], "level": n["level"]}
            elif n.get("guess"):
                out[str(c)] = {"name": n["guess"], "level": "maybe"}
        return out
    except Exception:
        return {}


@router.get("/api/projects/{project}/sessions/{sid}/speakers")
async def speakers_get(project: str, sid: str):
    project = _project(project)
    try:
        return await asyncio.to_thread(session_speakers, project, S.safe_name(sid))
    except (ValueError, VB.BankError) as e:
        _err(e)


@router.post("/api/projects/{project}/sessions/{sid}/speakers")
async def speakers_op(project: str, sid: str, data: dict = Body(...)):
    """op: assign {cluster, person} | new_person {cluster, name, bank} | me {cluster, name} |
    confirm {cluster} | confirm_all | reject {cluster} | unknown {cluster} |
    merge_clusters {cluster, into} | line_override {time, person|null} (voiceid.apply_op)."""
    project, sid = _project(project), S.safe_name(sid)
    why = busy(project, sid)
    if why:
        _err(ValueError(why), 409)

    def run():
        VI.apply_op(S.project_dir(project), sid, VI.banks_for(project), data, trust_beautify=_trust_beautify())
        return session_speakers(project, sid)
    try:
        out = await asyncio.to_thread(run)
    except (ValueError, VB.BankError) as e:
        _err(e)
    if hub:
        hub.emit({"type": "speakers", "project": project, "sid": sid})
    return out


@router.post("/api/projects/{project}/sessions/{sid}/speakers/identify")
async def speakers_identify(project: str, sid: str, data: dict = Body(default={})):
    """Name the speakers again from the current banks (and learn, unless learn=false)."""
    project, sid = _project(project), S.safe_name(sid)
    pdir = S.project_dir(project)

    def run():
        banks = VI.banks_for(project)
        side = VI.identify(pdir, sid, banks, trust_beautify=_trust_beautify())
        if side is None:
            raise ValueError("This session has no speaker data (record with Speakers on)")
        if data.get("learn", True) and S.load_settings().get("voice_learn", True):
            VI.learn(pdir, sid, banks, side=side, trust_beautify=_trust_beautify())
        return session_speakers(project, sid)
    try:
        out = await asyncio.to_thread(run)
    except (ValueError, VB.BankError) as e:
        _err(e)
    if hub:
        hub.emit({"type": "speakers", "project": project, "sid": sid})
    return out


@router.get("/api/projects/{project}/sessions/{sid}/speakers/clip/{name}")
async def speakers_clip(project: str, sid: str, name: str):
    if not re.fullmatch(r"\d+_\d+\.wav", name):
        raise HTTPException(404)
    p = VI.session_dir(S.project_dir(_project(project)), S.safe_name(sid)) / "voice_clips" / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/wav")


# ── the banks ─────────────────────────────────────────────────────────────

voice_jobs: dict[str, dict] = {}
MAX_LEARN_SPEAKERS = 12     # rebuild: meetings split into more "speakers" than this don't teach the bank


@router.get("/api/voices")
async def voices_get(project: str = ""):
    """Both banks a project uses: its own and the personal one."""
    project = _project(project)

    def run():
        banks = VI.banks_for(project)
        find = VI.pdir_finder()
        pubs = []
        for b in banks:
            pub = b.public()
            for p in pub["people"] + pub["anonymous"]:
                p["listen"] = VI.can_listen(b, p["id"], find)
            pubs.append(pub)
        return {"project_name": project, "project": pubs[0], "personal": pubs[1],
                "learn_beautify": _trust_beautify(), "job": voice_jobs.get(project)}
    return await asyncio.to_thread(run)


@router.post("/api/voices/people")
async def voices_people(project: str = "", data: dict = Body(...)):
    """op: create {name} | rename {person, name, aliases?} | merge {person, into} | split {person} |
    delete {person} | me {person} | move {person} (to the other bank)."""
    op, pid = data.get("op"), data.get("person")
    banks = _banks(project)

    def run():
        b = banks[1] if data.get("bank") == "personal" else banks[0]
        other = banks[0] if b is banks[1] else banks[1]
        with b.edit():
            if op == "create":
                b.add_person(data.get("name") or "")
            elif op == "rename":
                b.rename(pid, data.get("name") or "", data.get("aliases"))
            elif op == "merge":
                b.merge_people(data.get("into"), pid)
            elif op == "split":
                if not b.split_person(pid):
                    raise VB.BankError("Not enough samples to split this voice")
            elif op == "delete":
                b.delete_person(pid)
            elif op == "me":
                b.set_me(pid)
            elif op == "move":
                pid2 = b.resolve(pid)
                p = b.people.get(pid2)
                if not p:
                    raise VB.BankError("No such person")
                rows = b.person_rows(pid2)
                vec, metas = b.vectors[rows], [b.samples[i] for i in rows]
                clips = [(c.name, c.read_bytes()) for c in b.clips(pid2)]
                with other.edit():
                    if pid2 not in other.people:
                        other.people[pid2] = dict(p)
                    other.vectors = np.concatenate([other.vectors, vec]) if len(other.vectors) else vec
                    other.samples += metas
                    for n, blob in clips:
                        other.add_clip(pid2, blob, session=n)
                    other.log("move_in", person=pid2, samples=len(rows))
                b.delete_person(pid2)
            else:
                raise VB.BankError(f"Unknown operation: {op}")
        return {"project": banks[0].load().public(), "personal": banks[1].load().public()}
    try:
        return await asyncio.to_thread(run)
    except (ValueError, VB.BankError) as e:
        _err(e)


@router.delete("/api/voices/samples")
async def voices_forget(project: str = "", bank: str = "project", session: str = "", origin: str = ""):
    if not session and not origin:
        _err(ValueError("Say which meeting or import to forget"))
    b = _bank(project, bank)

    def run():
        with b.edit():
            n = b.forget(session=session or None, origin=origin or None)
        return {"removed": n, "bank": b.public()}
    return await asyncio.to_thread(run)


@router.get("/api/voices/clip")
async def voices_clip(project: str = "", bank: str = "project", person: str = "", clip: str = ""):
    """A person's voice clip; one is cut from a meeting's saved recording when the bank has none."""
    b = _bank(project, bank)
    for c in b.clips(person):
        if c.name == clip or not clip:
            return FileResponse(c, media_type="audio/wav")
    made = await asyncio.to_thread(VI.make_person_clip, b, person, VI.pdir_finder()) if not clip else None
    if made:
        return FileResponse(made, media_type="audio/wav")
    raise HTTPException(404, "No recording of this voice: its meetings were recorded without saving the audio")


@router.get("/api/voices/person")
async def voices_person(project: str = "", bank: str = "project", person: str = ""):
    """What a voice said (transcript lines at its samples' times) and whether it can be heard."""
    b = _bank(project, bank)
    if b.resolve(person) not in b.people:
        raise HTTPException(404, "No such voice")

    def run():
        find = VI.pdir_finder()
        return {"examples": VI.person_examples(b, person, find), "listen": VI.can_listen(b, person, find),
                "meetings": [{"meeting": k.rsplit("/", 1)[0], "sid": k.rsplit("/", 1)[-1],
                              "seconds": round(sum(e - a for a, e in v), 1)}
                             for k, v in VI.person_sessions(b, person).items()]}
    return await asyncio.to_thread(run)


@router.get("/api/voices/export")
async def voices_export(project: str = "", bank: str = "project", people: str = "", clips: int = 0):
    b = _bank(project, bank)
    blob = await asyncio.to_thread(b.export, [p for p in people.split(",") if p] or None, bool(clips),
                                   os.environ.get("USERNAME", ""))
    name = re.sub(r"[^\w.-]+", "_", project if bank != "personal" else "personal") or "voices"
    return Response(blob, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}.ushivoices"'})


_voice_imports: dict[str, dict] = {}


@router.put("/api/voices/import")
async def voices_import_plan(request: Request, project: str = "", bank: str = "project"):
    """Upload a .ushivoices file: returns what would happen (a token to apply it)."""
    blob = await request.body()
    banks = _banks(project)
    b = banks[1] if bank == "personal" else banks[0]
    try:
        plan = await asyncio.to_thread(b.import_plan, blob, [x for x in banks if x is not b])
    except VB.BankError as e:
        _err(e)
    token = uuid.uuid4().hex
    _voice_imports.clear()      # one pending import at a time
    _voice_imports[token] = {"blob": blob, "project": project, "bank": bank}
    return {"token": token, **plan}


@router.post("/api/voices/import/apply")
async def voices_import_apply(data: dict = Body(...)):
    pending = _voice_imports.pop(data.get("token") or "", None)
    if not pending:
        _err(ValueError("Upload the file again"))
    banks = _banks(pending["project"])
    b = banks[1] if pending["bank"] == "personal" else banks[0]

    def run():
        with b.edit():
            return b.import_apply(pending["blob"], data.get("decisions") or {}, [x for x in banks if x is not b])
    try:
        res = await asyncio.to_thread(run)
    except VB.BankError as e:
        _err(e)
    return {**res, "bank": b.public()}


@router.post("/api/voices/rebuild")
async def voices_rebuild(project: str = "", data: dict = Body(default={})):
    """mode "learn": go through every recorded session of the project, name what the notes /
    Beautify / bank can, and add the voices to the bank. mode "identify": only rename the
    speakers of every session from the current bank (nothing is learned)."""
    project = _project(project)
    if voice_jobs.get(project, {}).get("status") == "running":
        _err(ValueError("Already running"))
    mode = "identify" if data.get("mode") == "identify" else "learn"
    pdir = S.project_dir(project)
    sids = sorted(p.stem[len("session_"):] for p in pdir.glob("session_*.pkl"))
    job = {"status": "running", "mode": mode, "done": 0, "total": len(sids), "errors": [], "skipped": 0,
           "started": time.time()}
    voice_jobs[project] = job
    loop = asyncio.get_running_loop()

    def work():
        for sid in sids:
            try:
                if busy(project, sid):
                    raise ValueError(busy(project, sid))
                # Windows build: meetings from before the diarization fixes split 2-3 people into
                # dozens of "speakers": naming them is meaningless and slow (minutes for one)
                if len(VI.transcript_speakers(pdir, sid)) > MAX_LEARN_SPEAKERS:
                    job["skipped"] += 1
                else:
                    banks = VI.banks_for(project)
                    side = VI.identify(pdir, sid, banks, trust_beautify=_trust_beautify())
                    if side and mode == "learn":
                        VI.learn(pdir, sid, banks, side=side, trust_beautify=_trust_beautify())
            except Exception as e:
                job["errors"].append(f"{sid}: {e}")
            job["done"] += 1
            _emit_threadsafe(loop, {"type": "voices_job", "project": project, "job": dict(job)})
        job["status"] = "done"
        _emit_threadsafe(loop, {"type": "voices_job", "project": project, "job": dict(job)})
    threading.Thread(target=work, daemon=True).start()
    return job


@router.get("/api/voices/eval")
async def voices_eval(project: str = "", save: int = 0):
    banks = _banks(project)
    rep = await asyncio.to_thread(VB.evaluate, [b for b in banks if b.exists], 0.02, bool(save))
    rep.pop("trials_detail", None)
    rep.pop("open_set_detail", None)
    return rep
