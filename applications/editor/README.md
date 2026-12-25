# ProtosEdit

A standalone terminal text and source editor written entirely in Protos.

> **Status:** ProtosEdit 0.4.1 — vertical Shift selection, Ctrl+Z/Ctrl+Y and a corrected package lock.

> **Known runtime limitation:** opening or editing a document with a very long
> single line is slow. With a single-line 1 MiB file on Native 0.4.333-SNAPSHOT,
> opening takes about one minute and some later actions 44 to 52 seconds. PTY
> scenario 29 exceeds its 60-second limit in some runs, and the forced
> termination leaves the terminal unrestored.
> [PERF081](https://github.com/protoslang/protos/issues/1531) tracks the upstream
> correction. Full Native PTY acceptance: 66/67, with no skipped scenarios. The
> owner approved publication; `make check-all` did not pass.

## What it is

The desktop edits multiple UTF-8 documents, each up to 1 MiB,
inside one terminal Screen. Each document owns an Editor model, an EditorView,
a Window, its path and publication baseline, undo history, selection, mark,
search and viewport. The application shares one internal clipboard and retains
publication cleanup diagnostics across document lifetimes.

The permanent File, Edit, Search, View, Window and Help menus operate on the
same document collection in horizontal tabs, vertical tabs or internal windows.
The modern public desktop provides scrollbars, mouse input, keyboard navigation,
modal prompts, extended colors and adaptive layout. No private renderer or
alternate model is used.

It is an ordinary Protos package, started with `protos run Main` from this
directory, using documented public contracts:

| Contract | Used for |
| --- | --- |
| `std:ui/editor` | Editor, EditorView, grapheme selection, history and bounds |
| `std:ui/terminal` (`desktopOn`) | Desktop composition, focus, layout, scrolling and input |
| `std:ui` | Window, MenuBar, Menu, MenuItem, Separator, FileChooser, ListBox, TextBox and modal widgets |
| `std:terminal/screen` | The single owned terminal Screen |
| `std:text/graphemes` | Grapheme boundaries for search and captions |
| `std:io/files`, `std:io/paths` | Metadata, bounded reads, safe publication |
| `std:clipboard` | Optional Wayland System Copy/Paste |
| `Encoding.UTF8` | Exact UTF-8 decoding and encoding |

There is no application Java or native code, installer or privileged runtime
path. `bin/pedit` is an ordinary shell entry point. The package contains
`package.toml`, `protos.lock`, `LICENSE.TXT`, `Main/`, `Application/`,
`tests.toml`, `tests/`, `acceptance/`, `tutorials/` and `examples/`.

## Compatible runtime

The desktop requires a Native Protos build implementing the
public terminal desktop, EditorView, input and extended color contracts
(I212,
[I213](https://github.com/protoslang/protos/issues/1513),
[I214](https://github.com/protoslang/protos/issues/1523)) and the
existing safe publication and cooperative interruption contracts.
The reusable widgets and updated modern appearance require
[I215](https://github.com/protoslang/protos/issues/1533).
Current validation uses Protos Native 0.4.333-SNAPSHOT at product revision
`9008e3af1dfd2ef2c46e8b5b6d0448a42ba8674a`. I215 was integrated at product revision
`cea1864f6fe074290f05809a879826ac1cd8c483`.

Managed cursor publication, Insert/Overwrite editing, rich single-line
fields, chooser location metadata and timed chooser activation require
I216. Vertical Shift selection and the Ctrl+Z/Ctrl+Y accelerators require
LIB036. The minimum compatible implementation is Protos 0.4.329-SNAPSHOT at
product revision `737025976d3955ed5724f87769e3e4ee2033785e`. Earlier runtimes
lack these public contracts and cannot run the current sources.

The preceding 0.2.0 release used Native 0.4.295-SNAPSHOT. Its exact
installed product revision was not captured. PERF081 tracks the known
long-line performance limitation independently. Neither a version string
nor the manifest language level is a runtime capability certificate.

The initial 0.1.0 release's historical compatibility and validation identities
are recorded below; they do not establish desktop compatibility.

## Installation

There is no installer. Obtain this source tree (for example by cloning
[protoslang/protos-tools](https://github.com/protoslang/protos-tools))
and use `bin/pedit` from the repository root. The default Native
runtime is `$HOME/.local/bin/protos`; override it with PROTOS.

## Running

From the repository root:

    bin/pedit
    bin/pedit README.md
    bin/pedit --mouse=none README.md
    bin/pedit --mouse=buttons README.md
    bin/pedit --caret=blinkingBar README.md
    bin/pedit --help

For use from any directory, add the repository's bin directory to PATH.

The script grants access to the requested document's parent directory,
or the current directory when no document is supplied. It requests
reinforced Filesystem access, Entropy, the independent monotonic Timing
used for chooser double-click activation and the required terminal
libraries. It passes the same physical root after `Main` as
`--location-root`, so the file chooser can show absolute locations; that
argument is display metadata and grants nothing. Directory and file names
ending in newline characters are preserved exactly.

The launcher asserts the ordinary-access profile on behalf of its
operator. Use it only when the conditions described under Safe saving
are satisfied.

When WAYLAND_DISPLAY is set, the host script supplies the session socket
and seat0 explicitly. The application itself does not discover clipboard
authority from the environment.

### Direct execution

Every command below runs from `applications/editor`. Host options precede
`Main`; Editor arguments follow it.

`protos run` without any capability option grants the program Filesystem
over the current directory, Network, Resolver, Entropy, Clock, Timing and
execution of other programs (Protos 0.4.357 and later). `--restricted`
suppresses these defaults, and so does any explicit `--allow-filesystem`,
`--allow-entropy` or `--allow-timing`. `--allow-library` and
`--cooperative-interrupt` do not. Protos releases before 0.4.357 have no
defaults and reject `--restricted`; omit it there. Neither the defaults nor
`--restricted` is an operating-system sandbox.

Help needs no grant:

```sh
protos run Main --help
```

In-memory editing (Native):

```sh
protos run \
    --restricted \
    --cooperative-interrupt \
    --allow-library ncursesw=libncursesw.so.6 \
    --allow-library libc=libc.so.6 \
    Main
```

Editing with saving (Native):

```sh
protos run \
    --cooperative-interrupt \
    --allow-library ncursesw=libncursesw.so.6 \
    --allow-library libc=libc.so.6 \
    --allow-filesystem=/path/to/authorized-directory \
    --filesystem-mode=reinforced \
    --assure-filesystem-ordinary-access-profile \
    --allow-entropy \
    Main example.protos
```

`example.protos` is relative to the authorized directory, not to the
current directory.

Optional host grant, before `Main`: `--allow-timing` supplies the monotonic
samples the desktop needs to recognise a chooser double click (400 ms).
Without it every click is a single click; keyboard operation is unchanged.
Optional display metadata, after `Main`:
`--location-root=/path/to/authorized-directory` shows absolute locations in
the chooser. It must be the absolute path you granted; it is never checked
against, and never extends, the Filesystem grant.

Optional clipboard: add these arguments after `Main`:

```text
--clipboard-socket=/path/to/wayland-socket
--clipboard-seat=seat0
```

The `libc` library grant alone does not select a clipboard; System Copy and
System Paste exist only when both arguments are given and the Clipboard
opens. If it was requested and cannot be opened, the Editor stops with an
error (after restoring the terminal); it never continues silently without it.

### Arguments

```text
Main [--mouse=drag|buttons|none] [--caret=barUnderline|bar|blinkingBar]
     [--location-root=<absolute path>]
     [--clipboard-socket=<path> --clipboard-seat=<name>] [--] [relative-file]
Main --help
```

- At most one initial file; open other documents from File / Open inside the
  same authorized root. The initial file is a nonempty portable relative path: no absolute path,
  `.` or `..` component, backslash, colon (drive or UNC syntax) or empty
  component. It is never trimmed or normalized.
- `--mouse=drag` (default) selects drag reports and desktop keys; `buttons`
  selects button reports and basic keys; `none` selects keyboard-only basic
  input. Profiles are explicit, not automatic downgrades. All commands are
  reachable without function keys or mouse input.
- `--caret=barUnderline` (default) requests a steady native bar caret with
  a best-effort underline; `bar` a steady bar; `blinkingBar` a blinking
  bar. Overwrite always uses a steady block. Without native shapes the
  Screen hides the terminal cursor and reverses the target cell instead;
  the bar preferences are then indistinguishable. The application never
  draws a caret itself.
- `--location-root=<path>` is caller-asserted display metadata: an absolute
  path beginning with `/`, without NUL, at most 1 MiB of UTF-8. It is kept
  exactly (no trimming or normalization) and ignored without a Filesystem
  grant.
- `--` ends the options.
- Unknown and repeated options are rejected. Socket and seat go together;
  the socket is 1 to 107 UTF-8 octets without NUL; the seat is nonempty.
- Invalid arguments print a diagnostic on standard error and the run fails
  ordinarily (status 1) before any terminal is acquired.
- Host options written after `Main` (for example `--allow-entropy` or
  `--allow-timing`) are ordinary Editor arguments: they grant nothing and
  are rejected as unknown.

## Insert, Overwrite and the caret

Document editors start in Insert mode. **Insert** toggles Overwrite when the
terminal reports the key (desktop editing keys are requested but optional).
Overwrite replaces the grapheme under the caret, never a line terminator,
and never the following grapheme when the typed text joins the previous
one. A selection is always replaced as a whole. Enter, Tab and explicit
Paste always insert. Each document window keeps its own mode; switching
documents does not change it. Multiline editors show `INS` or `OVR`;
single-line fields show their mode only through the caret shape.

The desktop computes a logical cursor descriptor (row, column, style) or
none; the application publishes it once per frame and the Screen alone
turns it into terminal output. A menu, unfit geometry, an incompatible
pointer capture or a passive overlay such as a confirmation presents no
cursor. An interactive overlay may own its own cursor: a focused rich
TextBox in a prompt or the file chooser shows its caret while the covered
document editor contributes none. Terminals with native cursor shapes
receive a positioned, visible cursor and a shape request; otherwise the
cursor stays hidden and the target cell is shown in reverse video. Native
underline is optional and never imitated. Quit, error and Ctrl+C request
normal cursor visibility again. What a particular terminal, for example
Konsole, actually draws is a separate visual acceptance, not something the
Editor or its automated tests establish.

## Commands and desktop layout

Press **Escape** (or **F10** when available) to open the permanent menu. Use
arrows, Enter, Escape/Left to return to the parent or dismiss, or the available
ASCII menu mnemonics. With mouse input, click headings and entries. Disabled
entries use the modern disabled rendition and do not activate.
Selected headings and entries use distinct complete styles. Available
mnemonics are accentuated. Noninteractive horizontal separators group
related commands and are skipped during navigation. The menu remains usable when
it must collapse to a single Menu entry.

| Menu | Commands |
| --- | --- |
| File | New, Open..., Save, Save As..., Reload, Close, Quit |
| Edit | Undo, Redo, Toggle mark, Copy, Cut, Paste, System Copy, System Paste |
| Search | Find..., Find next, Replace..., Go to line... |
| View | Horizontal tabs, Vertical tabs, Resize sidebar, Scroll vertically, Scroll horizontally, Return to editing |
| Window | Next, Previous, Windows, Tile horizontally, Tile vertically, Tile grid, Cascade, Maximize, Restore, Move with arrows, Resize with arrows |
| Help | About ProtosEdit |

With desktop keys, F1 opens About, F2 saves, F3 opens a file, F6 cycles
membership and F10 opens the menu. The menu provides the same actions without
function keys. In every keyboard profile Ctrl+Z undoes and Ctrl+Y redoes in the
active document; while a prompt, dialog or menu is open they do not reach it.
Ctrl+Z therefore does not suspend the Editor while it runs. Shift with the
arrows, Home, End, Page Up or Page Down extends the selection when the terminal
reports those keys; some terminals keep Shift+Page Up/Down for their own
scrollback. New adds an untitled document. Open activates an already open
exact portable path or adds a new document; it does not replace the active
one. Close removes only the chosen document. Closing the last document leaves
the permanent menu available. A tab close control can target an inactive
document without activating it. Save As refuses another open exact path.

View switches tabs between horizontal and vertical orientation. Drag the
vertical separator with the left button, or use Resize sidebar and Left/Right
(or Home/End). Release or Enter confirms; Escape cancels. Window switches to
internal windows; tile or cascade arrangements preserve membership. Drag a
window's title to move it, or its visible bottom-right resize grip to resize it; keyboard Move with
arrows and Resize with arrows provide equivalent adjustment. Enter confirms,
Escape cancels. Maximize and Restore preserve the underlying arrangement.

Each document retains its own scroll position. Wheel and scrollbar interaction
scroll independently of the caret; a caret-changing edit or navigation reveals
it again. The horizontal range covers the widest currently visible logical
line plus one editable end cell, not a document-wide maximum. For keyboard
scrolling, use the View scroll commands, arrows, Page Up/Down, Home/End and
Escape or Tab to return to editing. Tab in editor content inserts HT. In drag
mode, press and drag to select text; the explicit mark also extends selection
with navigation. Tab and window overflow and small-terminal layouts adapt
without discarding documents or layout preferences.

## File selection and directory navigation

File / Open... and File / Save As... use the public compound FileChooser.
It contains the current Location, an Up button, a Files ListBox, a
single-line Unicode Name TextBox, a diagnostic area and ordinary action
and Cancel buttons.

Without location metadata, Location shows the directory relative to the
explicitly authorized Filesystem root, with `.` for the root itself,
followed by `(absolute unavailable)`, for example `. (absolute
unavailable)` or `examples (absolute unavailable)`. The Editor never
presents `/` or any other invented absolute path for the root. With
`--location-root` (always supplied by `bin/pedit`) Location shows the
caller-supplied absolute path of the current directory verbatim. When it
does not fit, Location shows `~` followed by the longest fitting end of the
path, so the current directory name stays visible. When a directory name cannot be shown honestly as a
Linux path, or the result would exceed 1 MiB, the absolute location is
reported as unavailable rather than truncated or fabricated. Location is presentation only: opening,
listing and publishing always use the granted portable path.

Open starts in the directory of the active document, or at the root for an
untitled document or an empty desktop, with an empty Name. Save As starts in
the directory of the document being saved, with its exact file name in
Name; untitled documents start at the root with an empty Name.

- Type an exact relative filename in Name and press Enter to submit it.
- Type a relative directory name followed by one `/` and press Enter
  to navigate into that directory.
- Select an eligible directory or regular file in Files to copy its
  exact name into Name. Directories include the trailing navigation marker.
- Activate an eligible list entry with Enter, a double click within 400 ms
  (requires the host `--allow-timing` grant), or the action button.
- Up navigates to the parent directory and is disabled at the root.
- Escape, Cancel and the visible title close control cancel the chooser.

Name receives initial focus. Tab traverses the eligible controls.
Arrow keys navigate the focused list; Home and End are available with
desktop keys. Directory navigation restores focus to Name.

The application obtains directory observations through its explicitly
granted Filesystem. Listings are bounded to 4096 entries and 1 MiB of
aggregate UTF-8 entry names. Unavailable or oversized observations
are not silently truncated. A failed navigation retains the previous
admitted location and listing and reports a diagnostic.

Symbolic links, other unsupported entry kinds and nonportable names
cannot be activated through the list. The listing is not authority:
the application checks the actual requested path independently before
opening or publishing.

Absolute paths, empty path components, `.` and `..`, backslash,
colon and NUL are rejected. Names are never trimmed, normalized,
shell-expanded or interpreted as escaped captions. A single trailing
slash is a navigation marker, not a filename component.

Open of an already open exact path activates its existing document.
A missing file may create a named in-memory document; it does not
publish anything until Save. Save As initially proposes the document's
file name in its own directory, or an empty Name for an untitled document.
Publication remains exclusive: an existing destination is never replaced.
When the destination already exists, or is open in another document, the
chooser stays open with the same directory, listing, Name and selection and
shows why nothing was saved. Correct the Name and press Enter to retry
explicitly, or cancel. Nothing is retried automatically. If Filesystem or
Entropy authority is no longer available when Save As is accepted, the
chooser closes with `Cancelled: required authority unavailable` and nothing
is published; a missing grant never keeps the dialog as a correctable
refusal. A publication that committed stays committed even if completion or
cleanup then reports a diagnostic; a cancelled publication or uncertain
cleanup ends the request instead of offering a retry. A Save As that
continues a Close, Reload or Quit keeps that continuation through the
correction, and is cancelled if the document text changes meanwhile.

See the [FileChooser tutorial](tutorials/06-file-chooser.md) for a
complete keyboard and mouse walkthrough.

## Unsaved changes and modal input

A dirty Close or Reload asks **Save / Discard / Cancel** when saving is
available; otherwise only **Cancel / Discard**. Escape cancels. Save of an
untitled document opens the Save As chooser. Prompts bind the exact target document;
Find, Go to line and Replace show real buttons (Find / Go To / Replace,
Replace All, and Cancel) usable with the keyboard and the mouse; Enter
activates the default action or the focused button, Escape cancels, and
Tab and Shift+Tab move between fields and buttons. Their fields are rich
single-line fields with selection, Undo and Redo. A value
containing a line break or exceeding 1 MiB is refused when confirmed and
stays in the field for correction. Find and Replace offer the document's
committed search history: Down opens it, Enter recalls an entry without
confirming the prompt, Escape closes it unchanged and Tab closes it and
moves on. Only confirmed, nonempty searches are recorded, at most 128
entries and 4 MiB per document; the history is never saved or shared. An unfit overlay remains
exclusive: background keys and pointer input do not activate other documents.
Resize to recover the same prompt; cancellation is available only through the
visible admitted affordance when the overlay cannot fit.

Quit collects choices for every dirty document before performing any saves or
discarding anything. Cancelling during collection keeps all documents. Approved
saves are independent; if a later save fails or is cancelled, earlier committed
publications remain and the documents stay open. Only after successful
completion of the choices does Quit leave the application. Ctrl+C is separate
cooperative interruption, never Quit or implicit Save.

The active caption has a distinct modern rendition; the
`* ` prefix identifies only a dirty document. The footer describes the active document (`Clean`, `New`, `Saved`
or `MODIFIED`) and its mark on the left, and the latest message on the
right. A diagnostic message, such as a refused save or a pending cleanup
failure, is shown in the error color (with an `Error: ` prefix under the
plain appearance); the left part is never colored. Dirty means exact text inequality
with the saved text, so Undo back to the baseline clears the dirty marker.
Each editor also shows its line and column when they fit.

## Authority

`bin/pedit` selects every grant explicitly, so it never receives the
launcher's default grants. In [direct execution](#direct-execution), add
`--restricted` unless you list a capability option. The default Filesystem
grant can open files under the current directory but cannot save them: it is
portable and carries no publication assurance.

Host options go before `Main`:

| Need | Host option |
| --- | --- |
| Terminal | `--allow-library ncursesw=libncursesw.so.6` and `--allow-library libc=libc.so.6` |
| Reading files | `--allow-filesystem=<dir>` |
| Saving files | `--allow-filesystem=<dir> --filesystem-mode=reinforced --assure-filesystem-ordinary-access-profile --allow-entropy` |
| Clipboard | `libc` grant plus the two `--clipboard-*` Editor arguments |
| Ctrl+C | `--cooperative-interrupt` |
| Chooser double click | `--allow-timing` (independent; never inferred from Clock) |

An initial file requires a Filesystem grant. Grants the Editor does not use
are harmless. Without Filesystem and Entropy, Save and Save As are shown as
unavailable; the Editor still works in memory. `--location-root` is not
authority.

## Limits

- Each document has a limit of 1,048,576 UTF-8 octets. Larger files are not
  opened. Typing, Enter, Tab, Paste and Replace that would exceed the limit
  are refused before any change with `Not changed: the document would exceed
  its 1 MiB limit`; the document, selection, history and session are kept,
  and nothing is truncated. Replacing a selection frees room for new text.
- Undo history of 128 entries and 4 MiB, kept by the editor model.
- Only regular files are opened; directories, links and other entries are
  refused. Invalid UTF-8 is refused.
- Every byte is kept exactly: byte order marks (including several U+FEFF in
  a row), CR, LF, CRLF, tabs and the presence or absence of a final line
  terminator. Text is never normalized.
- One authorized filesystem root; no regex, autosave, persisted
  desktop sessions, plugins, shared editable views or docking.

## Safe saving

Saving uses `Files.publishBytes` once per Save, which writes a private
staging file, verifies and syncs it and then publishes it in place of the
destination:

- **Save** of an opened file succeeds only if the file still holds exactly
  the bytes that were opened (or last saved). If the attempt fails and the
  file is then observed to differ, nothing has been overwritten and the
  Editor offers **Cancel**, **Reload** or **Save As**. That observation is
  made after the failed attempt, describes only that attempt and is not an
  atomic statement about its cause; if it cannot be made, the original
  failure is reported. Errors are described only by their category
  (input/output failure, I/O argument rejected, capacity exhausted, invalid
  encoding, operation cancelled).
- **Save As** and the first Save of a new file create a new entry only; an
  existing entry of any kind is never replaced.
- The document becomes clean only when publication is reported; nothing is
  retried automatically.
- If cleanup of a staging entry fails, the Editor keeps the exact error and
  the staging path and reports whether the file was published. It never
  deletes the staging entry itself. Every such failure is kept (a later
  successful save, New, Open or Reload does not clear them), a warning stays
  on screen, and on exit all of them are printed on standard error. The run
  then fails with the first one, also after Ctrl+C: a retained cleanup
  failure is never reported as a plain interruption (130).

This is not a compare-and-swap operation, does not exclude every concurrent
writer and does not promise that the new name survives power loss.

The initial safe saving support uses the authorized reinforced Linux
provider. Portable mode, or reinforced mode without assurance, rejects
saving; portable saving is not supported.

`--assure-filesystem-ordinary-access-profile` is the **host's assertion**
about the authorized directory. Protos does not detect or certify it. Give
it only when the directory has an ordinary POSIX access profile, no relevant
ACL, default ACL, security labels or unknown restrictions, stable access
metadata, and when no other writer disturbs the staging entry or the parent
directory binding while the Editor saves.

## Clipboard

The internal clipboard (Copy, Cut, Paste) is shared by all documents and needs
no authority. System Copy
and System Paste use a Wayland compositor's CLIPBOARD selection through the
socket and seat you name; nothing is detected from the environment. System
Paste distinguishes "no selection" from an empty selection, and a clipboard
error is reported, never replaced by the internal clipboard. The Clipboard is
served between terminal polls; it is not served while a save is in progress.

## Interruption

With `--cooperative-interrupt`, Ctrl+C (or SIGINT) cancels the Editor while
it waits for input: the terminal is restored, unsaved changes are
abandoned (Ctrl+C is not Quit and never saves) and the launcher exits with
status 130, unless a retained publication cleanup failure exists, which
prevails (status 1). A save already in progress is observed to its end. Forced
termination (for example SIGKILL) cannot restore the terminal.

## Validation

Validation is exclusively Native. From the repository root:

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

The maintainer observed 136/136 Native Protos tests on Protos
0.4.287-SNAPSHOT at `a5e9e157f73d519949a0bbfe4d4f9139e90ce033`,
38/38 libvterm observer tests, six successful historical replays and six
successful live corrective focal scenarios. The subsequent full Native PTY
run recorded 31 PASS, one FAIL (33, expected `Ra`, observed `QRa`), and one
NOT RUN (26, no dedicated Wayland compositor). Scenario 33 also failed through
the Native-only Makefile. It sent Q and immediately restored geometry without
acknowledging dispatch of the ignored event. Diagnostic holds of 0.25, 1 and
2 seconds after Q all passed, but fixed holds cannot deterministically
acknowledge event dispatch while unfit.

Live scenario 33 now verifies the 1x3 clipped refusal, restored editor,
subsequent R insertion, Save and exact `Ra` bytes. Scenario 32 verifies the
1x80 refusal, restored confirmation, explicit cancellation and subsequent
Quit/Discard with original bytes retained. Both keep normal exit and terminal
restoration assertions; neither claims consumption of ignored input.
Two new deterministic Presentation tests dispatch Q or Enter while fixture
geometry remains unfit, then verify recovery. They check document text,
selection, revision, dirty state, Undo and absence of publication as
appropriate. The Protos inventory is now 138 tests, retaining the existing
136; observer tests remain 38 and PTY scenarios remain 33.

The corrected scenarios and additional tests were subsequently validated for
the initial release. The desktop branch adds eight PTY scenarios and new
observer and multidocument application tests. See the acceptance guide for
current acceptance evidence.

See [acceptance/README.md](acceptance/README.md) for the scenarios.
The external uv environment uses only Python standard-library modules plus
separately provisioned system libvterm 0.3.x (`libvterm.so.0` on Linux).
The comment-only requirements file removes the former Python dependencies
when synchronized. The shared library does not belong in the Editor
distribution. Missing/incompatible libraries make selected interactive
scenarios NOT RUN while plain CLI scenarios remain usable. The library
identifier is recorded in acceptance evidence.
The observer reconstructs known terminal output and
does not claim full xterm emulation. Visible row transitions, raw PTY bytes,
filesystem effects, exit status and termios restoration remain separate
evidence. Incremental logs include `progress.log`, `screen.txt` and
`failure-screen.txt`. Focal runs require at least one selection and all
selected scenarios to pass; exclusions are `SKIPPED`, missing prerequisites
are `NOT RUN` and fail selected runs. Use only uv, without global pip,
system-wide Python installation, sudo or manual virtual environment activation.
The acceptance guide also documents historical replay with
`replay_terminal_evidence.py --evidence`. It consumes existing raw logs,
including recorded resize boundaries, without launching Protos; a successful
replay does not constitute a successful live acceptance scenario.

## Tutorials and examples

- [Getting started](tutorials/01-getting-started.md)
- [Editing and navigation](tutorials/02-editing-and-navigation.md)
- [Saving files safely](tutorials/03-saving-files-safely.md)
- [Clipboard, interruption and restoration](tutorials/04-clipboard-and-interruption.md)
- [Multi-document desktop](tutorials/05-multi-document-desktop.md)
- [Runnable examples](examples/README.md)

## License

Adaptive Public License 1.0; see [LICENSE.TXT](LICENSE.TXT).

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
