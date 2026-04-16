import heapq
import json
import math
import os
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

# ─── Load .env FIRST before any os.getenv() ───────────────────
load_dotenv()

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import (Column, DateTime, Float, Integer, String, Text,
                        create_engine)
from sqlalchemy.orm import declarative_base, sessionmaker

# ─── API Keys ─────────────────────────────────────────────────
HF_API_KEY = os.getenv("HF_API_KEY")

# ─── DB Config ────────────────────────────────────────────────
DB_URL = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://root:080906@localhost:3306/distribution"
)
engine = create_engine(DB_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

# ─── Tamil Nadu Location Constants ────────────────────────────
ALLOWED_COUNTRY = "India"
ALLOWED_STATE   = "Tamil Nadu"

TN_LAT_MIN, TN_LAT_MAX = 8.07,  13.57
TN_LON_MIN, TN_LON_MAX = 76.23, 80.35

DEFAULT_LAT = 11.1271
DEFAULT_LON = 78.6569

def is_in_tamil_nadu(lat: float, lon: float) -> bool:
    return (TN_LAT_MIN <= lat <= TN_LAT_MAX) and (TN_LON_MIN <= lon <= TN_LON_MAX)

# ─── ORM Models ───────────────────────────────────────────────
class ZoneDB(Base):
    __tablename__ = "zones"
    id            = Column(String(20),  primary_key=True)
    name          = Column(String(100))
    population    = Column(Integer)
    severity      = Column(Float)
    urgency       = Column(Integer)
    delay         = Column(Float)
    accessibility = Column(Float)
    lat           = Column(Float)
    lon           = Column(Float)
    country       = Column(String(50),  default=ALLOWED_COUNTRY)
    state         = Column(String(50),  default=ALLOWED_STATE)

class ResourceDB(Base):
    __tablename__ = "resources"
    id       = Column(Integer, primary_key=True, autoincrement=True)
    food     = Column(Integer)
    water    = Column(Integer)
    medicine = Column(Integer)

class DepotDB(Base):
    __tablename__ = "depots"
    id       = Column(String(20),  primary_key=True)
    name     = Column(String(100))
    lat      = Column(Float)
    lon      = Column(Float)
    food     = Column(Integer)
    water    = Column(Integer)
    medicine = Column(Integer)
    country  = Column(String(50),  default=ALLOWED_COUNTRY)
    state    = Column(String(50),  default=ALLOWED_STATE)

class RoadDB(Base):
    __tablename__ = "roads"
    id        = Column(Integer, primary_key=True, autoincrement=True)
    from_zone = Column(String(20))
    to_zone   = Column(String(20))
    distance  = Column(Float)
    risk      = Column(Integer)
    status    = Column(String(20))

class LogDB(Base):
    __tablename__ = "logs"
    id              = Column(Integer, primary_key=True, autoincrement=True)
    allocation_json = Column(Text)
    alerts_json     = Column(Text)
    ai_suggestion   = Column(Text)
    created_at      = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(engine)

# ─── Pydantic Schemas ─────────────────────────────────────────
class Zone(BaseModel):
    id:            str
    name:          str
    population:    int
    severity:      float
    urgency:       int
    delay:         float
    accessibility: float
    lat:           Optional[float] = DEFAULT_LAT
    lon:           Optional[float] = DEFAULT_LON
    country:       Optional[str]   = ALLOWED_COUNTRY
    state:         Optional[str]   = ALLOWED_STATE

class Resources(BaseModel):
    food:     int
    water:    int
    medicine: int

class Depot(BaseModel):
    id:      str
    lat:     float
    lon:     float
    food:    int
    water:   int
    medicine: int
    name:    Optional[str] = ""
    country: Optional[str] = ALLOWED_COUNTRY
    state:   Optional[str] = ALLOWED_STATE

class Road(BaseModel):
    from_zone: str
    to_zone:   str
    distance:  float
    risk:      int
    status:    str

class OptimizeRequest(BaseModel):
    zones:     List[Zone]
    resources: Resources
    roads:     List[Road]
    depots:    List[Depot]

# ─── App ──────────────────────────────────────────────────────
app = FastAPI(title="AI Disaster Supply Optimizer — Tamil Nadu")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Tamil Nadu Validation ────────────────────────────────────
def validate_location_scope(zones: List[Zone], depots: List[Depot]):
    for z in zones:
        if z.country and z.country.strip() != ALLOWED_COUNTRY:
            raise HTTPException(400, f"Zone '{z.name}' is from '{z.country}'. Only India is supported.")
        if z.state and z.state.strip() != ALLOWED_STATE:
            raise HTTPException(400, f"Zone '{z.name}' is in state '{z.state}'. Only Tamil Nadu is supported.")
        if z.lat is not None and z.lon is not None:
            if not is_in_tamil_nadu(z.lat, z.lon):
                raise HTTPException(
                    400,
                    f"Zone '{z.name}' coordinates ({z.lat}, {z.lon}) are outside Tamil Nadu.\n"
                    f"Valid range — Lat: {TN_LAT_MIN}–{TN_LAT_MAX}, Lon: {TN_LON_MIN}–{TN_LON_MAX}"
                )
    for d in depots:
        if d.country and d.country.strip() != ALLOWED_COUNTRY:
            raise HTTPException(400, f"Depot '{d.id}' is from '{d.country}'. Only India is supported.")
        if d.state and d.state.strip() != ALLOWED_STATE:
            raise HTTPException(400, f"Depot '{d.id}' is in state '{d.state}'. Only Tamil Nadu is supported.")
        if not is_in_tamil_nadu(d.lat, d.lon):
            raise HTTPException(
                400,
                f"Depot '{d.id}' coordinates ({d.lat}, {d.lon}) are outside Tamil Nadu.\n"
                f"Valid range — Lat: {TN_LAT_MIN}–{TN_LAT_MAX}, Lon: {TN_LON_MIN}–{TN_LON_MAX}"
            )

# ─── Dijkstra ─────────────────────────────────────────────────
def build_graph(roads: List[Road]) -> Dict[str, List]:
    graph = defaultdict(list)
    for r in roads:
        if r.status != "blocked":
            cost = r.distance * r.risk
            graph[r.from_zone].append((r.to_zone, cost, r.distance, r.risk, r.status))
            graph[r.to_zone].append((r.from_zone, cost, r.distance, r.risk, r.status))
    return graph

def dijkstra(graph: Dict, start: str, end: str):
    dist = {start: 0}
    prev = {}
    pq   = [(0, start)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, float("inf")):
            continue
        if u == end:
            break
        for v, cost, *_ in graph.get(u, []):
            nd = d + cost
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    if end not in dist:
        return None, float("inf")
    path, cur = [], end
    while cur != start:
        path.append(cur)
        cur = prev[cur]
    path.append(start)
    return list(reversed(path)), dist[end]

def haversine(lat1, lon1, lat2, lon2) -> float:
    R    = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a    = (math.sin(dlat / 2) ** 2
            + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
            * math.sin(dlon / 2) ** 2)
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def nearest_depot(zone: Zone, depots: List[Depot]) -> Optional[Depot]:
    lat = zone.lat if zone.lat is not None else DEFAULT_LAT
    lon = zone.lon if zone.lon is not None else DEFAULT_LON
    return min(depots, key=lambda d: haversine(lat, lon, d.lat, d.lon)) if depots else None

# ─── Allocation Engine ────────────────────────────────────────
def compute_allocation(zones: List[Zone], resources: Resources):
    priorities, demands, mins = {}, {}, {}

    for z in zones:
        need             = z.population * z.severity
        priorities[z.id] = (need * z.urgency * (1 + z.delay)) / max(z.accessibility, 0.01)
        demands[z.id]    = {
            "water":    int(z.population * z.severity * 3),
            "food":     int(z.population * z.severity * 2),
            "medicine": int(z.population * z.severity * 0.2),
        }
        mins[z.id] = {
            "water":    int(2 * z.population),
            "food":     int(1 * z.population),
            "medicine": 0,
        }

    total_priority = sum(priorities.values())
    allocation     = {}

    for res_type in ("food", "water", "medicine"):
        total_res = getattr(resources, res_type)
        total_min = sum(mins[z.id][res_type] for z in zones)
        remaining = max(0, total_res - total_min)
        alloc_map = {}
        alloc_sum = 0

        for z in zones:
            ratio             = (priorities[z.id] / total_priority) if total_priority else (1 / len(zones))
            val               = mins[z.id][res_type] + int(ratio * remaining)
            alloc_map[z.id]   = val
            alloc_sum        += val

        diff = total_res - alloc_sum
        if zones and diff != 0:
            alloc_map[zones[0].id] = max(0, alloc_map[zones[0].id] + diff)

        for zid in alloc_map:
            alloc_map[zid] = min(alloc_map[zid], total_res)

        allocation[res_type] = alloc_map

    return allocation, priorities, demands, mins

# ─── Alert Generation ─────────────────────────────────────────
def generate_alerts(zones, allocation, demands, depots, routes):
    alerts = []
    for z in zones:
        zid = z.id
        for r in ("food", "water", "medicine"):
            alloc  = allocation[r].get(zid, 0)
            demand = demands[zid][r]
            if alloc < demand:
                gap = demand - alloc
                alerts.append({
                    "type":     "shortage",
                    "severity": "critical" if gap > demand * 0.4 else "warning",
                    "zone":     z.name,
                    "resource": r,
                    "message":  f"Shortage in {z.name}: allocated {alloc} vs demand {demand} ({r})",
                })
        if routes.get(zid, {}).get("unreachable"):
            alerts.append({
                "type":     "unreachable",
                "severity": "critical",
                "zone":     z.name,
                "message":  f"Zone {z.name} is UNREACHABLE — all routes blocked.",
            })
        if z.delay > 2:
            alerts.append({
                "type":     "delay",
                "severity": "warning",
                "zone":     z.name,
                "message":  f"High delivery delay ({z.delay}h) reported for {z.name}.",
            })
    for d in depots:
        for r in ("food", "water", "medicine"):
            stock = getattr(d, r)
            if stock < 5000:
                alerts.append({
                    "type":     "low_stock",
                    "severity": "warning",
                    "zone":     f"Depot {d.id}",
                    "message":  f"Depot {d.id} low on {r}: {stock} units remaining.",
                })
    return alerts

# ─── AI Suggestion via HuggingFace ────────────────────────────
async def get_ai_suggestion(zones, allocation, priorities, alerts, demands) -> str:
    if not HF_API_KEY:
        return "AI suggestion unavailable (no HF_API_KEY). Set HF_API_KEY in .env"

    summary_lines = []
    for z in zones:
        zid = z.id
        summary_lines.append(
            f"- {z.name}, Tamil Nadu (pop {z.population}, severity {z.severity}, "
            f"urgency {z.urgency}, delay {z.delay}h): "
            f"food={allocation['food'].get(zid)}, "
            f"water={allocation['water'].get(zid)}, "
            f"medicine={allocation['medicine'].get(zid)} | "
            f"demand food={demands[zid]['food']}, water={demands[zid]['water']}"
        )

    alert_summary = "; ".join(a["message"] for a in alerts[:5]) or "None"
    prompt = f"""You are a disaster relief logistics AI specializing in Tamil Nadu, India.
Analyze this resource allocation for Tamil Nadu disaster zones:

Zones:
{chr(10).join(summary_lines)}

Active alerts: {alert_summary}

In 3-5 sentences: summarize key risks, whether allocations are adequate,
which Tamil Nadu zones need priority attention, and 2 concrete actionable suggestions."""

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api-inference.huggingface.co/models/HuggingFaceH4/zephyr-7b-beta",
                headers={"Authorization": f"Bearer {HF_API_KEY}"},
                json={"inputs": prompt},
                timeout=30,
            )
            raw = response.text
            if not raw or not raw.strip():
                return "AI analysis unavailable: empty response from model."
            try:
                 result = response.json()
            except Exception:
                 return f"AI analysis unavailable: {raw[:200]}"
            if isinstance(result, list) and len(result) > 0:
                text = result[0].get("generated_text", "")
                # Remove the prompt from response if model echoes it back
                if prompt in text:
                    text = text.replace(prompt, "").strip()
                return text if text else "AI analysis returned empty response."
            elif isinstance(result, dict) and "error" in result:
                return f"AI analysis error: {result['error']}"
            else:
                return "AI analysis returned unexpected response."
    except Exception as e:
        return f"AI analysis error: {str(e)}"

