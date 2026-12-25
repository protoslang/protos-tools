# Editor PTY acceptance

`editor_pty.py` runs the real Editor in a real pseudoterminal with a
controlling terminal, using an explicitly supplied Protos launcher. It is
external Python test infrastructure using standard-library ctypes and system
libvterm 0.3.x for reconstructed screen state.
The Editor itself never runs Python.

## Running

From this directory:

The system must provide libvterm **0.3.x** with Linux SONAME
`libvterm.so.0`, visible to the shared-library loader. Provision that system
dependency separately; the harness never installs or downloads it. Required
public symbols are checked when loading it; this does not certify the
installed package version. Missing or incompatible libraries make selected
interactive scenarios `NOT RUN` with an actionable diagnostic. Plain CLI
scenarios remain usable. `run.json` records the library identifier.

```sh
uv venv .venv

uv pip sync --allow-empty-requirements --python .venv/bin/python requirements.txt

uv pip check --python .venv/bin/python

uv run --no-project --python .venv/bin/python python -m unittest -v test_terminal_observation

# Native launcher
uv run --no-project --python .venv/bin/python python editor_pty.py \
    --protos /path/to/native/protos \
    --results ../../../results/local

```

Use only `uv` for the Python environment: no global `pip`, system-wide
Python installation, `sudo` or manual activation. The environment lives in
`applications/editor/acceptance/.venv` (ignored by Git) and is used only by
this external harness; the Editor has no Python dependency.
`requirements.txt` is comment-only: no third-party Python packages are
required. Synchronizing it removes the former Python dependencies from this
uv environment. The shared library is exclusively an external validation
dependency; neither it nor its implementation is copied into the Editor
distribution.

Options:

- `--results` must be inside this repository (`results/local/` is ignored by
  Git). Each run creates `editor-pty-native-<timestamp>/` with a private copy
  of the package, one authorized directory per scenario, `logs/<scenario>/`
  (`run.json`, `stdout.log`, `stderr.log`, `pty.log`, `progress.log`,
  `screen.txt`, and on failure `failure-screen.txt`) and `summary.txt`.
- `--term` (default `xterm-256color`) is the terminal type given to the
  Editor; key sequences come from its terminfo entry through Python's
  `curses`. The harness's own `TERM` is never used. If the entry is missing,
  interactive scenarios are reported `NOT RUN`.
- `--timeout` (default 60 s) only detects hangs.
- `--wayland-socket` and `--wayland-seat` enable the clipboard scenario.
  Use a compositor that offers `ext_data_control_manager_v1`.
  An existing desktop session may be used with the user's consent;
  the scenario changes its clipboard.
- `--only TEXT` (repeatable) runs selected scenarios; the others are reported
  as `SKIPPED`.

A focal run exits 0 only when at least one scenario is selected and every
selected scenario passes. An empty selection fails clearly. `SKIPPED`
scenarios do not fail a focal run; selected `NOT RUN` and `FAIL` scenarios
do. A full run requires all 67 scenarios to pass, including Wayland;
missing compositor configuration is `NOT RUN`. Failures accumulate and the
remaining selected scenarios still run.

## Scenarios

