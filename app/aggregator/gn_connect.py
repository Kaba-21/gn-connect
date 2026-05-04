from fastapi import APIRouter, HTTPException, Query, Request
from datetime import datetime, timedelta
from typing import List, Optional
import httpx
import asyncio
import random
from app.aggregator.scoring import get_credit_score
from app.utils.translations import get_text
from app.utils.cache import response_cache
from app.utils.ux_metadata import UXMetadata

router = APIRouter(prefix="/aggregated", tags=["GN-Connect Aggregator"])

ORANGE_API_URL = "http://localhost:8000/orange"
MTN_API_URL = "http://localhost:8000/mtn"

TOKEN_STORE = {}

def normalize_mtn_id(user_id: str) -> str:
    """Normalise l'ID MTN au format correct XXX_MTN_001"""
    user_id = user_id.upper()
    if not user_id.endswith("_MTN_001"):
        if "_MTN" in user_id and not user_id.endswith("_001"):
            return f"{user_id}_001"
        return f"{user_id}_MTN_001"
    return user_id

def ensure_mtn_account(user_id: str, full_name: str, pin: str):
    """S'assure qu'un compte MTN existe pour l'utilisateur (UNIQUEMENT si non existant)"""
    from app.apis.mtn_api import MTN_USERS_DB, USER_MAPPING
    
    user_id = user_id.upper()
    mtn_account_id = normalize_mtn_id(user_id)
    
    # Vérifier si le compte existe déjà
    if mtn_account_id in MTN_USERS_DB:
        return  # Ne pas écraser
    
    if user_id in USER_MAPPING:
        return  # Mapping existe déjà
    
    # Créer uniquement si n'existe pas
    default_number = f"2246{random.randint(10000000, 99999999)}"
    
    MTN_USERS_DB[mtn_account_id] = {
        "pin_code": pin,
        "phone_number": default_number,
        "available_balance": 0,
        "account_name": full_name,
        "account_status": "ACTIVE"
    }
    USER_MAPPING[user_id] = mtn_account_id
    print(f"✅ Compte MTN créé auto pour {user_id}: {mtn_account_id}")

def add_user_to_mapping(user_id: str):
    """Ajoute un utilisateur au mapping"""
    from app.apis.mtn_api import USER_MAPPING
    
    user_id = user_id.upper()
    
    if user_id not in USER_MAPPING:
        USER_MAPPING[user_id] = normalize_mtn_id(user_id)
    
    if user_id not in TOKEN_STORE:
        TOKEN_STORE[user_id] = {"orange_token": None, "mtn_token": None}
    
    print(f"✅ Utilisateur {user_id} ajouté au mapping")

