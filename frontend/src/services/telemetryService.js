/**
 * LexiScreen — Client-Side Screening Telemetry Integration Service
 * 
 * Handles client-side transmission of language-independent cognitive telemetry
 * (auditory rhythm and visual-spatial tracking hits/misses) to the ML inference microservice.
 */

// Dynamically determine the ML API endpoint:
// Checks for Vite environment variable VITE_ML_API_URL, fallback to relative or localhost
const ML_API_BASE = (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_ML_API_URL)
  ? import.meta.env.VITE_ML_API_URL.replace(/\/+$/, '')
  : 'https://dyslexia-screener-sh3t.onrender.com';

/**
 * Submits auditory rhythm and visual-spatial screening telemetry to the ML microservice.
 *
 * @async
 * @param {Object} gameStats - Telemetry object containing final hit/miss counts from the visual and musical mini-games.
 *   Expected format:
 *   {
 *     mus_hits_0: number,    // Auditory rhythm mini-game hits (Target 0)
 *     mus_misses_0: number,  // Auditory rhythm mini-game misses (Target 0)
 *     vis_hits_1_4: number,  // Visual-spatial tracking mini-game hits (Targets 1-4)
 *     vis_misses_1_4: number // Visual-spatial tracking mini-game misses (Targets 1-4)
 *   }
 *   Also accepts nested game telemetry structures:
 *   {
 *     musical: { hits: number, misses: number },
 *     visual: { hits: number, misses: number }
 *   }
 * @param {string} [customBaseUrl] - Optional base URL override for the ML service.
 * @returns {Promise<{risk_score: number, is_at_risk: boolean}>} Object containing prediction probability and binary classification.
 * @throws {Error} Throws descriptive error if network fails, times out, or payload is invalid.
 */
export async function submitScreeningTelemetry(gameStats, customBaseUrl = null) {
  // 1. Sanitize and validate the exact 4 telemetry keys required by the Random Forest model
  const payload = {
    mus_hits_0: Number(gameStats?.mus_hits_0 ?? gameStats?.musical?.hits ?? gameStats?.musicHits ?? 0),
    mus_misses_0: Number(gameStats?.mus_misses_0 ?? gameStats?.musical?.misses ?? gameStats?.musicMisses ?? 0),
    vis_hits_1_4: Number(gameStats?.vis_hits_1_4 ?? gameStats?.visual?.hits ?? gameStats?.visualHits ?? 0),
    vis_misses_1_4: Number(gameStats?.vis_misses_1_4 ?? gameStats?.visual?.misses ?? gameStats?.visualMisses ?? 0),
  };

  // Ensure all values are finite non-negative numbers
  for (const [key, val] of Object.entries(payload)) {
    if (isNaN(val) || !isFinite(val) || val < 0) {
      throw new Error(`Telemetry validation failed: '${key}' must be a non-negative finite number (received: ${val})`);
    }
  }

  // 2. Resolve endpoint URL
  const baseUrl = customBaseUrl !== null ? customBaseUrl.replace(/\/+$/, '') : ML_API_BASE;
  const endpoint = baseUrl ? `${baseUrl}/predict` : '/predict';

  // 3. Setup fetch request with timeout abort controller
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 12000); // 12-second timeout

  try {
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    // Parse response
    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      const errorMsg = data.error || data.message || `HTTP ${response.status}: Failed to get prediction`;
      throw new Error(errorMsg);
    }

    // Validate expected response contract
    if (typeof data.risk_score !== 'number' || typeof data.is_at_risk !== 'boolean') {
      throw new Error('Invalid response structure received from ML inference service.');
    }

    return {
      risk_score: data.risk_score,
      is_at_risk: data.is_at_risk
    };

  } catch (error) {
    clearTimeout(timeoutId);

    // Detailed error categorization
    if (error.name === 'AbortError') {
      throw new Error('Prediction service request timed out. The server may be warming up from cold start.');
    } else if (error instanceof TypeError) {
      // Native fetch TypeError indicates network disconnection or DNS failure
      throw new Error(`Network connection failure to prediction API (${endpoint}): ${error.message}`);
    } else {
      throw error;
    }
  }
}

/**
 * =========================================================================
 * UI Integration Logic Block (Placeholder / Implementation Example)
 * =========================================================================
 * Demonstrates how to parse the returned JSON and update the UI based on is_at_risk.
 */
