---
name: phoneagent
description: See and drive the live iPhone through PhoneAgent. Use when a task needs the phone screen, a tap, typing, an app opened, or Screen Mirroring on the iPhone.
---

# PhoneAgent

PhoneAgent is the live iPhone on this PC. Use the PhoneAgent MCP tools. Do not start a second pointer process, and do not launch UxPlay, WSL, or a mirror window yourself.

## When to use

- The user asks you to look at, tap, type on, or open something on the iPhone
- A coding task needs the phone screen or an app on the device

## How to use it

1. Call `phone_status`. If PhoneAgent is off, call `phone_start`.
2. On the iPhone, Screen Mirroring must be set to the PhoneAgent AirPlay name. Phone Mouse is the Bluetooth device. Finger taps need Settings > Accessibility > Zoom on and left at 1x.
3. Call `phone_shot` and look at the returned picture before tapping.
4. Coordinates are fractions of that picture: `(0, 0)` top-left, `(1, 1)` bottom-right.
5. Use `phone_tap`, `phone_hold`, `phone_drag`, `phone_type`, `phone_key`, `phone_open`, and `phone_leave`.
6. Call `phone_stop` only when the user wants the service off. Stop disconnects Phone Mouse.

Typing needs the iPhone hardware keyboard layout set to US. Useful keys include `spotlight`, `switcher`, `leave`, `enter`, `escape`, `copy`, `paste`, and `select-all`.