async def get_orange_balance(user_id: str, token: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{ORANGE_API_URL}/balance", params={"user_id": user_id, "token": token})
            if response.status_code == 200:
                data = response.json()
                return {"provider": "orange_money_gn", "msisdn": data.get("msisdn"), "balance": data.get("balance"), "currency": "GNF", "last_update": data.get("last_update"), "status": "success"}
            return {"provider": "orange_money_gn", "status": "error", "error": f"HTTP {response.status_code}"}
    except Exception as e:
        return {"provider": "orange_money_gn", "status": "error", "error": str(e)}

async def get_mtn_balance(user_id: str, token: str) -> dict:
    try:
        mtn_id = normalize_mtn_id(user_id)
        
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{MTN_API_URL}/account/balance", params={"account_id": mtn_id, "authorization": f"Bearer {token}"})
            if response.status_code == 200:
                data = response.json()
                balance_data = data.get("data", {})
                return {"provider": "mtn_mobile_money_gn", "msisdn": balance_data.get("accountIdentifier"), "balance": balance_data.get("currentBalance"), "currency": "GNF", "last_update": balance_data.get("lastUpdated"), "status": "success"}
            return {"provider": "mtn_mobile_money_gn", "status": "error", "error": f"HTTP {response.status_code}"}
    except Exception as e:
        return {"provider": "mtn_mobile_money_gn", "status": "error", "error": str(e)}

async def get_orange_transactions(user_id: str, token: str, limit: int = 10) -> list:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{ORANGE_API_URL}/transactions", params={"user_id": user_id, "token": token, "limit": limit})
            if response.status_code == 200:
                transactions = response.json()
                return [{"id": t.get("id"), "date": t.get("date"), "amount": t.get("amount"), "type": t.get("type"), "counterparty": t.get("counterparty"), "description": t.get("description"), "provider": "orange_money_gn"} for t in transactions]
            return []
    except Exception:
        return []

async def get_mtn_transactions(user_id: str, token: str, limit: int = 10) -> list:
    try:
        mtn_id = normalize_mtn_id(user_id)
        
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{MTN_API_URL}/account/statement", params={"account_id": mtn_id, "authorization": f"Bearer {token}", "limit": limit})
            if response.status_code == 200:
                data = response.json()
                statements = data.get("statement", [])
                return [{"id": s.get("transactionRef"), "date": s.get("date"), "amount": s.get("amount"), "type": s.get("type", "unknown").lower(), "counterparty": s.get("beneficiary"), "description": s.get("description"), "provider": "mtn_mobile_money_gn"} for s in statements]
            return []
    except Exception:
        return []

@router.post("/auth")
async def aggregate_auth(user_id: str, orange_pin: str, mtn_pin: str, request: Request):
    lang = getattr(request.state, 'lang', 'fr')
    results = {"orange": {"status": "pending"}, "mtn": {"status": "pending"}}
    
    user_id = user_id.upper()
    
    from app.apis.mtn_api import USER_MAPPING
    if user_id not in USER_MAPPING:
        add_user_to_mapping(user_id)
        ensure_mtn_account(user_id, "Nouvel utilisateur", orange_pin)
    
    mtn_user_id = USER_MAPPING.get(user_id, normalize_mtn_id(user_id))
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            orange_resp = await client.post(f"{ORANGE_API_URL}/auth/token", json={"user_id": user_id, "pin": orange_pin})
            if orange_resp.status_code == 200:
                orange_data = orange_resp.json()
                results["orange"] = {"status": "success", "access_token": orange_data.get("access_token"), "expires_in": orange_data.get("expires_in")}
                if user_id not in TOKEN_STORE:
                    TOKEN_STORE[user_id] = {}
                TOKEN_STORE[user_id]["orange_token"] = orange_data.get("access_token")
            else:
                results["orange"] = {"status": "error", "message": get_text("auth_failed", lang)}
    except Exception as e:
        results["orange"] = {"status": "error", "message": str(e)}
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            mtn_resp = await client.post(f"{MTN_API_URL}/oauth/token", params={"username": mtn_user_id, "pin": mtn_pin})
            if mtn_resp.status_code == 200:
                mtn_data = mtn_resp.json()
                results["mtn"] = {"status": "success", "access_token": mtn_data.get("token"), "expires_in": mtn_data.get("validity_seconds")}
                TOKEN_STORE[user_id]["mtn_token"] = mtn_data.get("token")
            else:
                results["mtn"] = {"status": "error", "message": get_text("auth_failed", lang)}
    except Exception as e:
        results["mtn"] = {"status": "error", "message": str(e)}
    
    return {"user_id": user_id, "authenticated_at": datetime.now().isoformat(), "results": results}

@router.post("/invalidate-cache/{user_id}")
async def invalidate_cache(user_id: str):
    user_id = user_id.upper()
    cache_keys = [f"balance_{user_id}", f"dashboard_{user_id}"]
    for key in cache_keys:
        response_cache.clear(key)
    return {"status": "success", "message": f"Cache invalidé pour {user_id}"}

@router.get("/balance/{user_id}")
async def get_aggregated_balance(user_id: str, request: Request):
    ux = UXMetadata()
    ux.start_timer()
    lang = getattr(request.state, 'lang', 'fr')
    user_id = user_id.upper()
    cache_key = f"balance_{user_id}"
    cached_data = response_cache.get(cache_key)
    
    if cached_data:
        result = cached_data
        result["ux_metadata"] = ux.get_metadata(cache_hit=True, data_source="cache")
        return result
    
    tokens = TOKEN_STORE.get(user_id, {})
    orange_token = tokens.get("orange_token")
    mtn_token = tokens.get("mtn_token")
    
    if not orange_token or not mtn_token:
        raise HTTPException(status_code=401, detail=get_text("unauthorized", lang))
    
    orange_user_id = user_id
    mtn_user_id = normalize_mtn_id(user_id)
    
    orange_task = get_orange_balance(orange_user_id, orange_token)
    mtn_task = get_mtn_balance(mtn_user_id, mtn_token)
    orange_result, mtn_result = await asyncio.gather(orange_task, mtn_task)
    
    accounts = []
    total = 0
    
    if orange_result.get("status") == "success":
        accounts.append({"provider": orange_result["provider"], "msisdn": orange_result["msisdn"], "balance": orange_result["balance"], "currency": orange_result["currency"], "last_update": orange_result["last_update"]})
        total += orange_result["balance"]
    
    if mtn_result.get("status") == "success":
        accounts.append({"provider": mtn_result["provider"], "msisdn": mtn_result["msisdn"], "balance": mtn_result["balance"], "currency": mtn_result["currency"], "last_update": mtn_result["last_update"]})
        total += mtn_result["balance"]
    
    result = {"user_id": user_id, "aggregated_at": datetime.now().isoformat(), "accounts": accounts, "total_balance_gross": total, "currency": "GNF", "message": get_text("aggregated_balance", lang), "details": {"orange_status": orange_result.get("status"), "mtn_status": mtn_result.get("status")}}
    
    if accounts:
        response_cache.set(cache_key, result)
    
    result["ux_metadata"] = ux.get_metadata(cache_hit=False, data_source="live")
    return result

@router.get("/transactions/{user_id}")
async def get_aggregated_transactions(user_id: str, limit: int = Query(20, ge=1, le=100), provider: Optional[str] = None, request: Request = None):
    ux = UXMetadata()
    ux.start_timer()
    lang = getattr(request.state, 'lang', 'fr')
    user_id = user_id.upper()
    
    tokens = TOKEN_STORE.get(user_id, {})
    orange_token = tokens.get("orange_token")
    mtn_token = tokens.get("mtn_token")
    
    if not orange_token or not mtn_token:
        raise HTTPException(status_code=401, detail=get_text("unauthorized", lang))
    
    orange_user_id = user_id
    mtn_user_id = normalize_mtn_id(user_id)
    
    all_transactions = []
    if not provider or provider == "orange":
        all_transactions.extend(await get_orange_transactions(orange_user_id, orange_token, limit))
    if not provider or provider == "mtn":
        all_transactions.extend(await get_mtn_transactions(mtn_user_id, mtn_token, limit))
    
    all_transactions.sort(key=lambda x: x.get("date", ""), reverse=True)
    if len(all_transactions) > limit:
        all_transactions = all_transactions[:limit]
    
    result = {"user_id": user_id, "aggregated_at": datetime.now().isoformat(), "transactions": all_transactions, "total_count": len(all_transactions), "message": get_text("aggregated_transactions", lang)}
    result["ux_metadata"] = ux.get_metadata(cache_hit=False, data_source="live")
    return result

@router.get("/score/{user_id}")
async def get_aggregated_score(user_id: str, details: bool = Query(False), request: Request = None):
    ux = UXMetadata()
    ux.start_timer()
    lang = getattr(request.state, 'lang', 'fr')
    user_id = user_id.upper()
    
    tokens = TOKEN_STORE.get(user_id, {})
    orange_token = tokens.get("orange_token")
    mtn_token = tokens.get("mtn_token")
    
    if not orange_token or not mtn_token:
        raise HTTPException(status_code=401, detail=get_text("unauthorized", lang))
    
    try:
        score_result = await get_credit_score(user_id, orange_token, mtn_token, details)
        if score_result["score"] >= 70:
            score_result["message"] = get_text("credit_score_high", lang)
        elif score_result["score"] >= 40:
            score_result["message"] = get_text("credit_score_medium", lang)
        else:
            score_result["message"] = get_text("credit_score_low", lang)
        
        score_result["ux_metadata"] = ux.get_metadata(cache_hit=False, data_source="live")
        return score_result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"{get_text('server_error', lang)}: {str(e)}")

