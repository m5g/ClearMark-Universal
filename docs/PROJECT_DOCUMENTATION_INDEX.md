# ClearMark documentation index

**Current source of truth:** private repository `m5g/ClearMark-Universal-Work`, branch `feature/mask-preview-multimask`.

Start here:
1. `ROADMAP_MASTER.md` — complete prioritized roadmap, status, acceptance gates and non-goals.
2. `PIPELINE_REFERENCE.md` — current end-to-end processing pipeline and invariants.
3. `PROJECT_STATE_SNAPSHOT_2026-12-28.md` — point-in-time project state, verification evidence and immediate next action.
4. `PROGRESS_2026-12-28.md` — latest chronological ProPainter runtime/GPU milestone and next gates.
5. `PROGRESS_2026-12-27.md` — preceding chronological implementation/test log.

Architecture and preservation:
- `EXISTING_FEATURES_NON_REGRESSION.md`
- `MODEL_BACKEND_ARCHITECTURE.md`
- `MODEL_BACKEND_COMPATIBILITY_MATRIX.md`
- `LAZY_LAMA_PROCESSOR_INTEGRATION_DESIGN.md`
- `PRODUCTION_PIPELINE_LAMA_INTEGRATION_REVIEW.md`

Tests:
- `LAMA_REAL_MODEL_SMOKE_TEST.md`
- `PROCESSOR_REAL_LAMA_SMOKE_TEST.md`
- `PROCESSOR_REAL_VIDEO_LAMA_TEST.md`
- `PROCESSOR_REAL_VIDEO_FIXTURE_TEST.md`

Research archive:
- `archive/MASK_EDGE_FEATHER_EXPERIMENTS.md` — includes the explicit rejection of outward Feather 8.

## Documentation rules
- Update the master roadmap when priority/status/acceptance criteria change.
- Update the pipeline reference when production data flow or ownership boundaries change.
- Add actual user-reported test output to the chronological progress log; distinguish planned tests from executed tests.
- Update the dated state snapshot at meaningful handoff points.
- Label benchmark-only, proposed, implemented, locally verified, CI verified and visually accepted states distinctly.
- Never claim production CUDA integration from the standalone CUDA Plugin EP benchmark.
- Never treat research model candidates as implemented/selectable.
- Preserve prior dated snapshots and experiment archives; do not erase negative results.
