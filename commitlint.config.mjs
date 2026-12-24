export default {
  extends: ['@commitlint/config-conventional'],
  // The defaults let `fixup!` and untyped `Revert "..."` messages through.
  defaultIgnores: false,
  // Names such as SLOAD may start a summary, and a body may hold long lines such as timings.
  rules: { 'subject-case': [0], 'body-max-line-length': [0], 'footer-max-line-length': [0] },
};
