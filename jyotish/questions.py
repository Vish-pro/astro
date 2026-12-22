"""Answer a question from the charts alone (no AI). Rules: rules/question_tree.yaml and rules/questions.yaml.

Questions come from a tree (rules/question_tree.yaml): main topic > subtopic > guided question,
each with its own houses, karakas and follow-up. Free text is matched to the closest guided
question by keywords. Five cited checks
(natal promise, KP cusp sub-lord, running dasha, double transit window, question-moment chart)
into a band: favourable / mixed / unfavourable. Every sentence comes from a template.
"""
from __future__ import annotations

import re
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import core, kp
from .constants import SIGN_LORD
from .forecast import dasha_chain, dignity

RULES_PATH = Path(__file__).resolve().parent.parent / "rules" / "questions.yaml"
BENEFICS = {"Jupiter", "Venus", "Mercury", "Moon"}
MALEFICS = {"Saturn", "Mars", "Rahu", "Ketu", "Sun"}
ASPECT = {"Jupiter": (5, 7, 9), "Saturn": (3, 7, 10)}
ORD = {1: "1st", 2: "2nd", 3: "3rd"}


def _o(n: int) -> str:
    return ORD.get(n, f"{n}th")


@lru_cache(maxsize=1)
def rules() -> dict:
    """Parsed once; callers must not change it."""
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def _lord_of(chart, house: int) -> str:
    return SIGN_LORD[(chart.lagna_sign + house - 1) % 12]


def _owned(chart, planet: str) -> list[int]:
    return [h for h in range(1, 13) if _lord_of(chart, h) == planet]


def promise(chart, tp: dict) -> tuple[float, str]:
    H = tp["main"]
    L = _lord_of(chart, H)
    hL = chart.house_of(L)
    dg = dignity(L, chart.bodies[L].sign)
    s, bits = 0.0, []
    if hL in (1, 4, 5, 7, 9, 10, 11):
        s += 1; bits.append(f"its lord {L} sits in a strong house ({_o(hL)})")
    elif hL in (6, 8, 12):
        s -= 1; bits.append(f"its lord {L} sits in a hard house ({_o(hL)})")
    else:
        bits.append(f"its lord {L} sits in the {_o(hL)} house")
    if dg in ("exalted", "own sign"):
        s += 1; bits.append(f"{L} is {dg}")
    elif dg == "debilitated":
        s -= 1; bits.append(f"{L} is debilitated")
    occ = [p for p in chart.bodies if p != "Moon" and chart.house_of(p) == H] + \
          (["Moon"] if chart.house_of("Moon") == H else [])
    ben = [p for p in occ if p in BENEFICS]
    mal = [p for p in occ if p in MALEFICS]
    s += min(1.0, 0.5 * len(ben)) - min(1.0, 0.5 * len(mal))
    if ben:
        bits.append("helpful planets in it: " + ", ".join(ben))
    if mal:
        bits.append("hard planets in it: " + ", ".join(mal))
    score = max(-1.5, min(1.5, s / 2))
    return score, f"The {_o(H)} house: " + "; ".join(bits) + "."


def _kp_signifies(kc: dict, planet: str) -> set[int]:
    pl = kc["planets"]
    out = {pl[planet]["house"]} | {h for h, c in kc["cusps"].items() if c["sign_lord"] == planet}
    star = pl[planet]["star_lord"]
    out |= {pl[star]["house"]} | {h for h, c in kc["cusps"].items() if c["sign_lord"] == star}
    if planet in ("Rahu", "Ketu"):  # a node also gives the results of its sign lord (KP Reader)
        lord = SIGN_LORD[["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio",
                          "Sagittarius", "Capricorn", "Aquarius", "Pisces"].index(pl[planet]["sign"])]
        out |= {pl[lord]["house"]} | {h for h, c in kc["cusps"].items() if c["sign_lord"] == lord}
    return out


def kp_promise(chart, tp: dict) -> tuple[float, str]:
    kc = kp.kp_chart(chart.birth)
    sub = kc["cusps"][tp["main"]]["sub_lord"]
    sig = _kp_signifies(kc, sub)
    y, n = sorted(sig & set(tp["yes_houses"])), sorted(sig & set(tp["no_houses"]))
    score = 1.0 if len(y) > len(n) else -1.0 if len(n) > len(y) else 0.0
    word = "supports" if score > 0 else "works against" if score < 0 else "is split on"
    return score, (f"The {_o(tp['main'])} cusp sub-lord {sub} {word} the matter "
                   f"(yes-houses {', '.join(map(str, y)) or 'none'}; no-houses {', '.join(map(str, n)) or 'none'}).")


