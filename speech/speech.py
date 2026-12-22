
import time
import threading
import speech_recognition as sr
import pyttsx3
import json


# =========================================================
# SPEECH RECOGNIZER
# =========================================================

recognizer = sr.Recognizer()

microphone_calibrated = False

recognizer.pause_threshold = 4.0
recognizer.phrase_threshold = 0.3
recognizer.non_speaking_duration = 0.5

recognizer.dynamic_energy_threshold = False
recognizer.energy_threshold = 300


# =========================================================
# TEXT TO SPEECH
# =========================================================

tts_lock = threading.Lock()


def speak(text):

    try:

        text = str(text)

        print("Assistant:", text)

        with tts_lock:

            engine = pyttsx3.init()

            voices = engine.getProperty("voices")

            if len(voices) > 1:
                engine.setProperty("voice", voices[1].id)

            engine.setProperty("rate", 170)

            engine.say(text)
            engine.runAndWait()
            engine.stop()

    except Exception as e:

        print("TTS error:", e)


# =========================================================
# TAKE COMMAND
# =========================================================

def take_command(silent=False):

    global microphone_calibrated

    try:

        with sr.Microphone() as source:

            print("\nListening...")

            if not microphone_calibrated:

                print(
                    "Calibrating microphone. "
                    "Please remain quiet..."
                )

                recognizer.adjust_for_ambient_noise(
                    source,
                    duration=1.0
                )

                microphone_calibrated = True

                print(
                    "Microphone calibrated. Energy threshold:",
                    recognizer.energy_threshold
                )

            print("Speak your command...")

            listen_start = time.time()

            audio = recognizer.listen(
                source,
                timeout=8
            )

            listening_time = time.time() - listen_start

            print(
                f"Listening time: {listening_time:.2f} seconds"
            )

            print("Recognizing...")

            recognize_start = time.time()

            query = recognizer.recognize_google(
                audio,
                language="en-IN"
            )

            recognition_time = time.time() - recognize_start

            print(
                f"Recognition time: {recognition_time:.2f} seconds"
            )

            print("You said:", query)

            # Preserve original recognized text.
            return query.strip()

    except sr.WaitTimeoutError:

        return ""

    except sr.UnknownValueError:

        if not silent:
            speak("Sorry, I didn't catch that.")

        return ""

    except sr.RequestError as e:

        print("Speech recognition error:", e)

        if not silent:
            speak("Network error.")

        return ""

    except json.JSONDecodeError:

        if not silent:
            speak(
                "I couldn't process that. Please try again."
            )

        return ""

    except Exception as e:

        print("Speech error:", e)

        if not silent:
            speak(
                "Something went wrong while listening."
            )

        return ""
