"""
3DO Interactive Multiplayer platform configuration.
Uses Redump collections for disc-based games with CHD conversion.
"""

from typing import Dict, Any

# Platform identification

# Import base download directory from main config
try:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import BASE_DOWNLOAD_DIR
except ImportError:
    # Fallback if config doesn't exist
    BASE_DOWNLOAD_DIR = "./roms"

PLATFORM_ID = "3do"
PLATFORM_NAME = "3DO Interactive Multiplayer"
RETROACHIEVEMENTS_CONSOLE_ID = 43

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# Redump DAT file configuration
REDUMP_DAT_URL = "http://redump.org/datfile/3do/"
DEFAULT_DAT_FILENAME = "3do_redump.dat"

# Internet Archive collections (in order of preference)
IA_COLLECTIONS = [
    "redump.panasonic_3do"
]

# Redump-specific settings
REDUMP_SYSTEMS = ["panasonic-3do"]

# Supported file formats
SUPPORTED_FORMATS = [".zip", ".7z", ".chd", ".iso", ".bin", ".cue"]

# Platform uses Redump matching (disc-based)
PLATFORM_TYPE = "redump"

# Enable CHD conversion for disc-based games  
CONVERT_TO_CHD = True

# Additional metadata
PLATFORM_INFO = {
    "manufacturer": "Panasonic",
    "release_year": 1993,
    "type": "Console",
    "media": "CD-ROM",
    "notes": "Advanced 32-bit console with ARM60 CPU"
}
