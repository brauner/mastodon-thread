# mastodon-thread

Publish a block of text as a single **numbered thread** on Mastodon.

It reads text from a file (or stdin), splits it to fit the target instance's
per-post character limit, numbers each post `[n/m]`, and posts them as a chained
reply thread under your account. Works with any Mastodon instance. Written in
Python 3, standard library only — no dependencies.

## Highlights

- **Any instance.** The per-post limit is auto-discovered from the instance
  (`GET /api/v2/instance`), so it adapts to servers with 500, 5000, … char caps.
- **Never splits mid-word.** Text is broken on paragraph → sentence → word
  boundaries; only a single token larger than a post's usable space (the limit
  minus the numbering counter) is hard-split, and never inside an emoji/accent
  grapheme cluster.
- **Conservative counting.** URLs count as a fixed width (23 by default) and
  the domain of a remote `@user@host` mention is free, mirroring Mastodon's own
  rules — tuned to never count *less* than the server, with a small safety
  margin (`--margin`, default 3) whenever URLs or mentions are present.
- **Reflows hard-wrapped drafts.** Input filled at a column (`fmt`/`gq`/`M-q`
  style, e.g. 72-column commit-message prose) is detected and unfilled
  automatically: a line joins the next exactly when the break was forced by
  the fill column, so lists, quotes, code blocks, and deliberate short lines
  (sign-offs, poetry) survive untouched. `--unfill` / `--no-unfill` override
  the detection, and the dry-run summary says what happened.
- **Dry-run by default.** You always see the exact split thread first; nothing is
  posted until you pass `--execute`.
- **Resumable.** Every run keeps a journal under
  `$XDG_STATE_HOME/mastodon-thread/`; if a thread fails partway (network, rate
  limit, Ctrl-C), `--execute --resume` continues it exactly where it stopped —
  hours or days later. Each post also carries an `Idempotency-Key` as a second
  line of defense, and rate limits (HTTP 429) are retried automatically per
  `Retry-After`.
- **Stays in order for remote followers.** Consecutive posts are paced a few
  seconds apart (`--delay`, default 5). Posts created within the same second
  show up in *random* order on other instances — never on your own, which is
  why it's easy to miss (see [Notes](#notes)). `--delay 0` disables pacing.

## Setup

1. On your instance, go to **Preferences → Development → New application**.
2. Give it a name; enable the scope **`write:statuses`** (optionally also
   **`read:accounts`**, which lets the tool show your handle in the confirmation
   prompt). Submit.
3. Open the application and copy **“Your access token”**.
4. Make the token available in any one of these ways (highest precedence first):
   - `--token <TOKEN>`
   - `export MASTODON_ACCESS_TOKEN=<TOKEN>`
   - a config file (below).

### Config file

```
cp mastodon-thread.conf.example ~/.config/mastodon-thread.conf
chmod 600 ~/.config/mastodon-thread.conf
$EDITOR ~/.config/mastodon-thread.conf
```

The file supports multiple instances (see `mastodon-thread.conf.example`):

```ini
[default]
instance = mastodon.social

[mastodon.social]
access_token = xxxxxxxx

[fosstodon.org]
access_token = yyyyyyyy
```

### Install on PATH (optional)

```
ln -s "$PWD/mastodon-thread" ~/.local/bin/mastodon-thread
```

## Usage

```
mastodon-thread [OPTIONS] [FILE]
```

`FILE` is the text to post; `-` or omitting it reads from stdin.

```
# Preview how a file would be threaded (dry-run — the default)
mastodon-thread post.txt

# Actually publish it
mastodon-thread --execute post.txt

# Pipe text in and target a specific instance (the confirmation prompt
# comes from the terminal, so piping still works without --yes)
cat notes.md | mastodon-thread --instance fosstodon.org --execute -

# Continue a thread that failed partway
mastodon-thread --execute --resume post.txt

# Unlisted thread, no numbering
mastodon-thread --visibility unlisted --no-number --execute post.txt

# Exercise splitting offline with a tiny limit
mastodon-thread --limit 80 post.txt
```

