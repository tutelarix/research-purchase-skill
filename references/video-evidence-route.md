# Video evidence route

## Why this is a handoff, not a search

The agent can find video reviews and read their metadata. It cannot read their
content. A YouTube watch page ships an almost-empty HTML shell and fills it by
script; the agent's fetcher does not run scripts, and the agent is not
permitted to route around a failed page fetch with a different client. No tool
choice inside the agent's sandbox changes that.

So `video` is the same class of route as *measure it in the shop* or *ask the
seller in writing*: an action only the buyer can perform. The skill must
schedule it, not discover it as a gap at the finalist gate.

## Route status

`video` rows take a third terminal status alongside `checked` and `gap`:

| Status | Meaning |
|---|---|
| `handoff` | The agent has produced the video list and the fetch command; the buyer has not run it yet. Visible in every report as an open item. |
| `checked` | Either the buyer's files have landed and been read, **or** the listing proved no caption track exists for any candidate video. Both are answers. |
| `gap` | The route was not run at all — no list produced, or the buyer declined. |

Never let a missing transcript silently read as `gap` when the listing showed
the video has no captions. "We looked and there is nothing to read" and "we did
not look" are different facts, and the buyer notices when they are merged.

## Buyer prerequisites

Declared alongside vault access, not discovered mid-run:

- `yt-dlp`
- `curl_cffi` — `python3 -m pip install --upgrade 'yt-dlp[default,curl-cffi]'`

The second one is not optional in practice. Without a browser-like TLS
fingerprint YouTube answers the subtitle endpoint with HTTP 429 on the first
request, and yt-dlp does not retry it. The symptom is a run that returns
metadata for everything and transcripts for nothing.

## What the agent generates

At the finalist gate, for every finalist with candidate videos:

1. `NN — video-routes.txt` in the project folder — one line per video:
   `<id>|<model key>|<why this one>`
2. **The launcher, not a command line.** Run
   `python3 scripts/write_video_launcher.py --project <folder> --list "NN — video-routes.txt" --labels <path to JSON>`.
   It copies `fetch_video_evidence.sh` into the project, writes
   `NN — Collect video.command` beside the list with both paths already filled
   in, and marks both executable: the buyer double-clicks it in Finder. The
   launcher checks `yt-dlp` and `curl_cffi` and names what to install instead
   of printing a stack trace, because the person running it is the buyer.

   `--labels` is a path to a JSON object carrying the seven strings the
   launcher prints — `double_click`, `project_folder`, `missing_tool`,
   `impersonate_ok`, `impersonate_missing`, `done`, `close` — and any it omits
   stay English. Without the flag the whole launcher prints English and says so
   on stderr; the buyer is the one who reads it.

   Never hand him the three-line command with paths to fill in. That is what
   the second real run did, and it cost him a terminal session and two wrong
   paths before it ran. `validate_project.py` warns
   `video-list-without-launcher` when a project holds a list and no `.command`.

Output goes into the project folder next to the notes, so provenance travels
with the evidence.

Three files come back beside the captures, and all three are read:

- `_run.log` — the whole run, including every refusal.
- `_retry.txt` — **only** the rows worth trying again: those whose metadata
  call failed, and those where every caption language was refused. Re-run the
  launcher against this file rather than the original list; handing back all
  twenty rows made the second attempt as long as the first and as likely to be
  throttled, which is why the second run's buyer ran it twice.
- `_low-signal.txt` — videos with no comments, no human-made captions and a
  description under 200 characters. This is **not** an AI detector and must
  never be reported as one: it is the absence of human signal. Open each one
  before citing it and record the verdict as your own. If the line reads
  `NOT CHECKED`, `python3` is missing on the buyer's machine and nothing was
  scanned — say so rather than reporting zero.

## Reading the result

Expect captions to be the *least* productive part. In pilot 3, five of eight
videos had no caption track at all, and the transcripts that did exist were
auto-translations. The evidence actually came from:

- **Descriptions** — often a first-person field report with a date, and
  sometimes the maker's own figures. One description carried official weights
  for a whole product line and settled a contradiction three retailers had.
- **Comments** — the richest source by a wide margin. Multi-year follow-ups
  ("how is it after 3 years?" answered by the owner), prices actually paid,
  the seller answering direct questions on record, and complaints that appear
  nowhere in retail review sections.
- **Channel identity** — the description's outbound links establish whose
  channel it is, which can retire a source under the project's source rules
  without watching a second of it.

