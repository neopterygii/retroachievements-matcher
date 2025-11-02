"""
Atari Jaguar platfor# No-Intro specific settings
NOINTRO_ARCHIVE = "roms/Atari - Jaguar.zip"
NOINTRO_EXTRACT_DIR = "nointro_jaguar_roms"

# File format preferences
SUPPORTED_FORMATS = [".zip", ".7z", ".j64", ".jag", ".rom", ".abs", ".bin"]
CONVERT_TO_CHD = False  # NoIntro platforms don't use CHD

# Subfolder extraction (uses shared No-Intro setting from config.py)
EXTRACT_TO_SUBFOLDERS = NOINTRO_EXTRACT_TO_SUBFOLDERS

# Region priority (higher number = higher priority)
REGION_PRIORITY = {
    "USA": 100,
    "Europe": 80,
    "World": 70,
}ion.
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
PLATFORM_ID = "jaguar"
PLATFORM_NAME = "Atari Jaguar"
RETROACHIEVEMENTS_CONSOLE_ID = 17

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# NoIntro platforms don't use traditional DAT files, but create a placeholder
DEFAULT_DAT_FILENAME = "jaguar_nointro_info.json"

# Internet Archive collections (in order of preference)
IA_COLLECTIONS = [
    "ni-roms"
]

# No-Intro specific settings
NOINTRO_ARCHIVE = "roms/Atari - Jaguar (J64).zip"
NOINTRO_EXTRACT_DIR = "nointro_jaguar_roms"

# Supported file formats
SUPPORTED_FORMATS = [".zip", ".7z", ".j64", ".jag", ".rom", ".abs", ".cof", ".bin", ".prg"]

# Platform uses No-Intro matching (cartridge-based)
PLATFORM_TYPE = "nointro"

# Disable CHD conversion for cartridge-based games
CONVERT_TO_CHD = False

# Optional: Extract ROMs to individual subfolders for better organization
# EXTRACT_TO_SUBFOLDERS = True

# Additional metadata
PLATFORM_INFO = {
    "manufacturer": "Atari",
    "release_year": 1993,
    "type": "Console", 
    "media": "Cartridge",
    "notes": "Atari's final home console, marketed as 64-bit"
}
