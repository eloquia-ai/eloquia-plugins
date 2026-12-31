import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins/eloquia/skills/answer-question/scripts"))
from tally import read_saved, rows, tally, unsupported_quotes  # noqa: E402


def session(i, *names):
    return {"id": i, "title": f"Call {i}", "speakers": [{"id": n, "name": n} for n in names]}


def cov(i, state="NO_MATCH", d="d", changed=False):
    return {"meetingId": i, "definitionId": d, "state": state, "definitionChangedSince": changed}


def ev(n, i, quote="q", speaker="P", name="Reason"):
    return {"id": n, "meetingId": i, "quote": quote, "value": None, "speakerName": speaker, "definitionName": name}


def build(counts, extra=0, state="NO_MATCH"):
    sessions, coverage, evidence, cats = [], [], [], {}
    for category, k in counts.items():
        for _ in range(k):
            i = f"s{len(sessions)}"
            sessions.append(session(i)); coverage.append(cov(i, "MATCHED"))
            evidence.append(ev(f"e{i}", i)); cats[f"e{i}"] = category
    for _ in range(extra):
        i = f"s{len(sessions)}"
        sessions.append(session(i)); coverage.append(cov(i, state))
    return sessions, coverage, evidence, cats


class TallyTest(unittest.TestCase):
    def test_clear_result_has_no_flags(self):
        r = tally(*build({"Price": 20, "Timing": 8}, extra=5))
        self.assertEqual((r["flags"], r["to_run"]), ([], []))
        self.assertEqual((r["checked"], r["matched"], r["checked_without_match"]), (33, 28, 5))

    def test_close_and_small_results_are_flagged(self):
        self.assertIn("too close", tally(*build({"Price": 14, "Timing": 12}))["flags"][0])
        self.assertIn("small sample", tally(*build({"Price": 4}))["flags"][0])

    def test_no_record_is_never_a_no_match(self):
        r = tally(*build({"Price": 12}, extra=4, state="NO_RECORD"))
        self.assertEqual((r["checked_without_match"], r["not_fully_checked"]), (0, {"unknown": 4}))
        self.assertTrue(any("incomplete" in f for f in r["flags"]))
        self.assertEqual(r["to_run"], [{"definitionIds": ["d"], "meetingIds": ["s12", "s13", "s14", "s15"]}])

    def test_session_without_any_coverage_is_not_checked(self):
        r = tally([session("a")], [], [])
        self.assertEqual((r["checked"], r["not_fully_checked"]), (0, {"unknown": 1}))

    def test_run_plan_asks_only_for_what_is_missing(self):
        s = [session(i) for i in "abc"]
        c = [cov("a"), cov("b", "FAILED"), cov("c", "MATCHED", changed=True),
             cov("a", d="e"), cov("b", "RUNNING", d="e"), cov("c", "NO_RECORD", d="e")]
        self.assertEqual(tally(s, c, [])["to_run"], [
            {"definitionIds": ["d"], "meetingIds": ["b", "c"]}, {"definitionIds": ["e"], "meetingIds": ["c"]}])

    def test_close_result_offers_a_second_check(self):
        s, c, e, cats = build({"Price": 6, "Timing": 6}, extra=2)
        r = tally(s, c, e, cats)
        self.assertEqual(r["to_recheck"], [{"definitionIds": ["d"], "meetingIds": ["s12", "s13"]}])
        self.assertEqual(r["to_run"], [])
        self.assertEqual(tally(*build({"Price": 20, "Timing": 8}, extra=5))["to_recheck"], [])

    def test_second_check_skips_sessions_that_were_never_checked(self):
        r = tally(*build({"Price": 6, "Timing": 6}, extra=2, state="NO_RECORD"))
        self.assertEqual(r["to_recheck"], [])
        self.assertEqual(len(r["to_run"]), 1)

    def test_run_plan_respects_limits(self):
        s = [session(f"{n:03}") for n in range(150)]
        c = [cov(x["id"], "NO_RECORD", d=f"d{k:02}") for x in s for k in range(12)]
        plan = tally(s, c, [])["to_run"]
        self.assertEqual(len(plan), 4)
        self.assertTrue(all(len(p["definitionIds"]) <= 10 and len(p["meetingIds"]) <= 100 for p in plan))
        self.assertEqual(sum(len(p["definitionIds"]) * len(p["meetingIds"]) for p in plan), 150 * 12)

    def test_session_and_mention_can_rank_differently(self):
        s = [session(i) for i in "abc"]
        e = [ev(f"p{n}", "a", str(n)) for n in range(5)] + [ev("t1", "b"), ev("t2", "c")]
        cats = {x["id"]: "Price" if x["id"][0] == "p" else "Timing" for x in e}
        c = [cov(i, "MATCHED") for i in "abc"]
        self.assertEqual(tally(s, c, e, cats)["categories"][0]["category"], "Timing")
        self.assertEqual(tally(s, c, e, cats, "mention")["categories"][0]["category"], "Price")

    def test_repeats_and_dropped_matches(self):
        e = [ev("1", "a", "same  words"), ev("2", "a", "same words"), ev("3", "a", "other")]
        r = tally([session("a")], [cov("a", "MATCHED")], e, {"1": "Price", "2": "Price", "3": "-"})
        self.assertEqual(r["categories"], [{"category": "Price", "sessions": 1, "mentions": 1}])

    def test_ranking_gets_sorted_bars_with_the_leader_marked(self):
        c = tally(*build({"Timing": 5, "Price": 20, "Other tool": 9}))["chart"]
        self.assertEqual((c["type"], c["labels"], c["values"], c["highlight"]),
                         ("bar", ["Price", "Other tool", "Timing"], [20, 9, 5], "Price"))

    def test_close_result_highlights_nothing(self):
        self.assertIsNone(tally(*build({"A": 9, "B": 8, "C": 2}))["chart"]["highlight"])

    def test_one_or_two_numbers_get_no_chart(self):
        self.assertEqual(tally(*build({"A": 12, "B": 3}))["chart"]["type"], "none")
        self.assertEqual(tally([session("a")], [cov("a")], [])["chart"]["type"], "none")

    def test_many_categories_fold_into_other_without_counting_a_session_twice(self):
        s, c, e, cats = build({f"C{n:02}": 20 - n for n in range(8)})
        for name in ("X", "Y"):
            e.append(ev(name, "s0", name)); cats[name] = name
        chart = tally(s, c, e, cats)["chart"]
        self.assertEqual((len(chart["labels"]), chart["labels"][-1]), (8, "Other (3)"))
        self.assertEqual(chart["values"][-1], 13 + 1)

    def test_time_gets_a_line(self):
        s, c, e, cats = build({"A": 3})
        for x, day in zip(s, ("2026-10-05", "2026-11-03", "2026-12-01")):
            x["start_time"] = day + "T09:00:00.000Z"
        r = tally(s, c, e, cats, by="month")
        self.assertEqual((r["chart"]["type"], r["chart"]["labels"], r["chart"]["y"]),
                         ("line", ["2026-10", "2026-11", "2026-12"], "sessions"))
        self.assertEqual(r["chart"]["series"], [{"name": "A", "values": [1, 1, 1]}])

    def test_time_uses_shares_when_periods_are_large_enough(self):
        s, c, e, cats = build({"A": 3}, extra=18)
        for n, x in enumerate(s):
            x["start_time"] = f"2026-{10 + n % 3}-05T09:00:00.000Z"
        self.assertEqual(tally(s, c, e, cats, by="month")["chart"]["series"][0]["values"], [14, 14, 14])

    def test_small_totals_never_show_shares(self):
        s, c, e, cats = build({"A": 3}, extra=15)
        for n, x in enumerate(s):
            x["start_time"] = f"2026-{10 + n % 3}-05T09:00:00.000Z"
        self.assertEqual(tally(s, c, e, cats, by="month")["chart"]["y"], "sessions")

    def test_people_are_listed_by_name_and_not_ranked(self):
        s = [session("a", "Zoe", "P"), session("b", "Zoe", "P"), session("c", "Ann", "P")]
        r = tally(s, [cov(i, "MATCHED") for i in "abc"], [ev(i, i) for i in "abc"], group="other-speaker")
        self.assertEqual(r["chart"]["labels"], ["Ann", "Zoe"])

    def test_groups_of_sessions_such_as_regions(self):
        s, c, e, cats = build({"A": 3, "B": 1})
        r = tally(s, c, e, cats, group={"s0": "South", "s1": "North", "s2": "North"})
        self.assertEqual((r["chart"]["type"], r["chart"]["labels"]), ("grouped bar", ["North", "South"]))
        self.assertEqual(r["chart"]["series"][0], {"name": "A", "values": [2, 1]})
        self.assertIn("not known", [g["name"] for g in r["groups"]])

    def test_groups_get_grouped_bars_or_a_table(self):
        s = [session("a", "R1", "P"), session("b", "R2", "P")]
        c = [cov("a", "MATCHED"), cov("b", "MATCHED")]
        few = tally(s, c, [ev("1", "a"), ev("2", "b")], group="other-speaker")["chart"]
        self.assertEqual((few["type"], few["labels"]), ("grouped bar", ["R1", "R2"]))
        e = [ev(str(n), "ab"[n % 2], str(n)) for n in range(4)]
        many = tally(s, c, e, {str(n): f"C{n}" for n in range(4)}, group="other-speaker")["chart"]
        self.assertEqual((many["type"], many["rows"]), ("table", [[1, 0, 1, 0], [0, 1, 0, 1]]))

    def test_one_quote_can_give_two_reasons(self):
        e = [ev("1", "a", "Paying twice, and yours costs more."), ev("2", "a", "We have a tool.")]
        r = tally([session("a")], [cov("a", "MATCHED")], e, {"1": ["Tool", "Price"], "2": "Tool"})
        self.assertEqual({c["category"]: (c["sessions"], c["mentions"]) for c in r["categories"]},
                         {"Tool": (1, 2), "Price": (1, 1)})
        self.assertEqual(r["matched"], 1)

    def test_every_match_needs_a_category(self):
        with self.assertRaises(ValueError):
            tally([session("a")], [cov("a")], [ev("1", "a")], {})

    def test_evidence_outside_the_chosen_sessions_is_ignored(self):
        self.assertEqual(tally([session("a")], [cov("a")], [ev("1", "z")])["matched"], 0)

    def test_groups_by_other_speaker(self):
        s = [session("a", "Rep 1", "P"), session("b", "Rep 1", "P"), session("c", "Rep 2", "P", "Q")]
        r = tally(s, [cov(i, "MATCHED") for i in "abc"], [ev(i, i) for i in "abc"], group="other-speaker")
        self.assertEqual([(g["name"], g["sessions"]) for g in r["groups"]], [("Rep 1", 2), ("not known", 1)])

    def test_quotes_must_be_word_for_word(self):
        e = [ev("1", "a", "We have no budget for new software this year, every dollar went elsewhere.")]
        self.assertEqual(unsupported_quotes("She said “We have no budget for new software this year.”", e), [])
        self.assertEqual(unsupported_quotes('"We have no budget … every dollar went elsewhere"', e), [])
        self.assertEqual(len(unsupported_quotes('"We have no money for new software"', e)), 1)
        self.assertEqual(len(unsupported_quotes("> There is no budget at all this year", e)), 1)

    def test_a_summary_is_not_a_quote(self):
        e = [{**ev("1", "a", "We're all set, thanks."), "value": "Prospect already has a vendor in place"}]
        self.assertEqual(len(unsupported_quotes('"already has a vendor in place"', e)), 1)

    def test_rows_accepts_a_result_or_a_list(self):
        self.assertEqual(rows({"items": [1]}, "items"), [1])
        self.assertEqual(rows([1], "coverage"), [1])
        with self.assertRaises(ValueError):
            rows({"error": "x"}, "items")

    def test_saved_result_files_can_be_counted(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = pathlib.Path(folder.name) / "sessions"
        path.write_text(json.dumps({"sessions": [session("a")]}))
        self.assertEqual(read_saved(path)["sessions"][0]["id"], "a")
        draft = pathlib.Path(folder.name) / "draft"
        draft.write_text("Price came up.")
        self.assertEqual(read_saved(draft, json_file=False), "Price came up.")

    def test_other_files_are_refused(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        binary = pathlib.Path(folder.name) / "notes.bin"
        binary.write_bytes(b"\xff\xfb\x90\x00")
        with self.assertRaises(ValueError):
            read_saved(binary)
        missing = pathlib.Path(folder.name) / "missing.json"
        with self.assertRaises(ValueError):
            read_saved(missing)


if __name__ == "__main__":
    unittest.main()
