# Changelog

## 2026-12-31

- Fixed the photo and change-note browser fixture in
  `tests/test_reader_layout.py`. The evening update moved an unchanged
  article to the first position after PR 95 passed. Select the same
  original report by its story ID and require exactly one visible,
  nonempty change note before checking its placement. No changes to
  published copy, templates or workflow. Reproduced both errors on the
  combined day. All 23 focused tests and six browser cases passed with
  the fix. The morning-only day also passed, and removing the expected
  note from an in-memory copy failed both script settings as intended.

- Restored the newspaper design from `754330a7` before the recent UI
  redesigns. The warm page, double rule, serif headlines, right-hand
  lead photograph and photo-led 3/2/1 grid return. Kept the lead impact
  and change notes in view. Tightened the masthead area, grouped story
  metadata and aligned actions. Small cards remain an opt-in setting
  under More. Existing explicit reader preferences are preserved.
- Changed `templates/v2/newspaper-ui.css`, `article.css`, `reading.js`,
  the reading contract and browser tests. No editorial or pipeline edits.
  The 18 focused tests and four browser cases passed on the December 31
  preview. Checked light and dark themes, mobile and laptop views, and
  adjusted navigation for narrower laptops.
- The first Linux run reported a dossier navigation failure. Reproduced
  two calls to focus the destination for one keyboard activation. Use
  hashchange for new fragments and handle repeated fragments directly.
  Added regression coverage to `tests/test_reader_context.py`. The old
  script failed the new assertion and all nine focused checks passed with
  the fix.

- Made smaller cards the default below 700px and separated the phone
  and desktop preferences. In `templates/v2/reading.js`, `newspaper-ui.css`
  and `article.css`, use a shared 16px default, more compact headlines,
  thumbnails and two columns for regular laptop news. The full report
  remains available in place, in print and without scripting.
- The previous two-sentence prompt left too little space for context.
  `scripts/v2/prepare_run.py` marks new compact digests and
  `scripts/v2/context_view.py` asks for 50–70 words when supported.
  Keep the existing budgets, evidence allocation, old seals and carries.
  Updated `BRIEFING_SPEC.md` and browser and digest regression tests.
- 41 focused tests passed. Checked four browser cases on the morning
  and cumulative pages with the candidate assets. The two news grids
  together took 2,517px at 390px and 2,086px at 1366px in Chromium.

- Shortened phone cards without reducing the reader's type size or
  cutting the report. In `templates/v2/newspaper-ui.css` and `reading.js`,
  float thumbnails beside headlines, keep the full width for facts and
  place change notes and provenance in a disclosure. Full mode and print
  expand those notes. Without scripts they stay in the document and the
  return link stays clear of the controls. Desktop keeps the original layout.
- Updated `BRIEFING_SPEC.md` and `tests/test_reader_layout.py` to cover
  mobile geometry, keyboard disclosure, resizing, print and no-JS reading.
  At 390px the nine regular cards in the 31 December Chromium preview
  averaged 579px high, down from 878px. The focused set of 18 tests passed.

- Made the Greek reports easier to read in the newspaper and article reader
  (`templates/v2/newspaper-ui.css`, `article.css` and `reading.js`). Use
  19px body type by default, more space between lines and shorter lines.
  Separate long summaries visually at sentence boundaries while preserving
  the original text. Show facts before tags and source details. Give World
  and Cyprus one story per row, retaining the grid for smaller cards.
- Updated the reading contract in `BRIEFING_SPEC.md` and added browser
  coverage in `tests/test_reader_layout.py` for text integrity, print,
  large type, mobile controls and reading without JavaScript. All 17
  focused reader, intelligence, UI content and opening tests passed.

- Restyled the shared daily newspaper, editions and article pages for
  faster scanning. Reduce space taken by oversized headings, duplicate
  spacing and stacked metadata. Adapt the lead photo and copy to wide,
  tablet and phone layouts. Align article controls and group market reports.
