from shapely.geometry import shape, mapping
from shapely.ops import transform
import fiona
import pyproj
from pyproj import CRS, Transformer
from functools import partial
import sqlite_utils
import itertools
import os

# I used this to debug a segmentation fault:
# import faulthandler
# faulthandler.enable()


SPATIALITE_PATHS = (
    "/usr/lib/x86_64-linux-gnu/mod_spatialite.so",
    "/usr/local/lib/mod_spatialite.dylib",
)
WGS_84 = CRS.from_epsg(4326)


class SpatiaLiteError(Exception):
    pass


import json


def output_column_name(property_name):
    "Column name a shapefile property gets once the 'id' clash is resolved"
    return "id_" if property_name.lower() == "id" else property_name


def import_features(
    db_path,
    table,
    features,
    shapefile_crs,
    target_crs=None,
    alter=False,
    extract_columns=None,
    spatialite=False,
    spatialite_mod=None,
    spatial_index=False,
    include_fields=None,
    exclude_fields=None,
):
    if include_fields and exclude_fields:
        raise ValueError("include_fields and exclude_fields are mutually exclusive")
    db = sqlite_utils.Database(db_path)
    # We need to convert from shapefile_crs to target_crs
    transformer = None
    table_srid = 4326
    if target_crs and not shapefile_crs:
        # Assume shapefile is in WGS 84
        shapefile_crs = WGS_84
    if shapefile_crs and target_crs:
        transformer = Transformer.from_crs(
            crs_from=shapefile_crs,
            crs_to=target_crs,
            always_xy=True,
        )
    if target_crs:
        table_srid = target_crs.to_epsg()

    def yield_features():
        for feature in features:
            # Build a new row instead of mutating the caller's feature: it may
            # be a legacy dict or a fiona.model.Feature, which has no "type" key
            feature_id = feature["id"]
            if isinstance(feature_id, str) and feature_id.isdigit():
                feature_id = int(feature_id)
            properties = dict(feature["properties"] or {})
            if include_fields:
                properties = {
                    k: v for k, v in properties.items() if k in include_fields
                }
            elif exclude_fields:
                properties = {
                    k: v for k, v in properties.items() if k not in exclude_fields
                }
            for key in list(properties.keys()):
                column = output_column_name(key)
                if column != key:
                    properties[column] = properties.pop(key)
            # Transform co-ordinates:
            geometry = feature["geometry"]
            if transformer:
                geometry = transform(transformer.transform, shape(geometry))
            else:
                geometry = shape(geometry)
            row = {"id": feature_id, "geometry": None, **properties}
            if spatialite:
                row["geometry"] = geometry.wkt
            else:
                row["geometry"] = mapping(geometry)
            yield row

    features_iter = yield_features()

    conversions = {}
    if spatialite_mod or spatial_index:
        spatialite = True
    if spatialite:
        lib = spatialite_mod or find_spatialite()
        if not lib:
            raise SpatiaLiteError("Could not find SpatiaLite module")
        init_spatialite(db, lib)
        if table not in db.table_names():
            # Create the table, using detected column types
            first_100 = list(itertools.islice(features_iter, 0, 100))
            features_iter = itertools.chain(first_100, features_iter)
            column_types = sqlite_utils.suggest_column_types(first_100)
            for col in extract_columns or []:
                column_types[col] = int
            column_types.pop("geometry")
            db[table].create(column_types, pk="id")
            ensure_table_has_geometry(db, table, table_srid)
        conversions = {"geometry": "GeomFromText(?, {})".format(table_srid)}

    db[table].insert_all(
        features_iter,
        conversions=conversions,
        alter=alter,
        pk="id",
        replace=True,
        extracts=extract_columns or [],
    )
    # Add foreign keys
    db.add_foreign_keys([(table, column, column, "id") for column in extract_columns])

    if spatial_index:
        db.conn.execute("select CreateSpatialIndex(?, ?)", [table, "geometry"])

    return db[table]


def find_spatialite():
    for path in SPATIALITE_PATHS:
        if os.path.exists(path):
            return path
    return None


def init_spatialite(db, lib):
    db.conn.enable_load_extension(True)
    db.conn.load_extension(lib)
    # Initialize SpatiaLite if not yet initialized
    if "spatial_ref_sys" in db.table_names():
        return
    db.conn.execute("select InitSpatialMetadata(1)")


def ensure_table_has_geometry(db, table, table_srid):
    if "geometry" not in db[table].columns_dict:
        db.conn.execute(
            "SELECT AddGeometryColumn(?, 'geometry', ?, 'GEOMETRY', 2);",
            [table, table_srid],
        )


def has_ids(features):
    return all(f.get("id") is not None for f in features)
