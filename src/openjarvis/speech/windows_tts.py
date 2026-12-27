"""Local Windows SAPI voice synthesis."""
from __future__ import annotations

import math
import os
import subprocess
import tempfile
import wave
from pathlib import Path

from openjarvis.core.registry import TTSRegistry
from openjarvis.speech.tts import TTSBackend, TTSResult

_VOICE = "Microsoft Hortense Desktop"
_SCRIPT = """
$ErrorActionPreference = 'Stop'
$voice = New-Object -ComObject SAPI.SpVoice
$voices = $voice.GetVoices()
for ($index = 0; $index -lt $voices.Count; $index++) {
    $candidate = $voices.Item($index)
    if ($candidate.GetDescription() -like 'Microsoft Hortense Desktop*') {
        $voice.Voice = $candidate
        break
    }
}
if ($voice.Voice.GetDescription() -notlike 'Microsoft Hortense Desktop*') {
    throw 'Microsoft Hortense Desktop voice is unavailable'
}
if (!$env:OPENJARVIS_SAPI_OUTPUT) { exit 0 }
$voice.Rate = [int]$env:OPENJARVIS_SAPI_RATE
$reader = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8)
$text = $reader.ReadToEnd()
$stream = New-Object -ComObject SAPI.SpFileStream
$stream.Open($env:OPENJARVIS_SAPI_OUTPUT, 3, $false)
try {
    $voice.AudioOutputStream = $stream
    [void]$voice.Speak($text, 16)
} finally {
    $stream.Close()
}
"""


@TTSRegistry.register("windows_sapi")
class WindowsTTSBackend(TTSBackend):
    backend_id = "windows_sapi"

    def _run(self, text: str, file: Path | None = None, rate: int = 0) -> None:
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
            env={**os.environ, "OPENJARVIS_SAPI_OUTPUT": str(file) if file else "",
                 "OPENJARVIS_SAPI_RATE": str(rate)},
            input=text.encode("utf-8"),
            capture_output=True, check=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def synthesize(self, text, *, voice_id="", speed=1.0, output_format="wav"):
        rate = min(10, max(-10, round(math.log2(max(0.25, speed)) * 5)))
        with tempfile.TemporaryDirectory(prefix="openjarvis-voice-") as directory:
            file = Path(directory) / "speech.wav"
            self._run(text, file, rate)
            with wave.open(str(file), "rb") as audio:
                sample_rate = audio.getframerate()
                duration = audio.getnframes() / sample_rate
            return TTSResult(file.read_bytes(), "wav", duration, _VOICE, sample_rate)

    def health(self) -> bool:
        if os.name != "nt":
            return False
        try:
            self._run("")
            return True
        except (OSError, subprocess.SubprocessError):
            return False

    def available_voices(self) -> list[str]:
        return [_VOICE] if self.health() else []
