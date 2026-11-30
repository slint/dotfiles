# Ridiculous dotfiles

## Installation

We're going straight GNU/Linux up in this repo, so we'll be using [`stow`](https://www.gnu.org/software/stow/manual/stow.html):

```bash
# First clone the repo in the home dir
git clone git@github.com:slint/dotfiles.git "~/.dotfiles"
cd ~/.dotfiles

# Symlink all the dotfiles from the parent dir (i.e. home) to this
# directory.
stow --dotfiles --adopt .

# Diff the changes
git diff

# Apply them
git reset --hard
```

## Rex

See the [Rex setup notes](dot-config/rex/README.md) for the file map,
keybindings, URL picker, and commands for checking the current API.

`dot-config/rex/` contains the keybindings, the native project picker,
and the Claude/Amp recovery helpers.
Stow links it to `~/.config/rex/`;
`dot-zshrc` already loads the recovery shell integration and adds Rex to `PATH`.
This setup targets the local macOS Rex server.
It expects Rex in `/Applications` and Homebrew Python 3.11 or newer at
`/opt/homebrew/bin/python3`.

On this Mac, `.tmux.conf` is an independent file.
Leave it alone when stowing the new Rex configuration:

```sh
stow --dotfiles --simulate --verbose --ignore='^dot-tmux\.conf$' .
stow --dotfiles --verbose --ignore='^dot-tmux\.conf$' .
/opt/homebrew/bin/python3 ~/.config/rex/agent-recovery.py install-claude-hooks
rex config check
rex config reload
```

Run these commands from `~/.dotfiles`.
On a fresh machine without conflicting files, `stow --dotfiles .` is enough.
Move any existing Rex config aside first;
avoid `--adopt` and `git reset --hard` when installing Rex over an existing setup.
The hook installer merges only the recovery hooks into `~/.claude/settings.json`
(or `$CLAUDE_CONFIG_DIR/settings.json`) and can be rerun without duplicating them.
It preserves other settings and Rex's native Claude hooks.
The personal settings file stays outside this repository.

`Ctrl+A O` opens the native project picker.
It reads Git search roots and bookmarks from
`~/Library/Application Support/tms/config.toml`, which remains outside this repo.
Rex's app preferences, including the currently selected font and theme,
are also managed by the app rather than Stow.

### Generated state

Keep these files out of Git:

- `${XDG_STATE_HOME:-~/.local/state}/rex/project-sessions.json` maps project
  directories to Rex sessions.
- `${XDG_STATE_HOME:-~/.local/state}/rex/agent-recovery/` holds conversation IDs,
  launch arguments, recovery locks, and the Amp watcher log.
- Rex's own saved layout and server state stay in its application-support
  directory; Amp and Claude keep their conversation histories in their own stores.

For this installation, the old `~/.config/rex/project-sessions.json` was moved
into the state directory with its existing mappings intact.
State directories are created as needed on a fresh machine.
`.gitignore` and `.stow-local-ignore` also exclude Python caches and legacy
Rex state if they are accidentally generated in the config directory.

After a server restart, Rex restores its layout and each restored outer shell
is configured to resume the recorded agent with its original conversation
and launch options.
The [recovery review](dot-config/rex/README.md#recovery-review) records the
current executable-path failure and overlap with Rex's native resumption.
A deliberate agent exit disarms recovery for that pane.
There is no save shortcut to remember.
Backing up this repository preserves the setup, but recovering existing
conversations also requires the runtime state and the agents' own histories.
