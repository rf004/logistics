
# 🚜 Agriculture Logistics Optimization System

An intelligent agricultural logistics platform designed to optimize the transportation of perishable agricultural produce from farms to warehouses.

The system combines **algorithmic route optimization, capacity-aware resource allocation, data engineering, machine learning and Generative AI** to support better logistics planning and decision-making.

The existing logistics engine uses urgency-based farm prioritization, warehouse and truck feasibility checks, Dijkstra's shortest-path algorithm, and greedy multi-farm route optimization.

The planned enhancement introduces a Python-based analytics and AI layer while preserving the existing Node.js backend, React frontend, MongoDB database, and core optimization algorithms.

---

## 📌 Problem Statement

Agricultural supply chains face several challenges:

- Perishable produce must be transported before its shelf life expires.
- Farms need to be prioritized according to produce urgency.
- Trucks must be selected according to capacity and transportation requirements.
- Warehouses must have sufficient storage capacity and suitable storage conditions.
- Road networks must satisfy vehicle-specific constraints.
- Multiple farm pickups must be planned efficiently.
- Historical agricultural data can be used to improve future logistics decisions.

Traditional logistics planning often relies on manual decisions and static information.

This project aims to address these challenges through an integrated platform combining algorithmic optimization, data processing, predictive analytics and AI-assisted decision support.

---

# 🎯 Project Objectives

1. Optimize agricultural produce transportation from farms to warehouses.
2. Prioritize farms based on produce urgency and remaining shelf life.
3. Allocate suitable trucks and warehouses.
4. Identify feasible roads according to vehicle constraints.
5. Generate optimized multi-farm pickup routes.
6. Process and analyze agricultural datasets using ETL pipelines.
7. Predict produce spoilage risk using machine learning.
8. Forecast agricultural demand using historical data.
9. Provide AI-powered explanations and logistics insights.
10. Deploy the application using cloud infrastructure.

---

# ✨ Key Features

## 1. Existing Logistics Optimization Engine

### 🌾 Farm Management

Manage agricultural farm information, including:

- Farm name and location
- Product name and category
- Produce quantity
- Harvest time
- Shelf life
- Storage requirements

Farm information is used by the logistics engine to calculate urgency and determine transportation requirements.

### ⏱️ Produce Urgency Calculation

The system calculates transportation urgency using:

- Harvest time
- Total shelf life
- Remaining shelf life
- Remaining shelf-life percentage

The urgency score is calculated approximately as:

```text
Urgency Score = 100 - Remaining Shelf Life Percentage
```

The score is clamped between `0` and `100`.

Urgency levels:

```text
Remaining Shelf Life <= 20%  → CRITICAL
Remaining Shelf Life <= 40%  → HIGH
Remaining Shelf Life <= 70%  → MEDIUM
Remaining Shelf Life > 70%   → LOW
```

Expired produce receives the maximum urgency score.

### 🥇 Priority Queue-Based Farm Prioritization

Farms are prioritized using:

1. Urgency score (descending)
2. Produce quantity (descending)
3. Harvest time (ascending)

This ensures highly time-sensitive produce receives priority during transportation planning.

### 🚚 Truck Management and Assignment

The system tracks:

- Truck capacity
- Current load
- Remaining capacity
- Vehicle dimensions
- Maximum weight
- Refrigeration compatibility
- Assigned farms

The truck assignment service uses a best-fit style heuristic to select a feasible truck that minimizes unused capacity after assignment.

### 🏭 Warehouse Management

Warehouse feasibility is determined using:

- Available storage capacity
- Produce compatibility
- Storage requirements

Farms without a suitable warehouse are excluded from the current transportation planning cycle.

### 🛣️ Road Network and Feasibility

Road feasibility is determined using:

- Road availability
- Road closure status
- Vehicle restrictions
- Maximum weight
- Maximum width
- Maximum height

Only feasible roads are included in the corresponding truck-specific graph.

### 📍 Shortest Path Finding — Dijkstra's Algorithm

The system represents the road network using an adjacency-list graph.

Each edge stores:

- Destination node
- Distance
- Road ID

Dijkstra's algorithm is used to calculate shortest paths between locations.

The implementation uses a min-priority queue and supports:

- Shortest-distance calculation
- Path reconstruction
- Road ID reconstruction
- Unreachable destination handling
- Invalid edge-distance validation

### 🧠 Greedy Multi-Farm Route Optimization

Finding the shortest path between two locations is not sufficient when a truck must collect produce from multiple farms.

