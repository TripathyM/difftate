-- What a thread looks like, as text: the lines drawn under its anchor, the one line it
-- shrinks to, and the markdown of the read float. Thread JSON is the review API's
-- (lib/difftate/adapters/inbound/review_api/json_format.py); the words are the
-- deleted Herdr viewer's (ADR 0008).
local wrap = require("difftate.wrap")

local M = {}

-- Where an open thread stands in the loop (the API's thread state)
local STATE_LABEL = {
  held = "held until you submit", waiting = "waiting for agent", queued = "queued", working = "agent working",
  replied = "agent replied", failed = "failed: no reply",
}

local BAR = "│ "
local INDENT = "  "
local QUOTED_MAX = 8 -- lines of quoted code
local NOTE_MAX = 6 -- lines of a note: its steps while it works can be long
local MIN_COLUMNS = 20
-- A thread with more comments than this is long. The browser view has the same rule (long_threads.js)
local LONG = 3
-- A line that stands for fewer hidden comments than this saves no room
local WORTH_HIDING = 2

-- A comment or a reply, not a note of difftate's
local function is_written(comment)
  return comment.kind == "comment" or comment.kind == "reply"
end

-- Who wrote a comment, as a thread shows it, and how: its role, "reviewer" or "agent", then its
-- name when it has one ("reviewer security-bot", "agent opus"), or "note" for difftate's own.
-- The role always comes first: a name alone could pose as the other role
local function who_of(comment)
  if comment.author == "difftate" then
    return "note", "DifftateNote"
  end
  local role = comment.author == "agent" and "agent" or "reviewer"
  local hl = role == "agent" and "DifftateAgent" or "DifftateReviewer"
  return comment.by and (role .. " " .. comment.by) or role, hl
end

-- What follows the writer of a held comment. In a held thread the heading says it all: which
-- comment waits matters where it doesn't
local function held_mark(thread, comment)
  return (comment.held and thread.state ~= "held") and " · held" or ""
end

--- Whether the thread is on a deleted line (the old side).
function M.is_old(thread)
  return thread.anchor ~= nil and thread.anchor.side == "old"
end

--- Whether the thread shrinks to one line unless the reviewer expands them all:
--- resolved and dismissed threads do. An open outdated thread stays in full: its code
--- changed, but its question still waits for an answer.
function M.is_one_line(thread)
  return thread.status ~= "open"
end

--- How many comments and replies the thread holds (notes are not counted).
function M.count(thread)
  local n = 0
  for _, c in ipairs(thread.comments or {}) do
    if is_written(c) then
      n = n + 1
    end
  end
  return n
end

--- "open · agent working", "resolved by security-bot", "dismissed"
function M.status_label(thread)
  if thread.status == "open" then
    local where = STATE_LABEL[thread.state or "waiting"] or thread.state or "waiting for agent"
    -- A thread a run works on may have a held comment too: it says both
    if thread.held and thread.state ~= "held" then
      where = where .. " · " .. STATE_LABEL.held
    end
    return "open · " .. where
  end
  local by = thread.statusBy and (" by " .. thread.statusBy) or ""
  return thread.status .. by
end

-- "lines 3-5", "deleted line 4", or nil for one line of the new side
local function place(thread)
  local a = thread.anchor
  if not a then
    return nil
  end
  local range = a.startLine == a.endLine and tostring(a.startLine) or ("%d-%d"):format(a.startLine, a.endLine)
  if a.side == "old" then
    return (a.startLine == a.endLine and "deleted line " or "deleted lines ") .. range
  end
  return a.startLine ~= a.endLine and ("lines " .. range) or nil
end

local function head_text(thread)
  local parts = { (thread.status == "open" and "●" or "○") .. " " .. M.status_label(thread) }
  if thread.outdated then
    table.insert(parts, "outdated")
  end
  table.insert(parts, place(thread))
  return table.concat(parts, " · ")
end

local function plural(n, word)
  return ("%d %s%s"):format(n, word, n == 1 and "" or "s")
end

local function first_words(thread)
  local first = (thread.comments and thread.comments[1] and thread.comments[1].body) or ""
  return vim.trim((first:gsub("%s+", " ")))
end

--- The one line a resolved or dismissed thread shrinks to, in <columns>:
--- its status, its comment count and the first words of its first comment.
function M.summary(thread, columns)
  local line = ("%s · %s"):format(head_text(thread), plural(M.count(thread), "comment"))
  local words = first_words(thread)
  local room = columns - vim.fn.strdisplaywidth(line) - vim.fn.strdisplaywidth(" · “”")
  if words ~= "" and room >= 8 then
    line = ("%s · “%s”"):format(line, wrap.truncate(words, room))
  end
  return wrap.truncate(line, columns)
end

-- The code of the anchor as quoted lines, with a mark: at most QUOTED_MAX of them
local function quoted(code, mark, columns)
  local out = {}
  local lines = vim.split((code or ""):gsub("\n$", ""), "\n", { plain = true })
  for i, text in ipairs(lines) do
    if i > QUOTED_MAX then
      table.insert(out, { text = ("… %d more lines"):format(#lines - QUOTED_MAX), hl = "DifftateDim" })
      break
    end
    table.insert(out, { text = wrap.truncate(mark .. " " .. text:gsub("\t", "  "), columns),
                        hl = mark == "-" and "DifftateDeleted" or "DifftateCode" })
  end
  return out
end

-- The comments of a long thread that are not drawn: from, to (the indexes of the first and last
-- of them, notes between them too) and count (comments and replies among them); nil for a
-- thread that is not long
local function hidden_run(thread)
  local written = {}
  for i, c in ipairs(thread.comments or {}) do
    if is_written(c) then
      table.insert(written, i)
    end
  end
  if #written <= LONG then
    return nil
  end
  -- Shown: the first comment, and all from the coding agent's newest reply on (the last
  -- comment, if there is none), notes too: what needs the reviewer is there
  local tail, reply = written[#written], nil
  for _, i in ipairs(written) do
    if thread.comments[i].author == "agent" then
      tail, reply = i, i
    end
  end
  -- A held comment the reply stands under isn't answered by it: that one is never hidden
  for i, c in ipairs(thread.comments) do
    if c.held then
      if reply and i < reply then
        tail = i
      end
      break
    end
  end
  local from, to = written[1] + 1, tail - 1
  local count = 0
  for _, i in ipairs(written) do
    if i >= from and i <= to then
      count = count + 1
    end
  end
  return count >= WORTH_HIDING and { from = from, to = to, count = count } or nil
end

--- The lines drawn for <thread> in <columns> columns (after the bar): { { text, hl } }.
--- <expanded>: every thread is drawn in full; without it a resolved or dismissed one is one
--- line, and a long open one hides comments behind a line that counts them.
function M.lines(thread, columns, expanded)
  columns = math.max(columns, MIN_COLUMNS)
  if M.is_one_line(thread) and not expanded then
    return { { text = M.summary(thread, columns), hl = "DifftateDim" } }
  end
  local out = { { text = head_text(thread), hl = thread.status == "open" and "DifftateHead" or "DifftateDim" } }
  local anchor = thread.anchor
  if anchor and anchor.side == "old" and anchor.code then
    vim.list_extend(out, quoted(anchor.code, "-", columns))
  elseif anchor and thread.outdated and anchor.code then
    table.insert(out, { text = "code when written (it changed since)", hl = "DifftateDim" })
    vim.list_extend(out, quoted(anchor.code, ">", columns))
  end
  local hidden = not expanded and hidden_run(thread)
  for i, c in ipairs(thread.comments or {}) do
    if hidden and i >= hidden.from and i <= hidden.to then
      if i == hidden.from then
        table.insert(out, { text = ("… %d more comments"):format(hidden.count), hl = "DifftateDim" })
      end
      goto continue
    end
    local who, hl = who_of(c)
    local body = c.body or ""
    if who == "note" then
      local note = vim.split(body, "\n", { plain = true })
      body = table.concat(vim.list_slice(note, 1, NOTE_MAX), "\n")
      if #note > NOTE_MAX then
        body = body .. ("\n… %d more lines"):format(#note - NOTE_MAX)
      end
    end
    table.insert(out, { text = who .. held_mark(thread, c), hl = hl })
    for _, text in ipairs(wrap.wrap(body, columns - #INDENT)) do
      table.insert(out, { text = INDENT .. text, hl = hl == "DifftateNote" and "DifftateNote" or "DifftateBody" })
    end
    ::continue::
  end
  return out
end

--- <thread>'s virtual lines for an extmark, as a box <columns> wide: { { chunk } } for each line,
--- a bar, the line and spaces up to <columns>, all on the box's background (DifftateBox). The
--- deleted code a thread quotes keeps its own colour to the end of the line.
function M.virt_lines(thread, columns, expanded)
  local out = {}
  for _, line in ipairs(M.lines(thread, columns - #BAR, expanded)) do
    local deleted = line.hl == "DifftateDeleted"
    local room = columns - vim.fn.strdisplaywidth(BAR) - vim.fn.strdisplaywidth(line.text)
    local chunks = {
      { BAR, { "DifftateBox", "DifftateBar" } },
      { line.text, deleted and "DifftateDeleted" or { "DifftateBox", line.hl } },
    }
    if room > 0 then
      table.insert(chunks, { (" "):rep(room), deleted and "DifftateDeleted" or "DifftateBox" })
    end
    table.insert(out, chunks)
  end
  return out
end

--- The sign text of <thread>: filled while it is open.
function M.sign(thread)
  return thread.status == "open" and "●" or "○"
end

--- The read float's lines: <thread> in full, as markdown. <file_type>: the language of
--- the anchor's code, for its fence.
function M.markdown(thread, file_type)
  local out = { "# " .. head_text(thread) }
  local a = thread.anchor
  if a then
    table.insert(out, "")
    table.insert(out, ("`%s` %s"):format(a.file, a.startLine == a.endLine and ("line " .. a.startLine)
      or ("lines %d-%d"):format(a.startLine, a.endLine)))
  end
  if a and a.code and (thread.outdated or a.side == "old") then
    table.insert(out, "")
    table.insert(out, a.side == "old" and "Deleted code:" or "Code when written (it changed since):")
    table.insert(out, "```" .. (file_type or ""))
    vim.list_extend(out, vim.split((a.code:gsub("\n$", "")), "\n", { plain = true }))
    table.insert(out, "```")
  end
  for _, c in ipairs(thread.comments or {}) do
    local who = who_of(c) .. held_mark(thread, c)
    table.insert(out, "")
    -- "2026-11-20T17:17:31.381Z" is written "2026-11-20 17:17 UTC"
    local day, minute = tostring(c.time or ""):match("^(%d+%-%d+%-%d+)T(%d+:%d+)")
    table.insert(out, "## " .. who .. (day and (" · %s %s UTC"):format(day, minute) or ""))
    table.insert(out, "")
    vim.list_extend(out, vim.split((c.body or ""):gsub("\r", ""), "\n", { plain = true }))
  end
  return out
end

return M
