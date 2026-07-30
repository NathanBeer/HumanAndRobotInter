"""
RobotHearing.py
Handles listening + speech-to-text.

Uses OpenAI's local Whisper model (as mentioned in your project description).
Requires:
    pip install openai-whisper sounddevice scipy numpy
    (Whisper also needs ffmpeg: sudo apt install ffmpeg)

If you'd rather keep using Google's free recognizer (as in your original code),
set USE_WHISPER = False below and make sure `pip install SpeechRecognition pyaudio`
is installed. Both paths are implemented so you can switch easily.
"""

import os
import time
import tempfile
import ctypes
import numpy as np

import RobotLanguage

USE_WHISPER = False

# Only loaded if USE_WHISPER is True
_whisper_model = None

# Cached once by preload() - see _get_google_recognizer()
_recognizer = None
_microphone = None


def _suppress_alsa_errors():
    """
    ALSA prints a wall of harmless "Unknown PCM cards.xxx" warnings to
    stderr every time an audio device is opened. This installs a no-op
    error handler at the C library level so they stop appearing - purely
    cosmetic, but critical here because a blind user has no way to tell
    the difference between "still printing warnings" and "actually ready
    to listen" without a clear audio cue instead.
    """
    try:
        ERROR_HANDLER_FUNC = ctypes.CFUNCTYPE(
            None, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p,
            ctypes.c_int, ctypes.c_char_p
        )

        def _py_error_handler(filename, line, function, err, fmt):
            pass  # swallow the message

        global _c_error_handler
        _c_error_handler = ERROR_HANDLER_FUNC(_py_error_handler)

        asound = ctypes.cdll.LoadLibrary("libasound.so")
        asound.snd_lib_error_set_handler(_c_error_handler)
    except Exception as e:
        print(f"[Hearing] Could not suppress ALSA warnings (non-critical): {e}")


_suppress_alsa_errors()


def _play_listen_cue():
    """
    The sound that tells the user "I'm listening now, go ahead".

    It's a bark, so that the robot never makes any non-dog noise. A blind user
    can't see the "Listening..." text on screen, so this is the ONLY thing
    telling them when to speak - which is why it matters that it lands at the
    right moment (see the drain in _listen_with_google).
    """
    try:
        import RobotSpeech
        RobotSpeech.speak(RobotLanguage.phrase("listening"))
    except Exception as e:
        print(f"[Hearing] Could not play listen cue (non-critical): {e}")


def _get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        import whisper
        print("[Hearing] Loading Whisper model (this can take a few seconds)...")
        # "tiny.en" is English-only and CANNOT transcribe Hebrew at all, so
        # in Hebrew mode we must use the multilingual "tiny" model instead.
        model_name = "tiny" if RobotLanguage.LANGUAGE != "en" else "tiny.en"
        _whisper_model = whisper.load_model(model_name)
    return _whisper_model


def preload():
    """
    Does the slow one-time setup at program startup rather than in the
    middle of a conversation:
      - loads the Whisper model (if using Whisper)
      - initializes PyAudio / the microphone
      - calibrates the ambient-noise threshold once
    """
    if USE_WHISPER:
        _get_whisper_model()
    else:
        _get_google_recognizer()


def _get_google_recognizer():
    """
    Builds (once) and returns the Recognizer + Microphone pair used by the
    Google speech path, with the ambient-noise threshold already calibrated.
    """
    global _recognizer, _microphone
    if _recognizer is not None and _microphone is not None:
        return _recognizer, _microphone

    import speech_recognition as sr

    print("[Hearing] Initializing microphone...")
    t0 = time.time()

    _recognizer = sr.Recognizer()
    _microphone = sr.Microphone()

    # Calibrate background noise ONCE. Without this, adjust_for_ambient_noise
    # ran before every single listen, costing ~0.5s each time.
    with _microphone as source:
        _recognizer.adjust_for_ambient_noise(source, duration=0.8)

    # With a fixed threshold from the calibration above, we don't want the
    # recognizer continuously re-tuning it mid-session.
    _recognizer.dynamic_energy_threshold = False

    # How much trailing silence ends an utterance. Pure latency: after the user
    # stops talking, the robot waits this long before acting. Too low and it
    # cuts people off mid-sentence.
    _recognizer.pause_threshold = 0.6

    print(f"[Hearing] Microphone ready in {time.time() - t0:.1f}s "
          f"(energy threshold: {_recognizer.energy_threshold:.0f})")

    return _recognizer, _microphone


