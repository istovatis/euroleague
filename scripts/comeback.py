#!/usr/bin/env python3
"""The comeback of the round: the round's biggest deficit overcome, as a score line (a "score worm").

  python3 scripts/comeback.py get <folder> [--round N] [--season E2026]   # pick the round's comeback -> comeback.json
  python3 scripts/comeback.py frame <folder> <lang> <seconds> <out.png>   # a still, for checking

Data: the round's games from the EuroLeague API, then each game's play-by-play from the live API
(live.euroleague.net/api/PlayByPlay, one call per game, a second apart): every scoring play's running score and game
clock. The comeback is the game with the most drama (drama(): the winner's biggest deficit, more if it came late,
for a finish within 3 points or overtime, and on the road; then the deficit, then the later one). comeback.json keeps the whole score line, the deficit's moment, the basket that put the winner ahead for
good (and who scored it), the quarter scores and the final.

The Reel (render_reel.py, at publish time): the first frame shows the title, both crests and the final score bar and
the whole line as a faint ghost (the preview); then the line draws itself minute by minute over the court of time,
above the centre when the home team leads (its colours), below when the visitors lead, the clock and the score
running; the deepest point is marked ("Down 18"), then the go-ahead basket flashes ("Ahead for good: <player>"),
then the closing line and the outro, with our own synthesized sound (sfx.py).
"""
import argparse
import datetime as dt
import html
import json
import pathlib
import time
import urllib.request
import zoneinfo

from brand_mark import centre_disc
from lineup import mark
from race import rich
from render_brand import parquet
from render_cards import BRAND, CLUBS, FONTS, ROOT
from round_digest import get

LIVE = "https://live.euroleague.net/api"
ATHENS = zoneinfo.ZoneInfo("Europe/Athens")
QUARTERS = ("FirstQuarter", "SecondQuarter", "ThirdQuarter", "ForthQuarter")
MIN_DRAMA = 10     # a round whose best comeback scores less gets no Reel that week
POST_AT = "11:00"  # Athens, the Sunday after the round (the owner's choice, 2026-12-19)


def name(code, lang):
    return CLUBS[code].get(lang) or CLUBS[code]["en"]


def person(raw):
    """'LESSORT, MATHIAS' -> ('Mathias', 'Lessort')."""
    last, _, first = (raw or "").partition(",")
    t = lambda s: " ".join(w.capitalize() for w in s.strip().split())
    return t(first), t(last)


def score_line(season, game):
    """[(seconds elapsed, home pts, away pts, player, play)] for every scoring play, plus the number of overtimes."""
    req = urllib.request.Request(f"{LIVE}/PlayByPlay?gamecode={game}&seasoncode={season}",
                                 headers={"User-Agent": "Mozilla/5.0 (parquet-hoops)", "Accept": "application/json"})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    out, ots = [], 0
    periods = [(QUARTERS[i], i * 600, 600) for i in range(4)]
    extra = d.get("ExtraTime") or []
    # overtimes: split ExtraTime at its "Begin Period" rows, five minutes each
    chunks, cur = [], []
    for r in extra:
        if r.get("PLAYTYPE") == "BP" and cur:
            chunks.append(cur)
            cur = []
        cur.append(r)
    if cur:
        chunks.append(cur)
    rows = [(r, start, length) for key, start, length in periods for r in (d.get(key) or [])]
    for k, ch in enumerate(chunks):
        ots += 1
        rows += [(r, 2400 + k * 300, 300) for r in ch]
    pa = pb = 0
    for r, start, length in rows:
        if (r.get("POINTS_A") is None and r.get("POINTS_B") is None) or not r.get("MARKERTIME"):
            continue
        pa = r["POINTS_A"] if r.get("POINTS_A") is not None else pa  # a play may carry only one side's score
        pb = r["POINTS_B"] if r.get("POINTS_B") is not None else pb
        mm, ss = (int(x) for x in r["MARKERTIME"].split(":"))
        out.append((start + length - (mm * 60 + ss), pa, pb, r.get("PLAYER") or "", r.get("PLAYTYPE")))
    return out, ots, d["CodeTeamA"].strip(), d["CodeTeamB"].strip()


