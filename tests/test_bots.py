import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from PyQt6.QtWidgets import QApplication
from pcs_agent.bots import clean_team, command_task, describe, listing, run_team
from pcs_agent.bots_ui import BotsPage
from pcs_agent.config import validate
from pcs_agent.policy import CORE_POLICY
from pcs_agent.storage import State


def sample_team(**overrides):
    team = {"id": "team-a", "name": "Launch team", "description": "Prepare a launch",
            "agents": [{"name": "Planner", "role": "lead", "instruction": "", "model": ""},
                       {"name": "Writer", "role": "engineer", "instruction": "Keep it short", "model": ""}]}
    team.update(overrides)
    return team


class TeamValidationTests(unittest.TestCase):
    def test_valid_team_is_normalized(self):
        result = clean_team({"id": " team-a ", "name": " Launch team ", "description": "",
                             "agents": [{"name": " Planner ", "role": "Lead",
                                         "instruction": " keep it short ", "model": " qwen3.5:2b "}]})
        self.assertEqual(result["id"], "team-a")
        self.assertEqual(result["agents"][0]["role"], "lead")
        self.assertEqual(result["agents"][0]["model"], "qwen3.5:2b")

    def test_rejects_bad_ids_names_and_roster_sizes(self):
        for team in ({"id": "../etc", "name": "x", "agents": [{"name": "A", "role": "lead"}]},
                     {"id": "a b", "name": "x", "agents": [{"name": "A", "role": "lead"}]},
                     {"id": "team", "name": "", "agents": [{"name": "A", "role": "lead"}]},
                     {"id": "team", "name": "x" * 81, "agents": [{"name": "A", "role": "lead"}]},
                     {"id": "team", "name": "x", "agents": []},
                     {"id": "team", "name": "x", "agents": [{"name": f"B{i}", "role": "lead"} for i in range(7)]}):
            with self.subTest(team=team), self.assertRaises(ValueError):
                clean_team(team)

    def test_rejects_unknown_role_duplicate_names_and_bad_model(self):
        for agents in ([{"name": "A", "role": "wizard"}],
                       [{"name": "A", "role": "team"}],
                       [{"name": "A", "role": "lead"}, {"name": "a", "role": "engineer"}],
                       [{"name": "A", "role": "lead", "instruction": "x" * 1001}],
                       [{"name": "A", "role": "lead", "model": "bad model/../x"}]):
            with self.subTest(agents=agents), self.assertRaises(ValueError):
                clean_team({"id": "team", "name": "x", "agents": agents})


class TeamStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = State(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip_orders_bots_and_replaces_roster(self):
        self.state.save_bot_team(clean_team(sample_team()))
        teams = self.state.bot_teams()
        self.assertEqual([t["id"] for t in teams], ["team-a"])
        self.assertEqual([a["name"] for a in teams[0]["agents"]], ["Planner", "Writer"])
        updated = sample_team(agents=[{"name": "Solo", "role": "auditor", "instruction": "", "model": "big:7b"}])
        self.state.save_bot_team(clean_team(updated))
        self.assertEqual([a["name"] for a in self.state.bot_team("team-a")["agents"]], ["Solo"])
        self.assertTrue(self.state.delete_bot_team("team-a"))
        self.assertEqual(self.state.bot_teams(), [])
        self.assertFalse(self.state.delete_bot_team("team-a"))

    def test_unknown_team_is_reported(self):
        with self.assertRaises(ValueError):
            self.state.bot_team("missing")


class TeamRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = validate({"workspace": self.tmp.name, "data_dir": self.tmp.name,
                                "model": "test:2b", "num_ctx": 8192, "num_predict": 512})
        self.client = Mock()
        self.client.inspect.return_value = {"models": [{"name": "test:2b"}, {"name": "big:7b"}]}
        self.client.json.return_value = {"thinking": {"values": [False]}}
        self.client.chat.side_effect = [{"content": "plan text"}, {"content": "final text"}]

    def tearDown(self):
        self.tmp.cleanup()

    def run_team(self, team, task="Draft a launch plan"):
        self.metrics = {"route": "agent team", "model_turns": 0, "tool_calls": 0, "reused_reads": 0}
        with patch("pcs_agent.bots.Ollama", return_value=self.client):
            return run_team(team, task, self.config, [], lambda event: None, self.metrics)

    def test_bots_run_in_order_with_policy_and_handoff(self):
        result = self.run_team(sample_team())
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["reply"], "final text")
        self.assertEqual(self.metrics["model_turns"], 2)
        self.assertEqual([item["stage"] for item in result["evidence"]], ["Planner", "Writer"])
        self.assertEqual({item["tool"] for item in result["evidence"]}, {"bot_stage"})
        first, second = self.client.chat.call_args_list
        self.assertIn(CORE_POLICY, first.args[0][0]["content"])
        self.assertEqual(first.args[1], [])
        handoff = str(second.args[0])
        self.assertIn("plan text", handoff)
        self.assertIn("Keep it short", str(first.args[0]) + str(second.args[0]))
        self.assertEqual(second.args[0][-1]["content"], "Draft a launch plan")

    def test_per_bot_model_is_used(self):
        team = sample_team(agents=[{"name": "Small", "role": "engineer", "instruction": "", "model": ""},
                                   {"name": "Big", "role": "auditor", "instruction": "", "model": "big:7b"}])
        with patch("pcs_agent.bots.Ollama", return_value=self.client) as client:
            result = run_team(team, "Review the draft", self.config, [], lambda event: None,
                              {"route": "agent team", "model_turns": 0})
        self.assertEqual(result["status"], "complete")
        used = [call.args[0]["model"] for call in client.call_args_list]
        self.assertIn("big:7b", used)
        self.assertEqual(result["evidence"][1]["model"], "big:7b")

    def test_missing_bot_model_is_refused_before_any_call(self):
        team = sample_team(agents=[{"name": "A", "role": "lead", "instruction": "", "model": "missing:1b"}])
        with patch("pcs_agent.bots.Ollama", return_value=self.client):
            with self.assertRaisesRegex(RuntimeError, "missing:1b"):
                run_team(team, "Draft", self.config, [], lambda event: None, {"route": "agent team", "model_turns": 0})
        self.client.chat.assert_not_called()

    def test_failure_preserves_prior_bot_text(self):
        self.client.chat.side_effect = [{"content": "completed plan"}, RuntimeError("offline")]
        result = self.run_team(sample_team())
        self.assertEqual(result["status"], "needs_attention")
        self.assertIn("completed plan", result["reply"])
        self.assertEqual(len(result["evidence"]), 1)
        self.assertEqual(self.client.chat.call_count, 2)

    def test_truncated_bot_stops_later_bots(self):
        self.client.chat.side_effect = [{"content": "partial plan", "output_truncated": True}]
        result = self.run_team(sample_team())
        self.assertEqual(result["status"], "needs_attention")
        self.assertEqual(self.client.chat.call_count, 1)
        self.assertEqual(len(result["evidence"]), 1)

    def test_clipped_handoff_is_reported(self):
        self.client.chat.side_effect = [{"content": "a" * 30000}, {"content": "final"}]
        self.assertEqual(self.run_team(sample_team())["status"], "needs_attention")

    def test_tool_call_never_executes(self):
        self.client.chat.side_effect = [{"content": "x", "tool_calls": [{"function": {"name": "open_app"}}]}]
        with self.assertRaisesRegex(RuntimeError, "tool call"):
            self.run_team(sample_team())

    def test_empty_task_and_missing_model_are_rejected(self):
        with self.assertRaises(ValueError):
            self.run_team(sample_team(), "   ")
        with self.assertRaises(ValueError):
            self.run_team(sample_team(), "a" * 12001)
        with self.assertRaises(RuntimeError):
            run_team(clean_team(sample_team()), "Draft", {**self.config, "model": ""},
                     [], lambda event: None, {"route": "agent team", "model_turns": 0})

    def test_oversized_context_is_reported_not_shortened(self):
        with self.assertRaisesRegex(ValueError, "context"):
            run_team(clean_team(sample_team()), "Draft", {**self.config, "num_ctx": 1024},
                     [], lambda event: None, {"route": "agent team", "model_turns": 0})


class TeamCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = validate({"workspace": self.tmp.name, "data_dir": self.tmp.name,
                                "model": "test:2b", "num_ctx": 8192, "num_predict": 512})
        self.state = State(self.tmp.name)
        self.events = []

    def tearDown(self):
        self.tmp.cleanup()

    def test_listing_and_roster_work_without_a_model(self):
        with patch("pcs_agent.bots.Ollama") as client:
            empty = command_task("/bots", self.config, [], self.events.append,
                                 {"route": "", "model_turns": 0})
            self.assertEqual(empty["status"], "complete")
            self.assertIn("No agent team is saved yet", empty["reply"])
            self.state.save_bot_team(clean_team(sample_team()))
            listed = command_task("/bots list", self.config, [], self.events.append,
                                  {"route": "", "model_turns": 0})
            shown = command_task("/bots team-a", self.config, [], self.events.append,
                                 {"route": "", "model_turns": 0})
            client.assert_not_called()
        self.assertIn("[team-a]", listed["reply"])
        self.assertIn("2. Writer", shown["reply"])

    def test_run_route_reaches_the_model(self):
        self.state.save_bot_team(clean_team(sample_team()))
        client = Mock()
        client.inspect.return_value = {"models": [{"name": "test:2b"}]}
        client.json.return_value = {"thinking": {"values": [False]}}
        client.chat.side_effect = [{"content": "plan"}, {"content": "final"}]
        metrics = {"route": "", "model_turns": 0}
        with patch("pcs_agent.bots.Ollama", return_value=client):
            result = command_task("/bots team-a :: Draft a launch plan", self.config, [],
                                  self.events.append, metrics)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(metrics["route"], "agent team")
        self.assertEqual(metrics["model_turns"], 2)

    def test_unknown_team_and_bad_syntax_are_rejected(self):
        with self.assertRaises(ValueError):
            command_task("/bots missing :: Draft", self.config, [], self.events.append,
                         {"route": "", "model_turns": 0})
        with self.assertRaises(ValueError):
            command_task("/bots gibberish", self.config, [], self.events.append,
                         {"route": "", "model_turns": 0})

    def test_members_cannot_run_a_saved_team(self):
        self.state.save_bot_team(clean_team(sample_team()))
        with patch("pcs_agent.bots.Ollama") as client:
            result = command_task("/bots team-a :: Draft", {**self.config, "_member_mode": True},
                                  [], self.events.append, {"route": "", "model_turns": 0})
            client.assert_not_called()
        self.assertEqual(result["status"], "needs_attention")
        self.assertIn("administrator-only", result["summary"])

    def test_describe_lists_bot_models(self):
        text = describe(clean_team(sample_team(agents=[{"name": "A", "role": "lead",
                                                        "instruction": "note", "model": "big:7b"}])))
        self.assertIn("model: big:7b", text)
        self.assertIn("instruction set", text)


class TeamRouteTests(unittest.TestCase):
    def test_runtime_routes_bots_without_loading_a_model(self):
        from pcs_agent.runtime import execute
        with tempfile.TemporaryDirectory() as folder:
            config = validate({"workspace": folder, "data_dir": folder, "model": "test:2b"})
            with patch("pcs_agent.bots.Ollama") as client:
                result = execute("/bots", config, "", [], lambda event: None)
                client.assert_not_called()
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["metrics"]["route"], "agent team list")


class BotsPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.submitted = []
        self.page = BotsPage(SimpleNamespace(config={"data_dir": self.tmp.name},
                                             submit=lambda text: self.submitted.append(text)))

    def tearDown(self):
        self.page.deleteLater()
        self.app.processEvents()
        self.tmp.cleanup()

    def test_saves_a_team_and_queues_the_run_command(self):
        self.page.refresh()
        self.page.new_team()
        team_id = self.page.team_id.text()
        self.page.name.setText("Content team")
        self.page.add_bot()
        self.page.save_team()
        saved = State(self.tmp.name).bot_team(team_id)
        self.assertEqual(saved["name"], "Content team")
        self.assertEqual(len(saved["agents"]), 2)
        self.page.task.setText("Draft a launch plan")
        self.page.run_team()
        self.assertEqual(self.submitted, ["/bots " + team_id + " :: Draft a launch plan"])

    def test_reordering_keeps_unsaved_agent_edits(self):
        self.page.refresh()
        self.page.new_team()
        self.page.add_bot()
        self.page.roster.setCurrentRow(0)
        self.page.agent_name.setText("Editor")
        self.page.agent_instruction.setPlainText("keep it short")
        self.page.move_bot(1)
        self.assertEqual([agent["name"] for agent in self.page.agents], ["Bot 2", "Editor"])
        self.assertEqual(self.page.agents[1]["instruction"], "keep it short")
        self.page.save_team()
        saved = State(self.tmp.name).bot_team(self.page.team_id.text())
        self.assertEqual([agent["name"] for agent in saved["agents"]], ["Bot 2", "Editor"])
        self.assertEqual(saved["agents"][1]["instruction"], "keep it short")

    def test_unsaved_team_cannot_run(self):
        self.page.refresh()
        self.page.new_team()
        self.page.task.setText("Draft")
        self.page.run_team()
        self.assertEqual(self.submitted, [])
        self.assertIn("Save the team", self.page.status.text())


if __name__ == "__main__":
    unittest.main()
