import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import AnalyticsDashboard from '../components/Analytics/AnalyticsDashboard';

const mockAnalyticsService = vi.hoisted(() => ({
  getDashboardMetrics: vi.fn(),
  getIncidentsByType: vi.fn(),
  getIncidentsBySeverity: vi.fn(),
  getIncidentsByStatus: vi.fn(),
  getResourceUtilization: vi.fn(),
  getHospitalAudit: vi.fn(),
  exportIncidentsCSV: vi.fn(),
  getIncidentAAR: vi.fn(),
}));

const mockIncidentService = vi.hoisted(() => ({
  downloadIncidentPdf: vi.fn(),
}));

vi.mock('../services/analyticsService', () => ({
  default: mockAnalyticsService,
  analyticsService: mockAnalyticsService,
}));

vi.mock('../services/incidentService', () => ({
  default: mockIncidentService,
  incidentService: mockIncidentService,
}));

const mockDashboardData = {
  active_incidents: 8,
  critical_incidents: 3,
  available_rescue_teams: 12,
  available_hospital_beds: 45,
  hospital_bed_utilization_rate: 0.76,
  hospital_icu_utilization_rate: 0.88,
};

const mockByTypeData = [
  { type: 'FIRE', count: 12 },
  { type: 'FLOOD', count: 8 },
  { type: 'EARTHQUAKE', count: 4 },
];

const mockBySeverityData = [
  { severity: 'CRITICAL', count: 6 },
  { severity: 'HIGH', count: 10 },
  { severity: 'MEDIUM', count: 5 },
  { severity: 'LOW', count: 3 },
];

const mockByStatusData = [
  { status: 'ACTIVE', count: 8 },
  { status: 'RESOLVED', count: 16 },
];

const mockResourcesData = {
  available_teams: 12,
  dispatched_teams: 8,
  total_teams: 20,
  fleet_dispatch_rate: 40,
};

const mockHospitalsData = {
  total_facilities: 5,
  critical_facilities: 1,
  total_beds: 250,
  occupied_beds: 190,
  total_icu: 40,
  occupied_icu: 32,
};

describe('AnalyticsDashboard Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders loading indicator while telemetry is fetching', () => {
    mockAnalyticsService.getDashboardMetrics.mockReturnValue(new Promise(() => {}));
    mockAnalyticsService.getIncidentsByType.mockReturnValue(new Promise(() => {}));
    mockAnalyticsService.getIncidentsBySeverity.mockReturnValue(new Promise(() => {}));
    mockAnalyticsService.getIncidentsByStatus.mockReturnValue(new Promise(() => {}));
    mockAnalyticsService.getResourceUtilization.mockReturnValue(new Promise(() => {}));
    mockAnalyticsService.getHospitalAudit.mockReturnValue(new Promise(() => {}));

    render(<AnalyticsDashboard />);
    expect(screen.getByText(/Loading operational analytics/i)).toBeInTheDocument();
  });

  it('renders KPI metrics and cards when telemetry is loaded', async () => {
    mockAnalyticsService.getDashboardMetrics.mockResolvedValueOnce(mockDashboardData);
    mockAnalyticsService.getIncidentsByType.mockResolvedValueOnce(mockByTypeData);
    mockAnalyticsService.getIncidentsBySeverity.mockResolvedValueOnce(mockBySeverityData);
    mockAnalyticsService.getIncidentsByStatus.mockResolvedValueOnce(mockByStatusData);
    mockAnalyticsService.getResourceUtilization.mockResolvedValueOnce(mockResourcesData);
    mockAnalyticsService.getHospitalAudit.mockResolvedValueOnce(mockHospitalsData);

    render(<AnalyticsDashboard />);

    await waitFor(() => {
      expect(screen.getByText(/Operational Analytics/i)).toBeInTheDocument();
      expect(screen.getByText('Active Incidents')).toBeInTheDocument();
      expect(screen.getByText('Critical Incidents')).toBeInTheDocument();
      expect(screen.getByText('Teams Available')).toBeInTheDocument();
      expect(screen.getByText('Hospital Beds')).toBeInTheDocument();
    });
  });

  it('renders CSV Export button and triggers export handler on click', async () => {
    mockAnalyticsService.getDashboardMetrics.mockResolvedValueOnce(mockDashboardData);
    mockAnalyticsService.getIncidentsByType.mockResolvedValueOnce(mockByTypeData);
    mockAnalyticsService.getIncidentsBySeverity.mockResolvedValueOnce(mockBySeverityData);
    mockAnalyticsService.getIncidentsByStatus.mockResolvedValueOnce(mockByStatusData);
    mockAnalyticsService.getResourceUtilization.mockResolvedValueOnce(mockResourcesData);
    mockAnalyticsService.getHospitalAudit.mockResolvedValueOnce(mockHospitalsData);

    const blob = new Blob(['id,type,severity\n1,FIRE,CRITICAL\n'], { type: 'text/csv' });
    mockAnalyticsService.exportIncidentsCSV.mockResolvedValueOnce(blob);

    render(<AnalyticsDashboard />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Export CSV/i })).toBeInTheDocument();
    });

    const exportBtn = screen.getByRole('button', { name: /Export CSV/i });
    fireEvent.click(exportBtn);

    await waitFor(() => {
      expect(mockAnalyticsService.exportIncidentsCSV).toHaveBeenCalled();
    });
  });

  it('renders AAR trigger button for resolved incidents and opens AAR modal', async () => {
    mockAnalyticsService.getDashboardMetrics.mockResolvedValueOnce(mockDashboardData);
    mockAnalyticsService.getIncidentsByType.mockResolvedValueOnce(mockByTypeData);
    mockAnalyticsService.getIncidentsBySeverity.mockResolvedValueOnce(mockBySeverityData);
    mockAnalyticsService.getIncidentsByStatus.mockResolvedValueOnce(mockByStatusData);
    mockAnalyticsService.getResourceUtilization.mockResolvedValueOnce(mockResourcesData);
    mockAnalyticsService.getHospitalAudit.mockResolvedValueOnce(mockHospitalsData);

    mockAnalyticsService.getIncidentAAR.mockResolvedValueOnce({
      incident_id: 101,
      title: 'Structural Fire Sector 4',
      resolution_time_minutes: 24,
      score: 91,
      timeline_summary: 'Units dispatched in 2 minutes; evacuated 45 citizens.',
      recommendations: ['Maintain secondary perimeter on adjacent blocks.'],
    });

    const mockDisasters = [
      { id: 101, title: 'Structural Fire Sector 4', status: 'RESOLVED', disaster_type: 'FIRE', severity: 'HIGH' }
    ];

    render(<AnalyticsDashboard disasters={mockDisasters} />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /View AAR/i })).toBeInTheDocument();
    });

    const aarBtn = screen.getByRole('button', { name: /View AAR/i });
    fireEvent.click(aarBtn);

    await waitFor(() => {
      expect(screen.getByText(/After-Action Review \(Incident #101\)/i)).toBeInTheDocument();
    });

    const pdfBtn = screen.getByRole('button', { name: /Export ICS Report \(PDF\)/i });
    expect(pdfBtn).toBeInTheDocument();
    fireEvent.click(pdfBtn);

    await waitFor(() => {
      expect(mockIncidentService.downloadIncidentPdf).toHaveBeenCalledWith(101);
    });
  });
});
