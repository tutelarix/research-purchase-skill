#!/usr/bin/env bash
# research-purchase — video evidence route.
#
# WHY THIS EXISTS
#   The agent can enumerate video reviews but cannot read them: YouTube watch
#   pages are JS-rendered and the agent is not permitted to route around a
#   failed page fetch with another client. So the video route is a HANDOFF:
#   the buyer runs this, the agent reads the files. Route status stays
#   `handoff` until the files land, then becomes `checked` with the source
#   recorded as "buyer-supplied capture, <date>".
#
# REQUIRES
#   yt-dlp
#   curl_cffi   — verify with: yt-dlp --list-impersonate-targets
#                 Homebrew install: /opt/homebrew/opt/yt-dlp/libexec/bin/python -m pip install curl_cffi
#                 pipx install:     pipx install 'yt-dlp[default,curl-cffi]'
#
# USAGE
#   fetch_video_evidence.sh <video-list-file> <output-dir>
#
#   List file: one video per line, "<id>|<model key>|<note>". # starts a comment.
#
# ENVIRONMENT
#   SUBS_LANGS    caption languages, default "uk,en". Fewer languages = fewer
#                 requests = less chance of HTTP 429. Use one when throttled.
#   YTDLP_COOKIES browser to take cookies from, e.g. "safari", "firefox".
#                 Unset by default. Authenticated requests get a much higher
#                 subtitle rate limit; on macOS the terminal needs Full Disk
#                 Access or the cookie read fails with "Operation not permitted".
#   SLEEP_BETWEEN seconds to wait between videos, default 5. Raise when throttled.
#
# EXIT BEHAVIOUR
#   set -o pipefail is deliberate: without it, piping yt-dlp into tee reports
#   tee's exit status and every failure counts as a success.
set -uo pipefail

LIST="${1:-}"; OUT="${2:-}"
if [ -z "$LIST" ] || [ -z "$OUT" ]; then
  echo "usage: $(basename "$0") <video-list-file> <output-dir>" >&2; exit 2
fi
[ -r "$LIST" ] || { echo "cannot read list: $LIST" >&2; exit 2; }
mkdir -p "$OUT"

LANGS="${SUBS_LANGS:-uk,en}"
GAP="${SLEEP_BETWEEN:-5}"
LOG="$OUT/_run.log"; LANGFILE="$OUT/_langs.txt"
echo "== $(date) ==" | tee "$LOG"

command -v yt-dlp >/dev/null 2>&1 || { echo "yt-dlp not in PATH" | tee -a "$LOG"; exit 1; }
Y="$(command -v yt-dlp)"
echo "yt-dlp $("$Y" --version) | langs: $LANGS | gap: ${GAP}s" | tee -a "$LOG"

IMP=()
# Must exclude rows marked "(unavailable)": without curl_cffi the targets are
# still listed, so a naive name match reports impersonation as working.
if "$Y" --list-impersonate-targets 2>/dev/null \
     | grep -iE '^(chrome|safari|edge|firefox)' | grep -qv 'unavailable'; then
  IMP=(--impersonate chrome); echo "impersonation: on" | tee -a "$LOG"
else
  echo "impersonation: UNAVAILABLE — subtitle downloads will return HTTP 429." | tee -a "$LOG"
  echo "  install curl_cffi, then re-check with: yt-dlp --list-impersonate-targets" | tee -a "$LOG"
fi

CK=()
if [ -n "${YTDLP_COOKIES:-}" ]; then
  CK=(--cookies-from-browser "$YTDLP_COOKIES")
  echo "cookies: $YTDLP_COOKIES" | tee -a "$LOG"
else
  echo "cookies: none (set YTDLP_COOKIES=safari if throttled)" | tee -a "$LOG"
fi

COMMON=(--ignore-config --ignore-no-formats-error --skip-download --no-overwrites
        --extractor-args "youtube:player_client=default,tv"
        --sleep-requests 1 --extractor-retries 5)

