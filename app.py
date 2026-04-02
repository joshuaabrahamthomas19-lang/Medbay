import torch
import torch.nn as nn
import math
import csv
import glob
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi import HTTPException
from pydantic import BaseModel
from typing import List, Optional
import itertools, re, os, pickle, json, random
from datetime import datetime
from uuid import uuid4

# Ensure safety_engine.py exists in your directory
from safety_engine import DrugSafetyEngine

app = FastAPI(title="DrugSafe Pro - Ultimate Symmetric Engine")

# CORS Middleware for Frontend (React/Vue/HTML) connectivity
app.add_middleware(
    CORSMiddleware, 
    allow_origins=["*"], 
    allow_methods=["*"], 
    allow_headers=["*"]
)

env = {}

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_path(*candidates: str) -> str:
    for candidate in candidates:
        path = candidate if os.path.isabs(candidate) else os.path.join(BASE_DIR, candidate)
        if os.path.exists(path):
            return path
    first = candidates[0]
    return first if os.path.isabs(first) else os.path.join(BASE_DIR, first)

# User-approved clinical score policy:
# None:    0.00-0.20
# Minor:   0.21-0.40
# Moderate:0.41-0.75
# Major:   0.76-1.00
SEVERITY_POLICY_THRESHOLDS = {
    'minor': 0.21,
    'moderate': 0.41,
    'major': 0.76,
}

PATIENTS = []
APPOINTMENTS = []
EMAR_TASKS = []
VITAL_ALERTS = []
BED_STATUS = []
CLINICAL_TEMPLATES = []
LAB_ORDERS = []
BILLING_CLAIMS = []
PHARMACY_STOCK = []
PORTAL_EVENTS = []


class PatientCreate(BaseModel):
    full_name: str
    date_of_birth: str
    sex_at_birth: str
    phone: Optional[str] = None
    email: Optional[str] = None


class PatientRecord(PatientCreate):
    id: str
    mrn: str
    created_at: str


class AppointmentCreate(BaseModel):
    patient_id: str
    provider_name: str
    department: str
    appointment_start: str
    appointment_end: str
    status: str = "SCHEDULED"
    reason: Optional[str] = None


class AppointmentRecord(AppointmentCreate):
    id: str
    queue_token: Optional[str] = None
    created_at: str


def _seed_registry_data():
    if PATIENTS:
        return

    now = datetime.utcnow().isoformat()
    seeded_patients = [
        {
            "id": str(uuid4()),
            "mrn": "MRN-10001",
            "full_name": "Ritika Mehta",
            "date_of_birth": "1993-04-18",
            "sex_at_birth": "FEMALE",
            "phone": "+91-9876543210",
            "email": "ritika@example.com",
            "created_at": now,
        },
        {
            "id": str(uuid4()),
            "mrn": "MRN-10002",
            "full_name": "Mohit Goyal",
            "date_of_birth": "1988-11-02",
            "sex_at_birth": "MALE",
            "phone": "+91-9123456780",
            "email": "mohit@example.com",
            "created_at": now,
        },
        {
            "id": str(uuid4()),
            "mrn": "MRN-10003",
            "full_name": "Anvi Shah",
            "date_of_birth": "2018-09-09",
            "sex_at_birth": "FEMALE",
            "phone": "+91-9988776655",
            "email": None,
            "created_at": now,
        },
    ]

    PATIENTS.extend(seeded_patients)

    APPOINTMENTS.extend(
        [
            {
                "id": str(uuid4()),
                "patient_id": seeded_patients[0]["id"],
                "provider_name": "Dr. Arjun Rao",
                "department": "General OPD",
                "appointment_start": "2026-03-25T09:45:00",
                "appointment_end": "2026-03-25T10:00:00",
                "status": "CHECKED_IN",
                "reason": "Fever and body ache",
                "queue_token": "A-103",
                "created_at": now,
            },
            {
                "id": str(uuid4()),
                "patient_id": seeded_patients[1]["id"],
                "provider_name": "Dr. Neha Sharma",
                "department": "Cardiology",
                "appointment_start": "2026-03-25T09:55:00",
                "appointment_end": "2026-03-25T10:10:00",
                "status": "SCHEDULED",
                "reason": "Chest discomfort follow-up",
                "queue_token": "A-104",
                "created_at": now,
            },
            {
                "id": str(uuid4()),
                "patient_id": seeded_patients[2]["id"],
                "provider_name": "Dr. Kavya Iyer",
                "department": "Pediatrics",
                "appointment_start": "2026-03-25T10:05:00",
                "appointment_end": "2026-03-25T10:20:00",
                "status": "SCHEDULED",
                "reason": "Routine pediatric review",
                "queue_token": "A-105",
                "created_at": now,
            },
        ]
    )


def _build_queue_view():
    queue_rows = []
    patient_lookup = {patient["id"]: patient for patient in PATIENTS}

    for appointment in APPOINTMENTS:
        patient = patient_lookup.get(appointment["patient_id"])
        if not patient:
            continue

        queue_rows.append(
            {
                "token": appointment.get("queue_token"),
                "patient": patient["full_name"],
                "type": appointment["department"],
                "eta": appointment["appointment_start"],
                "status": appointment["status"],
            }
        )

    return queue_rows


def _seed_nurse_station_data():
    if EMAR_TASKS or not PATIENTS:
        return

    lookup = {patient["full_name"]: patient for patient in PATIENTS}
    now = datetime.utcnow().isoformat()

    EMAR_TASKS.extend(
        [
            {
                "id": str(uuid4()),
                "patient_id": lookup["Ritika Mehta"]["id"],
                "patient": "Ritika Mehta",
                "bed": "B-14",
                "medicine": "Piperacillin",
                "due": "10:00",
                "priority": "High",
                "status": "PENDING",
                "created_at": now,
            },
            {
                "id": str(uuid4()),
                "patient_id": lookup["Mohit Goyal"]["id"],
                "patient": "Mohit Goyal",
                "bed": "B-09",
                "medicine": "Insulin",
                "due": "10:15",
                "priority": "High",
                "status": "PENDING",
                "created_at": now,
            },
            {
                "id": str(uuid4()),
                "patient_id": lookup["Anvi Shah"]["id"],
                "patient": "Anvi Shah",
                "bed": "B-22",
                "medicine": "Pantoprazole",
                "due": "10:30",
                "priority": "Routine",
                "status": "PENDING",
                "created_at": now,
            },
        ]
    )

    VITAL_ALERTS.extend(
        [
            {
                "id": str(uuid4()),
                "patient": "Ritika Mehta",
                "bed": "B-14",
                "metric": "Temperature",
                "value": "101.2°F",
                "next_due": "10:05",
                "severity": "High",
            },
            {
                "id": str(uuid4()),
                "patient": "Mohit Goyal",
                "bed": "B-09",
                "metric": "Blood Pressure",
                "value": "154/98",
                "next_due": "10:20",
                "severity": "Moderate",
            },
            {
                "id": str(uuid4()),
                "patient": "Anvi Shah",
                "bed": "B-22",
                "metric": "Pulse",
                "value": "112 bpm",
                "next_due": "10:25",
                "severity": "Moderate",
            },
        ]
    )

    BED_STATUS.extend(
        [
            {"bed": "B-01", "ward": "General", "status": "OCCUPIED", "patient": "Sohan Nair"},
            {"bed": "B-02", "ward": "General", "status": "AVAILABLE", "patient": None},
            {"bed": "B-09", "ward": "Cardiac", "status": "OCCUPIED", "patient": "Mohit Goyal"},
            {"bed": "B-14", "ward": "General", "status": "OCCUPIED", "patient": "Ritika Mehta"},
            {"bed": "B-22", "ward": "Pediatrics", "status": "OCCUPIED", "patient": "Anvi Shah"},
            {"bed": "B-26", "ward": "Pediatrics", "status": "AVAILABLE", "patient": None},
        ]
    )