The route optimization engine considers:

1. Truck capacity
2. Produce urgency
3. Road reachability
4. Shortest-path distance

The algorithm selects the highest-urgency feasible farm and uses distance as a tie-breaker when urgency scores are sufficiently close.

It continuously updates the truck's remaining capacity and constructs a pickup sequence.

**Note:** This is a greedy optimization heuristic, not a guarantee of a globally optimal Vehicle Routing Problem (VRP) solution.

### 📦 Transport Plan Management

The system generates persistent transport plans containing:

- Truck information
- Warehouse information
- Assigned farms
- Pickup sequence
- Total load
- Route legs
- Total distance
- Plan status

Transport plan lifecycle:

```text
PLANNED
   |
   |----> CANCELLED
   |
   v
IN_PROGRESS
   |
   |----> CANCELLED
   |
   v
COMPLETED
```

Invalid state transitions are rejected.

---

# 🚀 Planned Enhancements: Data Engineering, ML and GenAI

The following modules extend the existing application without replacing its current functionality.

## 2. Data Engineering and ETL Pipeline

A dedicated data management module will allow agricultural datasets to be imported, cleaned, transformed and stored.

### ETL Workflow

```text
       Agricultural Dataset
                |
                v
          Data Extraction
                |
                v
       Data Quality Validation
                |
                v
         Data Cleaning
                |
                v
       Data Transformation
                |
                v
        Data Normalization
                |
                v
          Deduplication
                |
                v
       Processed Dataset
                |
                v
            MongoDB
                |
                v
      ML Training / Analytics
```

### Planned ETL Capabilities

- Import CSV agricultural datasets.
- Validate required columns and data types.
- Handle missing and invalid values.
- Remove duplicate records.
- Normalize data formats.
- Transform raw data into structured datasets.
- Generate data quality reports.
- Store processed records in MongoDB.

### Technologies

- Python
- Pandas
- NumPy
- PySpark (for distributed processing demonstrations)
- FastAPI
- MongoDB

---

## 3. Machine Learning Implementation

Machine learning will introduce predictive capabilities into the existing logistics application.

Models will be developed using agricultural and logistics data, evaluated using appropriate metrics, and exposed through Python APIs.

### A. Produce Spoilage Risk Prediction

**Objective:** Predict the risk of agricultural produce becoming spoiled during storage or transportation.

Potential input features:

- Crop type
- Harvest age
- Temperature
- Humidity
- Storage conditions
- Transportation duration
- Produce category

Expected output:

```json
{
  "spoilageRisk": "HIGH",
  "riskScore": 0.87,
  "recommendation": "Prioritize transportation"
}
```

Possible model approaches:

- Logistic Regression
- Decision Tree
- Random Forest
- Gradient Boosting

The final model will be selected based on evaluation results.

**Integration with the existing system:**

The spoilage-risk output can become an additional signal in the existing farm prioritization workflow.

The original urgency calculation and Priority Queue will remain intact.

### B. Agricultural Demand Forecasting

**Objective:** Forecast future demand for agricultural produce using historical production and demand data.

Potential input features:

- Crop type
- Historical demand
- Historical production
- Season
- Month
- Geographic location
- Historical price data, where available

Expected output:

```json
{
  "crop": "Tomato",
  "forecastPeriod": "Next 30 Days",
  "predictedDemand": 12500,
  "unit": "kg"
}
```

Possible approaches:

- Linear Regression
- Random Forest Regressor
- Time-series forecasting methods

Evaluation will use suitable regression metrics such as MAE, RMSE and R² where applicable.

### C. Additional ML Experiment

An additional model will be selected depending on data availability:

- Delivery delay risk prediction, or
- Clustering agricultural produce and warehouse patterns.

The selected experiment will include data preprocessing, model training, evaluation and API integration.

### ML Development Workflow

```text
       Historical Dataset
                |
                v
        Data Preprocessing
                |
                v
        Feature Engineering
                |
                v
          Model Training
                |
                v
           Evaluation
                |
                v
          Model Selection
                |
                v
         Model Persistence
                |
                v
        FastAPI Prediction API
                |
                v
       Existing React Application
```

**Important:** Predictions will be generated using trained models, not hardcoded sample responses.

---

## 4. Generative AI Integration

A Generative AI assistant will be added to help users understand logistics operations and retrieve meaningful insights from application data.

The assistant will use controlled backend APIs and relevant database context rather than unrestricted direct database access.

### A. AI Logistics Assistant

Users will be able to ask questions in natural language.

Example questions:

