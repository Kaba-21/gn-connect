"""
Gestion du multilingue pour GN-Connect
Support: Français (fr) et Anglais (en)
"""

from typing import Optional

TRANSLATIONS = {
    "fr": {
        # Messages généraux
        "welcome": "Bienvenue sur GN-Connect API",
        "health_ok": "Service en bonne santé",
        "unauthorized": "Non autorisé. Veuillez vous authentifier.",
        "token_invalid": "Token invalide ou expiré",
        "user_not_found": "Utilisateur non trouvé",
        
        # Authentification
        "auth_success": "Authentification réussie",
        "auth_failed": "Échec d'authentification. Vérifiez vos identifiants.",
        "pin_incorrect": "PIN incorrect",
        
        # Solde
        "balance_retrieved": "Solde récupéré avec succès",
        "insufficient_balance": "Solde insuffisant pour effectuer cette transaction",
        
        # Transactions
        "transactions_retrieved": "Historique des transactions récupéré",
        "no_transactions": "Aucune transaction trouvée",
        
        # Transfert
        "transfer_success": "Transfert effectué avec succès",
        "transfer_failed": "Échec du transfert",
        "min_amount_error": "Le montant minimum est de {amount} GNF",
        "max_amount_error": "Le montant maximum par transaction est de {amount} GNF",
        
        # Agrégation
        "aggregated_balance": "Solde consolidé récupéré",
        "aggregated_transactions": "Transactions consolidées récupérées",
        "partial_data": "Données partielles - un ou plusieurs opérateurs indisponibles",
        
        # Scoring
        "credit_score_calculated": "Score de crédit calculé avec succès",
        "credit_score_low": "Risque élevé - Crédit déconseillé",
        "credit_score_medium": "Risque moyen - Crédit à étudier",
        "credit_score_high": "Risque faible - Crédit recommandé",
        
        # Simulation crédit
        "credit_simulated": "Simulation de crédit effectuée",
        "credit_approved": "Crédit approuvé",
        "credit_refused": "Crédit refusé",
        "credit_review": "Crédit à réviser",
        
        # Erreurs
        "server_error": "Erreur interne du serveur",
        "service_unavailable": "Service temporairement indisponible",
        
        # Scores breakdown
        "account_tenure": "Ancienneté du compte",
        "average_balance": "Solde moyen",
        "transaction_regularity": "Régularité des transactions",
        "transaction_volume": "Volume des transactions",
        "merchant_partners": "Partenaires commerciaux",
        "negative_indicators": "Pénalités",
        
        # UX Alertes
        "low_balance_alert": "⚠️ Alerte solde bas",
        "high_balance_info": "💰 Épargne confortable",
        "regular_transactions_tip": "Effectuez des transactions régulières pour améliorer votre score"
    },
    "en": {
        # General messages
        "welcome": "Welcome to GN-Connect API",
        "health_ok": "Service is healthy",
        "unauthorized": "Unauthorized. Please authenticate.",
        "token_invalid": "Invalid or expired token",
        "user_not_found": "User not found",
        
        # Authentication
        "auth_success": "Authentication successful",
        "auth_failed": "Authentication failed. Please check your credentials.",
        "pin_incorrect": "Incorrect PIN",
        
        # Balance
        "balance_retrieved": "Balance retrieved successfully",
        "insufficient_balance": "Insufficient balance for this transaction",
        
        # Transactions
        "transactions_retrieved": "Transaction history retrieved",
        "no_transactions": "No transactions found",
        
        # Transfer
        "transfer_success": "Transfer completed successfully",
        "transfer_failed": "Transfer failed",
        "min_amount_error": "Minimum amount is {amount} GNF",
        "max_amount_error": "Maximum amount per transaction is {amount} GNF",
        
        # Aggregation
        "aggregated_balance": "Consolidated balance retrieved",
        "aggregated_transactions": "Consolidated transactions retrieved",
        "partial_data": "Partial data - one or more operators unavailable",
        
        # Scoring
        "credit_score_calculated": "Credit score calculated successfully",
        "credit_score_low": "High risk - Credit not recommended",
        "credit_score_medium": "Medium risk - Credit requires review",
        "credit_score_high": "Low risk - Credit recommended",
        
        # Credit simulation
        "credit_simulated": "Credit simulation completed",
        "credit_approved": "Credit approved",
        "credit_refused": "Credit refused",
        "credit_review": "Credit needs review",
        
        # Errors
        "server_error": "Internal server error",
        "service_unavailable": "Service temporarily unavailable",
        
        # Scores breakdown
        "account_tenure": "Account tenure",
        "average_balance": "Average balance",
        "transaction_regularity": "Transaction regularity",
        "transaction_volume": "Transaction volume",
        "merchant_partners": "Merchant partners",
        "negative_indicators": "Penalties",
        
        # UX Alerts
        "low_balance_alert": "⚠️ Low balance alert",
        "high_balance_info": "💰 Comfortable savings",
        "regular_transactions_tip": "Make regular transactions to improve your score"
    }
}


def get_text(key: str, lang: str = "fr", **kwargs) -> str:
    """
    Récupère un texte traduit selon la langue.
    
    Args:
        key: Clé du message à traduire
        lang: Langue ('fr' ou 'en')
        **kwargs: Paramètres à formater dans le message
    
    Returns:
        Texte traduit
    """
    if lang not in TRANSLATIONS:
        lang = "fr"
    
    text = TRANSLATIONS[lang].get(key, key)
    
    if kwargs:
        try:
            text = text.format(**kwargs)
        except:
            pass
    
    return text


def get_language_from_header(accept_language: Optional[str] = None) -> str:
    """
    Détermine la langue à partir de l'en-tête Accept-Language.
    
    Args:
        accept_language: En-tête Accept-Language (ex: "fr-FR,fr;q=0.9,en;q=0.8")
    
    Returns:
        Code de langue ('fr' ou 'en')
    """
    if not accept_language:
        return "fr"
    
    # Extraire la première langue préférée
    preferred = accept_language.split(",")[0].split(";")[0].lower()
    
    if preferred.startswith("en"):
        return "en"
    
    return "fr"