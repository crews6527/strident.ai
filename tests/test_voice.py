import io
from pathlib import Path
import subprocess
import threading
import time
import unittest
from unittest.mock import patch
from pcs_agent.voice import VoiceListener, speak_text


class FakeProcess:
    def __init__(self, lines, code=0, error=""):
        self.stdout = list(lines)
        self.stderr = io.StringIO(error)
        self.returncode = code
        self.terminated = False

    def poll(self):
        return self.returncode if self.terminated else None

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.terminated = True

    def wait(self, timeout=None):
        return self.returncode


class VoiceTests(unittest.TestCase):
    def test_speak_text_uses_local_windows_speech_synthesizer(self):
        done = subprocess.CompletedProcess([], 0, "", "")
        with patch("pcs_agent.voice.platform.system", return_value="Windows"), \
                patch("pcs_agent.voice.subprocess.run", return_value=done) as run:
            speak_text("Hello from Strident")
        args, kwargs = run.call_args
        self.assertIn("System.Speech.Synthesis", " ".join(args[0]))
        self.assertEqual(kwargs["env"]["STRIDENT_SPEAK_TEXT"], "Hello from Strident")
        self.assertNotIn("http://", args[0][-1].lower())
        self.assertNotIn("https://", args[0][-1].lower())

    def test_speak_text_reports_local_failure(self):
        failed = subprocess.CompletedProcess([], 1, "", "speech error")
        with patch("pcs_agent.voice.platform.system", return_value="Windows"), \
                patch("pcs_agent.voice.subprocess.run", return_value=failed):
            with self.assertRaisesRegex(RuntimeError, "speech error"):
                speak_text("Hello")

    def test_voice_is_unavailable_without_windows_speech_components(self):
        with patch("pcs_agent.voice.platform.system", return_value="Linux"):
            with self.assertRaisesRegex(RuntimeError, "local Windows speech components"):
                speak_text("Hello")
            listener = VoiceListener(lambda text: None, lambda state: None)
            with self.assertRaisesRegex(RuntimeError, "local Windows speech components"):
                listener.start()

    def test_voice_listener_emits_recognized_text_and_stops(self):
        texts, states, errors = [], [], []
        finished = threading.Event()
        fake = FakeProcess(["LISTENING\n", "open notepad\n"])
        with patch("pcs_agent.voice.platform.system", return_value="Windows"), \
                patch("pcs_agent.voice.subprocess.Popen", return_value=fake) as popen:
            listener = VoiceListener(
                lambda text: (texts.append(text), finished.set()),
                lambda state: (states.append(state), finished.set() if not state else None),
                errors.append)
            listener.start()
            self.assertTrue(finished.wait(2))
            listener.stop()
        self.assertEqual(texts, ["open notepad"])
        self.assertEqual(states[0], True)
        self.assertEqual(states[-1], False)
        self.assertEqual(errors, [])
        command = popen.call_args.args[0]
        self.assertEqual(Path(command[0]).name.lower(), "powershell.exe")
        self.assertIn("System.Speech.Recognition", " ".join(command))
        self.assertIn("DictationGrammar", " ".join(command))
