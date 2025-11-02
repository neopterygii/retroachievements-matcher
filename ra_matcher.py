#!/usr/bin/env python3
"""
RetroAchievements Multi-Platform Matcher
Main script for matching RetroAchievements games with Redump DAT files across different platforms.
"""

import argparse
import sys
import os
import time
from pathlib import Path
import importlib.util
from typing import Dict, Any

try:
    import config
    DEFAULT_API_KEY = getattr(config, 'RA_API_KEY', None)
    DEFAULT_API_USER = getattr(config, 'RA_API_USER', None)
    DEFAULT_MAX_WORKERS = getattr(config, 'DEFAULT_MAX_WORKERS', 4)
    DEFAULT_API_DELAY = getattr(config, 'DEFAULT_API_DELAY', 2.0)
    AUTO_DOWNLOAD_DAT = getattr(config, 'AUTO_DOWNLOAD_DAT', True)
    SHOW_MATCH_PREVIEW = getattr(config, 'SHOW_MATCH_PREVIEW', True)
except ImportError:
    DEFAULT_API_KEY = None
    DEFAULT_API_USER = None
    DEFAULT_MAX_WORKERS = 4
    DEFAULT_API_DELAY = 2.0
    AUTO_DOWNLOAD_DAT = True
    SHOW_MATCH_PREVIEW = True

def load_platform_config(platform: str) -> Dict[str, Any]:
    """Load configuration for the specified platform"""
    platform_dir = Path(__file__).parent / "platforms" / platform
    config_file = platform_dir / "platform_config.py"
    
    if not config_file.exists():
        raise ValueError(f"Platform '{platform}' not found. Config file missing: {config_file}")
    
    spec = importlib.util.spec_from_file_location(f"{platform}_config", config_file)
    config_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config_module)
    
    config = {}
    for attr in dir(config_module):
        if not attr.startswith('_'):
            config[attr.lower()] = getattr(config_module, attr)
    
    return config

def get_available_platforms() -> list:
    """Get list of available platforms"""
    platforms_dir = Path(__file__).parent / "platforms"
    platforms = []
    
    for item in platforms_dir.iterdir():
        if item.is_dir() and item.name not in ['__pycache__', 'common']:
            config_file = item / "platform_config.py"
            if config_file.exists():
                platforms.append(item.name)
    
    return sorted(platforms)

def create_platform_matcher(platform: str, config: Dict[str, Any], api_key: str, api_user: str, 
                          download_dir: str = None, max_workers: int = 4):
    """Create a matcher instance for the specified platform"""
    platform_dir = Path(__file__).parent / "platforms" / platform
    
    cache_dir = platform_dir / config['cache_subdir']
    if download_dir is None:
        download_dir = config['default_download_dir']
    
    if platform in ["ps2", "psx", "saturn", "dc", "psp", "3do"]:
        from platforms.common.redump_matcher import RedumpMatcher
        
        matcher = RedumpMatcher(
            api_key=api_key,
            api_user=api_user,
            cache_dir=str(cache_dir),
            download_dir=download_dir,
            collection_id=config['ia_collections'][0],
            max_workers=max_workers,
            console_id=config['retroachievements_console_id'],
            redump_dat_url=config['redump_dat_url']
        )
        
        return matcher, config
        
    elif platform in ["snes", "nes", "gb", "gbc", "gba", "n64", "genesis", "sms", "gamegear", "atari2600", "atari7800", "neo-geo-pocket-color", "tg16", "appleii", "lynx", "intellivision", "pokemon-mini", "neo-geo-pocket", "jaguar"]:
        from platforms.common.nointro_matcher import NoIntroMatcher
        
        matcher = NoIntroMatcher(
            api_key=api_key,
            api_user=api_user,
            platform_config=config,
            cache_dir=str(cache_dir),
            download_dir=download_dir,
            max_workers=max_workers
        )
        
        return matcher, config
        
    elif config.get('myrient_base_url'):
        # Use MyrientMatcher for platforms that specify a Myrient URL (like DS)
        from platforms.common.myrient_matcher import MyrientMatcher
        
        matcher = MyrientMatcher(
            console_id=config['retroachievements_console_id'],
            base_url=config['myrient_base_url'],
            cache_dir=str(cache_dir),
            api_key=api_key,
            api_user=api_user,
            download_dir=download_dir,
            platform_config=config
        )
        
        return matcher, config
        
    else:
        raise ValueError(f"Platform '{platform}' not yet implemented")

