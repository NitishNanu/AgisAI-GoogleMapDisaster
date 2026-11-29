import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import TreeSHAPBarChart from '../components/Common/TreeSHAPBarChart';

describe('TreeSHAPBarChart Component', () => {
  it('renders null fallback state when explanation is null or undefined', () => {
    const { rerender } = render(<TreeSHAPBarChart explanation={null} />);
    expect(screen.getByTestId('treeshap-chart-null')).toBeInTheDocument();
    expect(screen.getByText(/No TreeSHAP explanation available/i)).toBeInTheDocument();
    expect(screen.getByText(/TreeSHAP feature contributions/i)).toBeInTheDocument();

    rerender(<TreeSHAPBarChart explanation={undefined} />);
    expect(screen.getByTestId('treeshap-chart-null')).toBeInTheDocument();
  });

  it('renders empty fallback when feature_contributions is empty array', () => {
    const emptyExplanation = {
      method: 'TreeSHAP',
      output_space: 'log-odds margin',
      feature_contributions: [],
    };

    render(<TreeSHAPBarChart explanation={emptyExplanation} />);
    expect(screen.getByTestId('treeshap-chart-empty')).toBeInTheDocument();
    expect(screen.getByText(/No feature contributions available/i)).toBeInTheDocument();
  });

  it('renders populated horizontal bar chart with positive and negative contributions, feature names, and values', () => {
    const populatedExplanation = {
      method: 'TreeSHAP',
      output_space: 'log-odds margin',
      predicted_class: 'HIGH',
      base_value: 0.6269,
      raw_margin: 0.7346,
      feature_contributions: [
        {
          feature: 'estimated_casualties',
          value: 25,
          contribution: 0.4215,
          abs_contribution: 0.4215,
        },
        {
          feature: 'wind_speed_kmh',
          value: 45.0,
          contribution: -0.1820,
          abs_contribution: 0.1820,
        },
        {
          feature: 'affected_radius_meters',
          value: 1200,
          contribution: 0.0950,
          abs_contribution: 0.0950,
        },
      ],
      narrative_summary: 'Primary factors identified by TreeSHAP: estimated_casualties (25), wind_speed_kmh (45.0).',
    };

    render(<TreeSHAPBarChart explanation={populatedExplanation} />);

    expect(screen.getByTestId('treeshap-chart-populated')).toBeInTheDocument();
    expect(screen.getByText(/TreeSHAP \(log-odds margin\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Predicted Class:/i)).toBeInTheDocument();
    expect(screen.getByText('HIGH')).toBeInTheDocument();
    expect(screen.getByText('0.6269')).toBeInTheDocument();
    expect(screen.getByText('0.7346')).toBeInTheDocument();

    // Check features and values
    expect(screen.getByText('estimated_casualties')).toBeInTheDocument();
    expect(screen.getByText('val: 25')).toBeInTheDocument();
    expect(screen.getByText('+0.4215')).toBeInTheDocument();

    expect(screen.getByText('wind_speed_kmh')).toBeInTheDocument();
    expect(screen.getByText('val: 45')).toBeInTheDocument();
    expect(screen.getByText('-0.1820')).toBeInTheDocument();

    expect(screen.getByText('affected_radius_meters')).toBeInTheDocument();
    expect(screen.getByText('val: 1200')).toBeInTheDocument();
    expect(screen.getByText('+0.0950')).toBeInTheDocument();

    // Check narrative
    expect(screen.getByText(/Primary factors identified by TreeSHAP/i)).toBeInTheDocument();
  });
});
