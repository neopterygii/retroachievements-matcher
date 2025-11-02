"""
Common matching utilities for RetroAchievements platforms
"""

import re
from typing import Set, Dict, List, Tuple

class GameMatcher:
    """Common game name matching functionality"""
    
    @staticmethod
    def strip_extensions(filename: str, extensions: List[str]) -> str:
        """Strip file extensions from filename"""
        filename_lower = filename.lower()
        
        for ext in extensions:
            if filename_lower.endswith(ext.lower()):
                return filename[:-len(ext)]
        
        return filename
    
    @staticmethod
    def normalize_name(name: str) -> str:
        """Normalize game names for better matching"""
        # Remove common patterns and normalize
        name = re.sub(r'\[.*?\]', '', name)  # Remove brackets
        name = re.sub(r'\(.*?\)', '', name)  # Remove parentheses
        name = re.sub(r'[^\w\s]', ' ', name)  # Replace special chars with spaces
        name = re.sub(r'\s+', ' ', name)     # Normalize whitespace
        return name.strip().lower()
    
    @staticmethod
    def find_matches(ra_files: Set[str], redump_games: Dict[str, str]) -> List[Tuple[str, str]]:
        """Find matches between RA files and Redump games"""
        matches = []
        
        for ra_file in ra_files:
            normalized_ra = GameMatcher.normalize_name(ra_file)
            
            # Direct match
            if normalized_ra in redump_games:
                matches.append((ra_file, redump_games[normalized_ra]))
                continue
            
            # Fuzzy matching - check if RA file name is contained in any Redump name
            for redump_norm, redump_orig in redump_games.items():
                if normalized_ra in redump_norm or redump_norm in normalized_ra:
                    # Additional check for substantial overlap
                    if len(normalized_ra) > 3 and len(redump_norm) > 3:
                        matches.append((ra_file, redump_orig))
                        break
        
        return matches