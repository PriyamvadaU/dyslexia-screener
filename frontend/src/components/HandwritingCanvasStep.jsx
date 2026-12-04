import React, { useState, useRef, useEffect } from 'react';
import { PenTool, RotateCcw, ArrowRight, SkipForward } from 'lucide-react';

/**
 * HandwritingCanvasStep
 * Captures timestamped stroke kinematics [{x, y, t}] directly inside the TestMode
 * screening flow so backend/src/engine/handwritingFeatureExtractor.js and
 * multimodalFusion.js perform genuine 4-modality fusion.
 */
export function HandwritingCanvasStep({ targetChar = 'b', onComplete, onSkip }) {
  const canvasRef = useRef(null);
  const [selectedChar, setSelectedChar] = useState(targetChar);
  const [isDrawing, setIsDrawing] = useState(false);
  const [strokes, setStrokes] = useState([]);
  const [currentStroke, setCurrentStroke] = useState([]);
  const [penLifts, setPenLifts] = useState(0);
  const [startTime, setStartTime] = useState(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.lineWidth = 6;
    ctx.strokeStyle = '#4F46E5';
  }, [selectedChar]);

  const getCoords = (e) => {
    const canvas = canvasRef.current;
    if (!canvas) return { x: 0, y: 0, t: Date.now() };
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / (rect.width || 360);
    const scaleY = canvas.height / (rect.height || 260);
    const clientX = e.clientX ?? (e.touches && e.touches[0]?.clientX) ?? 0;
    const clientY = e.clientY ?? (e.touches && e.touches[0]?.clientY) ?? 0;
    return {
      x: Math.round((clientX - rect.left) * scaleX),
      y: Math.round((clientY - rect.top) * scaleY),
      t: Date.now()
    };
  };

  const handleStart = (e) => {
    e.preventDefault();
    setIsDrawing(true);
    if (!startTime) setStartTime(Date.now());
    const pt = getCoords(e);
    setCurrentStroke([pt]);
    const canvas = canvasRef.current;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      ctx.beginPath();
      ctx.moveTo(pt.x, pt.y);
    }
  };

  const handleMove = (e) => {
    if (!isDrawing) return;
    e.preventDefault();
    const pt = getCoords(e);
    setCurrentStroke(prev => [...prev, pt]);
    const canvas = canvasRef.current;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      ctx.lineTo(pt.x, pt.y);
      ctx.stroke();
    }
  };

  const handleEnd = () => {
    if (!isDrawing) return;
    setIsDrawing(false);
    setPenLifts(prev => prev + 1);
    if (currentStroke.length > 0) {
      setStrokes(prev => [...prev, currentStroke]);
      setCurrentStroke([]);
    }
  };

  const handleClear = () => {
    const canvas = canvasRef.current;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      ctx.clearRect(0, 0, canvas.width, canvas.height);
    }
    setStrokes([]);
    setCurrentStroke([]);
    setPenLifts(0);
    setStartTime(null);
  };

  const totalPoints = strokes.reduce((acc, s) => acc + s.length, 0);

  const handleSubmit = () => {
    const durationSec = startTime ? Math.max(1, Number(((Date.now() - startTime) / 1000).toFixed(2))) : 2;
    onComplete({
      charTarget: selectedChar,
      strokes,
      durationSec,
      penLifts,
      canvasBounds: { width: 360, height: 260 }
    });
  };

  return (
    <div className="p-6 sm:p-8 rounded-3xl bg-white dark:bg-zinc-800 border-2 border-purple-200 dark:border-zinc-700 shadow-xl space-y-6">
      <div className="text-center space-y-1">
        <span className="text-xs font-bold uppercase tracking-wider text-purple-600 dark:text-purple-400">
          Step 3 • Graphomotor & Chiral Orientation Tracing
        </span>
        <h2 className="text-2xl font-black text-zinc-900 dark:text-zinc-100">
          Trace the Letter '{selectedChar}' Inside the Box
        </h2>
        <p className="text-xs text-zinc-500">
          Use your finger, mouse, or stylus to trace the faded letter guide. Stroke velocity, tremor, and stem-loop orientation are measured automatically.
        </p>
      </div>

      {/* Target Chiral Letter Selector */}
      <div className="flex items-center justify-center gap-2">
        <span className="text-xs font-semibold text-zinc-500">Target Letter:</span>
        {['b', 'd', 'p', 'q'].map((ch) => (
          <button
            key={ch}
            type="button"
            onClick={() => { setSelectedChar(ch); handleClear(); }}
            className={`w-9 h-9 rounded-xl font-lexend font-black text-base transition-all ${
              selectedChar === ch
                ? 'bg-purple-600 text-white shadow'
                : 'bg-zinc-100 dark:bg-zinc-700 text-zinc-700 dark:text-zinc-200 hover:bg-zinc-200'
            }`}
          >
            {ch}
          </button>
        ))}
      </div>

      {/* Canvas Container */}
      <div className="max-w-sm mx-auto relative border-2 border-dashed border-purple-300 dark:border-zinc-600 rounded-2xl bg-zinc-50 dark:bg-zinc-900 overflow-hidden flex items-center justify-center">
        <div className="absolute inset-0 flex items-center justify-center select-none pointer-events-none text-zinc-200 dark:text-zinc-800 font-lexend font-black text-9xl opacity-65">
          {selectedChar}
        </div>
        <canvas
          ref={canvasRef}
          width={360}
          height={260}
          onMouseDown={handleStart}
          onMouseMove={handleMove}
          onMouseUp={handleEnd}
          onMouseLeave={handleEnd}
          onTouchStart={handleStart}
          onTouchMove={handleMove}
          onTouchEnd={handleEnd}
          className="relative z-10 cursor-crosshair touch-none w-full max-w-[360px]"
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 max-w-md mx-auto pt-2">
        <button
          type="button"
          onClick={handleClear}
          className="px-4 py-2.5 rounded-xl border border-zinc-300 dark:border-zinc-700 text-xs font-bold flex items-center gap-1.5 hover:bg-zinc-100 dark:hover:bg-zinc-700"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>Clear</span>
        </button>

        <div className="flex items-center gap-2">
          {onSkip && (
            <button
              type="button"
              onClick={onSkip}
              className="px-4 py-2.5 rounded-xl border border-zinc-300 dark:border-zinc-700 text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-700 text-xs font-bold flex items-center gap-1.5"
            >
              <SkipForward className="w-3.5 h-3.5" />
              <span>Skip Tracing</span>
            </button>
          )}
          <button
            type="button"
            onClick={handleSubmit}
            disabled={totalPoints < 4}
            className="px-6 py-2.5 rounded-xl bg-purple-600 hover:bg-purple-700 disabled:opacity-40 text-white text-xs font-bold flex items-center gap-1.5 shadow-md"
          >
            <PenTool className="w-3.5 h-3.5" />
            <span>Continue</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
