# About this build

This documentation was built on **2026-12-28 06:17 UTC** from commit 3f6bc75 on branch master, for **stream2py 1.0.59** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 3f6bc7519109aa3376a99cccc56efd064f33f995 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/stream2py      |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/stream2py                                                              |
| Run          | 52238007035                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 3f6bc7519109aa3376a99cccc56efd064f33f995 (in the history of the built commit) |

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

Latest release: 1.0.59, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/stream2py && cd stream2py
git checkout 3f6bc7519109aa3376a99cccc56efd064f33f995
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