# Portable list read, indexed rather than array-length based. `mapfile` is bash
# 4+, and macOS still ships bash 3.2 as /bin/bash -- which is what
# `#!/usr/bin/env bash` resolves to on a stock system. bash 3.2 also treats an
# empty array as unset under `set -u`, so the count is kept in a plain integer.
ROWS=(); NROWS=0
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in ''|'#'*) continue ;; esac
  ROWS[$NROWS]="$line"; NROWS=$((NROWS+1))
done < "$LIST"
if [ "$NROWS" -eq 0 ]; then echo "no videos found in $LIST" | tee -a "$LOG"; exit 2; fi
echo "videos: $NROWS" | tee -a "$LOG"; echo | tee -a "$LOG"

echo "── step 1/2: which caption tracks exist" | tee -a "$LOG"
: > "$LANGFILE"
for i in $(seq 0 $((NROWS-1))); do
  row="${ROWS[$i]}"
  IFS='|' read -r id model note <<< "$row"
  printf '== %s | %s | %s\n' "$id" "${model:-}" "${note:-}" >> "$LANGFILE"
  echo "   $id (${model:-})" | tee -a "$LOG"
  "$Y" "${COMMON[@]}" "${IMP[@]+"${IMP[@]}"}" "${CK[@]+"${CK[@]}"}" --list-subs \
    "https://www.youtube.com/watch?v=$id" >> "$LANGFILE" 2>&1 \
    || echo "   (listing failed)" >> "$LANGFILE"
  echo >> "$LANGFILE"
done
echo | tee -a "$LOG"

echo "── step 2/2: fetch metadata, comments and captions" | tee -a "$LOG"
# R17-5.4, from the second real run. Metadata, comments and each caption
# language were one yt-dlp invocation, so an HTTP 429 on the FIRST language
# failed the whole call and the run lost the English captions and the comment
# thread for that video as well -- evidence that was there for the asking. They
# are separate calls now: what can be had is had, and only what was refused is
# recorded as refused.
RETRY="$OUT/_retry.txt"; : > "$RETRY"
ok=0; fail=0; nosub=0; throttled=0; partial=0
for i in $(seq 0 $((NROWS-1))); do
  row="${ROWS[$i]}"
  IFS='|' read -r id model note <<< "$row"
  echo "── $id · ${model:-} — ${note:-}" | tee -a "$LOG"
  meta_failed=0
  if "$Y" "${COMMON[@]}" "${IMP[@]+"${IMP[@]}"}" "${CK[@]+"${CK[@]}"}" \
      --write-info-json --write-comments \
      -o "$OUT/${id}_%(title).60B.%(ext)s" \
      "https://www.youtube.com/watch?v=$id" 2>&1 | tee -a "$LOG"; then
    ok=$((ok+1)); meta_failed=0
  else
    fail=$((fail+1)); meta_failed=1; echo "   FAILED: $id" | tee -a "$LOG"
  fi
  # One language at a time, in the order given. A refusal on `uk` says nothing
  # about `en`, and the old form never asked.
  got_subs=0; refused_subs=0
  IFS=',' read -r -a WANTED <<< "$LANGS"
  for lang in "${WANTED[@]}"; do
    [ -n "$lang" ] || continue
    if "$Y" "${COMMON[@]}" "${IMP[@]+"${IMP[@]}"}" "${CK[@]+"${CK[@]}"}" \
        --write-subs --write-auto-subs --sub-langs "$lang" --sub-format "vtt/best" \
        -o "$OUT/${id}_%(title).60B.%(ext)s" \
        "https://www.youtube.com/watch?v=$id" 2>&1 | tee -a "$LOG"; then
      got_subs=$((got_subs+1))
    else
      refused_subs=$((refused_subs+1)); echo "   captions refused: $id ($lang)" | tee -a "$LOG"
    fi
    sleep 1
  done
  # The retry list is the short one: only what was refused. Handing back all
  # twenty rows made the second attempt as long as the first and as likely to
  # be throttled, which is why the buyer ran it twice.
  # A metadata failure belongs on the retry list too. The first version listed
  # only caption refusals, so a video whose very first call was throttled was
  # counted as failed, left off the short list, and the closing advice --
  # "metadata and comments are already on disk" -- was false for exactly that
  # row.
  if [ "$meta_failed" -eq 1 ] || { [ "$refused_subs" -gt 0 ] && [ "$got_subs" -eq 0 ]; }; then
    printf '%s\n' "$row" >> "$RETRY"
    partial=$((partial+1))
  fi
  # Both lines must be present. "<id> has no subtitles" refers to MANUAL subs
  # only and is printed even when automatic captions exist, so matching it
  # alone reports videos as caption-less when they are not.
  if grep -q "^$id has no automatic captions" "$LANGFILE" 2>/dev/null \
     && grep -q "^$id has no subtitles" "$LANGFILE" 2>/dev/null; then
    nosub=$((nosub+1))
  fi
  sleep "$GAP"
  echo | tee -a "$LOG"
