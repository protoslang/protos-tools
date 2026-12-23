# Protos Tools

Protos Tools is a collection of standalone applications written in
[Protos](https://github.com/protoslang/protos). Its purpose is to
demonstrate and use Protos as a general-purpose application development
platform, by building ordinary, independently developed applications on top of
the public Protos language and Standard Library.

> **Status:** ProtosEdit 0.4.1 — vertical Shift selection, Ctrl+Z/Ctrl+Y and a corrected package lock.

> **Known runtime limitation:** opening or editing a document with a very long
> single line is slow. With a single-line 1 MiB file on Native 0.4.333-SNAPSHOT,
> opening takes about one minute and some later actions 44 to 52 seconds. PTY
> scenario 29 exceeds its 60-second limit in some runs, and the forced
> termination leaves the terminal unrestored.
> [PERF081](https://github.com/protoslang/protos/issues/1531) tracks the upstream
> correction. Full Native PTY acceptance: 66/67, with no skipped scenarios. The
> owner approved publication; `make check-all` did not pass.

## Related projects

- [Protos language repository](https://github.com/protoslang/protos)
- [Protos project documentation](https://github.com/protoslang/protos-project-docs)
- [Protos Issue #1462](https://github.com/protoslang/protos/issues/1462)
- [Protos Issue #1465](https://github.com/protoslang/protos/issues/1465)

## Application roadmap

| Application | Description | Status |
| --- | --- | --- |
| ProtosEdit | Multi-document terminal source and text editor | 0.4.1 — vertical Shift selection and Ctrl+Z/Ctrl+Y; 66/67 Native PTY; known limitation |
| File Manager | Dual-pane terminal file manager inspired by Midnight Commander | Proposed |
| Viewer | Standalone text and binary file viewer | Proposed |

"Planned" means the application is intended but its implementation is not yet
authorized. "Proposed" means the application is under consideration and has no
approved implementation contract.

## Architecture

The two repositories have distinct responsibilities:

- **Protos** provides the runtime, the language, the Standard Library and the
  intrinsic development tools.
- **Protos Tools** provides independent applications that consume public Protos
  interfaces.

This boundary is strict:

- Protos has no dependency on Protos Tools.
- Applications have no privileged access to runtime internals.
- Applications do not duplicate Standard Library facilities; missing
  capabilities are addressed in the Protos repository.
- Applications have an independent development and release lifecycle.
- The selected Editor uses ordinary Protos package execution.
- Initial Editor distribution is an independently versioned source package
  with matching manifest and lockfile and an identified compatible Protos
  distribution.
- A global installer, dedicated launcher or package registry is not required
  by the selected Editor architecture.

Each application lives in its own package directory under `applications/`.
Currently only `applications/editor/` exists. Directories for other
applications are created only when they contain real implementation content.

## Development

All application functionality is implemented in Protos, using only documented
public Protos contracts. Repository-local rules for contributors and coding
agents are defined in [AGENTS.md](AGENTS.md).

Editor development and validation using a compatible Native distribution:

```sh
make setup
make test
make test-observer
make acceptance
```

For complete integrated Native validation, including Wayland:

```sh
make check-all WAYLAND_SOCKET=/path/to/test-socket WAYLAND_SEAT=seat0
```

The default launcher is `$HOME/.local/bin/protos` (an installed Native
Protos distribution). Override it with `PROTOS=/absolute/path/to/native/protos`.
Results stay under `results/local/validation/`. A Wayland compositor supporting ext_data_control_manager_v1
is required for complete acceptance. An existing desktop session
may be used with the user's consent; the test changes its clipboard. The Makefile does not install Protos
or certify the supplied launcher's runtime type. `make acceptance ONLY=09-save-as`
selects a focal scenario; `make check-all` always selects all scenarios.

## Reusable terminal widgets

ProtosEdit consumes the public reusable terminal widgets delivered by
[I215](https://github.com/protoslang/protos/issues/1533).
The application uses FileChooser for Open and Save As, including its
ListBox and Unicode TextBox, together with menu separators and the
updated modern desktop presentation.

See the [FileChooser tutorial](applications/editor/tutorials/06-file-chooser.md)
and [TOOL021](https://github.com/protoslang/protos/issues/1537).

[TOOL022](https://github.com/protoslang/protos/issues/1547) adopts the
public I216 contracts: the managed Screen cursor with three caret
preferences, Insert/Overwrite editing in rich EditorViews, rich single-line
TextBox prompts with a per-document committed search history, chooser
location metadata, timed chooser activation through the independent
`--allow-timing` grant and recoverable Save As collisions. With LIB036 it
adds vertical Shift selection and Ctrl+Z/Ctrl+Y. It requires
Protos 0.4.329-SNAPSHOT at `737025976d3955ed5724f87769e3e4ee2033785e` or
later. The PERF081 long-line limitation remains open.

## Selected Editor execution model

The Editor distribution and launch model is recorded in
[D294-C1-R5-R1](https://github.com/protoslang/protos-project-docs/blob/8819859b136548e0b4b777b448205d8548b72818/docs/project/decisions/tooling/D294_C1_R5_R1_STANDALONE_EDITOR_DISTRIBUTION_SELECTED_2026_12_12.md).

The selected execution entry is `protos run Main`, from the application's
own package root. Runtime options precede the entry and application
arguments follow it. All required host capabilities must be granted
explicitly through supported public mechanisms.

Launch ProtosEdit from the repository root:

    bin/pedit
    bin/pedit README.md
    bin/pedit --mouse=none README.md
    bin/pedit --mouse=buttons README.md
    bin/pedit --caret=bar README.md
    bin/pedit --help

The launcher grants Filesystem access to one physical root, Entropy,
the independent Timing used for chooser double clicks, cooperative
interruption and the terminal libraries, all before `Main`. It passes the
same root after `Main` as `--location-root`, display metadata that grants
nothing. Clipboard access follows the existing WAYLAND_DISPLAY policy.

Add the repository's bin directory to PATH to use pedit from any
working directory.

Installation, launch commands, authority, limits and validation are
documented in [applications/editor/README.md](applications/editor/README.md).
The initially compatible Protos revision is
`4895fea9d5c79114f4c595ff836b1f9db797d7d3`.

## Project status

The multi-document desktop delivery is tracked by
[TOOL020](https://github.com/protoslang/protos/issues/1514). The
initial single-document release was tracked by
[TOOL019](https://github.com/protoslang/protos/issues/1465). Its
upstream prerequisites ([D294](https://github.com/protoslang/protos/issues/1462),
[D296](https://github.com/protoslang/protos/issues/1487) and
[D297](https://github.com/protoslang/protos/issues/1488)) are delivered
in the compatible Protos revision above.

The maintainer observed 136/136 Native Protos tests on Protos
0.4.287-SNAPSHOT at `a5e9e157f73d519949a0bbfe4d4f9139e90ce033`,
38/38 libvterm observer tests, six successful historical replays and six
successful live corrective focal scenarios. The subsequent full Native PTY
run recorded 31 PASS, one FAIL (33, expected `Ra`, observed `QRa`), and one
NOT RUN (26, no dedicated Wayland compositor). These were intermediate results, superseded by final integrated validation.
The repository's automated checks are hygiene and static
structure checks only; they are not application tests.

The external harness uses Python standard-library ctypes in
`applications/editor/acceptance/.venv` and separately provisioned system libvterm 0.3.x, Linux
SONAME `libvterm.so.0`, never in the Editor distribution. The comment-only
requirements file removes former Python dependencies when synchronized.
Reconstructed row transitions, raw PTY
evidence, exact file bytes, exit status and termios restoration are separate
assertions. Incremental logs include progress and latest/failure screens;
the observer covers known Editor output, not full xterm compatibility.
Focal selection excludes scenarios as `SKIPPED`; selected `NOT RUN` or
`FAIL`, and empty selections, fail the run. See the
[acceptance guide](applications/editor/acceptance/README.md) for details.
It also documents the optional `replay_terminal_evidence.py --evidence`
command. Historical replay reconstructs captured screens without launching
Protos and cannot establish successful live PTY acceptance.

The File Manager and Viewer remain proposals, not approved implementation
contracts.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and
[AGENTS.md](AGENTS.md) before proposing changes, and discuss substantial
changes before starting implementation.

## License

Protos Tools is licensed under the Adaptive Public License 1.0
(APL-1.0), an OSI-approved open-source license.

The complete repository-specific license, including its selected
adaptive terms, is available in [LICENSE.TXT](LICENSE.TXT).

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
