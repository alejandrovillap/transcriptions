"""Windows build: find the meeting window and the shared screen inside it.

Used by screenshot_helper.py for automatic frames ("AUTO <seconds> CALL"):
  1. pick_call_window()  the window of the meeting itself (Teams, Zoom, Webex, or a browser
     whose active tab is a meeting). Chat / mail / other windows never qualify. When it is not
     clear which window is the meeting, the answer is None: nothing is captured.
  2. ShareTracker        looks at that window once a second and answers with the rectangle of
     the shared screen, or None while nobody shares (gallery, cameras, avatars).
Nothing is written to disk here; frames without a shared screen are simply forgotten.

There is no public API that says "someone is sharing", so 2. is a visual heuristic: a big
rectangle with straight borders whose inside looks like a screen (sharp text-like edges spread
over it, a few dominant flat colours) and not like a camera picture.
"""

from __future__ import annotations

import re

import cv2
import numpy as np

from video_detect import bordered_rects

# ── 1. The meeting window ────────────────────────────────────────────────────

# First part of the main Teams window's title ("Chat | Ana | Contoso | a@b.com | Microsoft Teams").
TEAMS_NAV = {
    "chat", "chats", "activity", "calendar", "teams", "teams and channels", "calls", "files", "onedrive",
    "apps", "people", "copilot", "search", "settings", "meet", "communities", "assignments", "planner",
    "microsoft teams", "actividad", "calendario", "equipos", "equipos y canales", "llamadas", "archivos",
    "aplicaciones", "personas", "contactos", "buscar", "búsqueda", "configuración", "reunirse", "comunidades",
}
COMPACT = re.compile(r"compact view|vista compacta|sharing control|controles? (?:de|para) (?:uso )?compart", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.\w+")
MEETING_WORD = re.compile(r"\b(?:meeting|webinar|reuni[oó]n|seminario web)\b", re.I)
ZOOM_CLASSES = {"ConfMultiTabContentWndClass", "ZPContentViewWndClass"}
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
GOOGLE_MEET = re.compile(r"^(?:\(\d+\)\s*)?Meet\s*[-–—:]\s*\S", re.I)


def _teams_first(title: str) -> str:
    return re.sub(r"^\(\d+\)\s*", "", title.split("|")[0].strip()).lower()


def pick_call_window(windows: list[dict], main_seen: set[int]) -> dict | None:
    """*windows*: {"id", "owner", "title", "cls", "area"} of the visible windows. *main_seen*
    remembers which Teams window is the main one even while it shows an app we don't know."""
    found, teams = [], []
    for w in windows:
        owner, title = w["owner"].lower(), w["title"].strip()
        if owner in ("ms-teams.exe", "teams.exe"):
            if _teams_first(title) in TEAMS_NAV:
                main_seen.add(w["id"])
            elif title and w["id"] not in main_seen and not COMPACT.search(title):
                teams.append(w)
        elif owner == "zoom.exe":
            if w["cls"] in ZOOM_CLASSES or MEETING_WORD.search(title):
                found.append({**w, "app": "Zoom"})
        elif owner in ("atmgr.exe", "webexmta.exe") or (owner == "ciscocollabhost.exe" and MEETING_WORD.search(title)):
            found.append({**w, "app": "Webex"})
        elif owner in BROWSERS:
            if GOOGLE_MEET.match(title):
                found.append({**w, "app": "Google Meet"})
            elif MEETING_WORD.search(title.split("|")[0]) and re.search(r"\| Microsoft Teams|\bZoom\b|\bWebex\b", title):
                found.append({**w, "app": "Web"})
    # The account's e-mail is part of the main window's title. Prefer a window without it; one
    # that has it only counts when the main window has been told apart from it.
    plain = [w for w in teams if not EMAIL.search(w["title"])]
    if not plain and main_seen:
        plain = teams
    if len(plain) == 1:            # two candidates = not sure which: capture neither
        found.append({**plain[0], "app": "Teams"})
    return max(found, key=lambda w: w["area"]) if found else None


# ── 2. The shared screen inside it ───────────────────────────────────────────

WIDTH = 640             # borders are searched at this width
DETAIL_WIDTH = 1280     # "does it look like a screen" is judged at this width
EDGE = 40               # brightness step between neighbours that a camera picture rarely has
MIN_AREA = 0.25         # of the window
ASPECT = (1.15, 2.6)    # a chat or participants panel is taller than wide
MAX_AREA = 0.97         # more than this is the window itself
FRAME = 4               # pixels cut off around the window
MIN_SUPPORT = 0.84      # how complete the four borders are (a window edge counts 0.75)
GRID = 8


def screen_like(gray: np.ndarray) -> bool:
    """Text and lines spread over the picture, on a few flat colours."""
    h, w = gray.shape
    if h < 60 or w < 80:
        return False
    g = gray.astype(np.int16)
    strong = np.zeros(g.shape, bool)
    strong[:, 1:] |= np.abs(np.diff(g, axis=1)) >= EDGE
    strong[1:, :] |= np.abs(np.diff(g, axis=0)) >= EDGE
    my, mx = max(2, h // 50), max(2, w // 50)        # the border itself is not content
    strong, inner = strong[my:-my, mx:-mx], gray[my:-my, mx:-mx]
    if strong.mean() < 0.004:
        return False
    cells = cv2.resize(strong.astype(np.float32), (GRID, GRID), interpolation=cv2.INTER_AREA) > 0.004
    cols, rows = cells.any(axis=0).sum(), cells.any(axis=1).sum()
    if cells.sum() < 10 or not ((cols >= 4 and rows >= 3) or (cols >= 2 and rows >= 6)):
        return False                                  # an avatar with a name, one caption…
    hist = np.bincount(inner.ravel() >> 3, minlength=32) / inner.size
    return float(np.sort(hist)[-4:].sum()) >= 0.5     # screens: flat colours; cameras: spread out


def exact_colours(img: np.ndarray) -> np.ndarray:
    """One integer per pixel, every few pixels (no averaging: exact colours matter)."""
    step = max(1, img.shape[1] // 960)
    px = img[::step, ::step].astype(np.int32)
    return (px[:, :, 0] << 16) | (px[:, :, 1] << 8) | px[:, :, 2]


def split_by_background(code: np.ndarray, rect) -> bool:
    """Does the window's background run right across the rectangle? Then it holds several
    things (camera tiles, a tile and the chat panel), not one shared screen."""
    H, W = code.shape
    x0, y0, x1, y1 = round(rect[0] * W), round(rect[1] * H), round((rect[0] + rect[2]) * W), round((rect[1] + rect[3]) * H)
    ring = [code[max(0, y0 - 3):max(0, y0 - 2), x0:x1], code[y1 + 2:y1 + 3, x0:x1],
            code[y0:y1, max(0, x0 - 3):max(0, x0 - 2)], code[y0:y1, x1 + 2:x1 + 3]]
    ring = np.concatenate([a.ravel() for a in ring])
    my, mx = max(4, (y1 - y0) // 25), max(4, (x1 - x0) // 25)
    inner = code[y0 + my:y1 - my, x0 + mx:x1 - mx]
    if not inner.size or not ring.size:
        return False
    colours, counts = np.unique(ring, return_counts=True)
    for c, n in zip(colours, counts):
        if n >= 0.1 * ring.size:
            bg = inner == c
            if (bg.mean(axis=0) >= 0.98).any() or (bg.mean(axis=1) >= 0.98).any():
                return True
    return False


def block_rects(code: np.ndarray):
    """Solid blocks interrupting the window's own background, as fractions (x, y, w, h).
    An app paints its background in one exact colour, so even a share that is almost as dark
    (or as white) as the window around it stands out; borders alone would miss it."""
    H, W = code.shape
    colours, counts = np.unique(code, return_counts=True)
    for i in np.argsort(counts)[::-1][:6]:
        if counts[i] < 0.01 * code.size:
            break
        # Background = flat patches of it; single pixels of that colour inside a video are noise.
        flat = cv2.morphologyEx((code == colours[i]).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        contours, _ = cv2.findContours(1 - flat, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)   # LIST: a window has a thin frame around it
        for c in contours:
            x, y, w, h = cv2.boundingRect(c)
            # Background on two opposite sides at least: otherwise the "background" was the
            # toolbar and the block is simply everything below it (chat panel included).
            if not ((x > 1 and x + w < W - 1) or (y > 1 and y + h < H - 1)):
                continue
            if MIN_AREA * W * H <= w * h <= MAX_AREA * W * H and cv2.contourArea(c) >= 0.95 * (w - 1) * (h - 1):
                yield x / W, y / H, w / W, h / H


def find_share(img: np.ndarray) -> tuple[float, float, float, float] | None:
    """Shared screen in a picture of the meeting window (BGR), as x, y, w, h fractions."""
    h, w = img.shape[:2]
    m = FRAME                   # the window's own thin frame would pass for a border
    rect = _find(img[m:h - m, m:w - m])
    if rect is None:
        return None
    sx, sy = (w - 2 * m) / w, (h - 2 * m) / h
    return rect[0] * sx + m / w, rect[1] * sy + m / h, rect[2] * sx, rect[3] * sy


def _find(img: np.ndarray) -> tuple[float, float, float, float] | None:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    IH, IW = gray.shape
    if IW < 480 or IH < 300:
        return None
    small = cv2.resize(gray, (WIDTH, round(IH * WIDTH / IW)), interpolation=cv2.INTER_AREA).astype(np.int16)
    H, W = small.shape
    code = exact_colours(img)
    aspect = lambda w, h: w * IW / (h * IH)
    cands = [(1.0 + 0.35 * w * h, (x, y, w, h)) for x, y, w, h in block_rects(code)
             if ASPECT[0] <= aspect(w, h) <= ASPECT[1]]
    for sup, l, t, r, b in bordered_rects(small):
        w, h = (r - l) / W, (b - t) / H
        if sup >= MIN_SUPPORT and MIN_AREA <= w * h <= MAX_AREA and ASPECT[0] <= aspect(w, h) <= ASPECT[1]:
            cands.append((sup + 0.35 * w * h, (l / W, t / H, w, h)))
    cands.sort(reverse=True)
    detail = gray if IW <= DETAIL_WIDTH else cv2.resize(
        gray, (DETAIL_WIDTH, round(IH * DETAIL_WIDTH / IW)), interpolation=cv2.INTER_AREA)
    dh, dw = detail.shape
    tried: list[tuple] = []
    for _, rect in cands:
        if any(iou(rect, o) > 0.9 for o in tried):
            continue
        tried.append(rect)
        x, y, w, h = rect
        if not split_by_background(code, rect) and screen_like(detail[int(y * dh):int((y + h) * dh), int(x * dw):int((x + w) * dw)]):
            return rect
        if len(tried) >= 6:
            break
    return None


def iou(a, b) -> float:
    ix = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    iy = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    inter = ix * iy
    return inter / (a[2] * a[3] + b[2] * b[3] - inter)


class ShareTracker:
    """Steady answer from frame to frame: a share starts after two frames that agree, its
    rectangle stays put (so slides can be compared with each other), and it ends as soon as the
    rectangle is gone. Frames in between are not used."""

    def __init__(self):
        self.rect = None        # the share being followed
        self.pending = None     # seen once, waiting for a second frame that agrees
        self.misses = 0
        self.size = None

    def reset(self):
        self.__init__()

    def update(self, img: np.ndarray):
        if img.shape[:2] != self.size:      # window resized or another window
            self.reset()
            self.size = img.shape[:2]
        found = find_share(img)
        if self.rect is not None and found is not None and iou(found, self.rect) > 0.9:
            self.misses = 0
            return self.rect
        if found is not None and self.pending is not None and iou(found, self.pending) > 0.9:
            self.rect, self.pending, self.misses = found, None, 0
            return self.rect
        self.pending = found
        if self.rect is not None:
            self.misses += 1
            if self.misses >= 3:
                self.rect = None
        return None

    @property
    def sharing(self) -> bool:
        return self.rect is not None
