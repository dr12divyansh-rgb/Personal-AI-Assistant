
import os
import re
import stat
import time
import hashlib
import tempfile
import uuid

from pathlib import Path
from datetime import datetime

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

        self.locations = {
            "desktop": self.desktop,
            "documents": self.documents,
            "downloads": self.downloads,
            "pictures": self.pictures,
            "videos": self.videos,
            "music": self.music
        }

        self.search_locations = list(
            self.locations.values()
        )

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

        # Supported text file formats
        self.allowed_extensions = {
            ".txt", ".md", ".csv", ".log"
        }

        # Allowed formats for opening documents
        self.open_extensions = {
            ".txt", ".md", ".csv", ".log",
            ".pdf", ".docx", ".xlsx", ".pptx",
            ".doc", ".xls", ".ppt",
            ".png", ".jpg", ".jpeg", ".gif",
            ".bmp", ".webp", ".mp3", ".wav",
            ".mp4", ".mkv"
        }

        # Maximum editable file size: 1 MB
        self.max_file_size = 1024 * 1024

        # Maximum characters read aloud
        self.max_speech_length = 1500

        # Store backups outside the Git repository
        local_app_data = Path(
            os.environ.get(
                "LOCALAPPDATA",
                str(self.home / "AppData" / "Local")
            )
        )

        self.backup_directory = (
            local_app_data
            / "September"
            / "FileBackups"
        )

        self.backup_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        # Current session edit history
        self.edit_history = []

        # Pending edit confirmation
        self.pending_edit = None

        # Confirmation expires after 120 seconds
        self.confirmation_timeout = 120

        print("[FileSkill] Local file system initialized.")
        print(f"[FileSkill] Desktop: {self.desktop}")
        print(f"[FileSkill] Documents: {self.documents}")
        print(f"[FileSkill] Backups: {self.backup_directory}")

    # =====================================================
    # COMMAND DETECTION
    # =====================================================

    def is_edit_command(self, query):

        return bool(
            re.match(
                r"^(?:write|append|replace)\b",
                query.strip(),
                re.IGNORECASE
            )
        )

    def has_pending_edit(self):

        if self.pending_edit:

            elapsed = (
                time.monotonic()
                - self.pending_edit["created"]
            )

            if elapsed > self.confirmation_timeout:
                self.pending_edit = None

        return self.pending_edit is not None

    def can_handle(self, query):

        query = query.strip().lower()

        if self.has_pending_edit():
            if query in {
                "yes", "confirm", "no", "cancel"
            }:
                return True

        patterns = [

            r"^(find|search for|locate)\s+"
            r"(?:my\s+)?(?:the\s+)?(?:file|folder)\b",

            r"^open\s+(?:my\s+)?(?:the\s+)?"
            r"(?:file|folder)\b",

            r"^(create|make)\s+(?:a\s+)?"
            r"(?:new\s+)?(?:file|folder)\b",

            r"^(open|show)\s+(?:my\s+)?"
            r"(desktop|documents|downloads|"
            r"pictures|videos|music)$",

            r"^open\s+(?:the\s+)?last\s+(file|folder)$",

            r"^read\s+(?:the\s+)?"
            r"(?:last\s+file|file\b)",

            r"^show\s+(?:the\s+)?content\s+of\s+",

            r"^write\b.*\b(?:in|to|into)\s+"
            r"(?:the\s+)?(?:last\s+file|file\b)",

            r"^append\b.*\bto\s+"
            r"(?:the\s+)?(?:last\s+file|file\b)",

            r"^replace\b.*\bwith\b.*\bin\s+"
            r"(?:the\s+)?(?:last\s+file|file\b)",

            r"^count\s+words\s+in\s+",

            r"^find\s+(?:the\s+)?word\s+",

            r"^show\s+(?:the\s+)?details\s+of\s+",

            r"^undo\s+(?:the\s+)?last\s+"
            r"(?:file\s+)?edit$",

            r"^confirm\s+(?:the\s+)?file\s+edit$",

            r"^cancel\s+(?:the\s+)?file\s+edit$"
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
        normalized = query.lower()

        try:

            # Confirmation
            if normalized in {
                "yes",
                "confirm",
                "confirm file edit",
                "confirm the file edit"
            }:

                self._confirm_edit()
                return

            # Cancellation
            if normalized in {
                "no",
                "cancel",
                "cancel file edit",
                "cancel the file edit"
            }:

                self.pending_edit = None

                speak("File edit cancelled.")
                return

            # Cancel previous pending edit when another
            # file command is received.
            if self.has_pending_edit():

                self.pending_edit = None

                speak(
                    "The previous pending edit was cancelled."
                )

            # Undo
            if re.fullmatch(
                r"undo\s+(?:the\s+)?last\s+"
                r"(?:file\s+)?edit",
                query,
                re.IGNORECASE
            ):

                self._undo_edit()
                return

            # Open last file or folder
            match = re.fullmatch(
                r"open\s+(?:the\s+)?last\s+(file|folder)",
                query,
                re.IGNORECASE
            )

            if match:

                self._open_last(match.group(1))
                return

            # Open common directory
            match = re.fullmatch(
                r"(?:open|show)\s+(?:my\s+)?"
                r"(desktop|documents|downloads|"
                r"pictures|videos|music)",
                query,
                re.IGNORECASE
            )

            if match:

                self._open_path(
                    self._get_location(match.group(1))
                )

                return

            # Create file or folder
            match = re.fullmatch(
                r"(?:create|make)\s+(?:a\s+)?"
                r"(?:new\s+)?(file|folder)\s+(.+)",
                query,
                re.IGNORECASE
            )

            if match:

                self._create_item(
                    match.group(1).lower(),
                    match.group(2)
                )

                return

            # Read file
            match = re.fullmatch(
                r"read\s+(.+)",
                query,
                re.IGNORECASE
            )

            if match:

                self._read_file(
                    match.group(1),
                    aloud=True
                )

                return

            # Show content
            match = re.fullmatch(
                r"show\s+(?:the\s+)?content\s+of\s+(.+)",
                query,
                re.IGNORECASE
            )

            if match:

                self._read_file(
                    match.group(1),
                    aloud=False
                )

                return

            # Write content
            match = re.fullmatch(
                r"write\s+(.+)\s+(?:in|to|into)\s+"
                r"((?:the\s+)?(?:last\s+file|file\s+.+))",
                query,
                re.IGNORECASE | re.DOTALL
            )

            if match:

                self._write_file(
                    match.group(2),
                    match.group(1)
                )

                return

            # Append content
            match = re.fullmatch(
                r"append\s+(.+)\s+to\s+"
                r"((?:the\s+)?(?:last\s+file|file\s+.+))",
                query,
                re.IGNORECASE | re.DOTALL
            )

            if match:

                self._append_file(
                    match.group(2),
                    match.group(1)
                )

                return

            # Replace content
            match = re.fullmatch(
                r"replace\s+(.+?)\s+with\s+(.+)\s+in\s+"
                r"((?:the\s+)?(?:last\s+file|file\s+.+))",
                query,
                re.IGNORECASE | re.DOTALL
            )

            if match:

                self._replace_content(
                    match.group(3),
                    match.group(1),
                    match.group(2)
                )

                return

            # Count words
            match = re.fullmatch(
                r"count\s+words\s+in\s+(.+)",
                query,
                re.IGNORECASE
            )

            if match:

                self._count_words(match.group(1))
                return

            # Search within file
            match = re.fullmatch(
                r"find\s+(?:the\s+)?word\s+(.+?)\s+in\s+(.+)",
                query,
                re.IGNORECASE
            )

            if match:

                self._find_word(
                    match.group(2),
                    match.group(1)
                )

                return

            # File details
            match = re.fullmatch(
                r"show\s+(?:the\s+)?details\s+of\s+(.+)",
                query,
                re.IGNORECASE
            )

            if match:

                self._show_details(match.group(1))
                return

            # Find or open file/folder
            match = re.fullmatch(
                r"(find|search for|locate|open)\s+"
                r"(?:my\s+)?(?:the\s+)?"
                r"(file|folder)\s+(.+)",
                query,
                re.IGNORECASE
            )

            if match:

                self._find_item(
                    match.group(3),
                    match.group(2).lower(),
                    open_item=(
                        match.group(1).lower() == "open"
                    )
                )

                return

            speak(
                "Please provide a valid file command."
            )

        except Exception as error:

            print("[FileSkill] Error:", error)

            speak(
                "I encountered an error while "
                "processing the file."
            )

    # =====================================================
    # LOCATION MANAGEMENT
    # =====================================================

    def _get_location(self, name):

        return self.locations.get(
            name.lower().strip()
        )

    def _extract_location(self, description):

        match = re.search(
            r"\s+(?:in|on|from)\s+"
            r"(?:my\s+)?(?:the\s+)?"
            r"(desktop|documents|downloads|"
            r"pictures|videos|music)$",
            description,
            re.IGNORECASE
        )

        if match:

            location = self._get_location(
                match.group(1)
            )

            description = description[:match.start()]

            return description, location

        return description, None

    # =====================================================
    # CLEAN AND VALIDATE NAME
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

        name = re.sub(
            r"\s+dot\s+",
            ".",
            name,
            flags=re.IGNORECASE
        )

        return name.strip().strip("\"'")

    def _valid_name(self, name):

        if not name or name in {".", ".."}:
            return False

        if re.search(
            r'[<>:"/\\|?*\x00-\x1f]',
            name
        ):
            return False

        if name.endswith((" ", ".")):
            return False

        reserved = {
            "CON", "PRN", "AUX", "NUL",
            "CONIN$", "CONOUT$"
        }

        reserved.update(
            f"COM{i}" for i in range(1, 10)
        )

        reserved.update(
            f"LPT{i}" for i in range(1, 10)
        )

        return (
            name.split(".")[0].rstrip().upper()
            not in reserved
        )

    # =====================================================
    # PATH SAFETY
    # =====================================================

    def _is_link(self, path):

        try:

            attributes = getattr(
                path.lstat(),
                "st_file_attributes",
                0
            )

            return (
                path.is_symlink()
                or bool(
                    attributes
                    & stat.FILE_ATTRIBUTE_REPARSE_POINT
                )
            )

        except OSError:

            return False

    def _is_allowed_path(self, path):

        try:

            path = Path(path)

            resolved = path.resolve()

            for location in self.search_locations:

                if self._is_link(location):
                    continue

                root = location.resolve()

                if not resolved.is_relative_to(root):
                    continue

                relative = resolved.relative_to(root)

                if any(
                    part.lower() in self.ignored_folders
                    for part in relative.parts
                ):
                    return False

                # Reject links and junctions in the path.
                current = path

                while current != current.parent:

                    if self._is_link(current):
                        return False

                    if current == location:
                        break

                    current = current.parent

                return True

            return False

        except (OSError, ValueError, RuntimeError):

            return False

    # =====================================================
    # SEARCH FILES AND FOLDERS
    # =====================================================

    def _search(
        self,
        name,
        item_type,
        locations=None
    ):

        name = self._clean_name(name).casefold()

        if not name:
            return []

        if locations is None:
            locations = self.search_locations

        exact_matches = []
        partial_matches = []
        seen = set()

        for location in locations:

            if (
                location is None
                or not location.is_dir()
                or not self._is_allowed_path(location)
            ):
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
                    and not self._is_link(
                        Path(root) / directory
                    )
                ]

                items = (
                    files
                    if item_type == "file"
                    else directories
                )

                for item in items:

                    path = Path(root) / item

                    item_name = item.casefold()
                    item_stem = path.stem.casefold()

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

                    if not self._is_allowed_path(path):
                        continue

                    key = str(path).casefold()

                    if key in seen:
                        continue

                    seen.add(key)

                    if exact:
                        exact_matches.append(path)
                    else:
                        partial_matches.append(path)

        return exact_matches or partial_matches

    # =====================================================
    # DISPLAY SEARCH RESULTS
    # =====================================================

    def _display_results(self, results):

        print("\n" + "=" * 50)
        print("SEARCH RESULTS")
        print("=" * 50)

        for i, path in enumerate(results[:10], 1):

            print(f"{i}. {path}")

        print(f"Total matches: {len(results)}")
        print("=" * 50)

        self.context.set(
            "file_search_results",
            [str(path) for path in results]
        )

    # =====================================================
    # FIND FILE OR FOLDER
    # =====================================================

    def _find_item(
        self,
        name,
        item_type,
        open_item=False
    ):

        name, location = self._extract_location(name)

        name = self._clean_name(name)

        locations = (
            [location]
            if location is not None
            else None
        )

        results = self._search(
            name,
            item_type,
            locations
        )

        if not results:

            speak(
                f"I couldn't find {name} "
                "in your local folders."
            )

            return

        self._display_results(results)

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
    # RESOLVE FILE FOR EDITING OR READING
    # =====================================================

    def _resolve_file(self, description):

        description = description.strip()

        description = re.sub(
            r"^the\s+",
            "",
            description,
            flags=re.IGNORECASE
        )

        if description.lower() == "last file":

            saved = self.context.get("last_file")

            if not saved:

                speak("No previous file is available.")
                return None

            path = Path(saved)

            if (
                not path.is_file()
                or not self._is_allowed_path(path)
            ):

                speak(
                    "The previous file is unavailable."
                )

                return None

            return path

        description = re.sub(
            r"^file\s+",
            "",
            description,
            flags=re.IGNORECASE
        )

        description, location = (
            self._extract_location(description)
        )

        name = self._clean_name(description)

        results = self._search(
            name,
            "file",
            [location] if location else None
        )

        if not results:

            speak(f"I couldn't find the file {name}.")
            return None

        if len(results) > 1:

            self._display_results(results)

            speak(
                "Multiple matching files were found. "
                "Please specify the exact file."
            )

            return None

        path = results[0]

        self._remember_path(path)

        return path

    # =====================================================
    # CONTEXT MANAGEMENT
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

        if (
            path is None
            or not path.exists()
            or not self._is_allowed_path(path)
        ):

            speak(
                "That local file or folder is unavailable."
            )

            return

        if (
            path.is_file()
            and path.suffix.lower()
            not in self.open_extensions
        ):

            speak(
                "Opening this file format is restricted."
            )

            return

        os.startfile(str(path))

        self._remember_path(path)

        print(f"Opened: {path}")

        speak(f"Opening {path.name}.")

    def _open_last(self, item_type):

        key = (
            "last_file"
            if item_type.lower() == "file"
            else "last_folder"
        )

        saved = self.context.get(key)

        if not saved:

            speak(
                "I haven't accessed a matching item yet."
            )

            return

        self._open_path(Path(saved))

    # =====================================================
    # CREATE FILE OR FOLDER
    # =====================================================

    def _create_item(self, item_type, description):

        description, location = (
            self._extract_location(description)
        )

        if location is None:
            location = self.desktop

        name = self._clean_name(description)

        if not self._valid_name(name):

            speak("Please provide a valid name.")
            return

        if item_type == "file":

            if not Path(name).suffix:
                name += ".txt"

            if (
                Path(name).suffix.lower()
                not in self.allowed_extensions
            ):

                speak(
                    "Currently I can create text, "
                    "markdown, CSV and log files."
                )

                return

        if (
            not location.is_dir()
            or not self._is_allowed_path(location)
        ):

            speak(
                "The local destination folder is unavailable."
            )

            return

        path = location / name

        if path.exists():

            speak(f"{name} already exists.")
            return

        try:

            if item_type == "folder":

                path.mkdir(exist_ok=False)

            else:

                with path.open("x", encoding="utf-8"):
                    pass

        except FileExistsError:

            speak(f"{name} already exists.")
            return

        self._remember_path(path)

        print(f"\n{item_type.upper()} CREATED")
        print(f"Name: {name}")
        print(f"Location: {path}")

        speak(
            f"I created {name} "
            f"in your local {location.name} folder."
        )

    # =====================================================
    # VALIDATE TEXT FILE
    # =====================================================

    def _validate_text_file(self, path):

        if path is None:
            return False

        if (
            not path.is_file()
            or not self._is_allowed_path(path)
        ):

            speak("The file is unavailable.")
            return False

        if (
            path.suffix.lower()
            not in self.allowed_extensions
        ):

            speak(
                "This file format is not supported "
                "for text editing yet."
            )

            return False

        if path.stat().st_size > self.max_file_size:

            speak(
                "The file exceeds the current "
                "one megabyte size limit."
            )

            return False

        return True

    # =====================================================
    # READ TEXT WITH ENCODING DETECTION
    # =====================================================

    def _load_text(self, path):

        if not self._validate_text_file(path):
            return None

        with path.open("rb") as file:

            raw = file.read(self.max_file_size + 1)

        if len(raw) > self.max_file_size:

            speak("The file is too large.")
            return None

        # Preserve common Windows text encodings.
        if raw.startswith(b"\xff\xfe"):

            encoding = "utf-16-le"
            bom = b"\xff\xfe"

        elif raw.startswith(b"\xfe\xff"):

            encoding = "utf-16-be"
            bom = b"\xfe\xff"

        elif raw.startswith(b"\xef\xbb\xbf"):

            encoding = "utf-8"
            bom = b"\xef\xbb\xbf"

        else:

            encoding = "utf-8"
            bom = b""

        try:

            content = raw[len(bom):].decode(encoding)

        except UnicodeDecodeError:

            speak(
                "I couldn't recognize the text encoding. "
                "Please save the file as UTF-8 first."
            )

            return None

        if "\x00" in content:

            speak("This does not appear to be a text file.")
            return None

        return {
            "raw": raw,
            "content": content,
            "encoding": encoding,
            "bom": bom
        }

    # =====================================================
    # READ FILE
    # =====================================================

    def _read_file(self, description, aloud=True):

        path = self._resolve_file(description)

        data = self._load_text(path)

        if data is None:
            return

        content = data["content"]

        if not content.strip():

            speak(f"{path.name} is empty.")
            return

        print("\n" + "=" * 50)
        print(f"FILE: {path.name}")
        print("=" * 50)
        print(content)
        print("=" * 50)

        if aloud:

            if len(content) > self.max_speech_length:

                speak(
                    content[:self.max_speech_length]
                )

                speak(
                    "The remaining content is "
                    "displayed in the terminal."
                )

            else:

                speak(content)

        else:

            speak(
                f"The content of {path.name} "
                "is displayed in the terminal."
            )

    # =====================================================
    # CONTENT HASH
    # =====================================================

    def _hash(self, data):

        return hashlib.sha256(data).hexdigest()

    # =====================================================
    # BACKUP FILE
    # =====================================================

    def _create_backup(self, path, raw):

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        unique_id = uuid.uuid4().hex[:12]

        backup_name = (
            f"{timestamp}_{unique_id}_{path.name}.bak"
        )

        backup_path = (
            self.backup_directory / backup_name
        )

        with backup_path.open("xb") as file:

            file.write(raw)

        print(f"Backup created: {backup_path}")

        return backup_path

    # =====================================================
    # ATOMIC FILE REPLACEMENT
    # =====================================================

    def _atomic_write(
        self,
        path,
        new_raw,
        expected_hash
    ):

        if not self._validate_text_file(path):
            raise ValueError("File validation failed.")

        if len(new_raw) > self.max_file_size:
            raise ValueError("New content is too large.")

        temporary_path = None

        try:

            # Create temporary file in the same directory.
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                prefix=".september_",
                suffix=".tmp",
                delete=False
            ) as file:

                temporary_path = Path(file.name)

                file.write(new_raw)
                file.flush()
                os.fsync(file.fileno())

            # Check for changes made by another application.
            if not self._is_allowed_path(path):
                raise ValueError("Unsafe file location.")

            if self._hash(path.read_bytes()) != expected_hash:

                raise RuntimeError(
                    "The file changed before the edit."
                )

            # Preserve basic file permissions.
            os.chmod(
                temporary_path,
                stat.S_IMODE(path.stat().st_mode)
            )

            # Replace the file only after writing succeeds.
            os.replace(temporary_path, path)

            # Verify the resulting content.
            if path.read_bytes() != new_raw:

                raise RuntimeError(
                    "File verification failed."
                )

        finally:

            if (
                temporary_path is not None
                and temporary_path.exists()
            ):

                temporary_path.unlink()

    # =====================================================
    # PREPARE FILE EDIT
    # =====================================================

    def _prepare_edit(
        self,
        path,
        data,
        new_content,
        operation,
        confirmation=True
    ):

        new_raw = (
            data["bom"]
            + new_content.encode(data["encoding"])
        )

        if len(new_raw) > self.max_file_size:

            speak(
                "The new content exceeds the size limit."
            )

            return

        if new_raw == data["raw"]:

            speak("No changes are necessary.")
            return

        edit = {
            "path": path,
            "old_raw": data["raw"],
            "new_raw": new_raw,
            "operation": operation,
            "created": time.monotonic()
        }

        if confirmation:

            self.pending_edit = edit

            print("\n" + "=" * 50)
            print("PENDING FILE EDIT")
            print(f"File: {path}")
            print(f"Operation: {operation}")
            print("\nNew content preview:")
            print(new_content[:1000])
            print("=" * 50)

            speak(
                f"This will modify {path.name}. "
                "Say confirm file edit to proceed, "
                "or cancel file edit."
            )

        else:

            self._apply_edit(edit)

    # =====================================================
    # APPLY FILE EDIT
    # =====================================================

    def _apply_edit(self, edit):

        path = edit["path"]

        if not self._validate_text_file(path):
            return

        old_raw = edit["old_raw"]
        new_raw = edit["new_raw"]

        expected_hash = self._hash(old_raw)

        if self._hash(path.read_bytes()) != expected_hash:

            speak(
                "The file has changed since I prepared "
                "the edit. Please repeat your command."
            )

            return

        backup = self._create_backup(path, old_raw)

        try:

            self._atomic_write(
                path,
                new_raw,
                expected_hash
            )

        except Exception as error:

            print("Edit failed:", error)
            print(f"Backup retained: {backup}")

            speak(
                "I couldn't complete the edit. "
                "The backup has been retained."
            )

            return

        self.edit_history.append({
            "path": path,
            "backup": backup,
            "new_hash": self._hash(new_raw),
            "operation": edit["operation"]
        })

        self._remember_path(path)

        print(f"Edit verified: {path}")

        speak(
            f"I successfully updated {path.name}. "
            "A backup has been saved."
        )

    # =====================================================
    # CONFIRM EDIT
    # =====================================================

    def _confirm_edit(self):

        if not self.has_pending_edit():

            speak(
                "There is no pending file edit to confirm."
            )

            return

        edit = self.pending_edit

        self.pending_edit = None

        self._apply_edit(edit)

    # =====================================================
    # WRITE FILE
    # =====================================================

    def _write_file(self, description, content):

        path = self._resolve_file(description)

        data = self._load_text(path)

        if data is None:
            return

        # Require confirmation if existing content
        # would be overwritten.
        confirmation = bool(data["content"])

        self._prepare_edit(
            path,
            data,
            content,
            "write",
            confirmation=confirmation
        )

    # =====================================================
    # APPEND FILE
    # =====================================================

    def _append_file(self, description, content):

        path = self._resolve_file(description)

        data = self._load_text(path)

        if data is None:
            return

        old_content = data["content"]

        # Preserve the existing line ending style.
        newline = (
            "\r\n"
            if "\r\n" in old_content
            else "\n"
        )

        separator = ""

        if (
            old_content
            and not old_content.endswith(("\n", "\r"))
        ):

            separator = newline

        new_content = (
            old_content
            + separator
            + content
        )

        self._prepare_edit(
            path,
            data,
            new_content,
            "append",
            confirmation=False
        )

    # =====================================================
    # REPLACE CONTENT
    # =====================================================

    def _replace_content(
        self,
        description,
        old_text,
        new_text
    ):

        path = self._resolve_file(description)

        data = self._load_text(path)

        if data is None:
            return

        content = data["content"]

        pattern = re.compile(
            re.escape(old_text),
            re.IGNORECASE
        )

        updated_content, count = pattern.subn(
            lambda match: new_text,
            content
        )

        if count == 0:

            speak(
                f"I couldn't find {old_text} "
                f"in {path.name}."
            )

            return

        print(f"Occurrences to replace: {count}")

        speak(
            f"I found {count} matching occurrences."
        )

        self._prepare_edit(
            path,
            data,
            updated_content,
            "replace",
            confirmation=True
        )

    # =====================================================
    # COUNT WORDS
    # =====================================================

    def _count_words(self, description):

        path = self._resolve_file(description)

        data = self._load_text(path)

        if data is None:
            return

        content = data["content"]

        words = len(content.split())
        characters = len(content)
        lines = len(content.splitlines())

        print(f"\nFile: {path.name}")
        print(f"Words: {words}")
        print(f"Characters: {characters}")
        print(f"Lines: {lines}")

        speak(
            f"{path.name} contains {words} words, "
            f"{characters} characters "
            f"and {lines} lines."
        )

    # =====================================================
    # FIND WORD INSIDE FILE
    # =====================================================

    def _find_word(self, description, word):

        path = self._resolve_file(description)

        data = self._load_text(path)

        if data is None:
            return

        pattern = re.compile(
            r"(?<!\w)" + re.escape(word) + r"(?!\w)",
            re.IGNORECASE
        )

        matches = list(
            pattern.finditer(data["content"])
        )

        if not matches:

            speak(
                f"I couldn't find {word} "
                f"in {path.name}."
            )

            return

        print(f"\nSearch term: {word}")
        print(f"Total occurrences: {len(matches)}")

        for i, line in enumerate(
            data["content"].splitlines(),
            1
        ):

            if pattern.search(line):

                print(f"Line {i}: {line}")

        speak(
            f"I found {word} {len(matches)} times "
            f"in {path.name}."
        )

    # =====================================================
    # SHOW FILE DETAILS
    # =====================================================

    def _show_details(self, description):

        path = self._resolve_file(description)

        if path is None:
            return

        details = path.stat()

        size_kb = details.st_size / 1024

        created_timestamp = getattr(
            details,
            "st_birthtime",
            details.st_ctime
        )

        created = datetime.fromtimestamp(
            created_timestamp
        ).strftime("%d %B %Y, %I:%M %p")

        modified = datetime.fromtimestamp(
            details.st_mtime
        ).strftime("%d %B %Y, %I:%M %p")

        print("\n" + "=" * 50)
        print("FILE DETAILS")
        print("=" * 50)
        print(f"Name: {path.name}")
        print(f"Location: {path}")
        print(f"Extension: {path.suffix}")
        print(f"Size: {details.st_size} bytes")
        print(f"Created: {created}")
        print(f"Modified: {modified}")
        print("=" * 50)

        speak(
            f"{path.name} is {size_kb:.2f} kilobytes. "
            f"It was last modified on {modified}. "
            "Full details are displayed in the terminal."
        )

    # =====================================================
    # UNDO LAST EDIT
    # =====================================================

    def _undo_edit(self):

        if not self.edit_history:

            speak(
                "There are no edits to undo "
                "in this session."
            )

            return

        edit = self.edit_history[-1]

        path = edit["path"]
        backup = edit["backup"]

        if not self._validate_text_file(path):
            return

        if not backup.is_file():

            speak("The backup file is unavailable.")
            return

        current_raw = path.read_bytes()

        if self._hash(current_raw) != edit["new_hash"]:

            speak(
                "The file was modified after my last edit. "
                "I won't overwrite those changes."
            )

            return

        original_raw = backup.read_bytes()

        # Also back up the current version before undoing.
        self._create_backup(path, current_raw)

        self._atomic_write(
            path,
            original_raw,
            edit["new_hash"]
        )

        self.edit_history.pop()

        self._remember_path(path)

        speak(
            f"I have undone the last edit to {path.name}."
        )
