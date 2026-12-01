import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from pcs_agent.config import load, save, validate
from pcs_agent.tools import ToolRunner, direct_command, PageText
from pcs_agent.runtime import execute
from inspect_directory import inventory, report


class ConfigTests(unittest.TestCase):
    def test_windows_utf8_bom_settings_load_without_rewriting(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'config.json'
            path.write_text(json.dumps({'model': 'exact:2b'}), encoding='utf-8-sig')
            original = path.read_bytes()
            self.assertEqual(load(path)['model'], 'exact:2b')
            self.assertEqual(path.read_bytes(), original)

    def test_roundtrip_single_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            data = validate({"model": "installed:2b", "request_timeout": 5, "num_ctx": 8192})
            save(data, path)
            self.assertEqual(load(path), data)

    def test_preserves_exact_model_and_timeout(self):
        data = validate({"model": "qwen:4b", "request_timeout": 5})
        self.assertEqual(data["model"], "qwen:4b")
        self.assertEqual(data["request_timeout"], 5)

    def test_local_provider_only(self):
        for address in ("https://example.com", "http://example.com", "http://user:pw@localhost:11434", "http://localhost:11434/v1"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                validate({"ollama_url": address})

    def test_invalid_thread_limit(self):
        with self.assertRaises(ValueError):
            validate({"num_thread": 0})

    def test_rejects_scripts_as_app(self):
        with self.assertRaises(ValueError):
            validate({"apps": {"script": str(Path.cwd() / "run.cmd")}})


class RoutingTests(unittest.TestCase):
    def test_app_phrasings(self):
        for text in ("Open Notepad", "Run Notepad", "Launch Notepad", "Start Notepad",
                     "Please open Notepad", "Could you please open Notepad?", "Open Notepad, please"):
            self.assertEqual(direct_command(text), ("open_app", {"app": "Notepad"}))

    def test_web_capability_command(self):
        self.assertEqual(direct_command("Can you access the web?"), ("check_web", {}))
        self.assertEqual(direct_command("Can you check my internet connection please?"), ("check_web", {}))

    def test_multi_task_not_truncated(self):
        self.assertIsNone(direct_command("Open Notepad and search the web"))
        self.assertIsNone(direct_command("Please open Notepad and search the web"))

    def test_open_url(self):
        self.assertEqual(direct_command("Open https://example.com"), ("open_url", {"url": "https://example.com"}))

    def test_bare_domain_open_and_read(self):
        for verb in ("open", "launch", "run", "start"):
            self.assertEqual(direct_command(verb+" promptcopystudio.42web.io"),
                             ("open_url", {"url": "https://promptcopystudio.42web.io"}))
        self.assertEqual(direct_command("read promptcopystudio.42web.io"),
                         ("read_web", {"url": "https://promptcopystudio.42web.io"}))
        self.assertEqual(direct_command("open example.com:8443/path?q=test#section"),
                         ("open_url", {"url": "https://example.com:8443/path?q=test#section"}))
        self.assertEqual(direct_command("Could you please open promptcopystudio.42web.io?"),
                         ("open_url", {"url": "https://promptcopystudio.42web.io"}))

    def test_named_sites_open_their_real_url(self):
        for text, url in (("open netflix", "https://www.netflix.com"),
                          ("Open YouTube", "https://www.youtube.com"),
                          ("launch gmail", "https://mail.google.com"),
                          ("Could you please open NetFlix?", "https://www.netflix.com")):
            self.assertEqual(direct_command(text), ("open_url", {"url": url}))

    def test_unknown_names_still_need_registration(self):
        self.assertEqual(direct_command("open spotify premium"), ("open_app", {"app": "spotify premium"}))
        self.assertEqual(direct_command("open sales report"), ("open_app", {"app": "sales report"}))
        self.assertIsNone(direct_command("open netflix and search the web"))

    def test_domain_routing_preserves_executables_and_multiple_tasks(self):
        self.assertEqual(direct_command("open notepad.exe"), ("open_app", {"app": "notepad.exe"}))
        self.assertIsNone(direct_command("open example.com and open Notepad"))
        self.assertIsNone(direct_command("read example.com and summarize its products"))
        self.assertEqual(direct_command("open sales report"), ("open_app", {"app": "sales report"}))

    def test_search_query(self):
        self.assertEqual(direct_command("Search the web for weather Chicago"), ("search_web", {"query": "weather Chicago"}))

    def test_live_data_questions_use_the_web_search_instead_of_the_model(self):
        for text, query in (
                ("What's the price of the new iPhone?", "price of the new iPhone"),
                ("Who won the Chiefs game last night?", "Who won the Chiefs game last night"),
                ("Any news?", "Any news")):
            with self.subTest(text=text):
                self.assertEqual(direct_command(text), ("search_web", {"query": query}))

    def test_weather_questions_name_the_place_they_ask_about(self):
        for text, place in (
                ("What is the weather today in Columbia, Missouri?", "Columbia, Missouri"),
                ("Strident what is the temp in columbia, missouri?", "columbia, missouri"),
                ("Will it rain today in Columbia?", "Columbia"),
                ("What's the forecast for Paris this week?", "Paris"),
                ("Weather in New York, NY at the moment", "New York, NY"),
                ("Weather for Columbia, Missouri", "Columbia, Missouri"),
                ("What's the weather?", ""),
                ("Is it humid outside?", "")):
            with self.subTest(text=text):
                self.assertEqual(direct_command(text), ("weather", {"place": place}))

    def test_live_data_question_reads_a_stated_page(self):
        self.assertEqual(direct_command("What is the weather on https://wttr.in/Columbia,MO?"),
                         ("read_web", {"url": "https://wttr.in/Columbia,MO"}))

    def test_writing_conversation_and_app_names_stay_text_only(self):
        for text in ("Write a weather report for my product", "Draft a news release for my store",
                     "Explain how temperature affects glue", "Describe the weather in a caption",
                     "Write a blog post about today's prices", "What does the weather mean for my sales",
                     "Hello Strident", "How are you?", "What is 2+2?"):
            with self.subTest(text=text):
                self.assertIsNone(direct_command(text))
        self.assertEqual(direct_command("open weather"), ("open_app", {"app": "weather"}))


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.runner = ToolRunner(validate({"workspace": str(self.workspace)}))

    def tearDown(self):
        self.temp.cleanup()

    def test_workspace_text_read(self):
        (self.workspace / "note.txt").write_text("Hello", encoding="utf-8")
        self.assertEqual(self.runner.read_file("note.txt")["text"], "Hello")

    def test_outside_workspace_denied(self):
        with self.assertRaises(PermissionError):
            self.runner.read_file(str(self.root / "private.txt"))

    def test_attachment_access(self):
        path = self.root / "attached.txt"
        path.write_text("Chosen by user", encoding="utf-8")
        runner = ToolRunner(self.runner.config, str(path))
        self.assertEqual(runner.read_file(str(path))["text"], "Chosen by user")

    def test_binary_rejected(self):
        (self.workspace / "binary.txt").write_bytes(b"hi\0there")
        with self.assertRaises(ValueError):
            self.runner.read_file("binary.txt")

    def test_read_size_is_bounded(self):
        (self.workspace / "large.txt").write_text("a" * 70000)
        result = self.runner.read_file("large.txt")
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["text"]), 64000)

    def test_unknown_tool_denied(self):
        with self.assertRaises(ValueError):
            self.runner.run("shell", {"command": "anything"})

    def test_extra_arguments_denied(self):
        with self.assertRaises(ValueError):
            self.runner.run("open_app", {"app": "Notepad", "shell": True})

    def test_unknown_app_does_not_claim_success(self):
        with patch("pcs_agent.tools.platform.system", return_value="Windows"):
            with self.assertRaises(FileNotFoundError):
                self.runner.open_app("Unknown app")

    def test_app_launch_no_shell_and_evidence(self):
        exe = self.root / "app.exe"
        exe.write_bytes(b"placeholder")
        self.runner.config["apps"] = {"sample": str(exe)}
        fake = Mock(pid=123)
        fake.poll.return_value = None
        with patch("pcs_agent.tools.subprocess.Popen", return_value=fake) as launch, patch("pcs_agent.tools.time.sleep"):
            result = self.runner.open_app("sample")
        self.assertFalse(launch.call_args.kwargs["shell"])
        self.assertEqual(result["pid"], 123)
        self.assertIn("not independently verified", result["verification"])

    WEATHER = json.dumps({
        "nearest_area": [{"areaName": [{"value": "Columbia"}], "region": [{"value": "Missouri"}],
                          "country": [{"value": "United States of America"}]}],
        "current_condition": [{"temp_C": "8", "temp_F": "46", "humidity": "60",
                               "weatherDesc": [{"value": "Cloudy"}], "observation_time": "10:13 PM"}],
        "weather": [{"maxtempC": "9", "mintempC": "-1", "maxtempF": "48", "mintempF": "30"}]})

    def test_weather_tool_echoes_the_resolved_place_and_the_forecast(self):
        with patch("pcs_agent.tools.fetch",
                   return_value=(self.WEATHER, "https://wttr.in/Columbia%2C%20Missouri?format=j1",
                                 "text/plain", False)) as fetch:
            result = self.runner.run("weather", {"place": "Columbia, Missouri"})
        self.assertTrue(result["ok"])
        self.assertIn("Columbia, Missouri, United States of America", result["summary"])
        self.assertIn("Cloudy, 8°C (46°F)", result["summary"])
        self.assertIn("high 9°C (48°F), low -1°C (30°F)", result["text"])
        self.assertIn("Columbia%2C%20Missouri", fetch.call_args.args[0])

    def test_weather_tool_says_when_the_service_answered_for_another_place(self):
        other = self.WEATHER.replace("Columbia", "Portland").replace("Missouri", "Oregon")
        with patch("pcs_agent.tools.fetch", return_value=(other, "https://wttr.in/Columbia?format=j1",
                                                         "text/plain", False)):
            result = self.runner.weather("Columbia, Missouri")
        self.assertIn("Portland, Oregon, United States of America", result["summary"])
        self.assertIn("not 'Columbia, Missouri'", result["summary"])
        self.assertIn("does not match the name you gave", result["text"])

    def test_weather_tool_refuses_an_unresolved_place(self):
        with patch("pcs_agent.tools.fetch", return_value=(json.dumps({"nearest_area": [], "current_condition": []}),
                                                         "https://wttr.in/Nowhere?format=j1", "text/plain", False)):
            with self.assertRaisesRegex(RuntimeError, "did not recognise"):
                self.runner.weather("Nowhere At All")

    def test_app_launcher_failure(self):
        exe = self.root / "app.exe"
        exe.write_bytes(b"placeholder")
        self.runner.config["apps"] = {"sample": str(exe)}
        fake = Mock(pid=123)
        fake.poll.return_value = 1
        with patch("pcs_agent.tools.subprocess.Popen", return_value=fake), patch("pcs_agent.tools.time.sleep"), self.assertRaises(RuntimeError):
            self.runner.open_app("sample")

    def test_open_app_named_site_uses_default_browser(self):
        with patch("pcs_agent.tools.webbrowser.open", return_value=True) as browser:
            result = self.runner.open_app("Netflix")
        browser.assert_called_once_with("https://www.netflix.com", new=2)
        self.assertEqual(result["url"], "https://www.netflix.com")

    def test_registered_app_wins_over_site_name(self):
        exe = self.root / "netflix.exe"
        exe.write_bytes(b"placeholder")
        self.runner.config["apps"] = {"netflix": str(exe)}
        fake = Mock(pid=9)
        fake.poll.return_value = None
        with patch("pcs_agent.tools.subprocess.Popen", return_value=fake) as launch, \
                patch("pcs_agent.tools.time.sleep"), patch("pcs_agent.tools.webbrowser.open") as browser:
            result = self.runner.open_app("netflix")
        launch.assert_called_once()
        browser.assert_not_called()
        self.assertEqual(result["pid"], 9)

    def test_browser_failure(self):
        with patch("pcs_agent.tools.webbrowser.open", return_value=False), self.assertRaises(RuntimeError):
            self.runner.open_url("https://example.com")

    def test_search_results_have_sources(self):
        body = "<rss><channel><item><title>Example</title><link>https://example.com</link><description>Text</description></item></channel></rss>"
        with patch("pcs_agent.tools.fetch", return_value=(body, "https://www.bing.com", "xml", False)):
            result = self.runner.search_web("example")
        self.assertEqual(result["results"][0]["url"], "https://example.com")

    def test_html_ignores_scripts(self):
        parser = PageText()
        parser.feed("<h1>Hello</h1><script>secret()</script><p>World</p>")
        self.assertNotIn("secret", "".join(parser.parts))


