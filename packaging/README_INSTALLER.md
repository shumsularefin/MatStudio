# MatScreen Studio — Windows Installer Build Guide

This directory contains the Inno Setup 6 script (`matscreen_studio.iss`) to package `dist/MatScreen Studio/` into a single Windows installer (`dist/MatScreenStudio-Setup-1.0.0.exe`).

## Prerequisites

1. **Python environment** with GUI build dependencies (`pyinstaller`, `pywebview`, `psutil`):
   ```powershell
   pip install -r requirements-gui.txt pyinstaller
   ```
2. **Inno Setup 6** (provides `iscc.exe`):
   - Install from https://jrsoftware.org/isinfo.php (or `winget install JRSoftware.InnoSetup`).
   - Ensure `iscc` is on `PATH` (default: `C:\Program Files (x86)\Inno Setup 6\ISCC.exe`).

## Build Steps

From the repository root:

1. **Build the PyInstaller bundle** (`dist/MatScreen Studio/`):
   ```powershell
   python build_exe.py
   ```
2. **Compile the Windows installer**:
   ```powershell
   iscc packaging/matscreen_studio.iss
   ```
   Output: `dist/MatScreenStudio-Setup-1.0.0.exe`

   To override the version at compile time:
   ```powershell
   iscc /DMyAppVersion=1.0.1 packaging/matscreen_studio.iss
   ```

## What the Installer Does

- Installs `dist/MatScreen Studio/*` to `{autopf}\MatScreen Studio` (per-user by default; supports admin install).
- Creates Start Menu shortcuts (app, `Setup ML Engine (CPU)`, uninstaller) and an optional Desktop shortcut using `assets/matscreen.ico`.
- Offers an optional post-install task to run `_internal/engine_src/setup_engine.ps1` (creates `%USERPROFILE%\mlip-env` with PyTorch, MACE, and the Lite band-gap model).
- Registers a clean uninstaller in Windows Apps & Features.
