# Third-party source PhoneAgent will own

`uxplay/` is a clone of https://github.com/FDH2/UxPlay, GPL-3.0. PhoneAgent's receiver is a fork of this tree.

The fork's job is to receive the iPhone AirPlay stream and decode each frame into memory for PhoneAgent. It does not open a mirror window, and the user does not launch it.

The fork writes decoded BGR frames to the file named by `PHONEAGENT_FRAMES`. The Windows build output is `uxplay/build/uxplay.exe`.