- Added optional compact cards with native, individually expandable facts.
  Keep standard facts open by default and always reveal them in full mode.
  Expose the local text size preference in the newspaper menu and at the
  top of each article. No reporting, storage service or scheduler changes.
  Checked 16 local tests including Playwright coverage of both preferences,
  themes, reading modes and article navigation at 320, 390, 768 and 1440px.
  The first Linux run flagged a layout assertion. Reproduced toolbar
  wrapping with wider fallback fonts at 320px. Reserve space for the
  section label, the 30-second control and the disclosure markers.
  Added a wider-label browser case while retaining all existing checks.

- Filter repeats before preparing article evidence in all profiled desks.
  Compare the current collection and 30 days of visible sources from
  submitted, published editions. Keep changed facts available and skip
  missing history without blocking preparation. Reuse existing repair
  slots for fresh reporting, including same-club alternatives.
- Prioritise corroboration over longer extracts when repeats are removed.
  Added regressions for reprints, reversions, corrections, revised tolls,
  archive isolation, sports repair and the sealed digest. No schedule,
  publication history or saved task changes.

- Compare recent casualty reports across outlets. Only a count change
  in an otherwise matching headline with a shared place can defer an
  ordinary world read. Preserve exceptional stories and keep deferred
  reports available for shortages. Flag reworded reports for editorial
  comparison only. Never assign a story ID from these signals. New
  decisions, risks, rescues and corrections still merit coverage.
- New profile-backed digests honour equal top sports preferences and
  direct authors to lead with substantive changes. The deterministic
  backup records its reason when skipping a repeated count template.
  Regenerated the maintained task copies. Installed schedules unchanged.
  Checked 81 focused tests and prompt generation.

- Support an optional private reader profile for ranked morning and evening
  packs. Order comparable local alternatives within the existing diversity
  groups after reserving finance. Keep high-impact news, other desks and
  the 24-request ceiling intact.
- Reconstruct 30 days of published changes at the preparation cutoff.
  Ignore unchanged carries. Separate exact or reviewed source matches from
  topical follow-ups and require an explicit supported review for outcomes.
  Private context is bounded to 1,200 bytes after evidence allocation.
  Added regressions for isolation, time boundaries, reviews, selection and
  the public prompt filter. See maintenance notes for rollback.

- Prepare one compact author view for new morning and evening facts-v1
  packs. Preserve the full allocation of source passages before shortening
  instructions and removing duplicated inventory and internal ranking fields.
  Show required decisions by ID and explain automatic evening carries.
- Seal the actual visible candidate IDs with the research pack. Use those
  IDs for submission review without rebuilding or parsing the author view.
  Keep earlier packs and midday collection compatible. Added six tests for
  replay, visibility, slot rules and byte pressure. 91 focused tests passed.

- Accept the two market decisions plus one distinct urgent world decision
  in the edition schema. Use the same priority selector during collection
  and offline replay. Test the maximum set, overlap and stale flags.
- On a JSON Schema rejection, try the existing sealed backup once without
  requesting a model repair. Keep the submitted copy and apply the same
  checks to the backup. A second rejection leaves the last edition intact.
- Reproduced the morning rejection and validated the original ten articles
  with all three decisions and the archive registry. Replayed at the
  original compile step time. The later deployment is separate.
  All 80 focused tests passed, including a browser rerun with the
  installed Chromium path.

## 2026-12-30

- Show a short Greek notice for backup and corrected editions on the dated
  paper, cumulative day and current newspaper, including the saved portal
  copy. Preserve the affected slot and original publication time. The
  December 28 and 29 evening corrections have no recorded correction time.
  Bind reviewed notes to the reporting digest and show a separate correction
  clock only when supplied. Added metadata and rendering tests.

- Report per-edition delivery in the private job summary. Scheduled backup
  skips now check the exact published inputs and both live newspapers.
  Distinguish an archive entry from the current day. A later preparation
  checks the previous active slot in case the recovery window was missed.
- Invalidate old live results before a publication retry, keep completed
  pushes and require the original checked release. Cover stale receipts,
  interruptions, delayed publication and recovery with synthetic tests.

