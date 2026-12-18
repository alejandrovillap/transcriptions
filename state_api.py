"""Web API for the live project state and the pre-call briefing (project_state.py).

Kept out of server.py so upstream merges stay easy; server.py only does
`app.include_router(state_api.router)` and sets `state_api.hub`.

  GET  /api/projects/{p}/state              the state, what is pending, the running job
  POST /api/projects/{p}/state              {"mode": "update" | "rebuild"}
  PUT  /api/projects/{p}/state              {"text": ...} saved by hand
  DELETE /api/projects/{p}/state            cancel the running job
  GET  /api/projects/{p}/briefing?title=    instant briefing (no title: the meeting window's)

WebSocket messages: {"type": "project_state", project, status, steps, error, cost}

After a session's summary and facts are written on their own (insights_api), the state takes
that meeting in on its own too (setting auto_state, default on).
"""

from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Body, HTTPException

import claude_cli
import project_state as PS
import sessions as S

router = APIRouter()
hub = None
jobs: dict[str, dict] = {}
procs: dict[str, asyncio.subprocess.Process] = {}


def _check(project: str):
    try:
        S.safe_name(project)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not S.project_dir(project).is_dir():
        raise HTTPException(404, "No such project")


def public(job: dict) -> dict:
    return {k: v for k, v in job.items() if not k.startswith("_")}


def broadcast(job: dict):
    if hub is not None:
        hub.emit({"type": "project_state", **public(job)})


def step(job: dict, text: str):
    job["steps"].append({"t": round(time.time() - job["started"], 1), "text": text})
    job["steps"] = job["steps"][-8:]
    broadcast(job)


async def _run(job: dict):
    p = job["project"]
    try:
        fn = PS.rebuild if job["mode"] == "rebuild" else PS.update
        r = await fn(p, on_step=lambda t: step(job, t), register_proc=lambda pr: procs.__setitem__(p, pr))
        job.update(status="done", cost=r["cost"])
        step(job, "Listo")
    except Exception as e:
        if job.get("_cancelled"):
            job.update(status="cancelled", error="Cancelado")
        else:
            job.update(status="failed", error=str(e)[-600:])
        step(job, "Cancelado" if job.get("_cancelled") else "Falló")
    finally:
        procs.pop(p, None)
        job["finished"] = time.time()
        broadcast(job)


def start(project: str, mode: str = "update") -> dict:
    if jobs.get(project, {}).get("status") == "running":
        raise HTTPException(409, "The project state is already being written")
    if not claude_cli.claude_binary():
        raise HTTPException(400, "Claude Code CLI ('claude') not found")
    job = {"project": project, "mode": mode, "status": "running", "started": time.time(), "steps": [],
           "error": "", "cost": None}
    jobs[project] = job
    step(job, "Rehaciendo el estado" if mode == "rebuild" else "Actualizando el estado")
    asyncio.get_running_loop().create_task(_run(job))
    return public(job)


@router.get("/api/projects/{project}/state")
async def state_get(project: str):
    _check(project)
    data = await asyncio.to_thread(PS.load, project)
    job = jobs.get(project)
    return {**data, "job": public(job) if job else None, "auto": bool(S.load_settings().get("auto_state", True))}


@router.post("/api/projects/{project}/state")
async def state_start(project: str, data: dict = Body(default={})):
    _check(project)
    mode = data.get("mode", "update")
    if mode not in ("update", "rebuild"):
        raise HTTPException(400, "Bad mode")
    if not await asyncio.to_thread(PS._ready_sessions, project):
        raise HTTPException(400, "Aún no hay reuniones con resumen en este proyecto")
    return start(project, mode)


@router.put("/api/projects/{project}/state")
async def state_save(project: str, data: dict = Body(...)):
    _check(project)
    text = str(data.get("text") or "")
    if not text.strip():
        raise HTTPException(400, "Empty text")
    await asyncio.to_thread(PS.save_edit, project, text)
    return await asyncio.to_thread(PS.load, project)


@router.delete("/api/projects/{project}/state")
async def state_cancel(project: str):
    _check(project)
    job = jobs.get(project)
    if job and job["status"] == "running":
        job["_cancelled"] = True
        pr = procs.get(project)
        if pr and pr.returncode is None:
            pr.terminate()
    return {"ok": True}


@router.get("/api/projects/{project}/briefing")
async def briefing(project: str, title: str | None = None):
    _check(project)
    return await asyncio.to_thread(PS.briefing, project, title)


async def after_insights(project: str):
    """insights_api, when a session's summary and facts were written on their own."""
    if not S.load_settings().get("auto_state", True):
        return
    while jobs.get(project, {}).get("status") == "running":      # one at a time per project
        await asyncio.sleep(3)
    try:
        start(project, "update")
    except HTTPException:
        pass


def stop_all():
    for pr in list(procs.values()):
        if pr.returncode is None:
            pr.terminate()