def _record_audio(duration=5, samplerate=16000):
    """Records `duration` seconds of audio from the default mic and returns a wav file path."""
    import sounddevice as sd
    from scipy.io.wavfile import write

    _play_listen_cue()
    print(f"[Hearing] Recording for {duration} seconds...")
    recording = sd.rec(int(duration * samplerate), samplerate=samplerate, channels=1, dtype="int16")
    sd.wait()

    tmp_path = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    write(tmp_path, samplerate, recording)
    return tmp_path


def _listen_with_whisper(duration=5):
    wav_path = _record_audio(duration=duration)
    try:
        model = _get_whisper_model()
        result = model.transcribe(wav_path, language=RobotLanguage.LANGUAGE, fp16=False)
        text = result.get("text", "").strip()
        return text if text else None
    except Exception as e:
        print(f"[Hearing] ERROR during Whisper transcription: {e}")
        return None
    finally:
        if os.path.exists(wav_path):
            os.remove(wav_path)


def _drain_stream(source, max_seconds=3.0):
    """
    Throws away whatever audio is sitting in the mic buffer, and returns
    IMMEDIATELY once the buffer is empty.

    This has to happen after the bark, because the mic is live while the robot
    barks - so the bark lands in the input buffer. Without draining, the
    recognizer hears the robot's own bark, treats it as the start of speech,
    hears the silence after it, and decides the user has already finished
    talking.

    The old version read a FIXED 0.4 seconds using blocking reads, which was
    wrong in both directions: it stalled for 0.4s even when the buffer was
    empty (adding delay between the cue and actually listening), and it failed
    to clear a bark longer than 0.4s. This version checks how much is actually
    buffered and discards exactly that, so listening starts the instant the
    bark ends. max_seconds is only a safety cap so it can't spin forever.
    """
    try:
        stream = source.stream.pyaudio_stream
        max_chunks = max(1, int(max_seconds * source.SAMPLE_RATE / source.CHUNK))
        for _ in range(max_chunks):
            if stream.get_read_available() < source.CHUNK:
                return                      # buffer empty - stop immediately
            stream.read(source.CHUNK, exception_on_overflow=False)
    except Exception as e:
        print(f"[Hearing] Could not drain mic buffer (non-critical): {e}")


def _listen_with_google(duration=5, beep=True):
    import speech_recognition as sr

    r, mic = _get_google_recognizer()

    with mic as source:
        # The stream is open and live from here, so the bark plays INTO the
        # mic - hence the drain immediately afterwards.
        if beep:
            _play_listen_cue()
            _drain_stream(source)

        print("[Hearing] Listening...")
        try:
            audio = r.listen(source, phrase_time_limit=duration, timeout=8)
            t_heard = time.time()
            text = r.recognize_google(audio, language=RobotLanguage.STT_LANG)
            print(f"[Hearing] Transcribed in {time.time() - t_heard:.1f}s")
            return text
        except sr.WaitTimeoutError:
            print("[Hearing] No speech detected within the timeout.")
            return None
        except sr.UnknownValueError:
            print("[Hearing] Could not understand audio.")
            return None
        except sr.RequestError as e:
            print(f"[Hearing] Could not reach Google Speech API: {e}")
            return None
        except Exception as e:
            print(f"[Hearing] ERROR: {e}")
            return None


def listen_for_command(duration=5, beep=True):
    """
    Listens for a spoken command and returns lowercase text, or None if
    nothing could be understood.

    `duration` controls how many seconds to record.
    `beep=False` suppresses the cue - used when the robot is resting and
    passively waiting to be called, where barking on a loop every few seconds
    would be maddening.
    """
    if USE_WHISPER:
        text = _listen_with_whisper(duration=duration)
    else:
        text = _listen_with_google(duration=duration, beep=beep)

    if text:
        print(f"[Hearing] Heard: '{text}'")
        return text.lower()

    print("[Hearing] Heard nothing usable.")
    return None


if __name__ == "__main__":
    # Quick manual test: run "python3 RobotHearing.py" on the Pi and speak into the mic
    result = listen_for_command()
    print(f"Result: {result}")