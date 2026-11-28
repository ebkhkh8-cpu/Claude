"""Маленький помощник на экране (отвечает Claude). Нужны: Python 3, Pillow, ключ API."""
import base64, io, json, os, subprocess, sys, threading, urllib.error, urllib.request
import tkinter as tk
from tkinter import messagebox, simpledialog

MODEL = "claude-haiku-5-5"
SYSTEM = "Ты Claude, дружелюбный помощник в маленьком окне на экране. Отвечай по-русски, коротко и понятно."

history = []   # только текст: старые снимки экрана заново не отправляются
busy = False


def ask_api(messages):
    body = json.dumps({"model": MODEL, "max_tokens": 2000,
                       "system": SYSTEM, "messages": messages}).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=body,
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.load(r)
    return "".join(b.get("text", "") for b in data["content"] if b["type"] == "text")


def grab_screen():
    from PIL import ImageGrab
    root.withdraw()            # прячем окна, чтобы они не мешали на снимке
    chat.withdraw()
    root.update()
    root.after(300)
    try:
        img = ImageGrab.grab().convert("RGB")
    finally:
        root.deiconify()
        chat.deiconify()
    img.thumbnail((1568, 1568))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def say(text):
    if not voice.get() or sys.platform != "win32":
        return
    script = ("[Console]::InputEncoding=[Text.Encoding]::UTF8;"
              "Add-Type -AssemblyName System.Speech;"
              "(New-Object System.Speech.Synthesis.SpeechSynthesizer)"
              ".Speak([Console]::In.ReadToEnd())")
    p = subprocess.Popen(["powershell", "-NoProfile", "-Command", script],
                         stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    p.stdin.write(text.encode("utf-8"))
    p.stdin.close()


def log(who, text):
    box.config(state="normal")
    box.insert("end", f"{who}: {text}\n\n")
    box.config(state="disabled")
    box.see("end")


def send(with_screen=False):
    global busy
    if busy:
        return
    text = entry.get().strip()
    if not text:
        if not with_screen:
            return
        text = "Что у меня на экране? Чем можешь помочь?"
    content = text
    if with_screen:
        try:
            image = grab_screen()
        except Exception as e:
            log("Ошибка", f"не получилось снять экран: {e}")
            return
        content = [{"type": "image", "source": {"type": "base64",
                    "media_type": "image/jpeg", "data": image}},
                   {"type": "text", "text": text}]
    entry.delete(0, "end")
    log("Ты", text + (" [+ снимок экрана]" if with_screen else ""))
    messages = history[-20:] + [{"role": "user", "content": content}]
    busy = True
    status.config(text="Думаю...")
    result = {}

    def work():
        try:
            result["ok"] = ask_api(messages)
        except urllib.error.HTTPError as e:
            result["err"] = f"{e.code}: {e.read().decode(errors='replace')[:300]}"
        except Exception as e:
            result["err"] = str(e)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()

    def check():                # окно меняем только из главного потока
        global busy
        if thread.is_alive():
            root.after(100, check)
            return
        busy = False
        status.config(text="")
        if "err" in result:
            log("Ошибка", result["err"])
        else:
            answer = result["ok"] or "(пустой ответ)"
            history.extend([{"role": "user", "content": text},
                            {"role": "assistant", "content": answer}])
            log("Claude", answer)
            say(answer)

    check()


def press(e):
    drag.update(x=e.x, y=e.y, moved=False)


def move(e):
    if abs(e.x - drag["x"]) + abs(e.y - drag["y"]) > 4 or drag["moved"]:
        drag["moved"] = True
        root.geometry(f"+{e.x_root - drag['x']}+{e.y_root - drag['y']}")


def release(_):
    if not drag["moved"]:
        if chat.state() == "withdrawn":
            chat.deiconify()
            entry.focus_set()
        else:
            chat.withdraw()


def blink(closed=False):
    for eye in eyes:
        pet.coords(eye, *(eye_boxes[eye] if not closed else
                          (eye_boxes[eye][0], 47, eye_boxes[eye][2], 50)))
    root.after(150 if closed else 3000, blink, not closed)


root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
root.geometry(f"100x100+{root.winfo_screenwidth() - 160}+{root.winfo_screenheight() - 200}")

pet = tk.Canvas(root, width=100, height=100, bg="#1f2433", highlightthickness=0, cursor="hand2")
pet.pack()
pet.create_line(50, 24, 50, 10, fill="#7ee0c3", width=3)
pet.create_oval(45, 4, 55, 14, fill="#ffd866", outline="")
pet.create_oval(14, 22, 86, 90, fill="#7ee0c3", outline="")
eye_boxes = {}
eyes = []
for coords in ((32, 40, 43, 56), (57, 40, 68, 56)):
    eye = pet.create_oval(*coords, fill="#1f2433", outline="")
    eyes.append(eye)
    eye_boxes[eye] = coords
pet.create_arc(38, 54, 62, 74, start=200, extent=140, style="arc", width=3, outline="#1f2433")
drag = {"x": 0, "y": 0, "moved": False}
pet.bind("<ButtonPress-1>", press)
pet.bind("<B1-Motion>", move)
pet.bind("<ButtonRelease-1>", release)

chat = tk.Toplevel(root)
chat.title("Чат с Claude")
chat.geometry("420x480")
chat.attributes("-topmost", True)
chat.protocol("WM_DELETE_WINDOW", chat.withdraw)
voice = tk.BooleanVar(value=False)

# нижние элементы размещаем первыми, чтобы они не пропадали при уменьшении окна
bar = tk.Frame(chat)
bar.pack(side="bottom", fill="x", padx=8, pady=(0, 8))
tk.Button(bar, text="Отправить", command=send).pack(side="left")
tk.Button(bar, text="Показать экран", command=lambda: send(True)).pack(side="left", padx=6)
tk.Checkbutton(bar, text="Голос", variable=voice).pack(side="left")
tk.Button(bar, text="Выход", command=root.destroy).pack(side="right")
entry = tk.Entry(chat, font=("Segoe UI", 11))
entry.pack(side="bottom", fill="x", padx=8, pady=6)
entry.bind("<Return>", lambda e: send())
status = tk.Label(chat, text="", anchor="w")
status.pack(side="bottom", fill="x", padx=8)
box = tk.Text(chat, wrap="word", state="disabled", font=("Segoe UI", 10))
box.pack(fill="both", expand=True, padx=8, pady=(8, 0))
pet.bind("<Button-3>", lambda e: root.destroy())

api_key = os.environ.get("ANTHROPIC_API_KEY") or simpledialog.askstring(
    "Ключ API", "Вставь ключ Anthropic API:", show="*", parent=chat)
if not api_key:
    messagebox.showinfo("Нет ключа", "Без ключа API помощник не сможет отвечать.")
    sys.exit()
api_key = api_key.strip()

log("Claude", "Привет! Напиши мне или нажми «Показать экран».")
blink()
root.mainloop()
