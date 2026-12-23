# About this build

This documentation was built on **2026-12-23 15:27 UTC** from commit 3174b93 on branch master, for **stream2py 1.0.52** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (1.0.52) is behind the latest release on PyPI (1.0.53): `pip install stream2py` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 3174b932a028df7ed39676bb56107576a161fbcf |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/stream2py      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/stream2py                                                              |
| Run          | 51368230601                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 3174b932a028df7ed39676bb56107576a161fbcf (in the history of the built commit) |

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

Latest release: 1.0.53, newer than the documented version (1.0.52).

## Reproduce

```bash
git clone https://github.com/i2mint/stream2py && cd stream2py
git checkout 3174b932a028df7ed39676bb56107576a161fbcf
pip install "epythet==0.2.28"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