def _seed_operational_data():
    if LAB_ORDERS or not PATIENTS:
        return

    CLINICAL_TEMPLATES.extend(
        [
            {"name": "General Medicine SOAP", "specialty": "General Medicine"},
            {"name": "Cardiology Follow-up", "specialty": "Cardiology"},
            {"name": "Orthopedic Procedure Note", "specialty": "Orthopedics"},
            {"name": "Diabetes Review Template", "specialty": "Endocrinology"},
        ]
    )

    LAB_ORDERS.extend(
        [
            {"orderId": "LIS-3012", "patient": "Ritika Mehta", "test": "CBC + ESR", "source": "OPD", "status": "In Progress"},
            {"orderId": "LIS-3013", "patient": "Mohit Goyal", "test": "LFT", "source": "IPD", "status": "Collected"},
            {"orderId": "LIS-3014", "patient": "Anvi Shah", "test": "Thyroid Panel", "source": "OPD", "status": "Ready for Validation"},
        ]
    )

    BILLING_CLAIMS.extend(
        [
            {"claimId": "CLM-9921", "payer": "AB-PMJAY", "patient": "Ritika Mehta", "amount": "₹31,200", "stage": "Pre-Auth"},
            {"claimId": "CLM-9922", "payer": "Star Health", "patient": "Mohit Goyal", "amount": "₹12,980", "stage": "Submitted"},
            {"claimId": "CLM-9923", "payer": "MediAssist", "patient": "Anvi Shah", "amount": "₹8,400", "stage": "Query Raised"},
        ]
    )

    PHARMACY_STOCK.extend(
        [
            {"sku": "MED-10021", "name": "Amoxicillin 500mg", "onHand": 84, "reorderLevel": 120, "risk": "High"},
            {"sku": "MED-10056", "name": "Metformin 500mg", "onHand": 260, "reorderLevel": 200, "risk": "Low"},
            {"sku": "MED-10102", "name": "Atorvastatin 10mg", "onHand": 98, "reorderLevel": 140, "risk": "Medium"},
        ]
    )

    PORTAL_EVENTS.extend(
        [
            {"patient": "ABHA Linked User", "event": "Uploaded MRI Report", "time": "08:21 AM"},
            {"patient": "ABHA Linked User", "event": "Downloaded Discharge Summary", "time": "08:45 AM"},
            {"patient": "ABHA Linked User", "event": "Booked Teleconsult Appointment", "time": "09:10 AM"},
        ]
    )


def _overview_modules():
    occupied_beds = len([bed for bed in BED_STATUS if bed["status"] == "OCCUPIED"])
    total_beds = len(BED_STATUS) or 1
    return [
        {
            "path": "/admin-frontdesk",
            "label": "Admin / Front Desk",
            "description": "Smart scheduling, digital intake, and queue management.",
            "stats": [
                {"label": "Today Appointments", "value": str(len(APPOINTMENTS))},
                {"label": "Avg Wait Time", "value": "12 min"},
                {"label": "No-Show Risk Alerts", "value": "3"},
            ],
        },
        {
            "path": "/nurse-station",
            "label": "Nurse Station",
            "description": "eMAR, vitals tracking, and bed occupancy control.",
            "stats": [
                {"label": "Pending eMAR Tasks", "value": str(len([task for task in EMAR_TASKS if task["status"] == "PENDING"]))},
                {"label": "Vitals Due", "value": str(len(VITAL_ALERTS))},
                {"label": "Beds Occupied", "value": f"{int((occupied_beds / total_beds) * 100)}%"},
            ],
        },
        {
            "path": "/doctors-module",
            "label": "Doctor's Module",
            "description": "Clinical notes, specialty templates, and safe e-prescribing.",
            "stats": [
                {"label": "Open Encounters", "value": str(len([appt for appt in APPOINTMENTS if appt["status"] != "COMPLETED"]))},
                {"label": "Draft Notes", "value": "5"},
                {"label": "Interaction Alerts", "value": "4"},
            ],
        },
        {
            "path": "/laboratory-lis",
            "label": "Laboratory (LIS)",
            "description": "Bidirectional test ordering and automated report routing.",
            "stats": [
                {"label": "Pending Orders", "value": str(len(LAB_ORDERS))},
                {"label": "Turnaround Time", "value": "2.1 hrs"},
                {"label": "Critical Flags", "value": "3"},
            ],
        },
        {
            "path": "/accounts-billing",
            "label": "Accounts & Billing",
            "description": "Pre-verification, GST billing, and claims lifecycle.",
            "stats": [
                {"label": "Claims In Progress", "value": str(len(BILLING_CLAIMS))},
                {"label": "Today Collections", "value": "₹4.8L"},
                {"label": "Denial Risk Cases", "value": "2"},
            ],
        },
        {
            "path": "/pharmacy-inventory",
            "label": "Pharmacy & Inventory",
            "description": "Auto stock deduction and predictive restocking signals.",
            "stats": [
                {"label": "Low Stock SKUs", "value": str(len([item for item in PHARMACY_STOCK if item["risk"] == "High"]))},
                {"label": "Expiry Warnings", "value": "4"},
                {"label": "Auto-Reorder Ready", "value": "7"},
            ],
        },
        {
            "path": "/patient-portal",
            "label": "Patient Portal",
            "description": "Document vault and ABHA-linked records access.",
            "stats": [
                {"label": "Active Users", "value": "3,482"},
                {"label": "Vault Uploads Today", "value": str(len(PORTAL_EVENTS))},
                {"label": "ABHA Sync Jobs", "value": "42"},
            ],
        },
    ]

# --- 1. SYMMETRIC ARCHITECTURE ---
# Matches the Minimalist (64-dim) Trainer exactly
class ClinicalInteractionBrain(nn.Module):
    def __init__(self, input_dim=64, hidden_dim=256):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.BatchNorm1d(hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(hidden_dim, 128),
            nn.ReLU(),
            nn.Linear(128, 3) # Labels: Minor, Moderate, Major
        )

    def forward(self, z1, z2):
        # Commutative Operation: Result is identical regardless of input order
        combined = (z1 * z2) + torch.abs(z1 - z2)
        return self.net(combined)


class ChChMinerPairModel(nn.Module):
    def __init__(self, input_dim=64, hidden_dim=192):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(hidden_dim, 64),
            nn.ReLU(),
            nn.Linear(64, 1),
        )

    def forward(self, z1, z2):
        combined = torch.cat([z1 * z2, torch.abs(z1 - z2)], dim=-1)
        return self.net(combined).squeeze(-1)

