"""Local content drafts: Instagram queue posts and YouTube content packs.

Everything here is written to local folders from the saved product records. The templates
need no network, model call or account access, and an explicit rewrite can pass the text
through the local Ollama model; the template is used whenever that model cannot answer.
Nothing is uploaded or published.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import urllib.parse
import uuid
import zlib
from functools import lru_cache
from pathlib import Path

from .storage import State, utc

ACCOUNT = "prompt_copy_studio"
BRAND = "Prompt Copy Studio"
CAPTION_LIMIT = 2200
# Instagram's published feed limits (Meta IG User Media reference, read 2026-11-29).
INSTAGRAM_RATIO_MIN = 0.8        # 4:5 portrait
INSTAGRAM_RATIO_MAX = 1.91       # 1.91:1 landscape
INSTAGRAM_IMAGE_BYTES = 8_000_000
INSTAGRAM_MEDIA_LIMIT = 20       # carousel items
INSTAGRAM_HASHTAG_LIMIT = 30     # API reference
INSTAGRAM_HASHTAG_GUIDANCE = 5   # help centre: "up to 5 tags on a post"
INSTAGRAM_MENTION_LIMIT = 20
INSTAGRAM_WIDTH = (320, 1440)    # outside this Instagram rescales
INSTAGRAM_SUFFIXES = (".jpg", ".jpeg", ".png")
JPEG_SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                    0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
YOUTUBE_TITLE_LIMIT = 100
YOUTUBE_DESCRIPTION_LIMIT = 5000
YOUTUBE_TAG_LIMIT = 500
CHAPTERS = ("Planned chapters (edit to match the recording)\n"
            "0:00 Open\n0:20 What's inside\n1:00 Live look\n2:00 Wrap-up")
ART_TIMEOUT = 120
ART_NEGATIVE = ("text, words, letters, numbers, captions, watermark, logo, signature, "
                "blurry, low quality, distorted")
MODEL_CHOICES = {"", "template"}
# Channel → (utm_source, utm_medium). The product record keeps the untagged checkout link.
CHANNEL_TAGS = {"instagram": ("instagram", "social"), "youtube": ("youtube", "social"),
                "website": ("website", "listing")}
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
                "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
                "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
                "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100}
# A count written in words still claims a page count, so "ten pages" is checked like "10 pages".
PAGE_CLAIM = re.compile(
    r"\b(?P<count>\d[\d,]*|" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + r")\s*-?\s*pages?\b", re.I)
CAPTION_PROMPT = (
    "Rewrite the Instagram caption below in a warm, specific human voice for a small business. "
    "Keep the product name, every fact the draft states and the checkout link exactly as written. "
    "Do not invent testimonials, results, page counts, prices, discounts or guarantees. "
    "Do not add emoji. Keep the hashtags. Stay under {limit} characters. "
    "Return only the finished caption, with no preamble and no code fences."
)
YOUTUBE_PROMPT = (
    "Rewrite the YouTube description below in a clear, natural human voice for a small business. "
    "Keep the product name, every fact the draft states, the checkout link and the planned chapter "
    "list. Do not invent results, page counts, prices or guarantees, and do not add chapters that "
    "are not already listed. Stay under {limit} characters. "
    "Return only the finished description, with no preamble and no code fences."
)


# A marketing-content request that names the owner's own website is answered from the
# fetched page and the saved product records, not from the model's memory of the brand.
MARKETING_WRITE = re.compile(
    r"^(?:write|draft|create|make|generate|compose|produce|develop|design|plan|brainstorm|"
    r"prepare|improve|rewrite|revise|edit)\b", re.I)
MARKETING_CONTENT = re.compile(
    r"\b(?:marketing|promotional|promotion|promo|advertising|ads?|campaign|launch|landing|"
    r"home ?page|sales page|copy|content|blurb|pitch|social(?: media)?|instagram|youtube|"
    r"email|posts?|captions?|descriptions?|pages?|brochure|flyer)\b", re.I)
OWN_SITE = re.compile(r"\b(?:my|our) (?:website|web ?site|site|store|storefront|shop|web ?page)\b", re.I)
URL_TEXT = re.compile(r"https?://[^\s<>\"']+", re.I)
BARE_DOMAIN = re.compile(r"(?<![\w@.-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}(?![\w-])", re.I)
# Prompts this module and the runtime build for their own writing steps; they quote a URL or
# the word "page" and must not be treated as a new marketing request.
MARKETING_SITE_SENTINELS = (
    "write the marketing content the user asked for",
    "write a short product listing using only these",
    "write practical website improvements using only this",
)


def _named_site(text, configured):
    """The website a request names: an explicit URL, the configured site, or a bare domain."""
    found = URL_TEXT.search(text)
    if found:
        return found.group(0).rstrip(".,;:!?)]}")
    host = urllib.parse.urlsplit(configured).hostname if configured else ""
    if host and re.search(r"(?<![\w@.-])" + re.escape(host) + r"(?![\w-])", text, re.I):
        return configured
    found = BARE_DOMAIN.search(text)
    return "https://" + found.group(0) if found else ""


def marketing_site_request(command, store_url=""):
    """The website to ground a marketing-content request for the owner's own site, or None.

    "Write website copy for the homepage" names no site and stays text-only. "Write marketing
    content for my website" returns the configured site so the page and the saved product
    records are read before any text is written; an empty string means the request names the
    owner's site but no website URL is configured.
    """
    text = str(command or "").strip()
    if not text or text.casefold().startswith(MARKETING_SITE_SENTINELS):
        return None
    if not MARKETING_WRITE.match(text) or not MARKETING_CONTENT.search(text):
        return None
    configured = str(store_url or "").strip()
    named = _named_site(text, configured)
    if named:
        return named
    return configured if OWN_SITE.search(text) else None


def sentences(text, limit=3):
    """The first few whole sentences of a description, whitespace collapsed."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return []
    return [part for part in re.split(r"(?<=[.!?])\s+", clean) if part][:limit]


