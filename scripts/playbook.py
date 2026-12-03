#!/usr/bin/env python3
"""The Playbook: one basketball system per Reel (pick and roll, horns, Spain pick and roll, …), seen from above.

The first frame already shows the play's name, a one-line idea and the five players in their formation with their
defenders (the preview). Then the play runs step by step on our half court: offense as numbered lime discs, defense
as rings, the ball; every movement leaves its trail as it happens (a zigzag for a dribble, a T for a screen, an arrow
for a cut, a dashed line for a pass), with a caption per step. Then the whole play is held, then "Why it works" and
"How it's stopped" (pros and cons), then the brand outro. With our own synthesized sound (sfx.py).

  python3 scripts/render_reel.py playbook/01-pick-and-roll en     # cards/en/reel.mp4 (render_reel.py dispatches here)
  python3 scripts/playbook.py frame playbook/01-pick-and-roll en 0 # a still at <seconds> -> cards/en/frame-<s>.png

play.json (coordinates in cm from the basket: x across, -750 to 750; y towards half court, the baseline is -157.5):
  "start":  {"1": [x, y], …, "x1": [x, y], …}     offense "1"-"5", defense "x1"-"x5" (optional)
  "ball":   "1"
  "steps":  [{"dur": ms, "actions": [
      {"type": "screen"|"dribble"|"cut"|"slide", "who": "5", "path": [[x, y], …], "at": ms, "dur": ms},
      {"type": "pass", "from": "1", "to": "5", "at": ms, "dur": ms},
      {"type": "shot", "who": "5", "at": ms, "dur": ms, "pts": 2}]}]
     slide = moves without a trail (defenders); a path starts where the player stands.
  "en"/"el": {"kicker", "name", "idea", "steps": [[label, text], …], "pros": [...], "cons": [...]}  (`*accent*` allowed)
"""
import html
import json
import math
import pathlib
import re
import sys

from brand_mark import centre_disc
from render_brand import parquet
from render_cards import BRAND, FONTS, ROOT
from shotchart import BASELINE, MID, S, court

INTRO, WHOLE, CARD = 1.9, 1.7, 4.4  # seconds: the formation before step 1, the whole play held, each pros/cons card
STEP_DUR, MOVE_AT, MOVE_DUR = 2300, 250, 1200
PROS = {"en": "Why it works", "el": "Γιατί πετυχαίνει"}
CONS = {"en": "How it's stopped", "el": "Πώς σταματά"}
WHOLE_LABEL = {"en": "The whole play", "el": "Όλο το σύστημα"}
LEGEND = {"en": "Offense · Defense", "el": "Επίθεση · Άμυνα"}
BASKET = (0, 0)


def px(p):
    return MID + p[0] * S, BASELINE + (157.5 + p[1]) * S


def ease(p):
    return 4 * p ** 3 if p < .5 else 1 - (-2 * p + 2) ** 3 / 2


def along(points, f):
    """The point at fraction f of a polyline's length."""
    segs = [math.dist(a, b) for a, b in zip(points, points[1:])]
    total, d = sum(segs) or 1, f * (sum(segs) or 1)
    for (a, b), s in zip(zip(points, points[1:]), segs):
        if d <= s and s:
            k = d / s
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
        d -= s
    return points[-1]


def zigzag(points, amp=9, wave=34):
    """A dribble's trail: the path with a zigzag along it (in px)."""
    segs = [math.dist(a, b) for a, b in zip(points, points[1:])]
    n = max(2, int(sum(segs) / wave * 2))
    out = []
    for i in range(n + 1):
        f = i / n
        x, y = along(points, f)
        x2, y2 = along(points, min(1, f + .01))
        x1, y1 = along(points, max(0, f - .01))
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1
        side = 0 if i in (0, n) or i >= n - 2 else (amp if i % 2 else -amp)
        out.append((x - dy / ln * side, y + dx / ln * side))
    return out


