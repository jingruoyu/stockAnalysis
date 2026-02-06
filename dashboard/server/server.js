const path = require("path");
const express = require("express");
const cors = require("cors");
const Database = require("better-sqlite3");
const { stringify } = require("csv-stringify/sync");

const PORT = process.env.PORT || 5175;
const DB_PATH = path.resolve(__dirname, "..", "..", "data", "stock_analysis.db");

const app = express();
app.use(cors());
app.use(express.json({ limit: "2mb" }));

const db = new Database(DB_PATH, { readonly: true, fileMustExist: false });

function queryAll(sql, params = {}) {
  const stmt = db.prepare(sql);
  return stmt.all(params);
}

function queryOne(sql, params = {}) {
  const stmt = db.prepare(sql);
  return stmt.get(params);
}

function safeCount(tableName) {
  try {
    return queryOne(`SELECT COUNT(*) AS cnt FROM ${tableName}`)?.cnt || 0;
  } catch (err) {
    return 0;
  }
}

function paginate({ page = 1, pageSize = 20 }) {
  const p = Math.max(1, Number(page));
  const size = Math.min(200, Math.max(1, Number(pageSize)));
  const offset = (p - 1) * size;
  return { limit: size, offset, page: p, pageSize: size };
}

function parseDailyRanges(text) {
  if (!text) return [];
  const lines = text.split(/\r?\n/);
  const result = [];
  const regex = /D\+(\d+)\s*:\s*\[?\s*([+-]?[0-9.]+)%\s*to\s*([+-]?[0-9.]+)%\s*\]?/i;
  lines.forEach((line) => {
    const match = line.match(regex);
    if (match) {
      result.push({
        dayOffset: Number(match[1]),
        lower: Number(match[2]),
        upper: Number(match[3])
      });
    }
  });
  return result.sort((a, b) => a.dayOffset - b.dayOffset);
}

app.get("/api/overview", (req, res) => {
  const counts = {
    runs: safeCount("runs"),
    symbols: safeCount("symbols"),
    news: safeCount("news"),
    predictions: safeCount("predictions"),
    price_daily: safeCount("price_daily"),
    sectors: safeCount("sectors"),
    sector_news: safeCount("sector_news"),
    sector_predictions: safeCount("sector_predictions")
  };
  res.json(counts);
});

app.get("/api/runs", (req, res) => {
  const { limit, offset, page, pageSize } = paginate(req.query);
  const items = queryAll(
    "SELECT id, run_at, ref_date FROM runs ORDER BY id DESC LIMIT @limit OFFSET @offset",
    { limit, offset }
  );
  const total = queryOne("SELECT COUNT(*) AS cnt FROM runs")?.cnt || 0;
  res.json({ items, total, page, pageSize });
});

app.get("/api/symbols", (req, res) => {
  // Check if name column exists, if not use NULL
  try {
    const items = queryAll("SELECT id, symbol, market, name FROM symbols ORDER BY symbol ASC");
    res.json(items);
  } catch (err) {
    // If name column doesn't exist, query without it
    const items = queryAll("SELECT id, symbol, market, NULL as name FROM symbols ORDER BY symbol ASC");
    res.json(items);
  }
});

app.get("/api/sectors", (req, res) => {
  try {
    const items = queryAll(
      "SELECT id, name, code, category, source, updated_at FROM sectors ORDER BY name ASC"
    );
    res.json(items);
  } catch (err) {
    res.json([]);
  }
});

app.get("/api/sectors/:id/predictions", (req, res) => {
  const { limit, offset, page, pageSize } = paginate(req.query);
  const sectorId = Number(req.params.id);
  if (!sectorId) {
    return res.status(400).json({ error: "sector id is required" });
  }
  const runId = req.query.runId ? Number(req.query.runId) : null;

  const where = ["p.sector_id = @sectorId"];
  const params = { sectorId, limit, offset };
  if (runId) {
    where.push("p.run_id = @runId");
    params.runId = runId;
  }
  const whereClause = `WHERE ${where.join(" AND ")}`;
  const rows = queryAll(
    `SELECT p.*, s.name AS sector_name, s.category, s.code
     FROM sector_predictions p
     JOIN sectors s ON s.id = p.sector_id
     ${whereClause}
     ORDER BY p.ref_date DESC
     LIMIT @limit OFFSET @offset`,
    params
  );
  const totalRow = queryOne(
    `SELECT COUNT(*) AS cnt FROM sector_predictions p ${whereClause}`,
    params
  );
  res.json({ items: rows, total: totalRow?.cnt || 0, page, pageSize });
});

