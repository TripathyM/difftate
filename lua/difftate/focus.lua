-- What the Neovim viewer tells the watcher of the reviewer's focus (PUT /api/focus, viewer guide
-- 3.9): the file of the current window, or none, for the time per file. As the browser's web/focus.js:
-- none when Neovim loses the focus, or after opts.idle_ms with no key; the file again on the next key.
local M = {}

local GROUP = "difftate_focus"
local NS = vim.api.nvim_create_namespace(GROUP) -- vim.on_key's

--- Start reporting: file_here() is the file the reviewer has open now (nil: none); send(file or
--- nil) is called each time that changes. Returns stop(), which reports none and ends it.
function M.start(file_here, send, idle_ms)
  local file, sent, here, stopped = nil, false, true, false
  local idle = vim.uv.new_timer()
  local function report()
    local now = here and file or nil
    if sent ~= false and now == sent then
      return
    end
    sent = now
    send(now)
  end
  local function leave()
    if stopped then
      return
    end
    here = false
    idle:stop()
    report()
  end
  local function active()
    if stopped then
      return -- scheduled before stop()
    end
    here = true
    idle:stop()
    idle:start(idle_ms, 0, vim.schedule_wrap(leave))
    report()
  end
  local function look()
    -- A float (the compose or read float) stands over the file: the reviewer still has that one open
    if vim.api.nvim_win_get_config(0).relative == "" then
      file = file_here()
      report()
    end
  end
  local group = vim.api.nvim_create_augroup(GROUP, { clear = true })
  vim.api.nvim_create_autocmd({ "BufEnter", "WinEnter" }, { group = group, callback = look })
  vim.api.nvim_create_autocmd("FocusLost", { group = group, callback = leave })
  -- In on_key Neovim's state can't change: the report waits for the main loop
  vim.on_key(function()
    vim.schedule(active)
  end, NS)
  file = file_here()
  active()
  return function()
    stopped = true
    vim.on_key(nil, NS)
    vim.api.nvim_del_augroup_by_id(group)
    idle:stop()
    idle:close()
    file = nil
    report()
  end
end

return M
