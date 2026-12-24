export default {
  extends: ['@commitlint/config-conventional'],
  // The defaults let `fixup!` and untyped `Revert "..."` messages through.
  defaultIgnores: false,
  ignores: [(message) => message.startsWith('Merge ')],
  // Names such as SLOAD or REVM may start a summary.
  rules: { 'subject-case': [0] },
};
