"""
Atari 2600 platform configuration.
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
PLATFORM_ID = "atari2600"
PLATFORM_NAME = "Atari 2600"
RETROACHIEVEMENTS_CONSOLE_ID = 25

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# NoIntro platforms don't use traditional DAT files, but create a placeholder
DEFAULT_DAT_FILENAME = "atari2600_nointro_info.json"

# Internet Archive collections (in order of preference) 
IA_COLLECTIONS = [
    "ni-roms"
]

# No-Intro specific settings
NOINTRO_ARCHIVE = "roms/Atari - 2600.zip"
NOINTRO_EXTRACT_DIR = "nointro_atari2600_roms"

# File format preferences
SUPPORTED_FORMATS = [".a26", ".bin", ".zip"]
CONVERT_TO_CHD = False  # NoIntro platforms don't use CHD

# Subfolder extraction (uses shared No-Intro setting from config.py)
EXTRACT_TO_SUBFOLDERS = NOINTRO_EXTRACT_TO_SUBFOLDERS

# Optional: Extract ROMs to individual subfolders for better organization
# EXTRACT_TO_SUBFOLDERS = True

# Region priority (higher number = higher priority)
REGION_PRIORITY = {
    "USA": 100,
    "World": 95,
    "Europe": 90,
    "Japan": 80
}

# ROM validation settings
ROM_CONFIG = {
    'hash_algorithm': 'md5',
    'zip_support': True,
    'max_rom_size_mb': 1,  # Atari 2600 ROMs are typically 2KB-32KB
    'header_detection': False  # Atari 2600 ROMs don't typically have headers
}
