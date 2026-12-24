# Sourced by replay.sh and mutants.sh, so that both build Blood with the same isolated state and pinned code generator.
# Sets `blood`. Call `blood_env NEW_DIR` in a subshell before using it.
llvm=${BLOOD_LIBLLVM:-$(ldconfig -p | awk '/libLLVM\.so\.20\.1 /{print $NF}')}
[[ -f "$llvm" ]] || { echo 'Need libLLVM 20.1. Run: sudo apt-get install libllvm20' >&2; exit 2; }
blood=$(bash tools/blood/install.sh)/blood

blood_env() {
  mkdir "$1/cache" "$1/state"
  # XDG_CACHE_HOME does not move native objects in 0.0.21. BLOOD_OBJ_CACHE does.
  export BLOOD_DB="$1/store" XDG_CACHE_HOME="$1/cache" XDG_STATE_HOME="$1/state" BLOOD_OBJ_CACHE="$1/cache/objs"
  export BLOOD_LIBLLVM="$llvm" BLOOD_CC=${BLOOD_CC:-clang-18}
  export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
  unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON BLOOD_JOBS
}
