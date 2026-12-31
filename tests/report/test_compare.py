from dataclasses import replace

from report_fakes import cell, result

from macro_rescue.report import compare


def runs_with(**agency):
    names = ("legacy", *compare.FIXES, "corrected")
    return {
        name: replace(result(), cells=(cell("Tarkona", "TV", 41, agency.get(name, 10.0)),))
        for name in names
    }


def shares(runs):
    [share] = compare.comparison({"2026-Q4": runs})["attribution"]
    return share


def test_single_cause_with_the_corrected_value_belongs_to_its_rule():
    share = shares(runs_with(R08=20.0, corrected=20.0))
    assert (share["only"]["R08"], share["overlap"], share["combined"]) == (1, 0, 0)


def test_single_cause_with_another_value_is_not_given_to_the_rule():
    share = shares(runs_with(R08=20.0, corrected=30.0))
    assert (share["only"]["R08"], share["alone"]["R08"], share["combined"]) == (0, 1, 1)


def test_brand_recognition_is_measured_on_top_of_the_dropped_special_case():
    share = shares(runs_with(R03=20.0, M01=20.0, corrected=20.0))
    assert (share["only"]["R03"], share["alone"]["M01"], share["overlap"]) == (1, 0, 0)
    share = shares(runs_with(M01=20.0, corrected=20.0))
    assert (share["only"]["M01"], share["alone"]["R03"]) == (1, 0)
    share = shares(runs_with(R03=20.0, M01=30.0, corrected=30.0))
    assert (share["overlap"], share["total"]) == (1, 1)
