#!/usr/bin/env python3
"""Best team in every stat: a Reel about the round's teams, category by category (best attack, best defense, best
from three, best from two, most assists, most rebounds, most blocks), from every game's box score.

The first frame shows the title and the seven categories, each with an empty crest slot (the preview); then the rows
fill in one by one: the leader's crest, name, opponent and score, and the number counting up. Then a line on the round
(the club that led the most categories, or how many different clubs led one) and the brand outro. With our own
synthesized sound (sfx.py).

  python3 scripts/teamstats.py pick [--season E2026]                        # Saturday (teams.yml): the latest round, queued for 22:00
  python3 scripts/teamstats.py get <folder> [--round N] [--season E2026]   # a round's numbers -> <folder>/teams.json + captions
  python3 scripts/render_reel.py <folder> <lang>                            # cards/<lang>/reel.mp4

Every Saturday at 22:00 Athens after a finished round, published without approval (the owner's decision, 2026-12-05):
Reels on both Instagram accounts (grid too) and the English video on X. One API call for the round's games, then one
per game (its box score), a second apart.
"""
import argparse
import html
import json
import pathlib
import time

from brand_mark import centre_disc
from lineup import mark
from race import rich
from render_brand import parquet
from render_cards import BRAND, CLUBS, FONTS, ROOT
from round_digest import get

KICKER = {"en": "Round {n}", "el": "{n}η αγωνιστική"}
HEAD = {"en": "Best team\nin every stat", "el": "Η καλύτερη ομάδα\nσε κάθε στατιστικό"}
VS = {"en": "vs {opp} · {score}", "el": "vs {opp} · {score}"}
TEAMS = {"en": "{k} teams", "el": "{k} ομάδες"}
MIN_3PA, MIN_2PA = 15, 20  # attempts, for the shooting percentages
POST_AT = "22:00"          # Athens, Saturday (the owner's choice, 2026-12-05)
# key, label, unit (per language), decimals; "best" picks the leader's value
CATS = [
    ("attack", {"en": "Best attack", "el": "Καλύτερη επίθεση"}, {"en": "points", "el": "πόντοι"}, 0),
    ("defense", {"en": "Best defense", "el": "Καλύτερη άμυνα"}, {"en": "points allowed", "el": "πόντοι παθητικό"}, 0),
    ("three", {"en": "Best from three", "el": "Καλύτερο τρίποντο"}, {"en": "{m}/{a} threes", "el": "{m}/{a} τρίποντα"}, 1),
    ("two", {"en": "Best from two", "el": "Καλύτερο δίποντο"}, {"en": "{m}/{a} twos", "el": "{m}/{a} δίποντα"}, 1),
    ("assists", {"en": "Most assists", "el": "Περισσότερες ασίστ"}, {"en": "assists", "el": "ασίστ"}, 0),
    ("rebounds", {"en": "Most rebounds", "el": "Περισσότερα ριμπάουντ"}, {"en": "rebounds", "el": "ριμπάουντ"}, 0),
    ("blocks", {"en": "Most blocks", "el": "Περισσότερα κοψίματα"}, {"en": "blocks", "el": "κοψίματα"}, 0),
]
INTRO, STEP, END_GAP, HOLD = 1.3, 1.9, 0, 3.2   # seconds; a row is one bar of the beat (4 beats at 126 BPM)
TOP, ROW = 478, 132                              # px: the first row's y; per row


