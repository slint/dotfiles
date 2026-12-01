-- Scrollback pickers that replace the tmux regex searches (prefix + key).
-- Choosing a match copies it to the clipboard, like search + yank did.
-- Rex's Lua lacks %f frontiers, so `edge` (a char class) bounds whole words.
local function gather(pattern, keep, edge)
  return function(text)
    local found = {}
    for first, match, after in text:gmatch("()(" .. pattern .. ")()") do
      if edge and (text:sub(first - 1, first - 1):match(edge) or text:sub(after, after):match(edge)) then
        match = nil
      end
      if match and keep then match = keep(match) end
      if match then found[#found + 1] = match end
    end
    return found
  end
end

local kinds = {
  {
    name = "file_picker", noun = "file paths", one = "File Path", key = "ctrl+f",
    -- Paths with a directory and an extension; drop quotes, punctuation, :line:col.
    find = gather("[^%s<>\"'`%c()%[%]{}]+", function(token)
      token = token:gsub("[.,;!?]+$", ""):gsub(":%d+:?%d*:?$", "")
      if token:match("^[~%w_./+-]+$") and token:match("/[^/]*%.%a%w*$")
        and not token:find("//", 1, true) then
        return token
      end
    end),
  },
  {
    name = "croc_picker", noun = "croc codes", one = "Croc Code", key = "ctrl+c",
    find = gather("croc %d%d%d%d%-%a+%-%a+%-%a+"),
  },
  {
    name = "uuid_picker", noun = "UUIDs", one = "UUID", key = "alt+d",
    find = gather(("%x"):rep(8) .. "%-" .. ("%x"):rep(4) .. "%-" .. ("%x"):rep(4)
      .. "%-" .. ("%x"):rep(4) .. "%-" .. ("%x"):rep(12), nil, "%x"),
  },
  {
    name = "ip_picker", noun = "IP addresses", one = "IP Address", key = "alt+i",
    find = gather("%d+%.%d+%.%d+%.%d+", function(ip)
      for part in ip:gmatch("%d+") do
        if #part > 3 or tonumber(part) > 255 then return nil end
      end
      return ip
    end, "[%d.]"),
  },
  {
    name = "hash_picker", noun = "git hashes", one = "Git Hash", key = "alt+h",
    -- Whole hex words of 7-40 chars with a letter, so plain numbers are skipped.
    find = gather("%x+", function(word)
      return #word >= 7 and #word <= 40 and word:find("%a") and word or nil
    end, "%w"),
  },
}

for _, kind in ipairs(kinds) do
  rex.action{
    name = kind.name,
    title = "Copy " .. kind.one .. " from Scrollback",
    run = function()
      local found = kind.find(require("scrollback")())
      local items, seen = {}, {}
      for index = #found, 1, -1 do
        local match = found[index]
        if not seen[match] then
          seen[match] = true
          items[#items + 1] = { id = match }
          if #items == 2000 then break end
        end
      end
      local selected, why, detail = rex.ui.pick{
        title = #items == 0 and ("No " .. kind.noun .. " in this pane")
          or ("Copy " .. kind.one .. " from Scrollback"),
        placeholder = "Filter (newest first)",
        items = items,
      }
      if selected == nil then
        if why ~= "cancelled" then
          error(kind.name .. ": " .. tostring(why) .. " " .. (detail or ""), 0)
        end
        return
      end
      local result, err = rex.exec({ "pbcopy" }, { stdin = selected })
      if not (result and result.ok) then
        error("pbcopy: " .. tostring(err or result.stderr), 0)
      end
      return { copied = selected }
    end,
  }
end

return kinds
