# Sourced by build.sh and test.sh with `work` set: the pinned compiler with caches of its own under $work.
if ! blood=$(command -v blood) || [[ $(BLOOD_TOOLCHAIN=local blood --version) != 'blood 0.0.21 '* ]]; then
  PATH="$(bash "$root/tools/blood/install.sh"):$PATH"
fi
unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON
export PATH BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_CALLS=off BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1
export BLOOD_CC=${BLOOD_CC:-clang-18} BLOOD_JOBS=${BLOOD_JOBS:-2}
export BLOOD_DB=$work/store BLOOD_OBJ_CACHE=$work/objs XDG_CACHE_HOME=$work/cache XDG_STATE_HOME=$work/state
mkdir -p "$XDG_CACHE_HOME" "$XDG_STATE_HOME"