- Preserve exact saved article links across corrections. A separate public
  index covers previously published copies that are absent from ordinary
  search. Load it only for unresolved bookmarks. Label earlier copies and
  offer the corrected edition separately. Keep current bookmarks usable if
  the additional index is unavailable.
- Check retained article identities, original publication times and files
  before release. Include revision inputs in build invalidation and verify
  the saved index at deployment. Stage the search worker with reader assets.
  Added synthetic build, browser, recovery and keyboard regressions.

## 2026-12-29

- Restored the December 28 and 29 evening papers in Greek with the original
  publication times. Cuba leads the first paper. The second keeps the Cyprus
  foreign ministry report with its morning attribution. Labeled the historic
  Cuba photograph and reviewed Greek image descriptions. The former manifests
  and original articles remain available to verify earlier references.
  Both corrected editions passed composition and 108 focused tests passed.

- Normalize underscores in Markdown tags and ignore a redundant skip only
  for a non-priority item already covered with its exact reporting source.
  Keep unknown IDs, contradictory priority decisions and invalid tags blocked.
- Require Greek news headlines and summaries. Select Greek evidence for
  emergency excerpts and keep the last good edition if none qualify.
  Protect a major world event for explicit review and rank significant
  international developments ahead of routine automatic evening carries.
  Prefer intact sentences reporting a current action over background or
  memorial coverage. Include earlier public manifests in the release receipt.
- Support an exact previous edition manifest under content/edition-revisions
  so a correction can preserve the baseline used by a later paper. Validate
  its ID, timestamp, status and fingerprint with the original articles.
  Added regression coverage for recovery, priority and tampering.

## 2026-12-28

- Readers can open saved articles directly from the paper or an article.
  The list keeps dated editions separate, updates across tabs and keeps
  keyboard focus in reach after removal. Bookmarks stay in the browser.
  Browser tests cover narrow screens, keyboard use and unavailable storage.

- The builder can reuse unaffected editions when reviewed articles add new
  content-addressed source photos. Shared changes, missing files and edited
  outputs still trigger a full render. Candidate checks report the reason.
- Main publication can use the preceding commit's successful full Pages
  audit after checking the exact release and file hashes. It still verifies
  the live receipt, changed files, current editions and reader assets.
  Missing proof triggers full verification. The independent Pages audit
  always checks every file. Portal checks and editorial gates are unchanged.

- Archive search lays out the first results immediately during typing and
  defers off-screen layout briefly. Returning to a report uses real card
  heights. Added a mobile test for focus and exact scroll restoration.
  Search styling and controls now ship with the verified candidate.

- Today's paper separates the reviewed edition time from the last successful
  Wire collection. It flags a missing edition after a 30-minute grace period
  and keeps dated copies independent. Reader controls support keyboard access,
  reduced motion and zoom. Script-only actions stay hidden without JavaScript.
  The build now stages shared reader assets with the pages they support.
- Validation uses read-only source access. Only the publisher on a verified
  main push can write the release. Pull requests retain a compact check report
  without raw logs or a copy of the site. Added browser and workflow regressions
  for interrupted refreshes, unavailable media, freshness and retry boundaries.
- Fixed a regression test that assumed local error details were always public.
  The 16 targeted tests passed with the Actions flag set. Failed unit runs
  retain numeric totals and can identify public test methods in the job log.

- The sources panel now groups read evidence by its recorded reporting
  origin, shows shared wire credit and links to the reviewed outlook where
  available. Different publishers may rely on the same account.
- Readers can trace a story from its first report through the most recent
  change, corrections and earlier editions available at publication.
  The renderer uses the story registry and reviewed links. An edit to an
  earlier issue also refreshes later histories in incremental builds.
- Readers can follow topics and programmes on this device or clear those
  choices. The complete archive includes the last review time, terms and
  official source. Expired or conflicting notices cannot prompt an application.
  The full briefing and archive remain available without JavaScript.
