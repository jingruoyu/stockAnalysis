import React, { useEffect, useMemo, useState } from "react";
import {
  getOverview,
  getRuns,
  getSymbols,
  getSectors,
  getPredictions,
  getNews,
  getPriceVsPrediction,
  getNewsMetrics,
  getPredictionsByRuns,
  getSectorPredictions,
  exportNewsUrl,
  exportPredictionsUrl
} from "./api.js";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

// Custom Candlestick component for K-line chart
const Candlestick = (props) => {
  const { x, width, open, close, high, low, yAxis } = props;
  
  if (!open || !close || !high || !low || !yAxis) return null;
  
  const isRise = close >= open;
  const color = isRise ? "#10b981" : "#ef4444";
  
  // Convert price values to Y coordinates
  const yHigh = yAxis(high);
  const yLow = yAxis(low);
  const yOpen = yAxis(open);
  const yClose = yAxis(close);
  
  const bodyY = Math.min(yOpen, yClose);
  const bodyHeight = Math.abs(yOpen - yClose) || 1;
  const centerX = x + width / 2;
  
  return (
    <g>
      {/* High-Low shadow line */}
      <line
        x1={centerX}
        y1={yHigh}
        x2={centerX}
        y2={yLow}
        stroke={color}
        strokeWidth={1}
      />
      {/* Open-Close body */}
      <rect
        x={x + 2}
        y={bodyY}
        width={width - 4}
        height={bodyHeight}
        fill={isRise ? color : "white"}
        stroke={color}
        strokeWidth={1.5}
      />
    </g>
  );
};

function formatRunLabel(run) {
  if (!run) return "-";
  return `#${run.id} ${run.run_at}`;
}