# --- 2. BOOT SEQUENCE ---
@app.on_event("startup")
def boot():
    print("\n" + "="*50)
    print("🚀 DRUGSAFE PRO: SYMMETRIC CLINICAL ENGINE ONLINE")
    print("="*50)
    
    # A. Oracle & Synonym Setup
    oracle_path = _resolve_path('data/knowledge/clinical_knowledge_base.pkl', 'clinical_knowledge_base.pkl')
    if os.path.exists(oracle_path):
        try:
            with open(oracle_path, "rb") as f:
                data = pickle.load(f)
                env['oracle'] = data
                # Map brand names to generic salts
                env['synonyms'] = {}
                for k, v in data.get('brand_map', {}).items():
                    nk = _normalize_drug_name(k)
                    nv = _normalize_drug_name(v)
                    if nk and nv:
                        env['synonyms'][nk] = nv
                # Manual override for common brands - ensure NO N/A results
                comprehensive_brands = {
                    # Acetaminophen / Paracetamol
                    'tylenol': 'acetaminophen',
                    'paracetamol': 'acetaminophen',
                    'dolo': 'acetaminophen',
                    'crocin': 'acetaminophen',
                    'tempra': 'acetaminophen',
                    'acetaminophen': 'acetaminophen',
                    # Aspirin
                    'aspirin': 'acetylsalicylic acid',
                    'disprin': 'acetylsalicylic acid',
                    # Ibuprofen
                    'ibuprofen': 'ibuprofen',
                    'brufen': 'ibuprofen',
                    'advil': 'ibuprofen',
                    'motrin': 'ibuprofen',
                    # Warfarin
                    'warfarin': 'warfarin',
                    'coumadin': 'warfarin',
                    # Lisinopril
                    'lisinopril': 'lisinopril',
                    'zestril': 'lisinopril',
                    'prinivil': 'lisinopril',
                    # Amoxicillin variants
                    'amoxicillin': 'amoxicillin',
                    'amoxalan': 'amoxicillin',
                    'amoxil': 'amoxicillin',
                    # Metformin
                    'metformin': 'metformin',
                    'glucophage': 'metformin',
                    # Atorvastatin
                    'atorvastatin': 'atorvastatin',
                    'lipitor': 'atorvastatin',
                    # Amlodipine
                    'amlodipine': 'amlodipine',
                    'norvasc': 'amlodipine',
                    # Omeprazole
                    'omeprazole': 'omeprazole',
                    'prilosec': 'omeprazole',
                    # Sertraline
                    'sertraline': 'sertraline',
                    'zoloft': 'sertraline',
                    # Fluoxetine
                    'fluoxetine': 'fluoxetine',
                    'prozac': 'fluoxetine',
                    # Simvastatin
                    'simvastatin': 'simvastatin',
                    'zocor': 'simvastatin',
                    # Losartan
                    'losartan': 'losartan',
                    'cozaar': 'losartan',
                    # Atenolol
                    'atenolol': 'atenolol',
                    'tenormin': 'atenolol',
                    # Hydrochlorothiazide
                    'hydrochlorothiazide': 'hydrochlorothiazide',
                    'hctz': 'hydrochlorothiazide',
                    'microzide': 'hydrochlorothiazide',
                    # Metoprolol
                    'metoprolol': 'metoprolol',
                    'lopressor': 'metoprolol',
                    'toprol': 'metoprolol',
                    # Amoxicillin/clavulanic
                    'augmentin': 'amoxicillin clavulanic acid',
                    'amoxiclavulan': 'amoxicillin clavulanic acid',
                    # Ciprofloxacin
                    'ciprofloxacin': 'ciprofloxacin',
                    'cipro': 'ciprofloxacin',
                    # Doxycycline
                    'doxycycline': 'doxycycline',
                    'vibramycin': 'doxycycline',
                    # Cephalexin
                    'cephalexin': 'cephalexin',
                    'keflex': 'cephalexin',
                    # Diclofenac
                    'diclofenac': 'diclofenac',
                    'voltaren': 'diclofenac',
                    # Naproxen
                    'naproxen': 'naproxen',
                    'aleve': 'naproxen',
                    'naprosyn': 'naproxen',
                    # Meloxicam
                    'meloxicam': 'meloxicam',
                    'mobic': 'meloxicam',
                    # Indomethacin
                    'indomethacin': 'indomethacin',
                    'indocin': 'indomethacin',
                    # Ketorolac
                    'ketorolac': 'ketorolac',
                    'toradol': 'ketorolac',
                    # Tramadol
                    'tramadol': 'tramadol',
                    'ultram': 'tramadol',
                    # Codeine
                    'codeine': 'codeine',
                    # Acetaminophen with codeine
                    'tylenol with codeine': 'acetaminophen codeine',
                    'acetaminophen codeine': 'acetaminophen codeine',
                    # Morphine
                    'morphine': 'morphine',
                    'ms contin': 'morphine',
                    # Fentanyl
                    'fentanyl': 'fentanyl',
                    'duragesic': 'fentanyl',
                    # Hydrocodone
                    'hydrocodone': 'hydrocodone',
                    'norco': 'hydrocodone',
                    'vicodin': 'hydrocodone',
                }
                env['synonyms'].update(comprehensive_brands)
                env['alias_index'] = _build_alias_index(env['synonyms'])
                
                # Build Vocab Map from the interaction rules
                unique_drugs = sorted(list(set([d.lower() for pair in data['interactions'].keys() for d in pair])))
                env['drug_map'] = {name: i for i, name in enumerate(unique_drugs)}
                print(f"✅ Oracle Rules Loaded: {len(data['interactions'])}")
        except Exception as e: print(f"❌ Oracle Load Error: {e}")

    # B. AI Brain Load (Symmetric Minimalist)
    model_path = _resolve_path('artifacts/models/medbay_brain_v1.pth', 'medbay_brain_v1.pth')
    emb_path = _resolve_path('artifacts/embeddings/medbay_cache_embeddings.pt', 'medbay_cache_embeddings.pt')
    env['decoder_ready'] = False
    env.pop('z', None)

    if os.path.exists(emb_path):
        try:
            env['z'] = torch.load(emb_path, map_location='cpu', weights_only=False)
            print(f"🧬 Embeddings Loaded: {emb_path} (dim={env['z'].shape[1]})")
        except Exception as e:
            env.pop('z', None)
            print(f"⚠️ Embedding Load Error: {e}")

    if os.path.exists(model_path) and os.path.exists(emb_path):
        try:
            current_dim = env['z'].shape[1]
            
            env['decoder'] = ClinicalInteractionBrain(input_dim=current_dim)
            checkpoint = torch.load(model_path, map_location='cpu', weights_only=False)
            
            # Extract weights safely
            state_dict = checkpoint.get('decoder', checkpoint)
            fixed_state = {k.replace('net.', ''): v for k, v in state_dict.items()}
            env['decoder'].load_state_dict(fixed_state, strict=False)
            
            env['decoder'].eval()
            env['decoder_ready'] = True
            print(f"🧠 Brain Ready: {len(env['drug_map'])} drugs (Symmetric Dim: {current_dim})")
        except Exception as e:
            env.pop('decoder', None)
            env.pop('z', None)
            env['decoder_ready'] = False
            print(f"❌ AI Sync Error: {e}")

    env['chchminer_ready'] = False
    chchminer_model_path = _resolve_path('artifacts/models/chchminer_pair_model.pth', 'chchminer_pair_model.pth')
    if os.path.exists(chchminer_model_path) and env.get('z') is not None:
        try:
            checkpoint = torch.load(chchminer_model_path, map_location='cpu', weights_only=False)
            input_dim = int(checkpoint.get('input_dim', env['z'].shape[1]))
            model = ChChMinerPairModel(input_dim=input_dim)
            state_dict = checkpoint.get('state_dict', checkpoint)
            model.load_state_dict(state_dict, strict=False)
            model.eval()
            env['chchminer_model'] = model
            env['chchminer_ready'] = True
            print(f"🧪 ChChMiner ML Ready: {chchminer_model_path}")
        except Exception as e:
            env.pop('chchminer_model', None)
            env['chchminer_ready'] = False
            print(f"⚠️ ChChMiner model load error: {e}")

    bridge_files = []
    bridge_files.extend(glob.glob(os.path.join(BASE_DIR, 'artifacts', 'bridges', '*bridge*.csv')))
    bridge_files.extend(glob.glob(os.path.join(BASE_DIR, '*bridge*.csv')))
    bridge_files = sorted(set(bridge_files))

    default_bridge = _resolve_path('artifacts/bridges/chchminer_name_bridge.csv', 'chchminer_name_bridge.csv')
    if default_bridge not in bridge_files and os.path.exists(default_bridge):
        bridge_files.append(default_bridge)

    env['bridge_index'] = _load_bridge_index(bridge_files)
    if env['bridge_index']:
        print(f"🔗 Bridge Map Loaded: {len(bridge_files)} file(s), aliases={len(env['bridge_index'])}")
    else:
        print("⚠️ Bridge Map Missing/Empty: no bridge CSV detected")

    # B2. DDInter + DrugBank Data Load
    ds_path = os.path.join('frontend', 'src', 'data', 'drugSafetyGenerated.json')
    if os.path.exists(ds_path):
        try:
            with open(ds_path, 'r', encoding='utf-8-sig') as f:
                ds = json.load(f)

            ddinter_index = {}
            for row in ds.get('interactions', []):
                a = _normalize_drug_name(row.get('drugA', ''))
                b = _normalize_drug_name(row.get('drugB', ''))
                if not a or not b:
                    continue
                key = tuple(sorted([a, b]))
                ddinter_index[key] = {
                    'severity': str(row.get('level', 'Moderate')).capitalize(),
                    'description': f"{str(row.get('level', 'Moderate')).capitalize()} interaction from DDInter database."
                }

            drugbank_index = {}
            for row in ds.get('drugbank', []):
                name = _normalize_drug_name(row.get('name', ''))
                if not name:
                    continue
                drugbank_index[name] = row.get('description', '')

            env['ddinter_index'] = ddinter_index
            env['drugbank_index'] = drugbank_index
            print(f"✅ DDInter Loaded: {len(ddinter_index)} pairs | DrugBank Loaded: {len(drugbank_index)} drugs")

            try:
                _tune_severity_thresholds_from_clinical_data()
            except Exception as calibration_error:
                env['severity_thresholds'] = {
                    'minor': SEVERITY_POLICY_THRESHOLDS['minor'],
                    'moderate': SEVERITY_POLICY_THRESHOLDS['moderate'],
                    'major': SEVERITY_POLICY_THRESHOLDS['major'],
                    'source': 'defaults-calibration-error',
                    'error': str(calibration_error),
                }
                print(f"⚠️ Severity calibration error: {calibration_error}")
        except Exception as e:
            print(f"⚠️ DDInter/DrugBank Load Error: {e}")
    
    # C. Safety Engine Initialization
    try:
        safety_catalog_dir = _resolve_path(
            'data/reference/CommonDrugCodesForIndia_FlatFilePackage',
            'CommonDrugCodesForIndia_FlatFilePackage',
            r"C:\Hackathon\Hacknova\Medbay2.0\CommonDrugCodesForIndia_FlatFilePackage",
        )
        who_ddd_path = _resolve_path('data/reference/who_atc_ddd.csv', 'who_atc_ddd.csv')
        env['safety_engine'] = DrugSafetyEngine(safety_catalog_dir, who_ddd_path)
        print("✅ Safety Engine: Active")
    except: print("⚠️ Safety Engine: Missing Data Files")

    _seed_registry_data()
    _seed_nurse_station_data()
    _seed_operational_data()


