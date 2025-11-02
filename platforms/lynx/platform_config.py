"""
Atari Lynx platform configuration.
Uses No-Intro ROM sets from Internet Archive ni-roms collection.
"""

from typing import Dict, Any

# Import shared No-Intro settings from main config
try:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import BASE_DOWNLOAD_DIR, NOINTRO_EXTRACT_TO_SUBFOLDERS
except ImportError:
    # Fallback if config doesn't exist
    BASE_DOWNLOAD_DIR = "./roms"
    NOINTRO_EXTRACT_TO_SUBFOLDERS = False

# Platform identification
PLATFORM_ID = "lynx"
PLATFORM_NAME = "Atari Lynx"
RETROACHIEVEMENTS_CONSOLE_ID = 13

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# NoIntro platforms don't use traditional DAT files, but create a placeholder
DEFAULT_DAT_FILENAME = "lynx_nointro_info.json"

# Internet Archive collections (in order of preference)
IA_COLLECTIONS = [
    "ni-roms"
]

# No-Intro specific settings  
NOINTRO_ARCHIVE = "roms/Atari - Lynx (LYX).zip"
NOINTRO_EXTRACT_DIR = "nointro_lynx_roms"

# File format preferences
SUPPORTED_FORMATS = [".zip", ".7z", ".lnx", ".lyx"]
CONVERT_TO_CHD = False  # NoIntro platforms don't use CHD

# Subfolder extraction (uses shared No-Intro setting from config.py)
EXTRACT_TO_SUBFOLDERS = NOINTRO_EXTRACT_TO_SUBFOLDERS

# Region priority (higher number = higher priority)
REGION_PRIORITY = {
    "World": 100,
    "USA": 90,
    "Europe": 80,
    "Japan": 70,
}

# Additional metadata
PLATFORM_INFO = {
    "manufacturer": "Atari",
    "release_year": 1989,
    "type": "Handheld",
    "media": "Cartridge",
    "notes": "First color handheld gaming system with backlit LCD"
}
