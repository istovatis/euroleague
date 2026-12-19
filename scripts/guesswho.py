#!/usr/bin/env python3
"""Guess who? A season shot-chart quiz Reel.

  python3 scripts/guesswho.py get <folder> [--code <player code>] [--season E2026]   # -> guesswho.json
  python3 scripts/guesswho.py captions <folder>                                      # -> post.en.md, post.el.md

One player's whole season of shots lands on our half court with no name. Three hints unlock one by one (his season's
points and games; where his points come from; his club's colours as a blank vest), then "Your guess? Comment it"
held to the end: the Reel never names him (the owner's choice, 2026-12-20); the answer lives in the comments. Data: the season's player totals from the EuroLeague API (one
call) and the shots archive the specialists job keeps (shots/<season>/<game>.json), so no new live-API calls.

The player: a top-12 scorer of the season not featured by the specialists in the last 4 weeks nor already a guess-who
(or --code). The first frame already says what the Reel is: the title, "<n> shots. One player.", the court with every
shot as a faint ghost dot and the three locked hints.
"""
import argparse
import html
import json
import pathlib

from brand_mark import centre_disc
from lineup import display_name
from render_brand import parquet
from render_cards import BRAND, CLUBS, FONTS, ROOT
from specialists import court, season_rows, shots

from specialists import BASELINE, MID, S   # the specialists' court: baseline y, basket x, px per cm
OPENER, FLY = 1.3, 1.6                    # seconds: the title card (a "?" made of his shots); the dots flying to the court
HINT0, HINT_GAP, ASK, HOLD = 4.4, 1.8, 10.0, 3.6   # seconds
POST_AT = "12:00"                         # Athens, the Sunday after the round (the owner's choice, 2026-12-20)
RECENT = 4                                # weeks: specialists featured lately are left out, and vice versa
T = {
    "kicker": {"en": "Season shot chart · Round {n}", "el": "Το σουτ της σεζόν · {n}η αγωνιστική"},
    "head": {"en": "Guess who?", "el": "Ποιος είναι;"},
    "sub": {"en": "{n} shots. One player.", "el": "{n} σουτ. Ένας παίκτης."},
    "hint": {"en": "Hint {k}", "el": "Στοιχείο {k}"},
    "h1": {"en": "{pts} points in {games} games", "el": "{pts} πόντοι σε {games} αγώνες"},
    "h2": {"two": {"en": "{p}% of his points inside the arc", "el": "{p}% των πόντων του από δίποντα"},
           "three": {"en": "{p}% of his points from three", "el": "{p}% των πόντων του από τρίποντα"},
           "ft": {"en": "{p}% of his points from the line", "el": "{p}% των πόντων του από βολές"}},
    "h3": {"en": "His club's colours", "el": "Τα χρώματα της ομάδας του"},
    "ask": {"en": "Who is he?\n*Comment*\n*your guess.*", "el": "Ποιος είναι;\n*Γράψ' το*\n*στα σχόλια.*"},
}


def get_data(folder, season, code=None):
    from round_digest import get
    rows = sorted(season_rows(season), key=lambda r: -r["pts"])
    skip = set()   # the specialists of the last 4 weeks, and every earlier guess-who
    for r in sorted((ROOT / "specialists" / season).glob("round-*"))[-RECENT:]:
        for f in r.glob("*/specialists.json"):
            skip |= {p["code"] for p in json.loads(f.read_text())["players"]}
    for f in (ROOT / "guesswho" / season).glob("*/guesswho.json"):
        skip.add(json.loads(f.read_text())["code"])
    r = next(x for x in rows if x["code"] == code) if code else next(x for x in rows[:12] if x["code"] not in skip)
    games = get(f"/v2/competitions/E/seasons/{season}/games")["data"]
    rnd = max(x for x in {g["round"] for g in games} if all(g["played"] for g in games if g["round"] == x))
    first, last = display_name({"name": r["name"]})
    d = {"season": season, "round": rnd, **r, "first": first, "last": last, "shots": shots(season, [r["code"]])[r["code"]]}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "guesswho.json").write_text(json.dumps(d, ensure_ascii=False) + "\n")
    print(folder / "guesswho.json", first, last, len(d["shots"]), "shots")
    return d