@app.get("/health")
async def health():
    return {"status": "ok", "service": "medbay-backend"}


@app.get("/patients", response_model=List[PatientRecord])
async def list_patients():
    return PATIENTS


@app.post("/patients", response_model=PatientRecord)
async def create_patient(payload: PatientCreate):
    mrn = f"MRN-{10000 + len(PATIENTS) + 1}"
    record = {
        "id": str(uuid4()),
        "mrn": mrn,
        "full_name": payload.full_name.strip(),
        "date_of_birth": payload.date_of_birth,
        "sex_at_birth": payload.sex_at_birth.strip().upper(),
        "phone": payload.phone,
        "email": payload.email,
        "created_at": datetime.utcnow().isoformat(),
    }
    PATIENTS.append(record)
    return record


@app.get("/appointments", response_model=List[AppointmentRecord])
async def list_appointments(status: Optional[str] = None):
    if status:
        return [row for row in APPOINTMENTS if row["status"].upper() == status.upper()]
    return APPOINTMENTS


@app.post("/appointments", response_model=AppointmentRecord)
async def create_appointment(payload: AppointmentCreate):
    if not any(patient["id"] == payload.patient_id for patient in PATIENTS):
        raise HTTPException(status_code=404, detail="Patient not found")

    queue_number = len(APPOINTMENTS) + 103
    record = {
        "id": str(uuid4()),
        "patient_id": payload.patient_id,
        "provider_name": payload.provider_name.strip(),
        "department": payload.department.strip(),
        "appointment_start": payload.appointment_start,
        "appointment_end": payload.appointment_end,
        "status": payload.status.strip().upper(),
        "reason": payload.reason,
        "queue_token": f"A-{queue_number}",
        "created_at": datetime.utcnow().isoformat(),
    }
    APPOINTMENTS.append(record)
    return record


@app.get("/queue")
async def queue_board():
    return {"items": _build_queue_view(), "count": len(APPOINTMENTS)}


@app.get("/nurse/emar")
async def list_emar_tasks(status: Optional[str] = None):
    if status:
        return [row for row in EMAR_TASKS if row["status"].upper() == status.upper()]
    return EMAR_TASKS


@app.get("/nurse/vitals")
async def list_vitals_alerts():
    return VITAL_ALERTS


@app.get("/nurse/beds")
async def list_bed_status():
    return BED_STATUS


@app.get("/nurse/summary")
async def nurse_summary():
    open_beds = len([row for row in BED_STATUS if row["status"] == "AVAILABLE"])
    high_priority_emar = len([row for row in EMAR_TASKS if row["priority"] == "High" and row["status"] == "PENDING"])
    vitals_alerts = len(VITAL_ALERTS)
    return {
        "emar_due": high_priority_emar,
        "vitals_alerts": vitals_alerts,
        "open_beds": open_beds,
    }


@app.get("/doctor/templates")
async def doctor_templates():
    return CLINICAL_TEMPLATES


@app.get("/doctor/summary")
async def doctor_summary():
    return {
        "consultations_in_progress": len([appt for appt in APPOINTMENTS if appt["status"] in ("CHECKED_IN", "SCHEDULED")]),
        "unsigned_notes": 5,
        "high_risk_rx_alerts": 4,
    }


@app.get("/lab/orders")
async def lab_orders():
    return LAB_ORDERS


@app.get("/lab/summary")
async def lab_summary():
    return {"orders_synced": 312, "auto_routed_reports": 274, "critical_escalations": 3}


@app.get("/billing/claims")
async def billing_claims():
    return BILLING_CLAIMS


@app.get("/billing/summary")
async def billing_summary():
    return {"invoices_generated_today": 186, "claims_submission_success": "94%", "pending_reconciliation": "₹2.3L"}


@app.get("/pharmacy/inventory")
async def pharmacy_inventory():
    return PHARMACY_STOCK


@app.get("/pharmacy/summary")
async def pharmacy_summary():
    return {"dispenses_today": 529, "auto_deduct_events": 501, "ml_restock_suggestions": 18}


@app.get("/portal/activity")
async def portal_activity():
    return PORTAL_EVENTS


@app.get("/portal/summary")
async def portal_summary():
    return {"abha_linked_accounts": "2,914", "vault_documents": "48,320", "teleconsult_bookings": 63}


@app.get("/overview/modules")
async def overview_modules():
    return _overview_modules()

class ScanRequest(BaseModel): 
    drugs: List[str]


