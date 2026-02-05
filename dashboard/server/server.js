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
    runs: queryOne("SELECT COUNT(*) AS cnt FROM runs")?.cnt || 0,
    symbols: queryOne("SELECT COUNT(*) AS cnt FROM symbols")?.cnt || 0,
    news: queryOne("SELECT COUNT(*) AS cnt FROM news")?.cnt || 0,
    predictions: queryOne("SELECT COUNT(*) AS cnt FROM predictions")?.cnt || 0,
    price_daily: queryOne("SELECT COUNT(*) AS cnt FROM price_daily")?.cnt || 0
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
  const items = queryAll("SELECT id, symbol, market FROM symbols ORDER BY symbol ASC");
  res.json(items);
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
    priceRows = queryAll(
      `SELECT trade_date, close FROM price_daily
       WHERE symbol_id = @symbolId AND trade_date >= @refDate
       ORDER BY trade_date ASC
       LIMIT 6`,
      { symbolId, refDate }
    );
  }
  if (priceRows.length < 2) {
    priceRows = queryAll(
      `SELECT trade_date, close FROM price_daily
       WHERE symbol_id = @symbolId
       ORDER BY trade_date DESC
       LIMIT 6`,
      { symbolId }
    ).reverse();
  }
  if (priceRows.length < 2 && !prediction) {
    return res.json({ prediction: null, series: [] });
  }

  const ranges = prediction ? parseDailyRanges(prediction.prediction_text) : [];
  const series = [];
  for (let i = 1; i < priceRows.length; i += 1) {
    const prev = priceRows[i - 1];
    const current = priceRows[i];
    const actualChange = prev.close ? ((current.close - prev.close) / prev.close) * 100 : null;
    const range = ranges.find((r) => r.dayOffset === i);
    series.push({
      dayOffset: i,
      date: current.trade_date,
      actualChangePct: actualChange,
      predictedLower: range ? range.lower : null,
      predictedUpper: range ? range.upper : null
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

  const where = ["s.symbol_id = @symbolId"];
  const params = { symbolId };
  if (runId) {
    where.push("s.run_id = @runId");
    params.runId = runId;
  }
  const whereClause = `WHERE ${where.join(" AND ")}`;

  const rows = queryAll(
    `SELECT n.id, n.title, n.publish_time, n.impact_score,
            s.sentiment_score, s.reasoning
     FROM news_stock_sentiment s
     JOIN news n ON n.id = s.news_id
     ${whereClause}
     ORDER BY n.publish_time DESC
     LIMIT 200`,
    params
  );
  res.json({ items: rows });
});

app.use((req, res) => {
  res.status(404).json({ error: "Not found" });
});

app.listen(PORT, () => {
  console.log(`Server listening on http://localhost:${PORT}`);
  console.log(`Using DB at ${DB_PATH}`);
});
