from fastapi import APIRouter, HTTPException, Query, Request
from datetime import datetime, timedelta
from typing import List, Optional
import uuid

router = APIRouter(prefix="/mtn", tags=["MTN Mobile Money Guinée"])

MTN_USERS_DB = {
    "KADIATOU_MTN_001": {
        "pin_code": "1234",
        "phone_number": "224666011234",
        "available_balance": 275000,
        "account_name": "Kadiatou Bah",
        "account_status": "ACTIVE"
    },
    "MAMADOU_MTN_001": {
        "pin_code": "1234",
        "phone_number": "224666011235",
        "available_balance": 5000,
        "account_name": "Mamadou Diallo",
        "account_status": "ACTIVE"
    }
}

USER_MAPPING = {
    "KADIATOU_001": "KADIATOU_MTN_001",
    "MAMADOU_001": "MAMADOU_MTN_001"
}

MTN_STATEMENTS_DB = []
MTN_ACTIVE_TOKENS = {}

def generate_mtn_token(user_id: str) -> str:
    token = f"MTN_{uuid.uuid4().hex}_{user_id}_{int(datetime.now().timestamp())}"
    MTN_ACTIVE_TOKENS[token] = {
        "user_id": user_id,
        "expiry": datetime.now() + timedelta(hours=1)
    }
    return token

def verify_mtn_token(token: str) -> str:
    if token not in MTN_ACTIVE_TOKENS:
        raise HTTPException(status_code=401, detail="Invalid MTN token")
    if MTN_ACTIVE_TOKENS[token]["expiry"] < datetime.now():
        del MTN_ACTIVE_TOKENS[token]
        raise HTTPException(status_code=401, detail="MTN token expired")
    return MTN_ACTIVE_TOKENS[token]["user_id"]

@router.post("/oauth/token")
async def mtn_authenticate(
    username: str = Query(...),
    pin: str = Query(...)
):
    username = username.upper()
    
    if username not in MTN_USERS_DB:
        raise HTTPException(status_code=401, detail="Invalid MTN credentials")
    
    if MTN_USERS_DB[username]["pin_code"] != pin:
        raise HTTPException(status_code=401, detail="Invalid MTN credentials")
    
    token = generate_mtn_token(username)
    
    return {
        "token": token,
        "type": "Bearer",
        "validity_seconds": 3600,
        "user": username
    }

@router.get("/account/balance")
async def get_mtn_balance(
    account_id: str = Query(...),
    authorization: str = Query(...)
):
    account_id = account_id.upper()
    token = authorization.replace("Bearer ", "") if authorization.startswith("Bearer ") else authorization
    verified_user_id = verify_mtn_token(token)
    
    if verified_user_id != account_id:
        raise HTTPException(status_code=403, detail="Token not authorized")
    
    if account_id not in MTN_USERS_DB:
        raise HTTPException(status_code=404, detail="MTN account not found")
    
    user = MTN_USERS_DB[account_id]
    
    return {
        "status": "success",
        "data": {
            "accountIdentifier": user["phone_number"],
            "currentBalance": user["available_balance"],
            "currency": "GNF",
            "lastUpdated": datetime.now().isoformat(),
            "accountStatus": user["account_status"]
        }
    }

@router.get("/account/statement")
async def get_mtn_statement(
    account_id: str = Query(...),
    authorization: str = Query(...),
    limit: int = Query(10, ge=1, le=50),
    from_date: Optional[str] = Query(None)
):
    account_id = account_id.upper()
    token = authorization.replace("Bearer ", "") if authorization.startswith("Bearer ") else authorization
    verify_mtn_token(token)
    
    user_transactions = [t for t in MTN_STATEMENTS_DB if t["account_id"] == account_id]
    user_transactions.sort(key=lambda x: x["date"], reverse=True)
    
    limited = user_transactions[:limit]
    
    return {
        "status": "success",
        "statement": limited,
        "count": len(limited),
        "total_available": len(user_transactions)
    }