| # | Scenario | Expectation |
| --- | --- | --- |
| 01 | Help without grants | status 0, usage text |
| 02 | Invalid guest arguments | status 1, diagnostic |
| 03 | Invalid host arguments (duplicate `--cooperative-interrupt`) | status 2 |
| 04 | No library grants | status 1, terminal unchanged |
| 05 | Initial file without Filesystem | status 1, diagnostic |
| 06 | Open and Quit | status 0, file unchanged, termios restored |
| 07 | Edit and Save | exact new content |
| 08 | Save of a new empty file | empty file created |
| 09 | Save As | new file, source unchanged |
| 10 | Save As onto an existing file | destination kept, "Not saved" in the retained chooser, Escape cancels |
| 11 | Exact bytes | BOMs, Unicode, CR/LF/CRLF, tabs, no final newline |
| 12 | External modification before Save | conflict dialog, external content kept |
| 13 | Dirty Quit, Cancel | Editor keeps running |
| 14 | Dirty Quit, Discard | file unchanged |
| 15 | Dirty Quit, Save | file saved, exit |
| 16 | Portable Filesystem | publication rejected, no entries left |
| 17 | Reinforced without assurance | publication rejected, no entries left |
| 18 | No Entropy | "Save is unavailable" |
| 19 | Resize, including below the minimum | content kept, editing resumes |
| 20 | SIGINT while waiting | status 130, nothing saved |
| 21 | Restoration after normal exit | termios equal |
| 22 | Restoration after error (unopenable clipboard) | status 1, termios equal |
| 23 | Restoration after interruption | status 130, termios equal |
| 24 | Inconsistent lock or manifest (isolated copy) | launcher rejects |
| 25 | Host options after `Main` | status 1, "unknown option" |
| 26 | Wayland clipboard (optional) | System Copy then Paste; NOT RUN without a compositor |
| 27 | Initial directory | status 1, "not a regular file" |
| 28 | Initial symbolic link | status 1, "not a regular file", target unchanged |
| 29 | 1 MiB document, refused insertion | refusal shown, clean Quit, file unchanged |
| 30 | 1 MiB document, Delete then insertion, Save | exact new content |
| 31 | Dirty Quit without Entropy | Save not offered, Enter cancels, Discard exits |
| 32 | Confirmation unfit after resize | visible refusal, dialog recovery, explicit Cancel then Quit/Discard, original bytes retained |
| 33 | Interaction after restoring geometry | unfit layout, editor recovery, subsequent edit and Save produce exact `Ra` |
| 34 | Multi-document keyboard interaction | dirty Quit choices, cancellation, same-path activation, exact independent saves and empty desktop |
| 35 | Default drag profile | real SGR tab click, exact active identity |
| 36 | Explicit buttons profile | real SGR tab click, exact active identity |
| 37 | Vertical tab splitter | mouse and keyboard confirmation, cancellation and retained width |
| 38 | Window arrangements | tiles, grid, cascade, maximize and restore |
| 39 | Window mouse gestures | exact title movement and grip resize, cancellation and restoration |
| 40 | Editor scroll and selection | independent viewport, unchanged caret during scroll, exact drag replacement and bytes |
| 41 | Inactive dirty-tab close | exact confirmation identity, cancel preserves unsaved text, discard removes only target |
| 42 | FileChooser basic keyboard | Down selection and nested Open without mouse |
| 43 | FileChooser mouse navigation | ListBox selection, Up and Open |
| 44 | Unicode Save As | Exact nested name and publication bytes |
| 45 | Invalid navigation | Retained Location and Name |
| 46 | Symbolic link | Provider-side rejection |
| 47 | Resize and cancellation | Retained chooser and hidden-input refusal |
| 48 | Desktop Home | Keyboard selection without mouse events |
| 49 | Managed caret and Overwrite | per-transition evidence for initial Insert, Overwrite and restored Insert: libvterm cursor cell and windowed steady-bar/steady-block requests (native profile), or reversed lead cell with withdrawal and no visibility request (degraded profile); exact bytes |
| 50 | Alternative caret preferences | each preference's windowed request (steady bar 6, blinking bar 5), steady block 2 for Overwrite, then the preference again; `NOT RUN` without native shapes, where the distinction is not physically demonstrable |
| 51 | Unicode selection and Overwrite | Overwrite replaces a whole combining grapheme; a mark selection takes precedence |
| 52 | Rich Find, Replace and Go to line | document caret, Find field caret, cursor suppression under a menu and restored document caret; real rich prompts, exact edits and bytes |
| 53 | Search history recall and cancellation | Down/Enter recalls the committed query without accepting; Escape cancels |
| 54 | Nested initial chooser directory | Open starts in the document directory with an empty Name; Save As adds the exact basename |
| 55 | Launcher absolute location | `bin/pedit` shows its exact physical root, or `~` and an exact suffix of at least 20 characters when it overflows; a trailing-LF directory name survives |
| 56 | Save As collision retains dialog | exclusive collision keeps the chooser, Name and diagnostic; destination untouched |
| 57 | Corrected Save As retry | explicit corrected retry publishes once; source and occupied destination untouched |
| 58 | Quit Save As collision | Quit continues after a corrected retry; cancellation publishes nothing |
| 59 | Timed chooser activation | with `--allow-timing` the first click's committed frame chooses without navigating and the second click navigates; without Timing both clicks only select |
| 60 | Disabled mnemonic appearance | exact menu entries (Copy never matches System Copy): disabled Copy keeps an attenuated, distinguishable `c` accent in normal and selected states; enabled Toggle mark keeps its `m` accent; disabled mnemonic does not activate |
| 61 | Resize-grip captured feedback | the captured grip differs from its idle rendition until release |
| 62 | Managed terminal restoration | Quit and SIGINT restore termios; a hide during execution and a normal-visibility request after the actual termination action, with no unrestored later hide |
| 63 | Direct location metadata | `Main --location-root=…` shows the exact absolute location, joined with portable navigation and Up |
| 64 | Replace All dialog | one dialog with Find and Replace with fields and real buttons; Cancel leaves the document unchanged; Tab reaches Replace All, whose Enter replaces every match; one Undo restores the saved text and one Redo reapplies it; exact bytes |
| 65 | Shifted vertical selection | Shift+Up/Down and Shift+PageUp/PageDown select by line and page; typing replaces exactly that selection; `NOT RUN` when the terminal type lacks the keys |
| 66 | Ctrl+Z and Ctrl+Y | Ctrl+Z undoes instead of suspending, Ctrl+Y redoes, and an open prompt keeps Ctrl+Z from the document; exact bytes and restored termios |
| 67 | Menu mouse input | clicks open Edit and run Undo and Redo; a click outside only dismisses the menu; exact bytes |

