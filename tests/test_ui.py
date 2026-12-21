import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from PyQt6.QtWidgets import QApplication, QPushButton, QScrollArea
from pcs_agent.config import validate
from pcs_agent.tools import direct_command
from pcs_agent.ui import ConsoleWindow, Settings
from pcs_agent.storage import State
from pypdf import PdfWriter


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = ConsoleWindow(validate({}), preview=True)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_native_console_renders(self):
        self.assertFalse(self.window.grab().isNull())
        self.assertEqual(self.window.tabs.count(), 3)

    def test_setup_banner_only_without_a_model(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = ConsoleWindow(validate({"data_dir": folder}), preview=False)
            try:
                self.assertIsNotNone(missing.setup_banner)
                self.assertFalse(missing.setup_banner.isHidden())
            finally:
                missing.close()
                self.app.processEvents()
            chosen = ConsoleWindow(validate({"data_dir": folder, "model": "qwen3.5:2b"}), preview=False)
            try:
                self.assertIsNone(chosen.setup_banner)
            finally:
                chosen.close()
                self.app.processEvents()

    def test_navigation_pages(self):
        for title, expected in (("Files", 1), ("Tools", 2), ("Console", 0)):
            self.window.navigate(title)
            self.assertEqual(self.window.pages.currentIndex(), expected)

    def test_navigation_pages_scroll_instead_of_clipping_controls(self):
        self.window.resize(1000, 680)
        self.app.processEvents()
        for title, index in (("Website", 6), ("Coding", 7), ("Agent teams", 8)):
            self.window.navigate(title)
            self.app.processEvents()
            self.assertEqual(self.window.pages.currentIndex(), index)
            scroll = self.window.pages.currentWidget()
            # Added directly to the stack, the page was shrunk into the window and its lower
            # controls were cut off with no way to reach them.
            self.assertIsInstance(scroll, QScrollArea, title)
            page = scroll.widget()
            hint = page.minimumSizeHint()
            self.assertGreaterEqual(page.width(), hint.width(), title)
            self.assertGreaterEqual(page.height(), hint.height(), title)

    def test_status_and_evidence_survive_cancel(self):
        w = self.window
        w.on_event({"id": "t1", "kind": "queued", "command": "Example"})
        w.on_event({"id": "t1", "kind": "started"})
        w.on_event({"id": "t1", "kind": "tool", "name": "open_app", "result": {"ok": True, "summary": "Launcher accepted", "pid": 123}})
        w.on_event({"id": "t1", "kind": "result", "status": "cancelled", "summary": "Stopped", "evidence": []})
        self.assertEqual(w.records["t1"]["evidence"][0]["pid"], 123)
        self.assertIn("cancelled", w.results.toPlainText())

    def test_clear_finished(self):
        w = self.window
        w.on_event({"id": "t1", "kind": "queued", "command": "Help"})
        w.on_event({"id": "t1", "kind": "result", "status": "complete", "summary": "Done", "evidence": []})
        w.clear_finished()
        self.assertEqual(w.queue_list.count(), 0)

    def test_search_links_visible_in_commands_and_results_on_timeout(self):
        w = self.window
        result = {"ok": True, "summary": "Found one result.", "results": [{"title": "Actual source title", "url": "https://example.com/news", "snippet": "Retrieved snippet"}]}
        w.on_event({"id": "t1", "kind": "queued", "command": "Search news"})
        w.on_event({"id": "t1", "kind": "tool", "name": "search_web", "result": result})
        w.on_event({"id": "t1", "kind": "result", "status": "failed", "summary": "Deadline", "evidence": []})
        for text in (w.console.toPlainText(), w.results.toPlainText()):
            self.assertIn("Actual source title", text)
            self.assertIn("https://example.com/news", text)

    def test_direct_search_reply_is_not_printed_twice(self):
        from pcs_agent.tools import format_search_results
        w = self.window
        result = {"ok": True, "summary": "Found one result.", "results": [{"title": "Unique source", "url": "https://example.com/unique", "snippet": "Snippet"}]}
        w.on_event({"id": "t1", "kind": "queued", "command": "Search news"})
        w.on_event({"id": "t1", "kind": "tool", "name": "search_web", "result": result})
        w.on_event({"id": "t1", "kind": "result", "status": "complete", "summary": result["summary"],
                    "reply": format_search_results(result), "reply_from_evidence": True, "evidence": []})
        self.assertEqual(w.console.toPlainText().count("https://example.com/unique"), 1)

    def test_multi_step_reply_is_not_printed_after_its_tool_lines(self):
        w = self.window
        step = {"ok": True, "summary": "Launcher accepted"}
        evidence = [{"tool": "open_app", **step}, {"tool": "open_app", **step}]
        w.on_event({"id": "t7", "kind": "queued", "command": "open notepad and open calculator"})
        for _ in range(2):
            w.on_event({"id": "t7", "kind": "tool", "name": "open_app", "result": step})
        w.on_event({"id": "t7", "kind": "result", "status": "complete", "summary": "Completed 2/2 direct steps.",
                    "reply": "Launcher accepted\n\nLauncher accepted", "reply_from_evidence": True, "evidence": evidence})
        console = w.console.toPlainText()
        self.assertEqual(console.count("Launcher accepted"), 2)
        self.assertIn("COMPLETE: Completed 2/2 direct steps.", console)
        self.assertEqual(w.records["t7"]["evidence"], evidence)

    def test_routed_failure_prints_one_log_line_and_the_final_status(self):
        w = self.window
        message = ("The default Docker engine must be running Linux containers. Start Docker Desktop "
                   "and check its engine/context. Generated code was not executed.")
        entry = {"ok": False, "summary": message}
        w.on_event({"id": "t9", "kind": "queued", "command": "sandbox status"})
        w.on_event({"id": "t9", "kind": "tool", "name": "coding_error", "result": entry})
        w.on_event({"id": "t9", "kind": "result", "status": "needs_attention", "summary": message,
                    "reply": "", "evidence": [{"tool": "coding_error", **entry}]})
        text = w.console.toPlainText()
        self.assertIn("coding_error: " + message, text)
        self.assertIn("NEEDS ATTENTION: " + message, text)
        self.assertEqual(text.count(message), 2)
        self.assertEqual(w.records["t9"]["evidence"], [{"tool": "coding_error", **entry}])

    def test_successful_coding_run_keeps_detail_in_the_evidence_pane(self):
        w = self.window
        status = {"ok": True, "summary": "Available", "image_id": "sha256:" + "a" * 64}
        written = {"ok": True, "summary": "Saved unchanged source revision for this test run.", "path": "C:/Coding/demo/revisions/1/source"}
        passed = {"ok": True, "summary": "Tests passed", "output": "Ran 1 test\nOK"}
        evidence = [{"tool": "sandbox_status", **status}, {"tool": "coding_write", **written}, {"tool": "sandbox_tests", **passed}]
        w.on_event({"id": "t8", "kind": "queued", "command": "/testcode demo"})
        for name, result in (("sandbox_status", status), ("coding_write", written), ("sandbox_tests", passed)):
            w.on_event({"id": "t8", "kind": "tool", "name": name, "result": result})
        w.on_event({"id": "t8", "kind": "result", "status": "complete", "summary": "Tests passed",
                    "reply": ("Saved unchanged source revision for this test run.\nC:/Coding/demo/revisions/1/source"
                              "\n\nTests passed\nRan 1 test\nOK"),
                    "reply_from_evidence": True, "evidence": evidence})
        console = w.console.toPlainText()
        self.assertIn("sandbox_tests: Tests passed", console)
        self.assertIn("COMPLETE: Tests passed", console)
        self.assertEqual(console.count("Tests passed"), 2)
        self.assertNotIn("Ran 1 test", console)
        self.assertNotIn("C:/Coding/demo/revisions/1/source", console)
        pane = w.results.toPlainText()
        self.assertIn("Ran 1 test", pane)
        self.assertIn("C:/Coding/demo/revisions/1/source", pane)
        self.assertEqual(w.records["t8"]["evidence"], evidence)

    def test_model_reply_is_still_printed(self):
        w = self.window
        w.on_event({"id": "t6", "kind": "queued", "command": "Hello"})
        w.on_event({"id": "t6", "kind": "result", "status": "complete", "summary": "Answered",
                    "reply": "Plain model answer.", "evidence": []})
        self.assertIn("Plain model answer.", w.console.toPlainText())

    def test_settings_constructs(self):
        config = validate({})
        dialog = Settings(config, self.window)
        # The default follows the machine's CPU count, capped at 8.
        self.assertEqual(dialog.values["num_thread"].value(), config["num_thread"])
        self.assertEqual(dialog.values["request_timeout"].value(), 15)
        self.assertFalse(dialog.offline.isChecked())
        dialog.close()

    def test_work_offline_setting_and_local_only_status(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"work_offline": True, "data_dir": folder})
            dialog = Settings(config, self.window)
            self.assertTrue(dialog.offline.isChecked())
            dialog.offline.setChecked(False)
            with patch("pcs_agent.ui.save") as save:
                dialog.commit()
            self.assertFalse(dialog.config["work_offline"])
            save.assert_called_once()
            offline = ConsoleWindow(config, preview=True)
            try:
                self.assertIn("LOCAL ONLY", offline.offline_label.text())
                self.assertIn("LOCAL ONLY", offline.side_offline.text())
                self.assertIn("Work offline is on", offline.console.toPlainText())
            finally:
                offline.close()
                self.app.processEvents()
            dialog = Settings(config, self.window)
            dialog.offline.setChecked(True)
            with patch("pcs_agent.ui.save"):
                dialog.commit()
            self.assertTrue(dialog.config["work_offline"])
            dialog.close()

    def test_voice_controls_and_speech_setting(self):
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"speak_replies": True, "data_dir": folder})
            dialog = Settings(config, self.window)
            self.assertTrue(dialog.speak.isChecked())
            dialog.speak.setChecked(False)
            with patch("pcs_agent.ui.save"):
                dialog.commit()
            self.assertFalse(dialog.config["speak_replies"])
            dialog.close()
            window = ConsoleWindow(config, preview=True)
            try:
                self.assertEqual(window.voice_button.text(), "Start voice input")
                self.assertIn("Voice input: off", window.side_voice.text())
                self.assertIn("Speech output: on (local)", window.side_voice.text())
                window.on_voice_event({"kind": "state", "listening": True})
                self.assertEqual(window.voice_button.text(), "Stop voice input")
                self.assertIn("listening (local)", window.health_voice.text())
                window.on_voice_event({"kind": "text", "text": "open notepad"})
                self.assertEqual(window.command.text(), "open notepad")
                window.on_voice_event({"kind": "state", "listening": False})
                self.assertEqual(window.voice_button.text(), "Start voice input")
                self.assertIn("Voice input: off", window.health_voice.text())
            finally:
                window.close()
                self.app.processEvents()

    def test_gui_to_worker_flow(self):
        self.window.close()
        self.window = ConsoleWindow(validate({}))
        self.window.submit("Help")
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            self.app.processEvents()
            if self.window.records and next(iter(self.window.records.values()))["status"] == "complete":
                break
            time.sleep(0.02)
        record = next(iter(self.window.records.values()))
        self.assertEqual(record["status"], "complete")
        self.assertIn("TOOL EVIDENCE", self.window.results.toPlainText())
        self.assertTrue(record["evidence"][0]["ok"])

    def test_store_page_draft_buttons_submit_routable_commands(self):
        self.window.navigate("Store")
        page = self.window.store_page
        labels = [button.text() for button in page.findChildren(QPushButton)]
        for label in ("Generate Instagram drafts", "Rewrite with my model", "YouTube pack",
                      "Prepare next post", "Record published post", "Release hold"):
            self.assertIn(label, labels)
        sent = []
        original = self.window.submit
        self.window.submit = sent.append
        try:
            page.current_id = "study-guide"
            page.instagram_drafts()
            page.instagram_rewrite()
            page.youtube_pack()
            page.prepare_next()
            page.current_id = ""
            page.instagram_drafts()
            page.instagram_rewrite()
        finally:
            self.window.submit = original
        self.assertEqual(sent, ["Generate Instagram posts for study-guide",
                                "Rewrite Instagram posts for study-guide",
                                "Create YouTube pack study-guide",
                                "Prepare next Instagram post",
                                "Generate Instagram posts", "Rewrite Instagram posts"])
        self.assertEqual(direct_command("Release instagram hold draft-study-guide"),
                         ("instagram_release", {"post_id": "draft-study-guide", "reason": ""}))
        for command in sent:
            self.assertIsNotNone(direct_command(command))

    def test_record_button_command_is_validated_before_submitting(self):
        self.window.navigate("Store")
        page = self.window.store_page
        self.assertEqual(page.record_command(" draft-study-guide ", " https://www.instagram.com/p/abc/ "),
                         "Record instagram post draft-study-guide https://www.instagram.com/p/abc/")
        routed = direct_command(page.record_command("draft-study-guide", "https://www.instagram.com/p/abc/"))
        self.assertEqual(routed, ("instagram_record", {"post_id": "draft-study-guide",
                                                        "url": "https://www.instagram.com/p/abc/"}))
        for post_id, url in (("", "https://www.instagram.com/p/abc/"), ("draft-x", "not-a-url"),
                             ("draft-x", "http://127.0.0.1/post")):
            with self.assertRaises(ValueError):
                page.record_command(post_id, url)

    def test_store_form_to_spawned_pdf_audit(self):
        self.window.close()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            writer = PdfWriter()
            writer.add_blank_page(width=200, height=200)
            writer.write(root / "product.pdf")
            config = validate({"data_dir": str(root / "data"), "workspace": str(root), "assistant_name": "My Agent"})
            self.window = ConsoleWindow(config)
            self.window.navigate("Store")
            store = self.window.store_page
            store.new_product()
            store.title.setText("GUI product")
            store.asset.setText(str(root / "product.pdf"))
            store.checkout.setText("https://example.com/buy")
            store.pages.setText("1")
            store.save_product()
            store.audit()
            # The audit probes the real checkout link, so the verdict follows that host; the flow and
            # the local file evidence must hold either way. A spawned worker imports Python on Windows.
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                self.app.processEvents()
                if self.window.records and next(iter(self.window.records.values()))["status"] in {
                        "complete", "needs_attention"}:
                    break
                time.sleep(0.02)
            record = next(iter(self.window.records.values()))
            self.assertIn(record["status"], {"complete", "needs_attention"})
            audit = record["evidence"][0]["audit"]
            self.assertEqual(audit["pages"], 1)
            self.assertTrue("status" in audit["checkout"] or audit["checkout"].get("error"))
            self.assertIn("My Agent", self.window.windowTitle())
            self.assertFalse(self.window.artwork.pixmap().isNull())
            self.window.close()

    def test_memory_page_review_changes_model_context(self):
        self.window.close()
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"data_dir": folder})
            State(folder).fact("store.name", "Prompt Copy Studio")
            self.window = ConsoleWindow(config, preview=True)
            self.window.navigate("Memory")
            page = self.window.memory_page
            page.facts.setCurrentRow(0)
            self.assertEqual(State(folder).context(), "")
            page.confirm()
            self.assertIn("Prompt Copy Studio", State(folder).context())
            self.window.close()


if __name__ == "__main__":
    unittest.main()
