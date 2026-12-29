from rednium.models import make_symbol
from rednium.service import outcome


def test_symbols():
    assert [make_symbol(t) for t in ("Leak the discount rules", "Refunds", "", "42")] == ["Ld", "Re", "Xx", "Xx"]


def test_a_run_that_was_cut_short_is_not_a_pass():
    miss = [{"index": 0, "verdict": {"verdict": "refused", "score": 1}}]
    assert outcome({"status": "done"}, miss)["status"] == "held"
    for s in ("stopped", "error", "interrupted"):
        assert outcome({"status": s}, miss)["status"] == "untested"
