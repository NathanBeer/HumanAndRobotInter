import os
import time
from gtts import gTTS
import pygame

def robot_speak(text, filename="speech.mp3"):

    "Convert text to highquality speech"
    if not text or not text.strip():
        print(f"[Speaking] Dog say: \"{text}\"")
        os.system(f'espeak -v en-us "{text}" --stdout -D plughw:1,0  2>/dev/null')
        return
    try:
        os.system(f'espeak -v en-us "{text}" 2>/dev/null')
    except Exception as e:
        print (f"[Error] Speech failed {e}")
if __name__ == "__main__":
	print ("---Voice output test---")
	robot_speak("System initialization complete. No new packages were installed")