def get_round(folder, season, rnd=None, games=None):
    games = games or get(f"/v2/competitions/E/seasons/{season}/games")["data"]
    if rnd is None:  # the latest fully played round
        rounds = {}
        for g in games:
            rounds.setdefault(g["round"], []).append(g["played"])
        rnd = max(r for r, played in rounds.items() if all(played))
    teams = []
    for g in [g for g in games if g["round"] == rnd and g["played"]]:
        box = get(f"/v2/competitions/E/seasons/{season}/games/{g['gameCode']}/stats")
        time.sleep(1)
        sides = {"local": g["local"], "road": g["road"]}
        for side, other in (("local", "road"), ("road", "local")):
            t = box[side]["total"]
            teams.append({"code": sides[side]["club"]["code"], "opp": sides[other]["club"]["code"],
                          "pts": int(t["points"]), "allowed": int(box[other]["total"]["points"]),
                          "fg3": [int(t["fieldGoalsMade3"]), int(t["fieldGoalsAttempted3"])],
                          "fg2": [int(t["fieldGoalsMade2"]), int(t["fieldGoalsAttempted2"])],
                          "ast": int(t["assistances"]), "reb": int(t["totalRebounds"]), "blk": int(t["blocksFavour"])})
    d = {"season": season, "round": rnd, "teams": teams, "cats": leaders(teams)}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "teams.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    posts(folder, d)
    print(f"{folder.relative_to(ROOT) if folder.is_relative_to(ROOT) else folder}: round {rnd}, {len(teams) // 2} games")
    return d


def leaders(teams):
    """Each category's leader(s): value, and every team sharing it (a tie shows all of them)."""
    pct = lambda m, a: round(m / a * 100, 1) if a else 0
    score = {
        "attack": lambda t: t["pts"], "defense": lambda t: -t["allowed"],
        "three": lambda t: pct(*t["fg3"]) if t["fg3"][1] >= MIN_3PA else -1,
        "two": lambda t: pct(*t["fg2"]) if t["fg2"][1] >= MIN_2PA else -1,
        "assists": lambda t: t["ast"], "rebounds": lambda t: t["reb"], "blocks": lambda t: t["blk"],
    }
    out = {}
    for key, *_ in CATS:
        best = max(score[key](t) for t in teams)
        tied = [t for t in teams if score[key](t) == best]
        if key in ("three", "two") and len(tied) > 1:  # same percentage: more makes wins
            fg = "fg3" if key == "three" else "fg2"
            most = max(t[fg][0] for t in tied)
            tied = [t for t in tied if t[fg][0] == most]
        out[key] = {"value": abs(best), "teams": [t["code"] for t in tied]}
    return out


def team(d, code):
    return next(t for t in d["teams"] if t["code"] == code)


def unit(d, key, code, lang):
    u = next(c[2] for c in CATS if c[0] == key)[lang]
    t = team(d, code)
    if key in ("three", "two"):
        m, a = t["fg3" if key == "three" else "fg2"]
        return u.format(m=m, a=a)
    return u


def fmt(v, dec, lang):
    s = f"{v:.{dec}f}" + ("%" if dec else "")
    return s.replace(".", ",") if lang == "el" else s


def summary(d, lang):
    """The closing line: the club that led the most categories, or how many different clubs led one."""
    count = {}
    for c in d["cats"].values():
        for code in c["teams"]:
            count[code] = count.get(code, 0) + 1
    top = max(count.values())
    best = [c for c, k in count.items() if k == top]
    name = lambda c: CLUBS[c].get(lang) or CLUBS[c]["en"]
    n = len(CATS)
    if top >= 2 and len(best) == 1:
        return {"en": f"Team of the round:\n*{name(best[0])}*, best in {top} of {n}.",
                "el": f"Η ομάδα της αγωνιστικής:\n*{name(best[0])}*, πρώτη σε {top} από τις {n}."}[lang]
    if top >= 2:
        names = " & ".join(name(c) for c in best)
        return {"en": f"Shared at the top:\n*{names}*, {top} each.", "el": f"Μοιράζονται την κορυφή:\n*{names}*, από {top}."}[lang]
    return {"en": f"{n} stats,\n*{len(count)} different teams.*", "el": f"{n} στατιστικά,\n*{len(count)} διαφορετικές ομάδες.*"}[lang]


