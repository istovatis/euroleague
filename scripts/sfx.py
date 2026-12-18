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
