"""
RobotSpeech.py
Handles all spoken output from the robot using gTTS, with an offline
espeak fallback if gTTS can't reach the internet, and local caching so
repeated phrases (which happen a lot in this project - the same prompts
get spoken every loop) don't need the network after the first time.

Requires:
    pip install gTTS
    sudo apt install mpg123 espeak     # espeak is the offline fallback voice
"""

import os
import hashlib
import tempfile

import RobotLanguage

# Change this if mpg123 isn't installed on your Pi. Alternatives: "mpg321", "omxplayer", "cvlc --play-and-exit"
# NOTE: "-a plughw:1,0" forces output to the robot's wm8960 sound card (card 1)
# instead of whatever mpg123 would pick by default (which was routing to the
# wrong device). Run "aplay -l" to confirm card 1 is still correct if you
# ever swap hardware.
AUDIO_PLAYER_CMD = "mpg123 -a plughw:1,0 -f 150000  -q"

# =============================================================================
# DOG MODE
# =============================================================================
# A real dog doesn't talk. With this on, the robot never SPEAKS any sentence -
# the only sound it makes is a bark. Every phrase still exists and still gets
# printed to the terminal, so you can follow what's happening while testing;
# it just isn't said out loud.
#
# bark() deliberately ignores this flag, because the bark IS the dog's voice.
#
# The tradeoff, worth knowing: the user loses all spoken information. They
# won't hear "I couldn't find the chair" or "what would you like me to find" -
# only a bark. That's the intent, but it means the interaction depends on the
# person already knowing how the robot works.
#
# Set to False to get the talking robot back.
DOG_MODE = False

CACHE_DIR = os.path.expanduser("~/.cache/robot_speech")
os.makedirs(CACHE_DIR, exist_ok=True)

BARK_TEXT_HE = "הב הב!"
BARK_TEXT_EN = "Woof woof!"

# A real dog bark sound file. If this exists, it is played instead of the TTS
# bark - a TTS "הב הב" is a PERSON pronouncing those letters, which doesn't
# sound like a dog at all.
#
# TO SET THIS UP: download a short bark .wav (freesound.org has free ones),
# put it at the path below, and make sure it's a WAV (not mp3), since aplay
# only handles WAV. If the file isn't there, the robot falls back to the TTS
# bark automatically, so nothing breaks.
BARK_WAV_PATH = os.path.expanduser("~/DogNathanTomer/bark.wav")

# Same forced device as mpg123 uses - the system default routes audio away
# from the robot's own speaker.
WAV_PLAYER_CMD = "aplay -q -D plughw:1,0"


def _cache_path(text):
    """Deterministic filename for a given phrase, so repeats reuse the same file."""
    digest = hashlib.md5(text.encode("utf-8")).hexdigest()
    return os.path.join(CACHE_DIR, f"{digest}.mp3")


def _play_file(path):
    exit_code = os.system(f"{AUDIO_PLAYER_CMD} {path}")
    if exit_code != 0:
        print(f"[Speech] WARNING: audio player exited with code {exit_code}. "
              f"Is '{AUDIO_PLAYER_CMD.split()[0]}' installed?")


def _speak_offline(text):
    """
    Offline fallback using espeak - robotic-sounding but works with zero
    internet dependency. Used only if gTTS fails, so the robot never goes
    completely silent, which would be a serious problem for a blind user
    relying entirely on audio feedback.
    """
    try:
        print("[Speech] Falling back to offline voice (espeak)...")
        # espeak's Hebrew voice exists but is quite robotic/rough compared
        # to gTTS. It's a last-resort so the robot isn't silent, not a
        # quality option - if you hear this voice a lot, the network is
        # the thing to fix.
        voice = "he" if RobotLanguage.LANGUAGE == "he" else "en"
        exit_code = os.system(f'espeak -v {voice} -a 200 "{text}"')
        if exit_code != 0:
            print(f"[Speech] WARNING: espeak exited with code {exit_code}. "
                  f"Is it installed? Run: sudo apt install espeak")
    except Exception as e:
        print(f"[Speech] ERROR: offline fallback also failed: {e}")