Chooser Location witnesses follow the rich FileChooser contract. Without
location metadata, scenarios require the exact relative directory (`.` for
the root) followed by `(absolute unavailable)`; `/` is never accepted as a
root. With metadata (scenarios 55 and 63) they require the exact absolute
location in geometry wide enough to show it completely.

`Harness.host()` always passes `--restricted`, and scenario 01 passes it
too, so the launcher's default grants never reach the Editor and each
scenario has exactly the grants it lists. The harness therefore requires
Protos 0.4.357 or later; earlier launchers reject the option with status 2.

`Harness.host(timing=True)` adds the independent host `--allow-timing`
grant. Direct `Main` scenarios otherwise run without Timing and without
location metadata, exactly as before. Scenario 55 runs the actual
`bin/pedit` launcher with `PROTOS` set to the supplied Native launcher.

Cursor evidence is kept in separate kinds, never substituted for one
another:

- **Logical descriptor:** covered by the Protos tests (`screen.cursor`).
- **Observed cell:** the libvterm cursor position
  (`TerminalObservation.cursor_position`) and, without native shapes, the
  reversed lead cell from the existing styled-cell observation.
- **Requested visibility and shape:** the terminal type's `civis`/`cnorm`
  and DECSCUSR bytes, taken only from the window between a step's own input
  boundary and the completed frame that shows the expected text, so an
  unrelated earlier or later request cannot satisfy it. They show what the
  Screen requested, never what a terminal drew.
- **Terminal restoration:** termios equality and exit status; managed cursor
  visibility must be requested after the recorded actual termination-causing
  action (Quit activation, final Discard confirmation or SIGINT), not merely
  during an earlier frame. A managed hide request must precede termination,
  and no later hide may remain unrestored.
- **Actual visual rendering** in a real terminal such as Konsole is a
  separate manual acceptance; libvterm does not observe it.

