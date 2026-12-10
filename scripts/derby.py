#!/usr/bin/env python3
"""The derby, Panathinaikos v Olympiacos: two ad hoc Reels before the game (the owner's request, 2026-12-10).

  python3 scripts/derby.py get <folder> --game 160 --kind numbers   # writes <folder>/derby.json from the API
  python3 scripts/derby.py get <folder> --game 160 --kind fans

**numbers**: the derby by the numbers. The first frame: both clubs in their colours with crest, name and table
position, and the tale-of-the-tape labels (the preview); then each row fills (record, home/away, points scored and
allowed per game, last five), then the history: every EuroLeague meeting of the current run lights up in the winner's
colours, a counter runs, the other side's last win, and a closing question.
**fans**: the anticipation. Athens in green and red, flares twinkling, our own drums and a crowd that builds: one line
at a time ("Tomorrow night." / "Green against red." / ...), "The derby." with a roar, then "Pick a side." (the day word
is computed when the Reel renders, i.e. at publish time).

Both are data only (positions, records, scores and the arena's capacity from the EuroLeague API, in derby.json); the
lines are ours. render_reel.py renders them (at publish time) with our own synthesized sound (sfx.py).
"""
import argparse
import datetime as dt
import html
import json
import pathlib
import time
import zoneinfo

from brand_mark import centre_disc
from lineup import mark
from race import rich
from render_brand import parquet
from render_cards import BRAND, CLUBS, FONTS, ROOT
from round_digest import get

ATHENS = zoneinfo.ZoneInfo("Europe/Athens")
DAYS = {"en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "el": ["Δευ", "Τρι", "Τετ", "Πεμ", "Παρ", "Σαβ", "Κυρ"]}
MONTHS = {"en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
          "el": ["Ιαν", "Φεβ", "Μαρ", "Απρ", "Μαΐ", "Ιουν", "Ιουλ", "Αυγ", "Σεπ", "Οκτ", "Νοε", "Δεκ"]}
ARENA = {"TELEKOM CENTER ATHENS": {"en": "OAKA", "el": "ΟΑΚΑ"}, "PEACE AND FRIENDSHIP STADIUM": {"en": "SEF", "el": "ΣΕΦ"}}
CITY = {"PAN": {"en": "Athens", "el": "Αθήνα"}, "OLY": {"en": "Piraeus", "el": "Πειραιάς"}}
GEN = {"PAN": "του Παναθηναϊκού", "OLY": "του Ολυμπιακού"}   # Greek genitive
ACC = {"PAN": "τον Παναθηναϊκό", "OLY": "τον Ολυμπιακό"}     # Greek accusative
DAYS_FULL = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
             "el": ["Δευτέρα", "Τρίτη", "Τετάρτη", "Πέμπτη", "Παρασκευή", "Σάββατο", "Κυριακή"]}
CITY_IN = {"PAN": "στην Αθήνα", "OLY": "στον Πειραιά"}     # Greek "in <city>"


def tip(g):
    from round_status import tip as t
    return t(g)


def name(code, lang):
    return CLUBS[code].get(lang) or CLUBS[code]["en"]


def ordinal(n, lang):
    if lang == "el":
        return f"{n}ος"
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def arena(d, lang):
    return ARENA.get(d["venue"].upper(), {}).get(lang) or d["venue"].title()


def get_derby(folder, season, game, kind):
    """The game, both clubs' table rows and every EuroLeague meeting the API has (seasons back to 2010, one call each,
    a second apart) -> derby.json."""
    games = get(f"/v2/competitions/E/seasons/{season}/games")["data"]
    g = next(x for x in games if x["gameCode"] == game)
    home, away = g["local"]["club"]["code"], g["road"]["club"]["code"]
    played = [x["round"] for x in games if x["played"]]
    table = {t["club"]["code"]: t for t in get(f"/v3/competitions/E/seasons/{season}/rounds/{max(played)}/basicstandings")["teams"]}

    def row(c):
        t = table[c]
        mine = sorted([x for x in games if x["played"] and c in (x["local"]["club"]["code"], x["road"]["club"]["code"])], key=tip)
        res = []
        for x in mine:
            me, op = ("local", "road") if x["local"]["club"]["code"] == c else ("road", "local")
            res.append("W" if x[me]["score"] > x[op]["score"] else "L")
        streak = 0
        for r in reversed(res):
            if r != res[-1]:
                break
            streak += 1
        return {"position": t["position"], "won": t["gamesWon"], "lost": t["gamesLost"], "home": t["homeRecord"],
                "away": t["awayRecord"], "ppg": round(t["pointsFor"] / t["gamesPlayed"], 1),
                "opp_ppg": round(t["pointsAgainst"] / t["gamesPlayed"], 1), "form": res[-5:], "streak": [res[-1], streak]}

    meetings = []
    for y in range(int(season[1:]), 2009, -1):
        s = f"E{y}"
        try:
            gs = games if s == season else get(f"/v2/competitions/E/seasons/{s}/games")["data"]
        except Exception:
            continue
        for x in gs:
            if x["played"] and {x["local"]["club"]["code"], x["road"]["club"]["code"]} == {home, away}:
                meetings.append({"date": tip(x).astimezone(ATHENS).strftime("%Y-%m-%d"), "season": s,
                                 "phase": (x.get("phaseType") or {}).get("code"), "home": x["local"]["club"]["code"],
                                 "hs": x["local"]["score"], "away": x["road"]["club"]["code"], "as": x["road"]["score"],
                                 "venue": (x.get("venue") or {}).get("name") or ""})
        if s != season:
            time.sleep(1)
    meetings.sort(key=lambda m: m["date"])
    winner = lambda m: m["home"] if m["hs"] > m["as"] else m["away"]
    run_team, run = (winner(meetings[-1]), 0) if meetings else (None, 0)
    for m in reversed(meetings):
        if winner(m) != run_team:
            break
        run += 1
    other_win = next((m for m in reversed(meetings) if winner(m) != run_team), None)
    venue = g.get("venue") or {}
    d = {"kind": kind, "season": season, "round": g["round"], "game": game, "home": home, "away": away,
         "tip": tip(g).isoformat(), "venue": venue.get("name") or "", "capacity": venue.get("capacity"),
         "table": {c: row(c) for c in (home, away)}, "run": {"team": run_team, "n": run},
         "meetings": meetings[-run:] if run else [], "other_win": other_win}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "derby.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    print(folder / "derby.json")
    return d


