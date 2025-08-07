#!/usr/bin/env python3
"""
Quick test to verify the Last.fm broadcasting configuration
"""

from src.mattybdiscordbot import config

print("🤖 Last.fm Configuration Test")
print("=" * 40)
print(f"LASTFM_ENABLED: {config.LASTFM_ENABLED}")
print(f"LASTFM_BROADCASTING_DEFAULT: {config.LASTFM_BROADCASTING_DEFAULT}")
print(f"LASTFM_ANNOUNCEMENT_INTERVAL: {config.LASTFM_ANNOUNCEMENT_INTERVAL}")
print(f"LASTFM_USERNAME: {config.LASTFM_USERNAME}")
print("=" * 40)

if config.LASTFM_ENABLED:
    if config.LASTFM_BROADCASTING_DEFAULT:
        print("✅ Broadcasting will be enabled by default")
    else:
        print("⏸️  Broadcasting will be disabled by default")
    print(f"📻 Announcements every {config.LASTFM_ANNOUNCEMENT_INTERVAL} seconds")
    print(f"🎵 Tracking user: {config.LASTFM_USERNAME}")
else:
    print("❌ Last.fm integration is disabled")
