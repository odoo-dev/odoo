---
name: odoo-test-refactor
description: >-
  User's process and conventions for refactoring an Odoo module's test suite: how to
  audit it, decide what's really duplicated vs. just similarly named, archive old
  tests instead of deleting them, and grow a shared common.py demand-driven. Living
  document, module- and checkout-agnostic: the method lives here, the state of a
  given refactor next to this skill in `<module>_tests_refactor_reports/` (STATE.md,
  a tasks/ board several people claim work from in parallel, decisions/, history/).
  First used for `addons/stock/tests`. Use when resuming such a refactor, picking or
  claiming a task in it, recalling why something was decided, or when starting one
  on another Odoo module (`/odoo-test-refactor <module>`).
---

# Test suite refactor — working conventions

This skill is **living documentation**, and the refactor is **shared**: several people
work on it in parallel, each on their own task, on the same branch. Everything a
session writes is therefore split so that two people never edit the same file:

- **`SKILL.md` (this file) — the method.** How to resolve the context (Step 0), how
  to work in parallel, how to recall, the plan, the process rules. Valid for any
  module; the `stock` examples inside the rules illustrate them, they don't restrict
  them. Changes only when a rule is added or corrected.
- **`<REPORTS>/STATE.md` — global, slow-moving facts** about one refactor: snapshot,
  file layout, bucket → task map, what `common.py` deliberately lacks, verified
  gotchas. Short (≤ ~150 lines), read whole every session, rewritten (not appended)
  when it changes.
