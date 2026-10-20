# Desktop File Organizer

Personal file sorting, GitHub sync, and document viewer for Angel's Mac Mini.

## What it does

- **Auto-sorts** `~/Downloads` weekly into `Homework/`, `Random Readings/`, `Miscellaneous/` by class
- **Auto-syncs** sorted class files to their Overleaf/GitHub repos (Physics-115, Physics-127, Physics110B)
- **GUI** (`file_organizer.py`) — drag-and-drop inbox, file tree, PDF/text viewer, class editor

## Read aloud

The Document Viewer has a **🔊 Read Aloud** button. It opens the current file in
[ChatGodApp-FileReader](https://github.com/angelr4219/ChatGodApp-FileReader) (`Code/claude corner/ChatGodApp`), which reads notes,
PDFs and textbooks out loud with natural voices, speaks LaTeX math properly, and highlights the transcript as it goes. The reader starts
automatically if it isn't running. Its **📚 Library** shows the same classes, repos and textbooks as this app.

**Textbooks** go in a `Textbook/` folder inside a class folder, e.g. `Random Readings/2026-Q4-Oct-Dec/PHYS115A/Textbook/`.
`sync_repos.sh` skips `Textbook/` folders, so textbook PDFs are never pushed to the class repos.

## Scripts

| File | Purpose |
|------|---------|
| `sort_downloads.sh` | Sort this week's downloads by class/category |
| `sync_repos.sh` | Pull + push all three class GitHub repos |
| `classes.txt` | Edit this to add/remove classes each quarter |
| `file_organizer.py` | PyQt5 GUI wrapping the above |

## Running

```bash
# GUI
/opt/miniconda3/bin/python3 ~/Desktop/Desktop-Angels-Mac-Mini/scripts/file_organizer.py

# CLI — sort current week
~/Desktop/Desktop-Angels-Mac-Mini/scripts/sort_downloads.sh

# CLI — sort a specific week
~/Desktop/Desktop-Angels-Mac-Mini/scripts/sort_downloads.sh 2026-05-06

# CLI — sync repos only
~/Desktop/Desktop-Angels-Mac-Mini/scripts/sync_repos.sh
```

## Adding a new class

Open `classes.txt` (or use the GUI Classes tab) and add a line:

```
PHYS200: 200, phys200, physics_200
```

Save → folders are created automatically and the class is picked up on the next sort.

## Quarter folders

| Quarter | Months |
|---------|--------|
| Q1 | Jan – Mar |
| Q2 | Apr – Jun |
| Q3 | Jul – Sep |
| Q4 | Oct – Dec |

## Automation

A launchd agent watches `~/Downloads` and runs `sort_downloads.sh` (+ sync) automatically whenever files are added.

```bash
# Reload agent after changes
launchctl unload ~/Library/LaunchAgents/com.angel.filesorter.plist
launchctl load   ~/Library/LaunchAgents/com.angel.filesorter.plist
```
