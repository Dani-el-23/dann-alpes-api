from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from datetime import datetime
from bson import ObjectId
import os

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MONGO_URL = os.environ.get("MONGO_URL", "tu_mongo_url_aqui")
client = MongoClient(MONGO_URL)
db = client["dann_alpes"]

# ─── UTILIDAD ───────────────────────────────────────────
def fix_id(doc):
    doc["_id"] = str(doc["_id"])
    return doc

# ─── RF4 — Ver reseñas de un hotel ──────────────────────
@app.get("/hoteles/{hotel_id}/resenas")
def get_resenas(hotel_id: int, orden: str = "fecha"):
    resenas = list(db["resenas"].find(
        {"hotel_id": hotel_id, "eliminada": {"$ne": True}},
        {"_id": 1, "hotel_id": 1, "user_id": 1, "autor": 1,
         "calificacion": 1, "texto": 1, "fecha": 1,
         "votos_util": 1, "respuesta": 1, "destacada": 1}
    ))
    for r in resenas:
        r["_id"] = str(r["_id"])
    if orden == "utilidad":
        resenas.sort(key=lambda x: x.get("votos_util", 0), reverse=True)
    else:
        resenas.sort(key=lambda x: x.get("fecha", ""), reverse=True)
    # Destacadas primero
    destacadas = [r for r in resenas if r.get("destacada")]
    normales = [r for r in resenas if not r.get("destacada")]
    return destacadas + normales

# ─── RF1 — Crear reseña ─────────────────────────────────
@app.post("/hoteles/{hotel_id}/resenas")
def post_resena(hotel_id: int, datos: dict):
    user_id = datos.get("user_id")
    # Verificar que no haya reseñado antes
    existente = db["resenas"].find_one({
        "hotel_id": hotel_id,
        "user_id": user_id,
        "eliminada": {"$ne": True}
    })
    if existente:
        return {"error": "Ya existe una reseña para este hotel"}
    datos["hotel_id"] = hotel_id
    datos["fecha"] = datetime.now().isoformat()
    datos["votos_util"] = 0
    datos["destacada"] = False
    datos["eliminada"] = False
    db["resenas"].insert_one(datos)
    return {"mensaje": "Reseña guardada"}

# ─── RF2 — Editar reseña ────────────────────────────────
@app.put("/hoteles/{hotel_id}/resenas/{resena_id}")
def put_resena(hotel_id: int, resena_id: str, datos: dict):
    db["resenas"].update_one(
        {"_id": ObjectId(resena_id), "hotel_id": hotel_id},
        {"$set": {
            "texto": datos.get("texto"),
            "calificacion": datos.get("calificacion"),
            "fecha_edicion": datetime.now().isoformat()
        }}
    )
    return {"mensaje": "Reseña actualizada"}

# ─── RF3 — Eliminar reseña propia ───────────────────────
@app.delete("/hoteles/{hotel_id}/resenas/{resena_id}")
def delete_resena(hotel_id: int, resena_id: str, datos: dict):
    db["resenas"].update_one(
        {"_id": ObjectId(resena_id), "hotel_id": hotel_id},
        {"$set": {"eliminada": True}}
    )
    return {"mensaje": "Reseña eliminada"}

# ─── RF5 — Marcar reseña como útil ──────────────────────
@app.put("/hoteles/{hotel_id}/resenas/{resena_id}/util")
def marcar_util(hotel_id: int, resena_id: str):
    db["resenas"].update_one(
        {"_id": ObjectId(resena_id)},
        {"$inc": {"votos_util": 1}}
    )
    return {"mensaje": "Voto registrado"}

# ─── RF6 — Historial de reseñas propias ─────────────────
@app.get("/usuarios/{user_id}/resenas")
def get_resenas_usuario(user_id: str, orden: str = "fecha"):
    resenas = list(db["resenas"].find(
        {"user_id": user_id},
        {"_id": 1, "hotel_id": 1, "calificacion": 1, "texto": 1,
         "fecha": 1, "eliminada": 1, "respuesta": 1, "votos_util": 1}
    ))
    for r in resenas:
        r["_id"] = str(r["_id"])
    if orden == "hotel":
        resenas.sort(key=lambda x: x.get("hotel_id", 0))
    else:
        resenas.sort(key=lambda x: x.get("fecha", ""), reverse=True)
    return resenas

