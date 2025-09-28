import os
import json
import threading
import tkinter as tk
from tkinter import ttk, font
from PIL import Image, ImageTk
import cv2
import speech_recognition as sr
from moviepy.editor import VideoFileClip, concatenate_videoclips

class VoiceRecognizer:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()
        self.is_listening = False
        self._stop_listening_fn = None

        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source)

    def start_listening(self, callback):
        def recognize_callback(recognizer, audio):
            try:
                text = recognizer.recognize_google(audio)
                callback(text.lower())
            except sr.UnknownValueError:
                callback("")
            except sr.RequestError as e:
                callback(f"Error: {str(e)}")
        
        if not self.is_listening:
            self._stop_listening_fn = self.recognizer.listen_in_background(
                self.microphone, 
                recognize_callback,
                phrase_time_limit=5
            )
            self.is_listening = True

    def stop_microphone_listening(self):
        if self.is_listening and self._stop_listening_fn:
            self._stop_listening_fn(wait_for_stop=False)
            self.is_listening = False

class SignLanguageApp:
    def __init__(self, root):
        self.root = root
        self.root.title("SignChat")
        self.root.geometry("1200x800")
        self.root.configure(bg='#f0f2f5')
        
        self.voice_recognizer = VoiceRecognizer()
        self.is_listening = False
        
        self.create_ui()
        self.sign_dict = self.load_wlasl_dictionary()
        self.current_video_paths = []
        self.current_video_index = 0
        self.video_running = False
        self.cap = None
        
        self.add_message("Hello! I'm SignChat. Type or say something and I'll translate it to sign language.", False)

    def create_ui(self):
        self.title_bar = tk.Frame(self.root, bg="#0084ff", height=40)
        self.title_bar.pack(fill=tk.X)

        self.title_label = tk.Label(
            self.title_bar, text="SignChat", font=("Segoe UI", 12, "bold"),
            bg="#0084ff", fg="white"
        )
        self.title_label.pack(side=tk.LEFT, padx=10)

        self.close_btn = tk.Button(
            self.title_bar, text="✕", font=("Segoe UI", 12),
            bg="#0084ff", fg="white", bd=0, command=self.root.destroy
        )
        self.close_btn.pack(side=tk.RIGHT, padx=10)

        self.main_container = tk.Frame(self.root, bg="#f0f2f5")
        self.main_container.pack(fill=tk.BOTH, expand=True)

        self.sidebar = tk.Frame(self.main_container, width=250, bg="#2c3e50")
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)

        self.logo_frame = tk.Frame(self.sidebar, bg="#2c3e50", pady=20)
        self.logo_frame.pack(fill=tk.X)

        self.logo_label = tk.Label(
            self.logo_frame, text="SignChat",
            font=("Segoe UI", 18, "bold"), bg="#2c3e50", fg="white"
        )
        self.logo_label.pack()

        nav_buttons = [
            ("💬 New Chat", "#3498db"),
            ("📅 History", "#2c3e50"),
            ("⚙ Settings", "#2c3e50"),
            ("ℹ About", "#2c3e50")
        ]

        for text, color in nav_buttons:
            btn = tk.Button(
                self.sidebar, text=text, font=("Segoe UI", 12),
                bg=color, fg="white", bd=0,
                anchor=tk.W, padx=20, pady=10, width=15
            )
            btn.pack(fill=tk.X, pady=2)

        self.chat_container = tk.Frame(self.main_container, bg="#f0f2f5")
        self.chat_container.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.chat_header = tk.Frame(self.chat_container, bg="#f0f2f5", height=60)
        self.chat_header.pack(fill=tk.X)

        self.chat_title = tk.Label(
            self.chat_header, text="Sign Language Chat",
            font=("Segoe UI", 14, "bold"), bg="#f0f2f5", pady=20
        )
        self.chat_title.pack()

        self.chat_display = tk.Canvas(self.chat_container, bg="#f0f2f5", highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self.chat_container, orient="vertical", command=self.chat_display.yview)
        self.chat_frame = tk.Frame(self.chat_display, bg="#f0f2f5")

        self.chat_display.configure(yscrollcommand=self.scrollbar.set)
        self.chat_display.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.chat_display.create_window((0, 0), window=self.chat_frame, anchor="nw")

        def _on_mousewheel(event):
            self.chat_display.yview_scroll(int(-1*(event.delta/120)), "units")

        self.chat_display.bind_all("<MouseWheel>", _on_mousewheel)
        self.chat_frame.bind("<Configure>", lambda e: self.chat_display.configure(scrollregion=self.chat_display.bbox("all")))

        self.video_frame = tk.Frame(self.chat_container, bg="#f0f2f5", height=300)
        self.video_frame.pack(fill=tk.X, side=tk.BOTTOM)

        self.video_label = tk.Label(self.video_frame, bg="#000000")
        self.video_label.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.input_frame = tk.Frame(self.chat_container, bg="#f0f2f5", height=80)
        self.input_frame.pack(fill=tk.X, side=tk.BOTTOM)

        self.input_var = tk.StringVar()
        self.entry = tk.Entry(
            self.input_frame, textvariable=self.input_var,
            font=("Segoe UI", 12), bg="white", fg="black",
            relief=tk.FLAT, bd=2,
            highlightbackground="#dddfe2", highlightthickness=1,
            highlightcolor="#0084ff"
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10, pady=10, ipady=8)
        self.entry.bind("<Return>", lambda e: self.send_text())

        self.send_btn = tk.Button(
            self.input_frame, text="Send",
            font=("Segoe UI", 12, "bold"), bg="#0084ff", fg="white",
            bd=0, padx=20, command=self.send_text
        )
        self.send_btn.pack(side=tk.RIGHT, padx=10, pady=10, ipady=5)

        self.mic_btn = tk.Button(
            self.input_frame, text="🎤",
            font=("Segoe UI", 12), bg="#e4e6eb", fg="black",
            bd=0, padx=15, command=self.toggle_microphone
        )
        self.mic_btn.pack(side=tk.RIGHT, padx=5, pady=10, ipady=5)

        self.status_label = tk.Label(
            self.input_frame, text="",
            font=("Segoe UI", 10), fg="#666666", bg="#f0f2f5"
        )
        self.status_label.pack(side=tk.LEFT, padx=5)

    def load_wlasl_dictionary(self, json_path="WLASL_v0.3.json", video_dir="wlasl_videos"):
        with open(json_path, "r") as f:
            data = json.load(f)

        word_to_video = {}
        for entry in data:
            word = entry['gloss'].lower()
            instances = entry.get('instances', [])
            for inst in instances:
                video_filename = inst.get('video_id', '') + '.mp4'
                full_path = os.path.join(video_dir, video_filename)
                if os.path.exists(full_path):
                    word_to_video[word] = full_path
                    break
        return word_to_video

    def add_message(self, message, is_user=True):
        msg = ChatMessage(self.chat_frame, message, is_user)
        msg.pack(fill=tk.X, padx=5, pady=2)
        self.chat_display.yview_moveto(1.0)

    def send_text(self):
        text = self.input_var.get().strip()
        if text:
            self.add_message(text, True)
            self.input_var.set("")
            threading.Thread(target=self.process_text, args=(text,), daemon=True).start()

    def toggle_microphone(self):
        if self.is_listening:
            self.stop_microphone()
        else:
            self.start_microphone()
    
    def start_microphone(self):
        self.is_listening = True
        self.mic_btn.config(bg="#0084ff", fg="white", text="🎤 Listening...")
        self.status_label.config(text="Listening... Speak now")
        self.voice_recognizer.start_listening(self.handle_speech_result)
    
    def stop_microphone(self):
        self.is_listening = False
        self.mic_btn.config(bg="#e4e6eb", fg="black", text="🎤")
        self.status_label.config(text="")
        self.voice_recognizer.stop_microphone_listening()
    
    def handle_speech_result(self, text):
        if text and not text.startswith("Error:"):
            self.add_message(text, True)
            self.process_text(text)
            self.stop_microphone()
        elif text.startswith("Error:"):
            self.status_label.config(text=text)
            self.root.after(3000, lambda: self.status_label.config(text=""))
            self.stop_microphone()
    
    def process_text(self, text):
        self.add_message("Translating to sign language...", False)
        self.current_video_paths = get_video_paths_from_text(text, self.sign_dict)
        if self.current_video_paths:
            self.current_video_index = 0
            self.play_next_video()
        else:
            self.add_message("Sorry, I couldn't find signs for those words.", False)

    def play_next_video(self):
        if self.current_video_index < len(self.current_video_paths):
            if self.cap is not None:
                self.cap.release()
            video_path = self.current_video_paths[self.current_video_index]
            self.cap = cv2.VideoCapture(video_path)
            self.video_running = True
            self.update_video_frame()
        else:
            self.video_running = False

    def update_video_frame(self):
        if self.video_running and self.cap is not None:
            ret, frame = self.cap.read()
            if ret:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                frame = cv2.resize(frame, (640, 360))
                img = Image.fromarray(frame)
                imgtk = ImageTk.PhotoImage(image=img)
                self.video_label.imgtk = imgtk
                self.video_label.configure(image=imgtk)
                self.root.after(30, self.update_video_frame)
            else:
                self.current_video_index += 1
                self.play_next_video()

class ChatMessage(tk.Frame):
    def __init__(self, master, message, is_user=True, *args, **kwargs):
        super().__init__(master, *args, **kwargs)
        self.config(bg="#f0f2f5")

        self.bubble = tk.Frame(self, bg="#0084ff" if is_user else "#e4e6eb", padx=12, pady=8)
        self.bubble.pack(side=tk.RIGHT if is_user else tk.LEFT, padx=(10 if is_user else 50, 50 if is_user else 10), pady=5)

        self.message_label = tk.Label(
            self.bubble, text=message,
            font=("Segoe UI", 11), wraplength=300,
            justify=tk.LEFT,
            bg="#0084ff" if is_user else "#e4e6eb",
            fg="white" if is_user else "black"
        )
        self.message_label.pack()

def get_video_paths_from_text(text, sign_dict):
    return [sign_dict[word] for word in text.split() if word in sign_dict]

if __name__ == "__main__":
    root = tk.Tk()
    app = SignLanguageApp(root)
    root.mainloop()