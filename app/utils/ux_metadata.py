"""
Métadonnées UX pour enrichir les réponses API
"""

from datetime import datetime
from typing import Optional, Dict, Any
import time

class UXMetadata:
    """Gère les métadonnées d'expérience utilisateur"""
    
    def __init__(self):
        self.start_time = None
    
    def start_timer(self):
        """Démarre le chronomètre"""
        self.start_time = time.time()
    
    def get_metadata(self, cache_hit: bool = False, data_source: str = "live", 
                     connection_quality: str = "high", response_status: str = "success",
                     warning: Optional[str] = None) -> Dict[str, Any]:
        """Génère les métadonnées UX pour la réponse"""
        
        response_time_ms = 0
        if self.start_time:
            response_time_ms = round((time.time() - self.start_time) * 1000)
        
        metadata = {
            "response_time_ms": response_time_ms,
            "cache_hit": cache_hit,
            "data_source": data_source,  # "live", "cache", "degraded"
            "connection_quality": connection_quality,  # "low", "medium", "high"
            "data_freshness": "real-time" if not cache_hit else "cached",
            "timestamp": datetime.now().isoformat()
        }
        
        if warning:
            metadata["warning"] = warning
        
        # Ajouter des suggestions UX basées sur les métriques
        suggestions = []
        
        if response_time_ms > 2000:
            suggestions.append("Votre connexion est lente. Les données en cache sont disponibles.")
            metadata["connection_quality"] = "low"
        elif response_time_ms > 800:
            suggestions.append("Connexion moyenne. L'expérience peut être ralentie.")
            metadata["connection_quality"] = "medium"
        
        if cache_hit:
            suggestions.append("Affichage des données en cache. Connectez-vous pour voir les données en temps réel.")
        
        if suggestions:
            metadata["ux_suggestions"] = suggestions
        
        return metadata


def get_connection_quality(response_time_ms: float) -> str:
    """Détermine la qualité de connexion basée sur le temps de réponse"""
    if response_time_ms < 500:
        return "high"
    elif response_time_ms < 1500:
        return "medium"
    else:
        return "low"