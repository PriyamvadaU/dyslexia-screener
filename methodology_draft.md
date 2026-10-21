# System Architecture and Methodology

**Title**: Language-Independent Dyslexia Risk Screening via Gamified Sensorimotor Telemetry and Ensemble Learning  
**Target Domain**: Computer Science, Human-Computer Interaction, and Health Informatics  

---

## 1. System Architecture Overview

The screening system is structured around an asynchronous, decoupled client-server architecture engineered to isolate client-side child interactions from heavy machine learning inference workloads. The system comprises two primary components:

1. **Client-Side Single-Page Application (SPA)**: An accessible, browser-native web application built using modern web standards (React 18, Vite). The SPA hosts gamified auditory rhythm and visual-spatial tracking mini-games, capturing high-resolution user interaction telemetry in real-time without introducing input lag or rendering latency.
2. **Predictive Inference Microservice**: An isolated, lightweight REST API implemented in Python using Flask and Gunicorn, deployed as a containerized service (Render.com). The microservice loads pre-trained serialized model and preprocessing artifacts (`dyslexia_model.pkl` and `feature_scaler.pkl`) using `joblib`, performs feature standardization, and returns calibrated probability risk scores along with binary risk classifications.

```mermaid
flowchart LR
    subgraph Client ["Client-Side Single Page Application (SPA)"]
        UI["Gamified Interface\n(React 18 / Vite)"]
        MG1["Auditory Rhythm Mini-Game\n(Audio Stimulus Sync)"]
        MG2["Visual-Spatial Mini-Game\n(Dynamic Quadrant Tracking)"]
        Collector["Telemetry Aggregator\n(Hit/Miss Accumulator)"]
        ClientAdapter["submitScreeningTelemetry()\n(Asynchronous Fetch Client)"]
        
        UI --> MG1
        UI --> MG2
        MG1 --> Collector
        MG2 --> Collector
        Collector --> ClientAdapter
    end

    subgraph Transport ["Encrypted REST Transport (HTTPS)"]
        Payload["JSON Telemetry Payload\n{mus_hits_0, mus_misses_0,\nvis_hits_1_4, vis_misses_1_4}"]
        Response["Inference Response\n{risk_score: float,\nis_at_risk: bool}"]
    end

    subgraph Service ["Inference Microservice (Flask / Gunicorn)"]
        API["Flask REST Engine\n(CORS Enabled, /predict, /health)"]
        Scaler["StandardScaler Pipeline\n(z = [x - μ] / σ)"]
        Model["Random Forest Classifier\n(100 Trees, Balanced Class Weights)"]
        Evaluator["Threshold Decision Function\n(is_at_risk = risk_score > 0.5)"]

        API --> Scaler
        Scaler --> Model
        Model --> Evaluator
    end

    ClientAdapter -->|POST /predict| Payload --> API
    Evaluator --> Response -->|JSON Response| ClientAdapter
```

This decoupled separation guarantees that:
* The assessment interface runs smoothly across low-power client devices (e.g., school Chromebooks, tablets) without requiring local WebAssembly ML runtimes.
* Sensitive student identifiable data remains entirely on the client, transmitting only an anonymized four-dimensional numerical telemetry vector.
* The predictive model can be updated, calibrated, or re-trained independently on the server without requiring frontend redeployments or client application refreshes.

---

## 2. Dataset Selection & Cognitive Foundations

### 2.1 The DGames Dataset
Traditional dyslexia screening protocols rely predominantly on standardized psychometric and linguistic assessments—such as phonological awareness tests (e.g., CTOPP), rapid automatized naming (RAN), and nonsense word decoding. However, these tools are inherently susceptible to **language-acquisition bias**, confounding developmental neurological variance with environmental language exposure, native language phonology, English as an Additional Language (EAL) status, and socioeconomic differences in early literacy instruction.

To establish a culture- and language-independent diagnostic baseline, our model was trained using the peer-reviewed **DGames** dataset. The DGames experimental framework evaluates dyslexia risk through non-linguistic, gamified sensorimotor tasks that target fundamental neurological processing pathways rather than orthographic decoding competence.

### 2.2 Cognitive Foundations: Dual-Pathway Processing Deficits
Dyslexia is rooted in multimodal neurobiological anomalies that precede formal reading acquisition:

1. **Temporal Sampling Framework (Auditory Rhythm Processing)**:  
   Goswami's Temporal Sampling Framework posits that developmental dyslexia involves an impaired neural phase-locking to low-frequency speech rhythms (delta and theta oscillations, 1.5–8 Hz). Children with dyslexia consistently exhibit pronounced difficulty synchronizing motor actions to external rhythmic acoustic pulses. By measuring tap synchronization against rhythmic auditory beats, the system quantifies temporal perceptual acuity independently of vocabulary or phonetic familiarity.

