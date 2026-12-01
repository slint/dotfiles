-- Focused pane's scrollback as plain text, soft wraps joined.
return function()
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
  -- The capture emits skipped (never written) cells as cursor-forward, not spaces.
  text = text:gsub("\27%[(%d*)C", function(n) return (" "):rep(tonumber(n) or 1) end)
  return (text:gsub("\27%[[0-?]*[ -/]*[@-~]", ""))
end
