from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import httpx
import asyncio

ORANGE_API_URL = "http://localhost:8000/orange"
MTN_API_URL = "http://localhost:8000/mtn"

def normalize_mtn_id(user_id: str) -> str:
    """Normalise l'ID MTN au format correct"""
    user_id = user_id.upper()
    if not user_id.endswith("_MTN_001"):
        if "_MTN" in user_id and not user_id.endswith("_001"):
            return f"{user_id}_001"
        return f"{user_id}_MTN_001"
    return user_id

USER_ID_MAPPING = {
    "KADIATOU_001": {"orange_user_id": "KADIATOU_001", "mtn_user_id": "KADIATOU_MTN_001"},
    "MAMADOU_001": {"orange_user_id": "MAMADOU_001", "mtn_user_id": "MAMADOU_MTN_001"},
    "AISSATA_001": {"orange_user_id": "AISSATA_001", "mtn_user_id": "AISSATA_MTN_001"}
}


def calculate_account_tenure_score(transactions: List[Dict], current_date: datetime) -> int:
    """Score d'ancienneté du compte (0-20 points)"""
    if not transactions:
        return 5
    
    dates = []
    for t in transactions:
        try:
            date_str = t.get("date", "")
            if date_str:
                date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                dates.append(date)
        except:
            continue
    
    if not dates:
        return 5
    
    oldest_date = min(dates)
    age_days = (current_date - oldest_date).days
    
    if age_days >= 365:
        return 20
    elif age_days >= 180:
        return 15
    elif age_days >= 90:
        return 10
    elif age_days >= 30:
        return 8
    return 5


def calculate_average_balance_score(balances: List[float]) -> int:
    """Score basé sur le solde moyen (0-25 points)"""
    if not balances:
        return 5
    
    avg_balance = sum(balances) / len(balances)
    
    if avg_balance >= 500000:
        return 25
    elif avg_balance >= 250000:
        return 20
    elif avg_balance >= 100000:
        return 15
    elif avg_balance >= 50000:
        return 10
    elif avg_balance >= 10000:
        return 5
    return 3


def calculate_transaction_regularity_score(transactions: List[Dict], days_lookback: int = 90) -> int:
    """Score de régularité des transactions (0-20 points)"""
    if not transactions:
        return 3
    
    now = datetime.now()
    cutoff = now - timedelta(days=days_lookback)
    
    active_tx = 0
    for t in transactions:
        try:
            date_str = t.get("date", "")
            if date_str:
                date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                if date >= cutoff:
                    active_tx += 1
        except:
            continue
    
    if active_tx >= 30:
        return 20
    elif active_tx >= 20:
        return 15
    elif active_tx >= 10:
        return 12
    elif active_tx >= 5:
        return 8
    elif active_tx >= 1:
        return 4
    return 2


def calculate_transaction_volume_score(transactions: List[Dict], days_lookback: int = 90) -> int:
    """Score basé sur le volume total des transactions (0-15 points)"""
    if not transactions:
        return 3
    
    now = datetime.now()
    cutoff = now - timedelta(days=days_lookback)
    
    total_volume = 0
    for t in transactions:
        try:
            date_str = t.get("date", "")
            if date_str:
                date = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                if date >= cutoff and t.get("amount", 0) > 0:
                    total_volume += t.get("amount", 0)
        except:
            continue
    
    if total_volume >= 1000000:
        return 15
    elif total_volume >= 500000:
        return 12
    elif total_volume >= 250000:
        return 9
    elif total_volume >= 100000:
        return 6
    elif total_volume >= 50000:
        return 4
    return 2


def calculate_negative_indicators(transactions: List[Dict]) -> int:
    """Pénalités pour comportements à risque (0 à -30 points)"""
    penalties = 0
    for t in transactions:
        description = t.get("description", "").lower()
        counterparty = t.get("counterparty", "").lower()
        
        gambling_keywords = ["pari", "jeu", "casino", "loto", "paris", "bet"]
        for keyword in gambling_keywords:
            if keyword in description or keyword in counterparty:
                penalties -= 15
                break
        
        if t.get("amount", 0) < -500000:
            penalties -= 5
    
    return max(penalties, -30)


def calculate_merchant_partners_score(transactions: List[Dict]) -> int:
    """Score basé sur le nombre de partenaires commerciaux (0-10 points)"""
    merchants = set()
    
    for t in transactions:
        counterparty = t.get("counterparty", "")
        t_type = t.get("type", "")
        
        if t_type in ["payment", "PAYMENT"] or "marche" in counterparty.lower():
            merchants.add(counterparty)
    
    count = len(merchants)
    
    if count >= 10:
        return 10
    elif count >= 7:
        return 8
    elif count >= 4:
        return 6
    elif count >= 2:
        return 4
    elif count >= 1:
        return 2
    return 1


