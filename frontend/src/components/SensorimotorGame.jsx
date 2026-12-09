import React, { useState, useEffect, useRef } from 'react';
import { Music, Target, Play, CheckCircle2, SkipForward, Sparkles } from 'lucide-react';

/**
 * SensorimotorGame
 * Genuine language-independent cognitive mini-games aligned with the DGames protocol
 * (Rauschenberger et al., 2022):
 *   Stage A: Auditory Rhythm Synchronization (Web Audio API 1.5 Hz beat pulse)
 *   Stage B: Visual-Spatial Dynamic Quadrant Pursuit (4-quadrant target capture)
 *
 * Outputs authentic telemetry matching the DGames Random Forest + TreeSHAP contract:
 *   { mus_hits_0, mus_misses_0, vis_hits_1_4, vis_misses_1_4, meanReactionMs, meanTimingErrorMs }
 */
export function SensorimotorGame({ onComplete, onSkip }) {
  const [stage, setStage] = useState('intro'); // 'intro' | 'auditory' | 'visual' | 'done'

  // Stage A: Auditory Rhythm Synchronization (8 beats)
  const TOTAL_BEATS = 8;
  const BEAT_INTERVAL_MS = 750;
  const SYNC_TOLERANCE_MS = 260;

  const [beatIndex, setBeatIndex] = useState(0);
  const [beatFlash, setBeatFlash] = useState(false);
  const [musHits, setMusHits] = useState(0);
  const [musMisses, setMusMisses] = useState(0);
  const musHitsRef = useRef(0);
  const musMissesRef = useRef(0);
  const lastBeatTimeRef = useRef(0);
  const beatTappedRef = useRef(false);
  const timingErrorsRef = useRef([]);
  const signedTimingErrorsRef = useRef([]);
  const earlyTapsRef = useRef(0);
  const lateTapsRef = useRef(0);
  const audioCtxRef = useRef(null);

  // Stage B: Visual-Spatial Quadrant Tracking (8 targets across 4 quadrants)
  const TOTAL_TARGETS = 8;
  const [targetIdx, setTargetIdx] = useState(0);
  const [activeQuad, setActiveQuad] = useState(0); // 0..3
  const [visHits, setVisHits] = useState(0);
  const [visMisses, setVisMisses] = useState(0);
  const visHitsRef = useRef(0);
  const visMissesRef = useRef(0);
  const targetStartRef = useRef(0);
  const targetHitRef = useRef(false);
  const reactionTimesRef = useRef([]);

  const playBeep = () => {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!audioCtxRef.current) {
        audioCtxRef.current = new Ctx();
      }
      const ctx = audioCtxRef.current;
      if (ctx.state === 'suspended') ctx.resume();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(523.25, ctx.currentTime); // C5 chime
      gain.gain.setValueAtTime(0.22, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.14);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.15);
    } catch (_) {
      // AudioContext blocked or unavailable; visual pulse still operates
    }
  };

  useEffect(() => {
    return () => {
      if (audioCtxRef.current && audioCtxRef.current.state !== 'closed') {
        audioCtxRef.current.close().catch(() => {});
      }
    };
  }, []);

  // Stage A: one chained timer per beat. This avoids the old initial-timeout +
  // interval race and always finalizes the eighth beat before changing stages.
  useEffect(() => {
    if (stage !== 'auditory') return undefined;

    let beat = 0;
    let cueTimer;
    let finalizeTimer;
    let flashTimer;
    setBeatIndex(0);
    setMusHits(0);
    setMusMisses(0);
    musHitsRef.current = 0;
    musMissesRef.current = 0;
    lastBeatTimeRef.current = 0;
    beatTappedRef.current = false;
    timingErrorsRef.current = [];
    signedTimingErrorsRef.current = [];
    earlyTapsRef.current = 0;
    lateTapsRef.current = 0;

    const showNextBeat = () => {
      if (beat > 0 && !beatTappedRef.current) {
        musMissesRef.current += 1;
        setMusMisses(musMissesRef.current);
      }
      if (beat >= TOTAL_BEATS) {
        lastBeatTimeRef.current = 0;
        setStage('visual');
        return;
      }
      beat += 1;
      setBeatIndex(beat);
      beatTappedRef.current = false;
      lastBeatTimeRef.current = performance.now();
      setBeatFlash(true);
      playBeep();
      flashTimer = setTimeout(() => setBeatFlash(false), 180);
      finalizeTimer = setTimeout(showNextBeat, BEAT_INTERVAL_MS);
    };

    cueTimer = setTimeout(showNextBeat, 400);
    return () => {
      clearTimeout(cueTimer);
      clearTimeout(finalizeTimer);
      clearTimeout(flashTimer);
    };
  }, [stage]);

  const handleRhythmTap = () => {
    if (stage !== 'auditory' || lastBeatTimeRef.current === 0 || beatTappedRef.current) return;
    const signedDelta = performance.now() - lastBeatTimeRef.current;
    const absoluteDelta = Math.abs(signedDelta);
    beatTappedRef.current = true;
    signedTimingErrorsRef.current.push(Math.round(signedDelta));
    timingErrorsRef.current.push(Math.round(absoluteDelta));

    if (absoluteDelta <= SYNC_TOLERANCE_MS) {
      musHitsRef.current += 1;
      setMusHits(musHitsRef.current);
    } else {
      musMissesRef.current += 1;
      setMusMisses(musMissesRef.current);
    }
    if (signedDelta < 0) earlyTapsRef.current += 1;
    if (signedDelta > 0) lateTapsRef.current += 1;
  };

  // Keyboard spacebar support for Rhythm Tap
  useEffect(() => {
    if (stage !== 'auditory') return;
    const onKeyDown = (e) => {
      if (e.code === 'Space') {
        e.preventDefault();
        handleRhythmTap();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [stage]);

  // Stage B Loop: Visual-Spatial Quadrant Pursuit
  useEffect(() => {
    if (stage !== 'visual') return;

    let idx = 0;
    setTargetIdx(0);
    setVisHits(0);
    setVisMisses(0);
    visHitsRef.current = 0;
    visMissesRef.current = 0;
    targetHitRef.current = false;
    reactionTimesRef.current = [];

    const spawnTarget = () => {
      if (idx > 0 && !targetHitRef.current) {
        visMissesRef.current += 1;
        setVisMisses(visMissesRef.current);
      }
      if (idx >= TOTAL_TARGETS) {
        setStage('done');
        const meanTiming = timingErrorsRef.current.length
          ? Math.round(timingErrorsRef.current.reduce((a, b) => a + b, 0) / timingErrorsRef.current.length)
          : 0;
        const meanSignedTiming = signedTimingErrorsRef.current.length
          ? Math.round(signedTimingErrorsRef.current.reduce((a, b) => a + b, 0) / signedTimingErrorsRef.current.length)
          : 0;
        const meanReact = reactionTimesRef.current.length
          ? Math.round(reactionTimesRef.current.reduce((a, b) => a + b, 0) / reactionTimesRef.current.length)
          : 0;

        onComplete({
          mus_hits_0: musHitsRef.current,
          mus_misses_0: musMissesRef.current,
          vis_hits_1_4: visHitsRef.current,
          vis_misses_1_4: visMissesRef.current,
          meanTimingErrorMs: meanTiming,
          meanSignedTimingErrorMs: meanSignedTiming,
          earlyTaps: earlyTapsRef.current,
          lateTaps: lateTapsRef.current,
          meanReactionMs: meanReact
        });
        return;
      }

      idx += 1;
      setTargetIdx(idx);
      targetHitRef.current = false;
      targetStartRef.current = performance.now();
      setActiveQuad(Math.floor(Math.random() * 4));
    };

    const startTimer = setTimeout(spawnTarget, 300);
    const interval = setInterval(spawnTarget, 1100);

    return () => {
      clearTimeout(startTimer);
      clearInterval(interval);
    };
  }, [stage]);

  const handleQuadrantClick = (quadIdx) => {
    if (stage !== 'visual' || targetHitRef.current) return;
    if (quadIdx === activeQuad) {
      targetHitRef.current = true;
      const rt = Math.round(performance.now() - targetStartRef.current);
      reactionTimesRef.current.push(rt);
      visHitsRef.current += 1;
      setVisHits(visHitsRef.current);
    } else {
      visMissesRef.current += 1;
      setVisMisses(visMissesRef.current);
    }
  };

  if (stage === 'intro') {
    return (
      <div className="p-8 rounded-3xl bg-white dark:bg-zinc-800 border-2 border-indigo-200 dark:border-zinc-700 shadow-xl text-center space-y-6">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-100 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300 text-xs font-bold">
          <Sparkles className="w-3.5 h-3.5" />
          <span>Language-Independent Sensorimotor Mini-Games (16s)</span>
        </div>

        <h2 className="text-2xl font-black text-zinc-900 dark:text-zinc-100">
          Quick Rhythm & Visual Tracking Challenge
        </h2>
        <p className="text-xs text-zinc-500 max-w-lg mx-auto leading-relaxed">
          Two short 8-second games measure auditory rhythm timing and visual-spatial target pursuit independently of reading vocabulary (aligned with the DGames research protocol).
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 max-w-xl mx-auto text-left">
          <div className="p-4 rounded-2xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 space-y-1">
            <div className="flex items-center gap-2 font-bold text-xs text-amber-900 dark:text-amber-200">
              <Music className="w-4 h-4 text-amber-600" />
              <span>1. Beat Drum Tap (8 beats)</span>
            </div>
            <p className="text-[11px] text-amber-800/80 dark:text-amber-300/80">
              Tap the drum button (or Spacebar) each time the chime plays and flashes.
            </p>
          </div>
          <div className="p-4 rounded-2xl bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 space-y-1">
            <div className="flex items-center gap-2 font-bold text-xs text-emerald-900 dark:text-emerald-200">
              <Target className="w-4 h-4 text-emerald-600" />
              <span>2. Star Pursuit (8 targets)</span>
            </div>
            <p className="text-[11px] text-emerald-800/80 dark:text-emerald-300/80">
              Tap the glowing star as quickly as possible as it jumps across the 4 boxes.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
          <button
            onClick={() => setStage('auditory')}
            className="px-7 py-3.5 rounded-2xl bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-xs shadow-lg flex items-center gap-2 transform active:scale-95"
          >
            <Play className="w-4 h-4 fill-current" />
            <span>Start 16-Second Mini-Game</span>
          </button>
          {onSkip && (
            <button
              onClick={onSkip}
              className="px-5 py-3.5 rounded-2xl border border-zinc-300 dark:border-zinc-700 text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-700 font-bold text-xs flex items-center gap-1.5"
            >
              <SkipForward className="w-4 h-4" />
              <span>Skip & Finish Assessment</span>
            </button>
          )}
        </div>
      </div>
    );
  }

  if (stage === 'auditory') {
    return (
      <div className="p-8 rounded-3xl bg-white dark:bg-zinc-800 border-2 border-amber-300 dark:border-amber-800 shadow-xl text-center space-y-6">
        <div className="flex items-center justify-between text-xs font-bold text-zinc-500">
          <span className="uppercase tracking-wider text-amber-600">Part 1: Auditory Rhythm Sync</span>
          <span>Beat {beatIndex} / {TOTAL_BEATS}</span>
        </div>

        <h3 className="text-xl font-black text-zinc-900 dark:text-zinc-100">
          Tap the Drum on Every Beat!
        </h3>

        <div className="flex justify-center py-4">
          <button
            onClick={handleRhythmTap}
            className={`w-40 h-40 rounded-full font-black text-white shadow-2xl transition-all duration-100 flex flex-col items-center justify-center gap-2 select-none active:scale-95 ${
              beatFlash
                ? 'bg-amber-500 scale-110 ring-8 ring-amber-200 dark:ring-amber-900'
                : 'bg-indigo-600 hover:bg-indigo-700'
            }`}
          >
            <Music className="w-10 h-10" />
            <span className="text-sm">TAP BEAT</span>
          </button>
        </div>

        <div className="flex justify-center gap-6 text-xs font-mono">
          <span className="text-emerald-600 font-bold">On-Beat Hits: {musHits}</span>
          <span className="text-rose-500 font-bold">Off-Beat / Missed: {musMisses}</span>
        </div>
      </div>
    );
  }

  if (stage === 'visual') {
    return (
      <div className="p-8 rounded-3xl bg-white dark:bg-zinc-800 border-2 border-emerald-300 dark:border-emerald-800 shadow-xl text-center space-y-6">
        <div className="flex items-center justify-between text-xs font-bold text-zinc-500">
          <span className="uppercase tracking-wider text-emerald-600">Part 2: Visual-Spatial Pursuit</span>
          <span>Target {targetIdx} / {TOTAL_TARGETS}</span>
        </div>

        <h3 className="text-xl font-black text-zinc-900 dark:text-zinc-100">
          Catch the Glowing Star!
        </h3>

        <div className="grid grid-cols-2 gap-4 max-w-md mx-auto">
          {[0, 1, 2, 3].map((q) => {
            const isActive = q === activeQuad;
            return (
              <button
                key={q}
                onClick={() => handleQuadrantClick(q)}
                className={`h-28 rounded-2xl border-2 flex items-center justify-center transition-all transform active:scale-95 ${
                  isActive
                    ? 'bg-emerald-500 border-emerald-600 text-white shadow-lg scale-105'
                    : 'bg-zinc-100 dark:bg-zinc-900 border-zinc-200 dark:border-zinc-700 text-zinc-400'
                }`}
              >
                {isActive ? <span className="text-4xl animate-bounce">⭐</span> : <span className="text-xs font-mono">Q{q + 1}</span>}
              </button>
            );
          })}
        </div>

        <div className="flex justify-center gap-6 text-xs font-mono">
          <span className="text-emerald-600 font-bold">Captured: {visHits}</span>
          <span className="text-rose-500 font-bold">Missed: {visMisses}</span>
        </div>
      </div>
    );
  }

  return (
    <div className="p-8 rounded-3xl bg-white dark:bg-zinc-800 border border-emerald-200 text-center space-y-3">
      <CheckCircle2 className="w-10 h-10 text-emerald-500 mx-auto" />
      <p className="text-sm font-bold">Sensorimotor Telemetry Captured!</p>
    </div>
  );
}
