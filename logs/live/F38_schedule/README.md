# F38: the schedule record
Evidence for F38 in `logs/failures.md`, saved on 2 Dec 2026.
`scheduled_runs.json`: the 8 runs started by the schedule, from `gh run list --workflow live.yml --event schedule --limit 100 --json databaseId,event,createdAt,headSha,headBranch,conclusion,status,workflowName`.
`main_branch_pushes.json`: GitHub's activity list for `main`, from `gh api "repos/<owner>/<repo>/activity?ref=refs/heads/main&per_page=100"`, reduced to timestamp, activity_type, ref, before and after, for entries since 23 Nov 2026.
The files are kept as saved; the pushes of 24 Nov 08:27 UTC and 2 Dec 10:17 UTC are the two that bound the gap.
