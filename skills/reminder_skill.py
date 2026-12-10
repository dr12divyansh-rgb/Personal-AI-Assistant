
import re
import threading
import time
from datetime import datetime, timedelta

from core.base_skill import BaseSkill
from speech.speech import speak


class ReminderSkill(BaseSkill):

    # =====================================================
    # INITIALIZATION
    # =====================================================

    def __init__(self, context):

        self.context = context
        self.running = True
        self.lock = threading.Lock()

        if self.context.get("reminders") is None:
            self.context.set("reminders", [])

        self.thread = threading.Thread(
            target=self._reminder_checker,
            daemon=True
        )

        self.thread.start()

    # =====================================================
    # COMMAND DETECTION
    # =====================================================

    def can_handle(self, query):

        query = query.lower().strip()

        reminder_keywords = [
            "remind me",
            "set a reminder",
            "set reminder",
            "create a reminder",
            "create reminder",
            "reminder"
        ]

        return (
            any(keyword in query for keyword in reminder_keywords)
            or self._is_time_query(query)
        )

    # =====================================================
    # MAIN HANDLER
    # =====================================================

    def handle(self, query):

        query = query.lower().strip()

        # Show active reminders
        if any(phrase in query for phrase in [
            "show reminders",
            "show my reminders",
            "list reminders",
            "list my reminders",
            "what are my reminders",
            "pending reminders"
        ]):

            self._show_reminders()
            return

        # Cancel all reminders
        if any(phrase in query for phrase in [
            "cancel all reminders",
            "delete all reminders",
            "clear all reminders",
            "remove all reminders"
        ]):

            self._cancel_all_reminders()
            return

        # Cancel a specific reminder
        match = re.search(
            r"(?:cancel|delete|remove)\s+reminder\s+(\d+)",
            query
        )

        if match:

            self._cancel_reminder(int(match.group(1)))
            return

        # Create a reminder
        if any(phrase in query for phrase in [
            "remind me",
            "set a reminder",
            "set reminder",
            "create a reminder",
            "create reminder"
        ]):

            self._create_reminder(query)
            return

        # Date and time
        if self._is_time_query(query):

            self._tell_date_time(query)
            return

        speak(
            "I can create, show or cancel reminders, "
            "or tell you the date and time."
        )

    # =====================================================
    # DATE AND TIME DETECTION
    # =====================================================

    def _is_time_query(self, query):

        keywords = [
            "what time is it",
            "what is the time",
            "tell me the time",
            "current time",
            "what date is it",
            "what is today's date",
            "what date is today",
            "what day is today",
            "today's date",
            "date and time",
            "date & time"
        ]

        return any(
            keyword in query
            for keyword in keywords
        )

    # =====================================================
    # TELL DATE AND TIME
    # =====================================================

    def _tell_date_time(self, query):

        now = datetime.now()

        date_string = now.strftime(
            "%A, %d %B %Y"
        )

        time_string = now.strftime(
            "%I:%M %p"
        )

        if "date" in query and "time" in query:

            speak(
                f"Today is {date_string}, "
                f"and the time is {time_string}."
            )

        elif "time" in query:

            speak(
                f"The time is {time_string}."
            )

        else:

            speak(
                f"Today is {date_string}."
            )

    # =====================================================
    # CONVERT SPOKEN NUMBERS
    # =====================================================

    def _parse_number(self, value):

        value = value.lower().strip().replace("-", " ")

        if value.isdigit():
            return int(value)

        numbers = {
            "zero": 0,
            "one": 1,
            "two": 2,
            "three": 3,
            "four": 4,
            "five": 5,
            "six": 6,
            "seven": 7,
            "eight": 8,
            "nine": 9,
            "ten": 10,
            "eleven": 11,
            "twelve": 12,
            "thirteen": 13,
            "fourteen": 14,
            "fifteen": 15,
            "sixteen": 16,
            "seventeen": 17,
            "eighteen": 18,
            "nineteen": 19,
            "twenty": 20,
            "thirty": 30,
            "forty": 40,
            "fifty": 50,
            "sixty": 60,
            "seventy": 70,
            "eighty": 80,
            "ninety": 90,
            "a": 1,
            "an": 1
        }

        if value in numbers:
            return numbers[value]

        words = value.split()

        # Examples: twenty five, forty two
        if len(words) == 2:

            first = numbers.get(words[0])
            second = numbers.get(words[1])

            if (
                first is not None
                and second is not None
                and first >= 20
                and first % 10 == 0
                and 1 <= second <= 9
            ):

                return first + second

        return None

    # =====================================================
    # CLEAN REMINDER MESSAGE
    # =====================================================

    def _clean_task(self, task):

        task = " ".join(task.split())

        task = task.strip(" ,.!?")

        task = re.sub(
            r"^(?:to|of|about|that|for)\s+",
            "",
            task
        )

        task = re.sub(
            r"\s+please$",
            "",
            task
        )

        return task.strip(" ,.!?")

    # =====================================================
    # CREATE REMINDER
    # =====================================================

    def _create_reminder(self, query):

        # Remove the reminder command prefix.
        reminder_text = re.sub(
            r"^(?:september[\s,]+)?"
            r"(?:please\s+)?"
            r"(?:can you\s+|could you\s+)?"
            r"(?:remind me|"
            r"set a reminder|set reminder|"
            r"create a reminder|create reminder)\b",
            "",
            query,
            count=1
        ).strip()

        # =================================================
        # RELATIVE TIME
        #
        # in 10 seconds
        # after five minutes
        # for 2 hours
        # in twenty five minutes
        # =================================================

        number_pattern = (
            r"\d+|"
            r"(?:twenty|thirty|forty|fifty|sixty|"
            r"seventy|eighty|ninety)"
            r"(?:[\s-]+(?:one|two|three|four|five|"
            r"six|seven|eight|nine))?|"
            r"zero|one|two|three|four|five|six|seven|"
            r"eight|nine|ten|eleven|twelve|thirteen|"
            r"fourteen|fifteen|sixteen|seventeen|"
            r"eighteen|nineteen|a|an"
        )

        match = re.search(
            rf"\b(?:in|after|for)\s+"
            rf"({number_pattern})\s+"
            rf"(seconds?|minutes?|hours?|days?)\b",
            reminder_text
        )

        if match:

            amount = self._parse_number(
                match.group(1)
            )

            unit = match.group(2)

            if amount is None or amount <= 0:

                speak(
                    "Please provide a valid reminder duration."
                )

                return

            try:

                if unit.startswith("second"):

                    delay = timedelta(seconds=amount)

                elif unit.startswith("minute"):

                    delay = timedelta(minutes=amount)

                elif unit.startswith("hour"):

                    delay = timedelta(hours=amount)

                else:

                    delay = timedelta(days=amount)

                reminder_time = datetime.now() + delay

            except (ValueError, OverflowError):

                speak("That reminder duration is too large.")
                return

            # Remove the duration from the message.
            task = (
                reminder_text[:match.start()]
                + " "
                + reminder_text[match.end():]
            )

            task = self._clean_task(task)

            self._save_reminder(
                task,
                reminder_time,
                duration=f"{amount} {unit}"
            )

            return

        # =================================================
        # ABSOLUTE TIME
        #
        # at 5 PM
        # at 17:30
        # tomorrow at 8 AM
        # =================================================

        match = re.search(
            r"\b(tomorrow\s+)?at\s+"
            r"(\d{1,2})"
            r"(?::(\d{2}))?"
            r"\s*(a\.?m\.?|p\.?m\.?)?\b",
            reminder_text
        )

        if match:

            tomorrow = bool(match.group(1))

            hour = int(match.group(2))

            minute = int(
                match.group(3) or 0
            )

            period = match.group(4)

            if period:

                period = period.replace(".", "")

                if not 1 <= hour <= 12:

                    speak("Please provide a valid time.")
                    return

                if period == "pm" and hour != 12:
                    hour += 12

                elif period == "am" and hour == 12:
                    hour = 0

            if not (
                0 <= hour <= 23
                and 0 <= minute <= 59
            ):

                speak("Please provide a valid time.")
                return

            now = datetime.now()

            reminder_time = now.replace(
                hour=hour,
                minute=minute,
                second=0,
                microsecond=0
            )

            if tomorrow or reminder_time <= now:

                reminder_time += timedelta(days=1)

            task = (
                reminder_text[:match.start()]
                + " "
                + reminder_text[match.end():]
            )

            task = self._clean_task(task)

            self._save_reminder(
                task,
                reminder_time
            )

            return

        # =================================================
        # NO VALID TIME FOUND
        # =================================================

        speak(
            "Please include a time. For example, "
            "remind me to drink water in ten minutes."
        )

    # =====================================================
    # SAVE REMINDER
    # =====================================================

    def _save_reminder(
        self,
        task,
        reminder_time,
        duration=None
    ):

        if not task:

            speak(
                "Please tell me what to remind you about "
                "along with the reminder time."
            )

            return

        with self.lock:

            reminders = self.context.get("reminders")

            # Generate a unique reminder ID.
            reminder_id = max(
                (r.get("id", 0) for r in reminders),
                default=0
            ) + 1

            reminder = {
                "id": reminder_id,
                "task": task,
                "time": reminder_time,
                "completed": False,
                "cancelled": False
            }

            reminders.append(reminder)

        print("\n" + "=" * 40)
        print("REMINDER CREATED")
        print(f"ID: {reminder_id}")
        print(f"Task: {task}")

        print(
            "Scheduled time:",
            reminder_time.strftime(
                "%d-%m-%Y %I:%M:%S %p"
            )
        )

        print("=" * 40)

        if duration:

            speak(
                f"Okay. Reminder set for {task} "
                f"in {duration}."
            )

        else:

            formatted_time = reminder_time.strftime(
                "%d %B at %I:%M %p"
            )

            speak(
                f"Okay. Reminder set for {task} "
                f"on {formatted_time}."
            )

    # =====================================================
    # SHOW ACTIVE REMINDERS
    # =====================================================

    def _show_reminders(self):

        with self.lock:

            reminders = [
                reminder.copy()
                for reminder in self.context.get("reminders")
                if not reminder["completed"]
                and not reminder.get("cancelled", False)
            ]

        if not reminders:

            speak("You have no active reminders.")
            return

        reminders.sort(
            key=lambda reminder: reminder["time"]
        )

        print("\n" + "=" * 60)
        print("ACTIVE REMINDERS")
        print("=" * 60)

        for reminder in reminders:

            formatted_time = reminder["time"].strftime(
                "%d-%m-%Y %I:%M:%S %p"
            )

            print(
                f"ID: {reminder['id']} | "
                f"Task: {reminder['task']} | "
                f"Time: {formatted_time}"
            )

        print("=" * 60)

        speak(
            f"You have {len(reminders)} active reminders."
        )

        for reminder in reminders:

            speak(
                f"Reminder {reminder['id']}: "
                f"{reminder['task']}, scheduled for "
                f"{reminder['time'].strftime('%d %B at %I:%M:%S %p')}."
            )

    # =====================================================
    # CANCEL SPECIFIC REMINDER
    # =====================================================

    def _cancel_reminder(self, reminder_id):

        cancelled_task = None

        with self.lock:

            reminders = self.context.get("reminders")

            for reminder in reminders:

                if (
                    reminder.get("id") == reminder_id
                    and not reminder["completed"]
                    and not reminder.get("cancelled", False)
                ):

                    reminder["cancelled"] = True
                    cancelled_task = reminder["task"]
                    break

        if cancelled_task is not None:

            speak(
                f"Reminder for {cancelled_task} cancelled."
            )

        else:

            speak(
                f"I couldn't find active reminder "
                f"number {reminder_id}."
            )

    # =====================================================
    # CANCEL ALL REMINDERS
    # =====================================================

    def _cancel_all_reminders(self):

        count = 0

        with self.lock:

            reminders = self.context.get("reminders")

            for reminder in reminders:

                if (
                    not reminder["completed"]
                    and not reminder.get("cancelled", False)
                ):

                    reminder["cancelled"] = True
                    count += 1

        if count == 0:

            speak("You have no active reminders.")

        else:

            speak(
                f"Cancelled {count} reminders."
            )

    # =====================================================
    # BACKGROUND REMINDER CHECKER
    # =====================================================

    def _reminder_checker(self):

        while self.running:

            try:

                now = datetime.now()
                due_reminders = []

                with self.lock:

                    reminders = self.context.get(
                        "reminders"
                    )

                    for reminder in reminders:

                        if reminder["completed"]:
                            continue

                        if reminder.get("cancelled", False):
                            continue

                        if now >= reminder["time"]:

                            reminder["completed"] = True

                            due_reminders.append(
                                reminder["task"]
                            )

                # Speak outside the lock so other reminder
                # operations are not blocked by TTS.
                for task in due_reminders:

                    print("\n" + "=" * 40)
                    print("REMINDER DUE!")
                    print(f"Task: {task}")
                    print("=" * 40)

                    speak(
                        f"Reminder: {task}"
                    )

            except Exception as error:

                print(
                    "Reminder checker error:",
                    error
                )

            time.sleep(0.5)