class Play:
    """Turns play.json into timed keyframes (ms, px) for every player and the ball, trails and the sound's cues."""

    def __init__(self, d):
        self.keys = {k: [[0, *px(v)]] for k, v in d["start"].items()}
        self.trails, self.passes, self.cues, self.steps, self.shots = [], [], [], [], []
        self.holder = [(0, d["ball"])]
        t = INTRO * 1000
        for st in d["steps"]:
            self.steps.append((t, st.get("dur", STEP_DUR)))
            for a in st["actions"]:
                self.action(a, t)
            t += st.get("dur", STEP_DUR)
        self.end = t
        for k in self.keys.values():
            k.sort(key=lambda r: r[0])

    def pos(self, who, t):
        k = self.keys[who]
        if t <= k[0][0]:
            return k[0][1:]
        for a, b in zip(k, k[1:]):
            if a[0] <= t <= b[0]:
                f = (t - a[0]) / ((b[0] - a[0]) or 1)
                return [a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]
        return k[-1][1:]

    def action(self, a, t0):
        kind, at = a["type"], t0 + a.get("at", MOVE_AT)
        dur = a.get("dur", {"pass": 420, "shot": 520}.get(kind, MOVE_DUR))
        if kind in ("screen", "dribble", "cut", "slide"):
            who = a["who"]
            here = self.pos(who, at)
            pts = [here] + [list(px(p)) for p in a["path"]]
            self.keys[who].append([at, *here])
            for i in range(1, 25):
                self.keys[who].append([at + dur * i / 24, *along(pts, ease(i / 24))])
            if kind != "slide":
                self.trails.append({"kind": kind, "pts": pts, "t0": at, "t1": at + dur})
            self.cues.append((kind, at, at + dur))
        elif kind == "pass":
            self.holder.append((at, ("pass", a["from"], a["to"], at, at + dur)))
            self.holder.append((at + dur, a["to"]))
            self.passes.append({"from": a["from"], "to": a["to"], "t0": at, "t1": at + dur})
            self.cues.append(("pass", at, at + dur))
        elif kind == "shot":
            self.holder.append((at, ("shot", a["who"], at, at + dur)))
            self.holder.append((at + dur, None))
            self.shots.append({"t": at + dur, "pts": a.get("pts", 2)})
            self.cues.append(("shot", at, at + dur))

    def ball(self, t):
        h = [v for s, v in self.holder if s <= t][-1]
        if h is None:
            return None
        if isinstance(h, str):
            x, y = self.pos(h, t)
            return [x + 24, y + 20]
        if h[0] == "pass":
            _, a, b, t0, t1 = h
            f = (t - t0) / (t1 - t0)
            (x1, y1), (x2, y2) = self.pos(a, t0), self.pos(b, t1)
            return [x1 + (x2 - x1) * f + 24, y1 + (y2 - y1) * f + 20 - 40 * math.sin(math.pi * f)]
        _, a, t0, t1 = h
        f = ease((t - t0) / (t1 - t0))
        (x1, y1), (x2, y2) = self.pos(a, t0), px(BASKET)
        return [x1 + (x2 - x1) * f, y1 + (y2 - y1) * f - 110 * math.sin(math.pi * f)]


def rich(text):
    t = html.escape(text).replace("\n", "<br>")
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", t)


def arrowhead(pts, size=26):
    (x1, y1), (x2, y2) = pts[-2], pts[-1]
    a = math.atan2(y2 - y1, x2 - x1)
    p = lambda r, da: (x2 + r * math.cos(a + da), y2 + r * math.sin(a + da))
    tip, l, r = p(6, 0), p(-size, .45), p(-size, -.45)
    return f"{tip[0]:.1f},{tip[1]:.1f} {l[0]:.1f},{l[1]:.1f} {r[0]:.1f},{r[1]:.1f}"


