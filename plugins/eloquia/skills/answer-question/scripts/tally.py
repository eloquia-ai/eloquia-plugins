#!/usr/bin/env python3
"""Turn Eloquia results into counts, flags and a list of what still needs to run.

Give it the results exactly as the connector returned them, one file per call:

  python3 tally.py --sessions s1.json [s2.json ...] --coverage c1.json [...] \\
                   --evidence e1.json [...] [--categories cat.json] \\
                   [--unit session|mention] [--group speaker|other-speaker]
                   [--groups groups.json] [--by week|month]

  --sessions    results of list_sessions. Only the sessions in these files are counted.
  --coverage    results of get_coverage
  --evidence    results of get_evidence, every page
  --categories  {"<evidence id>": "Price", ...}  Leave it out to count by pattern name.
                Use a list if one quote gives two: ["Price", "Already have a tool"].
                Use "-" for a match that should not count.
  --group       also count by the person who said it, or by the other person in a
                two-person session
  --groups      also count by a group of sessions, such as a region, team, tag or account:
                {"<session id>": "North", ...}
  --by          also count by the week or month the session started in

The result includes "chart": the type that suits these counts, and the data to draw.

Check the quotes in a draft answer:

  python3 tally.py --evidence e1.json [...] --check-answer answer.md
"""
import argparse
import datetime
import json
import pathlib
import re
import stat
import sys
from collections import Counter, defaultdict

MAX_SAVED_BYTES = 8 * 1024 * 1024

# Starting values. Adjust them on real questions.
MIN_MATCHED_SESSIONS = 10   # fewer sessions with a match than this is a small sample
MIN_LEAD = 3                # the leader must be ahead by at least this many
MIN_LEAD_SHARE = 0.2        # and by at least this share of its own count
MAX_GROUP_SHARE = 0.5       # one group or session above this share dominates
MAX_GAP_SHARE = 0.1         # more sessions without a full check than this is incomplete
MAX_BARS = 8                # more categories than this are folded into "Other"
MAX_LINES = 3               # more lines than this are hard to read
MIN_PERIOD_SESSIONS = 5     # with fewer checked sessions in a period, show counts and not shares
MIN_SHARE_SESSIONS = 20     # with fewer checked sessions in all, never show shares
RUN_DEFINITIONS, RUN_SESSIONS = 10, 100   # limits of one run_definitions call


def rows(data, key):
    """Accept a connector result, or the bare list inside it."""
    if isinstance(data, dict) and isinstance(data.get(key), list):
        return data[key]
    if isinstance(data, list):
        return data
    raise ValueError(f"expected a result with '{key}'")


def session_status(cells):
    """cells: coverage rows of one session, one for each definition."""
    if not cells:
        return "unknown"
    states = {c["state"] for c in cells}
    if "RUNNING" in states:
        return "running"
    if "FAILED" in states:
        return "failed"
    if "NO_RECORD" in states:
        return "unknown"
    if any(c.get("definitionChangedSince") for c in cells):
        return "outdated"
    return "checked"


def needs_run(c):
    return c["state"] in ("NO_RECORD", "FAILED") or (c["state"] != "RUNNING" and c.get("definitionChangedSince"))


def run_plan(coverage, wanted, pick=needs_run):
    """Smallest set of run_definitions calls that covers the picked pairs."""
    need = defaultdict(set)
    for c in coverage:
        if c["meetingId"] in wanted and pick(c):
            need[c["definitionId"]].add(c["meetingId"])
    same = defaultdict(list)
    for definition, ids in sorted(need.items()):
        same[tuple(sorted(ids))].append(definition)
    return [
        {"definitionIds": defs[d:d + RUN_DEFINITIONS], "meetingIds": list(ids[m:m + RUN_SESSIONS])}
        for ids, defs in same.items()
        for d in range(0, len(defs), RUN_DEFINITIONS)
        for m in range(0, len(ids), RUN_SESSIONS)
    ]


def period_of(start, by):
    day = datetime.date.fromisoformat(start[:10])
    if by == "month":
        return day.strftime("%Y-%m")
    return (day - datetime.timedelta(days=day.weekday())).isoformat()


