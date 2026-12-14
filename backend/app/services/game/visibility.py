"""Shared visibility and fog-of-war formatting for player and region state."""
from collections.abc import Iterable
from typing import Any

# Default field sets used when explicit model schemas are omitted in this showcase.
PUBLIC_PLAYER_FIELDS: tuple[str, ...] = ("frontend_id", "name", "user_color", "capital_id", "player_regions", "total_score")
PRIVATE_PLAYER_FIELDS: tuple[str, ...] = ("economy_data", "population_data", "army_data", "products_data", "diplomacy_data", "development_tree", "spy_data", "active_effects")
PUBLIC_REGION_FIELDS: tuple[str, ...] = ("region_id", "name", "owner_frontend_id", "is_capital")
PRIVATE_REGION_FIELDS: tuple[str, ...] = ("economy_data", "population_data", "army_data", "active_effects")


def format_visibility_state(
    regions_data: dict[str, dict[str, Any]],
    players_data: dict[str, dict[str, Any]],
    player_frontend_id: str,
    eliminated_players: Iterable[str] = (),
    include_sabotage_authored: bool = False,
) -> dict[str, dict[str, Any]]:
    """Build a visibility-filtered snapshot of players and regions for a single player."""
    eliminated_set = set(eliminated_players)
    is_eliminated = player_frontend_id in eliminated_set
    data: dict[str, dict[str, Any]] = {"players": {}, "regions": {}}

    current_player_info = players_data.get(player_frontend_id, {}) if not is_eliminated else {}
    diplomacy = current_player_info.get("diplomacy_data", {}) if not is_eliminated else {}
    my_allies = diplomacy.get("alliance", {}) if isinstance(diplomacy, dict) else {}
    my_enemies = diplomacy.get("enemies", {}) if isinstance(diplomacy, dict) else {}

    # 1. Players visibility section
    for frontend_id, player in players_data.items():
        data["players"][frontend_id] = {
            field: player.get(field) for field in PUBLIC_PLAYER_FIELDS
        }

        if not is_eliminated and frontend_id == player_frontend_id:
            for field in PRIVATE_PLAYER_FIELDS:
                data["players"][frontend_id][field] = player.get(
                    field, [] if field == "active_effects" else None
                )

    if not is_eliminated:
        for frontend_id, fields in current_player_info.get("private_players_data_access", {}).items():
            if frontend_id in players_data:
                for field in fields:
                    data["players"][frontend_id][field] = players_data[frontend_id].get(
                        field, [] if field == "active_effects" else None
                    )

        for ally_id in my_allies:
            if ally_id in players_data:
                data["players"][ally_id]["army_data"] = players_data[ally_id].get("army_data")

        for enemy_id in my_enemies:
            if enemy_id in players_data:
                data["players"][enemy_id]["army_data"] = players_data[enemy_id].get("army_data")

        if include_sabotage_authored:
            for other_fid, other_player in players_data.items():
                if other_fid != player_frontend_id and other_fid in data["players"]:
                    applied_effects = [
                        e
                        for e in other_player.get("active_effects", [])
                        if e.get("source") == player_frontend_id and e.get("rounds_left", 0) > 0
                    ]
                    if applied_effects:
                        existing = data["players"][other_fid].get("active_effects") or []
                        data["players"][other_fid]["active_effects"] = existing + applied_effects

    # 2. Regions visibility section
    for region_id, region in regions_data.items():
        data["regions"][region_id] = {
            field: region.get(field) for field in PUBLIC_REGION_FIELDS
        }

        if not is_eliminated:
            owner_fid = region.get("owner_frontend_id")
            army_data = region.get("army_data")
            allied_units = army_data.get("allied_units", {}) if isinstance(army_data, dict) else {}
            has_stationed_troops = player_frontend_id in allied_units

            if not owner_fid or owner_fid == player_frontend_id or owner_fid in my_allies or has_stationed_troops:
                for field in PRIVATE_REGION_FIELDS:
                    data["regions"][region_id][field] = region.get(
                        field, [] if field == "active_effects" else None
                    )
            elif owner_fid in my_enemies:
                data["regions"][region_id]["army_data"] = region.get("army_data")

    if not is_eliminated:
        private_regions_access = current_player_info.get("private_regions_data_access", {})
        for region_id, fields in private_regions_access.items():
            if region_id in regions_data:
                for field in fields:
                    data["regions"][region_id][field] = regions_data[region_id].get(field)

        private_players_access = current_player_info.get("private_players_data_access", {})
        for region_id, region in regions_data.items():
            owner_fid = region.get("owner_frontend_id")
            if owner_fid and owner_fid in private_players_access and region_id in data["regions"]:
                owner_spy_access = private_players_access[owner_fid]
                if "region_economy_data" in owner_spy_access:
                    data["regions"][region_id]["economy_data"] = region.get("economy_data")
                if "region_army_data" in owner_spy_access:
                    data["regions"][region_id]["army_data"] = region.get("army_data")

        if include_sabotage_authored:
            for reg_id, reg in regions_data.items():
                if reg.get("owner_frontend_id") != player_frontend_id and reg_id in data["regions"]:
                    applied_effects = [
                        e
                        for e in reg.get("active_effects", [])
                        if e.get("source") == player_frontend_id and e.get("rounds_left", 0) > 0
                    ]
                    if applied_effects:
                        existing = data["regions"][reg_id].get("active_effects") or []
                        data["regions"][reg_id]["active_effects"] = existing + applied_effects

    return data

