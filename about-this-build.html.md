# About this build

This documentation was built on **2026-12-23 16:38 UTC** from commit 2ec9006 on branch master, for **stream2py 1.0.56** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (1.0.56) is behind the latest release on PyPI (1.0.57): `pip install stream2py` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 2ec90061ed1d6782964db34b951b628bcc6b48cf |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/stream2py      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/stream2py                                                              |
| Run          | 51383715652                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 2ec90061ed1d6782964db34b951b628bcc6b48cf (in the history of the built commit) |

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

Latest release: 1.0.57, newer than the documented version (1.0.56).

## Reproduce

```bash
git clone https://github.com/i2mint/stream2py && cd stream2py
git checkout 2ec90061ed1d6782964db34b951b628bcc6b48cf
pip install "epythet==0.2.28"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
