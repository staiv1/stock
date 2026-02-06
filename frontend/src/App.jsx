import React, { useMemo, useState } from "react";

const defaultConfig = {
  model_type: "xgboost",
  ml_train_days: 120,
  ml_retrain_freq: 10,
  ml_min_samples: 500,
  ml_lookback_days: 5,
  ml_max_features: 15,
  model_risk_off_threshold: 0.0,
  model_stop_threshold: -0.01,
  max_positions: 5,
  min_hold: 2,
  max_hold: 5,
  min_score: 0.05,
  position_sizing: "score_weighted",
  stop_loss: 0.08,
  max_position_size: 0.25,
  max_correlation: 0.7,
  risk_window: 60,
  max_var_pct: 0.05,
  max_drawdown_limit: 0.3,
  max_drawdown_stop: 0.3,
  risk_reduction_factor: 0.5,
  commission_rate: 0.0003,
  stamp_tax: 0.001,
  slippage_bps: 5,
};

const presets = {
  Conservative: {
    ...defaultConfig,
    max_positions: 4,
    stop_loss: 0.06,
    max_position_size: 0.2,
    max_correlation: 0.5,
    max_drawdown_limit: 0.2,
    max_drawdown_stop: 0.25,
    risk_reduction_factor: 0.35,
    model_risk_off_threshold: 0.01,
    model_stop_threshold: 0.0,
  },
  Balanced: {
    ...defaultConfig,
  },
  Aggressive: {
    ...defaultConfig,
    max_positions: 7,
    stop_loss: 0.1,
    max_position_size: 0.3,
    max_correlation: 0.85,
    max_drawdown_limit: 0.4,
    max_drawdown_stop: 0.45,
    risk_reduction_factor: 0.7,
    model_risk_off_threshold: -0.01,
    model_stop_threshold: -0.03,
  },
};

function Field({ label, value, onChange, type = "number", step = "any", hint }) {
  return (
    <div className="field">
      <label>{label}</label>
      <input type={type} value={value} step={step} onChange={(event) => onChange(event.target.value)} />
      {hint ? <small>{hint}</small> : null}
    </div>
  );
}

function SelectField({ label, value, onChange, options, hint }) {
  return (
    <div className="field">
      <label>{label}</label>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </select>
      {hint ? <small>{hint}</small> : null}
    </div>
  );
}