Input must be UTF-8 (file or stdin).

### Options

| Option | Description |
| --- | --- |
| `-e, --execute` | Actually post. Default is a dry-run preview. |
| `-y, --yes` | Skip the confirmation prompt when executing. |
| `--instance HOST` | Instance host. Default: config/env or `mastodon.social`. |
| `--token TOKEN` | Access token (overrides env/config). |
| `--visibility V` | `public` (default), `unlisted`, `private`, or `direct`. |
| `--reply-visibility V` | Visibility for replies (default: same as `--visibility`). |
| `--language LANG` | ISO 639-1 code (optional). |
| `--no-number` | Disable the `[n/m]` numbering. |
| `--number-format F` | `prefix-bracket` (default), `suffix-paren`, `suffix-bare`, `emoji-prefix`. |
| `--unfill` | Reflow hard-wrapped input even when auto-detection is unsure. |
| `--no-unfill` | Keep the input's line breaks exactly as written. |
| `--limit N` | Override the per-post character limit (skips discovery). |
| `--margin N` | Safety chars reserved per post against server-side count drift; only applied when the text contains URLs or mentions (default: 3). |
| `--delay S` | Seconds between posts (default: 5; `0` disables). Keeps the thread in order for followers on other instances — see [Notes](#notes). |
| `--resume` | Continue the newest incomplete thread for this same input. |
| `--force-new` | Post again even if an identical thread was already posted or left incomplete. |

## How splitting works

Hard-wrapped input is reflowed first (see above), so any newline that remains
is intentional. The text is then packed greedily into as few posts as possible
while keeping each one (including its `[n/m]` counter and the safety margin)
within the limit. It prefers to break on blank lines, then on kept line breaks
(a bullet list splits between items, never mid-item), then sentence ends, then
spaces; a single token longer than a post's usable space is hard-split as a
last resort with a warning, without ever cutting a grapheme cluster (ZWJ
emoji, combining accents, flags). The counter width is accounted for up front,
so a thread that grows past 9 posts (two-digit counters) still fits.

## Notes

- Threads posted in rapid succession appear **out of order for followers on
  other instances** — never on your own, so the author doesn't notice. Two
  things go wrong when posts are created sub-second apart. First, a receiving
  Mastodon instance orders its timelines by an ID it re-derives from the
  post's `published` timestamp **truncated to whole seconds plus random
  milliseconds** (`Mastodon::Snowflake.id_at`), so posts sharing a second land
  in random relative order on every remote instance. Second, federation
  deliveries are parallel jobs on both the sending and receiving side, so
  near-simultaneous posts can also simply *arrive* reversed — which is the
  order live streaming views and most non-Mastodon servers show. The default
  `--delay 5` puts consecutive timestamps in distinct seconds (fixing the
  first) with headroom for in-order arrival (mitigating the second). The reply
  chain itself is never affected: opening any post of the thread always shows
  the right order.
- Visibility defaults to **public**. Pass `--visibility unlisted` (and/or
  `--reply-visibility unlisted`) if you'd rather not fill followers' timelines.
- If a run fails partway, the tool prints the posts that already went out and
  records everything in a journal (`$XDG_STATE_HOME/mastodon-thread/`, or
  `~/.local/state/mastodon-thread/`); re-run with `--execute --resume` to
  continue the thread exactly where it stopped — the already-published posts
  are skipped and the reply chain continues from the recorded ids, no matter
  how much time has passed.
- Re-running the same input plainly is guarded: an incomplete thread points
  you at `--resume`, and a thread already completed within the last 24h points
  you at `--force-new`. `--force-new` always starts a fresh thread.
- Transient failures (HTTP 429 rate limits per `Retry-After`, 5xx, network
  errors) are retried a few times automatically; the per-request
  `Idempotency-Key` makes those retries duplicate-free.

## Tests

```
python3 tests/test_split.py
```

Offline unit tests (`unittest`-based, so they also work under `python3 -O`)
for the splitter, the character counting, the idempotency keys, and the run
journal — no network or token required.

## License

[MIT](LICENSE).
