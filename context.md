# LeakLens — Master Project Context

## Problem statement
Hostels face water wastage and unnecessarily high water consumption. Water leakage, excessive usage and unusual consumption patterns can be difficult to identify in time, allowing wastage to continue. LeakLens analyses water-consumption readings to identify unusual usage early and support timely inspection and corrective action that may help reduce water wastage.

## MVP boundaries
- One hostel/shared residential building with one main water meter.
- Analyse total building-level consumption only; no floor, room, bathroom or pipe localisation.
- CSV upload and manual readings; no live IoT integration in this MVP.
- An anomaly is an inspection-support signal, not proof of a leak or confirmed wastage.
- Use synthetic/demo data until real readings are available; synthetic events are not verified incidents.

## Data rules
- Accept daily consumption directly or derive it from cumulative meter readings.
- Daily consumption = current cumulative meter reading − previous cumulative meter reading.
- First cumulative reading is a baseline, not a daily consumption observation.
- Flag/exclude negative, zero or missing daily differences and report data-quality counts.
- Compare weekends with historical weekends and weekdays with weekdays; a weekend increase is not automatically anomalous.
- Use occupancy and historical usage as context; calculate historical features from past readings only.

## Alert wording
1. Normal Usage
2. Higher but Expected Weekend Usage
3. Unusual Consumption – Inspection Recommended
Never claim confirmed leak or confirmed water wastage.

## Technical workflow
Ingestion → validation → preprocessing/features → contextual baseline → Isolation Forest → MLflow experiment tracking → Joblib persistence → Streamlit dashboard → monitoring/retraining.

## Out of scope
IoT integration, floor/room localisation, plumbing diagnosis, proof of wastage, Kubernetes, deep learning and cloud-scale deployment.
