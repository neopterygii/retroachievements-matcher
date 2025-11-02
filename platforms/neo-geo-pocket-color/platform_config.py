"""
Neo Geo Pocket Color platform configuration.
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
PLATFORM_ID = "neo-geo-pocket-color"
PLATFORM_NAME = "Neo Geo Pocket Color"
RETROACHIEVEMENTS_CONSOLE_ID = 14

# Download and storage paths (ROMM structure)
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_SUBDIR = "cache"

# NoIntro platforms don't use traditional DAT files, but create a placeholder
DEFAULT_DAT_FILENAME = "neo-geo-pocket-color_nointro_info.json"

# Internet Archive collections (in order of preference) 
IA_COLLECTIONS = [
    "ni-roms"
]

# No-Intro specific settings
NOINTRO_ARCHIVE = "roms/SNK - NeoGeo Pocket Color.zip"
NOINTRO_EXTRACT_DIR = "nointro_ngpc_roms"

# File format preferences
SUPPORTED_FORMATS = [".ngc", ".zip"]
CONVERT_TO_CHD = False  # NoIntro platforms don't use CHD

# Subfolder extraction (uses shared No-Intro setting from config.py)
EXTRACT_TO_SUBFOLDERS = NOINTRO_EXTRACT_TO_SUBFOLDERS

# ROM validation settings
ROM_CONFIG = {
    'hash_algorithm': 'md5',
    'zip_support': True,
    'max_rom_size_mb': 32,  # NGPC ROMs are typically 128KB-16MB
    'header_detection': False  # NGPC ROMs don't typically have headers
}

# Legacy PLATFORM_CONFIG for compatibility
PLATFORM_CONFIG: Dict[str, Any] = {
    'platform_name': PLATFORM_NAME,
    'platform_id': RETROACHIEVEMENTS_CONSOLE_ID,
    'file_extensions': ['.ngc'],
    'cache_dir': f'platforms/{PLATFORM_ID}/cache',
    'ia_config': {
        'collection': 'ni-roms',
        'platform_archive': NOINTRO_ARCHIVE,
        'extract_to': NOINTRO_EXTRACT_DIR
    },
    'rom_config': ROM_CONFIG
}

# Region priority mapping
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