def _link(chart, planet: str, tp: dict) -> float:
    H = tp["main"]
    houses = set(_owned(chart, planet)) | {chart.house_of(planet)}
    if H in houses:
        return 1.0
    if houses & set(tp["yes_houses"]) or planet in tp["karaka"]:
        return 0.5
    if houses & set(tp["no_houses"]):
        return -0.5
    return 0.0


def dasha_check(chart, tp: dict, when: datetime) -> tuple[float, str, list]:
    chain = dasha_chain(chart, when, 3)
    w = (0.5, 1.0, 0.5)
    s, bits = 0.0, []
    names = ("major", "sub", "sub-sub")
    for i, p in enumerate(chain):
        lk = _link(chart, p.lord, tp)
        s += w[i] * lk
        tag = "directly linked" if lk >= 1 else "linked" if lk > 0 else "pulls the other way" if lk < 0 else "neutral"
        bits.append(f"{names[i]} period {p.lord} ({tag}, to {p.end.astimezone(ZoneInfo(chart.birth.place.tz)):%d %b %Y})")
    return max(-1.5, min(1.5, s)), "Running periods: " + "; ".join(bits) + ".", chain


def _touch(planet: str, p_sign: int, target: int) -> bool:
    if p_sign == target:
        return True
    return any((p_sign + k - 1) % 12 == target for k in ASPECT[planet])


def transit_window(chart, tp: dict, start: datetime, months: int = 18) -> tuple[float, str, tuple | None]:
    """Saturn-Jupiter double transit (both touching by sign or aspect) in the next `months`.

    Level 2: both touch the topic house itself; level 1: they touch only via the house lord's sign.
    A running sub or sub-sub period linked to the topic counts as support. Double transits are
    common, so this check alone never makes a yes: full credit needs the house itself plus support.
    """
    H = tp["main"]
    house_sign = (chart.lagna_sign + H - 1) % 12
    lord_sign = chart.bodies[_lord_of(chart, H)].sign
    step = timedelta(days=10)
    t, end = start, start + timedelta(days=30.44 * months)
    runs, cur = [], None
    while t < end:
        jd = core.jd_ut(t.astimezone(timezone.utc))
        js = core.sign_of(core.planet(jd, "Jupiter", chart.settings).lon)
        ss = core.sign_of(core.planet(jd, "Saturn", chart.settings).lon)
        lvl = 2 if (_touch("Jupiter", js, house_sign) and _touch("Saturn", ss, house_sign)) else \
            1 if any(_touch("Jupiter", js, x) for x in (house_sign, lord_sign)) and \
            any(_touch("Saturn", ss, x) for x in (house_sign, lord_sign)) else 0
        q = 0
        if lvl:
            ch = dasha_chain(chart, t, 3)
            sup = any(_link(chart, p.lord, tp) > 0 for p in ch[1:])
            q = lvl * 2 + (1 if sup else 0)          # 5 best, 2 weakest
        if q and cur is None:
            cur = [t, t, q]
        elif q and cur:
            cur[1], cur[2] = t, max(cur[2], q)
        elif not q and cur:
            runs.append(tuple(cur)); cur = None
        t += step
    if cur:
        runs.append(tuple(cur))
    if not runs:
        return -0.5, f"No Saturn-Jupiter double transit on the {_o(H)} house in the next {months} months.", None
    best = max(runs, key=lambda r: (r[2], -r[0].timestamp()))
    days = (best[0] - start).days
    base = {5: 1.0, 4: 0.5, 3: 0.5, 2: 0.25}[best[2]]
    score = base * (1.0 if days <= 183 else 0.75 if days <= 366 else 0.5)
    tz = ZoneInfo(chart.birth.place.tz)
    win = (best[0].astimezone(tz), best[1].astimezone(tz))
    how = f"the {_o(H)} house itself" if best[2] >= 4 else f"the {_o(H)} house lord's sign"
    extra = ", with a supporting period running" if best[2] % 2 else ", but no supporting period then"
    return round(score, 2), (f"Saturn and Jupiter both touch {how}{extra}, "
                             f"from {win[0]:%b %Y} to {win[1]:%b %Y}."), win


