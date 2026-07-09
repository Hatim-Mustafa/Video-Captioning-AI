import React, { useState, useRef, useEffect } from 'react';

const STYLES = [
  { id: 'formal', label: 'Formal' },
  { id: 'sarcastic', label: 'Sarcastic' },
  { id: 'humorous_tech', label: 'Tech Humor' },
  { id: 'humorous_non_tech', label: 'Plain Humor' },
];

export default function CaptionDeck() {
  const [videoUrl, setVideoUrl] = useState('');
  const [selectedStyles, setSelectedStyles] = useState([]);
  const [results, setResults] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [copiedId, setCopiedId] = useState(null);
  const [elapsed, setElapsed] = useState(0);
  const timerRef = useRef(null);

  const toggleStyle = (id) => {
    setSelectedStyles((prev) =>
      prev.includes(id) ? prev.filter((s) => s !== id) : [...prev, id]
    );
  };

  useEffect(() => {
    if (loading) {
      setElapsed(0);
      timerRef.current = setInterval(() => setElapsed((e) => e + 0.1), 100);
    } else if (timerRef.current) {
      clearInterval(timerRef.current);
    }
    return () => timerRef.current && clearInterval(timerRef.current);
  }, [loading]);

  const formatTC = (s) => {
    const mm = Math.floor(s / 60).toString().padStart(2, '0');
    const ss = Math.floor(s % 60).toString().padStart(2, '0');
    const ff = Math.floor((s % 1) * 100).toString().padStart(2, '0');
    return `${mm}:${ss}:${ff}`;
  };

  const normalizeVideoUrl = (value) => value.replace(/\s+/g, '');

  const handleGenerate = async () => {
    setLoading(true);
    setResults(null);
    setError('');

    const normalizedVideoUrl = normalizeVideoUrl(videoUrl);

    try {
      const response = await fetch('/api/captions', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          video_url: normalizedVideoUrl,
          styles: selectedStyles,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data?.detail || 'Caption generation failed.');
      }

      setResults(data.captions || {});
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Caption generation failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleCopy = async (id, text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1200);
    } catch (e) {
      // clipboard unavailable, ignore silently
    }
  };

  const canGenerate = normalizeVideoUrl(videoUrl).length > 0 && selectedStyles.length > 0 && !loading;
  const styleLabel = (id) => STYLES.find((s) => s.id === id)?.label || id;

  return (
    <div className="deck-root">
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&family=Inter:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

        .deck-root {
          --bg: #101114;
          --panel: #17181c;
          --panel-alt: #1d1f24;
          --border: #2b2d33;
          --border-soft: #232429;
          --text: #ECEBE7;
          --text-muted: #86888f;
          --text-dim: #55575e;
          --amber: #e8a33d;
          --amber-dim: #4a3a1e;
          --amber-glow: rgba(232, 163, 61, 0.18);

          background: var(--bg);
          color: var(--text);
          font-family: 'Inter', sans-serif;
          max-width: 30rem;
          margin: 0 auto;
          border-radius: 14px;
          border: 1px solid var(--border);
          overflow: hidden;
          box-shadow: 0 20px 50px -20px rgba(0,0,0,0.6);
        }

        .deck-header {
          padding: 20px 22px 18px;
          border-bottom: 1px solid var(--border);
          position: relative;
          background: linear-gradient(180deg, var(--panel-alt), var(--bg));
        }

        .tally-row {
          display: flex;
          align-items: center;
          gap: 9px;
          margin-bottom: 6px;
        }

        .tally-dot {
          width: 8px;
          height: 8px;
          border-radius: 50%;
          background: var(--amber-dim);
          box-shadow: none;
          transition: all 0.25s ease;
        }
        .tally-dot.live {
          background: var(--amber);
          box-shadow: 0 0 8px 1px var(--amber-glow), 0 0 0 3px var(--amber-glow);
          animation: pulse 1s ease-in-out infinite;
        }
        @keyframes pulse {
          0%, 100% { opacity: 1; }
          50% { opacity: 0.45; }
        }

        .deck-title {
          font-family: 'Space Grotesk', sans-serif;
          font-weight: 700;
          font-size: 15px;
          letter-spacing: 0.14em;
          text-transform: uppercase;
        }

        .deck-sub {
          font-size: 12.5px;
          color: var(--text-muted);
          margin-left: 17px;
        }

        .scan-line {
          position: absolute;
          bottom: -1px;
          left: 0;
          height: 1px;
          width: 100%;
          background: linear-gradient(90deg, transparent, var(--amber), transparent);
          opacity: 0;
        }
        .scan-line.active {
          opacity: 0.7;
          animation: scan 1.6s linear infinite;
        }
        @keyframes scan {
          0% { transform: translateX(-100%); }
          100% { transform: translateX(100%); }
        }

        .deck-body { padding: 20px 22px 22px; }

        .eyebrow {
          font-family: 'IBM Plex Mono', monospace;
          font-size: 10.5px;
          letter-spacing: 0.14em;
          text-transform: uppercase;
          color: var(--text-dim);
          margin-bottom: 9px;
          display: flex;
          justify-content: space-between;
        }

        .source-input-wrap { position: relative; margin-bottom: 22px; }

        .source-input {
          width: 100%;
          box-sizing: border-box;
          background: var(--panel);
          border: 1px solid var(--border);
          border-radius: 8px;
          padding: 12px 14px;
          font-family: 'IBM Plex Mono', monospace;
          font-size: 12.5px;
          color: var(--text);
          outline: none;
          transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }
        .source-input::placeholder { color: var(--text-dim); }
        .source-input:focus {
          border-color: var(--amber);
          box-shadow: 0 0 0 3px var(--amber-glow);
        }

        .tracks-grid {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 9px;
          margin-bottom: 22px;
        }

        .track-toggle {
          display: flex;
          align-items: center;
          gap: 9px;
          background: var(--panel);
          border: 1px solid var(--border);
          border-radius: 8px;
          padding: 11px 12px;
          cursor: pointer;
          font-family: 'Inter', sans-serif;
          font-size: 13px;
          font-weight: 500;
          color: var(--text-muted);
          transition: all 0.15s ease;
          text-align: left;
        }
        .track-toggle:hover { border-color: var(--border-soft); color: var(--text); }
        .track-toggle.on {
          background: var(--amber-dim);
          border-color: var(--amber);
          color: var(--text);
        }

        .led {
          width: 7px;
          height: 7px;
          min-width: 7px;
          border-radius: 50%;
          background: var(--border);
          transition: all 0.15s ease;
        }
        .track-toggle.on .led {
          background: var(--amber);
          box-shadow: 0 0 6px 1px var(--amber-glow);
        }

        .generate-btn {
          width: 100%;
          padding: 13px;
          border-radius: 8px;
          border: 1px solid transparent;
          font-family: 'Space Grotesk', sans-serif;
          font-weight: 600;
          font-size: 13px;
          letter-spacing: 0.06em;
          text-transform: uppercase;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 9px;
          background: var(--amber);
          color: #1a1305;
          transition: filter 0.15s ease, transform 0.05s ease;
        }
        .generate-btn:disabled {
          background: var(--panel-alt);
          border-color: var(--border);
          color: var(--text-dim);
          cursor: not-allowed;
        }
        .generate-btn:not(:disabled):hover { filter: brightness(1.08); }
        .generate-btn:not(:disabled):active { transform: scale(0.99); }

        .tc-readout {
          font-family: 'IBM Plex Mono', monospace;
          font-size: 12px;
          opacity: 0.75;
        }

        .output-panel {
          margin-top: 22px;
          border-top: 1px solid var(--border);
          padding-top: 18px;
        }

        .track-row {
          display: flex;
          gap: 12px;
          padding: 12px 0;
          border-bottom: 1px solid var(--border-soft);
        }
        .track-row:last-child { border-bottom: none; padding-bottom: 0; }

        .track-num {
          font-family: 'IBM Plex Mono', monospace;
          font-size: 11px;
          color: var(--amber);
          padding-top: 2px;
          min-width: 18px;
        }

        .track-main { flex: 1; min-width: 0; }

        .track-label-row {
          display: flex;
          align-items: center;
          justify-content: space-between;
          margin-bottom: 4px;
        }

        .track-style {
          font-family: 'IBM Plex Mono', monospace;
          font-size: 10.5px;
          letter-spacing: 0.1em;
          text-transform: uppercase;
          color: var(--text-muted);
        }

        .copy-btn {
          background: none;
          border: none;
          color: var(--text-dim);
          font-family: 'IBM Plex Mono', monospace;
          font-size: 10.5px;
          cursor: pointer;
          padding: 2px 4px;
          text-transform: uppercase;
          letter-spacing: 0.06em;
        }
        .copy-btn:hover { color: var(--amber); }

        .track-text {
          font-size: 13.5px;
          line-height: 1.5;
          color: var(--text);
          margin: 0;
        }

        .empty-state {
          margin-top: 22px;
          border-top: 1px solid var(--border);
          padding-top: 18px;
          text-align: center;
          color: var(--text-dim);
          font-size: 12.5px;
          font-family: 'IBM Plex Mono', monospace;
        }

        .error-state {
          margin-top: 14px;
          border: 1px solid rgba(235, 87, 87, 0.35);
          background: rgba(235, 87, 87, 0.1);
          color: #ffb4b4;
          padding: 12px 14px;
          border-radius: 8px;
          font-size: 12.5px;
          line-height: 1.5;
        }

        @media (prefers-reduced-motion: reduce) {
          .tally-dot.live, .scan-line.active { animation: none; opacity: 0.9; }
        }
      `}</style>

      <div className="deck-header">
        <div className="tally-row">
          <span className={`tally-dot ${loading ? 'live' : ''}`} />
          <span className="deck-title">Caption Deck</span>
        </div>
        <div className="deck-sub">Multi-style captions, generated per clip</div>
        <span className={`scan-line ${loading ? 'active' : ''}`} />
      </div>

      <div className="deck-body">
        <div className="source-input-wrap">
          <div className="eyebrow"><span>Source</span></div>
          <input
            type="text"
            value={videoUrl}
            onChange={(e) => setVideoUrl(e.target.value)}
            className="source-input"
            placeholder="https://storage.example.com/clips/clip1.mp4"
            spellCheck={false}
          />
        </div>

        <div>
          <div className="eyebrow">
            <span>Tracks</span>
            <span>{selectedStyles.length} selected</span>
          </div>
          <div className="tracks-grid">
            {STYLES.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => toggleStyle(s.id)}
                className={`track-toggle ${selectedStyles.includes(s.id) ? 'on' : ''}`}
              >
                <span className="led" />
                {s.label}
              </button>
            ))}
          </div>
        </div>

        <button
          type="button"
          onClick={handleGenerate}
          disabled={!canGenerate}
          className="generate-btn"
        >
          {loading ? (
            <>
              <span>Encoding</span>
              <span className="tc-readout">{formatTC(elapsed)}</span>
            </>
          ) : (
            <span>▶ Generate captions</span>
          )}
        </button>

        {results && (
          <div className="output-panel">
            <div className="eyebrow"><span>Output</span></div>
            {selectedStyles.map((id, i) => (
              <div key={id} className="track-row">
                <span className="track-num">{String(i + 1).padStart(2, '0')}</span>
                <div className="track-main">
                  <div className="track-label-row">
                    <span className="track-style">{styleLabel(id)}</span>
                    <button
                      type="button"
                      className="copy-btn"
                      onClick={() => handleCopy(id, results[id])}
                    >
                      {copiedId === id ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                  <p className="track-text">{results[id]}</p>
                </div>
              </div>
            ))}
          </div>
        )}

        {!results && !loading && (
          <div className="empty-state">No tracks generated yet — pick a style and press play.</div>
        )}

        {error && !loading && <div className="error-state">{error}</div>}
      </div>
    </div>
  );
}