# Only the pane's outer interactive shell owns recovery. Agent subprocesses
# and nested interactive shells must not reopen or disarm its conversation.
[[ -o interactive && ${REX_SERVER-} == unix://* && -n ${REX_SESSION-} && -n ${REX_BLOCK-} && -z ${REX_AGENT_RECOVERY_CHILD-} && -z ${REX_AGENT_RECOVERY_SHELL-} ]] || return
export REX_AGENT_RECOVERY_SHELL=$$

# One event watcher per Rex server; the Python helper holds a singleton lock.
# Fresh restored shells restart it automatically, without a launchd service.
_rex_recovery_state=${XDG_STATE_HOME:-$HOME/.local/state}/rex/agent-recovery
mkdir -p "$_rex_recovery_state"
(umask 077; /opt/homebrew/bin/python3 "$HOME/.config/rex/amp-recovery.py" \
  </dev/null >>"$_rex_recovery_state/amp-watcher.log" 2>&1) &!
unset _rex_recovery_state

_rex_agent_recovery_precmd() {
  local state=${XDG_STATE_HOME:-$HOME/.local/state}/rex/agent-recovery
  local -a records
  records=("$state"/*/${REX_SESSION#session:}/${REX_BLOCK#block:}.json(N))
  (( $#records )) || return 0
  /opt/homebrew/bin/python3 "$HOME/.config/rex/agent-recovery.py" shell-ready
}
autoload -Uz add-zsh-hook
add-zsh-hook precmd _rex_agent_recovery_precmd
