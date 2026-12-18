"""Facts and summary of a session (Windows build), adapted from the author's knowledge.py (e289e54).

Per session, in projects/<P>/sessions/<sid>/:
  facts.md       who said what, when and in what context: one entry per fact ([F01] …) with
                 speaker, timestamp, context, statement, quote and #type/ #topic/ tags
  summary.md     agreed, discussed, new and important, who said what, next steps, open questions
  insights.json  when each was made, from what, and a signature to tell when it is out of date

The author's version also reorganised projects into folders anywhere on disk and sent the whole
project knowledge to every Beautify; here a project stays projects/<P>, and the facts of all its
sessions are what the local index (phase 2 of BACKLOG.md) will search.

Claude runs as in beautify_direct.py: Claude Code with no tools and no thinking, one reply.
The source is the latest Beautified version as text when there is one (names and terms already
fixed), else the transcript with the names the voice bank knows.

  python insights.py <project> <sid> facts|summary
"""

from __future__ import annotations

import asyncio
import html as html_lib
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import claude_cli
import sessions as S

KINDS = ("facts", "summary")
CHUNK_CHARS = 120_000            # source text per call; a longer session is done in parts
SYSTEM = ("You turn meeting transcripts into precise Markdown documents. "
          "Reply with the Markdown only: no fences, no comments before or after it.")

TYPE_TAGS = ("as-is-fact", "pain-point", "requirement", "decision", "constraint", "metric", "feedback",
             "action-item", "open-question", "idea")

FACTS_PROMPT = """\
Extract the facts from the recorded session below into a Markdown fact sheet. Its purpose: anyone can later \
find out quickly WHO said WHAT, WHEN and in WHAT CONTEXT, without going back to the recording. The sheet joins \
the knowledge base of the project "{project}": people search it by speaker, topic and tag, and other recordings \
are compared with it.

Session: "{title}", {date}, {time_range}.
{part_note}
## Who is who
Name people as the notes, the glossary and the session itself tell (introductions, how people address each \
other, meeting account names). {me_note}

## Format (follow it exactly: a program reads it)
---
title: "<meeting title>"
date: "<YYYY-MM-DD or unknown>"
project: "{project}"
session: "{sid}"
participants:
  - name: "<Name>"
    org: "<organization, or unknown>"
    role: "<role, or unknown>"
tags_used: ["type/...", "topic/..."]
facts_count: <N>
---

# <Meeting title>

## Overview
- **Topics:** <the main topics, comma-separated>
- **Key takeaways:**
  - <the most important points, decisions and numbers>
- **Transcription notes:** <speech-to-text errors you corrected, passages that were unclear>

## 1. <Topic>

### [F01] <Short self-contained title>
- **Speaker:** <Name> (<organization>)
- **Timestamp:** `HH:MM:SS` or `HH:MM:SS–HH:MM:SS` (several ranges separated by commas)
- **Context:** <the question or situation that led to it and who raised it; `[Implied]` if the speaker raised it unprompted>
- **Statement:** <what was said, complete and self-contained: every number, name, rule, exception and workaround>
- **Quote:** *"<the key sentence, verbatim>"*
- **Tags:** `#type/...` `#topic/...`

## Open items
| ID | Owner | Item | Timestamp |
|---|---|---|---|
| F07 | <Name> | <what was promised, or the question left open> | `HH:MM:SS` |

## Rules
- Number the facts F01, F02, … in order; facts_count is their number. Quote is optional.
- One fact is one idea (a requirement, a pain point, a decision, a number…). A speaker's explanation spread \
over several short turns is one fact with a time range; different ideas are different facts.
- Keep every number, date, name, system and term exactly. Fix obvious speech-to-text errors only where the \
context makes them certain (list them in Transcription notes); keep a doubtful word as heard, marked [?].
- Nothing invented: only what was said or shown. Leave out small talk and logistics.
- Tags: at least one #type/ tag from: {type_tags}; plus #topic/<short-kebab-name> tags for what the fact is \
about (systems, products, processes, areas, places). Reuse the tags the project already uses where they fit, \
and make new ones only when needed:
{known_tags}
- Tags stay in English kebab-case; everything else is written in the language of the speech (Spanish if the \
meeting was in Spanish); quotes stay verbatim.
Reply with the Markdown only.

## Notes and glossary (authoritative for names and terms)
{notes}

## Source
{text}
"""

