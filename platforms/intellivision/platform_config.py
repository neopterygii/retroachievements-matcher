"""
Intellivision platform configuration.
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
PLATFORM_ID = "intellivision"
PLATFORM_NAME = "Intellivision"
RETROACHIEVEMENTS_CONSOLE_ID = 45

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# NoIntro platforms don't use traditional DAT files, but create a placeholder
DEFAULT_DAT_FILENAME = "intellivision_nointro_info.json"

# Internet Archive collections (in order of preference)
IA_COLLECTIONS = [
    "ni-roms"
]

# No-Intro specific settings
NOINTRO_ARCHIVE = "roms/Mattel - Intellivision.zip"
NOINTRO_EXTRACT_DIR = "nointro_intellivision_roms"

# File format preferences
SUPPORTED_FORMATS = [".zip", ".7z", ".int", ".bin", ".rom"]
CONVERT_TO_CHD = False  # NoIntro platforms don't use CHD

# Subfolder extraction (uses shared No-Intro setting from config.py)
EXTRACT_TO_SUBFOLDERS = NOINTRO_EXTRACT_TO_SUBFOLDERS

# Optional: Extract ROMs to individual subfolders for better organization
# EXTRACT_TO_SUBFOLDERS = True

# Region priority (higher number = higher priority)
REGION_PRIORITY = {
    "USA": 100,
    "Europe": 80,
    "World": 70,
}

# Additional metadata
PLATFORM_INFO = {
    "manufacturer": "Mattel",
    "release_year": 1979,
    "type": "Console",
    "media": "Cartridge",
    "notes": "16-bit console with unique directional disc controller"
}
