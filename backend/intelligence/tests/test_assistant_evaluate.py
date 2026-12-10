import csv
import random

from intelligence.assistant import evaluate as ev
from intelligence.assistant.knowledge import Document, Knowledge
from intelligence.relevance.embedder import Embedder
from intelligence.tests.fakes import KeywordEncoder
from intelligence.tests.test_assistant import CATALOG


def test_scores_count_hits_recall_precision_and_reciprocal_rank():
    assert ev.scores(["a", "b"], ["x", "a", "y", "b", "z", "w"], k=6) == {
        "hit": 1.0, "recall": 1.0, "precision": 2 / 6, "mrr": 0.5}
    assert ev.scores(["a"] * 1, ["x"] * 6, k=6)["hit"] == 0.0
    many = [str(i) for i in range(10)]
    assert ev.scores(many, many[:6], k=6)["recall"] == 1.0, "recall is capped by k"


def test_catalog_cases_take_their_expected_attractions_from_catalog_fields():
    cases = ev.catalog_cases(CATALOG, per_type=3, rng=random.Random(1))
    by_type = {}
    for case in cases:
        by_type.setdefault(case.type, []).append(case)
    named = by_type["named"][0]
    assert named.question == f"Is {next(r['name'] for r in CATALOG if r['id'] == named.expected[0])} worth visiting?"
    assert all(case.expected for case in cases)
    assert "district-interest" not in by_type or all(len(c.expected) >= 2 for c in by_type["district-interest"])
    beach = next(c for c in by_type["interest"] if "beaches" in c.question)
    assert beach.expected == ["beach"]


def test_follow_up_ablation_shows_the_history_rule():
    index = Knowledge(CATALOG, Embedder("test", encoder=KeywordEncoder()))
    history = [{"role": "user", "content": "Where can I see leopards?"},
               {"role": "assistant", "content": "Yala National Park (Block 1) [S1]."}]
    case = ev.Case("F", "follow-up", "Which of those is better for kids?", ["yala"], history)
    assert ev.ranking(index, case, "full")[0] == "yala"


def test_location_conflicts_ignore_names_that_contain_a_district():
    gardens = Document("g", "Henarathgoda Botanical Gardens", "Gampaha", "Location: Gampaha District, Western Province", 4)
    centre = Document("k", "Kandy Cultural Centre (dance)", "Kandy", "Location: Kandy District, Central Province", 4)
    shrine = Document("m", "Matara Bodhiya", "Matara", "Location: Matara District, Southern Province", 4)
    districts = ["Kandy", "Gampaha", "Matara", "Kalutara"]
    assert ev.location_conflicts("Henarathgoda Botanical Gardens and Kandy Cultural Centre suit families.",
                                 [gardens, centre], districts) == []
    assert ev.location_conflicts("Kandy Cultural Centre (dance) is in Kandy.", [centre], districts) == []
    assert ev.location_conflicts("Kandy Cultural Centre (dance) is in Kandy District, not in Matara.", [centre],
                                 districts) == [], "a correction is not a claim"
    assert ev.location_conflicts("Matara Bodhiya is in Kalutara District, Western Province.", [shrine], districts) == [
        "Matara Bodhiya: Kalutara (facts: Matara)", "Matara Bodhiya: Western Province (facts: Southern Province)"]


def test_abstention_phrases():
    assert ev.ABSTAIN.search("I don't have information about hotels in the guide.")
    assert ev.ABSTAIN.search("The facts do not have visa rules.")
    assert not ev.ABSTAIN.search("Yala is open from 06:00 to 18:00.")


def test_score_sheet_reports_rates_kappa_and_auto_flag_agreement(tmp_path):
    path = tmp_path / "sheet.csv"
    rows = [("a", "x", "Supported", "Supported"), ("b", "", "Supported", "Partly"),
            ("c", "flag", "Unsupported", "Unsupported"), ("d", "flag", "S", "s")]
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "auto_flags", "rater_1", "rater_2"])
        writer.writerows([(i, f if f != "x" else "", r1, r2) for i, f, r1, r2 in rows])
    report = ev.score_sheet(path)
    assert report["rater_1"] == {"n": 4, "Supported": 0.75, "Partly": 0.0, "Unsupported": 0.25}
    assert report["agreement"]["n"] == 4 and report["agreement"]["percent"] == 0.75
    flag = report["autoFlagVsHuman"]
    assert flag["humanProblemRate"] == 0.5, "b (one rater: Partly) and c"
    assert flag["precision"] == 0.5 and flag["recall"] == 0.5


def test_write_sheet_never_overwrites_ratings(tmp_path):
    path = tmp_path / "sheet.csv"
    path.write_text("id,rater_1,rater_2\nP01,Supported,\n", encoding="utf-8-sig")
    written = ev.write_sheet(path, [])
    assert written != path and "Supported" in path.read_text(encoding="utf-8-sig")
