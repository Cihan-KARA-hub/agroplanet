package com.agro.web.common.geo;

import java.util.ArrayList;
import java.util.List;

import com.agro.web.common.error.ValidationException;

import org.locationtech.jts.geom.Coordinate;
import org.locationtech.jts.geom.GeometryFactory;
import org.locationtech.jts.geom.LinearRing;
import org.locationtech.jts.geom.MultiPolygon;
import org.locationtech.jts.geom.Polygon;
import org.locationtech.jts.geom.PrecisionModel;
import org.locationtech.jts.operation.valid.IsValidOp;

/** Conversion between GeoJSON (Polygon / MultiPolygon) and JTS geometry. SRID 4326. */
public final class GeoJsonCodec {

    public static final int WGS84 = 4326;
    private static final GeometryFactory FACTORY = new GeometryFactory(new PrecisionModel(), WGS84);

    private GeoJsonCodec() {
    }

    /** Reads the field boundary; a Polygon is turned into a single-part MultiPolygon. 400 if invalid. */
    public static MultiPolygon toMultiPolygon(GeoJsonGeometry g) {
        MultiPolygon mp = switch (g.type()) {
            case "Polygon" -> FACTORY.createMultiPolygon(new Polygon[]{polygon(g.coordinates())});
            case "MultiPolygon" -> FACTORY.createMultiPolygon(
                    g.coordinates().stream().map(p -> polygon(asList(p))).toArray(Polygon[]::new));
            default -> throw new ValidationException(
                    "Tarla sınırı Polygon ya da MultiPolygon olmalı (gelen: " + g.type() + ").");
        };
        IsValidOp check = new IsValidOp(mp);
        if (!check.isValid()) {
            throw new ValidationException("Tarla sınırı geçersiz: " + check.getValidationError().getMessage());
        }
        return mp;
    }

    public static GeoJsonGeometry toGeoJson(MultiPolygon mp) {
        List<Object> polys = new ArrayList<>();
        for (int i = 0; i < mp.getNumGeometries(); i++) {
            Polygon p = (Polygon) mp.getGeometryN(i);
            List<Object> rings = new ArrayList<>();
            rings.add(ring(p.getExteriorRing().getCoordinates()));
            for (int k = 0; k < p.getNumInteriorRing(); k++) {
                rings.add(ring(p.getInteriorRingN(k).getCoordinates()));
            }
            polys.add(rings);
        }
        return new GeoJsonGeometry("MultiPolygon", polys);
    }

    public static GeoJsonGeometry toGeoJson(org.locationtech.jts.geom.Point p) {
        return new GeoJsonGeometry("Point", List.of(p.getX(), p.getY()));
    }

    // ------------------------------------------------------------------ okuma

    private static Polygon polygon(List<?> rings) {
        if (rings.isEmpty()) {
            throw new ValidationException("Çokgende halka yok.");
        }
        LinearRing shell = linearRing(asList(rings.get(0)));
        LinearRing[] holes = rings.stream().skip(1).map(r -> linearRing(asList(r))).toArray(LinearRing[]::new);
        return FACTORY.createPolygon(shell, holes);
    }

    private static LinearRing linearRing(List<?> points) {
        List<Coordinate> coords = new ArrayList<>(points.size() + 1);
        for (Object pt : points) {
            List<?> xy = asList(pt);
            if (xy.size() < 2) {
                throw new ValidationException("Koordinat [boylam, enlem] olmalı.");
            }
            double lon = number(xy.get(0));
            double lat = number(xy.get(1));
            if (lon < -180 || lon > 180 || lat < -90 || lat > 90) {
                throw new ValidationException("Koordinat aralık dışında (boylam, enlem sırası doğru mu?).");
            }
            coords.add(new Coordinate(lon, lat));
        }
        if (coords.size() >= 3 && !coords.getFirst().equals2D(coords.getLast())) {
            coords.add(new Coordinate(coords.getFirst()));   // close the ring if it is not closed
        }
        if (coords.size() < 4) {
            throw new ValidationException("Çokgen en az 3 köşe içermeli.");
        }
        return FACTORY.createLinearRing(coords.toArray(Coordinate[]::new));
    }

    private static List<?> asList(Object o) {
        if (o instanceof List<?> l) {
            return l;
        }
        throw new ValidationException("GeoJSON koordinatları iç içe diziler olmalı.");
    }

    private static double number(Object o) {
        if (o instanceof Number n) {
            return n.doubleValue();
        }
        throw new ValidationException("Koordinat sayı olmalı.");
    }

    // ------------------------------------------------------------------ yazma

    private static List<List<Double>> ring(Coordinate[] cs) {
        List<List<Double>> out = new ArrayList<>(cs.length);
        for (Coordinate c : cs) {
            out.add(List.of(c.x, c.y));
        }
        return out;
    }
}
