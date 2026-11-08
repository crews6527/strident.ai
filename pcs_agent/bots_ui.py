"""Agent teams page: build an ordered roster of bots and run it as one task."""
import uuid
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QLineEdit, QPlainTextEdit, QComboBox, QFormLayout, QMessageBox,
    QListWidgetItem, QAbstractItemView)
from .bots import SELECTABLE_ROLES, clean_team, describe
from .roles import ROLES
from .storage import State


class BotsPage(QWidget):
    def __init__(self, console):
        super().__init__()
        self.console = console
        self.teams = []
        self.agents = []
        self.current_id = ""
        self.loading = False
        root = QVBoxLayout(self)
        title = QLabel("Agent teams")
        title.setObjectName("title")
        root.addWidget(title)
        note = QLabel("Build a roster of bots that work in order. Every bot is a separate "
                      "model call with its own role and optional model or instruction. Bots "
                      "have no tools, and one bot reviewing another is not independent verification.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        root.addWidget(note)
        row = QHBoxLayout()
        for text, callback in (("Refresh", self.refresh), ("New team", self.new_team),
                               ("Delete team", self.delete_team)):
            button = QPushButton(text)
            button.clicked.connect(callback)
            row.addWidget(button)
        row.addStretch()
        root.addLayout(row)
        self.teams_list = QListWidget()
        self.teams_list.setMaximumHeight(110)
        self.teams_list.currentRowChanged.connect(self.select_team)
        root.addWidget(self.teams_list)
        form = QFormLayout()
        self.team_id = QLineEdit()
        self.team_id.setPlaceholderText("team-id used by /bots, letters, numbers, - and _")
        self.name = QLineEdit()
        self.description = QLineEdit()
        self.description.setPlaceholderText("Optional purpose, shared with every bot")
        form.addRow("Team ID", self.team_id)
        form.addRow("Team name", self.name)
        form.addRow("Purpose", self.description)
        root.addLayout(form)
        root.addWidget(QLabel("Bots, in run order"))
        self.roster = QListWidget()
        self.roster.setMaximumHeight(140)
        self.roster.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.roster.currentRowChanged.connect(self.load_agent)
        root.addWidget(self.roster)
        row = QHBoxLayout()
        for text, callback in (("Add bot", self.add_bot), ("Remove bot", self.remove_bot),
                               ("Move up", lambda: self.move_bot(-1)), ("Move down", lambda: self.move_bot(1))):
            button = QPushButton(text)
            button.clicked.connect(callback)
            row.addWidget(button)
        row.addStretch()
        root.addLayout(row)
        agent_form = QFormLayout()
        self.agent_name = QLineEdit()
        self.agent_name.setPlaceholderText("Shown in the console and evidence")
        self.agent_role = QComboBox()
        for key in SELECTABLE_ROLES:
            self.agent_role.addItem(ROLES[key]["name"], key)
        self.agent_model = QLineEdit()
        self.agent_model.setPlaceholderText("Blank uses the writing model in Settings")
        self.agent_instruction = QPlainTextEdit()
        self.agent_instruction.setMaximumHeight(80)
        self.agent_instruction.setPlaceholderText("Optional instruction for this bot. It cannot grant tools or override policy.")
        agent_form.addRow("Bot name", self.agent_name)
        agent_form.addRow("Role", self.agent_role)
        agent_form.addRow("Model", self.agent_model)
        agent_form.addRow("Instruction", self.agent_instruction)
        root.addLayout(agent_form)
        row = QHBoxLayout()
        update = QPushButton("Update selected bot")
        update.clicked.connect(self.update_agent)
        row.addWidget(update)
        save = QPushButton("Save team")
        save.setObjectName("primary")
        save.clicked.connect(self.save_team)
        row.addWidget(save)
        row.addStretch()
        root.addLayout(row)
        row = QHBoxLayout()
        self.task = QLineEdit()
        self.task.setPlaceholderText("Task for this team, for example: Draft a launch plan for the new guide")
        row.addWidget(self.task, 1)
        run = QPushButton("Run team")
        run.setObjectName("primary")
        run.clicked.connect(self.run_team)
        row.addWidget(run)
        root.addLayout(row)
        self.status = QLabel("Select a team or create one. Runs use the saved team; save edits first.")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        root.addStretch()

    def state(self):
        return State(self.console.config["data_dir"])

    def refresh(self, select=""):
        try:
            self.teams = self.state().bot_teams()
            want = select or self.current_id
            self.loading = True
            self.teams_list.clear()
            for team in self.teams:
                item = QListWidgetItem(team["name"] + "  [" + team["id"] + "]  "
                                       + str(len(team["agents"])) + " bots")
                self.teams_list.addItem(item)
            self.loading = False
            index = next((i for i, team in enumerate(self.teams) if team["id"] == want), 0 if self.teams else -1)
            self.teams_list.setCurrentRow(index)
            if index < 0:
                self.current_id = ""
                self.agents = []
                self.roster.clear()
                self.status.setText("No team selected. Use New team to start one.")
        except Exception as exc:
            self.loading = False
            self.error(exc)

    def error(self, exc):
        QMessageBox.warning(self, "Agent teams need attention", str(exc))

    def select_team(self, index):
        if self.loading or not 0 <= index < len(self.teams):
            return
        team = self.teams[index]
        self.current_id = team["id"]
        self.team_id.setText(team["id"])
        self.name.setText(team["name"])
        self.description.setText(team.get("description", ""))
        self.agents = [dict(agent) for agent in team["agents"]]
        self.render_roster()
        self.status.setText("Editing " + team["name"] + ". Save before running it.")

    def render_roster(self, keep=0):
        self.roster.blockSignals(True)
        self.roster.clear()
        for index, agent in enumerate(self.agents, 1):
            self.roster.addItem(f"{index}. {agent['name']} — {ROLES[agent['role']]['name']}"
                                + (f" — {agent['model']}" if agent.get("model") else ""))
        self.roster.blockSignals(False)
        if self.agents:
            self.roster.setCurrentRow(min(max(keep, 0), len(self.agents) - 1))
            self.load_agent(self.roster.currentRow())

    def load_agent(self, index):
        if not 0 <= index < len(self.agents):
            return
        agent = self.agents[index]
        self.agent_name.setText(agent["name"])
        self.agent_role.setCurrentIndex(max(0, self.agent_role.findData(agent["role"])))
        self.agent_model.setText(agent.get("model", ""))
        self.agent_instruction.setPlainText(agent.get("instruction", ""))

    def apply_fields(self):
        index = self.roster.currentRow()
        if not 0 <= index < len(self.agents):
            return
        self.agents[index] = {"name": self.agent_name.text().strip(),
                              "role": self.agent_role.currentData(),
                              "model": self.agent_model.text().strip(),
                              "instruction": self.agent_instruction.toPlainText().strip()}

    def update_agent(self):
        try:
            self.apply_fields()
            self.render_roster(self.roster.currentRow())
            self.status.setText("Bot updated in this draft. Save team to persist it.")
        except Exception as exc:
            self.error(exc)

    def new_team(self):
        token = uuid.uuid4().hex[:6]
        self.current_id = "team-" + token
        self.team_id.setText(self.current_id)
        self.name.setText("New team")
        self.description.clear()
        self.agents = [{"name": "Bot 1", "role": "engineer", "instruction": "", "model": ""}]
        self.render_roster()
        self.teams_list.clearSelection()
        self.status.setText("New team draft. Add bots, then Save team.")

    def add_bot(self):
        self.apply_fields()
        if len(self.agents) >= 6:
            self.status.setText("A team holds up to 6 bots.")
            return
        self.agents.append({"name": f"Bot {len(self.agents) + 1}", "role": "engineer",
                            "instruction": "", "model": ""})
        self.render_roster(len(self.agents) - 1)

    def remove_bot(self):
        self.apply_fields()
        index = self.roster.currentRow()
        if not 0 <= index < len(self.agents):
            return
        self.agents.pop(index)
        self.render_roster(index)
        self.status.setText("Bot removed from this draft. Save team to persist it.")

    def move_bot(self, delta):
        self.apply_fields()
        index = self.roster.currentRow()
        target = index + delta
        if not (0 <= index < len(self.agents) and 0 <= target < len(self.agents)):
            return
        self.agents[index], self.agents[target] = self.agents[target], self.agents[index]
        self.render_roster(target)
        self.status.setText("Order changed in this draft. Save team to persist it.")

    def save_team(self):
        try:
            self.apply_fields()
            team = clean_team({"id": self.team_id.text().strip(), "name": self.name.text().strip(),
                               "description": self.description.text().strip(), "agents": self.agents})
            self.state().save_bot_team(team)
            self.current_id = team["id"]
            self.refresh(select=team["id"])
            self.status.setText("Saved " + team["name"] + ". Run it with /bots " + team["id"] + " :: <task>.")
        except Exception as exc:
            self.error(exc)

    def delete_team(self):
        if not self.current_id:
            return
        answer = QMessageBox.question(self, "Delete agent team",
                                      "Delete team '" + self.current_id + "'? Saved tasks and their evidence are kept.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.state().delete_bot_team(self.current_id)
            self.current_id = ""
            self.agents = []
            self.roster.clear()
            self.refresh()
        except Exception as exc:
            self.error(exc)

    def run_team(self):
        if not self.current_id or self.current_id not in {team["id"] for team in self.teams}:
            self.status.setText("Save the team before running it.")
            return
        task = self.task.text().strip()
        if not task:
            self.status.setText("Describe the task for the team first.")
            return
        self.console.submit("/bots " + self.current_id + " :: " + task)
        self.task.clear()
        self.status.setText("Queued team " + self.current_id + ". Progress appears in the console.")
