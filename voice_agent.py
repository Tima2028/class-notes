#!/usr/bin/env python3
"""The voice behind the talking circle: listens, notices when you stop talking, writes down
what you said, and speaks the answer in a natural voice — sentence by sentence, so it starts
talking before the whole answer is written. Runs on this computer, stays loaded between
questions (that is what makes it fast).

The app starts it once (`.venv/bin/python voice_agent.py`) and talks to it with one JSON
object per line:

  in:  {"cmd": "listen"}                 start listening; stops by itself after you finish
       {"cmd": "stop_listen"}            finish now and use what was heard
       {"cmd": "say", "text": "...", "lang": "en"}   speak (can be sent in pieces)
       {"cmd": "end"}                    no more pieces for this answer
       {"cmd": "hush"}                   stop speaking now
  out: {"ev": "ready"} {"ev": "level", "v": 0.4} {"ev": "speech"} {"ev": "heard",
       "text": "...", "lang": "en"} {"ev": "speaking"} {"ev": "spoken"} {"ev": "error", ...}

Tests: CLASSNOTE_VOICE_MUTE=1 makes the sound without playing it, and
CLASSNOTE_VOICE_MIC=<file.raw> (16 kHz mono s16) is heard instead of the microphone.

Voices: Kokoro (models/kokoro, natural, English/Spanish/French/Italian/Portuguese/Hindi/
Japanese/Chinese); other languages use a Piper voice, downloaded the first time it is needed.
"""
import json
import math
import os
import queue
import re
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
KOKORO = ROOT / "models" / "kokoro"
PIPER = ROOT / "models" / "piper"
HEAR_SIZE = "base"     # ~1 s for a spoken question on a laptop CPU; "small" is 2.5x slower
RATE = 16000
FRAME = 480            # 30 ms

# language code -> (Kokoro voice, Kokoro language) — the most natural voices it has
KOKORO_VOICES = {"en": ("af_heart", "en-us"), "es": ("ef_dora", "es"), "fr": ("ff_siwis", "fr-fr"),
                 "it": ("if_sara", "it"), "pt": ("pf_dora", "pt-br"), "hi": ("hf_alpha", "hi"),
                 "ja": ("jf_alpha", "ja"), "zh": ("zf_xiaobei", "cmn")}
# other languages: a Piper voice from huggingface.co/rhasspy/piper-voices (MIT voices)
PIPER_VOICES = {"ru": "ru/ru_RU/irina/medium/ru_RU-irina-medium",
                "uk": "uk/uk_UA/ukrainian_tts/medium/uk_UA-ukrainian_tts-medium",
                "de": "de/de_DE/thorsten/medium/de_DE-thorsten-medium",
                "ca": "ca/ca_ES/upc_ona/medium/ca_ES-upc_ona-medium",
                "ar": "ar/ar_JO/kareem/medium/ar_JO-kareem-medium",
                "en": "en/en_US/lessac/medium/en_US-lessac-medium"}
PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/{}.onnx{}"