def _say_out_loud(text: str, retries: int = 1):
    """
    The actual text-to-speech machinery. This ALWAYS produces audio - the
    DOG_MODE check lives in speak(), not here, so that bark() can still be
    heard while ordinary sentences stay silent.

    Checks a local cache first - if this exact phrase has been said before, it
    plays instantly from disk with no network call. Only new phrases hit gTTS.
    If gTTS fails after retries, falls back to an offline voice.
    """
    cache_path = _cache_path(text)
    if os.path.exists(cache_path):
        _play_file(cache_path)
        return

    try:
        from gtts import gTTS
    except ImportError:
        print("[Speech] ERROR: gTTS not installed. Falling back to offline voice.")
        _speak_offline(text)
        return

    attempt = 0
    while attempt <= retries:
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp_file:
                tmp_path = tmp_file.name

            # gTTS renamed the Hebrew language code between versions:
            # older releases use "iw", newer ones use "he". Try the
            # configured code first, then fall back to the other spelling
            # rather than failing outright.
            try:
                tts = gTTS(text=text, lang=RobotLanguage.GTTS_LANG)
            except ValueError:
                fallback = "iw" if RobotLanguage.GTTS_LANG == "he" else "he"
                print(f"[Speech] Language '{RobotLanguage.GTTS_LANG}' rejected by gTTS, "
                      f"trying '{fallback}'.")
                tts = gTTS(text=text, lang=fallback)

            tts.save(tmp_path)
            _play_file(tmp_path)

            # Save a copy to the cache for next time, then clean up the temp file
            try:
                os.replace(tmp_path, cache_path)
            except OSError:
                os.remove(tmp_path)  # cache write failed, at least clean up

            return  # success, don't retry

        except Exception as e:
            attempt += 1
            print(f"[Speech] ERROR while speaking (attempt {attempt}): {e}")

    print("[Speech] gTTS failed after all retries.")
    _speak_offline(text)


def speak(text: str, retries: int = 1):
    """
    Says a sentence out loud - UNLESS DOG_MODE is on, in which case the robot
    stays silent and only the text is printed. All the existing speak() calls
    around the codebase keep working either way; flipping DOG_MODE is all it
    takes to switch between a talking robot and a barking one.
    """
    if not text:
        return

    if DOG_MODE:
        # A dog doesn't talk. Print it so you can still follow along in the
        # terminal while testing.
        print(f"[Speech] (dog mode - not spoken) '{text}'")
        return

    print(f"[Speech] Saying: '{text}'")
    _say_out_loud(text, retries=retries)


def bark():
    """
    The bark. This is the robot's only voice in dog mode, so it deliberately
    bypasses the DOG_MODE check and always produces sound.

    Prefers a real recorded bark (BARK_WAV_PATH) over the TTS version, because
    text-to-speech saying "הב הב" is just a person reading those letters aloud -
    it doesn't sound like a dog. Falls back to TTS if no WAV is installed.
    """
    if os.path.exists(BARK_WAV_PATH):
        print("[Speech] Bark (wav)")
        exit_code = os.system(f"{WAV_PLAYER_CMD} {BARK_WAV_PATH}")
        if exit_code != 0:
            print(f"[Speech] WARNING: bark wav failed (exit {exit_code}). "
                  f"Is it a real WAV file? aplay can't play mp3.")
        return

    text = BARK_TEXT_HE if RobotLanguage.LANGUAGE == "he" else BARK_TEXT_EN
    print(f"[Speech] Bark (tts - install {BARK_WAV_PATH} for a real bark)")
    _say_out_loud(text)


if __name__ == "__main__":
    # Quick manual test: run "python3 RobotSpeech.py" on the Pi.
    # In dog mode you should hear ONLY the bark, not the sentence.
    speak("This sentence should be silent in dog mode.")
    bark()