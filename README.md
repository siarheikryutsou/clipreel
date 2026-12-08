# ClipReel

**Your Twitch clips on repeat in OBS Studio.** ClipReel downloads your channel's top clips and plays them in a
browser source, shuffled and without repeats. Good for a "Be right back" or "Starting soon" scene.
It also comes with a chat box you can put on any scene.

[Русская версия](README.ru.md)

> ClipReel is an independent project. It is not affiliated with or endorsed by the OBS Project or Twitch.

## Features

- **Automatic sync.** When OBS starts, new clips are downloaded and clips that dropped out of your top are deleted.
- **Smooth playback.** Clips play shuffled with no repeats until all have been shown, with a short crossfade between them.
  The round continues where it left off when OBS reloads the source.
- **Current game first.** Clips of the category your channel is set to make up most of the round (90% by default).
  If the category has no clips, all clips play equally.
- **Clip info.** Title, game, author, views and an "N / total" counter. Optionally, a QR code that opens the current clip.
- **Customizable** with URL parameters: corner radius, border, colors, font, text size, info position and more.
- **Chat box** (`chat.html`): a separate, optional source. Badges, Twitch emotes, deleted messages removed,
  missed messages restored when the scene is switched back on.

Windows, macOS and Linux. Only Python's standard library is needed.

## Files

| File | What it is |
|---|---|
| `clips.html` | the clip player (Browser Source) |
| `chat.html` | the chat box (Browser Source, optional) |
| `clipreel_sync.py` | downloads clips and writes `data/` for the overlays |
| `clipreel.lua` | OBS script: runs the sync when OBS starts |
| `config.example.json` | settings template, copy it to `config.json` |

`config.json`, `tokens.json`, `clips/`, `data/` and `sync.log` are created locally and are not part of the repository.
They contain your secret and your channel's data: do not share them.

## Setup

### 1. Requirements

- **OBS Studio 28 or newer.**
- **Python 3.8+.** Windows: <https://www.python.org/downloads/>, during setup tick **Add python.exe to PATH**.
- **yt-dlp** (optional, recommended). Twitch does not give a download link for some clips, these are fetched with yt-dlp:
  ```
  winget install yt-dlp.yt-dlp        # Windows
  brew install yt-dlp                 # macOS
  ```
  Restart OBS afterwards so it picks up the new PATH.

### 2. Download ClipReel

```
git clone https://github.com/siarheikryutsou/clipreel.git
```

or download the ZIP from the repository page and unpack it. Run the commands below inside the ClipReel folder.

### 3. Register a Twitch application

1. Open <https://dev.twitch.tv/console/apps/create> (two-factor authentication must be enabled on your Twitch account).
2. Fill in the form:
   - **Name**: anything unique, e.g. `my-clipreel`;
   - **OAuth Redirect URLs**: `http://localhost:17563/callback`;
   - **Category**: `Broadcaster Suite`;
   - **Client Type**: `Confidential`.
3. Click **Create**, then **Manage**. Copy the **Client ID** and click **New Secret** to get the secret.
   Never show the secret to anyone and never commit it.

### 4. Configure

1. Copy `config.example.json` to `config.json` and fill in:
   - `client_id`: the Client ID from step 3;
   - `clips_dir` (optional): where to keep clips, e.g. `D:\\Stream\\clips` (backslashes are doubled in JSON).
     Empty means `./clips`;
   - `max_clips`: how many clips to keep (the most viewed ones).
2. Store the secret with hidden input, so it never shows up on screen (or on stream):
   ```
   python clipreel_sync.py --set-secret
   ```
3. Authorize once:
   ```
   python clipreel_sync.py --auth
   ```
   A browser opens. Log in to Twitch with the account that owns the channel and allow access.
   The first download starts right away. The token is saved to `tokens.json` and refreshes itself from then on.

You can download clips only from your own channel or a channel where you are an editor: Twitch requires
the `channel:manage:clips` permission for clip downloads.

### 5. Add to OBS

**Sync script.** OBS → **Tools → Scripts → "+"** → pick `clipreel.lua`.
Clips now sync in the background every time OBS starts. The script window has a **Sync now** button.
If Python is not found, set the path to `pythonw.exe` (Windows) or `python3` in the script settings.

**Clip player.** On your BRB scene add a **Browser** source:
- tick **Local file** and pick `clips.html`;
- **Width / Height**: the size of the clip window, e.g. `1600` × `900`. Then place it on the scene like any other source;
- tick **Control audio via OBS**, otherwise the clip sound bypasses the mixer;
- tick **Shutdown source when not visible**, otherwise clips keep playing on other scenes;
- tick **Refresh browser when scene becomes active**, so new clips are picked up.

To hear the clips yourself: Audio Mixer → **⚙ → Advanced Audio Properties → Audio Monitoring → Monitor and Output**.