The profile is chosen from the terminal type: the extended `Ss` capability
selects the native shape profile, otherwise the reverse-cell degradation
profile. Missing `civis`/`cnorm` or Insert key capabilities make the
affected scenarios `NOT RUN`, never `PASS`. Optional native underline is not
required.

Real-terminal double-click latency is deferred performance work. Scenario
59 uses the approved 400 ms interval unchanged and real host timing; it
injects no samples. A pair not activated in time is a failure, never a
pass. The exact 400/401 ms boundary is covered deterministically by
`tests/PresentationTest.protos`.

## Evidence and logs

One persistent `TerminalObservation` uses the public libvterm C API through
ctypes throughout each session. Every master-PTY chunk feeds it once, in
arrival order. Matching uses Unicode rows, never unrelated rows joined
together or stripped escape bytes. ncurses partial overwrites and deletion
therefore preserve unchanged cells, including the observed `Opened a.txt`
to `Saved a.txt` update using `Sav` followed by CSI delete-character.
Restricted-region CSI S/T scrolling and alternate-screen handling belong to
libvterm; the harness contains no escape parser, emulator or fallback.
Input bytes are preserved, including NULs. A standard-library incremental
UTF-8 decoder retains only incomplete trailing UTF-8 bytes between deliveries.
Libvterm receives the original complete byte sequences; consumption is verified. Snapshots flush damage and extract each physical
row separately as strict UTF-8. They do not interpret cell coordinates as
Unicode string indices; trailing blank padding need not be returned.

Each observer owns one opaque VTerm and borrows its screen. UTF-8 and
alternate-screen support are enabled before the initial reset. Initialization
failures release native ownership; session cleanup explicitly calls the
idempotent observer `close()`. Closed observations reject further use.

Action boundaries record the visible rows and received-byte counter.
Readiness, a false-to-true predicate transition, disappearance and compound
postconditions are distinct. An unrelated redraw cannot establish that an
already visible status was produced again. Save observes the dirty/new
document, actual selected Save entry, menu disappearance, operation status,
Saved footer and header association with no overlay or Modified marker.
Exact file bytes remain an independent assertion after exit.

Current desktop checks distinguish the permanent menu, exact selected entries,
active and dirty tab captions, command availability, modal buttons and footer.
Menu navigation observes each selected entry. Confirmation cancellation requires
its disappearance and recovery of editing; inactive-tab cancellation also
checks the original unsaved text. Exact file bytes are checked independently.
Real SGR press/drag/release reports exercise the public input path. Separator
and window geometry are checked on observed rows; scrolling and selection
are verified by visible logical lines and exact saved bytes.

Resize checks require received output and the expected application state. An
unfit layout may produce no warning when the geometry cannot admit one. Live
scenarios 32 and 33 verify recovery, not dispatch of input while unfit; the
logical tests own deterministic ignored-input coverage.

Two deterministic `PresentationTest.protos` tests hold the Screen fixture's
geometry unfit while calling `Application.dispatch` directly. The editor
test checks that Q changes neither text, selection, revision nor clean state;
after recovery R produces `Ra` with one revision increment and Undo restores
`a`. The confirmation test checks that Enter cannot activate the invisible
confirmation or publish, and that recovery followed by Escape preserves the
dirty document and publication baseline. This is the ignored-event dispatch
coverage; live PTY recovery does not demonstrate consumption of such events.

Raw PTY, stdout and stderr logs are independent, written and flushed as
chunks arrive without retaining their history in session memory.
`screen.txt` updates only on observed changes. `progress.log` records named
actions, expectations, geometry, completions and failures. `run.json`
records argv, cwd and initial geometry before launch, then actual status,
error, timeout, killed and restored fields at completion. Raw logs are not
rewritten at finalization. `failure-screen.txt` preserves the first failed
screen before diagnostic cleanup changes it.