- Which farms require immediate transportation?
- Which trucks are currently available?
- Which warehouses have sufficient capacity?
- Show farms with critical produce urgency.
- Which transportation plans are currently in progress?

The assistant will retrieve relevant information using authorized application APIs.

### B. Route and Transport Plan Explanation

The assistant will explain existing algorithmic decisions.

Example:

```text
Why was Farm A prioritized over Farm B?

Explanation:
Farm A has a higher urgency score and a
lower remaining shelf-life percentage.

Therefore, it received higher priority
during the transportation planning process.
```

It can also explain:

- Truck assignment decisions
- Warehouse selection
- Road feasibility
- Dijkstra shortest-path results
- Multi-farm pickup order

The AI assistant explains the decisions made by the existing optimization engine; it does not replace those algorithms.

### C. AI-Generated Operational Reports

Generate summaries based on actual application data, such as:

- Daily logistics summaries
- Critical produce reports
- Truck utilization summaries
- Warehouse capacity reports
- Transportation plan summaries

### Planned GenAI Architecture

```text
         React Frontend
                |
                v
       Node.js / Express API
                |
                v
       AI Assistant Service
                |
                v
        LLM API Integration
                |
                v
       Controlled Tool / API Calls
                |
                v
     Existing Logistics Application
                |
                v
             MongoDB
```

### Technologies

- Python / Node.js integration
- FastAPI
- Gemini API or another approved LLM API
- Prompt engineering
- Structured API responses
- Context-aware retrieval

---

# 🏗️ Overall System Architecture

The enhanced architecture will preserve the existing MERN application and introduce a separate Python service.

```text
                    REACT FRONTEND
                          |
             +------------+------------+
             |                         |
             v                         v
      NODE.JS / EXPRESS          PYTHON / FASTAPI
       EXISTING BACKEND          AI & DATA SERVICES
             |                         |
             |                +--------+---------+
             |                |        |         |
             v                v        v         v
       LOGISTICS ENGINE       ETL      ML       GENAI
             |                |      MODELS   SERVICES
             |                |        |         |
             +----------------+--------+---------+
                              |
                              v
                           MONGODB
```

### Architecture Responsibilities

| Component | Responsibility |
|---|---|
| React | User interface, dashboards, maps and visualizations |
| Node.js | Existing application APIs and logistics business logic |
| Express.js | REST API and request handling |
| Python | Data processing, analytics and ML services |
| FastAPI | Python service APIs |
| Pandas / NumPy | Data processing and transformation |
| PySpark | Distributed data processing demonstrations |
| Scikit-learn | Machine learning |
| LLM API | Generative AI assistant |
| MongoDB | Application and analytics data storage |

The Node.js backend remains responsible for the core logistics engine. Python services extend its capabilities through APIs.

---

# 🖥️ Frontend Modules

The existing dashboard and operational pages will be retained.

### Existing Modules

- Dashboard
- Farms
- Shipments
- Warehouses
- Trucks
- Roads
- Routes
- Transport Plans
- Transport Plan Details
- Analytics
- Settings

### Planned Additional Modules

**1. Data Management / ETL**

- Upload agricultural datasets
- View import status
- Validate dataset quality
- View cleaning and transformation summaries
- Inspect processed records

**2. AI Logistics Assistant**

- Natural-language chat interface
- Logistics queries
- Route explanations
- Farm-priority explanations
- AI-generated operational reports

Existing analytics pages can also be extended to display ML predictions and forecasting results.

---

# 💻 Technology Stack

## Frontend

| Technology | Purpose |
|---|---|
| React.js | Frontend framework |
| Tailwind CSS | Styling |
| Axios | API communication |
| React Router | Navigation |
| Recharts | Data visualization |
| Leaflet | Map visualization |
| Lucide React | Icons |

## Backend

| Technology | Purpose |
|---|---|
| Node.js | Existing backend runtime |
| Express.js | Existing REST API |
| Mongoose | MongoDB ODM |
| Python | Data engineering and ML |
| FastAPI | Python REST APIs |
| Pydantic | Request and response validation |

## Data Engineering

| Technology | Purpose |
|---|---|
| Pandas | Data cleaning and transformation |
| NumPy | Numerical processing |
| PySpark | Distributed data processing |

## Machine Learning

| Technology | Purpose |
|---|---|
| Scikit-learn | ML model development |
| Pandas | Dataset preparation |
| NumPy | Feature processing |
| Joblib / Pickle | Model persistence, where appropriate |

## Generative AI

