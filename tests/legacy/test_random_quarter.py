import os
import secrets

import pytest

from legacy.run_golden import execute_period, write_golden
from macro_rescue.engine import compare_with_golden, run
from tools.make_data import QUARTERS, write_quarter


@pytest.fixture(scope="module")
def seed() -> int:
    return int(os.environ.get("MACRO_RESCUE_SEED") or secrets.randbelow(10**9))


@pytest.mark.soffice
@pytest.mark.parametrize("period", QUARTERS)
def test_engine_equals_the_macro_on_a_random_quarter(period, seed, tmp_path, capsys):
    with capsys.disabled():
        print(f"\n{period}: MACRO_RESCUE_SEED={seed}")
    write_quarter(period, tmp_path / period, seed)
    write_golden(tmp_path / "golden.csv", execute_period(period, data=tmp_path))
    report = compare_with_golden(run(tmp_path / period, profile="legacy"), tmp_path / "golden.csv")
    assert report == {"cells": 672, "equal": 672, "different": 0, "examples": []}, seed


@pytest.mark.parametrize("seed", range(30))
def test_every_seed_gives_two_readable_quarters(seed, tmp_path):
    for period in QUARTERS:
        write_quarter(period, tmp_path / period, seed)
        result = run(tmp_path / period)
        assert len(result.cells) == 672
        assert result.skipped == ()
