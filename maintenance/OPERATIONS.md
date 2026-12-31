# Maintenance operations

Edit shared reading controls, search.js, search-worker.js, search.css, accessibility and publication clocks in
`templates/v2`. The maintained build writes their versioned assets into
the candidate alongside the HTML. Leave the served copies under
`docs/assets` for the verified publisher. This keeps the previous Pages
release usable between a maintenance merge and publication.

When correcting a published edition, retain its exact fingerprinted manifest
and original article files. The builder derives data/saved-revisions.json
from these public copies for local bookmark matching. A missing original
page or a mismatched public record stops the build. Restore the verified
public copy and keep the original URL.

For a correction, add or update the published edition ID in
`content/edition-notices.json`. Use the reviewed edition's `reporting_sha256`
from `backend.reporting_fingerprint(edition, articles)` with the articles in
manifest order. The staged edition contracts also contain this digest.
Supply a short Greek `reason` describing the change in one line of up to
160 characters. Include `corrected_at` only with evidence of the editorial
correction time, in ISO 8601 with an offset. Omit the field when unknown.
Do not use the Git, deployment or daily update time. Recheck the annotation
when reporting changes. A stale digest blocks the build.

The renderer recognizes the exact backup titles from the compiler. Keep
private failure details in the job summary. Verify the affected edition,
the dated daily page and the current snapshots when applicable. An earlier
slot's notice belongs to that slot even after a later paper joins the day.

Validation checks out the source read-only without storing credentials.
Only a main push in the source repository stages the public candidate and
grants the separate publisher contents and Pages write access. PRs and
manual checks retain the check report. Detailed logs remain in the runner
workspace. The same-run publisher retry must still match the checked
commit, receipt and current inputs.

Read only the relevant section. Active editorial rules are in [the spec](../BRIEFING_SPEC.md), execution in [the task contract](../CHATGPT_TASK_INSTRUCTIONS.md). Historical incident reports under `history/` are not current deployment assertions.

## Cloud preparation and submission

An optional private `research/reader-profile.json` enables reader priorities
and 30 days of context for ranked morning and evening facts-v1 packs. Version
1 uses `cyprus` and `sports` maps keyed by existing topic labels and lane IDs
plus `major_world` and `markets_technology` levels. Values range from 1
(selective) to 3 (highest). Missing or invalid settings leave ordinary
collection active. To roll back, remove the private profile for future runs.
Keep existing sealed packs unchanged.

The private preparation packet rebuilds history from published editions
available at the cutoff. The digest shows a bounded selection after allocating
evidence. Only exact or reviewed source links can suggest a prior story.
A related topic is a separate open question. Never assume a shared identity,
confirmed prediction, fresh source read or new check time from memory.

Profiled runs check submitted evidence from the prior 30 days and earlier
reads in the same run before clustering, assigning required reviews or
collecting photographs. The edition must occur in the eligible publication
history. Check the private draft and digest against the validated pack seal,
then use only displayed evidence aliases. This includes alternatives already
shown to the writer. Missing or inconsistent archives do not block collection.
Inspect private `metrics.repeat_filter` and per-URL rejection reasons in
`discovery_inventory`. The current digest and backup share the filtered pool.

Reject matching whole article hashes, substantial full-text reprints whose
sentences all appeared in one prior report, and seven-day matching toll
templates with the same place and otherwise unchanged full text. Preserve
uncertain rewrites for review. Article repairs use the existing shared
24-read budget including core sports lanes. After removing repeats start
with at most the 660/440 character excerpt tier, preserving finance rules
and targeted expansions. No extra collection pass or model call.

In the existing private editorial checkpoint a dated `watch_review` may
record a `prediction` edition ID, a later `report` edition ID, a directly
read `source` URL and an `outcome` of `confirmed` or `contradicted`. Both
reports must belong to the same story within the window. Without an explicit
supported review, the outcome remains unknown. Review dates are reminders
for editorial consideration only. No new scheduler or automatic follow-up.

For new morning and evening facts-v1 packs, Python chooses the passages once
using the full view's byte budget. It then removes duplicated inventory and
ranking details and supplies only the applicable editorial instructions.
The sealed `visible_candidate_ids` list drives the shortfall check for
`compact-v1`. It records candidate visibility only. Source eligibility,
timestamps, identity and priority review still come from the original evidence.

To check a change, compare the ordered evidence rows and additional publishers
against the full view on the same input. Run `test_compact_digest` along with
the synthesis and submission regressions. For a rollback of future preparation,
restore the original seal and synthesis calls in `prepare_digest`. Keep the
reader for already sealed compact packs. Never change a submitted pack.

