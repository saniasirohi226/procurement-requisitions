from fastapi import FastAPI

app = FastAPI(title="Procurement & Purchase Requisitions")

@app.get("/health")
def health():
    return {"status": "ok"}