def hashtags(title, limit=6):
    tags, seen = ["#PromptCopyStudio"], {"#promptcopystudio"}
    for word in re.findall(r"[A-Za-z][A-Za-z0-9]{2,}", str(title)):
        tag = "#" + word
        if tag.casefold() not in seen and len(tags) < limit:
            seen.add(tag.casefold())
            tags.append(tag)
    return tags


def tracked_link(url, channel, product_id):
    """The checkout link with this channel's UTM tags; never stored back on the product."""
    url = str(url or "").strip()
    if not url:
        return ""
    source, medium = CHANNEL_TAGS.get(channel, ("website", "referral"))
    parts = urllib.parse.urlsplit(url)
    query = [(key, value) for key, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
             if key not in {"utm_source", "utm_medium", "utm_campaign"}]
    query += [("utm_source", source), ("utm_medium", medium),
              ("utm_campaign", re.sub(r"[^A-Za-z0-9_-]", "-", str(product_id))[:80] or "product")]
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    urllib.parse.urlencode(query), parts.fragment))


def numbers_in(text):
    """Every number a piece of copy states, normalised so 2,200 and 2200 compare equal."""
    found = set()
    for raw in NUMBER_RE.findall(str(text or "")):
        value = raw.replace(",", "").rstrip(".")
        found.add(value[:-2] if value.endswith(".0") else value)
    for match in PAGE_CLAIM.finditer(str(text or "")):
        count = match.group("count").casefold().replace(",", "")
        found.add(str(NUMBER_WORDS.get(count, count)))
    return found


def allowed_numbers(product, template):
    """Numbers the product record and the template already state, including number words."""
    source = " ".join(str(product.get(key) or "") for key in
                      ("id", "title", "description", "checkout_url", "expected_pages")) + " " + str(template or "")
    allowed = numbers_in(source)
    allowed |= {str(value) for word, value in NUMBER_WORDS.items()
                if re.search(rf"\b{word}\b", source, re.I)}
    return allowed


def claim_problems(text, product, template):
    """Numbers in generated copy that are in neither the product record nor the template."""
    return sorted(numbers_in(text) - allowed_numbers(product, template))


def _plain(text):
    """Strip fences, a leading label and stray blank lines from model or template text."""
    text = str(text or "").strip()
    text = re.sub(r"(?m)^```[A-Za-z0-9]*\s*$", "", text)
    text = re.sub(r"^(?:caption|description)\s*:\s*", "", text.strip(), flags=re.I)
    first, _, rest = text.partition("\n")
    if (rest.strip() and first.rstrip().endswith(":")
            and re.match(r"^(?:here(?:'s| is)|sure|certainly|absolutely|of course)\b", first, re.I)):
        text = rest.strip()
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _trim(text, limit):
    """Cut at a line, sentence or word boundary instead of mid-word."""
    if len(text) <= limit:
        return text.strip()
    cut = text[:limit]
    for boundary in ("\n\n", "\n", ". ", " "):
        index = cut.rfind(boundary)
        if index >= limit // 2:
            return cut[:index].rstrip(" ,;:-")
    return cut.rstrip()


