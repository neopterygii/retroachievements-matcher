"""
PS2 Platform Configuration
Contains platform-specific settings for RetroAchievements matcher
"""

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
PLATFORM_ID = "ps2"
PLATFORM_NAME = "PlayStation 2"
RETROACHIEVEMENTS_CONSOLE_ID = 21  # PS2 console ID in RetroAchievements

# Download and storage paths
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"  # Will be created under platforms/ps2/

# Redump DAT file configuration
REDUMP_DAT_URL = "http://redump.org/datfile/ps2/"
DEFAULT_DAT_FILENAME = "ps2_redump.dat"

# Internet Archive collections (in order of preference)
IA_COLLECTIONS = [
    "sony_playstation2_a",
    "sony_playstation2_b",
    "sony_playstation2_c",
    "sony_playstation2_d_part1",
    "sony_playstation2_d_part2",
    "sony_playstation2_e",
    "sony_playstation2_f",
    "sony_playstation2_g",
    "sony_playstation2_h",
    "sony_playstation2_i",
    "sony_playstation2_j",
    "sony_playstation2_k",
    "sony_playstation2_l",
    "sony_playstation2_m_part1",
    "sony_playstation2_m_part2",
    "sony_playstation2_n",
    "sony_playstation2_o_part1",
    "sony_playstation2_o_part2",
    "sony_playstation2_p",
    "sony_playstation2_q",
    "sony_playstation2_r",
    "sony_playstation2_s_part1",
    "sony_playstation2_s_part2",
    "sony_playstation2_s_part3",
    "sony_playstation2_s_part4",
    "sony_playstation2_t",
    "sony_playstation2_u",
    "sony_playstation2_v",
    "sony_playstation2_w",
    "sony_playstation2_x",
    "sony_playstation2_y",
    "sony_playstation2_z"
]

# File format preferences
CONVERT_TO_CHD = True
SUPPORTED_FORMATS = [".zip", ".7z", ".chd"]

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
    # Add more regions as needed
}

# Platform-specific normalization rules
NORMALIZATION_RULES = {
    # Remove common platform-specific prefixes/suffixes
    "remove_patterns": [
        r"\s*\(USA\s*v\d+\.\d+\)",  # Version info
        r"\s*\(Disc\s+\d+\)",       # Multi-disc info  
    ],
    "replace_patterns": {
        # Common title variations
        "Grand Theft Auto - Vice City": "Grand Theft Auto: Vice City",
        "Medal of Honor - Frontline": "Medal of Honor: Frontline",
    }
}
