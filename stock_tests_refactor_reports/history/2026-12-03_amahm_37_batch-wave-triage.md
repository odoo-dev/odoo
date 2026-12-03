---
who: amahm
when: 2026-12-02/03
scope: task triage-batch-wave, archive/test_batch_picking.py + test_wave_picking.py + test_auto_waving.py → test_batch_wave.py
tags: test_batch_wave, TestBatchWave, TestBatchWaveAuto, tour, stock.picking.batch, wave, auto batch, auto wave, _add_pickings_to_batch, _add_lines_to_wave, _enable_batch, Form, subTest, coverage audit
source: this task's sessions, the test-by-test record is test_batch_wave.md
---

45 archived tests (1340 + 632 + 424 lines) → 30 tests (1035 lines) in 2 classes. 30/30 pass on a fresh DB
(`-i stock --test-tags /stock:TestBatchWave,/stock:TestBatchWaveAuto`), full `/stock` tag 228/228.

- **Flows first.** Before porting, the batch and wave flows were read from the code, and each archived test was
  judged by the flow it covers. The flow no test covers and the bugs found are listed in task
  `triage-batch-wave`.
- **Solo port, cluster by cluster** (owner reviews at the end): 34 tests, 34/34 pass. Helpers in `common.py`.
- **Review round 1** (owner): the same flow with one value changed is one test with several records or a
  `subTest`, as `test_transfer_flow.py:850`. Validation 6 → 2 tests, wave splitting 5 → 2.
  `Form` where the batch form is the flow (`test_transfer_flow.py:857`). Docstrings name their referents
  explicitly, pronouns only for a near one. 28/28 pass.
- **Coverage audit**: per functionality, the archive compared with the port. 8 dropped or weakened
  behaviors restored, among them the regression guards of b295c5f0e0b8,
  2888c88d7cf7, ddd28c510689, d6ecbf36a027 and OPW-2976150. The log rows that wrongly claimed coverage were corrected.
- **Expected values** (owner review): the batch's scheduled date is compared with the date of the picking it comes
  from, the pickings' own dates stay written out since the claim is that they didn't change.
- **Tour** (owner review): the sm/sml synchronization tour is a `Form` test in `TestBatchWave` now. The batch form
  JS it was written for (319e20a3269b) was reverted in 3ccb87408b66, what is left to check is the server-side sync,
  and the tour kept timing out in the browser. Its JS file is deleted.
- **Dropped**: `test_wave_trigger_errors` (replaced by the reachable rejection).
- **Row audit** (owner review of the comparison page): every log row checked against the archive.
  `test_batch_with_immediate_transfer_and_backorder_wizard` and `test_backorder_batching_2` were covered, so merged,
  not dropped. `test_batch_form_confirms_its_draft_pickings` comes from the archive's draft batch (archive:158-160).
  Asserts not ported (wizard `pick_ids` counts, quants, action lookups) are now named in their rows. Four archived
  asserts restored in the existing tests: the new move's own picking, both contact waves' names, the Stock wave's
  name, and one location wave holding two contacts' pickings.
- **Run fixes worth remembering** (STATE.md gotchas): auto wave moves the moves to split pickings at confirm, a
  receipt at 0 in a validated batch stays `assigned` while its move goes back to `confirmed`, a picking joining a
  batch takes the batch's `user_id`, cleared when the batch has none.
- **Flows added as steps**: Auto-confirm off, a later delivery joining an open auto wave, and the wizard cancelling
  the batch it left are steps of `test_auto_batch_by_contact`, `test_auto_wave_by_contact_and_location` and
  `test_emptying_or_cancelling_a_batch`, which pass.
- **Suspected bugs probed**: 5 reproduced, listed in the task.
- **Left open** in task `triage-batch-wave`: the batch limits flow and 5 bugs.
- **Benchmark** (owner request): batch & wave 45 tests · 11.99s · 11,277 queries → 30 tests · 6.96s · 8,594 queries.
  The combined row was measured again with all 8 triaged files: 340 tests · 48.78s · 58,396 queries → the whole
  `/stock` tag, 228 tests · 32.40s · 34,867 queries. Run on `--http-port=8299`: a DB on 8069 made the tours time out.
