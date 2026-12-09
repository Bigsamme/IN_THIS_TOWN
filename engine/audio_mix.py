"""Sound design + mix: voice.wav + plan.json -> mix.wav (48 kHz stereo). Pure Python (numpy/scipy + ffmpeg decode).

Layers, quietest to loudest:
  * ambience bed  synthesized per set (crickets + distant traffic, night wind, town hum, a shop's fluorescent
                  buzz), never silent air; built as a seamless loop so the end flows into t = 0
  * music         sits BED_BELOW_PEAK_DB (-26) under the speech peak, side-chained a further DUCK_DB (-7) inside
                  every spoken word window (timings.json words, not an envelope guess), swells SWELL_DB (+4) only
                  in deliberate pauses (>= PAUSE_S between words); drops out for the pre-twist pause and comes
                  back on the hit; tail crossfaded onto its own start
  * SFX           kept brief (<= SFX_MAX_S, faded), on action beats and in pauses; inside a word they sit 6 dB down
  * foley         surface-aware footsteps (wet streets splash), cloth on big moves, the can's drop, fumbles
  * stingers      whoosh on whip-pans, poof + squeaks on rule events, a riser through the twist pause into a boom
                  on the hit; placed in word gaps by the director (booms may sit on a word: they land the hit)
  * voice         untouched, peaks at -1 dBFS

    python -m engine.audio_mix episodes/<slug>
"""
from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parent.parent
SFX = ROOT / "assets" / "audio" / "sfx"
MUSIC = ROOT / "assets" / "audio" / "music"
SR = 48000

# kind -> (file glob under assets/audio/sfx, gain dB); a list picks round-robin for variety
SFX_FILES = {
    "step_hard": ("**/footstep0*.ogg", -4.0),
    "step_wet": ("**/footstep0*.ogg", -4.0),          # + a splash layer below
    "cloth": ("**/cloth[1-4].ogg", 0.0),
    "fumble": ("**/clothBelt*.ogg", 0.0),
    "drop": ("**/metal_0[1-4].ogg", -2.0),
    "whoosh": ("**/swish-*.wav", -3.0),
    "boom": ("stingers/boom.*", 0.0),
    "rise": ("stingers/rise.*", -6.0),
    "sparkle": ("stingers/sparkle.*", -8.0),
    "ding": ("stingers/ding.*", -6.0),
    "splash": ("**/splash_0*.ogg", -14.0),
    "zap": ("**/synth_laser_0[1-4].ogg", -6.0),           # lightning bolts (retro_synth, CC0)
    "crackle": ("**/synth_misc_0[1-3].ogg", -8.0),        # electricity skittering over water
    "explode": ("**/retro_explosion_0[1-3].ogg", -4.0),   # the tray
    "thud": ("**/hit_0[1-4].ogg", -2.0),                  # bodies and benches landing
    "freeze": ("**/glass_0[1-3].ogg", -8.0),              # ice spreading
    "power_up": ("**/power_up_0[1-3].ogg", -10.0),        # a power charging / showing off
}
MUSIC_UNDER_VOICE_DB = -22.0      # legacy envelope ducking (used only when there are no word timings)
MUSIC_GAP_DB = -16.0
AMBIENCE_DB = -30.0
BED_BELOW_PEAK_DB = -26.0         # music bed peak under the speech peak, between words (spec: -24..-28)
AMB_BELOW_PEAK_DB = -28.0         # ambience bed peak under the speech peak, between words
DUCK_DB = -7.0                    # extra side-chain duck inside word windows (spec: -6..-8)
SWELL_DB = 4.0                    # the bed rises only in deliberate pauses
PAUSE_S = 0.45                    # a gap between words this long is a deliberate pause
SFX_MAX_S = 1.2                   # one-shots are cut to this (risers and booms excepted) and faded
LONG_SFX = {"rise": 99.0, "boom": 2.2}