def posts(folder, d):
    n = d["round"]
    def lines(lang, sep):
        out = []
        for key, label, _, dec in CATS:
            c = d["cats"][key]
            who = " & ".join(CLUBS[x].get(lang) or CLUBS[x]["en"] for x in c["teams"])
            out.append(f"{label[lang]}: {who} {fmt(c['value'], dec, lang)}")
        return out
    en, el = lines("en", ","), lines("el", ".")
    plain = lambda s: s.replace("*", "").replace("\n", " ")
    x = f"Round {n}, stat by stat 📊\n\n" + "\n".join(en) + "\n\n#EuroLeague"
    if len(x) > 280:  # long club names: the first four stats only
        x = f"Round {n}, stat by stat 📊\n\n" + "\n".join(en[:4]) + "\n\n#EuroLeague"
    (folder / "post.en.md").write_text(f"""# Round {n}: best team in every stat

## X
{x}

## Instagram caption
Round {n}, stat by stat. 📊

{chr(10).join(en)}

{plain(summary(d, 'en'))}
Which number surprised you most? 👇

#EuroLeague #EuroLeagueBasketball #Basketball #BasketballEurope #Stats #Round{n} #ParquetHoops
""")
    (folder / "post.el.md").write_text(f"""# {n}η αγωνιστική: η καλύτερη ομάδα σε κάθε στατιστικό

## Instagram caption
Η {n}η αγωνιστική, στατιστικό προς στατιστικό. 📊

{chr(10).join(el)}

{plain(summary(d, 'el'))}
Ποιο νούμερο σε εξέπληξε περισσότερο; 👇

#EuroLeague #μπάσκετ #basketball #EuroLeagueBasketball #στατιστικά #ParquetHoops
""")


def timeline():
    import render_reel
    end = INTRO + len(CATS) * STEP + END_GAP
    return end, end + HOLD + render_reel.OUTRO