@router.post("/simulate-credit")
async def simulate_credit(user_id: str, requested_amount: float = Query(...), duration_months: int = Query(6, ge=1, le=24), request: Request = None):
    ux = UXMetadata()
    ux.start_timer()
    lang = getattr(request.state, 'lang', 'fr')
    user_id = user_id.upper()
    
    tokens = TOKEN_STORE.get(user_id, {})
    orange_token = tokens.get("orange_token")
    mtn_token = tokens.get("mtn_token")
    
    if not orange_token or not mtn_token:
        raise HTTPException(status_code=401, detail=get_text("unauthorized", lang))
    
    score_result = await get_credit_score(user_id, orange_token, mtn_token, False)
    max_allowed = score_result["max_loan_amount"]
    
    if requested_amount > max_allowed:
        result = {"user_id": user_id, "credit_score": score_result["score"], "eligibility": get_text("credit_refused", lang), "reason": f"Montant maximum: {max_allowed:,.0f} GNF", "max_recommended": max_allowed, "risk_level": score_result["risk_level"]}
    else:
        interest_rate = 0.02
        total_interest = requested_amount * interest_rate * duration_months
        total_to_reimburse = requested_amount + total_interest
        monthly_payment = total_to_reimburse / duration_months
        result = {"user_id": user_id, "credit_score": score_result["score"], "risk_level": score_result["risk_level"], "eligibility": get_text("credit_approved", lang), "requested_amount": requested_amount, "duration_months": duration_months, "monthly_payment": round(monthly_payment, 0), "total_interest": round(total_interest, 0), "total_to_reimburse": round(total_to_reimburse, 0), "effective_annual_rate": round(interest_rate * 12 * 100, 1)}
    
    result["ux_metadata"] = ux.get_metadata(cache_hit=False, data_source="live")
    return result

