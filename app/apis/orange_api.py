from fastapi import APIRouter, HTTPException, Query, Request
from datetime import datetime, timedelta
from typing import List, Optional
import uuid
from pydantic import BaseModel
from app.utils.translations import get_text

router = APIRouter(prefix="/orange", tags=["Orange Money Guinée"])

# ========== MODÈLES ==========

class OrangeAuthRequest(BaseModel):
    user_id: str
    pin: str

class OrangeAuthResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int
    user_id: str

class OrangeBalanceResponse(BaseModel):
    provider: str
    msisdn: str
    balance: float
    currency: str
    last_update: str

class OrangeTransaction(BaseModel):
    id: str
    date: str
    amount: float
    type: str
    counterparty: Optional[str] = None
    description: Optional[str] = None

class OrangeTransferRequest(BaseModel):
    from_user_id: str
    to_msisdn: str
    amount: float
    pin: str

class OrangeTransferResponse(BaseModel):
    transaction_id: str
    status: str
    message: str
    new_balance: float

# ========== BASE DE DONNÉES SIMULÉE ==========

USERS_DB = {
    "KADIATOU_001": {
        "pin": "1234",
        "msisdn": "224622011234",
        "balance": 450000,
        "full_name": "Kadiatou Bah"
    },
    "MAMADOU_001": {
        "pin": "1234",
        "msisdn": "224622011235",
        "balance": 12500,
        "full_name": "Mamadou Diallo"
    },
    "AISSATA_001": {
        "pin": "1234",
        "msisdn": "224622011236",
        "balance": 250000,
        "full_name": "Aïssata Camara"
    }
}

TRANSACTIONS_DB = []
ACTIVE_TOKENS = {}

def generate_token(user_id: str) -> str:
    token = f"orange_token_{uuid.uuid4().hex}_{user_id}"
    ACTIVE_TOKENS[token] = {
        "user_id": user_id,
        "expires_at": datetime.now() + timedelta(hours=1)
    }
    return token

def verify_token(token: str) -> str:
    if token not in ACTIVE_TOKENS:
        raise HTTPException(status_code=401, detail="Token invalide")
    if ACTIVE_TOKENS[token]["expires_at"] < datetime.now():
        del ACTIVE_TOKENS[token]
        raise HTTPException(status_code=401, detail="Token expiré")
    return ACTIVE_TOKENS[token]["user_id"]

# ========== ENDPOINTS ==========

@router.post("/auth/token", response_model=OrangeAuthResponse)
async def orange_auth(request: Request):
    user_id = None
    pin = None
    
    try:
        body = await request.json()
        user_id = body.get("user_id")
        pin = body.get("pin")
    except:
        pass
    
    if not user_id or not pin:
        try:
            params = dict(request.query_params)
            user_id = params.get("user_id")
            pin = params.get("pin")
        except:
            pass
    
    if not user_id or not pin:
        raise HTTPException(status_code=400, detail="user_id et pin sont requis")
    
    user_id = user_id.upper()
    
    if user_id not in USERS_DB:
        raise HTTPException(status_code=401, detail="Identifiants invalides")
    
    if USERS_DB[user_id]["pin"] != pin:
        raise HTTPException(status_code=401, detail="Identifiants invalides")
    
    token = generate_token(user_id)
    
    return OrangeAuthResponse(
        access_token=token,
        token_type="bearer",
        expires_in=3600,
        user_id=user_id
    )

@router.get("/balance", response_model=OrangeBalanceResponse)
async def get_balance(
    user_id: str = Query(...),
    token: str = Query(...)
):
    user_id = user_id.upper()
    verified_user_id = verify_token(token)
    
    if verified_user_id != user_id:
        raise HTTPException(status_code=403, detail="Token non autorisé")
    
    if user_id not in USERS_DB:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
    
    user = USERS_DB[user_id]
    
    return OrangeBalanceResponse(
        provider="orange_money_gn",
        msisdn=user["msisdn"],
        balance=user["balance"],
        currency="GNF",
        last_update=datetime.now().isoformat()
    )