def send(**event):
    sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Ears:
    """Microphone -> 'you stopped talking' -> text."""

    def __init__(self):
        from faster_whisper import WhisperModel
        self.model = WhisperModel(HEAR_SIZE, device="cpu", compute_type="int8", cpu_threads=4)
        self.mic = None
        self.finish_now = threading.Event()

    def listen(self):
        if self.mic is not None:      # already listening: a second "listen" changes nothing
            return
        self.finish_now.clear()
        mic = ["pw-record", "--rate", str(RATE), "--channels", "1", "--format", "s16", "-"]
        if os.environ.get("CLASSNOTE_VOICE_MIC"):      # tests: a raw 16 kHz file instead
            mic = ["sh", "-c", f"cat '{os.environ['CLASSNOTE_VOICE_MIC']}'; sleep 3"]
        self.mic = subprocess.Popen(mic, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        frames, before = [], []
        floor, talking, loud_run, quiet_run, started = -60.0, False, 0, 0, time.time()
        shown = 0
        while True:
            chunk = self.mic.stdout.read(FRAME * 2)
            if not chunk or len(chunk) < FRAME * 2:
                break
            samples = np.frombuffer(chunk, np.int16).astype(np.float32) / 32768
            level = 20 * math.log10(max(float(np.sqrt(np.mean(samples ** 2))), 1e-5))
            # the room's own noise: follow it slowly while nobody talks
            if not talking:
                floor = min(level, floor * 0.97 + level * 0.03) if level < floor + 6 else \
                    floor * 0.995 + level * 0.005
            speechy = level > max(floor + 11, -52)
            shown += 1
            if shown % 2 == 0:
                send(ev="level", v=round(min(1.0, max(0.0, (level - floor) / 35)), 3))
            if talking:
                frames.append(samples)
                quiet_run = 0 if speechy else quiet_run + 1
                long_enough = len(frames) * FRAME / RATE > 0.6
                if (quiet_run > 30 and long_enough) or len(frames) * FRAME / RATE > 40:
                    break                      # ~0.9 s of quiet after speech: you finished
            else:
                before = (before + [samples])[-10:]   # keep 0.3 s before the first word
                loud_run = loud_run + 1 if speechy else 0
                if loud_run >= 4:
                    talking = True
                    frames = before[:]
                    send(ev="speech")
                elif time.time() - started > 12:
                    break                      # nothing said for 12 s
            if self.finish_now.is_set():
                break
        self.mic.terminate()
        self.mic = None
        if not talking:
            send(ev="heard", text="", lang="")
            return
        audio = np.concatenate(frames)
        segments, info = self.model.transcribe(audio, beam_size=1, vad_filter=False,
                                               condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments).strip()
        if re.fullmatch(r"[\W_]*|(thank you|thanks for watching)[.!]*", text.lower()):
            text = ""                          # Whisper's usual "heard nothing" phrases
        send(ev="heard", text=text, lang=info.language or "")

    def stop(self):
        self.finish_now.set()


class Mouth:
    """Text pieces -> sentences -> natural voice, played while the next one is made."""

    def __init__(self):
        self.pieces = queue.Queue()
        self.kokoro = None
        self.piper = {}
        self.player = None
        self.hushed = threading.Event()
        threading.Thread(target=self.run, daemon=True).start()

    def voice_for(self, lang):
        if lang in KOKORO_VOICES and (KOKORO / "kokoro-v1.0.int8.onnx").exists():
            if self.kokoro is None:
                from kokoro_onnx import Kokoro
                self.kokoro = Kokoro(str(KOKORO / "kokoro-v1.0.int8.onnx"),
                                     str(KOKORO / "voices-v1.0.bin"))
            name, code = KOKORO_VOICES[lang]
            return lambda text: self.kokoro.create(text, voice=name, speed=1.05, lang=code)
        path = PIPER_VOICES.get(lang, PIPER_VOICES["en"])
        model = PIPER / (path.rsplit("/", 1)[-1] + ".onnx")
        if not model.exists():          # first time this language is spoken: fetch its voice
            PIPER.mkdir(parents=True, exist_ok=True)
            for suffix in ("", ".json"):
                urllib.request.urlretrieve(PIPER_URL.format(path, suffix), str(model) + suffix)
        if lang not in self.piper:
            from piper import PiperVoice
            self.piper[lang] = PiperVoice.load(str(model))
        voice = self.piper[lang]

        def make(text):
            parts = [np.frombuffer(c.audio_int16_bytes, np.int16) for c in voice.synthesize(text)]
            audio = np.concatenate(parts).astype(np.float32) / 32768 if parts else np.zeros(1)
            return audio, voice.config.sample_rate
        return make

    def say(self, text, lang):
        self.pieces.put(("text", text, lang))

    def end(self):
        self.pieces.put(("end", "", ""))

    def hush(self):
        self.hushed.set()
        while not self.pieces.empty():
            try:
                self.pieces.get_nowait()
            except queue.Empty:
                break
        if self.player:
            self.player.kill()

    def run(self):
        buffer, lang, talking = "", "en", False
        while True:
            kind, text, code = self.pieces.get()
            if self.hushed.is_set():
                self.hushed.clear()
                buffer, talking = "", False
            lang = code or lang
            buffer += text
            # whole sentences go out as soon as they are complete
            sentences = re.split(r"(?<=[.!?…])\s+", buffer)
            buffer = "" if kind == "end" else sentences.pop()
            for sentence in sentences:
                sentence = sentence.strip()
                if not sentence or self.hushed.is_set():
                    continue
                if not talking:
                    talking = True
                    send(ev="speaking")
                try:
                    self.speak(sentence, lang)
                except Exception as exc:  # noqa: BLE001 — one bad sentence must not stop the rest
                    send(ev="error", where="voice", msg=str(exc)[:200])
            if kind == "end":
                talking = False
                send(ev="spoken")

    def speak(self, sentence, lang):
        audio, rate = self.voice_for(lang)(sentence)
        if self.hushed.is_set():
            return
        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
        player = ["pw-play", "--rate", str(rate), "--channels", "1", "--format", "s16", "-"]
        if os.environ.get("CLASSNOTE_VOICE_MUTE"):     # tests: make the sound, don't play it
            player = ["sh", "-c", f"cat > /dev/null; sleep {len(pcm) / rate:.2f}"]
        self.player = subprocess.Popen(player, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        step = rate // 20                 # 50 ms at a time, so the circle can move with it
        try:
            for start in range(0, len(pcm), step):
                if self.hushed.is_set():
                    break
                block = pcm[start:start + step]
                self.player.stdin.write(block.tobytes())
                loud = float(np.sqrt(np.mean((block.astype(np.float32) / 32768) ** 2)))
                send(ev="level", v=round(min(1.0, loud * 6), 3))
            self.player.stdin.close()
            self.player.wait()
        except (BrokenPipeError, OSError):
            pass


def main():
    ears, mouth = Ears(), Mouth()
    send(ev="ready")
    for line in sys.stdin:
        try:
            cmd = json.loads(line)
        except ValueError:
            continue
        name = cmd.get("cmd")
        if name == "listen":
            mouth.hush()
            threading.Thread(target=ears.listen, daemon=True).start()
        elif name == "stop_listen":
            ears.stop()
        elif name == "say":
            mouth.say(str(cmd.get("text", "")), str(cmd.get("lang") or ""))
        elif name == "end":
            mouth.end()
        elif name == "hush":
            mouth.hush()
            send(ev="spoken")
        elif name == "warm":     # load the voice now, so the first answer starts quickly
            threading.Thread(target=lambda: mouth.voice_for(cmd.get("lang") or "en"),
                             daemon=True).start()


if __name__ == "__main__":
    main()
