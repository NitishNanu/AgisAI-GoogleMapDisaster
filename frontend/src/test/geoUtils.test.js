import { describe, it, expect } from 'vitest';
import { destinationPoint } from '../utils/geoUtils';

describe('destinationPoint Geospatial Helper', () => {
  const startLat = 0.0;
  const startLon = 0.0;
  const distance = 10000; // 10 km

  it('returns starting coordinates when distance is zero', () => {
    const [lat, lon] = destinationPoint(12.34, 56.78, 90, 0);
    expect(lat).toBe(12.34);
    expect(lon).toBe(56.78);
  });

  it('moves due North (0°) by increasing latitude while keeping longitude constant', () => {
    const [lat, lon] = destinationPoint(startLat, startLon, 0, distance);
    expect(lat).toBeGreaterThan(0.0);
    expect(Math.abs(lon)).toBeLessThan(1e-6);
  });

  it('moves due East (90°) by increasing longitude while keeping latitude constant', () => {
    const [lat, lon] = destinationPoint(startLat, startLon, 90, distance);
    expect(Math.abs(lat)).toBeLessThan(1e-6);
    expect(lon).toBeGreaterThan(0.0);
  });

  it('moves due South (180°) by decreasing latitude while keeping longitude constant', () => {
    const [lat, lon] = destinationPoint(startLat, startLon, 180, distance);
    expect(lat).toBeLessThan(0.0);
    expect(Math.abs(lon)).toBeLessThan(1e-6);
  });

  it('moves due West (270°) by decreasing longitude while keeping latitude constant', () => {
    const [lat, lon] = destinationPoint(startLat, startLon, 270, distance);
    expect(Math.abs(lat)).toBeLessThan(1e-6);
    expect(lon).toBeLessThan(0.0);
  });

  it('handles wrap-around across the International Date Line (+180 / -180)', () => {
    const [lat, lon] = destinationPoint(0, 179.99, 90, 20000); // 20 km East past 180°
    expect(lon).toBeLessThan(0); // Should wrap into negative Western longitude
    expect(lon).toBeGreaterThan(-180);
  });

  it('correctly projects realistic disaster coordinates (e.g. San Francisco)', () => {
    const sfLat = 37.7749;
    const sfLon = -122.4194;
    // Downwind spread toward 90° (East) for 5 km
    const [newLat, newLon] = destinationPoint(sfLat, sfLon, 90, 5000);
    expect(newLon).toBeGreaterThan(sfLon);
    expect(Math.abs(newLat - sfLat)).toBeLessThan(0.01);
  });
});