A failed expectation stops scenario actions and requests a diagnostic
SIGINT only on the child's own group when cooperative interruption was
enabled. A short bounded drain precedes forced group termination if needed;
the child is reaped and descriptors closed. Cleanup never turns a failure
into success. Explicit interruption scenarios remain separate. Termios is
compared after termination and before closing the slave; a forced kill
never establishes cooperative restoration. Scenario 22 additionally requires
ordered raw terminfo acquisition/restoration sequences; insufficient
terminfo lifecycle evidence makes it `NOT RUN`.

The maintainer observed Native 136/136 Protos tests on Protos
0.4.287-SNAPSHOT, revision `a5e9e157f73d519949a0bbfe4d4f9139e90ce033`,
and 25/25 former Python observer tests. Full Native PTY acceptance recorded
26 PASS, 6 FAIL and 1 NOT RUN (Wayland, no dedicated compositor). Scenarios
09, 10, 12, 13, 31 and 32 failed because the former pyte 0.8.2 backend
ignored CSI S/T scrolling, leaving stale modal text. Save As did preserve
`a.txt` as `one` and create `b.txt` as `2one`; that filesystem effect does
not establish complete interactive acceptance.

The maintainer observed 136/136 Native Protos tests on Protos
0.4.287-SNAPSHOT at `a5e9e157f73d519949a0bbfe4d4f9139e90ce033`,
38/38 libvterm observer tests, six successful historical replays and six
successful live corrective focal scenarios. The subsequent full Native PTY
run recorded 31 PASS, one FAIL (33, expected `Ra`, observed `QRa`), and one
NOT RUN (26, no dedicated Wayland compositor). Scenario 33 also failed through
the Native-only root Makefile. Its former sequence sent Q and immediately
restored geometry, so Q could be dispatched after recovery and produce
`QRa` instead of `Ra`. Diagnostic runs retaining unfit geometry for 0.25,
1 and 2 seconds after Q all passed. Those holds are timing evidence, not
deterministic acknowledgements that Q was consumed while unfit.

The correction removes that unsynchronized Q from scenario 33 and the
analogous Enter from scenario 32, without adding holds, retries, queue
flushing, forced redraws or production instrumentation. The two deterministic
tests bring the Protos test inventory from 136 to 138; the 38 observer tests
and 33 PTY scenarios remain. These corrections subsequently passed final integrated Native validation.
Historical failures remain historical evidence.

## Desktop 0.2.0 acceptance evidence (2026-12-15)

