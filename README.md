# LexiScreen — Multimodal Learning-Difficulty Screening System

[![Live Website](https://img.shields.io/badge/Live%20Website-dyslexia--screener.onrender.com-brightgreen?style=for-the-badge&logo=render)](https://dyslexia-screener.onrender.com)
[![GitHub Repository](https://img.shields.io/badge/GitHub-PriyamvadaU%2Fdyslexia--screener-blue?style=for-the-badge&logo=github)](https://github.com/PriyamvadaU/dyslexia-screener)

> **Crucial Ethical Notice**:
> **This system is a preliminary screening indicator, NOT a medical or clinical diagnosis.** Results highlight early developmental risk indicators and literacy friction for parents and educators. For comprehensive clinical evaluation, consult a certified educational psychologist or speech-language pathologist.

---

## 🌐 Live Website & Links

* 🚀 **Live Website (Home)**: [https://dyslexia-screener.onrender.com](https://dyslexia-screener.onrender.com)
* 🔐 **Live Auth / Sign-In Portal**: [https://dyslexia-screener.onrender.com/auth](https://dyslexia-screener.onrender.com/auth)
* 📚 **Live Learn Mode (Question Bank)**: [https://dyslexia-screener.onrender.com/learn](https://dyslexia-screener.onrender.com/learn)
* 📊 **Live Educator Dashboard**: [https://dyslexia-screener.onrender.com/dashboard](https://dyslexia-screener.onrender.com/dashboard)
* 💻 **GitHub Repository**: [https://github.com/PriyamvadaU/dyslexia-screener](https://github.com/PriyamvadaU/dyslexia-screener)
* 📖 **Non-Writing Question Bank (690 Questions)**: [`backend/src/data/dyslexiaQuestionBank.json`](backend/src/data/dyslexiaQuestionBank.json)
* 🛠️ **API Endpoints**: [`backend/src/routes/questionRoutes.js`](backend/src/routes/questionRoutes.js)

---

## 🌟 Overview & Architecture

**LexiScreen** is a web-based multimodal screening platform designed for children, parents, and educators. It implements a gentle, evidence-based two-step sequence:
1. **Learn Window (Practice Mode)**: Letter reversal drills (`b/d`, `p/q`, `m/w`, `n/u`) with orientation cues, audio pronunciation, and synchronized word-by-word read-along text. **Zero scoring is recorded** — pure exposure and low-pressure exploration.
2. **Test Window (Assessment Mode)**: Timed visual discrimination quiz + oral speech read-aloud assessment powered by the browser's native Web Speech API.
3. **Rule-Based Level 1 Scoring Engine**: Server-side validated calculation computing composite risk (0–100) and mapping to **Low / Moderate / High Risk** categories against grade-level fluency benchmarks.
4. **Parent / Educator Dashboard**: Interactive Recharts tracking risk scores over time, reading speed (WPM) progress, active streaks, and a cumulative breakdown of most-confused characters.
5. **Dyslexia-Friendly Accessibility Suite**: Available across all screens — font switcher (`OpenDyslexic`, `Lexend`, `Comic Neue`), anti-glare themes (Warm Cream, Pastel Mint, Soft Peach, Calming Blue, Dark), letter/word spacing adjusters, focus reading ruler, and speech playback speed control.

---

## 🚀 $0 Budget / Free-Tier Guarantee

- **Frontend**: React 18, Vite, Tailwind CSS, Lucide Icons, Recharts, Canvas Confetti.
- **Backend**: Node.js, Express, Atomic Persistent JSON/SQLite file store (`data/screener_db.json`), JWT Auth.
- **Speech**: Browser-native **Web Speech API** (free in Chrome/Edge — $0 cost, zero API keys required).
- **Data Minimization**: Extracted numeric feature vectors (WPM, pause timing, accuracy %, duration, reversal errors) are stored instead of raw audio files, eliminating costly storage tiers.
- **Zero Card Requirement**: Runs locally out of the box with zero external accounts or credit cards needed.

---

## 💻 Local Setup & Execution Guide

### Prerequisites
- Node.js (v18+) and npm installed on your machine.

### 1. Start the Backend API & Scoring Engine
```bash
cd backend
npm install
npm run dev
```
*Backend runs at `http://localhost:5000`*

To run the automated scoring engine test suite:
```bash
npm test
```

### 2. Start the Frontend Application
In a separate terminal window:
```bash
cd frontend
npm install
npm run dev
```
*Frontend runs at `http://localhost:5173`*

---

## 🧠 Scoring Engine Configuration

All formula weights, cutoff thresholds, and grade-level fluency benchmarks are centralized in one single module:
👉 [`backend/src/config/scoringConfig.js`](backend/src/config/scoringConfig.js)

### Default Feature Weights (Sum = 1.0)
- **Letter Reversal Error Rate**: `0.30` (30% weight on mirror letters `b/d`, `p/q`, etc.)
- **Reading Accuracy**: `0.25` (25% weight on word decoding accuracy)
- **Reading Fluency (WPM)**: `0.20` (20% weight compared to developmental grade baseline)
- **Pauses & Hesitation**: `0.15` (15% weight on pauses > 1.8s and decoding latency)
- **Flashcard Accuracy**: `0.10` (10% baseline visual recognition)

### Risk Cutoffs (0 - 100)
- **Low Risk**: `0` to `34.9`
- **Moderate Risk**: `35.0` to `64.9`
- **High Risk**: `>= 65.0`

---

## 🔒 Security & Data Privacy
- **Parental Consent Gate**: No child profile can take an assessment until explicit parental/guardian consent is digitally affirmed and logged with an audit timestamp.
- **Access Control**: Child records and test results are scoped strictly to the authenticated parent/educator.
- **Data Minimization**: Audio is processed directly in the client browser through Web Speech API; only discrete numerical metrics are stored on the server.

---

## 🤖 Level 2 Machine Learning Microservice (Flask + Render)

The screening platform incorporates an isolated Python REST microservice that serves real-time predictions from a **Random Forest Classifier** trained on the peer-reviewed **DGames** dataset. The model evaluates **language-independent cognitive markers** (auditory rhythm synchronization and visual-spatial tracking), bypassing language-acquisition and cultural bias.

### 📄 Academic Technical Methodology
For full theoretical framing, cognitive neurobiology rationale, feature standardization math, and ensemble derivations, refer to:
👉 [Academic Methodology & Architecture Paper Draft (`methodology_draft.md`)](methodology_draft.md)

### 🔌 API Contract & Specifications

Base URL (Local): `http://localhost:5000`  
Base URL (Render Production): `https://dyslexia-screener-ml.onrender.com` (or configured microservice host)

#### 1. Cold-Start Mitigation & Health Probe
* **Endpoint**: `GET /health`
* **Purpose**: Wakes up suspended Render instances and reports container readiness.
* **Response Status**: `200 OK`
* **Response Schema**:
  ```json
  {
    "status": "awake"
  }
  ```

#### 2. Risk Inference Prediction Endpoint
* **Endpoint**: `POST /predict`
* **Headers**: `Content-Type: application/json`
* **Request Payload**: Exactly four numeric telemetry features:
  ```json
  {
    "mus_hits_0": 18,
    "mus_misses_0": 2,
    "vis_hits_1_4": 24,
    "vis_misses_1_4": 3
  }
  ```

| Field Name | Type | Description |
| :--- | :--- | :--- |
| `mus_hits_0` | `float`/`int` | Auditory rhythm synchronization hits (Target 0) |
| `mus_misses_0` | `float`/`int` | Auditory rhythm synchronization misses (Target 0) |
| `vis_hits_1_4` | `float`/`int` | Visual-spatial tracking hits across dynamic quadrants 1 to 4 |
| `vis_misses_1_4` | `float`/`int` | Visual-spatial tracking misses across dynamic quadrants 1 to 4 |

* **Response Status**: `200 OK`
* **Response Schema**:
  ```json
  {
    "risk_score": 0.08,
    "is_at_risk": false
  }
  ```

| Response Field | Type | Description |
| :--- | :--- | :--- |
| `risk_score` | `float` | Posterior probability $P(\text{class}=1 \mid \mathbf{x}) \in [0.0, 1.0]$ |
| `is_at_risk` | `boolean` | Binary classification flag (`true` if `risk_score > 0.5`) |

* **Error Responses**:
  * `400 Bad Request`: Missing required telemetry keys or non-numeric values.
  * `503 Service Unavailable`: Model or scaler artifacts missing.

### 🛠️ Microservice Local Run & Render Deployment

#### Local Execution
```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Run Flask inference server
python app.py
```
*Server listens on `http://localhost:5000`.*

#### Render Web Service Deployment
* **Environment**: `Python 3`
* **Build Command**: `pip install -r requirements.txt`
* **Start Command**: `gunicorn app:app`
* **Port**: Automatically bound via `$PORT`

---

## 🔮 Phase 2 Extension Architecture
1. **Handwriting Tracing Module**:
   - Preview & interactive telemetry available at `/handwriting-preview`.
   - Data schema prepared in `writingSessions` recording `[{x, y, t, pressure}]`, pen lifts, duration, and bounding box ratios.
2. **Level 2 ML Predictive Risk Model**:
   - Implemented in `app.py` and connected via `frontend/src/services/telemetryService.js`.
   - Evaluates non-verbal cognitive telemetry from auditory rhythm and visual-spatial tracking games.

