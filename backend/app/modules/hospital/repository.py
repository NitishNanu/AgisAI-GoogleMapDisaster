"""AegisAI Hospital Module â€” Repository Layer."""

from sqlalchemy.orm import Session

from app.modules.hospital.models import Hospital


class HospitalRepository:
    """Data access layer for the `hospitals` table."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, hospital_id: int) -> Hospital | None:
        """Retrieve hospital by primary key."""
        return self._db.query(Hospital).filter(Hospital.id == hospital_id).first()

    def get_all(
        self,
        skip: int = 0,
        limit: int = 100,
        operational_only: bool = False,
    ) -> tuple[list[Hospital], int]:
        """Return paginated hospitals with optional operational filter."""
        query = self._db.query(Hospital)
        if operational_only:
            query = query.filter(Hospital.is_operational.is_(True))
        total = query.count()
        hospitals = query.order_by(Hospital.name).offset(skip).limit(limit).all()
        return hospitals, total

    def create(self, **kwargs: object) -> Hospital:
        """Create and persist a new hospital record."""
        try:
            from geoalchemy2.elements import WKTElement  # noqa: PLC0415
            lat = kwargs.get("latitude")
            lon = kwargs.get("longitude")
            if lat is not None and lon is not None:
                kwargs["location"] = WKTElement(f"POINT({lon} {lat})", srid=4326)
        except ImportError:
            pass

        hospital = Hospital(**kwargs)
        self._db.add(hospital)
        self._db.commit()
        self._db.refresh(hospital)
        return hospital

    def update(self, hospital_id: int, updates: dict) -> Hospital | None:
        """Apply partial updates to a hospital record."""
        hospital = self.get_by_id(hospital_id)
        if hospital is None:
            return None

        for field, value in updates.items():
            if value is not None and hasattr(hospital, field):
                setattr(hospital, field, value)

        if "latitude" in updates or "longitude" in updates:
            try:
                from geoalchemy2.elements import WKTElement  # noqa: PLC0415
                hospital.location = WKTElement(
                    f"POINT({hospital.longitude} {hospital.latitude})", srid=4326
                )
            except ImportError:
                pass

        self._db.commit()
        self._db.refresh(hospital)
        return hospital

    def delete(self, hospital_id: int) -> bool:
        """Hard-delete a hospital. Returns True if deleted."""
        hospital = self.get_by_id(hospital_id)
        if hospital is None:
            return False
        self._db.delete(hospital)
        self._db.commit()
        return True

    def find_nearest_with_icu(
        self,
        lon: float,
        lat: float,
        max_distance_meters: float = 50000.0,
        limit: int = 3,
    ) -> list[dict]:
        """
        Find nearest operational hospitals with available ICU beds within max_distance_meters.
        Uses PostGIS spatial SQL when supported, falling back to spherical Haversine distance
        for SQLite and non-spatial database environments.
        """
        # Attempt PostGIS spatial distance query first
        try:
            from sqlalchemy import text
            query = text("""
                SELECT
                    id,
                    name,
                    available_beds,
                    available_icu as icu_beds_available,
                    ST_Distance(
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        location::geography
                    ) / 1000.0 as distance_km
                FROM hospitals
                WHERE is_operational = true
                  AND available_icu > 0
                  AND ST_DWithin(
                      ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                      location::geography,
                      :max_dist
                  )
                ORDER BY distance_km ASC
                LIMIT :limit
            """)
            results = self._db.execute(
                query,
                {"lon": lon, "lat": lat, "max_dist": max_distance_meters, "limit": limit},
            ).fetchall()
            if results:
                return [
                    {
                        "hospital_id": r.id,
                        "hospital_name": r.name,
                        "trauma_level": getattr(r, "trauma_level", 1),
                        "available_beds": r.available_beds,
                        "icu_beds_available": r.icu_beds_available,
                        "distance_km": round(float(r.distance_km), 2),
                        "eta_minutes": round((float(r.distance_km) / 50.0) * 60, 1),
                    }
                    for r in results
                ]
        except Exception:
            pass

        # Fallback for SQLite / non-PostGIS test harnesses using spherical Haversine
        import math

        def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
            r = 6371.0
            phi1, phi2 = math.radians(lat1), math.radians(lat2)
            dphi = math.radians(lat2 - lat1)
            dlam = math.radians(lon2 - lon1)
            a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
            c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
            return r * c

        hospitals = (
            self._db.query(Hospital)
            .filter(Hospital.is_operational.is_(True), Hospital.available_icu > 0)
            .all()
        )
        candidates = []
        for h in hospitals:
            if h.latitude is not None and h.longitude is not None:
                dist_km = haversine_km(lat, lon, float(h.latitude), float(h.longitude))
                if dist_km * 1000.0 <= max_distance_meters:
                    candidates.append((h, dist_km))

        candidates.sort(key=lambda x: x[1])
        return [
            {
                "hospital_id": h.id,
                "hospital_name": h.name,
                "trauma_level": getattr(h, "trauma_level", 1),
                "available_beds": h.available_beds,
                "icu_beds_available": h.available_icu,
                "distance_km": round(dist_km, 2),
                "eta_minutes": round((dist_km / 50.0) * 60, 1),
            }
            for h, dist_km in candidates[:limit]
        ]
