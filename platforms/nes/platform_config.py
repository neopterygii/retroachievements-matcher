"""
Nintendo Entertainment System (NES) platform configuration.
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
PLATFORM_ID = "nes"
PLATFORM_NAME = "NES"
RETROACHIEVEMENTS_CONSOLE_ID = 7

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# NoIntro platforms don't use traditional DAT files, but create a placeholder
DEFAULT_DAT_FILENAME = "nes_nointro_info.json"

# Internet Archive collections (in order of preference) 
IA_COLLECTIONS = [
    "ni-roms"
]

# No-Intro specific settings
NOINTRO_ARCHIVE = "roms/Nintendo - Nintendo Entertainment System (Headered).zip"
NOINTRO_EXTRACT_DIR = "nointro_nes_roms"
NOINTRO_ALTERNATIVE_ARCHIVES = [
    "roms/Nintendo - Nintendo Entertainment System (Headered).zip"  # Fallback with headers
]

# File format preferences
SUPPORTED_FORMATS = [".nes", ".zip"]
CONVERT_TO_CHD = False  # NoIntro platforms don't use CHD

# Subfolder extraction (uses shared No-Intro setting from config.py)
EXTRACT_TO_SUBFOLDERS = NOINTRO_EXTRACT_TO_SUBFOLDERS

# ROM validation settings
ROM_CONFIG = {
    'hash_algorithm': 'md5',
    'zip_support': True,
    'max_rom_size_mb': 4,  # NES ROMs are typically 32KB-1MB
    'header_detection': True  # Some NES ROMs have headers (iNES format)
}

# Legacy PLATFORM_CONFIG for compatibility
PLATFORM_CONFIG: Dict[str, Any] = {
    'platform_name': PLATFORM_NAME,
    'platform_id': RETROACHIEVEMENTS_CONSOLE_ID,
    'file_extensions': ['.nes'],
    'cache_dir': f'platforms/{PLATFORM_ID}/cache',
    'ia_config': {
        'collection': 'ni-roms',
        'platform_archive': NOINTRO_ARCHIVE,
        'extract_to': NOINTRO_EXTRACT_DIR,
        'alternative_archives': NOINTRO_ALTERNATIVE_ARCHIVES
    },
    'rom_config': ROM_CONFIG
}

# Region priority mapping (same as other platforms)
REGION_PRIORITY = {
    'USA': 100,
    'World': 95,
    'Europe': 90,
    'Japan': 80,
    'Asia': 70,
    'Korea': 60,
    'China': 50,
    'Brazil': 40,
    'Australia': 30,
    'Canada': 25,
    'France': 20,
    'Germany': 15,
    'Italy': 10,
    'Netherlands': 8,
    'Spain': 5,
    'Sweden': 3,
    'Unknown': 1
}
