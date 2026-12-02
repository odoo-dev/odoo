#!/usr/bin/env bash
# Print the refactor task board from the front matter of <REPORTS>/tasks/*.md. Read-only.
#
#   board.sh [REPORTS]        REPORTS defaults to the folder holding this skill
#   ME=arm board.sh           whose tasks are "mine" (default: local part of git user.email)
#   ALL=1 board.sh            also list done/dropped tasks
#   STALE_DAYS=7 board.sh     in-progress tasks not updated for longer are flagged
set -euo pipefail

REPORTS=${1:-$(dirname "$(dirname "$(readlink -f "$0")")")}
ME=${ME:-$(git -C "$REPORTS" config user.email 2>/dev/null | cut -d@ -f1)}
STALE_DAYS=${STALE_DAYS:-7}
CUTOFF=$(date -d "-$STALE_DAYS days" +%F)

shopt -s nullglob
files=("$REPORTS"/tasks/[!_]*.md)
if [ ${#files[@]} -eq 0 ]; then
    echo "no tasks in $REPORTS/tasks"
    exit 0
fi

awk -v me="$ME" -v cutoff="$CUTOFF" -v all="${ALL:-}" '
function trim(s) { sub(/^[ \t]+/, "", s); sub(/[ \t]+$/, "", s); return s }
function flush() {
    if (id == "") return
    n++
    ID[n] = id; ST[n] = status; OW[n] = owner; UP[n] = updated; TI[n] = title
    KI[n] = kind; TO[n] = touches; WH[n] = when; BL[n] = blocked
}
function row(i, extra) {
    printf "  %-12s %-36s %-6s %-10s %s%s\n", ST[i], ID[i], (OW[i] == "" ? "-" : OW[i]), UP[i], TI[i], extra
}
FNR == 1 { flush(); id = status = owner = updated = title = kind = touches = when = blocked = ""; fm = 0 }
/^---[ \t]*$/ { fm++; next }
fm == 1 {
    line = $0
    sub(/[ \t]+#.*$/, "", line)
    key = line; sub(/:.*/, "", key); key = trim(key)
    val = line; sub(/^[^:]*:/, "", val); val = trim(val)
    if (key == "id") id = val
    else if (key == "status") status = val
    else if (key == "owner") owner = val
    else if (key == "updated") updated = val
    else if (key == "title") title = val
    else if (key == "kind") kind = val
    else if (key == "touches") touches = val
    else if (key == "when") when = val
    else if (key == "blocked-by") blocked = val
}
END {
    flush()
    active = "in-progress review blocked"
    # 1. mine
    printf "MINE (%s)\n", (me == "" ? "unknown: set ME=" : me)
    k = 0
    for (i = 1; i <= n; i++)
        if (OW[i] == me && me != "" && ST[i] != "done" && ST[i] != "dropped") {
            row(i, (ST[i] == "in-progress" && UP[i] < cutoff) ? "   <- STALE, bump updated" : ""); k++
        }
    if (!k) print "  (nothing claimed)"
    # 2. others at work
    print "\nOTHERS AT WORK"
    k = 0
    for (i = 1; i <= n; i++)
        if (OW[i] != me && index(active, ST[i]) && ST[i] != "") {
            row(i, (ST[i] == "in-progress" && UP[i] < cutoff) ? "   <- STALE, ask " OW[i] " before taking over" : ""); k++
        }
    if (!k) print "  (nobody)"
    # 3. free now / deferred / ideas
    split("triage cleanup question idea", kinds, " ")
    print "\nFREE (open, no trigger)"
    for (j = 1; j <= 4; j++)
        for (i = 1; i <= n; i++)
            if (ST[i] == "open" && WH[i] == "" && KI[i] == kinds[j] && KI[i] != "idea")
                row(i, BL[i] != "" ? "   [blocked-by " BL[i] "]" : "")
    print "\nDEFERRED (open, waits for a trigger)"
    for (i = 1; i <= n; i++)
        if (ST[i] == "open" && WH[i] != "") row(i, "   [when: " WH[i] "]")
    print "\nIDEAS"
    for (i = 1; i <= n; i++)
        if (ST[i] == "open" && WH[i] == "" && KI[i] == "idea") row(i, "")
    # 4. closed
    d = 0
    for (i = 1; i <= n; i++) if (ST[i] == "done" || ST[i] == "dropped") { d++; if (all) row(i, "") }
    printf "\n%d done/dropped%s\n", d, (all || !d) ? "" : " (ALL=1 to list)"
    # 5. two active tasks touching the same file
    for (i = 1; i <= n; i++) {
        if (!index(active, ST[i]) || ST[i] == "") continue
        m = split(TO[i], parts, ",")
        for (p = 1; p <= m; p++) {
            f = trim(parts[p]); sub(/[ \t]*\(.*$/, "", f)
            if (f == "") continue
            if (f in who) who[f] = who[f] ", " ID[i] " (" OW[i] ")"; else who[f] = ID[i] " (" OW[i] ")"
            cnt[f]++
        }
    }
    for (f in cnt) if (cnt[f] > 1) printf "WARNING %s is touched by %d active tasks: %s\n", f, cnt[f], who[f]
}' "${files[@]}"
