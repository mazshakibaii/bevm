# Sourced by verify.sh. Keeps only these settings of the caller, so that nothing left over in a shell chooses what is built
# or tested. BEVM_FRAME, RUSTC_WRAPPER, CARGO_PROFILE_*, PYTHONPATH and exported functions are examples of what must go.
while IFS= read -r name; do
  case $name in
    HOME | PATH | PWD | USER | LANG | TMPDIR) ;;
    CARGO_HOME | RUSTUP_HOME | RUSTUP_TOOLCHAIN | UV_CACHE_DIR | BLOOD_LIBLLVM) ;;
    http_proxy | https_proxy | no_proxy | HTTP_PROXY | HTTPS_PROXY | NO_PROXY | SSL_CERT_FILE | SSL_CERT_DIR) ;;
    *) unset "$name" ;;
  esac
done < <(compgen -e)
while IFS= read -r name; do unset -f "$name"; done < <(compgen -A function)
unset name