@router.get("/dashboard/{user_id}")
async def get_user_dashboard(user_id: str, request: Request):
    ux = UXMetadata()
    ux.start_timer()
    lang = getattr(request.state, 'lang', 'fr')
    user_id = user_id.upper()
    
    tokens = TOKEN_STORE.get(user_id, {})
    orange_token = tokens.get("orange_token")
    mtn_token = tokens.get("mtn_token")
    
    if not orange_token or not mtn_token:
        raise HTTPException(status_code=401, detail=get_text("unauthorized", lang))
    
    balance_result = await get_aggregated_balance(user_id, request)
    transactions_result = await get_aggregated_transactions(user_id, 10, None, request)
    score_result = await get_aggregated_score(user_id, False, request)
    
    total_balance = balance_result.get("total_balance_gross", 0)
    transaction_count = len(transactions_result.get("transactions", []))
    credit_score = score_result.get("score", 0)
    
    alerts = []
    if total_balance < 50000:
        alerts.append({"type": "warning", "title": "⚠️ Solde bas", "message": f"Votre solde total ({total_balance:,.0f} GNF) est inférieur à 50 000 GNF."})
    if credit_score >= 70:
        alerts.append({"type": "success", "title": "✅ Crédit approuvé", "message": f"Votre score ({credit_score}/100) vous rend éligible au microcrédit."})
    elif credit_score < 40:
        alerts.append({"type": "error", "title": "❌ Crédit refusé", "message": "Votre score est faible. Des transactions régulières peuvent l'améliorer."})
    
    quick_actions = [
        {"label": "💰 Voir solde consolidé" if lang == "fr" else "💰 View balance", "endpoint": f"/aggregated/balance/{user_id}", "method": "GET"},
        {"label": "📈 Simuler un crédit" if lang == "fr" else "📈 Simulate credit", "endpoint": f"/aggregated/simulate-credit?user_id={user_id}&requested_amount=500000&duration_months=6", "method": "POST"},
        {"label": "⭐ Voir mon score" if lang == "fr" else "⭐ View my score", "endpoint": f"/aggregated/score/{user_id}", "method": "GET"}
    ]
    
    result = {"user_id": user_id, "language": lang, "dashboard": {"welcome_message": f"👋 Bonjour {user_id.replace('_001', '')}!" if lang == "fr" else f"👋 Hello {user_id.replace('_001', '')}!", "summary": {"total_balance": total_balance, "formatted_balance": f"{total_balance:,.0f} GNF", "active_accounts": len(balance_result.get("accounts", [])), "total_transactions": transaction_count, "credit_score": credit_score}, "alerts": alerts, "quick_actions": quick_actions}, "accounts": balance_result.get("accounts", []), "recent_transactions": transactions_result.get("transactions", [])[:5]}
    result["ux_metadata"] = ux.get_metadata(cache_hit=False, data_source="live")
    return result

@router.get("/users")
async def get_all_users():
    from app.apis.orange_api import USERS_DB
    from app.apis.mtn_api import MTN_USERS_DB, USER_MAPPING
    
    users = []
    for user_id, user_data in USERS_DB.items():
        mtn_account_id = USER_MAPPING.get(user_id, normalize_mtn_id(user_id))
        mtn_balance = 0
        if mtn_account_id in MTN_USERS_DB:
            mtn_balance = MTN_USERS_DB[mtn_account_id].get("available_balance", 0)
        
        users.append({
            "user_id": user_id,
            "full_name": user_data.get("full_name"),
            "orange_msisdn": user_data.get("msisdn"),
            "orange_balance": user_data.get("balance", 0),
            "mtn_balance": mtn_balance,
            "total_balance": user_data.get("balance", 0) + mtn_balance
        })
    
    return {"users": users, "count": len(users)}

@router.get("/health")
async def aggregator_health():
    results = {}
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            orange_resp = await client.get(f"{ORANGE_API_URL}/../health")
            results["orange_api"] = "healthy" if orange_resp.status_code == 200 else "unhealthy"
    except:
        results["orange_api"] = "unreachable"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            mtn_resp = await client.get(f"{MTN_API_URL}/../health")
            results["mtn_api"] = "healthy" if mtn_resp.status_code == 200 else "unhealthy"
    except:
        results["mtn_api"] = "unreachable"
    return {"aggregator_status": "running", "services": results, "timestamp": datetime.now().isoformat()}