def prashna_check(q: core.Chart, tp: dict) -> tuple[float, str]:
    s, bits = 0.0, []
    mh = q.house_of("Moon")
    if mh in (3, 6, 10, 11):
        s += 0.5; bits.append(f"the Moon is in the {_o(mh)} house, a helping position")
    elif mh in (8, 12):
        s -= 0.5; bits.append(f"the Moon is in the {_o(mh)} house, a weak position")
    else:
        bits.append(f"the Moon is in the {_o(mh)} house")
    ll = SIGN_LORD[q.lagna_sign]
    tl = SIGN_LORD[(q.lagna_sign + tp["main"] - 1) % 12]
    d = (q.bodies[tl].sign - q.bodies[ll].sign) % 12 + 1
    if ll == tl or d in (1, 4, 7, 10, 5, 9):
        s += 0.5; bits.append(f"the question's Lagna lord {ll} and topic lord {tl} are well linked")
    elif d in (6, 8, 2, 12):
        s -= 0.5; bits.append(f"the question's Lagna lord {ll} and topic lord {tl} are poorly linked")
    return s, "At the moment of asking, " + "; ".join(bits) + "."


TREE_PATH = Path(__file__).resolve().parent.parent / "rules" / "question_tree.yaml"
INHERIT = ("main", "give", "deny", "karaka", "base", "who", "kind", "ask", "ask_text", "src", "note")
GOOD_MOON = (1, 3, 6, 7, 10, 11)   # Moon's good transit houses from the natal Moon (Phaladeepika ch. 26)
BAD_MOON = (4, 8, 12)


@lru_cache(maxsize=1)
def tree() -> dict:
    """Parsed once; callers must not change it."""
    return yaml.safe_load(TREE_PATH.read_text(encoding="utf-8"))


def leaves(T: dict | None = None) -> dict[str, dict]:
    """Every guided question with its settings filled in from its subtopic, keyed by id."""
    T = T or tree()
    out = {}
    for ck, cat in T["categories"].items():
        for sk, sub in cat["subs"].items():
            for q in sub["questions"]:
                leaf = {k: sub[k] for k in INHERIT if k in sub}
                leaf.update({k: v for k, v in q.items()})
                leaf.setdefault("base", 1)
                leaf.setdefault("kind", "yesno")
                leaf.update(cat=ck, cat_title=cat["title"], sub=sk, sub_title=sub["title"],
                            cat_words=cat.get("words", []))
                if leaf["id"] in out:
                    raise ValueError(f"duplicate question id {leaf['id']}")
                out[leaf["id"]] = leaf
    return out


def _rot(base: int, h: int) -> int:
    return (base - 1 + h - 1) % 12 + 1


def topic_of(leaf: dict) -> dict:
    """Leaf settings in houses counted from the Lagna (the old topic shape the checks use)."""
    b = leaf["base"]
    return {"main": _rot(b, leaf["main"]), "yes_houses": [_rot(b, h) for h in leaf["give"]],
            "no_houses": [_rot(b, h) for h in leaf["deny"]], "karaka": leaf.get("karaka", []),
            "say_yes": leaf["y"], "say_no": leaf["n"]}


