from click.testing import CliRunner
from shapefile_to_sqlite import cli, utils
import pytest
from pytest import approx
import sqlite_utils
import json
import pathlib
import copy
import types
import pytest


testdir = pathlib.Path(__file__).parent


def test_missing(tmpdir):
    db_path = str(tmpdir / "output.db")
    result = CliRunner().invoke(
        cli.cli, [db_path, str(testdir / "missing.shp")], catch_exceptions=False
    )
    assert 2 == result.exit_code
    assert "does not exist" in result.stdout.strip()


@pytest.mark.parametrize("table", [None, "customtable"])
def test_import_features(tmpdir, table):
    db_path = str(tmpdir / "output.db")
    args = [db_path, str(testdir / "features.shp")]
    expected_table = "features"
    if table:
        expected_table = table
        args.extend(("--table", table))
    result = CliRunner().invoke(cli.cli, args, catch_exceptions=False)
    assert 0 == result.exit_code, result.stdout
    db = sqlite_utils.Database(db_path)
    assert [expected_table] == db.table_names()
    rows = list(db[expected_table].rows)
    assert db[expected_table].columns_dict["slug"] is str
    expected_rows = [
        {
            "id": 0,
            "id_": 123,
            "geometry": '{"type": "Polygon", "coordinates": [[[-8.0859375, 60.930432202923335], [1.0546875, 60.06484046010452], [4.21875, 52.26815737376817], [-5.9765625, 48.922499263758255], [-16.875, 50.28933925329178], [-8.0859375, 60.930432202923335]]]}',
            "slug": "uk",
            "about": "Rough area around the UK",
        },
        {
            "id": 1,
            "id_": 456,
            "geometry": '{"type": "Polygon", "coordinates": [[[-129.375, 47.754097979680026], [-115.31249999999999, 50.736455137010665], [-100.8984375, 50.064191736659104], [-84.375, 51.39920565355378], [-61.52343749999999, 44.33956524809713], [-77.34374999999999, 25.48295117535531], [-85.4296875, 24.206889622398023], [-96.6796875, 25.48295117535531], [-119.53125, 33.43144133557529], [-129.375, 47.754097979680026]]]}',
            "slug": "usa",
            "about": "Very rough area around the USA",
        },
    ]
    assert expected_rows == rows


@pytest.mark.skipif(not utils.find_spatialite(), reason="Could not find SpatiaLite")
def test_import_features_spatialite(tmpdir):
    db_path = str(tmpdir / "output.db")
    result = CliRunner().invoke(
        cli.cli,
        [db_path, str(testdir / "features.shp"), "--spatialite"],
        catch_exceptions=False,
    )
    assert 0 == result.exit_code, result.stdout
    db = sqlite_utils.Database(db_path)
    utils.init_spatialite(db, utils.find_spatialite())
    assert {"features", "spatial_ref_sys"}.issubset(db.table_names())
    rows = db.execute_returning_dicts(
        "select slug, AsGeoJSON(geometry) as geometry from features"
    )
    assert len(rows) == 2
    uk, usa = rows
    assert uk["slug"] == "uk"
    assert usa["slug"] == "usa"
    assert json.loads(uk["geometry"]) == {
        "type": "Polygon",
        "coordinates": to_approx(
            [
                [
                    [-8.0859375, 60.93043220292332],
                    [1.0546875, 60.06484046010452],
                    [4.21875, 52.26815737376816],
                    [-5.9765625, 48.92249926375824],
                    [-16.875, 50.28933925329177],
                    [-8.0859375, 60.93043220292332],
                ]
            ]
        ),
    }
    assert json.loads(usa["geometry"]) == {
        "type": "Polygon",
        "coordinates": to_approx(
            [
                [
                    [-129.375, 47.75409797968003],
                    [-115.3125, 50.73645513701067],
                    [-100.8984375, 50.06419173665909],
                    [-84.375, 51.39920565355377],
                    [-61.52343749999999, 44.33956524809713],
                    [-77.34374999999998, 25.48295117535531],
                    [-85.4296875, 24.20688962239802],
                    [-96.6796875, 25.48295117535531],
                    [-119.53125, 33.43144133557529],
                    [-129.375, 47.75409797968003],
                ]
            ]
        ),
    }
    assert ["id"] == db["features"].pks


def to_approx(nested):
    return [[approx(n) for n in coords] for coords in nested]


