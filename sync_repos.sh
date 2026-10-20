#!/usr/bin/env bash
# =============================================================================
# sync_repos.sh  —  Sync local Homework/Readings files with GitHub/Overleaf repos
# =============================================================================
# Usage:
#   ./sync_repos.sh              # sync all three repos
#   ./sync_repos.sh Physics-127  # sync a specific repo only
#
# What it does (in order, no deletes ever):
#   1. git pull  (get latest from GitHub/Overleaf)
#   2. Copy new local files into the repo  (skip if already exists)
#   3. git add / commit / push  (only if there's anything new)
# =============================================================================

set -euo pipefail

BASE_DIR="$HOME/Desktop/Desktop-Angels-Mac-Mini"
REPOS_DIR="$BASE_DIR/Homework/repos"
HW_DIR="$BASE_DIR/Homework"
READINGS_DIR="$BASE_DIR/Random Readings"
LOG_FILE="$BASE_DIR/scripts/sorter.log"

log() {
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] [sync] $*"
    echo "$msg"
    echo "$msg" >> "$LOG_FILE"
}

# ---------------------------------------------------------------------------
# safe_copy_to_repo  SRC  REPO_DEST_DIR
# Copies file only if it doesn't already exist at destination.
# ---------------------------------------------------------------------------
safe_copy_to_repo() {
    local src="$1"
    local dest_dir="$2"
    local dest="$dest_dir/$(basename "$src")"
    mkdir -p "$dest_dir"
    if [[ -e "$dest" ]]; then
        log "  SKIP (exists in repo): $(basename "$src")"
    else
        cp "$src" "$dest"
        log "  ADDED to repo: $(basename "$src") → $dest_dir"
    fi
}

# ---------------------------------------------------------------------------
# sync_repo  REPO_DIR
# ---------------------------------------------------------------------------
sync_repo() {
    local repo_dir="$1"
    local repo_name
    repo_name=$(basename "$repo_dir")

    if [[ ! -d "$repo_dir/.git" ]]; then
        log "ERROR: $repo_dir is not a git repo — skipping."
        return
    fi

    log "--- Syncing $repo_name ---"

    # Step 1: Pull latest from GitHub (Overleaf pushes here)
    log "  git pull..."
    git -C "$repo_dir" pull --rebase 2>&1 | while IFS= read -r line; do log "    $line"; done

    # Step 2: Copy local files in
    case "$repo_name" in

        Physics-115)
            # Lecture notes from all quarters
            while IFS= read -r -d '' f; do
                safe_copy_to_repo "$f" "$repo_dir/115a/notes"
            done < <(find "$READINGS_DIR" -path "*/PHYS115A/*" -type f -not -name ".DS_Store" -not -path "*/Textbook/*" -print0 2>/dev/null)

            # Homework PDFs
            while IFS= read -r -d '' f; do
                safe_copy_to_repo "$f" "$repo_dir/115a/homework-pdfs"
            done < <(find "$HW_DIR" -path "*/PHYS115A/*" -type f -not -name ".DS_Store" -not -path "*/Textbook/*" -print0 2>/dev/null)
            ;;

        Physics-127)
            # Determine latest week folder in repo (week2, week3, etc.)
            local latest_week
            latest_week=$(find "$repo_dir" -maxdepth 1 -type d -name "week*" \
                          | sort | tail -1)
            [[ -z "$latest_week" ]] && latest_week="$repo_dir/week1" && mkdir -p "$latest_week"

            # Lecture notes
            while IFS= read -r -d '' f; do
                safe_copy_to_repo "$f" "$latest_week/notes"
            done < <(find "$READINGS_DIR" -path "*/PHYS127/*" -type f -not -name ".DS_Store" -not -path "*/Textbook/*" -print0 2>/dev/null)

            # Homework/solution PDFs
            while IFS= read -r -d '' f; do
                safe_copy_to_repo "$f" "$latest_week"
            done < <(find "$HW_DIR" -path "*/PHYS127/*" -type f -not -name ".DS_Store" -not -path "*/Textbook/*" -print0 2>/dev/null)
            ;;

        Physics110B)
            # Lecture notes
            while IFS= read -r -d '' f; do
                safe_copy_to_repo "$f" "$repo_dir/notes"
            done < <(find "$READINGS_DIR" -path "*/PHYS110B/*" -type f -not -name ".DS_Store" -not -path "*/Textbook/*" -print0 2>/dev/null)

            # Homework PDFs
            while IFS= read -r -d '' f; do
                safe_copy_to_repo "$f" "$repo_dir/homework-pdfs"
            done < <(find "$HW_DIR" -path "*/PHYS110B/*" -type f -not -name ".DS_Store" -not -path "*/Textbook/*" -print0 2>/dev/null)
            ;;

    esac

    # Step 3: Commit and push if anything changed
    if git -C "$repo_dir" status --porcelain | grep -q .; then
        git -C "$repo_dir" add -A
        git -C "$repo_dir" commit -m "Sync local files: $(date '+%Y-%m-%d')" \
            --author "Angel Ramirez <angelrocks0319@gmail.com>" 2>&1 \
            | while IFS= read -r line; do log "    $line"; done
        git -C "$repo_dir" push 2>&1 | while IFS= read -r line; do log "    $line"; done
        log "  ✓ $repo_name pushed."
    else
        log "  $repo_name already up to date — nothing to commit."
    fi
}

# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
main() {
    log "====== sync_repos.sh START ======"

    if [[ $# -ge 1 ]]; then
        # Sync a specific repo
        sync_repo "$REPOS_DIR/$1"
    else
        # Sync all three
        sync_repo "$REPOS_DIR/Physics-115"
        sync_repo "$REPOS_DIR/Physics-127"
        sync_repo "$REPOS_DIR/Physics110B"
    fi

    log "====== sync_repos.sh DONE ======"
}

main "$@"