function Sparkline({ points }) {
  if (!points || points.length < 2) {
    return <div className="sparkline-empty">暂无数据</div>;
  }

  const width = 240;
  const height = 64;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const step = width / (points.length - 1);
  const path = points
    .map((value, index) => {
      const x = index * step;
      const y = height - ((value - min) / range) * height;
      return `${index === 0 ? "M" : "L"}${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(" ");

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className="sparkline">
      <path d={path} fill="none" stroke="url(#spark)" strokeWidth="2.2" />
      <defs>
        <linearGradient id="spark" x1="0" x2="1">
          <stop offset="0%" stopColor="#ff8d4d" />
          <stop offset="100%" stopColor="#2fb4aa" />
        </linearGradient>
      </defs>
    </svg>
  );
}

function LineChart({ title, points, valueKey, colorStops, height = 180 }) {
  if (!points || points.length < 2) {
    return (
      <div className="chart-card">
        <div className="chart-title">{title}</div>
        <div className="chart-empty">暂无数据</div>
      </div>
    );
  }

  const width = 640;
  const values = points.map((point) => point[valueKey]);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const step = width / (values.length - 1);

  const path = values
    .map((value, index) => {
      const x = index * step;
      const y = height - ((value - min) / range) * height;
      return `${index === 0 ? "M" : "L"}${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(" ");

  const area = `${path} L ${width} ${height} L 0 ${height} Z`;

  return (
    <div className="chart-card">
      <div className="chart-title">{title}</div>
      <svg viewBox={`0 0 ${width} ${height}`} className="chart">
        <defs>
          <linearGradient id={`${valueKey}-stroke`} x1="0" x2="1">
            <stop offset="0%" stopColor={colorStops[0]} />
            <stop offset="100%" stopColor={colorStops[1]} />
          </linearGradient>
          <linearGradient id={`${valueKey}-fill`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={colorStops[0]} stopOpacity="0.3" />
            <stop offset="100%" stopColor={colorStops[1]} stopOpacity="0.05" />
          </linearGradient>
        </defs>
        <path d={area} fill={`url(#${valueKey}-fill)`} />
        <path d={path} fill="none" stroke={`url(#${valueKey}-stroke)`} strokeWidth="2.5" />
      </svg>
      <div className="chart-range">
        <span>最小: {min.toFixed(3)}</span>
        <span>最大: {max.toFixed(3)}</span>
      </div>
    </div>
  );
}

function Histogram({ title, values, bins = 16 }) {
  if (!values || values.length === 0) {
    return (
      <div className="chart-card">
        <div className="chart-title">{title}</div>
        <div className="chart-empty">暂无数据</div>
      </div>
    );
  }

  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const step = range / bins;
  const counts = Array.from({ length: bins }, () => 0);

  values.forEach((value) => {
    const idx = Math.min(bins - 1, Math.floor((value - min) / step));
    counts[idx] += 1;
  });

  const maxCount = Math.max(...counts);

  return (
    <div className="chart-card">
      <div className="chart-title">{title}</div>
      <div className="histogram">
        {counts.map((count, idx) => (
          <div key={`${title}-${idx}`} className="bar">
            <div
              className="bar-inner"
              style={{ height: `${(count / maxCount) * 100}%` }}
            />
          </div>
        ))}
      </div>
      <div className="chart-range">
        <span>最小: {min.toFixed(2)}%</span>
        <span>最大: {max.toFixed(2)}%</span>
      </div>
    </div>
  );
}

export default function App() {
  const [config, setConfig] = useState(defaultConfig);
  const [presetName, setPresetName] = useState("Balanced");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [history, setHistory] = useState([]);
  const [defaultSaved, setDefaultSaved] = useState(false);
  const [jsonInput, setJsonInput] = useState("");
  const [jsonStatus, setJsonStatus] = useState("");
  const [signals, setSignals] = useState([]);
  const [signalsDate, setSignalsDate] = useState("");
  const [signalsLoading, setSignalsLoading] = useState(false);
  const [sectorTrends, setSectorTrends] = useState([]);
  const [signalsNote, setSignalsNote] = useState("");

  const warning = useMemo(() => {
    const warnings = [];
    if (config.max_drawdown_stop > config.max_drawdown_limit) {
      warnings.push("强制止损阈值高于回撤限制，请下调。");
    }
    if (config.max_position_size > 0.4) {
      warnings.push("单股仓位超过40%过于集中。");
    }
    if (config.risk_reduction_factor > 0.8) {
      warnings.push("降风险比例过高，建议0.6或更低。");
    }
    return warnings.join(" ");
  }, [config]);

  const update = (key, rawValue, parser = parseFloat) => {
    const value = parser(rawValue);
    setConfig((prev) => ({ ...prev, [key]: value }));
  };

  const formatPct = (value, digits = 2) => {
    const num = Number(value);
    if (!Number.isFinite(num)) {
      return "--";
    }
    return `${(num * 100).toFixed(digits)}%`;
  };

  const formatRatio = (value, digits = 2) => {
    const num = Number(value);
    if (!Number.isFinite(num)) {
      return "--";
    }
    return `${num.toFixed(digits)}x`;
  };

  const toneForLabel = (label) => {
    if (["看好", "上行", "强势"].includes(label)) {
      return "positive";
    }
    if (["谨慎", "下行", "转弱"].includes(label)) {
      return "negative";
    }
    return "neutral";
  };

  const runBacktest = async () => {
    setRunning(true);
    setError("");
    try {
      const response = await fetch("http://localhost:8000/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(config),
      });
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload?.error || "回测失败");
      }
      setResult(payload);
      await loadHistory();
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const loadHistory = async () => {
    try {
      const response = await fetch("http://localhost:8000/api/runs");
      const payload = await response.json();
      if (response.ok) {
        setHistory(payload.runs || []);
      }
    } catch (err) {
      setHistory([]);
    }
  };

  const loadDefault = async () => {
    try {
      const response = await fetch("http://localhost:8000/api/default");
      const payload = await response.json();
      if (response.ok && payload.default_config && Object.keys(payload.default_config).length > 0) {
        setConfig((prev) => ({ ...prev, ...payload.default_config }));
      }
    } catch (err) {
      // Ignore loading defaults on failure.
    }
  };

  const saveDefault = async (candidate) => {
    setDefaultSaved(false);
    try {
      const response = await fetch("http://localhost:8000/api/default", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(candidate),
      });
      if (!response.ok) {
        const payload = await response.json();
        throw new Error(payload?.error || "保存默认参数失败");
      }
      setDefaultSaved(true);
      setTimeout(() => setDefaultSaved(false), 1500);
    } catch (err) {
      setError(err.message);
    }
  };

  const applyPreset = (name) => {
    setPresetName(name);
    setConfig(presets[name]);
  };

  const exportConfig = () => {
    const blob = new Blob([JSON.stringify(config, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "quant-config.json";
    link.click();
    URL.revokeObjectURL(url);
  };

  const applyJsonInput = () => {
    setJsonStatus("");
    try {
      const parsed = JSON.parse(jsonInput);
      setConfig((prev) => ({ ...prev, ...parsed }));
      setJsonStatus("已应用 JSON 参数");
      setTimeout(() => setJsonStatus(""), 1500);
    } catch (err) {
      setJsonStatus("JSON 格式错误");
    }
  };

  const fillJsonTemplate = () => {
    setJsonInput(JSON.stringify(config, null, 2));
  };

  const loadSignals = async () => {
    setSignalsLoading(true);
    try {
      const response = await fetch("http://localhost:8000/api/signals", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(config),
      });
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload?.error || "信号生成失败");
      }
      setSignals(payload.candidates || []);
      setSignalsDate(payload.as_of || "");
      setSectorTrends(payload.sector_trends || []);
      setSignalsNote(payload.note || "");
    } catch (err) {
      setError(err.message);
    } finally {
      setSignalsLoading(false);
    }
  };

  const curvePoints = result?.equity_curve?.map((point) => point.equity_curve) ?? [];
  const chartPoints = result?.equity_curve ?? [];
  const tradeMetrics = result?.trade_metrics;
  const tradeReturns = result?.trade_returns ?? [];
  const trades = result?.trades ?? [];

  const signalSummary = useMemo(() => {
    if (!signals.length) {
      return null;
    }
    const scores = signals.map((row) => Number(row.score)).filter(Number.isFinite);
    const avgScore = scores.length ? scores.reduce((sum, value) => sum + value, 0) / scores.length : null;
    const ret5s = signals.map((row) => Number(row.ret_5)).filter(Number.isFinite);
    const avgRet5 = ret5s.length ? ret5s.reduce((sum, value) => sum + value, 0) / ret5s.length : null;
    const bullish = signals.filter((row) => row.view === "看好").length;
    return {
      count: signals.length,
      avgScore,
      avgRet5,
      bullish,
    };
  }, [signals]);

  React.useEffect(() => {
    loadHistory();
    loadDefault();
  }, []);

  return (
    <div className="page">
      <header className="hero-header">
        <div className="hero-main">
          <div className="hero-eyebrow">量化策略实验室</div>
          <h1>参数调优台</h1>
          <p>本地调参面板。通过 API 运行回测并即时查看结果。</p>
          <div className="hero-actions">
            <button className="btn" onClick={runBacktest} disabled={running}>
              {running ? "回测中..." : "运行回测"}
            </button>
            <button className="btn secondary" onClick={exportConfig}>
              导出参数 JSON
            </button>
            <button className="btn secondary" onClick={() => saveDefault(config)}>
              {defaultSaved ? "默认参数已保存" : "设为默认参数"}
            </button>
          </div>
          {error ? <div className="warn">{error}</div> : null}
        </div>
        <div className="hero-side">
          <div className="status">
            <div className="chip">
              <span>模型</span>
              <strong>{config.model_type}</strong>
            </div>
            <div className="chip">
              <span>最大回撤</span>
              <strong>{Math.round(config.max_drawdown_limit * 100)}%</strong>
            </div>
            <div className="chip">
              <span>单股上限</span>
              <strong>{Math.round(config.max_position_size * 100)}%</strong>
            </div>
          </div>
        </div>
      </header>

      <main className="dashboard">
        <section className="overview">
          <div className="result-card">
            <div className="result-title">最新结果</div>
            {result ? (
              <>
                <div className="result-grid">
                  <div>
                    <span>最终价值</span>
                    <strong>{result.stats.final_value.toFixed(2)}</strong>
                  </div>
                  <div>
                    <span>总收益率</span>
                    <strong>{result.stats.total_return_pct.toFixed(2)}%</strong>
                  </div>
                  <div>
                    <span>最大回撤</span>
                    <strong>{result.stats.max_drawdown_pct.toFixed(2)}%</strong>
                  </div>
                </div>
                <Sparkline points={curvePoints} />
                <div className="applied-config">
                  <span>本次生效参数</span>
                  <pre>{JSON.stringify(result.applied_config, null, 2)}</pre>
                </div>
              </>
            ) : (
              <div className="result-empty">尚未运行回测</div>
            )}
          </div>
        </section>

        <div className="layout-grid">
          <div className="stack">
            <div className="section">
              <div className="section-header">
                <h2>当前配置</h2>
                <span className="badge">参数</span>
              </div>
              <div className="overview-metrics">
                <div>
                  <span>最大持仓</span>
                  <strong>{config.max_positions}</strong>
                </div>
                <div>
                  <span>最小评分</span>
                  <strong>{config.min_score.toFixed(2)}</strong>
                </div>
                <div>
                  <span>止损阈值</span>
                  <strong>{Math.round(config.stop_loss * 100)}%</strong>
                </div>
                <div>
                  <span>风险窗口</span>
                  <strong>{config.risk_window}天</strong>
                </div>
              </div>
            </div>

        <div className="section">
          <div className="section-header">
            <h2>模型控制</h2>
            <span className="badge">模型</span>
          </div>
          <div className="grid">
            <SelectField
              label="模型类型"
              value={config.model_type}
              onChange={(value) => setConfig((prev) => ({ ...prev, model_type: value }))}
              options={["composite", "xgboost"]}
              hint="选择打分模型。"
            />
            <Field label="训练窗口(天)" value={config.ml_train_days} onChange={(value) => update("ml_train_days", value)} />
            <Field label="重训频率(天)" value={config.ml_retrain_freq} onChange={(value) => update("ml_retrain_freq", value)} />
            <Field label="最小样本数" value={config.ml_min_samples} onChange={(value) => update("ml_min_samples", value)} />
            <Field label="预测周期(天)" value={config.ml_lookback_days} onChange={(value) => update("ml_lookback_days", value)} />
            <Field label="最大特征数" value={config.ml_max_features} onChange={(value) => update("ml_max_features", value)} />
            <Field
              label="模型降风险阈值"
              value={config.model_risk_off_threshold}
              onChange={(value) => update("model_risk_off_threshold", value)}
            />
            <Field
              label="模型停手阈值"
              value={config.model_stop_threshold}
              onChange={(value) => update("model_stop_threshold", value)}
            />
          </div>
        </div>

        <div className="section">
          <div className="section-header">
            <h2>风控约束</h2>
            <span className="badge">风控</span>
          </div>
          <div className="grid">
            <Field label="最大回撤限制" value={config.max_drawdown_limit} onChange={(value) => update("max_drawdown_limit", value)} />
            <Field label="回撤强制止损" value={config.max_drawdown_stop} onChange={(value) => update("max_drawdown_stop", value)} />
            <Field label="最大VaR比例" value={config.max_var_pct} onChange={(value) => update("max_var_pct", value)} />
            <Field label="风险窗口" value={config.risk_window} onChange={(value) => update("risk_window", value)} />
            <Field label="降风险比例" value={config.risk_reduction_factor} onChange={(value) => update("risk_reduction_factor", value)} />
            <Field label="单股最大仓位" value={config.max_position_size} onChange={(value) => update("max_position_size", value)} />
            <Field label="最大相关性" value={config.max_correlation} onChange={(value) => update("max_correlation", value)} />
            <Field label="止损比例" value={config.stop_loss} onChange={(value) => update("stop_loss", value)} />
          </div>
        </div>

        <div className="section">
          <div className="section-header">
            <h2>持仓与执行</h2>
            <span className="badge">执行</span>
          </div>
          <div className="grid">
            <Field label="最大持仓数" value={config.max_positions} onChange={(value) => update("max_positions", value)} />
            <Field label="最小持有天数" value={config.min_hold} onChange={(value) => update("min_hold", value)} />
            <Field label="最大持有天数" value={config.max_hold} onChange={(value) => update("max_hold", value)} />
            <Field label="最小入场分数" value={config.min_score} onChange={(value) => update("min_score", value)} />
            <SelectField
              label="仓位分配方式"
              value={config.position_sizing}
              onChange={(value) => setConfig((prev) => ({ ...prev, position_sizing: value }))}
              options={["equal", "score_weighted"]}
            />
            <Field label="佣金比例" value={config.commission_rate} onChange={(value) => update("commission_rate", value)} />
            <Field label="印花税" value={config.stamp_tax} onChange={(value) => update("stamp_tax", value)} />
            <Field label="滑点(bps)" value={config.slippage_bps} onChange={(value) => update("slippage_bps", value)} />
          </div>
        </div>

        <div className="section">
          <div className="section-header">
            <h2>预设方案</h2>
            <span className="badge">常用</span>
          </div>
          <div className="actions">
            {Object.keys(presets).map((name) => (
              <button
                key={name}
                className={`btn ${presetName === name ? "" : "secondary"}`}
                onClick={() => applyPreset(name)}
              >
                {name === "Conservative" ? "保守" : name === "Balanced" ? "均衡" : "激进"}
              </button>
            ))}
          </div>
          {warning ? <div className="warn">{warning}</div> : null}
        </div>

        <div className="section">
          <div className="section-header">
            <h2>参数 JSON</h2>
            <span className="badge">JSON</span>
          </div>
          <pre className="json">{JSON.stringify(config, null, 2)}</pre>
        </div>

        <div className="section">
          <div className="section-header">
            <h2>JSON 快速编辑</h2>
            <span className="badge">输入</span>
          </div>
          <textarea
            className="json-input"
            value={jsonInput}
            onChange={(event) => setJsonInput(event.target.value)}
            placeholder="粘贴 JSON 后点击应用"
          />
          <div className="actions">
            <button className="btn" onClick={applyJsonInput}>
              应用 JSON
            </button>
            <button className="btn secondary" onClick={fillJsonTemplate}>
              填充当前配置
            </button>
            {jsonStatus ? <div className="json-status">{jsonStatus}</div> : null}
          </div>
        </div>

          </div>
          <div className="stack">
        <div className="section">
          <div className="section-header">
            <h2>研究信号</h2>
            <span className="badge">研究</span>
          </div>
          <div className="actions">
            <button className="btn" onClick={loadSignals} disabled={signalsLoading}>
              {signalsLoading ? "生成中..." : "生成最新信号"}
            </button>
            {signalsDate ? <div className="json-status">日期: {signalsDate}</div> : null}
          </div>
          {signalSummary ? (
            <div className="signal-summary">
              <div className="summary-card">
                <span>候选数量</span>
                <strong>{signalSummary.count}</strong>
              </div>
              <div className="summary-card">
                <span>平均评分</span>
                <strong>{signalSummary.avgScore?.toFixed(3) ?? "--"}</strong>
              </div>
              <div className="summary-card">
                <span>5日均涨幅</span>
                <strong>{formatPct(signalSummary.avgRet5)}</strong>
              </div>
              <div className="summary-card">
                <span>看好占比</span>
                <strong>{signalSummary.count ? `${Math.round((signalSummary.bullish / signalSummary.count) * 100)}%` : "--"}</strong>
              </div>
            </div>
          ) : null}
          <div className="signal-board">
            <div className="signal-block">
              <div className="signal-block-title">板块趋势</div>
              {sectorTrends.length === 0 ? (
                <div className="result-empty">暂无板块趋势</div>
              ) : (
                <div className="sector-table">
                  <div className="sector-row sector-head">
                    <span>板块</span>
                    <span>趋势</span>
                    <span>看好</span>
                    <span>5日均涨幅</span>
                    <span>20日均涨幅</span>
                    <span>上涨占比</span>
                    <span>覆盖</span>
                  </div>
                  {sectorTrends.map((row, index) => (
                    <div key={`${row.industry}-${index}`} className="sector-row">
                      <span>{row.industry}</span>
                      <span className={`signal-pill ${toneForLabel(row.trend)}`}>{row.trend}</span>
                      <span className={`signal-pill ${toneForLabel(row.outlook)}`}>{row.outlook}</span>
                      <span>{formatPct(row.avg_ret_5)}</span>
                      <span>{formatPct(row.avg_ret_20)}</span>
                      <span>{Number.isFinite(Number(row.breadth_5)) ? `${Math.round(row.breadth_5 * 100)}%` : "--"}</span>
                      <span>{row.stock_count ?? "--"}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="signal-block">
              <div className="signal-block-title">最新信号</div>
              {signals.length === 0 ? (
                <div className="result-empty">暂无信号。</div>
              ) : (
                <div className="signal-table">
                  <div className="signal-row signal-head">
                    <span>代码</span>
                    <span>名称</span>
                    <span>板块</span>
                    <span>评分</span>
                    <span>涨跌</span>
                    <span>量能/RSI</span>
                    <span>趋势/观点</span>
                  </div>
                  {signals.map((row, index) => (
                    <div key={`${row.ts_code}-${index}`} className="signal-row">
                      <span>{row.ts_code}</span>
                      <span>{row.name || "--"}</span>
                      <span>{row.industry || "--"}</span>
                      <span>{Number.isFinite(Number(row.score)) ? Number(row.score).toFixed(4) : "--"}</span>
                      <span className="signal-metrics">
                        <em>1日 {formatPct(row.ret_1)}</em>
                        <em>5日 {formatPct(row.ret_5)}</em>
                        <em>20日 {formatPct(row.ret_20)}</em>
                      </span>
                      <span className="signal-metrics">
                        <em>量能 {formatRatio(row.vol_ratio_20)}</em>
                        <em>RSI {Number.isFinite(Number(row.rsi)) ? Number(row.rsi).toFixed(1) : "--"}</em>
                      </span>
                      <span className="signal-tags">
                        <em className={`signal-pill ${toneForLabel(row.trend)}`}>{row.trend}</em>
                        <em className={`signal-pill ${toneForLabel(row.view)}`}>{row.view}</em>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
          {signalsNote ? <div className="signal-note">{signalsNote}</div> : null}
          <div className="signal-note">仅用于研究，非投资建议。</div>
        </div>

        <div className="section">
          <div className="section-header">
            <h2>结果可视化</h2>
            <span className="badge">图表</span>
          </div>
          <div className="chart-grid">
            <LineChart
              title="净值曲线"
              points={chartPoints}
              valueKey="equity_curve"
              colorStops={["#f2b84b", "#2fb4aa"]}
            />
            <LineChart
              title="总资产"
              points={chartPoints}
              valueKey="total_value"
              colorStops={["#d86b4d", "#8cb7ff"]}
            />
            <LineChart
              title="回撤"
              points={chartPoints}
              valueKey="drawdown"
              colorStops={["#c63f3f", "#f2b84b"]}
            />
            <Histogram title="交易收益分布" values={tradeReturns} />
          </div>
        </div>

        <div className="section">
          <div className="section-header">
            <h2>交易统计</h2>
            <span className="badge">交易</span>
          </div>
          {tradeMetrics ? (
            <div className="metrics-grid">
              <div>
                <span>总交易数</span>
                <strong>{tradeMetrics.total_trades}</strong>
              </div>
              <div>
                <span>胜率</span>
                <strong>{tradeMetrics.win_rate_pct.toFixed(2)}%</strong>
              </div>
              <div>
                <span>平均盈利</span>
                <strong>{tradeMetrics.avg_win_pct.toFixed(2)}%</strong>
              </div>
              <div>
                <span>平均亏损</span>
                <strong>{tradeMetrics.avg_loss_pct.toFixed(2)}%</strong>
              </div>
              <div>
                <span>盈亏比</span>
                <strong>{tradeMetrics.profit_factor.toFixed(2)}</strong>
              </div>
              <div>
                <span>平均持有天数</span>
                <strong>{tradeMetrics.avg_hold_days.toFixed(2)}</strong>
              </div>
              <div>
                <span>最大盈利</span>
                <strong>{tradeMetrics.max_win_pct.toFixed(2)}%</strong>
              </div>
              <div>
                <span>最大亏损</span>
                <strong>{tradeMetrics.max_loss_pct.toFixed(2)}%</strong>
              </div>
            </div>
          ) : (
            <div className="result-empty">运行回测后显示交易统计。</div>
          )}
        </div>

        <div className="section">
          <div className="section-header">
            <h2>回测历史</h2>
            <span className="badge">已保存</span>
          </div>
          {history.length === 0 ? (
            <div className="result-empty">暂无历史记录。</div>
          ) : (
            <div className="history-table">
              <div className="history-row history-head">
                <span>时间(UTC)</span>
                <span>最终价值</span>
                <span>总收益率</span>
                <span>最大回撤</span>
              </div>
              {history
                .slice()
                .reverse()
                .map((run, index) => (
                  <div key={`${run.timestamp}-${index}`} className="history-row">
                    <span>{run.timestamp.replace("T", " ").replace("Z", "")}</span>
                    <span>{Number(run.stats.final_value).toFixed(2)}</span>
                    <span>{Number(run.stats.total_return_pct).toFixed(2)}%</span>
                    <span>{Number(run.stats.max_drawdown_pct).toFixed(2)}%</span>
                    <span className="history-actions">
                      <button className="mini" onClick={() => setConfig((prev) => ({ ...prev, ...run.config }))}>
                        加载
                      </button>
                      <button className="mini" onClick={() => saveDefault(run.config)}>
                        设为默认
                      </button>
                    </span>
                  </div>
                ))}
            </div>
          )}
        </div>

        <div className="section">
          <div className="section-header">
            <h2>交易明细</h2>
            <span className="badge">明细</span>
          </div>
          {trades.length === 0 ? (
            <div className="result-empty">暂无交易明细。</div>
          ) : (
            <div className="trade-container">
              <div className="trade-table-wrapper">
                <div className="trade-table">
                  <div className="trade-row trade-head">
                    <span>代码</span>
                    <span>买入日</span>
                    <span>卖出日</span>
                    <span>持有</span>
                    <span>盈亏</span>
                    <span>收益率</span>
                  </div>
                  {trades.map((trade, index) => (
                    <div key={`${trade.ts_code}-${trade.entry_date}-${index}`} className="trade-row">
                      <span>{trade.ts_code}</span>
                      <span>{String(trade.entry_date).slice(0, 10)}</span>
                      <span>{String(trade.exit_date).slice(0, 10)}</span>
                      <span>{trade.holding_days}</span>
                      <span>{Number(trade.pnl).toFixed(2)}</span>
                      <span>{Number(trade.return_pct).toFixed(2)}%</span>
                    </div>
                  ))}
                </div>
              </div>
              <div className="position-summary">
                <h3>最后持仓情况</h3>
                {result && result.positions && result.positions > 0 ? (
                  <div className="position-details">
                    <p>当前持仓数: {result.positions}</p>
                    <p>当前现金: {result.cash?.toFixed(2) || '0.00'}</p>
                    <p>总资产: {result.total_value?.toFixed(2) || '0.00'}</p>
                  </div>
                ) : (
                  <p>暂无持仓</p>
                )}
              </div>
            </div>
          )}
        </div>
          </div>
        </div>
      </main>
    </div>
  );
}
