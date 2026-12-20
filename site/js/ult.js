"use strict";

const dayMs = 86400000;

// NOAA fractional-year approximation, evaluated at local mean noon.
// https://gml.noaa.gov/grad/solcalc/solareqns.PDF
// ULT uses the geometric terminator (zenith 90 degrees).
function morning(day, latitude, longitude) {
    const year = new Date(day).getUTCFullYear();
    const start = Date.UTC(year, 0, 1);
    const length = Date.UTC(year + 1, 0, 1) - start;
    const g = 2 * Math.PI * (day - start) / length;
    const {sin, cos, tan, acos, PI} = Math;
    const correction = 229.18 * (0.000075 + 0.001868 * cos(g) - 0.032077 * sin(g)
        - 0.014615 * cos(2 * g) - 0.040849 * sin(2 * g));
    const declination = 0.006918 - 0.399912 * cos(g) + 0.070257 * sin(g)
        - 0.006758 * cos(2 * g) + 0.000907 * sin(2 * g)
        - 0.002697 * cos(3 * g) + 0.00148 * sin(3 * g);
    const angle = -tan(latitude * PI / 180) * tan(declination);
    if (Math.abs(angle) >= 1) return null;
    const minutes = 720 - 4 * (longitude + acos(angle) * 180 / PI) - correction;
    return day + Math.round(minutes * 60000);
}

function lightTime(now, latitude, longitude) {
    if (!(Math.abs(latitude) < 90 && Math.abs(longitude) <= 180)) return null;
    const day = Math.floor(now / dayMs + longitude / 360) * dayMs;
    const today = morning(day, latitude, longitude);
    if (today === null) return null;
    const before = now < today;
    const start = before ? morning(day - dayMs, latitude, longitude) : today;
    const end = before ? today : morning(day + dayMs, latitude, longitude);
    if (start === null || end === null || now < start || now >= end) return null;
    const seconds = Math.floor((now - start) * 86400 / (end - start));
    return new Date((seconds + 7 * 3600) * 1000).toISOString().slice(11, 19);
}
