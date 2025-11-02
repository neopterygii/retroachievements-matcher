"""
Apple II platform configuration.
Uses TOSEC collection from Internet Archive (preferred by RetroAchievements).
"""

from typing import Dict, Any

# Import base download directory from main config
try:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import BASE_DOWNLOAD_DIR
except ImportError:
    # Fallback if config doesn't exist
    BASE_DOWNLOAD_DIR = "./roms"

# Platform identification
PLATFORM_ID = "appleii"
PLATFORM_NAME = "Apple II"
RETROACHIEVEMENTS_CONSOLE_ID = 38

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# DAT file placeholder (TOSEC doesn't use traditional DAT files)
DEFAULT_DAT_FILENAME = "appleii_tosec_info.json"

# TOSEC specific settings - compatible with NoIntroMatcher
PLATFORM_TYPE = "tosec"
IA_COLLECTIONS = ["Apple_2_TOSEC_2012_04_23"]  # Apple II TOSEC collection
NOINTRO_ARCHIVE = "Apple_2_TOSEC_2012_04_23.zip"  # Archive filename in collection
NOINTRO_EXTRACT_DIR = "tosec_apple2_roms"

# File format preferences
SUPPORTED_FORMATS = [".dsk", ".do", ".po", ".woz", ".nib", ".zip", ".7z"]
CONVERT_TO_CHD = False  # Apple II doesn't use CHD

# Apple II specific: extract ROMs to individual subfolders for better organization
EXTRACT_TO_SUBFOLDERS = True

# Region priority (Apple II was primarily US-focused)
REGION_PRIORITY = {
    "USA": 100,
    "World": 80,
    "Europe": 70,
}

# Additional metadata
PLATFORM_INFO = {
    "manufacturer": "Apple",
    "release_year": 1977,
    "type": "Computer",
    "media": "Floppy Disk",
    "notes": "Historic personal computer with extensive software library"
}