def timing(d):
    play = Play(d)
    whole_at = play.end
    pros_at = whole_at + WHOLE * 1000
    cons_at = pros_at + CARD * 1000
    outro_at = cons_at + CARD * 1000
    import render_reel
    return play, whole_at, pros_at, cons_at, outro_at, outro_at / 1000 + render_reel.OUTRO


def reel_document(folder, lang):
    import render_reel
    C = BRAND["colors"]
    d = json.loads((folder / "play.json").read_text())
    loc = d[lang]
    play, whole_at, pros_at, cons_at, outro_at, total = timing(d)
    a = C["accent"]

    svg = []
    for i, tr in enumerate(play.trails):  # trails: shortened so they end at the player's edge, not under his disc
        pts = tr["pts"]
        line = zigzag(pts) if tr["kind"] == "dribble" else pts
        dpath = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in line)
        extra = ""
        if tr["kind"] == "screen":
            (x1, y1), (x2, y2) = pts[-2], pts[-1]
            ang = math.atan2(y2 - y1, x2 - x1) + math.pi / 2
            dx, dy = 34 * math.cos(ang), 34 * math.sin(ang)
            extra = f'<line class="tip" x1="{x2 - dx:.1f}" y1="{y2 - dy:.1f}" x2="{x2 + dx:.1f}" y2="{y2 + dy:.1f}" stroke="{a}" stroke-width="10" stroke-linecap="round"/>'
        else:
            extra = f'<polygon class="tip" points="{arrowhead(line)}" fill="{a}"/>'
        svg.append(f'<g class="trail" data-i="{i}"><path d="{dpath}" pathLength="1" fill="none" stroke="{a}" stroke-width="7" '
                   f'stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="1 1" stroke-dashoffset="1"/>{extra}</g>')
    for i, p in enumerate(play.passes):
        (x1, y1), (x2, y2) = play.pos(p["from"], p["t0"]), play.pos(p["to"], p["t1"])
        svg.append(f'<g class="pass" data-i="{i}"><line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" data-x2="{x2:.1f}" data-y2="{y2:.1f}" '
                   f'stroke="{C["fg"]}" stroke-width="6" stroke-dasharray="16 14" stroke-linecap="round"/></g>')
    actors = []
    for k in play.keys:
        if k.startswith("x"):
            actors.append(f'<g class="actor def" id="a{k}"><circle r="29" fill="{C["bg"]}" stroke="{C["fg"]}" stroke-width="5"/>'
                          f'<text y="11" text-anchor="middle">{k[1:]}</text></g>')
    for k in play.keys:
        if not k.startswith("x"):
            actors.append(f'<g class="actor off" id="a{k}"><circle r="33" fill="{a}"/><text y="13" text-anchor="middle">{k}</text></g>')
    actors.append(f'<g id="ball"><circle r="15" fill="#F28C28" stroke="{C["bg"]}" stroke-width="4"/></g>')
    hx, hy = px(BASKET)
    score = "".join(f'<div class="plus abs" data-t="{s["t"]:.0f}" style="left:{hx - 80:.0f}px;top:{hy - 120:.0f}px">+{s["pts"]}</div>'
                    for s in play.shots)

    steps = loc["steps"]
    caps = "".join(f'<div class="cap abs" data-t0="{t0:.0f}" data-t1="{t0 + dur:.0f}"><div class="lab"><span class="n">{i + 1}/{len(steps)}</span>'
                   f'{html.escape(steps[i][0])}</div><div class="txt">{rich(steps[i][1])}</div></div>'
                   for i, (t0, dur) in enumerate(play.steps))
    caps += f'<div class="cap abs" data-t0="{whole_at:.0f}" data-t1="{pros_at:.0f}"><div class="lab">{html.escape(WHOLE_LABEL[lang])}</div>' \
            f'<div class="txt">{rich(loc.get("whole", ""))}</div></div>'
    card = lambda cls, head, items, mark, t: (
        f'<div class="card {cls} abs" data-t="{t:.0f}"><div class="head"><span class="mk">{mark}</span>{html.escape(head)}</div>'
        + "".join(f'<div class="it"><span class="mk">{mark}</span><span>{rich(x)}</span></div>' for x in items) + "</div>")
    cards = card("pros", PROS[lang], loc["pros"], "✓", pros_at) + card("cons", CONS[lang], loc["cons"], "✕", cons_at)

    css = f"""
@font-face {{ font-family: F; font-weight: 500; src: url({FONTS}/FiraSansExtraCondensed-Medium.ttf); }}
@font-face {{ font-family: F; font-weight: 700; src: url({FONTS}/FiraSansExtraCondensed-Bold.ttf); }}
@font-face {{ font-family: F; font-weight: 900; src: url({FONTS}/FiraSansExtraCondensed-Black.ttf); }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:1080px; height:1920px; overflow:hidden; }}
body {{ font-family:F, sans-serif; color:{C['fg']}; background:{C['bg']}; position:relative; }}
em {{ font-style:normal; color:{a}; }}
.abs {{ position:absolute; }}
.shade {{ position:absolute; inset:0; background: radial-gradient(ellipse at 50% 45%, {C['bg']}55 0%, {C['bg']}BB 70%, {C['bg']}F2 100%); }}
.top {{ left:72px; top:96px; font-weight:700; font-size:26px; letter-spacing:.12em; text-transform:uppercase; color:{C['muted']}; }}
.top b {{ color:{C['fg']}; font-weight:900; }} .brand {{ display:inline-flex; align-items:center; gap:.4em; }}
.brand svg {{ width:1.15em; height:1.15em; }}
.kicker {{ left:72px; top:156px; }}
.kicker span {{ display:inline-block; background:{a}; color:{C['bg']}; font-weight:900; font-size:34px;
  letter-spacing:.06em; text-transform:uppercase; padding:4px 16px; }}
.name {{ left:72px; right:72px; top:214px; font-weight:900; font-size:128px; line-height:.95; text-transform:uppercase; white-space:nowrap; }}
.idea {{ left:72px; right:72px; top:350px; font-weight:700; font-size:38px; line-height:1.12; color:{C['fg']}; }}
.legend {{ right:72px; top:1388px; font-weight:700; font-size:24px; letter-spacing:.08em; text-transform:uppercase; color:{C['muted']};
  display:flex; align-items:center; gap:14px; }}
.legend i {{ display:inline-block; width:24px; height:24px; border-radius:50%; }}
.actor text {{ font-family:F; font-weight:900; font-size:38px; }}
.off text {{ fill:{C['bg']}; }} .def text {{ fill:{C['fg']}; font-size:30px; }}
.cap {{ left:72px; right:72px; top:1440px; opacity:0; }}
.cap .lab {{ font-weight:900; font-size:34px; letter-spacing:.06em; text-transform:uppercase; color:{a}; display:flex; align-items:center; gap:16px; }}
.cap .n {{ background:{a}; color:{C['bg']}; padding:2px 12px; border-radius:6px; }}
.cap .txt {{ margin-top:14px; font-weight:900; font-size:62px; line-height:1.04; text-transform:uppercase; }}
.plus {{ width:160px; text-align:center; font-weight:900; font-size:80px; color:{a}; text-shadow:0 4px 14px #000; opacity:0; }}
.dim {{ left:0; right:0; top:430px; bottom:0; background:linear-gradient(to bottom, {C['bg']}00, {C['bg']} 60px); opacity:0; }}
.card {{ left:72px; right:72px; top:520px; opacity:0; }}
.card .head {{ font-weight:900; font-size:96px; line-height:1; text-transform:uppercase; display:flex; align-items:center; gap:26px; margin-bottom:46px; }}
.card .head .mk {{ width:110px; height:110px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:70px; flex:none; }}
.pros .head .mk {{ background:{a}; color:{C['bg']}; }} .cons .head .mk {{ background:{C['fg']}; color:{C['bg']}; }}
.card .it {{ display:flex; gap:24px; align-items:flex-start; font-weight:700; font-size:54px; line-height:1.1; margin-bottom:40px;
  background:#ffffff0d; border-left:10px solid {a}; border-radius:10px; padding:22px 26px; }}
.cons .it {{ border-left-color:{C['fg']}; }}
.card .it .mk {{ font-weight:900; color:{a}; flex:none; }} .cons .it .mk {{ color:{C['fg']}; }}
"""
    body = f"""<div class="stage abs" style="inset:0">{parquet(1080, 1920)}<div class="shade"></div>{court()}
<svg width="1080" height="1920" style="position:absolute;inset:0">{''.join(svg)}{''.join(actors)}</svg>{score}
<div class="top abs"><span class="brand">{centre_disc(a)}<b>{html.escape(BRAND['name'][lang])}</b></span></div>
<div class="kicker abs"><span>{html.escape(loc['kicker'])}</span></div>
<div class="name abs">{rich(loc['name'])}</div><div class="idea abs">{rich(loc['idea'])}</div>
<div class="legend abs"><i style="background:{a}"></i>{html.escape(LEGEND[lang].split(' · ')[0])}
<i style="border:4px solid {C['fg']}"></i>{html.escape(LEGEND[lang].split(' · ')[1])}</div>
{caps}<div class="dim abs"></div>{cards}</div>
<script>for (const el of document.querySelectorAll('.name')) {{ let fs = 128;
  while (el.scrollWidth > el.clientWidth + 1 && fs > 60) {{ fs -= 4; el.style.fontSize = fs + 'px'; }} }}</script>"""
    keys = {k: [[round(t), round(x, 1), round(y, 1)] for t, x, y in v] for k, v in play.keys.items()}
    ball = [[t] + (play.ball(t) or [-999, -999]) for t in range(0, int(play.end) + 600, 33)]
    trails = [{"t0": tr["t0"], "t1": tr["t1"]} for tr in play.trails]
    passes = [{"t0": p["t0"], "t1": p["t1"]} for p in play.passes]
    script = """
const KEYS = %(keys)s, BALL = %(ball)s, TRAILS = %(trails)s, PASSES = %(passes)s;
const WHOLE = %(whole)d, PROS = %(pros)d, CONS = %(cons)d, END = %(outro)d;
const ease = 'cubic-bezier(.2,.8,.2,1)';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const clamp = v => Math.min(Math.max(v, 0), 1);
function anim(el, frames, delay, dur, easing, fill) {
  el.animate(frames, {delay, duration: dur, fill: fill || 'both', easing: easing || ease}).pause();
}
function at(keys, t) {
  if (t <= keys[0][0]) return keys[0].slice(1);
  for (let i = 1; i < keys.length; i++) if (t <= keys[i][0]) {
    const a = keys[i - 1], b = keys[i], f = (t - a[0]) / ((b[0] - a[0]) || 1);
    return [a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
  }
  return keys[keys.length - 1].slice(1);
}
function setup() {
  $$('.cap').forEach(el => {
    const t0 = +el.dataset.t0, t1 = +el.dataset.t1;
    anim(el, [{opacity: 0, transform: 'translateY(50px)'}, {opacity: 1, transform: 'none'}], t0, 380);
    anim(el, [{opacity: 1}, {opacity: 0}], t1 - 220, 220, 'linear', 'forwards');
  });
  $$('.plus').forEach(el => anim(el, [{opacity: 0, transform: 'scale(.4)'}, {opacity: 1, transform: 'scale(1.2)', offset: .3},
                                      {opacity: 1, transform: 'none', offset: .8}, {opacity: 0, transform: 'translateY(-40px)'}], +el.dataset.t, 1300, 'linear'));
  anim($('.dim'), [{opacity: 0}, {opacity: .93}], PROS - 300, 400, 'linear', 'forwards');
  anim($('.legend'), [{opacity: 1}, {opacity: 0}], PROS - 300, 300, 'linear', 'forwards');
  $$('.card').forEach(el => {
    const t = +el.dataset.t, last = el.classList.contains('cons');
    anim(el, [{opacity: 0}, {opacity: 1}], t, 1, 'linear');
    if (!last) anim(el, [{opacity: 1}, {opacity: 0}], CONS - 250, 250, 'linear', 'forwards');
    anim(el.querySelector('.head'), [{opacity: 0, transform: 'translateX(-90px)'}, {opacity: 1, transform: 'none'}], t, 420);
    [...el.querySelectorAll('.it')].forEach((it, k) => anim(it, [{opacity: 0, transform: 'translateY(60px)'}, {opacity: 1, transform: 'none'}],
                                                             t + 450 + k * 380, 420));
  });
  anim($('.stage'), [{opacity: 1}, {opacity: 0}], END - 180, 180, 'linear', 'forwards');
  const outro = $('.outro');
  anim(outro, [{opacity: 0, transform: 'translateY(60px)'}, {opacity: 1, transform: 'none'}], END, 260);
  const parts = [...outro.children];
  anim(parts[0], [{opacity: 0, transform: 'scale(.6) rotate(-90deg)'}, {opacity: 1, transform: 'none'}], END + 100, 600);
  parts.slice(1).forEach((el, k) => anim(el, [{opacity: 0, transform: 'translateY(70px)'}, {opacity: 1, transform: 'none'}], END + 350 + k * 120, 420));
}
function seek(ms) {
  document.getAnimations().forEach(a => { a.currentTime = ms; });
  for (const k in KEYS) {
    const [x, y] = at(KEYS[k], ms);
    document.getElementById('a' + k).setAttribute('transform', `translate(${x.toFixed(1)} ${y.toFixed(1)})`);
  }
  const b = at(BALL, ms), ball = $('#ball');
  ball.setAttribute('transform', `translate(${b[0].toFixed(1)} ${b[1].toFixed(1)})`);
  ball.style.opacity = b[0] < -500 ? 0 : 1;
  // Trails draw as the player moves; once its step is over a trail fades back, and the whole play lights up again at the end.
  $$('.trail').forEach(g => {
    const tr = TRAILS[+g.dataset.i], p = clamp((ms - tr.t0) / (tr.t1 - tr.t0));
    g.querySelector('path').setAttribute('stroke-dashoffset', (1 - p).toFixed(4));
    g.querySelector('.tip').style.opacity = p >= 1 ? 1 : 0;
    const old = ms > tr.t1 + 1400 && ms < WHOLE ? .35 : 1;
    g.style.opacity = ms < tr.t0 ? 0 : old;
  });
  $$('.pass').forEach(g => {
    const p = PASSES[+g.dataset.i], f = clamp((ms - p.t0) / (p.t1 - p.t0)), l = g.querySelector('line');
    const x1 = +l.getAttribute('x1'), y1 = +l.getAttribute('y1');
    l.setAttribute('x2', (x1 + (+l.dataset.x2 - x1) * f).toFixed(1));
    l.setAttribute('y2', (y1 + (+l.dataset.y2 - y1) * f).toFixed(1));
    g.style.opacity = ms < p.t0 ? 0 : (ms > p.t1 + 1400 && ms < WHOLE ? .35 : 1);
  });
}
""" % dict(keys=json.dumps(keys), ball=json.dumps([[r[0], round(r[1], 1), round(r[2], 1)] for r in ball]),
           trails=json.dumps(trails), passes=json.dumps(passes), whole=whole_at, pros=pros_at, cons=cons_at, outro=outro_at)
    doc = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>{css}{render_reel.outro_css()}</style></head>'
           f'<body>{body}{render_reel.outro_html(lang)}<script>{script}</script></body></html>')
    return doc, total