@router.get("/transactions", response_model=List[OrangeTransaction])
async def get_transactions(
    user_id: str = Query(...),
    token: str = Query(...),
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0)
):
    user_id = user_id.upper()
    verified_user_id = verify_token(token)
    
    if verified_user_id != user_id:
        raise HTTPException(status_code=403, detail="Token non autorisé")
    
    user_transactions = [t for t in TRANSACTIONS_DB if t["user_id"] == user_id]
    user_transactions.sort(key=lambda x: x["date"], reverse=True)
    paginated = user_transactions[offset:offset + limit]
    
    return [
        OrangeTransaction(
            id=t["id"],
            date=t["date"],
            amount=t["amount"],
            type=t["type"],
            counterparty=t.get("counterparty"),
            description=t.get("description")
        )
        for t in paginated
    ]

@router.post("/transfer", response_model=OrangeTransferResponse)
async def transfer_money(
    from_user_id: str,
    to_msisdn: str,
    amount: float,
    pin: str,
    request: Request
):
    from_user_id = from_user_id.upper()
    lang = getattr(request.state, 'lang', 'fr')
    
    if from_user_id not in USERS_DB:
        raise HTTPException(status_code=404, detail=get_text("user_not_found", lang))
    if USERS_DB[from_user_id]["pin"] != pin:
        raise HTTPException(status_code=401, detail=get_text("pin_incorrect", lang))
    
    sender = USERS_DB[from_user_id]
    if sender["balance"] < amount:
        raise HTTPException(status_code=400, detail=get_text("insufficient_balance", lang))
    if amount < 100:
        raise HTTPException(status_code=400, detail=get_text("min_amount_error", lang, amount=100))
    if amount > 5000000:
        raise HTTPException(status_code=400, detail=get_text("max_amount_error", lang, amount=5000000))
    
    sender["balance"] -= amount
    transaction_id = f"OM_{uuid.uuid4().hex[:8]}"
    
    TRANSACTIONS_DB.append({
        "id": f"{transaction_id}_out",
        "user_id": from_user_id,
        "date": datetime.now().isoformat(),
        "amount": -amount,
        "type": "transfer_out",
        "counterparty": to_msisdn,
        "description": f"Transfert vers {to_msisdn}"
    })
    
    for user_id, user in USERS_DB.items():
        if user["msisdn"] == to_msisdn:
            user["balance"] += amount
            TRANSACTIONS_DB.append({
                "id": f"{transaction_id}_in",
                "user_id": user_id,
                "date": datetime.now().isoformat(),
                "amount": amount,
                "type": "transfer_in",
                "counterparty": sender["msisdn"],
                "description": f"Reçu de {sender['msisdn']}"
            })
            break
    
    return OrangeTransferResponse(
        transaction_id=transaction_id,
        status="SUCCESS",
        message=get_text("transfer_success", lang),
        new_balance=sender["balance"]
    )

@router.post("/transaction/add")
async def add_transaction(
    user_id: str = Query(...),
    amount: float = Query(...),
    type: str = Query(...),
    description: str = Query(""),
    token: str = Query(...)
):
    user_id = user_id.upper()
    verified_user_id = verify_token(token)
    
    if verified_user_id != user_id:
        raise HTTPException(status_code=403, detail="Token non autorisé")
    
    if user_id not in USERS_DB:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
    
    transaction_id = f"MANUAL_{uuid.uuid4().hex[:8]}"
    
    if type == "deposit":
        final_amount = abs(amount)
        USERS_DB[user_id]["balance"] += abs(amount)
        message = f"Dépôt de {amount:,.0f} GNF"
    elif type in ["payment", "withdrawal", "transfer"]:
        final_amount = -abs(amount)
        if USERS_DB[user_id]["balance"] >= abs(amount):
            USERS_DB[user_id]["balance"] -= abs(amount)
            message = f"{type} de {amount:,.0f} GNF"
        else:
            raise HTTPException(status_code=400, detail="Solde insuffisant")
    else:
        final_amount = amount
        message = description
    
    TRANSACTIONS_DB.append({
        "id": transaction_id,
        "user_id": user_id,
        "date": datetime.now().isoformat(),
        "amount": final_amount,
        "type": type,
        "counterparty": "Manuel",
        "description": description or message
    })
    
    return {
        "status": "success",
        "message": message,
        "transaction_id": transaction_id,
        "new_balance": USERS_DB[user_id]["balance"]
    }