def analyse(line, home, away):
    """The winner, its biggest deficit (and when), and the basket that put it ahead for good."""
    h, a = line[-1][1], line[-1][2]
    winner = home if h > a else away
    sign = 1 if winner == home else -1
    worst, worst_at = 0, 0
    for t, ph, pa, *_ in line:
        m = sign * (ph - pa)               # the winner's margin
        if m <= worst:
            worst, worst_at = m, t
    go = None
    for i in range(len(line) - 1, -1, -1):  # the last moment the winner was not ahead; the next basket put it ahead
        t, ph, pa, *_ = line[i]
        if sign * (ph - pa) <= 0:
            go = line[i + 1] if i + 1 < len(line) else None
            break
    if go is None:
        go = line[0]
    return winner, -worst, worst_at, go


def drama(deficit, at, final, ots, winner, home):
    """How much of a comeback story it is: the deficit, more if it came late (the 2nd half, the 4th quarter), more for a
    finish within 3 points or overtime, a little more on the road."""
    margin = abs(final[0] - final[1])
    return (deficit + (3 if at >= 1200 else 0) + (3 if at >= 1800 else 0) + (4 if margin <= 3 else 0) + (3 if ots else 0)
            + (1 if winner != home else 0))


def pick_round(season, rnd, games):
    best = None
    for g in sorted([g for g in games if g["round"] == rnd and g["played"]], key=lambda g: g["gameCode"]):
        line, ots, home, away = score_line(season, g["gameCode"])
        time.sleep(1)
        if not line:
            continue
        winner, deficit, at, go = analyse(line, home, away)
        key = (drama(deficit, at, line[-1][1:3], ots, winner, home), deficit, at)
        print(f"  game {g['gameCode']}: {home}-{away} {line[-1][1]}-{line[-1][2]}{' OT' * ots}  {winner} from {deficit} down"
              f" at {at // 60}'  drama {key[0]}")
        if best is None or key > best[0]:
            best = (key, g, line, ots, home, away, winner, deficit, at, go)
    return best


def get_comeback(folder, season, rnd=None):
    games = get(f"/v2/competitions/E/seasons/{season}/games")["data"]
    if rnd is None:
        by = {}
        for g in games:
            by.setdefault(g["round"], []).append(g["played"])
        rnd = max(r for r, p in by.items() if all(p))
    best = pick_round(season, rnd, games)
    if not best:
        raise SystemExit("No played games")
    (score, *_), g, line, ots, home, away, winner, deficit, at, go = best
    first, last = person(go[3])
    t = dt.datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ATHENS) if g.get("date") else None
    d = {"season": season, "round": rnd, "game": g["gameCode"], "home": home, "away": away,
         "final": [line[-1][1], line[-1][2]], "overtimes": ots, "date": t.strftime("%Y-%m-%d") if t else "",
         "winner": winner, "deficit": deficit, "deficit_at": at, "drama": score,
         "go_ahead": {"t": go[0], "score": [go[1], go[2]], "first": first, "last": last, "play": go[4]},
         "line": [[p[0], p[1], p[2]] for p in line], "names": {}}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "comeback.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    print(folder / "comeback.json", f"{winner} from {deficit} down")
    return d


# ------------------------------------------------------------------------------------------------------------ the Reel
TAG_Y = 740                                        # px: the band of the two markers' labels
INTRO, DRAW, OT_DRAW, HOLD = 1.4, 8.0, 1.5, 2.8   # seconds: first frame; the 40 minutes drawn; per overtime; the end
CX0, CX1, CY0, CY1 = 90, 1010, 860, 1540           # px: the chart (x: time, y: margin; the centre line is a tie)
T = {
    "kicker": {"en": "Round {n} · Comeback of the round", "el": "{n}η αγωνιστική · Η ανατροπή"},
    "head": {"en": "From {d} down\nto the win.", "el": "Από το -{d}\nστη νίκη."},
    "q": {"en": ["Q1", "Q2", "Q3", "Q4", "OT"], "el": ["1η", "2η", "3η", "4η", "Παρ."]},
    "down": {"en": "Down {d}", "el": "Στο -{d}"},
    "ahead": {"en": "Ahead for good", "el": "Μπροστά για πάντα"},
    "shot": {"en": {"3FGM": "three", "2FGM": "basket", "FTM": "free throw"},
             "el": {"3FGM": "τρίποντο", "2FGM": "καλάθι", "FTM": "βολή"}},
    "period": {"en": ["1st quarter", "2nd quarter", "3rd quarter", "4th quarter", "overtime"],
               "el": ["1η περίοδο", "2η περίοδο", "3η περίοδο", "4η περίοδο", "παράταση"]},
    "end": {"en": "Down {d} in the {p}.\n*A win on the road.*", "el": "Στο -{d} στην {p}.\n*Νίκη εκτός έδρας.*"},
    "end_home": {"en": "Down {d} in the {p}.\n*A win at home.*", "el": "Στο -{d} στην {p}.\n*Νίκη εντός έδρας.*"},
}