def hints(d, lang):
    kinds = ["two", "three", "ft"]
    k = max(range(3), key=lambda i: d["split"][i])
    return [T["h1"][lang].format(pts=f"{d['pts']:.0f}", games=f"{d['games']:.0f}"),
            T["h2"][kinds[k]][lang].format(p=round(d["split"][k] * 100)), T["h3"][lang]]


def timeline():
    import render_reel
    end = ASK + HOLD
    return end, end + render_reel.OUTRO


def vest(club, size):
    """A blank vest in the club's colours, a "?" where the number goes: the colours are the hint, nothing else."""
    c = CLUBS[club]
    return f"""<svg viewBox="0 0 200 220" width="{size}" height="{size * 1.1:.0f}" style="filter:drop-shadow(0 8px 14px #000a)">
<path d="M62 12 Q100 46 138 12 L162 20 Q164 62 186 78 L186 208 Q100 220 14 208 L14 78 Q36 62 38 20 Z" fill="{c['bg']}"
 stroke="#ffffff40" stroke-width="3"/>
<path d="M62 12 Q100 46 138 12 M162 20 Q164 62 186 78 M38 20 Q36 62 14 78" fill="none" stroke="{c['dot']}" stroke-width="7" stroke-linecap="round"/>
<text x="100" y="170" text-anchor="middle" font-family="F" font-weight="900" font-size="96" fill="{c['fg']}">?</text></svg>"""


def question_mark(n, cx=540, cy=820, r=200):
    """n points (deterministic jitter) filling a big "?": the hook, the stem, the dot."""
    import math
    import random
    rnd = random.Random(7)
    pts = []
    for a in range(180, 406, 3):                       # the hook: left, over the top, down to the lower right
        t = math.radians(a)
        pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    x0, y0 = pts[-1]
    for k in range(1, 13):                             # into the middle, then the stem
        pts.append((x0 + (cx - x0) * k / 12, y0 + (cy + r + 70 - y0) * k / 12))
    for k in range(1, 9):
        pts.append((cx, cy + r + 70 + k * 15))
    seg = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    lens = [math.dist(a, b) for a, b in seg]
    total = sum(lens)
    out, n_line = [], int(n * .84)
    for k in range(n_line):                            # spread along the stroke, then thicken it
        d, i = total * k / max(1, n_line - 1), 0
        while i < len(seg) - 1 and d > lens[i]:
            d -= lens[i]
            i += 1
        (ax, ay), (bx, by) = seg[i]
        f = d / lens[i] if lens[i] else 0
        out.append((ax + (bx - ax) * f + rnd.uniform(-34, 34), ay + (by - ay) * f + rnd.uniform(-34, 34)))
    for _ in range(n - n_line):                        # the dot
        a, rr = rnd.uniform(0, 2 * math.pi), 52 * math.sqrt(rnd.random())
        out.append((cx + rr * math.cos(a), cy + r + 290 + rr * math.sin(a)))
    return out


def rich(text):
    import re
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", html.escape(text)).replace("\n", "<br>")


