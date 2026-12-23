# Earmuffs

Per-workspace agent sounds for [Herdr](https://herdr.dev). Silence or swap the "done" and "needs input" sounds for any workspace.

The common case: you run a workspace full of sub-agents that finish all day. You don't want a peep every time one of them finishes, but you still want to hear when one needs you.

## Install

Requires Herdr 0.8.0+, Python 3.9+, and macOS or Linux.

```bash
herdr plugin install sergnio/herdr-earmuffs
```

Earmuffs plays all agent sounds itself, so turn off Herdr's built-in sounds to avoid hearing two of each. In `~/.config/herdr/config.toml`:

```toml
[ui.sound]
enabled = false
```

Then run `herdr server reload-config`.

## Set rules

Focus a workspace and run one of these:

| Action | Effect |
| --- | --- |
| `herdr plugin action invoke earmuffs.toggle-done-here` | Turn the "done" sound off or back on; "needs input" still plays |
| `herdr plugin action invoke earmuffs.toggle-mute-here` | Turn all sounds off or back on |
| `herdr plugin action invoke earmuffs.reset-here` | Remove the rules and go back to the default sounds |

Actions save the rule under the workspace's name, so every open workspace with that name changes too, and a workspace you close and recreate keeps it. A workspace without a name gets a rule for its ID instead.

Or bind one to a key in `config.toml`:

```toml
[[keys.command]]
key = "prefix+shift+m"
type = "plugin_action"
command = "earmuffs.toggle-done-here"
description = "earmuffs: toggle done sound here"
```

## Sidebar bell

Earmuffs sets a `$earmuffs` token to 🔕 on any workspace that silences a sound. Add it to your spaces sidebar layout to see it:

```toml
[ui.sidebar.spaces]
rows = [
  ["state_icon", "workspace", "$earmuffs"],
  ["branch", "git_status"],
]
```

The sidebar then shows `● crew · 🔕`. The bell comes back on its own after a Herdr restart and updates when you create or rename a workspace. If you edit `rules.json` by hand, it updates on the next agent status change.

## Rules file

Actions write `rules.json` in the folder printed by `herdr plugin config-dir earmuffs`. You can edit it directly:

```json
{
  "defaults": { "done": "default" },
  "labels": {
    "crew": { "done": "none", "blocked": "none" }
  },
  "workspaces": {
    "wD": { "label": "deep work", "blocked": "~/sounds/important.mp3" }
  }
}
```

- Each status takes `"none"`, `"default"` (Herdr's own sound), or a path to an audio file.
- `done` is an agent finishing; `blocked` is an agent needing input.
- `labels` holds rules keyed by workspace name. They apply to every workspace with that name and follow the current name, so renaming a workspace drops its old name rule.
- `workspaces` holds rules keyed by workspace ID, which survive renames but not closing the workspace. `label` inside one is only a reminder for you.
- Each status is decided on its own: the ID rule wins, then the name rule, then `defaults`, then Herdr's own sound.
- Find workspace IDs with `herdr workspace list`.

## Desktop notifications

Add `"notifications": true` at the top level of `rules.json` to also get a desktop notification whenever a sound plays. A silenced status sends no notification either. macOS uses `osascript`; Linux uses `notify-send`.

Add `"notify_done_after_minutes": 15` to skip "finished" notifications for shorter runs. Sounds and "needs input" notifications are unaffected. Time spent waiting for your input counts toward the run.

Turn off Herdr's own notifications, which ignore these rules, in `config.toml`:

```toml
[ui.toast]
delivery = "off"
```

## When sounds play

Earmuffs follows Herdr's own rules:

- Each sound waits one second and plays only if the agent is still in that state.
- "Done" doesn't play for the tab you're looking at. "Needs input" always plays.
- `HERDR_DISABLE_SOUND` silences everything.
- When several agents change at once, you hear one sound, not a pile-up.

macOS plays sounds with `afplay`. Linux tries `paplay`, `pw-play`, `ffplay`, `mpg123`, then `mpv`.

## Credits

`sounds/done.mp3` and `sounds/request.mp3` are Herdr's built-in sounds, used under the Apache License 2.0 (`sounds/LICENSE-herdr`).