# ─── Coverage ─────────────────────────────────────────────────
def compute_coverage(zones, allocation, demands):
    covered = 0
    total   = len(zones) * 3
    for z in zones:
        for r in ("food", "water", "medicine"):
            if allocation[r].get(z.id, 0) >= demands[z.id][r]:
                covered += 1
    return round(100 * covered / max(total, 1), 1)

# ─── Endpoints ────────────────────────────────────────────────
@app.post("/optimize")
async def optimize(req: OptimizeRequest):
    zones     = req.zones
    resources = req.resources
    roads     = req.roads
    depots    = req.depots

    if not zones:
        raise HTTPException(400, "No zones provided")

    validate_location_scope(zones, depots)

    allocation, priorities, demands, mins = compute_allocation(zones, resources)

    priority_order     = sorted(zones, key=lambda z: priorities[z.id], reverse=True)
    priority_order_ids = [z.id for z in priority_order]

    graph  = build_graph(roads)
    routes = {}
    for z in zones:
        depot = nearest_depot(z, depots)
        if not depot:
            routes[z.id] = {"unreachable": True, "path": [], "cost": None, "depot": None}
            continue
        path, cost = dijkstra(graph, depot.id, z.id)
        if path is None:
            routes[z.id] = {"unreachable": True,  "path": [],   "cost": None,           "depot": depot.id}
        else:
            routes[z.id] = {"unreachable": False, "path": path, "cost": round(cost, 2), "depot": depot.id}

    alerts        = generate_alerts(zones, allocation, demands, depots, routes)
    ai_suggestion = await get_ai_suggestion(zones, allocation, priorities, alerts, demands)

    try:
        db  = SessionLocal()
        log = LogDB(
            allocation_json=json.dumps(allocation),
            alerts_json=json.dumps(alerts),
            ai_suggestion=ai_suggestion,
        )
        db.add(log)
        db.commit()
    except Exception:
        pass
    finally:
        db.close()

    return {
        "priority_order": priority_order_ids,
        "priorities":     {z.id: round(priorities[z.id], 2) for z in zones},
        "allocation":     allocation,
        "demands":        demands,
        "routes":         routes,
        "alerts":         alerts,
        "ai_suggestion":  ai_suggestion,
        "coverage":       compute_coverage(zones, allocation, demands),
        "scope":          {"country": ALLOWED_COUNTRY, "state": ALLOWED_STATE},
    }