# ---------------------------------------------------------------------------------------------------------- shared
def when(d, lang):
    t = dt.datetime.fromisoformat(d["tip"]).astimezone(ATHENS)
    return f"{DAYS[lang][t.weekday()]} {t.day} {MONTHS[lang][t.month - 1]} · {t:%H:%M}"


def css_base(C):
    return f"""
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
.kicker {{ left:72px; top:156px; display:flex; align-items:center; gap:18px; }}
.kicker span {{ background:{C['accent']}; color:{C['bg']}; font-weight:900; font-size:34px; letter-spacing:.06em; text-transform:uppercase; padding:4px 16px; }}
.kicker i {{ font-style:normal; font-weight:700; font-size:30px; letter-spacing:.08em; text-transform:uppercase; color:{C['muted']}; }}
.mark {{ flex:none; border-radius:50%; background:#fff; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 14px #000a; }}
.mark img {{ width:72%; height:72%; object-fit:contain; }}
.mark span {{ font-weight:900; font-size:150%; letter-spacing:.04em; color:#111; }}
"""


JS_BASE = """
const ease = 'cubic-bezier(.2,.8,.2,1)', pop = 'cubic-bezier(.3,1.6,.5,1)';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
function anim(el, frames, delay, dur, easing, fill) {
  el.animate(frames, {delay, duration: dur, fill: fill || 'both', easing: easing || ease}).pause();
}
function outroAnim(OUTRO) {
  anim($('.stage'), [{opacity: 1}, {opacity: 0}], OUTRO - 180, 180, 'linear', 'forwards');
  const outro = $('.outro');
  anim(outro, [{opacity: 0, transform: 'translateY(60px)'}, {opacity: 1, transform: 'none'}], OUTRO, 260);
  const parts = [...outro.children];
  anim(parts[0], [{opacity: 0, transform: 'scale(.6) rotate(-90deg)'}, {opacity: 1, transform: 'none'}], OUTRO + 100, 600);
  parts.slice(1).forEach((el, k) => anim(el, [{opacity: 0, transform: 'translateY(70px)'}, {opacity: 1, transform: 'none'}], OUTRO + 350 + k * 120, 420));
}
"""


def page(lang, css, body, script):
    import render_reel
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>{css}{render_reel.outro_css()}</style></head>'
            f'<body>{body}{render_reel.outro_html(lang)}<script>{JS_BASE}{script}</script></body></html>')


# ------------------------------------------------------------------------------------------------- the numbers
N_INTRO, N_ROW, N_ROWS_HOLD = 1.3, 1.0, 1.2      # seconds: the first frame held; per tale-of-the-tape row; after them
N_SWAP, N_TILE = .5, .2                         # to the history; per meeting lighting up
N_TAIL = [.5, 1.0, 1.0, 2.2]                    # the counter, the other side's last win, the question, the hold

T = {
    "kicker": {"en": "Round {n} · The derby", "el": "{n}η αγωνιστική · Το ντέρμπι"},
    "head": {"en": "The derby\nby the numbers", "el": "Το ντέρμπι\nστα νούμερα"},
    "rows": {"en": ["Record", "{h} at home · {a} away", "Points per game", "Allowed per game", "Last 5 games"],
             "el": ["Ρεκόρ", "{h} εντός · {a} εκτός", "Πόντοι ανά αγώνα", "Παθητικό ανά αγώνα", "Τελευταίοι 5 αγώνες"]},
    "hist": {"en": "The last {n} EuroLeague derbies", "el": "Τα τελευταία {n} ντέρμπι στην EuroLeague"},
    "count": {"en": "*{n} in a row* for {team}", "el": "*{n} στη σειρά* για {team}"},
    "f4": {"en": "Final Four", "el": "Final Four"},
}


def n_timeline(d):
    rows_end = N_INTRO + 5 * N_ROW + N_ROWS_HOLD
    tiles = rows_end + N_SWAP + .2
    tail = tiles + len(d["meetings"]) * N_TILE
    end = tail + sum(N_TAIL)
    import render_reel
    return rows_end, tiles, tail, end, end + render_reel.OUTRO


