"""Machine registry/config for machine_baseline.

Defines machine keys, display names, and template names so handlers can be generic.
"""

MACHINE_REGISTRY = {
    "MLA150": {
        "machine": "MLA150",
        "display": "MLA150 Baseline",
        "template": "machine_mla150.html",
        "columns_template": "machine_baseline/columns_page.html",
        "charts_template": "machine_baseline/charts_page.html",
        "page_endpoint": "machine.mla150_page",
    },
    "MA8": {
        "machine": "MA8",
        "display": "MA8 Baseline",
        "template": "machine_mla150.html",
        "columns_template": "machine_baseline/columns_page.html",
        "charts_template": "machine_baseline/charts_page.html",
        "page_endpoint": "machine.ma8_page",
    },
    "DUV": {
        "machine": "DUV",
        "display": "DUV Baseline",
        "template": "machine_mla150.html",
        "columns_template": "machine_baseline/columns_page.html",
        "charts_template": "machine_baseline/charts_page.html",
        "page_endpoint": "machine.duv_page",
    },
    "DWL66-1": {
        "machine": "DWL66-1",
        "display": "DWL66-1 Baseline",
        "template": "machine_mla150.html",
        "columns_template": "machine_baseline/columns_page.html",
        "charts_template": "machine_baseline/charts_page.html",
        "page_endpoint": "machine.dwl66_1_page",
    },
    "DWL66-2": {
        "machine": "DWL66-2",
        "display": "DWL66-2 Baseline",
        "template": "machine_mla150.html",
        "columns_template": "machine_baseline/columns_page.html",
        "charts_template": "machine_baseline/charts_page.html",
        "page_endpoint": "machine.dwl66_2_page",
    },
    "LA200": {
        "machine": "LA200",
        "display": "LA200 Baseline",
        "template": "machine_mla150.html",
        "columns_template": "machine_baseline/columns_page.html",
        "charts_template": "machine_baseline/charts_page.html",
        "page_endpoint": "machine.la200_page",
    },
    "Ellipsometer": {
        "machine": "Ellipsometer",
        "display": "Ellipsometer Baseline",
        "template": "machine_mla150.html",
        "columns_template": "machine_baseline/columns_page.html",
        "charts_template": "machine_baseline/charts_page.html",
        "page_endpoint": "machine.ellipsometer_page",
    },
}