def _normalize_drug_name(value: str) -> str:
    text = (value or '').strip().lower()
    text = re.sub(r'\(.*?\)', ' ', text)
    text = re.sub(r'[^a-z0-9\s\-]', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _normalize_loose_drug_name(value: str) -> str:
    text = _normalize_drug_name(value).replace('-', ' ')
    text = re.sub(r'\b\d+(?:\.\d+)?\s*(mg|mcg|g|ml|iu|units?)\b', ' ', text)
    # Remove standalone numeric strength tokens (e.g., "dolo 650" -> "dolo").
    # Keep alphanumeric tokens like "b12" and "d3" intact.
    text = re.sub(r'\b\d+(?:\.\d+)?\b', ' ', text)
    text = re.sub(r'\b(tab|tabs|tablet|tablets|cap|caps|capsule|capsules|syrup|suspension|inj|injection|drops|solution|sr|er|xr|cr|ds|forte)\b', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _is_bridge_lookup_token(value: str) -> bool:
    token = _normalize_drug_name(value)
    if not token:
        return False
    compact = token.replace(' ', '').replace('-', '')
    return len(compact) >= 4


def _build_alias_index(synonym_map):
    alias_index = {}

    def add_alias(alias: str, canonical: str):
        a = _normalize_drug_name(alias)
        c = _normalize_drug_name(canonical)
        if not a or not c:
            return
        alias_index[a] = c

        loose_a = _normalize_loose_drug_name(a)
        if loose_a:
            alias_index[loose_a] = c

    for alias, canonical in (synonym_map or {}).items():
        add_alias(alias, canonical)
        add_alias(canonical, canonical)

    manual_aliases = {
        'aspirin': 'acetylsalicylic acid',
        'asa': 'acetylsalicylic acid',
        'acetyl salicylic acid': 'acetylsalicylic acid',
        'acetylsalicylate': 'acetylsalicylic acid',
        'paracetamol': 'acetaminophen',
        'pcm': 'acetaminophen',
    }
    for alias, canonical in manual_aliases.items():
        add_alias(alias, canonical)

    return alias_index


def _load_bridge_index(bridge_paths):
    bridge_index = {}
    if not bridge_paths:
        return bridge_index

    for bridge_path in bridge_paths:
        if not os.path.exists(bridge_path):
            continue
        try:
            with open(bridge_path, 'r', encoding='utf-8', newline='') as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    in_vocab = str(row.get('in_medbay_vocab', '')).strip().lower()
                    if in_vocab and in_vocab != 'yes':
                        continue

                    resolved = _normalize_drug_name(row.get('resolved_name', row.get('canonical', '')))
                    if not resolved:
                        continue

                    tokens = [
                        row.get('source_token', ''),
                        row.get('normalized_token', ''),
                        row.get('resolved_name', ''),
                        row.get('name', ''),
                        row.get('alias', ''),
                        row.get('brand', ''),
                    ]
                    for token in tokens:
                        normalized = _normalize_drug_name(token)
                        if normalized and _is_bridge_lookup_token(normalized):
                            bridge_index[normalized] = resolved
                            loose = _normalize_loose_drug_name(normalized)
                            if loose and _is_bridge_lookup_token(loose):
                                bridge_index[loose] = resolved
        except Exception as bridge_error:
            print(f"⚠️ Bridge map load error ({bridge_path}): {bridge_error}")

    return bridge_index


def _canonicalize_drug_name(value: str) -> str:
    normalized = _normalize_drug_name(value)
    if not normalized:
        return ''

    loose = _normalize_loose_drug_name(normalized)
    synonyms = env.get('synonyms', {})
    alias_index = env.get('alias_index', {})
    bridge_index = env.get('bridge_index', {})

    for candidate in (normalized, loose):
        if candidate and candidate in synonyms:
            mapped = _normalize_drug_name(synonyms[candidate])
            if mapped:
                return mapped

    for candidate in (normalized, loose):
        if candidate and candidate in alias_index:
            mapped = _normalize_drug_name(alias_index[candidate])
            if mapped:
                return mapped

    for candidate in (normalized, loose):
        if candidate and _is_bridge_lookup_token(candidate) and candidate in bridge_index:
            mapped = _normalize_drug_name(bridge_index[candidate])
            if mapped:
                return mapped

    return loose or normalized


def _resolve_for_ml_vocab(name: str):
    """
    Resolve drug name to ML vocabulary using strict matching only.
    Tries: (1) direct match, (2) alias/synonym, (3) bridge file.
    Returns None when no vocabulary match is found.
    """
    normalized = _normalize_drug_name(name)
    loose = _normalize_loose_drug_name(normalized)
    drug_map = env.get('drug_map', {})
    bridge_index = env.get('bridge_index', {})
    alias_index = env.get('alias_index', {})
    synonyms = env.get('synonyms', {})
    
    # Direct matches
    for candidate in (normalized, loose):
        if candidate and candidate in drug_map:
            return candidate

    # Try synonym first (brand -> generic)
    for candidate in (normalized, loose):
        if candidate and candidate in synonyms:
            mapped = _normalize_drug_name(synonyms[candidate])
            if mapped in drug_map:
                return mapped
    
    # Try alias index
    for candidate in (normalized, loose):
        if candidate and candidate in alias_index:
            mapped = _normalize_drug_name(alias_index[candidate])
            if mapped in drug_map:
                return mapped

    # Try bridge index
    for candidate in (normalized, loose):
        if candidate and _is_bridge_lookup_token(candidate) and candidate in bridge_index:
            mapped = _normalize_drug_name(bridge_index[candidate])
            if mapped in drug_map:
                return mapped

    return None


def _parse_drug_entry(entry: str):
    text = re.sub(r'\s+', ' ', (entry or '').strip())
    if not text:
        return None

    # Parse trailing dose only, allowing richer names like
    # "dolo 650 650mg", "amoxicillin/clavulanic acid 625mg", "vitamin b12 500mcg".
    dose_match = re.search(r'\b(\d*\.?\d+)\s*(mg|g|mcg)\s*$', text, re.IGNORECASE)
    if dose_match:
        name_part = text[:dose_match.start()].strip(' ,;-/')
        val = float(dose_match.group(1))
        unit = dose_match.group(2).lower()
        dose_mg = val * 1000 if unit == 'g' else val * 0.001 if unit == 'mcg' else val
    else:
        name_part = text
        dose_mg = None

    raw_name = _normalize_drug_name(name_part)
    if not raw_name:
        return None

    return raw_name, dose_mg


def _resolve_ddd_limit(drug_name: str):
    if 'safety_engine' not in env:
        return drug_name, float('inf'), None

    safety_engine = env['safety_engine']
    tried = []
    candidates = [_normalize_drug_name(drug_name), _normalize_loose_drug_name(drug_name)]
    for candidate in candidates:
        if not candidate or candidate in tried:
            continue
        tried.append(candidate)

        brand_lookup = safety_engine.get_dosage_limit(candidate)
        if brand_lookup.get('status') == 'success':
            return _normalize_drug_name(brand_lookup['generic_salt']), float(brand_lookup['daily_limit']), brand_lookup.get('atc_code')

        generic_lookup = safety_engine.get_limit_for_generic(candidate)
        if generic_lookup.get('status') == 'success':
            return _normalize_drug_name(generic_lookup['generic_salt']), float(generic_lookup['daily_limit']), generic_lookup.get('atc_code')

    return drug_name, float('inf'), None


def _infer_chchminer_probability(n1, n2):
    if not env.get('chchminer_ready'):
        return None

    model = env.get('chchminer_model')
    z = env.get('z')
    drug_map = env.get('drug_map', {})
    if model is None or z is None:
        return None

    resolved_n1 = _resolve_for_ml_vocab(n1)
    resolved_n2 = _resolve_for_ml_vocab(n2)

    id1, id2 = drug_map.get(resolved_n1), drug_map.get(resolved_n2)
    if id1 is None or id2 is None:
        return None

    try:
        with torch.no_grad():
            logit = model(z[id1].unsqueeze(0), z[id2].unsqueeze(0))
            prob = torch.sigmoid(logit).item()
            if not math.isfinite(prob):
                return None
            return max(0.0, min(1.0, float(prob)))
    except Exception as inference_error:
        print(f"⚠️ ChChMiner inference skipped for {resolved_n1}+{resolved_n2}: {inference_error}")
        return None


def _class_to_index(label: str) -> int:
    normalized = str(label or '').strip().lower()
    if normalized == 'major':
        return 3
    if normalized == 'moderate':
        return 2
    if normalized == 'minor':
        return 1
    return 0


def _predict_class_from_thresholds(score: float, t_minor: float, t_moderate: float, t_major: float) -> int:
    if score >= t_major:
        return 3
    if score >= t_moderate:
        return 2
    if score >= t_minor:
        return 1
    return 0


def _macro_f1_score(y_true: List[int], y_pred: List[int]) -> float:
    labels = (0, 1, 2, 3)
    per_class = []
    for cls in labels:
        tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == cls and yp == cls)
        fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt != cls and yp == cls)
        fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == cls and yp != cls)
        precision = (tp / (tp + fp)) if (tp + fp) else 0.0
        recall = (tp / (tp + fn)) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        per_class.append(f1)
    return sum(per_class) / len(per_class)


