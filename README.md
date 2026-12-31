# PhoneAgent

PhoneAgent lets a Windows or Linux computer drive an iPhone. The computer shows up on the phone as a Bluetooth keyboard and mouse, receives the screen over AirPlay, and can tap, drag, and type. A person can use the local control page, or a local vision model can look at the mirror and decide the next action.

Nothing is installed on the iPhone, and no Apple ID is required.

macOS can receive the AirPlay picture and run the Python tools. It cannot pretend to be a Bluetooth mouse, so taps have to be hosted on Windows or Linux.

## System requirements

The phone and the computer must be on the same Wi-Fi. On the iPhone, turn on AssistiveTouch (Settings → Accessibility → Touch → AssistiveTouch). Turn off Always Show Menu so the AssistiveTouch menu button is hidden. Settings → Accessibility → Pointer Control can hide the mouse pointer after it sits still; the ring on the model view is the aim mark, drawn in the inverse of the pixels under it. Turn on Settings → Accessibility → Zoom and leave the zoom level at 1x so taps and drags arrive as finger contacts. Set the hardware keyboard layout to US before typing from the PC. After Phone Mouse gains a new HID layout, forget it on the iPhone and pair it again.

| Piece | Windows 10 or 11 | Linux | macOS |
|-------|------------------|-------|-------|
| AirPlay receiver (UxPlay) | Yes, built with MSYS2 | Yes | Yes |
| Bluetooth pointer | Yes, through WSL Ubuntu | Yes, native BlueZ | No |
| Screen capture and taps | Yes | Yes. An X11 session, with `wmctrl` installed | Capture only |
| Vision-model tasks | Yes | Yes | Yes, once a pointer is available on that machine |

Also required:

- Python 3.12 or newer
- A Bluetooth adapter on the machine that runs the pointer
- An iPhone

While the pointer is running on Windows, Windows itself has no Bluetooth. `mouse\Give Bluetooth back to Windows.bat` returns the adapter. On Linux, PhoneAgent stops the normal Bluetooth service and starts its own while the mouse is running.

## Install

Clone this folder, then follow the section for the computer that will run it.

On Windows, `Setup PhoneAgent.bat` creates the Python environment and then runs the Bluetooth mouse setup. Taking the Bluetooth chip still asks for administrator permission. The first WSL install can ask for a restart. UxPlay still has to be built once with `Build UxPlay.bat` if `uxplay.exe` is not already on the machine.

### Windows

