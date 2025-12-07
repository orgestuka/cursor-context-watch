import subprocess
from pathlib import Path
from typing import Optional

import click
from colorama import Fore, Style, init

from .config import Config
from .defaults import DEFAULT_CUSTOM_IGNORES, DEFAULT_FORMAT, DEFAULT_SYNC_GITIGNORE
from .gitignore import ensure_gitignore_entry
from .project_store import (
    add_project,
    get_project,
    list_projects,
    remove_project,
)
from .scanner import DirectoryScanner
from .watcher import FileWatcher

init()

DEFAULT_PROJECT_COMMAND = "twiggy init --defaults --config-only && twiggy scan && twiggy watch"

@click.group()
def main():
    """Generate real-time directory structure for Cursor AI"""
    pass

@main.command()
@click.option('--project', 'project_path', type=click.Path(exists=True, file_okay=False, path_type=Path), help='Project root to initialize (defaults to cwd)')
@click.option('--config-only', is_flag=True, help='Only create config without scanning')
@click.option('--defaults', is_flag=True, help='Use default settings without prompts')
def init(project_path, config_only, defaults):
    """Initialize the watcher in a project"""
    init_project(_resolve_project_root(project_path), config_only=config_only, defaults=defaults)

@main.command()
@click.option('--project', 'project_path', type=click.Path(exists=True, file_okay=False, path_type=Path), help='Project root to watch (defaults to cwd)')
def watch(project_path):
    """Start watching for file system changes"""
    watch_project(_resolve_project_root(project_path))

@main.command()
@click.option('--project', 'project_path', type=click.Path(exists=True, file_okay=False, path_type=Path), help='Project root to scan (defaults to cwd)')
def scan(project_path):
    """Manually trigger a directory scan"""
    scan_project(_resolve_project_root(project_path))


@main.group()
def projects():
    """Manage saved codebases and their commands"""
    pass


