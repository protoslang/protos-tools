# 2. Editing and navigation

Start the Editor on the Unicode example in memory. Copy it first into an
authorized directory, for example `../../results/local/edit`:

```sh
mkdir -p ../../results/local/edit
cp examples/unicode.protos ../../results/local/edit/
protos run \
    --cooperative-interrupt \
    --allow-library ncursesw=libncursesw.so.6 \
    --allow-library libc=libc.so.6 \
    --allow-filesystem=../../results/local/edit \
    Main unicode.protos
```

## Moving

Arrows, **Home**, **End**, **Page Up** and **Page Down** move the caret one
grapheme at a time: `é` written as `e` + U+0301, `日` and `😀` are each one
step. Long lines scroll horizontally; line numbers appear when they fit.

## Insert and Overwrite

Press **Insert** (when the terminal reports it) to switch the active
document to Overwrite: the status shows `OVR` and the caret becomes a block.
Typing now replaces the grapheme under the caret: `é` written as `e` +
U+0301 is replaced as one character. A line ending is never overwritten, a
selection is always replaced as a whole, and Enter, Tab and Paste still
insert. Each document keeps its own mode when you switch documents. Press
Insert again to return to `INS`.

## Selecting with the mark

Choose Edit / **Toggle mark**. The footer shows `MARK ON`. Move with the
arrows: the selection grows from the mark. Toggle mark again to collapse
the selection. In drag mode, press and drag in the editor to select text.

## Selecting with Shift

Hold **Shift** with the arrows, Home, End, Page Up or Page Down to extend the
selection from the caret. Some terminals keep Shift+Page Up and Shift+Page Down
for their own scrollback; use the mark there.

## Copy, Cut, Paste

With a selection, Edit / **Copy** keeps the exact selected text in the
internal clipboard; **Cut** also removes it, as one undoable edit. Move and
Edit / **Paste**: the text replaces the selection in one edit. One Undo
removes the whole paste.

Typing, Enter, Tab, Paste or Replace that would make the document larger
than 1 MiB is refused before any change with `Not changed: the document would
exceed its 1 MiB limit`; nothing is truncated or partially inserted and you
keep editing. Delete something (or select it) to make room.

## Find and Replace

Search / **Find...**, type `caf`, Enter. The next match after the selection
is selected. **Find next** continues and wraps once to the start. Search is
literal and case-sensitive: `Caf` does not match `caf`, and `.` is just a
dot.

A match must start and end on grapheme boundaries: searching `e` does not
match the `e` of the combining sequence `e` + U+0301.

If nothing matches, `Not found: the selection is unchanged` appears and the
selection stays where it was.

Search / **Replace...** opens one dialog with **Find** and **Replace with**
fields and **Replace**, **Replace All** and **Cancel** buttons. Type the
text to find, press Tab, type the replacement.

- **Replace** (or Enter in a field) finds the next match after the
  selection, wrapping once, and replaces only that match.
- **Replace All** replaces every non-overlapping match in the whole
  document, with the same literal, case-sensitive, grapheme-boundary
  rules, as one edit: a single Undo restores them all.
- **Cancel** or Escape closes the dialog without changing the document.

An empty replacement deletes the matches. If the result would exceed
1 MiB nothing is changed. An empty Find field is refused in the dialog
so you can correct it.

## Go to line

Search / **Go to line...**, type `3`, Enter. The caret moves to the start of
line 3. LF, CR and CRLF each end a line (CRLF counts once), and the empty line
after a final line terminator exists. Leading zeros are fine (`007`).
`0`, `-1`, `1.5`, `+2`, spaces and numbers beyond the last line are rejected
with a message and the caret stays.

## Undo and Redo

Edit / **Undo** (Ctrl+Z) and **Redo** (Ctrl+Y) step through the model's history (128 entries).
Undoing back to the saved text makes the document clean: the dirty `* ` caption prefix disappears.

## Independent scrolling

Use the wheel or scrollbar to scroll without moving the caret. For keyboard
input choose View / Scroll vertically or Scroll horizontally; use arrows,
Page Up/Down or Home/End, then Escape or Tab to return to editing. The
horizontal extent covers only currently visible logical lines. Editing or
caret movement reveals the caret again. Each document retains its viewport.

## Prompts

Find, Replace and Go to line use rich single-line fields with their own
selection, Undo and Redo, independent of the document. While a prompt is
open its field owns the caret; the document behind it shows none. Single-line fields
show Insert/Overwrite only through the caret shape, never as `INS`/`OVR`.
Each dialog has real buttons: Find and Cancel, Go To and Cancel, or
Replace, Replace All and Cancel. Enter activates the default action (or
the focused button), Escape cancels without changing the document, and
Tab and Shift+Tab move between fields and buttons. A value with
a line break, or larger than 1 MiB, is refused when you confirm it and stays
in the field so you can correct it.

The Replace dialog has an **In selection** check box. It is enabled only
when text was selected before opening the dialog; when checked, Replace All
changes only the matches entirely inside that selection. Undo restores the
whole replacement and the previous selection in one step.

Find and Replace remember the searches you confirmed in this document
(at most 128, 4 MiB in total; never saved and not shared with other
documents). In the field press **Down** to open the history, choose an
entry and press **Enter** to recall it into the field without confirming;
press Enter again to search. **Escape** closes the history without changing
the field; **Tab** closes it and moves on. Cancelled searches, replacement
texts and line numbers are not remembered. Open and Save As instead use the public FileChooser with
its grapheme-aware Name TextBox and Files ListBox.

Typing in a prompt, chooser or menu never edits the background document.
See [File selection](06-file-chooser.md) for directory navigation.
