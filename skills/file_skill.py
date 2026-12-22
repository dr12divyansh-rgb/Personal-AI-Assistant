
import os
import re
from pathlib import Path

from core.base_skill import BaseSkill
from speech.speech import speak


class FileSkill(BaseSkill):

    def __init__(self, context):

        self.context = context
        self.home = Path.home()

        # Local PC directories only
        self.desktop = self.home / "Desktop"
        self.documents = self.home / "Documents"
        self.downloads = self.home / "Downloads"
        self.pictures = self.home / "Pictures"
        self.videos = self.home / "Videos"
        self.music = self.home / "Music"

        # Initial search locations
        self.search_locations = [
            self.desktop,
            self.documents,
            self.downloads,
            self.pictures,
            self.videos,
            self.music
        ]

        # Ignore unnecessary directories
        self.ignored_folders = {
            ".git",
            ".venv",
            "venv",
            "node_modules",
            "__pycache__",
            "appdata",
            "onedrive",
            "$recycle.bin",
            "system volume information"
        }

        print("[FileSkill] Local PC file system initialized.")
        print(f"[FileSkill] Desktop: {self.desktop}")
        print(f"[FileSkill] Documents: {self.documents}")
        print(f"[FileSkill] Downloads: {self.downloads}")

    # =====================================================
    # COMMAND DETECTION
    # =====================================================

    def can_handle(self, query):

        query = query.lower().strip()

        patterns = [
            r"^(find|search for|locate)\s+(?:my\s+)?(?:the\s+)?(?:file|folder)\b",
            r"^open\s+(?:my\s+)?(?:the\s+)?(?:file|folder)\b",
            r"^(create|make)\s+(?:a\s+)?(?:new\s+)?(?:file|folder)\b",
            r"^open\s+(?:my\s+)?(?:desktop|documents|downloads|pictures|videos|music)$",
            r"^open\s+(?:the\s+)?last\s+(?:file|folder)$",
            r"^show\s+(?:my\s+)?(?:desktop|documents|downloads)$"
        ]

        return any(
            re.search(pattern, query)
            for pattern in patterns
        )

    # =====================================================
    # MAIN HANDLER
    # =====================================================

    def handle(self, query):

        query = query.strip()

        try:

            # Open last accessed file or folder
            if re.fullmatch(
                r"open\s+(?:the\s+)?last\s+(file|folder)",
                query,
                re.IGNORECASE
            ):

                self._open_last(query)
                return

            # Open common directories
            match = re.fullmatch(
                r"(?:open|show)\s+(?:my\s+)?"
                r"(desktop|documents|downloads|pictures|videos|music)",
                query,
                re.IGNORECASE
            )

            if match:

                folder = self._get_location(match.group(1))

                self._open_path(folder)
                return

            # Create file or folder
            match = re.match(
                r"^(?:create|make)\s+"
                r"(?:a\s+)?(?:new\s+)?"
                r"(file|folder)\s+"
                r"(.+)$",
                query,
                re.IGNORECASE
            )

            if match:

                item_type = match.group(1).lower()
                description = match.group(2)

                self._create_item(
                    item_type,
                    description
                )

                return

            # Search or open file/folder
            match = re.match(
                r"^(find|search for|locate|open)\s+"
                r"(?:my\s+)?(?:the\s+)?"
                r"(file|folder)\s+(.+)$",
                query,
                re.IGNORECASE
            )

            if match:

                action = match.group(1).lower()
                item_type = match.group(2).lower()
                name = match.group(3)

                self._find_item(
                    name,
                    item_type,
                    open_item=(action == "open")
                )

                return

            speak(
                "Please tell me which file or folder "
                "you want me to access."
            )

        except Exception as error:

            print("File skill error:", error)

            speak(
                "I encountered an error while accessing "
                "the file system."
            )

    # =====================================================
    # GET COMMON LOCATION
    # =====================================================

    def _get_location(self, name):

        locations = {
            "desktop": self.desktop,
            "documents": self.documents,
            "downloads": self.downloads,
            "pictures": self.pictures,
            "videos": self.videos,
            "music": self.music
        }

        return locations.get(
            name.lower().strip()
        )

    # =====================================================
    # CLEAN FILE OR FOLDER NAME
    # =====================================================

    def _clean_name(self, name):

        name = name.strip()

        name = re.sub(
            r"^(?:named|called)\s+",
            "",
            name,
            flags=re.IGNORECASE
        )

        name = re.sub(
            r"\s+please$",
            "",
            name,
            flags=re.IGNORECASE
        )

        # Convert spoken extensions
        # Example: notes dot txt -> notes.txt
        name = re.sub(
            r"\s+dot\s+",
            ".",
            name,
            flags=re.IGNORECASE
        )

        return name.strip().strip("\"'")

    # =====================================================
    # VALIDATE NEW FILE OR FOLDER NAME
    # =====================================================

    def _valid_name(self, name):

        if not name or name in {".", ".."}:
            return False

        if re.search(r'[<>:"/\\|?*\x00-\x1f]', name):
            return False

        if name.endswith((" ", ".")):
            return False

        reserved_names = {
            "CON", "PRN", "AUX", "NUL",
            "COM1", "COM2", "COM3", "COM4",
            "COM5", "COM6", "COM7", "COM8", "COM9",
            "LPT1", "LPT2", "LPT3", "LPT4",
            "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"
        }

        base_name = name.split(".")[0].upper()

        return base_name not in reserved_names

    # =====================================================
    # SEARCH FILES AND FOLDERS
    # =====================================================

    def _search(self, name, item_type, locations=None):

        name = self._clean_name(name).casefold()

        if not name:
            return []

        if locations is None:
            locations = self.search_locations

        exact_matches = []
        partial_matches = []
        seen = set()

        for location in locations:

            if location is None or not location.exists():
                continue

            for root, directories, files in os.walk(
                location,
                followlinks=False
            ):

                directories[:] = [
                    directory
                    for directory in directories
                    if directory.lower()
                    not in self.ignored_folders
                    and not directory.startswith(".")
                    and not (
                        Path(root) / directory
                    ).is_symlink()
                    and not getattr(
                        Path(root) / directory,
                        "is_junction",
                        lambda: False
                    )()
                ]

                items = (
                    files
                    if item_type == "file"
                    else directories
                )

                for item in items:

                    item_path = Path(root) / item

                    if item_path.is_symlink():
                        continue

                    item_name = item.casefold()
                    item_stem = item_path.stem.casefold()

                    exact = (
                        item_name == name
                        or (
                            item_type == "file"
                            and item_stem == name
                        )
                    )

                    partial = name in item_name

                    if not exact and not partial:
                        continue

                    path_key = str(item_path).casefold()

                    if path_key in seen:
                        continue

                    seen.add(path_key)

                    if exact:
                        exact_matches.append(item_path)
                    else:
                        partial_matches.append(item_path)

        # Prefer exact matches over partial matches
        return exact_matches or partial_matches

    # =====================================================
    # FIND FILE OR FOLDER
    # =====================================================

    def _find_item(self, name, item_type, open_item=False):

        locations = None

        # Support location-specific searches
        location_match = re.search(
            r"\s+(?:in|on|from)\s+"
            r"(?:my\s+)?(?:the\s+)?"
            r"(desktop|documents|downloads|"
            r"pictures|videos|music)$",
            name,
            re.IGNORECASE
        )

        if location_match:

            location = self._get_location(
                location_match.group(1)
            )

            locations = [location]

            name = name[:location_match.start()]

        name = self._clean_name(name)

        print(f"\nSearching for {item_type}: {name}")

        results = self._search(
            name,
            item_type,
            locations
        )

        if not results:

            speak(
                f"I couldn't find the {item_type} "
                f"named {name} in the local folders."
            )

            return

        print("\n" + "=" * 50)
        print("SEARCH RESULTS")
        print("=" * 50)

        for index, path in enumerate(results[:10], 1):

            print(f"{index}. {path}")

        print(f"\nTotal matches: {len(results)}")
        print("=" * 50)

        self.context.set(
            "file_search_results",
            [str(path) for path in results]
        )

        # Avoid opening the wrong file
        if len(results) > 1:

            speak(
                f"I found {len(results)} matching items. "
                "Please specify a more exact name or location."
            )

            return

        path = results[0]

        self._remember_path(path)

        if open_item:

            self._open_path(path)

        else:

            speak(
                f"I found {path.name} "
                f"inside {path.parent.name}."
            )

    # =====================================================
    # REMEMBER FILE OR FOLDER
    # =====================================================

    def _remember_path(self, path):

        if path.is_file():

            self.context.set(
                "last_file",
                str(path)
            )

        elif path.is_dir():

            self.context.set(
                "last_folder",
                str(path)
            )

    # =====================================================
    # OPEN FILE OR FOLDER
    # =====================================================

    def _open_path(self, path):

        if path is None or not path.exists():

            speak("That file or folder does not exist.")
            return

        # Prevent launching executable or script files
        blocked_extensions = {
            ".exe", ".bat", ".cmd", ".ps1",
            ".msi", ".vbs", ".js", ".scr",
            ".com", ".lnk", ".url", ".hta",
            ".reg", ".wsf", ".cpl", ".jar"
        }

        if (
            path.is_file()
            and path.suffix.lower() in blocked_extensions
        ):

            speak(
                "Opening executable or script files "
                "is restricted."
            )

            return

        os.startfile(str(path))

        self._remember_path(path)

        print(f"Opened: {path}")

        speak(f"Opening {path.name}.")

    # =====================================================
    # OPEN LAST ACCESSED ITEM
    # =====================================================

    def _open_last(self, query):

        key = (
            "last_file"
            if "file" in query.lower()
            else "last_folder"
        )

        saved_path = self.context.get(key)

        if not saved_path:

            speak(
                "I haven't accessed any matching "
                "file or folder yet."
            )

            return

        self._open_path(Path(saved_path))

    # =====================================================
    # CREATE FILE OR FOLDER
    # =====================================================

    def _create_item(self, item_type, description):

        # Default creation location: Local Desktop
        location = self.desktop

        location_match = re.search(
            r"\s+(?:in|on)\s+"
            r"(?:my\s+)?(?:the\s+)?"
            r"(desktop|documents|downloads|"
            r"pictures|videos|music)$",
            description,
            re.IGNORECASE
        )

        if location_match:

            location = self._get_location(
                location_match.group(1)
            )

            description = description[
                :location_match.start()
            ]

        name = self._clean_name(description)

        if not self._valid_name(name):

            speak(
                "Please provide a valid file or folder name."
            )

            return

        # Create plain text files by default
        if item_type == "file":

            if not Path(name).suffix:
                name += ".txt"

            allowed_extensions = {
                ".txt", ".md", ".csv", ".log"
            }

            if Path(name).suffix.lower() not in allowed_extensions:

                speak(
                    "Currently I can create text, markdown, "
                    "CSV and log files."
                )

                return

        if location is None or not location.is_dir():

            speak(
                "The local destination folder does not exist."
            )

            print(f"Invalid destination: {location}")

            return

        path = location / name

        if path.exists():

            speak(
                f"An item named {name} already exists."
            )

            return

        try:

            if item_type == "folder":

                path.mkdir(exist_ok=False)

            else:

                # Exclusive creation prevents overwriting
                with path.open("x", encoding="utf-8"):
                    pass

        except FileExistsError:

            speak(
                f"An item named {name} already exists."
            )

            return

        self._remember_path(path)

        print("\n" + "=" * 50)
        print(f"{item_type.upper()} CREATED")
        print(f"Name: {name}")
        print(f"Location: {path}")
        print("=" * 50)

        speak(
            f"I have created the {item_type} "
            f"{name} in your local {location.name} folder."
        )
