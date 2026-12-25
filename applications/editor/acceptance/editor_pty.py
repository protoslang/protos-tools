#!/usr/bin/env python3
# THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
# ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina. ANY USE, PUBLIC
# DISPLAY, PUBLIC PERFORMANCE, REPRODUCTION OR DISTRIBUTION OF, OR PREPARATION
# OF DERIVATIVE WORKS BASED ON, THE LICENSED WORK CONSTITUTES RECIPIENT'S
# ACCEPTANCE OF THIS LICENSE AND ITS TERMS, WHETHER OR NOT SUCH RECIPIENT
# READS THE TERMS OF THE LICENSE. "LICENSED WORK" AND "RECIPIENT" ARE DEFINED
# IN THE LICENSE. A COPY OF THE LICENSE IS LOCATED IN THE TEXT FILE ENTITLED
# "LICENSE.TXT" ACCOMPANYING THE CONTENTS OF THIS FILE. IF A COPY OF THE
# LICENSE DOES NOT ACCOMPANY THIS FILE, A COPY OF THE LICENSE MAY ALSO BE
# OBTAINED AT THE FOLLOWING WEB SITE:
# https://github.com/protoslang/protos-tools
#
# Software distributed under the License is distributed on an "AS IS" basis,
# WITHOUT WARRANTY OF ANY KIND, either express or implied. See the License for
# the specific language governing rights and limitations under the License.
"""Real-PTY acceptance harness for the ProtosEdit package.

External test infrastructure only: the Editor never depends on Python.
It runs in the uv environment described in acceptance/README.md
(requirements.txt); the harness itself downloads or installs nothing.

The harness runs an explicitly supplied ``protos`` Native launcher
with ``protos ... run Main ...`` from a private copy of the package, under a
results directory inside this repository. Each interactive scenario starts
the launcher in a new session whose controlling terminal is a fresh
pseudoterminal of known geometry. A minimal Python bootstrap acquires the
inherited slave as controlling terminal with ``TIOCSCTTY`` and replaces
itself with the launcher through ``os.execvp``. Standard streams are
separate pipes; they never stand in for the terminal.

The child always runs with an explicit terminal type (``--term``, default
``xterm-256color``) and a UTF-8 locale, never the harness's accidental
TERM. Key sequences are taken from that type's terminfo entry through the
standard ``curses`` module; if the entry is unavailable every interactive
scenario is reported NOT RUN.

Evidence is kept distinct:

* Visible state: a persistent libvterm screen, with explicit predicate transitions.
* Raw PTY bytes: independent, incremental diagnostic and lifecycle evidence.
* Effects: file contents checked from the host after the process ended.
* Process result: exit status.
* Terminal restoration: termios attributes before and after.
* Managed cursor: the physical cursor cell observed by libvterm, kept
  distinct from emitted cursor-shape requests (DECSCUSR) in the raw PTY
  bytes, which show what was requested, not what a real terminal drew.

Timeouts only detect hangs. Short pauses after Escape are transport (so the
terminal library sees a lone Escape), never proof that an action finished.
Every scenario runs; failures accumulate; a scenario that cannot run is
reported NOT RUN, never PASS. Logs are kept for every outcome, including
timeouts and forced termination.

Cancellation races before and after publication commit are covered by the
deterministic consumer tests in tests/PersistenceTest.protos; this harness
cannot inject a provider race and does not claim to.
"""

import argparse
import curses
import errno
import fcntl
import json
import os
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import time

from terminal_observation import TerminalObservation, LIBRARY_IDENTIFIER, LIBRARY_PROBLEM

PASS = "PASS"
FAIL = "FAIL"
NOT_RUN = "NOT RUN"
SKIPPED = "SKIPPED"

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPOSITORY = os.path.dirname(os.path.dirname(PACKAGE))
LIMIT = 1048576

BOOTSTRAP = (
    "import fcntl, os, sys, termios\n"
    "fd = int(sys.argv[1])\n"
    "fcntl.ioctl(fd, termios.TIOCSCTTY, 0)\n"
    "os.close(fd)\n"
    "os.execvp(sys.argv[2], sys.argv[2:])\n"
)

MENU_COMMANDS = {
    "File": (
        ("new", "New"),
        ("open", "Open..."),
        ("save", "Save"),
        ("saveAs", "Save As..."),
        ("reload", "Reload"),
        ("close", "Close"),
        ("quit", "Quit"),
    ),
    "Edit": (
        ("undo", "Undo"),
        ("redo", "Redo"),
        ("mark", "Toggle mark"),
        ("copy", "Copy"),
        ("cut", "Cut"),
        ("paste", "Paste"),
        ("systemCopy", "System Copy"),
        ("systemPaste", "System Paste"),
    ),
    "View": (
        ("horizontal", "Horizontal tabs"),
        ("vertical", "Vertical tabs"),
        ("sidebar", "Resize sidebar"),
        ("scrollV", "Scroll vertically"),
        ("scrollH", "Scroll horizontally"),
        ("edit", "Return to editing"),
    ),
    "Window": (
        ("next", "Next"),
        ("previous", "Previous"),
        ("windows", "Windows"),
        ("tileHorizontal", "Tile horizontally"),
        ("tileVertical", "Tile vertically"),
        ("tileGrid", "Tile grid"),
        ("cascade", "Cascade"),
        ("maximize", "Maximize"),
        ("restore", "Restore"),
        ("move", "Move with arrows"),
        ("resize", "Resize with arrows"),
    ),
    "Search": (
        ("find", "Find..."),
        ("findNext", "Find next"),
        ("replace", "Replace..."),
        ("gotoLine", "Go to line..."),
    ),
}

MENU_HEADINGS = (
    "File", "Edit", "Search", "View", "Window", "Help"
)

# Each single-line prompt is identified by its exact button row; no
# instruction text is shown.
PROMPT_BUTTONS = {
    "Find": ["Find", "Cancel"],
    "Replace": ["Replace", "Replace All", "Cancel"],
    "Go to line": ["Go To", "Cancel"],
}
SMALL_WARNING = "! Terminal too small; enlarge it"

# The multiline EditorView may lead the status line with its INS/OVR mode
# indicator; the semantic status follows it.
MODE_INDICATOR = re.compile(r"^(?:INS|OVR)(?:\s*\|)?\s+")


def status_line(rows):
    """The last row without a leading INS/OVR mode indicator."""
    return MODE_INDICATOR.sub("", rows[-1], count=1)


STATUS_PREFIX = re.compile(
    r"^(?:Saved|New|Clean|MODIFIED) \| "
    r"(?:Mark off|MARK ON) \| "
)


# Effective rendition of the extended modern desktop under the
# acceptance terminal profile. These are observation expectations,
# not application styles or public Standard Library constants.

MENU_BACKGROUND = ("indexed", 254)
MENU_FOREGROUND = ("indexed", 235)
SELECTED_BACKGROUND = ("indexed", 24)
SELECTED_FOREGROUND = ("indexed", 231)
SELECTED_MNEMONIC = ("indexed", 222)
SELECTED_DISABLED = ("indexed", 152)
SELECTED_DISABLED_MNEMONIC = ("indexed", 186)
ACTIVE_BACKGROUND = ("indexed", 240)
ACTIVE_FOREGROUND = ("indexed", 254)
INACTIVE_TITLE_FOREGROUND = ("indexed", 146)
INACTIVE_TITLE_BACKGROUND = ("indexed", 238)
INACTIVE_TAB_FOREGROUND = ("indexed", 109)
INACTIVE_TAB_BACKGROUND = ("indexed", 234)
ACTIVE_FRAME_FOREGROUND = ("indexed", 111)
INACTIVE_FRAME_FOREGROUND = ("indexed", 66)
FRAME_BACKGROUND = ("indexed", 234)
CONTENT_BACKGROUND = ("indexed", 236)
OVERLAY_BORDER = ("indexed", 111)
BUTTON_BACKGROUND = ("indexed", 152)
BUTTON_FOREGROUND = ("indexed", 235)

PROMPT_TITLES = (
    "Open file",
    "Save As",
    "Find",
    "Replace",
    "Go to line",
)

CONFIRMATION_TITLES = (
    "Unsaved changes",
    "File changed on disk",
)


class ObservedFrame(tuple):
    """Text rows with the same observation's physical-cell attributes."""

    def __new__(cls, rows, cells):
        frame = super().__new__(cls, rows)
        frame.cells = tuple(cells)
        return frame

    def crop(self, top, bottom, left, right):
        cells = tuple(
            row[left:right]
            for row in self.cells[top:bottom]
        )
        return ObservedFrame(
            tuple(
                "".join(cell.text for cell in row)
                for row in cells
            ),
            cells,
        )


def observe_frame(observer):
    return ObservedFrame(
        observer.snapshot(),
        observer.styled_snapshot(),
    )


def styled(cell, foreground, background):
    return (
        cell.foreground == foreground
        and cell.background == background
        and not cell.reverse
    )


def desktop_bar(rows):
    return bool(rows) and all(
        label in rows[0] for label in MENU_HEADINGS
    )


def selected_heading(rows, heading):
    if not desktop_bar(rows):
        return False

    line = rows[0]

    matches = tuple(re.finditer(
        r"(?<!\S)" + re.escape(heading) + r"(?!\S)",
        line,
    ))

    if len(matches) != 1:
        return False

    match = matches[0]
    cells = rows.cells[0][match.start():match.end()]

    return bool(cells) and all(
        cell.background == SELECTED_BACKGROUND
        and cell.foreground in (
            SELECTED_FOREGROUND,
            SELECTED_MNEMONIC,
        )
        and not cell.reverse
        for cell in cells
    )


def styled_tab_face(face, foreground, background):
    """Check each glyph owner, including wide-cell custody.

    A continuation has no independent text or rendition
    requirement. Its preceding glyph owns both cells.
    """
    index = 0

    while index < len(face):
        cell = face[index]

        if cell.continuation:
            return False

        if cell.width not in (1, 2):
            return False

        if not styled(cell, foreground, background):
            return False

        if cell.width == 2:
            if index + 1 >= len(face):
                return False

            following = face[index + 1]

            if (
                not following.continuation
                or following.width != 0
                or following.text
            ):
                return False

        index += cell.width

    return True


def active_tab(rows, caption):
    if len(rows) < 3 or not desktop_bar(rows):
        return False

    cells = rows.cells[1]
    left = 0

    for right, cell in enumerate(cells):
        if cell.text != "|":
            continue

        face = cells[left:right + 1]
        text = "".join(c.text for c in face)

        if text.rstrip("|").strip() in (
                caption + " ×", caption + " x"):
            if styled_tab_face(
                    face,
                    ACTIVE_FOREGROUND,
                    ACTIVE_BACKGROUND,
            ):
                return True

        left = right + 1

    return False


def menu_region(rows):
    if len(rows) < 4 or not desktop_bar(rows):
        return ()

    headings = [
        heading for heading in MENU_HEADINGS
        if selected_heading(rows, heading)
    ]

    if len(headings) != 1:
        return ()

    # A selected heading alone is not an open menu list.
    anchor = rows[0].index(headings[0]) - 1
    cells = rows.cells[1]

    for left, cell in enumerate(cells):
        if cell.text != "┌":
            continue

        if left > anchor:
            continue

        if not styled(
                cell, MENU_FOREGROUND, MENU_BACKGROUND):
            continue

        for right in range(left + 2, len(cells)):
            if cells[right].text != "┐":
                continue

            top = cells[left:right + 1]

            if not all(
                styled(c, MENU_FOREGROUND, MENU_BACKGROUND)
                for c in top
            ):
                continue

            if not all(
                c.text == "─" for c in top[1:-1]
            ):
                continue

            # A menu box shifted left must remain bounded by the
            # same terminal's right edge.
            if left != anchor and right != len(cells) - 1:
                continue

            for bottom in range(2, len(rows) - 1):
                line = rows.cells[bottom]

                if (
                    line[left].text == "└"
                    and line[right].text == "┘"
                    and all(
                        styled(
                            c,
                            MENU_FOREGROUND,
                            MENU_BACKGROUND,
                        )
                        for c in line[left:right + 1]
                    )
                    and all(
                        c.text == "─"
                        for c in line[left + 1:right]
                    )
                ):
                    return rows.crop(
                        1, bottom + 1, left, right + 1
                    )

    return ()


# Declared application menu mnemonics. The modern renderer
# may display these as textual hints when accentuation is
# unavailable, including for disabled entries.
MENU_MNEMONICS = {
    "New": "n",
    "Open...": "o",
    "Save": "s",
    "Save As...": "a",
    "Reload": "r",
    "Close": "c",
    "Quit": "q",
    "Undo": "u",
    "Redo": "r",
    "Toggle mark": "m",
    "Copy": "c",
    "Cut": "t",
    "Paste": "p",
    "Find...": "f",
    "Find next": "n",
    "Replace...": "r",
    "Go to line...": "g",
    "Horizontal tabs": "h",
    "Vertical tabs": "v",
    "Resize sidebar": "r",
    "Next": "n",
    "Previous": "p",
    "Windows": "w",
    "Cascade": "c",
}


def selected_entry(rows, label, available=None):
    region = menu_region(rows)

    if not region:
        return False

    mnemonic = MENU_MNEMONICS.get(label)
    hint = ""

    if mnemonic is not None:
        hint = (
            r"(?:\s+\("
            + re.escape(mnemonic)
            + r"\))?"
        )

    pattern = re.compile(
        r"^\s*"
        + re.escape(label)
        + hint
        + r"(?:\s+(?:F[0-9]+|Ctrl\+[A-Z]))?\s*$"
    )

    for line in region.cells[1:-1]:
        if line[0].text != "│" or line[-1].text != "│":
            continue

        face = line[1:-1]
        text = "".join(cell.text for cell in face)

        if not pattern.fullmatch(text):
            continue

        if not all(
            cell.background == SELECTED_BACKGROUND
            and not cell.reverse
            for cell in face
        ):
            continue

        foregrounds = {
            cell.foreground
            for cell in face
            if cell.text.strip()
        }

        enabled = (
            bool(foregrounds)
            and foregrounds <= {
                SELECTED_FOREGROUND,
                SELECTED_MNEMONIC,
            }
        )

        mnemonic_column = -1
        if mnemonic is not None:
            mnemonic_column = (
                len(text) - len(text.lstrip())
                + label.lower().index(mnemonic)
            )

        disabled = (
            SELECTED_DISABLED in foregrounds
            and all(
                cell.foreground == SELECTED_DISABLED
                or (
                    index == mnemonic_column
                    and cell.foreground
                    == SELECTED_DISABLED_MNEMONIC
                )
                for index, cell in enumerate(face)
                if cell.text.strip()
            )
        )

        if available is None:
            return enabled or disabled

        return enabled if available else disabled

    return False


def overlay_region(rows, title):
    if not desktop_bar(rows):
        return ()

    # A tall overlay may start right below the menu bar.
    for top in range(1, len(rows) - 2):
        line = rows.cells[top]

        for left, cell in enumerate(line):
            if cell.text != "┌":
                continue

            if not styled(
                cell, OVERLAY_BORDER, CONTENT_BACKGROUND
            ):
                continue

            for right in range(left + 3, len(line)):
                if line[right].text != "┐":
                    continue

                band = line[left + 1:right]

                if not all(
                    styled(
                        c, ACTIVE_FOREGROUND, ACTIVE_BACKGROUND
                    )
                    for c in band
                ):
                    continue

                text = "".join(c.text for c in band).strip()

                if not re.fullmatch(
                    re.escape(title) + r"\s+[×x]", text
                ):
                    continue

                for bottom in range(top + 1, len(rows) - 1):
                    edge = rows.cells[bottom]

                    if (
                        edge[left].text == "└"
                        and edge[right].text == "┘"
                        and all(
                            styled(
                                c,
                                OVERLAY_BORDER,
                                CONTENT_BACKGROUND,
                            )
                            for c in edge[left:right + 1]
                        )
                        and all(
                            c.text == "─"
                            for c in edge[left + 1:right]
                        )
                    ):
                        return rows.crop(
                            top, bottom + 1,
                            left, right + 1,
                        )

    return ()


def button_labels(rows):
    if not rows:
        return []

    valid = {
        "Save As", "Save", "Discard",
        "Cancel", "Reload", "Open", "OK",
        "Find", "Replace", "Replace All", "Go To",
    }

    for line in rows.cells:
        labels = []
        current = []

        def flush():
            if current:
                label = "".join(current).strip()

                if label in valid:
                    labels.append(label)

                current.clear()

        for cell in line:
            button = (
                styled(
                    cell,
                    BUTTON_FOREGROUND,
                    BUTTON_BACKGROUND,
                )
                or styled(
                    cell,
                    SELECTED_FOREGROUND,
                    SELECTED_BACKGROUND,
                )
            )

            if button:
                current.append(cell.text)
            else:
                flush()

        flush()

        if labels:
            return labels

    return []


def confirmation_region(rows):
    for title in CONFIRMATION_TITLES:
        region = overlay_region(rows, title)

        if region and button_labels(region) in (
            ["Save", "Discard", "Cancel"],
            ["Cancel", "Discard"],
            ["Cancel", "Reload", "Save As"],
        ):
            return region

    return ()