## Comments are the payload, and most of them are noise

Do not paste the comment thread into the record. A popular video carries tens of
comments and the useful fraction is small; in pilot 3 it was about twenty out of
seventy-nine. Filter before reading into the finalist record.

**Keep** a comment that carries any of: a length of ownership; a weather or field
event; a defect, wear item or failure; a number with a unit; a price actually
paid; a direct comparison with another model; or a seller answering a factual
question on record.

**Drop**: thanks and praise, requests for reviews of other models, arguments
without facts, and anything under ~25 characters.

The highest-value rows in pilot 3 were all of one shape: **an owner answering a
later question under their own old video.** "How is it after three years?" —
answered, with the storm, the price paid, and what they bought next. Nothing in
retail review sections reaches that.

Two traps worth naming:

- **Check the upload date before trusting a demonstration.** The one usable
  transcript in pilot 3 showed pitch order, pole marking and a detachable
  vestibule — and was filmed eleven years before the tent was being bought. It
  is still evidence; it is evidence about that build, and the card must say so.
- **The description establishes the channel.** Outbound links to a national
  retailer, a currency in the purchase price, or a social network can retire a
  source under the project's source rules, or tell you which market the price
  belongs to, without watching a second of video.

## Labelling

| What | Label | Note |
|---|---|---|
| Something shown happening on camera | `demonstration` | Only if a human actually watched it. A transcript line is not a demonstration. |
| The reviewer's judgement, spoken or written | `reviewer-opinion` | |
| An owner's account in a comment | `personal-impression` | Record the date; multi-year follow-ups are the most valuable rows in the set. |
| A figure stated by the maker or seller, including in a comment reply | `advertising-claim` | Upgrade to `measurement` only against a published spec. |
| Auto-translated captions | keep the underlying label, add `auto-translated` to the source | Wording is approximate; substance is usable. |

Source field: `buyer-supplied capture, <date>` — the same provenance shape as
any other fact the buyer supplied directly.

## Failure modes seen in the field

| Symptom | Cause | Fix |
|---|---|---|
| `Requested format is not available` after comments were extracted | `--skip-download` still selects a format; the client returned images only | `--ignore-no-formats-error` |
| `HTTP Error 429` on subtitles, no retry | no browser impersonation available | install `curl_cffi` |
| `Operation not permitted: Cookies.binarycookies` | terminal lacks Full Disk Access | drop `--cookies-from-browser`; it is not needed and its failure doubles every request |
| Empty `automatic_captions` for every video | the `android vr` client does not return caption tracks | force `player_client=default,tv` |
| A previously downloaded transcript disappears on re-run | a failed re-fetch truncated it | `--no-overwrites` |
| Terminal silent for minutes | output redirected to a file | print progress to both |
| `HTTP Error 429` on subtitles **with** impersonation working | per-IP rate limit on the subtitle endpoint, earned by repeated runs. yt-dlp does not retry it: subtitles go through the plain downloader, which treats 429 as fatal | wait 30–60 minutes, then re-run with one language and cookies: `SUBS_LANGS=uk YTDLP_COOKIES=safari SLEEP_BETWEEN=30`. Metadata and comments are unaffected |
| `mapfile: command not found` then `ROWS: unbound variable` | `mapfile` is bash 4+; macOS ships bash 3.2 as `/bin/bash`, which is what `#!/usr/bin/env bash` resolves to on a stock system | read the list with an indexed `while read` loop and keep the count in a plain integer — bash 3.2 also treats an empty array as unset under `set -u` |
| `impersonation: on` while every subtitle request still returns 429 | `--list-impersonate-targets` prints the target names whether or not curl_cffi is installed; a name match alone is a false positive | filter out rows marked `(unavailable)` before deciding |
| Every video reported as success while nothing was written | `if yt-dlp ... \| tee` returns *tee's* status, not yt-dlp's | `set -o pipefail`. This bug silently inverted the summary line for three runs before anyone looked at the file count |

## Tuning when throttled

| Variable | Default | Use |
|---|---|---|
| `SUBS_LANGS` | `uk,en` | one language halves the requests; the second language is what usually trips the limit |
| `YTDLP_COOKIES` | unset | `safari` / `firefox`. Authenticated requests get a far higher subtitle limit. On macOS the terminal needs Full Disk Access, otherwise the cookie read fails with `Operation not permitted` and every request runs twice through the fallback |
| `SLEEP_BETWEEN` | `5` | seconds between videos |
