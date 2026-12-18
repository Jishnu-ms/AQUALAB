import math
import heapq
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from shapely.geometry import Polygon, LineString, MultiLineString, GeometryCollection
from shapely.geometry import MultiPolygon

from app.core.firebase import db, decode, encode
from app.schemas.routes import RouteGenerateRequest

router = APIRouter(prefix="/api/surveys", tags=["Route Planning"])

EARTH_RADIUS_M = 6371000


def project_boundary(boundary):
    center_lat = sum(p["latitude"] for p in boundary) / len(boundary)
    center_lon = sum(p["longitude"] for p in boundary) / len(boundary)

    lat_factor = 110540
    lon_factor = 111320 * math.cos(math.radians(center_lat))

    if abs(lon_factor) < 1:
        raise HTTPException(status_code=400, detail="Invalid boundary latitude")

    points = [
        (
            (p["longitude"] - center_lon) * lon_factor,
            (p["latitude"] - center_lat) * lat_factor,
        )
        for p in boundary
    ]

    return points, center_lat, center_lon, lat_factor, lon_factor


def to_geo(point, center_lat, center_lon, lat_factor, lon_factor):
    x, y = point
    return {
        "latitude": y / lat_factor + center_lat,
        "longitude": x / lon_factor + center_lon,
    }


def line_parts(geometry):
    if geometry.is_empty:
        return []

    if isinstance(geometry, LineString):
        return [geometry]

    if isinstance(geometry, (MultiLineString, GeometryCollection)):
        result = []
        for item in geometry.geoms:
            result.extend(line_parts(item))
        return result

    return []


def polygon_parts(geometry):
    if isinstance(geometry, Polygon):
        return [geometry]

    if isinstance(geometry, MultiPolygon):
        return list(geometry.geoms)

    return []


def visibility_path(start, end, safe_polygon):
    """
    Find a shortest path whose line segments remain inside the
    safe polygon. Uses a visibility graph of polygon vertices.
    """
    if start == end:
        return [start, end]
    if safe_polygon.covers(LineString([start, end])):
        return [start, end]

    vertices = [start, end]

    for poly in polygon_parts(safe_polygon):
        vertices.extend(list(poly.exterior.coords)[:-1])

        for ring in poly.interiors:
            vertices.extend(list(ring.coords)[:-1])

    # Remove duplicate vertices.
    unique = []
    seen = set()

    for point in vertices:
        key = tuple(point)
        if key not in seen:
            seen.add(key)
            unique.append(point)

    vertices = unique
    start_index = 0
    end_index = 1

    count = len(vertices)
    distances = [float("inf")] * count
    previous = [None] * count
    distances[start_index] = 0

    queue = [(0, start_index)]

    while queue:
        current_distance, current = heapq.heappop(queue)

        if current_distance > distances[current]:
            continue

        if current == end_index:
            break

        for neighbor in range(count):
            if neighbor == current:
                continue

            segment = LineString([vertices[current], vertices[neighbor]])

            if not safe_polygon.covers(segment):
                continue

            dx = vertices[current][0] - vertices[neighbor][0]
            dy = vertices[current][1] - vertices[neighbor][1]
            edge_distance = math.hypot(dx, dy)
            new_distance = current_distance + edge_distance

            if new_distance < distances[neighbor]:
                distances[neighbor] = new_distance
                previous[neighbor] = current
                heapq.heappush(queue, (new_distance, neighbor))

    if not math.isfinite(distances[end_index]):
        raise HTTPException(
            status_code=400,
            detail="No safe in-boundary connector exists between survey transects",
        )

    path = []
    current = end_index

    while current is not None:
        path.append(vertices[current])
        current = previous[current]

    return list(reversed(path))


def generate_transects(safe_polygon, spacing_m):
    if not isinstance(safe_polygon, Polygon):
        raise HTTPException(
            400,
            "Boundary margin separates the survey into disconnected areas. Create a separate survey for each area.",
        )
    min_x, min_y, max_x, max_y = safe_polygon.bounds
    height = max_y - min_y

    if height <= 0:
        raise HTTPException(status_code=400, detail="Invalid survey boundary")

    line_count = max(1, math.ceil(height / spacing_m))
    if line_count > 500:
        raise HTTPException(400, "Increase transect spacing")
    actual_spacing = height / line_count

    segments = []

    for row in range(line_count):
        y = min_y + (row + 0.5) * actual_spacing

        scan_line = LineString(
            [
                (min_x - 1, y),
                (max_x + 1, y),
            ]
        )

        intersections = line_parts(safe_polygon.intersection(scan_line))

        intervals = sorted(
            [
                (line.bounds[0], line.bounds[2])
                for line in intersections
                if line.length > 0.5
            ],
            key=lambda item: item[0],
        )

        if row % 2 == 1:
            intervals.reverse()

        for left, right in intervals:
            # A scan-line intersection may round just outside an oblique edge.
            # Trim inward along the same interval, never expand the legal area.
            inset = min(0.001, (right - left) / 100)
            left += inset
            right -= inset
            if not safe_polygon.covers(LineString([(left, y), (right, y)])):
                raise HTTPException(
                    400, "Transect fails the boundary check. Review the survey polygon."
                )
            if row % 2 == 0:
                start = (left, y)
                end = (right, y)
            else:
                start = (right, y)
                end = (left, y)

            segments.append([start, end])

    if not segments:
        raise HTTPException(
            status_code=400,
            detail="No usable survey transects could be generated",
        )

    return segments, actual_spacing


