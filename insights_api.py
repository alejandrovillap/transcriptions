"""Web API for a session's facts and summary (insights.py), with live progress over the hub.

Kept out of server.py so upstream merges stay easy; server.py only does
`app.include_router(insights_api.router)`, sets `insights_api.hub` / `insights_api.busy` and
calls `insights_api.on_beautify_finished()` when a Beautify run ends.

  GET    /api/projects/{p}/sessions/{sid}/insights          both, with their text and state
  POST   /api/projects/{p}/sessions/{sid}/insights/{kind}   generate (kind: facts | summary)
  PUT    /api/projects/{p}/sessions/{sid}/insights/{kind}   save an edited text {"text": ...}
  DELETE /api/projects/{p}/sessions/{sid}/insights/{kind}   cancel a running one, else delete it

WebSocket messages: {"type": "insights", project, sid, kind, status, steps, chars, error, cost}

When a FINAL Beautify version is done and the setting auto_insights is on, the summary and then
the facts are generated on their own (one after the other: each is one Claude call).
"""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Body, HTTPException

import claude_cli
import insights as I
import sessions as S

router = APIRouter()
hub = None                                     # server.Hub, set by server.py
busy = lambda project, sid: ""                 # noqa: E731 — server.py: why a session can't be changed now
jobs: dict[tuple[str, str, str], dict] = {}
procs: dict[tuple[str, str, str], asyncio.subprocess.Process] = {}


def public(job: dict) -> dict:
    return {k: v for k, v in job.items() if not k.startswith("_")}


def broadcast(job: dict):
    if hub is not None:
        hub.emit({"type": "insights", **public(job)})


def step(job: dict, text: str):
    job["steps"].append({"t": round(time.time() - job["started"], 1), "text": text})
    job["steps"] = job["steps"][-10:]
    broadcast(job)


def _check(project: str, sid: str, kind: str):
    try:
        S.safe_name(project), S.safe_name(sid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if kind not in I.KINDS:
        raise HTTPException(400, "Unknown kind")
    if not S.transcript_path(project, sid).exists():
        raise HTTPException(404, "Session not found")


def running(project: str, sid: str) -> bool:
    return any(j["status"] == "running" for (p, s, _), j in jobs.items() if (p, s) == (project, sid))


async def _run(job: dict):
    key = (job["project"], job["sid"], job["kind"])
    last = [0.0]

    def chars(n):
        job["chars"] += n
        if time.time() - last[0] > 1:          # at most once a second
            last[0] = time.time()
            broadcast(job)
    try:
        r = await I.generate(job["project"], job["sid"], job["kind"], S.load_settings(),
                             on_step=lambda t: step(job, t), on_chars=chars,
                             register_proc=lambda p: procs.__setitem__(key, p))
        job.update(status="done", cost=r["cost"], count=r["count"])
        try:                                     # the project memory index learns it now, not at the next question
            import memindex
            await asyncio.to_thread(memindex.update, job["project"])
        except Exception as e:
            print(f"[memory] index update failed for {job['project']}: {e}")
        step(job, "Listo")
    except Exception as e:
        if job.get("_cancelled"):
            job.update(status="cancelled", error="Cancelado")
            step(job, "Cancelado")
        else:
            job.update(status="failed", error=str(e)[-600:])
            step(job, "Falló")
    finally:
        procs.pop(key, None)
        job["finished"] = time.time()
        broadcast(job)


def start(project: str, sid: str, kind: str) -> dict:
    key = (project, sid, kind)
    if jobs.get(key, {}).get("status") == "running":
        raise HTTPException(409, "Already running for this session")
    if not claude_cli.claude_binary():
        raise HTTPException(400, "Claude Code CLI ('claude') not found")
    job = {"project": project, "sid": sid, "kind": kind, "status": "running", "started": time.time(),
           "steps": [], "chars": 0, "error": "", "cost": None, "count": None}
    jobs[key] = job
    step(job, {"facts": "Extrayendo los hechos", "summary": "Escribiendo el resumen"}[kind])
    asyncio.get_running_loop().create_task(_run(job))
    return public(job)


@router.get("/api/projects/{project}/sessions/{sid}/insights")
async def insights_get(project: str, sid: str):
    _check(project, sid, "facts")
    data = await asyncio.to_thread(I.session_insights, project, sid)
    return {**data, "jobs": {k: public(jobs[(project, sid, k)]) for k in I.KINDS if (project, sid, k) in jobs},
            "auto": bool(S.load_settings().get("auto_insights", True))}


@router.post("/api/projects/{project}/sessions/{sid}/insights/{kind}")
async def insights_start(project: str, sid: str, kind: str):
    _check(project, sid, kind)
    why = busy(project, sid)
    if why:
        raise HTTPException(409, why)
    return start(project, sid, kind)


@router.put("/api/projects/{project}/sessions/{sid}/insights/{kind}")
async def insights_save(project: str, sid: str, kind: str, data: dict = Body(...)):
    _check(project, sid, kind)
    text = str(data.get("text") or "")
    if not text.strip():
        raise HTTPException(400, "Empty text")
    await asyncio.to_thread(I.write_insight, project, sid, kind, text)
    return (await asyncio.to_thread(I.session_insights, project, sid))[kind]


@router.delete("/api/projects/{project}/sessions/{sid}/insights/{kind}")
async def insights_delete(project: str, sid: str, kind: str):
    _check(project, sid, kind)
    key = (project, sid, kind)
    job = jobs.get(key)
    if job and job["status"] == "running":
        job["_cancelled"] = True
        proc = procs.get(key)
        if proc and proc.returncode is None:
            proc.terminate()
        return {"cancelled": True}
    await asyncio.to_thread(I.delete_insight, project, sid, kind)
    return {"deleted": True}


async def _auto(project: str, sid: str):
    for kind in ("summary", "facts"):
        if jobs.get((project, sid, kind), {}).get("status") == "running":
            continue
        try:
            job = start(project, sid, kind)
        except HTTPException:
            return
        while jobs[(project, sid, kind)]["status"] == "running":
            await asyncio.sleep(2)
        if jobs[(project, sid, kind)]["status"] == "cancelled":
            return
    if all(jobs.get((project, sid, k), {}).get("status") == "done" for k in ("summary", "facts")):
        import state_api                     # the project state takes this meeting in
        await state_api.after_insights(project)


async def on_beautify_finished(project: str, sid: str, status: str, mode: str):
    """server.py, when a Beautify run ends: after a final version, summary and facts on their own."""
    if status != "done" or mode != "final" or not S.load_settings().get("auto_insights", True):
        return
    asyncio.get_running_loop().create_task(_auto(project, sid))


def stop_all():
    for p in list(procs.values()):
        if p.returncode is None:
            p.terminate()