app.get("/api/news", (req, res) => {
  const { limit, offset, page, pageSize } = paginate(req.query);
  const symbolId = req.query.symbolId ? Number(req.query.symbolId) : null;
  const runId = req.query.runId ? Number(req.query.runId) : null;
  const minImpact = req.query.minImpact ? Number(req.query.minImpact) : null;

  const where = [];
  const params = { limit, offset };
  if (runId) {
    where.push("n.run_id = @runId");
    params.runId = runId;
  }
  if (minImpact !== null && !Number.isNaN(minImpact)) {
    where.push("n.impact_score >= @minImpact");
    params.minImpact = minImpact;
  }

  let joinSentiment = "";
  let sentimentSelect = "NULL AS sentiment_score, NULL AS sentiment_reasoning";
  if (symbolId) {
    joinSentiment = "LEFT JOIN news_stock_sentiment s ON s.news_id = n.id AND s.symbol_id = @symbolId";
    sentimentSelect = "s.sentiment_score, s.reasoning AS sentiment_reasoning";
    params.symbolId = symbolId;
  }

  const whereClause = where.length ? `WHERE ${where.join(" AND ")}` : "";
  const rows = queryAll(
    `SELECT n.*, ${sentimentSelect}
     FROM news n
     ${joinSentiment}
     ${whereClause}
     ORDER BY n.publish_time DESC
     LIMIT @limit OFFSET @offset`,
    params
  );

  const totalRow = queryOne(
    `SELECT COUNT(*) AS cnt FROM news n ${whereClause}`,
    params
  );

  res.json({ items: rows, total: totalRow?.cnt || 0, page, pageSize });
});

app.get("/api/news/export", (req, res) => {
  const symbolId = req.query.symbolId ? Number(req.query.symbolId) : null;
  const runId = req.query.runId ? Number(req.query.runId) : null;
  const minImpact = req.query.minImpact ? Number(req.query.minImpact) : null;

  const where = [];
  const params = {};
  if (runId) {
    where.push("n.run_id = @runId");
    params.runId = runId;
  }
  if (minImpact !== null && !Number.isNaN(minImpact)) {
    where.push("n.impact_score >= @minImpact");
    params.minImpact = minImpact;
  }

  let joinSentiment = "";
  let sentimentSelect = "NULL AS sentiment_score, NULL AS sentiment_reasoning";
  if (symbolId) {
    joinSentiment = "LEFT JOIN news_stock_sentiment s ON s.news_id = n.id AND s.symbol_id = @symbolId";
    sentimentSelect = "s.sentiment_score, s.reasoning AS sentiment_reasoning";
    params.symbolId = symbolId;
  }

  const whereClause = where.length ? `WHERE ${where.join(" AND ")}` : "";
  const rows = queryAll(
        `SELECT n.id, n.run_id, n.title, n.summary, n.publish_time, n.url, n.impact_score,
          ${sentimentSelect}
         FROM news n
         ${joinSentiment}
         ${whereClause}
         ORDER BY n.publish_time DESC`,
    params
  );

  const csv = stringify(rows, { header: true });
  res.setHeader("Content-Type", "text/csv");
  res.setHeader("Content-Disposition", "attachment; filename=news_export.csv");
  res.send(csv);
});

app.get("/api/predictions", (req, res) => {
  const { limit, offset, page, pageSize } = paginate(req.query);
  const symbolId = req.query.symbolId ? Number(req.query.symbolId) : null;
  const runId = req.query.runId ? Number(req.query.runId) : null;

  const where = [];
  const params = { limit, offset };
  if (runId) {
    where.push("p.run_id = @runId");
    params.runId = runId;
  }
  if (symbolId) {
    where.push("p.symbol_id = @symbolId");
    params.symbolId = symbolId;
  }

  const whereClause = where.length ? `WHERE ${where.join(" AND ")}` : "";
  const rows = queryAll(
    `SELECT p.*, s.symbol, s.market
     FROM predictions p
     JOIN symbols s ON s.id = p.symbol_id
     ${whereClause}
     ORDER BY p.ref_date DESC
     LIMIT @limit OFFSET @offset`,
    params
  );
  const totalRow = queryOne(`SELECT COUNT(*) AS cnt FROM predictions p ${whereClause}`, params);

  res.json({ items: rows, total: totalRow?.cnt || 0, page, pageSize });
});

app.get("/api/predictions/export", (req, res) => {
  const symbolId = req.query.symbolId ? Number(req.query.symbolId) : null;
  const runId = req.query.runId ? Number(req.query.runId) : null;

  const where = [];
  const params = {};
  if (runId) {
    where.push("p.run_id = @runId");
    params.runId = runId;
  }
  if (symbolId) {
    where.push("p.symbol_id = @symbolId");
    params.symbolId = symbolId;
  }

  const whereClause = where.length ? `WHERE ${where.join(" AND ")}` : "";
  const rows = queryAll(
    `SELECT p.*, s.symbol, s.market
     FROM predictions p
     JOIN symbols s ON s.id = p.symbol_id
     ${whereClause}
     ORDER BY p.ref_date DESC`,
    params
  );
  const csv = stringify(rows, { header: true });
  res.setHeader("Content-Type", "text/csv");
  res.setHeader("Content-Disposition", "attachment; filename=predictions_export.csv");
  res.send(csv);
});