def soundtrack(folder, lang, total, out):
    """The Reel's sound, timed to the play: dribbles bounce, screens thud, cuts squeak, passes whoosh, the finish swishes."""
    import numpy as np
    import render_reel
    from sfx import Mix
    d = json.loads((folder / "play.json").read_text())
    play, whole_at, pros_at, cons_at, outro_at, _ = timing(d)
    m = Mix(total, seed=5)
    put, tone, noise, lowpass = m.put, m.tone, m.noise, m.lowpass

    def bounce(gain):  # the ball on the hardwood
        return gain * (tone(150, 90, .14, .035) + .5 * lowpass(noise(.14), 4) * m.decay(int(.14 * 44100), .012))

    def squeak(gain):  # a sneaker on the floor
        return gain * tone(2300, 3100, .11, .05) * np.sin(np.linspace(0, np.pi, int(.11 * 44100)))

    def swish(gain):
        w = noise(.3)
        return gain * (w - lowpass(w, 3)) * np.sin(np.linspace(0, np.pi, len(w))) ** 1.5 * m.decay(len(w), .12)

    bed = noise(pros_at / 1000 + .5)
    put(.16 * (lowpass(bed, 10) - lowpass(bed, 60)), 0)  # a quiet gym murmur under the play
    dribbling = [(t0, t1) for k, t0, t1 in play.cues if k == "dribble"]
    t = 0
    while t < play.end:  # the ball handler keeps a steady bounce while he holds it, faster on a live dribble
        live = any(a <= t <= b for a, b in dribbling)
        h = [v for s, v in play.holder if s <= t][-1]
        if isinstance(h, str):
            put(bounce(.55 if live else .3), t / 1000)
        t += 260 if live else 520
    for k, t0, t1 in play.cues:
        if k == "screen":
            put(.5 * m.knock(1), t1 / 1000 - .05)
            put(squeak(.25), t1 / 1000 - .12)
        elif k == "cut":
            put(squeak(.3), t0 / 1000)
            put(squeak(.2), (t0 + t1) / 2000)
        elif k == "pass":
            m.swoosh(t0 / 1000, .3, (t1 - t0) / 1000 + .1)
            put(.45 * m.knock(1), t1 / 1000)
        elif k == "shot":
            put(swish(.8), t1 / 1000)
            put(.25 * tone(1320, 1320, .25, .08), t1 / 1000 + .03)
    put(.45 * tone(120, 45, .8, .3), whole_at / 1000)
    for i, at in enumerate((pros_at, cons_at)):
        put(.45 * tone(110, 50, .7, .25), at / 1000)
        m.swoosh(at / 1000)
        for k in range(len(d[lang]["pros" if i == 0 else "cons"])):
            put(.3 * tone(520, 980, .12, .04), at / 1000 + .45 + k * .38)
    m.chord(total - render_reel.OUTRO + .1)
    return m.write(out)


def frame(folder, lang, seconds):
    """A still of the Reel at `seconds` (the preview at 0), for checking the drawing without rendering the video."""
    import shutil
    import render_reel
    from render_cards import CHROME
    from playwright.sync_api import sync_playwright
    doc, _ = reel_document(folder, lang)
    out = folder / "cards" / lang / f"frame-{seconds:g}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    page_file = out.with_suffix(".html")
    page_file.write_text(doc, encoding="utf-8")
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=shutil.which(CHROME) or CHROME, args=["--allow-file-access-from-files"])
            page = b.new_page(viewport={"width": render_reel.W, "height": render_reel.H})
            page.goto(page_file.as_uri())
            page.evaluate("document.fonts.ready.then(() => true)")
            page.evaluate("setup()")
            page.evaluate(f"seek({seconds * 1000})")
            page.screenshot(path=str(out))
            b.close()
    finally:
        page_file.unlink()
    print(out.relative_to(ROOT))


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] != "frame":
        sys.exit(__doc__)
    frame((ROOT / sys.argv[2]).resolve(), sys.argv[3], float(sys.argv[4]))
