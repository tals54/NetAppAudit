#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Create Kibana data view, Lens visualizations, and dashboards for NetApp audit data.
Run AFTER Elasticsearch is running and data has been indexed (xml_to_elastic.py).

Kibana API: http://localhost:5601
    - POST /api/data_views/data_view        -> data view
    - POST /api/saved_objects/lens/{id}     -> Lens visualisation
    - POST /api/saved_objects/dashboard/{id}-> dashboard
"""

import json
import sys
import time

try:
    import requests
except ImportError:
    print("ERROR: requests package missing.  Run:  pip install requests")
    sys.exit(1)

KIBANA_URL   = "http://localhost:5601"
DATA_VIEW_ID = "netapp-audit-dataview"
INDEX_PATTERN = "netapp-audit*"
WRITE_HEADERS = {"kbn-xsrf": "true", "Content-Type": "application/json"}


# ===========================================================================
# Kibana readiness
# ===========================================================================
def wait_for_kibana(timeout=180):
    print("[*] Waiting for Kibana at {} ...".format(KIBANA_URL))
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get("{}/api/status".format(KIBANA_URL), timeout=5)
            if r.status_code == 200:
                level = (r.json()
                         .get("status", {})
                         .get("overall", {})
                         .get("level", ""))
                if level in ("available", "degraded"):
                    print("[+] Kibana is ready (status={}).".format(level))
                    return True
        except requests.exceptions.ConnectionError:
            pass
        print("    ... not ready yet, retrying in 10 s")
        time.sleep(10)
    return False


# ===========================================================================
# Data view
# ===========================================================================
def create_data_view():
    url     = "{}/api/data_views/data_view".format(KIBANA_URL)
    payload = {
        "data_view": {
            "id":            DATA_VIEW_ID,
            "name":          "NetApp Audit Events",
            "title":         INDEX_PATTERN,
            "timeFieldName": "@timestamp",
        }
    }
    r = requests.post(url, headers=WRITE_HEADERS, json=payload)
    if r.status_code in (200, 201):
        print("[+] Data view created: {}  ({})".format(DATA_VIEW_ID, INDEX_PATTERN))
    elif r.status_code == 409 or "already exists" in r.text.lower():
        print("[*] Data view already exists, skipping.")
    else:
        print("WARN data view: {} {}".format(r.status_code, r.text[:300]))


# ===========================================================================
# Lens layer / column builders
# ===========================================================================
def _count_col(col_id, label="Count"):
    return {
        col_id: {
            "label":         label,
            "dataType":      "number",
            "operationType": "count",
            "isBucketed":    False,
            "scale":         "ratio",
            "sourceField":   "___records___",
        }
    }


def _cardinality_col(col_id, field, label):
    return {
        col_id: {
            "label":         label,
            "dataType":      "number",
            "operationType": "unique_count",
            "sourceField":   field,
            "isBucketed":    False,
            "scale":         "ratio",
            "params":        {},
        }
    }


def _terms_col(col_id, field, label, order_col, size=10):
    return {
        col_id: {
            "label":         label,
            "dataType":      "string",
            "operationType": "terms",
            "sourceField":   field,
            "isBucketed":    True,
            "scale":         "ordinal",
            "params": {
                "size":           size,
                "orderBy":        {"type": "column", "columnId": order_col},
                "orderDirection": "desc",
                "otherBucket":    True,
                "missingBucket":  False,
            },
        }
    }


def _date_col(col_id, label="Time", interval="auto"):
    return {
        col_id: {
            "label":         label,
            "dataType":      "date",
            "operationType": "date_histogram",
            "sourceField":   "@timestamp",
            "isBucketed":    True,
            "scale":         "interval",
            "params":        {"interval": interval, "includeEmptyRows": True},
        }
    }


def _layer(columns):
    return {
        "columnOrder":    list(columns.keys()),
        "columns":        columns,
        "indexPatternId": DATA_VIEW_ID,
    }


def _ref():
    return [{"name": "indexpattern-datasource-layer-layer1",
             "type": "index-pattern",
             "id":   DATA_VIEW_ID}]


def _base_state(layer, viz_section, kql_filter=None):
    filters = []
    if kql_filter:
        filters = [{
            "meta":  {"disabled": False, "negate": False, "alias": None,
                      "type": "custom"},
            "query": {"query_string": {"query": kql_filter, "analyze_wildcard": True}},
        }]
    return {
        "datasourceStates": {"formBased": {"layers": {"layer1": layer}}},
        "visualization":    viz_section,
        "query":            {"query": "", "language": "kuery"},
        "filters":          filters,
    }


# ===========================================================================
# Saved-object helpers
# ===========================================================================
def _upsert(obj_type, obj_id, attributes, references=None):
    """POST; if 409 conflict → PUT (update)."""
    url     = "{}/api/saved_objects/{}/{}".format(KIBANA_URL, obj_type, obj_id)
    payload = {"attributes": attributes}
    if references:
        payload["references"] = references

    r = requests.post(url, headers=WRITE_HEADERS, json=payload)
    if r.status_code in (200, 201):
        return True
    if r.status_code == 409:
        r2 = requests.put(url, headers=WRITE_HEADERS, json=payload)
        if r2.status_code in (200, 201):
            return True
        print("  WARN update {}/{}: {}".format(obj_type, obj_id, r2.text[:200]))
        return False
    print("  WARN create {}/{}: {} {}".format(obj_type, obj_id, r.status_code, r.text[:200]))
    return False


def _lens(viz_id, title, viz_type, layer, viz_section, kql_filter=None):
    state = _base_state(layer, viz_section, kql_filter)
    attrs = {"title": title, "visualizationType": viz_type,
             "state": state, "description": ""}
    ok = _upsert("lens", viz_id, attrs, references=_ref())
    status = "OK" if ok else "FAIL"
    print("    [{}] {}".format(status, title))
    return ok


# ===========================================================================
# Visualization factories
# ===========================================================================
def _metric(viz_id, title, label, kql_filter=None, cardinality_field=None):
    if cardinality_field:
        cols = {**_cardinality_col("col1", cardinality_field, label)}
    else:
        cols = {**_count_col("col1", label)}
    layer = _layer(cols)
    viz   = {"layerId": "layer1", "layerType": "data", "metricAccessor": "col1"}
    return _lens(viz_id, title, "lnsMetric", layer, viz, kql_filter)


def _bar_h(viz_id, title, field, label, size=10, kql_filter=None):
    cols  = {**_terms_col("col-bucket", field, label, "col-count", size),
             **_count_col("col-count")}
    layer = _layer(cols)
    viz   = {
        "preferredSeriesType": "bar_horizontal",
        "legend":  {"isVisible": True, "position": "right"},
        "valueLabels": "hide",
        "layers": [{"layerId": "layer1", "accessors": ["col-count"],
                    "xAccessor": "col-bucket", "seriesType": "bar_horizontal",
                    "layerType": "data"}],
    }
    return _lens(viz_id, title, "lnsXY", layer, viz, kql_filter)


def _timeline(viz_id, title, series_type="bar_stacked", kql_filter=None):
    cols  = {**_date_col("col-date"), **_count_col("col-count")}
    layer = _layer(cols)
    viz   = {
        "preferredSeriesType": series_type,
        "legend":  {"isVisible": True, "position": "right"},
        "valueLabels": "hide",
        "fittingFunction": "None",
        "layers": [{"layerId": "layer1", "accessors": ["col-count"],
                    "xAccessor": "col-date", "seriesType": series_type,
                    "layerType": "data"}],
    }
    return _lens(viz_id, title, "lnsXY", layer, viz, kql_filter)


def _pie(viz_id, title, field, label, is_donut=False, kql_filter=None):
    cols  = {**_terms_col("col-bucket", field, label, "col-count"),
             **_count_col("col-count")}
    layer = _layer(cols)
    viz   = {
        "shape": "donut" if is_donut else "pie",
        "layers": [{
            "layerId":        "layer1",
            "groups":         ["col-bucket"],
            "metric":         "col-count",
            "numberDisplay":  "percent",
            "categoryDisplay": "default",
            "legendDisplay":  "default",
            "nestedLegend":   False,
            "layerType":      "data",
        }],
    }
    return _lens(viz_id, title, "lnsPie", layer, viz, kql_filter)


def _table(viz_id, title, field, label, size=15, kql_filter=None):
    cols  = {**_terms_col("col-bucket", field, label, "col-count", size),
             **_count_col("col-count")}
    layer = _layer(cols)
    viz   = {
        "layerId":   "layer1",
        "layerType": "data",
        "columns": [
            {"columnId": "col-bucket", "isTransposed": False},
            {"columnId": "col-count",  "isTransposed": False},
        ],
        "sorting":       {"columnId": "col-count", "direction": "desc"},
        "rowHeight":     "single",
        "headerRowHeight": "single",
    }
    return _lens(viz_id, title, "lnsDatatable", layer, viz, kql_filter)


# ===========================================================================
# Create all visualizations
# ===========================================================================
def create_visualizations():
    print("\n[2/3] Creating Lens visualizations ...")

    # ---- Metrics -----------------------------------------------------------
    _metric("viz-001-total-events",  "Total Events",      "Events")
    _metric("viz-002-failed-events", "Failed Events",     "Failures",
            kql_filter="is_failure: true")
    _metric("viz-003-unique-users",  "Unique Users",      "Users",
            cardinality_field="user_name")
    _metric("viz-004-unique-ips",    "Unique Source IPs", "Source IPs",
            cardinality_field="source_ip")
    _metric("viz-005-security-events", "Security Events", "Security Events",
            kql_filter="is_security_event: true")

    # ---- Activity ----------------------------------------------------------
    _timeline("viz-010-hourly-timeline",  "Events Over Time",  "bar_stacked")
    _bar_h("viz-011-top-users",           "Top 10 Users",      "user_name",  "User")
    _pie("viz-012-event-types-pie",       "Event Type Distribution", "event_name", "Event")
    _pie("viz-013-protocol-pie",          "Protocol Distribution",   "protocol",   "Protocol")
    _pie("viz-014-result-pie",            "Success vs Failure",      "event_result", "Result",
         is_donut=True)
    _bar_h("viz-015-top-ips",            "Top Source IPs",    "source_ip",  "IP", size=15)
    _table("viz-016-top-objects",        "Most Accessed Objects", "object_name", "Object Path")

    # ---- Security ----------------------------------------------------------
    _timeline("viz-020-failures-timeline",  "Failures Over Time",
              kql_filter="is_failure: true")
    _bar_h("viz-021-top-failed-users",      "Top Users with Failures",
           "user_name", "User", kql_filter="is_failure: true")
    _pie("viz-022-security-events-pie",     "Security Event Types",
         "event_name", "Event", kql_filter="is_security_event: true")
    _timeline("viz-023-deletes-timeline",   "Delete Operations Over Time",
              kql_filter='event_id: ("4660" OR "4659" OR "9998")')
    _bar_h("viz-024-top-objects-security",  "Objects Most Often Deleted/Changed",
           "object_name", "Object", kql_filter='event_id: ("4660" OR "4659" OR "9998" OR "4670")')

    # ---- User activity -----------------------------------------------------
    _timeline("viz-030-user-timeline",      "User Activity Over Time", "area_stacked")
    _table("viz-031-top-objects-table",     "Top Accessed File Paths", "object_name", "Path", size=20)
    _bar_h("viz-032-top-user-domains",      "Activity by Domain", "user_domain", "Domain")
    _table("viz-033-event-id-table",        "Event-ID Breakdown", "event_id", "Event ID", size=15)


# ===========================================================================
# Dashboard builder
# ===========================================================================
def _dashboard(dash_id, title, description, panels):
    """
    panels: list of (viz_id, x, y, w, h)
    """
    panel_list = []
    references = []
    for i, (viz_id, x, y, w, h) in enumerate(panels):
        ref = "panel_{}".format(i)
        panel_list.append({
            "version":      "9.0.0",
            "type":         "lens",
            "gridData":     {"x": x, "y": y, "w": w, "h": h, "i": ref},
            "panelIndex":   ref,
            "embeddableConfig": {"enhancements": {}},
            "panelRefName": ref,
        })
        references.append({"name": ref, "type": "lens", "id": viz_id})

    attrs = {
        "title":       title,
        "description": description,
        "panelsJSON":  json.dumps(panel_list),
        "optionsJSON": json.dumps({"useMargins": True, "syncColors": False,
                                   "hidePanelTitles": False}),
        "version":     1,
        "timeRestore": False,
        "kibanaSavedObjectMeta": {
            "searchSourceJSON": json.dumps({
                "query":  {"language": "kuery", "query": ""},
                "filter": [],
            })
        },
    }
    ok = _upsert("dashboard", dash_id, attrs, references=references)
    print("    [{}] {}".format("OK" if ok else "FAIL", title))


# ===========================================================================
# Create all dashboards
# ===========================================================================
def create_dashboards():
    print("\n[3/3] Creating dashboards ...")

    # ---- Overview ----------------------------------------------------------
    # Grid 48 wide.  Row heights in grid units (~65 px each).
    #   Row 0 (y=0 h=6):  4 KPI metrics
    #   Row 1 (y=6 h=14): full-width timeline
    #   Row 2 (y=20 h=15): top users | event pie | protocol pie
    #   Row 3 (y=35 h=15): top IPs | result donut | top objects table
    overview_panels = [
        ("viz-001-total-events",     0,  0, 12, 6),
        ("viz-002-failed-events",   12,  0, 12, 6),
        ("viz-003-unique-users",    24,  0, 12, 6),
        ("viz-004-unique-ips",      36,  0, 12, 6),
        ("viz-010-hourly-timeline",  0,  6, 48, 14),
        ("viz-011-top-users",        0, 20, 24, 15),
        ("viz-012-event-types-pie", 24, 20, 12, 15),
        ("viz-013-protocol-pie",    36, 20, 12, 15),
        ("viz-015-top-ips",          0, 35, 24, 15),
        ("viz-014-result-pie",      24, 35, 12, 15),
        ("viz-016-top-objects",     36, 35, 12, 15),
    ]
    _dashboard(
        "dash-001-overview",
        "NetApp Audit - Overview",
        "Executive summary of all NetApp ONTAP NAS audit events.",
        overview_panels,
    )

    # ---- Security Alerts ---------------------------------------------------
    #   Row 0 (y=0 h=6):   2 KPI metrics (failures, security events)
    #   Row 1 (y=6 h=14):  failures over time
    #   Row 2 (y=20 h=15): top failed users | security event types pie
    #   Row 3 (y=35 h=14): delete operations timeline
    #   Row 4 (y=49 h=15): top deleted/changed objects
    security_panels = [
        ("viz-002-failed-events",       0,  0, 24, 6),
        ("viz-005-security-events",    24,  0, 24, 6),
        ("viz-020-failures-timeline",   0,  6, 48, 14),
        ("viz-021-top-failed-users",    0, 20, 24, 15),
        ("viz-022-security-events-pie",24, 20, 24, 15),
        ("viz-023-deletes-timeline",    0, 35, 48, 14),
        ("viz-024-top-objects-security",0, 49, 48, 15),
    ]
    _dashboard(
        "dash-002-security",
        "NetApp Audit - Security Alerts",
        "Failures, deletes, permission changes, and other security-relevant events.",
        security_panels,
    )

    # ---- User Activity -----------------------------------------------------
    #   Row 0 (y=0 h=18):  top users | protocol pie | domain bar
    #   Row 1 (y=18 h=14): user activity over time
    #   Row 2 (y=32 h=15): top accessed file paths
    #   Row 3 (y=47 h=15): event-ID table
    user_panels = [
        ("viz-011-top-users",       0,  0, 24, 18),
        ("viz-013-protocol-pie",   24,  0, 12, 18),
        ("viz-032-top-user-domains",36, 0, 12, 18),
        ("viz-030-user-timeline",   0, 18, 48, 14),
        ("viz-031-top-objects-table",0, 32, 48, 15),
        ("viz-033-event-id-table",  0, 47, 48, 15),
    ]
    _dashboard(
        "dash-003-users",
        "NetApp Audit - User Activity",
        "Per-user file access patterns, protocols, and accessed paths.",
        user_panels,
    )


# ===========================================================================
# Main
# ===========================================================================
def main():
    print("=" * 60)
    print("  NetApp Audit — Kibana Objects Setup")
    print("=" * 60)

    if not wait_for_kibana():
        print("\nERROR: Kibana is not responding at {}.".format(KIBANA_URL))
        print("       Start Kibana first (03_start_kibana.bat).")
        return 1

    print("\n[1/3] Creating data view ...")
    create_data_view()

    create_visualizations()
    create_dashboards()

    print("\n" + "=" * 60)
    print("[+] All Kibana objects created successfully!")
    print()
    print("Open Kibana:  http://localhost:5601")
    print("  -> Menu -> Dashboards -> NetApp Audit - Overview")
    print("  -> Menu -> Dashboards -> NetApp Audit - Security Alerts")
    print("  -> Menu -> Dashboards -> NetApp Audit - User Activity")
    print()
    print("Tip: set the time picker to 'Last 30 days' to see all demo data.")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