class RuntimeTests(unittest.TestCase):
    def test_open_bare_domain_handoff_without_model_or_app_lookup(self):
        with patch("pcs_agent.runtime.Ollama") as model, patch("pcs_agent.tools.webbrowser.open", return_value=True) as browser, patch("pcs_agent.tools.ToolRunner.open_app") as app:
            result = execute("open promptcopystudio.42web.io", validate({}), "", [], lambda x: None)
        model.assert_not_called()
        app.assert_not_called()
        browser.assert_called_once_with("https://promptcopystudio.42web.io", new=2)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["evidence"][0]["url"], "https://promptcopystudio.42web.io")

    def test_bare_domain_browser_failure_is_visible_without_model(self):
        with patch("pcs_agent.runtime.Ollama") as model, patch("pcs_agent.tools.webbrowser.open", return_value=False):
            result = execute("open promptcopystudio.42web.io", validate({}), "", [], lambda x: None)
        model.assert_not_called()
        self.assertEqual(result["status"], "needs_attention")

    def test_direct_command_does_not_contact_model(self):
        with patch("pcs_agent.runtime.Ollama") as client:
            result = execute("Help", validate({}), "", [], lambda x: None)
        client.assert_not_called()
        self.assertEqual(result["status"], "complete")

    def test_reply_built_from_evidence_is_marked_so_the_console_does_not_repeat_it(self):
        with patch("pcs_agent.runtime.Ollama") as model, \
                patch("pcs_agent.tools.ToolRunner.run", return_value={"ok": True, "summary": "Launcher accepted"}):
            result = execute("open notepad and open calculator", validate({}), "", [], lambda x: None)
        model.assert_not_called()
        self.assertEqual([entry["tool"] for entry in result["evidence"]], ["open_app", "open_app"])
        self.assertEqual(result["reply"], "Launcher accepted\n\nLauncher accepted")
        self.assertTrue(result["reply_from_evidence"])

    def test_missing_model_explains_configuration(self):
        with self.assertRaisesRegex(RuntimeError, "Choose an installed"):
            execute("Hello", validate({}), "", [], lambda x: None)

    def test_missing_tag_not_silently_remapped(self):
        fake = Mock()
        fake.inspect.return_value = {"models": [{"name": "other:2b"}]}
        with patch("pcs_agent.runtime.Ollama", return_value=fake), self.assertRaisesRegex(RuntimeError, "not installed"):
            execute("Hello", validate({"model": "requested:4b"}), "", [], lambda x: None)

    def test_tool_error_is_visible(self):
        fake = Mock()
        fake.inspect.return_value = {"models": [{"name": "test:1b"}]}
        fake.json.return_value = {"capabilities": ["tools"]}
        fake.chat.side_effect = [
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "open_app", "arguments": {"app": "unknown"}}}]},
            {"role": "assistant", "content": "App not available."}]
        with patch("pcs_agent.runtime.Ollama", return_value=fake), patch("pcs_agent.tools.platform.system", return_value="Windows"):
            result = execute("Please open an unknown app", validate({"model": "test:1b"}), "", [], lambda x: None)
        self.assertEqual(result["status"], "needs_attention")
        self.assertFalse(result["evidence"][0]["ok"])


class InventoryTests(unittest.TestCase):
    def test_candidates_duplicates_and_secret_privacy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "main.py").write_text('import ui\nTOKEN="MY_SECRET_VALUE"\n', encoding="utf-8")
            (root / "main(3).py").write_bytes((root / "main.py").read_bytes())
            (root / "repair.zip").write_bytes(b"test")
            (root / "config.json").write_text('{"key":"MY_SECRET_VALUE"}')
            (root / "node_modules").mkdir()
            (root / "node_modules" / "ignored.js").write_text("ignored")
            before = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
            data = inventory(root)
            output = report(data) + json.dumps(data)
            self.assertNotIn("MY_SECRET_VALUE", output)
            self.assertTrue(data["exact_duplicate_groups"])
            self.assertEqual(len(data["files"]), 4)
            self.assertIn("Download or archive candidate", output)
            after = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
            self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
