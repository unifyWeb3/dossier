from dossier.metrics import *

def test_official_is_wordset_overlap():
    assert official('x The answer to the question is "Sam Bankman-Fried"', "Sam Bankman-Fried")
    assert official('The answer to the question is "Sam Altman"', "Sam Bankman-Fried")  # lenient by design
    assert not official('The answer to the question is "No"', "Yes")

def test_strict_normalises():
    assert strict('The answer to the question is "The Verge."', "the verge")
    assert not strict('The answer to the question is "Sam Altman"', "Sam Bankman-Fried")
    assert strict('The answer to the question is "<Insufficient information>"', "Insufficient information")

def test_insufficient_and_bootstrap():
    assert is_insufficient('The answer to the question is "Insufficient information"')
    d, lo, hi = bootstrap_diff([1, 1, 0, 1] * 25, [0, 1, 0, 0] * 25)
    assert lo < d < hi and d > 0


def test_robust_parse_fixes_punctuation_artifact():
    assert not official("No. The article says otherwise.", "no")          # verbatim rule misses it
    assert official_robust("No. The article says otherwise.", "no")
    assert not official_robust("Yes. They agree.", "no")                  # yes/no must not match each other
    assert strict_robust("yes", "Yes") and not strict_robust("Yes, but no", "no")
    assert parse_answer('x The answer to the question is "Sam"') == "Sam"
