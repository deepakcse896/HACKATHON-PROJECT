AI Disaster Supply Optimizer (AIDSO)

AI Disaster Supply Optimizer (AIDSO) is a full-stack web application that simulates disaster relief supply distribution using optimization algorithms and AI-based analysis. The system helps allocate food, water, and medicine efficiently across affected zones while considering severity, accessibility, and routing constraints.

---

🚀 Features

- Demand estimation based on population and severity
- Priority-based resource allocation
- Minimum survival constraints (water & food)
- Route optimization using Dijkstra algorithm
- Road risk and blockage handling
- Multi-depot supply distribution
- AI-generated insights (risk alerts & suggestions)
- Interactive dashboard with map visualization
- Real-time simulation with dynamic inputs

---

🧱 Tech Stack

Frontend:

- HTML, Tailwind CSS (CDN)
- Leaflet.js with OpenStreetMap
- Vanilla JavaScript

Backend:

- FastAPI (Python)
- SQLAlchemy

Database:

- MySQL

AI:

- Anthropic Claude API (optional)

---

📁 Project Structure

AI-Disaster-Optimizer/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── routes.py
│   │   ├── models.py
│   │   ├── schemas.py
│   │   ├── services/
│   │   │   ├── optimizer.py
│   │   │   ├── routing.py
│   │   │   └── ai.py
│   │   ├── db.py
│   │   └── utils.py
│   ├── requirements.txt
│   └── .env
│
├── frontend/
│   ├── index.html
│   └── app.js
│
├── database/
│   └── setup.sql
│
├── README.md
└── .gitignore

---

⚙️ Setup Instructions

1. Database Setup (MySQL)

Run the SQL script:

mysql -u root -p < database/setup.sql

---

2. Backend Setup

cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

Create ".env" file:

DATABASE_URL=mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/disaster_optimizer
ANTHROPIC_API_KEY=your_api_key (optional)

Run the server:

uvicorn app.main:app --reload --port 8000

Test:

- http://localhost:8000/health
- http://localhost:8000/data

---

3. Frontend Setup

cd frontend
python -m http.server 3000

Open browser:

http://localhost:3000

---

📊 Core Algorithms

Priority Calculation

need = population × severity
priority = (need × urgency × (1 + delay)) / accessibility

Demand Estimation

water = population × severity × 3
food = population × severity × 2
medicine = population × severity × 0.2

Allocation Logic

water_min = 2 × population
food_min = 1 × population

remaining = total_resources − Σ(minimum allocation)

ratio = priority / total_priority
allocation = min + (ratio × remaining)

Routing

- Graph-based network
- Edge cost = distance × risk
- Algorithm: Dijkstra
- Avoid blocked roads
- Detect unreachable zones

---

🚨 Alerts Generated

- Resource shortage (allocation < demand)
- Unreachable zones
- Low depot stock
- Delivery delay risks
- Resource exhaustion prediction

---

🤖 AI Insights

The system generates:

- Allocation reasoning
- Risk analysis
- Operational suggestions

Example:

- “Zone 3 will face water shortage in 4 hours”
- “Route blocked, rerouting required”

---

📡 API Endpoints

POST /optimize

Returns:

- Priority order
- Allocation per zone
- Route recommendations
- Alerts
- AI suggestions

GET /data

Returns seed dataset

GET /logs

Returns recent optimization logs

---

🎮 Simulation

- Supports multiple disaster scenarios
- Uses synthetic dataset (zones, depots, roads)
- Includes “Simulate Disaster” functionality
- Demonstrates real-time decision making

---

⚠️ Notes

- AI features require API key
- Works fully without AI (mock mode)
- Free-tier hosting supported (Render, Netlify, etc.)

---

🎯 Goal

This project demonstrates how AI and optimization algorithms can assist disaster response teams in making faster and smarter decisions for resource distribution.

---

🚀 Future Improvements

- Real-time data integration (IoT, APIs)
- Live vehicle tracking
- Advanced ML prediction models
- Multi-agent coordination
- Mobile app version

---