def length(d):
    return 2400 + 300 * d["overtimes"]


def timeline(d):
    import render_reel
    end = INTRO + DRAW + OT_DRAW * d["overtimes"]
    return end, end + HOLD + render_reel.OUTRO


def geometry(d):
    """x(t) and y(margin) in px; the margin is home minus away (home above the centre)."""
    top = max(4, max(abs(a - b) for _, a, b in d["line"])) + 2
    x = lambda t: CX0 + (CX1 - CX0) * t / length(d)
    y = lambda m: (CY0 + CY1) / 2 - (CY1 - CY0) / 2 * m / top
    return x, y


def margin_at(d, t):
    m = 0
    for tt, ph, pa in d["line"]:
        if tt > t:
            break
        m = ph - pa
    return m


def reel_document(folder, lang):
    import render_reel
    C = BRAND["colors"]
    d = json.loads((folder / "comeback.json").read_text())
    end, total = timeline(d)
    h, a, win = d["home"], d["away"], d["winner"]
    x, y = geometry(d)
    L = length(d)
    mid = (CY0 + CY1) / 2
    steps = [(0, 0)]               # the score line: one point per moment (the last score of each second)
    for t, ph, pa in d["line"]:
        if steps and steps[-1][0] == t:
            steps[-1] = (t, ph - pa)
        else:
            steps.append((t, ph - pa))
    path = "M" + " L".join(f"{x(t):.1f} {y(m):.1f}" for t, m in steps)
    area = f"{path} L{x(steps[-1][0]):.1f} {mid:.1f} L{CX0} {mid:.1f} Z"
    def fill(c):   # the club's colour, or its second colour when the first would vanish on our dark background
        bg = CLUBS[c]["bg"].lstrip("#")
        lum = sum(w * int(bg[i:i + 2], 16) / 255 for w, i in ((.299, 0), (.587, 2), (.114, 4)))
        return CLUBS[c]["bg"] if lum > .18 else CLUBS[c].get("fg", "#FFFFFF")
    hc, ac = fill(h), fill(a)
    ends = list(range(600, 2400, 600)) + [2400 + 300 * k for k in range(d["overtimes"])]
    grid = "".join(f'<line x1="{x(t):.0f}" y1="{CY0 - 10}" x2="{x(t):.0f}" y2="{CY1 + 10}" stroke="#ffffff22" stroke-width="2"/>'
                   for t in ends)
    spans = [(i * 600, i * 600 + 600) for i in range(4)] + [(2400 + 300 * j, 2700 + 300 * j) for j in range(d["overtimes"])]
    labels = "".join(f'<text x="{(x(s0) + x(s1)) / 2:.0f}" y="{CY1 + 56}" text-anchor="middle">{html.escape(T["q"][lang][min(k, 4)])}</text>'
                     for k, (s0, s1) in enumerate(spans))
    dx, dy = x(d["deficit_at"]), y(margin_at(d, d["deficit_at"]))
    g = d["go_ahead"]
    gx, gy = x(g["t"]), y(g["score"][0] - g["score"][1])
    who = (d.get("names", {}).get("go_ahead") if lang == "el" else None) or f'{g["first"]} {g["last"]}'
    shot = T["shot"][lang].get(g["play"], "")
    fin = d["final"]
    period = min(4, d["deficit_at"] // 600)
    end_t = (T["end"] if win == a else T["end_home"])[lang].format(d=d["deficit"], p=T["period"][lang][period])
    head = "".join(f'<span class="ln">{html.escape(l)}</span>' for l in T["head"][lang].format(d=d["deficit"]).split("\n"))
    wc = lambda c: "win" if win == c else ""
    bar = (f'<div class="bar abs"><div class="tm {wc(h)}">{mark(h, 96)}<b>{html.escape(name(h, lang))}</b></div>'
           f'<div class="sc"><b class="{wc(h)}">{fin[0]}</b><i>-</i><b class="{wc(a)}">{fin[1]}</b></div>'
           f'<div class="tm r {wc(a)}"><b>{html.escape(name(a, lang))}</b>{mark(a, 96)}</div></div>')
    svg = f"""<svg class="abs chart" style="left:0;top:0" width="1080" height="1920" viewBox="0 0 1080 1920">
<defs><clipPath id="up"><rect x="0" y="0" width="1080" height="{mid:.1f}"/></clipPath>
<clipPath id="dn"><rect x="0" y="{mid:.1f}" width="1080" height="{1920 - mid:.1f}"/></clipPath>
<clipPath id="reveal"><rect id="rv" x="0" y="0" width="{CX0}" height="1920"/></clipPath></defs>
{grid}<line x1="{CX0}" y1="{mid:.1f}" x2="{CX1}" y2="{mid:.1f}" stroke="#ffffff55" stroke-width="3"/>
<text x="{CX0}" y="{CY0 - 26}" class="side">▲ {html.escape(name(h, lang))}</text>
<text x="{CX0}" y="{CY1 + 110}" class="side">▼ {html.escape(name(a, lang))}</text>
<path d="{path}" fill="none" stroke="#ffffff30" stroke-width="5" stroke-linejoin="round"/>
<g clip-path="url(#reveal)">
 <path d="{area}" fill="{hc}" fill-opacity=".5" clip-path="url(#up)"/>
 <path d="{area}" fill="{ac}" fill-opacity=".5" clip-path="url(#dn)"/>
 <path d="{path}" fill="none" stroke="{C['accent']}" stroke-width="7" stroke-linejoin="round"/>
</g>
<g class="lab">{labels}</g>
<g id="mk-d" opacity="0"><circle cx="{dx:.1f}" cy="{dy:.1f}" r="18" fill="{C['bg']}" stroke="{C['fg']}" stroke-width="6"/></g>
<g id="mk-g" opacity="0"><line x1="{gx:.1f}" y1="{TAG_Y + 92}" x2="{gx:.1f}" y2="{gy - 22:.1f}" stroke="{C['accent']}" stroke-width="3" stroke-dasharray="6 8"/>
 <circle cx="{gx:.1f}" cy="{gy:.1f}" r="20" fill="{C['accent']}"/>
 <circle id="ring" cx="{gx:.1f}" cy="{gy:.1f}" r="20" fill="none" stroke="{C['accent']}" stroke-width="6"/></g>
</svg>"""

    def tag(cls, px, py, txt, sub):
        s2 = f"<span>{html.escape(sub)}</span>" if sub else ""
        return f'<div class="tag abs {cls}" style="left:{px:.0f}px;top:{py:.0f}px"><b>{html.escape(txt)}</b>{s2}</div>'
    # "Down": beside its point, on the far side from the centre line; "Ahead for good": in the band above the chart
    below = dy > mid and dy + 130 < CY1   # under its point, unless that would cover the quarter labels
    dtag = tag("td", dx, dy + 26 if below else dy - 118, T["down"][lang].format(d=d["deficit"]), name(win, lang))
    gtag = tag("tg", gx, TAG_Y, T["ahead"][lang], f"{who} · {shot}" if shot else who)
    css = f"""
@font-face {{ font-family: F; font-weight: 500; src: url({FONTS}/FiraSansExtraCondensed-Medium.ttf); }}
@font-face {{ font-family: F; font-weight: 700; src: url({FONTS}/FiraSansExtraCondensed-Bold.ttf); }}
@font-face {{ font-family: F; font-weight: 900; src: url({FONTS}/FiraSansExtraCondensed-Black.ttf); }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:1080px; height:1920px; overflow:hidden; }}
body {{ font-family:F, sans-serif; color:{C['fg']}; background:{C['bg']}; position:relative; }}
em {{ font-style:normal; color:{C['accent']}; }}
.abs {{ position:absolute; }}
.top {{ left:72px; top:96px; font-weight:700; font-size:26px; letter-spacing:.12em; text-transform:uppercase; color:{C['muted']}; }}
.top b {{ color:{C['fg']}; font-weight:900; }} .brand {{ display:inline-flex; align-items:center; gap:.4em; }}
.brand svg {{ width:1.15em; height:1.15em; }}
.kicker {{ left:72px; top:156px; }}
.kicker span {{ background:{C['accent']}; color:{C['bg']}; font-weight:900; font-size:34px; letter-spacing:.06em; text-transform:uppercase; padding:4px 16px; }}
.head {{ left:72px; right:72px; top:214px; font-weight:900; font-size:104px; line-height:.95; text-transform:uppercase; }}
.head .ln {{ display:block; white-space:nowrap; }}
.bar {{ left:56px; right:56px; top:470px; height:130px; display:flex; align-items:center; gap:18px; padding:0 22px; background:#ffffff0d; border-radius:18px; }}
.tm {{ flex:1; display:flex; align-items:center; gap:16px; min-width:0; }} .tm.r {{ justify-content:flex-end; }}
.tm b {{ font-weight:900; font-size:40px; text-transform:uppercase; white-space:nowrap; color:{C['muted']}; }}
.tm.win b {{ color:{C['fg']}; }}
.sc {{ display:flex; align-items:center; gap:12px; font-weight:900; font-size:72px; }}
.sc b {{ color:{C['muted']}; }} .sc b.win {{ color:{C['accent']}; }} .sc i {{ font-style:normal; color:{C['muted']}; }}
.mark {{ flex:none; border-radius:50%; background:#fff; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 10px #0008; }}
.mark img {{ width:72%; height:72%; object-fit:contain; }}
.mark span {{ font-weight:900; font-size:150%; color:#111; }}
.live {{ left:72px; right:72px; top:630px; display:flex; justify-content:space-between; align-items:baseline; font-weight:900; }}
.live .clk {{ font-size:56px; color:{C['muted']}; font-variant-numeric:tabular-nums; }}
.live .run {{ font-size:72px; font-variant-numeric:tabular-nums; }}
.chart text {{ font-family:F; font-weight:700; font-size:34px; fill:{C['muted']}; letter-spacing:.06em; }}
.chart text.side {{ font-size:28px; text-transform:uppercase; }}
.tag {{ transform:translateX(-50%); text-align:center; opacity:0; white-space:nowrap; }}
.tag b {{ display:inline-block; font-weight:900; font-size:46px; line-height:1; text-transform:uppercase; padding:6px 14px; border-radius:8px; }}
.tag span {{ display:block; margin-top:8px; font-weight:700; font-size:28px; color:{C['fg']}; letter-spacing:.03em; text-shadow:0 2px 8px #000; }}
.td b {{ background:{C['fg']}; color:{C['bg']}; }} .tg b {{ background:{C['accent']}; color:{C['bg']}; }}
.end {{ left:72px; right:72px; top:1700px; text-align:center; font-weight:900; font-size:60px; line-height:1.05; text-transform:uppercase; }}
.end .ln {{ display:block; }}
"""
    lines = "".join(f'<span class="ln">{ln}</span>' for ln in rich(end_t).split("<br>"))
    fit = ("<script>"
           "for (const el of document.querySelectorAll('.head .ln')) { let fs = 104; while (el.scrollWidth > 936 && fs > 50) { fs -= 2; el.style.fontSize = fs + 'px'; } }"
           "for (const el of document.querySelectorAll('.tm b')) { let fs = 40; while (el.scrollWidth > el.parentNode.clientWidth - 112 && fs > 22) { fs -= 2; el.style.fontSize = fs + 'px'; } }"
           "for (const el of document.querySelectorAll('.tag')) { const r = el.getBoundingClientRect(); let dx = 0;"
           " if (r.left < 40) dx = 40 - r.left; if (r.right > 1040) dx = 1040 - r.right; el.dataset.dx = dx;"
           " el.style.transform = 'translateX(calc(-50% + ' + dx + 'px))'; }"
           "</script>")
    body = f"""<div class="stage abs" style="inset:0">{parquet(1080, 1920)}<div class="abs" style="inset:0;background:{C['bg']}C0"></div>
<div class="top abs"><span class="brand">{centre_disc(C['accent'])}<b>{html.escape(BRAND['name'][lang])}</b></span></div>
<div class="kicker abs"><span>{html.escape(T['kicker'][lang].format(n=d['round']))}</span></div>
<div class="head abs">{head}</div>{bar}
<div class="live abs"><span class="clk">00:00</span><span class="run">0-0</span></div>
{svg}{dtag}{gtag}<div class="end abs">{lines}</div></div>{fit}"""
    script = """
const INTRO = %(intro)d, DRAW = %(draw)d, END = %(end)d, OUTRO = %(outro)d, LEN = %(len)d, X0 = %(x0)d, X1 = %(x1)d;
const LINE = %(line)s, TD = %(td)d, TG = %(tg)d;
const ease = 'cubic-bezier(.2,.8,.2,1)', pop = 'cubic-bezier(.3,1.6,.5,1)';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
function anim(el, frames, delay, dur, easing, fill) { el.animate(frames, {delay, duration: dur, fill: fill || 'both', easing: easing || ease}).pause(); }
const at = gt => INTRO + DRAW * gt / LEN;  // the Reel's moment for a game second
function tagIn(el, t) {
  const tx = 'translateX(calc(-50%% + ' + (el.dataset.dx || 0) + 'px))';
  anim(el, [{opacity: 0, transform: tx + ' scale(.6)'}, {opacity: 1, transform: tx}], t, 400, pop);
}
function setup() {
  anim($('#mk-d'), [{opacity: 0}, {opacity: 1}], at(TD), 200, 'linear');
  tagIn($('.td'), at(TD));
  anim($('#mk-g'), [{opacity: 0}, {opacity: 1}], at(TG), 150, 'linear');
  anim($('#ring'), [{r: 20, opacity: 1}, {r: 90, opacity: 0}], at(TG), 700);
  tagIn($('.tg'), at(TG) + 80);
  $$('.end .ln').forEach((el, i) => anim(el, [{opacity: 0, transform: 'translateY(50px)'}, {opacity: 1, transform: 'none'}], END + 200 + i * 260, 420));
  anim($('.stage'), [{opacity: 1}, {opacity: 0}], OUTRO - 180, 180, 'linear', 'forwards');
  const outro = $('.outro');
  anim(outro, [{opacity: 0, transform: 'translateY(60px)'}, {opacity: 1, transform: 'none'}], OUTRO, 260);
  const parts = [...outro.children];
  anim(parts[0], [{opacity: 0, transform: 'scale(.6) rotate(-90deg)'}, {opacity: 1, transform: 'none'}], OUTRO + 100, 600);
  parts.slice(1).forEach((el, k) => anim(el, [{opacity: 0, transform: 'translateY(70px)'}, {opacity: 1, transform: 'none'}], OUTRO + 350 + k * 120, 420));
}
const pad = n => String(n).padStart(2, '0');
function seek(ms) {
  document.getAnimations().forEach(a => { a.currentTime = ms; });
  const gt = Math.max(0, Math.min(LEN, (ms - INTRO) / DRAW * LEN));   // the game clock
  $('#rv').setAttribute('width', X0 + (X1 - X0) * gt / LEN + 4);
  let s = [0, 0];
  for (const p of LINE) { if (p[0] <= gt) s = [p[1], p[2]]; else break; }
  $('.clk').textContent = pad(Math.floor(gt / 60)) + ':' + pad(Math.floor(gt %% 60));
  $('.run').textContent = s[0] + '-' + s[1];
}
""" % dict(intro=INTRO * 1000, draw=(end - INTRO) * 1000, end=end * 1000, outro=(total - render_reel.OUTRO) * 1000,
           len=L, x0=CX0, x1=CX1, line=json.dumps(d["line"]), td=d["deficit_at"], tg=g["t"])
    doc = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>{css}{render_reel.outro_css()}</style></head>'
           f'<body>{body}{render_reel.outro_html(lang)}<script>{script}</script></body></html>')
    return doc, total


