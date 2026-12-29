#!/usr/bin/env bash
# Publish the working tree as a pull request from a workflow that nobody watches.
#
# GitHub holds the pull_request runs of a pull request opened with GITHUB_TOKEN
# until a person approves them, and marks them failed when it merges first. With
# VALIDATION=success this script prevents those runs, starts the checks itself,
# and queues the merge. With any other value the pull request stays a draft for a
# person.
#
# Needs GH_TOKEN, GITHUB_REPOSITORY, GITHUB_OUTPUT, BRANCH, TITLE, BODY_FILE, and
# VALIDATION. Writes `already_open` and `url` to GITHUB_OUTPUT.
set -euo pipefail

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git checkout -b "$BRANCH"
git add -A
git reset -q -- .artifacts
if git diff --cached --quiet; then
  echo "There are no changes to publish." >&2
  exit 1
fi
# Check the whole change, binary files too, from a file so that a failed diff
# stops the script.
change="$(mktemp)"
git diff --cached --text > "$change"
if grep -aqE '(gh[opsu]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AUTHORIZATION: basic)' "$change"; then
  echo "The change contains credential-like content; not publishing." >&2
  exit 1
fi
if [ "$VALIDATION" = "success" ]; then
  # Stops the held pull_request runs. workflow_dispatch ignores the marker.
  git commit -q -m "$TITLE" -m "[skip ci]"
else
  # No marker: marking this draft ready must start the checks.
  git commit -q -m "$TITLE"
fi
# Forced: a retry replaces the branch that an earlier run of the same job left.
git push --force "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" "HEAD:refs/heads/$BRANCH"

# Reuse only a pull request whose branch is in this repository.
url="$(gh pr list --repo "$GITHUB_REPOSITORY" --head "$BRANCH" --state open --limit 100 \
  --json url,isCrossRepository --jq '[.[] | select(.isCrossRepository | not)][0].url // empty')"
if [ -n "$url" ]; then
  echo "already_open=true" >> "$GITHUB_OUTPUT"
  gh pr edit "$url" --body-file "$BODY_FILE"
  if [ "$VALIDATION" != "success" ]; then
    gh pr ready "$url" --undo
  fi
else
  echo "already_open=false" >> "$GITHUB_OUTPUT"
  url="$(gh pr create --repo "$GITHUB_REPOSITORY" --draft --base main --head "$BRANCH" \
    --title "$TITLE" --body-file "$BODY_FILE")"
fi
echo "url=$url" >> "$GITHUB_OUTPUT"

if [ "$VALIDATION" = "success" ]; then
  gh pr ready "$url"
  gh workflow run site-ci.yml --repo "$GITHUB_REPOSITORY" --ref "$BRANCH"
  gh workflow run plugin-package-ci.yml --repo "$GITHUB_REPOSITORY" --ref "$BRANCH"
  gh workflow run review-gate.yml --repo "$GITHUB_REPOSITORY" --ref main -f pr="${url##*/}"
  # The default squash message would copy the skip marker to main.
  gh pr merge "$url" --auto --squash --subject "$TITLE (#${url##*/})" \
    --body "Published by tools/open_automation_pr.sh."
fi
