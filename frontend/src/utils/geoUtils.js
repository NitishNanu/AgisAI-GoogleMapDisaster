/**
 * AegisAI Geospatial Utilities
 * Standard geodesic algorithms for tactical coordinates, distance, and bearing calculation.
 */

const EARTH_RADIUS_METERS = 6371000;

/**
 * Calculates destination point given starting latitude/longitude,
 * bearing (in degrees clockwise from north), and distance (in meters).
 *
 * Mathematical formulation (forward spherical geodesic):
 *   phi2 = asin(sin(phi1)*cos(delta) + cos(phi1)*sin(delta)*cos(theta))
 *   lambda2 = lambda1 + atan2(sin(theta)*sin(delta)*cos(phi1), cos(delta) - sin(phi1)*sin(phi2))
 *
 * Conventions:
 *   - 0° = North (increases latitude)
 *   - 90° = East (increases longitude)
 *   - 180° = South (decreases latitude)
 *   - 270° = West (decreases longitude)
 *
 * @param {number} lat - Starting latitude in degrees (-90 to +90)
 * @param {number} lon - Starting longitude in degrees (-180 to +180)
 * @param {number} bearingDeg - Bearing in degrees clockwise from North
 * @param {number} distanceMeters - Distance to travel in meters
 * @returns {[number, number]} Destination [latitude, longitude] in degrees
 */
export function destinationPoint(lat, lon, bearingDeg, distanceMeters) {
    if (distanceMeters === 0) {
        return [lat, lon];
    }

    const delta = distanceMeters / EARTH_RADIUS_METERS;
    const theta = (bearingDeg * Math.PI) / 180;
    const phi1 = (lat * Math.PI) / 180;
    const lambda1 = (lon * Math.PI) / 180;

    const sinPhi1 = Math.sin(phi1);
    const cosPhi1 = Math.cos(phi1);
    const sinDelta = Math.sin(delta);
    const cosDelta = Math.cos(delta);

    const phi2 = Math.asin(
        sinPhi1 * cosDelta + cosPhi1 * sinDelta * Math.cos(theta)
    );

    const lambda2 = lambda1 + Math.atan2(
        Math.sin(theta) * sinDelta * cosPhi1,
        cosDelta - sinPhi1 * Math.sin(phi2)
    );

    const lat2 = (phi2 * 180) / Math.PI;
    let lon2 = (lambda2 * 180) / Math.PI;

    // Normalize longitude to [-180, +180]
    lon2 = ((lon2 + 540) % 360) - 180;

    return [lat2, lon2];
}
