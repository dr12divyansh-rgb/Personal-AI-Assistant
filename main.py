from speech.speech import speak, take_command
from core.router import AssistantRouter
from core.context import AssistantContext


# =========================================================
# ASSISTANT STATE
# =========================================================

assistant_awake = False


# =========================================================
# CONTEXT AND ROUTER
# =========================================================

context = AssistantContext()
router = AssistantRouter(context)


# =========================================================
# START ASSISTANT
# =========================================================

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
    """Check whether a recognized phrase contains a wake word."""
    query = query.lower().strip()

    return any(
        phrase in query
        for phrase in WAKE_PHRASES
    )


# =========================================================
# MAIN LOOP
# =========================================================

while True:

    # =====================================================
    # MUSIC MODE
    #
    # Keep listening quietly for the wake word while music
    # plays. Ignore other recognized speech.
    # =====================================================

    if context.get("music_mode"):

        print(
            "Music mode: waiting quietly for 'September'..."
        )

        query = take_command(
            silent=True
        )

        if not query:
            continue

        if wake_word_detected(query):

            print(
                "Wake word detected during music mode."
            )

            # Pause Spotify without speaking.
            paused = router.pause_music_for_wake()

            context.set(
                "music_mode",
                False
            )

            assistant_awake = True

            if paused:
                speak("I'm listening.")
            else:
                speak("I'm awake and listening.")

        # Ignore all other speech during music mode.
        continue

    # =====================================================
    # NORMAL SLEEP MODE
    # =====================================================

    if not assistant_awake:

        print(
            "Waiting for wake word..."
        )

        query = take_command(
            silent=True
        )

        if not query:
            continue

        query = query.lower().strip()

        if wake_word_detected(query):

            assistant_awake = True

            if (
                "wake up" in query
                and "september" not in query
            ):
                speak(
                    "I am awake now, "
                    "how can I assist you?"
                )
            else:
                speak(
                    "Yes, how can I assist you?"
                )

        continue

    # =====================================================
    # AWAKE MODE
    # =====================================================

    query = take_command(
        silent=False
    )

    if not query:
        continue

    query = query.lower().strip()

    print(
        "You said:",
        query
    )

    # =====================================================
    # WAKE-WORD-ONLY QUERIES
    # =====================================================

    if query in WAKE_PHRASES:

        speak(
            "Yes, how can I assist you?"
        )

        continue

    # =====================================================
    # PROCESS COMMAND
    # =====================================================

    context.set(
        "sleep_requested",
        False
    )

    router.process(
        query
    )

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
    # CHECK WHETHER SEPTEMBER WAS ASKED TO SLEEP
    # =====================================================

    if context.get("sleep_requested"):

        speak(
            "Going to sleep"
        )

        assistant_awake = False

        context.set(
            "sleep_requested",
            False
        )

        continue