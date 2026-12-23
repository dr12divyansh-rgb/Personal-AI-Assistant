
import re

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

        self.music_skill = MusicSkill(context)
        self.file_skill = FileSkill(context)

        self.skills = [

            self.file_skill,
            ReminderSkill(context),
            TimeSkill(context),
            self.music_skill,
            BrowserSkill(context),
            SystemSkill(context),
            CodingSkill(context),

            # AI should always stay last.
            AIChatSkill(context),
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

        query = query.strip()

        # File editing commands must remain intact.
        if self.file_skill.is_edit_command(query):

            return [query]

        action_words = (
            "open|search|play|close|exit|quit|lock|"
            "sleep|restart|shutdown|start|launch|"
            "remind|create|make|find|locate|read|"
            "write|append|replace|show|count|delete|remove|update"
        )

        separator = re.compile(
            r"\s+(?:and then|after that|then)\s+"
            r"|\s+and\s+(?=(?:" + action_words + r")\b)",
            re.IGNORECASE
        )

        commands = []
        remaining = query

        while remaining:

            remaining = remaining.strip()

            # Protect editing commands appearing after
            # another task in the same utterance.
            if self.file_skill.is_edit_command(remaining):

                commands.append(remaining)
                break

            match = separator.search(remaining)

            if not match:

                if remaining:
                    commands.append(remaining)

                break

            command = remaining[:match.start()].strip()

            if command:
                commands.append(command)

            remaining = remaining[match.end():]

        return commands

    # =====================================================
    # PROCESS COMMAND
    # =====================================================

    def process(self, query):

        query = query.strip()

        if not query:
            return

        self.context.set("last_command", query)

        commands = self.split_commands(query)

        print("\n" + "=" * 50)
        print("COMMAND RECEIVED:")
        print(query)

        print("\nTASKS DETECTED:")

        for i, command in enumerate(commands, 1):

            print(f"  Task {i}: {command}")

        print("=" * 50)

        # =================================================
        # EXECUTE TASKS
        # =================================================

        for i, command in enumerate(commands, 1):

            print(f"\nExecuting Task {i}: {command}")

            handled = False

            for skill in self.skills:

                try:

                    # FileSkill receives original text.
                    # Existing skills receive lowercase text.
                    skill_query = (
                        command
                        if skill is self.file_skill
                        else " ".join(
                            command.lower()
                            .replace(",", " ")
                            .split()
                        )
                    )

                    if skill.can_handle(skill_query):

                        print(
                            f"Skill: "
                            f"{skill.__class__.__name__}"
                        )

                        skill.handle(skill_query)

                        handled = True
                        break

                except Exception as error:

                    print(
                        f"Error in "
                        f"{skill.__class__.__name__}:",
                        error
                    )

                    handled = True
                    break

            if not handled:

                print(
                    f"No skill found for: {command}"
                )

            # Preserve existing music-mode behavior.
            if self.context.get("music_mode"):

                print(
                    "Music mode enabled; "
                    "stopping further task execution."
                )

                break

            # Do not execute more tasks while waiting
            # for approval of a file modification.
            if self.file_skill.has_pending_edit():

                print(
                    "Waiting for file edit confirmation."
                )

                break

        print("\nAll tasks processed.")