- **`<REPORTS>/tasks/<id>.md` — one file per piece of work**: the to-do list, who
  holds it (`owner`, `status`), what it will touch, and its handoff notes ("Where I
  stopped"). `odoo-test-refactor/board.sh` prints them as a board.
- **`<REPORTS>/decisions/<date>_<who>_<slug>.md` — one file per decision** specific
  to this module: what, why, how to apply, status (active/superseded).
- **`<REPORTS>/history/<date>_<who>_<slug>.md` — one file per session or cluster**:
  the narrative log. Never read whole; searched (see "Recall").

"User" in this skill means whoever is driving the current session. Records name
people by their git handle (`owner: arm`, `by: arm`), never "User".

Starting a new module: create `<REPORTS>/` with `STATE.md` (same sections as an
existing one, mostly empty), `tasks/` (copy `_template.md` from an existing
refactor and write one task per archived file or group), `decisions/` and
`history/`, and fill them as the work goes.

## Step 0 — resolve the context

Nothing in this skill hardcodes a checkout, a branch or a module: derive them once
per session. The skill normally lives in `<REPO>/<module>_tests_refactor_reports/odoo-test-refactor/`
(symlinked into the skills folder for discovery), so its own real location gives
everything. Run, with `<base directory>` = the base directory Claude Code printed
when it loaded this skill, and `MODULE` set first if the skill got an argument:

```bash
MODULE=<argument, or leave empty>
SKILL_DIR=$(readlink -f "<base directory>")
REPORTS=$(dirname "$SKILL_DIR")
case "$(basename "$REPORTS")" in
  *_tests_refactor_reports)
    REPO=$(git -C "$REPORTS" rev-parse --show-toplevel)
    MODULE=${MODULE:-$(basename "$REPORTS" _tests_refactor_reports)} ;;
  *)  # skill copied out of a repo: use the current checkout + the argument
    REPO=$(git rev-parse --show-toplevel)
    REPORTS=$REPO/${MODULE}_tests_refactor_reports ;;
esac
BRANCH=$(git -C "$REPO" branch --show-current)
TESTS=$(ls -d "$REPO/addons/$MODULE/tests" "$REPO/$MODULE/tests" 2>/dev/null | head -1)
GUIDE=$TESTS/${MODULE}_tests.md
ME=$(git -C "$REPO" config user.email | cut -d@ -f1)
printf '%s\n' "REPO=$REPO" "BRANCH=$BRANCH" "MODULE=$MODULE" "TESTS=$TESTS" "GUIDE=$GUIDE" "REPORTS=$REPORTS" "ME=$ME"
git -C "$REPO" status --short --branch | head -5
ME=$ME "$SKILL_DIR/board.sh" "$REPORTS"
```

Then read `<REPORTS>/STATE.md` whole. Read **only your own** task files (the board's
MINE section), never every task, every decision or the history.

- Shell variables don't survive between tool calls: from here on, use the printed
  absolute paths in commands. In this file, `<REPO>`, `<BRANCH>`, `<MODULE>`,
  `<TESTS>`, `<GUIDE>` and `<REPORTS>` stand for them.
- Stop and ask if `MODULE` is empty, `TESTS` is empty, or `<TESTS>/common.py`
  doesn't exist — don't guess a module.
- `TESTS` tries community (`addons/<module>/tests`) then enterprise
  (`<module>/tests`) layouts.
- `ME` is the git handle used as `owner`/`by`/`who` in every record. If it comes out
  empty or looks wrong, ask.
- If `git status` shows the branch behind its remote, say so before claiming
  anything: someone may have claimed or finished work since.

## Working in parallel — tasks, claims, handoff

Several people work on the same branch at once, each on their own task. Git is the
only coordination channel, so a claim exists only once it is pushed.

**Starting a session.** From the board (Step 0):
- a task in MINE that is `in-progress` → read that task file, resume from its "Where I
  stopped"; tell User what it says before doing anything else;
- nothing in MINE → show User the FREE section and let them pick; never pick for them;
- User asks for something that matches no task → create a task for it first (below),
  unless it fits in the current turn.

**Claiming** (before touching any code for the task):
1. `git pull --rebase` (or ask User to, if this sandbox cannot reach the remote).
2. Check the task is still `open` with no `owner`, and nothing in its `blocked-by`.
3. Edit only its front matter: `owner: <ME>`, `status: in-progress`, `since:` and
   `updated:` = today.
4. Commit that file alone: `git commit -m "[CLAIM] <task id>" -- <REPORTS>/tasks/<id>.md`,
   and push at once (or ask User to: `! git -C <REPO> push dev HEAD`). If the push is
   rejected, pull: if someone else claimed it meanwhile, drop your commit and pick another.

**While working:**
- Edit only your own task files. Never change another person's task, not even to fix a
  typo: tell User what you noticed and let them tell the owner.
- Put every file you will modify in your task's `touches:`. The board warns when two
  active tasks touch the same file — typically `<TESTS>/common.py`. A `common.py`
  change goes in its own small commit, pushed before the tests that use it, so the
  other person can rebase onto it.
- New work found along the way → a new task file (`tasks/_template.md`), `status: open`,
  no owner, unless User takes it. Ids are slugs (`triage-packing`), never numbers, so
  two people can't create the same id.
- Commits: small and on top of the branch, `git pull --rebase` before every push.
  **Never amend, squash or force-push a commit that is already pushed**: someone else
  may have built on it. Squashing happens once, before the PR (task `pre-pr-cleanup`).

**Ending a session** (or when User stops working on the task):
1. Rewrite the task's "Where I stopped": what is done, what is next, anything
   uncommitted or unverified. Someone else must be able to continue from it alone.
2. Bump `updated:`; set `status:` (`in-progress`, `review` = waiting for someone's
   look, `blocked` + `blocked-by:`, `done`, `dropped` + one line why). On `done`, keep
   the owner.
3. Write the history entry and any decision (point 9).
4. Commit, pull --rebase, push.

**Stale claims.** `board.sh` flags an `in-progress` task whose `updated` is older than
7 days. Never take it over on your own: tell User, who asks the owner. Only the owner
(or User, explicitly, after asking) clears `owner`.

## Recall — "did we already…", "why did we…", "what happened to `test_x`?"

Search, don't read. In this order, stop as soon as it answers:

1. `grep -ril '<terms>' <REPORTS>/decisions/` — then read the matching decisions (short).
2. `grep -il '<terms>' <REPORTS>/history/*.md` and `head -7` of the hits — each history
   file starts with `scope:` and `tags:`. Open at most two.
3. For one archived test: `grep -n '<test name>' <REPORTS>/test_*.md` — the triage logs
   give the decision and the new name.
4. In the code: `git -C <REPO> log --oneline -S '<name>' -- <TESTS>`.
5. `grep -l '<terms>' <REPORTS>/tasks/*.md` for open or finished work on it.

Quote what you found with its file path. If nothing matches, say so — don't
reconstruct a decision from memory.

## Task context

Refactoring `<TESTS>` on `<BRANCH>`. Goal: reduce duplication, make tests easy to
read, split by clear feature area instead of 3,000–7,000-line monolithic files.
Everything specific to the module being refactored is in `<REPORTS>/`: where things
stand in `STATE.md` and on the task board, what was decided and why in `decisions/`,
what happened in `history/`.

## The plan (User's own words, 2026-11-03)

1. Check the archived tests and create a minimal `common.py`. (See `STATE.md` for
   where this stands; "minimal" also means: don't over-build it, see point 5.)
2. Go through the old tests one by one (or in small related groups) and, for each
   one, decide: **drop it** (redundant, tests dead/legacy behavior, or low value),
   **adapt it into an existing new test** (fold its scenario into a test that already
   covers the same ground), or **keep it** (port it, cleanly rewritten, into the new
   structure). This is the bulk of the work.
3. Keep a clear structure and reference docs throughout, so a future developer adding
   a new test knows exactly where it belongs.

Archived tests are reference-only for step 2 — read them, never run them (see point 3
below).

## Process User expects

1. **Research before touching code.** Coverage pass first (what's duplicated per
   file, what helpers already exist and go unused, feature buckets) — then a diff
   pass (read full method bodies of "numbered variant" clusters like `test_foo_1`,
   `test_foo_2`, ... to find out whether they're really duplicates) — only then write
   refactor code. For a suite this size, do each pass with parallel forks split by
   file group, not serially in the main thread.
2. **Reports go in a dedicated folder, `<REPORTS>`.** One master summary file
   (`00_MASTER_SUMMARY.md`, `01_DIFF_SUMMARY.md`, ...) plus per-batch detail files
   the summary links to. Keep the summary self-contained enough that User (or a future
   session) can act on it without re-reading every detail file.
3. **Archive, don't delete — and never run the archived tests.** Move old test files
   to a `tests/archive/` subfolder via `git mv` (preserves history), stop importing
   them from `tests/__init__.py` (so they don't run). They are reference material for
   plan step 2 (read the old test, decide drop/adapt/keep) — not something to execute.
   Each archived file gets deleted once its tests have been triaged (dropped, folded
   into an existing new test, or ported). Add a short comment in both `__init__.py`
   files explaining the state and pointing at the reports folder.
   - (Background, not something to act on: Odoo's test discovery
     (`odoo/tests/loader.py::_get_tests_modules`) only finds submodules that are
     direct attributes of `tests/__init__.py` whose name starts with `test_` — so
     `from . import archive` alone would never have made the archived tests runnable
     even if we wanted that. Good, since we don't.)
4. **Don't fix other modules' broken imports during the refactor — only the module
   being refactored.** Shared test-base classes (`TestPackingCommon`,
   `TestReportsCommon`, `StockGenerateCommon`, ...) are routinely imported by *other*
   addons' test files (`stock_delivery`, `mrp`, `product_expiry`, `sale_stock`,
   `sale_mrp`, `purchase_stock` all did, for stock) — archiving/moving a file breaks
   those cross-addon imports. User's call: don't chase and repoint them as part of this
   work. We only run `--test-tags /<module being refactored>` during the refactor, so
   those other modules' broken imports don't block anything here; fix all of them in
   one pass at the end, once the new structure is final (an import path repointed
   mid-refactor would just need repointing again anyway if the final layout moves
   these base classes elsewhere). It's fine to note which files would need fixing
   (e.g. by grepping once) without actually touching them yet.
5. **Grow `common.py` demand-driven, not speculatively — but don't be shy about
   it once several callers want the same shape.** Only add a helper once something
   will actually call it. Don't add a helper just because an archived file
   used to have an equivalent — wait until a ported/new test needs it. (`gather_relevant`
   was added during the common.py build-out, then explicitly removed again on User's
   instruction because nothing used it yet — re-add it once a real caller exists.)
   This is about not adding *unused* speculative helpers, not about being
   reluctant to extend an existing one. User: "In general don't be afraid to
   update the common if it would be generic and has a lot of impact." Example:
   `_receipt`/`_deliver` got a `validate=True` flag (mirroring `_in_move`/
   `_out_move`'s existing one) once the immediate-validate cluster needed
   receipt/delivery pickings "massively" with manual control before
   validating - every remaining direct `_create_picking(self.picking_type_in/out,
   ...)` call in that file was then switched over to the extended helper in
   the same pass, not left as a mix of both styles.
6. **Do NOT carry over the archived code's conventions — start from a clean base.**
   The pre-refactor test files are full of technical debt and overengineering (170-test
   god classes, inconsistent Form-vs-raw-create usage, numbered non-descriptive test
   names, ad hoc per-file fixture rebuilding). When writing a new split test file,
   treat it as a clean rewrite of the *scenario being covered*, not a line-by-line port
   of the old test body — ignore how the archived version did it. For what idiomatic,
   well-written Odoo test code looks like, check `addons/base/tests/` (good practice
   and tooling) rather than the archived stock tests.
7. **Prefer existing test-only fixture data over creating fresh records in
   `common.py`, when Odoo already ships it for this purpose.** Example: `stock`
   ships `tests/data/stock_warehouse.xml` (loaded only for tests, via the
   manifest's `test_data` key) with a `stock.test_warehouse` record pre-wired to
   `base.test_company`. `common.py`'s `cls.warehouse` now does
   `cls.env.ref('stock.test_warehouse')` (with `_test_independent_company_xmlid =
   'base.test_company'` set on the class) instead of
   `cls.env['stock.warehouse'].sudo().create(...)` — User's correction, same
   spirit as reusing `base.test_company` itself rather than creating a company.
   Check for an analogous `tests/data/` fixture before adding a `setUpClass`
   `.create()` call for something that's really just "a standard X to test
   against", not something the test actually wants to control the shape of.
8. **Verify against a real Postgres DB, not just syntax/ruff.** Write a throwaway
   smoke-test file exercising every new helper, add it to `tests/__init__.py`
   temporarily, run it with
   `odoo-bin -d <scratch_db> --addons-path=... -i stock --test-tags /stock:<Class> --stop-after-init --log-level=test`
   against a real local Postgres instance, fix whatever breaks, then delete the
   smoke test and drop the scratch DB. A clean `ast.parse`/ruff pass is not sufficient
   evidence the helper works — e.g. DB verification is what caught that stock test
   factories need `with_user(self.user_stock_manager)` (the restricted default test
   user has no stock access) and that `stock.warehouse` creation specifically needs
   `sudo()` instead (it writes to `res.groups`, which even a stock manager can't do).
   If the workspace ships its own test-runner skill (e.g. `/run-odoo-tests`), build
   the command through it rather than from the template above - it knows the local
   Python env, addons path and database naming.
9. **Record as you go, each kind of content in its own place.** When User gives a
   new instruction mid-task (rename a helper, drop a half-built addition, pick a
   different target layout), record it in the same turn, don't just apply the change
   silently:
   - a **rule** — how to work, valid for any module — goes here, as a new or amended
     numbered point;
   - a **decision** — a correction or choice specific to this module ("owner, not
     partner", "this class keeps both multi-step settings") — gets its own
     `<REPORTS>/decisions/<YYYY-MM-DD>_<ME>_<slug>.md` (front matter `id`, `date`,
     `by`, `status: active`, `superseded-by`, `source`; body **Decision / Why / How to
     apply**, quoting User's words). A decision that replaces an older one sets the old
     one's `status: superseded` + `superseded-by:`, it does not delete it;
   - **progress** — what you are doing, what is next — goes in your own task file
     ("Where I stopped", `status`, `touches`); new work found goes in a new task file;
   - **what happened** — at the end of each cluster or session, one new
     `<REPORTS>/history/<YYYY-MM-DD>_<ME>_<slug>.md` with front matter `who`, `when`,
     `scope` (one line: task id, archived file, cluster), `tags` (test names, fields,
     helpers someone would grep for), then the narrative: what was decided per test,
     what broke on the real DB and why, final test counts. Never append to an existing
     history file written by someone else;
   - a **fact** that will bite other tasks too (a gotcha verified on a real DB) — one
     line in `STATE.md` "Gotchas", pointing at the history entry.
   When unsure between rule and decision, it's a decision; promote it to a rule here
   once it's confirmed to hold beyond this module.
10. **Write simple, spelled-out code over compact/clever code**, even if it takes a
   few more lines. Prefer explicit `if`/`else` over ternaries buried in an
   expression, named intermediate variables over chained unpacking (`*rest`), and
   separate statements over dense dict-merges — readability for a human comes first.
   Applies to `common.py` helpers and to the new split test files alike.
11. **When adding new tests to a file, placement within the file is fine to
   choose by logical/thematic order (not forced to the end) - but always say
   in the same turn where each one was placed and why**, don't place silently
   and let User discover it by reading the diff. History: first attempt placed
   `test_reduce_demand_on_partial_reservation`/`test_overpicking_unreserves_other_move`/
   `test_reservation_skips_negative_lot` in a "logical" spot among the
   availability tests without saying so - User's first correction was "always
   add after existing" (append-only); on reflection User relaxed that back to
   "keep your logical order, just tell me where" - the real requirement was
   visibility into the placement decision, not a ban on non-append placement.
12. **"Reservation" in a test name means a move that isn't `done` yet**
   (`draft`/`confirmed`/`assigned`/`partially_available`) - the mechanism of
   earmarking quants for a move before it validates. Once a move is `done`,
   editing it is a different concept (correcting a completed transfer, not
   reserving stock for one) - name it accordingly, e.g. "edit quantity after
   validation", not "reservation". Matters for the upcoming "edit a done move
   line" cluster (`test_edit_done_move_line_1..14`). Also added to
   `stock_tests.md` §"Before writing a new test" point 4, since it's a naming
   rule relevant to anyone adding a stock test, not just this refactor.
13. **Never hand-wire `move_orig_ids`/`move_dest_ids` to simulate chained
   moves — route through a real picking/warehouse configuration instead.**
   First attempt at the `link_assign` cluster built standalone moves with
   `_create_move()` and linked them manually via `Command.link()` on
   `move_orig_ids`/`move_dest_ids`, mirroring the archived tests' own
   technique. 4 of 6 new tests failed/errored against a real DB (two
   assertion mismatches, two `MissingError`s - the latter suspected to be
   `_action_confirm(merge=True)` silently merging distinct-but-similar
   hand-built moves sharing the same product/locations/picking_type, never
   fully root-caused since the approach was abandoned). User's correction:
   "create a new class for multi step test. In the setup class change the
   configuration of warehouse to use pick and ship. Then only create the
   pick and during action_done it should create the ship (as the real
   flow)." Rebuilt from scratch: `cls.warehouse.write({'delivery_steps':
   'pick_ship'})` in `setUpClass`, create only the pick picking, validate
   it, and assert on the ship picking the push rule generates automatically
   (`pick.move_ids.move_dest_ids.picking_id`) - no manual chaining anywhere.
   Consequence worth remembering: real push routing only produces 1:1
   pick→ship chains, so a fan-out scenario (1 source → 2 destinations) has
   no natural real-flow equivalent and was dropped rather than forced; a
   fan-in/backorder scenario (2 sources → 1 destination) does NOT merge
   into one ship picking the way the archived manual-merge version assumed
   - confirmed empirically (an exploratory test with `print()`s, not
   assumed) that a backorder pick pushes its *own separate* ship picking,
   so the re-derived test asserts that instead of forcing the archived
   narrative. **When a scenario doesn't map cleanly onto real routing,
   confirm the actual mechanics empirically before writing assertions, and
   flag/ask rather than contriving a setup that doesn't reflect how Odoo
   actually behaves.**
14. **Sublocation naming: `shelf_1`/`shelf_2`/... only when a test genuinely
   builds two or more candidate sublocations to distinguish between (e.g.
   precedence, "picks the right one out of several"); a test with exactly
   one sublocation names it `child_loc`.** User: "avoid changing object
   naming randomly and try to use the same convention. E.g. using shelf1 and
   shelf2 is super when we have 2 sub locations but if we have only one,
   keep the simple child location." Caught and fixed retroactively across
   8 single-sublocation tests in the putaway cluster (`test_warehouse_routing.py`)
   that had been named `shelf_1` out of habit from the multi-shelf tests
   written earlier in the same cluster.
15. **Mark each cluster's tests with a one-line `# ---- Cluster Name ----`
   comment** right before its first test method (and class-level for a
   class that's internally one cluster), so the file stays navigable as it
   grows. User: "create sections with comment in order to find everything
   easily." Added retroactively across both `test_move_reservation.py`
   (`TestMoveReservation`: 8 sections, matching the cluster names in
   `test_move.md` - note "availability / reservation" is genuinely split
   into two non-contiguous comment blocks because "use reserved/unreserved
   move line" tests are interleaved in the middle of it, reflecting the
   file's actual (not idealized) order; `TestMoveReservationMultiStep`: 3
   sub-sections within its one cluster) and `test_warehouse_routing.py`
   (`TestPutaway`: 3 sections). Keep this up to date whenever a new
   cluster's tests are appended - add the next section header with the
   first test of that cluster, same turn.
16. **Form vs. a direct `onchange()` call: Form for exercising a flow,
   direct `onchange()` for asserting a warning's actual content.** User:
   "it's great to do it on each flow to ensure it works with onchange and
   everything but to catch a warning, it seems cleaner with a direct
   onchange call (except if there is something specific for it in the Form
   test class)." Checked `odoo/tests/form.py` first, since the instruction
   explicitly left room for a Form-specific warning API to exist - it
   doesn't: `Form._perform_onchange()` only logs a warning dict
   (`_logger.getChild('onchange').warning(...)`), never stores or returns
   it, so asserting the message text through Form means `assertLogs(...)` +
   string-matching a log line - indirect, and more code than the thing
   being tested deserves. A bare `record.onchange(values, field_names,
   fields_spec)` call hands the warning dict straight back. Applied to
   `test_scrap_serial_number_warns_if_unavailable_at_source` (see 11th
   cluster below) - tried converting it to Form first (simulating the real
   `stock.view_scrap_move_form` view, including discovering the acting user
   needed `stock.group_stock_multi_locations` just to see `location_id` on
   that view), then reverted to the original direct `onchange()` call once
   the `assertLogs` indirection became clear. Keep using Form for what it's
   genuinely good at - exercising a real view's full onchange chain,
   defaults, and field visibility - just not as the vehicle for a
   warning-content assertion specifically.
17. **Run the real-DB verification (process point 8) in the background,
   and delegate the tracking-doc updates (the three scratch reports +
   dashboard.html, not this skill file or `STATE.md`) to a background fork, instead of
   doing either inline.** User: "Can you run the tests and the upgrade of
   md files and html in a background task since I don't need to check
   them and it slow the process." Reason given: User doesn't need to
   watch either happen, and waiting on them serially slows down the
   actual back-and-forth on test content/placement decisions, which is
   the part User is actually present for. Going forward: kick off the
   `dropdb`/`createdb`/`odoo-bin --test-tags` verification command with
   `run_in_background: true` rather than waiting on it in the foreground;
   once a cluster's tests are confirmed (via the background run's
   notification), hand the doc-sync work (00_MASTER_SUMMARY.md, the current
   `<archived_file>.md` triage log, dashboard.html, and the cluster's
   `history/` entry) to a `fork` agent rather than writing those edits
   inline - this skill file, `STATE.md`, your task file and any decision
   stay inline (they're the working memory for the *next* turn and for the
   next person, not a report User reads). The aggregate reports
   (00_MASTER_SUMMARY.md, dashboard.html, test_comparison_review.html) are
   shared by every task: on a merge conflict, regenerate them, never
   hand-merge.
18. **Before reaching for `with_user(self.user_stock_manager)` (or any
   elevated test user), check the model's actual `ir.access.csv` rights
   for the plain class-level user first.** It's common for a model to
   already grant the base group (e.g. `stock.group_stock_user`) full
   CRUD, in which case the elevation is unnecessary ceremony, not a
   requirement — every test class already has that base group via
   `_test_user_groups`. Reserve the elevated user for things genuinely
   gated to it (creating a `stock.warehouse`, a `product.packaging.type`,
   editing a product's allowed UoMs, ...). Don't assume caution means
   "always elevate" — verify, don't default.
19. **`odoo-bin` also takes `--test-file=path/to/test_file.py`**, which
   runs every test in that one file without needing to type its class
   name(s) — a shorthand for `--test-tags`, not a separate discovery
   mechanism: it just appends the file's absolute path as one more
   `--test-tags` spec, so the file must already be importable via its
   module's own `tests/__init__.py` for anything to be found at all
   (pointing it at an unregistered file gives "0 tests", not an error).
   Handy for running every class of an already-registered multi-class
   file at once; not a way to skip registering a throwaway probe file.
20. **When told to move a test into another class, check whether that
   class has its own established real-mechanism setup to rewrite the
   test onto, not just relocate it keeping its old approach.** Same
   spirit as point 13 ("don't hand-wire, use the real chain") — a class
   built around a real flow (e.g. a multi-step pull chain) exists so
   that a test moved into it should be rebuilt on that flow's own
   idiomatic setup, not dragged in with whatever ad hoc wiring it used
   where it lived before.
21. **A test dropped during triage as "doesn't assert anything
   interesting" doesn't mean the *scenario* it covers has no real lesson
   in it.** If a dropped archived test resurfaces later (User asks for
   "a test that does X", and X turns out to match something already
   triaged away), re-examine the original scenario on its own merits —
   check what the code actually does for that case — rather than
   assuming "dropped" settled the question for good; the original test
   may simply have failed to assert the interesting part.
22. **Don't consolidate several simple archived tests into one bigger
   test just because they share the same underlying formula/mechanism,
   when each one covers a basic, essential case on its own.** User: "keep
   test_get_available_quantity_* separate since they are simple but test
   basic and essential feature." First draft folded 6 small
   `test_get_available_quantity_*` tests (no quants, one quant, several
   quants, reservation subtracted, clamped-negative, allow_negative) into
   one incremental test walking through all of them - User's correction
   split them back into 6 separate, clearly-named tests. The
   consolidation instinct (point 1's research pass, point 6's clean-base
   rewrite) is for genuinely duplicate/near-duplicate archived tests, not
   for a family of small, distinct, foundational scenarios that each
   deserve to fail independently and be found by name.
23. **A model-level bucket assignment can be more specific than the
   module-level placement rule it looks like it falls under.** First
   placed `stock.quant`'s own `_get_available_quantity`/
   `_update_available_quantity` mechanics in the move bucket, reasoning
   that moves are quant mechanics' biggest consumer - User corrected it:
   "put the quant mechanics in test_inventory. stock.quant in general
   make reference to the inventory now" - i.e. the model itself (not
   which feature happens to exercise it most) decides the bucket. Also:
   "it would be great to have simple unit tests that check the base at
   the beginning of file" - foundational, low-level unit tests for a
   model's own core API belong as the *first* section of whichever file
   now owns that model, not wherever placement happens to feel most
   natural by usage.
24. **After changing a quant's `lot_id`/`package_id`/`owner_id`, re-gather
   it with `strict=True` by passing that same field again - not just
   product+location.** `_get_gather_domain()`'s strict branch matches all
   four fields exactly; omitting one that the quant actually carries
   silently narrows the domain to "that field = False", returning empty
   or the wrong quant - not an error, just a wrong-looking assertion
   failure that reads like a product bug. This single mistake (forgetting
   `lot_id=`/`package_id=` on a post-change `_gather(..., strict=True)`
   call) caused the large majority of first-pass failures in the
   `triage-quant` bulk solo pass (history 39) - 8+ separate tests, several
   different root-cause-looking symptoms (`False != 'expected'`,
   `0 != 1`, `stock.lot(46,) != stock.lot()`, `stock.package() !=
   stock.package(6,)`) that were all, in the end, this exact same bug.
   Before writing a `_gather(..., strict=True)` call to check a quant
   after any operation that could have changed its lot/package/owner,
   check this first (STATE.md gotchas already flagged the `lot_id` half
   of this since history 13 - it clearly wasn't internalized strongly
   enough to prevent recurring, hence spelling it out as its own rule
   here too).
25. **Before closing out an archived file as fully triaged, diff every
   `def test_` name in it against every archived test name mentioned
   anywhere in its triage log - don't just trust that a cluster-by-cluster
   (or solo-pass) read-through was exhaustive.** A solo pass over
   `archive/test_quant.py` (history 39) missed one test entirely
   (`test_change_tracking_1`) - not dropped, not merged, just absent from
   every cluster list, found only by this exact name-for-name audit right
   before deleting the file. Cheap insurance, worth doing on every file
   before marking its triage task `done`.

## Where things live

| Path | What | Ships? |
|---|---|---|
| `<TESTS>/common.py` | Shared base class + helpers, grown demand-driven (point 5). | yes |
| `<TESTS>/test_<area>.py` | One file per feature-area bucket, each imported from `<TESTS>/__init__.py`. | yes |
| `<TESTS>/archive/` | Pre-refactor files (`git mv`), never imported (point 3); a file is deleted once fully triaged. | no — gone by the end |
| `<GUIDE>` | Guidelines for humans and AI agents adding a test: structure, conventions, helper API. Plan step 3's deliverable; keep it in sync whenever `common.py`'s helper API or the file layout changes. | yes |
| `<REPORTS>/` | Scratch analysis, never part of the final PR. | no |

Inside `<REPORTS>/`:

- `STATE.md`, `tasks/`, `decisions/`, `history/` — the memory of this refactor (see
  the top of this file). `tasks/_template.md` is the template for a new task.
- `00_MASTER_SUMMARY.md` — global status: per-bucket progress table, before/after
  metrics (structural line/duplication counts for "before", since the archived suite
  is never run; measured query count/runtime for "after"), the bucket list.
- `<archived_file>.md` — one triage log per archived file, created when its triage
  starts: one row per archived test, kept/merged/dropped + why.
- `dashboard.html` — summary only (overview + per-bucket status + a kept/dropped
  progress bar across all archived tests); local, self-contained, no external deps,
  not published, updated by hand when the `.md` numbers change.
- `test_comparison_review.html` — old-vs-new code side by side, split by archived
  file then cluster, one collapsed row per test (old name → decision → new name);
  dropped tests show the closest existing coverage. Same no-deps convention;
  regenerate from the triage logs and current test files when it drifts. A
  genuinely new, non-archive-derived test gets a row too — inline in the
  cluster it topically belongs to, not a separate section — using the
  `row-newnoarchivedorigin` pattern (`row-old` says "new, no archived origin",
  `col-old` is a `code-empty` placeholder, `row-new` carries a `.new-tag`),
  linking to a sibling row's id in the why-text when one exists.
- `odoo-test-refactor/` — this skill, plus `board.sh` (read-only task board).
  Symlink the folder into the skills folder so Claude Code discovers it; if it goes
  missing, check that `<REPO>` is on the refactor branch before assuming it was
  deleted.

Triage convention for plan step 2 (arm's instruction): within each bucket file,
order ported tests by priority - important/common scenarios near the top, less
important ones lower, and anything borderline flagged as a maybe-remove-later
candidate rather than silently dropped or silently kept (a `kind: idea` task is the
place for it). This is a collaborative, one-archived-file/cluster-at-a-time process
with the task owner, not something to batch through alone - unless the owner asks
for a solo full-file pass (decision `solo-full-file-triage`).

**Audience rule — don't mix these up.** `<GUIDE>` gets pushed and is used by
*everyone* on the team; this skill and the reports folder are used by *User only* and
never ship. **`<GUIDE>` must never reference this skill or the reports folder** (or
their paths) — those two won't exist for anyone reading it later. It's fine for this
skill to reference `<GUIDE>` (one-directional).
