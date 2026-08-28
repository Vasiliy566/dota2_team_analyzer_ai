---
name: dota2-team-analyzer
description: Analyze a two-to-five-player Dota 2 roster from a STRATZ match or Steam32 IDs, including shared games, five-stack experience, roles, lane duos, recent form, and hero-pool overlap. Use when a user asks to scout opponents, assess team cohesion, or review a Dota 2 lineup; do not use for live in-game automation.
---

# Dota 2 Team Analyzer

Use the bundled deterministic CLI as the source of facts, then explain its Markdown report in the chat. The repository root is the directory containing this file.

## Run

1. Confirm that `.env` exists in the repository root and contains `STRATZ_API_TOKEN`. Never print, quote, commit, or paste the token into a command.
2. Extract a numeric match ID or Steam32 IDs from the user's links.
3. For a match, determine which side contains the requested player, then run:

   ```bash
   scripts/analyze-team match MATCH_ID --side radiant
   ```

   Use `--side dire` for the other side.

4. For an explicit roster, run:

   ```bash
   scripts/analyze-team players ID1 ID2 ID3 ID4 ID5
   ```

5. Base the answer on the generated evidence. Preserve sample sizes and the report's lower-bound warning. Treat win rates from fewer than three shared games as anecdotes, not conclusions.

The default and maximum supported lookback is 100 matches per player. Use a smaller `--history-limit` only when a faster, narrower sample is appropriate. Use `--format json` when another tool needs structured output. If STRATZ omits a private player or returns an API error, report that limitation instead of inventing values.
