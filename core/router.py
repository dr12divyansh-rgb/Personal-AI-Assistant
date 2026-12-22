from skills.music_skill import MusicSkill
from skills.browser_skill import BrowserSkill
from skills.ai_chat_skill import AIChatSkill
from skills.system_skill import SystemSkill
from skills.coding_skill import CodingSkill
from skills.reminder_skill import ReminderSkill
from skills.time_skill import TimeSkill
from skills.file_skill import FileSkill

class AssistantRouter:

    def __init__(self, context):

        self.context = context

        # Keep a direct reference so music can be paused
        # silently when the wake word is detected.
        self.music_skill = MusicSkill(self.context)

        self.skills = [

            ReminderSkill(self.context),
            TimeSkill(self.context),
            FileSkill(context),
            self.music_skill,
            BrowserSkill(self.context),
            SystemSkill(self.context),
            CodingSkill(self.context),

            # AI should stay last.
            AIChatSkill(self.context),
        ]

    # =====================================================
    # PAUSE MUSIC WHEN WAKE WORD IS HEARD
    # =====================================================

    def pause_music_for_wake(self):

        try:

            return self.music_skill.pause_for_wake()

        except Exception as error:

            print(
                "Could not pause Spotify when waking:",
                error
            )

            return False

    # =====================================================
    # SPLIT MULTIPLE TASKS
    # =====================================================

    def split_commands(self, query):

        query = query.lower().strip()

        # Normalize punctuation.
        query = query.replace(",", " ")

        # Normalize multiple spaces.
        query = " ".join(query.split())

        # -------------------------------------------------
        # Handle strong task separators.
        # -------------------------------------------------

        separators = [
            " and then ",
            " after that ",
            " then ",
        ]

        commands = [query]

        for separator in separators:

            new_commands = []

            for command in commands:

                parts = command.split(separator)

                for part in parts:

                    part = part.strip()

                    if part:
                        new_commands.append(part)

            commands = new_commands

        # -------------------------------------------------
        # Split plain "and" only when followed by a new
        # action, preserving phrases such as "Tom and Jerry".
        # -------------------------------------------------

        final_commands = []

        for command in commands:

            words = command.split()

            current_command = []

            i = 0

            while i < len(words):

                word = words[i]

                if word == "and" and i + 1 < len(words):

                    next_word = words[i + 1]

                    action_words = [
                        "open",
                        "search",
                        "play",
                        "close",
                        "exit",
                        "quit",
                        "lock",
                        "sleep",
                        "restart",
                        "shutdown",
                        "start",
                        "launch",
                        "remind",
                    ]

                    if next_word in action_words:

                        if current_command:

                            final_commands.append(
                                " ".join(
                                    current_command
                                ).strip()
                            )

                        current_command = []

                        # Skip "and"; process the action word
                        # normally on the next iteration.
                        i += 1

                        continue

                current_command.append(word)

                i += 1

            if current_command:

                final_commands.append(
                    " ".join(
                        current_command
                    ).strip()
                )

        return final_commands

    # =====================================================
    # PROCESS COMMAND
    # =====================================================

    def process(self, query):

        query = query.lower().strip()

        if not query:
            return

        # Save the complete command.
        self.context.set(
            "last_command",
            query
        )

        # Split into individual tasks.
        commands = self.split_commands(query)

        print("\n" + "=" * 50)

        print("COMMAND RECEIVED:")
        print(query)

        print("\nTASKS DETECTED:")

        for i, command in enumerate(
            commands,
            1
        ):

            print(
                f"  Task {i}: {command}"
            )

        print("=" * 50)

        # -------------------------------------------------
        # Execute each task.
        # -------------------------------------------------

        for i, command in enumerate(
            commands,
            1
        ):

            print(
                f"\nExecuting Task {i}: {command}"
            )

            handled = False

            for skill in self.skills:

                try:

                    if skill.can_handle(command):

                        print(
                            f"Skill: "
                            f"{skill.__class__.__name__}"
                        )

                        skill.handle(command)

                        handled = True

                        break

                except Exception as error:

                    print(
                        f"Error in "
                        f"{skill.__class__.__name__}:",
                        error
                    )

                    # A failed task should not stop the
                    # remaining tasks.
                    handled = True

                    break

            if not handled:

                print(
                    f"No skill found for: {command}"
                )

            # If music mode has started, do not execute
            # subsequent tasks from the same voice command.
            if self.context.get("music_mode"):

                print(
                    "Music mode enabled; "
                    "stopping further task execution."
                )

                break

        print("\nAll tasks processed.")