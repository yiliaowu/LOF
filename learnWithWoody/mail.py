"""Helper to compute 1+2 via Windows Calculator and paste result into an editor using pywinauto.

Install requirement:
    pip install pywinauto

Usage:
    from mail import calc_and_paste_to_editor
    calc_and_paste_to_editor(editor='notepad')

The function will:
 - launch Calculator (calc.exe)
 - send keys to compute 1+2 and press Enter
 - copy the result (Ctrl+C)
 - launch Notepad (or other editor) and paste (Ctrl+V)
 - return the copied string (if clipboard readable)

Notes: run on Windows with a desktop session. If pywinauto isn't installed, ImportError will be raised.
"""

from time import sleep

try:
    from pywinauto import Application, keyboard
except Exception as e:
    raise ImportError("pywinauto is required. Install with: pip install pywinauto") from e

import subprocess
import sys

# try to read clipboard if available
try:
    import tkinter as _tk
    _TK_AVAILABLE = True
except Exception:
    _TK_AVAILABLE = False


def _get_clipboard_text(timeout=0.5):
    if not _TK_AVAILABLE:
        return None
    try:
        root = _tk.Tk()
        root.withdraw()
        # sometimes clipboard takes a moment to populate
        sleep(timeout)
        data = root.clipboard_get()
        root.destroy()
        return data
    except Exception:
        try:
            root.destroy()
        except Exception:
            pass
        return None


def calc_and_paste_to_editor(editor='notepad'):
    """Launch Calculator, compute 1+2, copy result and paste into editor.

    editor: 'notepad' (default) or path to executable to start. If editor window already
            exists, this will still start a new instance.
    Returns: copied string from clipboard if available, else None.
    """
    # Start Calculator
    try:
        app = Application(backend='uia').start('calc.exe')
    except Exception as e:
        raise RuntimeError('无法启动 Calculator: ' + str(e))

    # Wait a moment for the app to be ready
    sleep(0.8)

    # Try to send keys to compute 1+2
    # Use escaped plus: {+}, and press Enter to get result
    try:
        keyboard.send_keys('1{+}2{ENTER}', pause=0.05)
    except Exception:
        # fallback: send raw characters
        keyboard.send_keys('1+2{ENTER}', pause=0.05)

    sleep(0.4)

    # Copy result to clipboard (Ctrl+C)
    keyboard.send_keys('^c')
    sleep(0.2)

    # Read clipboard (best-effort)
    result = _get_clipboard_text()

    # Start the target editor
    if editor.lower() == 'notepad' or editor.lower().endswith('notepad.exe'):
        try:
            ed = Application(backend='uia').start('notepad.exe')
        except Exception as e:
            raise RuntimeError('无法启动 Notepad: ' + str(e))
    else:
        # assume `editor` is a command or path
        try:
            ed_proc = subprocess.Popen([editor])
            # attach via pywinauto by wait
            sleep(0.6)
            ed = Application(backend='uia').connect(process=ed_proc.pid)
        except Exception as e:
            raise RuntimeError('无法启动 指定编辑器: ' + str(e))

    sleep(0.3)

    # Bring editor to foreground and paste
    try:
        ed_win = ed.top_window()
        ed_win.set_focus()
        sleep(0.1)
        keyboard.send_keys('^v')
    except Exception:
        # last-resort: use clipboard text and type it
        if result is not None:
            try:
                edit_ctrl = ed_win.child_window(control_type='Edit')
                edit_ctrl.type_keys(result, with_spaces=True)
            except Exception:
                pass

    # Optionally close calculator (do not save anything)
    try:
        app.kill()
    except Exception:
        pass

    return result


if __name__ == '__main__':
    print('Running example: compute 1+2 via Calculator and paste into Notepad')
    val = calc_and_paste_to_editor('notepad')
    print('Clipboard value read:', val)
