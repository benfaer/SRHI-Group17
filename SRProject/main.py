import os
import sys
import pyttsx3
import speech_recognition as sr
from dotenv import load_dotenv
from google import genai
from google.genai import types

# --- NEW: Code to Silence ALSA Errors ---
from ctypes import *
from contextlib import contextmanager

ERROR_HANDLER_FUNC = CFUNCTYPE(None, c_char_p, c_int, c_char_p, c_int, c_char_p)
def py_error_handler(filename, line, function, err, fmt):
    pass
c_error_handler = ERROR_HANDLER_FUNC(py_error_handler)

@contextmanager
def no_alsa_noise():
    try:
        asound = cdll.LoadLibrary('libasound.so.2')
        asound.snd_lib_error_set_handler(c_error_handler)
        yield
        asound.snd_lib_error_set_handler(None)
    except:
        yield # Fallback if ALSA lib not found
# ----------------------------------------

# --- Import API ---
try:
    from elmo.ElmoV2API import ElmoV2API
except ImportError:
    ElmoV2API = None

# --- CONFIGURATION ---
BOT_MODEL = "gemini-2.0-flash" 
FILES = {"initial": "giraffe.txt", "switch": "octopus.txt"}
MAX_TURNS = 10
SWITCH_TURN = 5

class GameController:
    def __init__(self):
        load_dotenv()
        self.robot_ip = os.getenv("ROBOT_IP", "127.0.0.1")
        self.robot = self._connect_local_elmo()
        
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            sys.exit("❌ ERROR: Missing GEMINI_API_KEY")
        self.client = genai.Client(api_key=self.api_key)
        
        self.engine = pyttsx3.init()
        self.engine.setProperty('rate', 150)
        
        self.base_dir = os.path.dirname(__file__)
        self.giraffe_info = self._read_file(FILES["initial"])
        self.octopus_info = self._read_file(FILES["switch"])
        self.chat_session = self._initialize_chat()
        
        # --- SETUP MIC QUIETLY ---
        self.recognizer = sr.Recognizer()
        print("🔌 Initializing Microphone...")
        
        with no_alsa_noise():
            # If default doesn't work, try device_index=0 or device_index=1
            self.mic = sr.Microphone() 

    def _connect_local_elmo(self):
        if not ElmoV2API: return None
        try:
            return ElmoV2API(self.robot_ip, debug=False)
        except: return None

    def _read_file(self, filename):
        path = os.path.join(self.base_dir, 'data', filename)
        try:
            with open(path, 'r', encoding='utf-8') as f: return f.read()
        except: return "No info."

    def robot_act(self, text):
        print(f"\033[96m🤖 Elmo: {text}\033[0m")
        try:
            self.engine.say(text)
            self.engine.runAndWait()
        except: pass

        if self.robot:
            try:
                self.robot.set_screen(text=text)
                if "Yes" in text: self.robot.update_leds([0, 255, 0])
                elif "No" in text: self.robot.update_leds([255, 0, 0])
                else: self.robot.update_leds([255, 255, 0])
            except: pass

    def listen_live(self):
        print("\033[93m🎤 Listening... (Speak now)\033[0m")
        
        try:
            # Silence the noise during the "Listen" phase too
            with no_alsa_noise():
                with self.mic as source:
                    self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                    audio = self.recognizer.listen(source, timeout=5, phrase_time_limit=5)
            
            # Process (this prints to console)
            text = self.recognizer.recognize_google(audio)
            print(f"\033[92m👤 You: {text}\033[0m")
            return text
                
        except sr.WaitTimeoutError:
            print("... (Silence)")
            return None
        except sr.UnknownValueError:
            print("🤷 Heard sound, but no words.")
            return None
        except Exception as e:
            print(f"⚠️ Mic Error: {e}")
            return None

    def _initialize_chat(self):
        sys_instr = f"Answer ONLY Yes/No. Current Animal: GIRAFFE. Info: {self.giraffe_info}"
        return self.client.chats.create(
            model=BOT_MODEL, 
            config=types.GenerateContentConfig(system_instruction=sys_instr)
        )

    def run(self):
        print("\n=== Elmo Game Started ===")
        self.robot_act("I am ready.")
        
        turn = 0
        while turn < MAX_TURNS:
            user_input = self.listen_live()
            
            if not user_input: continue

            if user_input.lower() in ["exit", "quit"]:
                self.robot_act("Goodbye")
                break

            if turn == SWITCH_TURN:
                 self.chat_session.send_message(f"SYSTEM OVERRIDE: New Animal OCTOPUS. Info: {self.octopus_info}")
            
            response = self.chat_session.send_message(user_input)
            self.robot_act(response.text)
            turn += 1

if __name__ == "__main__":
    GameController().run()