@pytest.mark.skipif(not utils.find_spatialite(), reason="Could not find SpatiaLite")
def test_import_features_spatialite_with_custom_crs(tmpdir):
    db_path = str(tmpdir / "output.db")
    result = CliRunner().invoke(
        cli.cli,
        [
            db_path,
            str(testdir / "features.shp"),
            "--spatialite",
            "--crs",
            "epsg:2227",
            "-v",
        ],
        catch_exceptions=False,
    )
    assert 0 == result.exit_code, result.stdout
    db = sqlite_utils.Database(db_path)
    utils.init_spatialite(db, utils.find_spatialite())
    assert {"features", "spatial_ref_sys"}.issubset(db.table_names())
    rows = db.execute_returning_dicts(
        "select slug, srid(geometry), AsGeoJSON(geometry) as geometry from features"
    )
    for row in rows:
        row["geometry"] = json.loads(row["geometry"])
    expected_rows = [
        {
            "slug": "uk",
            "srid(geometry)": 2227,
            "geometry": {
                "type": "Polygon",
                "coordinates": to_approx(
                    [
                        [
                            [23657775.32853747, 22529666.28541567],
                            [24556455.05763163, 24135172.24177192],
                            [27652738.70766846, 24033449.61854204],
                            [28150883.53219706, 21343916.93640194],
                            [26640920.79348303, 19116447.67223906],
                            [23657775.32853747, 22529666.28541567],
                        ]
                    ]
                ),
            },
        },
        {
            "slug": "usa",
            "srid(geometry)": 2227,
            "geometry": {
                "type": "Polygon",
                "coordinates": to_approx(
                    [
                        [
                            [4346640.819945158, 5865811.33053253],
                            [7796046.518982057, 6906735.031612804],
                            [11246615.05156807, 7113130.806141029],
                            [14856355.43933342, 8742646.756998315],
                            [21088511.50955399, 9236831.236157331],
                            [20601665.850453, 896152.8569381489],
                            [18284784.27434483, -652093.4496258244],
                            [14506308.7237259, -1383122.899243944],
                            [6858031.882782473, 523720.8423723599],
                            [4346640.819945158, 5865811.33053253],
                        ]
                    ]
                ),
            },
        },
    ]
    assert ["id"] == db["features"].pks
    assert expected_rows == rows


@pytest.mark.skipif(not utils.find_spatialite(), reason="Could not find SpatiaLite")
def test_import_features_spatial_index(tmpdir):
    db_path = str(tmpdir / "output.db")
    result = CliRunner().invoke(
        cli.cli,
        [db_path, str(testdir / "features.shp"), "--spatialite", "--spatial-index"],
        catch_exceptions=False,
    )
    assert 0 == result.exit_code, result.stdout
    db = sqlite_utils.Database(db_path)
    utils.init_spatialite(db, utils.find_spatialite())
    assert "idx_features_geometry" in db.table_names()


def test_import_features_extract_columns(tmpdir):
    db_path = str(tmpdir / "output.db")
    result = CliRunner().invoke(
        cli.cli,
        [db_path, str(testdir / "features.shp"), "-c", "slug"],
        catch_exceptions=False,
    )
    assert 0 == result.exit_code, result.stdout
    db = sqlite_utils.Database(db_path)
    assert_db_has_extracted_columns(db)


@pytest.mark.skipif(not utils.find_spatialite(), reason="Could not find SpatiaLite")
def test_import_features_extract_columns_spatialite(tmpdir):
    db_path = str(tmpdir / "output.db")
    result = CliRunner().invoke(
        cli.cli,
        [db_path, str(testdir / "features.shp"), "-c", "slug", "--spatialite"],
        catch_exceptions=False,
    )
    assert 0 == result.exit_code, result.stdout
    db = sqlite_utils.Database(db_path)
    assert_db_has_extracted_columns(db)


def assert_db_has_extracted_columns(db):
    assert set(db.table_names()).issuperset({"slug", "features"})
    assert list(db["slug"].rows) == [
        {"id": 1, "value": "uk"},
        {"id": 2, "value": "usa"},
    ]
    assert db["features"].columns_dict["slug"] is int
    assert db["features"].foreign_keys == [
        sqlite_utils.db.ForeignKey(
            table="features", column="slug", other_table="slug", other_column="id"
        )
    ]


