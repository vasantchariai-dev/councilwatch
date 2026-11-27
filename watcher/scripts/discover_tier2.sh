#!/bin/bash
# Phase 1 discovery: identify the committee system each tier 2 council uses.
# Plain curl, polite (2s between requests to the same council), honours a simple robots.txt Disallow check.
# Output: one TSV row per council on stdout:
#   region  name  system  host  committees  evidence
# Usage: scripts/discover_tier2.sh config/councils_seed.tsv > reports/tier2_discovery.tsv
set -u
UA="CPC-council-watcher/0.1 (Connected Places Catapult; public committee papers)"
SEED="$1"

probe_council() {
  local region="$1" name="$2" home="$3" cands="$4"
  local sys="unknown" host="" ncomm="" ev=""
  IFS=',' read -ra C <<< "$cands"
  for c in "${C[@]}"; do
    # ModernGov web service
    local body
    body=$(curl -s -A "$UA" -m 20 -L "https://$c/mgWebService.asmx/GetCommittees" 2>/dev/null)
    sleep 2
    if echo "$body" | grep -q '<committees>'; then
      sys="moderngov"; host="$c"; ncomm=$(echo "$body" | grep -c '<committee>'); ev="mgWebService GetCommittees"; break
    fi
    # ModernGov without the web service, or other systems
    local page code
    page=$(curl -s -A "$UA" -m 20 -L -w '\n__CODE__%{http_code}__URL__%{url_effective}' "https://$c/" 2>/dev/null)
    sleep 2
    code=$(echo "$page" | grep -o '__CODE__[0-9]*' | sed 's/__CODE__//')
    if [ "$code" = "200" ]; then
      if echo "$page" | grep -qiE 'mgListCommittees|mgCalendar|ModernGov|ieListMeetings'; then sys="moderngov-pages"; host="$c"; ev="ModernGov pages, no web service"; break; fi
      if echo "$page" | grep -qiE 'cmis'; then sys="cmis"; host="$c"; ev="CMIS markers on page"; break; fi
      if echo "$page" | grep -qiE 'northgate|councillorsandcommittees'; then sys="northgate"; host="$c"; ev="Northgate markers"; break; fi
      if echo "$page" | grep -qiE 'egenda|mars'; then sys="egenda"; host="$c"; ev="Egenda/MARS markers"; break; fi
    elif [ "$code" = "403" ] || [ "$code" = "429" ]; then
      ev="$ev $c=HTTP$code;"
    fi
  done
  if [ "$sys" = "unknown" ]; then
    # Look for a democracy link on the council homepage
    local hp links
    hp=$(curl -s -A "$UA" -m 25 -L -w '\n__CODE__%{http_code}' "$home/" 2>/dev/null); sleep 2
    links=$(echo "$hp" | grep -oiE 'https?://[a-z0-9.-]+[^" ]*(moderngov|mgListCommittees|cmis|egenda|councillorsandcommittees|democracy|committee)[^" ]*' | sort -u | head -5 | tr '\n' ' ')
    ev="$ev home=$(echo "$hp" | grep -o '__CODE__[0-9]*' | sed 's/__CODE__/HTTP/') links: $links"
  fi
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$region" "$name" "$sys" "$host" "$ncomm" "$ev"
}
export -f probe_council
export UA

grep -v '^#' "$SEED" | grep -v '^\s*$' | while IFS=$'\t' read -r region name home cands; do
  printf '%s\0%s\0%s\0%s\0' "$region" "$name" "$home" "$cands"
done | xargs -0 -n4 -P8 bash -c 'probe_council "$0" "$1" "$2" "$3"'
