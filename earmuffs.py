#!/usr/bin/env python3
"""Per-workspace sounds for Herdr: mute or swap the "done" and "needs input" sounds by workspace ID."""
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
LINUX_PLAYERS = [
    ['paplay'],
    ['pw-play'],
    ['ffplay', '-nodisp', '-autoexit', '-loglevel', 'quiet'],
    ['mpg123', '-q'],
    ['mpv', '--no-video', '--really-quiet'],
]


def herdr(*args):
    """Runs a Herdr CLI command and returns its parsed `result`."""
    completed = subprocess.run([os.environ.get('HERDR_BIN_PATH', 'herdr'), *args],
                               capture_output=True, text=True, check=True, timeout=8)
    return json.loads(completed.stdout)['result']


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


def sound_for(rules, workspace_id, status):
    """Returns the sound file for a workspace and status, or None when it should stay quiet."""
    choice = rules.get('workspaces', {}).get(workspace_id, {}).get(status)
    if choice is None:
        choice = rules.get('defaults', {}).get(status, 'default')
    if choice == 'none':
        return None
    if choice == 'default':
        return BUILT_IN_SOUNDS[status]
    return Path(choice).expanduser()


def is_on_screen(tab_id):
    """True when the tab is the active tab of the focused workspace, matching Herdr's own rule."""
    for workspace in herdr('workspace', 'list')['workspaces']:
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


def on_status_changed():
    """Event hook: plays the configured sound when an agent finishes or needs input."""
    event = json.loads(os.environ['HERDR_PLUGIN_EVENT_JSON'])['data']
    status = event.get('agent_status')
    if status not in BUILT_IN_SOUNDS or os.environ.get('HERDR_DISABLE_SOUND'):
        return
    sound = sound_for(load_rules(), event['workspace_id'], status)
    if sound is None:
        return
    time.sleep(SETTLE_SECONDS)
    pane = herdr('pane', 'get', event['pane_id'])['pane']
    if pane.get('agent_status') != status:
        return
    if status == 'done' and is_on_screen(pane['tab_id']):
        return
    play(sound)


def set_here(changes):
    """Action: applies status changes to the focused workspace's rule, or clears it when empty."""
    workspace_id = os.environ['HERDR_WORKSPACE_ID']
    label = json.loads(os.environ.get('HERDR_PLUGIN_CONTEXT_JSON', '{}')).get('workspace_label', '')
    rules = load_rules()
    workspaces = rules.setdefault('workspaces', {})
    if changes:
        workspaces.setdefault(workspace_id, {}).update(changes, label=label)
    else:
        workspaces.pop(workspace_id, None)
    save_rules(rules)


COMMANDS = {
    'event': on_status_changed,
    'quiet-done-here': lambda: set_here({'done': 'none'}),
    'mute-here': lambda: set_here({'done': 'none', 'blocked': 'none'}),
    'reset-here': lambda: set_here({}),
}

if __name__ == '__main__':
    COMMANDS[sys.argv[1]]()
