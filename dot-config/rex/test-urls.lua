local action
local register = rex.action
rex.action = function(definition) action = definition.run end
dofile(os.getenv("HOME") .. "/.config/rex/urls.lua")
rex.action = register

rex.action{
  name = "test_urls",
  title = "Test URL Picker",
  run = function()
    local offered, opened, choice
    rex.ui.pick = function(opts)
      offered = opts
      if choice then return opts.items[choice].id end
      return nil, "cancelled"
    end
    rex.client.queue = function(name, args)
      assert(name == "client.url.open")
      opened = args.url
    end
    local function check(expected, selected)
      choice, opened = selected, nil
      local result = action()
      assert(#offered.items == #expected,
        "item count: " .. #offered.items .. " expected " .. #expected)
      for i, url in ipairs(expected) do
        assert(offered.items[i].id == url,
          "item " .. i .. ": " .. offered.items[i].id .. " != " .. url)
      end
      if selected then
        assert(opened == expected[selected] and result.url == expected[selected])
      else
        assert(opened == nil and result == nil)
      end
    end

    local input, split
    rex.block.call = function(_, method, args)
      if method == "format" then
        assert(args.unwrap and args.format == "vt")
        return {content = split and input:sub(1, split) or input, id = split and 7 or nil}
      end
      assert(method == "blob_read" and args.id == 7 and args.offset == split)
      return {data = input:sub(split + 1), eof = true}
    end
    input = "https://a.example/old https://b.example/new https://a.example/old"
    check({"https://a.example/old", "https://b.example/new"}, 2)
    input = "[link](https://en.wikipedia.org/wiki/URL_(disambiguation)). [(https://example.org/x?one=1&two=2#part)]"
    check({"https://example.org/x?one=1&two=2#part", "https://en.wikipedia.org/wiki/URL_(disambiguation)"})
    input = "http://www.example.org/a https://www.example.net/b www.example.com/path"
    check({"https://www.example.com/path", "https://www.example.net/b", "http://www.example.org/a"})
    input = "\27[31mhttps://example.org/co\27[0mlor\27[0m\n\27]8;;https://example.com/bell\7label\27]8;;\7\n\27]8;id=1;https://example.net/st\27\\hidden\27]8;;\27\\"
    split = 61
    check({"https://example.net/st", "https://example.com/bell", "https://example.org/color"})
    split = nil
    input = "see\27[1Chttps://a.example/x\27[2Cnext"
    check({"https://a.example/x"})
    input = "No links here. ssh://host javascript:alert(1) git@example.com:repo"
    check({})
    assert(offered.title == "No URLs in this pane")
    local many, expected = {}, {}
    for i = 1, 2001 do many[i] = "https://example.org/" .. i end
    for i = 1, 2000 do expected[i] = "https://example.org/" .. (2002 - i) end
    input = table.concat(many, "\n")
    check(expected)
    return "Passed: selection, cancellation, ordering, deduplication, delimiters, query/fragment, www, color, OSC 8 BEL/ST, chunking, cursor-forward gaps, empty input, 2000-item limit"
  end,
}