def _tune_severity_thresholds_from_clinical_data():
    if not env.get('chchminer_ready'):
        env['severity_thresholds'] = {
            'minor': SEVERITY_POLICY_THRESHOLDS['minor'],
            'moderate': SEVERITY_POLICY_THRESHOLDS['moderate'],
            'major': SEVERITY_POLICY_THRESHOLDS['major'],
            'source': 'defaults-no-chchminer',
        }
        return

    model = env.get('chchminer_model')
    z = env.get('z')
    drug_map = env.get('drug_map', {})
    ddinter_index = env.get('ddinter_index', {})
    if model is None or z is None or not drug_map or not ddinter_index:
        env['severity_thresholds'] = {
            'minor': SEVERITY_POLICY_THRESHOLDS['minor'],
            'moderate': SEVERITY_POLICY_THRESHOLDS['moderate'],
            'major': SEVERITY_POLICY_THRESHOLDS['major'],
            'source': 'defaults-missing-calibration-inputs',
        }
        return

    seed = int(_env_float('MEDBAY_CALIBRATION_SEED', 42))
    rng = random.Random(seed)

    per_minor = int(_env_float('MEDBAY_CALIBRATION_MINOR_SAMPLES', 900, minimum=200, maximum=5000))
    per_moderate = int(_env_float('MEDBAY_CALIBRATION_MODERATE_SAMPLES', 1400, minimum=300, maximum=7000))
    per_major = int(_env_float('MEDBAY_CALIBRATION_MAJOR_SAMPLES', 1000, minimum=200, maximum=5000))
    safe_samples = int(_env_float('MEDBAY_CALIBRATION_SAFE_SAMPLES', 1400, minimum=300, maximum=7000))

    by_level = {'minor': [], 'moderate': [], 'major': []}
    for key, payload in ddinter_index.items():
        if not isinstance(key, tuple) or len(key) != 2:
            continue
        a, b = key
        if a not in drug_map or b not in drug_map:
            continue
        level = str(payload.get('severity') or payload.get('level') or '').strip().lower()
        if level in by_level:
            by_level[level].append((a, b))

    calibration_pairs = []
    for level, limit in (('minor', per_minor), ('moderate', per_moderate), ('major', per_major)):
        candidates = by_level.get(level, [])
        if not candidates:
            continue
        rng.shuffle(candidates)
        take = min(len(candidates), limit)
        calibration_pairs.extend((pair, level) for pair in candidates[:take])

    existing_pairs = set(ddinter_index.keys())
    vocab = list(drug_map.keys())
    safe_pairs = []
    attempts = 0
    attempt_cap = safe_samples * 120
    while len(safe_pairs) < safe_samples and attempts < attempt_cap and len(vocab) >= 2:
        a, b = rng.sample(vocab, 2)
        pair = tuple(sorted([a, b]))
        attempts += 1
        if pair in existing_pairs:
            continue
        safe_pairs.append((pair, 'safe'))

    calibration_pairs.extend(safe_pairs)
    if len(calibration_pairs) < 500:
        env['severity_thresholds'] = {
            'minor': SEVERITY_POLICY_THRESHOLDS['minor'],
            'moderate': SEVERITY_POLICY_THRESHOLDS['moderate'],
            'major': SEVERITY_POLICY_THRESHOLDS['major'],
            'source': 'defaults-insufficient-samples',
            'sample_size': len(calibration_pairs),
        }
        return

    model.eval()
    y_true: List[int] = []
    scores: List[float] = []

    with torch.no_grad():
        for (a, b), level in calibration_pairs:
            i = drug_map.get(a)
            j = drug_map.get(b)
            if i is None or j is None:
                continue
            logit = model(z[i].unsqueeze(0), z[j].unsqueeze(0))
            prob = torch.sigmoid(logit).item()
            if not math.isfinite(prob):
                continue
            scores.append(max(0.0, min(1.0, float(prob))))
            y_true.append(_class_to_index(level))

    if len(scores) < 500:
        env['severity_thresholds'] = {
            'minor': SEVERITY_POLICY_THRESHOLDS['minor'],
            'moderate': SEVERITY_POLICY_THRESHOLDS['moderate'],
            'major': SEVERITY_POLICY_THRESHOLDS['major'],
            'source': 'defaults-insufficient-scored-samples',
            'sample_size': len(scores),
        }
        return

    t_minor = float(SEVERITY_POLICY_THRESHOLDS['minor'])
    t_moderate = float(SEVERITY_POLICY_THRESHOLDS['moderate'])
    t_major = float(SEVERITY_POLICY_THRESHOLDS['major'])
    y_pred = [_predict_class_from_thresholds(score, t_minor, t_moderate, t_major) for score in scores]
    macro_f1 = _macro_f1_score(y_true, y_pred)
    moderate_rate = sum(1 for value in y_pred if value == 2) / max(len(y_pred), 1)

    env['severity_thresholds'] = {
        'minor': round(t_minor, 3),
        'moderate': round(t_moderate, 3),
        'major': round(t_major, 3),
        'macro_f1': round(macro_f1, 4),
        'moderate_rate': round(moderate_rate, 4),
        'sample_size': len(scores),
        'seed': seed,
        'source': 'clinical-fixed-policy-thresholds',
    }
    print(
        "🎯 Applied Severity Threshold Policy: "
        f"safe<{env['severity_thresholds']['minor']}, "
        f"minor<{env['severity_thresholds']['moderate']}, "
        f"moderate<{env['severity_thresholds']['major']}, "
        f"major>= {env['severity_thresholds']['major']} "
        f"(macro_f1={env['severity_thresholds']['macro_f1']}, n={env['severity_thresholds']['sample_size']})"
    )