The maintainer reported 49/49 observer tests and accumulated 39/41 Native PTY
scenarios passing in focal runs, including real KDE Wayland clipboard and all
five advanced desktop scenarios. Scenarios 29 and 30 failed before initial
readiness on single-line 1 MiB fixtures. The same-size multiline diagnostic
opened and restored the terminal. The public presenter comparison exposed a
long-line first-draw regression tracked by
[PERF081](https://github.com/protoslang/protos/issues/1531).

The project owner separated the application feature delivery from PERF081.
Manual KDE/Konsole visual acceptance also passed. Local evidence is under
`results/local/tool020/`, including `batch-5c`, `batch-5c-corrected`,
`batch-6`, `batch-7a` and `batch-7b`. The two timeout failures remain failures;
full integrated `make check-all` has not passed for this release. The exact
installed product revision was not captured. PERF081 owns remediation and
retesting of scenarios 29/30. Both scenarios and the original timeout remain
in the full suite. No skipped or failed scenario is counted as a pass.

## ProtosEdit 0.3.0 final validation (2026-12-16)

Maintainer-reported Native Protos 0.4.297-SNAPSHOT evidence:

- 133/133 focal application tests; final logical test stage passed.
- 61/61 observer regression tests.
- 46/48 full Native PTY scenarios, including real Wayland clipboard.
- All seven new FileChooser scenarios passed.
- No skipped or unexecuted scenarios.
- Scenarios 29 and 30 timed out at initial editor readiness.
- Failure evidence includes unsuccessful termios restoration.
- Three controlled collision-fixture SHA-256 checks matched.
- Konsole acceptance completed with follow-up UX limitations.

Full integrated validation did not pass. The owner explicitly approved
independent functional publication despite the two existing PERF081
failures. The exception applies only to this delivery.

No scenario, assertion or timeout was removed or relaxed.
PERF081 remains responsible for the original performance correction
and successful retest of both scenarios.

The live desktop observer uses actual physical cell attributes,
including wide-glyph continuation custody and style-only transitions.
Historical textual replay remains separate.

Final local PTY run:
`results/local/tool021/final-validation/editor-pty-native-20261216-054007`.

[D303](https://github.com/protoslang/protos/issues/1538)
tracks the remaining reusable UI design work.

## Optional historical replay

From `applications/editor/acceptance`, using the existing evidence:

```sh
uv run --no-project --python .venv/bin/python python replay_terminal_evidence.py \
    --evidence ../../../results/local/tool019-pty-native-full/editor-pty-native-20261213-121626
```

This utility reads existing `logs/<scenario>/pty.log` and `progress.log`;
it never launches Protos. It prints a separate replay result for each of the
six recordings and fails if any is missing, malformed or reconstructs an
unexpected screen. It stops at received-byte offsets 2499, 2484, 2673,
4526, 4555 and 5665 respectively, excluding diagnostic cleanup. Scenario 32
replays the recorded resize to 1x80 at offset 4343 and back to 24x80 at
4465. The other five retain 24x80 geometry. It requires the operation status,
correct association/state and editor presentation without the stale overlay.
Successful historical replay is observer evidence only: it does not rerun
application actions, filesystem effects, exit status or terminal restoration,
and cannot turn a failed live scenario into PASS.

## ProtosEdit 0.4.1 final validation (2026-12-23)

Maintainer-run evidence on Native Protos 0.4.333-SNAPSHOT, product revision
`9008e3af1dfd2ef2c46e8b5b6d0448a42ba8674a`:

- 290/290 application tests and 67/67 observer tests.
- 66/67 full Native PTY scenarios, including the real Wayland clipboard.
- No skipped or unexecuted scenarios. All TOOL022 scenarios (49-67) passed.
- Scenario 29 timed out at initial editor readiness. The process was killed
  and termios was not restored.

Full integrated validation did not pass. The owner approved publication with
the scenario 29 failure, which belongs to
[PERF081](https://github.com/protoslang/protos/issues/1531).

Scenarios 29 and 30 open a single-line 1 MiB file close to the 60-second
limit, so one passing run does not show that PERF081 is resolved:

| Run | Scenario 29 readiness | Scenario 30 readiness |
| --- | --- | --- |
| `editor-pty-native-20261223-142431` | 58.5 s, passed | 57.6 s, passed |
| `editor-pty-native-20261223-145646` (final) | over 60 s, failed | 52.4 s, passed |

In scenario 30, one later redraw took 46 to 52 seconds and opening the menu
44 to 50 seconds. The timeout was not relaxed. Both runs are local, under
`results/local/validation/`.

## What this harness does not prove

- libvterm observes the Editor's known output; this harness does not certify complete
  xterm compatibility, visual styling, focus attributes or physical display
  behavior. Raw bytes, reconstructed rows, filesystem effects, exit status
  and termios restoration are separate evidence and cannot replace one another.
- Races between cancellation and publication commit are covered
  deterministically by `tests/PersistenceTest.protos` with controlled
  receipts. This harness cannot inject a provider race.
- Restoration after forced termination (SIGKILL) is not promised and not
  tested.
- Physical cursor shape, blinking and underline rendering are not observed;
  only the cursor cell and emitted requests are.

## Historical release validation — 0.1.0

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

The evidence above applies only to the initial single-document release,
not to the multi-document desktop development. No full terminal
compatibility or performance benchmark is claimed for that release.
