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
"""Synthetic byte regressions; never launches Protos."""

import unittest

from terminal_observation import TerminalObservation
from editor_pty import (
    FAIL, NOT_RUN, PASS, SKIPPED, selected, successful_results,
    active_tab as desktop_active_tab,
    editing as desktop_editing,
    saved_state as desktop_saved_state,
    selected_entry as desktop_selected_entry,
    confirmation_region as desktop_confirmation_region,
    button_labels as desktop_button_labels,
    prompt_region as desktop_prompt_region,
    observe_frame,
    selected_heading,
)
from replay_terminal_evidence import (
    LABELS, confirmation_region, editing, menu_region,
    saved_state, selected_entry,
)


HEADING = "Commands  Up/Down, Enter runs, Esc closes"


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.observation = TerminalObservation(8, 80)
        self.addCleanup(self.observation.close)

    def feed(self, data):
        self.observation.feed(data)

    def menu(self, entry):
        self.feed(("\x1b[2;1H" + HEADING + "\x1b[3;1H" + entry).encode())
        return self.observation.snapshot()

    def saved(self):
        self.feed(b"\x1b[1;1H ProtosEdit  a.txt\x1b[K"
                  b"\x1b[7;1HSaved a.txt\x1b[K"
                  b"\x1b[8;1HEsc Commands | Saved | Mark off\x1b[K")

    def test_cursor_position_follows_received_bytes(self):
        self.assertEqual(self.observation.cursor_position(), (0, 0))
        self.feed(b"\x1b[3;5H")
        self.assertEqual(self.observation.cursor_position(), (2, 4))
        self.feed("\u754c".encode())
        self.assertEqual(self.observation.cursor_position(), (2, 6))
        # A cursor-shape request is not a movement.
        self.feed(b"\x1b[6 q")
        self.assertEqual(self.observation.cursor_position(), (2, 6))

    def test_cursor_movement_keeps_cell_content(self):
        self.feed(b"abc\x1b[1;1H")
        self.assertEqual(self.observation.cursor_position(), (0, 0))
        self.assertTrue(self.observation.snapshot()[0].startswith("abc"))

    def test_visibility_requests_are_not_position_changes(self):
        self.feed(b"\x1b[2;3H")
        self.feed(b"\x1b[?25l")
        self.assertEqual(self.observation.cursor_position(), (1, 2))
        self.feed(b"\x1b[?25h")
        self.assertEqual(self.observation.cursor_position(), (1, 2))

    def test_shape_request_alone_is_not_a_position(self):
        self.feed(b"\x1b[4;7H\x1b[2 q\x1b[5 q")
        self.assertEqual(self.observation.cursor_position(), (3, 6))
        self.assertEqual(self.observation.snapshot()[3].strip(), "")

    def test_reverse_rendition_is_distinguished(self):
        self.feed(b"\x1b[7mR\x1b[0mN")
        reversed_cell, ordinary = self.observation.styled_snapshot()[0][:2]
        self.assertEqual(reversed_cell.text, "R")
        self.assertTrue(reversed_cell.reverse)
        self.assertEqual(ordinary.text, "N")
        self.assertFalse(ordinary.reverse)

    def test_styled_indexed_colors_and_reverse(self):
        self.feed(
            b"\x1b[38;5;123;48;5;45;7mX"
            b"\x1b[0mY"
        )

        first, second = self.observation.styled_snapshot()[0][:2]

        self.assertEqual(first.text, "X")
        self.assertEqual(first.width, 1)
        self.assertEqual(first.foreground, ("indexed", 123))
        self.assertEqual(first.background, ("indexed", 45))
        self.assertTrue(first.reverse)

        self.assertEqual(second.text, "Y")
        self.assertEqual(second.foreground, ("default",))
        self.assertEqual(second.background, ("default",))
        self.assertFalse(second.reverse)

    def test_styled_rgb_colors(self):
        self.feed(
            b"\x1b[38;2;12;34;56;48;2;78;90;123mX"
        )

        cell = self.observation.styled_snapshot()[0][0]

        self.assertEqual(cell.foreground, ("rgb", 12, 34, 56))
        self.assertEqual(cell.background, ("rgb", 78, 90, 123))
        self.assertFalse(cell.reverse)

    def test_styled_wide_and_combining_coordinates(self):
        self.feed("界e\u0301Z".encode("utf-8"))

        cells = self.observation.styled_snapshot()[0]

        self.assertEqual(cells[0].text, "界")
        self.assertEqual(cells[0].width, 2)
        self.assertTrue(cells[1].continuation)
        self.assertEqual(cells[1].width, 0)
        self.assertEqual(cells[2].text, "e\u0301")
        self.assertEqual(cells[3].text, "Z")

    def test_style_only_transition_preserves_previous_snapshot(self):
        self.feed(b"\x1b[44mSave")
        before_text = self.observation.snapshot()
        boundary = self.observation.styled_boundary()

        predicate = lambda rows: (
            rows[0][0].background == ("indexed", 6)
        )

        self.assertFalse(
            self.observation.styled_transitioned(boundary, predicate)
        )

        self.feed(b"\r\x1b[46mSave")

        self.assertEqual(
            self.observation.snapshot(), before_text
        )
        self.assertEqual(
            boundary[1][0][0].background, ("indexed", 4)
        )
        self.assertTrue(
            self.observation.styled_transitioned(boundary, predicate)
        )

    def test_styled_snapshot_requires_live_observer(self):
        self.observation.close()

        with self.assertRaises(ValueError):
            self.observation.styled_snapshot()

    def test_delete_character_save(self):
        self.feed(b"Opened a.txt\rSav\x1b[1P")
        self.assertEqual(self.observation.snapshot()[0].rstrip(), "Saved a.txt")

    def test_save_split_chunks(self):
        for data in (b"Opened a.txt", b"\r", b"S", b"av", b"\x1b[", b"1", b"P"):
            self.feed(data)
        self.assertEqual(self.observation.snapshot()[0].rstrip(), "Saved a.txt")

    def test_csi_every_boundary(self):
        sequence = b"\x1b[1P"
        for boundary in range(len(sequence) + 1):
            with self.subTest(boundary=boundary):
                observer = TerminalObservation(2, 20)
                self.addCleanup(observer.close)
                observer.feed(b"Opened a.txt\rSav")
                observer.feed(sequence[:boundary])
                observer.feed(sequence[boundary:])
                self.assertEqual(observer.snapshot()[0].rstrip(), "Saved a.txt")
                observer.close()

    def test_utf8_split(self):
        self.feed(b"caf\xc3")
        self.feed(b"\xa9")
        self.assertEqual(self.observation.snapshot()[0].rstrip(), "café")

    def test_cursor_partial_overwrite(self):
        self.feed(b"abcdef\x1b[1;3HXY")
        self.assertEqual(self.observation.snapshot()[0].rstrip(), "abXYef")

    def test_erasure_removes_marker(self):
        self.feed(b"name [Modified]\x1b[1;5H\x1b[K")
        self.assertFalse(self.observation.matches(r"\[Modified\]"))

    def test_unchanged_cells_survive(self):
        self.feed(b"abcdef\rX")
        self.assertEqual(self.observation.snapshot()[0].rstrip(), "Xbcdef")

    def test_history_not_current(self):
        self.feed(b"Saved a.txt\r\x1b[KNot saved")
        self.assertFalse(self.observation.matches(r"^Saved a.txt"))

    def test_no_cross_row_matches(self):
        self.feed(b"Saved\r\nfile")
        self.assertFalse(self.observation.matches(r"Saved\s+file"))

    def test_footer_is_not_heading(self):
        self.feed(b"\x1b[8;1HEsc Commands | Saved | Mark off")
        self.assertFalse(menu_region(self.observation.snapshot()))

    def test_actual_menu(self):
        rows = self.menu("> New")
        self.assertTrue(menu_region(rows))
        self.assertTrue(selected_entry(rows, "New"))

    def test_available_entry(self):
        self.assertTrue(selected_entry(self.menu("> Save"), "Save", True))

    def test_unavailable_entry(self):
        rows = self.menu(">-Save  (unavailable)")
        self.assertTrue(selected_entry(rows, "Save", False))
        self.assertFalse(selected_entry(rows, "Save", True))

    def test_save_not_save_as(self):
        rows = self.menu("> Save As...")
        self.assertTrue(selected_entry(rows, "Save As..."))
        self.assertFalse(selected_entry(rows, "Save"))

    def test_mark_labels(self):
        for label in ("Set mark", "Clear mark"):
            self.feed(b"\x1b[2J")
            self.assertTrue(selected_entry(self.menu("> " + label), LABELS[9]))

    def test_stale_status_not_progress(self):
        self.saved()
        phase = self.observation.boundary()
        self.feed(b"\x1b[3;1Hunrelated change")
        self.assertFalse(self.observation.transitioned(phase, lambda rows: saved_state(rows, "a.txt")))

    def test_compound_save_transition(self):
        self.feed(b"\x1b[1;1H ProtosEdit  a.txt  [Modified]"
                  b"\x1b[8;1HEsc Commands | MODIFIED | Mark off")
        phase = self.observation.boundary()
        self.saved()
        self.assertTrue(self.observation.transitioned(phase, lambda rows: saved_state(rows, "a.txt")))

    def test_resize_is_not_output(self):
        phase = self.observation.boundary()
        self.observation.resize(1, 2)
        self.assertEqual(self.observation.received, phase[0])
        self.assertFalse(self.observation.transitioned(phase, lambda rows: len(rows) == 1))

    def test_resize_with_redraw(self):
        phase = self.observation.boundary()
        self.observation.resize(1, 3)
        self.feed(b"\x1b[H\x1b[2JEnl")
        self.assertTrue(self.observation.transitioned(phase, lambda rows: rows[0] == "Enl"))

    def test_clipped_refusal(self):
        self.observation.resize(1, 2)
        self.feed(b"En")
        self.assertEqual(self.observation.snapshot(), ("En",))

    def test_selection_results(self):
        self.assertTrue(selected("07-edit-and-save", ["07-"]))
        self.assertFalse(selected("08-create", ["07-"]))
        self.assertTrue(successful_results([("07", PASS, ""), ("08", SKIPPED, "")]))
        for status in (NOT_RUN, FAIL):
            self.assertFalse(successful_results([("07", status, ""), ("08", SKIPPED, "")]))
        self.assertFalse(successful_results([("07", SKIPPED, "")]))
        self.assertFalse(successful_results([]))

    def test_recorded_ncurses_save_and_footer(self):
        self.feed(b"\x1b[1;1H Protos Editor  a.txt  [Modified]"
                  b"\x1b[7;1HOpened a.txt"
                  b"\x1b[8;1HEsc Commands | MODIFIED | Mark off")
        phase = self.observation.boundary()
        for chunk in (b"\x1b[7;1H", b"Sav\x1b[1P", b"\x1b[1;22H\x1b[K",
                      b"\x1b[8;16HSav", b"ed | Mark off\x1b[K"):
            self.feed(chunk)
        self.assertEqual(self.observation.snapshot()[6].rstrip(), "Saved a.txt")
        self.assertTrue(self.observation.transitioned(phase, lambda rows: saved_state(rows, "a.txt", header="Protos Editor")))

    def test_menu_pagination_and_region(self):
        self.feed(("\x1b[2;1H" + HEADING + "  (2/3)\x1b[3;1H> Quit").encode())
        self.assertTrue(selected_entry(self.observation.snapshot(), "Quit"))
        self.feed(b"\x1b[2J\x1b[1;1H> Quit")
        self.assertFalse(selected_entry(self.observation.snapshot(), "Quit"))

    def test_save_requires_all_decorations_and_no_overlay(self):
        self.saved()
        self.menu("> New")
        self.assertFalse(saved_state(self.observation.snapshot(), "a.txt"))

    def test_confirmation_not_document_or_footer(self):
        self.feed(b"\x1b[1;1HUnsaved changes\x1b[8;1HUnsaved changes")
        self.assertFalse(confirmation_region(self.observation.snapshot()))
        self.feed(b"\x1b[5;1HUnsaved changes:\x1b[6;1HCancel Discard")
        self.assertTrue(confirmation_region(self.observation.snapshot()))