# ----------------------------------------------------------------------------- io
def decode(path, sr=SR) -> np.ndarray:
    """Any audio file -> mono float32 at sr (ffmpeg)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def write_wav(path, stereo: np.ndarray, sr=SR):
    import soundfile as sf
    sf.write(str(path), stereo.astype(np.float32), sr, subtype="PCM_24")


def db(x):
    return 10 ** (x / 20)


_cache: dict = {}


def sfx_clip(kind: str, k: int = 0) -> np.ndarray | None:
    pat, gain = SFX_FILES.get(kind, (None, 0))
    if pat is None:
        return None
    files = sorted(f for f in SFX.glob(pat) if f.suffix.lower() in (".wav", ".ogg", ".mp3", ".flac"))
    if not files:
        return None
    f = files[k % len(files)]
    if f not in _cache:
        a = decode(f)
        _cache[f] = a / (np.abs(a).max() + 1e-9)
    return _cache[f] * db(gain)


# ----------------------------------------------------------------------------- synthesis
def _filt(x, kind, f, order=2):
    sos = butter(order, f, btype=kind, fs=SR, output="sos")
    return sosfilt(sos, x)


def pink(n, rng):
    w = rng.standard_normal(n)
    f = np.fft.rfft(w)
    f /= np.sqrt(np.maximum(1, np.arange(len(f))))
    p = np.fft.irfft(f, n)
    return p / (np.abs(p).max() + 1e-9)


def crickets(n, rng, rate=2.6):
    out = np.zeros(n)
    t = 0.0
    while t < n / SR:
        f0 = rng.uniform(4200, 5200)
        for k in range(rng.integers(2, 5)):                     # a chirp is 2-4 pulses
            s = int((t + k * 0.045) * SR)
            m = int(0.028 * SR)
            if s + m >= n:
                break
            tt = np.arange(m) / SR
            out[s:s + m] += np.sin(2 * np.pi * f0 * tt) * np.sin(np.pi * tt / tt[-1]) ** 2
        t += rng.exponential(1 / rate)
    return out * 0.25


def light_curve(light_events: list, n: int) -> np.ndarray | None:
    """Per-sample practical-light level (creature_verbs.light_level, the renderer's own curve), or None."""
    if not light_events:
        return None
    from engine.creature_verbs import light_level
    ctl = np.arange(0, n / SR + 0.01, 1.0 / 240.0)              # 240 Hz control rate: the stutter's 14 Hz steps
    lv = np.array([light_level(light_events, float(t)) for t in ctl])
    return np.interp(np.arange(n) / SR, ctl, lv)


def ambience(kind: str, dur: float, seed=0, light_events=None) -> np.ndarray:
    """A seamless-looping bed: the last second is crossfaded onto the first. A shop's fluorescent buzz follows
    plan["light_events"] (it stutters with the flicker and dies on the word); the freezer compressors hold."""
    rng = np.random.default_rng(seed)
    n = int((dur + 1.0) * SR)
    if kind == "night_wind":
        wind = _filt(pink(n, rng), "bandpass", [180, 900])
        lfo = 0.55 + 0.45 * np.sin(2 * np.pi * np.arange(n) / SR * 0.11 + rng.uniform(0, 6))
        bed = wind * lfo + 0.35 * crickets(n, rng, 1.2)
    elif kind == "suburb_evening":
        traffic = _filt(pink(n, rng), "lowpass", 260) * 0.8
        bed = traffic + 0.6 * crickets(n, rng, 3.0)
    elif kind == "store_hum":                                  # fluorescent buzz + freezer compressors
        tt = np.arange(n) / SR
        buzz = sum(0.5 / k * np.sin(2 * np.pi * 120 * k * tt + k) for k in (1, 2, 3, 5))
        buzz *= 0.06 * (0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * tt))
        lc = light_curve(light_events, n)
        if lc is not None:
            buzz *= lc ** 1.5
        bed = _filt(pink(n, rng), "lowpass", 180) * 0.7 + buzz
    else:                                                      # town_hum
        hum = _filt(pink(n, rng), "lowpass", 400) + 0.08 * np.sin(2 * np.pi * 60 * np.arange(n) / SR)
        bed = hum
    bed /= np.abs(bed).max() + 1e-9
    m = SR                                                     # loop: fade the extra second onto the start
    out = bed[:n - m].copy()
    fade = np.sin(np.linspace(0, np.pi / 2, m)) ** 2
    out[:m] = out[:m] * fade + bed[n - m:] * (1 - fade)
    return out * db(AMBIENCE_DB)


