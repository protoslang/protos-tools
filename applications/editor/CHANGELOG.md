# Changelog

All notable changes to the ProtosEdit are recorded here.

## 0.4.1 - 2026-12-23

LIB036 adoption and package lock correction (TOOL022).

### Fixed

- `protos.lock` now matches the package version. Version 0.4.0 was published
  with the 0.3.0 lock, so Protos refused to start it.

### Added

- Shift+Up, Shift+Down, Shift+PageUp and Shift+PageDown extend the selection.
- Ctrl+Z and Ctrl+Y undo and redo, and appear in the Edit menu. While the
  editor runs, Ctrl+Z no longer suspends it.
- Native PTY scenarios 65-67: vertical selection, Ctrl+Z/Ctrl+Y and menu
  mouse input.

### Changed

- The minimum runtime is Protos 0.4.329-SNAPSHOT at product revision
  `737025976d3955ed5724f87769e3e4ee2033785e`.
- Dialogs use the updated LIB036 inset; the acceptance harness recognises it.

### Validation

- Native Protos 0.4.333-SNAPSHOT at product revision
  `9008e3af1dfd2ef2c46e8b5b6d0448a42ba8674a`.
- 290/290 application tests; 67/67 observer cases.
- 66/67 full Native PTY scenarios, including the real Wayland clipboard,
  with no skipped scenarios.
- Scenarios 26 and 59, listed as limitations in 0.4.0, now pass.

### Known limitations

