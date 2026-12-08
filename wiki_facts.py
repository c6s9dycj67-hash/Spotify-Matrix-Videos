"""Wiki Facts: a random Wikipedia article (title, picture and first sentences) scrolls up a white page in black text.

Drop this file in scenes/special. It needs internet: the next article is fetched in the
background from Wikipedia's public API, so the scene never stalls waiting for the network.
Each time the scene starts again it shows a new random article.
"""

import threading
import time
from io import BytesIO
from typing import List, Optional

from PIL import Image, ImageDraw, ImageFont

try:
    from scene_base import SIZE
except Exception:           # keeps the file usable on its own
    SIZE = 64

DURATION = 30               # seconds this scene is on the panel (scenes that read DURATION use it)

API = "https://en.wikipedia.org/api/rest_v1/page/random/summary"
HEADERS = {"User-Agent": "LEDMatrixWikiFacts/1.0 (hobby 64x64 LED panel project)"}

WHITE, BLACK, GREY = (255, 255, 255), (0, 0, 0), (170, 170, 170)
MARGIN = 2
TEXT_W = SIZE - 2 * MARGIN
SCROLL_SPEED = 10.0         # pixels per second
HOLD_START, HOLD_END = 2.5, 2.0
MAX_PAGE_H = SIZE + int(SCROLL_SPEED * (DURATION - HOLD_START - HOLD_END - 1))
IMG_MAX_H = 42


def _font(bold: bool):
    names = (["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"] if bold
             else ["DejaVuSans.ttf", "LiberationSans-Regular.ttf"])
    for n in names:
        try:
            return ImageFont.truetype(n, 8)
        except Exception:
            pass
    return ImageFont.load_default()


FONT, FONT_BOLD = _font(False), _font(True)
LINE_H = 10


def _wrap(text: str, font, width: int = TEXT_W) -> List[str]:
    """Word-wrap text to `width` pixels (very long words are split)."""
    lines, cur = [], ""
    for word in text.split():
        while font.getlength(word) > width:               # a word wider than the panel
            cut = len(word)
            while cut > 1 and font.getlength(word[:cut]) > width:
                cut -= 1
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:cut])
            word = word[cut:]
        trial = word if not cur else cur + " " + word
        if font.getlength(trial) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _sentences(text: str) -> List[str]:
    out, cur = [], ""
    for chunk in text.replace("\n", " ").split(" "):
        cur = (cur + " " + chunk).strip()
        if chunk.endswith((".", "!", "?")) and len(chunk) > 3 and not chunk[:-1].isupper():
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def _fetch_fact() -> Optional[dict]:
    """One random article: {"title", "extract", "image"(PIL or None)}, or None if it failed."""
    import requests
    for _ in range(6):
        resp = requests.get(API, headers=HEADERS, timeout=10)
        resp.raise_for_status()                           # 403 / 429 etc. show up in the log as such
        data = resp.json()
        extract = (data.get("extract") or "").strip()
        if data.get("type") == "disambiguation" or len(extract) < 80:
            continue                                      # skip "may refer to" pages and stubs
        image = None
        url = (data.get("thumbnail") or {}).get("source")
        if url:
            try:
                pic = requests.get(url, headers=HEADERS, timeout=10)
                pic.raise_for_status()
                im = Image.open(BytesIO(pic.content))
                if im.mode in ("RGBA", "LA", "P"):
                    im = im.convert("RGBA")
                    bg = Image.new("RGBA", im.size, WHITE + (255,))
                    im = Image.alpha_composite(bg, im)
                image = im.convert("RGB")
            except Exception:
                image = None                              # no picture is fine: text only
        return {"title": data.get("title", ""), "extract": extract, "image": image}
    return None


