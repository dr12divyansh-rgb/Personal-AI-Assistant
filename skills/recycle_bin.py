import os
import re
import time
import struct
import pythoncom
import win32com.client

from pathlib import Path
from speech.speech import speak


class RecycleBinManager:

    def __init__(self, file_skill):

        self.file_skill = file_skill

    # =====================================================
    # COMMAND DETECTION
    # =====================================================

    def can_handle(self, query):

        query = query.lower().strip()

        patterns = [
            r"^restore\s+(the\s+)?(file|folder)\b",

            r"^restore\s+(the\s+)?last\s+deleted\s+(file|folder)$",

            r"^undo\s+(the\s+)?last\s+(delete|deletion)$",

            r"^(show|list|open)\s+(the\s+)?recycle bin$"
        ]

        return any(
            re.search(pattern, query)
            for pattern in patterns
        )

    # =====================================================
    # HANDLE COMMAND
    # =====================================================

    def handle(self, query):

        query = query.strip()

        pythoncom.CoInitialize()

        try:

            if re.fullmatch(
                r"open\s+(?:the\s+)?recycle bin",
                query,
                re.IGNORECASE
            ):

                os.startfile("shell:RecycleBinFolder")

                speak("Opening Recycle Bin.")

                return

            entries = self._get_deleted_items()

            if re.fullmatch(
                r"(?:show|list)\s+(?:the\s+)?recycle bin",
                query,
                re.IGNORECASE
            ):

                self._show_items(entries)

                return

            if re.fullmatch(
                r"undo\s+(?:the\s+)?last\s+(?:delete|deletion)",
                query,
                re.IGNORECASE
            ):

                self._restore_latest(entries)

                return

            match = re.fullmatch(
                r"restore\s+(?:the\s+)?last\s+deleted\s+(file|folder)",
                query,
                re.IGNORECASE
            )

            if match:

                self._restore_latest(
                    entries,
                    match.group(1).lower()
                )

                return

            match = re.fullmatch(
                r"restore\s+(?:the\s+)?(file|folder)\s+(.+)",
                query,
                re.IGNORECASE
            )

            if match:

                self._restore_named(
                    entries,
                    match.group(1).lower(),
                    match.group(2)
                )

                return

            speak(
                "I couldn't understand the restore command."
            )

        except Exception as error:

            print("Recycle Bin error:", error)

            speak(
                "I couldn't complete the Recycle Bin operation."
            )

        finally:

            pythoncom.CoUninitialize()

    # =====================================================
    # READ ORIGINAL PATH FROM RECYCLE BIN METADATA
    # =====================================================

    def _read_metadata(self, recycled_path):

        recycled_path = Path(recycled_path)

        if not recycled_path.name.upper().startswith("$R"):

            raise ValueError(
                "Invalid recycled item name."
            )

        if not any(
            part.casefold() == "$recycle.bin"
            for part in recycled_path.parts
        ):

            raise ValueError(
                "Item is not in the Recycle Bin."
            )

        metadata_path = recycled_path.with_name(
            "$I" + recycled_path.name[2:]
        )

        with metadata_path.open("rb") as file:

            raw = file.read(131072)

        if len(raw) < 24:

            raise ValueError(
                "Invalid Recycle Bin metadata."
            )

        version, original_size, deleted_time = (
            struct.unpack_from("<QQQ", raw)
        )

        # Windows Vista and older metadata format
        if version == 1:

            name_bytes = raw[24:]

        # Windows 10 and Windows 11 metadata format
        elif version == 2:

            if len(raw) < 28:

                raise ValueError(
                    "Incomplete metadata."
                )

            name_length = struct.unpack_from(
                "<I",
                raw,
                24
            )[0]

            end = 28 + name_length * 2

            if end > len(raw):

                raise ValueError(
                    "Invalid filename length."
                )

            name_bytes = raw[28:end]

        else:

            raise ValueError(
                "Unsupported Recycle Bin metadata version."
            )

        original_name = name_bytes.decode(
            "utf-16-le"
        ).split("\x00", 1)[0]

        original_path = Path(original_name)

        if not original_path.is_absolute():

            raise ValueError(
                "Original path is invalid."
            )

        return original_path, deleted_time

    # =====================================================
    # GET DELETED ITEMS
    # =====================================================

    def _get_deleted_items(self):

        shell = win32com.client.Dispatch(
            "Shell.Application"
        )

        recycle_bin = shell.NameSpace(10)

        if recycle_bin is None:

            raise RuntimeError(
                "Could not access Windows Recycle Bin."
            )

        items = recycle_bin.Items()

        deleted_items = []

        protected = {

            root.resolve()

            for root in self.file_skill.search_locations
        }

        for index in range(items.Count):

            try:

                item = items.Item(index)

                recycled_path = Path(item.Path)

                original_path, deleted_time = (
                    self._read_metadata(
                        recycled_path
                    )
                )

                if not self.file_skill._is_allowed_path(
                    original_path
                ):

                    continue

                if original_path.resolve() in protected:

                    continue

                deleted_items.append({

                    "item": item,

                    "name": original_path.name,

                    "original_path": original_path,

                    "recycled_path": recycled_path,

                    "deleted_time": deleted_time,

                    "is_folder": bool(item.IsFolder)
                })

            except Exception as error:

                print(
                    "Skipping unavailable Recycle Bin item:",
                    error
                )

        deleted_items.sort(

            key=lambda entry: entry["deleted_time"],

            reverse=True
        )

        return deleted_items

    # =====================================================
    # SHOW RECYCLE BIN ITEMS
    # =====================================================

    def _show_items(self, entries):

        if not entries:

            speak(
                "No accessible deleted items were found "
                "in the Recycle Bin."
            )

            return

        print("\nRECYCLE BIN")
        print("=" * 60)

        for index, entry in enumerate(
            entries,
            1
        ):

            item_type = (
                "Folder"
                if entry["is_folder"]
                else "File"
            )

            print(
                f"{index}. {entry['name']}"
            )

            print(
                f"   Type: {item_type}"
            )

            print(
                f"   Original path: {entry['original_path']}"
            )

        print("=" * 60)

        speak(
            f"I found {len(entries)} accessible items "
            "in the Recycle Bin. "
            "The details are displayed in the console."
        )

    # =====================================================
    # RESTORE NAMED ITEM
    # =====================================================

    def _restore_named(
        self,
        entries,
        item_type,
        description
    ):

        name, location = (
            self.file_skill._extract_location(
                description
            )
        )

        name = self.file_skill._clean_name(
            name
        ).casefold()

        matches = []

        for entry in entries:

            if (
                entry["is_folder"]
                != (item_type == "folder")
            ):

                continue

            path = entry["original_path"]

            if location is not None:

                if location not in path.parents:

                    continue

            exact_match = (
                path.name.casefold() == name
            )

            stem_match = (
                item_type == "file"
                and path.stem.casefold() == name
            )

            if exact_match or stem_match:

                matches.append(entry)

        if not matches:

            speak(
                f"I couldn't find that deleted "
                f"{item_type} in the Recycle Bin."
            )

            return

        if len(matches) > 1:

            print("\nMULTIPLE MATCHING ITEMS:")

            for entry in matches:

                print(entry["original_path"])

            speak(
                "Multiple matching deleted items were found. "
                "Please specify the original location "
                "or restore the required version manually."
            )

            return

        self._restore(matches[0])

    # =====================================================
    # RESTORE LATEST DELETED ITEM
    # =====================================================

    def _restore_latest(
        self,
        entries,
        item_type=None
    ):

        if item_type is not None:

            entries = [

                entry

                for entry in entries

                if entry["is_folder"]
                == (item_type == "folder")
            ]

        if not entries:

            speak(
                "No matching deleted items were found."
            )

            return

        # Items are sorted by deletion time.

        self._restore(entries[0])

    # =====================================================
    # VALIDATE RESTORATION
    # =====================================================

    def _validate_restore(self, entry):

        original_path = entry["original_path"]

        recycled_path = entry["recycled_path"]

        if not self.file_skill._is_allowed_path(
            original_path
        ):

            raise ValueError(
                "Original location is restricted."
            )

        if original_path.exists() or original_path.is_symlink():

            raise FileExistsError(
                "An item already exists at the original path."
            )

        if not original_path.parent.is_dir():

            raise ValueError(
                "Original parent folder no longer exists."
            )

        if not recycled_path.exists():

            raise ValueError(
                "Deleted item is no longer available."
            )

        if self.file_skill._is_link(recycled_path):

            raise ValueError(
                "Restoring linked items is not allowed."
            )

        # Check all contents before restoring a folder.

        if entry["is_folder"]:

            def walk_error(error):

                raise error

            for current, folders, files in os.walk(
                recycled_path,
                followlinks=False,
                onerror=walk_error
            ):

                for name in folders + files:

                    child = Path(current) / name

                    if self.file_skill._is_link(child):

                        raise ValueError(
                            "Restricted link found."
                        )

                    relative = child.relative_to(
                        recycled_path
                    )

                    destination = (
                        original_path / relative
                    )

                    if not self.file_skill._is_allowed_path(
                        destination
                    ):

                        raise ValueError(
                            "Restricted folder content found."
                        )

    # =====================================================
    # RESTORE USING WINDOWS SHELL
    # =====================================================

    def _restore(self, entry):

        original_path = entry["original_path"]

        recycled_path = entry["recycled_path"]

        try:

            self._validate_restore(entry)

            item = entry["item"]

            print("\nRESTORE OPERATION")
            print("=" * 50)
            print("Name:", entry["name"])
            print("Original path:", original_path)

            verbs = item.Verbs()

            restore_verb = None

            # Locate the native Windows Restore action.

            for index in range(verbs.Count):

                verb = verbs.Item(index)

                name = str(verb.Name)

                name = name.replace("&", "").strip().lower()

                if name == "restore":

                    restore_verb = verb

                    break

            if restore_verb is None:

                speak(
                    "Windows did not provide a Restore action."
                )

                return

            # Execute restoration immediately.

            restore_verb.DoIt()

            # Briefly wait for Windows to finish.

            deadline = time.monotonic() + 5

            while time.monotonic() < deadline:

                if (
                    original_path.exists()
                    and not recycled_path.exists()
                ):

                    break

                time.sleep(0.2)

            if (
                not original_path.exists()
                or recycled_path.exists()
            ):

                speak(
                    "I requested the restoration, "
                    "but couldn't verify its completion."
                )

                return

            self.file_skill._remember_path(
                original_path
            )

            print(
                "Successfully restored:",
                original_path
            )

            speak(
                f"{entry['name']} has been restored "
                f"to {original_path.parent.name}."
            )

        except FileExistsError:

            speak(
                "An item with the same name already exists "
                "at the original location. "
                "I did not overwrite it."
            )

        except Exception as error:

            print("Restore error:", error)

            speak(
                "I couldn't restore that item. "
                "Please check the console."
            )