| Technology | Purpose |
|---|---|
| Gemini API or approved LLM API | Natural-language generation |
| FastAPI | AI service endpoints |
| Prompt Engineering | Context-aware responses |
| Backend APIs | Controlled application data access |

## Database

| Technology | Purpose |
|---|---|
| MongoDB Atlas | Cloud database |
| Mongoose | Node.js database integration |
| PyMongo | Python database integration, if required |

## Cloud and Deployment

| Technology | Purpose |
|---|---|
| AWS EC2 | Application hosting |
| AWS S3 | Dataset and artifact storage |
| AWS IAM | Access management |
| AWS CloudWatch | Monitoring and logs |
| Docker | Containerization |
| Git / GitHub | Version control |

---

# 🗄️ Database Design

MongoDB is used as the primary database.

### Existing Collections

- Farms
- Trucks
- Warehouses
- Roads
- Transport Plans

### Planned Additional Collections

- Agricultural Datasets / Import History
- ML Prediction History
- Forecast Results
- AI Interaction History, where persistence is required

The final collection schemas will depend on the implementation requirements.

---

# 🔌 Existing Node.js API Groups

The existing backend exposes the following API groups:

```text
/api/health
/api/farms
/api/trucks
/api/warehouses
/api/roads
/api/urgency
/api/process
/api/transport-plans
```

### Transport Plan APIs

```http
POST   /api/transport-plans
GET    /api/transport-plans
GET    /api/transport-plans/:id
PATCH  /api/transport-plans/:id/status
```

The list endpoint supports filtering by:

```text
status
truckId
warehouseId
```

### Planned Python API Groups

The following are proposed API groups, not existing verified endpoints:

```text
/api/etl
/api/ml/spoilage
/api/ml/demand-forecast
/api/ml/delivery-risk
/api/ai/chat
/api/ai/explain
/api/ai/reports
```

---

# 🧮 Algorithms and Concepts

| Algorithm / Concept | Application |
|---|---|
| Priority Queue | Farm prioritization |
| Greedy Algorithm | Multi-farm pickup selection |
| Dijkstra's Algorithm | Shortest-path calculation |
| Graph / Adjacency List | Road network representation |
| Min-Heap | Efficient priority processing |
| Hash Map | Fast entity lookup |
| Set | Duplicate detection |
| Best-Fit Heuristic | Truck assignment |
| State Machine | Transport-plan lifecycle |
| Classification | Spoilage risk prediction |
| Regression / Forecasting | Demand prediction |
| Clustering | Additional ML experiment, if selected |
| ETL | Agricultural data processing |

---

# 📁 Current Project Structure

The existing repository currently contains the following top-level structure:

```text
Agriculture-Logistics/
|
├── Backend/
|   ├── config/
|   ├── controllers/
|   ├── middlewares/
|   ├── models/
|   ├── repositories/
|   ├── routes/
|   ├── services/
|   ├── utils/
|   ├── validators/
|   ├── index.js
|   └── package.json
|
├── Frontend/
|   ├── public/
|   ├── src/
|   └── package.json
|
└── README.md
```

### Planned Extension Structure

The following illustrates the intended addition of Python services. Exact directories and filenames may change as implementation progresses.

```text
Agriculture-Logistics/
|
├── Backend/
|   └── ... existing Node.js application
|
├── Frontend/
|   └── ... existing React application
|
├── PythonServices/
|   |
|   ├── app/
|   |   ├── main.py
|   |   ├── api/
|   |   ├── schemas/
|   |   └── services/
|   |
|   ├── etl/
|   |   ├── extraction.py
|   |   ├── cleaning.py
|   |   └── transformation.py
|   |
|   ├── ml/
|   |   ├── spoilage_prediction/
|   |   ├── demand_forecasting/
|   |   └── delivery_risk/
|   |
|   ├── genai/
|   |   ├── assistant.py
|   |   ├── prompts.py
|   |   └── tools.py
|   |
|   ├── datasets/
|   ├── artifacts/
|   ├── requirements.txt
|   └── Dockerfile
|
└── README.md
```

---

# ⚙️ Getting Started

## Prerequisites

- Node.js and npm
- MongoDB or MongoDB Atlas
- Git

Python and the Python service dependencies will be required when the enhancement modules are implemented.

## 1. Clone the Repository

```bash
git clone https://github.com/Aditya2584/Agriculture-Logistics.git

cd Agriculture-Logistics
```

## 2. Run the Backend

```bash
cd Backend

npm install
```