- Local checks passed for all 11 recent daily pages, the 20 edition tests,
  eight opening tests and five new regressions including keyboard access
  with browser storage unavailable. Collection and publishing budgets are unchanged.

## 2026-12-27

- Archive search used to normalize the entire index and render every match
  for each keystroke. A browser worker now prepares the complete text once,
  ranks title and tag matches, and returns 24 results per page. Readers can
  switch between grouped stories and exact editions, sort by date, filter
  by section, date range, changes or saved articles and revisit older links.
- The compact index retains the existing text, IDs and dated URLs. It adds
  edition time, section and recorded change status from published records.
  Unknown statuses stay unclassified. Bookmarks use the existing per-edition
  keys. Search, pagination and expanded history survive a trip to an article.
  No new collection, model calls, scheduled checks or reader analytics.
- Added index and browser regressions. Local full-archive comparisons found
  identical dated URL sets for both tested Greek queries in both views,
  including 2,029 matches across 85 pages. Updated the older browser check
  to verify both body-only matches and the original dated link in the new
  relevance order.

- The V3 headline and its reader link were below repeated summary panels
  and a long list of unlinked changes. Open the newspaper and individual
  editions with the linked lead, edition time and a short reviewed
  implication when available. scripts/v2/opening.py links developments
  and sources, retains baseline facts by story ID and separates corrections.
  Keep ambiguous historic notes as text. Retain independent market notes,
  availability notices, complete story cards and the separate chronology.
- New V3 editions keep the reviewed summary with its references under
  daily.summary_60s and daily.summary_story_ids. Skip duplicate scan text
  and empty axis notices. Count the summary once in reading estimates.
  An archived summary that matches its linked headline appears just once
  in the overview. Existing published inputs and legacy editions stay intact.
- The 30-second view opens the linked overview. Jumps reveal the target
  story or sources and move focus. Printing restores the original mode.
  Check the first useful link in the existing preview. The new maintenance
  tests cover 320px and 390px mobile, dark mode, keyboard navigation,
  print, no-JavaScript desktop and original timestamps. Eight opening tests,
  20 V3 tests and 22 synthesis tests passed locally. No new scheduled
  requests, editorial fields or research budgets.

- Daily cards lost the change times already supplied by reviewed articles.
  scripts/v2/build.py and daily.py now combine explicit statuses from all
  participating versions and documented events at their original instants.
  An unchanged carry preserves earlier changes. The evidence rules for the
  timeline remain in place. The reader reports an empty filter result.
- The last three-edition day was December 16. Use morning and evening for
  expected publications from December 17, retaining any published midday
  links. The daily record, desktop and mobile menus use the same schedule.
  An absent slot is pending until a later slot or day is published. The
  incremental build revisits a prior unfinished day at rollover. The original
  input fingerprint keeps the display fix from advancing news timestamps.
- Local checks covered the 21 existing daily tests, synthetic changes,
  correction and carry history, baseline availability, rollover and the
  edition menus. Chromium checked 12 mobile days and three desktop dates
  with and without JavaScript. December 20–27 each returned exactly six
  changed cards. The mobile preview now checks story IDs, tags and reset
  inside its existing session. No change to scheduling or research budgets.

- Maintenance tests were copying the growing archive and repeatedly building
  unrelated editions. Use isolated, dated inputs in tests/build_fixture.py for
  staging, rollback, corrections, incremental parity, photo reuse and rendering.
  Keep the original photo bytes, reviewed reuse sources, contracts and earlier
  publication state needed by each case. Require the exact invalid-image
  exception and verify that an old correction stays off the later front page.
- Keep all maintenance tests and the normal candidate checks. Compare every
  rendered file across clean and incremental builds on three days by default.
  scripts/v2/checks.py selects the complete archive for that test during an
  explicit full audit, reports step timings and logs the slowest unit cases.
  Documented focused commands and the archive option in maintenance/OPERATIONS.md.
- Reproduced a Windows order dependency. Restoring environment mocks in
  place dropped an empty Git configuration value from the environment of
  later subprocesses. Swap the mock mapping without clearing the process
  environment. All seven affected tests passed together in discovery order.