def numbers_doc(folder, lang, d):
    C = BRAND["colors"]
    h, a = d["home"], d["away"]
    th, ta = d["table"][h], d["table"][a]
    rows_end, tiles_at, tail, end, total = n_timeline(d)
    dec = "," if lang == "el" else "."
    num = lambda x: f"{x:.1f}".replace(".", dec)
    pct = lambda w, l: w / max(1, w + l)
    rec = lambda s: tuple(int(x) for x in s.split("-"))
    hh, aa = rec(th["home"]), rec(ta["away"])
    labels = T["rows"][lang]
    form = lambda f: "".join(f'<i class="f {"w" if r == "W" else "l"}">{("Ν" if r == "W" else "Η") if lang == "el" else r}</i>' for r in f)
    # (label, home value, away value, home share, away share): the bars run out from the centre, longer = better
    best_lo = lambda x, y: (y / (x + y), x / (x + y))
    rows = [
        (labels[0], f"{th['won']}-{th['lost']}", f"{ta['won']}-{ta['lost']}", pct(th["won"], th["lost"]), pct(ta["won"], ta["lost"])),
        (labels[1].format(h=name(h, lang), a=name(a, lang)), th["home"], ta["away"], pct(*hh), pct(*aa)),
        (labels[2], num(th["ppg"]), num(ta["ppg"]), th["ppg"] / 100, ta["ppg"] / 100),
        (labels[3], num(th["opp_ppg"]), num(ta["opp_ppg"]), *[.9 * v for v in best_lo(th["opp_ppg"], ta["opp_ppg"])]),
        (labels[4], form(th["form"]), form(ta["form"]), th["form"].count("W") / 5, ta["form"].count("W") / 5),
    ]
    tape = "".join(
        f'<div class="tr" data-t="{(N_INTRO + k * N_ROW) * 1000:.0f}"><div class="lab">{html.escape(lab)}</div>'
        f'<div class="vals"><b class="vh">{vh}</b><div class="bars"><s class="bh" style="width:{sh * 50:.1f}%"></s>'
        f'<s class="ba" style="width:{sa * 50:.1f}%"></s></div><b class="va">{va}</b></div></div>'
        for k, (lab, vh, va, sh, sa) in enumerate(rows))
    side = lambda c, t, cls: (f'<div class="side {cls}" style="--c:{CLUBS[c]["bg"]}">{mark(c, 150)}'
                              f'<b>{html.escape(name(c, lang))}</b><span>{html.escape(ordinal(t["position"], lang))}</span></div>')
    head = "".join(f'<span class="ln">{html.escape(l)}</span>' for l in T["head"][lang].split("\n"))
    run = d["run"]
    tiles = []
    for k, m in enumerate(d["meetings"]):
        y, mo, da = (int(x) for x in m["date"].split("-"))
        w = m["home"] if m["hs"] > m["as"] else m["away"]
        note = f'<em class="note">{T["f4"][lang]}</em>' if m["phase"] == "FF" else ""
        tiles.append(
            f'<div class="mt" data-t="{(tiles_at + k * N_TILE) * 1000:.0f}" style="--w:{CLUBS[w]["bg"]}"><div class="fill"></div>'
            f'<span class="dt">{da} {MONTHS[lang][mo - 1]} {y}</span>{note}'
            f'<span class="sc">{mark(m["home"], 64)}<b class="{"won" if w == m["home"] else ""}">{m["hs"]}</b><i>-</i>'
            f'<b class="{"won" if w == m["away"] else ""}">{m["as"]}</b>{mark(m["away"], 64)}</span></div>')
    ow = d.get("other_win")
    other = ""
    if ow:
        y, mo, da = (int(x) for x in ow["date"].split("-"))
        loser = run["team"]
        winner = ow["home"] if ow["hs"] > ow["as"] else ow["away"]
        place = (f'στο {ARENA[ow["venue"].upper()]["el"]}' if ow["venue"].upper() in ARENA else CITY_IN.get(ow["home"], ""))
        score = f'{max(ow["hs"], ow["as"])}-{min(ow["hs"], ow["as"])}'
        other = ({"en": f"{name(winner, 'en')}' last win: *{da} {MONTHS['en'][mo - 1]} {y}*, {score} in {CITY[ow['home']]['en']}.",
                  "el": f"Τελευταία νίκη {GEN.get(winner, name(winner, 'el'))}: *{da} {MONTHS['el'][mo - 1]} {y}*, {score} {place}."}[lang])
    t = dt.datetime.fromisoformat(d["tip"]).astimezone(ATHENS)
    ask = {"en": f"{DAYS_FULL['en'][t.weekday()]} at {arena(d, 'en')}: *does the run end?*",
           "el": f"{DAYS_FULL['el'][t.weekday()]} στο {arena(d, 'el')}: *θα σπάσει το σερί;*"}[lang]
    count = T["count"][lang].format(n=run["n"], team=ACC.get(run["team"]) if lang == "el" else name(run["team"], lang))
    css = css_base(C) + f"""
.head {{ left:72px; right:72px; top:214px; font-weight:900; font-size:96px; line-height:.98; text-transform:uppercase; }}
.head .ln {{ display:block; white-space:nowrap; }}
.vs {{ left:56px; right:56px; top:450px; height:380px; display:flex; gap:16px; }}
.side {{ flex:1; border-radius:18px; background:linear-gradient(160deg, var(--c), color-mix(in srgb, var(--c) 45%, #000));
  display:flex; flex-direction:column; align-items:center; justify-content:center; gap:10px; box-shadow:inset 0 0 0 2px #ffffff22; }}
.side b {{ font-weight:900; font-size:58px; line-height:1; text-transform:uppercase; }}
.side span {{ font-weight:900; font-size:40px; line-height:1; background:#0009; padding:6px 16px; border-radius:8px; }}
.vsx {{ left:0; right:0; top:600px; text-align:center; }}
.vsx i {{ display:inline-block; font-style:normal; font-weight:900; font-size:44px; background:{C['bg']}; color:{C['accent']};
  padding:8px 14px; border-radius:50%; box-shadow:0 0 0 4px {C['accent']}; }}
.tape {{ left:56px; right:56px; top:880px; display:flex; flex-direction:column; gap:24px; }}
.tr {{ background:#ffffff0b; border-radius:14px; padding:20px 28px 24px; }}
.tr .lab {{ text-align:center; font-weight:700; font-size:32px; letter-spacing:.08em; text-transform:uppercase; color:{C['muted']}; }}
.vals {{ display:flex; align-items:center; gap:22px; margin-top:6px; }}
.vals > b {{ width:250px; flex:none; font-weight:900; font-size:80px; line-height:1; opacity:0; white-space:nowrap; }}
.vals .vh {{ text-align:left; }} .vals .va {{ text-align:right; }}
.bars {{ flex:1; height:22px; position:relative; }}
.bars s {{ position:absolute; top:0; height:100%; border-radius:9px; }}
.bars .bh {{ right:50%; background:{CLUBS[h]['bg']}; transform-origin:right; box-shadow:inset 0 0 0 2px #ffffff33; }}
.bars .ba {{ left:50%; background:{CLUBS[a]['bg']}; transform-origin:left; box-shadow:inset 0 0 0 2px #ffffff33; }}
.f {{ display:inline-block; width:44px; height:56px; margin-right:5px; border-radius:6px; font-style:normal; font-size:36px;
  line-height:56px; text-align:center; }}
.va .f {{ margin:0 0 0 4px; }}
.f.w {{ background:{C['accent']}; color:{C['bg']}; }} .f.l {{ background:#ffffff22; color:{C['muted']}; }}
.hist {{ left:56px; right:56px; top:214px; opacity:0; }}
.hist h2 {{ font-weight:900; font-size:64px; line-height:1; text-transform:uppercase; margin:0 16px 26px; }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
.mt {{ position:relative; border-radius:14px; background:#ffffff0b; padding:16px 22px 18px; overflow:hidden; }}
.mt .fill {{ position:absolute; inset:0; background:linear-gradient(120deg, var(--w), color-mix(in srgb, var(--w) 40%, #000)); opacity:0; }}
.mt > *:not(.fill) {{ position:relative; }}
.mt .dt {{ display:block; font-weight:700; font-size:28px; letter-spacing:.06em; text-transform:uppercase; color:#ffffffcc; }}
.mt .note {{ position:absolute; right:18px; top:12px; font-weight:900; font-size:22px; letter-spacing:.06em; text-transform:uppercase; color:{C['accent']}; }}
.mt .sc {{ display:flex; align-items:center; gap:14px; margin-top:8px; }}
.mt .sc b {{ font-weight:900; font-size:62px; line-height:1; color:#ffffff99; min-width:76px; text-align:center; }}
.mt .sc b.won {{ color:#fff; }}
.mt .sc i {{ font-style:normal; font-weight:900; font-size:40px; color:#ffffff88; }}
.mt:last-child:nth-child(odd) {{ grid-column:1 / -1; justify-self:center; width:calc(50% - 7px); }}
.count {{ left:72px; right:72px; text-align:center; font-weight:900; font-size:96px; line-height:1; text-transform:uppercase; }}
.line {{ left:90px; right:90px; text-align:center; font-weight:900; font-size:56px; line-height:1.08; text-transform:uppercase; }}
"""
    body = f"""<div class="stage abs" style="inset:0">{parquet(1080, 1920)}<div class="abs" style="inset:0;background:{C['bg']}BB"></div>
<div class="top abs"><span class="brand">{centre_disc(C['accent'])}<b>{html.escape(BRAND['name'][lang])}</b></span></div>
<div class="kicker abs"><span>{html.escape(T['kicker'][lang].format(n=d['round']))}</span><i>{html.escape(when(d, lang))}</i></div>
<div class="a-scr"><div class="head abs">{head}</div>
<div class="vs abs">{side(h, th, 'h')}{side(a, ta, 'a')}</div><div class="vsx abs"><i>VS</i></div>
<div class="tape abs">{tape}</div></div>
<div class="hist abs"><h2>{html.escape(T['hist'][lang].format(n=run['n']))}</h2><div class="grid">{''.join(tiles)}</div></div>
<div class="count abs" data-n="{run['n']}">{rich(count)}</div>
<div class="line abs l1">{rich(other)}</div><div class="line abs l2">{rich(ask)}</div></div>
<script>
for (const el of document.querySelectorAll('.head .ln, .hist h2, .side b')) {{ let fs = parseFloat(getComputedStyle(el).fontSize);
  const w = el.classList.contains('ln') ? 936 : el.parentNode.clientWidth - 30;
  while (el.scrollWidth > w && fs > 24) {{ fs -= 2; el.style.fontSize = fs + 'px'; }} }}
const g = document.querySelector('.hist').getBoundingClientRect();  // the tail sits under the grid
let y = 214 + g.height + 40;
for (const el of document.querySelectorAll('.count, .l1, .l2')) {{ el.style.top = y + 'px'; y += el.getBoundingClientRect().height + 34; }}
</script>"""
    script = """
const SWAP = %(swap)d, TAIL = %(tail)d, OUTRO = %(outro)d, GAP = %(gap)s;
function setup() {
  $$('.tr').forEach(r => {
    const t = +r.dataset.t;
    r.querySelectorAll('.vals > b').forEach((b, i) => anim(b, [{opacity: 0, transform: `translateX(${i ? 60 : -60}px)`}, {opacity: 1, transform: 'none'}], t, 380));
    anim(r.querySelector('.bh'), [{transform: 'scaleX(0)'}, {transform: 'none'}], t + 120, 600);
    anim(r.querySelector('.ba'), [{transform: 'scaleX(0)'}, {transform: 'none'}], t + 120, 600);
    anim(r, [{background: '#ffffff0b'}, {background: '#ffffff22'}, {background: '#ffffff0b'}], t, 700, 'linear');
  });
  anim($('.a-scr'), [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateY(-80px)'}], SWAP, 450, ease, 'forwards');
  anim($('.hist'), [{opacity: 0, transform: 'translateY(80px)'}, {opacity: 1, transform: 'none'}], SWAP + 250, 450);
  $$('.mt').forEach(m => {
    const t = +m.dataset.t;
    anim(m.querySelector('.fill'), [{opacity: 0}, {opacity: 1}], t, 200, 'linear');
    anim(m, [{transform: 'none'}, {transform: 'scale(1.05)', offset: .4}, {transform: 'none'}], t, 380);
  });
  anim($('.count'), [{opacity: 0, transform: 'scale(.7)'}, {opacity: 1, transform: 'none'}], TAIL, 420, pop);
  anim($('.l1'), [{opacity: 0, transform: 'translateY(50px)'}, {opacity: 1, transform: 'none'}], TAIL + GAP[0], 420);
  anim($('.l2'), [{opacity: 0, transform: 'translateY(50px)'}, {opacity: 1, transform: 'none'}], TAIL + GAP[0] + GAP[1], 420);
  outroAnim(OUTRO);
}
function seek(ms) { document.getAnimations().forEach(a => { a.currentTime = ms; }); }
""" % dict(swap=rows_end * 1000, tail=tail * 1000, outro=(total - __import__("render_reel").OUTRO) * 1000,
           gap=json.dumps([N_TAIL[0] * 1000, N_TAIL[1] * 1000]))
    return page(lang, css, body, script), total