done

grep -qc '429' "$LOG" 2>/dev/null && throttled=$(grep -c '429' "$LOG")

# R17-5.4: part of the second run's video haul turned out to be machine-made
# and was marked a low-quality source by hand, after the fact. This is not an
# AI detector and does not claim to be one; it is the absence of human signal,
# which is cheap to read and is what the buyer noticed himself: nobody
# commented, nobody captioned it, and there is almost nothing written under it.
LOWSIG="$OUT/_low-signal.txt"
# The scan needs python3, and macOS has not shipped one by default since 12.3.
# Without this the loop below failed silently under `|| true`, the file kept
# only its four comment lines, and the summary printed "no human signal: 0" --
# a clean result for a scan that never ran.
if command -v python3 >/dev/null 2>&1; then LOWSIG_OK=1; else LOWSIG_OK=0; fi
{
  echo "# Videos with no human signal: no comments, automatic captions only,"
  echo "# and a description under 200 characters. NOT a claim that a video is"
  echo "# machine-made -- it is a claim that nothing here shows a person. Open"
  echo "# each one before using it as evidence, and record the verdict yourself."
} > "$LOWSIG"
if [ "$LOWSIG_OK" -eq 0 ]; then
  echo "# NOT RUN: python3 is not on this machine, so nothing was scanned." >> "$LOWSIG"
fi
for f in "$OUT"/*.info.json; do
  [ "$LOWSIG_OK" -eq 1 ] || break
  [ -e "$f" ] || continue
  python3 - "$f" >> "$LOWSIG" <<'PY' || true
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
try:
    data = json.loads(path.read_text(encoding="utf-8"))
except Exception:
    sys.exit(0)
comments = data.get("comments") or []
count = data.get("comment_count")
described = len(str(data.get("description") or ""))
manual = [k for k in (data.get("subtitles") or {})]
if not comments and not count and not manual and described < 200:
    print(f"{data.get('id','?')} | {data.get('title','')[:70]} | "
          f"description {described} chars | no comments | no manual captions")
PY
done

{
  echo "── done: $ok ok, $fail failed"
  echo "no caption track at all:  $nosub  (a finding — route status 'checked', evidence 'none exists')"
  echo "captions written:         $(ls "$OUT"/*.vtt 2>/dev/null | wc -l | tr -d ' ')"
  echo "metadata written:         $(ls "$OUT"/*.info.json 2>/dev/null | wc -l | tr -d ' ')"
  echo "with comments:            $(grep -l '"comments":' "$OUT"/*.info.json 2>/dev/null | wc -l | tr -d ' ')"
  echo "no captions in any language: $partial  (listed in $(basename "$RETRY") -- re-run with that file)"
  if [ "$LOWSIG_OK" -eq 1 ]; then
    echo "no human signal:          $(grep -cv '^#' "$LOWSIG" 2>/dev/null | tr -d ' ')  (see $(basename "$LOWSIG"); open each before using it)"
  else
    echo "no human signal:          NOT CHECKED - python3 is not installed here"
  fi
  if [ "${throttled:-0}" -gt 0 ]; then
    echo
    echo "HTTP 429 seen ${throttled}x. The subtitle endpoint is rate limited per IP and"
    echo "yt-dlp does NOT retry it. Wait 30-60 minutes, then re-run with:"
    echo "  SUBS_LANGS=uk YTDLP_COOKIES=safari SLEEP_BETWEEN=30 $0 \"$RETRY\" \"$OUT\""
    echo "Metadata and comments are unaffected and are already on disk."
  fi
} | tee -a "$LOG"