- Local Windows staging regression went from 829.801 seconds to 14.180 and
  44.782 seconds in separate focused runs. The current source preview passed
  four Chromium cases. Local discovery took 1,488.401 seconds for 440 tests
  with one Git initialization error before the mock repair. The affected
  rerun passed. Full discovery was not repeated after the targeted fix.
  This is a local maintenance change. Hosted timings and an explicit historical
  audit remain unverified.

## 2026-12-24

- Pages also built a maintenance merge before the publisher recorded its
  source hashes. Skip the automatic audit when no docs changed. Keep manual
  audits and public-file checks, and run maintenance checks on verification
  workflow changes so the release receipt includes the updated workflow.

- Fix preview failures when a citation between sentences leaves two spaces.
  Remove redundant spaces at that boundary in new submissions and compare
  archived summaries using browser whitespace rules. Keep nonbreaking spaces,
  visible prose and source validation intact.
- Recognize pending edition submissions before automatic Pages verification.
  Source photos can arrive ahead of the release receipt. Keep the publisher,
  receipt checks on releases and manual audits intact.
- Added citation and preview regressions. Confirmed the workflow distinguishes
  four submissions from two releases and passed 18 news regressions locally.

## 2026-12-20

- Reviewed the shared regional report for the Paraguay floods and Peru
  landslide as distinct events. The archive had one unresolved collision
  and now passes across 1,108 stories. Preserve both IDs and all evidence.
- Mark prior reporting IDs on each matching digest source and direct authors
  to use separate evidence or defer unrelated events. Run the existing
  registry check before public submission, outside generation retries.
  Added regressions for source attribution and exact review enforcement.

- Phase 7 adds facts-v1 to new ranked packs in prepare_run.py. news_digest.py
  and context_view.py select source sentences ahead of bylines and use spare
  bytes for figures and qualifications. Existing seals retain the old format.
  editorial_ranking.py recognises local water supply, recalls, support and
  growth signals. Updated BRIEFING_SPEC.md and added test_phase7_facts.py.
  61 targeted tests passed. Thirteen offline projections stayed within 48,000
  bytes without losing visible IDs. Editorial judgment remains necessary.

## 2026-12-19

- Phase 6 preparation records both active policies in sealed packs. Distinguish
  memorials, court reports and animal fatalities from active casualty events.
  The private workflow example selects both policies together. Roll back future
  collection with ORACLE_EDITORIAL_MODE=legacy in the private repository.
  Existing packs retain their original policies.

- Phase 5 review closed for controlled release preparation. Public discovery ran
  432 tests with 3 skips. All reported errors and failures passed targeted reruns
  with project dependencies and restored prompt overwrite wording. Prompt parity
  and diff checks passed. No deployment.

## 2026-12-18
- Revised the opt-in editorial policies after replay. Recognize favourite clubs
  in mixed fixtures, prioritize distinct non-rumour sports lanes, distinguish
  military strikes from product launches and political metaphors, and account
  for credit, regulation and crypto price changes. Separate simulated digest
  visibility from published matches in audit_news_packs.py. Shortened the
  canonical task instructions and regenerated both prompt pairs under 5,500
  characters. Phase tests (26), efficiency tests (20), prompt parity and
  local Git publication test passed. Defaults remain legacy.

- Align final briefing selection and digest projection behind
  `ranking_policy='phase3-v1'` in `scripts/v2/context_view.py` (preserving
  exact legacy key ordering/SHA-256 on legacy packs): sort and protect
  candidates via `post_fetch_score`/`exceptional` and deterministic tie-breaks
  (protecting all exceptional World/Cyprus events, `priority_required`, top 5
  per desk, up to 3 `finance_candidate` and 1 best readable candidate per core
  favourite before optional sports), add compact `rank` hints without leaking
  `ranking_report`, compact routine tables before shrinking excerpts below
  `(540, 320)`, surface `data.ecb_announcements` once with distinct
  announcement/effective/observation dates alongside `ecb-deposit`, scale
  finance excerpts gracefully under byte pressure, flag missing favourites,
  and add Phase 4 single-review cues.
