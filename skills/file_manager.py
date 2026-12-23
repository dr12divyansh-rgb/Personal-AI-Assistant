import os
import re
import shutil

from pathlib import Path
from send2trash import send2trash

from speech.speech import speak
from skills.recycle_bin import RecycleBinManager


class FileManager:

    def __init__(self, file_skill):

        self.file_skill = file_skill
        self.context = file_skill.context

        self.history = []

        self.recycle_bin_manager = RecycleBinManager(
            self.file_skill
        )

    # =====================================================
    # COMMAND DETECTION
    # =====================================================

    def can_handle(self, query):

        query = query.lower().strip()

        if self.recycle_bin_manager.can_handle(query):

            return True

        patterns = [

            r"^(rename|copy|move|delete|remove)\s+"
            r"(the\s+)?(last\s+)?(file|folder)\b",

            r"^undo\s+(the\s+)?last\s+(move|rename)$"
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

        if self.recycle_bin_manager.can_handle(query):

            self.recycle_bin_manager.handle(query)
            return

        try:

            # ---------------------------------------------
            # UNDO OPERATION
            # ---------------------------------------------

            undo_match = re.fullmatch(

                r"undo\s+(?:the\s+)?last\s+(move|rename)",

                query,

                re.IGNORECASE
            )

            if undo_match:

                self._undo(
                    undo_match.group(1).lower()
                )

                return

            # ---------------------------------------------
            # DELETE OR REMOVE
            # ---------------------------------------------

            delete_match = re.fullmatch(

                r"(delete|remove)\s+(.+)",

                query,

                re.IGNORECASE
            )

            if delete_match:

                description = delete_match.group(2)

                source = self._resolve_item(
                    description
                )

                if source is not None:

                    self._delete(source)

                return

            # ---------------------------------------------
            # RENAME, COPY OR MOVE
            # ---------------------------------------------

            match = re.fullmatch(

                r"(rename|copy|move)\s+(.+?)\s+to\s+(.+)",

                query,

                re.IGNORECASE
            )

            if not match:

                speak(
                    "I couldn't understand "
                    "that file management command."
                )

                return

            operation = match.group(1).lower()

            description = match.group(2)

            destination = match.group(3)

            source = self._resolve_item(
                description
            )

            if source is None:
                return

            if operation == "rename":

                self._rename(
                    source,
                    destination
                )

            elif operation == "copy":

                self._copy(
                    source,
                    destination
                )

            elif operation == "move":

                self._move(
                    source,
                    destination
                )

        except Exception as error:

            print(
                "File management error:",
                error
            )

            speak(
                "I couldn't complete "
                "the file operation."
            )

    # =====================================================
    # RESOLVE SOURCE FILE OR FOLDER
    # =====================================================

    def _resolve_item(self, description):

        description = re.sub(

            r"^the\s+",

            "",

            description.strip(),

            flags=re.IGNORECASE
        )

        # ---------------------------------------------
        # LAST FILE OR LAST FOLDER
        # ---------------------------------------------

        match = re.fullmatch(

            r"last\s+(file|folder)",

            description,

            re.IGNORECASE
        )

        if match:

            item_type = match.group(1).lower()

            saved_path = self.context.get(
                f"last_{item_type}"
            )

            if not saved_path:

                speak(
                    f"No previous {item_type} found."
                )

                return None

            path = Path(saved_path)

            if not path.exists():

                speak(
                    f"The previous {item_type} "
                    "is unavailable."
                )

                return None

            if not self.file_skill._is_allowed_path(path):

                speak("That path is not allowed.")
                return None

            if item_type == "file" and not path.is_file():

                speak("The previous file is invalid.")
                return None

            if item_type == "folder" and not path.is_dir():

                speak("The previous folder is invalid.")
                return None

            return path

        # ---------------------------------------------
        # NAMED FILE OR FOLDER
        # ---------------------------------------------

        match = re.fullmatch(

            r"(file|folder)\s+(.+)",

            description,

            re.IGNORECASE
        )

        if not match:

            speak(
                "Please specify the file or folder."
            )

            return None

        item_type = match.group(1).lower()

        name, location = (
            self.file_skill._extract_location(
                match.group(2)
            )
        )

        results = self.file_skill._search(

            name,

            item_type,

            location,

            exact_only=True
        )

        if not results:

            speak(
                f"I couldn't find that {item_type}."
            )

            return None

        if len(results) > 1:

            self.file_skill._display_results(
                results
            )

            speak(
                "Multiple matching items found. "
                "Please specify the exact location."
            )

            return None

        return results[0]

    # =====================================================
    # RESOLVE DESTINATION FOLDER
    # =====================================================

    def _resolve_destination(self, description):

        description = re.sub(

            r"^(?:my|the)\s+",

            "",

            description.strip(),

            flags=re.IGNORECASE
        )

        if description.lower() == "last folder":

            saved_path = self.context.get(
                "last_folder"
            )

            if not saved_path:

                speak("No previous folder found.")
                return None

            destination = Path(saved_path)

        elif description.lower() in self.file_skill.locations:

            destination = self.file_skill.locations[
                description.lower()
            ]

        else:

            description = re.sub(

                r"^folder\s+",

                "",

                description,

                flags=re.IGNORECASE
            )

            name, location = (
                self.file_skill._extract_location(
                    description
                )
            )

            results = self.file_skill._search(

                name,

                "folder",

                location,

                exact_only=True
            )

            if not results:

                speak(
                    "I couldn't find the destination folder."
                )

                return None

            if len(results) > 1:

                self.file_skill._display_results(
                    results
                )

                speak(
                    "Multiple destination folders found. "
                    "Please specify the location."
                )

                return None

            destination = results[0]

        if not destination.is_dir():

            speak(
                "The destination folder does not exist."
            )

            return None

        if not self.file_skill._is_allowed_path(
            destination
        ):

            speak(
                "The destination is not accessible."
            )

            return None

        return destination

    # =====================================================
    # VALIDATE SOURCE
    # =====================================================

    def _validate_source(self, source):

        if not source.exists():

            raise ValueError(
                "Source does not exist."
            )

        if not self.file_skill._is_allowed_path(source):

            raise ValueError(
                "Source path not allowed."
            )

        # Protect standard Windows folders
        protected_folders = {

            root.resolve()

            for root in self.file_skill.search_locations
        }

        if source.resolve() in protected_folders:

            raise ValueError(
                "Standard Windows folders are protected."
            )

        # Check contents of folders
        if source.is_dir():

            for current, folders, files in os.walk(

                source,

                followlinks=False
            ):

                for name in folders + files:

                    path = Path(current) / name

                    if not self.file_skill._is_allowed_path(
                        path
                    ):

                        raise ValueError(
                            f"Restricted item found: {path}"
                        )

    # =====================================================
    # VALIDATE SOURCE AND DESTINATION
    # =====================================================

    def _validate(self, source, target):

        self._validate_source(source)

        if not self.file_skill._is_allowed_path(
            target
        ):

            raise ValueError(
                "Destination path not allowed."
            )

        if target.exists() or target.is_symlink():

            raise FileExistsError(
                "The destination already exists."
            )

        if not target.parent.is_dir():

            raise ValueError(
                "The destination directory does not exist."
            )

        if (
            source.is_dir()
            and source.resolve()
            in target.resolve().parents
        ):

            raise ValueError(
                "Cannot place a folder inside itself."
            )

    # =====================================================
    # RENAME FILE OR FOLDER
    # =====================================================

    def _rename(self, source, new_name):

        new_name = self.file_skill._clean_name(
            new_name
        )

        if not self.file_skill._valid_name(new_name):

            speak("The new name is invalid.")
            return

        if source.is_file():

            if not Path(new_name).suffix:

                new_name += source.suffix

            elif (
                Path(new_name).suffix.lower()
                != source.suffix.lower()
            ):

                speak(
                    "Renaming cannot change "
                    "the file extension."
                )

                return

        target = source.parent / new_name

        self._execute(
            "rename",
            source,
            target
        )

    # =====================================================
    # COPY FILE OR FOLDER
    # =====================================================

    def _copy(self, source, destination_name):

        destination = self._resolve_destination(
            destination_name
        )

        if destination is None:
            return

        target = destination / source.name

        self._execute(
            "copy",
            source,
            target
        )

    # =====================================================
    # MOVE FILE OR FOLDER
    # =====================================================

    def _move(self, source, destination_name):

        destination = self._resolve_destination(
            destination_name
        )

        if destination is None:
            return

        target = destination / source.name

        self._execute(
            "move",
            source,
            target
        )

    # =====================================================
    # DELETE FILE OR FOLDER
    # =====================================================

    def _delete(self, source):

        try:

            source = Path(source)

            self._validate_source(source)

            item_type = (
                "folder"
                if source.is_dir()
                else "file"
            )

            item_name = source.name

            print("\nDELETE OPERATION")
            print("=" * 50)
            print("Type:", item_type)
            print("Name:", item_name)
            print("Path:", source)
            print("Destination: Recycle Bin")

            # Move the item to the Windows Recycle Bin.
            # No confirmation from September is required.

            send2trash(
                str(source)
            )

            # Check whether the original item is gone.

            if source.exists():

                raise RuntimeError(
                    "Deletion was not completed."
                )

            # Remove deleted paths from active context.

            self._clear_deleted_context(source)

            print(
                "Item sent to Recycle Bin successfully."
            )

            speak(
                f"{item_type.capitalize()} {item_name} "
                "has been moved to the Recycle Bin."
            )

        except PermissionError as error:

            print("Delete permission error:", error)

            speak(
                "I don't have permission to delete that item."
            )

        except Exception as error:

            print(
                "Delete error:",
                error
            )

            speak(
                "I couldn't move that item "
                "to the Recycle Bin."
            )

    # =====================================================
    # CLEAR DELETED PATHS FROM CONTEXT
    # =====================================================

    def _clear_deleted_context(self, deleted_path):

        deleted_path = Path(deleted_path)

        for key in ["last_file", "last_folder"]:

            saved_path = self.context.get(key)

            if not saved_path:
                continue

            saved_path = Path(saved_path)

            if (
                saved_path == deleted_path

                or deleted_path in saved_path.parents
            ):

                self.context.set(
                    key,
                    None
                )

        # Remove stale search results.

        results = self.context.get(
            "file_search_results"
        )

        if results:

            remaining_results = [

                path

                for path in results

                if Path(path) != deleted_path

                and deleted_path not in Path(path).parents
            ]

            self.context.set(

                "file_search_results",

                remaining_results
            )

        # Remove stale edit-history entries.
        # Existing backup files are not deleted.

        self.file_skill.edit_history[:] = [

            edit

            for edit in self.file_skill.edit_history

            if Path(edit["path"]) != deleted_path

            and deleted_path not in Path(
                edit["path"]
            ).parents
        ]

    # =====================================================
    # EXECUTE RENAME, COPY OR MOVE
    # =====================================================

    def _execute(self, operation, source, target):

        try:

            self._validate(
                source,
                target
            )

            print("\nFILE OPERATION")
            print("=" * 50)
            print("Operation:", operation)
            print("Source:", source)
            print("Destination:", target)

            # ---------------------------------------------
            # COPY
            # ---------------------------------------------

            if operation == "copy":

                if source.is_dir():

                    shutil.copytree(

                        source,

                        target,

                        dirs_exist_ok=False
                    )

                else:

                    with source.open("rb") as original:

                        with target.open("xb") as copied:

                            shutil.copyfileobj(

                                original,

                                copied
                            )

                    shutil.copystat(

                        source,

                        target
                    )

            # ---------------------------------------------
            # MOVE OR RENAME
            # ---------------------------------------------

            elif operation in {"move", "rename"}:

                if (
                    source.drive.lower()
                    != target.drive.lower()
                ):

                    speak(
                        "Moving files between different "
                        "drives is not supported yet."
                    )

                    return

                os.rename(

                    source,

                    target
                )

            else:

                raise ValueError(
                    "Unsupported operation."
                )

            # ---------------------------------------------
            # VERIFY OPERATION
            # ---------------------------------------------

            if not target.exists():

                raise RuntimeError(
                    "Destination verification failed."
                )

            if (
                operation in {"rename", "move"}
                and source.exists()
            ):

                raise RuntimeError(
                    "Source verification failed."
                )

            # ---------------------------------------------
            # SAVE OPERATION HISTORY
            # ---------------------------------------------

            self.history.append({

                "operation": operation,

                "source": source,

                "target": target
            })

            if operation in {"rename", "move"}:

                self._update_context_paths(

                    source,

                    target
                )

            self.file_skill._remember_path(target)

            # ---------------------------------------------
            # SUCCESS RESPONSE
            # ---------------------------------------------

            if operation == "rename":

                speak(
                    f"{source.name} renamed to "
                    f"{target.name}."
                )

            elif operation == "copy":

                speak(
                    f"{source.name} copied to "
                    f"{target.parent.name}."
                )

            elif operation == "move":

                speak(
                    f"{source.name} moved to "
                    f"{target.parent.name}."
                )

            print(
                "Operation completed successfully."
            )

        except FileExistsError:

            speak(
                "An item with that name already exists "
                "at the destination. I did not overwrite it."
            )

        except Exception as error:

            print(
                "Operation failed:",
                error
            )

            speak(
                "I couldn't complete the operation. "
                "Please check the console."
            )

    # =====================================================
    # UPDATE SAVED PATH
    # =====================================================

    def _updated_path(
        self,
        saved_path,
        old_path,
        new_path
    ):

        saved_path = Path(saved_path)

        if saved_path == old_path:

            return new_path

        try:

            relative = saved_path.relative_to(
                old_path
            )

            return new_path / relative

        except ValueError:

            return saved_path

    # =====================================================
    # UPDATE CONTEXT PATHS
    # =====================================================

    def _update_context_paths(
        self,
        old_path,
        new_path
    ):

        for key in ["last_file", "last_folder"]:

            saved_path = self.context.get(key)

            if not saved_path:
                continue

            updated = self._updated_path(

                saved_path,

                old_path,

                new_path
            )

            self.context.set(

                key,

                str(updated)
            )

        # Update text-edit history.

        for edit in self.file_skill.edit_history:

            edit["path"] = self._updated_path(

                edit["path"],

                old_path,

                new_path
            )

    # =====================================================
    # UNDO MOVE OR RENAME
    # =====================================================

    def _undo(self, operation):

        reversible = [

            (index, item)

            for index, item in enumerate(self.history)

            if item["operation"] in {"move", "rename"}
        ]

        if not reversible:

            speak(
                "There are no file operations to undo."
            )

            return

        index, item = reversible[-1]

        if item["operation"] != operation:

            speak(
                f"The last reversible operation was "
                f"a {item['operation']}. "
                "Undo that operation first."
            )

            return

        source = item["source"]

        target = item["target"]

        if not target.exists():

            speak(
                "The item is no longer available. "
                "If it was deleted, restore it from "
                "the Recycle Bin first."
            )

            return

        try:

            self._validate(

                target,

                source
            )

            os.rename(

                target,

                source
            )

            if not source.exists() or target.exists():

                raise RuntimeError(
                    "Undo verification failed."
                )

            self._update_context_paths(

                target,

                source
            )

            self.history.pop(index)

            self.file_skill._remember_path(
                source
            )

            speak(
                f"The last {operation} operation "
                "has been undone."
            )

        except FileExistsError:

            speak(
                "I cannot undo because the original "
                "location is already occupied."
            )

        except Exception as error:

            print(

                "Undo error:",

                error
            )

            speak(
                "I couldn't undo the file operation."
            )