def reel_document(folder, lang):
    import render_reel
    import specialists
    C = BRAND["colors"]
    d = json.loads((folder / "guesswho.json").read_text())
    end, total = timeline()
    X = lambda cm: MID + cm * S
    Y = lambda cm: BASELINE + (157.5 + cm) * S
    shown = [(X(x), Y(y), m) for x, y, m in d["shots"] if -760 < x < 760 and -170 < y < 1250]
    dots = "".join(f'<i class="{"m" if m else "o"}" style="left:{x:.0f}px;top:{y:.0f}px"></i>' for x, y, m in shown)
    # the title card: every shot as a lime dot inside a big "?"; each one then flies to its place on the court
    qd = "".join(f'<i style="left:{qx:.0f}px;top:{qy:.0f}px" data-dx="{x - qx:.0f}" data-dy="{y - qy:.0f}"></i>'
                 for (qx, qy), (x, y, _) in zip(question_mark(len(shown)), shown))
    hs = hints(d, lang)
    rows = "".join(f'<div class="hint h{k}"><span class="chip">{html.escape(T["hint"][lang].format(k=k + 1))}</span>'
                   f'<span class="lock">? ? ?</span><span class="txt">{html.escape(h)}</span>'
                   f'{vest(d["club"], 74) if k == 2 else ""}</div>' for k, h in enumerate(hs))
    css = f"""
@font-face {{ font-family: F; font-weight: 500; src: url({FONTS}/FiraSansExtraCondensed-Medium.ttf); }}
@font-face {{ font-family: F; font-weight: 700; src: url({FONTS}/FiraSansExtraCondensed-Bold.ttf); }}
@font-face {{ font-family: F; font-weight: 900; src: url({FONTS}/FiraSansExtraCondensed-Black.ttf); }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:1080px; height:1920px; overflow:hidden; }}
body {{ font-family:F, sans-serif; color:{C['fg']}; background:{C['bg']}; position:relative; }}
em {{ font-style:normal; color:{C['accent']}; }}
.abs {{ position:absolute; }}
.shade {{ position:absolute; inset:0; background:{C['bg']}C8; }}
.top {{ left:72px; top:96px; font-weight:700; font-size:26px; letter-spacing:.12em; text-transform:uppercase; color:{C['muted']}; }}
.top b {{ color:{C['fg']}; font-weight:900; }} .brand {{ display:inline-flex; align-items:center; gap:.4em; }}
.brand svg {{ width:1.15em; height:1.15em; }}
.kicker {{ left:72px; top:156px; }}
.kicker span {{ background:{C['accent']}; color:{C['bg']}; font-weight:900; font-size:34px; letter-spacing:.06em; text-transform:uppercase; padding:4px 16px; }}
.head {{ left:72px; right:72px; top:212px; font-weight:900; font-size:150px; line-height:.95; text-transform:uppercase; white-space:nowrap; }}
.sub {{ left:72px; top:372px; font-weight:700; font-size:44px; color:{C['muted']}; text-transform:uppercase; letter-spacing:.03em; }}
.dots i, .ghost i {{ position:absolute; border-radius:50%; transform:translate(-50%, -50%); }}
.dots i.m {{ width:52px; height:52px; background:radial-gradient(circle, {C['accent']}cc 0 18%, {C['accent']}33 40%, transparent 70%); mix-blend-mode:screen; }}
.dots i.o {{ width:13px; height:13px; background:#ffffff40; }}
.ghost i.m {{ width:15px; height:15px; background:{C['accent']}; opacity:.3; }}
.ghost i.o {{ width:9px; height:9px; background:#ffffff26; }}
.qd i {{ position:absolute; width:22px; height:22px; border-radius:50%; background:{C['accent']}; transform:translate(-50%, -50%);
  box-shadow:0 0 18px {C['accent']}aa; }}
.open {{ left:0; right:0; top:200px; text-align:center; font-weight:900; font-size:190px; line-height:.95; text-transform:uppercase; white-space:nowrap; }}
.hints {{ left:56px; right:56px; top:1420px; display:flex; flex-direction:column; gap:18px; }}
.hint {{ position:relative; height:96px; display:flex; align-items:center; gap:22px; padding:0 22px; background:#ffffff0f; border-radius:16px; }}
.chip {{ flex:none; font-weight:900; font-size:28px; letter-spacing:.06em; text-transform:uppercase; color:{C['bg']}; background:{C['muted']}; padding:4px 12px; border-radius:6px; }}
.lock {{ position:absolute; left:220px; font-weight:900; font-size:44px; color:{C['muted']}; letter-spacing:.2em; }}
.txt {{ flex:1; min-width:0; overflow:hidden; font-weight:900; font-size:44px; text-transform:uppercase; white-space:nowrap; opacity:0; }}
.hint svg {{ position:absolute; right:26px; top:50%; transform:translateY(-50%); opacity:0; }}
.ask {{ inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; background:{C['bg']}E8; opacity:0; }}
.ask .q {{ font-weight:900; font-size:120px; line-height:.95; text-transform:uppercase; }}
.mark {{ flex:none; border-radius:50%; background:#fff; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 10px #0008; }}
.mark img {{ width:72%; height:72%; object-fit:contain; }}
.mark span {{ font-weight:900; font-size:150%; color:#111; }}
"""
    ask = "".join(f'<span class="ln">{l}</span><br>' for l in rich(T["ask"][lang]).split("<br>"))
    body = f"""<div class="stage abs" style="inset:0">{parquet(1080, 1920)}<div class="shade"></div>
<div class="main abs" style="inset:0">{specialists.court(0, False)}
<div class="dots abs" style="inset:0">{dots}</div>
<div class="kicker abs"><span>{html.escape(T['kicker'][lang].format(n=d['round']))}</span></div>
<div class="head abs">{html.escape(T['head'][lang])}</div>
<div class="sub abs">{html.escape(T['sub'][lang].format(n=len(d['shots'])))}</div>
<div class="hints abs">{rows}</div></div>
<div class="open abs">{html.escape(T['head'][lang])}</div><div class="qd abs" style="inset:0">{qd}</div>
<div class="top abs"><span class="brand">{centre_disc(C['accent'])}<b>{html.escape(BRAND['name'][lang])}</b></span></div>
<div class="ask abs"><div class="q">{ask}</div></div></div>
<script>for (const el of document.querySelectorAll('.head')) {{ let fs = parseFloat(getComputedStyle(el).fontSize);
  while (el.scrollWidth > 940 && fs > 60) {{ fs -= 4; el.style.fontSize = fs + 'px'; }} }}
for (const el of document.querySelectorAll('.txt')) {{ let fs = 44;  // the vest's row leaves room for the vest
  if (el.parentNode.querySelector('svg')) el.style.marginRight = '96px';
  while (el.scrollWidth > el.clientWidth && fs > 26) {{ fs -= 2; el.style.fontSize = fs + 'px'; }} }}</script>"""
    script = """
const OPENER = %(opener)d, FLY = %(fly)d, HINT0 = %(hint0)d, GAP = %(gap)d, ASK = %(ask)d, OUTRO = %(outro)d;
const ease = 'cubic-bezier(.2,.8,.2,1)', pop = 'cubic-bezier(.3,1.6,.5,1)';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
function anim(el, frames, delay, dur, easing, fill) { el.animate(frames, {delay, duration: dur, fill: fill || 'both', easing: easing || ease}).pause(); }
function setup() {
  // the title card holds, the "?" breathes; then the title gives way to the court and every dot flies to its shot
  anim($('.qd'), [{transform: 'scale(1)'}, {transform: 'scale(1.04)'}, {transform: 'scale(1)'}], 0, OPENER, 'ease-in-out');
  anim($('.open'), [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateY(-60px)'}], OPENER - 100, 300, ease, 'forwards');
  anim($('.main'), [{opacity: 0}, {opacity: 1}], OPENER, 400, 'linear');
  const dots = $$('.dots i'), qd = $$('.qd i'), tr = 'translate(-50%%, -50%%)';
  qd.forEach((el, k) => {
    const t = OPENER + ((k * 7919) %% qd.length) / Math.max(1, qd.length) * (FLY - 600);
    anim(el, [{transform: tr}, {transform: tr + ' translate(' + el.dataset.dx + 'px, ' + el.dataset.dy + 'px)'}], t, 600, 'cubic-bezier(.5,0,.2,1)');
    anim(el, [{opacity: 1}, {opacity: 0}], t + 560, 120, 'linear', 'forwards');
    anim(dots[k], [{opacity: 0, transform: tr + ' scale(2.2)'}, {opacity: 1, transform: tr + ' scale(1)'}], t + 560, 260);
  });
  $$('.hint').forEach((h, k) => {
    const t = HINT0 + k * GAP;
    anim(h.querySelector('.lock'), [{opacity: 1}, {opacity: 0}], t, 150, 'linear');
    anim(h.querySelector('.chip'), [{background: '%(muted)s'}, {background: '%(accent)s'}], t, 150, 'linear');
    anim(h.querySelector('.txt'), [{opacity: 0, transform: 'translateX(-40px)'}, {opacity: 1, transform: 'none'}], t, 380);
    anim(h, [{transform: 'scale(1)'}, {transform: 'scale(1.04)'}, {transform: 'scale(1)'}], t, 300);
    const v = h.querySelector('svg');
    if (v) anim(v, [{opacity: 0, transform: 'translateY(-50%%) scale(.4) rotate(-20deg)'}, {opacity: 1, transform: 'translateY(-50%%)'}], t + 100, 420, pop);
  });
  // the question, held to the end: the Reel never names him (the owner's choice, 2026-12-20); the answer lives in the comments
  anim($('.ask'), [{opacity: 0}, {opacity: 1}], ASK, 300, 'linear');
  $$('.ask .q .ln').forEach((el, i) => anim(el, [{opacity: 0, transform: 'translateY(50px)'}, {opacity: 1, transform: 'none'}], ASK + 100 + i * 220, 420));
  anim($('.ask .q'), [{transform: 'scale(1)'}, {transform: 'scale(1.05)'}, {transform: 'scale(1)'}], ASK + 1200, 1400, 'ease-in-out');
  anim($('.stage'), [{opacity: 1}, {opacity: 0}], OUTRO - 180, 180, 'linear', 'forwards');
  const outro = $('.outro');
  anim(outro, [{opacity: 0, transform: 'translateY(60px)'}, {opacity: 1, transform: 'none'}], OUTRO, 260);
  const parts = [...outro.children];
  anim(parts[0], [{opacity: 0, transform: 'scale(.6) rotate(-90deg)'}, {opacity: 1, transform: 'none'}], OUTRO + 100, 600);
  parts.slice(1).forEach((el, k) => anim(el, [{opacity: 0, transform: 'translateY(70px)'}, {opacity: 1, transform: 'none'}], OUTRO + 350 + k * 120, 420));
}
function seek(ms) { document.getAnimations().forEach(a => { a.currentTime = ms; }); }
""" % dict(opener=OPENER * 1000, fly=FLY * 1000, hint0=HINT0 * 1000, gap=HINT_GAP * 1000, ask=ASK * 1000,
           outro=end * 1000, muted=C["muted"], accent=C["accent"])
    doc = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>{css}{render_reel.outro_css()}</style></head>'
           f'<body>{body}{render_reel.outro_html(lang)}<script>{script}</script></body></html>')
    return doc, total