2. **Magnocellular Deficit Theory (Visual-Spatial Tracking)**:  
   Stein's Magnocellular Deficit Theory highlights structural impairments in the magnocellular visual pathway, responsible for rapid motion perception, saccadic suppression, and spatial binocular stability. During reading, magnocellular dysfunction produces visual crowding, illusory letter movement, and unstable gaze fixation. The DGames visual-spatial tracking tasks assess a child's ability to smoothly pursue moving targets and execute accurate saccades across multiple screen quadrants, providing an objective behavioral proxy for magnocellular integrity.

---

## 3. Feature Engineering & Preprocessing

### 3.1 Feature Extraction and Telemetry Mapping
During the screening session, the client-side telemetry engine continuously aggregates user interaction events across the auditory and visual mini-games. Upon session termination, the raw event stream is distilled into a compact 4-dimensional feature vector $\mathbf{x} \in \mathbb{R}^4$:

$$\mathbf{x} = \begin{bmatrix} x_1 \\ x_2 \\ x_3 \\ x_4 \end{bmatrix} = \begin{bmatrix} \text{mus\_hits\_0} \\ \text{mus\_misses\_0} \\ \text{vis\_hits\_1\_4} \\ \text{vis\_misses\_1\_4} \end{bmatrix}$$

| Feature Identifier | Game Domain | Cognitive Construct | Operational Definition |
| :--- | :--- | :--- | :--- |
| `mus_hits_0` | Auditory Mini-Game | Rhythmic Beat Synchronization | Number of motor tap responses executed within the temporal tolerance window ($\pm 75$ ms) of acoustic rhythm beat Target 0. |
| `mus_misses_0` | Auditory Mini-Game | Auditory Anticipation Error | Number of missed auditory beats or taps falling outside the permissible synchronization window for Target 0. |
| `vis_hits_1_4` | Visual-Spatial Mini-Game | Saccadic Pursuit & Target Tracking | Cumulative number of successful target captures/taps across dynamic quadrant targets 1 through 4. |
| `vis_misses_1_4` | Visual-Spatial Mini-Game | Spatial Tracking Friction & Distraction | Number of false taps, off-target touches, or timed-out pursuit targets across quadrants 1 through 4. |

### 3.2 Standardization (Z-Score Normalization)
Because the auditory rhythm game and visual-spatial tracking game operate over differing stimulus presentation rates, task durations, and interaction physics, raw counter scales diverge significantly (e.g., visual target interactions occur at higher frequencies than low-frequency auditory rhythm beats).

To prevent feature scale bias and stabilize decision boundaries, input vectors undergo standard Z-score normalization prior to classification. The transformation is computed as:

$$\mathbf{z} = \frac{\mathbf{x} - \boldsymbol{\mu}}{\boldsymbol{\sigma}} = \begin{bmatrix} \frac{x_1 - \mu_1}{\sigma_1} \\ \frac{x_2 - \mu_2}{\sigma_2} \\ \frac{x_3 - \mu_3}{\sigma_3} \\ \frac{x_4 - \mu_4}{\sigma_4} \end{bmatrix}$$

where the empirical mean vector $\boldsymbol{\mu}$ and standard deviation vector $\boldsymbol{\sigma}$ were fitted on the normative baseline distribution during the training phase and frozen into `feature_scaler.pkl`:

$$\boldsymbol{\mu} = [15.412, \, 3.744, \, 20.532, \, 4.669]$$

$$\boldsymbol{\sigma} = [5.003, \, 3.012, \, 6.549, \, 3.368]$$

Applying this standardized scaling ensures uniform feature variance $\sigma^2 = 1$ and zero mean $\mu = 0$ across all input dimensions.

---

## 4. Machine Learning Model Architecture

### 4.1 Random Forest Classifier
The predictive engine employs a **Random Forest Classifier** composed of an ensemble of $B = 100$ bootstrap-aggregated (bagged) classification trees:

$$\mathcal{F} = \{T_1, T_2, \dots, T_B\}$$

Random Forests are uniquely suited for this clinical screening application due to:
1. **Non-Linear Interactions**: The relationship between auditory rhythm deficits and visual-spatial tracking friction is inherently non-linear and interactive; a severe deficit in either modality—or moderate deficits across both—can indicate heightened dyslexia risk.
2. **Robustness to Overfitting**: By aggregating randomized subsamples of training instances and random feature subsets at each node split ($\sqrt{p} = \sqrt{4} = 2$ features per split), the ensemble minimizes variance without inflating bias.
3. **Absence of Strict Parametric Assumptions**: Unlike linear discriminant models or logistic regressions, decision tree ensembles do not assume multivariate normality or linear separability in sensorimotor telemetry.