def numbers_sound(d, total, out):
    import render_reel
    from sfx import Mix
    rows_end, tiles, tail, end, _ = n_timeline(d)
    m = Mix(total, seed=21)
    bed = m.noise(end + 1)
    m.put(.12 * (m.lowpass(bed, 10) - m.lowpass(bed, 60)), 0)  # a quiet arena murmur
    for k in range(5):
        t = N_INTRO + k * N_ROW
        m.swoosh(t - .15, .14, .22)
        m.put(.55 * m.knock(1), t)
        f = 392 * 2 ** (k * 2 / 12)
        m.put(.22 * m.tone(f, f, .3, .1), t + .02)
    m.swoosh(rows_end, .2, .45)
    for k in range(len(d["meetings"])):  # each meeting of the run: a hit, a step higher
        t = tiles + k * N_TILE
        m.put(.5 * m.knock(1), t)
        f = 330 * 2 ** (k / 12)
        m.put(.16 * m.tone(f, f, .22, .08), t)
    m.put(.6 * m.tone(110, 45, .9, .3), tail)
    m.put(.3 * m.tone(220, 220, .6, .25), tail + N_TAIL[0] + N_TAIL[1])
    m.chord(total - render_reel.OUTRO + .1)
    return m.write(out)


# ---------------------------------------------------------------------------------------------------- the fans
F_INTRO, F_LINE, F_DERBY, F_CLOCK = 1.4, 1.25, 2.5, 2.5    # seconds: first frame; per line; "The derby."; "Pick a side."