@app.get("/data")
def get_seed_data():
    db = SessionLocal()
    try:
        zones = [
            {"id": z.id, "name": z.name, "population": z.population,
             "severity": z.severity, "urgency": z.urgency, "delay": z.delay,
             "accessibility": z.accessibility, "lat": z.lat, "lon": z.lon,
             "country": z.country, "state": z.state}
            for z in db.query(ZoneDB)
                       .filter(ZoneDB.country == ALLOWED_COUNTRY, ZoneDB.state == ALLOWED_STATE)
                       .all()
        ]
        depots = [
            {"id": d.id, "name": d.name, "lat": d.lat, "lon": d.lon,
             "food": d.food, "water": d.water, "medicine": d.medicine,
             "country": d.country, "state": d.state}
            for d in db.query(DepotDB)
                       .filter(DepotDB.country == ALLOWED_COUNTRY, DepotDB.state == ALLOWED_STATE)
                       .all()
        ]
        roads = [
            {"from_zone": r.from_zone, "to_zone": r.to_zone,
             "distance": r.distance, "risk": r.risk, "status": r.status}
            for r in db.query(RoadDB).all()
        ]
        res       = db.query(ResourceDB).order_by(ResourceDB.id.desc()).first()
        resources = {"food": res.food, "water": res.water, "medicine": res.medicine} if res else None
    finally:
        db.close()
    return {"zones": zones, "depots": depots, "roads": roads, "resources": resources}


@app.get("/logs")
def get_logs():
    db = SessionLocal()
    try:
        logs = db.query(LogDB).order_by(LogDB.created_at.desc()).limit(10).all()
        result = [
            {"id": l.id, "created_at": str(l.created_at),
             "ai_suggestion": l.ai_suggestion,
             "alerts": json.loads(l.alerts_json or "[]")}
            for l in logs
        ]
    finally:
        db.close()
    return result


@app.get("/health")
def health():
    return {"status": "ok", "scope": f"{ALLOWED_STATE}, {ALLOWED_COUNTRY}"}