def chart_for(result, by_category):
    """Pick a chart from the shape of the counts. by_category: category -> set of session ids."""
    cats = [c["category"] for c in result["categories"]]
    unit = "mentions" if result["unit"] == "mention" else "sessions"
    size = {c["category"]: c[unit] for c in result["categories"]}
    if not cats:
        return {"type": "none", "why": "nothing matched, so there is nothing to draw"}

    periods = result.get("periods") or []
    if len(periods) >= 3:
        share = result["checked"] >= MIN_SHARE_SESSIONS and all(p["checked"] >= MIN_PERIOD_SESSIONS for p in periods)
        shown = cats[:MAX_LINES]
        return {
            "type": "line", "why": "a change over time", "labels": [p["period"] for p in periods],
            "y": "% of checked sessions" if share else "sessions",
            "series": [{"name": c, "values": [
                round(100 * p["categories"].get(c, 0) / p["checked"]) if share else p["categories"].get(c, 0)
                for p in periods]} for c in shown],
            **({"left_out": cats[MAX_LINES:]} if len(cats) > MAX_LINES else {}),
        }

    # Groups can be people, so the chart lists them by name and never as a ranking.
    groups = sorted((g for g in result.get("groups", []) if g["name"] != "not known"), key=lambda g: g["name"])
    if len(groups) >= 2:
        if len(cats) <= MAX_LINES and len(groups) <= MAX_BARS:
            return {
                "type": "grouped bar", "why": "a few categories compared across a few groups",
                "labels": [g["name"] for g in groups], "y": "sessions",
                "series": [{"name": c, "values": [g["categories"].get(c, 0) for g in groups]} for c in cats],
            }
        return {
            "type": "table", "why": "too many combinations for bars: shade the cells by size",
            "labels": [g["name"] for g in groups], "columns": cats,
            "rows": [[g["categories"].get(c, 0) for c in cats] for g in groups],
        }

    if len(cats) < 3:
        return {"type": "none", "why": "one or two numbers read faster in a sentence"}

    labels, values = cats, [size[c] for c in cats]
    if len(cats) > MAX_BARS:
        rest = cats[MAX_BARS - 1:]
        other = len(set().union(*(by_category[c] for c in rest))) if unit == "sessions" else sum(size[c] for c in rest)
        labels, values = cats[:MAX_BARS - 1] + [f"Other ({len(rest)})"], values[:MAX_BARS - 1] + [other]
    lead = not any(f.startswith(("too close", "small sample")) for f in result["flags"])
    return {"type": "bar", "why": "a ranking", "labels": labels, "y": unit, "values": values,
            "highlight": labels[0] if lead else None}


def tally(sessions, coverage, evidence, categories=None, unit="session", group=None, by=None):
    wanted = {s["id"]: s for s in sessions}
    by_session = defaultdict(list)
    for c in coverage:
        if c["meetingId"] in wanted:
            by_session[c["meetingId"]].append(c)
    status = {i: session_status(by_session[i]) for i in wanted}
    counts = Counter(status.values())

    if categories is not None:
        missing = [e["id"] for e in evidence if e["meetingId"] in wanted and e["id"] not in categories]
        if missing:
            raise ValueError(f"{len(missing)} matches have no category, such as {missing[0]}")

    seen, matches = set(), []
    for e in evidence:
        if e["meetingId"] not in wanted:
            continue
        chosen = categories[e["id"]] if categories is not None else e["definitionName"]
        quote = " ".join((e.get("quote") or e.get("value") or e["id"]).split())
        who = None
        if isinstance(group, dict):
            who = group.get(e["meetingId"])
        elif group == "speaker":
            who = e.get("speakerName")
        elif group == "other-speaker":
            names = [s.get("name") for s in wanted[e["meetingId"]].get("speakers", [])]
            others = [n for n in names if n and n != e.get("speakerName")]
            who = others[0] if len(names) == 2 and len(others) == 1 else None
        for category in dict.fromkeys([chosen] if isinstance(chosen, str) else chosen):
            key = (e["meetingId"], category, quote)
            if category == "-" or key in seen:   # the same words found by two patterns are one mention
                continue
            seen.add(key)
            matches.append({"session": e["meetingId"], "category": category, "group": who})

    mentions = Counter(m["category"] for m in matches)
    by_cat = Counter(c for _, c in {(m["session"], m["category"]) for m in matches})
    ranked = by_cat if unit == "session" else mentions
    order = sorted(mentions, key=lambda c: (-ranked[c], c))
    matched = {m["session"] for m in matches}

    flags, close = [], False
    if len(matched) < MIN_MATCHED_SESSIONS:
        flags.append(f"small sample: {len(matched)} sessions have a match")
    if len(order) > 1:
        first, second = ranked[order[0]], ranked[order[1]]
        if first - second < max(MIN_LEAD, MIN_LEAD_SHARE * first):
            close = True
            flags.append(f"too close to call: {order[0]} {first}, {order[1]} {second}")
    if unit == "mention" and matches:
        session, n = Counter(m["session"] for m in matches).most_common(1)[0]
        if n / len(matches) > MAX_GROUP_SHARE:
            flags.append(f"concentrated: '{wanted[session].get('title') or session}' has {n} of {len(matches)} mentions")

    result = {
        "unit": unit,
        "sessions": len(wanted),
        "checked": counts["checked"],
        "matched": len(matched),
        "checked_without_match": sum(1 for i, s in status.items() if s == "checked" and i not in matched),
        "not_fully_checked": {k: counts[k] for k in ("unknown", "outdated", "failed", "running") if counts[k]},
        "categories": [{"category": c, "sessions": by_cat[c], "mentions": mentions[c]} for c in order],
    }

    if group:
        people = defaultdict(lambda: defaultdict(set))
        for m in matches:
            people[m["group"] or "not known"][m["category"]].add(m["session"])
        totals = {p: len(set().union(*c.values())) for p, c in people.items()}
        result["groups"] = [
            {"name": p, "sessions": totals[p],
             "categories": {c: len(ids) for c, ids in sorted(people[p].items(), key=lambda x: -len(x[1]))}}
            for p in sorted(totals, key=lambda p: (-totals[p], p))
        ]
        top = next((g for g in result["groups"] if g["name"] != "not known"), None)
        if top and matched and top["sessions"] / len(matched) > MAX_GROUP_SHARE:
            flags.append(f"concentrated: {top['name']} has {top['sessions']} of {len(matched)} matched sessions")

    by_category = defaultdict(set)
    for m in matches:
        by_category[m["category"]].add(m["session"])
    if by:
        periods = defaultdict(set)
        for i in wanted:
            if status[i] == "checked" or i in matched:
                periods[period_of(wanted[i]["start_time"], by)].add(i)
        result["periods"] = [
            {"period": k, "checked": len(ids),
             "categories": {c: len(by_category[c] & ids) for c in order if by_category[c] & ids}}
            for k, ids in sorted(periods.items())
        ]

    gaps = len(wanted) - counts["checked"]
    if wanted and gaps / len(wanted) > MAX_GAP_SHARE:
        flags.append(f"incomplete coverage: {gaps} of {len(wanted)} sessions are not fully checked")
    result["flags"] = flags
    result["to_run"] = run_plan(coverage, wanted)
    # One run can miss a session. When the result is close, those misses could change the winner.
    result["to_recheck"] = run_plan(
        coverage, wanted, lambda c: c["state"] == "NO_MATCH" and c["meetingId"] not in matched and not needs_run(c)
    ) if close else []
    result["chart"] = chart_for(result, by_category)
    return result