async def fetch_user_data(user_id: str, orange_token: str, mtn_token: str) -> Dict:
    """Récupère toutes les données d'un utilisateur"""
    # Utiliser le mapping existant ou normaliser l'ID MTN
    if user_id in USER_ID_MAPPING:
        orange_user_id = USER_ID_MAPPING[user_id]["orange_user_id"]
        mtn_user_id = USER_ID_MAPPING[user_id]["mtn_user_id"]
    else:
        orange_user_id = user_id
        mtn_user_id = normalize_mtn_id(user_id)
    
    results = {
        "orange_balance": 0,
        "mtn_balance": 0,
        "orange_transactions": [],
        "mtn_transactions": [],
        "errors": []
    }
    
    async def get_orange_data():
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Solde Orange
                resp = await client.get(
                    f"{ORANGE_API_URL}/balance",
                    params={"user_id": orange_user_id, "token": orange_token}
                )
                if resp.status_code == 200:
                    results["orange_balance"] = resp.json().get("balance", 0)
                
                # Transactions Orange
                tx_resp = await client.get(
                    f"{ORANGE_API_URL}/transactions",
                    params={"user_id": orange_user_id, "token": orange_token, "limit": 100}
                )
                if tx_resp.status_code == 200:
                    results["orange_transactions"] = tx_resp.json()
        except Exception as e:
            results["errors"].append(f"Orange error: {str(e)}")
    
    async def get_mtn_data():
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Solde MTN
                resp = await client.get(
                    f"{MTN_API_URL}/account/balance",
                    params={"account_id": mtn_user_id, "authorization": f"Bearer {mtn_token}"}
                )
                if resp.status_code == 200:
                    data = resp.json()
                    results["mtn_balance"] = data.get("data", {}).get("currentBalance", 0)
                
                # Transactions MTN
                stmt_resp = await client.get(
                    f"{MTN_API_URL}/account/statement",
                    params={"account_id": mtn_user_id, "authorization": f"Bearer {mtn_token}", "limit": 100}
                )
                if stmt_resp.status_code == 200:
                    statements = stmt_resp.json().get("statement", [])
                    for s in statements:
                        results["mtn_transactions"].append({
                            "id": s.get("transactionRef"),
                            "date": s.get("date"),
                            "amount": s.get("amount"),
                            "type": s.get("type", "unknown").lower(),
                            "counterparty": s.get("beneficiary"),
                            "description": s.get("description")
                        })
        except Exception as e:
            results["errors"].append(f"MTN error: {str(e)}")
    
    await asyncio.gather(get_orange_data(), get_mtn_data())
    return results


def compute_credit_score(user_data: Dict) -> Dict:
    """Calcule le score de crédit final"""
    current_date = datetime.now()
    
    all_transactions = user_data.get("orange_transactions", []) + user_data.get("mtn_transactions", [])
    balances = [user_data.get("orange_balance", 0), user_data.get("mtn_balance", 0)]
    balances = [b for b in balances if b > 0]
    
    tenure_score = calculate_account_tenure_score(all_transactions, current_date)
    balance_score = calculate_average_balance_score(balances)
    regularity_score = calculate_transaction_regularity_score(all_transactions)
    volume_score = calculate_transaction_volume_score(all_transactions)
    merchant_score = calculate_merchant_partners_score(all_transactions)
    penalties = calculate_negative_indicators(all_transactions)
    
    raw_score = tenure_score + balance_score + regularity_score + volume_score + merchant_score + penalties
    
    final_score = max(0, min(100, raw_score))
    
    if final_score >= 70:
        risk_level = "low"
        recommendation = "Crédit recommandé - Client très fiable"
        max_loan_amount = 5000000
    elif final_score >= 50:
        risk_level = "medium"
        recommendation = "Crédit possible - Montant modéré recommandé"
        max_loan_amount = 2000000
    elif final_score >= 30:
        risk_level = "high"
        recommendation = "Crédit à risque - Garantie supplémentaire requise"
        max_loan_amount = 500000
    else:
        risk_level = "very_high"
        recommendation = "Crédit refusé - Profil trop risqué"
        max_loan_amount = 0
    
    return {
        "score": final_score,
        "risk_level": risk_level,
        "recommendation": recommendation,
        "max_loan_amount": max_loan_amount,
        "breakdown": {
            "account_tenure": {"score": tenure_score, "max": 20, "description": "Ancienneté du compte"},
            "average_balance": {"score": balance_score, "max": 25, "description": "Solde moyen"},
            "transaction_regularity": {"score": regularity_score, "max": 20, "description": "Régularité"},
            "transaction_volume": {"score": volume_score, "max": 15, "description": "Volume"},
            "merchant_partners": {"score": merchant_score, "max": 10, "description": "Partenaires"},
            "penalties": {"score": penalties, "max": 0, "description": "Pénalités"}
        }
    }


async def get_credit_score(user_id: str, orange_token: str, mtn_token: str, include_details: bool = False) -> Dict:
    """Fonction principale pour obtenir le score de crédit"""
    user_data = await fetch_user_data(user_id, orange_token, mtn_token)
    score_result = compute_credit_score(user_data)
    
    result = {
        "user_id": user_id,
        "score": score_result["score"],
        "risk_level": score_result["risk_level"],
        "recommendation": score_result["recommendation"],
        "max_loan_amount": score_result["max_loan_amount"],
        "calculated_at": datetime.now().isoformat(),
        "data_sources": {
            "orange": "available" if user_data["orange_balance"] > 0 else "unavailable",
            "mtn": "available" if user_data["mtn_balance"] > 0 else "unavailable"
        }
    }
    
    if include_details:
        result["breakdown"] = score_result["breakdown"]
        if user_data["errors"]:
            result["warnings"] = user_data["errors"]
    
    return result