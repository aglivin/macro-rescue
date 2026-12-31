import json
import re
import subprocess
import sys

import oversized
import pytest


def measure(tmp_path, contents):
    body = tmp_path / "body.json"
    body.write_bytes(oversized.request(contents))
    answer = subprocess.run(
        [sys.executable, oversized.__file__, body], capture_output=True, check=True, text=True
    )
    return json.loads(answer.stdout)


@pytest.mark.parametrize("case", oversized.CASES)
def test_oversized_file_is_rejected_early(case, tmp_path):
    answer = measure(tmp_path, oversized.CASES[case]())
    assert answer["status"] == 422
    assert not re.search(r"[\\/\n]", answer["error"]["message"])
    assert answer["megabytes"] < 300
    assert answer["seconds"] < 2


@pytest.mark.parametrize("case", oversized.UNUSED)
def test_long_parts_that_nobody_reads_cost_no_time(case, tmp_path):
    answer = measure(tmp_path, oversized.UNUSED[case]())
    assert answer["status"] == 200
    assert answer["megabytes"] < 300
    assert answer["seconds"] < 2


@pytest.mark.parametrize("case", oversized.AT_THE_LIMIT)
def test_file_just_below_the_limits_fits_into_memory(case, tmp_path):
    answer = measure(tmp_path, oversized.AT_THE_LIMIT[case]())
    assert answer["status"] == 200
    assert answer["megabytes"] < 300
