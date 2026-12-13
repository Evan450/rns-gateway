Third-party sources the firmware builds against: fetched at pinned commits, patched, never stored in this repo.

`fetch.py` clones each one into `src/` (gitignored) at an exact commit hash and applies `patches/<name>/*.patch` in order. `../build.py` runs it before every build, and `../test/interop/run.sh` runs it with `--dest` to build the same thing on Linux. Rerunning is cheap: a directory whose `.rnsgw-fetched` marker shows the pinned commit and the current patches' digests is left alone, and anything else is fetched afresh. The checkouts keep no `.git`, so they're plain files: the repo's drift check doesn't see eight nested repositories with "uncommitted" patches, and nothing tempts anyone to commit inside them.

| Library | Commit | Licence | Patches |
|---|---|---|---|
| [microReticulum](https://github.com/attermann/microReticulum) | `395eb2e`, head of [pull request 117](https://github.com/attermann/microReticulum/pull/117) (stamps), on master `5dd9af9` | Apache-2.0 | 0001–0005 |
| [Crypto](https://github.com/attermann/Crypto) (fork of rweather's arduinolibs Crypto) | `984dc89` | MIT | 0001 |
| [microStore](https://github.com/attermann/microStore) | `d5282e6` | Apache-2.0 | none |
| [MsgPack](https://github.com/hideakitai/MsgPack) | `1f552c3` (v0.4.2) | MIT | none |
| [ArxContainer](https://github.com/hideakitai/ArxContainer) | `d6affcd` (v0.7.0) | MIT | none |
| [ArxTypeTraits](https://github.com/hideakitai/ArxTypeTraits) | `702de9c` (v0.3.2) | MIT | none |
| [DebugLog](https://github.com/hideakitai/DebugLog) | `b581f7d` (v0.8.4) | MIT | none |
| [ArduinoJson](https://github.com/bblanchon/ArduinoJson) | `733bc4e` (v7.4.2) | MIT | none |

All of these licences are compatible with this project's GPL-3.0-or-later. A binary release must carry their licence texts, and the Apache-2.0 projects' NOTICE files where they have one.

Why each patch exists, and how it was found, is in its own header and in [../README.md](../README.md#reticulum-stack).

**When upstream merges a fix:** move the pin in `fetch.py` to a commit that has it, delete the matching patch, and run `../test/interop/run.sh` and `../../sim/test_rns.py` before trusting the result. `git apply` refuses a patch that no longer fits, so a stale one fails the fetch loudly rather than half-applying.
