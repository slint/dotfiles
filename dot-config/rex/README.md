# Rex setup

This directory holds the local macOS Rex configuration.
Start setup work from `~/.dotfiles`;
the files here and the live API are the starting point for future changes.
The [root README](../../README.md#rex) covers installation with GNU Stow,
hook setup, and generated state.

## Files and state

Stow links `~/.config/rex` to `~/.dotfiles/dot-config/rex`.
Edits through either path change the same files.

| File | Purpose |
| --- | --- |
| `init.lua` | Keybindings and the explicit Match Ghostty Appearance action |
| `scrollback.lua` | Captures the focused pane's scrollback as plain text |
| `urls.lua` | Scrollback URL extraction and the native URL picker |
| `matches.lua` | Scrollback pickers for paths, croc codes, UUIDs, IPs, and hashes |
| `projects.lua` | Native project picker and project sessions |
| `projects.py` | Project discovery |
| `projects.toml` | Project search roots and bookmarks |
| `agent-recovery.zsh` | Outer-shell recovery integration, sourced by `dot-zshrc` |
| `agent-recovery.py` | Amp recovery records and shell-ready handling |
| `amp-recovery.py` | Rex event watcher for Amp conversation recovery |

The project picker reads roots and bookmarks from `projects.toml`.
It currently supports local Mac sessions only.
Its Python executable is `/opt/homebrew/bin/python3`.

Runtime data stays outside Git under
`${XDG_STATE_HOME:-$HOME/.local/state}/rex/`.
`project-sessions.json` maps directories to sessions;
`agent-recovery/` holds recovery records and the Amp watcher log.
App preferences, Claude settings, and agent conversation histories also
remain outside this repository.
The appearance action changes app preferences only when explicitly invoked.

## Keybindings

`Ctrl+A` is a prefix, followed by the second key below.
Letters are lowercase unless Shift is written explicitly.
Native Rex Cmd shortcuts remain available.

| Keys | Action |
| --- | --- |
| Prefix `r` | Reload configuration |
| Prefix `v` / `b` | Split right / down |
| Prefix `z` / `x` | Zoom / close pane |
| Prefix `c`, `n`, `p`, `,`, `1`-`9` | Create, navigate, rename, or select tabs |
| Prefix `o` | Native project picker |
| Prefix Ctrl+U | Open a URL from this pane's scrollback |
| Prefix Ctrl+F / Ctrl+C | Copy a file path / croc code from scrollback |
| Prefix Alt+`d` / `i` / `h` | Copy a UUID / IP address / git hash from scrollback |
| Prefix `j` or `s` / `k` | Switch session / close session |
| Prefix `w` | Go to Anything |
| Prefix `$`, `(`, `)` | Rename session, previous session, next session |
| Prefix `]` | Paste clipboard |
| Prefix `a` or `Ctrl+A` | Send Ctrl+A to the terminal |
| Alt+`h`, `l`, `j`, `k` | Focus left, right, up, down |
| Alt+arrow | Focus pane in that direction |
| F12 | Toggle passthrough for nested tmux |
| Cmd+backtick | Show or hide the Rex app |

The unusual `j=up`, `k=down` mapping preserves the tmux configuration.
Passthrough forwards Ctrl+A and Alt-navigation to the terminal;
other Rex Cmd shortcuts remain available.
Escape also leaves passthrough.
Quick-terminal activation was discussed but has no binding here.

## Recovery review

Rex's [native restore](https://www.superlogical.com/rex/docs/features/session-restore)
resumes Claude conversations through its own hook and trust rule,
including allowed launch flags.
The server is now preview.25, API revision 24.
Keep the hook installed by `rex skill setup --agent claude`;
the custom Claude capture/exit hooks and relaunch logic have been removed.
Old Claude disk records are ignored, so they cannot reopen stale conversations.

The update from preview.21 restored all nine saved panes,
but the old server had no native Claude resume records.
The custom recovery also failed because it pointed to the removed Rex Beta app.
Four Claude conversations were recovered from their histories in their original
panes and now have trusted native resume records.

An isolated server restart exposed a second problem with shell startup.
Rex launches its resume command through `zsh +m -ilc` under macOS `login`.
Powerlevel10k enables job control while loading,
leaving Claude in a background process group where terminal input suspends it.
`dot-zshrc` now skips Powerlevel10k when `ZSH_EXECUTION_STRING` is nonempty,
leaving command-launching shells free of prompt machinery.
Normal interactive shells still load the theme.

Verified with a real Claude conversation copy on an isolated preview.25 server.
Both a clean restart and a forced server crash restored the same conversation,
directory, model, and permission flag; `/help` confirmed keyboard input worked.
A shell-only pane remained a shell.
After `/exit`, Claude's record cleared and another restart left it closed.
The returned interactive shell still loaded Powerlevel10k.
The main server was not restarted during verification.

Rex ships no Amp resume rule.
A custom rule can trust `amp threads continue T-<uuid>`,
but the terminal still needs the active thread ID reported or detected.
Our watcher reads Amp's per-terminal thread pointer,
including for sessions launched with bare `amp`.
Replacing its disk records and shell relaunch code with native resumption
would still require an Amp reporting integration.

The Amp helper now resolves `rex` through `PATH`.
`dot-zshrc` selects `REX_BIN_DIR`, or the installed Rex app's CLI outside Rex,
before starting the watcher.
Claude profiles with a separate `CLAUDE_CONFIG_DIR` need their own native hook.
Rex does not preserve variables exported by hand when resuming a program.

## URL opening and copy mode

The tmux workflow used prefix Ctrl+U for backward URL regex search,
then `o` in copy mode through `tmux-open` to open the selection.
In Rex, press Ctrl+A, then Ctrl+U to open the native URL picker.
Keep Ctrl held while pressing A and then U;
prefix `u` without Ctrl is unbound.
Type to filter, use the arrow keys to choose, and press Enter to open.
Escape cancels without opening anything.

`urls.lua` captures the focused pane's scrollback with soft wraps joined.
It extracts HTTP(S) URLs, bare `www.` addresses (opened with HTTPS),
and HTTP(S) destinations from OSC 8 hyperlinks with hidden labels.
Duplicates appear once, ordered by their latest occurrence, newest first.
The picker lists at most 2,000 URLs, Rex's native picker limit.
Trailing prose punctuation and unmatched closing brackets are removed;
balanced parentheses, query strings, and fragments are preserved.
An empty pane shows an empty picker titled "No URLs in this pane".
The chosen URL opens through the client machine's default app,
including when the terminal is remote.

The inspected Mac client advertised native vi copy mode
(`pane.copy_mode.enter`, default Cmd+Shift+C),
backward search with `?`, and repeat search with `n` / Shift+N.
Its `pane.copy_mode.search` action accepts only a direction,
with no preset query or regex argument.
`client.url.open` takes a required `url` string and opens it on the client.
No open-selection action was found in the inspected action list.
Some pending-port comments in `init.lua` therefore lag the current API.

The picker uses `rex.ui.pick` and queues `client.url.open` after selection.

The other tmux regex searches are pickers in `matches.lua`,
on the same prefix keys.
Choosing a match copies it with `pbcopy`, replacing tmux search + yank,
so the copy lands on the Rex server's Mac.
File paths need a directory and an extension starting with a letter;
trailing `:line:col` is dropped.
Git hashes are 7 to 40 hex characters with at least one letter.
It does not add tmux-style opening of the current copy-mode selection.

## Checking the installed API

Rex changes frequently, and client and server versions can differ.
The last inspection found Mac client `0.1.0-preview.37`
and server/CLI `0.1.0-preview.25`, API revision 24.
These are observations, not version requirements.
`rex version` alone does not identify the running Mac client version.

```sh
rex version
rex api call server.version
rex client ls --json
rex -C Spiderlap actions --json
rex api describe com.superlogical.terminal.format
rex config check --json
```

`Spiderlap` is this Mac client's label;
use the client label or ID from `rex client ls` on another installation.
The client action list includes argument schemas.
After configuration edits, validate with `rex config check`,
then apply with `rex config reload` or prefix `r`.
Reloading configuration does not require restarting the server.

The URL picker's regression checks run in Rex's own Lua runtime:

```sh
rex do ~/.config/rex/test-urls.lua --action test_urls
```

They supply test captures and picker answers without opening a browser
or changing terminal contents.

## References

- [Documentation index](https://www.superlogical.com/rex/docs/llms.txt)
- [Mac actions](https://www.superlogical.com/rex/docs/reference/mac-actions)
- [Lua API](https://www.superlogical.com/rex/docs/reference/lua)
- [Custom UI and pickers](https://www.superlogical.com/rex/docs/customize/custom-ui)
- [Server API](https://www.superlogical.com/rex/docs/reference/api)
- [Original migration discussion](https://ampcode.com/threads/T-01a17ed9-0b37-7509-b8da-4a3ccc983306)
- [Quick-terminal discussion](https://ampcode.com/threads/T-01a21ed7-7a7d-71f6-b807-1b79d8316e10)
- [URL API investigation](https://ampcode.com/threads/T-01a22e88-391b-73d2-a09b-97b0363031ce)
