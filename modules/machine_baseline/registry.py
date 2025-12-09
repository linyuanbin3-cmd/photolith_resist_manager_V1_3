from flask import current_app

from .config import MACHINE_REGISTRY
from .services import flex as generic


def register_machine_routes(bp, keys=None):
    """
    Register a standard set of routes for machines listed in MACHINE_REGISTRY.
    This helper only defines the route functions; callers should invoke it
    when they are ready to replace explicit route definitions.

    Note: This function does NOT check for existing endpoints. Callers
    should avoid double-registering endpoints.
    """
    if keys is None:
        keys = list(MACHINE_REGISTRY.keys())

    for mk in keys:
        cfg = MACHINE_REGISTRY.get(mk)
        if not cfg:
            continue

        machine_key = mk
        tmpl = cfg.get("template")
        cols_tmpl = cfg.get("columns_template")
        charts_tmpl = cfg.get("charts_template")

        lower = machine_key.lower().replace("-", "_")

        # page
        bp.add_url_rule(f"/baseline/{lower}", endpoint=f"{lower}_page", view_func=lambda mk=machine_key, t=tmpl: generic.generic_sheet_page(mk, t), methods=["GET"]) 

        # export/import
        def _export(mk=machine_key):
            sheet = generic.get_or_create_sheet(mk)
            return generic.generic_export(sheet)

        def _import(mk=machine_key):
            sheet = generic.get_or_create_sheet(mk)
            return generic.generic_import(sheet)

        bp.add_url_rule(f"/baseline/{lower}/export", endpoint=f"{lower}_export", view_func=_export, methods=["GET"]) 
        bp.add_url_rule(f"/baseline/{lower}/import", endpoint=f"{lower}_import", view_func=_import, methods=["POST"]) 

        # columns/charts pages
        bp.add_url_rule(f"/baseline/{lower}/columns", endpoint=f"{lower}_columns_page", view_func=lambda mk=machine_key, t=cols_tmpl: generic.generic_columns_page(mk, t), methods=["GET"]) 
        bp.add_url_rule(f"/baseline/{lower}/charts", endpoint=f"{lower}_charts_page", view_func=lambda mk=machine_key, t=charts_tmpl: generic.generic_charts_page(mk, t), methods=["GET"]) 

        # remark update
        bp.add_url_rule(f"/baseline/{lower}/rows/remark", endpoint=f"{lower}_update_remark", view_func=generic.generic_update_remark, methods=["POST"]) 

        # chart CRUD
        bp.add_url_rule(f"/baseline/{lower}/charts/add", endpoint=f"{lower}_chart_add", view_func=lambda mk=machine_key: generic.generic_chart_add(mk), methods=["POST"]) 
        bp.add_url_rule(f"/baseline/{lower}/charts/<int:config_id>/update", endpoint=f"{lower}_chart_update", view_func=lambda config_id, mk=machine_key: generic.generic_chart_update(config_id, mk), methods=["POST"]) 
        bp.add_url_rule(f"/baseline/{lower}/charts/<int:config_id>/delete", endpoint=f"{lower}_chart_delete", view_func=lambda config_id, mk=machine_key: generic.generic_chart_delete(config_id, mk), methods=["POST"]) 

        # column CRUD
        bp.add_url_rule(f"/baseline/{lower}/columns/add", endpoint=f"{lower}_column_add", view_func=lambda mk=machine_key: generic.generic_column_add(mk), methods=["POST"]) 
        bp.add_url_rule(f"/baseline/{lower}/columns/<int:column_id>/update", endpoint=f"{lower}_column_update", view_func=lambda column_id, mk=machine_key: generic.generic_column_update(column_id, mk), methods=["POST"]) 
        bp.add_url_rule(f"/baseline/{lower}/columns/<int:column_id>/delete", endpoint=f"{lower}_column_delete", view_func=lambda column_id, mk=machine_key: generic.generic_column_delete(column_id, mk), methods=["POST"]) 

        # row CRUD
        bp.add_url_rule(f"/baseline/{lower}/add", endpoint=f"{lower}_add_row", view_func=lambda mk=machine_key: generic.generic_add_row(mk), methods=["POST"]) 
        bp.add_url_rule(f"/baseline/{lower}/update/<int:row_id>", endpoint=f"{lower}_update_row", view_func=lambda row_id, mk=machine_key: generic.generic_update_row(row_id, mk), methods=["POST"]) 
        # register both names: templates expect `<machine>_delete`,
        # internal code used `<machine>_delete_rows` previously — support both
        delete_view = (lambda mk=machine_key: generic.generic_delete_rows(mk))
        bp.add_url_rule(f"/baseline/{lower}/delete", endpoint=f"{lower}_delete_rows", view_func=delete_view, methods=["POST"]) 
        bp.add_url_rule(f"/baseline/{lower}/delete", endpoint=f"{lower}_delete", view_func=delete_view, methods=["POST"]) 
