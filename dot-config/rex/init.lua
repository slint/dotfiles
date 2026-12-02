-- Native tmux bindings. Keep the usual Rex Cmd shortcuts available too.
-- Reload with Ctrl+A r, or: rex config reload
local prefix = "ctrl+a>"

-- Run "Match Ghostty Appearance" from Rex's command palette to apply.
-- These settings belong to the Mac client, not the Rex server. Keeping
-- them in an explicit action avoids resetting your preferences on reload.
rex.action{
  name = "match_ghostty_appearance",
  title = "Match Ghostty Appearance",
  run = function()
    rex.client.queue("client.theme.import", {
      path = "/Applications/Ghostty.app/Contents/Resources/ghostty/themes/Nocturnal Winter",
    })
    rex.client.queue("client.setting.interface.appearance.scheme", { value = "dark" })
    rex.client.queue("client.setting.terminal.typography.font", { value = "Monaco" })
    rex.client.queue("client.setting.terminal.typography.style", { value = "Regular" })
    rex.client.queue("client.setting.terminal.typography.size", { value = 13 })
    -- Rex expresses this adjustment in percent, not a 1.1 multiplier.
    rex.client.queue("client.setting.terminal.typography.line_height", { value = 10 })
    rex.client.queue("client.setting.terminal.keyboard.option", { value = "left_sends_alt" })
    rex.client.queue("client.setting.terminal.selection.foreground", { value = "theme" })
    rex.client.queue("client.setting.terminal.selection.background", { value = "theme" })
    rex.client.queue("client.setting.terminal.colors.display_p3", { value = false })
    rex.client.queue("client.setting.terminal.colors.palette", { value = false })
    rex.client.queue("client.setting.terminal.colors.contrast", { value = false })
  end,
}
-- No verified Rex equivalents for Ghostty's background-opacity=0.9,
-- background-blur-radius=3, or mouse-hide-while-typing=true.

rex.bind(prefix .. "ctrl+a", "pane.send_key", { key = "ctrl+a" })
rex.bind(prefix .. "a", "pane.send_key", { key = "ctrl+a" })
rex.bind(prefix .. "r", "client.config.reload")
rex.bind(prefix .. "v", "pane.split", { direction = "right" })
rex.bind(prefix .. "b", "pane.split", { direction = "down" })
rex.bind(prefix .. "z", "pane.zoom")
rex.bind(prefix .. "x", "pane.close")
rex.bind(prefix .. "c", "client.tab.new")
rex.bind(prefix .. "n", "client.tab.next")
rex.bind(prefix .. "p", "client.tab.previous")
rex.bind(prefix .. ",", "client.tab.rename")
rex.bind(prefix .. "shift+4", "session.rename") -- $
require("projects")
rex.bind(prefix .. "o", "native_project_picker")
require("urls")
rex.bind(prefix .. "ctrl+u", "url_picker")
for _, kind in ipairs(require("matches")) do
  rex.bind(prefix .. kind.key, kind.name)
end
rex.bind(prefix .. "j", "session.switch")
rex.bind(prefix .. "s", "session.switch")
rex.bind(prefix .. "k", "session.close")
rex.bind(prefix .. "w", "pane.go_to")
rex.bind(prefix .. "shift+9", "session.previous") -- (
rex.bind(prefix .. "shift+0", "session.next")     -- )
-- client.tab.goto counts tabs across every session in the sidebar;
-- tmux-style numbering counts only the current session's windows.
for index = 1, 9 do
  local name = "session_tab_" .. index
  rex.action{
    name = name,
    title = "Go to Session Tab " .. index,
    run = function(ctx)
      local view = assert(rex.call("session.view", { session_id = ctx.session_id }))
      local window = (view.windows or {})[index]
      if not window then return end
      -- The app keeps its own selected tab; session.focus_window doesn't move it.
      rex.client.queue("session.select", {
        session_id = ctx.session_id,
        window_id = window.window_id,
      })
    end,
  }
  rex.bind(prefix .. tostring(index), name)
end

-- Preserve the directions in ~/.tmux.conf, including j=up and k=down.
local directions = {
  h = "left", l = "right", j = "up", k = "down",
  left = "left", right = "right", up = "up", down = "down",
}
for key, direction in pairs(directions) do
  rex.bind("alt+" .. key, "pane.focus", { direction = direction })
end

-- F12 disables interception of Ctrl+A and Alt-navigation for nested tmux.
-- Other Rex Cmd shortcuts still work. Escape also leaves this mode.
rex.bind("f12", "client.mode.enter", { name = "passthrough" })
rex.bind("passthrough/f12", "client.mode.exit")
rex.bind("passthrough/ctrl+a", "pane.send_key", { key = "ctrl+a" })
for key, _ in pairs(directions) do
  rex.bind("passthrough/alt+" .. key, "pane.send_key", { key = "alt+" .. key })
end

-- Paste from the macOS clipboard; vi copy mode still needs a replacement.
rex.bind(prefix .. "]", "pane.paste")

-- Cmd+grave shows/hides Rex; Ghostty uses Cmd+Option+grave.
-- All-Spaces overlay behavior is not verified.
rex.bind("cmd+[Backquote]", "client.visibility.toggle")

-- Pending ports, deliberately not mapped to misleading near-equivalents:
-- Ctrl+A Tab: Extrakto picker; y/Y: copy command line / pane cwd.
-- Ctrl+A =: synchronize panes; Ctrl+A +: rearrange into a tiled grid.
-- Copy-mode o / Ctrl+o / Shift+s: open, edit, search selection.
-- Ctrl+A [: vi copy mode; Ctrl+A Ctrl+k: tms kill-and-jump ordering.
