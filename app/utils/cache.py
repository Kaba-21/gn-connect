"""
Système de cache pour GN-Connect
Gère le stockage temporaire des données pour le mode dégradé
"""

from datetime import datetime, timedelta
from typing import Dict, Any, Optional
import json

class SimpleCache:
    """Cache simple en mémoire avec TTL"""
    
    def __init__(self, default_ttl_seconds: int = 300):
        self._cache: Dict[str, Dict[str, Any]] = {}
        self.default_ttl = default_ttl_seconds
    
    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None):
        """Stocke une valeur dans le cache"""
        ttl = ttl_seconds or self.default_ttl
        self._cache[key] = {
            "value": value,
            "expires_at": datetime.now() + timedelta(seconds=ttl)
        }
    
    def get(self, key: str) -> Optional[Any]:
        """Récupère une valeur du cache si non expirée"""
        if key not in self._cache:
            return None
        
        cached = self._cache[key]
        if cached["expires_at"] < datetime.now():
            del self._cache[key]
            return None
        
        return cached["value"]
    
    def clear(self, key: Optional[str] = None):
        """Efface une clé ou tout le cache"""
        if key:
            self._cache.pop(key, None)
        else:
            self._cache.clear()
    
    def is_fresh(self, key: str) -> bool:
        """Vérifie si une clé est encore fraîche"""
        if key not in self._cache:
            return False
        return self._cache[key]["expires_at"] >= datetime.now()


# Instance globale du cache
response_cache = SimpleCache(default_ttl_seconds=300)  # 5 minutes