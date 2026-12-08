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
| `herdr plugin action invoke earmuffs.reset-here` | Remove the rule and go back to the default sounds |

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

The sidebar then shows `● crew · 🔕`. The bell comes back on its own after a Herdr restart, and updates on the next agent status change if you edit `rules.json` by hand.

## Rules file

Actions write `rules.json` in the folder printed by `herdr plugin config-dir earmuffs`. You can edit it directly:

```json
{
  "defaults": { "done": "default" },
  "workspaces": {
    "wN": { "label": "crew", "done": "none" },
    "wD": { "label": "deep work", "blocked": "~/sounds/important.mp3" }
  }
}
```

- Rules are keyed by workspace ID, so renaming a workspace keeps its rule. `label` is only a reminder for you.
- Each status takes `"none"`, `"default"` (Herdr's own sound), or a path to an audio file.
- `done` is an agent finishing; `blocked` is an agent needing input.
- `labels` holds rules keyed by workspace name, e.g. `"labels": { "crew": { "done": "none", "blocked": "none" } }`, so they survive closing and recreating the workspace. A workspace uses both its name rule and its ID rule; the ID rule wins on any status both set.
- The toggle and reset actions write name rules.
- `defaults` applies to every workspace without its own rule.
- Find workspace IDs with `herdr workspace list`.

## When sounds play

Earmuffs follows Herdr's own rules:

- Each sound waits one second and plays only if the agent is still in that state.
- "Done" doesn't play for the tab you're looking at. "Needs input" always plays.
- `HERDR_DISABLE_SOUND` silences everything.
- When several agents change at once, you hear one sound, not a pile-up.

macOS plays sounds with `afplay`. Linux tries `paplay`, `pw-play`, `ffplay`, `mpg123`, then `mpv`.

## Credits

`sounds/done.mp3` and `sounds/request.mp3` are Herdr's built-in sounds, used under the Apache License 2.0 (`sounds/LICENSE-herdr`).
