#!/usr/bin/env bash
# =============================================================================
# sort_downloads.sh  —  Weekly Downloads sorter for Angel Ramirez (UCLA Physics)
# =============================================================================
# Usage:
#   ./sort_downloads.sh              # sort current week (Sun–Sat)
#   ./sort_downloads.sh 2026-05-06   # sort the week that contains this date
#
# Behaviour: COPY files (originals stay in ~/Downloads). Skip if destination
# already exists. Append to sorter.log. Write a manifest per-run.
# =============================================================================

set -euo pipefail

# ---------------------------------------------------------------------------
# CONFIG — edit these if your paths ever change
# ---------------------------------------------------------------------------
BASE_DIR="$HOME/Desktop/Desktop-Angels-Mac-Mini"
DOWNLOADS_DIR="$HOME/Downloads"
SCRIPTS_DIR="$BASE_DIR/scripts"
CLASSES_FILE="$SCRIPTS_DIR/classes.txt"
LOG_FILE="$SCRIPTS_DIR/sorter.log"

FIREFOX_PROFILE="$HOME/Library/Application Support/Firefox/Profiles/yyc9w8zt.default-release"
FIREFOX_DB="$FIREFOX_PROFILE/places.sqlite"
FIREFOX_TMP="/tmp/sorter_places.sqlite"

HOMEWORK_DIR="$BASE_DIR/Homework"
READINGS_DIR="$BASE_DIR/Random Readings"
MISC_DIR="$BASE_DIR/Miscellaneous"

# ---------------------------------------------------------------------------
# Globals populated at runtime
# ---------------------------------------------------------------------------
CLASS_NAMES=()              # indexed array — works in bash 3.2

WEEK_START=""   # YYYY-MM-DD  (Sunday)
WEEK_END=""     # YYYY-MM-DD  (Saturday)
QUARTER_LABEL=""

MANIFEST_ROWS=()            # accumulates "DATE | ORIG | DEST" strings
MANIFEST_FILE=""

# ---------------------------------------------------------------------------
# Logging helper
# ---------------------------------------------------------------------------
log() {
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
    echo "$msg"
    echo "$msg" >> "$LOG_FILE"
}

