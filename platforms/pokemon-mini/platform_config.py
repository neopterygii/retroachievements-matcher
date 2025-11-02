"""
Pokémon mini platform configuration.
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
PLATFORM_ID = "pokemon-mini"
PLATFORM_NAME = "Pokémon mini"
RETROACHIEVEMENTS_CONSOLE_ID = 24

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# NoIntro platforms don't use traditional DAT files, but create a placeholder
DEFAULT_DAT_FILENAME = "pokemon-mini_nointro_info.json"

# Internet Archive collections (in order of preference)
IA_COLLECTIONS = [
    "ni-roms"
]

# No-Intro specific settings
NOINTRO_ARCHIVE = "roms/Nintendo - Pokemon Mini.zip"
NOINTRO_EXTRACT_DIR = "nointro_pokemon-mini_roms"

# File format preferences
SUPPORTED_FORMATS = [".zip", ".7z", ".min"]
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

# Optional: Extract ROMs to individual subfolders for better organization
# EXTRACT_TO_SUBFOLDERS = True

# Additional metadata
PLATFORM_INFO = {
    "manufacturer": "Nintendo",
    "release_year": 2001,
    "type": "Handheld",
    "media": "Cartridge",
    "notes": "Nintendo's smallest handheld gaming device"
}