def plain(text):
    text = text.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"}))
    return " ".join(re.sub(r"[*_]", "", text).split()).lower()


def unsupported_quotes(answer, evidence):
    """Quoted passages of four words or more that are not in the evidence word for word."""
    source = [plain(e.get("quote") or e.get("value") or "") for e in evidence]
    text = answer.translate(str.maketrans({"“": '"', "”": '"'}))
    found = re.findall(r'"([^"\n]+)"', text)
    found += [line.lstrip("> ").strip() for line in text.splitlines()
              if line.startswith(">") and '"' not in line]
    bad = []
    for q in found:
        parts = [p for p in re.split(r"\s*(?:…|\.\.\.)\s*", plain(q).rstrip(".,")) if p]
        if len(q.split()) >= 4 and not any(all(p in s for p in parts) for s in source):
            bad.append(q)
    return bad


def read_saved(path, json_file=True):
    """Read a result file or draft the agent saved. Refuse anything else."""
    path = pathlib.Path(path)
    try:
        info = path.stat()
    except OSError:
        raise ValueError(f"{path.name} is not a saved result file")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"{path.name} is not a saved result file")
    if info.st_size > MAX_SAVED_BYTES:
        raise ValueError(f"{path.name} is too large to count")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{path.name} is not a saved result file")
    return json.loads(text) if json_file else text


def load(paths, key):
    out = []
    for path in paths or []:
        out += rows(read_saved(path), key)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sessions", nargs="+")
    p.add_argument("--coverage", nargs="+")
    p.add_argument("--evidence", nargs="+")
    p.add_argument("--categories")
    p.add_argument("--unit", choices=["session", "mention"], default="session")
    p.add_argument("--groups")
    p.add_argument("--group", choices=["speaker", "other-speaker"])
    p.add_argument("--by", choices=["week", "month"])
    p.add_argument("--check-answer")
    a = p.parse_args()
    try:
        evidence = load(a.evidence, "items")
        if a.check_answer:
            bad = unsupported_quotes(read_saved(a.check_answer, json_file=False), evidence)
            for q in bad:
                print(f"not in the evidence: {q}")
            sys.exit(1 if bad else print("Every quote is in the evidence."))
        if not a.sessions or not a.coverage:
            p.error("--sessions and --coverage are required")
        categories = None
        if a.categories:
            categories = read_saved(a.categories)
        group = a.group
        if a.groups:
            group = read_saved(a.groups)
        result = tally(load(a.sessions, "sessions"), load(a.coverage, "coverage"),
                       evidence, categories, a.unit, group, a.by)
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f"error: {e!r}" if isinstance(e, KeyError) else f"error: {e}")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
