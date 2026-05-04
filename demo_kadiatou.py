import httpx
import asyncio
from datetime import datetime
import json

BASE_URL = "http://localhost:8000"
ORANGE_API = f"{BASE_URL}/orange"
MTN_API = f"{BASE_URL}/mtn"
AGGREGATED_API = f"{BASE_URL}/aggregated"

class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'

def print_section(title):
    print(f"\n{Colors.HEADER}{Colors.BOLD}{'='*60}{Colors.END}")
    print(f"{Colors.HEADER}{Colors.BOLD}{title}{Colors.END}")
    print(f"{Colors.HEADER}{Colors.BOLD}{'='*60}{Colors.END}\n")

def print_step(step_num, description, status="info"):
    color = Colors.BLUE if status == "info" else Colors.GREEN if status == "success" else Colors.RED if status == "error" else Colors.YELLOW
    icon = "📌" if status == "info" else "✅" if status == "success" else "❌" if status == "error" else "⚠️"
    print(f"{color}{icon} Étape {step_num}: {description}{Colors.END}")

async def scenario_kadiatou():
    print_section("🏪 SCÉNARIO KADIATOU BAH - MARCHÉ MADINA 🏪")
    print(f"{Colors.YELLOW}Kadiatou est une commerçante au Marché Madina de Conakry.{Colors.END}")
    print(f"{Colors.YELLOW}Elle utilise Orange Money et MTN Mobile Money pour ses ventes.{Colors.END}\n")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        print_step(1, "Génération des transactions de test", "info")
        await client.post(f"{ORANGE_API}/test/generate-transactions")
        await client.post(f"{MTN_API}/test/generate-statement")
        print_step(1, "Transactions générées", "success")
        await asyncio.sleep(0.5)
        
        print_step(2, "Authentification unique", "info")
        auth_resp = await client.post(f"{AGGREGATED_API}/auth", params={"user_id": "KADIATOU_001", "orange_pin": "1234", "mtn_pin": "1234"})
        if auth_resp.status_code == 200:
            print_step(2, "Authentification réussie", "success")
        else:
            print_step(2, "Échec authentification", "error")
            return
        await asyncio.sleep(0.5)
        
        print_step(3, "Solde consolidé", "info")
        balance_resp = await client.get(f"{AGGREGATED_API}/balance/KADIATOU_001")
        if balance_resp.status_code == 200:
            data = balance_resp.json()
            total = data.get("total_balance_gross", 0)
            print(f"{Colors.GREEN}💰 Solde total: {total:,.0f} GNF{Colors.END}")
        await asyncio.sleep(0.5)
        
        print_step(4, "Score de crédit", "info")
        score_resp = await client.get(f"{AGGREGATED_API}/score/KADIATOU_001")
        if score_resp.status_code == 200:
            score = score_resp.json().get("score", 0)
            print(f"{Colors.GREEN}📊 Score: {score}/100{Colors.END}")
        await asyncio.sleep(0.5)
        
        print_step(5, "Simulation crédit", "info")
        sim_resp = await client.post(f"{AGGREGATED_API}/simulate-credit", params={"user_id": "KADIATOU_001", "requested_amount": 500000, "duration_months": 6})
        if sim_resp.status_code == 200:
            data = sim_resp.json()
            print(f"{Colors.GREEN}🏦 Éligibilité: {data.get('eligibility')}{Colors.END}")
        
        print_section("📋 RÉSULTAT: Dossier traité en moins de 5 minutes (vs 3-5 jours) 🎉")

async def main():
    try:
        await scenario_kadiatou()
    except httpx.ConnectError:
        print(f"{Colors.RED}❌ API non accessible. Lancez: uvicorn app.main:app --reload --port 8000{Colors.END}")

if __name__ == "__main__":
    asyncio.run(main())