Create a `.env` file using `.env.example` as a reference.

Example configuration:

```env
MONGODB_URI=your_mongodb_connection_string
PORT=5000
```

Start the development server:

```bash
npm run dev
```

The backend defaults to port `5000` when no `PORT` variable is provided.

## 3. Run the Frontend

Open another terminal:

```bash
cd Frontend

npm install

npm run dev
```

Vite will display the local frontend URL in the terminal.

## 4. Python Services

The Python environment and FastAPI service will be added as part of the planned enhancement.

A proposed setup is:

```bash
cd PythonServices

python -m venv venv
```

Activate the environment:

Windows:

```bash
venv\Scripts\activate
```

Linux / macOS:

```bash
source venv/bin/activate
```

Install dependencies after the Python service and its `requirements.txt` are available:

```bash
pip install -r requirements.txt
```

Run the service once `app/main.py` is implemented:

```bash
uvicorn app.main:app --reload --port 8000
```

---

# 🔬 Example Existing Logistics Processing Flow

Suppose the system receives the following farms:

```text
Farm A
Quantity: 300 kg
Urgency: 90

Farm B
Quantity: 200 kg
Urgency: 70

Farm C
Quantity: 150 kg
Urgency: 88
```

Available truck:

```text
Capacity: 600 kg
Current Load: 0 kg
```

Farm priority:

```text
Farm A → Urgency 90
Farm C → Urgency 88
Farm B → Urgency 70
```

The total produce quantity is:

```text
300 + 150 + 200 = 650 kg
```

Since this exceeds the truck's capacity, all three farms cannot be assigned to the same truck.

The system identifies a feasible subset, evaluates road reachability and generates a route to the selected warehouse.

---

# 🧪 Testing and Quality

Testing will cover both existing functionality and newly introduced services.

### Existing Logistics Engine

- Urgency calculation
- Priority Queue ordering
- Truck capacity validation
- Warehouse feasibility
- Road feasibility
- Dijkstra shortest-path calculation
- Multi-farm route optimization
- Transport plan validation
- Transport-plan state transitions

### Planned Data and AI Services

- ETL validation and cleaning
- Missing-value handling
- Duplicate detection
- ML training and evaluation
- Prediction API validation
- GenAI response grounding
- API integration testing
- Error handling

### Documentation

- API documentation
- Setup instructions
- Architecture diagrams
- ML model evaluation reports
- ETL workflow documentation
- Deployment instructions

---

# 🔐 Security and Reliability Considerations

The enhanced application will follow these principles:

- Store credentials in environment variables.
- Never commit API keys or database credentials.
- Validate uploaded datasets.
- Validate incoming API requests.
- Restrict AI assistant operations to authorized backend APIs.
- Avoid exposing unrestricted database operations to the LLM.
- Handle invalid model inputs gracefully.
- Add appropriate access controls to cloud resources.
- Log service failures and important operational events.

---

# ☁️ Planned AWS Deployment

The deployment architecture is intended to use AWS services.

| Service | Planned Usage |
|---|---|
| EC2 | Host application services |
| S3 | Store datasets and ML artifacts |
| IAM | Manage permissions |
| CloudWatch | Logs and monitoring |
| Docker | Package services |
| MongoDB Atlas | Managed application database |

Proposed deployment flow:

```text
           User
            |
            v
       React Frontend
            |
            v
       AWS EC2 Server
            |
       +----+------+
       |           |
       v           v
  Node.js API   Python API
       |           |
       +-----+-----+
             |
             v
         MongoDB Atlas

       AWS S3
       |
       +-- Uploaded Datasets
       +-- Processed Data
       +-- Model Artifacts

       CloudWatch
       |
       +-- Application Logs
       +-- Service Monitoring
```

AWS deployment and cloud integrations will be added as part of the enhancement.

---

# 🔮 Future Scope

Potential future improvements include:

- Real-time truck tracking
- GPS integration
- Weather-aware logistics planning
- Traffic-aware routing
- Time-window constraints
- Advanced Vehicle Routing Problem solvers
- Cold-chain monitoring
- Warehouse demand and capacity forecasting
- Predictive maintenance
- Role-based access control
- Redis caching
- Background task processing
- CI/CD automation

---

# 👨‍💻 Author

**Aditya Kumar Singh**

GitHub: [Aditya2584](https://github.com/Aditya2584)

Repository: [Agriculture Logistics Optimization System](https://github.com/Aditya2584/Agriculture-Logistics)

---

# 📄 License

This project is developed for educational and development purposes.