def reel_document(folder, lang):
    import render_reel
    C = BRAND["colors"]
    d = json.loads((folder / "teams.json").read_text())
    end, total = timeline()
    name = lambda c: CLUBS[c].get(lang) or CLUBS[c]["en"]
    rows = []
    for k, (key, label, _, dec) in enumerate(CATS):
        c = d["cats"][key]
        codes = c["teams"]
        crests = "".join(mark(x, 84 if len(codes) == 1 else 64) for x in codes[:3])
        if len(codes) == 1:
            t = team(d, codes[0])
            score = f"{t['pts']}-{t['allowed']}"
            who, sub = name(codes[0]), VS[lang].format(opp=name(t["opp"]), score=score)
        else:
            who, sub = (" & ".join(name(x) for x in codes) if len(codes) == 2 else TEAMS[lang].format(k=len(codes))), ""
        rows.append(
            f'<div class="row abs" style="top:{TOP + k * ROW}px" data-t="{(INTRO + k * STEP) * 1000:.0f}" data-v="{c["value"]}" data-dec="{dec}">'
            f'<div class="flash"></div><div class="lab">{html.escape(label[lang])}</div>'
            f'<div class="slot"><div class="q">?</div><div class="crests">{crests}</div></div>'
            f'<div class="who"><b>{html.escape(who)}</b><span>{html.escape(sub)}</span></div>'
            f'<div class="num"><b>&nbsp;</b><i>{html.escape(unit(d, key, codes[0], lang))}</i></div></div>')
    head = "".join(f'<span class="ln">{html.escape(l)}</span>' for l in HEAD[lang].split("\n"))
    games = len(d["teams"]) // 2
    sub = {"en": f"{games} games · 7 stats", "el": f"{games} αγώνες · 7 στατιστικά"}[lang]
    lines = "".join(f'<span class="ln">{l}</span>' for l in rich(summary(d, lang)).split("<br>"))
    css = f"""
@font-face {{ font-family: F; font-weight: 500; src: url({FONTS}/FiraSansExtraCondensed-Medium.ttf); }}
@font-face {{ font-family: F; font-weight: 700; src: url({FONTS}/FiraSansExtraCondensed-Bold.ttf); }}
@font-face {{ font-family: F; font-weight: 900; src: url({FONTS}/FiraSansExtraCondensed-Black.ttf); }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:1080px; height:1920px; overflow:hidden; }}
body {{ font-family:F, sans-serif; color:{C['fg']}; background:{C['bg']}; position:relative; }}
em {{ font-style:normal; color:{C['accent']}; }}
.abs {{ position:absolute; }}
.shade {{ position:absolute; inset:0; background: radial-gradient(ellipse at 50% 40%, {C['bg']}88 0%, {C['bg']}DD 70%, {C['bg']}F5 100%); }}
.top {{ left:72px; top:96px; font-weight:700; font-size:26px; letter-spacing:.12em; text-transform:uppercase; color:{C['muted']}; }}
.top b {{ color:{C['fg']}; font-weight:900; }} .brand {{ display:inline-flex; align-items:center; gap:.4em; }}
.brand svg {{ width:1.15em; height:1.15em; }}
.kicker {{ left:72px; top:156px; display:flex; align-items:center; gap:18px; }}
.kicker span {{ background:{C['accent']}; color:{C['bg']}; font-weight:900; font-size:34px; letter-spacing:.06em; text-transform:uppercase; padding:4px 16px; }}
.kicker i {{ font-style:normal; font-weight:700; font-size:30px; letter-spacing:.08em; text-transform:uppercase; color:{C['muted']}; }}
.head {{ left:72px; right:72px; top:214px; font-weight:900; font-size:96px; line-height:.98; text-transform:uppercase; }}
.head .ln {{ display:block; white-space:nowrap; }}
.row {{ left:56px; right:56px; height:{ROW - 14}px; display:flex; align-items:center; gap:22px; padding:0 22px;
  background:#ffffff0b; border-radius:14px; overflow:hidden; }}
.row .flash {{ position:absolute; inset:0; background:{C['accent']}; opacity:0; }}
.row .lab {{ position:relative; width:230px; flex:none; font-weight:900; font-size:34px; line-height:1; text-transform:uppercase; color:{C['muted']}; }}
.row.on .lab {{ color:{C['fg']}; }}
.slot {{ position:relative; width:150px; height:92px; flex:none; display:flex; align-items:center; justify-content:center; }}
.slot .q {{ position:absolute; width:84px; height:84px; left:33px; top:4px; border-radius:50%; border:4px dashed {C['muted']}88;
  display:flex; align-items:center; justify-content:center; font-weight:900; font-size:46px; color:{C['muted']}; }}
.slot .crests {{ display:flex; gap:6px; opacity:0; }}
.mark {{ flex:none; border-radius:50%; background:#fff; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 10px #0008; }}
.mark img {{ width:72%; height:72%; object-fit:contain; }}
.mark span {{ font-weight:900; font-size:150%; letter-spacing:.04em; color:#111; }}
.who {{ position:relative; flex:1; min-width:0; opacity:0; }}
.who b {{ display:block; font-weight:900; font-size:44px; line-height:1; text-transform:uppercase; white-space:nowrap; }}
.who span {{ display:block; margin-top:6px; font-weight:700; font-size:24px; color:{C['muted']}; white-space:nowrap; letter-spacing:.03em; }}
.num {{ position:relative; flex:none; text-align:right; min-width:150px; }}
.num b {{ display:block; font-weight:900; font-size:64px; line-height:.95; color:{C['accent']}; }}
.num i {{ display:block; font-style:normal; font-weight:700; font-size:20px; letter-spacing:.06em; text-transform:uppercase; color:{C['muted']}; opacity:0; white-space:nowrap; }}
.end {{ left:72px; right:72px; top:1430px; text-align:center; font-weight:900; font-size:66px; line-height:1.02; text-transform:uppercase; }}
.end .ln {{ display:block; }}
"""
    body = f"""<div class="stage abs" style="inset:0">{parquet(1080, 1920)}<div class="shade"></div>
<div class="top abs"><span class="brand">{centre_disc(C['accent'])}<b>{html.escape(BRAND['name'][lang])}</b></span></div>
<div class="kicker abs"><span>{html.escape(KICKER[lang].format(n=d['round']))}</span><i>{html.escape(sub)}</i></div>
<div class="head abs">{head}</div>{''.join(rows)}<div class="end abs">{lines}</div></div>
<script>
for (const el of document.querySelectorAll('.who b, .head .ln')) {{ let fs = parseFloat(getComputedStyle(el).fontSize);
  const w = el.classList.contains('ln') ? 936 : el.parentNode.clientWidth;
  while (el.scrollWidth > w && fs > 24) {{ fs -= 2; el.style.fontSize = fs + 'px'; }} }}
for (const el of document.querySelectorAll('.who span')) {{ let fs = 24;
  while (el.scrollWidth > el.parentNode.clientWidth && fs > 16) {{ fs -= 1; el.style.fontSize = fs + 'px'; }} }}
</script>"""
    script = """
const END = %(end)d, OUTRO = %(outro)d, SEP = %(sep)s;
const ease = 'cubic-bezier(.2,.8,.2,1)', pop = 'cubic-bezier(.3,1.6,.5,1)';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
function anim(el, frames, delay, dur, easing, fill) {
  el.animate(frames, {delay, duration: dur, fill: fill || 'both', easing: easing || ease}).pause();
}
function setup() {
  $$('.row').forEach(r => {
    const t = +r.dataset.t;
    anim(r.querySelector('.flash'), [{opacity: 0}, {opacity: .55, offset: .15}, {opacity: 0}], t, 600, 'linear');
    anim(r.querySelector('.q'), [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'scale(.4) rotate(90deg)'}], t, 200);
    anim(r.querySelector('.crests'), [{opacity: 0, transform: 'scale(.2)'}, {opacity: 1, transform: 'none'}], t + 80, 420, pop);
    anim(r.querySelector('.who'), [{opacity: 0, transform: 'translateX(-50px)'}, {opacity: 1, transform: 'none'}], t + 180, 380);
    anim(r.querySelector('.num i'), [{opacity: 0}, {opacity: 1}], t + 700, 300, 'linear');
  });
  $$('.end .ln').forEach((el, i) => anim(el, [{opacity: 0, transform: 'translateY(60px)'}, {opacity: 1, transform: 'none'}], END + i * 220, 420));
  anim($('.stage'), [{opacity: 1}, {opacity: 0}], OUTRO - 180, 180, 'linear', 'forwards');
  const outro = $('.outro');
  anim(outro, [{opacity: 0, transform: 'translateY(60px)'}, {opacity: 1, transform: 'none'}], OUTRO, 260);
  const parts = [...outro.children];
  anim(parts[0], [{opacity: 0, transform: 'scale(.6) rotate(-90deg)'}, {opacity: 1, transform: 'none'}], OUTRO + 100, 600);
  parts.slice(1).forEach((el, k) => anim(el, [{opacity: 0, transform: 'translateY(70px)'}, {opacity: 1, transform: 'none'}], OUTRO + 350 + k * 120, 420));
}
function seek(ms) {
  document.getAnimations().forEach(a => { a.currentTime = ms; });
  $$('.row').forEach(r => {  // each leader's number counts up over 900 ms once its row is revealed
    const t = +r.dataset.t, v = +r.dataset.v, dec = +r.dataset.dec, b = r.querySelector('.num b');
    r.classList.toggle('on', ms >= t);
    if (ms < t) { b.innerHTML = '&nbsp;'; return; }
    const p = Math.min((ms - t) / 900, 1), x = v * (1 - Math.pow(1 - p, 3));
    b.textContent = dec ? x.toFixed(dec).replace('.', SEP) + '%%' : String(Math.round(x));
  });
}
""" % dict(end=end * 1000, outro=(total - render_reel.OUTRO) * 1000, sep=json.dumps("," if lang == "el" else "."))
    doc = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>{css}{render_reel.outro_css()}</style></head>'
           f'<body>{body}{render_reel.outro_html(lang)}<script>{script}</script></body></html>')
    return doc, total


