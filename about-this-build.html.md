# About this build

This documentation was built on **2026-12-28 06:07 UTC** from commit a1f303b on branch master, for **stream2py 1.0.57** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | a1f303b7e6bf3c4552c121c4769ac9023a533fd6 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/stream2py      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/stream2py                                                              |
| Run          | 52236613167                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | a1f303b7e6bf3c4552c121c4769ac9023a533fd6 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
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

Latest release: 1.0.57, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/stream2py && cd stream2py
git checkout a1f303b7e6bf3c4552c121c4769ac9023a533fd6
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