def poof(rng) -> np.ndarray:
    m = int(0.22 * SR)
    t = np.arange(m) / SR
    noise = _filt(rng.standard_normal(m), "bandpass", [300, 2400]) * np.exp(-t * 22)
    thump = np.sin(2 * np.pi * (140 - 260 * t) * t) * np.exp(-t * 30)
    x = noise * 0.7 + thump
    return x / (np.abs(x).max() + 1e-9) * db(-6)


def breaker(rng) -> np.ndarray:
    """The tubes dying: a relay click, a low clunk and a short electrical tick-out."""
    m = int(0.5 * SR)
    t = np.arange(m) / SR
    click = _filt(rng.standard_normal(m), "highpass", 2500) * np.exp(-t * 180)
    clunk = np.sin(2 * np.pi * (95 - 40 * t) * t) * np.exp(-t * 14)
    tick = _filt(rng.standard_normal(m), "bandpass", [900, 4000]) * (np.sin(2 * np.pi * 31 * t) > 0.6) * \
        np.exp(-t * 9) * 0.25
    x = click * 0.6 + clunk + tick
    return x / (np.abs(x).max() + 1e-9) * db(-8)


def squeak(rng) -> np.ndarray:
    m = int(rng.uniform(0.07, 0.12) * SR)
    t = np.arange(m) / SR
    f = rng.uniform(2600, 3400) + 900 * np.sin(np.pi * t / t[-1])
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * np.sin(np.pi * t / t[-1]) ** 1.5
    return x * db(-16)


# ----------------------------------------------------------------------------- mixing
def place(bus, clip, t, gain_db=0.0, pan=0.0):
    if clip is None:
        return
    s = int(round(t * SR))
    if s >= bus.shape[0]:
        return
    if s < 0:
        clip, s = clip[-s:], 0
    e = min(bus.shape[0], s + len(clip))
    g = db(gain_db)
    l, r = math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)
    bus[s:e, 0] += clip[:e - s] * g * l * math.sqrt(2)
    bus[s:e, 1] += clip[:e - s] * g * r * math.sqrt(2)