def soundtrack(folder, lang, total, out):
    """A quiz show of our own (sfx.py): a soft clock ticking from the first frame over a low suspense bed, a swoosh as
    the "?" breaks apart and a patter as its dots land, a bright two-note chime on every hint, then the question on a
    timpani and an open, unresolved brass chord (no answer: it's the comments' turn); the outro chord."""
    from sfx import D, Broadcast
    d = json.loads((folder / "guesswho.json").read_text())
    end, _ = timeline()
    m = Broadcast(total, seed=31)
    t = 0.0
    while t < ASK - .05:                                      # the clock: tick, tock
        m.put(.18 * m.tone(2400, 2300, .025, .008), t)
        m.put(.12 * m.tone(1700, 1650, .025, .008), t + .5)
        t += 1.0
    m.put(m.strings([D["D4"], D["F4"], D["A4"]], ASK, .035), 0)      # a low suspense bed (D minor)
    m.swoosh(OPENER - .1, gain=.2, dur=.5)                   # the "?" breaks apart
    n = len(d["shots"])
    for k, (_, _, made) in enumerate(d["shots"][:140]):
        tt = OPENER + ((k * 7919) % n) / max(1, n) * (FLY - .6) + .56
        m.put((.06 if made else .03) * m.tone(1800 if made else 900, 1800 if made else 900, .05, .02), tt)
    for k in range(3):                                        # the hints
        t = HINT0 + k * HINT_GAP
        m.put(m.bell(D["A5"], .5, .25), t)
        m.put(m.bell(D["D5"] * 2, .7, .22), t + .12)
    m.put(m.timpani(73.4, 1.4, .8), ASK)                     # the question: open, no resolution
    m.put(m.brass_chord([D["D4"], D["G4"], D["A4"], D["E5"]], 2.6, .55), ASK)
    m.put(m.strings([D["D4"], D["G4"], D["A4"]], HOLD, .05), ASK)
    m.chord(end + .1, gain=.06)
    return m.write(out)