def prompt_region(rows):
    for title in PROMPT_TITLES:
        region = overlay_region(rows, title)

        if not region:
            continue

        if title in ("Open file", "Save As"):
            if (
                any("Location:" in row for row in region)
                and any("Name" in row for row in region)
                and button_labels(region) == [
                    "Open" if title == "Open file" else "Save As",
                    "Cancel",
                ]
            ):
                return region

        elif button_labels(region) == PROMPT_BUTTONS[title]:
            return region

    return ()


def editing(rows):
    return (
        len(rows) >= 6
        and desktop_bar(rows)
        and not any(
            selected_heading(rows, heading)
            for heading in MENU_HEADINGS
        )
        and not any(
            overlay_region(rows, title)
            for title in (
                PROMPT_TITLES
                + CONFIRMATION_TITLES
                + ("ProtosEdit",)
            )
        )
        and not any(
            SMALL_WARNING in row
            for row in rows
        )
        and (
            STATUS_PREFIX.match(status_line(rows)) is not None
            or rows[-1].strip() == "No documents"
        )
    )


def saved_state(rows, name):
    return (
        editing(rows)
        and active_tab(rows, name)
        and status_line(rows).startswith("Saved | ")
        and status_line(rows).rstrip().endswith(" | Saved " + name)
    )


def selected(name, selectors):
    return not selectors or any(part in name for part in selectors)


def successful_results(results):
    active = [status for _, status, _ in results if status != SKIPPED]
    return bool(active) and all(status == PASS for status in active)

ESCAPE_PAUSE = 0.6


class Failure(Exception):
    """A scenario expectation that did not hold."""


class NotRun(Exception):
    """A scenario whose condition could not be exercised here."""


class Keys:
    """Key sequences of one terminal type, from its terminfo entry."""

    CAPABILITIES = {"up": "kcuu1", "down": "kcud1", "right": "kcuf1", "left": "kcub1",
                    "home": "khome", "end": "kend", "backspace": "kbs",
                    "delete": "kdch1", "pageUp": "kpp", "pageDown": "knp"}
    OPTIONAL = {"insert": "kich1", "shiftUp": "kri", "shiftDown": "kind",
                "shiftPageUp": "kPRV", "shiftPageDown": "kNXT"}

    def __init__(self, term):
        self.term = term
        self.problem = None
        self.civis = self.cnorm = None
        self.shapes = False
        self.map = {"escape": b"\x1b", "enter": b"\r", "tab": b"\t",
                    "ctrlY": b"\x19", "ctrlZ": b"\x1a"}
        master, slave = pty.openpty()
        try:
            curses.setupterm(term, slave)
            self.smcup = curses.tigetstr("smcup")
            self.rmcup = curses.tigetstr("rmcup")
            for name, capability in self.CAPABILITIES.items():
                value = curses.tigetstr(capability)
                if not value:
                    self.problem = "terminfo %s lacks %s" % (term, capability)
                    return
                self.map[name] = value
            # Optional keys: a scenario needing an absent one is NOT RUN.
            for name, capability in self.OPTIONAL.items():
                try:
                    value = curses.tigetstr(capability)
                except curses.error:
                    value = None
                if value:
                    self.map[name] = value
            # Cursor visibility requests of this terminal type, and whether
            # it declares native cursor shapes (the extended Ss capability).
            self.civis = curses.tigetstr("civis")
            self.cnorm = curses.tigetstr("cnorm")
            try:
                self.shapes = bool(curses.tigetstr("Ss"))
            except curses.error:
                self.shapes = False
        except curses.error as error:
            self.problem = "terminfo entry %r unavailable: %s" % (term, error)
        finally:
            os.close(master)
            os.close(slave)

    def __getitem__(self, name):
        return self.map[name]


