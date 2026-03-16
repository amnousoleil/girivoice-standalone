"""
GiriVoiceTyper — Standalone Windows app
Tray icon + global hotkey + Vosk STT + text injection
"""
import sys
import os

# Fix Vosk DLL path quand packagé avec PyInstaller
if getattr(sys, 'frozen', False):
    vosk_path = os.path.join(sys._MEIPASS, 'vosk')
    if os.path.exists(vosk_path):
        os.add_dll_directory(vosk_path)

import threading
import queue
import json
import time
import tkinter as tk
from tkinter import ttk
import pyperclip
import pyautogui
import sounddevice as sd
import numpy as np
from vosk import Model, KaldiRecognizer
import keyboard  # pip install keyboard
from pystray import Icon, Menu, MenuItem  # pip install pystray
from PIL import Image, ImageDraw  # pip install pillow

# ── Config ──────────────────────────────────────────────────────────────────
APP_NAME = "GiriVoiceTyper"
HOTKEY = "ctrl+alt+space"
SAMPLE_RATE = 16000
MODELS_DIR = os.path.join(os.path.expanduser("~"), ".girivoice", "models")

# ── State ────────────────────────────────────────────────────────────────────
is_listening = False
recognizer = None
model = None
audio_queue = queue.Queue()
tray_icon = None
status_label = None

# ── Model loading ────────────────────────────────────────────────────────────
def get_model_path():
    # Check bundled models (PyInstaller)
    if getattr(sys, 'frozen', False):
        bundle_dir = sys._MEIPASS
        model_path = os.path.join(bundle_dir, "models", "vosk-model-small-fr-0.22")
        if os.path.exists(model_path):
            return model_path
    # Check user models dir
    model_path = os.path.join(MODELS_DIR, "vosk-model-small-fr-0.22")
    if os.path.exists(model_path):
        return model_path
    return None

def load_model():
    global model, recognizer
    path = get_model_path()
    if not path:
        print(f"[ERROR] Vosk model not found. Please download it to {MODELS_DIR}")
        return False
    print(f"[Model] Loading from {path}")
    model = Model(path)
    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    print("[Model] Loaded OK")
    return True

# ── Audio ────────────────────────────────────────────────────────────────────
def audio_callback(indata, frames, time_info, status):
    if is_listening:
        audio_queue.put(bytes(indata))

def inject_text(text):
    if not text.strip():
        return
    old = pyperclip.paste()
    pyperclip.copy(text + " ")
    pyautogui.hotkey('ctrl', 'v')
    time.sleep(0.05)
    pyperclip.copy(old)

def stt_loop():
    global is_listening, recognizer
    with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=8000,
                           dtype='int16', channels=1,
                           callback=audio_callback):
        print("[STT] Audio stream started")
        while is_listening:
            try:
                data = audio_queue.get(timeout=0.5)
                if recognizer.AcceptWaveform(data):
                    result = json.loads(recognizer.Result())
                    text = result.get('text', '').strip()
                    if text:
                        print(f"[STT] Final: {text}")
                        inject_text(text)
                        update_status(f"✓ {text[:40]}")
                else:
                    partial = json.loads(recognizer.PartialResult())
                    p = partial.get('partial', '')
                    if p:
                        update_status(f"… {p[:40]}")
            except queue.Empty:
                continue
            except Exception as e:
                print(f"[STT] Error: {e}")
                break
    print("[STT] Loop ended")

def toggle_dictation():
    global is_listening
    if is_listening:
        stop_dictation()
    else:
        start_dictation()

def start_dictation():
    global is_listening
    if is_listening:
        return
    if not model:
        if not load_model():
            return
    is_listening = True
    update_status("🎤 En écoute…")
    update_tray_icon(listening=True)
    t = threading.Thread(target=stt_loop, daemon=True)
    t.start()

def stop_dictation():
    global is_listening
    is_listening = False
    update_status("⏹ Arrêté")
    update_tray_icon(listening=False)

# ── Tray icon ─────────────────────────────────────────────────────────────────
def create_icon_image(listening=False):
    img = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    color = (255, 59, 48, 255) if listening else (100, 100, 100, 255)
    draw.ellipse([4, 4, 60, 60], fill=color)
    draw.ellipse([20, 12, 44, 44], fill=(255, 255, 255, 255))
    draw.rectangle([28, 44, 36, 54], fill=(255, 255, 255, 255))
    draw.rectangle([20, 52, 44, 56], fill=(255, 255, 255, 255))
    return img

def update_tray_icon(listening=False):
    global tray_icon
    if tray_icon:
        tray_icon.icon = create_icon_image(listening)
        tray_icon.title = f"{APP_NAME} — {'🎤 En écoute' if listening else 'Inactif'}"

def update_status(text):
    global status_label
    if status_label:
        try:
            status_label.config(text=text)
        except:
            pass

def quit_app(icon, item):
    global is_listening
    is_listening = False
    icon.stop()
    os._exit(0)

def show_window(icon, item):
    create_window()

def create_tray():
    global tray_icon
    menu = Menu(
        MenuItem(f'🎤 Dicter (Ctrl+Alt+Space)', lambda i, it: toggle_dictation()),
        MenuItem('⚙ Ouvrir', show_window),
        MenuItem('❌ Quitter', quit_app),
    )
    tray_icon = Icon(APP_NAME, create_icon_image(False), APP_NAME, menu)
    tray_icon.run()

# ── GUI Window ────────────────────────────────────────────────────────────────
def create_window():
    global status_label
    win = tk.Toplevel() if tk._default_root else tk.Tk()
    win.title(APP_NAME)
    win.geometry("320x200")
    win.configure(bg='#0f0f0f')
    win.resizable(False, False)

    tk.Label(win, text="GiriVoiceTyper", font=('Segoe UI', 16, 'bold'),
             bg='#0f0f0f', fg='#f0f0f0').pack(pady=(20, 5))

    status_label = tk.Label(win, text="Prêt — Ctrl+Alt+Space pour dicter",
                             font=('Segoe UI', 10), bg='#0f0f0f', fg='#888')
    status_label.pack(pady=5)

    btn = tk.Button(win, text="🎤  DICTER",
                    font=('Segoe UI', 12, 'bold'),
                    bg='#ff3b30', fg='white',
                    relief='flat', padx=20, pady=10,
                    command=toggle_dictation)
    btn.pack(pady=15)

    tk.Label(win, text="Raccourci : Ctrl+Alt+Space",
             font=('Segoe UI', 9), bg='#0f0f0f', fg='#555').pack()

    win.mainloop()

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    # Register global hotkey
    keyboard.add_hotkey(HOTKEY, toggle_dictation)
    print(f"[Hotkey] Registered: {HOTKEY}")

    # Load model in background
    threading.Thread(target=load_model, daemon=True).start()

    # Start tray (blocking)
    create_tray()

if __name__ == '__main__':
    main()
