import React from 'react';

/**
 * Reusable horizontal bar chart displaying TreeSHAP feature contributions
 * for the XGBoost severity model (trained on synthetic benchmark data).
 */
export default function TreeSHAPBarChart({
  explanation,
  title = 'TreeSHAP feature contributions (XGBoost severity model, synthetic training data)',
}) {
  if (!explanation) {
    return (
      <div className="treeshap-card empty" data-testid="treeshap-chart-null">
        <h4 className="treeshap-title">{title}</h4>
        <p className="treeshap-muted">No TreeSHAP explanation available.</p>
      </div>
    );
  }

  const contributions = explanation.feature_contributions || [];

  if (contributions.length === 0) {
    return (
      <div className="treeshap-card empty" data-testid="treeshap-chart-empty">
        <h4 className="treeshap-title">{title}</h4>
        <p className="treeshap-muted">No feature contributions available.</p>
      </div>
    );
  }

  const maxAbs = Math.max(...contributions.map((c) => Math.abs(c.contribution || 0)), 0.001);

  return (
    <div className="treeshap-card" data-testid="treeshap-chart-populated">
      <div className="treeshap-header">
        <h4 className="treeshap-title">{title}</h4>
        <span className="treeshap-badge">
          {explanation.method || 'TreeSHAP'} ({explanation.output_space || 'log-odds margin'})
        </span>
      </div>
      <div style={{ fontSize: '11px', color: '#94a3b8', marginBottom: '8px' }}>
        Why did the AI pick this severity? <strong style={{ color: '#f87171' }}>+</strong> bars increase danger score; <strong style={{ color: '#34d399' }}>−</strong> bars lower risk.
      </div>

      {explanation.base_value !== undefined && (
        <div className="treeshap-meta">
          <span>Predicted Class: <strong>{explanation.predicted_class || 'UNKNOWN'}</strong></span>
          <span>Base Value (Prior): <strong>{Number(explanation.base_value).toFixed(4)}</strong></span>
          {explanation.raw_margin !== undefined && (
            <span>Model Margin: <strong>{Number(explanation.raw_margin).toFixed(4)}</strong></span>
          )}
        </div>
      )}

      <div className="treeshap-bars-list">
        {contributions.map((c, idx) => {
          const val = Number(c.contribution || 0);
          const isPositive = val >= 0;
          const pct = Math.min(100, (Math.abs(val) / maxAbs) * 100);

          return (
            <div key={idx} className="treeshap-bar-row" data-testid={`shap-row-${c.feature}`}>
              <div className="treeshap-label-col">
                <span className="treeshap-feature-name">{c.feature}</span>
                {c.value !== undefined && (
                  <span className="treeshap-feature-val">val: {String(c.value)}</span>
                )}
              </div>

              <div className="treeshap-track-col">
                <div className="treeshap-axis-center" />
                <div
                  className={`treeshap-bar-fill ${isPositive ? 'positive' : 'negative'}`}
                  style={{
                    width: `${pct * 0.5}%`,
                    left: isPositive ? '50%' : `${50 - pct * 0.5}%`,
                  }}
                />
              </div>

              <div className="treeshap-val-col">
                <span className={`treeshap-val-text ${isPositive ? 'text-pos' : 'text-neg'}`}>
                  {isPositive ? `+${val.toFixed(4)}` : val.toFixed(4)}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {explanation.narrative_summary && (
        <p className="treeshap-narrative">
          <strong>Narrative Summary:</strong> {explanation.narrative_summary}
        </p>
      )}
    </div>
  );
}