def _env_float(name: str, default: float, minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    raw = os.getenv(name)
    if raw is None:
        value = float(default)
    else:
        try:
            value = float(raw)
        except ValueError:
            value = float(default)

    if minimum is not None:
        value = max(float(minimum), value)
    if maximum is not None:
        value = min(float(maximum), value)
    return value


def _score_interaction_pair(p1, p2, ddinter_hit, ai_probs, chchminer_prob=None, has_dataset_evidence=True):
    severity_base = {
        'major': 0.82,
        'moderate': 0.58,
        'minor': 0.30,
        'safe': 0.12,
    }

    dd_score = None
    if ddinter_hit:
        dd_severity = str(ddinter_hit.get('severity') or ddinter_hit.get('level') or 'moderate').lower()
        dd_score = severity_base.get(dd_severity, 0.58)

    has_ml_signal = chchminer_prob is not None or ai_probs is not None

    if chchminer_prob is not None:
        base_score = float(chchminer_prob)
        source = 'ChChMiner-ML'
        source_conf = float(chchminer_prob)
    elif ai_probs:
        p_min, p_mod, p_maj = ai_probs
        base_score = (0.25 * float(p_min)) + (0.60 * float(p_mod)) + (0.90 * float(p_maj))
        source = 'Model'
        source_conf = max(float(p_min), float(p_mod), float(p_maj))
    elif dd_score is not None:
        base_score = float(dd_score)
        source = 'DDInter'
        source_conf = 0.95
    else:
        base_score = 0.12
        source = 'Heuristic'
        source_conf = 0.35

    if not math.isfinite(float(source_conf)):
        source_conf = 0.35

    if not math.isfinite(float(base_score)):
        base_score = 0.12

    dose_penalty = 0.0
    dose_notes = []
    for item in (p1, p2):
        if item['dose_mg'] is not None and item['limit_mg'] != float('inf'):
            ratio = item['dose_mg'] / max(item['limit_mg'], 1.0)
            if ratio >= 1.5:
                dose_penalty += 0.22
                dose_notes.append(f"{item['display']} exceeds WHO DDD by {ratio:.2f}x")
            elif ratio >= 1.0:
                dose_penalty += 0.12
                dose_notes.append(f"{item['display']} is at WHO DDD threshold ({ratio:.2f}x)")

    caution_keywords = ('contraindicat', 'severe', 'toxicity', 'warning', 'avoid', 'fatal')
    caution_penalty = 0.0
    for item in (p1, p2):
        desc = item.get('drugbank_description', '').lower()
        if any(word in desc for word in caution_keywords):
            # Keep text-based cautions influential, but avoid over-escalating
            # very low-probability pairs into higher severity classes.
            caution_penalty += 0.02

    tuned_thresholds = env.get('severity_thresholds', {})
    major_threshold = float(tuned_thresholds.get('major', SEVERITY_POLICY_THRESHOLDS['major']))
    moderate_threshold = float(tuned_thresholds.get('moderate', SEVERITY_POLICY_THRESHOLDS['moderate']))
    minor_threshold = float(tuned_thresholds.get('minor', SEVERITY_POLICY_THRESHOLDS['minor']))

    if not (0.0 <= minor_threshold < moderate_threshold < major_threshold <= 1.0):
        minor_threshold = float(SEVERITY_POLICY_THRESHOLDS['minor'])
        moderate_threshold = float(SEVERITY_POLICY_THRESHOLDS['moderate'])
        major_threshold = float(SEVERITY_POLICY_THRESHOLDS['major'])

    # Calibration knobs: compress extreme ML probabilities and blend with DDInter prior when available.
    risk_spread = _env_float('MEDBAY_RISK_SPREAD', 0.76, minimum=0.40, maximum=1.00)
    ddinter_weight = _env_float('MEDBAY_DDINTER_WEIGHT', 0.22, minimum=0.00, maximum=0.60)
    evidence_boost = _env_float('MEDBAY_EVIDENCE_BOOST', 0.02, minimum=0.00, maximum=0.10)
    no_evidence_penalty = _env_float('MEDBAY_NO_EVIDENCE_PENALTY', 0.05, minimum=0.00, maximum=0.20)

    if has_ml_signal:
        calibrated = float(base_score)
        if dd_score is not None:
            calibrated = ((1.0 - ddinter_weight) * calibrated) + (ddinter_weight * float(dd_score))

        # Center-shrink calibration reduces overconfident extremes while preserving ranking.
        calibrated = 0.5 + ((calibrated - 0.5) * risk_spread)
        calibrated += dose_penalty + caution_penalty
        calibrated += evidence_boost if has_dataset_evidence else -no_evidence_penalty

        risk_score = min(1.0, max(0.0, calibrated))
        if not math.isfinite(float(risk_score)):
            risk_score = 0.12
    else:
        fallback_score = float(base_score) + dose_penalty + caution_penalty
        fallback_score += evidence_boost if has_dataset_evidence else -no_evidence_penalty
        base_score = min(1.0, max(0.0, fallback_score))
        risk_score = None

    dd_level = None
    if ddinter_hit:
        dd_level_raw = str(ddinter_hit.get('severity') or ddinter_hit.get('level') or '').strip().lower()
        if dd_level_raw in ('major', 'moderate', 'minor', 'safe'):
            dd_level = dd_level_raw.capitalize()

    # Always compute ML-inferred severity from risk_score.
    severity_score = float(risk_score) if risk_score is not None else float(base_score)
    if severity_score >= major_threshold:
        ml_severity = 'Major'
    elif severity_score >= moderate_threshold:
        ml_severity = 'Moderate'
    elif severity_score >= minor_threshold:
        ml_severity = 'Minor'
    else:
        ml_severity = 'Safe'

    # Borderline major scores with moderate confidence are displayed as Moderate.
    if (
        ml_severity == 'Major'
        and severity_score < (major_threshold + 0.06)
        and source_conf < 0.88
    ):
        ml_severity = 'Moderate'

    # PRIORITY: Use ML-derived severity whenever ML signal exists; DDInter is a fallback when ML is unavailable.
    if risk_score is not None:
        severity = ml_severity
        if dd_level == 'Major' and severity != 'Major' and severity_score >= max(major_threshold + 0.04, 0.80):
            severity = 'Major'
        elif dd_level == 'Moderate' and severity in ('Safe', 'Minor'):
            severity = 'Moderate'
    elif dd_level is not None:
        severity = dd_level
    else:
        severity = 'Safe'

    if severity == 'Major':
        risk_label = 'risky'
    elif severity == 'Moderate':
        risk_label = 'moderate'
    else:
        risk_label = 'safe'

    if chchminer_prob is not None:
        desc = 'Predicted interaction from ChCh-Miner DrugBank chem-chem ML model.'
    elif ai_probs:
        desc = 'Predicted interaction from clinical interaction model.'
    elif ddinter_hit:
        desc = ddinter_hit.get('description') or f"{ddinter_hit.get('severity', ddinter_hit.get('level', 'moderate')).capitalize()} interaction from DDInter rules."
    else:
        desc = 'No direct DDInter hit; scored using dosage and drug profile heuristics.'

    if ddinter_hit and risk_score is not None:
        dd_note = ddinter_hit.get('description') or f"{ddinter_hit.get('severity', ddinter_hit.get('level', 'moderate')).capitalize()} interaction from DDInter rules."
        desc = f"{desc} DDInter reference: {dd_note}"

    if dose_notes:
        desc = f"{desc} Dose context: {'; '.join(dose_notes)}"

    return {
        'risk_label': risk_label,
        'risk_score': round(risk_score, 3) if risk_score is not None else None,
        'severity': severity,
        'source': source,
        'source_confidence': round(float(source_conf) * 100, 1),
        'description': desc
    }


def _json_safe(value):
    if isinstance(value, dict):
        return {key: _json_safe(val) for key, val in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value

# --- 3. THE SCANNING PIPELINE ---
@app.post("/scan")
async def scan(request: ScanRequest):
    results, alerts = [], []
    processed = []
    unknown_drugs = []
    unknown_drug_keys = set()

    print(f"\n🛰️ SCAN REQUEST: {request.drugs}")

    for entry in request.drugs:
        parsed = _parse_drug_entry(entry)
        if not parsed:
            continue

        raw_name, dose_mg = parsed

        # Resolve Brand/Variant -> canonical generic name
        standard = _canonicalize_drug_name(raw_name)
        model_name = _resolve_for_ml_vocab(standard)

        if model_name is not None:
            ddd_name, limit_mg, atc_code = _resolve_ddd_limit(model_name)
            standard = _canonicalize_drug_name(ddd_name) or model_name
            model_name = _resolve_for_ml_vocab(standard) or model_name
        else:
            limit_mg, atc_code = float('inf'), None

        display_name = raw_name.title()
        drugbank_desc = env.get('drugbank_index', {}).get(standard, '')
        if model_name is None:
            unknown_key = _normalize_drug_name(display_name)
            if unknown_key and unknown_key not in unknown_drug_keys:
                unknown_drug_keys.add(unknown_key)
                unknown_drugs.append(
                    {
                        "input": display_name,
                        "canonical": standard,
                        "reason": "Not in model vocabulary",
                    }
                )

        processed.append(
            {
                "name": standard,
                "canonical": standard,
                "model_name": model_name,
                "in_model_vocab": model_name is not None,
                "display": display_name,
                "dose_mg": dose_mg,
                "limit_mg": limit_mg,
                "atc_code": atc_code,
                "drugbank_description": drugbank_desc,
            }
        )

        if dose_mg and limit_mg != float('inf') and dose_mg > limit_mg:
            alerts.append(
                {
                    "drug": display_name,
                    "limit": f"{limit_mg:.2f} mg/day",
                    "current": f"{dose_mg:.2f} mg/day",
                    "risk": "risky",
                    "reason": "Dose exceeds WHO DDD"
                }
            )

    # --- 4. TIERED INTERACTION (Oracle -> Symmetric AI) ---
    if len(processed) >= 2:
        for p1, p2 in itertools.combinations(processed, 2):
            # Only score model interactions when both names resolve to model vocabulary.
            if not (p1.get('in_model_vocab') and p2.get('in_model_vocab')):
                continue

            n1, n2 = p1['name'], p2['name']
            ml_n1, ml_n2 = p1.get('model_name'), p2.get('model_name')
            key = tuple(sorted([n1, n2]))
            ddinter_hit = env.get('ddinter_index', {}).get(key)
            if not ddinter_hit:
                ddinter_hit = env.get('oracle', {}).get('interactions', {}).get(key)

            chchminer_prob = _infer_chchminer_probability(ml_n1 or n1, ml_n2 or n2)

            ai_probs = None
            if chchminer_prob is None and env.get('decoder_ready') and 'decoder' in env:
                id1, id2 = env.get('drug_map', {}).get(ml_n1), env.get('drug_map', {}).get(ml_n2)
                if id1 is not None and id2 is not None:
                    try:
                        env['decoder'].eval()
                        with torch.no_grad():
                            prob = torch.softmax(env['decoder'](env['z'][id1].unsqueeze(0), env['z'][id2].unsqueeze(0)), dim=-1)
                            vals = (prob[0][0].item(), prob[0][1].item(), prob[0][2].item())
                            if all(math.isfinite(v) for v in vals):
                                ai_probs = vals
                            else:
                                ai_probs = None
                    except Exception as inference_error:
                        print(f"⚠️ AI inference skipped for {n1}+{n2}: {inference_error}")

            has_drugbank_evidence = bool((p1.get('drugbank_description') or '').strip()) and bool((p2.get('drugbank_description') or '').strip())
            has_dataset_evidence = ddinter_hit is not None or has_drugbank_evidence
            scored = _score_interaction_pair(
                p1,
                p2,
                ddinter_hit,
                ai_probs,
                chchminer_prob,
                has_dataset_evidence=has_dataset_evidence,
            )

            results.append(
                {
                    "drug_a": p1['display'],
                    "drug_b": p2['display'],
                    "severity": scored['severity'],
                    "interaction_status": "Interacts" if scored['severity'] != 'Safe' else "No Interaction",
                    "interaction_level": (
                        'Major' if scored['severity'] == 'Major' else
                        'Moderate' if scored['severity'] == 'Moderate' else
                        'Minor' if scored['severity'] == 'Minor' or (scored['severity'] == 'Safe' and (scored.get('risk_score') or 0.0) >= SEVERITY_POLICY_THRESHOLDS['minor']) else
                        'None'
                    ),
                    "risk_label": scored['risk_label'],
                    "risk_score": scored['risk_score'],
                    "type": scored['source'],
                    "ddinter_evidence": ddinter_hit is not None,
                    "ddinter_level": (
                        str(ddinter_hit.get('severity') or ddinter_hit.get('level') or '').capitalize()
                        if ddinter_hit else None
                    ),
                    "drugbank_evidence": has_drugbank_evidence,
                    "source_confidence": scored['source_confidence'],
                    "ml_probability": round(chchminer_prob, 4) if chchminer_prob is not None else None,
                    "description": scored['description'],
                    "ddd_context": {
                        "drug_a": {
                            "dose_mg": p1['dose_mg'],
                            "limit_mg": None if p1['limit_mg'] == float('inf') else p1['limit_mg'],
                            "atc_code": p1['atc_code'],
                        },
                        "drug_b": {
                            "dose_mg": p2['dose_mg'],
                            "limit_mg": None if p2['limit_mg'] == float('inf') else p2['limit_mg'],
                            "atc_code": p2['atc_code'],
                        }
                    }
                }
            )

    alert_lookup = {_normalize_drug_name(item.get('drug', '')): item for item in alerts}
    graph_nodes = []
    for item in processed:
        normalized = _normalize_drug_name(item.get('display', ''))
        graph_nodes.append(
            {
                "id": item.get('display'),
                "label": item.get('display'),
                "canonical": item.get('name'),
                "in_model_vocab": bool(item.get('in_model_vocab')),
                "dose_mg": item.get('dose_mg'),
                "limit_mg": None if item.get('limit_mg') == float('inf') else item.get('limit_mg'),
                "atc_code": item.get('atc_code'),
                "has_overdose_alert": normalized in alert_lookup,
            }
        )

    graph_edges = []
    for edge in results:
        graph_edges.append(
            {
                "source": edge.get('drug_a'),
                "target": edge.get('drug_b'),
                "severity": edge.get('severity', 'Safe'),
                "interaction_status": edge.get('interaction_status', 'No Interaction'),
                "interaction_level": edge.get('interaction_level', 'None'),
                "is_interaction": edge.get('severity', 'Safe') != 'Safe',
                "edge_color_hint": 'red' if edge.get('severity', 'Safe') != 'Safe' else 'green',
                "risk_label": edge.get('risk_label', 'safe'),
                "risk_score": edge.get('risk_score'),
                "type": edge.get('type', 'Model'),
                "source_label": edge.get('type', 'Model'),
                "ddinter_evidence": edge.get('ddinter_evidence', False),
                "ddinter_level": edge.get('ddinter_level'),
                "drugbank_evidence": edge.get('drugbank_evidence', False),
                "source_confidence": edge.get('source_confidence'),
                "ml_probability": edge.get('ml_probability'),
            }
        )

    response = {
        "status": "success",
        "model": "ddinter+chchminer+drugbank+who-ddd-risk-v2",
        "interactions": results,
        "overdose_alerts": alerts,
        "unknown_drugs": unknown_drugs,
        "interaction_graph": {
            "nodes": graph_nodes,
            "edges": graph_edges,
        },
    }
    return _json_safe(response)


@app.get("/ml/status")
async def ml_status():
    return {
        "chchminer_ready": bool(env.get('chchminer_ready')),
        "decoder_ready": bool(env.get('decoder_ready')),
    }


@app.get("/ml/calibration")
async def ml_calibration():
    tuned = env.get('severity_thresholds', {})
    major_threshold = float(tuned.get('major', SEVERITY_POLICY_THRESHOLDS['major']))
    moderate_threshold = float(tuned.get('moderate', SEVERITY_POLICY_THRESHOLDS['moderate']))
    minor_threshold = float(tuned.get('minor', SEVERITY_POLICY_THRESHOLDS['minor']))

    if not (0.0 <= minor_threshold < moderate_threshold < major_threshold <= 1.0):
        minor_threshold = float(SEVERITY_POLICY_THRESHOLDS['minor'])
        moderate_threshold = float(SEVERITY_POLICY_THRESHOLDS['moderate'])
        major_threshold = float(SEVERITY_POLICY_THRESHOLDS['major'])

    return {
        "status": "ok",
        "tuned": tuned,
        "active_thresholds": {
            "no_risk_lt": round(minor_threshold, 3),
            "minor_lt": round(moderate_threshold, 3),
            "moderate_lt": round(major_threshold, 3),
            "major_gte": round(major_threshold, 3),
        },
        "policy_ranges": {
            "none": "0.00-0.20",
            "minor": "0.21-0.40",
            "moderate": "0.41-0.75",
            "major": "0.76-1.00",
        },
        "calibration_env_overrides": {
            "MEDBAY_MINOR_THRESHOLD": os.getenv('MEDBAY_MINOR_THRESHOLD'),
            "MEDBAY_MODERATE_THRESHOLD": os.getenv('MEDBAY_MODERATE_THRESHOLD'),
            "MEDBAY_MAJOR_THRESHOLD": os.getenv('MEDBAY_MAJOR_THRESHOLD'),
        },
    }


@app.get("/ml/medicines")
async def ml_medicines():
    medicines = sorted(env.get('drug_map', {}).keys())
    return {
        "count": len(medicines),
        "medicines": medicines,
    }

if __name__ == "__main__":
    import socket
    import threading
    import urllib.error
    import urllib.request
    import uvicorn
    import webbrowser

    host = os.getenv("HOST", "127.0.0.1")
    preferred_port = int(os.getenv("PORT", "8000"))
    frontend_host = os.getenv("MEDBAY_FRONTEND_HOST", "127.0.0.1")
    frontend_port = int(os.getenv("MEDBAY_FRONTEND_PORT", "3000"))

    def _tcp_port_open(check_host: str, check_port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.25)
            return sock.connect_ex((check_host, check_port)) == 0

    def _backend_healthy(check_port: int) -> bool:
        try:
            with urllib.request.urlopen(f"http://{host}:{check_port}/health", timeout=0.6) as resp:
                return resp.status == 200
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return False

    def _target_url(active_port: int) -> str:
        if _tcp_port_open(frontend_host, frontend_port):
            return f"http://{frontend_host}:{frontend_port}"
        return f"http://{host}:{active_port}/docs"

    open_browser = os.getenv("MEDBAY_OPEN_BROWSER", "1").strip().lower() not in {"0", "false", "no"}

    if _tcp_port_open(host, preferred_port) and _backend_healthy(preferred_port):
        existing_url = _target_url(preferred_port)
        print(f"Backend already running at http://{host}:{preferred_port}")
        if open_browser:
            webbrowser.open(existing_url)
            print(f"Opening {existing_url}")
        raise SystemExit(0)

    run_port = preferred_port
    if _tcp_port_open(host, run_port):
        for candidate in range(preferred_port + 1, preferred_port + 20):
            if not _tcp_port_open(host, candidate):
                run_port = candidate
                print(f"Port {preferred_port} is busy. Starting backend on {run_port} instead.")
                break
        else:
            raise RuntimeError("No free port found in range 8001-8019.")

    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(_target_url(run_port))).start()

    uvicorn.run(app, host=host, port=run_port)