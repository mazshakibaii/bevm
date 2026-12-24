#!/usr/bin/env bash
# Install the pinned compiler outside the user's normal Blood installation.
set -euo pipefail
cd "$(dirname "$0")/../.."
version=0.0.22
case "$(uname -sm)" in
  'Linux x86_64') target=linux-x86_64; digest=f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b ;;
  'Linux aarch64') target=linux-arm64; digest=2a40114ff137097ea3910351f8859762712af567d5d4387ccf92ed15071da468 ;;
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