def day_word(d, lang, now=None):
    """'Tonight' / 'Tomorrow night' / 'Friday night', from the moment the Reel renders (i.e. publish time)."""
    t = dt.datetime.fromisoformat(d["tip"]).astimezone(ATHENS)
    now = (now or dt.datetime.now(ATHENS)).astimezone(ATHENS)
    days = (t.date() - now.date()).days
    if days <= 0:
        return {"en": "Tonight.", "el": "Απόψε."}[lang]
    if days == 1:
        return {"en": "Tomorrow night.", "el": "Αύριο το βράδυ."}[lang]
    return {"en": f"{['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][t.weekday()]} night.",
            "el": f"{['Δευτέρα', 'Τρίτη', 'Τετάρτη', 'Πέμπτη', 'Παρασκευή', 'Σάββατο', 'Κυριακή'][t.weekday()]} βράδυ."}[lang]


def fan_lines(d, lang):
    h, a = d["home"], d["away"]
    th, ta = d["table"][h], d["table"][a]
    gc, rc = CLUBS[h]["bg"], CLUBS[a]["bg"]
    pos = sorted([(th["position"], h), (ta["position"], a)])
    cap = f"{d['capacity']:,}".replace(",", "." if lang == "el" else ",") if d.get("capacity") else ""
    if lang == "el":
        lines = [day_word(d, lang),
                 f'<span style="color:{gc}">Πράσινο</span> απέναντι στο <span style="color:{rc}">κόκκινο</span>.',
                 f'{CITY[h]["el"]} απέναντι {CITY_IN[a]}.',
                 f'Ο {pos[0][0]}ος απέναντι στον {pos[1][0]}ο.']
        if cap:
            lines.append(f'{cap} θέσεις στο {arena(d, "el")}.')
    else:
        lines = [day_word(d, lang),
                 f'<span style="color:{gc}">Green</span> against <span style="color:{rc}">red</span>.',
                 f'{CITY[h]["en"]} against {CITY[a]["en"]}.',
                 f'{ordinal(pos[0][0], "en").capitalize()} against {ordinal(pos[1][0], "en")}.']
        if cap:
            lines.append(f'{cap} seats at {arena(d, "en")}.')
    return lines