def _common(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def _hits(t: str, toks: list[str], words: list[str]) -> float:
    n = 0.0
    for w in words:
        w = w.lower()
        if " " in w:
            n += 2.0 if f" {w} " in t else 0.0
        elif f" {w} " in t:
            n += 1.0
        elif len(w) > 4 and any(_common(k, w) >= max(4, max(len(w), len(k)) - 3) for k in toks):
            n += 0.75
    return n


def match(text: str, T: dict | None = None) -> list[tuple[float, dict]]:
    """Guided questions ranked by keyword fit (best first). Empty when nothing fits."""
    T = T or tree()
    t = " " + re.sub(r"[^a-z ]", " ", text.lower()) + " "
    toks = t.split()
    ranked = []
    for leaf in leaves(T).values():
        own = _hits(t, toks, leaf.get("w", []))
        if own == 0 or (leaf.get("who") and not any(w in toks for w in leaf["who"])):
            continue
        about = 3.0 if leaf.get("who") else 0.0      # the person named outweighs synonym counts
        if toks and toks[0] == "when":                # a "when" question prefers the timing questions
            about += 2.0 if leaf["kind"] == "when" else 0.0
        ranked.append((own + about + 0.5 * _hits(t, toks, leaf["cat_words"]), leaf))
    ranked.sort(key=lambda x: (-x[0], x[1]["base"] != 1))   # ties: questions about yourself first
    return ranked


def match_topic(text: str) -> str | None:
    """Id of the best-fitting guided question, or None."""
    r = match(text)
    return r[0][1]["id"] if r else None


def left_out(text: str, T: dict | None = None) -> str | None:
    T = T or tree()
    toks = re.sub(r"[^a-z ]", " ", text.lower()).split()
    hit = any((k == w) if len(w) <= 4 else k.startswith(w) for w in T["leave_out_words"] for k in toks)
    return T["leave_out_text"] if hit else None


def date_check(chart, tp: dict, when: datetime) -> tuple[float, str]:
    """Transits on the person's event date: double transit on the house, and the Moon's gochara."""
    H = tp["main"]
    house_sign = (chart.lagna_sign + H - 1) % 12
    lord_sign = chart.bodies[_lord_of(chart, H)].sign
    jd = core.jd_ut(when.astimezone(timezone.utc))
    js = core.sign_of(core.planet(jd, "Jupiter", chart.settings).lon)
    ss = core.sign_of(core.planet(jd, "Saturn", chart.settings).lon)
    ms = core.sign_of(core.planet(jd, "Moon", chart.settings).lon)
    s, bits = 0.0, []
    if _touch("Jupiter", js, house_sign) and _touch("Saturn", ss, house_sign):
        s += 0.75; bits.append(f"Saturn and Jupiter both touch the {_o(H)} house")
    elif any(_touch("Jupiter", js, x) for x in (house_sign, lord_sign)) and \
            any(_touch("Saturn", ss, x) for x in (house_sign, lord_sign)):
        s += 0.25; bits.append(f"Saturn and Jupiter both touch the {_o(H)} house lord's sign")
    else:
        s -= 0.25; bits.append(f"no Saturn-Jupiter double transit on the {_o(H)} house")
    mh = (ms - chart.bodies["Moon"].sign) % 12 + 1
    if mh in GOOD_MOON:
        s += 0.25; bits.append(f"the Moon passes the {_o(mh)} house from your Moon, a good day")
    elif mh in BAD_MOON:
        s -= 0.25; bits.append(f"the Moon passes the {_o(mh)} house from your Moon, a weaker day")
    else:
        bits.append(f"the Moon passes the {_o(mh)} house from your Moon")
    tz = ZoneInfo(chart.birth.place.tz)
    return s, f"On {when.astimezone(tz):%d %b %Y}: " + "; ".join(bits) + "."


def answer(chart, question: str | None = None, asked_at: datetime | None = None,
           place: core.Place | None = None, qid: str | None = None, event: datetime | None = None) -> dict:
    """Answer a guided question (by id) or free text (matched to the closest guided question).

    event: optional date the person gives (interview, hearing, result); the transit check then
    looks at that date instead of scanning the next 18 months.
    """
    R, T = rules(), tree()
    L = leaves(T)
    if question and (msg := left_out(question, T)):
        return {"question": question, "topic": None, "text": msg}
    if qid:
        if qid not in L:
            return {"question": question, "topic": None, "text": f"No guided question with id {qid}."}
        leaf = L[qid]
    else:
        ranked = match(question or "", T)
        if not ranked:
            cats = ", ".join(c["title"] for c in T["categories"].values())
            return {"question": question, "topic": None,
                    "text": "I could not match this question to a guided question. Main topics: " + cats
                            + ". Pick one from the menu to see its questions."}
        leaf = ranked[0][1]
    tp = topic_of(leaf)
    tz = ZoneInfo(chart.birth.place.tz)
    now = asked_at or datetime.now(tz)
    place = place or chart.birth.place
    qchart = core.natal_chart(core.Birth("question", now.astimezone(ZoneInfo(place.tz)).replace(tzinfo=None), place),
                              chart.settings)
    when = event or now
    parts = {"promise": promise(chart, tp), "kp": kp_promise(chart, tp)}
    d_s, d_t, _ = dasha_check(chart, tp, when)
    parts["dasha"] = (d_s, d_t)
    if event:
        parts["transit"] = date_check(chart, tp, event)
        win = (event.astimezone(tz), event.astimezone(tz))
    else:
        t_s, t_t, win = transit_window(chart, tp, now)
        parts["transit"] = (t_s, t_t)
    parts["prashna"] = prashna_check(qchart, tp)
    total = round(sum(v[0] for v in parts.values()), 2)
    b = R["bands"]
    pr, ds = parts["promise"][0], parts["dasha"][0]
    # Classical order: the chart must promise it, the period must give it, the transit times it.
    if total >= b["favourable"] and pr >= b["need_promise"] and ds >= b["need_dasha"]:
        band = "favourable"
    elif total < b["mixed"] or (pr < 0 and ds <= 0):
        band = "unfavourable"
    else:
        band = "mixed"
    say = leaf["y"] if band == "favourable" else leaf["n"] if band == "unfavourable" else _mixed_say(parts)
    if event:
        window = f"around {event.astimezone(tz):%d %b %Y}"
    elif win:
        a, b2 = f"{win[0]:%b %Y}", f"{win[1]:%b %Y}"
        window = a if a == b2 else f"{a} to {b2}"
    else:
        window = "no strong window in the next 18 months"
    asked = question or leaf["q"]
    head = [f"Question: {asked}", f"Read as: {leaf['cat_title']} > {leaf['sub_title']} > {leaf['q']}"]
    if leaf["kind"] == "when":
        head.append(f"Answer: {leaf['y'] if win else leaf['n']}. Likely window: {window}. "
                    f"Strength of the promise: {band}.")
    else:
        head += [f"Verdict: {band}. {say}.", f"Likely window: {window}."]
    base = f" Houses are counted from the {_o(leaf['base'])} house." if leaf["base"] != 1 else ""
    lines = head + ["Why:"] + [f"- {parts[k][1]}" for k in ("promise", "kp", "dasha", "transit", "prashna")] + \
        [f"Score {total}. Favourable needs {b['favourable']} or more with the chart promising it and a linked "
         f"period running; below {b['mixed']} is unfavourable.{base}"]
    if leaf.get("note"):
        lines.append(leaf["note"])
    lines.append("This is a likelihood from chart rules, not a certainty.")
    return {"question": asked, "topic": leaf["id"], "category": leaf["cat"], "sub": leaf["sub"], "band": band,
            "score": total, "window": window, "kind": leaf["kind"],
            "checks": {k: {"score": v[0], "text": v[1]} for k, v in parts.items()}, "text": "\n".join(lines)}


CHECK_WORDS = {"promise": "your birth chart", "kp": "the sub-lord check", "dasha": "the period you are running",
               "transit": "the planets' current movement", "prashna": "the moment you asked"}


def _mixed_say(parts: dict) -> str:
    """A mixed verdict in plain words: what supports it and what holds it back."""
    best = max(parts, key=lambda k: parts[k][0])
    worst = min(parts, key=lambda k: parts[k][0])
    if parts[best][0] > 0 and parts[worst][0] < 0:
        return (f"It can go either way: {CHECK_WORDS[best]} supports it, but {CHECK_WORDS[worst]} "
                f"holds it back, so effort and timing decide")
    if parts[best][0] > 0:
        return f"It can go either way: {CHECK_WORDS[best]} supports it, but the other signs are weak"
    return "It can go either way: nothing strongly blocks it, but nothing pushes it either"


def menu_text(T: dict | None = None) -> str:
    """The full guided-question list, numbered category.sub.question, for the menu."""
    T = T or tree()
    out = []
    for i, (ck, cat) in enumerate(T["categories"].items(), 1):
        out.append(f"{i}. {cat['title']}")
        for j, (sk, sub) in enumerate(cat["subs"].items(), 1):
            out.append(f"   {i}.{j} {sub['title']}")
            for k, q in enumerate(sub["questions"], 1):
                out.append(f"      {i}.{j}.{k} {q['q']}  [{q['id']}]")
    return "\n".join(out)