def make_feature(with_type=True):
    feature = {
        "id": "0",
        "properties": {"id": 123, "slug": "uk", "about": "Rough area"},
        "geometry": {"type": "Point", "coordinates": [1.5, 2.5]},
    }
    if with_type:
        feature["type"] = "Feature"
    return feature


@pytest.mark.parametrize("kind", ["legacy-dict", "no-type-key", "read-only"])
def test_import_features_does_not_mutate_feature(tmpdir, kind):
    # Regression: yield_features used to feature.pop("type") and assign
    # feature["id"], which fails for fiona.model.Feature (no "type" key) and
    # mutated the caller's object
    source = make_feature(with_type=kind == "legacy-dict")
    original = copy.deepcopy(source)
    feature = source
    if kind == "read-only":
        feature = types.MappingProxyType(
            dict(source, properties=types.MappingProxyType(source["properties"]))
        )
    table = utils.import_features(
        str(tmpdir / "output.db"),
        "features",
        [feature],
        shapefile_crs=None,
        extract_columns=(),
    )
    assert [
        {
            "id": 0,
            "id_": 123,
            "geometry": '{"type": "Point", "coordinates": [1.5, 2.5]}',
            "slug": "uk",
            "about": "Rough area",
        }
    ] == list(table.rows)
    assert original == source


def run_cli(tmpdir, *extra):
    db_path = str(tmpdir / "output.db")
    result = CliRunner().invoke(
        cli.cli, [db_path, str(testdir / "features.shp"), *extra]
    )
    return db_path, result


@pytest.mark.parametrize(
    "args,expected_columns",
    [
        (["--include-field", "slug"], {"id", "geometry", "slug"}),
        (["--exclude-field", "about"], {"id", "id_", "geometry", "slug"}),
        (["--include-field", "id"], {"id", "id_", "geometry"}),
        (
            ["--include-field", "slug", "--include-field", "about"],
            {"id", "geometry", "slug", "about"},
        ),
    ],
)
def test_field_filters_select_columns(tmpdir, args, expected_columns):
    db_path, result = run_cli(tmpdir, *args)
    assert 0 == result.exit_code, result.output
    db = sqlite_utils.Database(db_path)
    assert expected_columns == set(db["features"].columns_dict)
    rows = list(db["features"].rows)
    assert [0, 1] == [row["id"] for row in rows]
    assert all(row["geometry"] for row in rows)


def test_include_field_id_is_loaded_as_id_(tmpdir):
    db_path, result = run_cli(tmpdir, "--include-field", "id")
    assert 0 == result.exit_code, result.output
    rows = list(sqlite_utils.Database(db_path)["features"].rows)
    assert [(0, 123), (1, 456)] == [(row["id"], row["id_"]) for row in rows]


def test_include_field_with_extract_column(tmpdir):
    db_path, result = run_cli(tmpdir, "--include-field", "slug", "-c", "slug")
    assert 0 == result.exit_code, result.output
    assert_db_has_extracted_columns(sqlite_utils.Database(db_path))


@pytest.mark.parametrize(
    "args,expected_messages",
    [
        (
            ["--include-field", "slug", "--exclude-field", "about"],
            ["cannot be used together"],
        ),
        (["--include-field", "nope"], ["nope", "Available fields", "slug", "about"]),
        (["--exclude-field", "nope"], ["nope", "Available fields", "slug", "about"]),
        (["--include-field", "Slug"], ["Slug", "Available fields"]),
        (["--include-field", "about", "-c", "slug"], ["Cannot extract column"]),
        (["--exclude-field", "slug", "-c", "slug"], ["Cannot extract column"]),
    ],
)
def test_field_filter_usage_errors(tmpdir, args, expected_messages):
    db_path, result = run_cli(tmpdir, *args)
    assert 2 == result.exit_code, result.output
    for message in expected_messages:
        assert message in result.output
    assert not pathlib.Path(db_path).exists()


@pytest.mark.skipif(not utils.find_spatialite(), reason="Could not find SpatiaLite")
def test_include_field_spatialite(tmpdir):
    db_path, result = run_cli(tmpdir, "--include-field", "slug", "--spatialite")
    assert 0 == result.exit_code, result.output
    db = sqlite_utils.Database(db_path)
    assert {"id", "geometry", "slug"} == set(db["features"].columns_dict)
    assert db["features"].columns_dict["slug"] is str