def soundtrack(folder, lang, total, out):
    """A big TV sports theme of our own (the owner's choice, 2026-12-19), synthesized in sfx.py (Broadcast): a timpani
    roll swells under the first frame; the theme (brass, strings, a driving rock beat, 132 BPM) plays while the game
    draws; a dark minor brass hit on the deepest deficit; on the go-ahead basket a crash, timpani and the full brass
    with the crowd's "yeeei!"; on the final buzzer the last big chord; the outro chord."""
    import numpy as np
    import render_reel
    from sfx import D, RATE, THEME, Broadcast
    d = json.loads((folder / "comeback.json").read_text())
    end, _ = timeline(d)
    L = length(d)
    at = lambda gt: INTRO + (end - INTRO) * gt / L
    m = Broadcast(total, seed=29)
    q = 60 / 132
    # the first frame: a timpani roll on D swelling into the downbeat, strings underneath
    m.put(m.roll(73.4, INTRO, .55), 0)
    m.put(m.strings([D["D4"], D["F#4"], D["A4"]], INTRO + .3, .05), 0)
    # the theme, from the downbeat to the buzzer
    m.put(m.crash(.35), INTRO)
    m.put(m.brass_chord([D["D4"], D["F#4"], D["A4"]], .5, .5), INTRO)
    m.put(m.timpani(73.4, 1.0, .6), INTRO)
    t0, b = INTRO, 0
    while t0 < end - .05:
        m.rock_bar(t0, q, .75, root=73.42 if b % 2 == 0 else 61.74 * 1.0)
        m.put(m.strings([D["D4"], D["F#4"], D["A4"]] if b % 2 == 0 else [D["B3"], D["D4"], D["G4"]], 4 * q, .05), t0)
        t0 += 4 * q
        b += 1
    for beat, note, beats in THEME:
        t = INTRO + beat * q
        if t < end - .1:
            m.put(m.brass(D[note], min(beats * q, end - t), .45), t)
    # the deepest deficit: a dark minor brass hit and low timpani
    td = at(d["deficit_at"])
    m.put(m.brass_chord([D["Bb4"] / 2, D["D4"], D["F4"]], .7, .55), td)
    m.put(m.timpani(58.3, 1.2, .8), td)
    # the go-ahead basket: crash, timpani and the full brass, the crowd yelling
    tg = at(d["go_ahead"]["t"])
    m.put(m.crash(.55), tg)
    m.put(m.timpani(73.4, 1.2, .9), tg)
    m.put(m.brass_chord([D["D4"], D["F#4"], D["A4"], D["D5"]], .9, .65), tg)
    m.put(m.yeeei(2.6, .45, voices=28), tg)
    # the final buzzer and the last big chord
    bz = np.arange(int(.6 * RATE)) / RATE
    m.put(.14 * np.sign(np.sin(2 * np.pi * 196 * bz)) * np.minimum(1, (.6 - bz) / .05), end)
    m.put(m.crash(.5, 2.6), end + .05)
    m.put(m.timpani(73.4, 1.6, .9), end + .05)
    m.put(m.brass_chord([D["D4"], D["F#4"], D["A4"], D["D5"], D["F#5"]], 2.4, .7), end + .05)
    m.put(m.strings([D["D4"], D["A4"], D["D5"]], 2.6, .06), end + .05)
    m.chord(total - render_reel.OUTRO + .1, gain=.06)
    return m.write(out)


