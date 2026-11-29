import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pcs_agent.config import validate
from pcs_agent.content import (CAPTION_LIMIT, Content, card_png, caption, image_art, image_size,
                               instagram_checks, tracked_link, youtube_description)
from pcs_agent.store import Store
from pcs_agent.tools import direct_command, schemas


class ContentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.content = self.root / "content"
        self.content.mkdir()
        self.config = validate({"data_dir": str(self.root / "state"), "workspace": str(self.root),
                                "instagram_folder": str(self.content)})
        self.store = Store(self.config)
        self.save_product("sample", "Launch Kit", "A short description. A second sentence. A third.")
        # No test starts or reaches a local image service unless it says so.
        self.art = patch("pcs_agent.content.image_art",
                         side_effect=RuntimeError("No local image service is set in Settings."))
        self.art.start()
        self.addCleanup(self.art.stop)

    def save_product(self, product_id, title, description):
        self.store.save_product({"id": product_id, "title": title, "description": description,
                                 "checkout_url": "https://example.com/checkout"})

    def test_instagram_draft_is_ready_for_manual_upload(self):
        result = Content(self.config).instagram_drafts("")
        self.assertTrue(result["ok"])
        self.assertFalse(result["published"])
        self.assertIn("no account request", result["verification"])
        post = self.content / "posts" / "draft-sample"
        self.assertTrue((post / "card.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))
        caption = (post / "caption.txt").read_text(encoding="utf-8")
        self.assertIn("Launch Kit", caption)
        self.assertIn("https://example.com/checkout", caption)
        self.assertIn("#PromptCopyStudio", caption)
        self.assertLessEqual(len(caption.rstrip("\n")), CAPTION_LIMIT)
        manifest = json.loads((self.content / "manifest.json").read_text())
        self.assertEqual(manifest["schema_version"], 1)
        self.assertEqual(manifest["account"], "prompt_copy_studio")
        self.assertEqual(manifest["posts"][0]["id"], "draft-sample")
        self.assertNotIn("hold_reason", manifest["posts"][0])
        self.assertEqual(self.store.instagram_queue()["posts"][0]["status"], "ready")
        prepared = self.store.instagram_prepare()
        self.assertEqual(prepared["post_id"], "draft-sample")
        self.assertEqual(prepared["caption"], caption.strip())
        self.assertFalse(prepared["published"])

    def test_rerun_keeps_edited_caption_and_hold(self):
        Content(self.config).instagram_drafts("sample")
        post = self.content / "posts" / "draft-sample"
        (post / "caption.txt").write_text("My edited caption", encoding="utf-8")
        manifest = json.loads((self.content / "manifest.json").read_text())
        manifest["posts"][0]["hold_reason"] = "Waiting for artwork"
        (self.content / "manifest.json").write_text(json.dumps(manifest))
        Content(self.config).instagram_drafts("sample")
        self.assertEqual((post / "caption.txt").read_text(encoding="utf-8"), "My edited caption")
        manifest = json.loads((self.content / "manifest.json").read_text())
        self.assertEqual(len(manifest["posts"]), 1)
        self.assertEqual(manifest["posts"][0]["hold_reason"], "Waiting for artwork")
        self.assertEqual(self.store.instagram_queue()["posts"][0]["status"], "hold")

    def test_long_description_is_trimmed_to_the_caption_limit(self):
        self.save_product("long", "Long product", " ".join(
            f"Sentence number {index} explains a feature in enough detail to take up space."
            for index in range(60)))
        Content(self.config).instagram_drafts("long")
        caption = (self.content / "posts" / "draft-long" / "caption.txt").read_text(encoding="utf-8")
        self.assertLessEqual(len(caption.rstrip("\n")), CAPTION_LIMIT)
        self.assertTrue(caption.rstrip("\n").endswith("#PromptCopyStudio #Long #product"))

    def test_youtube_pack_is_written_inside_the_workspace(self):
        result = Content(self.config).youtube_pack("sample")
        self.assertFalse(result["uploaded"])
        self.assertIn("no channel request", result["verification"])
        folder = Path(result["folder"]).resolve()
        self.assertTrue(folder.is_relative_to((self.root / "youtube_packs").resolve()))
        pack = (folder / "pack.md").read_text(encoding="utf-8")
        self.assertIn("# YouTube pack: Launch Kit", pack)
        self.assertIn("## Script beats", pack)
        metadata = json.loads((folder / "metadata.json").read_text())
        self.assertLessEqual(len(metadata["title"]), 100)
        self.assertLessEqual(len(metadata["description"]), 5000)
        self.assertLessEqual(len(", ".join(metadata["tags"])), 500)
        self.assertEqual(metadata["product_id"], "sample")
        self.assertFalse(metadata["uploaded"])

    def test_refuses_missing_folder_and_foreign_manifest(self):
        bare = validate({"data_dir": str(self.root / "state"), "workspace": str(self.root)})
        with self.assertRaises(ValueError):
            Content(bare).instagram_drafts("")
        foreign = {"schema_version": 2, "account": "someone_else", "posts": []}
        (self.content / "manifest.json").write_text(json.dumps(foreign))
        before = (self.content / "manifest.json").read_text()
        with self.assertRaises(ValueError):
            Content(self.config).instagram_drafts("sample")
        self.assertEqual((self.content / "manifest.json").read_text(), before)
        self.assertFalse((self.content / "posts").exists())

    def test_commands_and_schemas_expose_the_generators(self):
        self.assertEqual(direct_command("Generate instagram posts"),
                         ("instagram_drafts", {"product_id": "", "rewrite": ""}))
        self.assertEqual(direct_command("Create Instagram posts for sample"),
                         ("instagram_drafts", {"product_id": "sample", "rewrite": ""}))
        self.assertEqual(direct_command("Rewrite instagram posts"),
                         ("instagram_drafts", {"product_id": "", "rewrite": "model"}))
        self.assertEqual(direct_command("Rewrite Instagram posts for sample"),
                         ("instagram_drafts", {"product_id": "sample", "rewrite": "model"}))
        self.assertEqual(direct_command("Create YouTube pack for sample"),
                         ("youtube_pack", {"product_id": "sample", "rewrite": ""}))
        self.assertEqual(direct_command("Rewrite YouTube pack for sample"),
                         ("youtube_pack", {"product_id": "sample", "rewrite": "model"}))
        self.assertEqual([s["function"]["name"] for s in schemas(["instagram_drafts", "youtube_pack"])],
                         ["instagram_drafts", "youtube_pack"])
        self.assertEqual(set(schemas(["youtube_pack"])[0]["function"]["parameters"]["required"]),
                         {"product_id", "rewrite"})

    def test_model_rewrite_is_used_and_keeps_limits(self):
        with patch("pcs_agent.content.model_text", return_value="A real human caption line. " * 200):
            result = Content(self.config).instagram_drafts("sample", "model")
        self.assertEqual(result["caption_source"], "local model")
        self.assertEqual(result["model_fallbacks"], [])
        caption = (self.content / "posts" / "draft-sample" / "caption.txt").read_text(encoding="utf-8")
        self.assertLessEqual(len(caption.rstrip("\n")), CAPTION_LIMIT)
        self.assertIn("Get it here: https://example.com/checkout", caption)
        self.assertIn("#PromptCopyStudio", caption)

    def test_model_preamble_and_fences_are_stripped(self):
        answer = "Here is your caption:\n\n```\nA warmer, human caption line.\n```"
        with patch("pcs_agent.content.model_text", return_value=answer) as fake:
            fake.side_effect = None
            fake.return_value = answer
            Content(self.config).instagram_drafts("sample", "model")
        caption = (self.content / "posts" / "draft-sample" / "caption.txt").read_text(encoding="utf-8")
        self.assertTrue(caption.startswith("A warmer, human caption line."))
        self.assertNotIn("Here is your caption", caption)
        self.assertNotIn("```", caption)

    def test_model_failure_falls_back_to_the_template(self):
        with patch("pcs_agent.content.model_text", side_effect=RuntimeError("Ollama is not running")):
            result = Content(self.config).instagram_drafts("sample", "model")
        self.assertIn("template", result["caption_source"])
        self.assertIn("Ollama is not running", result["model_fallbacks"][0])
        caption = (self.content / "posts" / "draft-sample" / "caption.txt").read_text(encoding="utf-8")
        self.assertIn("A short description.", caption)

    def test_rewrite_replaces_the_caption_and_keeps_the_previous_text(self):
        Content(self.config).instagram_drafts("sample")
        post = self.content / "posts" / "draft-sample"
        with patch("pcs_agent.content.model_text", return_value="Rewritten in a human voice."):
            Content(self.config).instagram_drafts("sample", "model")
        self.assertIn("Rewritten in a human voice.", (post / "caption.txt").read_text(encoding="utf-8"))
        self.assertIn("A short description.", (post / "caption.previous.txt").read_text(encoding="utf-8"))

    def test_youtube_rewrite_keeps_chapters_link_and_limit(self):
        with patch("pcs_agent.content.model_text", return_value="Spoken description with no chapters."):
            result = Content(self.config).youtube_pack("sample", "model")
        self.assertEqual(result["description_source"], "local model")
        metadata = json.loads((Path(result["folder"]) / "metadata.json").read_text())
        self.assertIn("Planned chapters", metadata["description"])
        self.assertIn("https://example.com/checkout", metadata["description"])
        self.assertLessEqual(len(metadata["description"]), 5000)

    def test_unselected_model_uses_the_template_without_a_request(self):
        self.assertEqual(self.config["model"], "")
        result = Content(self.config).instagram_drafts("sample", "model")
        self.assertIn("template", result["caption_source"])
        self.assertIn("No local model is selected", result["model_fallbacks"][0])

    def test_generated_art_replaces_the_placeholder_card(self):
        Content(self.config).instagram_drafts("sample")
        post = self.content / "posts" / "draft-sample"
        self.assertEqual((post / "card.png").read_bytes(), card_png())
        art = card_png(width=16, height=20)
        with patch("pcs_agent.content.image_art", return_value=art):
            result = Content(self.config).instagram_drafts("sample")
        self.assertEqual((post / "card.png").read_bytes(), art)
        self.assertEqual(result["art"]["local_image_model"], 1)
        self.assertEqual(result["posts"][0]["art"], "local image model")
        self.assertIn("local image model", result["summary"])
        manifest = json.loads((self.content / "manifest.json").read_text())
        self.assertEqual(manifest["posts"][0]["art"], "local image model")
        self.assertEqual(self.store.instagram_prepare()["cover"], str(post / "card.png"))

    def test_unavailable_service_keeps_the_gradient_with_a_reason(self):
        result = Content(self.config).instagram_drafts("sample")
        self.assertEqual(result["posts"][0]["art"], "placeholder gradient")
        self.assertEqual(result["art"]["placeholder"], 1)
        self.assertIn("No local image service", result["image_fallbacks"][0])
        self.assertEqual((self.content / "posts" / "draft-sample" / "card.png").read_bytes(), card_png())

    def test_user_art_is_kept_and_the_service_is_not_called(self):
        Content(self.config).instagram_drafts("sample")
        post = self.content / "posts" / "draft-sample"
        (post / "card.png").write_bytes(b"\x89PNG\r\n\x1a\nuser artwork")
        with patch("pcs_agent.content.image_art") as fake:
            result = Content(self.config).instagram_drafts("sample")
        fake.assert_not_called()
        self.assertEqual((post / "card.png").read_bytes(), b"\x89PNG\r\n\x1a\nuser artwork")
        self.assertEqual(result["posts"][0]["art"], "existing card kept")

    def test_image_art_uses_the_local_service_without_baked_text(self):
        import base64
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        png = card_png(width=8, height=10)
        seen = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                seen["path"] = self.path
                seen["payload"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                data = json.dumps({"images": [base64.b64encode(png).decode()]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        config = self.config | {"image_url": f"http://127.0.0.1:{server.server_port}"}
        product = {"id": "sample", "title": "Launch Kit", "description": "A short description."}
        self.assertEqual(image_art(config, product), png)
        self.assertEqual(seen["path"], "/sdapi/v1/txt2img")
        self.assertEqual((seen["payload"]["width"], seen["payload"]["height"]), (640, 800))
        self.assertIn("no text", seen["payload"]["prompt"])
        self.assertIn("text", seen["payload"]["negative_prompt"])

    def test_invented_numbers_are_sent_back_once(self):
        with patch("pcs_agent.content.model_text",
                   side_effect=["Ten pages of magic for 50% off.",
                                "Launch Kit is available now from Prompt Copy Studio."]) as fake:
            result = Content(self.config).instagram_drafts("sample", "model")
        self.assertEqual(fake.call_count, 2)
        self.assertEqual(result["caption_source"], "local model")
        self.assertIn("sent back once", result["claim_notes"][0])
        self.assertIn("The second answer passed", result["claim_notes"][0])
        caption = (self.content / "posts" / "draft-sample" / "caption.txt").read_text(encoding="utf-8")
        self.assertIn("Launch Kit is available now", caption)
        self.assertNotIn("50", caption)

    def test_second_violation_falls_back_to_the_template(self):
        with patch("pcs_agent.content.model_text",
                   side_effect=["Only 30 pages are included.", "Now only 45 pages."]):
            result = Content(self.config).instagram_drafts("sample", "model")
        self.assertIn("template", result["caption_source"])
        self.assertIn("45", result["model_fallbacks"][0])
        self.assertIn("30", result["claim_notes"][0])
        self.assertIn("still failed", result["claim_notes"][0])
        caption = (self.content / "posts" / "draft-sample" / "caption.txt").read_text(encoding="utf-8")
        self.assertIn("A short description.", caption)

    def test_numbers_and_prices_from_the_record_are_allowed(self):
        self.save_product("priced", "Priced Kit", "Only $19.99 and ten printable pages.")
        with patch("pcs_agent.content.model_text",
                   return_value="Priced Kit is $19.99 for ten pages, ready to print."):
            result = Content(self.config).instagram_drafts("priced", "model")
        self.assertEqual(result["caption_source"], "local model")
        self.assertEqual(result["claim_notes"], [])
        self.assertTrue((self.content / "posts" / "draft-priced" / "caption.txt").read_text().startswith("Priced Kit is $19.99"))

    def test_page_count_in_words_is_checked(self):
        with patch("pcs_agent.content.model_text",
                   side_effect=["Thirty pages of ideas.", "A short description. A second sentence."]):
            result = Content(self.config).instagram_drafts("sample", "model")
        self.assertIn("30", result["claim_notes"][0])

    def test_youtube_invented_number_falls_back_with_reason(self):
        with patch("pcs_agent.content.model_text", side_effect=["Ten pages, 2 hours.", "Ten pages, 2 hours."]):
            result = Content(self.config).youtube_pack("sample", "model")
        self.assertEqual(result["description_source"], "template")
        self.assertIn("10", result["claim_note"])
        self.assertIn("template was used", result["claim_note"])
        metadata = json.loads((Path(result["folder"]) / "metadata.json").read_text())
        self.assertIn("A short description.", metadata["description"])

    def test_each_channel_gets_its_own_tracked_link(self):
        product = {"id": "sample", "title": "Launch Kit", "description": "A short description.",
                   "checkout_url": "https://example.com/checkout?ref=mail&utm_source=old#buy"}
        instagram = tracked_link(product["checkout_url"], "instagram", product["id"])
        self.assertIn("utm_source=instagram", instagram)
        self.assertIn("utm_medium=social", instagram)
        self.assertIn("utm_campaign=sample", instagram)
        self.assertIn("ref=mail", instagram)
        self.assertNotIn("utm_source=old", instagram)
        self.assertEqual(instagram.count("utm_source"), 1)
        self.assertTrue(instagram.endswith("#buy"))
        self.assertIn("utm_source=youtube", youtube_description(product))
        self.assertIn("utm_source=instagram", caption(product))
        self.assertEqual(product["checkout_url"],
                         "https://example.com/checkout?ref=mail&utm_source=old#buy")

    def test_draft_and_prepare_hand_over_the_instagram_link(self):
        Content(self.config).instagram_drafts("sample")
        text = (self.content / "posts" / "draft-sample" / "caption.txt").read_text(encoding="utf-8")
        self.assertIn("utm_source=instagram&utm_medium=social&utm_campaign=sample", text)
        prepared = self.store.instagram_prepare()
        self.assertIn("utm_source=instagram", prepared["caption"])
        self.assertEqual(self.store.state.product("sample")["checkout_url"], "https://example.com/checkout")

    def test_model_rewrite_keeps_exactly_one_tracked_link(self):
        tagged = tracked_link("https://example.com/checkout", "instagram", "sample")
        with patch("pcs_agent.content.model_text", return_value=f"A warm caption that ends with {tagged}"):
            Content(self.config).instagram_drafts("sample", "model")
        text = (self.content / "posts" / "draft-sample" / "caption.txt").read_text(encoding="utf-8")
        self.assertEqual(text.count("utm_source"), 1)
        self.assertEqual(text.count("https://example.com/checkout"), 1)

    def test_plain_link_in_a_rewrite_is_upgraded_not_duplicated(self):
        with patch("pcs_agent.content.model_text", return_value="Buy it at https://example.com/checkout today."):
            Content(self.config).instagram_drafts("sample", "model")
        text = (self.content / "posts" / "draft-sample" / "caption.txt").read_text(encoding="utf-8")
        self.assertEqual(text.count("https://example.com/checkout"), 1)
        self.assertIn("utm_source=instagram", text)

    def test_youtube_pack_description_carries_youtube_tags(self):
        result = Content(self.config).youtube_pack("sample")
        metadata = json.loads((Path(result["folder"]) / "metadata.json").read_text())
        self.assertIn("utm_source=youtube&utm_medium=social&utm_campaign=sample", metadata["description"])
        self.assertEqual(metadata["checkout_url"], "https://example.com/checkout")

    def test_unknown_rewrite_value_is_rejected(self):
        with self.assertRaises(ValueError):
            Content(self.config).instagram_drafts("sample", "yes")

    def test_instagram_checks_pass_a_real_card_and_count_its_caption(self):
        folder = self.root / "post"
        folder.mkdir()
        (folder / "card.png").write_bytes(card_png(1080, 1344))
        check = instagram_checks(folder, ["card.png"], "Caption\n\n#One #Two")
        self.assertTrue(check["ok"], check["problems"])
        self.assertEqual(check["media"][0]["ratio"], 0.804)
        self.assertEqual(check["caption"], {"characters": 18, "hashtags": 2, "mentions": 0})
        self.assertIn("PNG", " ".join(check["notes"]))

    def test_instagram_checks_refuse_ratio_type_size_and_caption_limits(self):
        folder = self.root / "post"
        folder.mkdir()
        (folder / "wide.png").write_bytes(card_png(1200, 300))
        check = instagram_checks(folder, ["wide.png"], "Caption")
        self.assertFalse(check["ok"])
        self.assertIn("between 4:5 (0.80:1) and 1.91:1", " ".join(check["problems"]))
        (folder / "card.gif").write_bytes(card_png(1080, 1344))
        self.assertIn("not a JPEG or PNG", " ".join(instagram_checks(folder, ["card.gif"], "Caption")["problems"]))
        art = card_png(1080, 1344)
        (folder / "big.png").write_bytes(art + b"\0" * (8_000_000 - len(art) + 1))
        self.assertIn("the limit is 8,000,000", " ".join(instagram_checks(folder, ["big.png"], "Caption")["problems"]))
        (folder / "junk.png").write_bytes(b"not an image")
        self.assertIn("aspect ratio is unknown", " ".join(instagram_checks(folder, ["junk.png"], "Caption")["problems"]))
        long_caption = "x" * (CAPTION_LIMIT + 1)
        self.assertIn("2,200", " ".join(instagram_checks(folder, ["card.gif"], long_caption)["problems"]))
        tags = " ".join(f"#tag{i}" for i in range(31))
        self.assertIn("31 hashtags", " ".join(instagram_checks(folder, ["card.gif"], tags)["problems"]))
        (folder / "ok.png").write_bytes(card_png(1080, 1344))
        six = instagram_checks(folder, ["ok.png"], " ".join(f"#tag{i}" for i in range(6)))
        self.assertTrue(six["ok"], six["problems"])
        self.assertIn("up to 5 per post", " ".join(six["notes"]))
        self.assertIn("media count 0", " ".join(instagram_checks(folder, [], "Caption")["problems"]))

    def test_instagram_checks_flag_a_carousel_that_would_be_cropped(self):
        folder = self.root / "post"
        folder.mkdir()
        (folder / "portrait.png").write_bytes(card_png(1080, 1344))
        (folder / "square.png").write_bytes(card_png(1080, 1080))
        check = instagram_checks(folder, ["portrait.png", "square.png"], "Caption")
        self.assertFalse(check["ok"])
        self.assertIn("crops them to the first one", " ".join(check["problems"]))

    def test_image_size_reads_jpeg_and_png_headers(self):
        self.assertEqual(image_size(card_png(640, 800)), (640, 800))
        sof = (b"\xff\xd8\xff\xc0" + (17).to_bytes(2, "big") + b"\x08"
               + (1350).to_bytes(2, "big") + (1080).to_bytes(2, "big") + b"\x03"
               + b"\x01\x11\x00" * 3 + b"\xff\xd9")
        self.assertEqual(image_size(sof), (1080, 1350))
        self.assertIsNone(image_size(b"not an image"))

    def test_generated_drafts_report_the_instagram_checks(self):
        result = Content(self.config).instagram_drafts("")
        self.assertEqual(result["platform_issues"], [])
        self.assertTrue(result["posts"][0]["platform"]["ok"])
        self.assertEqual(result["posts"][0]["platform"]["caption"]["hashtags"], 3)
        self.assertIn("meets Instagram's media and caption limits", result["summary"])

    def test_card_is_a_valid_png(self):
        data = card_png(width=64, height=48)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertIn(b"IHDR", data[:32])
        self.assertTrue(data.endswith(b"IEND\xae\x42\x60\x82"))


if __name__ == "__main__":
    unittest.main()