@router.post("/user/create")
async def create_orange_user(
    user_id: str = Query(...),
    full_name: str = Query(...),
    pin: str = Query(...),
    msisdn: str = Query(...)
):
    user_id = user_id.upper()
    
    if user_id in USERS_DB:
        raise HTTPException(status_code=400, detail=f"Cet ID utilisateur existe déjà. IDs existants: {', '.join(list(USERS_DB.keys()))}")
    
    if not pin or len(pin) != 4 or not pin.isdigit():
        raise HTTPException(status_code=400, detail="Le PIN doit être composé de 4 chiffres")
    
    if not msisdn or len(msisdn) < 9:
        raise HTTPException(status_code=400, detail="Numéro de téléphone invalide")
    
    USERS_DB[user_id] = {
        "pin": pin,
        "msisdn": msisdn,
        "balance": 0,
        "full_name": full_name
    }
    
    return {
        "status": "success",
        "message": f"Compte Orange créé pour {full_name}",
        "user_id": user_id,
        "msisdn": msisdn,
        "initial_balance": 0
    }

@router.post("/reset")
async def reset_users():
    """RÉINITIALISE TOUS LES UTILISATEURS ORANGE"""
    USERS_DB.clear()
    TRANSACTIONS_DB.clear()
    
    USERS_DB["KADIATOU_001"] = {
        "pin": "1234",
        "msisdn": "224622011234",
        "balance": 450000,
        "full_name": "Kadiatou Bah"
    }
    USERS_DB["MAMADOU_001"] = {
        "pin": "1234",
        "msisdn": "224622011235",
        "balance": 12500,
        "full_name": "Mamadou Diallo"
    }
    USERS_DB["AISSATA_001"] = {
        "pin": "1234",
        "msisdn": "224622011236",
        "balance": 250000,
        "full_name": "Aïssata Camara"
    }
    
    return {"status": "success", "message": "Base Orange réinitialisée", "users": list(USERS_DB.keys())}

@router.post("/test/generate-transactions")
async def generate_test_transactions():
    test_transactions = [
        {"id": "T001", "user_id": "KADIATOU_001", "date": (datetime.now() - timedelta(days=1)).isoformat(), "amount": -25000, "type": "payment", "counterparty": "Marche Madina", "description": "Achat legumes"},
        {"id": "T002", "user_id": "KADIATOU_001", "date": (datetime.now() - timedelta(days=2)).isoformat(), "amount": 150000, "type": "deposit", "counterparty": "Credit Rural Guinee", "description": "Depot especes"},
        {"id": "T003", "user_id": "KADIATOU_001", "date": (datetime.now() - timedelta(days=3)).isoformat(), "amount": -50000, "type": "transfer", "counterparty": "224622088888", "description": "Envoi famille"},
        {"id": "T004", "user_id": "KADIATOU_001", "date": (datetime.now() - timedelta(days=5)).isoformat(), "amount": -12500, "type": "payment", "counterparty": "Orange", "description": "Recharge credit"},
        {"id": "T005", "user_id": "KADIATOU_001", "date": (datetime.now() - timedelta(days=7)).isoformat(), "amount": 200000, "type": "deposit", "counterparty": "Marche Madina", "description": "Vente marchandises"}
    ]
    for t in test_transactions:
        TRANSACTIONS_DB.append(t)
    return {"status": "success", "message": f"{len(test_transactions)} transactions generees"}