SUMMARY_PROMPT = """\
Write a summary of the recorded session below, in Markdown. Write ALL of it, the headings and the labels \
too, in the language most of the meeting was spoken in (translate the headings of the format below if that \
is not English). Add no note about the language.

Session: "{title}", project "{project}", {date}, {time_range}.
{part_note}{me_note}

# <Meeting title>
**Date:** <date> · **Participants:** <Name (role, organization)>, …

## In short
<two to four sentences: what it was about and how it ended>

## Agreed and decided
- <decision or agreement> - <who>

## Discussed
- <topic>: <the gist, a line or two>

## New and important
- <surprises, risks, numbers, changed positions>

## Who said what
- **<Name>**: <their main points and positions>

## Next steps
- **<Who>** - <what> - <by when, if said>

## Open questions
- <question>

Leave out a section that would be empty. Only what was actually said; no filler. Use the notes and the \
glossary for names and terms. Reply with the Markdown only.

## Notes and glossary
{notes}

## Source
{text}
"""

MERGE_SUMMARY = """\
The session was long, so it was summarized in parts. Merge these partial summaries into ONE summary in the \
same format and language: one title, one list per section, no repetitions, keep every decision, number, \
name and next step. Reply with the Markdown only.

{text}
"""

PROMPTS = {"facts": FACTS_PROMPT, "summary": SUMMARY_PROMPT}
PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")
FACT_RE = re.compile(r"^### \[F(\d+)\]", re.M)
TAG_RE = re.compile(r"#((?:[a-z]+)/[a-z0-9][a-z0-9._-]*)")
FRONT_RE = re.compile(r"\A---\n(.*?)\n---\n?", re.S)


def fill(template: str, **values) -> str:
    return PLACEHOLDER_RE.sub(lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0), template)


# ── files ────────────────────────────────────────────────────────────────────

def insight_path(project: str, sid: str, kind: str) -> Path:
    if kind not in KINDS:
        raise ValueError(f"Unknown kind: {kind}")
    return S.session_dir(project, sid) / f"{kind}.md"


def _meta_path(project: str, sid: str) -> Path:
    return S.session_dir(project, sid) / "insights.json"


def session_signature(project: str, sid: str) -> str:
    """Changes when the session gets new speech or a new Beautified version."""
    lines = sum(1 for l in S.read_transcript(project, sid).splitlines() if S.LINE_RE.match(l))
    latest = S.latest_version(S.load_manifest(project, sid))
    return f"{lines}:{latest['v'] if latest else 0}"


def session_insights(project: str, sid: str) -> dict:
    """{facts: {at, stale, edited, model, source, count, text} | None, summary: {...} | None}"""
    meta = S._read_json(_meta_path(project, sid), {})
    sig = None
    out = {}
    for kind in KINDS:
        p = insight_path(project, sid, kind)
        if not p.is_file():
            out[kind] = None
            continue
        m = meta.get(kind) or {}
        if sig is None:
            sig = session_signature(project, sid)
        text = p.read_text(encoding="utf-8", errors="replace")
        out[kind] = {"at": m.get("at", ""), "stale": m.get("sig") != sig, "edited": bool(m.get("edited")),
                     "model": m.get("model", ""), "source": m.get("source", ""), "cost": m.get("cost"),
                     "count": len(FACT_RE.findall(text)) if kind == "facts" else None, "text": text}
    return out


