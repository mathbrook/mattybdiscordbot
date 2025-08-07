"""
Last.fm integration handler for Discord bot.
Handles music tracking, announcements, and user profile information.
"""

import discord
import random
import logging
import pylast
from typing import Tuple, Optional
from . import config

logger = logging.getLogger("mattybdiscordbot.lastfm")

class LastFMHandler:
    """Handler class for Last.fm integration with Discord bot."""
    
    def __init__(self):
        """Initialize Last.fm client and configuration."""
        self.enabled = config.LASTFM_ENABLED
        self.username = config.LASTFM_USERNAME
        self.announcement_interval = config.LASTFM_ANNOUNCEMENT_INTERVAL
        
        if not self.enabled:
            logger.info("Last.fm integration is disabled")
            return
            
        # Initialize Last.fm client
        try:
            self._password_hash = pylast.md5(config.LASTFM_PASSWORD)
            self._api_key = config.LASTFM_API_KEY
            self._shared_secret = config.LASTFM_SHARED_SECRET
            
            self.client = pylast.LastFMNetwork(
                api_key=self._api_key,
                api_secret=self._shared_secret,
                username=self.username,
                password_hash=self._password_hash,
            )
            self.client.enable_rate_limit()
            
            # Get user profile picture
            self._user_pfp = self.user.get_image(size=pylast.SIZE_MEDIUM)
            logger.info(f"Last.fm integration initialized successfully. User pfp: {self._user_pfp}")
            
        except Exception as e:
            logger.error(f"Failed to initialize Last.fm client: {e}")
            self.enabled = False
            
    @property
    def user(self) -> Optional[pylast.User]:
        """Get the Last.fm user object."""
        if not self.enabled:
            return None
        return self.client.get_user(self.username)

    @property
    def user_pfp(self) -> str:
        """Get the user's profile picture URL."""
        return getattr(self, '_user_pfp', '')

    def get_current_song(self) -> Optional[pylast.Track | pylast.PlayedTrack]:
        """
        Get the current or most recently played song.
        
        Returns:
            Current playing track or most recent track, None if unavailable.
        """
        if not self.enabled:
            return None
            
        try:
            # Try to get currently playing song
            song = self.user.get_now_playing()
            
            # If nothing is playing, get the most recent track
            if song is None:
                recent_tracks = self.user.get_recent_tracks(limit=1)
                if recent_tracks:
                    song = recent_tracks[0]
                    
            return song
            
        except Exception as e:
            logger.error(f"Failed to get current song: {e}")
            return None

    def create_listening_embed(self) -> Tuple[str, discord.Embed]:
        """
        Create a Discord embed for the current listening status.
        
        Returns:
            Tuple of (message_text, embed) for the current song.
        """
        if not self.enabled:
            return "Last.fm integration is disabled", discord.Embed(title="Music disabled")
            
        song = self.get_current_song()
        
        embed = discord.Embed(
            title=f"{self.username}'s current jam!",
            color=random.randint(0, 0xFFFFFF),
        )
        
        if not song:
            msg = f"{self.username} is not currently listening to anything"
            embed.add_field(name="Status", value="No music playing")
            embed.set_thumbnail(url=self.user_pfp)
            return msg, embed
            
        if isinstance(song, pylast.Track):
            try:
                # Get track information
                title = song.title
                artist = str(song.artist)
                album = song.get_album()
                album_title = album.title if album else "Unknown Album"
                
                # Add embed fields
                embed.add_field(name="Song", value=title, inline=False)
                embed.add_field(name="Album", value=album_title, inline=True)
                embed.add_field(name="Artist", value=artist, inline=True)
                
                # Try to get cover art
                try:
                    cover_url = song.get_cover_image(pylast.SIZE_EXTRA_LARGE)
                    if cover_url:
                        embed.set_image(url=cover_url)
                except Exception as e:
                    logger.debug(f"Could not get cover art: {e}")
                
                # Add footer with play counts
                try:
                    user_playcount = song.get_userplaycount()
                    total_scrobbles = self.user.get_playcount()
                    embed.set_footer(
                        text=f"Scrobbles of this track: {user_playcount} | Total scrobbles: {total_scrobbles}"
                    )
                except Exception as e:
                    logger.debug(f"Could not get play counts: {e}")
                
                # Set user thumbnail
                embed.set_thumbnail(url=self.user_pfp)
                
                msg = f"{self.username} is listening to: {title} from {album_title}, by {artist}"
                
            except Exception as e:
                logger.error(f"Error creating embed for track: {e}")
                msg = f"{self.username} is listening to something, but couldn't get details"
                embed.add_field(name="Error", value="Could not retrieve track details")
                
        else:
            # Handle PlayedTrack or other types
            logger.debug(f"Song is not a Track, it is a {type(song)}")
            try:
                # Try to get basic info
                if hasattr(song, 'track'):
                    track = song.track
                    title = track.title if hasattr(track, 'title') else str(track)
                    artist = str(track.artist) if hasattr(track, 'artist') else "Unknown Artist"
                else:
                    title = str(song)
                    artist = "Unknown Artist"
                    
                embed.add_field(name="Recent Track", value=title, inline=False)
                embed.add_field(name="Artist", value=artist, inline=True)
                embed.set_thumbnail(url=self.user_pfp)
                
                msg = f"{self.username} recently listened to: {title} by {artist}"
                
            except Exception as e:
                logger.error(f"Error processing played track: {e}")
                msg = f"{self.username} was listening to something"
                embed.add_field(name="Recent Activity", value="Music was playing")
        
        return msg, embed

    def should_announce(self, last_message: str, current_message: str) -> bool:
        """
        Determine if a new song announcement should be made.
        
        Args:
            last_message: The last announced message
            current_message: The current message to potentially announce
            
        Returns:
            True if announcement should be made, False otherwise
        """
        if not self.enabled:
            return False
            
        # Announce if the message has changed (new song)
        return last_message != current_message

# Global instance
lastfm_handler = LastFMHandler()