class Harness:
    def __init__(self, options):
        self.options = options
        self.results = []
        self.keys = Keys(options.term)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.root = os.path.join(options.results, "editor-pty-native-" + stamp)
        os.makedirs(self.root)
        self.package = os.path.join(self.root, "package")
        shutil.copytree(PACKAGE, self.package, ignore=shutil.ignore_patterns("acceptance", "__pycache__"))
        self.environment = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", self.root),
            "TERM": options.term,
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
        }

    # ---- launcher ---------------------------------------------------------

    def host(self, libraries=True, fs=None, fs_mode="reinforced", assure=True,
             entropy=True, interrupt=True, timing=False):
        """Host options that precede Main. `--restricted` suppresses the
        launcher's default grants, so the guest receives exactly the grants
        listed here. Timing is an independent grant, never implied by
        another option."""
        argv = [self.options.protos, "run", "--restricted"]
        if interrupt:
            argv.append("--cooperative-interrupt")
        if libraries:
            argv += ["--allow-library", "ncursesw=libncursesw.so.6",
                     "--allow-library", "libc=libc.so.6"]
        if fs is not None:
            argv.append("--allow-filesystem=" + fs)
            if fs_mode is not None:
                argv.append("--filesystem-mode=" + fs_mode)
            if assure:
                argv.append("--assure-filesystem-ordinary-access-profile")
            if entropy:
                argv.append("--allow-entropy")
        if timing:
            argv.append("--allow-timing")
        return argv

    def directory(self, name, files=None):
        """A fresh authorized directory for one scenario, with `files`."""
        path = os.path.join(self.root, "fs", name)
        os.makedirs(path)
        for relative, content in (files or {}).items():
            with open(os.path.join(path, relative), "wb") as handle:
                handle.write(content)
        return path

    # ---- processes --------------------------------------------------------

    def plain(self, name, argv, cwd=None):
        """Runs argv without a terminal; answers (status, stdout, stderr).
        The record is logged whatever happens."""
        record = {"argv": argv, "cwd": cwd or self.package, "status": None,
                  "timeout": False, "killed": False, "reason": None}
        stdout = stderr = b""
        try:
            completed = subprocess.run(argv, cwd=cwd or self.package, env=self.environment,
                                       stdin=subprocess.DEVNULL, capture_output=True,
                                       timeout=self.options.timeout)
            stdout, stderr = completed.stdout, completed.stderr
            record["status"] = completed.returncode
            return completed.returncode, stdout, stderr
        except subprocess.TimeoutExpired as expired:
            stdout, stderr = expired.stdout or b"", expired.stderr or b""
            record.update(timeout=True, killed=True, reason="timed out; killed")
            raise Failure("timed out; killed")
        finally:
            self.log(name, record, stdout, stderr, b"")

    def interactive(self, name, argv, steps, rows=24, columns=80, extra_env=None):
        """Runs argv on a new controlling PTY and performs `steps`. Answers a
        record with status, restoration and failure details. Everything
        observed is logged even when a step, the exit wait or the harness
        itself fails."""
        if self.keys.problem:
            raise NotRun(self.keys.problem)
        if LIBRARY_PROBLEM:
            raise NotRun(LIBRARY_PROBLEM)
        base = os.path.join(self.root, "logs", name)
        os.makedirs(base, exist_ok=True)
        record = {"argv": argv, "cwd": self.package, "rows": rows, "columns": columns,
                  "term": self.options.term, "terminal_observer": LIBRARY_IDENTIFIER,
                  "status": None, "error": None,
                  "timeout": False, "killed": False, "restored": None}
        record_path = os.path.join(base, "run.json")
        with open(record_path, "w") as handle:
            json.dump(record, handle, indent=2)
        master = slave = session = None
        process = None
        before = None
        try:
            master, slave = pty.openpty()
            session = PtySession(master, rows, columns, self.options.timeout, self.keys, base)
            before = termios.tcgetattr(slave)
            process = subprocess.Popen(
                [sys.executable, "-I", "-c", BOOTSTRAP, str(slave)] + argv,
                cwd=self.package, env=dict(self.environment, **(extra_env or {})),
                pass_fds=(slave,),
                start_new_session=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            session.attach(process)
            try:
                for step in steps:
                    step(session)
            except Exception as failure:
                record["error"] = str(failure)
                session.failure(str(failure))
            try:
                record["status"] = session.finish(bool(record["error"]), "--cooperative-interrupt" in argv)
            except Failure as failure:
                record["error"] = (record["error"] + "; " if record["error"] else "") + str(failure)
            record["termination_offset"] = session.termination_offset
            record["pty_path"] = os.path.join(base, "pty.log")
            return record
        except Exception as error:
            detail = "harness error: %r" % (error,)
            record["error"] = (record["error"] + "; " if record["error"] else "") + detail
            if session is not None:
                session.failure(detail)
            raise
        finally:
            try:
                if process is not None and process.poll() is None:
                    try:
                        session.failure(record["error"] or "forced cleanup")
                    finally:
                        session.signal_group(signal.SIGKILL)
                        process.wait()
                        record["restored"] = False
                        session.killed = True
                if session is not None:
                    record["timeout"] = session.timedOut
                    record["killed"] = session.killed
                    record["diagnostic_interrupt"] = session.diagnostic_interrupt
                if process is not None:
                    record["status"] = process.returncode
                    try:
                        after = termios.tcgetattr(slave)
                        record["termios_equal"] = comparable(before) == comparable(after)
                        record["restored"] = not record["killed"] and record["termios_equal"]
                    except termios.error as error:
                        record["restored"] = None
                        record["termiosError"] = str(error)
            finally:
                try:
                    if session is not None:
                        session.close()
                finally:
                    try:
                        if process is not None:
                            record["status"] = process.returncode
                            for stream in (process.stdout, process.stderr):
                                if stream is not None:
                                    stream.close()
                        with open(record_path, "w") as handle:
                            json.dump(record, handle, indent=2)
                    finally:
                        for descriptor in (master, slave):
                            if descriptor is not None:
                                os.close(descriptor)

    def log(self, name, record, stdout, stderr, output):
        base = os.path.join(self.root, "logs", name)
        os.makedirs(base, exist_ok=True)
        with open(os.path.join(base, "run.json"), "w") as handle:
            json.dump(record, handle, indent=2, default=str)
        for suffix, data in (("stdout", stdout), ("stderr", stderr), ("pty", output)):
            with open(os.path.join(base, suffix + ".log"), "wb") as handle:
                handle.write(data or b"")

    # ---- bookkeeping ------------------------------------------------------

    def run(self, name, body):
        try:
            outcome = body()
            if outcome is None:
                outcome = (PASS, "")
        except NotRun as reason:
            outcome = (NOT_RUN, str(reason))
        except Failure as failure:
            outcome = (FAIL, str(failure))
        except Exception as error:  # Harness or environment failure: still reported.
            outcome = (FAIL, "harness error: %r" % (error,))
        self.results.append((name,) + outcome)
        print("%-8s %s %s" % (outcome[0], name, outcome[1]), flush=True)

    def summary(self):
        path = os.path.join(self.root, "summary.txt")
        with open(path, "w") as handle:
            for name, status, detail in self.results:
                handle.write("%s\t%s\t%s\n" % (status, name, detail))
        counts = {status: 0 for status in (PASS, FAIL, NOT_RUN, SKIPPED)}
        for _, status, _ in self.results:
            counts[status] += 1
        detail = "%d passed, %d failed, %d not run, %d skipped" % (
            counts[PASS], counts[FAIL], counts[NOT_RUN], counts[SKIPPED])
        if not any(status != SKIPPED for _, status, _ in self.results):
            detail += "; selector matched no scenarios"
        with open(path, "a") as handle:
            handle.write(detail + "\n")
        print("\n%s; logs in %s" % (detail, self.root))
        return successful_results(self.results)


class PtySession:
    """Drains the PTY master and both pipes through one selector."""

    def __init__(self, master, rows, columns, timeout, keys, base):
        self.master = master
        self.timeout = timeout
        self.keys = keys
        self.observer = TerminalObservation(rows, columns)
        self.base = base
        self.logs = {}
        try:
            for name in ("pty", "stdout", "stderr", "progress"):
                self.logs[name] = open(os.path.join(base, name + ".log"), "ab")
            self.eof = set()
            # Every master-PTY byte in arrival order, for windowed request
            # evidence correlated with observed frames.
            self.raw = bytearray()
            self.termination_offset = None
            self.last_screen = None
            self.process = None
            self.phase = self.observer.received, self.frame()
            self.timedOut = False
            self.killed = False
            self.diagnostic_interrupt = False
            self.resize(rows, columns)
            self.snapshot()
        except BaseException:
            self.close()
            raise

    def attach(self, process):
        self.process = process

    def signal_group(self, sig):
        # start_new_session makes this child's PID its own process-group ID.
        if self.process.poll() is None:
            try:
                os.killpg(self.process.pid, sig)
            except ProcessLookupError:
                self.process.wait()

    def resize(self, rows, columns):
        self.observer.resize(rows, columns)
        self.rows, self.columns = rows, columns
        # The kernel signals SIGWINCH to the terminal's foreground group.
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))

    def boundary(self, action):
        self.phase = self.observer.received, self.frame()
        self.progress("action: " + action)

    def progress(self, message):
        self.logs["progress"].write(("%.6f %dx%d received=%d %s\n" % (
            time.monotonic(), self.rows, self.columns, self.observer.received, message)).encode("utf-8"))
        self.logs["progress"].flush()

    def frame(self):
        return observe_frame(self.observer)

    def snapshot(self):
        rows = self.observer.snapshot()
        if rows != self.last_screen:
            with open(os.path.join(self.base, "screen.txt"), "w", encoding="utf-8") as handle:
                handle.write("\n".join(rows) + "\n")
            self.last_screen = rows

    def failure(self, message):
        self.progress("failure: " + message)
        path = os.path.join(self.base, "failure-screen.txt")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(self.observer.snapshot()) + "\n")

    def close(self):
        error = None
        try:
            for handle in self.logs.values():
                try:
                    handle.close()
                except OSError as failure:
                    error = error or failure
        finally:
            self.observer.close()
        if error is not None:
            raise error

    def drain(self, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.pump(deadline - time.monotonic())

    def pump(self, wait):
        streams = [] if self.master in self.eof else [self.master]
        if self.process is not None:
            streams += [s for s in (self.process.stdout, self.process.stderr)
                        if s is not None and not s.closed and s not in self.eof]
        readable, _, _ = select.select(streams, [], [], max(0.0, min(wait, 0.1)))
        for stream in readable:
            if stream == self.master:
                try:
                    data = os.read(self.master, 65536)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    data = b""
                name = "pty"
            else:
                data = os.read(stream.fileno(), 65536)
                name = "stdout" if stream is self.process.stdout else "stderr"
            if not data:
                self.eof.add(stream)
                if stream != self.master:
                    stream.close()
                continue
            self.logs[name].write(data)
            self.logs[name].flush()
            if name == "pty":
                self.raw += data
                self.observer.feed(data)
                self.snapshot()

    def wait(self, predicate, description, mode="transition"):
        """Readiness accepts initial state; transitions require this predicate
        to have been false before input; redraw requires actual received bytes."""
        self.progress("expect %s: %s" % (mode, description))
        deadline = time.monotonic() + self.timeout
        while True:
            if self.process.poll() is not None:
                raise Failure("process exited while expecting live session: " + description)
            rows = self.frame()
            if mode == "ready":
                matched = predicate(rows)
            elif mode == "redraw":
                matched = self.observer.received > self.phase[0] and predicate(rows)
            else:
                received, previous = self.phase

                matched = (
                    self.observer.received > received
                    and not predicate(previous)
                    and bool(predicate(rows))
                )
            if matched:
                self.progress("completed: " + description)
                return
            if time.monotonic() > deadline:
                self.timedOut = True
                raise Failure("timed out waiting for " + description)
            self.pump(0.1)

    def wait_for(self, pattern):
        if isinstance(pattern, bytes):
            pattern = pattern.decode("utf-8")

        if pattern in ("Unsaved changes", "File changed on disk"):
            predicate = lambda rows: (
                bool(confirmation_region(rows))
                and pattern in confirmation_region(rows)[0]
            )

        elif pattern == "Desktop ready":
            self.wait(
                editing, "editor state synchronized",
                mode="ready",
            )
            return

        elif pattern == "Save As":
            predicate = lambda rows: (
                bool(prompt_region(rows))
                and bool(overlay_region(rows, "Save As"))
            )

        elif pattern.startswith("Saved "):
            name = pattern[len("Saved "):].replace("\\.", ".")
            predicate = lambda rows: saved_state(rows, name)

        elif pattern == "Cancelled":
            predicate = lambda rows: (
                editing(rows)
                and status_line(rows).rstrip().endswith(" | Cancelled")
            )

        else:
            predicate = lambda rows: (
                editing(rows)
                and re.search(pattern, rows[-1]) is not None
            )

            if pattern == "Not saved":
                predicate = lambda rows: (
                    editing(rows)
                    and active_tab(rows, "* a.txt")
                    and status_line(rows).startswith("MODIFIED | ")
                    and "Not saved" in rows[-1]
                )

        self.wait(predicate, pattern)

    def send(self, data):
        os.write(self.master, data)
        if data == b"\x1b":
            self.drain(ESCAPE_PAUSE)

    def finish(self, failed=False, cooperative=True):
        if failed and self.process.poll() is None and cooperative:
            self.diagnostic_interrupt = True
            self.progress("diagnostic cleanup SIGINT (scenario remains failed)")
            self.signal_group(signal.SIGINT)
        deadline = time.monotonic() + (2.0 if failed else self.timeout)
        while self.process.poll() is None:
            if time.monotonic() > deadline:
                self.timedOut = True
                self.failure("cleanup deadline" if failed else "exit deadline")
                if not failed:
                    self.finish(failed=True, cooperative=cooperative)
                    raise Failure("timed out waiting for exit; diagnostic cleanup requested")
                self.signal_group(signal.SIGKILL)
                self.process.wait()
                self.killed = True
                break
            self.pump(0.1)
        self.process.wait()
        deadline = time.monotonic() + 1.0
        while any(not s.closed for s in (self.process.stdout, self.process.stderr)):
            if time.monotonic() > deadline:
                self.progress("standard stream drain deadline")
                break
            self.pump(0.1)
        self.drain(0.2)
        return self.process.returncode


def comparable(attributes):
    iflag, oflag, cflag, lflag, ispeed, ospeed, cc = attributes
    return (iflag, oflag, cflag, lflag, ispeed, ospeed,
            [bytes(c) if isinstance(c, (bytes, bytearray)) else c for c in cc])


# ---- step builders ----------------------------------------------------------

def ready(session):
    session.wait(editing, "initial editor readiness", mode="ready")


def keys(*names):
    """Sends named keys (terminfo sequences) as one phase."""
    def step(session):
        session.boundary("keys " + ", ".join(names))
        for name in names:
            session.send(session.keys[name])
        if session.rows < 2 or session.columns < 4:
            session.progress("observation limit: ignored keys have no visible acknowledgement; final bytes decide")
    return step


def text(value):
    def step(session):
        session.boundary("type " + repr(value))
        for ch in value:
            previous = session.frame()
            session.send(ch.encode("utf-8"))
            if session.rows >= 2 and session.columns >= 4:
                session.wait(lambda rows: rows != previous, "typed character visible", mode="redraw")
            else:
                session.progress("observation limit: ignored input has no visible acknowledgement; final bytes decide")
    return step


def command(name, available=True):
    """Select an exact public menu item using ordinary terminal input."""
    matches = [
        (heading, entries, index)
        for heading, entries in MENU_COMMANDS.items()
        for index, (identifier, _) in enumerate(entries)
        if identifier == name
    ]

    if len(matches) != 1:
        raise ValueError("Unknown menu command: " + name)
    heading, entries, index = matches[0]
    label = entries[index][1]

    def step(session):
        session.wait(editing, "editing before command", mode="ready")

        session.boundary("open public File menu")
        session.send(session.keys["escape"])

        session.wait(
            lambda rows: (
                desktop_bar(rows)
                and selected_heading(rows, "File")
                and selected_entry(rows, "New", True)
            ),
            "File menu and selected New",
        )

        if heading != "File":
            session.boundary("return to menu headings")
            session.send(session.keys["escape"])

            session.wait(
                lambda rows: (
                    desktop_bar(rows)
                    and selected_heading(rows, "File")
                    and not selected_entry(rows, "New")
                ),
                "menu heading selection",
            )

            session.boundary("open " + heading)
            session.send(heading[0].lower().encode("ascii"))

            session.wait(
                lambda rows: (
                    desktop_bar(rows)
                    and selected_heading(rows, heading)
                    and selected_entry(rows, entries[0][1])
                ),
                heading + " menu and first item",
            )

        for _, next_label in entries[1:index + 1]:
            session.boundary("Down to " + next_label)
            session.send(session.keys["down"])

            session.wait(
                lambda rows, value=next_label: selected_entry(
                    rows, value
                ),
                "selected " + next_label,
            )

        session.wait(
            lambda rows: selected_entry(rows, label, available),
            "verify exact " + label + " and enablement",
            mode="ready",
        )

        session.boundary("activate " + name)
        if name == "quit":
            session.termination_offset = len(session.raw)
        session.send(session.keys["enter"])

        if not available:
            # A disabled item must not activate or close the menu.
            # Escape dismisses the list and then its parent heading.
            session.send(session.keys["escape"])
            session.send(session.keys["escape"])
            session.wait(
                editing,
                "disabled command did not leave an overlay",
            )

        elif name != "quit":
            session.wait(
                lambda rows: desktop_bar(rows)
                and not any(
                    selected_heading(rows, item)
                    for item in MENU_HEADINGS
                ),
                "command menu disappeared",
            )

    return step


def expect(pattern):
    def step(session):
        session.wait_for(pattern)
    return step


def successful_save(name):
    def step(session):
        session.wait(lambda rows: saved_state(rows, name),
                     "Saved status, Saved footer, association " + name + ", no Modified marker or overlay")
    return step


def resize(rows, columns):
    def step(session):
        previous = session.frame()

        if session.rows >= 6 and session.columns >= 20:
            session.restore_confirmation = bool(
                confirmation_region(previous)
            )

        was_confirmation = getattr(
            session, "restore_confirmation", False
        )

        session.boundary(
            "resize to %dx%d" % (rows, columns)
        )

        session.resize(rows, columns)

        if columns < 3 or (rows == 1 and not was_confirmation):
            # Below the public warning minimum, draw may produce no
            # writes. Do not invent a visible acknowledgement.
            # Subsequent restoration and file-byte checks remain
            # mandatory for the scenario to pass.
            session.drain(ESCAPE_PAUSE)
            check(
                session.process.poll() is None,
                "editor terminated at unfit geometry",
            )
            session.progress(
                "no drawable warning required; recovery must follow"
            )
            return

        if rows < 2:
            warning = SMALL_WARNING[:columns]

            predicate = lambda screen: any(
                row.rstrip() == warning for row in screen
            )

        elif rows < 6 or columns < 20:
            # At compact size the editor or the bounded warning may
            # be shown according to the public adaptive projection.
            predicate = lambda screen: (
                any("line" in row for row in screen)
                or any(
                    row.rstrip() == SMALL_WARNING[:columns]
                    for row in screen
                )
            )

        elif was_confirmation:
            predicate = lambda screen: bool(
                confirmation_region(screen)
            )

        else:
            predicate = editing

        session.wait(
            predicate,
            "application redraw after resize",
            mode="redraw",
        )

    return step


def interrupt(session):
    session.progress("explicit interruption scenario: SIGINT")
    session.termination_offset = len(session.raw)
    session.signal_group(signal.SIGINT)


QUIT = command("quit")


def CONFIRM(session):
    session.wait_for(rb"Unsaved changes")

    labels = button_labels(
        confirmation_region(session.frame())
    )

    check(
        labels in (
            ["Save", "Discard", "Cancel"],
            ["Cancel", "Discard"],
        ),
        "unexpected confirmation choices: " + repr(labels),
    )


def CONFIRM_NO_SAVE(session):
    CONFIRM(session)

    labels = button_labels(
        confirmation_region(session.frame())
    )

    check(
        labels == ["Cancel", "Discard"],
        "Save offered without required authority: " + repr(labels),
    )


DISCARD = keys("tab", "enter")
CANCEL_WITH_SAVE = keys("tab", "tab", "enter")


def check(condition, message):
    if not condition:
        raise Failure(message)


def read(directory, name):
    with open(os.path.join(directory, name), "rb") as handle:
        return handle.read()


def ended(result, status=0, restored=True):
    check(result["error"] is None, result["error"] or "")
    check(not result["killed"], "the process had to be killed")
    check(result["status"] == status, "status %r, expected %r" % (result["status"], status))
    if restored:
        check(result["restored"] is True, "terminal attributes were not restored")


def lifecycle_order(path, acquire, restore):
    """Ordered raw capabilities, with bounded memory even for large logs."""
    pending = acquire
    tail = b""
    acquired = False
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                return False
            data = tail + chunk
            position = data.find(pending)
            if position >= 0:
                if acquired:
                    return True
                acquired = True
                data = data[position + len(pending):]
                pending = restore
                if pending in data:
                    return True
            tail = data[-(len(pending) - 1):] if len(pending) > 1 else b""


# ---- scenarios ----------------------------------------------------------------

def scenarios(h):
    def help_without_grants():
        status, out, _ = h.plain("help", [h.options.protos, "run", "--restricted", "Main", "--help"])
        check(status == 0, "status %r" % status)
        check(b"Usage" in out, "help text missing")

    def invalid_arguments():
        status, _, err = h.plain("invalid-arguments", h.host(libraries=False) + ["Main", "--bogus"])
        check(status == 1, "status %r, expected 1" % status)
        check(b"unknown option" in err, "diagnostic missing")

    def invalid_host_arguments():
        # A duplicated --cooperative-interrupt is a launcher usage error.
        argv = [h.options.protos, "run"] + ["--cooperative-interrupt", "--cooperative-interrupt", "Main"]
        status, _, _ = h.plain("invalid-host-arguments", argv)
        check(status == 2, "status %r, expected 2" % status)

    def missing_libraries():
        result = h.interactive("missing-libraries", h.host(libraries=False) + ["Main"], [])
        ended(result, status=1)

    def file_without_filesystem():
        status, _, err = h.plain("file-without-filesystem", h.host() + ["Main", "notes.txt"])
        check(status == 1, "status %r" % status)
        check(b"allow-filesystem" in err, "diagnostic missing")

    def initial_non_regular(name, prepare):
        d = h.directory(name, {"target.txt": b"t"})
        entry = prepare(d)
        status, _, err = h.plain(name, h.host(fs=d) + ["Main", entry])
        check(status == 1, "status %r, expected 1" % status)
        check(b"not a regular file" in err, "diagnostic missing")
        check(read(d, "target.txt") == b"t", "target changed")

    def open_and_quit():
        d = h.directory("open-quit", {"hello.txt": b"hello\n"})
        result = h.interactive("open-quit", h.host(fs=d) + ["Main", "hello.txt"],
                               [ready, QUIT])
        ended(result)
        check(read(d, "hello.txt") == b"hello\n", "file changed")

    def edit_and_save():
        d = h.directory("edit-save", {"a.txt": b"abc\n"})
        result = h.interactive("edit-save", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("X"), command("save"), successful_save("a.txt"), QUIT])
        ended(result)
        check(read(d, "a.txt") == b"Xabc\n", "content %r" % read(d, "a.txt"))

    def create_empty():
        d = h.directory("create-empty")
        result = h.interactive("create-empty", h.host(fs=d) + ["Main", "new.txt"],
                               [ready, command("save"), successful_save("new.txt"), QUIT])
        ended(result)
        check(read(d, "new.txt") == b"", "new file missing or not empty")

    def replace_prompt_text(value):
        def verify(session):
            def contents(rows):
                region = prompt_region(rows)
                return bool(region) and any(
                    "Name" in line and value in line
                    for line in region[1:]
                )
            session.wait(contents, "Save as prompt contains " + value, mode="ready")
        return [keys("end"), keys(*["backspace"] * 5), text(value), verify, keys("enter")]

    def save_as():
        d = h.directory("save-as", {"a.txt": b"one"})
        result = h.interactive("save-as", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("2"), command("saveAs"), expect(rb"Save As")]
                               + replace_prompt_text("b.txt") + [successful_save("b.txt"), QUIT])
        ended(result)
        check(read(d, "a.txt") == b"one", "source changed")
        check(sorted(os.listdir(d)) == ["a.txt", "b.txt"], "unexpected Save As staging entry")
        check(read(d, "b.txt") == b"2one", "copy %r" % read(d, "b.txt"))

    def save_as_occupied():
        d = h.directory("save-as-occupied", {"a.txt": b"one", "b.txt": b"keep"})
        # TOOL022: the recoverable collision keeps the exact Save As dialog
        # with its diagnostic; Escape cancels it before the original Quit.
        result = h.interactive("save-as-occupied", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("2"), command("saveAs"), expect(rb"Save As")]
                               + replace_prompt_text("b.txt")
                               + [chooser_diagnostic("Save As", "Not saved"),
                                  expect_chooser_name("Save As", "b.txt",
                                                      mode="ready"),
                                  keys("escape"), expect("Cancelled"),
                                  QUIT, CONFIRM, DISCARD])
        ended(result)
        check(read(d, "b.txt") == b"keep", "occupied destination replaced")
        check(read(d, "a.txt") == b"one", "source changed")
        check(sorted(os.listdir(d)) == ["a.txt", "b.txt"], "unexpected occupied Save As staging entry")

    def exact_bytes():
        original = b"\xef\xbb\xbf\xef\xbb\xbfcaf\xc3\xa9 e\xcc\x81 \xe7\x95\x8c \xf0\x9f\x98\x80\r\n\tb\rc\nno-final"
        d = h.directory("exact-bytes", {"u.txt": original})
        result = h.interactive("exact-bytes", h.host(fs=d) + ["Main", "u.txt"],
                               [ready, text("Z"), command("save"), successful_save("u.txt"), QUIT])
        ended(result)
        check(read(d, "u.txt") == b"Z" + original, "bytes %r" % read(d, "u.txt"))

    def external_change():
        d = h.directory("external-change", {"a.txt": b"base"})

        def modify(session):
            with open(os.path.join(d, "a.txt"), "wb") as handle:
                handle.write(b"external")

        result = h.interactive("external-change", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("mine "), modify, command("save"),
                                expect(rb"File changed on disk"), keys("escape"), QUIT,
                                CONFIRM, DISCARD])
        ended(result)
        check(read(d, "a.txt") == b"external", "external content not preserved")

    def dirty_cancel():
        d = h.directory("dirty-cancel", {"a.txt": b"a"})
        result = h.interactive("dirty-cancel", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("b"), QUIT, CONFIRM, CANCEL_WITH_SAVE,
                                expect(rb"Cancelled"), QUIT, CONFIRM, DISCARD])
        ended(result)
        check(read(d, "a.txt") == b"a", "file changed")

    def dirty_discard():
        d = h.directory("dirty-discard", {"a.txt": b"a"})
        result = h.interactive("dirty-discard", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("b"), QUIT, CONFIRM, DISCARD])
        ended(result)
        check(read(d, "a.txt") == b"a", "discarded edit was written")

    def dirty_save():
        d = h.directory("dirty-save", {"a.txt": b"a"})
        result = h.interactive("dirty-save", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("b"), QUIT, CONFIRM, keys("enter")])
        ended(result)
        check(read(d, "a.txt") == b"ba", "content %r" % read(d, "a.txt"))

    def rejected_publication(name, **host):
        d = h.directory(name, {"a.txt": b"a"})
        result = h.interactive(name, h.host(fs=d, **host) + ["Main", "a.txt"],
                               [ready, text("b"), command("save"), expect(rb"Not saved"),
                                QUIT, CONFIRM, DISCARD])
        ended(result)
        check(read(d, "a.txt") == b"a", "file changed")
        leftovers = sorted(os.listdir(d))
        check(leftovers == ["a.txt"], "unexpected entries %r" % leftovers)

    def entropy_absent():
        d = h.directory("entropy-absent", {"a.txt": b"a"})
        result = h.interactive("entropy-absent", h.host(fs=d, entropy=False) + ["Main", "a.txt"],
                               [ready, text("b"), command("save", available=False),
                                QUIT, CONFIRM_NO_SAVE, DISCARD])
        ended(result)
        check(read(d, "a.txt") == b"a", "file changed")

    def quit_dirty_without_entropy():
        d = h.directory("quit-no-entropy", {"a.txt": b"a"})
        # Without Save the first button is Cancel: Enter must cancel.
        result = h.interactive("quit-no-entropy", h.host(fs=d, entropy=False) + ["Main", "a.txt"],
                               [ready, text("b"), QUIT, CONFIRM_NO_SAVE,
                                keys("enter"), expect(rb"Cancelled"),
                                QUIT, CONFIRM_NO_SAVE, DISCARD])
        ended(result)
        check(read(d, "a.txt") == b"a", "file changed")

    def resize_scenario():
        d = h.directory("resize", {"a.txt": b"line\n" * 50})
        result = h.interactive("resize", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, resize(3, 10), resize(1, 2), resize(40, 120),
                                expect(rb"Desktop ready"), text("r"), resize(24, 80), QUIT,
                                CONFIRM, DISCARD])
        ended(result)
        check(read(d, "a.txt") == b"line\n" * 50, "file changed")

    def unfit_confirmation():
        d = h.directory("unfit-confirmation", {"a.txt": b"a"})
        # Live PTY evidence covers refusal and confirmation recovery. The
        # deterministic Presentation tests dispatch Enter while unfit.
        result = h.interactive("unfit-confirmation", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("b"), QUIT, CONFIRM, resize(1, 80),
                                resize(24, 80), expect(rb"Unsaved changes"), keys("escape"),
                                expect(rb"Cancelled"), QUIT, CONFIRM, DISCARD])
        ended(result)
        check(read(d, "a.txt") == b"a", "file changed during confirmation recovery and cancellation")

    def geometry_recovery():
        d = h.directory("geometry-recovery", {"a.txt": b"a"})
        # Observe refusal and recovery before editing and saving. Dispatch
        # of ignored text while unfit is covered by Presentation tests.
        result = h.interactive("geometry-recovery", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, resize(1, 3), resize(24, 80),
                                expect(rb"Desktop ready"), text("R"), command("save"),
                                successful_save("a.txt"), QUIT])
        ended(result)
        check(read(d, "a.txt") == b"Ra", "content %r" % read(d, "a.txt"))

    def limit_rejected():
        d = h.directory("limit-rejected", {"big.txt": b"a" * LIMIT})
        result = h.interactive("limit-rejected", h.host(fs=d) + ["Main", "big.txt"],
                               [ready, text("X"), expect(rb"1 MiB limit"), QUIT])
        ended(result)
        check(read(d, "big.txt") == b"a" * LIMIT, "file changed")

    def limit_then_save():
        d = h.directory("limit-save", {"big.txt": b"a" * LIMIT})
        result = h.interactive("limit-save", h.host(fs=d) + ["Main", "big.txt"],
                               [ready, text("X"), expect(rb"1 MiB limit"), keys("delete"),
                                text("X"), command("save"), successful_save("big.txt"), QUIT])
        ended(result)
        check(read(d, "big.txt") == b"X" + b"a" * (LIMIT - 1), "unexpected content")

    def sigint_wait():
        d = h.directory("sigint", {"a.txt": b"a"})
        result = h.interactive("sigint", h.host(fs=d) + ["Main", "a.txt"],
                               [ready, text("unsaved"), interrupt])
        ended(result, status=130)
        check(read(d, "a.txt") == b"a", "interruption saved data")

    def restore_normal():
        result = h.interactive("restore-normal", h.host() + ["Main"], [ready, QUIT])
        ended(result)

    def restore_error():
        # A clipboard that cannot be acquired after the Screen was acquired.
        bogus = "./no-such-wayland-socket"
        check(not os.path.lexists(os.path.join(h.package, bogus)),
              "unexpected Wayland socket fixture")
        if h.keys.problem:
            raise NotRun(h.keys.problem)
        if not (h.keys.smcup and h.keys.rmcup):
            raise NotRun("terminfo lacks sufficient smcup/rmcup lifecycle evidence")
        if any(b"$<" in capability for capability in (h.keys.smcup, h.keys.rmcup)):
            raise NotRun("padded terminfo capabilities cannot supply exact raw lifecycle evidence")
        result = h.interactive("restore-error", h.host() + [
            "Main", "--clipboard-socket=" + bogus, "--clipboard-seat=seat0"], [])
        ended(result, status=1)
        check(lifecycle_order(result["pty_path"], h.keys.smcup, h.keys.rmcup),
              "missing ordered terminal acquisition and restoration capabilities")

    def restore_interrupt():
        result = h.interactive("restore-interrupt", h.host() + ["Main"], [ready, interrupt])
        ended(result, status=130)

    def inconsistent(name, file_name, old, new):
        copy = os.path.join(h.root, name)
        shutil.copytree(h.package, copy)
        target = os.path.join(copy, file_name)
        with open(target) as handle:
            content = handle.read()
        check(old in content, "fixture text %r not found" % old)
        with open(target, "w") as handle:
            handle.write(content.replace(old, new))
        status, _, _ = h.plain(name, [h.options.protos, "run"] + ["Main", "--help"], cwd=copy)
        check(status != 0, "%s was accepted" % name)

    def inconsistent_lock():
        with open(
            os.path.join(h.package, "protos.lock"),
            encoding="utf-8",
        ) as handle:
            lock = handle.read()

        match = re.search(
            r"(?m)^resolution-input [^\n]+ sha256:([0-9a-f]{64})$",
            lock,
        )

        check(match is not None, "resolution-input missing")
        old_hash = match.group(1)
        first = "0" if old_hash[0] != "0" else "1"
        changed_hash = first + old_hash[1:]

        inconsistent(
            "inconsistent-lock", "protos.lock",
            old_hash, changed_hash,
        )

        with open(
            os.path.join(h.package, "package.toml"),
            encoding="utf-8",
        ) as handle:
            manifest = handle.read()

        match = re.search(
            r'(?m)^version = "([^"]+)"$',
            manifest,
        )

        check(match is not None, "package version missing")
        old_version = match.group(0)

        changed_version = 'version = "999.0.0"'
        if old_version == changed_version:
            changed_version = 'version = "998.0.0"'

        inconsistent(
            "inconsistent-manifest", "package.toml",
            old_version, changed_version,
        )

    def host_options_after_main():
        d = h.directory("host-after-main", {"a.txt": b"a"})
        status, _, err = h.plain("host-after-main", h.host() + ["Main", "--allow-filesystem=" + d, "a.txt"])
        check(status == 1, "status %r, expected 1" % status)
        check(b"unknown option" in err, "diagnostic missing")

    def wayland_clipboard():
        if not (h.options.wayland_socket and h.options.wayland_seat):
            raise NotRun("no --wayland-socket/--wayland-seat of a test compositor supplied")
        d = h.directory("wayland", {"a.txt": b"abc"})
        result = h.interactive("wayland", h.host(fs=d) + [
            "Main", "--clipboard-socket=" + h.options.wayland_socket,
            "--clipboard-seat=" + h.options.wayland_seat, "a.txt"],
            [ready, command("mark"), keys("end"), command("systemCopy"), expect(rb"system clipboard"),
             keys("end"), command("systemPaste"), expect(rb"Pasted from the system"),
             command("save"), successful_save("a.txt"), QUIT])
        ended(result)
        check(read(d, "a.txt") == b"abcabc", "content %r" % read(d, "a.txt"))


    # Desktop scenarios observe the actual permanent menu, tabs,
    # modal overlays and passive status. They use the existing
    # PTY observer and never inspect application internals.

    def desktop_ready(caption):
        def step(session):
            session.wait(
                lambda rows: active_tab(rows, caption),
                "desktop ready with active tab " + caption,
                mode="ready",
            )
        return step

    def desktop_expect(predicate, description, mode="transition"):
        def step(session):
            session.wait(predicate, description, mode=mode)
        return step

    def desktop_status(fragment):
        return desktop_expect(
            lambda rows: desktop_bar(rows) and fragment in rows[-1],
            "desktop status: " + fragment,
        )

    def desktop_active(caption):
        return desktop_expect(
            lambda rows: active_tab(rows, caption),
            "active document: " + caption,
        )

    def desktop_modal(title, caption=None):
        def predicate(rows):
            region = overlay_region(rows, title)
            return (
                bool(region)
                and (caption is None or any(
                    line.strip("│ ") == caption
                    for line in region[1:-1]))
            )
        return desktop_expect(predicate, "modal: " + title)

    def file_command(mnemonic):
        def step(session):
            session.boundary("open public File menu")
            session.send(session.keys["escape"])

            session.wait(
                lambda rows: desktop_bar(rows)
                and selected_heading(rows, "File")
                and selected_entry(rows, "New", True),
                "public File menu with selected New",
            )

            session.boundary("File mnemonic " + mnemonic)
            session.send(mnemonic.encode("ascii"))

        return step

    def desktop_open(filename, caption):
        return [
            file_command("o"),
            desktop_modal("Open file"),
            text(filename),
            keys("enter"),
            desktop_active(caption),
        ]

    def desktop_saved(filename):
        return desktop_expect(
            lambda rows: active_tab(rows, filename)
            and status_line(rows).startswith("Saved | ")
            and ("Saved " + filename) in rows[-1],
            "saved document and clean active tab: " + filename,
        )

    def desktop_empty():
        return desktop_expect(
            lambda rows: desktop_bar(rows)
            and rows[-1].strip() == "No documents",
            "empty desktop with permanent menu",
        )

    def verify_multidocument_cancel(directory):
        def step(session):
            check(
                read(directory, "a.txt") == b"abc",
                "cancelled Quit changed first file",
            )
            check(
                read(directory, "b.txt") == b"def",
                "cancelled Quit changed second file",
            )
            rows = session.frame()
            check(
                rows[1].count("a.txt") == 1
                and rows[1].count("b.txt") == 1,
                "cancelled Quit lost or duplicated a document",
            )
            check(
                active_tab(rows, "* b.txt"),
                "cancelled Quit changed active document",
            )
        return step

    def multidocument_keyboard():
        d = h.directory("multidocument-keyboard", {
            "a.txt": b"abc",
            "b.txt": b"def",
        })

        steps = [
            desktop_ready("a.txt"),
            text("X"),
            desktop_active("* a.txt"),
        ]

        steps += desktop_open("b.txt", "b.txt")

        steps += [
            text("Y"),
            desktop_active("* b.txt"),

            # The first dirty document must be considered first.
            file_command("q"),
            desktop_modal("Unsaved changes", "* a.txt"),

            # Discard is only a decision at this stage.
            keys("tab", "enter"),
            desktop_modal("Unsaved changes", "* b.txt"),
            keys("escape"),
            desktop_status("Cancelled"),
            verify_multidocument_cancel(d),
        ]

        # Opening the exact existing path activates the original
        # dirty session rather than replacing it with disk data.
        steps += desktop_open("a.txt", "* a.txt")

        steps += [
            file_command("s"),
            desktop_saved("a.txt"),

            file_command("c"),
            desktop_active("* b.txt"),

            file_command("s"),
            desktop_saved("b.txt"),

            file_command("c"),
            desktop_empty(),

            # Closing the last document must not quit.
            file_command("n"),
            desktop_status("New document"),

            file_command("q"),
        ]

        result = h.interactive(
            "multidocument-keyboard",
            h.host(fs=d) + [
                "Main", "--mouse=none", "a.txt",
            ],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)

        check(
            read(d, "a.txt") == b"Xabc",
            "first document was lost, replaced or incorrectly saved",
        )
        check(
            read(d, "b.txt") == b"Ydef",
            "second document was lost, replaced or incorrectly saved",
        )
        check(
            sorted(os.listdir(d)) == ["a.txt", "b.txt"],
            "unexpected staging entries",
        )

    def select_first_tab_with_mouse(session):
        rows = session.frame()

        # The fixture has ASCII captions. The observed character
        # position is therefore also the exact terminal cell.
        check(len(rows) >= 3, "missing tab strip")
        check(rows[1].count("a.txt") == 1, "missing first tab")
        column = rows[1].index("a.txt") + 1
        row = 2

        session.boundary("SGR left click on first document")

        session.send(
            ("\x1b[<0;%d;%dM" % (column, row)).encode("ascii")
        )

        session.send(
            ("\x1b[<0;%d;%dm" % (column, row)).encode("ascii")
        )

        # A tab is activated only after its matching press/release.
        session.wait(
            lambda screen: active_tab(screen, "a.txt"),
            "mouse activated exact first document",
        )

    def multidocument_mouse(profile):
        name = "multidocument-mouse-" + profile
        d = h.directory(name, {"a.txt": b"abc"})

        # The default must actually acquire drag/desktop. The
        # explicit buttons mode must also accept real mouse input.
        guest = ["Main", "a.txt"]
        if profile == "buttons":
            guest = ["Main", "--mouse=buttons", "a.txt"]

        result = h.interactive(
            name,
            h.host(fs=d) + guest,
            [
                desktop_ready("a.txt"),
                file_command("n"),
                desktop_status("New document"),
                select_first_tab_with_mouse,
                file_command("q"),
            ],
            rows=32,
            columns=100,
        )

        ended(result)
        check(read(d, "a.txt") == b"abc", "clean file changed")
        check(sorted(os.listdir(d)) == ["a.txt"],
              "unexpected filesystem entries")


    # Real SGR pointer input. Coordinates are one-based terminal cells.
    def mouse_report(session, code, row, column, release=False):
        check(
            1 <= row <= session.rows
            and 1 <= column <= session.columns,
            "pointer outside terminal geometry",
        )

        final = "m" if release else "M"

        session.send(
            ("\x1b[<%d;%d;%d%s" % (
                code, column, row, final
            )).encode("ascii")
        )

    def mouse_click(session, row, column):
        session.boundary(
            "mouse click at %d,%d" % (row, column)
        )
        mouse_report(session, 0, row, column)
        mouse_report(session, 0, row, column, release=True)

    def verify_bytes(directory, expected):
        for name, contents in expected.items():
            check(
                read(directory, name) == contents,
                "unexpected bytes in " + name,
            )

        check(
            sorted(os.listdir(directory)) == sorted(expected),
            "unexpected filesystem entries",
        )

    # ------------------------------------------------------------
    # Vertical tab separator.
    # ------------------------------------------------------------

    def splitter_at(rows, width, adjusting=False):
        if not desktop_bar(rows) or len(rows) < 6:
            return False

        position = width - 1
        workspace = rows.cells[1:-1]

        if any(position >= len(line) for line in workspace):
            return False

        cells = tuple(
            line[position] for line in workspace
        )

        middle = (len(cells) - 1) // 2

        for index, cell in enumerate(cells):
            if adjusting and index == middle:
                if cell.text != "+":
                    return False
            elif cell.text not in ("|", "│"):
                return False

            if cell.reverse != adjusting:
                return False

            if cell.foreground != INACTIVE_FRAME_FOREGROUND:
                return False

            if cell.background != FRAME_BACKGROUND:
                return False

        return True

    def expect_splitter(width, adjusting=False):
        return desktop_expect(
            lambda rows: splitter_at(
                rows, width, adjusting
            ),
            "vertical separator at column %d, adjusting=%s"
            % (width, adjusting),
        )

    def splitter_drag(start, target, confirm):
        def step(session):
            session.wait(
                lambda rows: splitter_at(rows, start),
                "confirmed separator before drag",
                mode="ready",
            )

            session.boundary("arm vertical separator")
            mouse_report(session, 0, 10, start)

            session.wait(
                lambda rows: splitter_at(rows, start, True),
                "separator captured without changing width",
            )

            session.boundary("drag vertical separator")
            mouse_report(session, 32, 12, target)

            session.wait(
                lambda rows: splitter_at(rows, target, True),
                "provisional separator width",
            )

            if confirm:
                session.boundary("confirm separator")
                mouse_report(
                    session, 0, 12, target, release=True
                )

                session.wait(
                    lambda rows: splitter_at(rows, target),
                    "confirmed new separator width",
                )

            else:
                session.boundary("cancel separator adjustment")
                session.send(session.keys["escape"])

                session.wait(
                    lambda rows: splitter_at(rows, start),
                    "cancel restored confirmed width",
                )

                # A release after cancellation must not reactivate
                # or retarget another control.
                mouse_report(
                    session, 0, 12, target, release=True
                )

        return step

    def splitter_keyboard(start, target, confirm):
        def step(session):
            session.wait(
                lambda rows: splitter_at(rows, start, True),
                "keyboard separator adjustment",
                mode="ready",
            )

            delta = target - start
            key = "right" if delta > 0 else "left"

            for offset in range(1, abs(delta) + 1):
                expected = start + (
                    offset if delta > 0 else -offset
                )

                session.boundary("keyboard separator step")
                session.send(session.keys[key])

                session.wait(
                    lambda rows, width=expected:
                        splitter_at(rows, width, True),
                    "keyboard candidate width %d" % expected,
                )

            session.boundary("finish keyboard adjustment")

            if confirm:
                session.send(session.keys["enter"])
                expected = target
            else:
                session.send(session.keys["escape"])
                expected = start

            session.wait(
                lambda rows: splitter_at(rows, expected),
                "final keyboard separator width",
            )

        return step

    def vertical_tab_splitter():
        files = {
            "a.txt": b"alpha\n",
            "b.txt": b"beta\n",
        }

        d = h.directory("vertical-tab-splitter", files)

        steps = [desktop_ready("a.txt")]
        steps += desktop_open("b.txt", "b.txt")

        steps += [
            command("vertical"),

            # W=100: min(30, floor(W/3)) == 30.
            expect_splitter(30),

            splitter_drag(30, 38, True),
            splitter_drag(38, 45, False),

            command("horizontal"),
            desktop_active("b.txt"),

            command("vertical"),
            expect_splitter(38),

            command("sidebar"),
            splitter_keyboard(38, 41, True),

            command("sidebar"),
            splitter_keyboard(41, 39, False),

            command("horizontal"),
            desktop_active("b.txt"),

            command("next"),
            desktop_active("a.txt"),

            command("vertical"),
            expect_splitter(41),

            QUIT,
        ]

        result = h.interactive(
            "vertical-tab-splitter",
            h.host(fs=d) + ["Main", "a.txt"],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_bytes(d, files)

    # ------------------------------------------------------------
    # Window geometry and layout.
    # ------------------------------------------------------------

    def window_header(rows, name, row, column,
                      width, active, maximized=False):
        if not desktop_bar(rows):
            return False

        if not 1 <= row <= len(rows):
            return False

        start = column - 1
        end = start + width
        line = rows.cells[row - 1]

        if start < 0 or end > len(line):
            return False

        segment = line[start:end]

        edge = (
            ACTIVE_FRAME_FOREGROUND if active
            else INACTIVE_FRAME_FOREGROUND
        )

        foreground = (
            ACTIVE_FOREGROUND if active
            else INACTIVE_TITLE_FOREGROUND
        )

        background = (
            ACTIVE_BACKGROUND if active
            else INACTIVE_TITLE_BACKGROUND
        )

        if segment[0].text not in ("+", "┌"):
            return False

        if segment[-1].text not in ("+", "┐"):
            return False

        if not all(
            styled(cell, edge, FRAME_BACKGROUND)
            for cell in (segment[0], segment[-1])
        ):
            return False

        band = segment[1:-1]

        if not all(
            styled(cell, foreground, background)
            for cell in band
        ):
            return False

        caption = "".join(
            cell.text for cell in band[:-6]
        ).strip()

        controls = "".join(
            cell.text for cell in band[-6:]
        )

        # Only the two public, admitted control families.
        # Both preserve exact three-cell control regions.
        expected = (
            (" ▣  × ", " v  x ")
            if maximized
            else (" □  × ", " ^  x ")
        )

        return (
            caption == name
            and controls in expected
        )

    def window_bottom(rows, row, column):
        if not 1 <= row <= len(rows):
            return False

        line = rows.cells[row - 1]

        if not 1 <= column <= len(line):
            return False

        cell = line[column - 1]

        return (
            cell.text in ("+", "┘")
            and styled(
                cell,
                ACTIVE_FRAME_FOREGROUND,
                FRAME_BACKGROUND,
            )
        )

    def editor_resize_grip(rows, row, column):
        if not 1 <= row <= len(rows):
            return False

        line = rows.cells[row - 1]

        if not 1 <= column <= len(line):
            return False

        return line[column - 1].text in ("◢", "+")

    def layout_matches(rows, layout):
        if layout == "tileHorizontal":
            return (
                window_header(rows, "a.txt", 2, 1, 100, False)
                and window_header(rows, "b.txt", 17, 1, 100, True)
            )

        if layout in ("tileVertical", "tileGrid"):
            return (
                window_header(rows, "a.txt", 2, 1, 50, False)
                and window_header(rows, "b.txt", 2, 51, 50, True)
            )

        if layout == "cascade":
            return (
                window_header(rows, "a.txt", 2, 1, 99, False)
                and window_header(rows, "b.txt", 3, 2, 99, True)
            )

        if layout == "maximized":
            return (
                window_header(
                    rows, "b.txt", 2, 1, 100,
                    True, maximized=True,
                )
                and not any(
                    "a.txt" in row
                    for row in rows[1:-1]
                )
            )

        raise ValueError("Unknown arrangement: " + layout)

    def expect_layout(layout):
        return desktop_expect(
            lambda rows: layout_matches(rows, layout),
            "window arrangement " + layout,
        )

    def window_arrangements():
        files = {
            "a.txt": b"alpha document\n",
            "b.txt": b"beta document\n",
        }

        d = h.directory("window-arrangements", files)

        steps = [desktop_ready("a.txt")]
        steps += desktop_open("b.txt", "b.txt")

        steps += [
            command("tileHorizontal"),
            expect_layout("tileHorizontal"),

            command("tileGrid"),
            expect_layout("tileGrid"),

            command("cascade"),
            expect_layout("cascade"),

            command("tileVertical"),
            expect_layout("tileVertical"),

            command("maximize"),
            expect_layout("maximized"),

            command("restore"),
            expect_layout("tileVertical"),

            command("horizontal"),
            desktop_active("b.txt"),

            command("next"),
            desktop_active("a.txt"),

            QUIT,
        ]

        result = h.interactive(
            "window-arrangements",
            h.host(fs=d) + ["Main", "a.txt"],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_bytes(d, files)

    # ------------------------------------------------------------
    # Real title and grip dragging.
    # ------------------------------------------------------------

    def move_second_window(confirm):
        def step(session):
            session.wait(
                lambda rows: layout_matches(
                    rows, "tileVertical"
                ),
                "original tiled windows",
                mode="ready",
            )

            # The active second window starts at column 51.
            # Its title is visible at column 53.
            session.boundary("drag active window title")

            mouse_report(session, 0, 2, 53)
            mouse_report(session, 32, 2, 48)

            session.wait(
                lambda rows: window_header(
                    rows, "b.txt", 2, 46, 50, True
                ),
                "window moved five columns left",
            )

            if confirm:
                mouse_report(
                    session, 0, 2, 48, release=True
                )

            else:
                session.boundary("cancel provisional move")
                session.send(session.keys["escape"])

                session.wait(
                    lambda rows: layout_matches(
                        rows, "tileVertical"
                    ),
                    "original tiled layout restored",
                )

                mouse_report(
                    session, 0, 2, 48, release=True
                )

        return step

    def shrink_second_window(session):
        session.wait(
            lambda rows: (
                window_header(
                    rows, "b.txt", 2, 46, 50, True
                )
                and window_bottom(rows, 31, 95)
                and editor_resize_grip(rows, 30, 94)
            ),
            "moved window and exact EditorView resize grip",
            mode="ready",
        )

        session.boundary("drag bottom-right resize grip")

        mouse_report(session, 0, 30, 94)
        mouse_report(session, 32, 26, 89)

        session.wait(
            lambda rows: (
                window_header(
                    rows, "b.txt", 2, 46, 45, True
                )
                and window_bottom(rows, 27, 90)
                and editor_resize_grip(rows, 26, 89)
            ),
            "window shrunk by four rows and five columns",
        )

        mouse_report(session, 0, 26, 89, release=True)

    def window_mouse_gestures():
        files = {
            "a.txt": b"alpha\n",
            "b.txt": b"beta\n",
        }

        d = h.directory("window-mouse-gestures", files)

        steps = [desktop_ready("a.txt")]
        steps += desktop_open("b.txt", "b.txt")

        steps += [
            command("tileVertical"),
            expect_layout("tileVertical"),

            move_second_window(False),
            move_second_window(True),

            shrink_second_window,

            command("maximize"),
            expect_layout("maximized"),

            command("restore"),

            desktop_expect(
                lambda rows: (
                    window_header(
                        rows, "b.txt", 2, 46, 45, True
                    )
                    and window_bottom(rows, 27, 90)
                ),
                "confirmed free rectangle survives maximize",
            ),

            QUIT,
        ]

        result = h.interactive(
            "window-mouse-gestures",
            h.host(fs=d) + ["Main", "a.txt"],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_bytes(d, files)

    # ------------------------------------------------------------
    # Independent editor viewport, wheel and selection drag.
    # ------------------------------------------------------------

    def visible_first_line(rows, marker):
        return (
            len(rows) >= 4
            and desktop_bar(rows)
            and marker in rows[2]
        )

    def scroll_three(session):
        session.wait(
            lambda rows: visible_first_line(
                rows, "ROW001"
            ),
            "initial first logical line",
            mode="ready",
        )

        session.boundary("scroll editor down three lines")

        mouse_report(session, 65, 3, 20)

        session.wait(
            lambda rows: visible_first_line(
                rows, "ROW004"
            ),
            "wheel advanced exactly three logical lines",
        )

    def drag_editor_selection(session):
        rows = session.frame()

        check(
            visible_first_line(rows, "Xabcdefghij"),
            "caret edit did not reveal first logical line",
        )

        # ASCII fixture: character offsets correspond to cells.
        start = rows[2].index("abcdefghij") + 1

        # From the boundary before b to the boundary before f:
        # exactly bcde.
        left = start + 1
        right = start + 5

        session.boundary("select exact bcde using mouse drag")

        mouse_report(session, 0, 3, left)
        mouse_report(session, 32, 3, right)
        mouse_report(session, 0, 3, right, release=True)

    def editor_scroll_and_selection():
        first = b"".join(
            ("abcdefghij ROW%03d\n" % index).encode("ascii")
            for index in range(1, 61)
        )

        second = b"independent document\n"

        d = h.directory(
            "editor-scroll-and-selection",
            {"a.txt": first, "b.txt": second},
        )

        steps = [
            desktop_ready("a.txt"),
            scroll_three,
        ]

        steps += desktop_open("b.txt", "b.txt")

        steps += [
            desktop_expect(
                lambda rows: visible_first_line(
                    rows, "independent document"
                ),
                "second document starts at its own viewport",
            ),

            command("next"),
            desktop_active("a.txt"),

            desktop_expect(
                lambda rows: visible_first_line(
                    rows, "ROW004"
                ),
                "first document retained its scrolled viewport",
            ),

            # Independent scrolling must not move the caret.
            # Typing reveals the original caret on line one.
            text("X"),

            desktop_expect(
                lambda rows: visible_first_line(
                    rows, "Xabcdefghij"
                ),
                "typing revealed original caret",
            ),

            drag_editor_selection,
            text("Z"),

            desktop_expect(
                lambda rows: visible_first_line(
                    rows, "XaZfghij"
                ),
                "drag selection replaced exactly bcde",
            ),

            command("save"),
            successful_save("a.txt"),

            QUIT,
        ]

        result = h.interactive(
            "editor-scroll-and-selection",
            h.host(fs=d) + ["Main", "a.txt"],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)

        verify_bytes(d, {
            "a.txt": b"XaZfghij ROW001\n"
                     + first.split(b"\n", 1)[1],
            "b.txt": second,
        })

    # ------------------------------------------------------------
    # Close exact inactive dirty member by its visible tab control.
    # ------------------------------------------------------------

    def click_dirty_inactive_close(session):
        rows = session.frame()

        check(
            active_tab(rows, "b.txt"),
            "second document must remain active",
        )

        matches = []
        cells = rows.cells[1]
        left = 0

        for right, cell in enumerate(cells):
            if cell.text != "|":
                continue

            face = cells[left:right + 1]

            caption = "".join(
                item.text for item in face[:-2]
            ).strip()

            if (
                len(face) >= 3
                and caption == "* a.txt"
                and face[-2].text in ("×", "x")
                and all(
                    styled(
                        item,
                        INACTIVE_TAB_FOREGROUND,
                        INACTIVE_TAB_BACKGROUND,
                    )
                    for item in face
                )
            ):
                # right is the zero-based separator column.
                # The preceding cell is the close control.
                matches.append(right)

            left = right + 1

        check(
            len(matches) == 1,
            "exact inactive dirty close control not visible",
        )

        column = matches[0]

        mouse_click(session, 2, column)

    def inactive_tab_close():
        files = {
            "a.txt": b"alpha\n",
            "b.txt": b"beta\n",
        }

        d = h.directory("inactive-tab-close", files)

        def exact_confirmation(session):
            def predicate(rows):
                region = confirmation_region(rows)

                return (
                    bool(region)
                    and active_tab(rows, "b.txt")
                    and any("* a.txt" in row for row in region)
                    and button_labels(region)
                        == ["Save", "Discard", "Cancel"]
                )

            session.wait(
                predicate,
                "complete confirmation for exact inactive document",
                mode="ready",
            )

        def cancelled(session):
            session.wait(
                lambda rows: (
                    editing(rows)
                    and active_tab(rows, "b.txt")
                    and "* a.txt" in rows[1]
                ),
                "cancel retained exact inactive dirty document",
                mode="ready",
            )

            verify_bytes(d, files)

        steps = [
            desktop_ready("a.txt"),
            text("X"),
            desktop_active("* a.txt"),
        ]

        steps += desktop_open("b.txt", "b.txt")

        steps += [
            click_dirty_inactive_close,
            exact_confirmation,

            keys("escape"),
            cancelled,

            # Verify that cancellation preserved the actual edited
            # model, not merely its membership and dirty caption.
            command("next"),
            desktop_active("* a.txt"),

            desktop_expect(
                lambda rows: visible_first_line(rows, "Xalpha"),
                "cancel preserved exact unsaved document text",
            ),

            command("next"),
            desktop_active("b.txt"),

            click_dirty_inactive_close,
            exact_confirmation,

            DISCARD,

            desktop_expect(
                lambda rows: (
                    editing(rows)
                    and active_tab(rows, "b.txt")
                    and "a.txt" not in rows[1]
                ),
                "discard removed only the inactive target",
            ),

            QUIT,
        ]

        result = h.interactive(
            "inactive-tab-close",
            h.host(fs=d) + ["Main", "a.txt"],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_bytes(d, files)

    # ------------------------------------------------------------
    # Public FileChooser: actual terminal input and filesystem
    # effects, never application-internal widget inspection.
    # ------------------------------------------------------------

    # Rich FileChooser Location witnesses. Without location metadata the
    # chooser shows the portable relative directory (`.` for the granted
    # root) followed by "(absolute unavailable)"; it never invents `/` or
    # any absolute root. With metadata it shows the caller-supplied
    # absolute location verbatim. Geometry must be wide enough for the
    # complete expected text; truncation is never accepted here.
    UNAVAILABLE = "(absolute unavailable)"

    def location_text(rows, title):
        region = overlay_region(rows, title)

        if not region:
            return None

        if button_labels(region) != [
            "Open" if title == "Open file" else "Save As",
            "Cancel",
        ]:
            return None

        shown = [
            row.split("Location: ", 1)[1].rstrip("│ ")
            for row in region
            if "Location: " in row
        ]

        return shown[0] if len(shown) == 1 else None

    def chooser_at(rows, title, location, absolute=False):
        shown = location_text(rows, title)

        if shown is None:
            return False

        if absolute:
            return shown == location

        relative = location or "."

        return (
            shown.endswith(" " + UNAVAILABLE)
            and shown[:-len(UNAVAILABLE)].rstrip() == relative
        )

    def expect_chooser(title, location, absolute=False,
                       mode="transition"):
        return desktop_expect(
            lambda rows: chooser_at(
                rows, title, location, absolute
            ),
            "chooser %s at %s%s" % (
                title, location,
                "" if absolute else " " + UNAVAILABLE,
            ),
            mode=mode,
        )

    def chooser_geometry(rows, title):
        region = overlay_region(rows, title)

        check(
            bool(region),
            "expected complete chooser: " + title,
        )

        height = len(region.cells)
        width = len(region.cells[0])

        matches = []

        for top, line in enumerate(rows.cells):
            for left in range(len(line) - width + 1):
                if (
                    line[left:left + width]
                    == region.cells[0]
                ):
                    matches.append((top, left))

        check(
            len(matches) == 1,
            "chooser origin is not unique",
        )

        top, left = matches[0]

        return region, top, left, height, width

    def chooser_location_row(region):
        """The Location row: modern overlays may inset their content by one
        blank row below the title band."""
        matches = [index for index, row in enumerate(region)
                   if "Location: " in row]
        check(len(matches) == 1, "chooser Location row is not unique")
        return matches[0]

    def chooser_name_is(rows, title, value):
        region = overlay_region(rows, title)

        if not region:
            return False

        # The Name field occupies the fifth row from
        # the bottom, above diagnostic and buttons.
        line = region[-5]

        if not line.startswith("│ Name "):
            return False

        field = line[len("│ Name "):-1]

        # The reserved caret cell is presentation data.
        field = field.replace("|", "", 1)

        return field.strip() == value

    def expect_chooser_name(title, value, mode="transition"):
        return desktop_expect(
            lambda rows: chooser_name_is(
                rows, title, value
            ),
            "chooser Name is " + repr(value),
            mode=mode,
        )

    def chooser_diagnostic(title, message):
        def predicate(rows):
            region = overlay_region(rows, title)

            return (
                bool(region)
                and message in region[-4]
            )

        return desktop_expect(
            predicate,
            "chooser diagnostic: " + message,
        )

    def chooser_click_entry(title, caption):
        def step(session):
            rows = session.frame()

            region, top, left, height, width = (
                chooser_geometry(rows, title)
            )

            matches = []

            # The Files list is bordered and has its
            # own vertical scrollbar column.
            for index in range(4, height - 6):
                cells = region.cells[index]

                # The overlay may inset the list by one blank column
                # before its own right border.
                edge = -3 if cells[-2].text == " " else -2

                if (
                    cells[1].text != "│"
                    or cells[edge].text != "│"
                ):
                    continue

                face = "".join(
                    cell.text
                    for cell in cells[2:edge - 1]
                )

                if face.rstrip() == caption:
                    matches.append(index)

            check(
                len(matches) == 1,
                "exact Files entry not visible: "
                + caption,
            )

            mouse_click(
                session,
                top + matches[0] + 1,
                left + 3,
            )

        return step

    def chooser_click_button(title, label):
        def step(session):
            rows = session.frame()

            region, top, left, height, width = (
                chooser_geometry(rows, title)
            )

            line = region.cells[-3]
            matches = []

            for start in range(len(line)):
                end = start + len(label)

                if end > len(line):
                    continue

                face = line[start:end]

                if "".join(
                    cell.text for cell in face
                ) != label:
                    continue

                if all(
                    styled(
                        cell,
                        BUTTON_FOREGROUND,
                        BUTTON_BACKGROUND,
                    )
                    or styled(
                        cell,
                        SELECTED_FOREGROUND,
                        SELECTED_BACKGROUND,
                    )
                    for cell in face
                ):
                    matches.append(start)

            check(
                len(matches) == 1,
                "exact chooser Button not visible: "
                + label,
            )

            mouse_click(
                session,
                top + height - 2,
                left + matches[0] + 1,
            )

        return step

    def chooser_click_up(title):
        def step(session):
            rows = session.frame()

            region, top, left, _, _ = (
                chooser_geometry(rows, title)
            )

            row = chooser_location_row(region)
            line = region.cells[row]

            matches = [
                index
                for index, cell in enumerate(line)
                if cell.text in ("↑", "^")
                and (
                    styled(
                        cell,
                        BUTTON_FOREGROUND,
                        BUTTON_BACKGROUND,
                    )
                    or styled(
                        cell,
                        SELECTED_FOREGROUND,
                        SELECTED_BACKGROUND,
                    )
                )
            ]

            check(
                len(matches) == 1,
                "enabled Up control not visible",
            )

            mouse_click(
                session,
                top + row + 1,
                left + matches[0] + 1,
            )

        return step

    def chooser_fixture(name):
        directory = h.directory(
            name, {"a.txt": b"original\n"}
        )

        os.mkdir(
            os.path.join(directory, "examples")
        )

        with open(
            os.path.join(
                directory, "examples", "sample.txt"
            ),
            "wb",
        ) as handle:
            handle.write(b"nested\n")

        return directory

    def verify_chooser_fixture(directory):
        check(
            read(directory, "a.txt") == b"original\n",
            "original file changed",
        )

        check(
            read(
                directory, "examples/sample.txt"
            ) == b"nested\n",
            "nested source changed",
        )

    def chooser_focus_is(rows, title, part):
        region = overlay_region(rows, title)

        if not region:
            return False

        if part == "Files":
            # The focused ListBox uses the complete
            # active border rendition.
            row = chooser_location_row(region) + 2
            border = region.cells[row][1]

            return (
                "Files" in region[row]
                and border.text in ("┌", "+")
                and styled(
                    border,
                    ACTIVE_FOREGROUND,
                    ACTIVE_BACKGROUND,
                )
            )

        if part == "Up":
            return any(
                cell.text in ("↑", "^")
                and styled(
                    cell,
                    SELECTED_FOREGROUND,
                    SELECTED_BACKGROUND,
                )
                for cell in region.cells[chooser_location_row(region)]
            )

        if part in ("Open", "Cancel"):
            line = region.cells[-3]
            matches = []

            for start in range(
                len(line) - len(part) + 1
            ):
                face = line[
                    start:start + len(part)
                ]

                if "".join(
                    cell.text for cell in face
                ) == part:
                    matches.append(face)

            return (
                len(matches) == 1
                and all(
                    styled(
                        cell,
                        SELECTED_FOREGROUND,
                        SELECTED_BACKGROUND,
                    )
                    for cell in matches[0]
                )
            )

        raise ValueError("Unknown chooser part: " + part)

    def chooser_tab_to(title, part):
        def step(session):
            session.boundary(
                "chooser Tab to " + part
            )

            session.send(session.keys["tab"])

            session.wait(
                lambda rows: chooser_focus_is(
                    rows, title, part
                ),
                "chooser focus: " + part,
            )

        return step

    def chooser_keyboard(profile="basic"):
        check(
            profile in ("basic", "desktop"),
            "unknown chooser keyboard profile",
        )

        name = (
            "chooser-keyboard"
            if profile == "basic"
            else "chooser-desktop-home"
        )

        directory = chooser_fixture(name)

        # ProtosEdit's explicit keyboard-only mode
        # acquires basic keys. Native Home belongs
        # to the desktop profile.
        selection_key = (
            "down" if profile == "basic" else "home"
        )

        guest = ["Main", "a.txt"]

        if profile == "basic":
            guest = [
                "Main", "--mouse=none", "a.txt",
            ]

        steps = [
            desktop_ready("a.txt"),

            command("open"),
            expect_chooser("Open file", "."),

            # The initial focus belongs to Name.
            text("examples/"),
            keys("enter"),

            expect_chooser(
                "Open file", "examples"
            ),

            # Navigation refreshes the same compound
            # chooser and returns focus to Name.
            #
            # Name -> Open -> Cancel -> Up -> Files.
            chooser_tab_to("Open file", "Open"),
            chooser_tab_to("Open file", "Cancel"),
            chooser_tab_to("Open file", "Up"),
            chooser_tab_to("Open file", "Files"),

            keys(selection_key),

            expect_chooser_name(
                "Open file", "sample.txt"
            ),

            keys("enter"),

            desktop_active(
                "examples/sample.txt"
            ),

            desktop_expect(
                lambda rows: visible_first_line(
                    rows, "nested"
                ),
                "opened exact nested regular file",
            ),

            QUIT,
        ]

        result = h.interactive(
            name,
            h.host(fs=directory) + guest,
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_chooser_fixture(directory)

    def chooser_mouse_navigation():
        name = "chooser-mouse-navigation"
        directory = chooser_fixture(name)

        steps = [
            desktop_ready("a.txt"),

            command("open"),
            expect_chooser("Open file", "."),

            chooser_click_entry(
                "Open file", "examples/"
            ),

            expect_chooser_name(
                "Open file", "examples/"
            ),

            chooser_click_button(
                "Open file", "Open"
            ),

            expect_chooser(
                "Open file", "examples"
            ),

            chooser_click_up("Open file"),

            expect_chooser("Open file", "."),

            chooser_click_entry(
                "Open file", "examples/"
            ),

            expect_chooser_name(
                "Open file", "examples/"
            ),

            chooser_click_button(
                "Open file", "Open"
            ),

            expect_chooser(
                "Open file", "examples"
            ),

            chooser_click_entry(
                "Open file", "sample.txt"
            ),

            expect_chooser_name(
                "Open file", "sample.txt"
            ),

            chooser_click_button(
                "Open file", "Open"
            ),

            desktop_active(
                "examples/sample.txt"
            ),

            desktop_expect(
                lambda rows: visible_first_line(
                    rows, "nested"
                ),
                "mouse opened exact nested file",
            ),

            QUIT,
        ]

        result = h.interactive(
            name,
            h.host(fs=directory) + [
                "Main", "a.txt",
            ],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_chooser_fixture(directory)

    def chooser_unicode_save_as():
        name = "chooser-unicode-save-as"
        directory = chooser_fixture(name)

        target = "caf\u00e9\u754c.txt"
        relative = "examples/" + target

        steps = [
            desktop_ready("a.txt"),
            text("X"),

            command("saveAs"),

            expect_chooser("Save As", "."),

            # Save As starts with the existing
            # exact relative filename.
            keys("end"),
            keys(*["backspace"] * 5),

            text("examples/"),
            keys("enter"),

            expect_chooser("Save As", "examples"),

            text(target),
            keys("enter"),

            successful_save(relative),

            QUIT,
        ]

        result = h.interactive(
            name,
            h.host(fs=directory) + [
                "Main", "a.txt",
            ],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_chooser_fixture(directory)

        check(
            read(directory, relative)
                == b"Xoriginal\n",
            "exact Unicode target was not published",
        )

        check(
            sorted(os.listdir(
                os.path.join(directory, "examples")
            )) == sorted([
                "sample.txt", target,
            ]),
            "unexpected staging or normalized name",
        )

    def chooser_invalid_navigation():
        name = "chooser-invalid-navigation"
        directory = chooser_fixture(name)

        steps = [
            desktop_ready("a.txt"),

            command("open"),
            expect_chooser("Open file", "."),

            text("../"),
            keys("enter"),

            chooser_diagnostic(
                "Open file",
                "Enter a nonempty portable relative path",
            ),

            keys("end"),
            keys(*["backspace"] * 3),

            text("missing/"),
            keys("enter"),

            chooser_diagnostic(
                "Open file",
                "Directory observation unavailable",
            ),

            # Failed navigation must preserve the
            # previously admitted location and Name.
            lambda session: check(
                chooser_at(
                    session.frame(), "Open file", "."
                ),
                "failed navigation changed directory",
            ),

            lambda session: check(
                chooser_name_is(
                    session.frame(),
                    "Open file",
                    "missing/",
                ),
                "failed navigation changed Name",
            ),

            keys("escape"),
            expect(rb"Cancelled"),

            QUIT,
        ]

        result = h.interactive(
            name,
            h.host(fs=directory) + [
                "Main", "a.txt",
            ],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_chooser_fixture(directory)

        check(
            sorted(os.listdir(directory))
                == ["a.txt", "examples"],
            "invalid navigation changed filesystem",
        )

    def chooser_reject_link():
        name = "chooser-reject-link"
        directory = chooser_fixture(name)

        os.symlink(
            "a.txt",
            os.path.join(directory, "link.txt"),
        )

        steps = [
            desktop_ready("a.txt"),

            command("open"),
            expect_chooser("Open file", "."),

            # The listing is not authority. Even a
            # valid typed Path must undergo the
            # application's current filesystem check.
            text("link.txt"),
            keys("enter"),

            expect(rb"Cannot (open|inspect) link.txt"),

            lambda session: check(
                active_tab(
                    session.frame(), "a.txt"
                ),
                "link unexpectedly changed active document",
            ),

            QUIT,
        ]

        result = h.interactive(
            name,
            h.host(fs=directory) + [
                "Main", "a.txt",
            ],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_chooser_fixture(directory)

        check(
            os.path.islink(
                os.path.join(directory, "link.txt")
            ),
            "link was replaced",
        )

        check(
            os.readlink(
                os.path.join(directory, "link.txt")
            ) == "a.txt",
            "link target changed",
        )

    def chooser_resize_and_cancel():
        name = "chooser-resize-and-cancel"
        directory = chooser_fixture(name)

        def shrink(session):
            session.boundary(
                "hide chooser at unfit geometry"
            )

            session.resize(1, 3)
            session.drain(ESCAPE_PAUSE)

            check(
                session.process.poll() is None,
                "chooser resize terminated process",
            )

        def recover(session):
            session.boundary(
                "restore chooser geometry"
            )

            session.resize(32, 100)

            session.wait(
                lambda rows: (
                    chooser_at(
                        rows, "Open file", "examples"
                    )
                    and chooser_name_is(
                        rows, "Open file", "sample.txt"
                    )
                ),
                "same directory and Name recovered",
                mode="redraw",
            )

        steps = [
            desktop_ready("a.txt"),

            command("open"),
            expect_chooser("Open file", "."),

            text("examples/"),
            keys("enter"),

            expect_chooser(
                "Open file", "examples"
            ),

            text("sample.txt"),

            shrink,

            # Hidden input must neither accept nor
            # activate the background document.
            keys("enter"),

            recover,

            chooser_click_button(
                "Open file", "Cancel"
            ),

            expect(rb"Cancelled"),

            lambda session: check(
                active_tab(
                    session.frame(), "a.txt"
                ),
                "cancel did not retain active document",
            ),

            QUIT,
        ]

        result = h.interactive(
            name,
            h.host(fs=directory) + [
                "Main", "a.txt",
            ],
            steps,
            rows=32,
            columns=100,
        )

        ended(result)
        verify_chooser_fixture(directory)

    # ------------------------------------------------------------
    # TOOL022: managed cursor, rich editing, prompts, chooser
    # directories, launcher location, Save As recovery and timing.
    # Physical cursor cells are observed through libvterm. Cursor
    # shape is evidenced only by emitted DECSCUSR requests, which
    # show what was requested, never what a real terminal drew.
    # ------------------------------------------------------------

    shape_request = re.compile(rb"\x1b\[([0-6]) q")

    # Native DECSCUSR codes requested for each logical caret style.
    # Overwrite must be a steady block (2); a blinking block is not
    # acceptable evidence of steady Overwrite.
    SHAPE_CODES = {"barUnderline": 6, "bar": 6, "blinkingBar": 5, "block": 2}

    def raw_output(result):
        with open(result["pty_path"], "rb") as handle:
            return handle.read()

    def shape_requests(result):
        """Every shape request of the whole transcript: a diagnostic
        summary only, never transition evidence."""
        return [
            int(match.group(1))
            for match in shape_request.finditer(raw_output(result))
        ]

    def requires_visibility_capabilities():
        if not (h.keys.civis and h.keys.cnorm):
            raise NotRun("terminfo %s lacks civis/cnorm; cursor visibility "
                         "requests are unobservable" % h.options.term)

    def cursor_restored(result):
        """Requested visibility restoration after termination."""
        data = raw_output(result)
        offset = result.get("termination_offset")
        if offset is None or not 0 <= offset <= len(data):
            return False
        if not h.keys.civis or not h.keys.cnorm:
            return False
        if data.find(h.keys.civis, 0, offset) < 0:
            return False
        restored = data.rfind(h.keys.cnorm)
        hidden = data.rfind(h.keys.civis)
        return restored >= offset and restored > hidden


    def locate(rows, fragment):
        found = []
        for row, line in enumerate(rows.cells):
            for column in range(len(line) - len(fragment) + 1):
                if all(
                    line[column + index].text == scalar
                    for index, scalar in enumerate(fragment)
                ):
                    found.append((row, column))
        return found

    def requires_insert_key():
        if "insert" not in h.keys.map:
            raise NotRun("terminfo %s lacks kich1 (Insert)" % h.options.term)

    def window_codes(window):
        return [int(m.group(1)) for m in shape_request.finditer(window)]

    def cursor_at(description, send, fragment, offset, style=None,
                  indicator=None, from_start=False):
        """Sends input, then waits for the completed frame in which the
        unique visible ASCII `fragment` is shown with the managed cursor
        `offset` cells into it. Evidence is taken only from the bytes
        received since this step's own boundary (or since launch for the
        initial publication), so unrelated earlier or later requests
        cannot satisfy it.

        Native shape profile: the libvterm cursor cell must match and, when
        `style` is given, the last shape request in the window must be its
        DECSCUSR code. Degraded profile: the expected lead cell must be
        reversed, the previous reverse mark withdrawn, and no
        normal-visibility request may appear in the window."""
        def step(session):
            start = 0 if from_start else len(session.raw)
            session.boundary(description)
            if send is not None:
                send(session)
            previous = getattr(session, "reverse_cell", None)

            def predicate(rows):
                found = locate(rows, fragment)
                if len(found) != 1:
                    return False
                cell = (found[0][0], found[0][1] + offset)
                if indicator is not None and not any(
                        indicator in row for row in rows):
                    return False
                window = bytes(session.raw[start:])
                if h.keys.shapes:
                    if session.observer.cursor_position() != cell:
                        return False
                    if send is not None or from_start:
                        visible = window.rfind(h.keys.cnorm)
                        hidden = window.rfind(h.keys.civis)
                        if visible < 0 or visible <= hidden:
                            return False
                    if style is not None:
                        codes = window_codes(window)
                        if not codes or codes[-1] != SHAPE_CODES[style]:
                            return False
                    return True
                line = rows.cells[cell[0]]
                if not line[cell[1]].reverse:
                    return False
                if previous is not None and previous != cell:
                    if rows.cells[previous[0]][previous[1]].reverse:
                        return False
                if h.keys.cnorm and h.keys.cnorm in window:
                    return False
                session.pending_reverse = cell
                return True

            session.wait(predicate, description,
                         mode="ready" if send is None else "redraw")
            if not h.keys.shapes:
                session.reverse_cell = session.pending_reverse
        return step

    def cursor_suppressed(description, send, ready_predicate):
        """Sends input and waits for `ready_predicate`; then requires that
        no eligible cursor is presented: a hide request in the window
        (native profile) or withdrawal of the previous reverse mark
        (degraded profile)."""
        def step(session):
            start = len(session.raw)
            session.boundary(description)
            send(session)
            previous = getattr(session, "reverse_cell", None)

            def predicate(rows):
                if not ready_predicate(rows):
                    return False
                window = bytes(session.raw[start:])
                if h.keys.shapes:
                    hidden = window.rfind(h.keys.civis)
                    return hidden >= 0 and window.find(h.keys.cnorm, hidden) < 0
                return previous is None or not rows.cells[
                    previous[0]][previous[1]].reverse

            session.wait(predicate, description, mode="redraw")
            session.reverse_cell = None
        return step

    def send_text(value):
        return lambda session: session.send(value.encode("utf-8"))

    def send_keys(*names):
        def send(session):
            for name in names:
                session.send(session.keys[name])
        return send

    def prompt_open(title):
        return desktop_expect(
            lambda rows: bool(prompt_region(rows))
            and bool(overlay_region(rows, title)),
            "rich prompt " + title,
        )

    def profile_detail():
        if h.keys.shapes:
            return ("native shape profile: libvterm cursor cells observed; "
                    "shape and visibility are requested, not observed")
        return ("degraded profile: reverse lead cells observed with the "
                "cursor hidden; native steady/blinking shapes are not "
                "physically demonstrable here")

    def managed_caret_overwrite():
        requires_insert_key()
        requires_visibility_capabilities()
        d = h.directory("managed-caret-overwrite", {"a.txt": b"abc\n"})
        steps = [
            ready,
            cursor_at("initial Insert publication", None, "abc", 0,
                      style="barUnderline", indicator="INS",
                      from_start=True),
            cursor_at("type X", send_text("X"), "Xabc", 1),
            cursor_at("Insert toggles Overwrite", send_keys("insert"),
                      "Xabc", 1, style="block", indicator="OVR"),
            cursor_at("overwrite Y", send_text("Y"), "XYbc", 2),
            cursor_at("Insert restores Insert", send_keys("insert"),
                      "XYbc", 2, style="barUnderline", indicator="INS"),
            cursor_at("insert Z", send_text("Z"), "XYZbc", 3),
            command("save"),
            successful_save("a.txt"),
            QUIT,
        ]
        result = h.interactive(
            "managed-caret-overwrite",
            h.host(fs=d) + ["Main", "a.txt"], steps)
        ended(result)
        check(read(d, "a.txt") == b"XYZbc\n",
              "overwrite result %r" % read(d, "a.txt"))
        check(cursor_restored(result),
              "no hide request followed by a normal-visibility request")
        return (PASS, profile_detail() + "; transcript shape requests "
                + repr(sorted(set(shape_requests(result)))))

    def alternative_carets():
        requires_insert_key()
        requires_visibility_capabilities()
        if not h.keys.shapes:
            raise NotRun("terminfo %s declares no native cursor shapes; the "
                         "steady/blinking bar distinction is not physically "
                         "demonstrable (reverse-cell degradation is covered "
                         "by scenario 49)" % h.options.term)
        for preference in ("barUnderline", "bar", "blinkingBar"):
            name = "caret-" + preference
            d = h.directory(name, {"a.txt": b"abc\n"})
            result = h.interactive(
                name,
                h.host(fs=d) + ["Main", "--caret=" + preference, "a.txt"],
                [
                    ready,
                    cursor_at("initial " + preference, None, "abc", 0,
                              style=preference, indicator="INS",
                              from_start=True),
                    cursor_at("Overwrite block", send_keys("insert"),
                              "abc", 0, style="block", indicator="OVR"),
                    cursor_at("restored " + preference, send_keys("insert"),
                              "abc", 0, style=preference, indicator="INS"),
                    QUIT,
                ])
            ended(result)
            check(read(d, "a.txt") == b"abc\n", "toggling changed the file")
            check(cursor_restored(result),
                  "no normal-visibility request after the final hide")
        return (PASS, "native shape requests correlated with frames; "
                "requested, not physically observed")

    def unicode_selection_overwrite():
        requires_insert_key()
        original = "éx界\n".encode("utf-8")
        d = h.directory("unicode-selection-overwrite", {"u.txt": original})
        steps = [
            ready,
            keys("insert"),
            text("a"),
            command("mark"),
            keys("right"),
            text("Z"),
            keys("insert"),
            command("save"),
            successful_save("u.txt"),
            QUIT,
        ]
        result = h.interactive(
            "unicode-selection-overwrite",
            h.host(fs=d) + ["Main", "u.txt"], steps)
        ended(result)
        # Overwrite replaced the whole e + U+0301 grapheme; the selection
        # then took precedence over Overwrite.
        check(read(d, "u.txt") == "aZ界\n".encode("utf-8"),
              "Unicode overwrite result %r" % read(d, "u.txt"))

    def shifted_vertical_selection():
        names = ("shiftUp", "shiftDown", "shiftPageUp", "shiftPageDown")
        missing = [name for name in names if name not in h.keys.map]
        if missing:
            raise NotRun("terminfo %s lacks %s"
                         % (h.options.term, ", ".join(missing)))
        # Typing replaces exactly the selection each key produced.
        cases = (
            ("shiftDown", b"abcd\nefgh\n", ("right", "shiftDown"),
             b"aZfgh\n"),
            ("shiftUp", b"abcd\nefgh\n", ("down", "right", "shiftUp"),
             b"aZfgh\n"),
            ("shiftPageDown", b"abc\ndef\nghi", ("shiftPageDown",),
             b"Zghi"),
            ("shiftPageUp", b"abc\ndef\nghi", ("pageDown", "shiftPageUp"),
             b"Zghi"),
        )
        for key, original, sequence, expected in cases:
            name = "shifted-vertical-" + key
            d = h.directory(name, {"a.txt": original})
            result = h.interactive(
                name, h.host(fs=d) + ["Main", "a.txt"],
                [ready, keys(*sequence), text("Z"), command("save"),
                 successful_save("a.txt"), QUIT])
            ended(result)
            check(read(d, "a.txt") == expected,
                  "%s result %r" % (key, read(d, "a.txt")))

    def control_undo_redo():
        d = h.directory("control-undo-redo", {"a.txt": b"abc\n"})
        steps = [
            ready,
            text("X"),
            desktop_status("MODIFIED"),
            # Ctrl+Z is input, not suspension: the Editor keeps answering.
            keys("ctrlZ"),
            desktop_expect(
                lambda rows: editing(rows)
                and status_line(rows).startswith("Saved | "),
                "Ctrl+Z restores the saved text"),
            keys("ctrlY"),
            desktop_status("MODIFIED"),
            # An open prompt owns the key; the document is unchanged.
            command("find"),
            prompt_open("Find"),
            keys("ctrlZ", "escape"),
            expect("Cancelled"),
            command("save"),
            successful_save("a.txt"),
            QUIT,
        ]
        result = h.interactive(
            "control-undo-redo", h.host(fs=d) + ["Main", "a.txt"], steps,
            rows=32, columns=100)
        ended(result)
        check(read(d, "a.txt") == b"Xabc\n",
              "Ctrl+Z/Ctrl+Y result %r" % read(d, "a.txt"))

    def menu_mouse():
        d = h.directory("menu-mouse", {"a.txt": b"abc\n"})

        def click_heading(heading):
            def step(session):
                rows = session.frame()
                mouse_click(session, 1, rows[0].index(heading) + 1)
                session.wait(
                    lambda rows: selected_heading(rows, heading)
                    and bool(menu_region(rows)),
                    "clicked heading opened " + heading)
            return step

        def click_entry(heading, label):
            def step(session):
                rows = session.frame()
                region = menu_region(rows)
                matches = [index for index, row in enumerate(region)
                           if re.match(r"│ *" + re.escape(label) + r"\b", row)]
                check(len(matches) == 1, "menu entry not unique: " + label)
                # The list starts below the menu bar, at its heading.
                mouse_click(session, matches[0] + 2,
                            rows[0].index(heading) + 2)
            return step

        steps = [
            ready,
            text("X"),
            click_heading("Edit"),
            click_entry("Edit", "Undo"),
            desktop_expect(
                lambda rows: editing(rows)
                and status_line(rows).startswith("Saved | "),
                "clicked Undo restored the saved text"),
            click_heading("Edit"),
            click_entry("Edit", "Redo"),
            desktop_expect(
                lambda rows: editing(rows)
                and status_line(rows).startswith("MODIFIED | "),
                "clicked Redo reapplied the edit"),
            # A press outside only dismisses the menu.
            click_heading("File"),
            lambda session: mouse_click(session, 20, 60),
            desktop_expect(editing, "outside click dismissed the menu"),
            command("save"),
            successful_save("a.txt"),
            QUIT,
        ]
        result = h.interactive(
            "menu-mouse", h.host(fs=d) + ["Main", "a.txt"], steps,
            rows=32, columns=100)
        ended(result)
        check(read(d, "a.txt") == b"Xabc\n",
              "menu mouse result %r" % read(d, "a.txt"))

    def replace_all_dialog():
        requires_visibility_capabilities()
        d = h.directory("replace-all", {"a.txt": b"ab ab\nab\n"})
        steps = [
            ready,
            # Cancel leaves the document unchanged.
            command("replace"),
            prompt_open("Replace"),
            text("ab"),
            keys("tab"),
            text("X"),
            keys("escape"),
            expect("Cancelled"),
            # Field, field, Replace, Replace All: Tab reaches Replace All
            # and Enter activates the focused button, not the default.
            command("replace"),
            prompt_open("Replace"),
            text("ab"),
            keys("tab"),
            text("X"),
            keys("tab", "tab"),
            keys("enter"),
            desktop_status("Replaced 3 matches"),
            # One edit: a single Undo restores the saved text exactly and
            # a single Redo reapplies every replacement.
            command("undo"),
            desktop_expect(
                lambda rows: desktop_bar(rows)
                and status_line(rows).startswith("Saved | "),
                "one Undo restores the saved text"),
            command("redo"),
            desktop_status("MODIFIED"),
            command("save"),
            successful_save("a.txt"),
            QUIT,
        ]
        result = h.interactive(
            "replace-all", h.host(fs=d) + ["Main", "a.txt"], steps,
            rows=32, columns=100)
        ended(result)
        check(read(d, "a.txt") == b"X X\nX\n",
              "Replace All result %r" % read(d, "a.txt"))

    def rich_prompts():
        requires_visibility_capabilities()
        d = h.directory("rich-prompts", {"a.txt": b"one two one\nline2\n"})

        def menu_open(rows):
            return desktop_bar(rows) and selected_heading(rows, "File")

        steps = [
            ready,
            # Focused document editor owns the cursor.
            cursor_at("document caret", None, "one two one", 0,
                      from_start=True),
            # The rich Find field owns it after its unique value.
            command("find"),
            prompt_open("Find"),
            cursor_at("Find field caret", send_text("qz7"), "qz7", 3),
            keys("escape"),
            expect("Cancelled"),
            cursor_at("document caret after cancel", None, "one two one", 0),
            # A menu is not editable: no cursor is presented.
            cursor_suppressed("menu suppresses the cursor",
                              send_keys("escape"), menu_open),
            keys("escape", "escape"),
            desktop_expect(editing, "menu closed"),
            cursor_at("document caret restored", None, "one two one", 0),
            command("find"),
            prompt_open("Find"),
            text("one"),
            keys("enter"),
            desktop_status("Found"),
            command("replace"),
            prompt_open("Replace"),
            text("two"),
            keys("tab"),
            text("2"),
            keys("enter"),
            desktop_status("Replaced one match"),
            command("gotoLine"),
            prompt_open("Go to line"),
            text("2"),
            keys("enter"),
            text("L"),
            command("save"),
            successful_save("a.txt"),
            QUIT,
        ]
        result = h.interactive(
            "rich-prompts", h.host(fs=d) + ["Main", "a.txt"], steps,
            rows=32, columns=100)
        ended(result)
        check(read(d, "a.txt") == b"one 2 one\nLline2\n",
              "prompt edits %r" % read(d, "a.txt"))

    def search_history():
        d = h.directory("search-history", {"a.txt": b"one two\n"})

        def recalled(rows):
            region = prompt_region(rows)
            return (
                bool(region)
                and bool(overlay_region(rows, "Find"))
                and any("two" in row for row in region[1:])
            )

        steps = [
            ready,
            command("find"),
            prompt_open("Find"),
            text("two"),
            keys("enter"),
            desktop_status("Found"),
            command("find"),
            prompt_open("Find"),
            keys("end"),
            keys(*["backspace"] * 3),
            desktop_expect(lambda rows: bool(prompt_region(rows))
                           and not recalled(rows),
                           "empty Find field"),
            keys("down"),
            keys("enter"),
            desktop_expect(recalled,
                           "history recall kept the Find prompt open"),
            keys("escape"),
            expect("Cancelled"),
            QUIT,
        ]
        result = h.interactive(
            "search-history", h.host(fs=d) + ["Main", "a.txt"], steps,
            rows=32, columns=100)
        ended(result)
        check(read(d, "a.txt") == b"one two\n", "search changed the file")

    def chooser_nested_initial():
        name = "chooser-nested-initial"
        directory = chooser_fixture(name)
        steps = [
            desktop_ready("examples/sample.txt"),
            command("open"),
            expect_chooser("Open file", "examples"),
            expect_chooser_name("Open file", ""),
            keys("escape"),
            expect("Cancelled"),
            command("saveAs"),
            expect_chooser("Save As", "examples"),
            expect_chooser_name("Save As", "sample.txt"),
            keys("escape"),
            expect("Cancelled"),
            QUIT,
        ]
        result = h.interactive(
            name, h.host(fs=directory) + ["Main", "examples/sample.txt"],
            steps, rows=32, columns=100)
        ended(result)
        verify_chooser_fixture(directory)

    def launcher_location():
        launcher = os.path.join(REPOSITORY, "bin", "pedit")
        environment = {"PROTOS": h.options.protos}
        base = h.directory("launcher-location")
        unusual = os.path.join(base, "dir é 界 ")
        trailing = os.path.join(base, "lf\n")
        for directory in (unusual, trailing):
            os.mkdir(directory)
            with open(os.path.join(directory, "a.txt"), "wb") as handle:
                handle.write(b"one\n")
        # The launcher passes its physical root (pwd -P) verbatim.
        root = os.path.realpath(unusual)
        # The chooser has bounded geometry even on a wide terminal.
        columns = max(100, min(400, len(root) + 60))

        def absolute_location_visible(rows):
            shown = location_text(rows, "Open file")
            if shown is None or UNAVAILABLE in shown:
                return False
            if shown == root.rstrip(" "):
                return True
            # An overflowing location shows the tilde and the longest
            # fitting suffix, so the end of the actual location stays
            # visible.
            return (
                shown.startswith("~")
                and len(shown[1:]) >= 20
                and root.rstrip(" ").endswith(shown[1:])
            )

        result = h.interactive(
            "launcher-location",
            ["bash", launcher, os.path.join(unusual, "a.txt")],
            [
                desktop_ready("a.txt"),
                command("open"),
                desktop_expect(
                    absolute_location_visible,
                    "launcher absolute Location or its exact truncated suffix",
                ),
                keys("escape"),
                expect("Cancelled"),
                text("U"),
                command("save"),
                successful_save("a.txt"),
                QUIT,
            ],
            rows=32, columns=columns, extra_env=environment)
        ended(result)
        check(read(unusual, "a.txt") == b"Uone\n",
              "launcher root lost Unicode or the trailing space")
        check(sorted(os.listdir(unusual)) == ["a.txt"],
              "unexpected entries in the Unicode directory")

        # A trailing LF in the directory name survives the launcher.
        result = h.interactive(
            "launcher-trailing-newline",
            ["bash", launcher, os.path.join(trailing, "a.txt")],
            [desktop_ready("a.txt"), text("Z"), command("save"),
             successful_save("a.txt"), QUIT],
            rows=32, columns=100, extra_env=environment)
        ended(result)
        check(read(trailing, "a.txt") == b"Zone\n",
              "launcher root lost the trailing newline")
        check(sorted(os.listdir(base)) == sorted(["dir é 界 ", "lf\n"]),
              "launcher created an unexpected entry")

    def direct_location_metadata():
        # Direct Main with explicitly supplied metadata: the location is
        # caller-asserted display text, joined with portable navigation.
        name = "direct-location-metadata"
        directory = chooser_fixture(name)
        root = "/srv/protos \u00e9"
        steps = [
            desktop_ready("a.txt"),
            command("open"),
            expect_chooser("Open file", root, absolute=True),
            text("examples/"),
            keys("enter"),
            expect_chooser("Open file", root + "/examples", absolute=True),
            chooser_click_up("Open file"),
            expect_chooser("Open file", root, absolute=True),
            keys("escape"),
            expect("Cancelled"),
            QUIT,
        ]
        result = h.interactive(
            name,
            h.host(fs=directory) + ["Main", "--location-root=" + root, "a.txt"],
            steps, rows=32, columns=100)
        ended(result)
        verify_chooser_fixture(directory)

    def collision_fixture(name):
        return h.directory(name, {"a.txt": b"one", "b.txt": b"keep"})

    def save_as_collision_retained():
        d = collision_fixture("save-as-collision-retained")
        steps = (
            [ready, text("2"), command("saveAs"), expect(rb"Save As")]
            + replace_prompt_text("b.txt")
            + [
                chooser_diagnostic("Save As", "Not saved"),
                expect_chooser("Save As", ".", mode="ready"),
                expect_chooser_name("Save As", "b.txt", mode="ready"),
                keys("escape"),
                expect("Cancelled"),
                QUIT, CONFIRM, DISCARD,
            ]
        )
        result = h.interactive(
            "save-as-collision-retained",
            h.host(fs=d) + ["Main", "a.txt"], steps, rows=32, columns=100)
        ended(result)
        check(read(d, "b.txt") == b"keep", "occupied destination replaced")
        check(read(d, "a.txt") == b"one", "source changed")
        check(sorted(os.listdir(d)) == ["a.txt", "b.txt"],
              "unexpected staging entry")

    def save_as_corrected_retry():
        d = collision_fixture("save-as-corrected-retry")
        steps = (
            [ready, text("2"), command("saveAs"), expect(rb"Save As")]
            + replace_prompt_text("b.txt")
            + [chooser_diagnostic("Save As", "Not saved")]
            + replace_prompt_text("c.txt")
            + [successful_save("c.txt"), QUIT]
        )
        result = h.interactive(
            "save-as-corrected-retry",
            h.host(fs=d) + ["Main", "a.txt"], steps, rows=32, columns=100)
        ended(result)
        check(read(d, "a.txt") == b"one", "source changed")
        check(read(d, "b.txt") == b"keep", "occupied destination replaced")
        check(read(d, "c.txt") == b"2one", "copy %r" % read(d, "c.txt"))
        check(sorted(os.listdir(d)) == ["a.txt", "b.txt", "c.txt"],
              "unexpected staging entry")

    def quit_save_as_collision():
        files = {"taken.txt": b"old"}

        def quit_to_chooser():
            return [
                ready,
                text("Z"),
                QUIT,
                CONFIRM,
                keys("enter"),
                expect(rb"Save As"),
                text("taken.txt"),
                keys("enter"),
                chooser_diagnostic("Save As", "Not saved"),
            ]

        d = h.directory("quit-save-as-retry", files)
        result = h.interactive(
            "quit-save-as-retry",
            h.host(fs=d) + ["Main"],
            quit_to_chooser()
            + [keys(*["backspace"] * len("taken.txt")), text("free.txt"),
               keys("enter")],
            rows=32, columns=100)
        ended(result)
        check(read(d, "taken.txt") == b"old", "occupied destination replaced")
        check(read(d, "free.txt") == b"Z", "corrected Quit Save As")
        check(sorted(os.listdir(d)) == ["free.txt", "taken.txt"],
              "unexpected staging entry")

        d = h.directory("quit-save-as-cancel", files)
        result = h.interactive(
            "quit-save-as-cancel",
            h.host(fs=d) + ["Main"],
            quit_to_chooser()
            + [keys("escape"), expect("Cancelled"), QUIT, CONFIRM, DISCARD],
            rows=32, columns=100)
        ended(result)
        check(sorted(os.listdir(d)) == ["taken.txt"],
              "cancelled Quit published a file")

    def chooser_timed_activation():
        name = "chooser-timed-activation"
        directory = chooser_fixture(name)
        click = chooser_click_entry("Open file", "examples/")

        def first_committed(rows):
            return (chooser_at(rows, "Open file", ".")
                    and chooser_name_is(rows, "Open file", "examples/"))

        result = h.interactive(
            name,
            h.host(fs=directory, timing=True) + ["Main", "a.txt"],
            [
                desktop_ready("a.txt"),
                command("open"),
                expect_chooser("Open file", "."),
                click,
                # The first click's committed frame: Name chosen, no
                # navigation. The second click follows immediately.
                desktop_expect(first_committed,
                               "first click chose without navigating"),
                click,
                expect_chooser("Open file", "examples"),
                keys("escape"),
                expect("Cancelled"),
                QUIT,
            ],
            rows=32, columns=100)
        ended(result)
        verify_chooser_fixture(directory)

        # Without the Timing grant both clicks only select.
        name = "chooser-untimed-clicks"
        directory = chooser_fixture(name)

        def selected_only(rows):
            return (chooser_at(rows, "Open file", ".")
                    and chooser_name_is(rows, "Open file", "examples/"))

        def second_click_selects(session):
            # Reselecting the same row need not redraw. Input is consumed
            # in order, so the visible focus change of a following Tab
            # proves the second click was processed; it must not have
            # navigated.
            click(session)
            session.boundary("Tab after second untimed click")
            session.send(session.keys["tab"])
            session.wait(
                lambda rows: not chooser_focus_is(rows, "Open file", "Files")
                and selected_only(rows),
                "second untimed click only selected",
                mode="redraw",
            )

        result = h.interactive(
            name,
            h.host(fs=directory) + ["Main", "a.txt"],
            [
                desktop_ready("a.txt"),
                command("open"),
                expect_chooser("Open file", "."),
                click,
                desktop_expect(selected_only, "first untimed click selected"),
                second_click_selects,
                keys("escape"),
                expect("Cancelled"),
                QUIT,
            ],
            rows=32, columns=100)
        ended(result)
        verify_chooser_fixture(directory)

    def rendition(cell):
        return (cell.foreground, cell.background, cell.reverse)

    def menu_entry(rows, label):
        """The exact entry `label` inside the cropped open menu, matched
        like selected_entry (optional textual mnemonic and accelerator
        suffixes, in any state), so Copy never matches System Copy.
        Answers (mnemonic cell, ordinary label cells)."""
        region = menu_region(rows)
        check(bool(region), "no open menu")
        mnemonic = MENU_MNEMONICS[label]
        pattern = re.compile(
            r"^(\s*)" + re.escape(label)
            + r"(?:\s+\(" + re.escape(mnemonic) + r"\))?"
            + r"(?:\s+(?:F[0-9]+|Ctrl\+[A-Z]))?\s*$"
        )
        matches = []
        for line in region.cells[1:-1]:
            if line[0].text != "│" or line[-1].text != "│":
                continue
            face = line[1:-1]
            match = pattern.fullmatch("".join(cell.text for cell in face))
            if match:
                matches.append((face, len(match.group(1))))
        check(len(matches) == 1, "menu entry not unique: " + label)
        face, start = matches[0]
        cells = face[start:start + len(label)]
        accent = label.lower().index(mnemonic)
        ordinary = [cell for index, cell in enumerate(cells)
                    if index != accent and cell.text.strip()]
        return cells[accent], ordinary

    def disabled_mnemonic():
        d = h.directory("disabled-mnemonic", {"a.txt": b"abc\n"})

        def open_edit(session):
            session.boundary("open Edit menu")
            session.send(session.keys["escape"])
            session.wait(lambda rows: selected_heading(rows, "File"),
                         "File menu")
            session.send(session.keys["escape"])
            session.wait(lambda rows: selected_heading(rows, "File")
                         and not selected_entry(rows, "New"),
                         "menu headings")
            session.send(b"e")
            session.wait(lambda rows: selected_heading(rows, "Edit")
                         and selected_entry(rows, "Undo"),
                         "Edit menu")

        def compare(session):
            # Modern appearance: a disabled entry keeps an attenuated,
            # distinguishable mnemonic accent (Copy: c); an enabled entry
            # keeps its ordinary accent (Toggle mark: m). Neither entry is
            # selected here.
            rows = session.frame()
            copy_accent, copy_label = menu_entry(rows, "Copy")
            mark_accent, mark_label = menu_entry(rows, "Toggle mark")
            copy_plain = {rendition(cell) for cell in copy_label}
            mark_plain = {rendition(cell) for cell in mark_label}
            check(len(copy_plain) == 1, "disabled Copy label not uniform")
            check(len(mark_plain) == 1, "enabled Toggle mark label not uniform")
            check(rendition(copy_accent) not in copy_plain,
                  "disabled Copy lost its distinguishable mnemonic accent")
            check(rendition(mark_accent) not in mark_plain,
                  "enabled Toggle mark shows no mnemonic accent")
            check(copy_plain != mark_plain,
                  "disabled and enabled labels are indistinguishable")
            check(rendition(copy_accent) != rendition(mark_accent),
                  "disabled mnemonic accent is not attenuated")

        def select_disabled(session):
            session.boundary("disabled Copy mnemonic")
            session.send(b"c")
            session.wait(
                lambda rows: selected_entry(rows, "Copy", False),
                "disabled Copy selected without activation",
            )
            accent, ordinary = menu_entry(
                session.frame(), "Copy"
            )
            check(
                accent.foreground == SELECTED_DISABLED_MNEMONIC,
                "selected disabled mnemonic rendition"
            )
            check(
                all(
                    cell.foreground == SELECTED_DISABLED
                    for cell in ordinary
                ),
                "selected disabled ordinary rendition"
            )
            check(
                rendition(accent) != rendition(ordinary[0]),
                "selected disabled mnemonic lost its accent"
            )

            session.boundary("Down after disabled mnemonic")
            session.send(session.keys["down"])
            session.wait(
                lambda rows: selected_entry(rows, "Cut", False),
                "menu remains interactive after disabled mnemonic",
            )

        result = h.interactive(
            "disabled-mnemonic",
            h.host(fs=d) + ["Main", "a.txt"],
            [ready, open_edit, compare, select_disabled,
             keys("escape"), keys("escape"),
             desktop_expect(editing, "menu closed"), QUIT],
            rows=32, columns=100)
        ended(result)
        check(read(d, "a.txt") == b"abc\n",
              "disabled mnemonic changed document bytes")

    def resize_grip_feedback():
        files = {"a.txt": b"alpha\n", "b.txt": b"beta\n"}
        d = h.directory("resize-grip-feedback", files)

        def captured(session):
            session.wait(
                lambda rows: editor_resize_grip(rows, 30, 94),
                "idle resize grip",
                mode="ready",
            )
            idle = rendition(session.frame().cells[29][93])

            session.boundary("press and drag resize grip")
            mouse_report(session, 0, 30, 94)
            mouse_report(session, 32, 26, 89)
            session.wait(
                lambda rows: editor_resize_grip(rows, 26, 89)
                and rendition(rows.cells[25][88]) != idle,
                "captured resize grip feedback",
            )

            session.boundary("release resize grip")
            mouse_report(session, 0, 26, 89, release=True)
            session.wait(
                lambda rows: editor_resize_grip(rows, 26, 89)
                and rendition(rows.cells[25][88]) == idle,
                "released resize grip returns to idle rendition",
            )

        steps = [desktop_ready("a.txt")]
        steps += desktop_open("b.txt", "b.txt")
        steps += [
            command("tileVertical"),
            expect_layout("tileVertical"),
            move_second_window(False),
            move_second_window(True),
            captured,
            QUIT,
        ]
        result = h.interactive(
            "resize-grip-feedback",
            h.host(fs=d) + ["Main", "a.txt"], steps, rows=32, columns=100)
        ended(result)
        verify_bytes(d, files)

    def managed_restoration():
        requires_visibility_capabilities()

        def terminating_discard(session):
            session.boundary("select Discard")
            session.send(session.keys["tab"])
            session.boundary("confirm terminating Discard")
            session.termination_offset = len(session.raw)
            session.send(session.keys["enter"])
        d = h.directory("managed-restore-normal", {"a.txt": b"a"})
        result = h.interactive(
            "managed-restore-normal",
            h.host(fs=d, timing=True) + ["Main", "a.txt"],
            [ready, cursor_at("typed caret", send_text("X"), "Xa", 1),
             QUIT, CONFIRM, terminating_discard])
        ended(result)
        check(cursor_restored(result),
              "Quit: no hide request followed by a normal-visibility request")
        check(read(d, "a.txt") == b"a", "discarded edit was saved")

        d = h.directory("managed-restore-sigint", {"a.txt": b"a"})
        result = h.interactive(
            "managed-restore-sigint",
            h.host(fs=d, timing=True) + ["Main", "a.txt"],
            [ready, cursor_at("typed caret", send_text("X"), "Xa", 1),
             interrupt])
        ended(result, status=130)
        data = raw_output(result)
        offset = result.get("termination_offset")
        check(offset is not None and 0 <= offset <= len(data),
              "SIGINT: missing termination boundary")
        check(data.find(h.keys.civis, 0, offset) >= 0,
              "SIGINT: no managed cursor hide request")
        check(data.rfind(h.keys.cnorm) > data.rfind(h.keys.civis),
              "SIGINT: final cursor visibility request is not normal")
        check(window_codes(data[offset:])[-1:] == [2],
              "SIGINT: cursor shape was not restored")
        check(read(d, "a.txt") == b"a", "interruption saved data")
        return (PASS, "termios restored; visibility restoration requested, "
                "not physically observed")

    def link(d):
        os.symlink("target.txt", os.path.join(d, "link.txt"))
        return "link.txt"

    def subdirectory(d):
        os.mkdir(os.path.join(d, "sub"))
        return "sub"

    return [
        ("01-help-without-grants", help_without_grants),
        ("02-invalid-arguments-status-1", invalid_arguments),
        ("03-invalid-host-arguments-status-2", invalid_host_arguments),
        ("04-missing-library-grants", missing_libraries),
        ("05-file-without-filesystem", file_without_filesystem),
        ("06-open-and-quit", open_and_quit),
        ("07-edit-and-save", edit_and_save),
        ("08-create-empty-file", create_empty),
        ("09-save-as", save_as),
        ("10-save-as-occupied", save_as_occupied),
        ("11-exact-bytes", exact_bytes),
        ("12-external-modification", external_change),
        ("13-dirty-cancel", dirty_cancel),
        ("14-dirty-discard", dirty_discard),
        ("15-dirty-save", dirty_save),
        ("16-portable-publication-rejected", lambda: rejected_publication("portable", fs_mode="portable", assure=False)),
        ("17-reinforced-without-assurance", lambda: rejected_publication("unassured", assure=False)),
        ("18-entropy-absent", entropy_absent),
        ("19-resize", resize_scenario),
        ("20-sigint-ordinary-wait-130", sigint_wait),
        ("21-restore-after-normal-exit", restore_normal),
        ("22-restore-after-error", restore_error),
        ("23-restore-after-interrupt", restore_interrupt),
        ("24-inconsistent-manifest-or-lock", inconsistent_lock),
        ("25-host-options-after-main", host_options_after_main),
        ("26-wayland-clipboard", wayland_clipboard),
        ("27-initial-directory", lambda: initial_non_regular("initial-directory", subdirectory)),
        ("28-initial-symlink", lambda: initial_non_regular("initial-symlink", link)),
        ("29-limit-edit-rejected-session-kept", limit_rejected),
        ("30-limit-valid-edit-then-save", limit_then_save),
        ("31-quit-dirty-without-entropy", quit_dirty_without_entropy),
        ("32-confirmation-unfit-after-resize", unfit_confirmation),
        ("33-interaction-recovers-after-resize", geometry_recovery),
        ("34-multidocument-keyboard", multidocument_keyboard),
        ("35-multidocument-default-drag", lambda: multidocument_mouse("drag")),
        ("36-multidocument-explicit-buttons", lambda: multidocument_mouse("buttons")),
        ("37-vertical-tab-splitter", vertical_tab_splitter),
        ("38-window-arrangements", window_arrangements),
        ("39-window-mouse-gestures", window_mouse_gestures),
        ("40-editor-scroll-and-selection", editor_scroll_and_selection),
        ("41-inactive-tab-close", inactive_tab_close),
        ("42-chooser-keyboard", chooser_keyboard),
        ("43-chooser-mouse-navigation", chooser_mouse_navigation),
        ("44-chooser-unicode-save-as", chooser_unicode_save_as),
        ("45-chooser-invalid-navigation", chooser_invalid_navigation),
        ("46-chooser-reject-link", chooser_reject_link),
        ("47-chooser-resize-and-cancel", chooser_resize_and_cancel),
        ("48-chooser-desktop-home", lambda: chooser_keyboard("desktop")),
        ("49-managed-caret-overwrite", managed_caret_overwrite),
        ("50-alternative-caret-preferences", alternative_carets),
        ("51-unicode-selection-overwrite", unicode_selection_overwrite),
        ("52-rich-find-replace-goto", rich_prompts),
        ("53-search-history-recall-cancel", search_history),
        ("54-chooser-nested-initial-directory", chooser_nested_initial),
        ("55-launcher-absolute-location", launcher_location),
        ("56-save-as-collision-retains-dialog", save_as_collision_retained),
        ("57-save-as-corrected-retry", save_as_corrected_retry),
        ("58-quit-save-as-collision", quit_save_as_collision),
        ("59-chooser-timed-activation", chooser_timed_activation),
        ("60-disabled-mnemonic-appearance", disabled_mnemonic),
        ("61-resize-grip-captured-feedback", resize_grip_feedback),
        ("62-managed-terminal-restoration", managed_restoration),
        ("63-direct-location-metadata", direct_location_metadata),
        ("64-replace-all-dialog", replace_all_dialog),
        ("65-shifted-vertical-selection", shifted_vertical_selection),
        ("66-control-undo-redo", control_undo_redo),
        ("67-menu-mouse", menu_mouse),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--protos", required=True, help="path to an installed Native Protos launcher")
    parser.add_argument("--results", required=True, help="results directory inside this repository")
    parser.add_argument("--term", default="xterm-256color", help="terminal type given to the Editor")
    parser.add_argument("--timeout", type=float, default=60.0, help="hang detection, seconds")
    parser.add_argument("--wayland-socket", help="socket of a dedicated test compositor")
    parser.add_argument("--wayland-seat", help="seat of the dedicated test compositor")
    parser.add_argument("--only", action="append", default=[], help="run only scenarios containing this text")
    options = parser.parse_args()
    options.protos = os.path.abspath(options.protos)
    options.results = os.path.abspath(options.results)
    if os.path.commonpath([options.results, REPOSITORY]) != REPOSITORY:
        parser.error("--results must be inside the repository: " + REPOSITORY)
    harness = Harness(options)
    if harness.keys.problem:
        print("terminal configuration unavailable: " + harness.keys.problem, flush=True)
    scenario_plan = scenarios(harness)
    identifiers = [name for name, _ in scenario_plan]

    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Duplicate PTY scenario identifiers")

    for name, body in scenario_plan:
        if not selected(name, options.only):
            harness.results.append((name, SKIPPED, "not selected"))
            print("%-8s %s not selected" % (SKIPPED, name))
            continue
        harness.run(name, body)
    sys.exit(0 if harness.summary() else 1)


if __name__ == "__main__":
    main()