def write_insight(project: str, sid: str, kind: str, text: str):
    """Saved by hand from the UI: kept as edited."""
    p = insight_path(project, sid, kind)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.rstrip() + "\n", encoding="utf-8")
    meta = S._read_json(_meta_path(project, sid), {})
    meta.setdefault(kind, {})["edited"] = True
    S._write_json(_meta_path(project, sid), meta)


def delete_insight(project: str, sid: str, kind: str):
    insight_path(project, sid, kind).unlink(missing_ok=True)
    meta = S._read_json(_meta_path(project, sid), {})
    meta.pop(kind, None)
    S._write_json(_meta_path(project, sid), meta)


def known_tags(project: str, limit: int = 80) -> list[str]:
    """#topic/ tags already used in the project's facts, most used first (so new facts reuse them)."""
    counts: dict[str, int] = {}
    sroot = S.project_dir(project) / "sessions"
    for p in sroot.glob("*/facts.md") if sroot.is_dir() else []:
        for t in re.findall(r"#(topic/[a-z0-9][a-z0-9._-]*)", p.read_text(encoding="utf-8", errors="replace")):
            counts[t] = counts.get(t, 0) + 1
    return [t for t, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:limit]]


# ── source ───────────────────────────────────────────────────────────────────

def html_to_text(html: str) -> str:
    """A Beautified document as plain text: sections, speaker turns with times, callouts."""
    html = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", "", html)
    html = re.sub(r"(?is)<figure\b.*?</figure>", "", html)
    html = re.sub(r"(?i)<br\s*/?>", "\n", html)
    html = re.sub(r"(?i)</(p|div|li|h[1-6]|aside|section|header|footer|tr)>", "\n", html)
    html = re.sub(r"(?i)<(li)\b[^>]*>", "- ", html)
    text = html_lib.unescape(re.sub(r"<[^>]+>", " ", html))
    lines = [" ".join(l.split()) for l in text.splitlines()]
    return "\n".join(l for l in lines if l)


def _named(project: str, sid: str, text: str) -> str:
    """[Speaker N] → [Name] where the voice bank is sure or you named them."""
    try:
        import voices_api
        names = {c: n["name"] for c, n in voices_api.names_map(project, sid).items()
                 if n.get("name") and n.get("level") != "maybe"}
    except Exception:
        return text
    return re.sub(r"\[Speaker (\d+)\]", lambda m: f"[{names[m.group(1)]}]" if m.group(1) in names else m.group(0), text)


def session_source(project: str, sid: str) -> tuple[str, str]:
    """(text, what it is): the latest Beautified version as text, else the transcript."""
    latest = S.latest_version(S.load_manifest(project, sid))
    doc = S.session_dir(project, sid) / latest["html"] if latest and latest.get("html") else None
    if doc and doc.is_file():
        return html_to_text(doc.read_text(encoding="utf-8", errors="replace")), f"versión anotada v{latest['v']}"
    text = S.beautify_text(project, sid)
    text = re.sub(r"(?m)^\[\d{2}:\d{2}:\d{2}\] \[screenshot: [^\]]*\]\n?", "", text)
    return _named(project, sid, text), "transcripción"


def _notes(project: str) -> str:
    parts = [S.load_notes(project).strip()]
    try:
        import vault
        parts.append(vault.glossary_block(project).strip())
    except Exception:
        pass
    return "\n\n".join(p for p in parts if p) or "(none)"


def _me_note() -> str:
    """Who records ("we"), from the personal voice bank."""
    try:
        import voicebank as VB
        b = VB.VoiceBank(VB.personal_bank_dir(), kind="personal")
        me = next((p["name"] for p in b.people.values() if p.get("me")), "")
    except Exception:
        me = ""
    if not me:
        return "If nothing says who records the meeting, treat all speakers alike."
    return (f"{me} records these meetings. Their questions and proposals go into Context; record as facts what "
            f"{me} stated, decided or committed to, and what the others answered, confirmed, corrected or rejected.")