export default function App() {
  const [overview, setOverview] = useState(null);
  const [runs, setRuns] = useState([]);
  const [symbols, setSymbols] = useState([]);
  const [sectors, setSectors] = useState([]);
  const [selectedRunId, setSelectedRunId] = useState("");
  const [selectedSymbolId, setSelectedSymbolId] = useState("");
  const [selectedSectorId, setSelectedSectorId] = useState("");
  const [priceMetrics, setPriceMetrics] = useState({ prediction: null, series: [] });
  const [newsMetrics, setNewsMetrics] = useState({ items: [] });
  const [predictionsByRuns, setPredictionsByRuns] = useState({ items: [] });
  const [predictions, setPredictions] = useState({ items: [], total: 0, page: 1, pageSize: 20 });
  const [news, setNews] = useState({ items: [], total: 0, page: 1, pageSize: 20 });
  const [sectorPredictions, setSectorPredictions] = useState({ items: [], total: 0, page: 1, pageSize: 20 });
  const [error, setError] = useState("");

  const queryParams = useMemo(() => {
    const params = {};
    if (selectedRunId) params.runId = selectedRunId;
    if (selectedSymbolId) params.symbolId = selectedSymbolId;
    return params;
  }, [selectedRunId, selectedSymbolId]);

  useEffect(() => {
    Promise.all([getOverview(), getRuns(), getSymbols(), getSectors()])
      .then(([overviewData, runsData, symbolsData, sectorsData]) => {
        setOverview(overviewData);
        setRuns(runsData.items || []);
        setSymbols(symbolsData || []);
        setSectors(sectorsData || []);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!selectedSymbolId) {
      setPredictions({ items: [], total: 0, page: 1, pageSize: 20 });
      setNews({ items: [], total: 0, page: 1, pageSize: 20 });
      return;
    }
    const params = { ...queryParams, page: 1, pageSize: 20 };
    getPredictions(params)
      .then((data) => setPredictions(data))
      .catch((err) => setError(err.message));

    getNews({ ...queryParams, page: 1, pageSize: 20, minImpact: 0.5 })
      .then((data) => setNews(data))
      .catch((err) => setError(err.message));
  }, [queryParams]);

  useEffect(() => {
    if (!selectedSymbolId) {
      setPriceMetrics({ prediction: null, series: [] });
      setNewsMetrics({ items: [] });
      setPredictionsByRuns({ items: [] });
      return;
    }

    getPriceVsPrediction({ symbolId: selectedSymbolId, runId: selectedRunId || undefined })
      .then(setPriceMetrics)
      .catch((err) => setError(err.message));

    getNewsMetrics({ symbolId: selectedSymbolId, runId: selectedRunId || undefined })
      .then(setNewsMetrics)
      .catch((err) => setError(err.message));

    getPredictionsByRuns({ symbolId: selectedSymbolId })
      .then(setPredictionsByRuns)
      .catch((err) => setError(err.message));
  }, [selectedSymbolId, selectedRunId]);

  useEffect(() => {
    if (!selectedSectorId) {
      setSectorPredictions({ items: [], total: 0, page: 1, pageSize: 20 });
      return;
    }
    const params = {};
    if (selectedRunId) params.runId = selectedRunId;
    params.page = 1;
    params.pageSize = 20;
    getSectorPredictions(selectedSectorId, params)
      .then((data) => setSectorPredictions(data))
      .catch((err) => setError(err.message));
  }, [selectedSectorId, selectedRunId]);

  const currentRun = runs.find((run) => String(run.id) === String(selectedRunId));
  const currentSymbol = symbols.find((symbol) => String(symbol.id) === String(selectedSymbolId));
  const currentSector = sectors.find((sector) => String(sector.id) === String(selectedSectorId));
  const hasSelection = Boolean(selectedSymbolId || selectedSectorId);

  return (
    <div className="app">
      <header className="header">
        <div>
          <h1>Stock Analysis Dashboard</h1>
          <p>Track predictions, actual performance, and news impact across runs.</p>
        </div>
        {error && <div className="error">{error}</div>}
      </header>

      <div className="main-layout">
        {/* Left sidebar with stock list */}
        <aside className="stock-sidebar">
          <h3>Sectors</h3>
          <div className="stock-list">
            {sectors.length === 0 && <div className="empty-list">No sectors yet</div>}
            {sectors.map((sector) => {
              const isSelected = String(sector.id) === String(selectedSectorId);
              return (
                <div
                  key={sector.id}
                  className={`stock-item sector-item ${isSelected ? 'selected' : ''}`}
                  onClick={() => {
                    setSelectedSectorId(String(sector.id));
                    setSelectedSymbolId("");
                  }}
                >
                  <div className="stock-symbol">{sector.name}</div>
                  {sector.category && <div className="stock-market">{sector.category}</div>}
                </div>
              );
            })}
          </div>

          <h3 style={{ marginTop: '24px' }}>Stocks</h3>
          <div className="stock-list">
            {symbols.length === 0 && <div className="empty-list">No stocks yet</div>}
            {symbols.map((symbol) => {
              const displaySymbol = symbol.symbol.replace(/\.(hk|us)$/i, '');
              const isSelected = String(symbol.id) === String(selectedSymbolId);
              return (
                <div
                  key={symbol.id}
                  className={`stock-item ${isSelected ? 'selected' : ''}`}
                  onClick={() => {
                    setSelectedSymbolId(String(symbol.id));
                    setSelectedSectorId("");
                  }}
                >
                  <div className="stock-symbol">{displaySymbol}</div>
                  <div className="stock-market">{symbol.market}</div>
                  {symbol.name && <div className="stock-name">{symbol.name}</div>}
                </div>
              );
            })}
          </div>
        </aside>

        {/* Main content area */}
        <div className="content-area">

      <section className="filters">
        <div>
          <label>Run</label>
          <select value={selectedRunId} onChange={(e) => setSelectedRunId(e.target.value)}>
            <option value="">Latest</option>
            {runs.map((run) => (
              <option key={run.id} value={run.id}>
                {formatRunLabel(run)}
              </option>
            ))}
          </select>
        </div>
      </section>

      {overview && (
        <section className="stats">
          <div className="stat">
            <span>Runs</span>
            <strong>{overview.runs}</strong>
          </div>
          <div className="stat">
            <span>Symbols</span>
            <strong>{overview.symbols}</strong>
          </div>
          <div className="stat">
            <span>News</span>
            <strong>{overview.news}</strong>
          </div>
          <div className="stat">
            <span>Predictions</span>
            <strong>{overview.predictions}</strong>
          </div>
        </section>
      )}

      {!hasSelection && (
        <section className="card">
          <div style={{ textAlign: 'center', padding: '40px 20px' }}>
            <h2 style={{ color: '#64748b', fontWeight: 'normal' }}>Welcome to Stock Analysis Dashboard</h2>
            <p style={{ color: '#94a3b8', marginTop: '12px' }}>
              Please select a stock or sector from the left panel to view detailed analysis.
            </p>
          </div>
        </section>
      )}

      {selectedSectorId && (
        <section className="card">
          <h2>Sector Predictions</h2>
          {currentSector && (
            <p className="muted">{currentSector.name} {currentSector.category ? `(${currentSector.category})` : ""}</p>
          )}
          {sectorPredictions.items.length === 0 ? (
            <p className="muted">No predictions available for this sector.</p>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Ref Date</th>
                    <th>Trend</th>
                    <th>Range</th>
                    <th>Prediction</th>
                  </tr>
                </thead>
                <tbody>
                  {sectorPredictions.items.map((item) => (
                    <tr key={item.id}>
                      <td>{item.ref_date || '-'}</td>
                      <td>{item.trend_label || '-'}</td>
                      <td>{item.predicted_range || '-'}</td>
                      <td className="prediction-text">{item.prediction_text || '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="pagination">
                Showing {sectorPredictions.items.length} of {sectorPredictions.total} predictions
              </div>
            </div>
          )}
        </section>
      )}

      {selectedSymbolId && (
        <>
      <section className="card">
        <h2>Stock Price & Prediction (30-day)</h2>
        {priceMetrics.series.length === 0 ? (
          <p className="muted">Select a symbol to see stock price and prediction.</p>
        ) : (
          <>
            <ResponsiveContainer width="100%" height={500}>
              <ComposedChart 
                data={priceMetrics.series}
                margin={{ top: 10, right: 30, left: 0, bottom: 60 }}
              >
                <defs>
                  <linearGradient id="upperGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#22c55e" stopOpacity={0.4}/>
                    <stop offset="95%" stopColor="#22c55e" stopOpacity={0.1}/>
                  </linearGradient>
                  <linearGradient id="lowerGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#f97316" stopOpacity={0.1}/>
                    <stop offset="95%" stopColor="#f97316" stopOpacity={0.4}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis 
                  dataKey="date" 
                  angle={-45} 
                  textAnchor="end" 
                  height={80}
                  tick={{ fontSize: 11 }}
                />
                <YAxis 
                  domain={['dataMin - 5', 'dataMax + 5']}
                  tick={{ fontSize: 12 }}
                />
                <Tooltip 
                  content={({ active, payload }) => {
                    if (active && payload && payload.length) {
                      const data = payload[0].payload;
                      const change = data.open ? ((data.close - data.open) / data.open * 100) : 0;
                      return (
                        <div style={{ 
                          backgroundColor: 'rgba(255, 255, 255, 0.95)', 
                          padding: '12px', 
                          border: '1px solid #ccc',
                          borderRadius: '6px',
                          boxShadow: '0 2px 8px rgba(0,0,0,0.1)'
                        }}>
                          <p style={{ margin: 0, fontWeight: 'bold', fontSize: '13px' }}>{data.date}</p>
                          <p style={{ margin: '6px 0 2px 0', color: '#666', fontSize: '12px' }}>
                            Open: <strong>{data.open?.toFixed(2) ?? '-'}</strong> | Close: <strong>{data.close?.toFixed(2) ?? '-'}</strong>
                          </p>
                          <p style={{ margin: '2px 0', color: '#666', fontSize: '12px' }}>
                            High: <strong>{data.high?.toFixed(2) ?? '-'}</strong> | Low: <strong>{data.low?.toFixed(2) ?? '-'}</strong>
                          </p>
                          <p style={{ margin: '2px 0', color: change >= 0 ? '#10b981' : '#ef4444', fontSize: '12px' }}>
                            Change: <strong>{change.toFixed(2)}%</strong>
                          </p>
                          {data.predictedLower && data.predictedUpper && (
                            <p style={{ margin: '6px 0 0 0', color: '#22c55e', fontSize: '12px', borderTop: '1px solid #e2e8f0', paddingTop: '6px' }}>
                              Predicted: <strong>{data.predictedLower.toFixed(2)} - {data.predictedUpper.toFixed(2)}</strong>
                            </p>
                          )}
                        </div>
                      );
                    }
                    return null;
                  }}
                />
                <Legend wrapperStyle={{ paddingTop: '20px' }} />
                
                {/* Predicted range lines */}
                <Line 
                  type="monotone" 
                  dataKey="predictedUpper" 
                  name="Predicted Upper" 
                  stroke="#22c55e" 
                  strokeWidth={2}
                  strokeDasharray="5 5"
                  dot={false}
                  connectNulls
                />
                <Line 
                  type="monotone" 
                  dataKey="predictedLower" 
                  name="Predicted Lower" 
                  stroke="#f97316" 
                  strokeWidth={2}
                  strokeDasharray="5 5"
                  dot={false}
                  connectNulls
                />
                
                {/* Price lines for candlestick visualization */}
                <Line 
                  type="monotone" 
                  dataKey="high" 
                  stroke="#9ca3af"
                  strokeWidth={0.5}
                  dot={false}
                  name="High"
                  hide
                />
                <Line 
                  type="monotone" 
                  dataKey="low" 
                  stroke="#9ca3af"
                  strokeWidth={0.5}
                  dot={false}
                  name="Low"
                  hide
                />
                <Line 
                  type="monotone" 
                  dataKey="close" 
                  stroke="#2563eb"
                  strokeWidth={2}
                  dot={{ r: 3 }}
                  name="Close Price"
                />
              </ComposedChart>
            </ResponsiveContainer>
          </>
        )}
        {priceMetrics.prediction && (
          <div className="callout">
            <div><strong>Prediction ref date:</strong> {priceMetrics.prediction.ref_date}</div>
            <div><strong>Trend:</strong> {priceMetrics.prediction.trend_label || "-"}</div>
            <div><strong>Range:</strong> {priceMetrics.prediction.predicted_range || "-"}</div>
          </div>
        )}
      </section>

      <section className="card">
        <h2>News Impact & Sentiment</h2>
        {newsMetrics.items.length === 0 ? (
          <p className="muted">Select a symbol to see news impact and sentiment.</p>
        ) : (
          <ResponsiveContainer width="100%" height={400}>
            <BarChart data={newsMetrics.items}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="title" hide />
              <YAxis />
              <Tooltip 
                content={({ active, payload }) => {
                  if (active && payload && payload.length) {
                    return (
                      <div style={{ backgroundColor: 'white', padding: '10px', border: '1px solid #ccc', maxWidth: '300px' }}>
                        <p style={{ margin: 0, fontWeight: 'bold', fontSize: '12px' }}>{payload[0].payload.title}</p>
                        <p style={{ margin: '5px 0 0 0', fontSize: '11px' }}>Impact: {payload[0].value?.toFixed(2) ?? '-'}</p>
                        <p style={{ margin: '3px 0 0 0', fontSize: '11px' }}>Sentiment: {payload[1]?.value?.toFixed(2) ?? '-'}</p>
                      </div>
                    );
                  }
                  return null;
                }}
              />
              <Legend />
              <Bar dataKey="impact_score" name="Impact" fill="#0ea5e9" />
              <Bar dataKey="sentiment_score" name="Sentiment" fill="#f97316" />
            </BarChart>
          </ResponsiveContainer>
        )}
      </section>

      <section className="card">
        <h2>All Predictions by Run</h2>
        {!selectedSymbolId ? (
          <p className="muted">Select a symbol to see all predictions across all runs.</p>
        ) : predictionsByRuns.items.length === 0 ? (
          <p className="muted">No predictions available for this symbol.</p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table>
              <thead>
                <tr>
                  <th>Run #</th>
                  <th>Run Time</th>
                  <th>Ref Date</th>
                  <th>Trend</th>
                  <th>Predicted Range</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {predictionsByRuns.items.map((runGroup) => 
                  runGroup.predictions.map((pred, idx) => (
                    <tr key={`${runGroup.run_id}-${pred.id}`}>
                      {idx === 0 && (
                        <>
                          <td rowSpan={runGroup.predictions.length} style={{ verticalAlign: 'top', backgroundColor: '#f8fafc', fontWeight: 'bold' }}>
                            #{runGroup.run_id}
                          </td>
                          <td rowSpan={runGroup.predictions.length} style={{ verticalAlign: 'top', backgroundColor: '#f8fafc' }}>
                            {runGroup.run_at}
                          </td>
                        </>
                      )}
                      <td>{pred.ref_date}</td>
                      <td>{pred.trend_label}</td>
                      <td>{pred.predicted_range}</td>
                      <td className="prediction-text">{pred.prediction_text}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card">
        <div className="section-header">
          <h2>News</h2>
          <a className="link" href={exportNewsUrl(queryParams)}>
            Export CSV
          </a>
        </div>
        <table>
          <thead>
            <tr>
              <th>Publish Time</th>
              <th>Title</th>
              <th>Impact</th>
              <th>Sentiment</th>
            </tr>
          </thead>
          <tbody>
            {news.items.map((item) => (
              <tr key={item.id}>
                <td>{item.publish_time}</td>
                <td>{item.title}</td>
                <td>{item.impact_score ?? "-"}</td>
                <td>{item.sentiment_score ?? "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="pagination">Total: {news.total}</div>
      </section>

      <section className="card">
        <div className="section-header">
          <h2>Predictions</h2>
          <a className="link" href={exportPredictionsUrl(queryParams)}>
            Export CSV
          </a>
        </div>
        <table>
          <thead>
            <tr>
              <th>Ref Date</th>
              <th>Symbol</th>
              <th>Trend</th>
              <th>Range</th>
            </tr>
          </thead>
          <tbody>
            {predictions.items.map((item) => (
              <tr key={item.id}>
                <td>{item.ref_date}</td>
                <td>{item.symbol}</td>
                <td>{item.trend_label}</td>
                <td>{item.predicted_range}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="pagination">Total: {predictions.total}</div>
      </section>

      <section className="card">
        <h2>Data Insights</h2>
        <div className="insights">
          <div>
            <h3>Run</h3>
            <p>{currentRun ? formatRunLabel(currentRun) : "Latest"}</p>
          </div>
          <div>
            <h3>Symbol</h3>
            <p>{currentSymbol ? `${currentSymbol.symbol} (${currentSymbol.market})` : "-"}</p>
          </div>
          <div>
            <h3>News Items (impact &gt;= 0.5)</h3>
            <p>{news.total}</p>
          </div>
          <div>
            <h3>Prediction Records</h3>
            <p>{predictions.total}</p>
          </div>
        </div>
      </section>
      </>
      )}
        </div>
      </div>
    </div>
  );
}