@router.post("/pay")
async def mtn_pay(
    from_account: str = Query(...),
    to_phone: str = Query(...),
    amount: float = Query(...),
    pin: str = Query(...),
    authorization: str = Query(...)
):
    from_account = from_account.upper()
    token = authorization.replace("Bearer ", "") if authorization.startswith("Bearer ") else authorization
    verify_mtn_token(token)
    
    if from_account not in MTN_USERS_DB:
        raise HTTPException(status_code=404, detail="Sender account not found")
    
    if MTN_USERS_DB[from_account]["pin_code"] != pin:
        raise HTTPException(status_code=401, detail="Invalid PIN")
    
    if MTN_USERS_DB[from_account]["available_balance"] < amount:
        raise HTTPException(status_code=400, detail="Insufficient balance")
    
    if amount < 500:
        raise HTTPException(status_code=400, detail="Minimum amount: 500 GNF")
    
    MTN_USERS_DB[from_account]["available_balance"] -= amount
    transaction_ref = f"MTN_{uuid.uuid4().hex[:8].upper()}"
    
    MTN_STATEMENTS_DB.append({
        "transactionRef": transaction_ref,
        "account_id": from_account,
        "date": datetime.now().isoformat(),
        "amount": -amount,
        "type": "PAYMENT",
        "beneficiary": to_phone,
        "description": f"Paiement vers {to_phone}",
        "status": "COMPLETED"
    })
    
    return {
        "responseCode": "00",
        "responseMessage": "Payment successful",
        "transactionId": transaction_ref,
        "newBalance": MTN_USERS_DB[from_account]["available_balance"],
        "timestamp": datetime.now().isoformat()
    }

@router.post("/transaction/add")
async def add_mtn_transaction(
    account_id: str = Query(...),
    amount: float = Query(...),
    type: str = Query(...),
    description: str = Query(""),
    authorization: str = Query(...)
):
    account_id = account_id.upper()
    token = authorization.replace("Bearer ", "") if authorization.startswith("Bearer ") else authorization
    verify_mtn_token(token)
    
    if account_id not in MTN_USERS_DB:
        raise HTTPException(status_code=404, detail="Compte MTN non trouvé")
    
    transaction_ref = f"MANUAL_MTN_{uuid.uuid4().hex[:8].upper()}"
    
    if type == "deposit":
        final_amount = abs(amount)
        MTN_USERS_DB[account_id]["available_balance"] += abs(amount)
        message = f"Dépôt de {amount:,.0f} GNF"
    elif type in ["payment", "withdrawal", "transfer"]:
        final_amount = -abs(amount)
        if MTN_USERS_DB[account_id]["available_balance"] >= abs(amount):
            MTN_USERS_DB[account_id]["available_balance"] -= abs(amount)
            message = f"{type} de {amount:,.0f} GNF"
        else:
            raise HTTPException(status_code=400, detail="Solde insuffisant")
    else:
        final_amount = amount
        message = description
    
    MTN_STATEMENTS_DB.append({
        "transactionRef": transaction_ref,
        "account_id": account_id,
        "date": datetime.now().isoformat(),
        "amount": final_amount,
        "type": type.upper(),
        "beneficiary": "Manuel",
        "description": description or message,
        "status": "COMPLETED"
    })
    
    return {
        "status": "success",
        "message": message,
        "transaction_id": transaction_ref,
        "new_balance": MTN_USERS_DB[account_id]["available_balance"]
    }

