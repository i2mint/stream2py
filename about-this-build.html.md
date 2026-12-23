# About this build

This documentation was built on **2026-12-23 16:29 UTC** from commit 9be6289 on branch master, for **stream2py 1.0.55** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (1.0.55) is behind the latest release on PyPI (1.0.56): `pip install stream2py` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 9be62890409d5d3af7b0a01a4ab9d32c31a8d74c |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/stream2py      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/stream2py                                                              |
| Run          | 51381646322                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | bf719e29f443e1a079732454c5f514aba7d3e341 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.28  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #823774                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 1.0.56, newer than the documented version (1.0.55).

## Reproduce

```bash
git clone https://github.com/i2mint/stream2py && cd stream2py
git checkout 9be62890409d5d3af7b0a01a4ab9d32c31a8d74c
pip install "epythet==0.2.28"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