def build_page(fact: dict) -> Image.Image:
    """The tall white 'article' image that gets scrolled: title, rule, picture, text."""
    title_lines = _wrap(fact["title"], FONT_BOLD)
    pic = None
    if fact["image"] is not None:
        im = fact["image"]
        scale = min(TEXT_W / im.width, IMG_MAX_H / im.height)
        pic = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)

    head_h = MARGIN + len(title_lines) * LINE_H + 3 + 2          # title + rule
    pic_h = (pic.height + 4) if pic else 0
    sentences, body = _sentences(fact["extract"]), []
    while sentences:                                             # as many sentences as fit the time
        body = _wrap(" ".join(sentences), FONT)
        if head_h + pic_h + len(body) * LINE_H + MARGIN + SIZE // 2 <= MAX_PAGE_H:
            break
        sentences.pop()
    if not sentences:                                            # one huge sentence: cut it
        body = _wrap(fact["extract"], FONT)
        room = (MAX_PAGE_H - head_h - pic_h - MARGIN - SIZE // 2) // LINE_H
        body = body[:max(1, room)]
        body[-1] = body[-1].rstrip(" ,;:") + "..."

    h = max(SIZE, head_h + pic_h + len(body) * LINE_H + MARGIN + 4)
    page = Image.new("RGB", (SIZE, h), WHITE)
    d = ImageDraw.Draw(page)
    d.fontmode = "1"                                             # crisp, no grey fuzz on the LEDs
    y = MARGIN
    for line in title_lines:
        d.text((MARGIN, y), line, font=FONT_BOLD, fill=BLACK)
        y += LINE_H
    d.line((MARGIN, y + 1, SIZE - MARGIN - 1, y + 1), fill=GREY)  # Wikipedia-style heading rule
    y += 5
    if pic:
        px = (SIZE - pic.width) // 2
        page.paste(pic, (px, y))
        d.rectangle((px - 1, y - 1, px + pic.width, y + pic.height), outline=GREY)
        y += pic.height + 4
    for line in body:
        d.text((MARGIN, y), line, font=FONT, fill=BLACK)
        y += LINE_H
    return page


def _message_page(text: str) -> Image.Image:
    page = Image.new("RGB", (SIZE, SIZE), WHITE)
    d = ImageDraw.Draw(page)
    d.fontmode = "1"
    lines = _wrap(text, FONT)
    y = (SIZE - len(lines) * LINE_H) // 2
    for line in lines:
        d.text((MARGIN, y), line, font=FONT, fill=BLACK)
        y += LINE_H
    return page


class WikiFacts:
    """Wiki Facts: a random Wikipedia article scrolls up a white page in black text, with its picture if it has one."""
    DURATION = DURATION

    def __init__(self):
        self._page: Optional[Image.Image] = None      # what is on screen now
        self._next: Optional[Image.Image] = None      # already downloaded, waiting for the next round
        self._lock = threading.Lock()
        self._fetching = False
        self._last_t = -1.0
        self._t_base = 0.0
        self._retry_at = 0.0
        self._fails = 0                               # failures in a row (the wait before retrying grows)
        self._loading = _message_page("Loading Wikipedia...")
        self._offline = _message_page("Can't reach Wikipedia")
        self._failed = False
        self._start_fetch()

    # ---- background download -------------------------------------------------
    def _start_fetch(self) -> None:
        with self._lock:
            if self._fetching or self._next is not None:
                return
            if time.time() < self._retry_at:           # a download just failed: wait before asking again
                return
            self._fetching = True
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self) -> None:
        try:
            fact = _fetch_fact()
            page = build_page(fact) if fact else None
        except Exception as exc:
            print(f"[wiki] could not get an article ({type(exc).__name__}: {exc})")
            page = None
        with self._lock:
            self._fetching = False
            self._failed = page is None
            if page is not None:
                self._next = page
                self._fails = 0
            else:
                self._fails += 1                       # 10, 20, 30 ... up to 60 seconds between tries
                self._retry_at = time.time() + min(60, 10 * self._fails)

    # ---- drawing -------------------------------------------------------------
    def _advance(self) -> None:
        """Move on to the freshly downloaded article (if there is one) and start fetching the next."""
        with self._lock:
            if self._next is not None:
                self._page, self._next = self._next, None
        self._start_fetch()

    def __call__(self, t: float) -> Image.Image:
        if t < self._last_t - 0.5:                     # the scene restarted: show a new article
            self._advance()
            self._t_base = t
        self._last_t = t
        if self._page is None:                         # first article not here yet
            self._advance()
            if self._page is None:                     # (_advance above already retries when it is time)
                return (self._offline if self._failed else self._loading).copy()
            self._t_base = t                           # start scrolling from the top now
        local = max(0.0, t - self._t_base)

        page = self._page
        span = page.height - SIZE
        if span <= 0:
            return page.crop((0, 0, SIZE, SIZE))
        off = int(max(0.0, min(span, (local - HOLD_START) * SCROLL_SPEED)))
        return page.crop((0, off, SIZE, off + SIZE))


NAME = "wiki-facts"          # short name for --scenes and --list-scenes
SCENE = WikiFacts            # what the scene loader looks for (see scenes/_template.py)