def main():
    parser = argparse.ArgumentParser(
        description='RetroAchievements Multi-Platform ROM Matcher',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
Available platforms: {', '.join(get_available_platforms())}

Default behavior: Find matching games and prepare for download
Use --download to proceed with downloading matched ROMs

Examples:
  {sys.argv[0]} ps2                                    # Find PS2 matches, show preview
  {sys.argv[0]} ps2 --download                         # Find PS2 matches and download them
  {sys.argv[0]} ps2 --download-dat                     # Only download DAT file
  {sys.argv[0]} ps2 --download-files game1.zip game2.zip  # Download specific files
  {sys.argv[0]} ps2 --limit 50                         # Preview first 50 matches
""")
    
    parser.add_argument('platform', choices=get_available_platforms(),
                       help='Platform to process')
    
    creds_required = DEFAULT_API_KEY is None or DEFAULT_API_USER is None
    parser.add_argument('--api-key', required=creds_required,
                       default=DEFAULT_API_KEY,
                       help='RetroAchievements API key (or set in config.py)')
    parser.add_argument('--api-user', required=creds_required,
                       default=DEFAULT_API_USER,
                       help='RetroAchievements API username (or set in config.py)')
    
    parser.add_argument('--download-dir',
                       help='Directory to download ROMs (uses platform default if not specified)')
    
    parser.add_argument('--download', action='store_true',
                       help='Download all matching ROM files (default: just find matches)')
    parser.add_argument('--download-dat', action='store_true',
                       help='Download/update the platform DAT file only')
    parser.add_argument('--download-files', nargs='+', metavar='FILE',
                       help='Download specific files by name')
    
    parser.add_argument('--limit', type=int,
                       help='Limit number of games to process (for testing/preview)')
    parser.add_argument('--collections', nargs='+',
                       help='Internet Archive collections to search (overrides platform default)')
    parser.add_argument('--max-workers', type=int, default=DEFAULT_MAX_WORKERS,
                       help=f'Maximum number of download workers (default: {DEFAULT_MAX_WORKERS})')
    parser.add_argument('--delay', type=float, default=DEFAULT_API_DELAY,
                       help=f'Delay between RetroAchievements API requests in seconds (default: {DEFAULT_API_DELAY})')
    parser.add_argument('--clear-cache', action='store_true',
                       help='Clear platform cache before running')
    parser.add_argument('--force-refresh', action='store_true',
                       help='Force refresh of cached data')
    parser.add_argument('--no-preview', action='store_true',
                       help='Skip showing match preview (go straight to action)')
    
    args = parser.parse_args()
    
    try:
        print(f"Loading platform configuration for: {args.platform}")
        config = load_platform_config(args.platform)
        
        platform_config_dict = config.get('platform_config', {})
        platform_name = platform_config_dict.get('platform_name', args.platform.upper())
        console_id = config.get('retroachievements_console_id', 'Unknown')
        print(f"Platform: {platform_name} (Console ID: {console_id})")
        
        matcher, platform_config = create_platform_matcher(
            args.platform, 
            config, 
            args.api_key, 
            args.api_user,
            args.download_dir,
            args.max_workers
        )
        
        if args.clear_cache:
            print("Clearing platform cache...")
            matcher.clear_cache()
        
        if args.download_files:
            print(f"Downloading specific files: {args.download_files}")
            collections = args.collections if args.collections else config['ia_collections']
            matcher.download_files_with_ia(args.download_files, collections)
            print("Download completed!")
            return 0
        
        if args.download_dat:
            print(f"Downloading {args.platform.upper()} DAT file...")
            cache_dir = Path(__file__).parent / "platforms" / args.platform / config['cache_subdir']
            cache_dir.mkdir(exist_ok=True)
            dat_filepath = cache_dir / config['default_dat_filename']
            success = matcher.download_redump_dat(str(dat_filepath))
            if success:
                print("DAT file downloaded successfully!")
            else:
                print("Failed to download DAT file")
                return 1
            
            if not args.download:
                return 0
        
        print("Finding matching games...")
        cache_dir = Path(__file__).parent / "platforms" / args.platform / config['cache_subdir']
        cache_dir.mkdir(exist_ok=True)
        dat_filepath = cache_dir / config['default_dat_filename']
        
        if not dat_filepath.exists() and AUTO_DOWNLOAD_DAT:
            print(f"DAT file not found, downloading: {dat_filepath}")
            success = matcher.download_redump_dat(str(dat_filepath))
            if not success:
                print("Failed to download DAT file")
                return 1
        elif not dat_filepath.exists():
            print(f"DAT file not found: {dat_filepath}")
            print("Run with --download-dat to download the DAT file")
            return 1
        
        collections = args.collections if args.collections else config['ia_collections']
        
        from platforms.common.redump_matcher import RedumpMatcher
        from platforms.common.nointro_matcher import NoIntroMatcher
        
        if isinstance(matcher, RedumpMatcher):
            print("Using Redump matching approach (individual API calls)...")
            matches = []
            
            original_all_matches = []
            
            def capture_matches(game_title, ra_file, redump_name):
                original_all_matches.append((game_title, ra_file, redump_name))
            
            redump_games = matcher.parse_redump_dat(str(dat_filepath))
            if not redump_games:
                print("No games found in DAT file")
                return 1
            
            ra_games = matcher.get_console_game_list(force_refresh=args.force_refresh)
            if not ra_games:
                print("No games found on RetroAchievements")
                return 1
            
            if args.limit:
                ra_games = ra_games[:args.limit]
                print(f"Limited to first {args.limit} games for processing")
            
            print(f"Processing {len(ra_games)} games with individual API calls...")
            
            for i, game in enumerate(ra_games):
                game_id = game.get('ID')
                game_title = game.get('Title', 'Unknown')
                
                if not game_id:
                    continue
                
                print(f"[{i+1:3d}/{len(ra_games)}] {game_title}")
                
                try:
                    supported_files = matcher.get_game_hashes(game_id, game, force_refresh=args.force_refresh)
                    
                    if supported_files:
                        # Apply region selection if multiple files
                        if len(supported_files) > 1:
                            selected_files = matcher.select_best_region_hashes(supported_files, game_title)
                        else:
                            selected_files = supported_files
                        
                        game_matches = matcher.find_matches(selected_files, redump_games)
                        for ra_file, redump_name in game_matches:
                            matches.append((game_title, ra_file, redump_name))
                    
                    if not matcher.load_game_hashes(game_id) or args.force_refresh:
                        time.sleep(args.delay)
                        
                except Exception as e:
                    print(f"Error processing {game_title}: {e}")
                    continue
            
        elif isinstance(matcher, NoIntroMatcher):
            print("Using NoIntro matching approach (bulk optimization)...")
            matches = matcher.find_all_matches(
                str(dat_filepath), 
                collections, 
                limit=args.limit,
                force_refresh=args.force_refresh,
                delay=args.delay
            )
        else:
            print("Using fallback matching approach...")
            matches = matcher.find_all_matches(
                str(dat_filepath), 
                collections, 
                limit=args.limit,
                force_refresh=args.force_refresh,
                delay=args.delay
            )
        
        if not matches:
            print("No matches found")
            return 0
        
        print(f"\nFound {len(matches)} matching games")
        
        print("\nPreview of matches:")
        preview_count = min(10, len(matches))
        for i, (game_title, ra_file, redump_name) in enumerate(matches[:preview_count]):
            print(f"  {i+1:2d}. {game_title}")
            print(f"      RA: {ra_file}")
            
            # Extract filename from URL if it's a full URL
            if redump_name and redump_name.startswith('http'):
                from urllib.parse import unquote
                import os
                filename = unquote(os.path.basename(redump_name))
                print(f"      -> {filename}")
            else:
                print(f"      -> {redump_name}")
        
        if len(matches) > preview_count:
            print(f"      ... and {len(matches) - preview_count} more matches")
        
        if args.download:
            print(f"\nDownloading {len(matches)} matched ROM files...")
            filenames = [redump_name for _, _, redump_name in matches]
            # Debug: Show count instead of full URL list to avoid wall of text
            print(f"DEBUG: Starting download of {len(filenames)} files...")
            matcher.download_files_with_ia(filenames, collections)
            print("Download completed!")
        else:
            print(f"\nFound {len(matches)} games ready for download.")
            print("Add --download to proceed with downloading all matched ROMs.")
            print("Add --limit N to preview fewer matches.")
        
        return 0
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user")
        return 1
    except Exception as e:
        print(f"Error: {e}")
        return 1

if __name__ == "__main__":
    exit(main())