# The region/cursor/scroll/reset bytes are the recorded ncurses operations,
# with small synthetic surrounding screens rather than copied runtime logs.
SCROLL_THREE = b"\x1b[3;22r\x1b[3;1H\x1b[3T\x1b[1;24r"
SCROLL_SEVEN = b"\x1b[3;22r\x1b[3;1H\x1b[7T\x1b[1;24r"
CANCEL_TAIL = (SCROLL_SEVEN + b"\x1b[2;4H\x1b(B\x1b[0;7ma\r\x1b[23d"
               b"\x1b(B\x1b[mCancelled\x1b[K\x1b[24;80H")


class LibvtermTests(unittest.TestCase):
    def observer(self, rows=24, columns=80):
        observer = TerminalObservation(rows, columns)
        self.addCleanup(observer.close)
        return observer

    def numbered_screen(self):
        observer = self.observer()
        for row in range(1, 25):
            observer.feed(("\x1b[%d;1Hr%02d" % (row, row)).encode())
        return observer

    def overlay(self, kind):
        observer = self.observer()
        observer.feed(b"\x1b[1;1H Protos Editor  a.txt  [Modified]"
                      b"\x1b[2;1H1 ba\x1b[23;1HOpened a.txt"
                      b"\x1b[24;1HEsc Commands | MODIFIED | Mark off")
        if kind == "prompt":
            observer.feed(b"\x1b[19;1HLn 1 Col 2"
                          b"\x1b[20;1HSave as  (Enter confirms, Esc cancels)"
                          b"\x1b[21;1H1 b.txt\x1b[22;1HLn 1 Col 6")
        else:
            observer.feed(b"\x1b[15;1HLn 1 Col 2\x1b[16;1HUnsaved changes:"
                          b"\x1b[17;1HThe document has unsaved changes."
                          b"\x1b[21;1H > Save <   [ Discard ]   [ Cancel ]")
        return observer

    def test_scroll_three_restricted_region(self):
        observer = self.numbered_screen()
        observer.feed(SCROLL_THREE)
        rows = observer.snapshot()
        self.assertEqual(tuple(row.rstrip() for row in rows[2:5]), ("", "", ""))
        self.assertEqual(rows[5].rstrip(), "r03")
        self.assertEqual(rows[21].rstrip(), "r19")

    def test_scroll_seven_restricted_region(self):
        observer = self.numbered_screen()
        observer.feed(SCROLL_SEVEN)
        rows = observer.snapshot()
        self.assertTrue(all(not row.strip() for row in rows[2:9]))
        self.assertEqual(rows[9].rstrip(), "r03")
        self.assertEqual(rows[21].rstrip(), "r15")

    def test_scroll_up_restricted_region(self):
        observer = self.numbered_screen()
        observer.feed(b"\x1b[3;22r\x1b[3;1H\x1b[3S\x1b[1;24r")
        rows = observer.snapshot()
        self.assertEqual(rows[2].rstrip(), "r06")
        self.assertEqual(rows[18].rstrip(), "r22")
        self.assertTrue(all(not row.strip() for row in rows[19:22]))

    def test_scroll_preserves_outside_rows(self):
        for sequence in (SCROLL_THREE, SCROLL_SEVEN,
                         b"\x1b[3;22r\x1b[3S\x1b[1;24r"):
            with self.subTest(sequence=sequence):
                observer = self.numbered_screen()
                before = observer.snapshot()
                observer.feed(sequence)
                after = observer.snapshot()
                self.assertEqual(after[:2], before[:2])
                self.assertEqual(after[22:], before[22:])
                observer.close()

    def test_fragmented_scroll_every_boundary(self):
        for sequence in (SCROLL_THREE, SCROLL_SEVEN,
                         b"\x1b[3;22r\x1b[3;1H\x1b[3S\x1b[1;24r"):
            whole = self.numbered_screen()
            whole.feed(sequence)
            expected = whole.snapshot()
            whole.close()
            for boundary in range(len(sequence) + 1):
                with self.subTest(sequence=sequence, boundary=boundary):
                    observer = self.numbered_screen()
                    observer.feed(sequence[:boundary])
                    observer.feed(sequence[boundary:])
                    self.assertEqual(observer.snapshot(), expected)
                    observer.close()

    def test_save_as_overlay_disappears(self):
        observer = self.overlay("prompt")
        observer.feed(b"\x1b[2;1H1 2one")
        self.assertFalse(editing(observer.snapshot()))
        boundary = observer.boundary()
        observer.feed(SCROLL_THREE + b"\x1b[1;17H\x1b(B\x1b[0;7m\x1b[36mb"
                      b"\x1b[24G          \x1b[2;4H\x1b[31mo\r\x1b[23d"
                      b"\x1b[39m\x1b(B\x1b[mSaved b.txt\x1b[K"
                      b"\x1b[24;16H\x1b(B\x1b[0;7mSaved | Mark off   \x1b[80G\x1b(B\x1b[m")
        self.assertTrue(observer.transitioned(boundary, lambda rows: saved_state(rows, "b.txt", header="Protos Editor")))
        self.assertFalse(observer.matches(r"Save as  \(Enter confirms"))

    def test_failed_save_as_preserves_dirty_status(self):
        observer = self.overlay("prompt")
        observer.feed(SCROLL_THREE + b"\x1b[23;1H! Not saved: b.txt exists (observed after the attempt)\x1b[K")
        rows = observer.snapshot()
        self.assertTrue(editing(rows))
        self.assertEqual(rows[0].strip(), "Protos Editor  a.txt  [Modified]")
        self.assertIn("| MODIFIED |", rows[-1])
        self.assertEqual(rows[-2].strip(), "! Not saved: b.txt exists (observed after the attempt)")
        self.assertFalse(observer.matches(r"Save as  \(Enter confirms"))

    def test_confirmation_disappears_cancelled_preserved(self):
        observer = self.overlay("confirmation")
        self.assertTrue(confirmation_region(observer.snapshot()))
        boundary = observer.boundary()
        observer.feed(CANCEL_TAIL)
        self.assertTrue(observer.transitioned(boundary, editing))
        self.assertFalse(confirmation_region(observer.snapshot()))
        self.assertEqual(observer.snapshot()[-2].strip(), "Cancelled")
        self.assertIn("| MODIFIED |", observer.snapshot()[-1])

    def test_alternate_screen_entry_exit(self):
        observer = self.observer()
        observer.feed(b"primary\x1b[?1049h\x1b[Halternate")
        self.assertEqual(observer.snapshot()[0].rstrip(), "alternate")
        observer.feed(b"\x1b[?1049l")
        self.assertEqual(observer.snapshot()[0].rstrip(), "primary")

    def test_resize_active_alternate_screen(self):
        observer = self.observer()
        observer.feed(b"\x1b[?1049h\x1b[Halternate")
        received = observer.received
        observer.resize(12, 40)
        self.assertEqual(observer.received, received)
        self.assertEqual(len(observer.snapshot()), 12)
        self.assertEqual(observer.snapshot()[0].rstrip(), "alternate")
        observer.feed(b"\x1b[12;1Hlast")
        self.assertEqual(observer.snapshot()[-1].rstrip(), "last")
        observer.feed(b"\x1b[?1049l")
        self.assertEqual(len(observer.snapshot()), 12)

    def test_wide_and_combining_utf8(self):
        observer = self.observer()
        data = "界e\u0301 Z".encode("utf-8")
        for byte in data:
            observer.feed(bytes([byte]))
        self.assertEqual(observer.snapshot()[0].rstrip(), "界e\u0301 Z")
        # Column 3 is 'e' after the two-cell wide glyph. Extraction still
        # returns Unicode text; the test never slices it by cell index.
        observer.feed(b"\x1b[1;3HX")
        self.assertEqual(observer.snapshot()[0].rstrip(), "界X Z")

    def test_close_idempotent_and_rejects_reuse(self):
        observer = self.observer()
        boundary = observer.boundary()
        observer.close()
        observer.close()
        for operation in (lambda: observer.feed(b"x"), lambda: observer.resize(2, 4),
                          observer.snapshot, observer.boundary,
                          lambda: observer.matches("x", ("x",)),
                          lambda: observer.transitioned(boundary, lambda rows: True)):
            with self.assertRaises(ValueError):
                operation()

    def test_two_observers_are_independent(self):
        first, second = self.observer(), self.observer()
        first.feed(b"first\x00")
        second.feed(b"second")
        self.assertEqual(first.received, 6)
        self.assertEqual(first.snapshot()[0].rstrip(), "first")
        self.assertEqual(second.snapshot()[0].rstrip(), "second")
        first.close()
        second.feed(b"!")
        self.assertEqual(second.snapshot()[0].rstrip(), "second!")


