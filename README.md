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
  boundaries; only a single token larger than a whole post is hard-split.
- **Correct counting.** URLs count as a fixed width (23 by default) and the
  domain of a remote `@user@host` mention is free, matching Mastodon's own count.
- **Dry-run by default.** You always see the exact split thread first; nothing is
  posted until you pass `--execute`.
- **Safe retries.** Each post carries an `Idempotency-Key`, so re-running a
  failed thread within ~1h will not create duplicates.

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

# Pipe text in, target a specific instance, skip the confirmation
cat notes.md | mastodon-thread --instance fosstodon.org --execute --yes -

# Unlisted thread, no numbering
mastodon-thread --visibility unlisted --no-number --execute post.txt

# Exercise splitting offline with a tiny limit
mastodon-thread --limit 80 post.txt
```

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
| `--limit N` | Override the per-post character limit. |
| `--delay S` | Seconds to wait between posts. |
| `--force-new` | Repost even identical text within the idempotency window. |

## How splitting works

The text is packed greedily into as few posts as possible while keeping each
one (including its `[n/m]` counter) within the limit. It prefers to break on
blank lines, then sentence ends, then spaces; a single token longer than a whole
post (a giant URL-free string) is hard-split as a last resort with a warning.
The counter width is accounted for up front, so a thread that grows past 9 posts
(two-digit counters) still fits.

## Notes

- Visibility defaults to **public**. Pass `--visibility unlisted` (and/or
  `--reply-visibility unlisted`) if you'd rather not fill followers' timelines.
- If a run fails partway, the tool prints the posts that already went out;
  re-running the same input within ~1h continues safely without duplicates.
  Use `--force-new` to deliberately start a fresh thread from identical text.

## Tests

```
python3 tests/test_split.py
```

Offline unit tests for the splitter — no network or token required.
