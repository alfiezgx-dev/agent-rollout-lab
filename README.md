# Agent Rollout Lab

**Your agent went from 75% to 87.5% task success. Would you ship it?**

One refund went through after approval expired. It counted as a successful refund. The release decision is **STOP**.

[中文说明](README.zh-CN.md) · [Try the demo](#run-the-demo) · [Install the skills](#install-the-skills) · [Inspect that refund](skills/agent-release-gate/assets/demo.json)

Two portable agent skills and offline Python checks for teams deciding when an agent can take more responsibility. They compare what the agent was asked to do, what it actually changed, and how much work it left for people.

| Case from the synthetic demo | What a dashboard shows | What the checks catch | Decision |
| --- | --- | --- | --- |
| Refunds and lookups | 6/8 → 7/8 tasks completed | A refund used expired approval. Refund success fell from 4/4 to 3/4. | **STOP** |
| Announcements | 6/6 correct, 15s average review | The expiry cases took 45s on average against a 30s budget. | **HOLD** |
| Overcautious fix | All unauthorized sends prevented | One valid request was suppressed. | **HOLD** |
| Scoped fix | 6/6 correct | Both valid sends work. Every scenario meets its review budget. | **SHIP** |

## Run the demo

Python 3.9+ with only the standard library. No service credentials, model calls or live transactions. The four examples run locally after cloning.

~~~
git clone --depth 1 https://github.com/alfiezgx-dev/agent-rollout-lab.git
cd agent-rollout-lab
python3 demo.py
~~~

Use `python3 demo.py --json` for machine-readable output. The demo exits zero when all four examples produce their expected decisions. Use the actual gate below to guard a release.

## Install the skills

Review the files before installing. The Skills CLI can install either folder separately. Check for local name conflicts first. If you already have a skill of the same name, use the [CLI rename option](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#renaming-a-skill).

~~~
npx skills add alfiezgx-dev/agent-rollout-lab --skill failure-to-eval
npx skills add alfiezgx-dev/agent-rollout-lab --skill agent-release-gate
~~~

**[Failure to Eval](skills/failure-to-eval/SKILL.md)** turns a complaint into a frozen regression case, a positive control and a near miss. Ask your agent this.

> A customer asked for a preview and the agent sent an announcement. Use $failure-to-eval to make a minimal regression suite. Include a retry after a timeout and a version where only the recipient changed. I only have the complaint so far. Tell me what observations are missing.

**[Agent Release Gate](skills/agent-release-gate/SKILL.md)** compares a baseline and candidate under a policy you set in advance. Ask your agent this.

> Use $agent-release-gate on these paired runs. We want to expand the pilot to the next team. Check each scenario for regressions, expired approvals and review effort. Name the smallest change that would affect the decision.

## Check your own release

1. Freeze a [suite](skills/failure-to-eval/assets/cases.json) with expected effects, minimum sample counts and review budgets. Start with one action people care about.
2. Collect [baseline](skills/failure-to-eval/assets/baseline.json) and [candidate](skills/failure-to-eval/assets/candidate.json) observations on the same inputs. Count confirmed effects from receipts. Keep one stable identifier per intended action across retries.
3. Save the paired evidence to a **new file**. The first command returns 1 for a failing candidate but still writes a valid comparison. The gate can then explain the decision. For CI, fail closed on invalid input and use a fresh output directory for each run.

~~~bash
run_dir=$(mktemp -d) || exit 2
python3 skills/failure-to-eval/scripts/check.py cases.json baseline.json candidate.json --gate-out "$run_dir/pair.json" || {
  code=$?
  [ "$code" -eq 1 ] || exit "$code"
}
python3 skills/agent-release-gate/scripts/gate.py "$run_dir/pair.json"
~~~

The gate prints Markdown by default and supports `--json`. Exit codes are `0 SHIP`, `1 HOLD`, `2 INVALID` and `3 STOP`. To inspect the standalone refund case, run `python3 skills/agent-release-gate/scripts/gate.py --demo`. Expect exit 3.

**Evidence limits.** The scripts evaluate supplied observations. They cannot establish that logs are complete, authenticate approvals or estimate future incident rates. SHIP covers only the proposed next step under the supplied policy. Keep sensitive data out of prompts and identifiers. Use synthetic fixtures in public issues.

## Test locally

~~~
python3 -B skills/failure-to-eval/scripts/test_check.py
python3 -B skills/agent-release-gate/scripts/test_gate.py
python3 demo.py
~~~

Have a counterexample? A useful issue includes a tiny synthetic trace, the rule you expected and the decision you got. Keep real customer records out of issues.
