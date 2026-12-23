import os
import re
import stat
import hashlib
import tempfile
import uuid

from pathlib import Path
from datetime import datetime

from core.base_skill import BaseSkill
from speech.speech import speak
from skills.file_manager import FileManager


class FileSkill(BaseSkill):

    def __init__(self, context):

        self.context = context
        self.home = Path.home()

        # Local PC folders, not OneDrive
        self.locations = {
            "desktop": self.home / "Desktop",
            "documents": self.home / "Documents",
            "downloads": self.home / "Downloads",
            "pictures": self.home / "Pictures",
            "videos": self.home / "Videos",
            "music": self.home / "Music"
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

        self.text_extensions = {
            ".txt",
            ".md",
            ".csv",
            ".log"
        }

        self.allowed_extensions = {
            ".txt", ".md", ".csv", ".log",
            ".pdf", ".docx", ".xlsx", ".pptx",
            ".doc", ".xls", ".ppt",
            ".png", ".jpg", ".jpeg",
            ".gif", ".bmp", ".webp",
            ".mp3", ".wav", ".mp4", ".mkv"
        }

        self.max_file_size = 1024 * 1024
        self.max_read_chars = 1500

        # Automatic backup directory
        self.backup_directory = (
            Path(
                os.environ.get(
                    "LOCALAPPDATA",
                    str(self.home / "AppData" / "Local")
                )
            )
            / "September"
            / "FileBackups"
        )

        self.backup_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        self.edit_history = []

        self.file_manager = FileManager(self)

    # =====================================================
    # COMMAND DETECTION
    # =====================================================

    def can_handle(self, query):

        query = query.lower().strip()

        if self.file_manager.can_handle(query):
            return True

        patterns = [

            r"^(create|make)\s+(a\s+)?(new\s+)?(file|folder)\b",

            r"^(find|search for|search|locate)\s+(the\s+)?(file|folder)\b",

            r"^open\s+(the\s+)?(file|folder)\b",

            r"^open\s+(the\s+)?last\s+(file|folder)$",

            r"^(open|show)\s+(my\s+|the\s+)?"
            r"(desktop|documents|downloads|pictures|videos|music)$",

            r"^read\s+(the\s+)?(file|last file)\b",

            r"^show\s+(me\s+)?(the\s+)?contents?\s+of\b",

            r"^write\s+.+\s+(in|to|into)\s+(the\s+)?(file|last file)\b",

            r"^append\s+.+\s+to\s+(the\s+)?(file|last file)\b",

            r"^replace\s+.+\s+with\s+.+\s+in\s+(the\s+)?(file|last file)\b",

            r"^count\s+(the\s+)?words\s+in\b",

            r"^find\s+(the\s+)?word\b",

            r"^show\s+(me\s+)?(the\s+)?details\s+of\b",

            r"^undo\s+(the\s+)?last\s+(file\s+)?edit$"
        ]

        return any(
            re.search(pattern, query)
            for pattern in patterns
        )

    def is_edit_command(self, query):

        return bool(
            re.match(
                r"^(write|append|replace)\b",
                query.strip(),
                re.IGNORECASE
            )
        )

    # Kept for compatibility with the existing router.
    # File edits no longer wait for confirmation.
    def has_pending_edit(self):

        return False

    # =====================================================
    # HANDLE COMMAND
    # =====================================================

    def handle(self, query):

        query = query.strip()

        flags = re.IGNORECASE | re.DOTALL

        try:

            if self.file_manager.can_handle(query):

                self.file_manager.handle(query)
                return

            # Undo file edit
            if re.fullmatch(
                r"undo\s+(?:the\s+)?last\s+(?:file\s+)?edit",
                query,
                flags
            ):

                self._undo_edit()
                return

            # Create file or folder
            match = re.fullmatch(
                r"(?:create|make)\s+(?:a\s+)?"
                r"(?:new\s+)?(file|folder)\s+(.+)",
                query,
                flags
            )

            if match:

                self._create_item(
                    match.group(1).lower(),
                    match.group(2)
                )

                return

            # Open last file or folder
            match = re.fullmatch(
                r"open\s+(?:the\s+)?last\s+(file|folder)",
                query,
                flags
            )

            if match:

                self._open_last(
                    match.group(1).lower()
                )

                return

            # Open common Windows folders
            match = re.fullmatch(
                r"(?:open|show)\s+(?:my\s+|the\s+)?"
                r"(desktop|documents|downloads|pictures|videos|music)",
                query,
                flags
            )

            if match:

                location = match.group(1).lower()

                self._open_path(
                    self.locations[location]
                )

                return

            # Read file
            match = re.fullmatch(
                r"read\s+((?:the\s+)?(?:last file|file\s+.+))",
                query,
                flags
            )

            if match:

                self._read_file(match.group(1))
                return

            # Show file contents
            match = re.fullmatch(
                r"show\s+(?:me\s+)?(?:the\s+)?"
                r"contents?\s+of\s+(.+)",
                query,
                flags
            )

            if match:

                self._read_file(match.group(1))
                return

            # Write file directly
            match = re.fullmatch(
                r"write\s+(.+)\s+(?:in|to|into)\s+"
                r"((?:the\s+)?(?:last file|file\s+.+))",
                query,
                flags
            )

            if match:

                self._write_file(
                    match.group(2),
                    match.group(1)
                )

                return

            # Append directly
            match = re.fullmatch(
                r"append\s+(.+)\s+to\s+"
                r"((?:the\s+)?(?:last file|file\s+.+))",
                query,
                flags
            )

            if match:

                self._append_file(
                    match.group(2),
                    match.group(1)
                )

                return

            # Replace content directly
            match = re.fullmatch(
                r"replace\s+(.+?)\s+with\s+(.+)\s+in\s+"
                r"((?:the\s+)?(?:last file|file\s+.+))",
                query,
                flags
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
                r"count\s+(?:the\s+)?words\s+in\s+(.+)",
                query,
                flags
            )

            if match:

                self._count_words(match.group(1))
                return

            # Find word
            match = re.fullmatch(
                r"find\s+(?:the\s+)?word\s+(.+?)\s+in\s+(.+)",
                query,
                flags
            )

            if match:

                self._find_word(
                    match.group(2),
                    match.group(1)
                )

                return

            # File details
            match = re.fullmatch(
                r"show\s+(?:me\s+)?(?:the\s+)?details\s+of\s+(.+)",
                query,
                flags
            )

            if match:

                self._show_details(match.group(1))
                return

            # Find or open files and folders
            match = re.fullmatch(
                r"(find|search for|search|locate|open)\s+"
                r"(?:the\s+)?(file|folder)\s+(.+)",
                query,
                flags
            )

            if match:

                self._find_item(
                    match.group(2).lower(),
                    match.group(3),
                    open_item=match.group(1).lower() == "open"
                )

                return

            speak("I couldn't understand that file command.")

        except Exception as error:

            print("File operation error:", error)

            speak(
                "Something went wrong while "
                "performing the file operation."
            )

    # =====================================================
    # LOCATION AND NAME UTILITIES
    # =====================================================

    def _get_location(self, location):

        return self.locations.get(
            location.lower().strip()
        )

    def _extract_location(self, description):

        match = re.search(
            r"\s+(?:in|on|from)\s+(?:my\s+|the\s+)?"
            r"(desktop|documents|downloads|pictures|videos|music)$",
            description,
            re.IGNORECASE
        )

        if match:

            location = match.group(1).lower()

            return (
                description[:match.start()].strip(),
                self.locations[location]
            )

        return description.strip(), None

    def _clean_name(self, name):

        name = re.sub(
            r"^(?:named|called)\s+",
            "",
            name.strip(),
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

        if name.endswith((".", " ")):
            return False

        if any(
            character in '<>:"/\\|?*'
            or ord(character) < 32
            for character in name
        ):

            return False

        reserved_names = {
            "CON", "PRN", "AUX", "NUL",
            *[f"COM{i}" for i in range(1, 10)],
            *[f"LPT{i}" for i in range(1, 10)]
        }

        return (
            name.split(".")[0].upper()
            not in reserved_names
        )

    # =====================================================
    # PATH VALIDATION
    # =====================================================

    def _is_link(self, path):

        try:

            if path.is_symlink():
                return True

            attributes = getattr(
                path.lstat(),
                "st_file_attributes",
                0
            )

            reparse_point = getattr(
                stat,
                "FILE_ATTRIBUTE_REPARSE_POINT",
                0x400
            )

            return bool(attributes & reparse_point)

        except OSError:

            return False

    def _is_allowed_path(self, path):

        try:

            path = Path(path)

            resolved = path.resolve()

            allowed = any(
                resolved == root.resolve()
                or root.resolve() in resolved.parents

                for root in self.search_locations
            )

            if not allowed:
                return False

            for part in path.parts:

                if part.lower() in self.ignored_folders:
                    return False

            for item in [path, *path.parents]:

                if self._is_link(item):
                    return False

            return True

        except (OSError, RuntimeError, ValueError):

            return False

    # =====================================================
    # SEARCH FILE SYSTEM
    # =====================================================

    def _search(
        self,
        name,
        item_type,
        location=None,
        exact_only=False
    ):

        name = self._clean_name(name).casefold()

        if not name:
            return []

        roots = (
            [location]
            if location is not None
            else self.search_locations
        )

        exact_matches = []
        partial_matches = []
        visited = set()

        for root in roots:

            if not root.is_dir():
                continue

            if not self._is_allowed_path(root):
                continue

            for current, folders, files in os.walk(
                root,
                followlinks=False
            ):

                folders[:] = [

                    folder

                    for folder in folders

                    if not folder.startswith(".")
                    and folder.casefold() not in self.ignored_folders
                    and not self._is_link(
                        Path(current) / folder
                    )
                ]

                items = (
                    folders
                    if item_type == "folder"
                    else files
                )

                for item in items:

                    path = Path(current) / item

                    if not self._is_allowed_path(path):
                        continue

                    key = str(path).casefold()

                    if key in visited:
                        continue

                    visited.add(key)

                    item_name = path.name.casefold()
                    stem = path.stem.casefold()

                    if (
                        name == item_name
                        or (
                            item_type == "file"
                            and name == stem
                        )
                    ):

                        exact_matches.append(path)

                    elif not exact_only and name in item_name:

                        partial_matches.append(path)

        if exact_matches:
            return exact_matches

        return partial_matches

    def _display_results(self, results):

        print("\nSEARCH RESULTS:")
        print("=" * 50)

        for index, path in enumerate(results[:10], 1):

            print(f"{index}. {path}")

        print(f"\nTotal matches: {len(results)}")

        self.context.set(
            "file_search_results",
            results
        )

    def _find_item(
        self,
        item_type,
        description,
        open_item=False
    ):

        name, location = self._extract_location(
            description
        )

        results = self._search(
            name,
            item_type,
            location
        )

        if not results:

            speak(f"I couldn't find that {item_type}.")
            return

        self._display_results(results)

        if len(results) > 1:

            speak(
                f"I found {len(results)} matching "
                f"{item_type}s. Please specify the location "
                "or exact name."
            )

            return

        path = results[0]

        self._remember_path(path)

        if open_item:

            self._open_path(path)

        else:

            speak(
                f"I found {path.name} "
                f"in {path.parent.name}."
            )

    # =====================================================
    # RESOLVE FILE
    # =====================================================

    def _resolve_file(
        self,
        description,
        exact_only=False
    ):

        description = re.sub(
            r"^the\s+",
            "",
            description.strip(),
            flags=re.IGNORECASE
        )

        if description.lower() == "last file":

            last_file = self.context.get("last_file")

            if not last_file:

                speak("No previous file found.")
                return None

            path = Path(last_file)

            if (
                path.is_file()
                and self._is_allowed_path(path)
            ):

                return path

            speak("The previous file is unavailable.")

            return None

        description = re.sub(
            r"^file\s+",
            "",
            description,
            flags=re.IGNORECASE
        )

        name, location = self._extract_location(
            description
        )

        results = self._search(
            name,
            "file",
            location,
            exact_only=exact_only
        )

        if not results:

            speak("I couldn't find that file.")
            return None

        if len(results) > 1:

            self._display_results(results)

            speak(
                "Multiple matching files found. "
                "Please specify the exact file or location."
            )

            return None

        return results[0]

    # =====================================================
    # CONTEXT
    # =====================================================

    def _remember_path(self, path):

        if path.is_dir():

            self.context.set(
                "last_folder",
                str(path)
            )

        elif path.is_file():

            self.context.set(
                "last_file",
                str(path)
            )

    # =====================================================
    # OPEN FILE OR FOLDER
    # =====================================================

    def _open_path(self, path):

        path = Path(path)

        if not path.exists():

            speak("That file or folder does not exist.")
            return

        if not self._is_allowed_path(path):

            speak("That location is not accessible.")
            return

        if (
            path.is_file()
            and path.suffix.lower()
            not in self.allowed_extensions
        ):

            speak("That file type is not supported.")
            return

        os.startfile(str(path))

        self._remember_path(path)

        speak(f"Opening {path.name}.")

    def _open_last(self, item_type):

        saved_path = self.context.get(
            f"last_{item_type}"
        )

        if not saved_path:

            speak(f"No previous {item_type} found.")
            return

        self._open_path(Path(saved_path))

    # =====================================================
    # CREATE FILE OR FOLDER
    # =====================================================

    def _create_item(self, item_type, description):

        name, location = self._extract_location(
            description
        )

        name = self._clean_name(name)

        if location is None:

            location = self.locations["desktop"]

        if not self._valid_name(name):

            speak("That name is invalid.")
            return

        if not self._is_allowed_path(location):

            speak("That location is not accessible.")
            return

        location.mkdir(
            parents=True,
            exist_ok=True
        )

        if item_type == "file":

            if not Path(name).suffix:
                name += ".txt"

            if (
                Path(name).suffix.lower()
                not in self.allowed_extensions
            ):

                speak("That file type is not supported.")
                return

        path = location / name

        if not self._is_allowed_path(path):

            speak("That path is not allowed.")
            return

        if path.exists():

            speak(
                f"A file or folder named {name} "
                "already exists."
            )

            return

        if item_type == "folder":

            path.mkdir()

        else:

            # Only create empty files.
            # Complex document formats need dedicated libraries.
            if path.suffix.lower() not in self.text_extensions:

                speak(
                    "I can currently create text, "
                    "Markdown, CSV and log files."
                )

                return

            with path.open("x", encoding="utf-8"):
                pass

        self._remember_path(path)

        print("Created:", path)

        speak(
            f"{item_type.capitalize()} {path.name} "
            f"created in {location.name}."
        )

    # =====================================================
    # TEXT FILE VALIDATION
    # =====================================================

    def _validate_text_file(self, path):

        path = Path(path)

        if not path.is_file():

            raise ValueError("File does not exist.")

        if not self._is_allowed_path(path):

            raise ValueError("File path not allowed.")

        if path.suffix.lower() not in self.text_extensions:

            raise ValueError("Unsupported text file type.")

        if path.stat().st_size > self.max_file_size:

            raise ValueError("File is too large.")

    def _load_text(self, path):

        self._validate_text_file(path)

        with path.open("rb") as file:

            raw = file.read(
                self.max_file_size + 1
            )

        if len(raw) > self.max_file_size:

            raise ValueError("File is too large.")

        bom = b""
        encoding = "utf-8"

        if raw.startswith(b"\xef\xbb\xbf"):

            bom = b"\xef\xbb\xbf"

        elif raw.startswith(b"\xff\xfe"):

            bom = b"\xff\xfe"
            encoding = "utf-16-le"

        elif raw.startswith(b"\xfe\xff"):

            bom = b"\xfe\xff"
            encoding = "utf-16-be"

        content = raw[len(bom):].decode(encoding)

        if "\x00" in content:

            raise ValueError("Invalid text file.")

        return raw, content, encoding, bom

    # =====================================================
    # READ FILE
    # =====================================================

    def _read_file(self, description):

        path = self._resolve_file(description)

        if path is None:
            return

        _, content, _, _ = self._load_text(path)

        self._remember_path(path)

        print("\nFILE CONTENT:")
        print("=" * 50)
        print(content)
        print("=" * 50)

        if not content.strip():

            speak("The file is empty.")
            return

        speak(content[:self.max_read_chars])

        if len(content) > self.max_read_chars:

            speak(
                "The remaining content is displayed "
                "in the console."
            )

    # =====================================================
    # BACKUP SYSTEM
    # =====================================================

    def _hash(self, raw):

        return hashlib.sha256(raw).hexdigest()

    def _create_backup(self, path, raw):

        backup_name = (
            datetime.now().strftime("%Y%m%d_%H%M%S")
            + "_"
            + uuid.uuid4().hex[:8]
            + "_"
            + path.name
            + ".bak"
        )

        backup_path = (
            self.backup_directory / backup_name
        )

        with backup_path.open("xb") as file:

            file.write(raw)

        print("Backup created:", backup_path)

        return backup_path

    # =====================================================
    # SAFE FILE WRITING
    # =====================================================

    def _atomic_write(
        self,
        path,
        new_raw,
        expected_hash
    ):

        self._validate_text_file(path)

        if len(new_raw) > self.max_file_size:

            raise ValueError("New content is too large.")

        if self._hash(path.read_bytes()) != expected_hash:

            raise RuntimeError(
                "The file changed during the operation."
            )

        temporary_path = None

        try:

            original_mode = stat.S_IMODE(
                path.stat().st_mode
            )

            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                delete=False
            ) as temporary_file:

                temporary_path = Path(
                    temporary_file.name
                )

                temporary_file.write(new_raw)
                temporary_file.flush()

                os.fsync(
                    temporary_file.fileno()
                )

            os.chmod(
                temporary_path,
                original_mode
            )

            if not self._is_allowed_path(path):

                raise RuntimeError(
                    "The file location changed."
                )

            if self._hash(path.read_bytes()) != expected_hash:

                raise RuntimeError(
                    "The file was modified externally."
                )

            os.replace(
                temporary_path,
                path
            )

            if self._hash(path.read_bytes()) != self._hash(new_raw):

                raise RuntimeError(
                    "File write verification failed."
                )

        finally:

            if (
                temporary_path is not None
                and temporary_path.exists()
            ):

                temporary_path.unlink()

    # =====================================================
    # EXECUTE EDIT IMMEDIATELY
    # =====================================================

    def _apply_edit(
        self,
        path,
        old_raw,
        new_raw,
        operation
    ):

        if old_raw == new_raw:

            speak("No changes were necessary.")
            return

        old_hash = self._hash(old_raw)

        if self._hash(path.read_bytes()) != old_hash:

            speak(
                "The file has changed externally. "
                "Please try again."
            )

            return

        backup = self._create_backup(
            path,
            old_raw
        )

        self._atomic_write(
            path,
            new_raw,
            old_hash
        )

        self.edit_history.append({

            "path": path,
            "backup": backup,
            "new_hash": self._hash(new_raw),
            "operation": operation
        })

        self._remember_path(path)

        print("File modified:", path)

        speak(
            f"{path.name} has been updated successfully."
        )

    # =====================================================
    # WRITE CONTENT
    # =====================================================

    def _write_file(self, description, content):

        path = self._resolve_file(
            description,
            exact_only=True
        )

        if path is None:
            return

        old_raw, _, encoding, bom = self._load_text(
            path
        )

        new_raw = bom + content.encode(encoding)

        self._apply_edit(
            path,
            old_raw,
            new_raw,
            "write"
        )

    # =====================================================
    # APPEND CONTENT
    # =====================================================

    def _append_file(self, description, content):

        path = self._resolve_file(
            description,
            exact_only=True
        )

        if path is None:
            return

        old_raw, old_content, encoding, bom = (
            self._load_text(path)
        )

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

        updated_content = (
            old_content
            + separator
            + content
        )

        new_raw = (
            bom + updated_content.encode(encoding)
        )

        self._apply_edit(
            path,
            old_raw,
            new_raw,
            "append"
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

        path = self._resolve_file(
            description,
            exact_only=True
        )

        if path is None:
            return

        old_raw, content, encoding, bom = (
            self._load_text(path)
        )

        updated_content, count = re.subn(

            re.escape(old_text),

            lambda match: new_text,

            content,

            flags=re.IGNORECASE
        )

        if count == 0:

            speak(
                f"I couldn't find {old_text} in the file."
            )

            return

        print("Occurrences replaced:", count)

        self._apply_edit(
            path,
            old_raw,
            bom + updated_content.encode(encoding),
            "replace"
        )

    # =====================================================
    # COUNT WORDS
    # =====================================================

    def _count_words(self, description):

        path = self._resolve_file(description)

        if path is None:
            return

        _, content, _, _ = self._load_text(path)

        words = len(content.split())

        self._remember_path(path)

        speak(
            f"{path.name} contains {words} words."
        )

    # =====================================================
    # FIND WORD
    # =====================================================

    def _find_word(self, description, word):

        path = self._resolve_file(description)

        if path is None:
            return

        _, content, _, _ = self._load_text(path)

        matches = re.findall(

            r"\b" + re.escape(word) + r"\b",

            content,

            flags=re.IGNORECASE
        )

        self._remember_path(path)

        speak(
            f"The word {word} appears "
            f"{len(matches)} times."
        )

    # =====================================================
    # SHOW FILE DETAILS
    # =====================================================

    def _show_details(self, description):

        path = self._resolve_file(description)

        if path is None:
            return

        info = path.stat()

        size = info.st_size

        created = datetime.fromtimestamp(
            info.st_ctime
        ).strftime("%d %B %Y, %I:%M %p")

        modified = datetime.fromtimestamp(
            info.st_mtime
        ).strftime("%d %B %Y, %I:%M %p")

        print("\nFILE DETAILS")
        print("=" * 50)
        print("Name:", path.name)
        print("Path:", path)
        print("Type:", path.suffix)
        print("Size:", size, "bytes")
        print("Created:", created)
        print("Modified:", modified)

        self._remember_path(path)

        speak(
            f"The file is {path.name}. "
            f"Its size is {size} bytes. "
            f"It was last modified on {modified}."
        )

    # =====================================================
    # UNDO LAST EDIT IMMEDIATELY
    # =====================================================

    def _undo_edit(self):

        if not self.edit_history:

            speak("There are no file edits to undo.")
            return

        edit = self.edit_history[-1]

        path = Path(edit["path"])

        self._validate_text_file(path)

        current_raw = path.read_bytes()

        if self._hash(current_raw) != edit["new_hash"]:

            speak(
                "The file has been modified externally, "
                "so I cannot safely undo this edit."
            )

            return

        backup = Path(edit["backup"])

        if not backup.is_file():

            speak("The backup file is unavailable.")
            return

        original_raw = backup.read_bytes()

        # Back up the current version before restoring.
        self._create_backup(path, current_raw)

        self._atomic_write(
            path,
            original_raw,
            self._hash(current_raw)
        )

        self.edit_history.pop()

        self._remember_path(path)

        speak(
            f"The last edit to {path.name} "
            "has been undone."
        )