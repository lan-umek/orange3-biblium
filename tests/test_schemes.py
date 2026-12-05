"""Tests for orangebib.schemes (no Orange and no Qt needed)."""
import importlib.util
import os

_PATH = os.path.join(os.path.dirname(__file__), "..", "orangebib", "schemes.py")
_spec = importlib.util.spec_from_file_location("orangebib_schemes", _PATH)
schemes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(schemes)

DEFAULTS = {"Designs": {"Survey": ["survey", "questionnaire"], "Case Study": ["case stud*"]},
            "Theories": {"TAM": ["technology acceptance"]}}


def test_round_trip():
    text = schemes.scheme_to_text(DEFAULTS["Designs"])
    parsed, problems = schemes.text_to_scheme(text)
    assert parsed == DEFAULTS["Designs"] and problems == []


def test_parsing_reports_problems_and_merges_duplicates():
    text = "# comment\nSurvey: survey; Survey ; panel\nno colon here\n: orphan\nEmpty:\nSurvey: poll"
    parsed, problems = schemes.text_to_scheme(text)
    assert parsed == {"Survey": ["survey", "panel", "poll"]}
    assert len(problems) == 3


def test_effective_schemes_fall_back_to_defaults():
    eff = schemes.effective_schemes(DEFAULTS, {"Designs": "Interview: interview*", "Theories": "nonsense"})
    assert eff["Designs"] == {"Interview": ["interview*"]}
    assert eff["Theories"] == DEFAULTS["Theories"]
    eff["Theories"]["TAM"].append("x")
    assert DEFAULTS["Theories"]["TAM"] == ["technology acceptance"]


def test_file_round_trip():
    text = schemes.schemes_to_file_text(DEFAULTS)
    custom = schemes.file_text_to_custom(text, list(DEFAULTS))
    assert schemes.text_to_scheme(custom["Designs"])[0] == DEFAULTS["Designs"]
    assert schemes.file_text_to_custom("Survey: poll", ["Designs", "Theories"]) == {"Designs": "Survey: poll"}


def _tree():
    tree = schemes.make_tree(DEFAULTS)
    designs = tree[0]
    designs["children"][0]["children"].append(schemes.make_node("Online survey", ["online survey", "re:web[- ]based"]))
    return tree


def test_patterns_keywords_wildcards_and_regex():
    assert schemes.compile_pattern("case stud*").search("Two Case Studies here")
    assert not schemes.compile_pattern("TAM").search("tamper")
    assert schemes.compile_pattern("re:surve(y|ys)\\b").search("many SURVEYS")
    assert schemes.check_patterns(["ok", "re:(unclosed"]) and not schemes.check_patterns(["a*", "re:a+"])


def test_classify_tree_with_subcategories_and_ticks():
    tree = _tree()
    texts = ["A survey of users", "A web-based study", "Two case studies", None, "technology acceptance"]
    out = {e["label"]: e for e in schemes.classify_tree(tree, texts)}
    assert out["Designs: Survey"]["rows"] == {0, 1}            # own match + subcategory
    assert out["Designs: Survey > Online survey"]["rows"] == {1}
    assert out["Designs: Survey > Online survey"]["level"] == 2
    assert out["Designs: Case Study"]["rows"] == {2}
    assert out["Theories: TAM"]["rows"] == {4}
    tree[0]["children"][0]["children"][0]["checked"] = False     # untick the subcategory
    out = {e["label"]: e for e in schemes.classify_tree(tree, texts)}
    assert "Designs: Survey > Online survey" not in out and out["Designs: Survey"]["rows"] == {0}


def test_tree_text_round_trip():
    tree = _tree()
    tree[1]["children"][0]["checked"] = False
    text = schemes.tree_to_text(tree)
    back, problems = schemes.text_to_tree(text)
    assert problems == [] and back == tree
    bad, problems = schemes.text_to_tree("Loose: a; b\nno colon\nX: re:(")
    assert bad[0]["name"] == "Categories" and len(bad[0]["children"]) == 2 and len(problems) == 2
