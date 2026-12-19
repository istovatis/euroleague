"""Our own sound effects for the Reels that have sound (mvp.py, shotchart.py, race.py, roundmap.py, crowds.py, specialists.py, playbook.py, teamstats.py, derby.py, lineup.py): everything is synthesized here, so no
music or clips from elsewhere. Mix(total) is a mono track; put() places a sound at a time in seconds; write() limits,
normalizes and saves it as a WAV for render_reel.record()."""
import wave

import numpy as np

RATE = 44100


class Mix:
    def __init__(self, total, seed=7):
        self.total = total
        self.rng = np.random.default_rng(seed)
        self.mix = np.zeros(int((total + 1) * RATE))

    def put(self, sound, at, gain=1.0):
        i = int(at * RATE)
        sound = sound[:len(self.mix) - i]
        self.mix[i:i + len(sound)] += gain * sound

    @staticmethod
    def t(n):
        return np.arange(n) / RATE

    @staticmethod
    def lowpass(x, width):  # a moving average: crude, but enough for noise colour
        return np.convolve(x, np.ones(width) / width, mode="same")

    def decay(self, n, tau):
        return np.exp(-self.t(n) / tau)

    def tone(self, f0, f1, dur, tau):
        n = int(dur * RATE)
        return np.sin(2 * np.pi * np.cumsum(np.linspace(f0, f1, n)) / RATE) * self.decay(n, tau)

    def noise(self, dur):
        return self.rng.uniform(-1, 1, int(dur * RATE))

    def snare(self, gain):
        x = self.noise(.09)
        return gain * (x - self.lowpass(x, 12)) * self.decay(len(x), .025)

    def knock(self, gain):
        return gain * (self.tone(220, 140, .12, .03) + .4 * self.lowpass(self.noise(.12), 3) * self.decay(int(.12 * RATE), .01))

    def swoosh(self, at, gain=.18, dur=.3):
        w = self.noise(dur)
        self.put(gain * self.lowpass(w, 3) * np.sin(np.linspace(0, np.pi, len(w))), at)

    def chord(self, at, gain=.12):
        for f in (261.6, 329.6, 392.0, 523.3):
            self.put(gain * self.tone(f, f, 1.6, .6), at)

    def write(self, out):
        mix = np.tanh(1.4 * self.mix)  # a soft limiter
        mix = mix[:int(self.total * RATE)] / max(1e-9, np.abs(mix).max()) * .89
        with wave.open(str(out), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes((mix * 32767).astype("<i2").tobytes())
        return out

    # --- trap kit (the owner's choice for the derby, 2026-12-10, and the Lineup of the week, 2026-12-18) ---------
    def env(self, n, a, tau):
        tt = self.t(n)
        return np.minimum(1, tt / a) * np.exp(-tt / tau)

    def b808(self, f, dur, slide_to=None, g=1.0):
        """A sub bass with a pitch drop on the attack (and an optional slide), saturated so phone speakers hear it."""
        n = int(dur * RATE)
        tt = self.t(n)
        f_t = f * (1 + 1.6 * np.exp(-tt / .03))
        if slide_to:
            f_t = f_t * (slide_to / f) ** np.clip((tt - dur * .55) / (dur * .35), 0, 1)
        x = np.tanh(2.6 * np.sin(2 * np.pi * np.cumsum(f_t) / RATE)) * self.env(n, .003, dur * .6)
        x[-200:] *= np.linspace(1, 0, 200)
        return g * x

    def kick(self, g=1.0):
        n = int(.22 * RATE)
        tt = self.t(n)
        x = np.sin(2 * np.pi * np.cumsum(55 + 140 * np.exp(-tt / .025)) / RATE) * np.exp(-tt / .07)
        return g * np.tanh(2 * x)

    def clap(self, g=1.0):
        n = int(.25 * RATE)
        x = self.noise(.25)
        x = x - self.lowpass(x, 6)
        e = np.zeros(n)
        for k, o in enumerate((0, .011, .022)):  # three hands, then the room
            i = int(o * RATE)
            e[i:] += (.8 if k < 2 else 1) * np.exp(-self.t(n - i) / (.012 if k < 2 else .09))
        return g * x * e

    def hat(self, g=1.0, open_=False):
        x = self.noise(.12 if open_ else .05)
        x = x - self.lowpass(x, 2)
        return g * x * np.exp(-self.t(len(x)) / (.045 if open_ else .012))

    def bell(self, f, dur=.5, g=1.0):
        """A dark pluck: a few harmonics, a fast decay."""
        n = int(dur * RATE)
        tt = self.t(n)
        x = sum(a * np.sin(2 * np.pi * f * h * tt) for h, a in ((1, 1), (2, .35), (3, .18), (4.2, .08)))
        return g * x * self.env(n, .004, .22)

    def pad(self, fs, dur, g=1.0):
        n = int(dur * RATE)
        tt = self.t(n)
        x = sum(np.sin(2 * np.pi * f * tt + .3 * np.sin(2 * np.pi * .7 * tt)) for f in fs)
        return g * x * np.minimum(1, tt / .4) * np.minimum(1, (dur - tt) / .4)

    def riser(self, dur, g=1.0):
        x = self.noise(dur)
        return g * (x - self.lowpass(x, 3)) * np.linspace(0, 1, len(x)) ** 2

    def horn(self, dur=1.1, g=1.0):
        n = int(dur * RATE)
        tt = self.t(n)
        x = sum(np.sign(np.sin(2 * np.pi * f * tt + 3 * np.sin(2 * np.pi * 5 * tt))) for f in (233, 294, 349))
        return g * self.lowpass(x, 8) * np.minimum(1, tt / .04) * np.minimum(1, (dur - tt) / .15)

    def roar(self, dur=3.0, g=1.0, tau=1.2):
        r = self.noise(dur)
        return g * self.lowpass(self.lowpass(r, 25), 12) * np.minimum(1, self.t(len(r)) / .1) * self.decay(len(r), tau)

    def trap_bar(self, t0, q, g=1.0, bass=None, motif=None, chord=None, hats=True, claps=True, kicks=(0, 7, 10)):
        """One bar of the groove at beat length q from t0: 808 notes [(16th, f, beats, slide_to)], kicks on 16ths,
        a clap on beat 3, 8th hats with 16th/32nd rolls, the bell motif in 8ths, a pad chord."""
        s16 = q / 4
        for k, f, beats, to in (bass or []):
            self.put(self.b808(f, beats * q, to, g=.9 * g), t0 + k * s16)
        for k in kicks:
            self.put(self.kick(.8 * g), t0 + k * s16)
        if claps:
            self.put(self.clap(.75 * g), t0 + 2 * q)
        if hats:
            for k in range(16):
                self.put(self.hat(.16 * g), t0 + k * s16)
                if k in (6, 7, 14, 15):
                    self.put(self.hat(.12 * g), t0 + k * s16 + s16 / 2)
            self.put(self.hat(.12 * g, True), t0 + 3 * q + s16 * 2)
        for k, f in enumerate(motif or []):
            self.put(self.bell(f, g=.12 * g), t0 + k * 2 * s16)
        if chord:
            self.put(self.pad(chord, 4 * q, .06 * g), t0)


# C minor, for the trap beats: bass notes, the bell motif (8ths: C5 Eb5 G5 Eb5 Ab5 G5 Eb5 D5) and two pad chords
C2, Eb2, F2, G2, Ab1, Bb1 = 65.41, 77.78, 87.31, 98.0, 51.91, 58.27
MOTIF = [523.3, 622.3, 784.0, 622.3, 830.6, 784.0, 622.3, 587.3]
CHORDS = ([130.8, 155.6, 196.0], [103.8, 130.8, 155.6])


class GFunk(Mix):
    """A West Coast (G-funk) kit, the owner's choice for the biggest crowds (2026-12-18): a laid-back swung groove,
    a rubbery synth bass that slides, Rhodes-style 9th chords with a slow tremolo, the high sine "whine" lead, a
    handclap on 2 and 4. Everything synthesized, like the rest of sfx.py."""
    SWING = .58   # the off-beat 16th lands at 58% of each 8th

    def step(self, t0, q, k):
        """The time of 16th k of a bar starting at t0 (beat q), swung."""
        pair, odd = divmod(k, 2)
        return t0 + pair * q / 2 + (self.SWING * q / 2 if odd else 0)

    def funk_bass(self, f, dur, slide_to=None, g=1.0):
        n = int(dur * RATE)
        tt = self.t(n)
        f_t = np.full(n, f)
        if slide_to:
            f_t = f * (slide_to / f) ** np.clip((tt - dur * .6) / (dur * .3), 0, 1)
        ph = 2 * np.pi * np.cumsum(f_t) / RATE
        x = sum(np.sin(h * ph) / h ** 1.3 for h in range(1, 7))      # a soft saw: warm, rubbery
        x = self.lowpass(x, 6) * self.env(n, .006, dur * .7)
        x[-200:] *= np.linspace(1, 0, 200)
        return g * np.tanh(1.8 * x)

    def rhodes(self, fs, dur, g=1.0):
        n = int(dur * RATE)
        tt = self.t(n)
        x = sum(np.sin(2 * np.pi * f * tt) + .25 * np.sin(2 * np.pi * f * 7 * tt) * np.exp(-tt / .05) for f in fs)
        return g * x * (1 + .25 * np.sin(2 * np.pi * 4.5 * tt)) * self.env(n, .01, dur * .55)

    def whine(self, notes, q, g=1.0):
        """The G-funk lead: one sine gliding between notes [(start beat, Hz)], with a lazy vibrato; returns a sound
        that starts at the first note."""
        last = notes[-1][0] + 2
        n = int(last * q * RATE)
        tt = self.t(n)
        beats = tt / q
        k = np.searchsorted([b for b, _ in notes], beats, side="right") - 1      # glide only near each note change
        starts = np.array([b for b, _ in notes])
        prev = np.array([notes[max(0, i - 1)][1] for i in range(len(notes))])
        cur = np.array([h for _, h in notes])
        a = np.clip((beats - starts[k]) / .18, 0, 1)
        f = prev[k] * (cur[k] / prev[k]) ** a
        f = f * (1 + .012 * np.sin(2 * np.pi * 5.5 * tt) * np.clip(tt / .5, 0, 1))
        x = np.sin(2 * np.pi * np.cumsum(f) / RATE) + .15 * np.sin(4 * np.pi * np.cumsum(f) / RATE)
        return g * x * np.minimum(1, tt / .08) * np.minimum(1, (tt[-1] - tt) / .3)

    VOWELS = {"i": (290, 2250, 2900), "e": (480, 1850, 2550), "ae": (650, 1700, 2500)}
    WORDS = {  # a word as its vowels over time: (fraction of the voice's length, vowel)
        "yeeei": [(0, "i"), (.12, "e"), (.75, "ae"), (1, "i")],
    }

    def voice(self, dur, f0, word, rise=1.25, breath=0.0):
        """One person shouting a word: a buzzing glottal source (a saw with pitch jitter and vibrato, a hoarse edge)
        whose pitch rises into the shout and falls off, shaped frame by frame by the word's moving vowel formants
        (overlap-add); `breath` seconds of an aspirated "h" before the voice."""
        n = int(dur * RATE)
        tt = self.t(n)
        contour = f0 * (1 + (rise - 1) * np.sin(np.pi * np.clip(tt / dur, 0, 1)) ** .5)
        jitter = 1 + .02 * np.convolve(self.rng.standard_normal(n), np.ones(441) / 441 ** .5, "same") / 2
        f = contour * jitter * (1 + .015 * np.sin(2 * np.pi * self.rng.uniform(4, 7) * tt))
        voiced = np.clip((tt - breath) / .03, 0, 1)
        src = (2 * ((np.cumsum(f) / RATE) % 1) - 1) * voiced + (.15 + .8 * (1 - voiced)) * self.rng.standard_normal(n)
        path = self.WORDS[word]
        fr = np.fft.rfftfreq(1024, 1 / RATE)
        win = np.hanning(1024)
        out = np.zeros(n + 1024)
        src = np.concatenate([src, np.zeros(1024)])
        for a in range(0, n, 512):  # 1024-sample frames, half overlapping: the formants follow the word
            x = a / max(1, n)
            k = max(i for i, (p_, _) in enumerate(path) if p_ <= x) if x > 0 else 0
            p0, v0 = path[k]
            p1, v1 = path[min(k + 1, len(path) - 1)]
            w = 0 if p1 == p0 else (x - p0) / (p1 - p0)
            F = [(1 - w) * c0 + w * c1 for c0, c1 in zip(self.VOWELS[v0], self.VOWELS[v1])]
            shape = (np.exp(-((fr - F[0]) / 110) ** 2) + .8 * np.exp(-((fr - F[1]) / 160) ** 2)
                     + .3 * np.exp(-((fr - F[2]) / 220) ** 2))
            out[a:a + 1024] += np.fft.irfft(np.fft.rfft(src[a:a + 1024] * win) * shape, 1024)
        out = out[:n]
        env = np.minimum(1, tt / .03) * np.minimum(1, (dur - tt) / (.35 * dur))
        return out / (np.abs(out).max() + 1e-9) * env

    def pitch(self):
        return self.rng.uniform(130, 240) if self.rng.random() < .55 else self.rng.uniform(240, 430)

    def yeeei(self, dur, g=1.0, voices=36, spread=.3):
        """A crowd's long "yeeei!": many voices, lower and higher, rising into it within `spread` seconds of each
        other, each its own length."""
        n = int(dur * RATE)
        out = np.zeros(n)
        for _ in range(voices):
            start = self.rng.uniform(0, spread)
            v = self.voice(self.rng.uniform(1.0, dur - start), self.pitch(), "yeeei", rise=self.rng.uniform(1.2, 1.5))
            i = int(start * RATE)
            out[i:i + len(v)] += v[:n - i] * self.rng.uniform(.5, 1)
        tt = self.t(n)
        return g * out / (np.abs(out).max() + 1e-9) * np.minimum(1, (dur - tt) / (.45 * dur))

    def gfunk_bar(self, t0, q, g=1.0, root=98.0, chord=None, fill=False):
        """One bar of the groove: kick on 1, the and of 2, 3-and; snare and clap on 2 and 4; swung 8th hats with an
        open hat on the and of 4; the bass bouncing on the root and its octave; a Rhodes chord on 1 and the and of 2."""
        at = lambda k: self.step(t0, q, k)
        for k in (0, 6, 10):
            self.put(self.kick(.75 * g), at(k))
        for k in (4, 12):
            self.put(self.snare(.5 * g), at(k))
            self.put(self.clap(.55 * g), at(k) + .004)
        for k in range(0, 16, 2):
            self.put(self.hat(.13 * g), at(k))
        for k in (3, 11):
            self.put(self.hat(.07 * g), at(k))
        self.put(self.hat(.1 * g, True), at(14))
        for k, mul, dur, to in ((0, 1, 1.4, None), (6, 1, .5, None), (7, 2, .4, None), (10, 1, .9, None),
                                (14, 1.5, .5, 2 if fill else None)):
            self.put(self.funk_bass(root * mul, dur * q, root * (to or mul) if to else None, g=.55 * g), at(k))
        if chord:
            self.put(self.rhodes(chord, 1.6 * q, .07 * g), at(0))
            self.put(self.rhodes(chord, 1.2 * q, .05 * g), at(6))


# G minor for the G-funk: roots and 9th chords (Gm9, Cm9)
G1, C2_ = 49.0, 65.41
GM9 = [196.0, 233.1, 293.7, 349.2, 440.0]
CM9 = [261.6, 311.1, 392.0, 466.2, 587.3]


class Broadcast(GFunk):
    """A big TV sports theme of our own (the owner's choice for the comeback, 2026-12-19): synthesized brass with a
    bright attack, timpani, a crash cymbal, strings and a driving rock beat. An original melody, nothing copied."""

    def brass(self, f, dur, g=1.0):
        """A brass note: harmonics that brighten on the attack (the "blat") and mellow as it holds, a slight vibrato,
        two voices a few cents apart for a section's width."""
        n = int(dur * RATE)
        tt = self.t(n)
        bright = 3 + 9 * np.exp(-tt / .08) + 3 * np.minimum(1, tt / .3)
        out = np.zeros(n)
        for det in (.997, 1.003):
            ph = 2 * np.pi * f * det * np.cumsum(1 + .006 * np.sin(2 * np.pi * 5.5 * tt) * np.minimum(1, tt / .3)) / RATE
            for h in range(1, 12):
                out += np.sin(h * ph) * np.exp(-h / bright) / h ** .6
        env = np.minimum(1, tt / .025) * (1 - .25 * (1 - np.exp(-tt / .15))) * np.minimum(1, (dur - tt) / .06)
        return g * out / 6 * env

    def brass_chord(self, fs, dur, g=1.0):
        return sum(self.brass(f, dur, g / len(fs) ** .5) for f in fs)

    def timpani(self, f, dur=1.2, g=1.0):
        n = int(dur * RATE)
        tt = self.t(n)
        x = sum(a * np.sin(2 * np.pi * f * k * (1 + .02 * np.exp(-tt / .05)) * tt) for k, a in ((1, 1), (1.5, .5), (1.98, .3)))
        x += .4 * self.lowpass(self.noise(dur), 8) * np.exp(-tt / .02)
        return g * x * np.exp(-tt / (.35 * dur))

    def roll(self, f, dur, g=1.0):
        """A timpani roll that swells from nothing."""
        n = int(dur * RATE)
        out = np.zeros(n + int(.6 * RATE))
        k = 0
        while k * .055 < dur:
            hit = self.timpani(f, .6, .25 + .75 * (k * .055 / dur) ** 1.6)
            i = int(k * .055 * RATE)
            out[i:i + len(hit)] += hit
            k += 1
        return g * out / (np.abs(out).max() + 1e-9)

    def crash(self, g=1.0, dur=2.2):
        x = self.noise(dur)
        x = x - self.lowpass(x, 3)
        return g * x * np.exp(-self.t(len(x)) / (dur * .35))

    def strings(self, fs, dur, g=1.0):
        n = int(dur * RATE)
        tt = self.t(n)
        x = sum(np.sin(2 * np.pi * f * d * tt) + .3 * np.sin(4 * np.pi * f * d * tt) for f in fs for d in (.996, 1.004))
        return g * x / len(fs) * np.minimum(1, tt / .35) * np.minimum(1, (dur - tt) / .35)

    def rock_bar(self, t0, q, g=1.0, root=73.42):
        """A driving bar: kick on 1 and 3 (and the and of 3), snare on 2 and 4, 8th hats, the bass in 8ths."""
        for k, w in ((0, 1), (2, 1), (2.5, .7)):
            self.put(self.kick(.8 * g * w), t0 + k * q)
        for k in (1, 3):
            self.put(self.snare(.55 * g), t0 + k * q)
            self.put(self.clap(.25 * g), t0 + k * q)
        for k in range(8):
            self.put(self.hat(.1 * g), t0 + k * q / 2)
        for k in range(8):
            self.put(self.funk_bass(root * (2 if k in (3, 7) else 1), q * .45, g=.4 * g), t0 + k * q / 2)


# D major for the broadcast theme
D = {"A3": 220.0, "B3": 246.9, "D4": 293.7, "E4": 329.6, "F#4": 370.0, "G4": 392.0, "A4": 440.0, "B4": 493.9,
     "C#5": 554.4, "D5": 587.3, "E5": 659.3, "F#5": 740.0, "G5": 784.0, "A5": 880.0, "Bb4": 466.2, "F4": 349.2}
# our own theme: (beat, note, beats long), two phrases of two bars
THEME = [(0, "A4", .75), (.75, "D5", .25), (1, "E5", 1), (2, "F#5", 1.5), (3.5, "E5", .5),
         (4, "D5", .75), (4.75, "B4", .25), (5, "A4", 1), (6, "D5", 2),
         (8, "A4", .75), (8.75, "D5", .25), (9, "E5", 1), (10, "F#5", 1), (11, "G5", .5), (11.5, "F#5", .5),
         (12, "A5", 3)]
