# Phone mouse

Bluetooth half of PhoneAgent. The PC shows up to the iPhone as a Bluetooth keyboard, mouse, and
touch screen, so programs on the PC can tap, drag, and type. Nothing is installed on the phone
and no Apple ID is needed. PhoneAgent's start script launches this folder for you;
these bats also work on their own. After this touch-screen change, forget Phone Mouse on the
iPhone and pair it again. Turn on Settings > Accessibility > Zoom and leave it at 1x so the
phone accepts the finger contacts. The phone keyboard layout has to be US for typed text to match.

How it works: Windows can't pretend to be a Bluetooth mouse, but Linux can. usbipd
hands the PC's Bluetooth chip to Ubuntu running in WSL, where `bt_mouse.py` runs
BlueZ as a mouse. Windows programs send it commands on 127.0.0.1:7777.

1. **Set up phone mouse.bat**: once. Installs usbipd, Ubuntu and BlueZ.
2. **Start phone mouse.bat**: each time. First time, pair from the iPhone
   (AssistiveTouch on, then Settings > Bluetooth > Phone Mouse).
3. **Test mouse.bat**: moves the pointer around.
4. **Give Bluetooth back to Windows.bat**: stops it. Windows has no Bluetooth while the mouse runs.

On the iPhone, Settings > Accessibility > Pointer Control can turn on
"Automatically Hide Pointer" so the mouse icon hides after it sits still.
Calibration still needs the pointer visible.

Commands (one per line, each answers one line): `status`, `move DX DY [STEP MS]`,
`home`, `down`, `up`, `click`, `scroll N`, `pace STEP MS`, `touch X Y TIP`,
`lift`, `caps`, `type TEXT`, `key NAME`, `quit`. Touch coordinates are 0..10000.
`key command-h` or `key leave` goes to the iPhone Home Screen.
Other names: `spotlight`, `switcher`, `copy`, `paste`, `undo`, `redo`, `select-all`,
`find`, `reload`, `screenshot`, and chords such as `command-shift-z`.
