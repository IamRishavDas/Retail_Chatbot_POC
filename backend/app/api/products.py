from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app import models

router = APIRouter()

@router.get("/products")
def list_products(db: Session = Depends(get_db)):
    products = db.query(models.Product).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "category_id": p.category_id,
            "description": p.description,
            "price": float(p.price),
            "stock_quantity": p.stock_quantity,
            "is_available": p.stock_quantity > 0
        }
        for p in products
    ]

@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    categories = db.query(models.Category).all()
    return [{"id": c.id, "name": c.name, "description": c.description} for c in categories]