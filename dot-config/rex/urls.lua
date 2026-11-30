rex.action{
  name = "url_picker",
  title = "Open URL from Scrollback",
  run = function()
    local terminal = "com.superlogical.terminal"
    local captured, err = rex.block.call(terminal, "format", {
      format = "vt", unwrap = true, max_bytes = 983040,
    })
    if not captured then error(err, 0) end
    local chunks = { captured.content }
    local offset = #captured.content
    while captured.id do
      local part, read_error = rex.block.call(terminal, "blob_read", {
        id = captured.id, offset = offset, max_bytes = 983040,
      })
      if not part then error(read_error, 0) end
      chunks[#chunks + 1] = part.data
      offset = offset + #part.data
      if part.eof then break end
    end
    local text = table.concat(chunks)
    -- Preserve OSC 8 destinations before removing terminal formatting.
    local function osc(payload)
      local url = payload:match("^8;[^;]*;(.+)$")
      return url and (" " .. url .. " ") or ""
    end
    text = text:gsub("\27%]([^\7\27]*)\27\\", osc):gsub("\27%]([^\7\27]*)\7", osc)
    text = text:gsub("\27%[[0-?]*[ -/]*[@-~]", "")

    local matches = {}
    for token in text:gmatch("[^%s<>\"'`%c]+") do
      local position, url = token:match("()(https?://.+)")
      if not url then position, url = token:match("()(www%..+)") end
      if url and (position == 1 or not token:sub(position - 1, position - 1):match("[%w_./]")) then
        -- Keep balanced URL parentheses, but drop prose/Markdown delimiters.
        local previous
        repeat
          previous = url
          url = url:gsub("[.,:;!?]+$", "")
          for _, pair in ipairs{ { "(", ")" }, { "[", "]" }, { "{", "}" } } do
            local _, opens = url:gsub("%" .. pair[1], "")
            local _, closes = url:gsub("%" .. pair[2], "")
            while closes > opens and url:sub(-1) == pair[2] do
              url = url:sub(1, -2)
              closes = closes - 1
            end
          end
        until url == previous
        if url:sub(1, 4) == "www." then url = "https://" .. url end
        matches[#matches + 1] = url
      end
    end
    local items, seen = {}, {}
    for index = #matches, 1, -1 do
      local url = matches[index]
      if not seen[url] then
        seen[url] = true
        items[#items + 1] = { id = url, icon = "link" }
        if #items == 2000 then break end
      end
    end
    local selected, why, detail = rex.ui.pick{
      title = #items == 0 and "No URLs in this pane" or "Open URL from scrollback",
      placeholder = "Filter URLs (newest first)",
      items = items,
    }
    if selected == nil then
      if why ~= "cancelled" then
        error("URL picker: " .. tostring(why) .. " " .. (detail or ""), 0)
      end
      return
    end
    rex.client.queue("client.url.open", { url = selected })
    return { url = selected }
  end,
}
