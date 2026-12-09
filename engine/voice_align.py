"""Voice first, then word times (Step 3, part 2). "The voice is the clock."

    script.json -> voice.wav (48 kHz mono) + timings.json

1. Each script line is spoken on its own (Kokoro offline, or ElevenLabs when ELEVENLABS_API_KEY is set), so line
   boundaries are known exactly instead of guessed from the transcript.
2. Dead air inside a line is cut down to voice.max_silence_s; leading/trailing silence is stripped.
3. Each line is sped up with FFmpeg atempo (voice.speed, 1.20-1.30; atempo keeps the pitch).
4. Lines are joined with a short gap, except before the [TWIST] line, which gets the dramatic pause
   (voice.twist_pause_s, 0.75-1.0 s). The pause is inserted after the speed-up so it stays exactly that long.
5. faster-whisper (word timestamps) runs on the finished track. Its words are matched back to the script's own words
   line by line, so every word keeps a stable script id (w0001...) that animation, cuts, SFX and captions anchor to.
   Words whisper missed or misheard get times interpolated inside their line.
6. timings.json is verified (monotonic, inside the audio, one twist pause of the right length, enough words matched);
   a failing check exits non-zero.

    python -m engine.voice_align episodes/<slug>
"""
from __future__ import annotations

import argparse
import difflib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from engine.config import load_config

LEAD_PAD_S = 0.05            # the hook starts speaking on frame ~1
TAIL_PAD_S = 0.35            # room for the last word's release (before alignment)
END_PAD_S = 0.5              # after alignment the track ends this long after the last spoken script word
EDGE_PAD_S = 0.03            # kept around each line when stripping its silence
MIN_WORD_S = 0.04
MIN_MATCH_RATIO = 0.80       # share of script words whisper must confirm
DURATION_RANGE = {"punchline": (45.0, 62.0), "mystery": (120.0, 168.0)}   # running time per format (s)


# ----------------------------------------------------------------------------- settings
def voice_settings(cfg: dict | None = None) -> dict:
    v = dict((cfg or load_config()).get("voice", {}))
    v.setdefault("speed", 1.25)
    v.setdefault("twist_pause_s", 0.85)
    v.setdefault("max_silence_s", 0.25)
    v.setdefault("sample_rate", 48000)
    v.setdefault("line_gap_s", 0.12)
    return v


def backend_speed(v: dict, backend: str) -> float:
    """Tempo for this backend: its own `speed` if set (kokoro.speed), else voice.speed."""
    return float(v.get(backend, {}).get("speed", v["speed"]))


def pick_backend(v: dict) -> str:
    b = v.get("backend", "kokoro")
    if b == "auto" or (v.get("auto_select") and os.environ.get("ELEVENLABS_API_KEY")):
        return "elevenlabs" if os.environ.get("ELEVENLABS_API_KEY") else "kokoro"
    return b


# ----------------------------------------------------------------------------- TTS backends
_KOKORO = {}


