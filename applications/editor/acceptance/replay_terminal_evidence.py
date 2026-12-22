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
"""Replay six historical observer failures; never launch the application."""

import argparse
from pathlib import Path
import re

from terminal_observation import TerminalObservation, LIBRARY_IDENTIFIER

# Historical single-document recordings only.
# Never used by the live application acceptance harness.

MENU = ["new", "open", "save", "saveAs", "reload", "find", "findNext",
        "replace", "gotoLine", "mark", "copy", "cut", "paste", "undo",
        "redo", "systemCopy", "systemPaste", "quit"]
LABELS = ["New", "Open...", "Save", "Save As...", "Reload", "Find...",
          "Find next", "Replace...", "Go to line...", "Set mark / Clear mark",
          "Copy", "Cut", "Paste", "Undo", "Redo", "System Copy", "System Paste", "Quit"]
MENU_HEADING = r"^Commands  Up/Down, Enter runs, Esc closes(?:  \(\d+/\d+\))?\s*$"
PROMPT = "Save as  (Enter confirms, Esc cancels)"


def menu_region(rows):
    # Decorations occupy the first and last two rows. No layout arithmetic
    # for pagination: discover each page from the application's heading.
    for index, row in enumerate(rows[1:-2], 1):
        if re.fullmatch(MENU_HEADING, row):
            return rows[index + 1:-2]
    return ()


def selected_entry(rows, label, available=None):
    labels = ("Set mark", "Clear mark") if label == LABELS[9] else (label,)
    for row in menu_region(rows):
        for value in labels:
            for prefix, enabled, suffix in (("> ", True, ""), (">-", False, "  (unavailable)")):
                if row.rstrip() == prefix + value + suffix and (available is None or available == enabled):
                    return True
    return False


def confirmation_region(rows):
    for index, row in enumerate(rows[1:-2], 1):
        if re.fullmatch(r"[^\w]*(?:Unsaved changes|File changed on disk)[^\w]*", row):
            region = rows[index:-2]
            if any(("Cancel" in line and "Discard" in line) or
                   ("Cancel" in line and "Reload" in line and "Save As" in line)
                   for line in region[1:]):
                return region
    return ()


def editing(rows):
    return (len(rows) >= 6 and rows[-1].startswith("Esc Commands | ")
            and not menu_region(rows) and not confirmation_region(rows)
            and not any("(Enter confirms, Esc cancels)" in row for row in rows[1:-2]))


def saved_state(rows, name, *, header="ProtosEdit"):
    return (editing(rows) and rows[-2].strip() == "Saved " + name
            and re.fullmatch(r"Esc Commands \| Saved \| (?:Mark off|MARK ON)\s*", rows[-1]) is not None
            and rows[0].strip() == header + "  " + name
            and "[Modified]" not in rows[0])




RECORDINGS = (
    ("09", "save-as", 2499, "Saved b.txt", "2one"),
    ("10", "save-as-occupied", 2484,
     "! Not saved: b.txt exists (observed after the attempt)", "2one"),
    ("12", "external-change", 2673, "Cancelled", "mine base"),
    ("13", "dirty-cancel", 4526, "Cancelled", "ba"),
    ("31", "quit-no-entropy", 4555, "Cancelled", "ba"),
    ("32", "unfit-confirmation", 5665, "Cancelled", "ba"),
)
PROGRESS = re.compile(r"\d+\.\d+ (\d+)x(\d+) received=(\d+) (.+)")


def failure_boundary(path, expected, expected_resizes):
    """Require the recorded first failure and its geometry timeline."""
    previous = 0
    geometry = (24, 80)
    resizes = []
    pending_geometry = None
    first = True
    with path.open(encoding="utf-8", errors="strict") as handle:
        for line in handle:
            match = PROGRESS.fullmatch(line.rstrip("\n"))
            if not match:
                raise ValueError("malformed progress record: " + line.rstrip("\n"))
            rows, columns, received = map(int, match.group(1, 2, 3))
            message = match.group(4)
            if received < previous or received > expected:
                raise ValueError("invalid received count before failure")
            current = (rows, columns)
            if first and (received != 0 or current != (24, 80)):
                raise ValueError("missing initial 24x80 progress boundary at received=0")
            first = False
            if current != geometry:
                if current != pending_geometry or received != previous:
                    raise ValueError("unexpected geometry change")
                geometry, pending_geometry = current, None
            previous = received
            resize = re.fullmatch(r"action: resize to (\d+)x(\d+)", message)
            if resize:
                if pending_geometry is not None:
                    raise ValueError("unobserved previous resize")
                pending_geometry = tuple(map(int, resize.groups()))
                resizes.append((received,) + pending_geometry)
            if "diagnostic cleanup" in message:
                raise ValueError("diagnostic cleanup precedes failure")
            if message.startswith("failure:"):
                if received != expected or resizes != expected_resizes or pending_geometry is not None:
                    raise ValueError("failure boundary or resize timeline differs from recording")
                if not message.startswith("failure: timed out waiting for "):
                    raise ValueError("unexpected failure kind")
                return received
    raise ValueError("missing recorded failure boundary")


def replay(base, number, directory, boundary, status, body):
    path = base / "logs" / directory
    resizes = [(4343, 1, 80), (4465, 24, 80)] if number == "32" else []
    boundary = failure_boundary(path / "progress.log", boundary, resizes)
    observer = TerminalObservation(24, 80)
    try:
        with (path / "pty.log").open("rb") as handle:
            consumed = 0
            for end, rows, columns in resizes + [(boundary, 24, 80)]:
                while consumed < end:
                    data = handle.read(min(4096, end - consumed))
                    if not data:
                        raise ValueError("PTY recording ends before failure boundary")
                    observer.feed(data)
                    consumed += len(data)
                if end != boundary:
                    observer.resize(rows, columns)
        if observer.received != boundary:
            raise ValueError("replay did not stop at exact failure boundary")
        screen = observer.snapshot()
        if not editing(screen):
            raise ValueError("stale modal region remains or editor decorations are absent")
        if screen[-2].strip() != status:
            raise ValueError("unexpected operation status: " + repr(screen[-2]))
        if number == "09":
            if not saved_state(screen, "b.txt", header="Protos Editor"):
                raise ValueError("compound Saved state was not reconstructed")
        else:
            if (screen[0].strip() != "Protos Editor  a.txt  [Modified]"
                    or not re.fullmatch(r"Esc Commands \| MODIFIED \| Mark off\s*", screen[-1])):
                raise ValueError("original association or dirty state was lost")
        if not any(body in row for row in screen[1:-2]):
            raise ValueError("expected document text was lost")
    finally:
        observer.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path,
                        help="existing acceptance run directory containing logs/")
    options = parser.parse_args()
    print("Historical observer replay only; no live application acceptance. " + LIBRARY_IDENTIFIER)
    failed = False
    for recording in RECORDINGS:
        number, directory = recording[:2]
        try:
            replay(options.evidence, *recording)
            print("REPLAY OK %s %s (historical screen only)" % (number, directory))
        except Exception as error:
            failed = True
            print("REPLAY FAILED %s %s: %s" % (number, directory, error))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
