# Changelog

## 2026-12-17

- PR #66 cutover audit against 3dd96218. The sealed December 17 evening
  submission compiled unchanged with four automatic carries. No historical
  files or private inputs are included here.
- In scripts/v2/resilience.py, recover a compiler rejection after unsuccessful
  repair under the existing slot lock. Waiting for the scheduled job loses
  the recovery window because the submitted file freezes the pack. Preserve
  the original, reject unsafe or mismatched inputs and label backup editions.
  Count V3 evening carries before generating deterministic coverage notes.
- Added recovery, pack mismatch and coverage cases in tests/test_resilience.py.
  Pass the replay clock once through compose in tests/test_submission_regressions.py
  to fix the remaining CI error. Local checks passed for 44 targeted Python
  tests and 15 watchdog tests. Hosted checks remain the merge gate.

- Add Implementation Plan.md with the five agreed Oracle V3 phases,
  deployment status, remaining work and the seven-day quota measurement.
- Record the verified PR #65 publication and preserve historical editions.

## 2026-12-16

- Begin Oracle V3 editorial phases 1 and 2. Keep the three Cyprus feeds.
  Prioritise local housing, permits, finance, taxation, grants, energy and
  Limassol. Reopen safe, timely links discovered in a sealed midday pack
  during evening research. Retain the 24 article reads and 48 KB digest cap.
- International reporting comes first in both editions. Five events are
  normal. Allow up to ten with a documented impact score of 8/10 or higher
  per extra event. Preserve old budgets on archived inputs. Keep favourite
  sports ahead of the watchlist. Make wider sports optional.
- Rank five eligible provider moves with timestamps, separate benchmark
  comparisons and current related analysis. Accept concise 30–100 word
  insights for V3. Show a personal topic index and only current verified
  deadlines. Morning official-page checks cannot renew verification.
- Update the schema, collection, digest, compiler, readers, generated task
  prompts and deployment example together. The private scheduler separately
  excludes midday recovery. The midday task is paused. Existing published
  editions and the Wire remain intact.
- Local checks included 26 targeted tests, ten offline fallback compilations
  with schema and image checks, and a two-edition reader preview at 390px
  with JS and 1440px without JS. Seven of ten original submissions also
  passed when reprojected. Three correctly required additional exclusion
  decisions for newly visible stories. No historical submission was changed.
  Account usage and live editorial quality require new scheduled editions.
- GitHub Actions ran 386 tests with one failure from the former Cyprus
  specification wording. Update the contract assertion to check the V3 target.

## 2026-12-15

- Add private-host slot recovery in scripts/v2/resilience.py and submit_synthesis.py
  for missed submissions and the no-poll compiler handoff. A single Gemini
  selection of host-verified edits preserves article prose. Unrepairable
  submissions fail closed. For an empty slot, try a projected digest then
  dated publisher extracts with the original sealed tables, assets and SHA.
  Backup titles identify the method. Keep reason codes in private summaries.
- Update deployment examples for the shared Actions queue, main-branch
  fast-forward guard and T+30 eligibility on existing ticks. Deploy the
  engine before the private workflows. Use only a billing-disabled Gemini
  project. Missing keys take the deterministic path.
- Ten offline resilience tests passed in Python 3.12 including a writer race
  and simulated 429. Three archived morning/midday/evening packs passed
  deterministic compilation, schema and freshness replay. Evidence and
  release gates can still block publication. No live model call.
- Expanded the replay to 15 archived packs with all checks above passing.
  Two independent local Git clones racing a bare main accepted exactly one
  submission. PR #64 run 49516457846 timed out during validation at 30
  minutes. Allow 60 minutes for the same content-checks.yml job without
  changing any gate, trigger, receipt or publication requirement.

- Unify the repository task prompts under `prompt_version: v2.1-no-poll`, including the generated slot copies.
- Require an immediate compact submission receipt and termination after private submission, removing post-submit polling and Pages wait instructions while preserving editorial and evidence rules.
- Add a regression test for prompt version consistency and post-submit termination.

- Share the 2026–2028 NYSE calendar between prefetch and build validation.
  The November 28–29 packs used the November 27 early close, already addressed
  in 52340d09. A finished provider interval alone cannot prove a closing trade.
  Refresh the published holiday and shortened-session calendar before 2029.
- Read the Euribor daily table day-first and keep its fixing date. The previous
  month-first parser could reject a recent fixing as stale. Record market failures
  in private preparation metrics without changing providers or public quote fields.
  The original December 14 HTTP bodies were unavailable for replay.
- Collect independent sealed-submission defects before writing, including duplicate
  analysis URLs, coverage, candidate conflicts and reference-token limits.
  Structural parsing and pack trust checks remain prerequisites for dependent checks.
- Verified 44 focused offline tests and 1,096 archived New York closing observations.
  Full browser and deployment checks remain with CI.

- Pre-merge audit tightened Euribor dates to exactly DD/MM/YYYY, including
  04/12/2026, and removed the legacy US and ISO fallbacks. An NYSE observation
  after 2028 now blocks close validation and reports a private collection reason.
  All 47 focused tests passed, including a private diagnostic marker checked
  against compiled JSON and rendered market HTML. The private submit workflow
  consumes only the successful edition_id output and the process exit status.
