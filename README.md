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
| `config.example.json` | optional settings template, copy it to `config.json` |

`config.json`, `tokens.json`, `clips/`, `data/` and `sync.log` are created locally and are not part of the repository.
`tokens.json` holds your Twitch login: do not share it.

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

Download `clipreel-vX.Y.Z.zip` from the [latest release](https://github.com/siarheikryutsou/clipreel/releases/latest)
and unpack it anywhere, e.g. `D:\Stream\clipreel`. Or clone the repository:

```
git clone https://github.com/siarheikryutsou/clipreel.git
```

### 3. Add the script and log in

1. OBS → **Tools → Scripts → "+"** → pick `clipreel.lua`.
   If Python is not found, set the path to `pythonw.exe` (Windows) or `python3` in the script settings.
2. Click **Log in to Twitch** in the script window. Twitch opens in the browser with a code already filled in:
   log in with the account that owns the channel and click **Authorize**.
   (Without OBS: `python clipreel_sync.py --auth`, it prints the code and the link.)
3. The first download starts right away. Watch `sync.log` next to the script.

From then on clips sync in the background every time OBS starts; the **Sync now** button runs a sync by hand.
No Twitch developer account, no keys: ClipReel uses its own public Twitch application.

The login stays valid as long as OBS runs at least once a month. After a longer break Twitch asks to log in again:
`sync.log` says so, click **Log in to Twitch** once more.

You can download clips only from your own channel or a channel where you are an editor: Twitch requires
the `channel:manage:clips` permission for clip downloads.

### 4. Settings (optional)

Copy `config.example.json` to `config.json` to change the defaults, e.g. how many clips to keep
or where to store them. All keys are listed in [config.json](#configjson).

### 5. Add the overlays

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
| `clips_dir` | `""` | clips folder, empty = `./clips`. In JSON backslashes are doubled: `D:\\Stream\\clips` |
| `channel` | `""` | channel login, empty = the authorized account |
| `max_clips` | `30` | how many clips to keep (most viewed) |
| `period_days` | `0` | `0` = top of all time, otherwise of the last N days |
| `min_views` | `0` | minimum views |
| `max_duration` | `60` | maximum clip length, seconds |

The sync deletes only clips it downloaded itself (listed in `.clipreel-owned.json` in the clips folder).
Your own videos in that folder are never touched.

### Own application (optional)

By default ClipReel logs in through its shared public Twitch application. To use your own instead:

- **Public** application (no secret): register it at <https://dev.twitch.tv/console/apps/create>
  with Client Type **Public**, put its Client ID into `config.json` as `"client_id"` and log in again.
- **Confidential** application: Client Type **Confidential**, OAuth Redirect URL `http://localhost:17563/callback`.
  Put `"client_id"` into `config.json`, store the secret with `python clipreel_sync.py --set-secret` (hidden input,
  never commit it) and log in again. The login of a confidential application never expires.
  `redirect_port` (default `17563`) must match the redirect URL.

## Current game

`clipreel_sync.py --game` asks Twitch for your channel's category and writes it to `data/current_game.js`.
The OBS script runs it when OBS starts, when a stream starts and on every scene switch.
The player re-reads it right before the first clip and rebuilds the round if the game changed.

## Troubleshooting

| Symptom | What to do |
|---|---|
| Clips are not downloaded | check `sync.log` |
| "Not logged in" / "log in again" in `sync.log` | click **Log in to Twitch** in the script window |
| "No download link" for some clips | install yt-dlp and restart OBS |
| Clips play but there is no sound | enable audio monitoring for the source (see step 5) |
| Clip sound is heard on other scenes | tick "Shutdown source when not visible" |
| New clips do not show up | refresh the source or switch scenes back and forth |

## License

[MIT](LICENSE). The bundled QR code generator by Kazuhiko Arase is MIT-licensed as well
(`assets/vendor/qrcode-LICENSE.txt`).
