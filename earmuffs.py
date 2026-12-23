#!/usr/bin/env python3
"""Per-workspace sounds for Herdr: mute or swap the "done" and "needs input" sounds by workspace name or ID."""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILT_IN_SOUNDS = {'done': ROOT / 'sounds' / 'done.mp3', 'blocked': ROOT / 'sounds' / 'request.mp3'}
SETTLE_SECONDS = 1
SIDEBAR_TOKEN = 'earmuffs'
MUTED_BELL = '\U0001F515'
HERDR_ERRORS = (OSError, subprocess.SubprocessError)
LINUX_PLAYERS = [
    ['paplay'],
    ['pw-play'],
    ['ffplay', '-nodisp', '-autoexit', '-loglevel', 'quiet'],
    ['mpg123', '-q'],
    ['mpv', '--no-video', '--really-quiet'],
]


def herdr(*args):
    """Runs a Herdr CLI command and returns its parsed `result`, or None for commands that print nothing."""
    completed = subprocess.run([os.environ.get('HERDR_BIN_PATH', 'herdr'), *args],
                               capture_output=True, text=True, check=True, timeout=8)
    return json.loads(completed.stdout)['result'] if completed.stdout.strip() else None


def rules_path():
    """Returns the rules file inside this plugin's Herdr config directory."""
    return Path(os.environ['HERDR_PLUGIN_CONFIG_DIR']) / 'rules.json'


def load_rules():
    """Reads rules.json, treating a missing file as no rules."""
    try:
        return json.loads(rules_path().read_text())
    except FileNotFoundError:
        return {}


def save_rules(rules):
    """Writes rules.json, creating the config directory if needed."""
    rules_path().parent.mkdir(parents=True, exist_ok=True)
    rules_path().write_text(json.dumps(rules, indent=2) + '\n')


def list_workspaces():
    """Returns Herdr's live workspaces; each handler asks once and reuses the list."""
    return herdr('workspace', 'list')['workspaces']


def label_of(workspace):
    """Returns the workspace's name, or '' when it's blank so it never matches a name rule."""
    label = workspace.get('label') or ''
    return label if label.strip() else ''


def workspace_label(workspaces, workspace_id):
    """Returns the workspace's current name, or '' when it's unnamed or no longer exists."""
    for workspace in workspaces:
        if workspace['workspace_id'] == workspace_id:
            return label_of(workspace)
    return ''


def rule_for(rules, workspace_id, label):
    """Merges the workspace's name rule with its ID rule; the ID rule wins on any status both set."""
    label_rule = rules.get('labels', {}).get(label, {}) if label else {}
    return {**label_rule, **rules.get('workspaces', {}).get(workspace_id, {})}


def sound_for(rules, rule, status):
    """Returns the sound file for a status under a workspace's rule, or None when it should stay quiet."""
    choice = rule.get(status)
    if choice is None:
        choice = rules.get('defaults', {}).get(status, 'default')
    if choice == 'none':
        return None
    if choice == 'default':
        return BUILT_IN_SOUNDS[status]
    return Path(choice).expanduser()


def show_bell(workspace_id, rule):
    """Shows a muted bell in the sidebar (the `$earmuffs` token) when the workspace's rule silences anything."""
    if any(rule.get(status) == 'none' for status in BUILT_IN_SOUNDS):
        token = ['--token', '%s=%s' % (SIDEBAR_TOKEN, MUTED_BELL)]
    else:
        token = ['--clear-token', SIDEBAR_TOKEN]
    herdr('workspace', 'report-metadata', workspace_id, '--source', 'earmuffs', *token)


def show_bells(rules, workspaces):
    """Updates the bell on each workspace, so one closing workspace can't stop the rest."""
    for workspace in workspaces:
        workspace_id = workspace['workspace_id']
        try:
            show_bell(workspace_id, rule_for(rules, workspace_id, label_of(workspace)))
        except HERDR_ERRORS as error:
            print('earmuffs: could not update the bell on %s: %s' % (workspace_id, error), file=sys.stderr)