def captions(folder):
    """post.en.md (X + Instagram) and post.el.md (Instagram) from comeback.json: data only, in the usual voice."""
    import countdown
    d = json.loads((folder / "comeback.json").read_text())
    h, a, win = d["home"], d["away"], d["winner"]
    lose = a if win == h else h
    fin, n, dfc = d["final"], d["round"], d["deficit"]
    g = d["go_ahead"]
    q = min(4, d["deficit_at"] // 600)
    who_en = f'{g["first"]} {g["last"]}'
    who_el = d.get("names", {}).get("go_ahead") or who_en
    shot_en, shot_el = T["shot"]["en"].get(g["play"], "basket"), T["shot"]["el"].get(g["play"], "καλάθι")
    score = f"{name(h, 'en')} {fin[0]}-{fin[1]} {name(a, 'en')}"
    score_el = f"{name(h, 'el')} {fin[0]}-{fin[1]} {name(a, 'el')}"
    ot = " in overtime" if d["overtimes"] else ""
    where_en = "on the road" if win == a else "at home"
    where_el = "εκτός έδρας" if win == a else "εντός έδρας"
    tg = countdown.tags(h, a)
    club = CLUBS[win].get("hashtag")
    x = " ".join(tg["x"] + ([club] if club else []))
    ig = " ".join(dict.fromkeys(tg["ig"] + ([club] if club else []) +
                                ["#EuroLeagueBasketball", "#Basketball", "#Comeback", f"#Round{n}", "#ParquetHoops"]))
    ig_el = " ".join(dict.fromkeys(tg["ig_el"] + ["#μπάσκετ", "#ανατροπή", "#ParquetHoops"]))
    sc = lambda s: f"{s[0]}-{s[1]}"
    (folder / "post.en.md").write_text(f"""# Round {n}: comeback of the round

## X
From {dfc} down to the win. 🔥

{name(win, 'en')} trailed by {dfc} in the {T['period']['en'][q]}.
{who_en}'s {shot_en} put them ahead for good at {sc(g['score'])}.
Final{ot}: {score}

{x}

## Instagram caption
From {dfc} down to the win. 🔥

{name(win, 'en')} were {dfc} behind {name(lose, 'en')} in the {T['period']['en'][q]}.
They came back. {who_en}'s {shot_en} made it {sc(g['score'])}, and they never trailed again.
Final{ot}: {score}. A win {where_en}.

The comeback of round {n}. Did you see it coming? 👇

{ig}
""")
    (folder / "post.el.md").write_text(f"""# {n}η αγωνιστική: η ανατροπή

## Instagram caption
Από το -{dfc} στη νίκη. 🔥

{name(win, 'el')}: στο -{dfc} στην {T['period']['el'][q]}. Και γύρισε το ματς.
Μπροστά για πάντα: {who_el}, {shot_el} για το {sc(g['score'])}.
Τελικό{' στην παράταση' if d['overtimes'] else ''}: {score_el}. Νίκη {where_el}.

Η ανατροπή της {n}ης αγωνιστικής. Την περίμενες; 👇

{ig_el}
""")
    print(folder / "post.en.md", folder / "post.el.md")


def pick(season):
    """Saturday (after the round): the latest fully played round's comeback -> comebacks/<season>/round-NN/ with
    captions, queued (approved) for the coming Sunday at POST_AT on both Instagram accounts as Reels (grid too) and
    the English video on X. A round whose best comeback scores under MIN_DRAMA gets no Reel. Work already done is
    skipped, so the kick and the clock can both start it."""
    import subprocess
    import sys
    games = get(f"/v2/competitions/E/seasons/{season}/games")["data"]
    by = {}
    for g in games:
        by.setdefault(g["round"], []).append(g["played"])
    done = [r for r, p in by.items() if all(p)]
    if not done:
        print("No fully played round yet")
        return
    rnd = max(done)
    folder = ROOT / "comebacks" / season / f"round-{rnd:02d}"
    if (folder / "comeback.json").exists():
        d = json.loads((folder / "comeback.json").read_text())
        print(f"Already picked: {folder.relative_to(ROOT)}")
    else:
        d = get_comeback(folder, season, rnd)
    if d.get("drama", 0) < MIN_DRAMA:
        print(f"No comeback big enough in round {rnd} (drama {d.get('drama')} < {MIN_DRAMA}): no Reel this week")
        return
    if not (folder / "post.en.md").exists():
        captions(folder)
    queue = [sys.executable, str(ROOT / "scripts" / "publish_queue.py")]
    if folder.relative_to(ROOT).as_posix() not in subprocess.run(queue + ["list"], capture_output=True, text=True).stdout:
        today = dt.datetime.now(ATHENS).date()
        sunday = today + dt.timedelta(days=(6 - today.weekday()) % 7)
        subprocess.run(queue + ["add", str(folder.relative_to(ROOT)), f"{sunday} {POST_AT}", "--langs", "reel-en,reel-el,x"],
                       check=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick")
    p.add_argument("--season", default="E2026")
    c = sub.add_parser("captions")
    c.add_argument("folder")
    g = sub.add_parser("get")
    g.add_argument("folder")
    g.add_argument("--round", type=int)
    g.add_argument("--season", default="E2026")
    a = ap.parse_args()
    if a.cmd == "pick":
        return pick(a.season)
    if a.cmd == "captions":
        return captions((ROOT / a.folder).resolve())
    if a.cmd == "get":
        get_comeback((ROOT / a.folder).resolve(), a.season, a.round)


if __name__ == "__main__":
    main()