# ─── RF7 — Administrador responde reseña ────────────────
@app.put("/hoteles/{hotel_id}/resenas/{resena_id}/respuesta")
def responder_resena(hotel_id: int, resena_id: str, datos: dict):
    db["resenas"].update_one(
        {"_id": ObjectId(resena_id), "hotel_id": hotel_id},
        {"$set": {
            "respuesta": datos.get("respuesta"),
            "fecha_respuesta": datetime.now().isoformat()
        }}
    )
    return {"mensaje": "Respuesta guardada"}

# ─── RF8 — Administrador elimina reseña ─────────────────
@app.delete("/admin/resenas/{resena_id}")
def admin_delete_resena(resena_id: str):
    db["resenas"].update_one(
        {"_id": ObjectId(resena_id)},
        {"$set": {"eliminada": True}}
    )
    return {"mensaje": "Reseña eliminada por administrador"}

# ─── RF9 — Administrador destaca reseña ─────────────────
@app.put("/admin/resenas/{resena_id}/destacar")
def destacar_resena(resena_id: str, datos: dict):
    hotel_id = datos.get("hotel_id")
    # Quitar destacada anterior del mismo hotel
    db["resenas"].update_many(
        {"hotel_id": hotel_id},
        {"$set": {"destacada": False}}
    )
    # Destacar la nueva
    db["resenas"].update_one(
        {"_id": ObjectId(resena_id)},
        {"$set": {"destacada": True}}
    )
    return {"mensaje": "Reseña destacada"}

# ─── RFC1 — Top 10 hoteles por calificación ─────────────
@app.get("/consultas/top-hoteles")
def top_hoteles(fecha_inicio: str = None, fecha_fin: str = None):
    match = {"eliminada": {"$ne": True}}
    if fecha_inicio and fecha_fin:
        match["fecha"] = {"$gte": fecha_inicio, "$lte": fecha_fin}
    pipeline = [
        {"$match": match},
        {"$group": {
            "_id": "$hotel_id",
            "promedio": {"$avg": "$calificacion"},
            "total": {"$sum": 1}
        }},
        {"$sort": {"promedio": -1}},
        {"$limit": 10}
    ]
    return list(db["resenas"].aggregate(pipeline))

# ─── RFC2 — Evolución reputación hotel por mes ──────────
@app.get("/consultas/evolucion/{hotel_id}")
def evolucion_hotel(hotel_id: int, anio: int = 2025):
    pipeline = [
        {"$match": {
            "hotel_id": hotel_id,
            "eliminada": {"$ne": True},
            "fecha": {"$regex": f"^{anio}"}
        }},
        {"$group": {
            "_id": {"$substr": ["$fecha", 0, 7]},
            "promedio": {"$avg": "$calificacion"},
            "total": {"$sum": 1}
        }},
        {"$sort": {"_id": 1}}
    ]
    return list(db["resenas"].aggregate(pipeline))

# ─── RFC3 — Perfil comparativo hoteles por ciudad ───────
@app.get("/consultas/comparativo/{ciudad}")
def comparativo_ciudad(ciudad: str):
    pipeline = [
        {"$match": {"eliminada": {"$ne": True}}},
        {"$group": {
            "_id": "$hotel_id",
            "promedio": {"$avg": "$calificacion"},
            "total": {"$sum": 1},
            "con_respuesta": {
                "$sum": {"$cond": [
                    {"$ifNull": ["$respuesta", False]}, 1, 0
                ]}
            },
            "destacadas": {
                "$sum": {"$cond": ["$destacada", 1, 0]}
            }
        }}
    ]
    return list(db["resenas"].aggregate(pipeline))
