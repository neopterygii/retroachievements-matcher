"""
PSP Platform Configuration
Contains platform-specific settings for RetroAchievements matcher
"""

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

PLATFORM_ID = "psp"
PLATFORM_NAME = "PlayStation Portable"
RETROACHIEVEMENTS_CONSOLE_ID = 41  # PSP console ID in RetroAchievements

# Download and storage paths
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"  # Will be created under platforms/psp/

# Redump DAT file configuration
REDUMP_DAT_URL = "http://redump.org/datfile/psp/"
DEFAULT_DAT_FILENAME = "psp_redump.dat"

# Internet Archive collections (in order of preference)
IA_COLLECTIONS = [
    "sony_playstation_portable_part1",
    "sony_playstation_portable_part2",
    "sony_playstation_portable_part3",
    "sony_playstation_portable_part4"
]


# File format preferences
CONVERT_TO_CHD = False  # PSP uses ISO/CSO formats
SUPPORTED_FORMATS = [".zip", ".7z", ".iso", ".cso"]

# Region priority (higher number = higher priority)
REGION_PRIORITY = {
    "USA": 100,
    "Europe": 90,
    "Japan": 80,
    "World": 70,
    "Korea": 60,
    "Asia": 50,
    "Brazil": 40,
    "Australia": 30,
    "Spain": 25,
    "France": 20,
    "Germany": 15,
    "Italy": 10,
    "Netherlands": 5,
}

# Platform-specific normalization rules
NORMALIZATION_RULES = {
    "remove_patterns": [
        r"\s*\(USA\s*v\d+\.\d+\)",  # Version info
        r"\s*\(UMD\s*VIDEO\)",      # UMD Video discs
    ],
    "replace_patterns": {
        # Common PSP title variations
        "God of War - Chains of Olympus": "God of War: Chains of Olympus",
        "Final Fantasy VII - Crisis Core": "Crisis Core: Final Fantasy VII",
    }
}