def _fit(text, product, limit, channel):
    """Apply the hard length limit while keeping the tagged checkout link and the hashtags."""
    checkout = str(product.get("checkout_url") or "").strip()
    link = tracked_link(checkout, channel, product.get("id", ""))
    text = _plain(text)
    footer = ""
    if link and link not in text:
        if checkout and checkout in text:
            text = text.replace(checkout, link)
        else:
            footer += f"\n\nGet it here: {link}"
    if "#" not in text:
        limit_tags = INSTAGRAM_HASHTAG_GUIDANCE if channel == "instagram" else 6
        footer += "\n\n" + " ".join(hashtags(product["title"], limit_tags))
    body = _trim(text, max(0, limit - len(footer)))
    return (body + footer)[:limit].rstrip()


def caption(product, text=None):
    """A caption from the product record, or a fitted rewrite of one."""
    if text is not None:
        return _fit(text, product, CAPTION_LIMIT, "instagram")
    title = str(product["title"]).strip()
    body = sentences(product.get("description"))
    link = tracked_link(product.get("checkout_url"), "instagram", product["id"])
    while True:
        lines = [f"{title} is available now from {BRAND}."]
        if body:
            lines += ["", *body]
        lines += ["", f"Get it here: {link}" if link else "Link in bio.",
                  "", " ".join(hashtags(title, INSTAGRAM_HASHTAG_GUIDANCE))]
        text = "\n".join(lines)
        if len(text) <= CAPTION_LIMIT:
            return text
        if not body:
            return text[:CAPTION_LIMIT]
        body.pop()


def youtube_description(product, text=None):
    """The description from the product record, or a fitted rewrite of one."""
    title = str(product["title"]).strip()
    link = tracked_link(product.get("checkout_url"), "youtube", product["id"])
    if text is not None:
        text = _plain(text)
        if "Planned chapters" not in text:
            text += "\n\n" + CHAPTERS
        return _fit(text, product, YOUTUBE_DESCRIPTION_LIMIT, "youtube")
    body = sentences(product.get("description"), limit=4) or [
        "The product description is empty; add one before recording."]
    return "\n".join([f"{title} from {BRAND}.", "", *body,
                      *(["", f"Get it here: {link}"] if link else []),
                      "", CHAPTERS, "", " ".join(hashtags(title))])[:YOUTUBE_DESCRIPTION_LIMIT]


