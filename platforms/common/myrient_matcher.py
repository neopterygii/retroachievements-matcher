"""
Myrient directory scraper and matcher for Nintendo DS ROMs.

This is a temporary workaround for DS ROM matching while we wait for proper
No-Intro DAT files to be available on Internet Archive.
"""

import os
import re
import requests
try:
    import aiohttp
    import asyncio
    AIOHTTP_AVAILABLE = True
except ImportError:
    AIOHTTP_AVAILABLE = False
import json
import time
from urllib.parse import urljoin, unquote, urlparse
from bs4 import BeautifulSoup
from typing import List, Dict, Optional, Tuple, Set
from pathlib import Path
from datetime import datetime
import logging

from .cache import CacheManager

logger = logging.getLogger(__name__)


class MyrientMatcher:
    """
    Matcher that scrapes Myrient directory listings for ROM names.
    
    This is designed as a temporary solution for Nintendo DS ROMs until proper
    No-Intro support is available through Internet Archive.
    """
    
    def __init__(self, console_id: int, base_url: str, cache_dir: str, api_key: str = None, api_user: str = None, download_dir: str = None, platform_config: dict = None):
        """
        Initialize the Myrient matcher.
        
        Args:
            console_id: RetroAchievements console ID
            base_url: Base URL for the Myrient directory (e.g., https://myrient.erista.me/files/No-Intro/Nintendo%20-%20Nintendo%20DS%20(Decrypted)/)
            cache_dir: Directory to store cached ROM list
            api_key: RetroAchievements API key (optional, for RA API calls)
            api_user: RetroAchievements API user (optional, for RA API calls)
            download_dir: Directory to download ROMs to
            platform_config: Platform configuration dict (for extraction options, etc.)
        """
        self.console_id = console_id
        self.base_url = base_url.rstrip('/') + '/'
        self.cache = CacheManager(cache_dir)
        self.cache_dir = Path(cache_dir)
        self.rom_list_cache_key = f"myrient_rom_list_{console_id}"
        self.download_dir = download_dir or './roms'
        self.platform_config = platform_config or {}
        
        # RetroAchievements API setup
        self.ra_base_url = "https://retroachievements.org"
        self.api_key = api_key
        self.api_user = api_user
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Myrient-ROM-Matcher/1.0'
        })
        
        # Setup hashes cache directory
        self.hashes_cache_dir = self.cache_dir / "game_hashes"
        self.hashes_cache_dir.mkdir(exist_ok=True)
        
    def download_rom_list(self) -> List[Dict[str, str]]:
        """
        Scrape the Myrient directory page to get available ROM files.
        
        Returns:
            List of ROM info dictionaries with 'name' and 'url' keys
        """
        logger.info(f"Scraping ROM list from Myrient: {self.base_url}")
        
        try:
            response = requests.get(self.base_url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            rom_list = []
            
            # Look for links to .zip files (Nintendo DS ROMs are zipped)
            for link in soup.find_all('a', href=True):
                href = link['href']
                
                # Skip parent directory links and non-ROM files
                if href in ['../', '../', '/'] or not href.endswith('.zip'):
                    continue
                    
                # Get the filename and decode URL encoding
                filename = unquote(href)
                if filename.endswith('.zip'):
                    rom_info = {
                        'name': filename[:-4],  # Remove .zip extension
                        'filename': filename,
                        'url': urljoin(self.base_url, href)
                    }
                    rom_list.append(rom_info)
                    
            logger.info(f"Found {len(rom_list)} ROMs in Myrient directory")
            return rom_list
            
        except requests.RequestException as e:
            logger.error(f"Failed to scrape Myrient directory: {e}")
            return []
        except Exception as e:
            logger.error(f"Error parsing Myrient directory: {e}")
            return []
    
    def get_cached_rom_list(self) -> Optional[List[Dict[str, str]]]:
        """Get cached ROM list if available and recent."""
        cache_file = self.cache.cache_dir / f"{self.rom_list_cache_key}.json"
        return self.cache.load_json_cache(cache_file)
    
    def cache_rom_list(self, rom_list: List[Dict[str, str]]) -> None:
        """Cache the ROM list for future use."""
        cache_file = self.cache.cache_dir / f"{self.rom_list_cache_key}.json"
        self.cache.save_json_cache(rom_list, cache_file)
    
    def get_region_priority(self, rom_name: str) -> int:
        """
        Get priority score for a ROM based on its region.
        Lower scores = higher priority (USA is most preferred).
        
        Args:
            rom_name: ROM filename to analyze
            
        Returns:
            Priority score (1 = highest priority, higher numbers = lower priority)
        """
        rom_name_lower = rom_name.lower()
        
        # USA has highest priority
        if any(region in rom_name_lower for region in ['(usa)', '(us)', '(u)']):
            return 1
        # Europe second highest
        elif any(region in rom_name_lower for region in ['(europe)', '(eur)', '(e)']):
            return 2
        # Japan third
        elif any(region in rom_name_lower for region in ['(japan)', '(jpn)', '(j)']):
            return 3
        # World/International
        elif any(region in rom_name_lower for region in ['(world)', '(w)', '(international)']):
            return 4
        # Australia
        elif any(region in rom_name_lower for region in ['(australia)', '(au)', '(a)']):
            return 5
        # Korea
        elif any(region in rom_name_lower for region in ['(korea)', '(k)', '(kr)']):
            return 6
        # Asia
        elif any(region in rom_name_lower for region in ['(asia)']):
            return 7
        # Brazil
        elif any(region in rom_name_lower for region in ['(brazil)', '(b)', '(br)']):
            return 8
        # Unknown/Other regions get lowest priority
        else:
            return 10

    def normalize_name(self, name: str) -> str:
        """
        Normalize ROM name for matching.
        
        Removes common variations and standardizes the name for comparison.
        """
        # Remove file extensions
        name = re.sub(r'\.(nds|zip|7z)$', '', name, flags=re.IGNORECASE)
        
        # Remove or normalize common patterns
        # Remove revision markers like (Rev 1), (Rev A), etc.
        name = re.sub(r'\s*\(Rev\s+[A-Z0-9]+\)', '', name, flags=re.IGNORECASE)
        
        # Remove version numbers like (v1.0), (v1.1), etc.
        name = re.sub(r'\s*\(v\d+\.\d+\)', '', name, flags=re.IGNORECASE)
        
        # Normalize region codes - keep them but standardize format
        name = re.sub(r'\s*\(\s*(USA?|US)\s*\)', ' (USA)', name, flags=re.IGNORECASE)
        name = re.sub(r'\s*\(\s*(EUR?|Europe)\s*\)', ' (Europe)', name, flags=re.IGNORECASE)
        name = re.sub(r'\s*\(\s*(JPN?|Japan)\s*\)', ' (Japan)', name, flags=re.IGNORECASE)
        
        # Clean up multiple spaces
        name = re.sub(r'\s+', ' ', name).strip()
        
        return name
        
    def normalize_game_title(self, name: str) -> str:
        """
        Normalize game title for duplicate detection by removing region/language info.
        
        This creates a base title that can be used to group different regional
        variants of the same game together.
        """
        # Start with normalized name
        normalized = self.normalize_name(name)
        
        # Remove region codes
        normalized = re.sub(r'\s*\([^)]*(?:USA?|US|Europe?|EUR|Japan|JPN|World|Australia|Korea|Asia|Brazil|International)[^)]*\)', '', normalized, flags=re.IGNORECASE)
        
        # Remove language codes
        normalized = re.sub(r'\s*\([^)]*(?:En|English|Fr|French|De|German|Es|Spanish|It|Italian|Ja|Japanese|Ko|Korean)[^)]*\)', '', normalized, flags=re.IGNORECASE)
        
        # Remove common demo/prototype markers
        normalized = re.sub(r'\s*\([^)]*(?:Demo|Prototype|Beta|Alpha|Sample|Preview)[^)]*\)', '', normalized, flags=re.IGNORECASE)
        
        # Clean up multiple spaces and trim
        normalized = re.sub(r'\s+', ' ', normalized).strip()
        
        return normalized
    
    def select_best_rom_from_variants(self, rom_matches: List[Dict[str, str]], game_title: str, is_exact_match: bool = True) -> Optional[Dict[str, str]]:
        """
        Select the best ROM from multiple regional variants based on region priority.
        
        Args:
            rom_matches: List of ROM dictionaries that match the same game
            game_title: The RetroAchievements game title for logging
            is_exact_match: True if these are exact filename matches from RA, False for fuzzy matches
            
        Returns:
            The best ROM variant or None if no matches
        """
        if not rom_matches:
            return None
            
        if len(rom_matches) == 1:
            return rom_matches[0]
        
        # For exact filename matches from RA, all ROMs are variants of the same game
        # For fuzzy matches, group by normalized game title first
        if is_exact_match:
            # Direct region priority selection - all matches are for the same RA game
            best_roms = sorted(rom_matches, key=lambda rom: self.get_region_priority(rom['name']))
            selected_rom = best_roms[0]
            
            # Log the selection
            region_names = [f"{rom['name']} (priority: {self.get_region_priority(rom['name'])})" 
                          for rom in best_roms[:3]]  # Show top 3
            if len(rom_matches) > 3:
                region_names.append("...")
            logger.info(f"Game '{game_title}' has {len(rom_matches)} exact match variants:")
            logger.info(f"  Available: {', '.join(region_names)}")
            logger.info(f"  Selected: {selected_rom['name']} (priority: {self.get_region_priority(selected_rom['name'])})")
        else:
            # Fuzzy matches - group by normalized game title first, then apply region priority
            title_groups = {}
            for rom in rom_matches:
                base_title = self.normalize_game_title(rom['name'])
                if base_title not in title_groups:
                    title_groups[base_title] = []
                title_groups[base_title].append(rom)
            
            # Find the group with the most variants (likely the main game)
            best_group = max(title_groups.values(), key=len)
            
            if len(best_group) == 1:
                selected_rom = best_group[0]
            else:
                # Sort by region priority (lower score = higher priority)
                best_group.sort(key=lambda rom: self.get_region_priority(rom['name']))
                selected_rom = best_group[0]
            
            # Log the selection
            region_names = [rom['name'] for rom in best_group[:3]]  # Show top 3
            if len(best_group) > 3:
                region_names.append("...")
            logger.info(f"Game '{game_title}' has {len(best_group)} fuzzy match variants:")
            logger.info(f"  Available: {', '.join(region_names)}")
            logger.info(f"  Selected: {selected_rom['name']} (priority: {self.get_region_priority(selected_rom['name'])})")
        
        return selected_rom

    def match_games(self, ra_games: List[Dict]) -> List[Tuple[Dict, Optional[str]]]:
        """
        Match RetroAchievements games against available Myrient ROMs using filename matching.
        
        Args:
            ra_games: List of RetroAchievements game dictionaries
            
        Returns:
            List of tuples (ra_game, rom_url) where rom_url is None if no match
        """
        # Try to get cached ROM list first
        rom_list = self.get_cached_rom_list()
        
        if not rom_list:
            # Download fresh ROM list
            rom_list = self.download_rom_list()
            if rom_list:
                self.cache_rom_list(rom_list)
            else:
                logger.error("Failed to get ROM list from Myrient")
                return [(game, None) for game in ra_games]
        
        logger.info(f"Matching {len(ra_games)} RA games against {len(rom_list)} Myrient ROMs")
        
        results = []
        matches_found = 0
        
        for game in ra_games:
            game_id = game.get('ID')
            game_title = game.get('Title', '')
            
            if not game_id:
                logger.warning(f"Game missing ID: {game_title}")
                results.append((game, None))
                continue
                
            logger.info(f"Processing game: {game_title} (ID: {game_id})")
            
            # Get the expected filenames for this game from RetroAchievements
            expected_filenames = self.get_game_hashes(game_id, game, delay=2.0)
            
            match = None
            
            if expected_filenames:
                logger.info(f"Expected filenames for {game_title}: {list(expected_filenames)[:3]}{'...' if len(expected_filenames) > 3 else ''}")
                
                # Collect all exact filename matches
                exact_filename_matches = []
                for expected_name in expected_filenames:
                    for rom in rom_list:
                        rom_name = rom['name']  # Already has .zip extension removed
                        
                        if self.normalize_name(expected_name) == self.normalize_name(rom_name):
                            exact_filename_matches.append(rom)
                
                # Select best match using region priority if we have multiple
                if exact_filename_matches:
                    match = self.select_best_rom_from_variants(exact_filename_matches, game_title, is_exact_match=True)
            
            # Log result based on exact match only
            if match:
                logger.warning(f"✅ EXACT MATCH: '{match['name']}' for '{game_title}'")
                results.append((game, match['url']))
                matches_found += 1
            else:
                logger.warning(f"❌ No match found for {game_title}")
                results.append((game, None))
        
        logger.info(f"Found matches for {matches_found}/{len(ra_games)} games ({matches_found/len(ra_games)*100:.1f}%)")
        return results

    def get_game_hashes_from_game_data(self, game_data: Dict) -> Set[str]:
        """Extract hashes from game data if available"""
        supported_files = set()
        
        # The game list API with h=1 only provides hash strings, not filenames
        # We need to use the dedicated hash API endpoint to get actual filenames
        # So this method will return empty set and force using the API
        
        return supported_files

    def get_game_hashes(self, game_id: int, game_data: Dict = None, force_refresh: bool = False, delay: float = 1.0) -> Set[str]:
        """Get supported file hashes/names for a specific game with caching"""
        
        # Try to load from cache first
        if not force_refresh:
            cached_hashes = self.load_game_hashes(game_id)
            if cached_hashes:
                return cached_hashes
        
        # Check if game data already contains hashes
        if game_data:
            supported_files = self.get_game_hashes_from_game_data(game_data)
            if supported_files:
                self.save_game_hashes(game_id, supported_files)
                return supported_files
        
        # Rate limiting for API calls
        import time
        time.sleep(delay)
        
        # Use the correct API endpoint for game hashes as fallback
        url = f"{self.ra_base_url}/API/API_GetGameHashes.php?z={self.api_user}&y={self.api_key}&i={game_id}"
        
        try:
            response = self.session.get(url)
            response.raise_for_status()
            hash_data = response.json()
            
            # Extract supported game files
            supported_files = set()
            
            # The API_GetGameHashes response structure might be different
            if isinstance(hash_data, dict):
                # Look for hash data in various possible formats
                data = None
                
                if 'Results' in hash_data:
                    data = hash_data['Results']
                elif 'Hashes' in hash_data:
                    data = hash_data['Hashes']
                elif 'Data' in hash_data:
                    data = hash_data['Data']
                else:
                    # The response might directly contain hash entries
                    data = hash_data
                
                if isinstance(data, list):
                    for entry in data:
                        if isinstance(entry, dict):
                            # Look for filename in various possible keys
                            filename = None
                            for key in ['Name', 'Filename', 'File', 'ROM']:
                                if key in entry and entry[key]:
                                    filename = entry[key]
                                    break
                            
                            if filename:
                                # Strip file extensions
                                filename_clean = self.strip_extensions(filename)
                                supported_files.add(filename_clean)
                
                elif isinstance(data, dict):
                    # Hash data might be a dict with hash as key and info as value
                    for hash_key, hash_info in data.items():
                        if isinstance(hash_info, dict):
                            filename = None
                            for key in ['Name', 'Filename', 'File', 'ROM']:
                                if key in hash_info and hash_info[key]:
                                    filename = hash_info[key]
                                    break
                            
                            if filename:
                                filename_clean = self.strip_extensions(filename)
                                supported_files.add(filename_clean)
                        elif isinstance(hash_info, str):
                            # The hash_info might directly be the filename
                            filename_clean = self.strip_extensions(hash_info)
                            supported_files.add(filename_clean)
            
            elif isinstance(hash_data, list):
                # Response is directly a list of hash entries
                for entry in hash_data:
                    if isinstance(entry, dict):
                        filename = None
                        for key in ['Name', 'Filename', 'File', 'ROM']:
                            if key in entry and entry[key]:
                                filename = entry[key]
                                break
                        
                        if filename:
                            filename_clean = self.strip_extensions(filename)
                            supported_files.add(filename_clean)
            
            # Cache the results
            if supported_files:
                self.save_game_hashes(game_id, supported_files)
            
            return supported_files
            
        except Exception as e:
            logger.error(f"Error fetching hashes for game {game_id}: {e}")
            return set()

    def strip_extensions(self, filename: str) -> str:
        """Strip common ROM file extensions from filename"""
        # Common DS ROM extensions
        extensions = ['.nds', '.zip', '.7z', '.rar']
        
        filename_lower = filename.lower()
        for ext in extensions:
            if filename_lower.endswith(ext):
                return filename[:-len(ext)]
        
        return filename

    def save_game_hashes(self, game_id: int, hashes: Set[str]) -> None:
        """Save game hashes to cache immediately"""
        cache_file = self.hashes_cache_dir / f"{game_id}.json"
        cache_data = {
            'timestamp': datetime.now().isoformat(),
            'game_id': game_id,
            'hashes': list(hashes)
        }
        
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, indent=2, ensure_ascii=False)
                # Immediately flush to disk while file is still open
                f.flush()
                os.fsync(f.fileno())
        except Exception as e:
            logger.error(f"Error saving hash cache for game {game_id}: {e}")
    
    def load_game_hashes(self, game_id: int) -> Set[str]:
        """Load game hashes from cache"""
        cache_file = self.hashes_cache_dir / f"{game_id}.json"
        
        if not cache_file.exists():
            return set()
        
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                cache_data = json.load(f)
            hashes = set(cache_data.get('hashes', []))
            return hashes
        except Exception as e:
            logger.error(f"Error loading hashes cache for game {game_id}: {e}")
            return set()

    def clear_cache(self):
        """Clear cached ROM list data"""
        cache_file = self.cache.cache_dir / f"{self.rom_list_cache_key}.json"
        if cache_file.exists():
            cache_file.unlink()
            logger.info("Cleared Myrient ROM list cache")

    def download_nointro_dat(self, dat_file_path: str) -> bool:
        """
        Compatibility method - MyrientMatcher doesn't use DAT files.
        Always returns True since we scrape directly.
        """
        logger.info("MyrientMatcher doesn't use DAT files - scraping directory directly")
        return True

    def download_redump_dat(self, dat_file_path: str) -> bool:
        """
        Compatibility method - MyrientMatcher doesn't use DAT files.
        Always returns True since we scrape directly.
        """
        logger.info("MyrientMatcher doesn't use DAT files - scraping directory directly")
        return True

    def find_all_matches(self, dat_file_path: str, collection_ids: List[str], limit: int = None, force_refresh: bool = False, delay: float = 2.0) -> List[Tuple[str, str, str]]:
        """
        Find all matches between RetroAchievements games and Myrient ROMs using filename matching.
        
        Args:
            dat_file_path: Ignored (compatibility with DAT-based matchers)
            collection_ids: Ignored (compatibility with IA-based matchers) 
            limit: Maximum number of games to process
            force_refresh: Force refresh of cached data
            delay: Delay between API requests
            
        Returns:
            List of tuples (game_title, rom_filename, rom_url)
        """
        logger.info("Starting Myrient matching process...")
        
        # Get RetroAchievements games for this console
        ra_games = self.get_console_game_list(limit=limit)
        if not ra_games:
            logger.error("No RetroAchievements games found")
            return []
        
        # Get ROM list from Myrient and match
        matches = self.match_games(ra_games)
        
        # Store RA game data for download process (for duplicate detection by game ID)
        self._matched_games = {}  # URL -> RA game dict
        
        # Convert to expected format: (game_title, rom_filename, rom_url)
        results = []
        for game, rom_url in matches:
            if rom_url:
                # Extract filename from URL
                filename = rom_url.split('/')[-1] if rom_url else None
                results.append((game.get('Title', ''), filename, rom_url))
                # Store RA game data for this URL
                self._matched_games[rom_url] = game
        
        logger.info(f"Found {len(results)} matches out of {len(ra_games)} games")
        return results

    def get_console_game_list(self, limit: int = None) -> List[Dict]:
        """
        Get the list of games for this console from RetroAchievements API.
        Copied from NoIntroMatcher for compatibility.
        """
        cache_file = self.cache_dir / f"ra_console_{self.console_id}_games.json"
        
        # Try to load from cache first
        if self.cache.is_cache_valid(cache_file):
            cached_data = self.cache.load_json_cache(cache_file)
            if cached_data:
                logger.info(f"Loading console games from cache...")
                games = cached_data
                if limit:
                    games = games[:limit]
                logger.info(f"Loaded {len(games)} games from cache")
                return games
        
        # Fetch from API if not in cache
        if not self.api_key or not self.api_user:
            logger.error("RetroAchievements API credentials not provided!")
            return []
            
        logger.info(f"Fetching games for console {self.console_id} from RetroAchievements API...")
        
        try:
            url = f"{self.ra_base_url}/API/API_GetGameList.php"
            params = {
                'z': self.api_user,
                'y': self.api_key,
                'i': self.console_id,
                'f': 1  # Filter for games with achievements only
            }
            
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            games = response.json()
            
            if not isinstance(games, list):
                logger.error(f"Unexpected API response format: {type(games)}")
                return []
            
            logger.info(f"Fetched {len(games)} games from RetroAchievements API")
            
            # Cache the results
            self.cache.save_json_cache(games, cache_file)
            
            if limit:
                games = games[:limit]
                logger.info(f"Limited to {len(games)} games for processing")
            
            return games
            
        except requests.RequestException as e:
            logger.error(f"Failed to fetch games from RetroAchievements API: {e}")
            return []
        except Exception as e:
            logger.error(f"Error processing RetroAchievements API response: {e}")
            return []

    def run_matching(self, dat_file_path: str = None, output_file: str = "matches.txt", 
                    rom_files: List[str] = None, **kwargs):
        """
        Run the complete matching workflow compatible with other matchers.
        
        Args:
            dat_file_path: Ignored (compatibility with DAT-based matchers)
            output_file: Output file for match results
            rom_files: List of ROM files to check (optional)
        """
        logger.info(f"Starting Nintendo DS matching using Myrient scraper")
        
        try:
            # Get RetroAchievements games for this console
            logger.info(f"Fetching RetroAchievements games for console {self.console_id}")
            # This would need to be implemented or passed in
            # For now, just log that we would do the matching
            logger.info(f"Would match ROMs and write results to {output_file}")
            logger.info("Note: Full RA API integration needed for complete workflow")
            
        except Exception as e:
            logger.error(f"Error during matching: {e}")
            return False
            
        return True

    def download_files_with_ia(self, file_list: List[str], collections: List[str] = None):
        """
        Download files from Myrient (not Internet Archive).
        This is a compatibility method - Myrient uses direct HTTP downloads.
        """
        logger.info("MyrientMatcher uses direct HTTP downloads from Myrient servers")
        logger.info("Using external download tools for high-speed downloads (10+ MB/s)")
        
        # Pass the stored RA game data for duplicate detection by game ID
        return self.download_files_direct(file_list)

    def download_files_direct(self, file_list: List[str], ra_games: List[Dict] = None) -> bool:
        """
        Download files directly from Myrient via HTTP using external tools for better speed.
        
        Args:
            file_list: List of URLs to download
            ra_games: Optional list of RA game dicts corresponding to each file (for duplicate detection)
            
        Returns:
            True if all downloads successful, False otherwise
        """
        if not file_list:
            logger.warning("No files to download")
            return True
            
        # Create download directory
        download_dir = Path(self.download_dir)
        download_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Download directory: {download_dir}")
        
        # If no RA games provided, try to get them from stored matched games
        if not ra_games and hasattr(self, '_matched_games'):
            ra_games = [self._matched_games.get(url) for url in file_list]
        
        logger.info(f"Starting download of {len(file_list)} files...")
        logger.info("Using external download tools for better speed (10+ MB/s vs ~10KB/s with Python)")
        
        return self._download_files_with_external_tools(file_list, download_dir, ra_games)
    
    async def _download_files_async(self, file_list: List[str], download_dir: Path) -> bool:
        """Async implementation of file downloads with resume support."""
        if not AIOHTTP_AVAILABLE:
            logger.warning("aiohttp not available, falling back to external tools")
            return self._download_files_with_external_tools(file_list, download_dir)
            
        success_count = 0
        
        # Browser-like headers
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': '*/*',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive'
        }
        
        # Configure connection with optimizations from Myrient-Downloader-GUI
        connector = aiohttp.TCPConnector(
            force_close=False,          # Keep connections alive
            ssl=False,                  # Disable SSL verification for speed (Myrient uses HTTP redirects)
            ttl_dns_cache=300,          # Cache DNS for 5 minutes
            limit=0,                    # No connection limit
            enable_cleanup_closed=True  # Clean up closed connections
        )
        
        timeout = aiohttp.ClientTimeout(
            total=None,                 # No total timeout
            connect=20.0,               # 20s connection timeout  
            sock_read=30.0              # 30s read timeout
        )
        
        async with aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers=headers
        ) as session:
            for file_url in file_list:
                try:
                    success = await self._download_single_file(session, file_url, download_dir)
                    if success:
                        success_count += 1
                except Exception as e:
                    logger.error(f"Failed to download {file_url}: {e}")
                    
        logger.info(f"Download completed: {success_count}/{len(file_list)} files successful")
        return success_count == len(file_list)
    
    async def _download_single_file(self, session, file_url: str, download_dir: Path) -> bool:
        """Download a single file with resume support and progress tracking."""
        # Extract filename from URL
        filename = Path(file_url).name
        file_path = download_dir / filename
        
        logger.info(f"Starting download: {filename}")
        logger.debug(f"URL: {file_url}")
        
        # Check for existing partial file
        existing_size = 0
        if file_path.exists():
            existing_size = file_path.stat().st_size
            logger.info(f"Found partial file: {filename} ({existing_size:,} bytes), will attempt resume")
        
        # Try alternative domains if main URL fails (borrowed from Myrient-Downloader-GUI)
        download_urls = [file_url]
        if "myrient.erista.me" in file_url:
            # Add alternative CDN hosts
            parsed_url = urlparse(file_url)
            base_path = parsed_url.path
            
            # Add cache and download alternatives
            for i in range(3):  # Reduced to 3 to avoid too many attempts
                alt_url = f"https://cache{i}.mtcontent.rs{base_path}"
                download_urls.append(alt_url)
        
        # Try each URL until one works
        for attempt, url in enumerate(download_urls):
            try:
                logger.info(f"Attempt {attempt + 1}/{len(download_urls)}: {url}")
                
                # Set up headers for resume if needed
                request_headers = {}
                if existing_size > 0:
                    request_headers['Range'] = f'bytes={existing_size}-'
                    logger.info(f"Requesting resume from byte {existing_size:,}")
                
                async with session.get(url, headers=request_headers) as response:
                    logger.info(f"Response status: {response.status}")
                    
                    if response.status in (200, 206):  # 206 for partial content (resume)
                        # Get file size
                        if response.status == 206:
                            # Parse content-range header for resume
                            content_range = response.headers.get('content-range', '')
                            if '/' in content_range:
                                total_size = int(content_range.split('/')[-1])
                            else:
                                total_size = existing_size + int(response.headers.get('content-length', 0))
                        else:
                            # Full download
                            total_size = int(response.headers.get('content-length', 0))
                            if existing_size > 0:
                                logger.warning(f"Server doesn't support resume, restarting download")
                                existing_size = 0
                                file_path.unlink()  # Remove partial file
                        
                        logger.info(f"File size: {total_size:,} bytes ({total_size / (1024*1024):.1f} MB)")
                        
                        # Download with progress
                        downloaded = existing_size
                        start_time = time.time()
                        last_progress_time = start_time
                        
                        with open(file_path, 'ab' if existing_size > 0 else 'wb') as f:
                            async for chunk in response.content.iter_chunked(1024*1024):  # 1MB chunks
                                f.write(chunk)
                                downloaded += len(chunk)
                                
                                current_time = time.time()
                                if current_time - last_progress_time >= 2.0:  # Progress every 2 seconds
                                    if total_size > 0:
                                        progress = (downloaded / total_size) * 100
                                        elapsed = current_time - start_time
                                        speed = (downloaded - existing_size) / elapsed if elapsed > 0 else 0
                                        speed_mb = speed / (1024*1024)
                                        
                                        logger.info(f"Progress: {progress:.1f}% ({downloaded:,}/{total_size:,} bytes) - {speed_mb:.1f} MB/s")
                                    else:
                                        logger.info(f"Downloaded: {downloaded:,} bytes")
                                    
                                    last_progress_time = current_time
                        
                        logger.info(f"Successfully downloaded: {filename} ({downloaded:,} bytes)")
                        return True
                    
                    elif response.status == 416:  # Range not satisfiable - file already complete
                        logger.info(f"File already complete: {filename}")
                        return True
                        
                    else:
                        logger.warning(f"HTTP {response.status} for {url}")
                        continue  # Try next URL
                        
            except asyncio.TimeoutError:
                logger.warning(f"Timeout downloading from {url}")
                continue
            except Exception as e:
                logger.warning(f"Error downloading from {url}: {e}")
                continue
        
        # If we get here, all URLs failed
        logger.error(f"Failed to download {filename} from any URL")
        return False
    
    def _download_files_sync_fallback(self, file_list: List[str], download_dir: Path) -> bool:
        """Synchronous fallback download method using requests."""
        print("=== SYNC FALLBACK DOWNLOAD CALLED ===")
        logger.info("=== SYNC FALLBACK DOWNLOAD CALLED ===")
        logger.info("Using synchronous fallback download method")
        success_count = 0
        
        # Better headers
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': '*/*',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive'
        }
        
        for file_url in file_list:
            try:
                filename = Path(file_url).name
                file_path = download_dir / filename
                
                print(f"Starting download: {filename}")
                logger.info(f"Starting download: {filename}")
                logger.debug(f"URL: {file_url}")
                
                print(f"Making HTTP request...")
                try:
                    response = self.session.get(file_url, stream=True, timeout=15, headers=headers, allow_redirects=True)
                    print(f"Got response: {response.status_code}")
                    response.raise_for_status()
                    
                    logger.info(f"Response received, status: {response.status_code}")
                    
                    total_size = int(response.headers.get('content-length', 0))
                    logger.info(f"File size: {total_size:,} bytes ({total_size / (1024*1024):.1f} MB)")
                    
                    if total_size == 0:
                        logger.warning(f"Server returned 0 content-length for {filename}")
                        continue
                    
                    downloaded = 0
                    start_time = time.time()
                    last_progress_time = start_time
                    
                    with open(file_path, 'wb') as f:
                        for chunk in response.iter_content(chunk_size=1024*1024):  # 1MB chunks
                            if chunk:
                                f.write(chunk)
                                downloaded += len(chunk)
                                
                                current_time = time.time()
                                if current_time - last_progress_time >= 1.0:  # Progress every 1 second
                                    if total_size > 0:
                                        progress = (downloaded / total_size) * 100
                                        elapsed = current_time - start_time
                                        speed = downloaded / elapsed if elapsed > 0 else 0
                                        speed_mb = speed / (1024*1024)
                                        
                                        print(f"Progress: {progress:.1f}% ({downloaded:,}/{total_size:,} bytes) - {speed_mb:.1f} MB/s")
                                    else:
                                        print(f"Downloaded: {downloaded:,} bytes")
                                    
                                    last_progress_time = current_time
                    
                    logger.info(f"Successfully downloaded: {filename} ({downloaded:,} bytes)")
                    success_count += 1
                    
                except requests.exceptions.Timeout:
                    logger.error(f"Timeout downloading {filename}")
                    continue
                except requests.exceptions.RequestException as e:
                    logger.error(f"Request error downloading {filename}: {e}")
                    continue
                
            except Exception as e:
                logger.error(f"Failed to download {filename}: {e}")
                
        logger.info(f"Download completed: {success_count}/{len(file_list)} files successful")
        return success_count == len(file_list)
    
    def _download_files_with_external_tools(self, file_list: List[str], download_dir: Path, ra_games: List[Dict] = None) -> bool:
        """
        Download files using wget or curl for much better speeds.
        These tools get 10+ MB/s vs ~10KB/s with Python requests.
        
        Args:
            file_list: List of file URLs to download
            download_dir: Directory to download files to
            ra_games: Optional list of RA game dicts for duplicate detection by game ID
        """
        import subprocess
        import shutil
        
        success_count = 0
        downloaded_game_ids = set()  # Track downloaded RA game IDs to prevent duplicates
        skipped_duplicates = 0  # Track skipped games for summary
        skipped_existing = 0    # Track skipped existing files
        
        # Check which download tool is available (prefer wget, then curl)
        if shutil.which('wget'):
            download_tool = 'wget'
            logger.info("Using wget for downloads")
        elif shutil.which('curl'):
            download_tool = 'curl' 
            logger.info("Using curl for downloads")
        else:
            raise RuntimeError("Neither wget nor curl found - please install one of these tools")
        
        for i, file_url in enumerate(file_list):
            try:
                # Extract and decode the filename from URL
                raw_filename = Path(file_url).name
                filename = unquote(raw_filename)  # Decode URL encoding like %20 -> space
                
                # Get corresponding RA game info if available
                ra_game = ra_games[i] if ra_games and i < len(ra_games) else None
                ra_game_id = ra_game.get('ID') if ra_game else None
                
                # Check for RA game ID-based duplicates first
                if ra_game_id and ra_game_id in downloaded_game_ids:
                    logger.debug(f"Game ID {ra_game_id} already downloaded - skipping '{filename}'")
                    success_count += 1
                    skipped_duplicates += 1
                    continue
                    
                # Check for existing game by RA ID (handles different regional titles for same game)
                if ra_game_id:
                    expected_hashes = self.get_game_hashes(ra_game_id, ra_game)
                    existing_game = self._find_existing_game_by_ra_id(download_dir, ra_game_id, expected_hashes)
                    if existing_game:
                        logger.debug(f"Game ID {ra_game_id} already exists as '{existing_game}' - skipping '{filename}'")
                        downloaded_game_ids.add(ra_game_id)
                        success_count += 1
                        skipped_existing += 1
                        continue
                
                # Determine final paths
                if self._should_extract_zip(filename):
                    # For extraction: check for existing subfolder, stage zip in temp area
                    game_name = Path(filename).stem
                    final_game_folder = download_dir / game_name
                    temp_zip_path = download_dir / f".temp_{filename}"  # Hidden temp file
                    file_path = temp_zip_path
                else:
                    # For non-extraction: download directly to final location
                    file_path = download_dir / filename
                    final_game_folder = None
                
                logger.info(f"Downloading with {download_tool}: {filename}")
                logger.debug(f"URL: {file_url}")
                
                # For non-extraction files, check exact filename match as fallback
                if not final_game_folder and file_path.exists() and file_path.stat().st_size > 0:
                    logger.debug(f"File already exists: {filename} ({file_path.stat().st_size:,} bytes)")
                    success_count += 1
                    skipped_existing += 1
                    continue
                
                # Prepare command based on available tool
                if download_tool == 'wget':
                    cmd = [
                        'wget',
                        '-O', str(file_path),    # output file
                        '-c',                    # continue partial downloads
                        '-t', '3',               # retry 3 times
                        '-T', '60',              # timeout 60 seconds
                        file_url
                    ]
                else:  # curl
                    cmd = [
                        'curl',
                        '-L',                    # follow redirects
                        '-o', str(file_path),    # output file
                        '-C', '-',               # resume partial downloads
                        '--retry', '3',          # retry 3 times
                        '--retry-delay', '2',    # wait between retries
                        '--max-time', '300',     # max 5 minutes per file
                        file_url
                    ]
                
                # Execute download command
                logger.info(f"Running: {' '.join(cmd[:4])} ... {cmd[-1]}")
                
                # Don't capture output so we can see wget/curl progress bars
                result = subprocess.run(
                    cmd,
                    timeout=600  # 10 minute timeout per file
                )
                
                if result.returncode == 0:
                    if file_path.exists() and file_path.stat().st_size > 0:
                        file_size = file_path.stat().st_size
                        logger.info(f"Successfully downloaded: {filename} ({file_size:,} bytes, {file_size/(1024*1024):.1f} MB)")
                        
                        # Handle zip extraction if configured
                        if self._should_extract_zip(filename):
                            extracted = self._extract_zip_to_subfolder(file_path)
                            if extracted:
                                success_count += 1
                                # Track downloaded RA game ID to prevent duplicates
                                if ra_game_id:
                                    downloaded_game_ids.add(ra_game_id)
                            # Note: temp zip file is cleaned up in _extract_zip_to_subfolder
                        else:
                            success_count += 1
                            # Track downloaded RA game ID to prevent duplicates
                            if ra_game_id:
                                downloaded_game_ids.add(ra_game_id)
                    else:
                        logger.error(f"Download completed but file is missing or empty: {filename}")
                        # Clean up any temp file
                        if file_path.name.startswith('.temp_'):
                            file_path.unlink(missing_ok=True)
                else:
                    logger.error(f"Download failed for {filename}")
                    logger.error(f"Return code: {result.returncode}")
                    # Clean up any temp file
                    if file_path.name.startswith('.temp_'):
                        file_path.unlink(missing_ok=True)
                        
            except subprocess.TimeoutExpired:
                logger.error(f"Download timeout for {filename}")
            except Exception as e:
                logger.error(f"Failed to download {filename}: {e}")
        
        # Show summary with breakdown
        download_count = success_count - skipped_duplicates - skipped_existing
        summary = f"External tool download completed: {success_count}/{len(file_list)} files successful"
        
        if skipped_duplicates > 0 or skipped_existing > 0:
            summary += f" ({download_count} downloaded"
            if skipped_duplicates > 0:
                summary += f", {skipped_duplicates} duplicate games skipped"
            if skipped_existing > 0:
                summary += f", {skipped_existing} existing files skipped"
            summary += ")"
            
        logger.info(summary)
        return success_count == len(file_list)

    def _find_existing_game_variant(self, download_dir: Path, normalized_title: str, current_game_name: str) -> Optional[str]:
        """
        Check if we already have a variant of this game downloaded.
        
        Args:
            download_dir: Directory to check for existing games
            normalized_title: The normalized game title to match against
            current_game_name: The current game name being checked
            
        Returns:
            Name of existing game variant if found, None otherwise
        """
        if not download_dir.exists():
            return None
            
        # Check all existing folders/files in download directory
        for item in download_dir.iterdir():
            if item.name.startswith('.'):  # Skip hidden files
                continue
                
            # Get the item name (folder name or filename without extension)
            item_name = item.stem if item.is_file() else item.name
            
            # Skip if it's the exact same game
            if item_name == current_game_name:
                continue
                
            # Compare normalized titles
            existing_normalized = self.normalize_game_title(item_name)
            if existing_normalized.lower() == normalized_title.lower():
                return item_name
                
        return None

    def _find_existing_game_by_ra_id(self, download_dir: Path, ra_game_id: int, expected_hashes: Set[str] = None) -> Optional[str]:
        """
        Check if we already have a game downloaded based on RA game ID by checking expected filenames.
        
        Args:
            download_dir: Directory to check for existing games
            ra_game_id: RetroAchievements game ID 
            expected_hashes: Set of expected filenames for this game from RA
            
        Returns:
            Name of existing game if found, None otherwise
        """
        if not download_dir.exists() or not expected_hashes:
            return None
            
        # Check all existing folders/files in download directory
        for item in download_dir.iterdir():
            if item.name.startswith('.'):  # Skip hidden files
                continue
                
            # Get the item name (folder name or filename without extension)
            item_name = item.stem if item.is_file() else item.name
            
            # Check if this item matches any expected filename for the RA game
            for expected_hash in expected_hashes:
                expected_name = self.normalize_name(expected_hash)
                if self.normalize_name(item_name) == expected_name:
                    return item_name
                    
        return None

    def _should_extract_zip(self, filename: str) -> bool:
        """Check if we should extract this zip file based on platform config."""
        extract_to_subfolders = self.platform_config.get('extract_to_subfolders', False)
        return extract_to_subfolders and filename.lower().endswith('.zip')

    def _extract_zip_to_subfolder(self, zip_path: Path) -> bool:
        """Extract a zip file to a subfolder and remove the original zip."""
        import zipfile
        
        try:
            # Get clean game name from zip filename, handling temp files
            if zip_path.name.startswith('.temp_'):
                # Remove .temp_ prefix to get original filename
                original_filename = zip_path.name[6:]  # Remove '.temp_'
                game_name = Path(original_filename).stem
            else:
                game_name = zip_path.stem
                
            game_folder = zip_path.parent / game_name
            
            logger.info(f"Extracting {zip_path.name} to {game_name}/ subfolder")
            
            # Create the game folder
            game_folder.mkdir(parents=True, exist_ok=True)
            
            # Extract the zip
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(game_folder)
            
            # Remove the original zip file (including temp files)
            zip_path.unlink()
            
            # Count extracted files
            extracted_files = list(game_folder.rglob('*'))
            rom_files = [f for f in extracted_files if f.is_file()]
            
            logger.info(f"Extracted {len(rom_files)} files to {game_name}/ and removed zip")
            return True
            
        except Exception as e:
            logger.error(f"Failed to extract {zip_path.name}: {e}")
            return False
