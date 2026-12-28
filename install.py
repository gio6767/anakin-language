"""Installs ANAKIN for the current Windows user. No administrator rights needed.

    python install.py              install, or update
    python install.py --uninstall  remove (your programs are kept)
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
APP_FILES = (
    "main.py", "tokens.py", "lexer.py", "parser.py", "interpreter.py", "errors.py",
    "runner.py", "widgets.py", "studio.py", "editor.py", "cradle.py", "hologram.py",
    "settings.py", "library.py", "values.py", "objects.py", "graphics.py", "web.py", "install.py", "README.md",
)
APP_FOLDERS = ("assets", "examples")
FILE_TYPE = "ANAKIN.File"
CLASSES = r"Software\Classes"

SHORTCUTS = r"""
$shell = New-Object -ComObject WScript.Shell
foreach ($place in 'Desktop', 'Programs') {
    $link = Join-Path ([Environment]::GetFolderPath($place)) 'ANAKIN Studio.lnk'
    if ($env:ANAKIN_REMOVE) { Remove-Item $link -ErrorAction SilentlyContinue; continue }
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $env:ANAKIN_PYTHONW
    $shortcut.Arguments = '"' + $env:ANAKIN_HOME + '\studio.py"'
    $shortcut.WorkingDirectory = $env:ANAKIN_WORK
    $shortcut.IconLocation = $env:ANAKIN_HOME + '\assets\anakin.ico'
    $shortcut.Description = 'ANAKIN Studio'
    $shortcut.Save()
}
"""


def app_folder() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / "ANAKIN"


def programs_folder() -> Path:
    return Path.home() / "Documents" / "ANAKIN"


def copy_files(target: Path, work: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    if target.resolve() != SOURCE:
        for name in APP_FILES:
            shutil.copy2(SOURCE / name, target / name)
        for name in APP_FOLDERS:
            shutil.copytree(SOURCE / name, target / name, dirs_exist_ok=True)
    # Examples go where Studio opens, without replacing anything you changed.
    for example in (SOURCE / "examples").glob("*.ani"):
        if not (work / example.name).exists():
            shutil.copy2(example, work / example.name)


def write_command(target: Path, python: Path) -> None:
    """The 'anakin' terminal command. It lives alone in bin, which goes on PATH."""
    (target / "bin").mkdir(exist_ok=True)
    (target / "bin" / "anakin.cmd").write_text(
        f'@"{python}" "%~dp0..\\main.py" %*\n', encoding="utf-8")


def edit_path(current: str, folder: str, add: bool) -> str:
    """Add or remove one folder, leaving every other PATH entry as it was."""
    parts = [p for p in current.split(";") if p and p.lower() != folder.lower()]
    if add:
        parts.append(folder)
    return ";".join(parts)


def update_user_path(folder: str, add: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ
        winreg.SetValueEx(key, "Path", 0, kind, edit_path(current, folder, add))


def register_file_type(target: Path, pythonw: Path) -> None:
    """Make double-clicking a .ani file open it in Studio."""
    import winreg

    values = {
        ".ani": FILE_TYPE,
        FILE_TYPE: "ANAKIN program",
        rf"{FILE_TYPE}\DefaultIcon": str(target / "assets" / "anakin.ico"),
        rf"{FILE_TYPE}\shell\open\command": f'"{pythonw}" "{target / "studio.py"}" "%1"',
    }
    for subkey, value in values.items():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{CLASSES}\{subkey}") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, value)


def unregister_file_type() -> None:
    import winreg

    def delete(subkey: str) -> None:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"{CLASSES}\{subkey}")
        except OSError:
            pass  # not there, or something else added to it

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{CLASSES}\.ani") as key:
            ours = winreg.QueryValueEx(key, "")[0] == FILE_TYPE
    except OSError:
        ours = False
    if ours:
        delete(".ani")
    for part in (r"\shell\open\command", r"\shell\open", r"\shell", r"\DefaultIcon", ""):
        delete(FILE_TYPE + part)


def shortcuts(**variables: str) -> None:
    # Paths travel as environment variables, so spaces and quotes are safe.
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", SHORTCUTS],
        env={**os.environ, **variables}, check=True,
    )


def refresh_windows() -> None:
    """Tell Explorer that PATH, file types and icons changed."""
    import ctypes

    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 2, 5000, None)


def install() -> None:
    target, work = app_folder(), programs_folder()
    python = Path(sys.executable).with_name("python.exe")
    pythonw = python.with_name("pythonw.exe")
    if not pythonw.exists():
        raise SystemExit(f"Cannot find {pythonw}. Install Python from python.org.")
    try:
        import tkinter  # noqa: F401  (Studio needs it)
    except ImportError:
        raise SystemExit("Tkinter is missing. Reinstall Python with 'tcl/tk' ticked.")

    copy_files(target, work)
    write_command(target, python)
    shortcuts(ANAKIN_HOME=str(target), ANAKIN_WORK=str(work), ANAKIN_PYTHONW=str(pythonw))
    register_file_type(target, pythonw)
    update_user_path(str(target / "bin"), add=True)
    refresh_windows()
    print("ANAKIN is installed.")
    print("  Open 'ANAKIN Studio' from your desktop or the Start menu.")
    print(f"  Your programs: {work}")
    print("  In a NEW terminal you can also type: anakin file.ani")


def uninstall() -> None:
    shortcuts(ANAKIN_REMOVE="1")
    unregister_file_type()
    update_user_path(str(app_folder() / "bin"), add=False)
    shutil.rmtree(app_folder(), ignore_errors=True)
    refresh_windows()
    print(f"ANAKIN is removed. Your programs are still in {programs_folder()}")


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("This installer is for Windows. Run 'python studio.py' instead.")
    uninstall() if "--uninstall" in sys.argv else install()