class DesktopObservationTests(unittest.TestCase):

    def screen(
            self,
            active="a.txt",
            dirty=False,
            status="Saved | Mark off | Saved a.txt"):

        observer = TerminalObservation(32, 100)
        self.addCleanup(observer.close)

        self.paint(
            observer, 1, 1,
            " File  Edit  Search  View  Window  Help ",
            235, 254,
        )

        if active is not None:
            name = active

            if dirty:
                name = "* " + name

            self.paint(
                observer, 2, 1,
                " " + name + " ×|",
                254, 240,
            )

        self.paint(
            observer, 32, 1,
            status, 254, 238,
        )

        return observer

    def paint(self, observer, row, column, value, fg, bg):
        observer.feed((
            "\x1b[%d;%dH\x1b[38;5;%d;48;5;%dm"
            % (row, column, fg, bg)
            + value
            + "\x1b[0m"
        ).encode("utf-8"))

    def frame(self, observer):
        return observe_frame(observer)

    def menu(self, observer, label, available=True):
        self.paint(observer, 1, 1, " File ", 231, 24)

        self.paint(
            observer, 2, 1,
            "┌───────────────┐", 235, 254,
        )

        face = (" " + label).ljust(15)

        self.paint(
            observer, 3, 1,
            "│" + " " * 15 + "│", 235, 254,
        )

        self.paint(
            observer, 3, 2, face,
            231 if available else 152, 24,
        )

        self.paint(
            observer, 4, 1,
            "└───────────────┘", 235, 254,
        )

    def overlay(
            self, observer, title,
            body, buttons=()):

        left = 21
        width = 56

        def border(row, a, middle, b):
            self.paint(
                observer, row, left,
                a + middle + b, 111, 236,
            )

        border(
            7, "┌", " " * width, "┐"
        )

        self.paint(
            observer, 7, left + 1,
            (" " + title).ljust(width - 2) + "× ",
            254, 240,
        )

        for index, value in enumerate(body, 8):
            border(
                index, "│",
                value.ljust(width),
                "│",
            )

        bottom = 8 + len(body)

        if buttons:
            border(
                bottom, "│",
                " " * width, "│",
            )

            column = left + 2

            for index, label in enumerate(buttons):
                face = "   " + label + "   "

                self.paint(
                    observer, bottom, column, face,
                    231 if index == 0 else 235,
                    24 if index == 0 else 152,
                )

                column += len(face) + 1

            bottom += 1

        border(
            bottom, "└",
            "─" * width, "┘",
        )

    def test_desktop_save_requires_exact_clean_active_tab(self):
        clean = self.screen()

        self.assertTrue(
            desktop_saved_state(self.frame(clean), "a.txt")
        )

        dirty = self.screen(dirty=True)

        self.assertFalse(
            desktop_saved_state(self.frame(dirty), "a.txt")
        )

        inactive = self.screen(active="b.txt")

        self.paint(
            inactive, 2, 10,
            " a.txt ×|", 109, 234,
        )

        self.assertFalse(
            desktop_saved_state(
                self.frame(inactive), "a.txt"
            )
        )

    def test_desktop_saved_status_does_not_match_another_path(self):
        observer = self.screen(
            status="Saved | Mark off | Saved b.txt"
        )

        self.assertFalse(
            desktop_saved_state(
                self.frame(observer), "a.txt"
            )
        )

    def test_desktop_selected_save_with_function_key(self):
        observer = self.screen()

        self.menu(observer, "Save       F2")

        rows = self.frame(observer)

        self.assertTrue(
            desktop_selected_entry(rows, "Save", True)
        )

        self.assertFalse(
            desktop_selected_entry(rows, "Save", False)
        )

        self.assertFalse(desktop_editing(rows))

    def test_desktop_selected_undo_with_control_key(self):
        observer = self.screen()

        self.menu(observer, "Undo   Ctrl+Z")

        self.assertTrue(
            desktop_selected_entry(self.frame(observer), "Undo", True)
        )

    def test_desktop_disabled_menu_item_marker(self):
        observer = self.screen()

        self.menu(
            observer, "Save       F2", available=False
        )

        rows = self.frame(observer)

        self.assertTrue(
            desktop_selected_entry(rows, "Save", False)
        )

        self.assertFalse(
            desktop_selected_entry(rows, "Save", True)
        )

    def test_disabled_save_with_textual_mnemonic(self):
        observer = self.screen()

        self.menu(
            observer,
            "Save (s) F2",
            available=False,
        )

        rows = self.frame(observer)

        self.assertTrue(
            desktop_selected_entry(rows, "Save", False)
        )

        self.assertTrue(
            desktop_selected_entry(rows, "Save")
        )

        self.assertFalse(
            desktop_selected_entry(rows, "Save", True)
        )

        self.assertFalse(
            desktop_selected_entry(rows, "Save As...")
        )

    def test_wrong_textual_mnemonic_is_not_save(self):
        observer = self.screen()

        self.menu(
            observer,
            "Save (q) F2",
            available=False,
        )

        self.assertFalse(
            desktop_selected_entry(
                self.frame(observer), "Save"
            )
        )

    def test_desktop_save_as_is_not_save(self):
        observer = self.screen()

        self.menu(observer, "Save As...")

        rows = self.frame(observer)

        self.assertTrue(
            desktop_selected_entry(
                rows, "Save As...", True
            )
        )

        self.assertFalse(
            desktop_selected_entry(rows, "Save")
        )

    def test_desktop_document_text_does_not_become_a_menu(self):
        observer = self.screen()

        self.paint(
            observer, 3, 1,
            "│ Save       F2 │",
            231, 24,
        )

        rows = self.frame(observer)

        self.assertFalse(
            desktop_selected_entry(rows, "Save")
        )

        self.assertTrue(desktop_editing(rows))

    def test_desktop_prompt_excludes_saved_state(self):
        observer = self.screen()

        self.overlay(
            observer, "Save As",
            [
                "Location: /",
                "Files",
                "Name  b.txt",
            ],
            ["Save As", "Cancel"],
        )

        rows = self.frame(observer)

        self.assertTrue(desktop_prompt_region(rows))
        self.assertFalse(desktop_editing(rows))

        self.assertFalse(
            desktop_saved_state(rows, "a.txt")
        )

    def test_desktop_confirmation_exact_button_order(self):
        observer = self.screen(
            dirty=True,
            status="MODIFIED | Mark off | Opened a.txt",
        )

        self.overlay(
            observer,
            "Unsaved changes",
            ["* a.txt", "Save changes before continuing?"],
            ["Save", "Discard", "Cancel"],
        )

        rows = self.frame(observer)
        region = desktop_confirmation_region(rows)

        self.assertTrue(region)

        self.assertEqual(
            desktop_button_labels(region),
            ["Save", "Discard", "Cancel"],
        )

        self.assertFalse(desktop_editing(rows))

    def test_desktop_confirmation_without_save(self):
        observer = self.screen(
            dirty=True,
            status="MODIFIED | Mark off | Opened a.txt",
        )

        self.overlay(
            observer,
            "Unsaved changes",
            ["* a.txt", "Save changes before continuing?"],
            ["Cancel", "Discard"],
        )

        self.assertEqual(
            desktop_button_labels(
                desktop_confirmation_region(
                    self.frame(observer)
                )
            ),
            ["Cancel", "Discard"],
        )

    def test_desktop_empty_membership_is_live(self):
        observer = self.screen(
            active=None,
            status="No documents",
        )

        rows = self.frame(observer)

        self.assertTrue(desktop_editing(rows))

        self.assertFalse(
            desktop_active_tab(rows, "a.txt")
        )

    def test_desktop_stale_saved_status_is_not_a_transition(self):
        observer = self.screen()
        previous = self.frame(observer)

        self.paint(
            observer, 4, 1,
            "unrelated", 254, 236,
        )

        current = self.frame(observer)

        predicate = lambda rows: desktop_saved_state(
            rows, "a.txt"
        )

        self.assertTrue(predicate(previous))
        self.assertTrue(predicate(current))

        self.assertFalse(
            not predicate(previous) and predicate(current)
        )

    def test_modern_heading_selection_is_not_textual(self):
        observer = self.screen()
        before = self.frame(observer)

        self.assertFalse(
            selected_heading(before, "File")
        )

        self.paint(
            observer, 1, 1,
            " File ", 231, 24,
        )

        after = self.frame(observer)

        self.assertEqual(tuple(before), tuple(after))

        self.assertTrue(
            selected_heading(after, "File")
        )

        self.assertFalse(
            selected_heading(after, "Edit")
        )

        self.assertFalse(desktop_editing(after))

    def test_modern_selected_entry_requires_actual_rendition(self):
        observer = self.screen()

        self.menu(observer, "Save")
        selected = self.frame(observer)

        self.paint(
            observer, 3, 2,
            " Save".ljust(15),
            235, 254,
        )

        normal = self.frame(observer)

        self.assertEqual(
            tuple(selected), tuple(normal)
        )

        self.assertTrue(
            desktop_selected_entry(selected, "Save")
        )

        self.assertFalse(
            desktop_selected_entry(normal, "Save")
        )

    def test_modern_unicode_active_tab_owns_wide_cells(self):
        from dataclasses import replace
        from editor_pty import ObservedFrame

        name = "examples/café界.txt"

        observer = self.screen(
            active=name,
            status="Saved | Mark off | Saved " + name,
        )

        original = self.frame(observer)

        self.assertTrue(
            desktop_saved_state(original, name)
        )

        cells = list(original.cells)
        line = list(cells[1])

        continuation = [
            index
            for index, cell in enumerate(line)
            if cell.continuation
        ]

        self.assertEqual(len(continuation), 1)

        index = continuation[0]

        self.assertEqual(line[index - 1].text, "界")
        self.assertEqual(line[index - 1].width, 2)

        # The continuation is not an independent glyph.
        line[index] = replace(
            line[index],
            foreground=("default",),
            background=("default",),
        )

        cells[1] = tuple(line)

        frame = ObservedFrame(
            tuple(original), tuple(cells)
        )

        self.assertTrue(
            desktop_saved_state(frame, name)
        )

        # A wrong rendition on the actual glyph owner
        # must still invalidate the active-tab assertion.
        line[index - 1] = replace(
            line[index - 1],
            background=("indexed", 234),
        )

        cells[1] = tuple(line)

        wrong = ObservedFrame(
            tuple(original), tuple(cells)
        )

        self.assertFalse(
            desktop_saved_state(wrong, name)
        )

    def test_pty_scenario_identifiers_are_unique(self):
        from editor_pty import scenarios

        names = [
            name for name, _ in scenarios(None)
        ]

        self.assertEqual(len(names), len(set(names)))

        self.assertEqual(len(names), 67)

        self.assertEqual(
            sorted(name for name in names if "-chooser-" in name),
            [
                "42-chooser-keyboard",
                "43-chooser-mouse-navigation",
                "44-chooser-unicode-save-as",
                "45-chooser-invalid-navigation",
                "46-chooser-reject-link",
                "47-chooser-resize-and-cancel",
                "48-chooser-desktop-home",
                "54-chooser-nested-initial-directory",
                "59-chooser-timed-activation",
            ],
        )

        self.assertEqual(
            sorted(name[:2] for name in names),
            ["%02d" % number for number in range(1, 68)],
        )

        self.assertIn("42-chooser-keyboard", names)
        self.assertIn("48-chooser-desktop-home", names)

    def test_modern_dirty_caption_does_not_imply_activation(self):
        observer = self.screen(active="b.txt")

        self.paint(
            observer, 2, 10,
            " * a.txt ×|",
            109, 234,
        )

        rows = self.frame(observer)

        self.assertTrue(
            desktop_active_tab(rows, "b.txt")
        )

        self.assertFalse(
            desktop_active_tab(rows, "* a.txt")
        )


if __name__ == "__main__":
    unittest.main()
