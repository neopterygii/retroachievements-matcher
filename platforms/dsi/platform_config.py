"""
Nintendo DSi platform configuration for RetroAchievements ROM Matcher

Uses NoIntroDatMatcher for filename-based matching since RetroAchievements
uses custom RAHasher hashes for DSi games that don't match standard ROM hashes.
"""

import sys
import os
from pathlib import Path

# Add project root to path for imports
current_dir = Path(__file__).parent
project_root = current_dir.parent.parent
sys.path.insert(0, str(project_root))

# Import configuration values
try:
    from config import (
        RA_API_KEY, RA_API_USER, 
        BASE_DOWNLOAD_DIR, DEFAULT_MAX_WORKERS
    )
except ImportError:
    print("Error: config.py not found or incomplete.")
    print("Please copy config_template.py to config.py and add your RetroAchievements credentials.")
    sys.exit(1)

from platforms.common.nointro_dat_matcher import NoIntroDatMatcher

# Platform configuration
PLATFORM_ID = "dsi"
CONSOLE_ID = 18  # RetroAchievements console ID for Nintendo DSi (same as DS)
PLATFORM_NAME = "Nintendo DSi"

# No-Intro DAT configuration
NOINTRO_DAT_URL = "https://myrient.erista.me/files/No-Intro/Nintendo%20-%20Nintendo%20DSi%20(Decrypted)/"  # Myrient No-Intro DAT

# ROM collection source (for downloading if needed)
ROM_COLLECTION_URL = "https://myrient.erista.me/files/No-Intro/Nintendo%20-%20Nintendo%20DSi%20(Decrypted)/"  # Myrient ROM collection
COLLECTION_ID = f"nointro-dsi-{PLATFORM_ID}"  # Collection identifier for caching

# Download configuration
DEFAULT_DOWNLOAD_DIR = f"{BASE_DOWNLOAD_DIR}/{PLATFORM_ID}"
CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")

# File extensions for this platform
FILE_EXTENSIONS = ["dsi", "nds", "zip"]
DEFAULT_FILE_EXTENSION = "zip"

def get_matcher(api_key=None, api_user=None, download_dir=None, max_workers=None):
    """Get configured NoIntroDatMatcher instance for Nintendo DSi"""
    
    # Use provided values or fall back to config defaults
    api_key = api_key or RA_API_KEY
    api_user = api_user or RA_API_USER
    download_dir = download_dir or DEFAULT_DOWNLOAD_DIR
    max_workers = max_workers or DEFAULT_MAX_WORKERS
    
    return NoIntroDatMatcher(
        api_key=api_key,
        api_user=api_user,
        cache_dir=CACHE_DIR,
        download_dir=download_dir,
        collection_id=COLLECTION_ID,
        max_workers=max_workers,
        console_id=CONSOLE_ID,
        nointro_dat_url=NOINTRO_DAT_URL
    )

def run_matching(args):
    """Run DSi ROM matching using NoIntroDat approach"""
    
    # Get matcher instance
    matcher = get_matcher(
        api_key=args.api_key,
        api_user=args.api_user, 
        download_dir=args.download_dir,
        max_workers=args.max_workers
    )
    
    # Clear cache if requested
    if args.clear_cache:
        matcher.clear_cache()
    
    # Download/update DAT file if requested
    dat_file = os.path.join(CACHE_DIR, f"{PLATFORM_ID}_nointro.dat")
    if args.download_dat or not os.path.exists(dat_file):
        if NOINTRO_DAT_URL:
            if not matcher.download_nointro_dat(dat_file):
                print(f"Failed to download No-Intro DAT file for {PLATFORM_NAME}")
                return
        else:
            print(f"Warning: No DAT URL configured for {PLATFORM_NAME}")
            print("You'll need to manually place a No-Intro DAT file at:", dat_file)
            if not os.path.exists(dat_file):
                return
    
    # Generate output filename
    if not args.output:
        args.output = f"{PLATFORM_ID}_matches.txt"
    
    # Run the matching process
    matcher.run_matching(
        dat_file_path=dat_file,
        output_file=args.output,
        delay=args.delay,
        force_refresh=args.force_refresh,
        file_extension=DEFAULT_FILE_EXTENSION,
        download_files=args.download,
        use_threading=not args.no_threading,
        collection_ids=args.collections
    )

# Export platform configuration for CLI discovery
PLATFORM_CONFIG = {
    'id': PLATFORM_ID,
    'name': PLATFORM_NAME,
    'console_id': CONSOLE_ID,
    'matcher_type': 'nointro_dat',
    'description': f'{PLATFORM_NAME} ROMs using No-Intro DAT with filename matching',
    'file_extensions': FILE_EXTENSIONS,
    'default_extension': DEFAULT_FILE_EXTENSION,
    'collections': [COLLECTION_ID],
    'run_function': run_matching
}
