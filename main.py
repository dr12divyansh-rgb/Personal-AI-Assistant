
from speech.speech import speak, take_command
from core.router import AssistantRouter
from core.context import AssistantContext
import re


# =========================================================
# ASSISTANT STATE
# =========================================================

assistant_awake = False

context = AssistantContext()
router = AssistantRouter(context)

speak("September is now online")


# =========================================================
# WAKE WORDS
# =========================================================

WAKE_PHRASES = [
    "september",
    "hey september",
    "hi september",
    "okay september",
    "ok september",
    "wake up",
]


def wake_word_detected(query):

    query = query.lower().strip()

    return any(
        re.search(
            r"\b" + re.escape(phrase) + r"\b",
            query
        )
        for phrase in WAKE_PHRASES
    )


# =========================================================
# MAIN LOOP
# =========================================================

while True:

    # =====================================================
    # MUSIC MODE
    # =====================================================

    if context.get("music_mode"):

        print(
            "Music mode: waiting quietly for 'September'..."
        )

        query = take_command(silent=True)

        if not query:
            continue

        if wake_word_detected(query):

            print(
                "Wake word detected during music mode."
            )

            paused = router.pause_music_for_wake()

            context.set("music_mode", False)

            assistant_awake = True

            if paused:
                speak("I'm listening.")
            else:
                speak("I'm awake and listening.")

        continue

    # =====================================================
    # NORMAL SLEEP MODE
    # =====================================================

    if not assistant_awake:

        print("Waiting for wake word...")

        query = take_command(silent=True)

        if not query:
            continue

        normalized_query = query.lower().strip()

        if wake_word_detected(normalized_query):

            assistant_awake = True

            if (
                "wake up" in normalized_query
                and "september" not in normalized_query
            ):
                speak(
                    "I am awake now, "
                    "how can I assist you?"
                )
            else:
                speak("Yes, how can I assist you?")

        continue

    # =====================================================
    # AWAKE MODE
    # =====================================================

    query = take_command(silent=False)

    if not query:
        continue

    # Preserve original recognized text.
    query = query.strip()

    normalized_query = query.lower().strip()

    print("You said:", query)

    # =====================================================
    # WAKE-WORD-ONLY QUERIES
    # =====================================================

    if normalized_query in WAKE_PHRASES:

        speak("Yes, how can I assist you?")

        continue

    # =====================================================
    # PROCESS COMMAND
    # =====================================================

    context.set("sleep_requested", False)

    router.process(query)

    # =====================================================
    # ENTER MUSIC MODE
    # =====================================================

    if context.get("music_mode"):

        assistant_awake = False

        print(
            "September is quiet while Spotify plays."
        )

        continue

    # =====================================================
    # CHECK SLEEP REQUEST
    # =====================================================

    if context.get("sleep_requested"):

        speak("Going to sleep")

        assistant_awake = False

        context.set("sleep_requested", False)

        continue
