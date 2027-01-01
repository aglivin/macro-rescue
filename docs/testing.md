# Testing

```shell
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

| Area | Folder | What is checked |
|---|---|---|
| Macro | [`tests/legacy/`](../tests/legacy/) | workbook content; with LibreOffice the macro gives the stored result and each rule matters |
| Engine | [`tests/engine/`](../tests/engine/) | every cell equal to the macro, amounts, weeks, input errors, findings |
| Reader | [`tests/reader/`](../tests/reader/) | extraction, rule quotes, rejection of false quotes |
| Brands | [`tests/brands/`](../tests/brands/) | spellings, umlauts, split words, model failures |
| Report and CLI | [`tests/report/`](../tests/report/) | Excel report, site data, status quality, a cause for every changed cell |
| Model client | [`tests/llm/`](../tests/llm/) | recorded answers, error handling |
| Microsoft | [`tests/microsoft/`](../tests/microsoft/) | schemas, structure of both flows, Azure template, function replies |
| Docs | [`tests/docs/`](../tests/docs/) | links, SVG, box text, generated numbers |

CI runs without network access to a model. The [`ci`](../.github/workflows/ci.yml) workflow runs lint and tests.
The [`legacy`](../.github/workflows/legacy.yml) workflow runs the macro in LibreOffice, also on a random quarter, when `legacy/`, `data/`, the data generator, `brands/`, `engine/` or `tests/legacy/` change.

## Numbers in the documents

Numbers between `n` markers are generated. Run `uv run python tools/fill_numbers.py` after new data.
