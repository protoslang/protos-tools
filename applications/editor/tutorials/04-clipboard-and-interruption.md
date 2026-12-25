# 4. Clipboard, interruption and restoration

## System clipboard

The internal clipboard needs nothing and is shared between documents. To exchange text with other programs
through a Wayland compositor, name its socket and seat **after** `Main`:

```sh
protos run \
    --restricted \
    --cooperative-interrupt \
    --allow-library ncursesw=libncursesw.so.6 \
    --allow-library libc=libc.so.6 \
    Main \
    --clipboard-socket="$XDG_RUNTIME_DIR/wayland-1" \
    --clipboard-seat=seat0
```

The compositor must offer `ext_data_control_manager_v1`. Nothing is
detected from the environment: the shell expands the variable, the Editor
receives a plain path.

Select text, Edit / **System Copy**: `Copied to the system clipboard`.
Edit / **System Paste** inserts the system clipboard as one edit.

- `The system clipboard has no selection` means there is none; an empty
  selection pastes nothing but is still a paste.
- `System Paste failed: ...` means the compositor did not deliver text; the
  internal clipboard is not used instead.

Negative cases:

- Only one of `--clipboard-socket` and `--clipboard-seat`: status 1 before
  the terminal is touched.
- A socket that does not exist: the terminal is acquired, the clipboard
  fails to open, the terminal is restored and the run fails with status 1.
  The Editor never continues without a clipboard you asked for.

## Cooperative interruption

With `--cooperative-interrupt`, press **Ctrl+C** (or send SIGINT) while the
Editor waits for input:

- the terminal is restored;
- unsaved changes are abandoned: Ctrl+C is not Quit, asks nothing and never
  saves;
- the launcher exits with status 130, unless a publication cleanup failure
  was retained during the session: it is reported on standard error and
  prevails, so the status is 1.

Check from the shell:

```sh
echo $?        # 130
stty -a        # the terminal settings are as before
```

A save in progress is observed to its end: if the file was already
published, the document counts as saved and nothing is rolled back.

The Editor promises this behavior only when the launcher was started with
`--cooperative-interrupt`; always pass it before `Main`.

## Restoration

On every ordinary exit (Quit, an error, interruption) the Clipboard is closed
first, then the terminal is closed and that close is observed. The Screen
also restores the cursor shape and visibility it managed; the Editor never
writes cursor sequences itself.

The `bin/pedit` launcher additionally grants Timing (`--allow-timing`, before
Main) only for chooser double clicks; Timing grants nothing else, and its
absence only turns double clicks into single clicks. The existing Wayland
clipboard policy is unchanged. A failure to
close the Clipboard does not prevent restoring the terminal.

Forced termination (`kill -KILL`) cannot restore anything. If it happens,
run `reset` in the terminal.