def soundtrack(folder, lang, total, out):
    """Our own trap beat (the owner's choice, 2026-12-18), from the kit in sfx.py: one bar per row (STEP is four beats,
    about 126 BPM). The first frame builds with the bell motif and a riser; the drop lands on the first row; every row
    a stamp and an 808 on its reveal, the groove growing row by row (hats, then the clap, then the melody and the
    pad); the closing line on an air horn, a deep 808 and a roar; the beat fades under the outro chord."""
    import render_reel
    from sfx import Ab1, Bb1, C2, CHORDS, Eb2, F2, G2, MOTIF, Mix
    end, _ = timeline()
    m = Mix(total, seed=13)
    q = STEP / 4
    lead = INTRO - 2 * q  # the build into the first row
    m.put(m.pad(CHORDS[0], INTRO, .05), 0)
    for k, f in enumerate(MOTIF[4:]):
        m.put(m.bell(f, g=.12), lead + k * q / 2)
    m.put(m.riser(INTRO, .22), 0)
    for k in range(8):
        m.put(m.clap(.06 + .25 * k / 8), lead + k * q / 4)
    roots = [C2, Eb2, F2, G2, Ab1 * 2, Bb1 * 2, C2]   # one 808 note per row, climbing
    for k in range(len(CATS)):
        t = INTRO + k * STEP
        g = .55 + .25 * k / (len(CATS) - 1)
        m.put(m.knock(.5), t)                          # the row's stamp
        bass = [(0, roots[k], 1.5, None), (6, roots[k], 1, None), (10, roots[k] * 1.5, .9, None)]
        m.trap_bar(t, q, g, bass=bass, motif=MOTIF if k >= 2 else None, chord=CHORDS[k % 2] if k >= 4 else None,
                   claps=k >= 1, kicks=(0, 7, 10) if k >= 1 else (0,))
    m.put(m.horn(1.0, .1), end)
    m.put(m.b808(C2 / 2, 1.4, g=.5), end)
    m.put(m.roar(2.4, .8), end)
    bass = [(0, C2, 1.5, None), (6, C2, 1, Eb2), (10, G2 / 2, .9, None), (12, Bb1, 1.2, Ab1)]
    t0, b, outro = end, 0, total - render_reel.OUTRO
    while t0 < total - .3:
        fade = 1 if t0 < outro else max(0, 1 - (t0 - outro) / (total - .3 - outro + .01))
        m.trap_bar(t0, q, .75 * fade, bass=bass, motif=MOTIF, chord=CHORDS[b % 2])
        t0 += 4 * q
        b += 1
    m.chord(outro + .1, gain=.09)
    return m.write(out)


