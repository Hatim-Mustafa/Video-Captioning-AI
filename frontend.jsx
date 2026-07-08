import React, { useState } from 'react';

const STYLES = ['formal', 'sarcastic', 'humorous_tech', 'humorous_non_tech'];

export default function CaptionGenerator() {
  const [videoUrl, setVideoUrl] = useState('');
  const [selectedStyles, setSelectedStyles] = useState([]);
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);

  const toggleStyle = (style) => {
    setSelectedStyles(prev => 
      prev.includes(style) ? prev.filter(s => s !== style) : [...prev, style]
    );
  };

  const handleGenerate = async () => {
    setLoading(true);
    // This is where you call your backend endpoint
    // Example: await fetch('/api/process', { method: 'POST', body: JSON.stringify(...) })
    console.log("Sending to backend:", { videoUrl, selectedStyles });
    
    // Simulate API delay
    setTimeout(() => {
      setResults({
        formal: "An urban boulevard in autumn featuring golden trees and city traffic.",
        sarcastic: "Just another day of people sitting in traffic looking at pretty leaves.",
        humorous_tech: "O(n) complexity traffic jam detected; optimizing leaf-peeping latency.",
        humorous_non_tech: "Trees are turning gold, but my commute is still stuck in grey."
      });
      setLoading(false);
    }, 2000);
  };

  return (
    <div className="max-w-2xl mx-auto p-6 bg-gray-900 text-white rounded-xl shadow-lg border border-gray-800">
      <h1 className="text-2xl font-bold mb-6 text-center">Video Caption Agent</h1>
      
      {/* Input Section */}
      <div className="mb-6">
        <label className="block text-sm mb-2">Video URL</label>
        <input 
          type="text" 
          value={videoUrl}
          onChange={(e) => setVideoUrl(e.target.value)}
          className="w-full p-3 bg-gray-800 border border-gray-700 rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
          placeholder="https://storage.example.com/clips/clip1.mp4"
        />
      </div>

      {/* Style Selection */}
      <div className="mb-6">
        <p className="text-sm mb-3">Select Styles:</p>
        <div className="grid grid-cols-2 gap-3">
          {STYLES.map(style => (
            <button 
              key={style}
              onClick={() => toggleStyle(style)}
              className={`p-2 rounded-lg border ${selectedStyles.includes(style) ? 'bg-blue-600 border-blue-500' : 'bg-gray-800 border-gray-700'}`}
            >
              {style.replace('_', ' ')}
            </button>
          ))}
        </div>
      </div>

      <button 
        onClick={handleGenerate}
        disabled={loading || !videoUrl || selectedStyles.length === 0}
        className="w-full p-3 bg-blue-600 hover:bg-blue-700 disabled:bg-gray-700 rounded-lg font-semibold transition"
      >
        {loading ? 'Processing...' : 'Generate Captions'}
      </button>

      {/* Results Display */}
      {results && (
        <div className="mt-8 p-4 bg-gray-800 rounded-lg border border-gray-700">
          <h2 className="font-bold mb-4">Generated Captions:</h2>
          {Object.entries(results).map(([style, text]) => (
            <div key={style} className="mb-3">
              <span className="text-xs text-blue-400 uppercase font-bold">{style.replace('_', ' ')}</span>
              <p className="text-sm italic text-gray-300">"{text}"</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}