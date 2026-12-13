# Repository instructions

## Concise communication

- Use as few tokens as practical. Keep user-facing explanations and progress updates brief;
  include only what is needed to complete the task, explain a material decision, or report
  a problem. Expand only when the user asks for detail.

- Never add files from `media/` to Git. Screenshots and recordings are local-only captures;
  they may include copyrighted game audiovisual content. Keep them ignored and out of commits.

## Server-authored abilities

- **Read `ABILITY_AUTHORING.md` before touching `statMods`, `statModAppears`, `buffs_set`,
  or any hero's `stat_mods` list.** It documents the working pipeline, the verified wire
  keys, and a list of settled dead ends. Several of those dead ends cost multiple test
  cycles each and are cheap to fall into again.
- The current objective is **generalized ability assignment** — any bot, any subset of
  abilities. Authoring another hardcoded kit is not progress toward it; see
  `ABILITY_AUTHORING.md` §5 for the specific refactor that is step 1.

## Git and pull requests

- The canonical repository for all pushes and pull requests is
  `Gummygamer/Transformers-Forged-To-Fight-Offline-Version`.
- Never create, target, or suggest a pull request for the `geamztheangrybirds727` fork.
- Before creating a pull request, verify that the repository remote resolves to the
  `Gummygamer` repository.

## Legible Server Thin-Shell & Short-Term Compatibility Rules

- **Read [`SERVER_ARCHITECTURE_AND_LEGIBLE_RULES.md`](SERVER_ARCHITECTURE_AND_LEGIBLE_RULES.md) before editing `Server/*.lbl` or `Server/data/*.json`.**
- **Keep `Server/*.lbl` as a thin compatibility shell (Phase 1)**: Do not introduce heavy logic, batch validation, character skill rules, or multi-level `if-else` business trees inside `.lbl`. Put offline compilation/validation in `tools/*.py` and runtime combat/UI logic in C# (`mono310/launcher/shell/Tftf/`).
- **Never parse monolithic JSON files on hot paths**: Keep global indices tiny (`< 1 KB`, e.g. `custom_stories_index.json`) and split large per-quest/per-entity tables into separate files (`Server/data/stories_compiled/<qid>.{meta,board,dialogue}.json`). Because `legible` runs a tree-walking interpreter with script-level `jsonout.parse_json` and a single-threaded `tiny_http` listener, repeated disk/JSON parses directly cause 25s client timeouts and UI freezes on Android.
- **Zero-I/O fast paths for built-in IDs**: Extension lookup helpers (such as `is_imported_story(qid)`) must match built-in IDs (`1.1.1`, `1.1.2`, `2.1.1`..`2.4.1`) in memory first (`is_builtin_quest(qid)`) before calling `file_exists()` or `read_file()`.
- **Load once per request**: Load `.fakeserver-state`, indices, and quest summaries once per handler and pass them down by parameter instead of re-reading inside loops.
- **Required verification & packaging gates**: Any `.lbl` / `Server/data` change must pass `legible.exe check`, `legible.exe run test_ave.lbl`, and `test_fakeserver.lbl` functional checks; keep `intent:` descriptions free of ASCII apostrophes `'`; bump `EXPECTED_SERVER_REV` in `tools/standalone/java/com/unity3d/player/UnityPlayerActivity.java` and run `tools/repack_server_zip.py` when shipping updates.

