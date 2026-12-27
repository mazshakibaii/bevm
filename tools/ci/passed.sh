# Sourced by merged.sh and plan.sh. Did the release gate pass on COMMIT, in every run of it? Needs GITHUB_REPOSITORY and GH_TOKEN.
passed() { # COMMIT
  local gates
  gates=$(gh api "repos/$GITHUB_REPOSITORY/commits/$1/check-runs?check_name=release%20gate&per_page=100" \
    --jq '[.check_runs[] | select(.app.slug == "github-actions") | .conclusion // "none"] | unique | join(" ")') && [[ $gates == success ]]
}
