import re
import spotipy

from spotipy.oauth2 import SpotifyOAuth
from spotipy.exceptions import SpotifyException

from core.base_skill import BaseSkill
from speech.speech import speak

from config.config import (
    SPOTIFY_CLIENT_ID,
    SPOTIFY_CLIENT_SECRET,
    SPOTIFY_REDIRECT_URI,
)


class MusicSkill(BaseSkill):

    def __init__(self, context):

        self.context = context

        self.sp = spotipy.Spotify(
            auth_manager=SpotifyOAuth(
                client_id=SPOTIFY_CLIENT_ID,
                client_secret=SPOTIFY_CLIENT_SECRET,
                redirect_uri=SPOTIFY_REDIRECT_URI,
                scope=(
                    "user-read-playback-state "
                    "user-modify-playback-state "
                    "user-read-currently-playing"
                ),
                open_browser=True,
                cache_path=".cache",
            ),
            requests_timeout=10,
            retries=0,
        )

    # =====================================================
    # COMMAND DETECTION
    # =====================================================

    def can_handle(self, query):

        query = query.lower().strip()

        music_commands = [
            "play ",
            "play music",
            "pause",
            "resume",
            "stop music",
            "stop song",
            "next",
            "skip song",
            "previous",
            "play it again",
            "volume up",
            "volume down",
            "set volume",
            "increase volume",
            "decrease volume",
            "what is playing",
            "what's playing",
            "currently playing",
        ]

        return any(
            command in query
            for command in music_commands
        )

    # =====================================================
    # MAIN HANDLER
    # =====================================================

    def handle(self, query):

        query = query.lower().strip()

        try:

            # ---------------------------------------------
            # PAUSE
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "pause",
                    "pause music",
                    "pause song",
                )
            ):

                self._pause()
                return

            # ---------------------------------------------
            # RESUME
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "resume",
                    "resume music",
                    "resume song",
                )
            ):

                self._resume()
                return

            # ---------------------------------------------
            # STOP MUSIC
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "stop music",
                    "stop song",
                    "stop the music",
                    "stop the song",
                )
            ):

                self._pause()
                return

            # ---------------------------------------------
            # NEXT TRACK
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "next",
                    "next song",
                    "skip song",
                    "skip this",
                )
            ):

                self._next_track()
                return

            # ---------------------------------------------
            # PREVIOUS TRACK
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "previous",
                    "previous song",
                    "previous track",
                    "play previous",
                    "go back",
                )
            ):

                self._previous_track()
                return

            # ---------------------------------------------
            # REPLAY
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "play it again",
                    "play again",
                    "replay",
                )
            ):

                self._replay()
                return

            # ---------------------------------------------
            # VOLUME UP
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "volume up",
                    "increase volume",
                )
            ):

                self._change_volume(10)
                return

            # ---------------------------------------------
            # VOLUME DOWN
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "volume down",
                    "decrease volume",
                )
            ):

                self._change_volume(-10)
                return

            # ---------------------------------------------
            # SET VOLUME
            # ---------------------------------------------

            if "set volume" in query:

                self._set_volume_from_query(query)
                return

            # ---------------------------------------------
            # CURRENTLY PLAYING
            # ---------------------------------------------

            if any(
                phrase in query
                for phrase in (
                    "what is playing",
                    "what's playing",
                    "currently playing",
                )
            ):

                self._currently_playing()
                return

            # ---------------------------------------------
            # PLAY SONG
            # ---------------------------------------------

            song_name = self._extract_song_name(query)

            if not song_name:

                speak(
                    "Which song should I play?"
                )

                return

            self._play_song(song_name)

        except SpotifyException as error:

            self._handle_spotify_error(error)

        except Exception as error:

            print(
                "Music skill error:",
                repr(error)
            )

            speak(
                "Something went wrong with Spotify."
            )

    # =====================================================
    # EXTRACT SONG TITLE
    # =====================================================

    def _extract_song_name(self, query):

        query = query.lower().strip()

        prefixes = [
            "please play ",
            "can you play ",
            "could you play ",
            "play me ",
            "play the song ",
            "play song ",
            "play ",
        ]

        for prefix in prefixes:

            if query.startswith(prefix):

                query = query[
                    len(prefix):
                ].strip()

                break

        for suffix in (
            " on spotify",
            " please",
            " for me",
        ):

            if query.endswith(suffix):

                query = query[
                    :-len(suffix)
                ].strip()

        return query

    # =====================================================
    # SEARCH FOR A SONG
    # =====================================================

    def _search_track(self, song_name):

        print(
            f"\nSearching Spotify for: {song_name}"
        )

        results = self.sp.search(
            q=song_name,
            type="track",
            limit=10,
        )

        tracks = results.get(
            "tracks",
            {}
        ).get(
            "items",
            []
        )

        if not tracks:

            print(
                "No Spotify search results."
            )

            return None

        requested = song_name.casefold().strip()

        # Prefer an exact title match.
        for track in tracks:

            if (
                track["name"].casefold().strip()
                == requested
            ):

                print(
                    f"Exact title match found: "
                    f"{track['name']}"
                )

                return track

        # Otherwise, prefer a title containing the request.
        for track in tracks:

            if (
                requested
                in track["name"].casefold().strip()
            ):

                print(
                    f"Partial title match found: "
                    f"{track['name']}"
                )

                return track

        # Fall back to Spotify's top-ranked result.
        track = tracks[0]

        print(
            f"No title match; using top result: "
            f"{track['name']}"
        )

        return track

    # =====================================================
    # GET SPOTIFY DEVICES
    # =====================================================

    def _get_device(self):

        print(
            "\nChecking for Spotify devices..."
        )

        result = self.sp.devices()

        devices = result.get(
            "devices",
            []
        )

        for device in devices:

            print(
                f"  Device: {device.get('name')} | "
                f"Type: {device.get('type')} | "
                f"Active: {device.get('is_active')} | "
                f"Restricted: {device.get('is_restricted')}"
            )

        usable = [
            device
            for device in devices
            if device.get("id")
            and not device.get(
                "is_restricted",
                False
            )
        ]

        active_devices = [
            device
            for device in usable
            if device.get("is_active")
        ]

        if active_devices:

            device = active_devices[0]

            print(
                f"Using active device: {device['name']}"
            )

            return device

        computers = [
            device
            for device in usable
            if device.get(
                "type",
                ""
            ).lower() == "computer"
        ]

        if computers:

            device = computers[0]

            print(
                f"Using computer device: {device['name']}"
            )

            return device

        if usable:

            device = usable[0]

            print(
                f"Using available device: {device['name']}"
            )

            return device

        print(
            "No usable Spotify devices found."
        )

        return None

    # =====================================================
    # PLAY SONG
    # =====================================================

    def _play_song(self, song_name):

        track = self._search_track(song_name)

        if not track:

            speak(
                f"I couldn't find {song_name} on Spotify."
            )

            return

        track_name = track["name"]

        artists = ", ".join(
            artist["name"]
            for artist in track.get(
                "artists",
                []
            )
        )

        track_uri = track["uri"]

        album_uri = track.get(
            "album",
            {}
        ).get(
            "uri"
        )

        print("\nSelected Spotify track:")
        print(f"Song: {track_name}")
        print(f"Artist: {artists}")
        print(f"Track URI: {track_uri}")
        print(f"Album URI: {album_uri}")

        if not album_uri:

            speak(
                "Spotify did not provide an album for this song."
            )

            return

        device = self._get_device()

        if not device:

            speak(
                "No Spotify device is available. "
                "Open Spotify on your phone or computer "
                "and try again."
            )

            return

        device_id = device["id"]

        print(
            f"\nSelected device: {device['name']}"
        )

        print(
            "Sending album-context playback request..."
        )

        try:

            # Start the album at the requested track.
            self.sp.start_playback(
                device_id=device_id,
                context_uri=album_uri,
                offset={
                    "uri": track_uri
                },
            )

            # Save playback context.
            self.context.set(
                "last_song",
                track_name
            )

            self.context.set(
                "last_song_uri",
                track_uri
            )

            self.context.set(
                "last_song_artist",
                artists
            )

            self.context.set(
                "last_song_album_uri",
                album_uri
            )

            self.context.set(
                "last_spotify_device_id",
                device_id
            )

            print(
                f"Playback request accepted for "
                f"{track_name} by {artists}"
            )

            # Enter quiet music mode.
            # Do not speak over the song.
            self.context.set(
                "music_mode",
                True
            )

            print(
                "Music mode enabled. "
                "Waiting for the September wake word."
            )

        except SpotifyException:
            raise

    # =====================================================
    # PAUSE MUSIC
    # =====================================================

    def _pause(self):

        device = self._get_device()

        if not device:

            speak(
                "No Spotify device is available."
            )

            return

        self.sp.pause_playback(
            device_id=device["id"]
        )

        self.context.set(
            "music_mode",
            False
        )

        speak(
            "Paused Spotify."
        )

    # =====================================================
    # SILENT PAUSE FOR WAKE WORD
    # =====================================================

    def pause_for_wake(self):
        """
        Pause Spotify without speaking when September's
        wake word is detected during music mode.
        """

        try:

            device_id = self.context.get(
                "last_spotify_device_id"
            )

            if device_id:

                self.sp.pause_playback(
                    device_id=device_id
                )

            else:

                device = self._get_device()

                if not device:

                    print(
                        "No Spotify device available to pause."
                    )

                    return False

                self.sp.pause_playback(
                    device_id=device["id"]
                )

            self.context.set(
                "music_mode",
                False
            )

            print(
                "Spotify paused silently for wake-word interaction."
            )

            return True

        except SpotifyException as error:

            print(
                "Spotify pause error while waking:",
                repr(error)
            )

            return False

    # =====================================================
    # RESUME
    # =====================================================

    def _resume(self):

        device = self._get_device()

        if not device:

            speak(
                "No Spotify device is available."
            )

            return

        self.sp.start_playback(
            device_id=device["id"]
        )

        speak(
            "Resuming Spotify."
        )

    # =====================================================
    # NEXT TRACK
    # =====================================================

    def _next_track(self):

        device = self._get_device()

        if not device:

            speak(
                "No Spotify device is available."
            )

            return

        self.sp.next_track(
            device_id=device["id"]
        )

        speak(
            "Skipping to the next song."
        )

    # =====================================================
    # PREVIOUS TRACK
    # =====================================================

    def _previous_track(self):

        device = self._get_device()

        if not device:

            speak(
                "No Spotify device is available."
            )

            return

        self.sp.previous_track(
            device_id=device["id"]
        )

        speak(
            "Playing the previous song."
        )

    # =====================================================
    # REPLAY LAST SONG
    # =====================================================

    def _replay(self):

        track_uri = self.context.get(
            "last_song_uri"
        )

        if not track_uri:

            speak(
                "You haven't played a song with me yet."
            )

            return

        device = self._get_device()

        if not device:

            speak(
                "No Spotify device is available."
            )

            return

        album_uri = self.context.get(
            "last_song_album_uri"
        )

        try:

            if not album_uri:

                track = self.sp.track(
                    track_uri
                )

                album_uri = track.get(
                    "album",
                    {}
                ).get(
                    "uri"
                )

            if not album_uri:

                speak(
                    "I couldn't find the album for that song."
                )

                return

            self.sp.start_playback(
                device_id=device["id"],
                context_uri=album_uri,
                offset={
                    "uri": track_uri
                },
            )

            track_name = self.context.get(
                "last_song",
                "your song"
            )

            # Enter quiet music mode again.
            self.context.set(
                "music_mode",
                True
            )

            print(
                f"Replaying {track_name}; "
                "music mode enabled."
            )

        except SpotifyException:
            raise

    # =====================================================
    # VOLUME UP / DOWN
    # =====================================================

    def _change_volume(self, amount):

        device = self._get_device()

        if not device:

            speak(
                "No Spotify device is available."
            )

            return

        current = self.sp.current_playback()

        current_volume = 50

        if current and current.get("device"):

            volume = current["device"].get(
                "volume_percent"
            )

            if volume is not None:
                current_volume = volume

        new_volume = max(
            0,
            min(
                100,
                current_volume + amount
            )
        )

        self.sp.volume(
            new_volume,
            device_id=device["id"]
        )

        speak(
            f"Spotify volume set to {new_volume} percent."
        )

    # =====================================================
    # SET VOLUME
    # =====================================================

    def _set_volume_from_query(self, query):

        match = re.search(
            r"set volume(?: to)? (\d+)",
            query
        )

        if not match:

            speak(
                "Tell me a volume from zero to one hundred."
            )

            return

        volume = max(
            0,
            min(
                100,
                int(match.group(1))
            )
        )

        device = self._get_device()

        if not device:

            speak(
                "No Spotify device is available."
            )

            return

        self.sp.volume(
            volume,
            device_id=device["id"]
        )

        speak(
            f"Spotify volume set to {volume} percent."
        )

    # =====================================================
    # CURRENTLY PLAYING
    # =====================================================

    def _currently_playing(self):

        current = self.sp.current_playback()

        if not current or not current.get("item"):

            speak(
                "Spotify doesn't report a song "
                "playing right now."
            )

            return

        track = current["item"]

        artists = ", ".join(
            artist["name"]
            for artist in track.get(
                "artists",
                []
            )
        )

        speak(
            f"Spotify is playing {track['name']} by {artists}"
        )

    # =====================================================
    # SPOTIFY ERROR HANDLING
    # =====================================================

    def _handle_spotify_error(self, error):

        status = getattr(
            error,
            "http_status",
            None
        )

        message = getattr(
            error,
            "msg",
            str(error)
        )

        print(
            f"Spotify API error: HTTP {status} - {message}"
        )

        if status == 401:

            speak(
                "Spotify authorization expired. "
                "Please reconnect Spotify."
            )

        elif status == 403:

            speak(
                "Spotify denied the request. "
                "Check your app access, Premium subscription, "
                "and playback permissions."
            )

        elif status == 404:

            speak(
                "Spotify could not find an available playback "
                "device. Open Spotify on your phone or computer "
                "and try again."
            )

        elif status == 429:

            speak(
                "Spotify is rate limiting requests. "
                "Please try again shortly."
            )

        else:

            speak(
                "Spotify couldn't complete the request. "
                "Check the console."
            )