1. Double-click `mouse\Set up phone mouse.bat`. Once, it installs usbipd, Ubuntu 24.04 in WSL, and BlueZ, and copies the mouse program into Ubuntu.
2. Install [MSYS2](https://www.msys2.org/) at `C:\msys64` if it is not already there, then double-click `Build UxPlay.bat`. That builds [UxPlay](https://github.com/FDH2/UxPlay).
3. Python dependencies are installed into `.venv` the first time you start the agent. You need the Windows `py` launcher or [uv](https://docs.astral.sh/uv/).

### Linux

Install the window tool and the Python venv package, then build UxPlay:

```bash
sudo apt install wmctrl python3-venv python3-pip
bash build_uxplay_unix.sh
export PATH="$HOME/.local/bin:$PATH"
```

`build_uxplay_unix.sh` installs the GStreamer, OpenSSL, libplist, and Avahi build packages on apt-based systems, builds UxPlay, and installs `uxplay` into `~/.local/bin`. On other distributions, install those libraries yourself and run `SKIP_DEPS=1 bash build_uxplay_unix.sh`.

The pointer also needs BlueZ and the Python D-Bus bindings:

```bash
sudo apt install bluez python3-dbus python3-gi
```

Use an X11 session, or XWayland. `wmctrl` is how the agent finds the mirror window.

### macOS

Install Homebrew, then build the AirPlay receiver:

```bash
bash build_uxplay_unix.sh
export PATH="$HOME/.local/bin:$PATH"
```

Python 3.12 can come from Homebrew (`brew install python@3.12`). The Bluetooth pointer cannot run on macOS.

## Configure

All of the settings live in `config.json`.

| Key | Meaning |
|-----|---------|
| `airplay_name` | The only place to set the Screen Mirroring name. The iPhone lists this name. |
| `mirror_title` | Substring of the mirror window title. Windows with the Direct3D 12 sink uses `Direct3D12 Renderer`. If that title is not found, the agent also tries `airplay_name` and `uxplay`. Run `python -m phone_remote windows` to see titles. |
| `videosink` | Used only when `frame_source` is `window`. Leave empty for the platform default. |
| `audio_sink` | GStreamer sink for mirrored phone audio. Windows defaults to `wasapi2sink`, which follows the same playback device as the browser. Other systems default to `autoaudiosink`. |
| `frame_source` | `rtp` sends the phone picture to this PC and shows it on the control page. `window` captures the UxPlay window. |
| `frame_port` | Localhost port for that picture stream. The default is 5004. |
| `control_port` | Localhost port for the control page. The default is 8765. |
| `phone_mouse_dir` | Folder with the mouse scripts. `mouse` is relative to this repo. |
| `mouse_host`, `mouse_port` | Where the pointer listens. The default is `127.0.0.1:7777` on the same machine. |
| `phone_aspect` | Portrait height divided by width, used to crop the phone out of the mirror window. Landscape frames use the swapped ratio. |
| `gain` | Extra X and Y scale applied on top of `data/mouse.json`. |
| `llm.provider` | `openai` for any OpenAI-compatible server, or `anthropic`. |
| `llm.base_url` | Server root. Include `/v1` for OpenAI-compatible hosts. |
| `llm.model` | Model name. Empty asks a local OpenAI server which model is loaded. The model must accept images. |
| `llm.max_steps` | How many actions one model task may take. |
| `llm.allow_remote` | Leave false unless a model that is not on this PC may receive pictures. |
| `msys_shell` | Windows only. Path to `msys2_shell.cmd` when it is not `C:\msys64\msys2_shell.cmd`. |

Put a remote model's API key in the `PHONEAGENT_LLM_API_KEY` environment variable. `llm.api_key` is a fallback so the key does not have to be stored in the repo. A local server can leave the key empty.

A screenshot is sent to `llm.base_url` on every model step. A local address stays on this machine. A public address sends the picture to that service.

| Where the model runs | `provider` | `base_url` | `model` |
|----------------------|------------|------------|---------|
| LM Studio | `openai` | `http://127.0.0.1:1234/v1` | empty uses the loaded model |
| Ollama | `openai` | `http://127.0.0.1:11434/v1` | a vision model, such as `qwen2.5vl` |
| OpenAI | `openai` | `https://api.openai.com/v1` | a vision model, such as `gpt-4o` |
| Anthropic | `anthropic` | `https://api.anthropic.com` | a vision model, such as `claude-sonnet-4-5` |

`data/mouse.json` is a starter pointer calibration from one phone and one mirror size. Recalibrate on each new machine or phone.

## Use

### Start it

On Windows, double-click `Start PhoneAgent.bat`. That puts a PhoneAgent icon in the tray. Use Start, Stop, and Open preview from that icon. `Stop PhoneAgent.bat` turns the service off and disconnects Phone Mouse. The receiver and the pointer helper run with no mirror window. The phone picture is kept in memory.

To use the phone from any Cursor project, double-click `Install Cursor plugin.bat` and reload Cursor. The plugin adds PhoneAgent tools such as shot, tap, type, and open.

The same service can be started from a terminal:

```bash
.\.venv\Scripts\python.exe -m phone_remote start
.\.venv\Scripts\python.exe -m phone_remote stop
```

On Linux or macOS:

```bash
bash start.sh
```

On Windows, Start writes `%LOCALAPPDATA%\PhoneAgent\session.json` so other apps can find the running service. The receiver advertises `airplay_name`, decodes the phone picture, and writes each frame into memory. Mirrored audio plays on this computer. No mirror window is opened. The preview page is `python -m phone_remote app --preview`.

On Linux or macOS, `bash start.sh` still starts the older launcher.

On the iPhone: Control Center → Screen Mirroring → the `airplay_name` value. The first time, also open Settings → Bluetooth and tap **Phone Mouse**. This version adds a keyboard to that device, so a phone that paired with the earlier mouse-only version has to forget Phone Mouse and pair again. A paired phone reconnects on its own.

On the control page, one phone is shown. Click Phone or Model to switch between the live picture and the model view. The pointer ring follows the mouse over the picture. The orange outline on the phone appears while the mouse is over the picture and leaves when the mouse leaves. Click the phone picture and then type. Those keystrokes go straight to the phone. Hold the click to keep a finger down, which opens the Home Screen app menu. Mute audio silences the mirrored sound on this computer. Ctrl or Command is sent as Command. The Type box is still there if you want to send a whole string at once.

If UxPlay is already open, it keeps the name it was started with. Close that window and start again after changing `airplay_name`.

### Calibrate

The pointer has to be visible and the phone has to stay still.

- Windows: double-click `Calibrate pointer.bat`
- Linux: `bash start.sh --calibrate`

This writes `data/mouse.json`, and also a file under `data/cal/` for this phone and this picture size. Do it again if taps miss.

### Other projects

Another app or Cursor session can start PhoneAgent, read `%LOCALAPPDATA%\PhoneAgent\session.json`, and drive the phone over HTTP or with `from phone_remote import Phone`. The copy-paste contract is in `INTEGRATE.md`.

### Commands

Write one line at a time to `data/remote/cmd.txt`. The first token is an id. Each id runs once. Results append to `data/remote/done.txt`. Commands that change the screen refresh `data/remote/shot.png`.

```
1 shot
2 status
3 tap 0.50 0.72
4 drag 0.35 0.55 0.65 0.55 0.4
5 home
6 wait 1.5
7 wait 1
8 do Open the Clock app
9 type hello
10 key enter
11 leave
12 key spotlight
13 open Settings
14 key copy
15 reacquire
```

Coordinates are fractions of the cropped phone picture: `(0, 0)` is the top-left, `(1, 1)` is the bottom-right.

Taps and drags move from the last known pointer position, then look at the mirror and correct before pressing. The corner is used only when that position is unknown, or when the pointer cannot be seen near the target. The last position is remembered in `data/pointer.json`.

From a shell in this folder, with the virtualenv's Python:

```bash
python -m phone_remote status
python -m phone_remote windows
python -m phone_remote shot
python -m phone_remote tap 0.5 0.5
python -m phone_remote tap 0.5 0.5 --hold 0.9
python -m phone_remote type hello
python -m phone_remote key spotlight
python -m phone_remote open Settings
python -m phone_remote leave
python -m phone_remote keys
python -m phone_remote queue 42 tap 0.5 0.72
python -m phone_remote do "Open the Clock app"
```

While the app is running, those commands go to the running process, wait for the action, and refresh `data/remote/shot.png`. A coding session can use the same commands. See `AGENTS.md`.

On Windows the launcher creates `.venv\Scripts\python.exe`. On Linux and macOS it creates `.venv/bin/python`. Use that interpreter if `python` is not the virtualenv.

While `Start PhoneAgent.bat` or `bash start.sh` is already running, send work through the command file so a second process is not also moving the pointer:

```bash
python -m phone_remote queue 8 do Open the Clock app
```

`do` waits until the picture settles, then sends that frame and the previous frame to the model in `config.json`. When the pointer has been seen, the copy sent to the model has a ring on it, colored as the inverse of the pixels under it, and the prompt gives that position. The phone picture itself is unchanged. The model replies with one tap, drag, type, key, wait, or leave. `leave` sends Command-H and goes to the Home Screen, which exits the current app. The agent runs the action and stops when the model says it is done, when the same action leaves the screen unchanged twice, or after `llm.max_steps`. A model address that is not on this PC receives pictures only when `llm.allow_remote` is true.

The pointer is one finger. Pinch-zoom still needs a real two-finger gesture. To type, tap the field, then send `type` or `key`. The phone keyboard layout has to be US.

The pointer ring follows the mouse track. A tap still looks at the picture and corrects the pointer before it clicks. Named shortcuts include `spotlight` (Command-Space), `switcher` (Command-Tab), `leave` (Command-H), `copy`, `paste`, `undo`, `redo`, `select-all`, `find`, `reload`, and `screenshot`. `open Settings` sends Spotlight, types the app name, and presses Enter.

### What is in the folder

| Path | Role |
|------|------|
| `phone_remote/` | Frame source, pointer math, control page, command agent, model loop |
| `mouse/` | Bluetooth keyboard and mouse. On Windows this is handed to Ubuntu in WSL. On Linux, `start.sh` runs it with sudo. |
| `data/mouse.json` | Fallback pointer calibration |
| `data/cal/` | Calibration for one phone and one picture size |
| `data/remote/` | Live shots and runtime files. Git ignores this folder because it holds phone screenshots. |
| `config.json` | AirPlay name, frame port, control port, model server |
| `plugin/` | Local Cursor plugin with PhoneAgent MCP tools and a skill |
| `Setup PhoneAgent.bat` | Windows setup for Python and the Bluetooth helper |
| `Start PhoneAgent.bat` | Windows tray icon for Start, Stop, and preview |
| `Stop PhoneAgent.bat` | Stops the PhoneAgent service |
| `Install Cursor plugin.bat` | Installs the PhoneAgent plugin for this Cursor user |
| `INTEGRATE.md` | How another app or Cursor session drives the phone |
| `Build UxPlay.bat` | Windows build of the AirPlay receiver |
| `build_uxplay_unix.sh` | Linux and macOS build of the AirPlay receiver |
| `start.sh` | Linux and macOS launcher |
| `Calibrate pointer.bat` | Windows calibration |
