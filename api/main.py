from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import uuid
from datetime import datetime
from fastapi.responses import StreamingResponse
import io

app = FastAPI(title="ComptaFlow API", version="1.0.0")

# CORS configuré pour le frontend React (Vercel + local)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Modèles Pydantic
class ChatRequest(BaseModel):
    message: str
    idempotency_key: Optional[str] = None

class ApproveRequest(BaseModel):
    approved: bool

class ChatResponse(BaseModel):
    answer: str
    citations: List[dict] = []
    specialist: Optional[str] = None
    verified: Optional[bool] = None
    charged: Optional[float] = None
    wallet_balance_after: Optional[float] = None

# Base en mémoire pour la démo (à remplacer par SQLite/PostgreSQL en production)
lots_db = {}
pieces_db = {}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "comptaflow", "version": "1.0.0"}

@app.post("/chat")
async def chat(request: ChatRequest, x_api_key: Optional[str] = Header(None)):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")
    return ChatResponse(
        answer=f"Réponse à : {request.message}",
        citations=[],
        specialist="eudr_compliance",
        verified=True,
        charged=0.05,
        wallet_balance_after=9.95,
    )

@app.post("/pieces/upload")
async def upload_piece(
    files: UploadFile = File(...),
    client_id: str = Form(...),
    x_api_key: Optional[str] = Header(None),
    idempotency_key: Optional[str] = Header(None),
):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")
    lot_id = f"LOT-{uuid.uuid4().hex[:8].upper()}"
    lots_db[lot_id] = {
        "id": lot_id,
        "client_id": client_id,
        "status": "pending",
        "created_at": datetime.now().isoformat(),
        "pieces_count": 1,
    }
    return {
        "lot_id": lot_id,
        "status": "pending",
        "message": "Pièce uploadée avec succès",
    }

@app.get("/lots/{lot_id}")
async def get_lot(lot_id: str, x_api_key: Optional[str] = Header(None)):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")
    if lot_id not in lots_db:
        raise HTTPException(status_code=404, detail="Lot non trouvé")
    return lots_db[lot_id]

@app.post("/lots/{lot_id}/approve")
async def approve_lot(lot_id: str, request: ApproveRequest, x_api_key: Optional[str] = Header(None)):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")
    if lot_id not in lots_db:
        raise HTTPException(status_code=404, detail="Lot non trouvé")
    lots_db[lot_id]["status"] = "approved" if request.approved else "rejected"
    return {"lot_id": lot_id, "status": lots_db[lot_id]["status"], "approved": request.approved}

@app.post("/lots/{lot_id}/export")
async def export_lot(lot_id: str, x_api_key: Optional[str] = Header(None)):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")
    if lot_id not in lots_db:
        raise HTTPException(status_code=404, detail="Lot non trouvé")
    csv_content = "id,client_id,status,created_at\n"
    lot = lots_db[lot_id]
    csv_content += f"{lot['id']},{lot['client_id']},{lot['status']},{lot['created_at']}\n"
    return StreamingResponse(
        io.StringIO(csv_content),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=lot_{lot_id}.csv"},
    )

@app.post("/webhooks")
async def webhooks(x_api_key: Optional[str] = Header(None)):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")
    return {"status": "webhook received"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
