from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from enum import Enum

class Provider(str, Enum):
    ORANGE = "orange_money_gn"
    MTN = "mtn_mobile_money_gn"

class Currency(str, Enum):
    GNF = "GNF"

class TokenRequest(BaseModel):
    user_id: str
    pin: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600

class Transaction(BaseModel):
    id: str
    date: datetime
    amount: float
    currency: Currency
    type: str
    counterparty: Optional[str] = None
    description: Optional[str] = None

class Balance(BaseModel):
    provider: Provider
    msisdn: str
    amount: float
    currency: Currency
    last_update: datetime

class AggregatedBalance(BaseModel):
    user_id: str
    aggregated_at: datetime
    accounts: List[Balance]
    total_balance_gross: float
    currency: Currency

class CreditScoreResponse(BaseModel):
    user_id: str
    score: int
    risk_level: str
    details: Optional[dict] = None
    calculated_at: datetime