Private preparation uses the maintained public main branch. Schedule publication at 07:30 and 19:30 Europe/Athens. Keep the 13:30 task paused. Its pre-run collects a sealed research pack for evening discovery. The private selector excludes midday from late retries and backup generation. Existing GitHub preparation ticks run 70 to more than 10 minutes before each slot. Retain the Cloudflare watchdog and two-hour late recovery window for active publications. Submitted packs remain immutable. A scheduled tick may arrive late or be missed.

`PUBLIC_BRIEFING_TOKEN` in the private repository needs Contents read/write for Claude-Briefing to submit source candidates; the private GITHUB_TOKEN only saves private packs. The existing watchdog uses its restricted private Actions-write/Contents-read credential. Never log secrets or export private caches as public artifacts. Check actual workflow/credential state separately from reference files.

```sh
python scripts/v2/pre_run.py --root <public> --private-root <private> --wire-root <portal> --slot morning
python scripts/v2/compose.py --input <private>/sources/synthesis/<edition>.md --research-pack <private>/research/runs/<edition>/research_pack.json
```

Compilation is offline and does not publish. `auto` is compiler acceptance after author review, never a synthetic source/quote/check time. Do not replace a pack during synthesis. New grammar is delivered by the Python digest; generated prompt files still need separate installation if saved task text is changed.

New sealed `oracle-v3` packs pair the updated digest with the compiler and reader profile. Install the two active generated prompts separately. Pre-deployment packs and existing releases retain their declared policies. Inspect `metrics.opportunity_checks` privately for the morning official-page status and text hash. These checks flag material for review. Only an actual review of primary evidence can renew verification. Do not copy private packs, URLs from diagnostics or caches into public code or reports.

For the first seven days, review the normal editions for summary usefulness, significant missed events, financial article accessibility, priority omissions, article-backed reported causes, useful implications, quote/session accuracy and matching completed-session comparisons. Check quiet-market developments as well as large price moves. Same-day unchanged insights should retain original times. Use the existing private `usage.py` ledger for comparable account-window observations; record other activity and rolling resets. Digest bytes, reference tokens and call counts are work measures, not account quota. Keep the existing caps initially; investigate sustained attributable usage above the proposed 5% tolerance before considering any increase.

Source photos: install the private workflow updates from `deployment/private-prepare-synthesis.yml.example` (Pillow) and `deployment/private-submit-synthesis.yml.example` (stage `docs/assets/editorial/source/`) before deploying the public collector. Existing schedules/settings stay unchanged. Python extracts image candidates from already-read article HTML; `templates/v2/source-photo-policy.json` separates allowed image hosts from exact reviewed image rights. The private sealed pack holds optimized assets and coverage metrics outside the model digest. Only selected, validated images and public credit metadata cross into the public candidate. Unknown rights, failed downloads and duplicate candidates use the existing licensed fallback; the compiler and public CI never fetch publisher images. Do not add blanket publisher licences or promote automated source photos into the visually reviewed archive library.

### Confirming delivery of a slot

When a scheduled backup has nothing to compile, the private job checks that
slot without generating or submitting another edition. Read the job summary
for Markdown presence, composition, coverage by the published release and
live source and portal results. A fallback can have no Markdown. A pending
candidate can include a separate CI result for the exact main push.
Unavailable CI metadata leaves that diagnostic unknown.

The check binds the edition and article bytes to the source receipt. It
reads the dated reader, daily model, registries, descriptors and current
snapshots from Pages and compares the portal copies to the same source
files. The two sites have independent release IDs. A same-day morning
paper can be part of the current evening edition. An older archive entry
cannot establish that it was delivered on time. This is a focused check.
The publisher and the full archive verification still own release approval.

If delivery is unconfirmed the skipped backup fails with no candidate output.
Only transient reads get a bounded second attempt. Inspect the failed gate.
Leave content failures blocked. For a transfer failure, use the existing
same-run publisher procedure below after confirming the candidate remains
current. The monitor has no write or rerun operation. The next scheduled
morning or evening preparation checks the preceding active slot as a warning
only, with a 15-second limit. A missed tick can delay observation. Midday,
manual dry runs, checks, generation and publication schedules are unchanged.

## Checks and publication

`python scripts/v2/backend.py` derives fresh capabilities from code/schema. `checks.py --base <sha>` chooses content or maintenance; `--profile full` explicitly includes historical browser audits. Daily publication has content, preview and integrity only; maintenance adds unit regressions. `quick_validate.py` is not a release gate replacement.

