import io
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
from unittest.mock import Mock, patch
from pcs_agent.compliance import request_url
from pcs_agent.config import load, save, validate
from pcs_agent.content import marketing_site_request
from pcs_agent.tools import ToolRunner, direct_command, live_data_request, PageText, OFFLINE_MESSAGE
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

    def test_work_offline_defaults_off_and_requires_boolean(self):
        self.assertFalse(validate({})["work_offline"])
        self.assertTrue(validate({"work_offline": True})["work_offline"])
        for value in ("true", 1, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate({"work_offline": value})

    def test_speak_replies_defaults_off_and_requires_boolean(self):
        self.assertFalse(validate({})["speak_replies"])
        self.assertTrue(validate({"speak_replies": True})["speak_replies"])
        for value in ("true", 1, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate({"speak_replies": value})


class RoutingTests(unittest.TestCase):
    def test_app_phrasings(self):
        for text in ("Open Notepad", "Run Notepad", "Launch Notepad", "Start Notepad",
                     "Please open Notepad", "Could you please open Notepad?", "Open Notepad, please"):
            self.assertEqual(direct_command(text), ("open_app", {"app": "Notepad"}))

    def test_wake_word_prefix_keeps_direct_commands_direct(self):
        for text in ("Strident open Notepad", "Strident, open Notepad", "Strident.AI open Notepad",
                     "Hey Strident open Notepad", "Strident: open Notepad", "strident help"):
            with self.subTest(text=text):
                expected = ("help", {}) if text.casefold().endswith("help") else ("open_app", {"app": "Notepad"})
                self.assertEqual(direct_command(text), expected)
        # A later mention, an app actually named Strident, and a second action are unchanged.
        self.assertEqual(direct_command("Open Strident"), ("open_app", {"app": "Strident"}))
        self.assertIsNone(direct_command("Strident open Notepad and search the web"))

    def test_a_typed_tool_name_routes_directly(self):
        self.assertEqual(direct_command("system_health"), ("system_health", {}))
        self.assertEqual(direct_command("System health"), ("system_health", {}))

    def test_web_capability_command(self):
        self.assertEqual(direct_command("Can you access the web?"), ("check_web", {}))
        self.assertEqual(direct_command("Can you check my internet connection please?"), ("check_web", {}))

    def test_device_optimization_requests_take_the_measured_route(self):
        """A request to speed up the computer has no answer in the model: it cannot see the hardware."""
        for text in ("help optimize this device so you are able to function better.",
                     "Strident help optimize this device so you are able to function better.",
                     "Optimize this device", "Please optimize my PC.", "Speed up this machine",
                     "make this computer faster", "help this device run better",
                     "Make Strident run faster"):
            with self.subTest(text=text):
                self.assertEqual(direct_command(text), ("device_advice", {}))
        # The same words in a writing request keep the model route, and the device noun is required.
        for text in ("optimize my website copy", "Write a blog post about optimizing this computer",
                     "Improve this image caption", "Optimize my store listing", "optimize this"):
            with self.subTest(text=text):
                self.assertIsNone(direct_command(text))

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

    def test_local_facts_are_answered_locally_never_by_a_search(self):
        for text, expected in (
                ("What time is it?", ("local_time", {})),
                ("What's the time now?", ("local_time", {})),
                ("What's today's date?", ("local_date", {})),
                ("What day is it?", ("local_date", {})),
                ("What is 2+2?", ("calculate", {"expression": "2+2"})),
                ("Calculate 17 times 23", ("calculate", {"expression": "17 * 23"})),
                ("What is 15% of 80?", ("calculate", {"expression": "(15/100)*80"})),
                ("Convert 10 km to miles", ("convert_units", {"value": "10", "from_unit": "km",
                                                              "to_unit": "miles"})),
                ("How many miles is 10 km?", ("convert_units", {"value": "10", "from_unit": "km",
                                                                "to_unit": "miles"})),
                ("100 c in f", ("convert_units", {"value": "100", "from_unit": "c", "to_unit": "f"}))):
            with self.subTest(text=text):
                routed = direct_command(text)
                self.assertEqual(routed, expected)
                self.assertNotEqual(routed[0], "search_web")
                self.assertIsNone(live_data_request(text))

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

    def test_weather_place_drops_a_trailing_wake_word(self):
        for text, place in (
                ("What is the current temp in columbia, missouri strident?",
                 "columbia, missouri"),
                ("Strident what is the temp in columbia, missouri strident?",
                 "columbia, missouri"),
                ("What's the weather in Paris strident.ai?", "Paris"),
                ("Weather for Columbia, Missouri, Strident.AI", "Columbia, Missouri"),
                ("What is the temperature in Strident?", "")):
            with self.subTest(text=text):
                self.assertEqual(direct_command(text), ("weather", {"place": place}))

    def test_marketing_content_request_naming_my_website_collects_site_facts(self):
        site = "https://promptcopystudio.42web.io"
        for text, url in (
                ("Write marketing content for my website", site),
                ("Create a launch post for my site", site),
                ("Write sales copy for https://example.com/shop", "https://example.com/shop"),
                ("Write marketing copy for promptcopystudio.42web.io", site)):
            with self.subTest(text=text):
                self.assertEqual(marketing_site_request(text, site), url)
        for text in ("Write website copy for the homepage",
                     "Write a product description for my PDF guide",
                     "Tell me a story about my website",
                     "Write the marketing content the user asked for, using only these facts"):
            with self.subTest(text=text):
                self.assertIsNone(marketing_site_request(text, site))
        # Names the owner's site but no website URL is configured: reported, not written from memory.
        self.assertEqual(marketing_site_request("Write marketing content for my website", ""), "")

    def test_live_data_question_reads_a_stated_page(self):
        self.assertEqual(direct_command("What is the weather on https://wttr.in/Columbia,MO?"),
                         ("read_web", {"url": "https://wttr.in/Columbia,MO"}))

    def test_writing_conversation_and_app_names_stay_text_only(self):
        for text in ("Write a weather report for my product", "Draft a news release for my store",
                     "Explain how temperature affects glue", "Describe the weather in a caption",
                     "Write a blog post about today's prices", "What does the weather mean for my sales",
                     "Hello Strident", "How are you?", "What time is it in Tokyo?"):
            with self.subTest(text=text):
                self.assertIsNone(direct_command(text))
        self.assertEqual(direct_command("open weather"), ("open_app", {"app": "weather"}))

    def route(self, sentence, site):
        """The route runtime._execute picks before any model call, as a tool or route name."""
        if request_url(sentence, site):
            return "compliance"
        direct = direct_command(sentence)
        if direct:
            return direct[0]
        if marketing_site_request(sentence, site) is not None:
            return "marketing"
        return "text"

    def test_every_3_3_14_to_3_3_32_sentence_keeps_its_route(self):
        """Every sentence those release notes route still takes that route.

        A row fails by its own sentence, so a new prompt that would sit in a live Ollama
        timeout is caught here instead. 3.3.15-3.3.18, 3.3.20, 3.3.22-3.3.25 and 3.3.31
        changed console output, updates, release signing or installer checks and add no
        sentence of their own. 3.3.30 repeats the 3.3.27 marketing sentence: it is answered
        as writing whatever the fetched page contains, which
        tests.test_repair.ModelRoutingTests keeps text-only.
        """
        site = "https://promptcopystudio.42web.io"
        table = (
            # 3.3.14: live facts search or read; writing, teaching and conversation stay text.
            ("3.3.14", "What is the weather today in Columbia, Missouri?", "weather"),
            ("3.3.14", "What's the price of the new iPhone?", "search_web"),
            ("3.3.14", "Who won the Chiefs game last night?", "search_web"),
            ("3.3.14", "Any news?", "search_web"),
            ("3.3.14", "What is the weather on https://wttr.in/Columbia,MO?", "read_web"),
            ("3.3.14", "Write a weather report for my product", "text"),
            ("3.3.14", "Draft a news release for my store", "text"),
            ("3.3.14", "Explain how temperature affects glue", "text"),
            ("3.3.14", "Describe the weather in a caption", "text"),
            ("3.3.14", "What does the weather mean for my sales", "text"),
            ("3.3.14", "How are you?", "text"),
            ("3.3.14", "open weather", "open_app"),
            # 3.3.19: the same weather question goes to the weather endpoint, not a search.
            ("3.3.19", "What is the weather today in Columbia, Missouri?", "weather"),
            ("3.3.19", "Write a weather report for my product", "text"),
            ("3.3.19", "Explain how temperature affects glue", "text"),
            # 3.3.21: clock, calculator and converter answer locally; another city does not.
            ("3.3.21", "What time is it?", "local_time"),
            ("3.3.21", "What's today's date?", "local_date"),
            ("3.3.21", "What day is it?", "local_date"),
            ("3.3.21", "What is 12 plus 8?", "calculate"),
            ("3.3.21", "Calculate 9 minus 4", "calculate"),
            ("3.3.21", "What is 17 times 23?", "calculate"),
            ("3.3.21", "10 multiplied by 3", "calculate"),
            ("3.3.21", "20 divided by 4", "calculate"),
            ("3.3.21", "6 x 7", "calculate"),
            ("3.3.21", "2 ^ 10", "calculate"),
            ("3.3.21", "5 squared", "calculate"),
            ("3.3.21", "3 cubed", "calculate"),
            ("3.3.21", "What is 15% of 80?", "calculate"),
            ("3.3.21", "Convert 10 km to miles", "convert_units"),
            ("3.3.21", "How many miles is 10 km?", "convert_units"),
            ("3.3.21", "100 c in f", "convert_units"),
            ("3.3.21", "What time is it in Tokyo?", "text"),
            # 3.3.26: a trailing wake word is not part of the place.
            ("3.3.26", "What is the current temp in columbia, missouri strident?", "weather"),
            # 3.3.27/3.3.30: a marketing write that names the site is grounded, not guessed.
            ("3.3.27", "Write marketing content for my website", "marketing"),
            ("3.3.27", "Create a launch post for my site", "marketing"),
            ("3.3.27", "Write sales copy for https://example.com/shop", "marketing"),
            ("3.3.27", "Write website copy for the homepage", "text"),
            # 3.3.28: a compliance request keeps its own evidence route.
            ("3.3.28", "Check my website for compliance", "compliance"),
            # 3.3.29: a leading wake word and an app named Strident; a second action is model.
            ("3.3.29", "Strident open Notepad", "open_app"),
            ("3.3.29", "Open Strident", "open_app"),
            ("3.3.29", "Strident open Notepad and search the web", "text"),
            # 3.3.32: a typed tool name and a trailing wake word after an app name.
            ("3.3.32", "system_health", "system_health"),
            ("3.3.32", "/system_health", "system_health"),
            ("3.3.32", "open notepad strident", "open_app"),
        )
        for release, sentence, expected in table:
            with self.subTest(release=release, sentence=sentence):
                self.assertEqual(self.route(sentence, site), expected,
                                 f"{release}: {sentence!r} must take the {expected} route")


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.runner = ToolRunner(validate({"workspace": str(self.workspace)}))

    def tearDown(self):
        self.temp.cleanup()

    def test_work_offline_blocks_web_tools_before_any_network_request(self):
        runner = ToolRunner(validate({"work_offline": True, "workspace": str(self.workspace),
                                      "store_url": "https://example.com"}))
        calls = (("search_web", {"query": "example"}), ("read_web", {"url": "https://example.com"}),
                 ("check_web", {}), ("weather", {"place": "Columbia"}),
                 ("open_url", {"url": "https://example.com"}), ("open_store", {}),
                 ("store_website", {}), ("website_audit", {"url": ""}),
                 ("website_links", {"url": ""}), ("store_audit", {"product_id": "sample"}),
                 ("store_export_listing", {"product_id": "sample"}), ("gumroad_products", {}),
                 ("open_app", {"app": "Netflix"}))
        with patch("pcs_agent.tools.fetch", side_effect=AssertionError("network must not run")), \
                patch("pcs_agent.tools.webbrowser.open", side_effect=AssertionError("browser must not open")):
            for name, arguments in calls:
                with self.subTest(tool=name), self.assertRaises(RuntimeError) as caught:
                    runner.run(name, arguments)
                self.assertEqual(str(caught.exception), OFFLINE_MESSAGE)

    def test_work_offline_keeps_local_tools_working(self):
        runner = ToolRunner(validate({"work_offline": True, "workspace": str(self.workspace)}))
        (self.workspace / "note.txt").write_text("offline", encoding="utf-8")
        self.assertEqual(runner.run("read_file", {"path": "note.txt"})["text"], "offline")
        self.assertTrue(runner.run("local_time", {})["ok"])
        self.assertEqual(runner.run("calculate", {"expression": "2+2"})["summary"], "2+2 = 4")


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

    def test_wake_word_after_the_app_name_is_not_part_of_the_app(self):
        exe = self.root / "notepad.exe"
        exe.write_bytes(b"placeholder")
        self.runner.config["apps"] = {"notepad": str(exe)}
        fake = Mock(pid=124)
        fake.poll.return_value = None
        with patch("pcs_agent.tools.subprocess.Popen", return_value=fake) as launch, \
                patch("pcs_agent.tools.time.sleep"):
            self.runner.open_app("Notepad Strident")
        self.assertEqual(launch.call_args.args[0], [str(exe)])
        # An app actually named Strident is still looked up by that name.
        with patch("pcs_agent.tools.platform.system", return_value="Windows"), \
                self.assertRaisesRegex(FileNotFoundError, "Strident"):
            self.runner.open_app("Strident")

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

    def test_calculate_refuses_names_calls_and_huge_powers(self):
        self.assertEqual(self.runner.calculate("2+2")["summary"], "2+2 = 4")
        self.assertEqual(self.runner.calculate("17 * 23")["summary"], "17 * 23 = 391")
        self.assertEqual(self.runner.calculate("(15/100)*80")["summary"], "(15/100)*80 = 12")
        for bad in ("__import__('os')", "2 ** 999", "1/0", "abs(-1)", "a + 1", "9**9**9"):
            with self.subTest(expression=bad), self.assertRaises(ValueError):
                self.runner.calculate(bad)

    def test_convert_units_covers_length_mass_and_temperature(self):
        self.assertEqual(self.runner.convert_units("10", "km", "miles")["summary"], "10 km = 6.213712 miles")
        self.assertEqual(self.runner.convert_units("2", "kg", "pounds")["summary"], "2 kg = 4.409245 pounds")
        self.assertEqual(self.runner.convert_units("100", "c", "f")["summary"], "100 c = 212 f")
        with self.assertRaisesRegex(ValueError, 'same kind'):
            self.runner.convert_units("1", "kg", "km")
        with self.assertRaisesRegex(ValueError, 'Unknown unit'):
            self.runner.convert_units("1", "parsec", "km")
        with self.assertRaisesRegex(ValueError, 'absolute zero'):
            self.runner.convert_units("-500", "c", "f")

    def test_local_clock_answers_from_the_system_clock(self):
        moment = self.runner.local_time()
        day = self.runner.local_date()
        self.assertRegex(moment["summary"], r"^It is \d{2}:\d{2} on \w+day, \d{2} \w+ \d{4} "
                                           r"\(.*UTC[+-]\d{2}:\d{2}\), from this computer's clock\.$")
        self.assertRegex(day["summary"], r"^Today is \w+day, \d{2} \w+ \d{4} \(\d{4}-\d{2}-\d{2}\), "
                                         r"from this computer's clock\.$")

    def test_weather_tool_refuses_an_unresolved_place(self):
        with patch("pcs_agent.tools.fetch", return_value=(json.dumps({"nearest_area": [], "current_condition": []}),
                                                         "https://wttr.in/Nowhere?format=j1", "text/plain", False)):
            with self.assertRaisesRegex(RuntimeError, "did not recognise"):
                self.runner.weather("Nowhere At All")

    def test_weather_tool_names_a_place_the_endpoint_cannot_resolve(self):
        error = urllib.error.HTTPError(
            "https://wttr.in/columbia%2C%20missouri%20stirdent?format=j1", 500,
            "Internal Server Error", {}, io.BytesIO(b"location not found"))
        with patch("pcs_agent.tools.fetch", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "does not recognise 'columbia, missouri stirdent'"):
                self.runner.weather("columbia, missouri stirdent")

    def test_weather_tool_reports_a_service_error_with_its_status(self):
        error = urllib.error.HTTPError("https://wttr.in/Columbia?format=j1", 503,
                                       "Service Unavailable", {}, io.BytesIO(b""))
        with patch("pcs_agent.tools.fetch", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "returned HTTP 503 for 'Columbia'"):
                self.runner.weather("Columbia")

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


    def test_website_audit_solves_the_host_cookie_only_for_the_configured_site(self):
        with patch("pcs_agent.website.audit", return_value={"ok": True}) as audit:
            self.runner.website_audit("https://promptcopystudio.42web.io/shop")
            self.runner.website_audit("https://other.example.com")
        self.assertTrue(audit.call_args_list[0].kwargs["browser_cookie"])
        self.assertFalse(audit.call_args_list[1].kwargs["browser_cookie"])


class RuntimeTests(unittest.TestCase):
    def test_open_bare_domain_handoff_without_model_or_app_lookup(self):
        with patch("pcs_agent.runtime.Ollama") as model, patch("pcs_agent.tools.webbrowser.open", return_value=True) as browser, patch("pcs_agent.tools.ToolRunner.open_app") as app:
            result = execute("open promptcopystudio.42web.io", validate({}), "", [], lambda x: None)
        model.assert_not_called()
        app.assert_not_called()
        browser.assert_called_once_with("https://promptcopystudio.42web.io", new=2)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["evidence"][0]["url"], "https://promptcopystudio.42web.io")

    def test_local_facts_never_reach_a_search_or_the_model(self):
        for command, tool in (("What time is it?", "local_time"),
                              ("What's today's date?", "local_date"),
                              ("What is 2+2?", "calculate"),
                              ("Convert 10 km to miles", "convert_units")):
            with self.subTest(command=command), \
                    patch("pcs_agent.tools.fetch", side_effect=AssertionError("network must not run")), \
                    patch("pcs_agent.tools.ToolRunner.search_web", side_effect=AssertionError("search must not run")), \
                    patch("pcs_agent.runtime.Ollama", side_effect=AssertionError("model must not run")):
                result = execute(command, validate({"model": "unavailable:4b"}), "", [], lambda event: None)
            self.assertEqual(result["status"], "complete")
            self.assertEqual(result["metrics"]["route"], "direct")
            self.assertEqual(result["evidence"][0]["tool"], tool)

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

    def test_device_advice_never_calls_ollama(self):
        """The measured route answers from this computer even when no model exists."""
        with patch("pcs_agent.runtime.Ollama", side_effect=AssertionError("model must not run")):
            result = execute("help optimize this device so you are able to function better.",
                             validate({"model": "qwen3:0.6b"}), "", [], lambda event: None)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["metrics"]["route"], "direct")
        self.assertEqual(result["evidence"][0]["tool"], "device_advice")
        self.assertIn("CPU:", result["reply"])
        self.assertIn("Memory:", result["reply"])
        self.assertIn("No model was called", result["reply"])

    def test_device_advice_names_settings_that_do_not_fit_this_computer(self):
        config = validate({"model": "qwen3:0.6b", "num_thread": 1, "keep_alive": "30s",
                           "num_predict": 4096, "max_task_seconds": 60, "model_timeout": 240})
        with patch("pcs_agent.runtime.Ollama", side_effect=AssertionError("model must not run")):
            result = execute("Optimize this device", config, "", [], lambda event: None)
        self.assertEqual(result["evidence"][0]["ok"], True)
        report = result["reply"]
        self.assertIn("Inference CPU threads is 1", report)
        self.assertIn("Model loaded after reply is 30s", report)
        self.assertIn("Maximum reply tokens is 4096", report)
        self.assertIn("task ceiling (60 s) is not longer", report)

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

    def test_work_offline_routes_return_clear_messages_and_no_network(self):
        for command, tool in (("Search the web for example", "search_web"),
                              ("Check my internet connection", "check_web"),
                              ("Open https://example.com", "open_url"),
                              ("Read https://example.com", "read_web"),
                              ("Weather in Columbia", "weather")):
            with self.subTest(command=command), \
                    patch("pcs_agent.tools.fetch", side_effect=AssertionError("network must not run")), \
                    patch("pcs_agent.tools.webbrowser.open", side_effect=AssertionError("browser must not open")), \
                    patch("pcs_agent.runtime.Ollama", side_effect=AssertionError("model must not run")):
                result = execute(command, validate({"work_offline": True, "store_url": "https://example.com"}),
                                 "", [], lambda event: None)
            self.assertEqual(result["status"], "needs_attention")
            self.assertEqual(result["evidence"][0]["tool"], tool)
            self.assertEqual(result["summary"], OFFLINE_MESSAGE)

    def test_work_offline_blocks_compliance_route_with_message(self):
        with patch("pcs_agent.tools.fetch", side_effect=AssertionError("network must not run")):
            result = execute("Check compliance", validate({"work_offline": True, "store_url": "https://example.com"}),
                             "", [], lambda event: None)
        self.assertEqual(result["status"], "needs_attention")
        self.assertEqual(result["summary"], OFFLINE_MESSAGE)
        self.assertEqual(result["reply"], OFFLINE_MESSAGE)

    def test_work_offline_keeps_direct_local_commands(self):
        result = execute("What time is it?", validate({"work_offline": True}), "", [], lambda event: None)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["evidence"][0]["tool"], "local_time")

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