# ---------------------------------------------------------------------------
# get_quarter  YYYY-MM-DD  →  echo "YYYY-Q#-Mon-Mon"
# ---------------------------------------------------------------------------
get_quarter() {
    local date_str="$1"
    local year month
    year="${date_str:0:4}"
    month="${date_str:5:2}"
    local m
    m=$((10#$month))   # strip leading zero

    if   (( m >= 1  && m <= 3  )); then echo "${year}-Q1-Jan-Mar"
    elif (( m >= 4  && m <= 6  )); then echo "${year}-Q2-Apr-Jun"
    elif (( m >= 7  && m <= 9  )); then echo "${year}-Q3-Jul-Sep"
    else                                  echo "${year}-Q4-Oct-Dec"
    fi
}

# ---------------------------------------------------------------------------
# get_week_start  YYYY-MM-DD  →  echo YYYY-MM-DD  (preceding/same Sunday)
# ---------------------------------------------------------------------------
get_week_start() {
    local date_str="$1"
    # day-of-week: 0=Sun … 6=Sat  (macOS date -v)
    local dow
    dow=$(date -j -f "%Y-%m-%d" "$date_str" "+%w")
    # subtract $dow days to reach Sunday
    date -j -v-"${dow}"d -f "%Y-%m-%d" "$date_str" "+%Y-%m-%d"
}

# ---------------------------------------------------------------------------
# get_week_end  YYYY-MM-DD  (a Sunday)  →  echo YYYY-MM-DD  (Saturday)
# ---------------------------------------------------------------------------
get_week_end() {
    local week_start="$1"
    date -j -v+6d -f "%Y-%m-%d" "$week_start" "+%Y-%m-%d"
}

# ---------------------------------------------------------------------------
# load_classes  — fills CLASS_NAMES from classes.txt
# ---------------------------------------------------------------------------
load_classes() {
    if [[ ! -f "$CLASSES_FILE" ]]; then
        log "ERROR: classes file not found: $CLASSES_FILE"
        exit 1
    fi

    while IFS= read -r line; do
        line="${line#"${line%%[![:space:]]*}"}"
        line="${line%"${line##*[![:space:]]}"}"
        [[ -z "$line" || "$line" == \#* ]] && continue
        if [[ "$line" =~ ^([A-Za-z0-9]+)[[:space:]]*:[[:space:]]*(.+)$ ]]; then
            CLASS_NAMES+=("${BASH_REMATCH[1]}")
        fi
    done < "$CLASSES_FILE"

    log "Loaded ${#CLASS_NAMES[@]} classes: ${CLASS_NAMES[*]}"
}

# ---------------------------------------------------------------------------
# match_class  FILENAME  →  echo "CLASSNAME" or "" if no match
# Reads classes.txt directly — no associative arrays needed.
# ---------------------------------------------------------------------------
match_class() {
    local fname_lower
    fname_lower=$(echo "$1" | tr '[:upper:]' '[:lower:]')

    while IFS= read -r line; do
        line="${line#"${line%%[![:space:]]*}"}"
        [[ -z "$line" || "$line" == \#* ]] && continue

        if [[ "$line" =~ ^([A-Za-z0-9]+)[[:space:]]*:[[:space:]]*(.+)$ ]]; then
            local cname="${BASH_REMATCH[1]}"
            local kw_raw="${BASH_REMATCH[2]}"

            # Check class name itself
            local cname_lower
            cname_lower=$(echo "$cname" | tr '[:upper:]' '[:lower:]')
            [[ "$fname_lower" == *"$cname_lower"* ]] && { echo "$cname"; return; }

            # Check each comma-separated keyword
            local IFS_BAK="$IFS"
            IFS=','
            local kw
            for kw in $kw_raw; do
                IFS="$IFS_BAK"
                kw="${kw#"${kw%%[![:space:]]*}"}"
                kw="${kw%"${kw##*[![:space:]]}"}"
                kw=$(echo "$kw" | tr '[:upper:]' '[:lower:]')
                [[ -z "$kw" ]] && continue
                [[ "$fname_lower" == *"$kw"* ]] && { echo "$cname"; return; }
            done
            IFS="$IFS_BAK"
        fi
    done < "$CLASSES_FILE"

    echo ""
}

# ---------------------------------------------------------------------------
# is_homework  FILENAME  →  returns 0 (true) or 1 (false)
# ---------------------------------------------------------------------------
is_homework() {
    local fname_lower
    fname_lower=$(echo "$1" | tr '[:upper:]' '[:lower:]')
    if [[ "$fname_lower" == *hw*       || "$fname_lower" == *homework* ||
          "$fname_lower" == *solution* || "$fname_lower" == *_sol_*    ||
          "$fname_lower" == *_sol.*    || "$fname_lower" == *-sol.*    ||
          "$fname_lower" == *solutions* ]]; then
        return 0
    fi
    return 1
}

# ---------------------------------------------------------------------------
# is_personal  FILENAME  →  returns 0 (true) or 1 (false)
# ---------------------------------------------------------------------------
is_personal() {
    local fname_lower
    fname_lower=$(echo "$1" | tr '[:upper:]' '[:lower:]')
    for kw in gmail lease payment enrollment invoice proof-enrollment \
               "lease agreement" "payment confirmation"; do
        if [[ "$fname_lower" == *"$kw"* ]]; then
            return 0
        fi
    done
    return 1
}

# ---------------------------------------------------------------------------
# is_cnsi  FILENAME  →  returns 0 or 1
# ---------------------------------------------------------------------------
is_cnsi() {
    local fname_lower
    fname_lower=$(echo "$1" | tr '[:upper:]' '[:lower:]')
    [[ "$fname_lower" == *cnsi* ]]
}

# ---------------------------------------------------------------------------
# file_mod_date  FILEPATH  →  echo YYYY-MM-DD
# ---------------------------------------------------------------------------
file_mod_date() {
    stat -f "%Sm" -t "%Y-%m-%d" "$1"
}

# ---------------------------------------------------------------------------
# date_in_range  DATE  START  END  →  0 if START <= DATE <= END
# All args are YYYY-MM-DD strings (lexicographic comparison works fine).
# ---------------------------------------------------------------------------
date_in_range() {
    [[ "$1" > "$2" || "$1" == "$2" ]] && [[ "$1" < "$3" || "$1" == "$3" ]]
}

# ---------------------------------------------------------------------------
# safe_copy  SRC  DEST_DIR  NEW_FILENAME
# Copies SRC to DEST_DIR/NEW_FILENAME. Creates DEST_DIR if needed.
# Skips if destination already exists.
# Returns the final destination path (for manifest).
# ---------------------------------------------------------------------------
safe_copy() {
    local src="$1"
    local dest_dir="$2"
    local new_name="$3"
    local dest="$dest_dir/$new_name"

    mkdir -p "$dest_dir"

    if [[ -e "$dest" ]]; then
        log "  SKIP (exists): $dest"
        echo "$dest"
        return
    fi

    cp "$src" "$dest"
    log "  COPY: $(basename "$src")  →  $dest"
    echo "$dest"
}

# ---------------------------------------------------------------------------
# sort_file  FILEPATH
# ---------------------------------------------------------------------------
sort_file() {
    local filepath="$1"
    local filename
    filename=$(basename "$filepath")
    local ext="${filename##*.}"
    local name_no_ext="${filename%.*}"

    # Skip hidden files and our own log/manifest
    [[ "$filename" == .* ]] && return
    [[ "$filename" == "sorter.log" ]] && return

    # File modification date
    local mod_date
    mod_date=$(file_mod_date "$filepath")

    # Check date is within target week
    if ! date_in_range "$mod_date" "$WEEK_START" "$WEEK_END"; then
        return
    fi

    local dest_dir=""
    local class=""
    local rename_prefix="${mod_date}"
    local dest_rel=""   # for manifest (relative to BASE_DIR)

    # --- Priority 1 & 2: class files ---
    class=$(match_class "$filename")

    if [[ -n "$class" ]]; then
        local quarter
        quarter=$(get_quarter "$mod_date")

        if is_homework "$filename"; then
            # Priority 1 — Homework
            dest_dir="$HOMEWORK_DIR/$quarter/$class"
            dest_rel="Homework/$quarter/$class"
            local new_name="${rename_prefix}_${class}_${filename}"
            local dest
            dest=$(safe_copy "$filepath" "$dest_dir" "$new_name")
            MANIFEST_ROWS+=("$(printf '%-12s | %-44s | %s/' "$mod_date" "$filename" "$dest_rel")")
        else
            # Priority 2 — Lecture notes / readings
            dest_dir="$READINGS_DIR/$quarter/$class"
            dest_rel="Random Readings/$quarter/$class"
            local new_name="${rename_prefix}_${class}_${filename}"
            local dest
            dest=$(safe_copy "$filepath" "$dest_dir" "$new_name")
            MANIFEST_ROWS+=("$(printf '%-12s | %-44s | %s/' "$mod_date" "$filename" "$dest_rel")")
        fi
        return
    fi

    # --- Priority 3: Personal ---
    if is_personal "$filename"; then
        dest_dir="$MISC_DIR/Personal"
        dest_rel="Miscellaneous/Personal"
        local new_name="${rename_prefix}_${filename}"
        local dest
        dest=$(safe_copy "$filepath" "$dest_dir" "$new_name")
        MANIFEST_ROWS+=("$(printf '%-12s | %-44s | %s/' "$mod_date" "$filename" "$dest_rel")")
        return
    fi

    # --- Priority 4: CNSI ---
    if is_cnsi "$filename"; then
        dest_dir="$MISC_DIR/CNSI"
        dest_rel="Miscellaneous/CNSI"
        local new_name="${rename_prefix}_${filename}"
        local dest
        dest=$(safe_copy "$filepath" "$dest_dir" "$new_name")
        MANIFEST_ROWS+=("$(printf '%-12s | %-44s | %s/' "$mod_date" "$filename" "$dest_rel")")
        return
    fi

    # --- Fallback: Miscellaneous/week-of-YYYY-MM-DD ---
    local week_folder="week-of-${WEEK_START}"
    dest_dir="$MISC_DIR/$week_folder"
    dest_rel="Miscellaneous/$week_folder"
    local new_name="${rename_prefix}_${filename}"
    local dest
    dest=$(safe_copy "$filepath" "$dest_dir" "$new_name")
    MANIFEST_ROWS+=("$(printf '%-12s | %-44s | %s/' "$mod_date" "$filename" "$dest_rel")")
}

# ---------------------------------------------------------------------------
# get_firefox_downloads  →  prints list of absolute file paths that Firefox
# downloaded during the target week and that still exist in ~/Downloads.
# ---------------------------------------------------------------------------
get_firefox_downloads() {
    if [[ ! -f "$FIREFOX_DB" ]]; then
        log "Firefox DB not found at $FIREFOX_DB — skipping Firefox scan."
        return
    fi

    if ! command -v sqlite3 &>/dev/null; then
        log "sqlite3 not installed — skipping Firefox scan."
        return
    fi

    # Copy DB to avoid "database is locked" from Firefox
    cp "$FIREFOX_DB" "$FIREFOX_TMP"

    # Convert week start/end to Unix epoch for comparison with Firefox's
    # microsecond timestamps (moz_annos.content stores epoch seconds as string
    # for download targets; moz_historyvisits.visit_date is microseconds).
    local epoch_start epoch_end
    epoch_start=$(date -j -f "%Y-%m-%d" "${WEEK_START}" "+%s")
    epoch_end=$(date -j -v+1d -f "%Y-%m-%d" "${WEEK_END}" "+%s")  # exclusive upper bound

    # moz_places + moz_annos: anno_attribute_id for downloads is usually
    # "downloads/destinationFileURI".  We look for files in ~/Downloads.
    local downloads_escaped
    downloads_escaped=$(echo "$DOWNLOADS_DIR" | sed 's/[\/&]/\\&/g')

    sqlite3 "$FIREFOX_TMP" \
        "SELECT REPLACE(a.content, 'file://', '')
         FROM moz_annos a
         JOIN moz_places p ON a.place_id = p.id
         WHERE a.anno_attribute_id IN (
               SELECT id FROM moz_anno_attributes
               WHERE name LIKE '%destinationFileURI%'
         )
         AND a.content LIKE 'file://${DOWNLOADS_DIR}/%'
         AND a.lastModified/1000000 >= ${epoch_start}
         AND a.lastModified/1000000 <  ${epoch_end};" 2>/dev/null \
    | while IFS= read -r fpath; do
        # Decode percent-encoded spaces etc.
        fpath=$(python3 -c "import sys,urllib.parse; print(urllib.parse.unquote(sys.argv[1]))" "$fpath" 2>/dev/null || echo "$fpath")
        [[ -f "$fpath" ]] && echo "$fpath"
    done

    rm -f "$FIREFOX_TMP"
}

# ---------------------------------------------------------------------------
# write_manifest
# ---------------------------------------------------------------------------
write_manifest() {
    local quarter
    quarter=$(get_quarter "$WEEK_START")
    local manifest_dir="$HOMEWORK_DIR/$quarter"
    mkdir -p "$manifest_dir"

    MANIFEST_FILE="$manifest_dir/manifest-week-of-${WEEK_START}.txt"

    {
        echo "=== Week of ${WEEK_START} to ${WEEK_END} | Quarter: ${QUARTER_LABEL} ==="
        echo "Generated: $(date '+%Y-%m-%d %H:%M:%S')"
        echo ""

        if [[ ${#MANIFEST_ROWS[@]} -eq 0 ]]; then
            echo "(no files sorted this run)"
        else
            printf '%-12s | %-44s | %s\n' "DATE" "ORIGINAL FILENAME" "DESTINATION"
            printf '%s\n' "-------------|----------------------------------------------|------------------"
            for row in "${MANIFEST_ROWS[@]}"; do
                echo "$row"
            done
        fi
    } > "$MANIFEST_FILE"

    log "Manifest written: $MANIFEST_FILE"
}

# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
main() {
    log "====== sort_downloads.sh START ======"

    # Determine target week
    local anchor_date
    if [[ $# -ge 1 ]]; then
        anchor_date="$1"
        # Validate
        if ! date -j -f "%Y-%m-%d" "$anchor_date" "+%Y-%m-%d" &>/dev/null; then
            log "ERROR: Invalid date '$anchor_date'. Use YYYY-MM-DD."
            exit 1
        fi
    else
        anchor_date=$(date "+%Y-%m-%d")
    fi

    WEEK_START=$(get_week_start "$anchor_date")
    WEEK_END=$(get_week_end "$WEEK_START")
    QUARTER_LABEL=$(get_quarter "$WEEK_START")

    log "Target week : $WEEK_START  →  $WEEK_END"
    log "Quarter     : $QUARTER_LABEL"

    # Ensure required dirs exist
    mkdir -p "$HOMEWORK_DIR" "$READINGS_DIR" "$MISC_DIR"
    mkdir -p "$MISC_DIR/Personal" "$MISC_DIR/CNSI"

    # Load class config
    load_classes

    # --- Scan ~/Downloads directly ---
    log "Scanning $DOWNLOADS_DIR ..."
    local file_count=0
    while IFS= read -r -d '' filepath; do
        # Only process regular files (not directories)
        [[ -f "$filepath" ]] || continue
        sort_file "$filepath"
        (( file_count++ )) || true
    done < <(find "$DOWNLOADS_DIR" -maxdepth 1 -type f -print0)
    log "Processed $file_count file(s) from Downloads."

    # --- Scan Firefox download history ---
    log "Checking Firefox downloads ..."
    local ff_count=0
    while IFS= read -r filepath; do
        [[ -f "$filepath" ]] || continue
        sort_file "$filepath"
        (( ff_count++ )) || true
    done < <(get_firefox_downloads)
    log "Processed $ff_count additional file(s) from Firefox history."

    # --- Write manifest ---
    write_manifest

    # Sync new files to GitHub/Overleaf repos
    local sync_script="$SCRIPTS_DIR/sync_repos.sh"
    if [[ -x "$sync_script" ]]; then
        log "Running repo sync..."
        bash "$sync_script" 2>&1 | while IFS= read -r line; do log "  $line"; done
    fi

    log "====== sort_downloads.sh DONE ======"
    echo ""
    echo "Summary:"
    echo "  Week        : $WEEK_START → $WEEK_END"
    echo "  Quarter     : $QUARTER_LABEL"
    echo "  Files seen  : $((file_count + ff_count))"
    echo "  Sorted rows : ${#MANIFEST_ROWS[@]}"
    echo "  Manifest    : $MANIFEST_FILE"
    echo "  Log         : $LOG_FILE"
}

main "$@"
