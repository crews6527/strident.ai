"""Offline voice input and speech output through local Windows speech components."""
from __future__ import annotations
import os
import platform
import shutil
import subprocess
import threading


VOICE_UNAVAILABLE = ("Voice features need the local Windows speech components (System.Speech). "
                     "No cloud voice service is used.")

SPEAK_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $synth.Speak([string]$env:STRIDENT_SPEAK_TEXT)
} finally {
    $synth.Dispose()
}
"""

LISTEN_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine
try {
    $engine.SetInputToDefaultAudioDevice()
    $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    [Console]::Out.WriteLine('LISTENING')
    [Console]::Out.Flush()
    while ($true) {
        $result = $engine.Recognize()
        if ($result -and $result.Text) {
            [Console]::Out.WriteLine($result.Text)
            [Console]::Out.Flush()
        }
    }
} finally {
    $engine.Dispose()
}
"""


def _powershell():
    return shutil.which("powershell.exe") or "powershell.exe"


def speak_text(text: str) -> None:
    """Read text aloud with the local Windows speech synthesizer."""
    text = str(text or "").strip()
    if not text:
        return
    if platform.system() != "Windows":
        raise RuntimeError(VOICE_UNAVAILABLE)
    env = {**os.environ, "STRIDENT_SPEAK_TEXT": text[:12000]}
    try:
        result = subprocess.run(
            [_powershell(), "-NoProfile", "-NonInteractive", "-Command", SPEAK_SCRIPT],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=180, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Local speech output could not start: " + str(exc)) from None
    if result.returncode != 0:
        detail = (result.stderr or "").strip()[:800] or "PowerShell could not start the speech synthesizer."
        raise RuntimeError("Local speech output failed: " + detail)


class VoiceListener:
    """One local microphone dictation session. No audio leaves this computer."""

    def __init__(self, on_text, on_state, on_error=None):
        self.on_text = on_text
        self.on_state = on_state
        self.on_error = on_error
        self._lock = threading.Lock()
        self._process = None
        self._thread = None
        self._stop_requested = False

    @property
    def active(self):
        with self._lock:
            return self._process is not None and self._process.poll() is None

    def start(self):
        if platform.system() != "Windows":
            raise RuntimeError(VOICE_UNAVAILABLE)
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return
            self._stop_requested = False
            try:
                process = subprocess.Popen(
                    [_powershell(), "-NoProfile", "-NonInteractive", "-Command", LISTEN_SCRIPT],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError as exc:
                raise RuntimeError("Local voice input could not start: " + str(exc)) from None
            self._process = process
            thread = threading.Thread(target=self._read, args=(process,),
                                      name="strident-voice-input", daemon=True)
            self._thread = thread
        self.on_state(True)
        thread.start()

    def _read(self, process):
        error = ""
        try:
            for line in process.stdout:
                text = line.strip()
                if not text or text == "LISTENING":
                    continue
                self.on_text(text)
            try:
                error = (process.stderr.read() or "").strip()
            except Exception:
                error = ""
        finally:
            with self._lock:
                if self._process is process:
                    self._process = None
                stopping = self._stop_requested
            self.on_state(False)
            if error and not stopping and self.on_error:
                self.on_error(error[:800])

    def stop(self):
        with self._lock:
            self._stop_requested = True
            process = self._process
            self._process = None
            thread = self._thread
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=3)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)
        self.on_state(False)
