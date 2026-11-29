import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pcs_agent.config import validate
from pcs_agent.content import CAPTION_LIMIT, Content, card_png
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

    def test_unknown_rewrite_value_is_rejected(self):
        with self.assertRaises(ValueError):
            Content(self.config).instagram_drafts("sample", "yes")

    def test_card_is_a_valid_png(self):
        data = card_png(width=64, height=48)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertIn(b"IHDR", data[:32])
        self.assertTrue(data.endswith(b"IEND\xae\x42\x60\x82"))


if __name__ == "__main__":
    unittest.main()
