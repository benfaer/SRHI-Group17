import os
import wave
import contextlib
import sys
import cv2
import time
import random
import argparse
import threading
import datetime
import speech_recognition as sr
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()
# --- Silence ALSA Errors ---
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
        yield 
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
        # --- PARSE ARGUMENTS ---
        self.mode = self._parse_arguments()
        print(f"🎮 Game Mode: {self.mode.upper()}")

        load_dotenv()
        self.robot_ip = "192.168.0.107"
        self.robot = self._connect_local_elmo()
        
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            sys.exit("❌ ERROR: Missing GEMINI_API_KEY")
        self.client = genai.Client(api_key=self.api_key)
        
        self.base_dir = os.path.dirname(__file__)
        self.giraffe_info = self._read_file(FILES["initial"])
        self.octopus_info = self._read_file(FILES["switch"])
        self.chat_session = self._initialize_chat()

        # --- LOGGING SETUP ---
        self.log_filepath = self._setup_log_file()
        print(f"📝 Logging to: {self.log_filepath}")

        
        self.recognizer = sr.Recognizer()
        self.recognizer.pause_threshold = 2.0  # Wait 2 seconds of silence before stopping
        print("🔌 Initializing Microphone...")
        
        with no_alsa_noise():
            self.mic = sr.Microphone() 

        with self.mic as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1.0) 
        self.recognizer.dynamic_energy_threshold = False

    def _parse_arguments(self):
        """Handles the --solo and --group flags"""
        parser = argparse.ArgumentParser(description="Elmo Game Controller")
        group = parser.add_mutually_exclusive_group()
        group.add_argument('--solo', action='store_const', dest='mode', const='solo', help="Run in solo mode (Default)")
        group.add_argument('--group', action='store_const', dest='mode', const='group', help="Run in group mode")
        parser.set_defaults(mode='solo')
        args = parser.parse_args()
        return args.mode

    def _setup_log_file(self):
        """Creates the log directory and determines the next file number."""
        log_dir = os.path.join(self.base_dir, "logs", self.mode)
        
        # Ensure directory exists
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)

        # Find the next available number i
        max_i = 0
        existing_files = [f for f in os.listdir(log_dir) if f.startswith(f"game_{self.mode}_") and f.endswith(".txt")]
        
        for f in existing_files:
            try:
                # Extract number from game_{mode}_{i}.txt
                parts = f.replace(".txt", "").split("_")
                num = int(parts[-1])
                if num > max_i:
                    max_i = num
            except ValueError:
                continue
        
        next_i = max_i + 1
        filepath = os.path.join(log_dir, f"game_{self.mode}_{next_i}.txt")
        
        # Initialize file with header
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"GAME LOG - MODE: {self.mode.upper()}\n")
            f.write(f"Date: {datetime.datetime.now()}\n")
            f.write("--------------------------------------------------\n")
            
        return filepath

    def _log(self, message):
        """Appends a message to the current log file."""
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        with open(self.log_filepath, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {message}\n")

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
    
    def _perform_head_movement(self, stop_event):
        """Oscillates head between left and right until stopped."""
        try:
            while not stop_event.is_set():
                # Pan Left
                self.robot.set_pan(-30) 
                if stop_event.wait(3): break # Wait/Sleep 1.5s, break immediately if stopped
                
                # Pan Right
                self.robot.set_pan(30)
                if stop_event.wait(3): break
        finally:
            # Reset to original position (0)
            self.robot.set_pan(0)

    def _play_sound(self, name):
        """
        Plays an audio file: name.wav and blocks until finished.
        """
        filename = f"{name}.wav" 
        filepath = os.path.join(os.path.dirname(__file__), 'data', 'audio', filename)
        duration = 0

        try:
            # We use contextlib to ensure the file is closed automatically
            with contextlib.closing(wave.open(filepath, 'r')) as f:
                frames = f.getnframes()
                rate = f.getframerate()
                duration = frames / float(rate)
        except Exception as e:
            print(f"⚠️ Could not detect duration for {filename} (Defaulting to 5s): {e}")
            duration = 5.0  # Safe fallback

        if self.mode == 'group':
            stop_event = threading.Event()
            movement_thread = threading.Thread(target=self._perform_head_movement, args=(stop_event,))
            movement_thread.start()
            
            try:
                # Play sound
                print(f"🔊 Playing: {filename} (Duration: {duration:.2f}s)")
                self.robot.play_sound(filename)
                time.sleep(duration + 1.0)
                
            finally:
                stop_event.set()
                movement_thread.join()
        else:
            # Solo mode
            print(f"🔊 Playing: {filename} (Duration: {duration:.2f}s)")
            self.robot.play_sound(filename)
            time.sleep(duration + 1.0)

    def _play_random_sound(self, name, count=3):
        """
        Plays a random audio file: {name}_{1..count}.wav
        """
        idx = random.randint(1, count)
        filename = f"{name}_{idx}.wav" 
        filepath = os.path.join(os.path.dirname(__file__), 'data', 'audio', filename)
        duration = 0

        try:
            # We use contextlib to ensure the file is closed automatically
            with contextlib.closing(wave.open(filepath, 'r')) as f:
                frames = f.getnframes()
                rate = f.getframerate()
                duration = frames / float(rate)
        except Exception as e:
            print(f"⚠️ Could not detect duration for {filename} (Defaulting to 5s): {e}")
            duration = 5.0  # Safe fallback

        if self.mode == 'group':
            stop_event = threading.Event()
            movement_thread = threading.Thread(target=self._perform_head_movement, args=(stop_event,))
            movement_thread.start()
            
            try:
                # Play sound
                print(f"🔊 Playing: {filename} (Duration: {duration:.2f}s)")
                self.robot.play_sound(filename)
                time.sleep(duration + 1.0)
                
            finally:
                stop_event.set()
                movement_thread.join()
        else:
            # Solo mode
            print(f"🔊 Playing: {filename} (Duration: {duration:.2f}s)")
            self.robot.play_sound(filename)
            time.sleep(duration + 1.0)
        
    def _play_video(self, name):
        """
        Plays a video file: name.mp4 and blocks until finished.
        """
        filename = f"{name}.mp4"
        filepath = os.path.join(os.path.dirname(__file__), 'data', 'video', filename)
        duration = 0
        
        try:
            video = cv2.VideoCapture(filepath)
            fps = video.get(cv2.CAP_PROP_FPS)
            frame_count = video.get(cv2.CAP_PROP_FRAME_COUNT)
            duration = frame_count / fps
            video.release() # Release the file handle
        except Exception as e:
            print(f"⚠️ Could not detect duration for {filename} (Defaulting to 10s): {e}")
            duration = 10.0 

        # Play video
        print(f"🎬 Playing: {filename} (Duration: {duration:.2f}s)")
        self.robot.set_screen(video=filename)
        time.sleep(duration + 2.0)  # Extra seconds buffer

    def robot_response(self, text):
        """
        Parses the AI text.
        Returns: True if valid answer (Yes/No), False if IDK.
        """
        print(f"\033[96m🤖 Elmo Response: {text}\033[0m")
        clean_text = text.strip().lower()

        if "yes" in clean_text:
            self._play_random_sound("correct")
            return True
        elif "no" in clean_text:
            self._play_random_sound("wrong")
            return True
        else:
            self._play_random_sound("idk")
            return False # Repeat question

    def listen_live(self):
        print("\033[93m🎤 Listening... (Waiting for valid input)\033[0m")
        
        with self.mic as source:
            

            while True:
                try:
                    with no_alsa_noise():
                        audio = self.recognizer.listen(source, phrase_time_limit=None, timeout=10)

                    print("🔄 Processing...")
                    text = self.recognizer.recognize_google(audio)
                    
                    if not text: # Handle empty returns
                        raise sr.UnknownValueError
                        
                    print(f"\033[92m👤 You: {text}\033[0m")
                    return text

                except sr.WaitTimeoutError:
                    print("⏳ No speech detected. Trying again...")
                    continue 
                except sr.UnknownValueError:
                    print("🤷 Heard sound, but couldn't distinguish words. Trying again...")
                    continue
                except sr.RequestError as e:
                    print(f"⚠️ API Error: {e}")
                    time.sleep(1)
                    continue
                except Exception as e:
                    print(f"⚠️ Error: {e}")
                    continue

    def wait_for_start_command(self):
        print("\033[93m🛑 SYSTEM PAUSED. Say 'Start Game' to begin.\033[0m")
        
        while True:
            user_input = self.listen_live()
            
            # Check if the valid text matches our keyword
            if user_input and "start game" in user_input.lower():
                print("\033[92m✅ Command Recognized: Starting Game...\033[0m")
                self._log("Event: Game Started by User Command")
                self._play_sound("game_started")
                break
            else:
                print(f"❌ heard '{user_input}', but waiting for 'Start Game'...")
                self._log(f"Command heard: {user_input} | Not recognized as start command.")

    def _initialize_chat(self):
        # Strict instruction to ensure responses map to our audio files
        sys_instr = f"""

        You are a factual verification assistant with a constraint-based response system.
        Your task is to answer all following questions about the CURRENT_ANIMAL using only three possible responses: Yes, No, or IDK.

        Response Rules:

        Answer Yes or No only when the question can be definitively answered with one of these two options.
        Answer IDK (I Don't Know) when:
            The question cannot be answered with just "Yes" or "No".
            The question is ambiguous or requires nuance beyond true/false.
        For any question that you might consider relative, respond "Yes" if you consider the question is true when compared with most animals and "No" if you consider the question is false when compared with most animals
        Answer the questions regarding the most common species of the CURRENT_ANIMAL

        CURRENT_ANIMAL: GIRAFFE

        When you receive questions, respond with only: Yes, No, or IDK — nothing else.

        """
        return self.client.chats.create(
            model=BOT_MODEL, 
            config=types.GenerateContentConfig(system_instruction=sys_instr)
        )

    def run(self):
        self.robot.set_pan(0) 
        self.robot.set_screen(image="normal.png")
        print("\n=== Elmo Game Started ===")
        print(f"Info: Game is in '{self.mode}' mode.")

        self._play_sound(f"{self.mode}_greeting")
        self._play_sound(f"explaining_game_1")
        self._play_sound(f"explaining_game_2")
        self.wait_for_start_command()
        
        turn = 0
        RETRY = False
        while turn < MAX_TURNS:
            
            if not RETRY:
                # 1. Wait for player to think (1 minute)
                self._play_sound(f"question_{turn+1}")
                print(f"\n⏳ Turn {turn+1}: Waiting 15 seconds for player to think...")
                self._play_video("timer_15")
                time.sleep(5)  # Extra seconds buffer

                # 2. Play random 'question_i' audio to prompt the user
                self._play_random_sound(f"{self.mode}_question")


            # 3. Listen for the question
            self.robot.set_screen(image="mic.png")
            user_input = self.listen_live()
            self.robot.set_screen(image="normal.png")

            if user_input.lower() in ["exit", "quit"]:
                self._log("Event: Game Exited by User")
                print("Exiting...")
                return

            # --- LOG: QUESTION HEARD ---
            self._log(f"Turn {turn + 1} Question Heard: {user_input}")

            # 4. Handle context switch
            if turn == SWITCH_TURN:
                print("🔄 SWITCHING ANIMAL TO OCTOPUS")
                self._log("Event: ANIMAL SWITCHED TO OCTOPUS") # --- LOG: SWITCH ---
                self.chat_session.send_message(f"SYSTEM OVERRIDE: New CURRENT_ANIMAL: OCTOPUS. Answer the following questions now rearding the new animal. Follow the same response rules as before.")
            
            # AI Response
            response = self.chat_session.send_message(user_input)
            
            # --- LOG: ANSWER GIVEN ---
            self._log(f"Turn {turn + 1} Answer Given: {response.text.strip()}")

            # robot_act returns True if Yes/No, False if IDK
            valid_turn = self.robot_response(response.text)
            
            if valid_turn:
                turn += 1
                RETRY = False
            else:
                # If IDK, we set retry_mode to True.
                # Next loop iteration will SKIP the 60s wait and 'question' audio
                # and go straight to listening.
                RETRY = True
        
        self._play_sound("game_end")
        self._play_video("timer_15")
        time.sleep(2)  # Extra seconds buffer
        self._play_sound(f"{self.mode}_final_guess")

        # 3. Listen for the final guess
        self.robot.set_screen(image="mic.png")
        user_input = self.listen_live()
        self.robot.set_screen(image="normal.png")

        # --- LOG: FINAL GUESS ---
        self._log(f"Final Guess Heard: {user_input}")

        if user_input.lower() in ["exit", "quit"]:
            print("Exiting...")
            
        # Check if the valid text matches our keyword
        if user_input and "octopus" in user_input.lower():
            self._log("Final Result: CORRECT") # --- LOG: RESULT ---
            self._play_sound(f"{self.mode}_correct_guess")
        else:
            self._log("Final Result: WRONG") # --- LOG: RESULT ---
            self._play_sound(f"{self.mode}_wrong_guess")

        self._play_sound("goodbye")
        self.robot.set_screen(image="sleep.png")

if __name__ == "__main__":
    GameController().run()