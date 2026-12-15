# Changelog

## 2026-12-15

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