- Propagate `ranking_policy` (stripping inherited `phase3-v1` on legacy replay)
  and record digest projection metrics (including exact header-line
  `digest_ecb_announcements_present` check) in `scripts/v2/audit_news_packs.py`.
- Align `BRIEFING_SPEC.md` and `CHATGPT_TASK_INSTRUCTIONS.md` and regenerate
  `prompts/*.md` and `templates/v2/task-prompts/*.txt` via
  `scripts/v2/task_prompts.py` (preserving `prompt_version: v2.1-no-poll`, copy
  safety without `<`/`|`, and all existing budgets).
- Add synthetic Phase 4 tests in `tests/test_phase4_editorial.py` covering
  morning/evening Greek `Draft202012Validator` compile, byte pressure,
  fail-closed overflow, ECB dates, legacy key-order invariance, tie-breaking,
  spoof protection, quiet-day `@Coverage`/`@Exclude`, carries, aliases,
  missing favourites and prompt budgets.
- Add explainable pre-fetch ranking, topic/publisher diversification and
  post-fetch excerpt reassessment in `scripts/v2/editorial_ranking.py`, gated
  behind a reversible `ranking_policy` switch (`legacy` default, `phase3-v1`
  requiring `discovery_policy='phase2-v1'`) in `scripts/v2/news_digest.py`,
  `scripts/v2/prepare_run.py` and `scripts/v2/audit_news_packs.py`.
- Unify the 24-request collection budget across both `news_led` and
  non-`news_led` paths, protecting Cyprus emergencies, major global crises and
  major technology disruptions while deferring sports transfer gossip,
  checking independent `reporting_group` corroboration after wire collapse,
  and recording private `ranking_report` / enriched `discovery_inventory`
  without modifying `digest.md` or merging published `story_id` identities.
- Add synthetic Phase 3 tests in `tests/test_phase3_ranking.py` covering
  ports vs minor traffic, grid risk vs restored service, material diplomacy vs
  routine follow-up, confirmed club news vs gossip, counterexamples, ties,
  missing metadata, topic concentration, wire collapse and 24-read exhaustion.
- Separate company mentions from financial catalysts under a reversible
  `discovery_policy` switch (`legacy` default, `phase2-v1` opt-in/replay) in
  `scripts/v2/financial_insights.py`, `scripts/v2/market_briefing.py`,
  `scripts/v2/news_digest.py`, `scripts/v2/prepare_run.py` and
  `scripts/v2/audit_news_packs.py`.
- Extract official ECB policy announcements separately from current rate
  observations in `scripts/v2/prefetch.py` (keeping `announcement_date`,
  `effective_date` and `observation_date` distinct, with `lastNObservations=5`
  fallback and private-pack storage only).
- Refine Cyprus `LOCAL_TOPICS` (eliminating false positives on `τραπέζι` and
  traffic-pole accidents, adding ports/shipping/strikes), detect wire
  syndication pre- and post-fetch before confirmation independence checks,
  tighten favourite club identity matching and add feed fallbacks in
  `scripts/v2/news_digest.py`, `scripts/v2/sports_news.py` and
  `templates/v2/prefetch-feeds.json`.
- Add synthetic Phase 2 fixture and differential replay tests in
  `tests/test_phase2_discovery.py`.
- Extend `scripts/v2/audit_news_packs.py` for deterministic read-only offline
  baseline replay across pack, digest, synthesis Markdown, published edition
  and portal data, handling incomplete records without inferring missing data.
- Capture bounded private `discovery_inventory` metadata in
  `scripts/v2/news_digest.py` and `scripts/v2/prepare_run.py` for future runs
  without changing `digest.md` or live selection/publication policy.
- Add synthetic unit tests in `tests/test_baseline_replay.py` covering
  identical repeated runs, incomplete records and bounded discovery capture.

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
