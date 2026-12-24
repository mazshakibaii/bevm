#!/usr/bin/env bash
# Assemble the standalone workspace in a new directory: workspace.sh NEW_DIR
# It joins core/bevm, standalone/direct, standalone/signed and the three native libraries in one package.
set -euo pipefail
standalone=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
root=$(dirname "$standalone")
die() { echo "$*" >&2; exit 1; }
[[ $# == 1 ]] || { echo 'usage: workspace.sh NEW_DIR' >&2; exit 2; }
[[ ! -e $1 ]] || die "$1 exists"
mkdir -p "$1/core" "$1/native"
dir=$(cd "$1" && pwd)

cp -r "$root/core/bevm" "$root/core/eth_tx" "$dir/core/"
bevm=$dir/core/bevm
# The only files that may replace one of core/bevm.
rm "$bevm/native_direct.blood" "$bevm/native_direct_tests.blood"

flags=
for name in crypto curves pairing; do
  out=$dir/native/$name
  mkdir "$out"
  bash "$standalone/$name/build.sh" "$out" >&2 || die "$name did not build"
  [[ -f $out/libbevm_$name.a && -f $out/$name.libs ]] || die "$name has no library"
  flags+=" $out/libbevm_$name.a $(tr '\n' ' ' < "$out/$name.libs")"
done
for file in "$standalone"/{direct,signed}/*.blood "$dir"/native/*/*.blood; do
  [[ ! -e $bevm/${file##*/} ]] || die "${file##*/} is in two places"
  cp "$file" "$bevm/"
done

# Blood links only from inside a package, so the archives become one there. System libraries stay as names.
mkdir "$bevm/native"
libs='"bevm_native"'
{
  echo "create $bevm/native/libbevm_native.a"
  for flag in $flags; do
    case $flag in
      /*.a) echo "addlib $flag" ;;
      -l*) ;;
      *) echo "Unknown link flag $flag" >&2; exit 1 ;;
    esac
  done | awk '!seen[$0]++'
  echo save
  echo end
} > "$dir/native/merge.mri"
ar -M < "$dir/native/merge.mri"
for flag in $flags; do
  [[ $flag != -l* || $libs == *"\"${flag#-l}\""* ]] || libs+=", \"${flag#-l}\""
done
cat > "$bevm/package.blood" <<X
Package {
    name: "bevm"
    version: "0.0.1"
    entry: "bevm.signed_cli.main"
    deps: [Dep { name: "eth_tx", caps: [.Env, .Stdio] }]
    caps: [.Env, .Stdio]
    ffi: Ffi { symbols: ["bevm_*"], linux: Link { libs: [$libs], lib_dirs: ["native"] } }
}
X
cp "$root/workspace.blood" "$dir/"
