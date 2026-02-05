import React, { useEffect, useMemo, useState } from "react";
import {
  getOverview,
  getRuns,
  getSymbols,
  getPredictions,
  getNews,
  getPriceVsPrediction,
  getNewsMetrics,
  exportNewsUrl,
  exportPredictionsUrl
} from "./api.js";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

function formatRunLabel(run) {
  if (!run) return "-";
  return `#${run.id} ${run.run_at}`;
}

export default function App() {
  const [overview, setOverview] = useState(null);
  const [runs, setRuns] = useState([]);
  const [symbols, setSymbols] = useState([]);
  const [selectedRunId, setSelectedRunId] = useState("");
  const [selectedSymbolId, setSelectedSymbolId] = useState("");
  const [priceMetrics, setPriceMetrics] = useState({ prediction: null, series: [] });
  const [newsMetrics, setNewsMetrics] = useState({ items: [] });
  const [predictions, setPredictions] = useState({ items: [], total: 0, page: 1, pageSize: 20 });
  const [news, setNews] = useState({ items: [], total: 0, page: 1, pageSize: 20 });
  const [error, setError] = useState("");

  const queryParams = useMemo(() => {
    const params = {};
    if (selectedRunId) params.runId = selectedRunId;
    if (selectedSymbolId) params.symbolId = selectedSymbolId;
    return params;
  }, [selectedRunId, selectedSymbolId]);

  useEffect(() => {
    Promise.all([getOverview(), getRuns(), getSymbols()])
      .then(([overviewData, runsData, symbolsData]) => {
        setOverview(overviewData);
        setRuns(runsData.items || []);
        setSymbols(symbolsData || []);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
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
      return;
    }

    getPriceVsPrediction({ symbolId: selectedSymbolId, runId: selectedRunId || undefined })
      .then(setPriceMetrics)
      .catch((err) => setError(err.message));

    getNewsMetrics({ symbolId: selectedSymbolId, runId: selectedRunId || undefined })
      .then(setNewsMetrics)
      .catch((err) => setError(err.message));
  }, [selectedSymbolId, selectedRunId]);

  const currentRun = runs.find((run) => String(run.id) === String(selectedRunId));
  const currentSymbol = symbols.find((symbol) => String(symbol.id) === String(selectedSymbolId));

  return (
    <div className="app">
      <header className="header">
        <div>
          <h1>Stock Analysis Dashboard</h1>
          <p>Track predictions, actual performance, and news impact across runs.</p>
        </div>
        {error && <div className="error">{error}</div>}
      </header>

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
        <div>
          <label>Symbol</label>
          <select value={selectedSymbolId} onChange={(e) => setSelectedSymbolId(e.target.value)}>
            <option value="">Select symbol</option>
            {symbols.map((symbol) => (
              <option key={symbol.id} value={symbol.id}>
                {symbol.symbol} ({symbol.market})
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

      <section className="card">
        <h2>Prediction vs Actual (5-day)</h2>
        {priceMetrics.series.length === 0 ? (
          <p className="muted">Select a symbol to see predicted vs actual movement.</p>
        ) : (
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={priceMetrics.series}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" />
              <YAxis unit="%" />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="actualChangePct" name="Actual %" stroke="#2563eb" />
              <Area type="monotone" dataKey="predictedUpper" name="Predicted Upper" stroke="#22c55e" fill="#bbf7d0" fillOpacity={0.4} />
              <Area type="monotone" dataKey="predictedLower" name="Predicted Lower" stroke="#f97316" fill="#fed7aa" fillOpacity={0.3} />
            </LineChart>
          </ResponsiveContainer>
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
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={newsMetrics.items}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="title" hide />
              <YAxis />
              <Tooltip />
              <Legend />
              <Bar dataKey="impact_score" name="Impact" fill="#0ea5e9" />
              <Bar dataKey="sentiment_score" name="Sentiment" fill="#f97316" />
            </BarChart>
          </ResponsiveContainer>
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
            <h3>News Items (impact >= 0.5)</h3>
            <p>{news.total}</p>
          </div>
          <div>
            <h3>Prediction Records</h3>
            <p>{predictions.total}</p>
          </div>
        </div>
      </section>
    </div>
  );
}
