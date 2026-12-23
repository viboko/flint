#!/usr/bin/env bash
# SPDX-FileCopyrightText: The flint contributors
# SPDX-License-Identifier: MIT OR Apache-2.0

# Usage: tracking-issue.sh <report-file> <count> <title> <closing-comment>
#
# Keeps one tracking issue in sync with a scheduled workflow's report:
# opens it (or reopens the most recent one) while the report has <count>
# things to fix, updates its body to the latest report, and closes it with
# <closing-comment> once there are none. Found by the marker that is the
# report's first line (MARKER in the script that writes it). Needs GH_TOKEN
# (issues: write) and REPO (owner/name) in the environment. Used by
# .github/workflows/mutants.yml and advisories.yml.
set -euo pipefail

report=$1
count=$2
title=$3
closing=$4
marker=$(head -n 1 "$report")

if ! [[ "$marker" =~ ^\<!--\ flint-[a-z-]+-report\ --\>$ ]]; then
    echo "The report doesn't start with a flint report marker." >&2
    exit 1
fi

# Most recently created first. Collected in full rather than piped into
# `head`, which could close the pipe early and fail under pipefail.
numbers=$(gh api --paginate "repos/$REPO/issues?state=all&creator=github-actions%5Bbot%5D&sort=created&direction=desc" \
    --jq ".[] | select(.pull_request == null and (.body // \"\" | startswith(\"$marker\"))) | \"\(.number) \(.state)\"")
latest=${numbers%%$'\n'*}
number=${latest%% *}
state=${latest#* }

if [ "$count" -gt 0 ]; then
    if [ -z "$latest" ]; then
        gh api -X POST "repos/$REPO/issues" -f title="$title" -F body=@"$report" > /dev/null
    else
        gh api -X PATCH "repos/$REPO/issues/$number" -F body=@"$report" -f state=open > /dev/null
    fi
elif [ -n "$latest" ] && [ "$state" = open ]; then
    gh api -X PATCH "repos/$REPO/issues/$number" -F body=@"$report" -f state=closed > /dev/null
    gh api -X POST "repos/$REPO/issues/$number/comments" \
        -f body="$closing" > /dev/null
fi