For local development use Python 3.12 from the repository root. Start with
the failing test name or a distinctive substring. Drop `-k` for the whole
module, then run discovery for maintenance. Check the reported test count
because a misspelled filter can select zero tests.

```sh
python -X utf8 -m unittest discover -s tests -p test_backend.py -k test_build_stages_outside_synced_checkout --durations 5
python -X utf8 -m unittest discover -s tests -q --durations 10
```

The focused command is for iteration only. Keep the normal candidate checks
before publication. The gate runner reports elapsed time per step on stderr
and saves the slowest tests in `.work/check-logs/unit.log`. Maintenance
compares incremental and clean renders on three fixed days. The full audit
also exercises that comparison against the complete archive in place of
the fixed days. To run just the archive comparison, set
`ORACLE_TEST_FULL_ARCHIVE=1` for the unittest process and use
`-k test_incremental_matches_full_build` in the focused command. Full audits
are intentionally slower. All profiles still validate the actual candidate.

The check report records the build mode, reason and affected edition count.
New content-addressed source photographs must match their bytes and be
referenced by articles. Existing output changes, unrecognized assets,
shared inputs or a missing cache require a full render. The image review,
reuse, rights and source checks run across all editions on both paths.

Only the publisher reads Actions artifacts from a previous run. It accepts a
successful full Pages audit for the immediately preceding main commit, tied
to the tracked release ID, origin, file count and complete hash map. This
receipt can only reduce repeated archive downloads. The checked candidate
still comes from the same run. Missing or inconsistent proof requires a
full live check. The independent deployment audit always verifies the entire
archive, and portal publication retains its separate verification.

CI stores the exact `docs/` artifact and its check receipt. The separate **Publish and verify checked release** job restores that exact artifact from the same run and rejects a changed commit or superseded content. If deployment or live verification fails, rerun only that job, while the artifact is retained. Do not rerun the generated Pages build job: GitHub can retain duplicate Pages artifacts within that run. The publisher checks whether the exact release is already served before requesting a Pages build, avoids a duplicate request for the same active commit when build status is available, and retries a live mismatch once. Each Pages deployment still has GitHub’s own time limit. `PORTAL_DEPLOY_TOKEN` in Claude-Briefing needs Contents read/write for oracle-briefing; the source workflow GITHUB_TOKEN cannot grant cross-repository access. Local role-specific `ORACLE_PUBLIC_PUSH_TOKEN` and `ORACLE_PORTAL_PUSH_TOKEN` are preflighted separately. Existing source Pages build requests use pages:write.

```sh
python scripts/v2/publish.py --portal-root <portal>
python scripts/v2/publish.py --status --date YYYY-MM-DD
# Only for an already authorized publication:
python scripts/v2/publish.py --portal-root <portal> --checks-receipt .work/check-report.json --publish
```

The journal `.work/publication-state.json` tracks generation, validation, build, checks, source push/verification, portal sync/push/verification. Resume the same inputs after resolving the recorded failure; don't delete the journal to hide it. Changed inputs invalidate relevant receipts. A new checked release supersedes a failed older candidate; do not replay an old publish job over newer editorial content. Fresh-main worktrees, allowlists and concurrency checks preserve independent Wire commits; no force push or automatic PR merge. Verify exact source Pages before portal sync, then exact portal bytes with bounded CDN retry. Source success with portal failure is reported as partial publication, never a distributed transaction or complete success.

## Targeted diagnostics

`backend.py --audit-identities` shows exact duplicate-ID/URL/headline review candidates. Resolve explicitly in `content/story-identity-reviews.json` or reviewed flat aliases, never fuzzy automatic merging. `backend.py --audit-freshness --at <ISO>` is read-only and cannot rewrite history or infer outcomes. `photo_library.py` and `prepare_images.py` verify exact licensed bytes; legacy aliases remain valid. Shared photo reuse adds no new duplicate binaries.

For a sparse edition inspect the digest's candidate inventory, visible per-desk evidence counts, omissions, actual source accessibility and selection reasons. Do not raise AI budgets or require invented shortage sources. For stale copy inspect baseline provenance and material deltas; explicitly retire irrelevant baseline stories. Full reporting and original times stay in the archive.

To change policy, update the owning canonical file, regenerate prompts if needed, update the digest/compiler/schema together, and add behavioral regressions. Run `checks.py` on the maintenance branch. Record actual checks and separate PR/main/Pages/task state in the PR; do not create another daily instruction override log.
