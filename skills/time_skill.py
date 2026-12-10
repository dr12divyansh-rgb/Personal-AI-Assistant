
import re
import time
import subprocess
from datetime import datetime

from pywinauto import Desktop

from core.base_skill import BaseSkill
from speech.speech import speak


class TimeSkill(BaseSkill):
    def __init__(self, context):
        self.context = context

    # =========================================================
    # COMMAND DETECTION
    # =========================================================

    def can_handle(self, query):
        query = query.lower().strip()

        timer_words = [
            "set a timer",
            "start a timer",
            "timer for",
            "timer",
        ]

        time_words = [
            "what time",
            "current time",
            "tell me the time",
            "time now",
        ]

        date_words = [
            "what date",
            "today's date",
            "todays date",
            "current date",
            "what day",
            "today",
        ]

        return (
            any(word in query for word in timer_words)
            or any(word in query for word in time_words)
            or any(word in query for word in date_words)
            or query == "time"
        )

    def handle(self, query):
        query = query.lower().strip()

        if (
            "set a timer" in query
            or "start a timer" in query
            or "timer for" in query
            or query == "timer"
        ):
            self._handle_timer(query)
            return

        if (
            "what time" in query
            or "current time" in query
            or "tell me the time" in query
            or "time now" in query
            or query == "time"
        ):
            self._tell_time()
            return

        if (
            "what date" in query
            or "today's date" in query
            or "todays date" in query
            or "current date" in query
            or "what day" in query
            or query == "today"
        ):
            self._tell_date()

    # =========================================================
    # TIME AND DATE
    # =========================================================

    def _tell_time(self):
        now = datetime.now()
        hour = now.strftime("%I").lstrip("0")
        minute = now.strftime("%M")
        period = now.strftime("%p")

        speak(f"The time is {hour} {minute} {period}")

    def _tell_date(self):
        now = datetime.now()
        day = now.strftime("%d").lstrip("0")
        month = now.strftime("%B")
        year = now.strftime("%Y")
        weekday = now.strftime("%A")

        speak(f"Today is {weekday}, {day} {month} {year}")

    # =========================================================
    # TIMER PARSING
    # =========================================================

    def _handle_timer(self, query):
        hours = 0
        minutes = 0
        seconds = 0

        match = re.search(
            r"(\d+)\s*(?:hour|hours|hr|hrs)\b", query
        )
        if match:
            hours = int(match.group(1))

        match = re.search(
            r"(\d+)\s*(?:minute|minutes|min|mins)\b", query
        )
        if match:
            minutes = int(match.group(1))

        match = re.search(
            r"(\d+)\s*(?:second|seconds|sec|secs)\b", query
        )
        if match:
            seconds = int(match.group(1))

        if hours == 0 and minutes == 0 and seconds == 0:
            speak("Please tell me the timer duration.")
            return

        print(
            f"Timer requested: {hours} hours, "
            f"{minutes} minutes, {seconds} seconds"
        )

        success = self._create_windows_timer(
            hours, minutes, seconds
        )

        if success:
            speak(f"Timer set for {self._format_duration(hours, minutes, seconds)}")
        else:
            speak("I couldn't create or start the timer in Windows Clock.")

    def _format_duration(self, hours, minutes, seconds):
        parts = []

        for value, singular, plural in [
            (hours, "hour", "hours"),
            (minutes, "minute", "minutes"),
            (seconds, "second", "seconds"),
        ]:
            if value:
                parts.append(
                    f"{value} {singular if value == 1 else plural}"
                )

        if len(parts) == 1:
            return parts[0]
        if len(parts) == 2:
            return f"{parts[0]} and {parts[1]}"

        return f"{parts[0]}, {parts[1]} and {parts[2]}"

    # =========================================================
    # FIND THE INNER WINDOWS CLOCK WINDOW
    # =========================================================

    def _find_clock(self):
        """
        Return the inner Windows.UI.Core.CoreWindow.

        The outer ApplicationFrameWindow has no timer controls.
        Our diagnostic found TimerButton, AddTimerButton and
        TimerViewGrid inside the inner CoreWindow.
        """
        try:
            desktop = Desktop(backend="uia")

            for outer in desktop.windows():
                try:
                    if outer.window_text().strip().lower() != "clock":
                        continue

                    # The actual app content is nested inside
                    # the outer window.
                    candidates = outer.descendants(
                        control_type="Window"
                    )

                    for candidate in candidates:
                        try:
                            if (
                                candidate.element_info.class_name
                                == "Windows.UI.Core.CoreWindow"
                            ):
                                return candidate
                        except Exception:
                            continue

                except Exception:
                    continue

        except Exception as exc:
            print("Clock lookup error:", exc)

        return None

    # =========================================================
    # OPEN CLOCK
    # =========================================================

    def _open_clock(self):
        clock = self._find_clock()
        if clock is not None:
            return clock

        print("Opening Windows Clock...")

        try:
            subprocess.Popen(
                ["explorer.exe", "ms-clock:"],
                shell=False
            )
        except Exception as exc:
            print("Could not launch Clock:", exc)
            return None

        # Short wait for the app to create its window.
        for _ in range(8):
            time.sleep(0.5)
            clock = self._find_clock()
            if clock is not None:
                print("Windows Clock detected.")
                return clock

        print("Windows Clock did not expose its content window.")
        return None

    # =========================================================
    # FIND CONTROL BY AUTOMATION ID
    # =========================================================

    def _find_control(self, parent, automation_id, control_type=None):
        try:
            controls = parent.descendants()

            for control in controls:
                try:
                    info = control.element_info

                    if info.automation_id != automation_id:
                        continue

                    if (
                        control_type is not None
                        and info.control_type != control_type
                    ):
                        continue

                    return control

                except Exception:
                    continue

        except Exception as exc:
            print(f"Control search error ({automation_id}):", exc)

        return None

    def _click(self, control):
        if control is None:
            return False

        try:
            control.invoke()
            return True
        except Exception:
            pass

        try:
            control.click_input()
            return True
        except Exception as exc:
            print("Control click failed:", exc)
            return False

    # =========================================================
    # OPEN TIMER PAGE
    # =========================================================

    def _open_timer_page(self, clock):
        timer_button = self._find_control(
            clock, "TimerButton", "ListItem"
        )

        if timer_button is None:
            print("TimerButton not found in the inner Clock window.")
            return False

        if not self._click(timer_button):
            return False

        time.sleep(0.4)

        clock = self._find_clock()
        if clock is None:
            return False

        add_button = self._find_control(
            clock, "AddTimerButton", "Button"
        )

        if add_button is None:
            print("AddTimerButton not found after opening Timer.")
            return False

        print("Timer page opened.")
        return True

    # =========================================================
    # CREATE AND START TIMER
    # =========================================================

    def _create_windows_timer(self, hours, minutes, seconds):
        clock = self._open_clock()
        if clock is None:
            return False

        if not self._open_timer_page(clock):
            return False

        clock = self._find_clock()
        if clock is None:
            return False

        add_button = self._find_control(
            clock, "AddTimerButton", "Button"
        )

        if not self._click(add_button):
            print("Could not click Add new timer.")
            return False

        # The duration editor is a popup, not a child of the
        # main Clock content window.
        time.sleep(0.4)
        dialog = self._find_timer_dialog()

        if dialog is None:
            print("Timer duration dialog was not found.")
            return False

        if not self._set_timer_duration(
            dialog, hours, minutes, seconds
        ):
            return False

        if not self._save_timer(dialog):
            return False

        # Reacquire the inner window after the dialog closes.
        time.sleep(0.5)
        clock = self._find_clock()

        if clock is None:
            return False

        timer_card = self._find_new_timer(
            clock, hours, minutes, seconds
        )

        if timer_card is None:
            print("Could not identify the newly created timer.")
            return False

        return self._start_timer(timer_card)

    # =========================================================
    # FIND TIMER DIALOG
    # =========================================================

    def _find_timer_dialog(self):
        desktop = Desktop(backend="uia")

        # Prefer a popup that actually contains DurationPicker.
        for window in desktop.windows():
            try:
                if self._find_control(
                    window, "DurationPicker", "Custom"
                ) is not None:
                    return window
            except Exception:
                continue

        # Some Clock versions expose the editor under PopupHost.
        for window in desktop.windows():
            try:
                if "popup" in window.window_text().lower():
                    if self._find_control(
                        window, "DurationPicker", "Custom"
                    ) is not None:
                        return window
            except Exception:
                continue

        return None

    # =========================================================
    # SET DURATION
    # =========================================================

    def _set_timer_duration(self, dialog, hours, minutes, seconds):
        picker = self._find_control(
            dialog, "DurationPicker", "Custom"
        )

        if picker is None:
            print("DurationPicker not found.")
            return False

        for unit, value in [
            ("hours", hours),
            ("minutes", minutes),
            ("seconds", seconds),
        ]:
            if not self._set_picker_value(picker, unit, value):
                return False

        print("Timer duration configured.")
        return True

    def _set_picker_value(self, picker, unit_name, target_value):
        if target_value == 0:
            return True

        unit_control = None

        for control in picker.descendants(control_type="Custom"):
            try:
                if (
                    control.window_text().strip().lower()
                    == unit_name
                ):
                    unit_control = control
                    break
            except Exception:
                continue

        if unit_control is None:
            print(f"{unit_name} picker not found.")
            return False

        buttons = unit_control.descendants(control_type="Button")

        if not buttons:
            print(f"No buttons found for {unit_name}.")
            return False

        # Previously inspected Clock UI: first button increases.
        increase_button = buttons[0]

        for _ in range(target_value):
            if not self._click(increase_button):
                print(f"Could not increase {unit_name}.")
                return False

        return True

    # =========================================================
    # SAVE TIMER
    # =========================================================

    def _save_timer(self, dialog):
        save_button = self._find_control(
            dialog, "PrimaryButton", "Button"
        )

        if save_button is None:
            for button in dialog.descendants(control_type="Button"):
                try:
                    if button.window_text().strip().lower() == "save":
                        save_button = button
                        break
                except Exception:
                    continue

        if save_button is None:
            print("Save button not found.")
            return False

        if not self._click(save_button):
            print("Could not save timer.")
            return False

        print("Timer saved.")
        return True

    # =========================================================
    # FIND THE NEW TIMER CARD
    # =========================================================

    def _find_new_timer(self, clock, hours, minutes, seconds):
        expected_parts = []

        if hours:
            expected_parts.append(
                f"{hours} hour" + ("s" if hours != 1 else "")
            )
        if minutes:
            expected_parts.append(
                f"{minutes} minute" + ("s" if minutes != 1 else "")
            )
        if seconds:
            expected_parts.append(
                f"{seconds} second" + ("s" if seconds != 1 else "")
            )

        expected_text = " ".join(expected_parts).lower()

        cards = clock.descendants(control_type="DataItem")

        matches = []

        for card in cards:
            try:
                if card.element_info.automation_id != "TimerViewGrid":
                    continue

                name = card.window_text().strip().lower()

                if (
                    "not started" in name
                    and expected_text in name
                ):
                    matches.append(card)

            except Exception:
                continue

        if matches:
            print("New timer card found:", matches[-1].window_text())
            return matches[-1]

        return None

    # =========================================================
    # START TIMER
    # =========================================================

    def _start_timer(self, timer_card):
        start_button = self._find_control(
            timer_card, "TimerPlayPauseButton", "Button"
        )

        if start_button is None:
            print("TimerPlayPauseButton not found.")
            return False

        try:
            button_name = start_button.window_text().strip().lower()
        except Exception:
            button_name = ""

        # Avoid toggling an already-running timer off.
        if "pause" in button_name:
            print("Timer is already running.")
            return True

        if not self._click(start_button):
            print("Could not start timer.")
            return False

        time.sleep(0.3)

        # Check the actual button state once.
        clock = self._find_clock()
        if clock is not None:
            cards = clock.descendants(control_type="DataItem")

            for card in cards:
                try:
                    if card.element_info.automation_id != "TimerViewGrid":
                        continue

                    name = card.window_text().strip().lower()

                    # Identify the same duration card.
                    if not any(
                        part in name
                        for part in ["not started", "running"]
                    ):
                        continue

                    button = self._find_control(
                        card, "TimerPlayPauseButton", "Button"
                    )

                    if button is not None:
                        state = button.window_text().strip().lower()

                        if "pause" in state:
                            print("Timer started successfully.")
                            return True

                except Exception:
                    continue

        # Clicking the Start button is the primary action.
        # If the UI does not expose the changed label immediately,
        # do not click again and accidentally toggle the timer.
        print("Start command sent; running state could not be confirmed.")
        return True