### 4.2 Handling Class Imbalance with Cost-Sensitive Weighting
In pediatric developmental datasets, diagnosed cases of dyslexia typically represent a minority class ($10\%\text{--}20\%$ prevalence in general populations). Unweighted learning algorithms optimize for overall accuracy by biasing decision boundaries toward the majority (neurotypical) class, leading to unacceptably high false-negative rates in screening contexts.

To counter this skew, we integrated **balanced class weighting** into the objective function during tree induction. The weight $w_j$ assigned to class $j \in \{0, 1\}$ is inversely proportional to its class frequency:

$$w_j = \frac{N}{K \cdot n_j}$$

where:
* $N$ is the total number of training samples,
* $K = 2$ is the total number of target classes ($0 = \text{typical progress}$, $1 = \text{elevated risk}$),
* $n_j$ is the number of samples belonging to class $j$.

During node splitting, the Gini impurity criterion $I_G(m)$ at node $m$ is modified to incorporate class weights:

$$I_G(m) = 1 - \sum_{j=0}^{1} p_{mj}^2, \quad \text{where } p_{mj} = \frac{\sum_{i \in R_m, y_i = j} w_{y_i}}{\sum_{i \in R_m} w_{y_i}}$$

This modification penalizes misclassifications of at-risk individuals proportionally to the class imbalance, guaranteeing high diagnostic sensitivity (recall) while preserving specificity.

### 4.3 Calibrated Probability Scoring & Decision Rule
Rather than returning an opaque binary classification, the microservice computes a calibrated posterior probability of risk $P(Y = 1 \mid \mathbf{z})$ by aggregating the posterior estimates across all $B$ constituent decision trees:

$$\hat{P}(Y = 1 \mid \mathbf{z}) = \frac{1}{B} \sum_{b=1}^{B} P_b(Y = 1 \mid \mathbf{z})$$

The scalar output is exposed as `risk_score` $\in [0.0, 1.0]$. The definitive screening indicator `is_at_risk` is determined via the standard decision threshold $\tau = 0.5$:

$$\text{is\_at\_risk} = \begin{cases} 
\text{True}, & \text{if } \hat{P}(Y = 1 \mid \mathbf{z}) > 0.5 \\
\text{False}, & \text{if } \hat{P}(Y = 1 \mid \mathbf{z}) \le 0.5
\end{cases}$$

This structure allows clinical practitioners and educators to observe borderline probabilities (e.g., $0.48$ vs. $0.85$) while providing an unambiguous binary trigger for user interface notifications.

---

## 5. Decoupled System Integration & MLOps Pipeline

### 5.1 Communication Protocol and REST API Specification
The web client and inference microservice communicate via asynchronous JSON payloads over standard HTTPS. The API specification enforces strict validation:

* **Endpoint**: `POST /predict`
* **Content-Type**: `application/json`
* **Headers**: `Accept: application/json`

#### Request Payload Schema
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "ScreeningTelemetryPayload",
  "type": "object",
  "required": ["mus_hits_0", "mus_misses_0", "vis_hits_1_4", "vis_misses_1_4"],
  "properties": {
    "mus_hits_0": { "type": "number", "minimum": 0 },
    "mus_misses_0": { "type": "number", "minimum": 0 },
    "vis_hits_1_4": { "type": "number", "minimum": 0 },
    "vis_misses_1_4": { "type": "number", "minimum": 0 }
  },
  "additionalProperties": false
}
```

#### Response Payload Schema
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "PredictionResponse",
  "type": "object",
  "required": ["risk_score", "is_at_risk"],
  "properties": {
    "risk_score": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "is_at_risk": { "type": "boolean" }
  },
  "additionalProperties": false
}
```

### 5.2 Cold-Start Mitigation & Reliability
Serverless and containerized free-tier hosting platforms (such as Render.com) spin down compute instances after periods of inactivity. To mitigate cold-start latency before a child completes a screening session:
1. The frontend client triggers a lightweight `GET /health` probe upon user entry into the assessment portal.
2. The endpoint immediately returns `{"status": "awake"}` with minimal compute overhead, ensuring that container initialization and joblib artifact loading are pre-warmed prior to the arrival of the `POST /predict` telemetry payload.
3. The client-side fetch client utilizes an `AbortController` timeout (12 seconds) combined with contextual error classification to inform users if a cold-start spin-up delay is encountered.

### 5.3 Privacy and Data Minimization
Adhering to ethical AI principles and children's privacy standards (COPPA, GDPR-K, FERPA):
* No biometric identifiers, microphone audio streams, or camera video data are recorded or transmitted to the server.
* The system performs complete edge feature extraction directly within the browser's JavaScript execution thread.
* The inference microservice operates statelessly: telemetry feature vectors are consumed strictly in volatile memory, transformed, evaluated, and immediately garbage-collected without database persistence.
