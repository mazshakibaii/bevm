#!/usr/bin/env bash
# Install the pinned compiler outside the user's normal Blood installation.
set -euo pipefail
cd "$(dirname "$0")/../.."
version=0.0.24
case "$(uname -sm)" in
  'Linux x86_64') target=linux-x86_64; digest=e17a873659d8efbc8b772a50fdfda5d4caa34918f03d69b7bbc519028aceda94 ;;
  'Linux aarch64') target=linux-arm64; digest=668b100fa33ad18a6ecd06977bf758c0c24eccdcdf2ea8f813d37d83c7f483d9 ;;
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