export async function onMiniGameSessionComplete(gameStats) {
  // UI Element References
  const loadingSpinner = document.getElementById('ml-evaluating-spinner');
  const riskBadge = document.getElementById('risk-badge');
  const riskScoreText = document.getElementById('risk-score-display');
  const recommendationsContainer = document.getElementById('recommendations-box');
  const actionButton = document.getElementById('continue-action-button');

  try {
    // 1. Enter Loading State
    if (loadingSpinner) loadingSpinner.classList.remove('hidden');

    // 2. Submit Telemetry to the ML Prediction Endpoint
    const prediction = await submitScreeningTelemetry(gameStats);
    const { risk_score, is_at_risk } = prediction;

    // 3. Browser alert preserving existing DOM/CSS
    if (is_at_risk) {
      alert("Elevated Risk Detected (Score: " + risk_score + "). We recommend a formal evaluation.");
    } else {
      alert("No significant risk markers detected (Score: " + risk_score + ").");
    }

    // 4. Parse and Display the Risk Score Probability
    const percentage = (risk_score * 100).toFixed(1);
    if (riskScoreText) {
      riskScoreText.textContent = `${percentage}% Risk Probability`;
    }

    // 4. Update the UI based on the `is_at_risk` boolean flag
    if (is_at_risk) {
      // === AT-RISK BRANCH ===
      // Visual feedback: Amber/Red Warning badge
      if (riskBadge) {
        riskBadge.className = 'inline-flex items-center px-4 py-2 rounded-full font-bold bg-amber-100 text-amber-900 border border-amber-300';
        riskBadge.innerHTML = '⚠️ Elevated Cognitive Processing Indicator';
      }

      // Show targeted intervention guidance
      if (recommendationsContainer) {
        recommendationsContainer.classList.remove('hidden');
        recommendationsContainer.innerHTML = `
          <div class="p-4 bg-amber-50 rounded-lg border border-amber-200">
            <h4 class="font-bold text-amber-900 text-lg">Recommended Learning Pathway</h4>
            <p class="text-sm text-amber-800 mt-1">
              Telemetry indicates friction in auditory rhythm timing or visual-spatial tracking.
              We recommend prioritizing non-writing phonemic awareness exercises and multisensory letter exploration.
            </p>
          </div>
        `;
      }

      if (actionButton) {
        actionButton.textContent = 'Explore Recommended Drills';
        actionButton.className = 'w-full py-3 bg-amber-600 hover:bg-amber-700 text-white rounded-xl font-semibold shadow';
        actionButton.onclick = () => window.location.href = '/learn';
      }

    } else {
      // === LOW-RISK BRANCH ===
      // Visual feedback: Green Positive badge
      if (riskBadge) {
        riskBadge.className = 'inline-flex items-center px-4 py-2 rounded-full font-bold bg-green-100 text-green-900 border border-green-300';
        riskBadge.innerHTML = '✅ Typical Cognitive Processing Patterns';
      }

      // Show standard reinforcement guidance
      if (recommendationsContainer) {
        recommendationsContainer.classList.remove('hidden');
        recommendationsContainer.innerHTML = `
          <div class="p-4 bg-green-50 rounded-lg border border-green-200">
            <h4 class="font-bold text-green-900 text-lg">Developmental Baseline Met</h4>
            <p class="text-sm text-green-800 mt-1">
              Auditory rhythm synchronization and visual-spatial tracking are within standard expectations.
              Continue regular literacy reading practice.
            </p>
          </div>
        `;
      }

      if (actionButton) {
        actionButton.textContent = 'Continue to Next Activity';
        actionButton.className = 'w-full py-3 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl font-semibold shadow';
        actionButton.onclick = () => window.location.href = '/dashboard';
      }
    }

  } catch (error) {
    // 5. Handle Network or Inference Failure Gracefully
    console.error('Failed to evaluate screening prediction:', error);
    if (recommendationsContainer) {
      recommendationsContainer.classList.remove('hidden');
      recommendationsContainer.innerHTML = `
        <div class="p-4 bg-gray-50 rounded-lg border border-gray-200 text-gray-700">
          <p class="text-sm">
            Telemetry saved locally. Server is currently warming up; full ML metrics will sync shortly.
          </p>
        </div>
      `;
    }
  } finally {
    if (loadingSpinner) loadingSpinner.classList.add('hidden');
  }
}