def sharing_rules(workspaces, workspace_id, label):
    """Returns the workspace plus every live workspace with the same name, since they share its name rule."""
    return [workspace for workspace in workspaces
            if workspace['workspace_id'] == workspace_id or (label and label_of(workspace) == label)]


def is_on_screen(workspaces, tab_id):
    """True when the tab is the active tab of the focused workspace, matching Herdr's own rule."""
    for workspace in workspaces:
        if workspace.get('focused'):
            return workspace.get('active_tab_id') == tab_id
    return False


def play(sound):
    """Plays a sound once; overlapping events share one playback instead of stacking."""
    state_dir = Path(os.environ.get('HERDR_PLUGIN_STATE_DIR', ROOT))
    state_dir.mkdir(parents=True, exist_ok=True)
    with (state_dir / 'playback.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        players = [['afplay']] if sys.platform == 'darwin' else LINUX_PLAYERS
        for player in players:
            if shutil.which(player[0]):
                result = subprocess.run([*player, str(sound)], capture_output=True, timeout=30)
                if result.returncode == 0:
                    return
        sys.exit('earmuffs: no audio player could play %s' % sound)


def runs_dir():
    """Returns the folder holding one start time per running agent, creating it if needed."""
    path = Path(os.environ.get('HERDR_PLUGIN_STATE_DIR', ROOT)) / 'runs'
    path.mkdir(parents=True, exist_ok=True)
    return path


def run_file(pane_id):
    """Returns the file whose contents say when the pane's current run started."""
    return runs_dir() / pane_id.replace(':', '_')


def start_run(pane_id):
    """Records when a run starts; resuming after "needs input" keeps the original start."""
    try:
        with run_file(pane_id).open('x') as file:
            file.write(str(time.time()))
    except FileExistsError:
        pass


def finish_run(pane_id):
    """Ends the pane's run and returns its length in minutes, or 0 when its start wasn't seen."""
    path = run_file(pane_id)
    try:
        started = float(path.read_text())
    except (FileNotFoundError, ValueError):
        started = time.time()
    path.unlink(missing_ok=True)
    return (time.time() - started) / 60


def notify(status, label, pane):
    """Shows a desktop notification naming the agent and its workspace."""
    title = 'Agent needs input' if status == 'blocked' else 'Agent finished'
    task = pane.get('terminal_title_stripped') or pane.get('agent') or 'agent'
    body = '%s - %s' % (label, task) if label else task
    if sys.platform == 'darwin':
        script = 'on run {body, heading}\ndisplay notification body with title heading\nend run'
        command = ['osascript', '-e', script, '--', body, title]
    else:
        command = ['notify-send', '--', title, body]
    subprocess.run(command, capture_output=True, check=True, timeout=8)


def on_status_changed():
    """Event hook: plays the configured sound when an agent finishes or needs input."""
    event = json.loads(os.environ['HERDR_PLUGIN_EVENT_JSON'])['data']
    status = event.get('agent_status')
    workspace_id = event['workspace_id']
    pane_id = event['pane_id']
    minutes = 0
    if status == 'working':
        start_run(pane_id)
    elif status in ('done', 'idle', 'blocked', 'unknown'):
        time.sleep(SETTLE_SECONDS)
        try:
            pane = herdr('pane', 'get', pane_id)['pane']
        except HERDR_ERRORS as error:
            print('earmuffs: could not read pane %s, skipping this event: %s' % (pane_id, error), file=sys.stderr)
            return
        if pane.get('agent_status') != status:
            return
        if status != 'blocked':
            minutes = finish_run(pane_id)
    try:
        workspaces = list_workspaces()
    except HERDR_ERRORS as error:
        print('earmuffs: could not list workspaces, skipping this event: %s' % error, file=sys.stderr)
        return
    rules = load_rules()
    label = workspace_label(workspaces, workspace_id)
    rule = rule_for(rules, workspace_id, label)
    try:
        show_bell(workspace_id, rule)
    except HERDR_ERRORS as error:
        print('earmuffs: could not update the sidebar bell: %s' % error, file=sys.stderr)
    if status not in BUILT_IN_SOUNDS or os.environ.get('HERDR_DISABLE_SOUND'):
        return
    sound = sound_for(rules, rule, status)
    if sound is None:
        return
    if status == 'done' and is_on_screen(workspaces, pane['tab_id']):
        return
    long_enough = status == 'blocked' or minutes >= rules.get('notify_done_after_minutes', 0)
    if rules.get('notifications') and long_enough:
        try:
            notify(status, label, pane)
        except HERDR_ERRORS as error:
            print('earmuffs: could not show a notification: %s' % error, file=sys.stderr)
    play(sound)


def set_statuses(rules, section, key, statuses, choice):
    """Sets the statuses in one rule, or clears them when choice is None, dropping rules left with no status."""
    rule = rules.setdefault(section, {}).setdefault(key, {})
    for status in statuses:
        if choice is None:
            rule.pop(status, None)
        else:
            rule[status] = choice
    if not any(status in rule for status in BUILT_IN_SOUNDS):
        rules[section].pop(key)
    if not rules[section]:
        rules.pop(section)


def toggle_here(statuses):
    """Action: silences the statuses for the focused workspace's name (its ID if unnamed), or restores them."""
    workspace_id = os.environ['HERDR_WORKSPACE_ID']
    workspaces = list_workspaces()
    label = workspace_label(workspaces, workspace_id)
    rules = load_rules()
    silent = all(rule_for(rules, workspace_id, label).get(status) == 'none' for status in statuses)
    choice = None if silent else 'none'
    if label:
        set_statuses(rules, 'workspaces', workspace_id, statuses, None)
        set_statuses(rules, 'labels', label, statuses, choice)
    else:
        set_statuses(rules, 'workspaces', workspace_id, statuses, choice)
    save_rules(rules)
    show_bells(rules, sharing_rules(workspaces, workspace_id, label))


def reset_here():
    """Action: removes the focused workspace's name and ID rules; the name rule is shared by same-named workspaces."""
    workspace_id = os.environ['HERDR_WORKSPACE_ID']
    workspaces = list_workspaces()
    label = workspace_label(workspaces, workspace_id)
    rules = load_rules()
    set_statuses(rules, 'workspaces', workspace_id, BUILT_IN_SOUNDS, None)
    if label:
        set_statuses(rules, 'labels', label, BUILT_IN_SOUNDS, None)
    save_rules(rules)
    show_bells(rules, sharing_rules(workspaces, workspace_id, label))


def on_startup():
    """Startup hook: drops runs cut off by the restart and restores the sidebar bells, which Herdr doesn't keep."""
    for path in runs_dir().iterdir():
        path.unlink(missing_ok=True)
    show_bells(load_rules(), list_workspaces())


def on_workspace_named():
    """Event hook: refreshes the bell when a workspace is created or renamed, since name rules follow the name."""
    data = json.loads(os.environ['HERDR_PLUGIN_EVENT_JSON'])['data']
    workspace_id = data.get('workspace_id') or data['workspace']['workspace_id']
    try:
        workspaces = list_workspaces()
    except HERDR_ERRORS as error:
        print('earmuffs: could not list workspaces, skipping this event: %s' % error, file=sys.stderr)
        return
    show_bells(load_rules(), [w for w in workspaces if w['workspace_id'] == workspace_id])


COMMANDS = {
    'event': on_status_changed,
    'workspace-named': on_workspace_named,
    'startup': on_startup,
    'toggle-done-here': lambda: toggle_here(['done']),
    'toggle-mute-here': lambda: toggle_here(['done', 'blocked']),
    'reset-here': reset_here,
}

if __name__ == '__main__':
    COMMANDS[sys.argv[1]]()