def captions(folder):
    import countdown
    d = json.loads((folder / "guesswho.json").read_text())
    tg = countdown.tags(d["club"], d["club"])
    n = len(d["shots"])
    h_en, h_el = hints(d, "en"), hints(d, "el")
    (folder / "post.en.md").write_text(f"""# Guess who? Round {d['round']}

## X
Guess who? 🤔

{n} shots. One player.
{h_en[0]}.
{h_en[1]}.

Reply with your guess.

#EuroLeague #GuessWho

## Instagram caption
Guess who? 🤔

{n} shots. One player. His whole season on one court.
{h_en[0]}. {h_en[1]}.

Who is he? Comment your guess 👇

#EuroLeague #EuroLeagueBasketball #Basketball #GuessWho #ShotChart #Quiz #BasketballEurope #ParquetHoops
""")
    (folder / "post.el.md").write_text(f"""# Ποιος είναι; {d['round']}η αγωνιστική

## Instagram caption
Ποιος είναι; 🤔

{n} σουτ. Ένας παίκτης. Όλη του η σεζόν σε ένα γήπεδο.
{h_el[0]}. {h_el[1]}.

Ποιος είναι; Γράψ' το στα σχόλια 👇

#EuroLeague #μπάσκετ #basketball #EuroLeagueBasketball #ποιοςείναι #κουίζ #ParquetHoops
""")
    print(folder / "post.en.md", folder / "post.el.md")