app.get("/api/metrics/price-vs-prediction", (req, res) => {
  const symbolId = req.query.symbolId ? Number(req.query.symbolId) : null;
  if (!symbolId) {
    return res.status(400).json({ error: "symbolId is required" });
  }
  const runId = req.query.runId ? Number(req.query.runId) : null;

  const prediction = runId
    ? queryOne("SELECT * FROM predictions WHERE symbol_id = @symbolId AND run_id = @runId ORDER BY ref_date DESC LIMIT 1", { symbolId, runId })
    : queryOne("SELECT * FROM predictions WHERE symbol_id = @symbolId ORDER BY ref_date DESC LIMIT 1", { symbolId });

  const refDate = prediction ? prediction.ref_date : null;
  let priceRows = [];
  if (refDate) {
    // Get 31 days starting from ref_date with OHLC data
    priceRows = queryAll(
      `SELECT trade_date, open, high, low, close, volume FROM price_daily
       WHERE symbol_id = @symbolId AND trade_date >= @refDate
       ORDER BY trade_date ASC
       LIMIT 31`,
      { symbolId, refDate }
    );
  }
  
  // If we don't have enough data from refDate, get the most recent 31 days
  if (priceRows.length < 10) {
    priceRows = queryAll(
      `SELECT trade_date, open, high, low, close, volume FROM price_daily
       WHERE symbol_id = @symbolId
       ORDER BY trade_date DESC
       LIMIT 31`,
      { symbolId }
    ).reverse();
  }
  if (priceRows.length < 1 && !prediction) {
    return res.json({ prediction: null, series: [] });
  }

  const ranges = prediction ? parseDailyRanges(prediction.prediction_text) : [];
  const basePrice = priceRows.length > 0 ? priceRows[0].close : 100;
  const series = [];
  
  for (let i = 0; i < priceRows.length; i += 1) {
    const row = priceRows[i];
    
    // Calculate predicted price range based on percentage changes from base price
    const range = ranges.find((r) => r.dayOffset === (i + 1));
    let predictedLower = null;
    let predictedUpper = null;
    
    if (range && basePrice) {
      predictedLower = basePrice * (1 + range.lower / 100);
      predictedUpper = basePrice * (1 + range.upper / 100);
    }
    
    series.push({
      date: row.trade_date,
      open: row.open,
      high: row.high,
      low: row.low,
      close: row.close,
      volume: row.volume,
      predictedLower: predictedLower,
      predictedUpper: predictedUpper
    });
  }

  res.json({ prediction, series });
});

app.get("/api/metrics/news", (req, res) => {
  const symbolId = req.query.symbolId ? Number(req.query.symbolId) : null;
  const runId = req.query.runId ? Number(req.query.runId) : null;

  if (!symbolId) {
    return res.status(400).json({ error: "symbolId is required" });
  }

  const params = { symbolId };
  
  let query;
  if (runId) {
    params.runId = runId;
    query = `SELECT n.id, n.title, n.publish_time, n.impact_score,
            COALESCE(s.sentiment_score, 0) as sentiment_score, s.reasoning
     FROM news n
     LEFT JOIN news_stock_sentiment s ON s.news_id = n.id AND s.symbol_id = @symbolId
     WHERE n.run_id = @runId
     ORDER BY n.impact_score DESC, n.publish_time DESC
     LIMIT 100`;
  } else {
    query = `SELECT n.id, n.title, n.publish_time, n.impact_score,
            COALESCE(s.sentiment_score, 0) as sentiment_score, s.reasoning
     FROM news n
     LEFT JOIN news_stock_sentiment s ON s.news_id = n.id AND s.symbol_id = @symbolId
     WHERE n.run_id = (SELECT MAX(id) FROM runs)
     ORDER BY n.impact_score DESC, n.publish_time DESC
     LIMIT 100`;
  }

  const rows = queryAll(query, params);
  res.json({ items: rows });
});

app.get("/api/predictions/by-runs", (req, res) => {
  const symbolId = req.query.symbolId ? Number(req.query.symbolId) : null;
  
  if (!symbolId) {
    return res.status(400).json({ error: "symbolId is required" });
  }

  // Get all predictions for the symbol grouped by run
  const predictions = queryAll(
    `SELECT p.*, r.run_at, r.ref_date as run_ref_date, s.symbol, s.market
     FROM predictions p
     JOIN runs r ON r.id = p.run_id
     JOIN symbols s ON s.id = p.symbol_id
     WHERE p.symbol_id = @symbolId
     ORDER BY r.id DESC, p.ref_date DESC`,
    { symbolId }
  );

  // Group by run_id
  const grouped = {};
  predictions.forEach(pred => {
    if (!grouped[pred.run_id]) {
      grouped[pred.run_id] = {
        run_id: pred.run_id,
        run_at: pred.run_at,
        run_ref_date: pred.run_ref_date,
        symbol: pred.symbol,
        market: pred.market,
        predictions: []
      };
    }
    grouped[pred.run_id].predictions.push({
      id: pred.id,
      ref_date: pred.ref_date,
      trend_label: pred.trend_label,
      predicted_range: pred.predicted_range,
      prediction_text: pred.prediction_text
    });
  });

  const items = Object.values(grouped);
  res.json({ items });
});

app.use((req, res) => {
  res.status(404).json({ error: "Not found" });
});

app.listen(PORT, () => {
  console.log(`Server listening on http://localhost:${PORT}`);
  console.log(`Using DB at ${DB_PATH}`);
});
