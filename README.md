# Context Watch (formerly Twiggy)

Real-time directory structure for Cursor AI. Your AI always knows your codebase's structure.

## Why This Exists

The AI in Cursor only gets a high-level overview of your project:

```
apps/
  web/
    src/
      app/
      hooks/
      constants/
```

The AI can't see individual files, subdirectories, or what's actually inside those folders. It knows you have a `hooks/` directory but not what hooks exist.

This tool generates a detailed, real-time directory tree that shows every file and folder. Now the AI can see:

- All your individual hook files
- Nested directory structures
- Every component, utility, and config file
- The complete picture of your codebase

## Install

```bash
pip install -e .
```

Or via pipx:

```bash
pipx install /path/to/repo
```

## Usage (CLI entrypoint: `twiggy`)

Quick start:
```bash
twiggy init --defaults --config-only --project /path/to/repo
twiggy scan --project /path/to/repo
twiggy watch --project /path/to/repo
```

Interactive terminal menu:
```bash
python -m cursor_context.cli menu
```
- Init project, Scan once, Watch, Manage saved projects (add/list/run/remove).

Saved projects:
```bash
twiggy projects add      # prompts for name/path/command (drag-drop path works)
twiggy projects list
twiggy projects run      # choose from saved projects (or --name <project>)
twiggy projects remove <project>
```

The watcher writes `.cursor/rules/file-structure.mdc` and updates it as you add/remove files. Common ignores are applied (`node_modules`, `__pycache__`, `.git`, `dist`, etc.).

## Design Decisions

**Why track `twiggy.yml` but not the generated rule file?**

**The Problem:** If we tracked the generated `.cursor/rules/file-structure.mdc` file, it would claim to be "updated in real-time" even when you're not running the watcher. This creates a lying, stale file that misleads the AI about the current structure.

**The Solution:**

- Track `twiggy.yml` (config) - tells the team "this project uses the watcher" (legacy filename kept for compatibility)
- Don't track `.cursor/rules/file-structure.mdc` (generated output) - only exists when you're actively running the watcher
- If you see the rule file, you know it's actually real-time and trustworthy for your session
- If you don't see it, you haven't set up Twiggy yet (and the AI won't get false promises)

This way the rule file is either accurate or doesn't exist - never stale.