def generate_sampling_points(segments, interval_m, converter):
    points = []

    for segment_index, (start, end) in enumerate(segments):
        length = math.dist(start, end)

        # Approximately one sample per requested interval.
        count = max(1, math.ceil(length / interval_m))

        if len(points) + count > 1500:
            raise HTTPException(400, "Increase sampling interval or reduce area")
        for index in range(count):
            fraction = (index + 1) / (count + 1)

            x = start[0] + (end[0] - start[0]) * fraction
            y = start[1] + (end[1] - start[1]) * fraction

            geo = converter((x, y))

            points.append(
                {
                    "sample_point_id": f"S{segment_index + 1}-{index + 1}",
                    "segment_index": segment_index,
                    "sample_index": index,
                    "latitude": geo["latitude"],
                    "longitude": geo["longitude"],
                    "distance_along_m": round(length * fraction, 2),
                }
            )

    return points


@router.post("/{survey_id}/route")
def generate_route(survey_id: str, request: RouteGenerateRequest):
    survey_ref = db.collection("surveys").document(survey_id)
    survey_doc = survey_ref.get()

    if not survey_doc.exists or survey_doc.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")

    boundary = decode(survey_doc.to_dict()).get("boundary", [])

    if len(boundary) < 3:
        raise HTTPException(
            status_code=400,
            detail="Survey boundary needs at least three points",
        )

    if survey_doc.to_dict().get("status") in ("running", "paused"):
        raise HTTPException(409, "Stop the active mission before changing its route")
    projected, center_lat, center_lon, lat_factor, lon_factor = project_boundary(
        boundary
    )

    polygon = Polygon(projected)

    if not polygon.is_valid or polygon.area <= 0:
        raise HTTPException(
            status_code=400,
            detail="Survey boundary is invalid or self-intersecting",
        )

    if request.safety_margin_m > 0:
        safe_polygon = polygon.buffer(-request.safety_margin_m)
    else:
        safe_polygon = polygon

    if safe_polygon.is_empty:
        raise HTTPException(
            status_code=400,
            detail="Survey area is too narrow for the requested safety margin",
        )

    if not safe_polygon.is_valid:
        raise HTTPException(
            status_code=400,
            detail="Could not create a valid safe survey area",
        )

    converter = lambda point: to_geo(
        point, center_lat, center_lon, lat_factor, lon_factor
    )

    raw_segments, actual_spacing = generate_transects(
        safe_polygon,
        request.spacing_m,
    )

    # Keep the original segments structure for the existing frontend.
    segments = [[converter(start), converter(end)] for start, end in raw_segments]

    sampling_points = generate_sampling_points(
        raw_segments,
        request.sampling_interval_m,
        converter,
    )

    # Build a safe connector between every consecutive transect.
    connectors = []

    for index in range(len(raw_segments) - 1):
        start = raw_segments[index][-1]
        end = raw_segments[index + 1][0]

        connector = visibility_path(start, end, safe_polygon)
        if start != end and not safe_polygon.covers(LineString(connector)):
            raise HTTPException(
                400, "Connector validation failed. Review the survey polygon."
            )

        connectors.append([converter(point) for point in connector])

    # Ordered mission instructions: transects are surveyed in order,
    # and connectors are traversed between them.
    navigation_waypoints = []

    for index, segment in enumerate(segments):
        if index > 0:
            for point in connectors[index - 1][1:]:
                navigation_waypoints.append(
                    {
                        **point,
                        "type": "connector",
                        "segment_index": index,
                    }
                )

        navigation_waypoints.append(
            {
                **segment[0],
                "type": "transect_start",
                "segment_index": index,
            }
        )

        navigation_waypoints.append(
            {
                **segment[1],
                "type": "transect_end",
                "segment_index": index,
            }
        )

    route = {
        "survey_id": survey_id,
        "spacing_requested_m": request.spacing_m,
        "spacing_actual_m": round(actual_spacing, 2),
        "sampling_interval_requested_m": request.sampling_interval_m,
        "safety_margin_m": request.safety_margin_m,
        "segments": segments,
        "connectors": connectors,
        "navigation_waypoints": navigation_waypoints,
        "sampling_points": sampling_points,
        "total_sampling_points": len(sampling_points),
        "generated_at": datetime.now(timezone.utc),
    }

    from app.services.state import routes, invalidate

    # A route computation can run concurrently with Start in another thread.
    # Discard it if the survey changed while the planner was working.
    from app.services.assignments import commit
    commit([(survey_ref, survey_doc, {"route": encode(route)})])
    routes.pop(survey_id, None)
    invalidate(survey_id)

    return {
        "message": "Survey route generated successfully",
        "survey_id": survey_id,
        "segment_count": len(segments),
        "connector_count": len(connectors),
        "sampling_interval_m": request.sampling_interval_m,
        "total_sampling_points": len(sampling_points),
        "navigation_waypoint_count": len(navigation_waypoints),
        "route": route,
    }


@router.get("/{survey_id}/route")
async def get_route(survey_id: str):
    survey_ref = db.collection("surveys").document(survey_id)
    survey_doc = survey_ref.get()

    if not survey_doc.exists or survey_doc.to_dict().get("trash_id"):
        raise HTTPException(status_code=404, detail="Survey not found")

    route = decode(survey_doc.to_dict()).get("route")

    if not route:
        raise HTTPException(
            status_code=404,
            detail="No route has been generated for this survey",
        )

    return route