- PERF081 (#1531): documents with a very long single line remain slow.
  Scenario 29 exceeded its 60-second limit in the final run; an earlier run
  the same day opened the same 1 MiB fixture in 58.5 seconds. Scenario 30
  passes, but takes about 52 seconds to open.
- Full `make check-all` did not pass because of scenario 29. The owner
  approved publication with that failure.

## 0.4.0 - 2026-12-18

Rich terminal editing and dialog adoption (TOOL022, partial delivery).

### Added

- Single Replace dialog with Find and Replace with fields and real
  Replace, Replace All and Cancel buttons.
- Single Replace with wrap-around search; Replace All over the whole
  document as one edit transaction, honouring grapheme boundaries and
  checking the 1 MiB limit before any change.
- In selection check box, enabled only when text is selected, that
  scopes Replace All to the selection and keeps it selected afterwards.
- Native PTY scenarios 52-64, including rich prompts, search history,
  FileChooser location and timing, and the Replace All dialog.

### Changed

- Adopted LIB035: overlays designate their default and Cancel Buttons for
  Enter and Escape; Escape first closes an open history popup.
- Prompt refusals and footer diagnostics use the library error severity;
  the footer is split into an uncoloured details part and a message part,
  replacing the former `! ` prefix.
- FileChooser Location shows `~` and the end of an overflowing path.
- Undo of Replace All restores the selection held before it.
- Shorter save messages and updated tutorials and acceptance guide.

### Validation

- Native Protos 0.4.301-SNAPSHOT+ffe90a2d11a0.
- 288/288 focal application tests; 66/66 observer cases.
- 60/64 full Native PTY scenarios in the final make check-all run.
- Maintainer manual acceptance of Replace, Replace All, Undo/Redo,
  history and Escape, diagnostics, FileChooser, double click,
  Insert/Overwrite, resize and terminal restoration.

### Known limitations

- Shift+Up/Down selection is pending LIB036 (#1555); TOOL022 stays open.
- PERF081: scenarios 29 and 30 time out before initial readiness with
  single-line 1 MiB documents; manual acceptance confirms the behavior.
- Scenario 59 fails only because Native input-to-frame latency exceeds
  the 400 ms double-click window; manual acceptance confirms double click.
- Scenario 26 was not run: no Wayland test compositor was supplied.
- Full make check-all did not pass because of those timing failures. The
  owner approved functional delivery despite them.

## 0.3.0 - 2026-12-16

Reusable terminal widget adoption (TOOL021).

### Added

- Public FileChooser overlays for Open and Save As, with Files ListBox,
  Unicode Name TextBox, parent navigation and exact Path intents.
- Explicit bounded directory observations outside the desktop guard,
  with retained location on failed navigation.
- Horizontal menu separators and integrated modern terminal presentation.
- Shared titled overlays, window controls, status and scrollbar geometry.
- Seven new Native PTY scenarios for keyboard and mouse file selection,
  Unicode publication, invalid paths, symbolic links, resize and cancellation.
- Physical-cell terminal observation, including rendition changes and
  wide Unicode glyph continuation custody.
- Updated documentation, FileChooser tutorial and runnable source fixture.

### Validation

- Native Protos 0.4.297-SNAPSHOT.
- 133/133 focal application cases; final logical test stage passed.
- 61/61 observer cases.
- 46/48 full Native PTY scenarios, with no skipped scenarios.
- All seven new FileChooser scenarios and real Wayland clipboard passed.
- Controlled existing-destination reproduction preserved all three
  fixture checksums.
- Maintainer Konsole acceptance with documented follow-up limitations.

### Known limitations

- PERF081 remains unresolved. Scenarios 29 and 30 still time out before
  initial readiness with single-line 1 MiB documents. Failure evidence
  includes unsuccessful terminal restoration.
- Full make check-all did not pass. The owner explicitly approved
  independent functional delivery despite those two known failures.
  No scenario or deadline was removed or relaxed.
- FileChooser location presentation, collision feedback, double-click
  activation, disabled menu mnemonics, unified editing caret,
  insert/overwrite mode, resize feedback and richer single-line editing
  remain follow-up design work in D303.
- Exclusive Save As publication remains unchanged; no overwrite was
  observed in the controlled existing-destination reproduction.

## 0.2.0 - 2026-12-15

Multi-document desktop delivery (TOOL020).

### Added

- Independent document sessions with exact path activation, per-document
  selection, history, search, mark, viewport and publication baseline.
- Permanent File, Edit, Search, View, Window and Help menus, horizontal and
  vertical tabs, internal windows, arrangements, maximize/restore, splitter
  adjustment, scrolling and keyboard or mouse navigation.
- Explicit `--mouse=drag` (default), `--mouse=buttons` and `--mouse=none`
  profiles with corresponding public keyboard input modes.
- Identity-bound Close and Reload confirmation and multi-document Quit:
  collect decisions before discarding, perform independently approved saves,
  retain documents on cancellation or failure, never roll back publication.
- Shared application clipboard and retained publication cleanup diagnostics;
  empty desktop remains available after the last document closes.
- Public standard-library desktop composition and extended colors; remove
  the application-local presentation. No Java, private runtime access or
  alternate renderer.
- Multidocument tests, eight new PTY scenarios, expanded observer coverage,
  updated documentation, desktop tutorial and examples guide.

### Validation and known limitation

- Maintainer-reported focal Native logical tests, 49/49 observer tests,
  39/41 accumulated PTY scenarios, real KDE Wayland clipboard and visual
  Konsole acceptance passed in the unaffected scope.
- Native 0.4.295-SNAPSHOT long single-line 1 MiB fixtures fail PTY scenarios
  29 and 30 at initial readiness (60-second timeout; forced termination and
  no termios restoration). A same-size multiline control opened normally.
- The owner separated functional delivery from upstream PERF081 (#1531 in
  protoslang/protos). Both failed scenarios remain in the full suite
  with their existing deadline and exact assertions. Final integrated
  acceptance is not claimed. No change to the public 1 MiB limit.

## 0.1.0 - 2026-12-13

Initial implementation (TOOL019).

### Added

- Application name ProtosEdit, with the repository-local `bin/pedit`
  launch command and ordinary package identity `protosedit`.

- Ordinary package `protosedit` run with `protos run Main` from its
  package root, with matching `package.toml` and `protos.lock`.
- Guest arguments: one optional portable relative file, `--`, `--help`, and
  the paired `--clipboard-socket`/`--clipboard-seat` options. Invalid
  arguments fail with status 1 before any terminal is acquired.
- Explicit bootstrap authority: Filesystem and Entropy are passed from
  `Main` to the application only when the host granted them.
- Editing through the public Editor model and presentation: Unicode
  graphemes, undo/redo, line numbers, highlighting, selection and scrolling.
- Exact persistence: strict UTF-8 with every leading U+FEFF preserved, CR,
  LF, CRLF, tabs and final terminators kept byte for byte.
- Opening that refuses absent-looking failures, non-regular entries, invalid
  UTF-8 and files over 1 MiB without touching the current document.
- Safe Save and Save As through `Files.publishBytes`, with expected-content
  replacement, exclusive creation, receipt custody across cancellation,
  retained cleanup failures and post-failure conflict observation offering
  Reload, Save As or Cancel.
- Commands: New, Open, Save, Save As, Reload, Find, Find next, Replace, Go to
  line, Set/Clear mark, Copy, Cut, Paste, Undo, Redo, System Copy, System
  Paste and Quit, from an Escape menu with pagination and unavailable
  entries marked.
- Save / Discard / Cancel confirmation before New, Open, Reload and Quit on
  a modified document; Escape never discards.
- Single-line Unicode prompts over temporary Editors.
- Optional Wayland clipboard served between terminal polls.
- Cooperative interruption through `--cooperative-interrupt`, with terminal
  restoration on every ordinary exit path.
- Protos tests for arguments, documents, persistence policy, commands and
  presentation, and a real-PTY acceptance harness.
- README, four tutorials and two example files.

### Fixed before first validation

- Arrays are built with `std:collections/array` (Arrays have fixed length);
  long Strings are composed in bounded blocks.
- Typing, Enter, Tab, Paste and Replace are checked against the 1 MiB limit
  before editing, so a refused edit keeps the session; other edit failures
  keep their category.
- Every publication cleanup failure is retained across saves and document
  changes, shown on screen, reported on exit and prevails over interruption.
- Opening a non-regular initial entry fails with a diagnostic instead of an
  invalid Error signal; files reported above 1 MiB are refused before
  reading.
- Errors are described by their category only; a conflict describes only the
  attempt that observed it.
- Go to line accepts any number of digits and leading zeros; Find checks
  grapheme boundaries before comparing.
- The duplicated line/column computation was removed (the editor
  presentation shows it); the status line shows Clean, New, Saved or
  Modified.
- Actions are taken only on the geometry that was drawn; confirmations are
  activated only after a successful draw and presentation; Save is not
  offered without Filesystem and Entropy; prompts never contain line
  terminators.
- The PTY harness uses an explicit terminal type and its terminfo keys,
  persistent libvterm screen observation, predicate transitions and compound
  save postconditions. Menu navigation, Save As, confirmations and resize
  checks synchronize on reconstructed rows rather than raw phase-byte searches.
- PTY, stdout and stderr evidence is logged incrementally, alongside
  `progress.log`, `screen.txt` and `failure-screen.txt`; failed expectations
  trigger bounded diagnostic cleanup without losing their original error.
  Raw bytes, file effects, status and termios remain independent evidence.
- Focal runs distinguish `SKIPPED` exclusions from selected `NOT RUN`
  prerequisites and `FAIL`; empty selections fail. External validation
  uses standard-library ctypes and system libvterm 0.3.x (`libvterm.so.0`),
  exclusively external validation infrastructure. The uv requirements file
  is comment-only; no third-party Python packages are needed.
  The observer covers known output, not complete xterm compatibility.
- The maintainer observed Native 136/136 tests on Protos 0.4.287-SNAPSHOT
  (`a5e9e157f73d519949a0bbfe4d4f9139e90ce033`), 25/25 former Python
  observer tests and full Native PTY results of 26 PASS, six observer-related
  FAIL and one unexecuted Wayland scenario without a dedicated compositor.
- Replaced the former backend that ignored CSI S/T region scrolling with
  public libvterm APIs, explicit native ownership and per-row UTF-8 snapshots.
  All 25 former regressions remain, with 13 added regressions. Optional
  `replay_terminal_evidence.py` reconstructs the six historical failure
  boundaries, including scenario 32's actual resizes; it never launches
  Protos or establishes live application acceptance.
- The libvterm observer passed 38/38 tests, six historical replays and six
  corrective Native PTY focal scenarios. The latest full Native PTY run
  recorded 31 PASS, one FAIL (33, `QRa` instead of `Ra`) and one NOT RUN
  (26, Wayland). Final integrated validation was pending at that intermediate checkpoint.
- Validation is exclusively Native. The repository Makefile centralizes
  environment setup, Protos tests, observer tests and real-PTY acceptance.
  The first release is `0.1.0`.
- Scenario 33's historical `QRa` failure also reproduced through the
  Native-only Makefile. Diagnostic holds of 0.25, 1 and 2 seconds after Q
  all passed; a fixed hold still supplies no deterministic acknowledgement
  that the ignored event was dispatched before geometry recovery.
- Removed unsynchronized Q from live scenario 33 and Enter from live
  scenario 32. Their PTY assertions retain visible refusal, geometry
  recovery, subsequent editing/save or confirmation/cancellation/discard,
  exact file bytes, normal exit and terminal restoration. They no longer
  claim to demonstrate consumption of ignored events. No artificial delays,
  retries, flushing, forced redraws or production changes were added.
- Added two deterministic Presentation tests: editor recovery dispatches Q
  while unfit without changing text, selection, revision or clean state,
  then verifies R, exactly one revision increment and Undo; confirmation
  recovery dispatches Enter while unfit without changing the dirty document,
  publication baseline or publication calls, then verifies recovery and
  Escape cancellation. All existing 136 tests remain (138 total), alongside
  38 observer tests and 33 PTY scenarios. These additions and corrected live
  scenarios subsequently passed final Native validation.

## Final release validation

Final integrated Native validation completed on 2026-12-13:

- Protos test suite: PASS (138-test inventory).
- libvterm observer: 38/38 PASS.
- Live Native PTY acceptance: 33/33 PASS.
- KDE Plasma Wayland clipboard: PASS.
- No failed, skipped or unexecuted acceptance scenarios.
- `PROTOS_TOOLS_CHECK_ALL=PASS`.

Validated using Protos Native 0.4.287-SNAPSHOT, product revision
`a5e9e157f73d519949a0bbfe4d4f9139e90ce033`.

The final PTY evidence is recorded locally under
`results/local/validation/editor-pty-native-20261213-131831`.

The initial release remains a single-document terminal editor.
Permanent menus, mouse interaction, window management, scrollbars
and performance improvements are outside this release's scope.
No performance benchmark or full terminal compatibility is claimed.