def tts_kokoro(text: str, v: dict, speaker: str = "narrator") -> tuple[np.ndarray, int]:
    from kokoro import KPipeline

    k = v.get("kokoro", {})
    lang = k.get("lang_code", "a")
    if lang not in _KOKORO:
        _KOKORO[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    voice = k.get("speaker_voices", {}).get(speaker, k.get("voice", "am_adam"))
    chunks = [np.asarray(a, dtype=np.float32) for _, _, a in _KOKORO[lang](text, voice=voice)]
    return (np.concatenate(chunks) if chunks else np.zeros(0, np.float32)), 24000


def tts_elevenlabs(text: str, v: dict, speaker: str = "narrator") -> tuple[np.ndarray, int]:
    from elevenlabs import VoiceSettings
    from elevenlabs.client import ElevenLabs

    e = v.get("elevenlabs", {})
    client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
    voice_id = e.get("speaker_voices", {}).get(speaker, e.get("voice_id"))
    stream = client.text_to_speech.convert(
        voice_id=voice_id, text=text, model_id=e.get("model_id", "eleven_multilingual_v2"),
        output_format="pcm_24000",
        voice_settings=VoiceSettings(stability=e.get("stability", 0.45),
                                     similarity_boost=e.get("similarity_boost", 0.8), style=e.get("style", 0.35)),
    )
    pcm = b"".join(stream)
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0, 24000


TTS = {"kokoro": tts_kokoro, "elevenlabs": tts_elevenlabs}


# ----------------------------------------------------------------------------- audio processing
def _frame_rms(x: np.ndarray, sr: int, hop_s: float = 0.01) -> tuple[np.ndarray, int]:
    hop = max(1, int(sr * hop_s))
    n = len(x) // hop
    if n == 0:
        return np.zeros(0), hop
    f = x[: n * hop].reshape(n, hop)
    return np.sqrt((f.astype(np.float64) ** 2).mean(axis=1)), hop


def trim_silence(x: np.ndarray, sr: int, max_silence_s: float, rel_db: float = -38.0) -> np.ndarray:
    """Strip leading/trailing silence and shorten every inner silent run to max_silence_s.
    Silence = 10 ms frames quieter than rel_db below the line's loudest frame."""
    if len(x) == 0:
        return x
    rms, hop = _frame_rms(x, sr)
    if len(rms) == 0 or rms.max() <= 0:
        return x[:0]
    loud = rms > rms.max() * (10 ** (rel_db / 20))
    idx = np.flatnonzero(loud)
    if len(idx) == 0:
        return x[:0]
    pad = int(EDGE_PAD_S * sr / hop)
    a, b = max(0, idx[0] - pad), min(len(rms), idx[-1] + 1 + pad)
    keep = np.ones(b - a, bool)
    max_run = int(round(max_silence_s * sr / hop))
    run_start = None
    seg = loud[a:b]
    for i, l in enumerate(np.append(seg, True)):        # sentinel closes a trailing run
        if not l and run_start is None:
            run_start = i
        elif l and run_start is not None:
            run = i - run_start
            if run > max_run:                           # keep the middle max_run frames' worth, centred
                cut0 = run_start + (run - max_run) // 2
                keep[cut0: cut0 + run - max_run] = False
            run_start = None
    frames = np.flatnonzero(keep) + a
    out = np.concatenate([x[f * hop:(f + 1) * hop] for f in frames])
    tail = x[b * hop:] if b == len(rms) else x[:0]        # samples past the last whole frame
    return np.concatenate([out, tail[: int(EDGE_PAD_S * sr)]])


def atempo(x: np.ndarray, sr_in: int, speed: float, sr_out: int) -> np.ndarray:
    """Speed up without changing pitch (FFmpeg atempo), then resample to sr_out.

    Raw float32 goes through pipes, and the resample runs in scipy, not in the same FFmpeg graph: FFmpeg 7.1 aborts
    ("best_input >= 0" in ffmpeg_filter.c) on some speech clips when atempo and aresample share one filter chain."""
    from math import gcd

    from scipy.signal import resample_poly

    if len(x) == 0:
        return np.zeros(0, np.float32)
    y = np.ascontiguousarray(x, dtype="<f4")
    if abs(speed - 1) > 1e-6:
        ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
        r = subprocess.run([ff, "-v", "error", "-f", "f32le", "-ar", str(sr_in), "-ac", "1", "-i", "pipe:0",
                            "-af", f"atempo={speed:.4f}", "-f", "f32le", "-ac", "1", "pipe:1"],
                           input=y.tobytes(), capture_output=True)
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg atempo failed ({r.returncode}): {r.stderr.decode(errors='replace')[-400:]}")
        y = np.frombuffer(r.stdout, dtype="<f4")
    if sr_out != sr_in:
        g = gcd(sr_in, sr_out)
        y = resample_poly(y, sr_out // g, sr_in // g)
    return np.asarray(y, dtype=np.float32)


# Cadence per beat kind: (tempo multiplier on top of the backend speed, gap before the line in s). The hook is
# brisk, gags speed up one notch each (rule of three), the twist is deliberate, and the last line lands fast after
# a comic beat. The twist line's gap is always voice.twist_pause_s.
CADENCE = {"hook": (1.06, 0.10), "rule": (1.04, 0.12), "exception": (1.0, 0.14), "arrival": (1.0, 0.14),
           "escalation": (1.0, 0.10), "gags": (1.03, 0.10), "slip": (1.0, 0.14), "mystery": (0.96, 0.18),
           "twist": (0.94, 0.14), "reveal": (0.94, 0.16), "punchline": (0.98, 0.14), "loop": (1.02, 0.14)}
FINAL_LINE = (1.08, 0.32)    # punchy closer after a beat of silence


def cadence(lines: list[dict], beats: dict | None = None) -> list[tuple[float, float]]:
    """(tempo, gap) per line from its beat kind; escalation beats get faster and tighter in order."""
    beats = beats or {}
    out, esc_seen, last_beat = [], [], None
    for i, line in enumerate(lines):
        kind = beats.get(line["beat"], line.get("kind", ""))
        tempo, gap = CADENCE.get(kind, (1.0, 0.12))
        if kind == "escalation":
            if line["beat"] not in esc_seen:
                esc_seen.append(line["beat"])
            k = len(esc_seen) - 1
            tempo, gap = tempo + 0.03 * k, max(0.06, gap - 0.02 * k)
        if i == len(lines) - 1 and len(lines) > 1:
            tempo, gap = FINAL_LINE
        if last_beat is not None and line["beat"] != last_beat:
            gap += 0.06                                   # a breath between beats
        out.append((tempo, gap))
        last_beat = line["beat"]
    return out


def build_track(lines: list[dict], clips: list[np.ndarray], sr: int, v: dict,
                gaps: list[float] | None = None) -> tuple[np.ndarray, list[dict], dict]:
    """Join processed line clips. Returns audio, per-line windows and the twist pause."""
    parts = [np.zeros(int(LEAD_PAD_S * sr), np.float32)]
    t = LEAD_PAD_S
    windows, twist = [], None
    for i, (line, clip) in enumerate(zip(lines, clips)):
        if i > 0:
            gap = v["twist_pause_s"] if line.get("twist") else (gaps[i] if gaps else v["line_gap_s"])
            if line.get("twist"):
                twist = {"line": line["id"], "start": round(t, 4), "end": round(t + gap, 4)}
            parts.append(np.zeros(int(round(gap * sr)), np.float32))
            t += int(round(gap * sr)) / sr
        dur = len(clip) / sr
        windows.append({"id": line["id"], "beat": line["beat"], "speaker": line["speaker"], "text": line["text"],
                        "twist": bool(line.get("twist")), "start": round(t, 4), "end": round(t + dur, 4)})
        parts.append(clip.astype(np.float32))
        t += dur
    parts.append(np.zeros(int(TAIL_PAD_S * sr), np.float32))
    audio = np.concatenate(parts)
    peak = float(np.abs(audio).max()) if len(audio) else 0.0
    if peak > 0:
        audio = audio * (0.89 / peak)                 # -1 dBFS peak; loudness is set later in the mix
    return audio, windows, twist


def trim_tail(audio: np.ndarray, sr: int, words: list[dict], heard: list[dict],
              pad: float = END_PAD_S) -> tuple[np.ndarray, dict]:
    """End the track `pad` after the last script word, so nothing the TTS added after it survives: a repeated
    final phrase ("...gone out. gone out."), a breath or a click. Returns (audio, report). The report lists the
    heard words after the last script word (`extra`), which is how a duplicated ending shows up."""
    if not words:
        return audio, {"cut_s": round(len(audio) / sr, 4), "extra": []}
    last = max(w.get("end", 0.0) for w in words)
    # a duplicated ending: whisper heard the final script words again after they were matched
    extra = [h["word"] for h in heard if h["start"] >= last - 0.02 and h["end"] > last + 0.05]
    cut = min(len(audio), int(round((last + pad) * sr)))
    out = audio[:cut].copy()
    f = min(len(out), int(0.03 * sr))
    if f:
        out[-f:] *= np.linspace(1.0, 0.0, f, dtype=out.dtype)
    return out, {"cut_s": round(cut / sr, 4), "last_word_end": round(last, 4), "extra": extra}


# ----------------------------------------------------------------------------- alignment
def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower().replace("’", "'"))


def script_words(windows: list[dict]) -> list[dict]:
    words = []
    for w in windows:
        for tok in w["text"].split():
            if norm(tok):
                words.append({"id": f"w{len(words) + 1:04d}", "text": tok, "line": w["id"], "beat": w["beat"]})
    return words


def align(windows: list[dict], heard: list[dict]) -> tuple[list[dict], float]:
    """Give every script word a start/end. heard = [{word, start, end, prob}] from whisper.

    Whisper words are assigned to the line whose window holds their midpoint, then matched to that line's script
    words in order (difflib on normalised spellings). Unmatched words are spread over the gaps between matched
    neighbours in proportion to their length. Returns (words, matched share)."""
    words = script_words(windows)
    by_line: dict[str, list[dict]] = {w["id"]: [] for w in windows}
    for h in heard:
        mid = (h["start"] + h["end"]) / 2
        best = min(windows, key=lambda w: 0 if w["start"] <= mid <= w["end"]
                   else min(abs(mid - w["start"]), abs(mid - w["end"])))
        by_line[best["id"]].append(h)
    matched = 0
    for win in windows:
        sw = [w for w in words if w["line"] == win["id"]]
        hw = by_line[win["id"]]
        sm = difflib.SequenceMatcher(None, [norm(w["text"]) for w in sw], [norm(h["word"]) for h in hw],
                                     autojunk=False)
        for blk in sm.get_matching_blocks():
            for k in range(blk.size):
                s, h = sw[blk.a + k], hw[blk.b + k]
                s["start"] = max(win["start"], min(h["start"], win["end"]))
                s["end"] = max(s["start"], min(h["end"], win["end"]))
                s["conf"] = round(float(h.get("prob", 1.0)), 3)
                s["matched"] = True
                matched += 1
        _interpolate(sw, win["start"], win["end"])
    _make_monotonic(words)
    return words, (matched / len(words) if words else 0.0)


def _interpolate(sw: list[dict], t0: float, t1: float) -> None:
    i = 0
    while i < len(sw):
        if "start" in sw[i]:
            i += 1
            continue
        j = i
        while j < len(sw) and "start" not in sw[j]:
            j += 1
        a = sw[i - 1]["end"] if i > 0 else t0
        b = sw[j]["start"] if j < len(sw) else t1
        if b < a:
            b = a
        weights = [max(1, len(norm(w["text"]))) for w in sw[i:j]]
        total, t = sum(weights), a
        for w, wt in zip(sw[i:j], weights):
            d = (b - a) * wt / total
            w["start"], w["end"], w["conf"], w["matched"] = t, t + d, 0.0, False
            t += d
        i = j


def _make_monotonic(words: list[dict]) -> None:
    prev_end = 0.0
    for w in words:
        w["start"] = max(w["start"], prev_end)
        w["end"] = max(w["end"], w["start"] + MIN_WORD_S)
        prev_end = w["end"]
        w["start"], w["end"] = round(w["start"], 4), round(w["end"], 4)


def add_frames(words: list[dict], fps: int) -> None:
    for w in words:
        w["start_frame"] = int(math.floor(w["start"] * fps))
        w["end_frame"] = max(w["start_frame"] + 1, int(math.ceil(w["end"] * fps)))


_WHISPER = {}


def transcribe(wav: Path, prompt: str, a: dict) -> list[dict]:
    from faster_whisper import WhisperModel

    key = (a.get("model", "small.en"), a.get("device", "cpu"), a.get("compute_type", "int8"))
    if key not in _WHISPER:
        _WHISPER[key] = WhisperModel(key[0], device=key[1], compute_type=key[2])
    segs, _ = _WHISPER[key].transcribe(str(wav), language="en", word_timestamps=True, beam_size=5,
                                       condition_on_previous_text=False)
    # No initial_prompt: fed the script itself, whisper treats the opening as already said and skips the first
    # ~25 s of a long track (measured: 73% vs 100% of words heard). The script is matched afterwards instead.
    return [{"word": w.word.strip(), "start": float(w.start), "end": float(w.end), "prob": float(w.probability)}
            for s in segs for w in (s.words or [])]


# ----------------------------------------------------------------------------- verification
def verify(t: dict, v: dict | None = None) -> list[str]:
    v = v or voice_settings()
    p = []
    dur, fps = t["duration"], t["fps"]
    words = t["words"]
    if not words:
        return ["no words"]
    prev = 0.0
    for w in words:
        if w["start"] < prev - 1e-6:
            p.append(f"{w['id']} starts before the previous word ends")
            break
        if w["end"] <= w["start"]:
            p.append(f"{w['id']} has no length")
            break
        if w["end"] > dur + 1e-6:
            p.append(f"{w['id']} ends after the audio")
            break
        if w["start_frame"] != int(math.floor(w["start"] * fps)):
            p.append(f"{w['id']} start_frame does not match start")
            break
        prev = w["end"]
    ids = [w["id"] for w in words]
    if len(set(ids)) != len(ids):
        p.append("duplicate word ids")
    if t["match_ratio"] < MIN_MATCH_RATIO:
        p.append(f"whisper confirmed only {t['match_ratio']:.0%} of script words (need {MIN_MATCH_RATIO:.0%})")
    tw = t.get("twist")
    twist_lines = [l for l in t["lines"] if l["twist"]]
    if twist_lines and not tw:
        p.append("twist line has no pause")
    if tw:
        gap = tw["end"] - tw["start"]
        if not 0.75 - 1e-3 <= gap <= 1.0 + 1e-3:
            p.append(f"twist pause {gap:.2f}s outside 0.75-1.0s")
        first = next((w for w in words if w["line"] == tw["line"]), None)
        if first and first["start"] < tw["end"] - 0.05:
            p.append("twist line starts inside its pause")
    # dead air: only the twist pause may exceed max_silence (+ the line gap's word edges)
    limit = v["max_silence_s"] + max(v["line_gap_s"], FINAL_LINE[1] + 0.06) + 0.35
    for a, b in zip(words, words[1:]):
        gap = b["start"] - a["end"]
        in_twist = tw and a["end"] <= tw["end"] + 0.05 and b["start"] >= tw["start"] - 0.05
        if gap > limit and not in_twist:
            p.append(f"{gap:.2f}s of dead air between {a['id']} and {b['id']}")
            break
    rng = DURATION_RANGE.get(t.get("format"))
    if rng and not rng[0] <= dur <= rng[1]:
        p.append(f"{dur:.1f}s of voice; a {t['format']} runs {rng[0]:.0f}-{rng[1]:.0f}s (adjust the script length)")
    if words[0]["start"] > 1.0:
        p.append("the hook starts later than 1 s")
    tail = dur - max(w["end"] for w in words)
    if tail > END_PAD_S + 0.1:
        p.append(f"{tail:.2f}s after the last word (trim to {END_PAD_S}s)")
    if (t.get("tail") or {}).get("extra"):
        p.append("heard words after the script ended (duplicated ending?): " + " ".join(t["tail"]["extra"]))
    return p


# ----------------------------------------------------------------------------- entry points
def run(episode: Path, backend: str | None = None) -> dict:
    cfg = load_config()
    v = voice_settings(cfg)
    fps = int(cfg.get("video", {}).get("fps", 30))
    script = json.loads((episode / "script.json").read_text(encoding="utf-8"))
    lines = script["lines"]
    backend = backend or pick_backend(v)
    tts = TTS[backend]
    sr = int(v["sample_rate"])
    clips = []
    cad = cadence(lines, {b["id"]: b["kind"] for b in script.get("beats", [])})
    for line, (tempo, _gap) in zip(lines, cad):
        raw, sr_raw = tts(line["text"], v, line.get("speaker", "narrator"))
        clips.append(atempo(trim_silence(raw, sr_raw, v["max_silence_s"]), sr_raw,
                            backend_speed(v, backend) * tempo, sr))
    audio, windows, twist = build_track(lines, clips, sr, v, [g for _t, g in cad])
    wav = episode / "voice.wav"
    sf.write(wav, audio, sr, subtype="PCM_16")
    heard = transcribe(wav, " ".join(l["text"] for l in lines), cfg.get("alignment", {}))
    words, ratio = align(windows, heard)
    audio, tail = trim_tail(audio, sr, words, heard)
    sf.write(wav, audio, sr, subtype="PCM_16")
    for w in windows:
        w["end"] = round(min(w["end"], len(audio) / sr), 4)
    add_frames(words, fps)
    t = {
        "audio": wav.name, "duration": round(len(audio) / sr, 4), "sample_rate": sr, "fps": fps,
        "frames": int(math.ceil(len(audio) / sr * fps)), "backend": backend, "speed": backend_speed(v, backend),
        "format": script.get("format"),
        "twist": twist, "match_ratio": round(ratio, 4), "lines": windows, "words": words, "tail": tail,
    }
    problems = verify(t, v)
    t["verified"] = not problems
    t["problems"] = problems
    (episode / "timings.json").write_text(json.dumps(t, indent=1), encoding="utf-8")
    return t


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode", help="episode folder holding script.json")
    ap.add_argument("--backend", choices=sorted(TTS), default=None)
    a = ap.parse_args(argv)
    t = run(Path(a.episode), a.backend)
    print(f"{Path(a.episode) / 'timings.json'}  [{t['backend']}, {t['duration']:.1f}s, {len(t['words'])} words, "
          f"{t['match_ratio']:.0%} matched, twist pause "
          f"{(t['twist']['end'] - t['twist']['start']) if t['twist'] else 0:.2f}s]")
    for p in t["problems"]:
        print("  PROBLEM:", p)
    return 0 if t["verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
