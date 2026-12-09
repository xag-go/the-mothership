---
name: frugal-new-session
description: "Use when the topic changes or the chat is long. Offers new session/compact/carry on."
---

# New session check

Never offer because a number was reached alone. Go down these questions in order; the first "yes" decides.
Offer ONE option, as the last line of the reply, with its reason in a few words.

1. **Task done, or the user switched to an unrelated topic?** → new session. A small side question → carry on, say nothing.
2. **Same task, but the chat sat idle past the cache life and is past ~100k?** (the hook says "sat idle") → new
   session from the handoff. Compacting now pays the whole chat at full price; a new session pays nothing for it.
3. **The user says they are leaving (a pause longer than the cache life) and the chat is past ~100k?** → compact now,
   while the cache is warm; or the handoff when the task is nearly done.
4. **Working without a pause:**
   - under ~150k (cheap tier: ~100k) → say nothing;
   - 150k–300k and about 10 or more calls of work left → compact;
   - 150k–300k and nearly done → carry on, new session when done;
   - past ~300k → compact now.
5. **Signs of forgetting, at any size** (you broke a rule the user gave, re-read a file you already read, repeated
   an error, asked something already answered) → say what was lost and offer compact or a new session.

Cache life: 1 h for a Claude Code main chat, 5 min for most other hosts (`ROUTING.md`).

Before either one: the user's standing rules, the decisions with their reasons, and pasted sources are in files.
- new session: run the `frugal-handoff` skill, then the user opens a fresh chat.
- compact: always say what to keep (the user's rules word for word, decisions and reasons, context mentioned,
  open points, next step, the handoff file's path). A plain "summarize" loses what nobody asked for yet.

Line examples: `Compact now: same task, 210k, a lot left, cache warm.` · `New session: back after 2 h, cache gone,
handoff ready.` · `Carry on: 180k but two steps left.`

Never switch the chat's model to save money; send the work to a helper instead.
