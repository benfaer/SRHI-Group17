import os
import sys
import time
import random
import argparse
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
AUDIO_DIR = os.path.join(os.path.dirname(__file__), 'data', 'audio')

class GameController:
    def __init__(self):
        # --- PARSE ARGUMENTS ---
        self.mode = self._parse_arguments()
        print(f"🎮 Game Mode: {self.mode.upper()}")

        load_dotenv()
        self.robot_ip = os.getenv("ROBOT_IP", "127.0.0.1")
        self.robot = self._connect_local_elmo()
        
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            sys.exit("❌ ERROR: Missing GEMINI_API_KEY")
        self.client = genai.Client(api_key=self.api_key)
        
        self.base_dir = os.path.dirname(__file__)
        self.giraffe_info = self._read_file(FILES["initial"])
        self.octopus_info = self._read_file(FILES["switch"])
        self.chat_session = self._initialize_chat()
        
        self.recognizer = sr.Recognizer()
        self.recognizer.pause_threshold = 3.0  # Wait 3 seconds of silence before stopping
        print("🔌 Initializing Microphone...")
        
        with no_alsa_noise():
            self.mic = sr.Microphone() 

    def _parse_arguments(self):
        """Handles the --solo and --group flags"""
        parser = argparse.ArgumentParser(description="Elmo Game Controller")
        group = parser.add_mutually_exclusive_group()
        group.add_argument('--solo', action='store_const', dest='mode', const='solo', help="Run in solo mode (Default)")
        group.add_argument('--group', action='store_const', dest='mode', const='group', help="Run in group mode")
        parser.set_defaults(mode='solo')
        args = parser.parse_args()
        return args.mode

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

    def _play_audio(self, name):
        """
        Plays an audio file: filename.mp3
        Example: if prefix='question', plays 'data/audio/question.mp3'
        """
        filename = f"{name}.mp3" 
        filepath = os.path.join(AUDIO_DIR, filename)

        print(f"🔊 Playing: {filename}")
        
        # Method 1: If Elmo API has audio support (Uncomment if available)
        # if self.robot: self.robot.play_audio(filepath)

        # Method 2: System fallback (Works on Linux/Raspberry Pi)
        os.system(f"mpg123 -q {filepath}")

    def _play_random_audio(self, prefix, count=3):
        """
        Plays a random audio file: {prefix}_{1..count}.wav
        Example: if prefix='correct', plays 'data/audio/correct_2.wav'
        """
        idx = random.randint(1, count)
        filename = f"{prefix}_{idx}.mp3" 
        filepath = os.path.join(AUDIO_DIR, filename)

        print(f"🔊 Playing: {filename}")
        
        # Method 1: If Elmo API has audio support (Uncomment if available)
        # if self.robot: self.robot.play_audio(filepath)

        # Method 2: System fallback (Works on Linux/Raspberry Pi)
        os.system(f"mpg123 -q {filepath}") 

    def robot_act(self, text):
        """
        Parses the AI text.
        Returns: True if valid answer (Yes/No), False if IDK.
        """
        print(f"\033[96m🤖 Elmo Response: {text}\033[0m")
        clean_text = text.strip().lower()

        if "yes" in clean_text:
            self._play_random_audio("correct")
            return True
        elif "no" in clean_text:
            self._play_random_audio("wrong")
            return True
        else:
            self._play_random_audio("idk")
            return False # Repeat question

    def listen_live(self):
        print("\033[93m🎤 Listening... (Waiting for valid input)\033[0m")
        
        while True:  # Keep looping until we get valid text
            try:
                with no_alsa_noise():
                    with self.mic as source:
                        self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                        # No timeout = waits forever for sound to start
                        # phrase_time_limit = max duration of the phrase once started
                        audio = self.recognizer.listen(source, phrase_time_limit=20)
                
                # Try to transcribe
                text = self.recognizer.recognize_google(audio)
                
                # If successful, print and return (breaking the loop)
                print(f"\033[92m👤 You: {text}\033[0m")
                return text

            except sr.UnknownValueError:
                print("🤷 Heard sound, but no words. Trying again...")
                continue # Loop back and listen again immediately
            except sr.RequestError as e:
                print(f"⚠️ API Error: {e}")
                # For critical API errors, we might want to break or sleep, 
                # but usually retrying is okay.
                time.sleep(1) 
                continue
            except Exception as e:
                print(f"⚠️ Mic Error: {e}. Retrying...")
                continue

    def wait_for_start_command(self):
        print("\033[93m🛑 SYSTEM PAUSED. Say 'Start Game' to begin.\033[0m")
        
        while True:
            user_input = self.listen_live()
            
            # Check if the valid text matches our keyword
            if user_input and "start game" in user_input.lower():
                print("\033[92m✅ Command Recognized: Starting Game...\033[0m")
                # Add Starting game sound
                break
            else:
                print(f"❌ heard '{user_input}', but waiting for 'Start Game'...")

    def _initialize_chat(self):
        # Strict instruction to ensure responses map to our audio files
        sys_instr = f"""

        You are a factual verification assistant with a constraint-based response system.
        Your task is to answer all following questions about the CURRENT_ANIMAL using only three possible responses: Yes, No, or IDK.

        Response Rules:

        Answer Yes or No only when the question can be definitively answered with one of these two options.
        Answer IDK (I Don't Know) when:
            The question cannot be answered with just "Yes" or "No".
            The answer is not found in the provided information.
            The question is ambiguous or requires nuance beyond true/false.
            You lack sufficient information to provide a confident answer.

        CURRENT_ANIMAL: GIRAFFE

        When you receive questions, respond with only: Yes, No, or IDK — nothing else.
        
        """
        return self.client.chats.create(
            model=BOT_MODEL, 
            config=types.GenerateContentConfig(system_instruction=sys_instr)
        )

    def run(self):
        print("\n=== Elmo Game Started ===")
        print(f"Info: Game is in '{self.mode}' mode.")

        self._play_audio(f"{self.mode}_greeting")
        time.sleep(1)
        self._play_audio(f"explaining_game_1")
        self._play_audio(f"explaining_game_2")
        self.wait_for_start_command()
        
        turn = 0
        RETRY = False
        while turn < MAX_TURNS:
            
            if not RETRY:
                # 1. Wait for player to think (1 minute)
                print(f"\n⏳ Turn {turn+1}: Waiting 30 seconds for player to think...")
                time.sleep(30) 

                # 2. Play random 'question_i' audio to prompt the user
                self._play_random_audio(f"{self.mode}_question")

            # 3. Listen for the question
            user_input = self.listen_live()

            if user_input.lower() in ["exit", "quit"]:
                print("Exiting...")
                return

            # 4. Handle context switch
            if turn == SWITCH_TURN:
                 print("🔄 SWITCHING ANIMAL TO OCTOPUS")
                 self.chat_session.send_message(f"SYSTEM OVERRIDE: New CURRENT_ANIMAL: OCTOPUS. Answer the following questions now rearding the new animal.")
            
            # AI Response
            response = self.chat_session.send_message(user_input)
            
            # robot_act returns True if Yes/No, False if IDK
            valid_turn = self.robot_act(response.text)
            
            if valid_turn:
                turn += 1
                RETRY = False
            else:
                # If IDK, we set retry_mode to True.
                # Next loop iteration will SKIP the 60s wait and 'question' audio
                # and go straight to listening.
                RETRY = True
        
        self._play_audio("game_end")
        time.sleep(60)
        self._play_audio(f"{self.mode}_final_guess")

        # 3. Listen for the final guess
        user_input = self.listen_live()

        if user_input.lower() in ["exit", "quit"]:
            print("Exiting...")
            
        # Check if the valid text matches our keyword
        if user_input and "octopus" in user_input.lower():
            self._play_audio(f"{self.mode}_correct_guess")
        else:
            self._play_audio(f"{self.mode}_wrong_guess")

        self._play_audio("goodbye") 


if __name__ == "__main__":
    GameController().run()