def f_timeline(d, lang):
    import render_reel
    n = len(fan_lines(d, lang))
    derby = F_INTRO + n * F_LINE
    clock = derby + F_DERBY
    end = clock + F_CLOCK
    return derby, clock, end, end + render_reel.OUTRO


def fans_doc(folder, lang, d):
    C = BRAND["colors"]
    h, a = d["home"], d["away"]
    gc, rc = CLUBS[h]["bg"], CLUBS[a]["bg"]
    lines = fan_lines(d, lang)
    derby, clock, end, total = f_timeline(d, lang)
    import random
    rnd = random.Random(11)
    flares = "".join(  # flares and phone lights in the stands: twinkling specks, each in its half's colour
        f'<i class="fl" style="left:{x:.0f}px;top:{y:.0f}px;--s:{s:.0f}px;--c:{c};animation-delay:-{rnd.random() * 2:.2f}s;'
        f'--d:{rnd.uniform(.9, 2.2):.2f}s"></i>'
        for x, y, s, c in ((x, rnd.uniform(1250, 1880), rnd.uniform(4, 11), "#ffffff" if rnd.random() < .45 else (gc if x < 540 else rc))
                           for x in (rnd.uniform(0, 1080) for _ in range(130))))
    title = {"en": "The derby", "el": "Το ντέρμπι"}[lang]
    pick_side = {"en": "Pick a side.", "el": "Με ποιον είσαι;"}[lang]
    fx = f'{when(d, lang)} · {arena(d, lang)}'
    css = css_base(C) + f"""
.half {{ top:0; bottom:0; width:60%; }}
.half.h {{ left:-10%; background:linear-gradient(180deg, {gc}00 0%, {gc}55 45%, {gc}DD 100%); clip-path:polygon(0 0, 100% 0, 70% 100%, 0 100%); }}
.half.a {{ right:-10%; background:linear-gradient(180deg, {rc}00 0%, {rc}55 45%, {rc}DD 100%); clip-path:polygon(30% 0, 100% 0, 100% 100%, 0 100%); }}
.fl {{ position:absolute; width:var(--s); height:var(--s); border-radius:50%; background:var(--c); box-shadow:0 0 calc(var(--s) * 2.5) var(--c);
  animation:tw var(--d) ease-in-out infinite alternate; }}
@keyframes tw {{ from {{ opacity:.15; transform:scale(.6); }} to {{ opacity:1; transform:scale(1.1); }} }}
.big {{ left:60px; right:60px; top:250px; text-align:center; font-weight:900; font-size:170px; line-height:.9; text-transform:uppercase; }}
.fix {{ left:60px; right:60px; top:440px; text-align:center; font-weight:700; font-size:36px; letter-spacing:.08em; text-transform:uppercase; color:{C['fg']}; }}
.duo {{ left:0; right:0; top:520px; display:flex; justify-content:center; align-items:center; gap:46px; }}
.duo .mark {{ box-shadow:0 0 0 8px var(--c), 0 0 60px var(--c); }}
.duo i {{ font-style:normal; font-weight:900; font-size:64px; color:{C['accent']}; }}
.names {{ left:60px; right:60px; top:790px; display:flex; justify-content:space-between; font-weight:900; font-size:44px; text-transform:uppercase; }}
.names b {{ width:46%; text-align:center; }}
.say {{ left:60px; right:60px; top:930px; height:300px; }}
.say p {{ position:absolute; inset:0; display:flex; align-items:center; justify-content:center; text-align:center;
  font-weight:900; font-size:96px; line-height:1; text-transform:uppercase; opacity:0; }}
.say p.derby {{ font-size:180px; color:{C['accent']}; }}
.flash {{ inset:0; background:#fff; opacity:0; }}
.clock {{ left:60px; right:60px; top:920px; text-align:center; opacity:0; }}
.clock {{ top:960px; }}
.clock p {{ font-weight:900; font-size:120px; line-height:1; text-transform:uppercase; color:{C['accent']}; }}
"""
    says = "".join(f'<p data-t="{(F_INTRO + k * F_LINE) * 1000:.0f}"><span>{l}</span></p>' for k, l in enumerate(lines))
    body = f"""<div class="stage abs" style="inset:0">{parquet(1080, 1920)}<div class="abs" style="inset:0;background:{C['bg']}AA"></div>
<div class="half h abs"></div><div class="half a abs"></div><div class="crowd abs" style="inset:0">{flares}</div>
<div class="top abs"><span class="brand">{centre_disc(C['accent'])}<b>{html.escape(BRAND['name'][lang])}</b></span></div>
<div class="kicker abs"><span>{html.escape(T['kicker'][lang].format(n=d['round']).split(' · ')[0])}</span></div>
<div class="big abs">{html.escape(title)}</div><div class="fix abs">{html.escape(fx)}</div>
<div class="duo abs"><div style="--c:{gc}">{mark(h, 230)}</div><i>VS</i><div style="--c:{rc}">{mark(a, 230)}</div></div>
<div class="names abs"><b>{html.escape(name(h, lang))}</b><b>{html.escape(name(a, lang))}</b></div>
<div class="say abs">{says}<p class="derby" data-t="{derby * 1000:.0f}">{html.escape(title)}.</p></div>
<div class="clock abs"><p>{pick_side}</p></div>
<div class="flash abs"></div></div>
<script>
for (const el of document.querySelectorAll('.say p, .big')) {{ let fs = parseFloat(getComputedStyle(el).fontSize);
  while ((el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > 300) && fs > 40) {{ fs -= 4; el.style.fontSize = fs + 'px'; }} }}
</script>"""
    script = """
const LINE = %(line)d, DERBY = %(derby)d, CLOCK = %(clock)d, OUTRO = %(outro)d;
function setup() {
  const ps = $$('.say p');
  ps.forEach((p, i) => {
    const t = +p.dataset.t, last = i === ps.length - 1;
    anim(p, [{opacity: 0, transform: 'scale(1.25)', filter: 'blur(8px)'}, {opacity: 1, transform: 'none', filter: 'none'}], t, 320, ease, 'both');
    if (!last) anim(p, [{opacity: 1}, {opacity: 0, transform: 'translateY(-40px)'}], t + LINE - 200, 200, 'linear', 'forwards');
  });
  const dp = $('.say p.derby');
  anim(dp, [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'scale(.9)'}], CLOCK - 250, 250, 'linear', 'forwards');
  anim($('.flash'), [{opacity: 0}, {opacity: .55, offset: .1}, {opacity: 0}], DERBY, 700, 'linear');
  anim($('.half.h'), [{transform: 'none'}, {transform: 'translateX(4%%)'}, {transform: 'none'}], DERBY, 900);
  anim($('.half.a'), [{transform: 'none'}, {transform: 'translateX(-4%%)'}, {transform: 'none'}], DERBY, 900);
  $$('.duo > div').forEach((el, i) => anim(el, [{transform: 'none'}, {transform: 'scale(1.12)'}, {transform: 'none'}], DERBY + i * 120, 700, pop));
  anim($('.clock'), [{opacity: 0, transform: 'translateY(60px)'}, {opacity: 1, transform: 'none'}], CLOCK, 420);
  anim($('.clock p'), [{opacity: 0, transform: 'scale(.7)'}, {opacity: 1, transform: 'none'}], CLOCK, 420, pop);
  outroAnim(OUTRO);
}
function seek(ms) {
  document.getAnimations().forEach(a => { a.pause(); a.currentTime = ms; });  // the flares' CSS twinkle too
}
""" % dict(line=F_LINE * 1000, derby=derby * 1000, clock=clock * 1000, outro=(total - __import__("render_reel").OUTRO) * 1000)
    return page(lang, css, body, script), total