**Chat (optional).** Add another **Browser** source with `chat.html`, e.g. `450` × `800`.
The channel is taken from the sync data; without the sync, add `?channel=yourlogin` to the file path.

### 6. Check

- `sync.log` should end with `Done: N clips in the overlay`.
- Switch to the scene: clips start playing.
- If nothing shows up, click **Refresh** in the browser source properties.

## Customizing

Options are URL parameters appended to the file path in the browser source, joined with `&`:

```
clips.html?radius=24&border=4&accent=ff8a3d&info=bottom
```

Colors are hex without `#` (`ff8a3d`, with alpha: `000000aa`) or CSS names (`gold`).

### Clip player: `clips.html`

| Parameter | Default | |
|---|---|---|
| `volume` | `1` | clip volume, 0…1 |
| `delay` | `0` | seconds before the first clip |
| `xfade` | `0.3` | crossfade between clips, seconds (`0` = cut) |
| `focus` | `0.9` | share of clips from the current category: `1` only them, `0` all clips equally |
| `game` | | category to prefer if the sync could not get it, e.g. `game=Minecraft` |
| `fit` | `contain` | `contain` shows the whole clip, `cover` fills the window and crops |
| `radius` | `16` | corner radius, px |
| `border` | `0` | border width, px |
| `accent` | `ffffff` | border color |
| `bg` | `000000` | background behind the video (visible with letterboxing) |
| `info` | `top` | clip info position: `top`, `bottom`, `off` |
| `counter` | `1` | `0` hides the "N / total" counter |
| `text` | `1` | text size multiplier, e.g. `1.3` |
| `font` | Segoe UI | any font installed on the PC, e.g. `font=Montserrat` |
| `title`, `meta`, `gamecolor` | white, grey, yellow | colors of the title, author/views, game |
| `infobg` | dark | info bar background |
| `lang` | `en` | `en` or `ru` |
| `qr` | `0` | `1` shows a QR code that opens the current clip |
| `qrpos` | opposite the info | `br`, `bl`, `tr`, `tl` (corner) |
| `qrtext` | "Scan to watch this clip" | label next to the QR code, empty to hide |

### Chat: `chat.html`

| Parameter | Default | |
|---|---|---|
| `channel` | from the sync | channel login |
| `size` | `20` | font size, px |
| `bg` | dark, 80% | background; `00000000` for none |
| `color` | white | message text color |
| `shadow` | `0` | `1` adds a text outline, useful without a background |
| `radius` | `12` | corner radius, px |
| `padding` | `0.8` | inner padding, in font sizes |
| `fade` | `0` | seconds before a message disappears, `0` = never |
| `max` | `50` | messages kept on screen |
| `badges` | `1` | `0` hides badges |
| `history` | `1` | `0` does not load recent messages on start |
| `hide` | | users to hide, e.g. `hide=nightbot,streamelements` |
| `font` | Segoe UI | any installed font |

Chat connects to Twitch anonymously (read-only), no token is needed. Missed messages are restored from the public
archive [recent-messages.robotty.de](https://recent-messages.robotty.de/), also used by Chatterino.

## config.json

| Key | Default | |
|---|---|---|
| `client_id` | `""` | Client ID of your Twitch application |
| `client_secret` | `""` | the secret, set it with `--set-secret` |
| `clips_dir` | `""` | clips folder, empty = `./clips` |
| `channel` | `""` | channel login, empty = the authorized account |
| `max_clips` | `30` | how many clips to keep (most viewed) |
| `period_days` | `0` | `0` = top of all time, otherwise of the last N days |
| `min_views` | `0` | minimum views |
| `max_duration` | `60` | maximum clip length, seconds |
| `redirect_port` | `17563` | OAuth redirect port, must match the URL in your Twitch application |

The sync deletes only clips it downloaded itself (listed in `.clipreel-owned.json` in the clips folder).
Your own videos in that folder are never touched.

## Current game

`clipreel_sync.py --game` asks Twitch for your channel's category and writes it to `data/current_game.js`.
The OBS script runs it when OBS starts, when a stream starts and on every scene switch.
The player re-reads it right before the first clip and rebuilds the round if the game changed.

## Troubleshooting

| Symptom | What to do |
|---|---|
| Clips are not downloaded | check `sync.log` |
| `401` / token error | run `python clipreel_sync.py --auth` again |
| "No download link" for some clips | install yt-dlp and restart OBS |
| Clips play but there is no sound | enable audio monitoring for the source (see step 5) |
| Clip sound is heard on other scenes | tick "Shutdown source when not visible" |
| New clips do not show up | refresh the source or switch scenes back and forth |

## License

[MIT](LICENSE). The bundled QR code generator by Kazuhiko Arase is MIT-licensed as well
(`assets/vendor/qrcode-LICENSE.txt`).
