const credit = /^[a-z-]+-by:.*(\bclaude *(code|opus|sonnet|haiku|fable|[\d.]+| )*(<|$)|@anthropic\.com)|^claude-session:|generated (with|by) .{0,3}claude|claude\.ai\/code/im;

export default {
  extends: ['@commitlint/config-conventional'],
  // The defaults let `fixup!` and untyped `Revert "..."` messages through.
  defaultIgnores: false,
  plugins: [{ rules: { 'no-claude-credit': ({ raw }) => [!credit.test(raw ?? ''), 'remove the Claude credit lines'] } }],
  rules: {
    'no-claude-credit': [2, 'always'],
    'scope-empty': [2, 'never'],
    // AGENTS.md says what each one covers.
    'scope-enum': [2, 'always', [
      'bevm', 'tx', 'trie', 'native', 'crypto', 'standalone', 'examples', 'adapters', 'bench',
      'evidence', 'site', 'docs', 'ci', 'release', 'deps', 'repo',
    ]],
    // Names such as SLOAD may start a summary, and a body may hold long lines such as timings.
    'subject-case': [0], 'body-max-line-length': [0], 'footer-max-line-length': [0],
  },
};