def envelope(x, attack=0.05, release=0.3):
    """Smoothed |x| (one-pole attack/release), per sample."""
    a = np.abs(x)
    hop = 240
    frames = a[: len(a) // hop * hop].reshape(-1, hop).max(axis=1)
    out = np.zeros_like(frames)
    ka, kr = math.exp(-hop / (attack * SR)), math.exp(-hop / (release * SR))
    v = 0.0
    for i, f in enumerate(frames):
        k = ka if f > v else kr
        v = k * v + (1 - k) * f
        out[i] = v
    env = np.repeat(out, hop)
    return np.pad(env, (0, len(x) - len(env)), mode="edge")


def word_masks(words: list[dict], n: int, twist: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(speech, pause) per-sample masks from the aligned words: speech = inside a word window (+140 ms before,
    +120 ms after, so consonants and releases are covered); pause = a gap between words of >= PAUSE_S that is
    not the twist pause (that one is silence, handled separately)."""
    speech = np.zeros(n, bool)
    pause = np.zeros(n, bool)
    for w in words:
        a, b = max(0, int((w["start"] - 0.14) * SR)), min(n, int((w["end"] + 0.12) * SR))   # look-ahead
        speech[a:b] = True
    for w0, w1 in zip(words, words[1:]):
        g0, g1 = w0["end"] + 0.12, w1["start"] - 0.14
        if g1 - g0 >= PAUSE_S - 0.18 and not (twist and g0 <= twist["end"] and g1 >= twist["start"]):
            pause[int(g0 * SR):int(g1 * SR)] = True
    return speech, pause


def bed_gain(speech: np.ndarray, pause: np.ndarray, duck_db=DUCK_DB, swell_db=SWELL_DB) -> np.ndarray:
    """Linear gain: 0 dB between words, duck_db inside words, +swell_db in deliberate pauses; 80 ms attack and
    250 ms release so the bed never pumps."""
    g = np.where(speech, duck_db, np.where(pause, swell_db, 0.0)).astype(np.float64)
    hop = 240
    m = len(g) // hop
    frames = g[:m * hop].reshape(m, hop).min(axis=1) if m else g
    out = np.empty_like(frames)
    ka, kr = math.exp(-hop / (0.08 * SR)), math.exp(-hop / (0.25 * SR))
    v = 0.0
    for i, f in enumerate(frames):
        k = ka if f < v else kr                               # ducking (going down) is the fast edge
        v = k * v + (1 - k) * f
        out[i] = v
    env = np.repeat(out, hop)
    env = np.pad(env, (0, len(g) - len(env)), mode="edge")
    return 10 ** (env / 20)


def _loop_to(m: np.ndarray, n: int) -> np.ndarray:
    xf = int(0.6 * SR)
    need = n + xf
    if len(m) < need:
        m = np.tile(m, need // len(m) + 1)
    m = m[:need].copy()
    fade = np.sin(np.linspace(0, np.pi / 2, xf)) ** 2           # loop: the tail becomes the head
    m[n - xf:n] = m[n - xf:n] * (1 - fade) + m[:xf] * fade
    return m[:n]


def music_bed(name: str, dur: float, voice: np.ndarray, twist: dict | None, hits: list,
              words: list | None = None) -> np.ndarray:
    f = next(iter(sorted(MUSIC.glob(name + ".*"))), None)
    f = f if f and f.suffix != ".json" else next((p for p in MUSIC.glob(name + ".*") if p.suffix != ".json"), None)
    n = len(voice)
    if f is None:
        return np.zeros(n)
    m = decode(f)
    m /= np.abs(m).max() + 1e-9
    m = _loop_to(m, n)
    if words:                                                  # level its loud parts (90th pct), not one transient
        m /= np.percentile(np.abs(m), 90) + 1e-9
    if words:                                                  # word-window side chain, levels vs the speech peak
        speech, pause = word_masks(words, n, twist)
        peak = float(np.abs(voice).max()) or 1.0
        g = peak * db(BED_BELOW_PEAK_DB) * bed_gain(speech, pause)
    else:
        speech = envelope(voice) > 0.02
        gain_db = np.where(speech, MUSIC_UNDER_VOICE_DB, MUSIC_GAP_DB).astype(np.float64)
        k = int(0.08 * SR)                                     # smooth the ducking (80 ms)
        gain_db = np.convolve(gain_db, np.ones(k) / k, mode="same")
        g = 10 ** (gain_db / 20)
    if twist:                                                  # silence before the twist, slam back on the hit
        s, e = int(twist["start"] * SR), int(twist["end"] * SR)
        ramp = int(0.15 * SR)
        g[s:e] *= 0.03
        g[max(0, s - ramp):s] *= np.linspace(1, 0.03, min(ramp, s))
    return m * g


def brief(clip: np.ndarray | None, kind: str) -> np.ndarray | None:
    """One-shots stay short: cut to SFX_MAX_S (LONG_SFX for risers / booms) with a 60 ms fade."""
    if clip is None:
        return None
    if kind.startswith("step_"):
        return clip
    mx = int(LONG_SFX.get(kind, SFX_MAX_S) * SR)
    if len(clip) <= mx:
        return clip
    out = clip[:mx].copy()
    f = int(0.06 * SR)
    out[-f:] *= np.linspace(1, 0, f)
    return out


def level_report(n: int, words: list, twist: dict | None) -> dict:
    """Bed level vs the speech peak, in dB, from the applied side chain: the bed's loud parts (90th percentile)
    sit at BED_BELOW_PEAK_DB by construction, plus the median gain inside words, in true gaps (>= 0.35 s from any
    word) and in deliberate pauses."""
    sp, pause = word_masks(words, n, twist)
    g = 20 * np.log10(bed_gain(sp, pause) + 1e-12)
    inw = np.zeros(n, bool)
    far = np.ones(n, bool)
    for w in words:
        inw[max(0, int(w["start"] * SR)):min(n, int(w["end"] * SR))] = True
        far[max(0, int((w["start"] - 0.35) * SR)):min(n, int((w["end"] + 0.35) * SR))] = False
    if twist:
        far[int(twist["start"] * SR):int(twist["end"] * SR)] = False

    def lvl(mask):
        return round(BED_BELOW_PEAK_DB + float(np.median(g[mask])), 1) if mask.sum() > 0.2 * SR else None
    return {"bed_between_words_db": lvl(far) if lvl(far) is not None else BED_BELOW_PEAK_DB,
            "bed_under_words_db": lvl(inw), "bed_in_pauses_db": lvl(pause)}


def mix(ep: Path) -> dict:
    plan = json.loads((ep / "plan.json").read_text())
    tim = json.loads((ep / "timings.json").read_text())
    voice = decode(ep / "voice.wav")
    voice = voice[:int(round(plan["duration"] * SR))]          # the plan's tightened end (no dead tail)
    fo = int(0.06 * SR)
    voice[-fo:] *= np.linspace(1.0, 0.0, fo)
    n = len(voice)
    dur = n / SR
    rng = np.random.default_rng(7)
    bus = np.zeros((n, 2))
    twist = tim.get("twist")
    words = tim.get("words") or []
    amb = ambience(plan["ambience"], dur, light_events=plan.get("light_events"))[:n]
    if words:                                                  # same side chain, ambience 2 dB further down
        sp, pa = word_masks(words, n, twist)
        amb = amb / (np.percentile(np.abs(amb), 90) + 1e-9) * (float(np.abs(voice).max()) * db(AMB_BELOW_PEAK_DB)) * \
            bed_gain(sp, pa, duck_db=-6.0, swell_db=2.0)
    bus[:, 0] += amb
    bus[:, 1] += np.roll(amb, int(0.013 * SR))                 # decorrelated stereo bed
    hits = [e["t"] for e in plan["sfx"] if e["kind"] == "boom"]
    mus = music_bed(plan["music"], dur, voice, twist, hits, words)
    bus += mus[:, None]
    levels = level_report(n, words, twist) if words else {}
    in_word = [(w["start"] - 0.03, w["end"]) for w in words]
    counts: dict = {}
    placed = []
    for e in plan["sfx"]:
        kind, t, gdb = e["kind"], e["t"], e.get("gain_db", 0.0)
        k = counts.get(kind, 0)
        counts[kind] = k + 1
        pan = random.Random(f"{kind}{k}").uniform(-0.35, 0.35)
        if kind != "boom" and not kind.startswith("step_") and any(a <= t < b for a, b in in_word):
            gdb -= 6.0                                         # an SFX under a word must not mask it
        if kind == "breaker":
            place(bus, breaker(rng), t, gdb, pan * 0.3)
        elif kind == "poof":
            place(bus, poof(rng), t, gdb, pan)
            place(bus, sfx_clip("sparkle"), t + 0.02, gdb - 4, -pan)
            if plan.get("rule_prop") == "mouse":
                for j in range(3):
                    place(bus, squeak(rng), t + 0.25 + 0.18 * j, gdb, pan)
        elif kind.startswith("step_"):
            place(bus, sfx_clip(kind, k), t, gdb, pan)
            if kind == "step_wet":
                place(bus, sfx_clip("splash", k), t + 0.01, gdb, pan)
        else:
            place(bus, brief(sfx_clip(kind, k), kind), t, gdb, pan)
        placed.append({"t": t, "kind": kind})
    if twist:                                                  # riser through the pause, ending on the hit
        r = sfx_clip("rise")
        if r is not None:
            pause = twist["end"] - twist["start"]
            r = r[-int(pause * SR):] if len(r) > pause * SR else r
            place(bus, r, twist["end"] - len(r) / SR, 0)
    # voice on top, centred
    bus[:, 0] += voice
    bus[:, 1] += voice
    peak = np.abs(bus).max()
    if peak > db(-1):
        bus *= db(-1) / peak
    write_wav(ep / "mix.wav", bus)
    report = {"duration": round(dur, 3), "peak_dbfs": round(20 * math.log10(np.abs(bus).max() + 1e-9), 2),
              "sfx": counts, "ambience": plan["ambience"], "music": plan["music"], "levels": levels,
              "seam_db": round(20 * math.log10(np.abs(bus[-int(0.05 * SR):]).mean() /
                                               (np.abs(bus[:int(0.05 * SR)]).mean() + 1e-9) + 1e-9), 2)}
    (ep / "mix_report.json").write_text(json.dumps(report, indent=1))
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode")
    a = ap.parse_args(argv)
    r = mix(Path(a.episode))
    print(json.dumps(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
