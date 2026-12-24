# Bundled agent skills

The [skills](skills/) are unmodified upstream copies, including their references, examples and scripts.

| Skills | Source | Licence |
|---|---|---|
| `code-review`, `codebase-design`, `diagnosing-bugs`, `domain-modeling`, `pr`, `prototype`, `research`, `tdd`, `wizard` | [Matt Pocock's engineering skills](https://github.com/mattpocock/skills/tree/688f28b1fffc493a91d0d92f4a41ec1a8a853194/skills/engineering) at `688f28b1` | [MIT](licenses/mattpocock-skills.txt) |
| `blood` | [Blood skill](https://github.com/anomalyco/blood/tree/37743b769c9addf5c6ed0357caede6d6e8979992/skills/blood) at `37743b76`, matching the compiler baseline | [MIT](licenses/blood.txt) |

The `pr` skill also carries its own [credits](skills/pr/CREDITS.md). These licences do not cover BEVM.

[skills.lock.json](skills.lock.json) records both source revisions and the upstream Git blob ID of every bundled file and licence. `python3 -B -m unittest discover -s tests -p test_skills.py` checks them. To update a skill, review the new upstream instructions and scripts, replace its whole directory and take the new IDs from the upstream tree.

Some upstream text assumes more than this repository holds. `code-review` mentions a setup skill that is not bundled. The issue tracker is already described in [issue-tracker.md](../docs/agents/issue-tracker.md). Some Blood helper programs need a full Blood source checkout. Use the commands in the [build guide](../docs/build.md) instead.
