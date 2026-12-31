# Build plan: one PhoneAgent app

PhoneAgent is one app on the PC. The iPhone sends its screen to that app. The app keeps the latest picture in memory and decides what to do from that picture. The user does not start UxPlay, MSYS2, WSL, or a mirror window, and does not read the phone off a separate desktop window.

The current folder is still a set of launchers around other programs. That is the thing this plan replaces.

## What the app is

1. The user opens PhoneAgent.
2. The app advertises itself on the local network under `airplay_name`.
3. On the iPhone, the user starts Screen Mirroring to that name. iOS requires that tap. A normal iPhone app cannot silently read the screens of other apps.
4. PhoneAgent receives the AirPlay stream itself, decrypts it, decodes it, and stores the latest frame in memory.
5. The decision loop reads that frame from memory. It does not screenshot a window, and it does not need the picture to be displayed.
6. Actions go back to the phone over the Bluetooth keyboard and pointer that the same app owns.

A preview window is optional. The decision loop runs from the in-memory frame whether or not a preview is open.

An LLM is optional. The app can decide from the frame with its own loop. A model is one possible decision maker, not the product, and not a reason to show the mirror on the PC.

## What has to be rebuilt

The dependencies stay only as source that PhoneAgent owns and ships. The user does not install or launch them.

### AirPlay receiver

Fork UxPlay, which is GPL-3.0. Keep the license and the notices. Change the fork so it is a library or a hidden helper started by PhoneAgent:

- No video window.
- No separate terminal.
- Decoded frames are written into a memory buffer the app reads: pixels, width, height, frame number, timestamp.
- The advertised name comes from PhoneAgent's config.
- The receiver listens only for the paired use of this app. AirPlay stays encrypted on the wire.

`third_party/uxplay` is that fork. When `PHONEAGENT_FRAMES` is set, the receiver decodes to BGR and writes the latest frame into that memory-mapped file. The header is magic `PAFRM001`, width, height, stride, frame number, and a sequence counter. PhoneAgent reads the file and keeps the picture in memory.

`python -m phone_remote app` starts that receiver with no window, starts the pointer helper, and reads the buffer. The shipped installer still has to place the built receiver and its GStreamer runtime on a PC that does not have MSYS2.

### Bluetooth keyboard and pointer

Windows still cannot be a Bluetooth HID peripheral through a supported public API. The HID service can still run in a Linux environment, but PhoneAgent starts and stops that environment itself. The user does not open WSL, usbipd, or `bt_mouse.py`.

The service stays the combined keyboard and mouse already started in `mouse/`. Its command port stays on `127.0.0.1` and is used only by the app.

On Linux the same HID service runs as part of the app, with the privilege the Bluetooth stack requires.

### Decision loop

The loop reads the latest in-memory frame.

- It waits until the picture has settled after an action.
- It chooses the next tap, drag, scroll, or key from that frame.
- It stops when the task is done, or when the same action leaves the picture unchanged.
- Pointer correction also reads the in-memory frame, because the AssistiveTouch pointer is in that picture.

A local model may be plugged in as the chooser. The default product does not require one, and does not send frames anywhere unless the user turns that on.

## What the phone still has to do

These are iOS limits. The app cannot remove them.

- The user starts Screen Mirroring on the phone. The phone shows that mirroring is on.
- AssistiveTouch stays on while the mouse is tapping, and the pointer stays visible so the app can see where it is. The AssistiveTouch menu button can be hidden with Always Show Menu off.
- A keyboard types into the focused field. The hardware keyboard layout has to be US.
- A normal phone app cannot tap inside other apps, and cannot hide the mirroring indicator.

## Setup the user should see

One installer. One app icon.

The installer places PhoneAgent, the built receiver, and the HID helper. It asks once for the administrator approval Windows requires to hand over Bluetooth. The first WSL install, if that is still the hidden Linux environment, can ask for a restart. After that, opening the app is enough.

The app reports one status: waiting for the phone, picture arriving, pointer connected, or the step that failed.

## Build order

1. **In-memory receiver.** Fork UxPlay, decode into memory, no window. PhoneAgent reads that buffer. This is the picture path.
2. **One process.** Opening PhoneAgent starts the receiver and the HID helper and stops them on exit. No `Start PhoneAgent.bat` chain of other windows.
3. **Decision loop on memory frames.** Read the buffer, act, read the next settled frame. No window capture and no required preview.
4. **Installer.** A new Windows PC gets the app without building UxPlay or installing MSYS2.
5. **Optional preview and optional model.** Added after the in-memory loop works. Neither one is required to receive the picture or to decide.

## Left from the earlier build

Keyboard reports, per-phone calibration, and the localhost token are still useful inside the one app. The control page, the RTP hop through a separate UxPlay process, and window capture are not the picture path.

## Done when

A Windows PC can install PhoneAgent and open it. The iPhone mirrors to the name the app shows. PhoneAgent holds the latest phone frame in memory and can act from that frame. No mirror window, no UxPlay window, and no WSL window has to be open for that to work.