def _split(text: str, budget: int = CHUNK_CHARS) -> list[str]:
    if len(text) <= budget * 1.2:
        return [text]
    parts, cur = [], ""
    for line in text.splitlines(keepends=True):
        if len(cur) + len(line) > budget and cur:
            parts.append(cur)
            cur = ""
        cur += line
    if cur:
        parts.append(cur)
    return parts


def _strip_fences(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:markdown|md)?\s*\n(.*?)\n```\s*$", text, re.S)
    return m.group(1).strip() if m else text


# ── facts sheet tidy-up (as in the author's knowledge.py) ───────────────────

def tidy_facts(md: str) -> str:
    """Facts numbered F01… in order, and facts_count / tags_used in the front matter matching the body."""
    n = [0]
    ids: dict[str, str] = {}

    def renum(m):
        n[0] += 1
        ids.setdefault(f"F{int(m.group(1)):02d}", f"F{n[0]:02d}")
        return f"### [F{n[0]:02d}]"
    fm_match = FRONT_RE.match(md)
    body_start = fm_match.end() if fm_match else 0
    head, body = md[:body_start], FACT_RE.sub(renum, md[body_start:])
    body = re.sub(r"(?m)^\|\s*F(\d+)\s*\|", lambda m: f"| {ids.get(f'F{int(m.group(1)):02d}', m.group(0)[1:-1].strip())} |", body)
    tags = sorted(set(TAG_RE.findall(body)))
    if head:
        fm = head[4:].rsplit("\n---", 1)[0]
        fm = re.sub(r"(?m)^facts_count:.*$", f"facts_count: {n[0]}", fm) if "facts_count:" in fm else fm + f"\nfacts_count: {n[0]}"
        tags_yaml = "tags_used: [" + ", ".join(f'"{t}"' for t in tags) + "]"
        fm = re.sub(r"(?ms)^tags_used:.*?(?=^\w[\w_]*:|\Z)", tags_yaml + "\n", fm) if "tags_used:" in fm else fm + "\n" + tags_yaml
        head = "---\n" + fm.strip("\n") + "\n---\n"
    return head + body


def _merge_fact_parts(parts: list[str]) -> str:
    out = parts[0].rstrip()
    for p in parts[1:]:
        first = re.search(r"(?m)^## (?!Overview\b)", p)
        p = p[first.start():] if first else FRONT_RE.sub("", p, count=1)
        out += "\n\n" + p.strip()
    items = re.findall(r"(?ms)^## Open items\s*\n(.*?)(?=^## |\Z)", out)
    if len(items) > 1:
        rows = [l for t in items for l in t.splitlines() if l.startswith("|") and not re.match(r"^\|\s*(ID|-)", l)]
        out = re.sub(r"(?ms)^## Open items\s*\n.*?(?=^## |\Z)", "", out).rstrip()
        out += "\n\n## Open items\n| ID | Owner | Item | Timestamp |\n|---|---|---|---|\n" + "\n".join(rows) + "\n"
    return out


# ── Claude ───────────────────────────────────────────────────────────────────

def _command(model: str, system: str = SYSTEM) -> list[str]:
    exe = claude_cli.claude_binary()
    if not exe:
        raise RuntimeError("Claude Code CLI ('claude') not found in PATH")
    return [exe, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
            "--model", model or "sonnet", "--tools", "", "--system-prompt", system,
            "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"]


async def _ask(prompt: str, model: str, on_chars=None, register_proc=None, system: str = SYSTEM) -> tuple[str, float]:
    env = {**os.environ, "MAX_THINKING_TOKENS": "0", "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "32000"}
    proc = await asyncio.create_subprocess_exec(
        *_command(model, system), cwd=str(S.ROOT), env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, limit=64 * 1024 * 1024)
    if register_proc:
        register_proc(proc)
    proc.stdin.write(prompt.encode("utf-8"))
    await proc.stdin.drain()
    proc.stdin.close()
    out, result = [], {}
    async for raw in proc.stdout:
        ev = claude_cli.parse_line(raw)
        if not ev:
            continue
        d = claude_cli.text_delta(ev)
        if d:
            out.append(d)
            if on_chars:
                on_chars(len(d))
        if ev.get("type") == "result":
            result = ev
    err = (await proc.stderr.read()).decode("utf-8", errors="replace")
    await proc.wait()
    if proc.returncode != 0 or result.get("is_error"):
        raise RuntimeError((result.get("result") or err or "Claude failed").strip()[-600:])
    return "".join(out) or (result.get("result") or ""), float(result.get("total_cost_usd") or 0.0)


async def generate(project: str, sid: str, kind: str, settings: dict | None = None,
                   on_step=None, on_chars=None, register_proc=None) -> dict:
    """Write sessions/<sid>/<kind>.md. Returns {"path", "cost", "count"}."""
    if kind not in KINDS:
        raise ValueError(f"Unknown kind: {kind}")
    settings = settings or S.load_settings()
    model = settings.get("beautify_model") or "sonnet"
    step = on_step or (lambda _t: None)
    text, what = await asyncio.to_thread(session_source, project, sid)
    if not text.strip():
        raise ValueError("The session has no speech yet")
    times = re.findall(r"(?m)^\[(\d{2}:\d{2}:\d{2})\]", S.read_transcript(project, sid))
    dt = S.sid_datetime(sid)
    values = {"project": project, "sid": sid, "title": S.session_title(project, sid) or sid,
              "date": dt.strftime("%Y-%m-%d") if dt else "date unknown",
              "time_range": f"{times[0]}–{times[-1]}" if times else "",
              "type_tags": ", ".join(TYPE_TAGS),
              "known_tags": "\n".join(f"  #{t}" for t in known_tags(project)) or "  (none yet)",
              "notes": _notes(project), "me_note": _me_note()}
    parts = _split(text)
    replies, cost, start = [], 0.0, 1
    for k, part in enumerate(parts, 1):
        step(f"Parte {k} de {len(parts)}" if len(parts) > 1 else f"Leyendo la {what} ({len(text) // 1000} K caracteres)")
        note = ""
        if len(parts) > 1:
            note = (f"The session is long: this is part {k} of {len(parts)}. Work on this part only"
                    + (f"; number its facts from F{start:02d}" if kind == "facts" else "") + ".\n")
        prompt = fill(PROMPTS[kind], **values, part_note=note, text=f"({what})\n{part}")
        reply, c = await _ask(prompt, model, on_chars, register_proc)
        cost += c
        reply = _strip_fences(reply)
        replies.append(reply)
        start += len(FACT_RE.findall(reply))
    if kind == "facts":
        body = tidy_facts(_merge_fact_parts(replies) if len(replies) > 1 else replies[0])
    elif len(replies) > 1:
        step("Uniendo las partes")
        reply, c = await _ask(fill(MERGE_SUMMARY, text="\n\n---\n\n".join(replies)), model, on_chars, register_proc)
        cost += c
        body = _strip_fences(reply)
    else:
        body = replies[0]
    if not body.strip():
        raise RuntimeError("Claude returned an empty reply")
    p = insight_path(project, sid, kind)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body.strip() + "\n", encoding="utf-8")
    meta = S._read_json(_meta_path(project, sid), {})
    meta[kind] = {"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "sig": session_signature(project, sid),
                  "model": model, "source": what, "cost": round(cost, 4)}
    S._write_json(_meta_path(project, sid), meta)
    return {"path": str(p), "cost": round(cost, 4), "count": len(FACT_RE.findall(body)) if kind == "facts" else None}


def main():
    if len(sys.argv) != 4 or sys.argv[3] not in KINDS:
        print(__doc__.strip().splitlines()[-1].strip())
        sys.exit(2)
    sys.stdout.reconfigure(encoding="utf-8")
    r = asyncio.run(generate(sys.argv[1], sys.argv[2], sys.argv[3], on_step=lambda t: print(t, flush=True)))
    print(r)


if __name__ == "__main__":
    main()