def fans_sound(d, lang, total, out):
    """Our own trap beat (the owner's choice, 2026-12-10), synthesized here like every Reel sound: 144 BPM, so each
    line (1.25 s) is three beats. Before the drop: a dark minor bell motif, ticking hi-hats, a soft 808 and a crowd
    that builds, then a riser and a snare roll, a breath of silence, and the drop on "The derby.": a sliding 808, kick
    and clap, rolling hats, an air horn and a roar. "Pick a side." lands on a downbeat; the beat runs into the outro
    and fades under its chord."""
    import numpy as np
    import render_reel
    from sfx import Mix, RATE
    derby, clock, end, _ = f_timeline(d, lang)
    m = Mix(total, seed=5)
    q = 60 / 144                      # a beat; a 16th is q / 4
    s16 = q / 4
    t_ = m.t

    def env(n, a, tau):
        tt = t_(n)
        return np.minimum(1, tt / a) * np.exp(-tt / tau)

    def b808(f, dur, slide_to=None, g=1.0):  # a sub bass with a pitch drop on the attack, saturated so phones hear it
        n = int(dur * RATE)
        tt = t_(n)
        f_t = f * (1 + 1.6 * np.exp(-tt / .03))
        if slide_to:
            f_t = f_t * (slide_to / f) ** np.clip((tt - dur * .55) / (dur * .35), 0, 1)
        x = np.sin(2 * np.pi * np.cumsum(f_t) / RATE)
        x = np.tanh(2.6 * x) * env(n, .003, dur * .6)
        x[-200:] *= np.linspace(1, 0, 200)
        return g * x

    def kick(g=1.0):
        n = int(.22 * RATE)
        tt = t_(n)
        x = np.sin(2 * np.pi * np.cumsum(55 + 140 * np.exp(-tt / .025)) / RATE) * np.exp(-tt / .07)
        return g * np.tanh(2 * x)

    def clap(g=1.0):
        n = int(.25 * RATE)
        x = m.noise(.25)
        x = x - m.lowpass(x, 6)
        e = np.zeros(n)
        for k, o in enumerate((0, .011, .022)):  # three hands, then the room
            i = int(o * RATE)
            e[i:] += (.8 if k < 2 else 1) * np.exp(-t_(n - i) / (.012 if k < 2 else .09))
        return g * x * e

    def hat(g=1.0, open_=False):
        x = m.noise(.12 if open_ else .05)
        x = x - m.lowpass(x, 2)
        return g * x * np.exp(-t_(len(x)) / (.045 if open_ else .012))

    def bell(f, dur=.5, g=1.0):  # a dark pluck: a few odd harmonics, fast decay
        n = int(dur * RATE)
        tt = t_(n)
        x = sum(a * np.sin(2 * np.pi * f * h * tt) for h, a in ((1, 1), (2, .35), (3, .18), (4.2, .08)))
        return g * x * env(n, .004, .22)

    def pad(fs, dur, g=1.0):
        n = int(dur * RATE)
        tt = t_(n)
        x = sum(np.sin(2 * np.pi * f * tt + .3 * np.sin(2 * np.pi * .7 * tt)) for f in fs)
        return g * x * np.minimum(1, tt / .4) * np.minimum(1, (dur - tt) / .4)

    C2, Eb2, F2, G2, Ab1, Bb1 = 65.41, 77.78, 87.31, 98.0, 51.91, 58.27
    MOTIF = [523.3, 622.3, 784.0, 622.3, 830.6, 784.0, 622.3, 587.3]   # C5 Eb5 G5 Eb5 Ab5 G5 Eb5 D5, in 8ths
    bars_pre = int(np.floor(derby / (4 * q)))         # whole bars that fit before the drop, ending on it
    start = derby - bars_pre * 4 * q
    # --- before the drop -------------------------------------------------------------------------------------
    for b in range(bars_pre):
        t0 = start + b * 4 * q
        last = b == bars_pre - 1
        build = (b + 1) / bars_pre
        m.put(pad([130.8, 155.6, 196.0] if b % 2 == 0 else [103.8, 130.8, 155.6], 4 * q, .05), t0)
        for k, f in enumerate(MOTIF):
            m.put(bell(f, g=.10 + .05 * build), t0 + k * 2 * s16)
        if b >= 1 and not last:
            m.put(b808(C2 if b % 2 else Ab1 * 1.26, 2 * q, g=.35 * build), t0)
        for k in range(16 if not last else 12):
            if k % 2 == 0 or (b >= 1 and k in (13, 15)):
                m.put(hat(.10 + .08 * build), t0 + k * s16)
        if b >= 1 and not last:
            m.put(clap(.35), t0 + 2 * q)
        if last:  # the riser and a snare roll into the drop, then a breath of silence
            n = int(4 * q * RATE)
            x = m.noise(4 * q)
            sweep = x - m.lowpass(x, 3)
            m.put(.25 * sweep * np.linspace(0, 1, n) ** 2, t0)
            for k in range(12):
                m.put(clap(.08 + .3 * k / 12), t0 + 2 * q + k * (2 * q - s16 * 2) / 12)
    # the crowd under it all, building to the drop
    x = m.noise(derby + .2)
    crowd = m.lowpass(m.lowpass(x, 40), 20)
    m.put((.4 + 3.5 * np.clip(t_(len(x)) / derby, 0, 1) ** 1.5) * crowd, 0)
    # --- the drop ---------------------------------------------------------------------------------------------
    post_end = total - .3
    bars_post = int(np.ceil((post_end - derby) / (4 * q)))
    bass = [(0, C2, 1.5 * q, None), (6, C2, q, Eb2), (10, G2 / 2 * 1.0, q * .9, None), (12, Bb1, 1.2 * q, Ab1)]
    for b in range(bars_post):
        t0 = derby + b * 4 * q
        fade = 1 if t0 < end else max(0, 1 - (t0 - end) / (post_end - end + .01))
        for k, f, dur, to in bass:
            m.put(b808(f, dur, to, g=.9 * fade), t0 + k * s16)
        for k in (0, 7, 10):
            m.put(kick(.8 * fade), t0 + k * s16)
        m.put(clap(.75 * fade), t0 + 2 * q)
        for k in range(16):  # 8ths, with 16th and 32nd rolls at the end of each half-bar
            m.put(hat(.16 * fade), t0 + k * s16)
            if k in (6, 7, 14, 15):
                m.put(hat(.12 * fade), t0 + k * s16 + s16 / 2)
        m.put(hat(.12 * fade, True), t0 + 3 * q + s16 * 2)
        for k, f in enumerate(MOTIF):
            m.put(bell(f, g=.12 * fade), t0 + k * 2 * s16)
        m.put(pad([130.8, 155.6, 196.0] if b % 2 == 0 else [103.8, 130.8, 155.6], 4 * q, .06 * fade), t0)
    r = m.noise(3.0)
    roar = m.lowpass(m.lowpass(r, 25), 12) * np.minimum(1, t_(len(r)) / .1) * m.decay(len(r), 1.2)
    m.put(2.0 * roar, derby)
    n = int(1.1 * RATE)
    tt = t_(n)
    horn = sum(np.sign(np.sin(2 * np.pi * f * tt + 3 * np.sin(2 * np.pi * 5 * tt))) for f in (233, 294, 349))
    horn = m.lowpass(horn, 8) * np.minimum(1, tt / .04) * np.minimum(1, (1.1 - tt) / .15)
    m.put(.13 * horn, derby)
    m.put(b808(C2 / 2 * 1.0, 1.2, g=.5), clock)   # "Pick a side." on a deep 808 hit
    m.chord(total - render_reel.OUTRO + .1, gain=.09)
    return m.write(out)


# ------------------------------------------------------------------------------------------------------ render
def reel_document(folder, lang):
    d = json.loads((folder / "derby.json").read_text())
    return numbers_doc(folder, lang, d) if d["kind"] == "numbers" else fans_doc(folder, lang, d)


def soundtrack(folder, lang, total, out):
    d = json.loads((folder / "derby.json").read_text())
    return numbers_sound(d, total, out) if d["kind"] == "numbers" else fans_sound(d, lang, total, out)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("get")
    g.add_argument("folder")
    g.add_argument("--game", type=int, required=True)
    g.add_argument("--kind", choices=["numbers", "fans"], required=True)
    g.add_argument("--season", default="E2026")
    a = ap.parse_args()
    get_derby((ROOT / a.folder).resolve(), a.season, a.game, a.kind)


if __name__ == "__main__":
    main()
