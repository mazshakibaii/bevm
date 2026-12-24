#!/usr/bin/env bash
# Install the pinned compiler outside the user's normal Blood installation.
set -euo pipefail
cd "$(dirname "$0")/../.."
version=0.0.21
[[ $(jq -r .blood.tag parity/data/baselines.json) == "v$version" ]]
case "$(uname -sm)" in
  'Linux x86_64') target=linux-x86_64; digest=d04da5052614a835d88a8b8f8e6a49d1a0351bdb8d20b0428f71d397247ab53c ;;
  'Linux aarch64') target=linux-arm64; digest=6b64e1616218c160e4d42788cf559bff881f454b457e60e7df96f60ffa298870 ;;
  *) echo 'Use a Linux x86_64 or arm64 worker.' >&2; exit 1 ;;
esac
dir="$PWD/.toolchains/blood-$version-$target"
mkdir -p .toolchains
stage=$(mktemp -d .toolchains/stage-XXXXXXXX)
trap 'rm -rf "$stage"' EXIT
url="https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-$target.tar.gz"
curl --fail --silent --show-error --location --retry 3 "$url" -o "$stage/blood.tar.gz"
echo "$digest  $stage/blood.tar.gz" | sha256sum --check --quiet
mkdir "$stage/bin"
tar -xzf "$stage/blood.tar.gz" -C "$stage/bin"
test -x "$stage/bin/blood"
if [[ -e "$dir" || -L "$dir" ]]; then
  [[ -d "$dir" && ! -L "$dir" ]] && diff --no-dereference -qr "$stage/bin" "$dir" >&2 || {
    echo "Preserving incompatible local files in $dir" >&2; exit 1;
  }
else
  mv -T "$stage/bin" "$dir"
fi
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local
actual=$("$dir/blood" --version)
[[ "$actual" == "blood $version"* ]] || { echo "$actual" >&2; exit 1; }
echo "$actual" >&2
printf '%s\n' "$dir"
