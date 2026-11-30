-- Local Mac project launcher. Discovery reads the user's existing tms config.
local directory = os.getenv("HOME") .. "/.config/rex/"
local python = "/opt/homebrew/bin/python3"
local state_directory = (os.getenv("XDG_STATE_HOME") or (os.getenv("HOME") .. "/.local/state")) .. "/rex/"
local sessions_file = state_directory .. "project-sessions.json"
local project_sessions = {}
local stored = io.open(sessions_file, "r")
if stored then
  project_sessions = rex.json.decode(stored:read("*a")) or {}
  stored:close()
end

local function command(argv)
  local result, err = rex.exec(argv, { timeout = 5 })
  if not result then error(err, 0) end
  if not result.ok then error(result.stderr, 0) end
  return result.stdout
end

local function open_project(selected)
  command{ python, "-c", "import os,sys; assert os.path.isdir(sys.argv[1]), 'Project directory no longer exists'", selected.path }
  local sessions = assert(rex.call("session.list", {}))
  local id = project_sessions[selected.path]
  local live = false
  for _, session in ipairs(sessions.sessions or {}) do
    if session.session_id == id then live = true end
  end
  if not live then
    local created, create_error = rex.call("session.create", {
      label = selected.name,
      initial_windows = {{
        layout = rex.layout.block{
          flavor = "com.superlogical.terminal.shell",
          options = { cwd = selected.path },
        },
      }},
    })
    if not created then error(create_error, 0) end
    id = created.session_id
    project_sessions[selected.path] = id
    command{ "/bin/mkdir", "-p", state_directory }
    local file = assert(io.open(sessions_file, "w"))
    file:write(rex.json.encode(project_sessions))
    file:close()
  end
  return id
end

rex.action{
  name = "native_project_picker",
  title = "Open Project Session (Native)…",
  run = function(ctx)
    if ctx.server then
      error("This picker uses this Mac's tms paths; open it from a local Rex session", 0)
    end
    if not rex.ui or not rex.ui.pick then
      error("The native project picker requires a Rex app and server with Custom UI support (API revision 17 or newer). Update Rex, then retry Ctrl+A O.", 0)
    end
    local entries = assert(rex.json.decode(command{ python, directory .. "projects.py" }))
    if #entries == 0 then error("No Git projects or bookmarks found in your tms configuration", 0) end
    local items, by_path = {}, {}
    local home = os.getenv("HOME") .. "/"
    for _, entry in ipairs(entries) do
      local path = entry.path
      if path:sub(1, #home) == home then path = "~/" .. path:sub(#home + 1) end
      items[#items + 1] = {
        id = entry.path,
        title = entry.name,
        subtitle = path,
        icon = entry.kind == "git" and "branch" or "star",
        detail = entry.kind == "git" and "Git" or "Bookmark",
      }
      by_path[entry.path] = entry
    end
    local selected, why, detail = rex.ui.pick{
      title = "Open project session",
      placeholder = "Filter Git projects and bookmarks",
      value = "",
      items = items,
    }
    if selected == nil then
      if why ~= "cancelled" then
        rex.log("warn", "Native project picker: " .. tostring(why) .. " " .. (detail or ""))
      end
      return
    end
    local entry = assert(by_path[selected], "Unknown project selection")
    local id = open_project(entry)
    rex.client.queue("session.select", { session_id = id })
    return { session_id = id, path = entry.path }
  end,
}
