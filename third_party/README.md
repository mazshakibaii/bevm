# Third-party material

The [inventory](inventory.md) covers the code in the binaries and the tools that build them. The rest of this page covers the skills copied into the source.

## Vendored skills

The repository includes all 20 published engineering skill directories from [Matt Pocock's skills](https://github.com/mattpocock/skills/tree/688f28b1fffc493a91d0d92f4a41ec1a8a853194/skills/engineering) and the [Blood skill](https://github.com/anomalyco/blood/tree/37743b769c9addf5c6ed0357caede6d6e8979992/skills/blood) matching the compiler baseline. The original Markdown, companion scripts, references, examples and agent manifests are kept under [the local skill directory](../.agents/skills/). Both projects publish under MIT. See the [Matt Pocock licence](mattpocock-skills/LICENSE) and [Blood licence](blood/LICENSE).

[skills.lock.json](skills.lock.json) records source revisions and every upstream Git blob ID for the included files. These IDs check content identity. Review any new upstream instructions and scripts before updating. Replace complete skill directories, regenerate the affected entries and run `bash tools/ci/verify.sh`. No remote installer is needed. Some upstream helper programs assume a full upstream source checkout. BEVM's commands are documented in [the build guide](../docs/build.md).
