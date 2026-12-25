# 1. Getting started

This tutorial starts the Editor, shows its help and leaves it again.

## Prerequisites

- A compatible Native Protos distribution, as described in the
  [application README](../README.md), with `protos` on your `PATH`.
- A real terminal (not a pipe), and the system libraries
  `libncursesw.so.6` and `libc.so.6`.

All commands run from `applications/editor`.

## Help

```sh
protos run Main --help
```

Expected: the usage text, exit status 0. Help needs no grant at all.

## A first session in memory

```sh
protos run \
    --restricted \
    --cooperative-interrupt \
    --allow-library ncursesw=libncursesw.so.6 \
    --allow-library libc=libc.so.6 \
    Main
```

`--restricted` keeps this session in memory: without it, Protos 0.4.357 and
later grant Filesystem over the current directory, Entropy and other
capabilities by default. Earlier releases have no defaults and reject the
option; omit it there.

Expected: a permanent File/Edit/Search/View/Window/Help menu, an active
Untitled tab, an empty editor with line number 1 and `Ln 1 Col 1`, and a footer
showing `Clean | Mark off`.

Type `hello`. The document caption gains a dirty `* ` prefix and the footer
shows `MODIFIED`. Open File / New to create a second independent document.
Switch with Window / Previous or Next (F6 when available). Neither document
is replaced. Close an unmodified document with File / Close; closing the last
document leaves the menu active.

To leave, press Escape, choose File / Quit and press Enter. Without Filesystem
and Entropy, Save is disabled and dirty confirmation offers Cancel
(focused first) and Discard. Press Tab and Enter to discard each chosen dirty
document, or Escape to cancel Quit without discarding any document.

The caret is a steady bar (with an underline where the terminal supports
it). Press **Insert**, when your terminal reports it, to switch to Overwrite:
the caret becomes a block and the status line shows `OVR` instead of `INS`.
Choose another caret with `--caret=bar` or `--caret=blinkingBar` after
Main. The terminal may not support every shape; the Editor never draws a
caret of its own.

For keyboard-only input add `--mouse=none` after Main. The default drag
profile supports mouse dragging and desktop function keys; `--mouse=buttons`
selects buttons and basic keys. Every command remains reachable through menus.

## Negative cases

```sh
protos run Main --bogus
```

prints `pedit: unknown option: --bogus` on standard error and exits
with status 1. Nothing is drawn.

```sh
protos run --restricted --allow-library ncursesw=libncursesw.so.6 \
    --allow-library libc=libc.so.6 Main notes.txt
```

exits with status 1: `opening a file requires a host --allow-filesystem grant`.

```sh
protos run Main --allow-entropy
protos run Main --allow-timing
```

exit with status 1: after `Main`, host options are ordinary Editor arguments
and grant nothing. `--allow-timing` belongs before `Main`.

```sh
protos run Main --caret=block
```

exits with status 1: the caret is `barUnderline`, `bar` or `blinkingBar`.

```sh
protos run Main
```

without library grants fails with status 1 when the terminal is acquired; no
terminal state is changed.