def card_png(width=1080, height=1344):
    """A text-free branded card so a draft has media; replace it with real artwork."""
    rows = []
    for y in range(height):
        shade = int(44 * y / (height - 1))
        pixel = bytes((22 + shade, 78 - shade // 2, 72 - shade // 2))
        rows.append(b"\x00" + pixel * width)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def image_size(data):
    """(width, height) read from PNG or JPEG header bytes, or None when it cannot be read."""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24 and data[12:16] == b"IHDR":
        return struct.unpack(">II", data[16:24])
    if not data.startswith(b"\xff\xd8"):
        return None
    index = 2
    while index + 4 <= len(data):
        if data[index] != 0xFF:
            return None
        marker = data[index + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            index += 2
            continue
        length = struct.unpack(">H", data[index + 2:index + 4])[0]
        if marker in JPEG_SOF_MARKERS and index + 9 <= len(data):
            height, width = struct.unpack(">HH", data[index + 5:index + 9])
            return width, height
        if length < 2:
            return None
        index += 2 + length
    return None


def _media_dimensions(path, size):
    with path.open("rb") as handle:
        found = image_size(handle.read(262144))
    return found if found or size > INSTAGRAM_IMAGE_BYTES else image_size(path.read_bytes())


def instagram_checks(folder, media, caption_text):
    """Check one post against Instagram's published feed limits before it is handed over.

    These are the limits Meta documents for feed images and captions, not a promise about
    Instagram's own processing: the account still has to accept the upload.
    """
    folder = Path(folder)
    names = [name for name in media if isinstance(name, str)]
    problems, notes, entries, ratios = [], [], [], []
    if not 1 <= len(names) <= INSTAGRAM_MEDIA_LIMIT:
        problems.append(f"media count {len(names)} is outside 1-{INSTAGRAM_MEDIA_LIMIT}")
    for name in names:
        path = folder / name
        entry = {"name": name, "type": path.suffix.casefold().lstrip("."),
                 "bytes": 0, "width": None, "height": None, "ratio": None}
        entries.append(entry)
        if not path.is_file():
            problems.append(f"{name} is missing")
            continue
        size = path.stat().st_size
        entry["bytes"] = size
        if path.suffix.casefold() not in INSTAGRAM_SUFFIXES:
            problems.append(f"{name} is not a JPEG or PNG image")
            continue
        if size > INSTAGRAM_IMAGE_BYTES:
            problems.append(f"{name} is {size:,} bytes; the limit is {INSTAGRAM_IMAGE_BYTES:,}")
        dims = _media_dimensions(path, size)
        if not dims or not dims[0] or not dims[1]:
            problems.append(f"{name} could not be read as an image, so its aspect ratio is unknown")
            continue
        width, height = dims
        ratio = round(width / height, 3)
        entry.update({"width": width, "height": height, "ratio": ratio})
        ratios.append(ratio)
        if not INSTAGRAM_RATIO_MIN - 0.001 <= ratio <= INSTAGRAM_RATIO_MAX + 0.001:
            problems.append(f"{name} is {width}x{height} ({ratio:.2f}:1); feed images must be between "
                            "4:5 (0.80:1) and 1.91:1")
        if not INSTAGRAM_WIDTH[0] <= width <= INSTAGRAM_WIDTH[1]:
            notes.append(f"{name} is {width}px wide; Instagram scales it to "
                         f"{INSTAGRAM_WIDTH[0]}-{INSTAGRAM_WIDTH[1]}px")
        if entry["type"] == "png" and not any("is a PNG" in note for note in notes):
            notes.append(f"{name} is a PNG, which the Instagram app accepts; the publishing API takes JPEG")
    if len(ratios) > 1 and max(ratios) - min(ratios) > 0.01:
        problems.append("carousel images have different aspect ratios "
                        f"({', '.join(f'{r:.2f}' for r in ratios)}); Instagram crops them to the first one")
    text = str(caption_text or "")
    tags = len(re.findall(r"(?<![A-Za-z0-9_&])#[A-Za-z0-9_]+", text))
    mentions = len(re.findall(r"(?<![A-Za-z0-9_])@[A-Za-z0-9_.]{1,30}", text))
    if not text.strip():
        problems.append("the caption is empty")
    elif len(text) > CAPTION_LIMIT:
        problems.append(f"the caption is {len(text):,} characters; the limit is {CAPTION_LIMIT:,}")
    if tags > INSTAGRAM_HASHTAG_LIMIT:
        problems.append(f"the caption has {tags} hashtags; the API limit is {INSTAGRAM_HASHTAG_LIMIT}")
    elif tags > INSTAGRAM_HASHTAG_GUIDANCE:
        notes.append(f"the caption has {tags} hashtags; Instagram's help centre says up to "
                     f"{INSTAGRAM_HASHTAG_GUIDANCE} per post")
    if mentions > INSTAGRAM_MENTION_LIMIT:
        problems.append(f"the caption has {mentions} @mentions; the limit is {INSTAGRAM_MENTION_LIMIT}")
    return {"ok": not problems, "problems": problems, "notes": notes, "media": entries,
            "caption": {"characters": len(text), "hashtags": tags, "mentions": mentions}}


@lru_cache(maxsize=1)
def placeholder_sha():
    """Identify our own gradient card, so it can be replaced but user art never is."""
    return hashlib.sha256(card_png()).hexdigest()


def art_prompt(product):
    detail = " ".join(sentences(product.get("description"), limit=2))[:300]
    return (f"Cover image for a digital product titled {str(product['title'])[:120]}. {detail} "
            "Soft studio light, warm neutral background, simple composition, photographic, "
            "high detail, no text.")


def image_art(config, product):
    """One image from the local image service for this product's card.

    Raises when the service is not configured or cannot answer, so the caller can keep the
    gradient card. The prompt asks for no text, and nothing is drawn onto the image here.
    """
    from .images import decode_png, request
    if not str(config.get("image_url") or "").strip():
        raise RuntimeError("No local image service is set in Settings.")
    data = request({**config, "model_timeout": min(int(config.get("model_timeout", 240)), ART_TIMEOUT)},
                   "/sdapi/v1/txt2img",
                   {"prompt": art_prompt(product), "negative_prompt": ART_NEGATIVE, "steps": 20,
                    "width": 640, "height": 800, "batch_size": 1, "n_iter": 1,
                    "send_images": True, "save_images": False})
    return decode_png(data)


def model_text(config, prompt, num_predict=800):
    """One local model call that returns plain text, or raises when no model can answer."""
    from .policy import CORE_POLICY
    from .provider import Ollama
    selected = str(config.get("text_model") or config.get("model") or "").strip()
    if not selected:
        raise RuntimeError("No local model is selected in Settings.")
    messages = [{"role": "system", "content": CORE_POLICY +
                 "\nWrite only the requested text. Use no tools and take no external action."},
                {"role": "user", "content": prompt}]
    answer = Ollama({**config, "model": selected,
                     "num_predict": min(int(config.get("num_predict", num_predict)), num_predict)}
                    ).chat(messages, [], lambda event: None)
    if answer.get("tool_calls"):
        raise RuntimeError("The model tried to call a tool instead of writing the text.")
    if answer.get("output_truncated"):
        raise RuntimeError("The model reached its output-token limit before finishing.")
    text = _plain(answer.get("content"))
    if not text:
        raise RuntimeError("The model returned no text.")
    return text


def wants_model(rewrite):
    value = str(rewrite or "").strip().casefold()
    if value in MODEL_CHOICES:
        return False
    if value in {"model", "local model"}:
        return True
    raise ValueError("Use 'model' to rewrite with the selected local model, or leave the field empty for the template.")


def load_manifest(root):
    path = Path(root) / "manifest.json"
    if not path.exists():
        return {"schema_version": 1, "account": ACCOUNT, "posts": []}
    raw = path.read_text(encoding="utf-8-sig")
    if len(raw) > 256000:
        raise ValueError("Content manifest exceeds its size limit.")
    manifest = json.loads(raw)
    if (not isinstance(manifest, dict) or manifest.get("schema_version") != 1
            or manifest.get("account") != ACCOUNT or not isinstance(manifest.get("posts"), list)):
        raise ValueError("Expected the Prompt Copy Studio content manifest (schema 1); it was not changed.")
    return manifest


def save_manifest(root, manifest):
    root = Path(root)
    temp = root / (".manifest-" + uuid.uuid4().hex[:12] + ".json")
    temp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, root / "manifest.json")


def youtube_pack(product, description=None):
    """Markdown plan and YouTube metadata for one product, checked against field limits."""
    title = str(product["title"]).strip()
    checkout = str(product.get("checkout_url") or "").strip()
    short = title[:60]
    titles = [text[:YOUTUBE_TITLE_LIMIT] for text in
              (f"{short} - what's inside", f"How I use {short}", f"A closer look at {short}")]
    description = youtube_description(product, description)
    tags, used = [], 0
    for word in [*re.findall(r"[A-Za-z][A-Za-z0-9]{2,}", title), BRAND.split()[-1]]:
        if word.casefold() in {t.casefold() for t in tags}:
            continue
        if used + len(word) + 1 > YOUTUBE_TAG_LIMIT:
            break
        tags.append(word)
        used += len(word) + 1
    thumbnails = [" ".join(title.split()[:4]), " ".join(title.split()[:3]) + " inside", BRAND]
    link = tracked_link(checkout, "youtube", product["id"]) or "the link in the description"
    pack = "\n".join([
        f"# YouTube pack: {title}", "",
        f"Product ID: `{product['id']}`  ",
        f"Generated: {utc()}", "",
        "Local draft only. Nothing was uploaded and no channel data was read.", "",
        "## Title options", *[f"- {text}" for text in titles], "",
        "## Description", "", "```text", description, "```", "",
        "## Tags", ", ".join(tags), "",
        "## Thumbnail text", *[f"- {text}" for text in thumbnails], "",
        "## Script beats", "",
        f"1. 0:00 Hook - say what {title} is and one concrete thing it does.",
        "2. 0:20 What is inside - show the files exactly as they are. Do not claim page counts or results you have not checked.",
        "3. 1:00 Live look - open the product and use it once on screen.",
        "4. 2:00 Who it is for - quote the product description; add nothing you cannot show.",
        f"5. 2:30 Close - say where to get it ({link}) and what happens after checkout.", "",
        "## Before publishing", "",
        "- Record, watch it once, then upload in YouTube Studio yourself.",
        "- Replace any chapter time that does not match the finished video.",
        "- This app never uploads, schedules or edits your channel.",
    ])
    metadata = {"title": titles[0], "alternative_titles": titles[1:], "description": description,
                "tags": tags, "thumbnail_text": thumbnails, "product_id": product["id"],
                "checkout_url": checkout, "generated_utc": utc(), "uploaded": False}
    return pack, metadata


class Content:
    def __init__(self, config):
        self.config = config
        self.state = State(config["data_dir"])

    def _products(self, product_id):
        if product_id:
            return [self.state.product(product_id)]
        rows = self.state.products()
        if not rows:
            raise ValueError("Save a product record on the Store page first.")
        return rows

    def _content_root(self):
        folder = str(self.config.get("instagram_folder") or "")
        if not folder:
            raise ValueError("Choose the existing Instagram content folder in Settings first; drafts are written there.")
        root = Path(folder)
        if not root.is_dir():
            raise ValueError("The Instagram content folder in Settings no longer exists.")
        return root.resolve()

    def _rewrite(self, prompt, product, template, kind):
        """Return (text, error, note). One retry when a number is not in the record.

        A model answer may not invent a price, page count or any other number: the first
        answer that does is sent back once, and a second one falls back to the template.
        """
        try:
            candidate = model_text(self.config, prompt)
        except Exception as exc:  # No model, no server or a bad answer: keep the template.
            return None, str(exc)[:300], ""
        invented = claim_problems(candidate, product, template)
        if not invented:
            return candidate, "", ""
        note = f"{kind} rewrite stated unverified numbers ({', '.join(invented[:4])}); it was sent back once."
        retry = (prompt + "\n\nYour previous answer stated these numbers, which are in neither the product "
                 "record nor the draft: " + ", ".join(invented[:8]) +
                 ". Rewrite it without them and keep every other fact and the link exactly.")
        try:
            candidate = model_text(self.config, retry)
        except Exception as exc:
            return None, str(exc)[:300], note
        invented = claim_problems(candidate, product, template)
        if not invented:
            return candidate, "", note + " The second answer passed."
        return (None, "The rewrite kept numbers the product record does not contain: " +
                ", ".join(invented[:4]) + ". The template was used.",
                note + " The second answer still failed, so the template was used.")

    def instagram_drafts(self, product_id="", rewrite=""):
        """Create one review-ready post per product; a rewrite is the only overwrite."""
        use_model = wants_model(rewrite)
        root = self._content_root()
        manifest = load_manifest(root)
        posts = manifest["posts"]
        made, fallbacks, image_fallbacks, claim_notes, platform_issues = [], [], [], [], []
        art_from_service = placeholder_art = art_kept = 0
        for product in self._products(product_id):
            post_id = "draft-" + product["id"]
            folder = (root / "posts" / post_id).resolve()
            if not folder.is_relative_to(root):
                raise PermissionError("Post folder resolves outside the content folder.")
            folder.mkdir(parents=True, exist_ok=True)
            caption_path = folder / "caption.txt"
            text = None
            if use_model:
                draft = caption(product)
                text, error, note = self._rewrite(
                    CAPTION_PROMPT.format(limit=CAPTION_LIMIT) + "\n\nProduct: " + str(product["title"]) +
                    "\n\nDraft caption:\n" + draft,
                    product=product, template=draft, kind="caption")
                if note:
                    claim_notes.append(f"{post_id}: {note}")
                if error:
                    fallbacks.append(f"{post_id}: {error}")
            entry_text = caption(product, text)
            created = []
            if not caption_path.exists() or text:
                if caption_path.exists() and caption_path.read_text(encoding="utf-8-sig").strip() != entry_text:
                    (folder / "caption.previous.txt").write_text(
                        caption_path.read_text(encoding="utf-8-sig"), encoding="utf-8")
                caption_path.write_text(entry_text + "\n", encoding="utf-8")
                created.append("caption.txt")
            card_path = folder / "card.png"
            existing = (card_path.read_bytes()
                        if card_path.exists() and card_path.stat().st_size <= 8_000_000 else b"")
            placeholder = bool(existing) and hashlib.sha256(existing).hexdigest() == placeholder_sha()
            art = None
            if not existing or placeholder:
                # One image per product per run; an existing user-supplied card is never replaced.
                try:
                    art = image_art(self.config, product)
                except Exception as exc:  # No service, no model or a bad answer: keep the gradient.
                    image_fallbacks.append(f"{post_id}: {str(exc)[:300]}")
            if art:
                card_path.write_bytes(art)
                created.append("card.png")
                art_source, art_from_service = "local image model", art_from_service + 1
            elif not existing:
                card_path.write_bytes(card_png())
                created.append("card.png")
                art_source, placeholder_art = "placeholder gradient", placeholder_art + 1
            elif placeholder:
                art_source, placeholder_art = "placeholder gradient", placeholder_art + 1
            else:
                art_source, art_kept = "existing card kept", art_kept + 1
            previous = next((p for p in posts if isinstance(p, dict) and p.get("id") == post_id), {})
            entry = {"id": post_id, "title": product["title"], "media": ["card.png"],
                     "cover": "card.png", "product_id": product["id"], "art": art_source}
            if previous.get("hold_reason"):
                entry["hold_reason"] = str(previous["hold_reason"])[:1000]
            if previous:
                posts[posts.index(previous)] = entry
            else:
                posts.append(entry)
            caption_now = (caption_path.read_text(encoding="utf-8-sig")
                           if caption_path.exists() else entry_text)
            check = instagram_checks(folder, ["card.png"], caption_now)
            platform_issues += [f"{post_id}: {problem}" for problem in check["problems"]]
            made.append({"post_id": post_id, "folder": str(folder), "created": created,
                         "caption_source": "local model" if text else "template", "art": art_source})
        save_manifest(root, manifest)
        source = "local model" if use_model and not fallbacks else "template" if not use_model else "template for some posts"
        art = (f" Card art from the local image model: {art_from_service}." if art_from_service else
               f" Placeholder cards kept: {placeholder_art}." if placeholder_art else
               " Existing card art kept.")
        limits = (" Every draft meets Instagram's media and caption limits." if not platform_issues else
                  f" {len(platform_issues)} Instagram limit issue(s) must be fixed before upload.")
        return {"ok": True, "summary": f"{len(made)} Instagram drafts in the content queue for review and manual upload ({source})." + art + limits,
                "platform_issues": platform_issues,
                "folder": str(root), "posts": made, "published": False,
                "caption_source": source, "model_fallbacks": fallbacks, "image_fallbacks": image_fallbacks,
                "claim_notes": claim_notes,
                "art": {"local_image_model": art_from_service, "placeholder": placeholder_art, "existing": art_kept},
                "verification": "local files only; no account request, upload or publish was made"}

    def youtube_pack(self, product_id, rewrite=""):
        product = self.state.product(product_id)
        workspace = Path(self.config["workspace"])
        if not workspace.is_dir():
            raise ValueError("Create or choose an existing workspace folder in Settings first.")
        workspace = workspace.resolve()
        target = workspace / "youtube_packs"
        target.mkdir(exist_ok=True)
        if not target.resolve().is_relative_to(workspace):
            raise PermissionError("YouTube pack folder resolves outside the workspace.")
        text, error, note = None, "", ""
        if wants_model(rewrite):
            draft = youtube_description(product)
            text, error, note = self._rewrite(
                YOUTUBE_PROMPT.format(limit=YOUTUBE_DESCRIPTION_LIMIT) + "\n\nProduct: " +
                str(product["title"]) + "\n\nDraft description:\n" + draft,
                product=product, template=draft, kind="description")
        folder = target / (product["id"] + "-" + uuid.uuid4().hex[:12])
        folder.mkdir()
        pack, metadata = youtube_pack(product, text)
        metadata["description_source"] = "local model" if text else "template"
        (folder / "pack.md").write_text(pack, encoding="utf-8")
        (folder / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        return {"ok": True, "summary": "Wrote a YouTube content pack for review; nothing was uploaded."
                                       f" Description source: {metadata['description_source']}.",
                "folder": str(folder), "files": [str(folder / "pack.md"), str(folder / "metadata.json")],
                "product_id": product["id"], "uploaded": False,
                "description_source": metadata["description_source"],
                "model_error": error, "claim_note": note,
                "verification": "local text only; no channel request, upload or schedule was made"}