@router.post("/user/create")
async def create_mtn_user(
    account_id: str = Query(...),
    full_name: str = Query(...),
    pin: str = Query(...),
    phone_number: str = Query(...)
):
    account_id = account_id.upper()
    mtn_account_id = f"{account_id}_MTN_001"
    
    # Si le compte existe déjà, on le met à jour au lieu d'erreur
    if mtn_account_id in MTN_USERS_DB:
        # Mettre à jour les informations
        MTN_USERS_DB[mtn_account_id]["pin_code"] = pin
        MTN_USERS_DB[mtn_account_id]["phone_number"] = phone_number
        MTN_USERS_DB[mtn_account_id]["account_name"] = full_name
        USER_MAPPING[account_id] = mtn_account_id
        
        return {
            "status": "success",
            "message": f"Compte MTN mis à jour pour {full_name}",
            "account_id": mtn_account_id,
            "phone_number": phone_number,
            "initial_balance": MTN_USERS_DB[mtn_account_id]["available_balance"]
        }
    
    if not pin or len(pin) != 4 or not pin.isdigit():
        raise HTTPException(status_code=400, detail="Le PIN doit être composé de 4 chiffres")
    
    if not phone_number or len(phone_number) < 9:
        raise HTTPException(status_code=400, detail="Numéro de téléphone invalide")
    
    MTN_USERS_DB[mtn_account_id] = {
        "pin_code": pin,
        "phone_number": phone_number,
        "available_balance": 0,
        "account_name": full_name,
        "account_status": "ACTIVE"
    }
    
    USER_MAPPING[account_id] = mtn_account_id
    
    return {
        "status": "success",
        "message": f"Compte MTN créé pour {full_name}",
        "account_id": mtn_account_id,
        "phone_number": phone_number,
        "initial_balance": 0
    }

@router.post("/reset")
async def reset_mtn_users():
    """RÉINITIALISE TOUS LES UTILISATEURS MTN"""
    MTN_USERS_DB.clear()
    USER_MAPPING.clear()
    MTN_STATEMENTS_DB.clear()
    
    MTN_USERS_DB["KADIATOU_MTN_001"] = {
        "pin_code": "1234",
        "phone_number": "224666011234",
        "available_balance": 275000,
        "account_name": "Kadiatou Bah",
        "account_status": "ACTIVE"
    }
    MTN_USERS_DB["MAMADOU_MTN_001"] = {
        "pin_code": "1234",
        "phone_number": "224666011235",
        "available_balance": 5000,
        "account_name": "Mamadou Diallo",
        "account_status": "ACTIVE"
    }
    
    USER_MAPPING["KADIATOU_001"] = "KADIATOU_MTN_001"
    USER_MAPPING["MAMADOU_001"] = "MAMADOU_MTN_001"
    
    return {"status": "success", "message": "Base MTN réinitialisée"}

@router.post("/test/generate-statement")
async def generate_mtn_statement():
    test_statements = [
        {
            "transactionRef": "MTN_ABC123",
            "account_id": "KADIATOU_MTN_001",
            "date": (datetime.now() - timedelta(days=1)).isoformat(),
            "amount": -30000,
            "type": "PAYMENT",
            "beneficiary": "Marche Madina",
            "description": "Achat poissons",
            "status": "COMPLETED"
        },
        {
            "transactionRef": "MTN_DEF456",
            "account_id": "KADIATOU_MTN_001",
            "date": (datetime.now() - timedelta(days=3)).isoformat(),
            "amount": 100000,
            "type": "DEPOSIT",
            "beneficiary": "Mobile Money Agent",
            "description": "Depot especes",
            "status": "COMPLETED"
        },
        {
            "transactionRef": "MTN_GHI789",
            "account_id": "KADIATOU_MTN_001",
            "date": (datetime.now() - timedelta(days=6)).isoformat(),
            "amount": -45000,
            "type": "TRANSFER",
            "beneficiary": "Famille Kankan",
            "description": "Envoi famille",
            "status": "COMPLETED"
        },
        {
            "transactionRef": "MTN_JKL012",
            "account_id": "KADIATOU_MTN_001",
            "date": (datetime.now() - timedelta(days=10)).isoformat(),
            "amount": -10000,
            "type": "AIRTIME",
            "beneficiary": "MTN Guinea",
            "description": "Recharge credit",
            "status": "COMPLETED"
        }
    ]
    
    for stmt in test_statements:
        MTN_STATEMENTS_DB.append(stmt)
    
    return {
        "status": "success",
        "message": f"{len(test_statements)} MTN test statements generated",
        "statements": test_statements
    }