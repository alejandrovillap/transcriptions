"""The voice bank endpoints of server.py on a scratch data folder (synthetic voices)."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(tempfile.mkdtemp(prefix="voices-api-"))
os.environ["VOICE_REC_DATA"] = str(DATA)
os.environ["USHI_PERSONAL_VOICES"] = str(DATA / "personal-voices")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fastapi.testclient import TestClient  # noqa: E402

import sessions as S  # noqa: E402

# This build has no VOICE_REC_DATA: point the data folders at the scratch one before anything runs
S.PROJECTS_DIR = DATA / "projects"
S.WEBUI_DIR = DATA / ".webui"
S.PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

import server  # noqa: E402
from test_voicebank import make_session  # noqa: E402

client = TestClient(server.app, base_url="http://127.0.0.1:8765")


@pytest.fixture(scope="module")
def meeting():
    assert S.PROJECTS_DIR.resolve().is_relative_to(DATA.resolve())
    pdir = S.project_dir("meeting"); (pdir / "transcripts").mkdir(parents=True, exist_ok=True)
    make_session(pdir, "20261201_100000", [("anna", 12), ("boris", 12), ("anna", 6)], seed=1)
    make_session(pdir, "20261202_100000", [("boris", 10), ("anna", 10), ("carl", 10)], seed=2)
    return pdir


def test_session_speakers_flow(meeting):
    r = client.get("/api/projects/meeting/sessions/20261201_100000/speakers")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] and set(d["sidecar"]["clusters"]) == {"1", "2"}
    r = client.post("/api/projects/meeting/sessions/20261201_100000/speakers",
                    json={"op": "new_person", "cluster": "1", "name": "Anna"})
    assert r.status_code == 200, r.text
    r = client.post("/api/projects/meeting/sessions/20261201_100000/speakers",
                    json={"op": "me", "cluster": "2", "name": "Boris"})
    d = r.json()
    assert {p["name"]: p["bank"] for p in d["people"]} == {"Anna": "project", "Boris": "personal"}
    # This build keeps [Speaker N] in the transcript: the names come with the speakers
    # (web/voices.js shows them) and go into the downloaded transcript
    assert {c: n["name"] for c, n in d["names"].items()} == {"1": "Anna", "2": "Boris"}
    r = client.get("/api/projects/meeting/sessions/20261201_100000/download/transcript")
    assert r.status_code == 200, r.text
    assert "[Anna]" in r.text and "[Speaker 1]" not in r.text
    # The second meeting is identified from the banks
    d = client.post("/api/projects/meeting/sessions/20261202_100000/speakers/identify", json={}).json()
    names = {c: n["name"] for c, n in d["names"].items()}
    assert names["1"] == "Boris" and names["2"] == "Anna" and names["3"] is None
    assert client.post("/api/projects/meeting/sessions/20261202_100000/speakers",
                       json={"op": "assign", "cluster": "9", "person": "x"}).status_code == 400


def test_bank_pages_export_import(meeting):
    v = client.get("/api/voices?project=meeting").json()
    assert [p["name"] for p in v["project"]["people"]] == ["Anna"]
    assert [p["name"] for p in v["personal"]["people"]] == ["Boris"] and v["personal"]["people"][0]["me"]
    anna = v["project"]["people"][0]["id"]
    r = client.post("/api/voices/people?project=meeting", json={"op": "rename", "person": anna, "name": "Anna Petrova"})
    assert r.status_code == 200 and r.json()["project"]["people"][0]["aliases"] == ["Anna"]
    blob = client.get("/api/voices/export?project=meeting&bank=project").content
    assert blob[:2] == b"PK"
    # Into a second project folder: a new bank, merge plan, apply
    S.project_dir("Other").mkdir(parents=True, exist_ok=True)
    plan = client.put("/api/voices/import?project=Other", content=blob).json()
    assert plan["people"][0]["action"] == "add"
    res = client.post("/api/voices/import/apply", json={"token": plan["token"]}).json()
    assert res["added"] == 1 and res["samples"] > 0
    assert client.get("/api/voices?project=Other").json()["project"]["people"][0]["name"] == "Anna Petrova"
    # Move Anna to the personal bank
    r = client.post("/api/voices/people?project=meeting", json={"op": "move", "person": anna})
    assert r.status_code == 200, r.text
    assert {p["name"] for p in r.json()["personal"]["people"]} == {"Anna Petrova", "Boris"}
    assert client.delete("/api/voices/samples?project=meeting").status_code == 400
    r = client.get("/api/voices/eval?project=meeting&save=0")
    assert r.status_code == 200 and "trials" in r.json()


def test_rebuild_job(meeting):
    import time
    r = client.post("/api/voices/rebuild?project=meeting", json={"mode": "identify"})
    assert r.status_code == 200 and r.json()["total"] == 2
    for _ in range(100):
        job = client.get("/api/voices?project=meeting").json()["job"]
        if job and job["status"] == "done":
            break
        time.sleep(0.05)
    assert job["status"] == "done" and not job["errors"], job


def test_move_session_takes_its_voices(meeting):
    """Moving a meeting to another project takes its voices along and keeps the names given."""
    sid = "20261202_100000"
    r = client.get(f"/api/projects/meeting/sessions/{sid}/speakers")
    assert r.status_code == 200, r.text
    S.transcript_path("meeting", sid).parent.mkdir(parents=True, exist_ok=True)
    if not S.transcript_path("meeting", sid).exists():
        S.transcript_path("meeting", sid).write_text("[10:00:00] [Speaker 1] hola\n", encoding="utf-8")
    r = client.post(f"/api/projects/meeting/sessions/{sid}/speakers",
                    json={"op": "new_person", "cluster": "3", "name": "Solo Aqui", "bank": "project"})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/projects/meeting/sessions/{sid}/move", json={"project": "otro"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["project"] == "otro" and "voices_error" not in out, out
    assert "Solo Aqui" in out["voices"]["removed_people"]
    old = client.get("/api/voices?project=meeting").json()["project"]
    assert all(p["name"] != "Solo Aqui" for p in old.get("people", []))
    d = client.get(f"/api/projects/otro/sessions/{sid}/speakers").json()
    assert d["sidecar"]["session"] == f"otro/{sid}"
    assert d["names"]["3"]["name"] == "Solo Aqui"