def recent(season):
    """The players of the last RECENT guess-whos: the specialists leave them out, so Monday never gives away Sunday's
    answer."""
    folders = sorted((ROOT / "guesswho" / season).glob("round-*"))[-RECENT:]
    return {json.loads((f / "guesswho.json").read_text())["code"] for f in folders if (f / "guesswho.json").exists()}


def pick(season):
    """After a finished round: cache the new games' shots (specialists.cache: ~10 live-API calls, the same files
    Monday's specialists job would fetch), pick the player -> guesswho/<season>/round-NN/ with captions, queued
    (approved) for the coming Sunday at POST_AT, Reels on both Instagram accounts (grid too) and the English video on
    X. Work already done is skipped, so the kick and the clock can both start it."""
    import datetime as dt
    import subprocess
    import sys
    import zoneinfo
    from round_digest import get
    from specialists import cache
    games = get(f"/v2/competitions/E/seasons/{season}/games")["data"]
    done = [r for r in {g["round"] for g in games} if all(g["played"] for g in games if g["round"] == r)]
    if not done:
        print("No fully played round yet")
        return
    folder = ROOT / "guesswho" / season / f"round-{max(done):02d}"
    if (folder / "guesswho.json").exists():
        print(f"Already picked: {folder.relative_to(ROOT)}")
    else:
        print(f"{cache(season, games)} new games' shots cached")
        get_data(folder, season)
        captions(folder)
    queue = [sys.executable, str(ROOT / "scripts" / "publish_queue.py")]
    if folder.relative_to(ROOT).as_posix() not in subprocess.run(queue + ["list"], capture_output=True, text=True).stdout:
        today = dt.datetime.now(zoneinfo.ZoneInfo("Europe/Athens")).date()
        sunday = today + dt.timedelta(days=(6 - today.weekday()) % 7)
        subprocess.run(queue + ["add", str(folder.relative_to(ROOT)), f"{sunday} {POST_AT}", "--langs", "reel-en,reel-el,x"],
                       check=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick")
    p.add_argument("--season", default="E2026")
    g = sub.add_parser("get")
    g.add_argument("folder")
    g.add_argument("--code")
    g.add_argument("--season", default="E2026")
    c = sub.add_parser("captions")
    c.add_argument("folder")
    a = ap.parse_args()
    if a.cmd == "pick":
        return pick(a.season)
    folder = (ROOT / a.folder).resolve()
    if a.cmd == "get":
        get_data(folder, a.season, a.code)
        captions(folder)
    else:
        captions(folder)


if __name__ == "__main__":
    main()
