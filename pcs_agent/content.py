"""Local content drafts: Instagram queue posts and YouTube content packs.

Everything here is written to local folders from the saved product records. The templates
need no network, model call or account access, and an explicit rewrite can pass the text
through the local Ollama model; the template is used whenever that model cannot answer.
Nothing is uploaded or published.
"""
from __future__ import annotations

import json
import os
import re
import struct
import uuid
import zlib
from pathlib import Path

from .storage import State, utc

ACCOUNT = "prompt_copy_studio"
BRAND = "Prompt Copy Studio"
CAPTION_LIMIT = 2200
YOUTUBE_TITLE_LIMIT = 100
YOUTUBE_DESCRIPTION_LIMIT = 5000
YOUTUBE_TAG_LIMIT = 500
CHAPTERS = ("Planned chapters (edit to match the recording)\n"
            "0:00 Open\n0:20 What's inside\n1:00 Live look\n2:00 Wrap-up")
MODEL_CHOICES = {"", "template"}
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


def sentences(text, limit=3):
    """The first few whole sentences of a description, whitespace collapsed."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return []
    return [part for part in re.split(r"(?<=[.!?])\s+", clean) if part][:limit]


def hashtags(title):
    tags, seen = ["#PromptCopyStudio"], {"#promptcopystudio"}
    for word in re.findall(r"[A-Za-z][A-Za-z0-9]{2,}", str(title)):
        tag = "#" + word
        if tag.casefold() not in seen and len(tags) < 6:
            seen.add(tag.casefold())
            tags.append(tag)
    return tags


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


def _fit(text, product, limit):
    """Apply the hard length limit while keeping the checkout link and the hashtags."""
    checkout = str(product.get("checkout_url") or "").strip()
    footer = ""
    if checkout and checkout not in text:
        footer += f"\n\nGet it here: {checkout}"
    if "#" not in text:
        footer += "\n\n" + " ".join(hashtags(product["title"]))
    body = _trim(_plain(text), max(0, limit - len(footer)))
    return (body + footer)[:limit].rstrip()


def caption(product, text=None):
    """A caption from the product record, or a fitted rewrite of one."""
    if text is not None:
        return _fit(text, product, CAPTION_LIMIT)
    title = str(product["title"]).strip()
    body = sentences(product.get("description"))
    checkout = str(product.get("checkout_url") or "").strip()
    while True:
        lines = [f"{title} is available now from {BRAND}."]
        if body:
            lines += ["", *body]
        lines += ["", f"Get it here: {checkout}" if checkout else "Link in bio.",
                  "", " ".join(hashtags(title))]
        text = "\n".join(lines)
        if len(text) <= CAPTION_LIMIT:
            return text
        if not body:
            return text[:CAPTION_LIMIT]
        body.pop()


def youtube_description(product, text=None):
    """The description from the product record, or a fitted rewrite of one."""
    title = str(product["title"]).strip()
    checkout = str(product.get("checkout_url") or "").strip()
    if text is not None:
        text = _plain(text)
        if "Planned chapters" not in text:
            text += "\n\n" + CHAPTERS
        return _fit(text, product, YOUTUBE_DESCRIPTION_LIMIT)
    body = sentences(product.get("description"), limit=4) or [
        "The product description is empty; add one before recording."]
    return "\n".join([f"{title} from {BRAND}.", "", *body,
                      *(["", f"Get it here: {checkout}"] if checkout else []),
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
    link = checkout or "the link in the description"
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
        f"2. 0:20 What is inside - show the files exactly as they are. Do not claim page counts or results you have not checked.",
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

    def _rewrite(self, prompt):
        """Return (text, error). A missing or failing model never stops the draft."""
        try:
            return model_text(self.config, prompt), ""
        except Exception as exc:  # No model, no server or a bad answer: keep the template.
            return None, str(exc)[:300]

    def instagram_drafts(self, product_id="", rewrite=""):
        """Create one review-ready post per product; a rewrite is the only overwrite."""
        use_model = wants_model(rewrite)
        root = self._content_root()
        manifest = load_manifest(root)
        posts = manifest["posts"]
        made, fallbacks = [], []
        for product in self._products(product_id):
            post_id = "draft-" + product["id"]
            folder = (root / "posts" / post_id).resolve()
            if not folder.is_relative_to(root):
                raise PermissionError("Post folder resolves outside the content folder.")
            folder.mkdir(parents=True, exist_ok=True)
            caption_path = folder / "caption.txt"
            text = None
            if use_model:
                text, error = self._rewrite(CAPTION_PROMPT.format(limit=CAPTION_LIMIT) +
                                            "\n\nProduct: " + str(product["title"]) +
                                            "\n\nDraft caption:\n" + caption(product))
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
            if not card_path.exists():
                card_path.write_bytes(card_png())
                created.append("card.png")
            previous = next((p for p in posts if isinstance(p, dict) and p.get("id") == post_id), {})
            entry = {"id": post_id, "title": product["title"], "media": ["card.png"],
                     "cover": "card.png", "product_id": product["id"]}
            if previous.get("hold_reason"):
                entry["hold_reason"] = str(previous["hold_reason"])[:1000]
            if previous:
                posts[posts.index(previous)] = entry
            else:
                posts.append(entry)
            made.append({"post_id": post_id, "folder": str(folder), "created": created,
                         "caption_source": "local model" if text else "template"})
        save_manifest(root, manifest)
        source = "local model" if use_model and not fallbacks else "template" if not use_model else "template for some posts"
        return {"ok": True, "summary": f"{len(made)} Instagram drafts in the content queue for review and manual upload ({source}).",
                "folder": str(root), "posts": made, "published": False,
                "caption_source": source, "model_fallbacks": fallbacks,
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
        text, error = None, ""
        if wants_model(rewrite):
            draft = youtube_description(product)
            text, error = self._rewrite(YOUTUBE_PROMPT.format(limit=YOUTUBE_DESCRIPTION_LIMIT) +
                                        "\n\nProduct: " + str(product["title"]) +
                                        "\n\nDraft description:\n" + draft)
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
                "model_error": error,
                "verification": "local text only; no channel request, upload or schedule was made"}