@projects.command("add")
@click.option("--name", prompt="Name", help="Friendly name for the codebase")
@click.option(
    "--path",
    "project_path",
    prompt="Project folder (drag-drop path or type)",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
@click.option(
    "--command",
    "command_str",
    default=DEFAULT_PROJECT_COMMAND,
    show_default=True,
    prompt="Command to run in this project",
    help="Shell command to run (e.g. watcher pipeline); can include &&",
)
def projects_add(name, project_path, command_str):
    """Save a project path and preferred command"""
    try:
        add_project(name.strip(), project_path, command_str.strip())
        click.echo(f"{Fore.GREEN}✅ Saved project '{name}' at {project_path}{Style.RESET_ALL}")
    except ValueError as exc:
        click.echo(f"{Fore.RED}❌ {exc}{Style.RESET_ALL}")


@projects.command("list")
def projects_list():
    """List saved projects"""
    entries = list_projects()
    if not entries:
        click.echo(f"{Fore.YELLOW}No saved projects yet. Use 'twiggy projects add'.{Style.RESET_ALL}")
        return
    click.echo(f"{Fore.CYAN}Saved projects:{Style.RESET_ALL}")
    for idx, entry in enumerate(entries, start=1):
        click.echo(f"{idx}. {entry.get('name')} -> {entry.get('path')} | {entry.get('command')}")


@projects.command("remove")
@click.argument("name")
def projects_remove(name):
    """Remove a saved project"""
    removed = remove_project(name)
    if removed:
        click.echo(f"{Fore.GREEN}✅ Removed '{name}'{Style.RESET_ALL}")
    else:
        click.echo(f"{Fore.YELLOW}⚠ No saved project named '{name}'{Style.RESET_ALL}")


@projects.command("run")
@click.option("--name", "project_name", help="Saved project name (if omitted, choose interactively)")
@click.option("--print-only", is_flag=True, help="Only print the command without running")
def projects_run(project_name, print_only):
    """Run a saved command in its project directory"""
    entries = list_projects()
    if not entries:
        click.echo(f"{Fore.YELLOW}No saved projects. Add one with 'twiggy projects add'.{Style.RESET_ALL}")
        return

    selected = _select_project(entries, project_name)
    if not selected:
        click.echo(f"{Fore.YELLOW}No project selected.{Style.RESET_ALL}")
        return

    project_path = Path(selected["path"])
    command_str = selected["command"]

    if not project_path.exists():
        click.echo(f"{Fore.RED}❌ Path missing: {project_path}{Style.RESET_ALL}")
        return

    click.echo(f"{Fore.CYAN}Project:{Style.RESET_ALL} {selected['name']}")
    click.echo(f"{Fore.CYAN}Path:{Style.RESET_ALL} {project_path}")
    click.echo(f"{Fore.CYAN}Command:{Style.RESET_ALL} {command_str}")

    if print_only:
        return

    try:
        subprocess.call(command_str, shell=True, cwd=project_path)
    except KeyboardInterrupt:
        click.echo(f"\n{Fore.YELLOW}🛑 Command interrupted{Style.RESET_ALL}")


@main.command()
def menu():
    """Interactive menu to run common actions"""
    actions = {
        1: ("Init project", _menu_init),
        2: ("Scan once", _menu_scan),
        3: ("Watch (blocking, Ctrl+C to stop)", _menu_watch),
        4: ("Projects add", _menu_projects_add),
        5: ("Projects list", lambda: projects_list.callback()),  # type: ignore[attr-defined]
        6: ("Projects run", _menu_projects_run),
        7: ("Projects remove", _menu_projects_remove),
        0: ("Quit", None),
    }

    while True:
        click.echo(f"\n{Fore.CYAN}=== Context Watch Menu ==={Style.RESET_ALL}")
        for key, (label, _) in actions.items():
            click.echo(f"{key}. {label}")
        choice = click.prompt("Choose an option", type=int, default=1)
        if choice == 0:
            return
        action = actions.get(choice)
        if not action:
            click.echo(f"{Fore.YELLOW}Invalid choice{Style.RESET_ALL}")
            continue
        _, fn = action
        if fn:
            fn()


def _setup_cursor_directory(project_root: Path):
    rules_dir = project_root / '.cursor' / 'rules'
    rules_dir.mkdir(parents=True, exist_ok=True)


def init_project(project_root: Path, config_only: bool, defaults: bool):
    click.echo(f"{Fore.GREEN}Initializing watcher in: {project_root}{Style.RESET_ALL}")

    _setup_cursor_directory(project_root)
    ensure_gitignore_entry(project_root)

    config = Config(project_root)

    if not config.exists() or click.confirm(f"{Fore.YELLOW}Config already exists. Reconfigure?{Style.RESET_ALL}"):
        if defaults:
            _create_default_config(config)
        else:
            _configure_ignore_patterns(config)

    if config_only:
        click.echo(f"{Fore.GREEN}✅ Configuration saved! Run 'twiggy watch' to start monitoring.{Style.RESET_ALL}")
        return

    _generate_initial_structure(config)

    if click.confirm(f"{Fore.CYAN}Start watching for changes?{Style.RESET_ALL}"):
        _start_file_watcher(config)


def scan_project(project_root: Path):
    config = _get_validated_config(project_root)
    if not config:
        return
    scanner = DirectoryScanner(config)
    scanner.scan_and_generate()
    click.echo(f"{Fore.GREEN}✅ Directory structure updated!{Style.RESET_ALL}")


def watch_project(project_root: Path):
    config = _get_validated_config(project_root)
    if not config:
        return
    _start_file_watcher(config)


def _resolve_project_root(project_path: Optional[Path]) -> Path:
    return project_path.resolve() if project_path else Path.cwd()


def _get_validated_config(project_root: Path):
    config = Config(project_root)
    if not config.exists():
        click.echo(f"{Fore.RED}❌ No config found. Run 'twiggy init' first.{Style.RESET_ALL}")
        return None
    return config


def _select_project(entries, project_name: Optional[str]):
    if project_name:
        return next((p for p in entries if p.get("name") == project_name), None)

    click.echo(f"{Fore.CYAN}Select a project:{Style.RESET_ALL}")
    for idx, entry in enumerate(entries, start=1):
        click.echo(f"{idx}. {entry.get('name')} -> {entry.get('path')}")

    choice = click.prompt("Enter number", type=int, default=1)
    if 1 <= choice <= len(entries):
        return entries[choice - 1]
    return None


def _generate_initial_structure(config):
    scanner = DirectoryScanner(config)
    scanner.scan_and_generate()
    click.echo(f"{Fore.GREEN}✅ Directory structure generated!{Style.RESET_ALL}")


def _configure_ignore_patterns(config):
    click.echo(f"\n{Fore.YELLOW}📁 Setting up ignore patterns{Style.RESET_ALL}")
    
    custom_ignores = _collect_custom_ignores()
    sync_gitignore = _ask_gitignore_sync()
    format_type = _ask_output_format()
    
    config.create_default_config(custom_ignores, sync_gitignore, format_type)
    
    click.echo(f"\n{Fore.GREEN}✅ Created twiggy.yml - you can edit this file later!{Style.RESET_ALL}")
    if custom_ignores:
        _display_added_ignores(custom_ignores)


def _collect_custom_ignores():
    custom_ignores = []
    
    click.echo(f"\n{Fore.CYAN}Add custom folders to ignore (beyond the common defaults):{Style.RESET_ALL}")
    click.echo(f"{Fore.YELLOW}Examples: 'temp', 'src/old-stuff', 'docs/legacy/backup'{Style.RESET_ALL}")
    click.echo(f"{Fore.GREEN}Note: We'll ask about .gitignore sync next, so don't add those manually{Style.RESET_ALL}")
    click.echo(f"{Fore.GREEN}You can skip this and edit twiggy.yml later{Style.RESET_ALL}")
    click.echo(f"{Fore.YELLOW}Just press Enter when done{Style.RESET_ALL}")
    
    while True:
        folder = click.prompt(f"{Fore.MAGENTA}Folder name", default="", show_default=False).strip()
        if not folder:
            break
            
        if folder not in custom_ignores:
            custom_ignores.append(folder)
            click.echo(f"  {Fore.GREEN}✓ Added: {folder}{Style.RESET_ALL}")
        else:
            click.echo(f"  {Fore.YELLOW}⚠ Already added: {folder}{Style.RESET_ALL}")
    
    return custom_ignores


def _ask_gitignore_sync():
    click.echo(f"\n{Fore.CYAN}Sync with .gitignore - automatically ignore anything in your .gitignore{Style.RESET_ALL}")
    click.echo(f"{Fore.GREEN}This keeps your ignore list in sync (you can change this later){Style.RESET_ALL}")
    return click.confirm(f"{Fore.CYAN}Enable .gitignore sync?{Style.RESET_ALL}", default=True)


def _ask_output_format():
    click.echo(f"\n{Fore.CYAN}Output format for directory structure:{Style.RESET_ALL}")
    click.echo(f"{Fore.YELLOW}xml: XML structure (better for LLMs){Style.RESET_ALL}")
    click.echo(f"{Fore.YELLOW}tree: Visual tree with ├── └── (human-readable){Style.RESET_ALL}")
    return click.prompt(f"{Fore.CYAN}Choose format", type=click.Choice(['xml', 'tree']), default='xml')


def _create_default_config(config):
    config.create_default_config(DEFAULT_CUSTOM_IGNORES, DEFAULT_SYNC_GITIGNORE, DEFAULT_FORMAT)
    click.echo(f"\n{Fore.GREEN}✅ Created twiggy.yml with defaults - you can edit this file later!{Style.RESET_ALL}")


def _display_added_ignores(custom_ignores):
    click.echo(f"{Fore.CYAN}Custom ignores added:{Style.RESET_ALL}")
    for ignore in custom_ignores:
        click.echo(f"  • {ignore}")


# ---- menu helpers ----
def _prompt_project_path(default: Optional[Path] = None) -> Optional[Path]:
    default_str = str(default or Path.cwd())
    raw = click.prompt("Project folder (drag-drop path or type)", default=default_str, show_default=True)
    path_str = _clean_path_input(raw)
    path = Path(path_str).expanduser()
    if not path.exists():
        click.echo(f"{Fore.RED}❌ Path does not exist: {path}{Style.RESET_ALL}")
        return None
    return path


def _clean_path_input(raw: str) -> str:
    text = raw.strip()
    if (text.startswith('"') and text.endswith('"')) or (text.startswith("'") and text.endswith("'")):
        text = text[1:-1]
    return text


def _menu_init():
    path = _prompt_project_path()
    if not path:
        return
    use_defaults = click.confirm("Use defaults?", default=True)
    config_only = click.confirm("Config only (no initial scan/watch)?", default=False)
    init_project(path, config_only=config_only, defaults=use_defaults)


def _menu_scan():
    path = _prompt_project_path()
    if not path:
        return
    scan_project(path)


def _menu_watch():
    path = _prompt_project_path()
    if not path:
        return
    watch_project(path)


def _menu_projects_add():
    name = click.prompt("Name")
    path = _prompt_project_path()
    if not path:
        return
    command_str = click.prompt("Command to run in this project", default=DEFAULT_PROJECT_COMMAND, show_default=True)
    try:
        add_project(name.strip(), path, command_str.strip())
        click.echo(f"{Fore.GREEN}✅ Saved project '{name}' at {path}{Style.RESET_ALL}")
    except ValueError as exc:
        click.echo(f"{Fore.RED}❌ {exc}{Style.RESET_ALL}")


def _menu_projects_run():
    entries = list_projects()
    if not entries:
        click.echo(f"{Fore.YELLOW}No saved projects. Add one first.{Style.RESET_ALL}")
        return
    selected = _select_project(entries, None)
    if not selected:
        return
    cmd_only = click.confirm("Print command only (do not run)?", default=False)
    projects_run.callback(selected["name"], cmd_only)  # type: ignore[attr-defined]


def _menu_projects_remove():
    name = click.prompt("Project name to remove")
    removed = remove_project(name)
    if removed:
        click.echo(f"{Fore.GREEN}✅ Removed '{name}'{Style.RESET_ALL}")
    else:
        click.echo(f"{Fore.YELLOW}⚠ No saved project named '{name}'{Style.RESET_ALL}")


def _start_file_watcher(config):
    try:
        watcher = FileWatcher(config)
        click.echo(f"{Fore.GREEN}👀 Watching for changes... (Press Ctrl+C to stop){Style.RESET_ALL}")
        watcher.start()
    except KeyboardInterrupt:
        click.echo(f"\n{Fore.YELLOW}🛑 Stopped watching{Style.RESET_ALL}")
    except Exception as e:
        click.echo(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")

if __name__ == '__main__':
    main()