def pick(season):
    """Saturday: the latest fully played round -> teams/<season>/round-NN/ with captions, queued (approved) for today
    at POST_AT on both Instagram accounts as Reels (grid too) and the English video on X. Work already done is skipped,
    so the kick and the clock can both start it."""
    import datetime as dt
    import subprocess
    import sys
    import zoneinfo
    games = get(f"/v2/competitions/E/seasons/{season}/games")["data"]
    rounds = {}
    for g in games:
        rounds.setdefault(g["round"], []).append(g["played"])
    done = [r for r, played in rounds.items() if all(played)]
    if not done:
        print("No fully played round yet")
        return
    rnd = max(done)
    folder = ROOT / "teams" / season / f"round-{rnd:02d}"
    if (folder / "teams.json").exists():
        print(f"Already picked: {folder.relative_to(ROOT)}")
    else:
        get_round(folder, season, rnd, games)
    queue = [sys.executable, str(ROOT / "scripts" / "publish_queue.py")]
    if folder.relative_to(ROOT).as_posix() not in subprocess.run(queue + ["list"], capture_output=True, text=True).stdout:
        today = dt.datetime.now(zoneinfo.ZoneInfo("Europe/Athens")).strftime("%Y-%m-%d")
        subprocess.run(queue + ["add", str(folder.relative_to(ROOT)), f"{today} {POST_AT}", "--langs", "reel-en,reel-el,x"],
                       check=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick")
    p.add_argument("--season", default="E2026")
    g = sub.add_parser("get")
    g.add_argument("folder")
    g.add_argument("--round", type=int)
    g.add_argument("--season", default="E2026")
    a = ap.parse_args()
    if a.cmd == "pick":
        return pick(a.season)
    get_round((ROOT / a.folder).resolve(), a.season, a.round)


if __name__ == "__main__":
    main()
