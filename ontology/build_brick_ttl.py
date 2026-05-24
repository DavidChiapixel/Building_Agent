from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS


BRICK = Namespace("https://brickschema.org/schema/Brick#")
BLDG = Namespace("urn:kth:a0043032#")
MVP = Namespace("urn:kth:a0043032:mvp#")
UNIT = Namespace("http://qudt.org/vocab/unit/")


# ---------------------------------------------------------------------
# 1. Specific Brick point types, not generic brick:Point only
# ---------------------------------------------------------------------

POINT_CLASS_MAP: dict[str, str] = {
    # Outdoor / AHU air temperatures
    "Outdoor_Air_Temperature": "Outside_Air_Temperature_Sensor",
    "Outdoor_Air_Temperature_AHU": "Outside_Air_Temperature_Sensor",
    "Supply_Air_Temperature": "Supply_Air_Temperature_Sensor",
    "Temperature_After_Heat_Recovery": "Air_Temperature_Sensor",
    "Return_or_Exhaust_Air_Temperature": "Return_Air_Temperature_Sensor",
    "Frost_Protection_Temperature": "Air_Temperature_Sensor",

    # Airflow / pressure
    "Supply_Airflow": "Supply_Air_Flow_Sensor",
    "Exhaust_Airflow": "Exhaust_Air_Flow_Sensor",
    "Zone_Supply_Airflow": "Supply_Air_Flow_Sensor",
    "Zone_Exhaust_Airflow": "Exhaust_Air_Flow_Sensor",
    "Supply_Duct_Static_Pressure": "Static_Pressure_Sensor",
    "Exhaust_Duct_Static_Pressure": "Static_Pressure_Sensor",

    # Fans / electricity
    "Specific_Fan_Power": "Sensor",
    "AHU_Specific_Fan_Power": "Sensor",
    "Supply_Fan_Frequency": "Frequency_Sensor",
    "Return_Fan_Frequency": "Frequency_Sensor",
    "Supply_Fan_Power": "Power_Sensor",
    "Return_Fan_Power": "Power_Sensor",
    "Total_AHU_Electricity": "Energy_Sensor",

    # Heat recovery / valves
    "Heat_Recovery_Command": "Command",
    "Heat_Recovery_Efficiency": "Sensor",
    "Heating_Coil_Valve_Command": "Valve_Position_Command",
    "Cooling_Coil_Valve_Command": "Valve_Position_Command",
    "Zone_Heating_Valve_Command": "Valve_Position_Command",

    # Dampers: open/closed indication is status, not command
    "Outdoor_Air_Damper_OpenClosed": "Damper_Position_Status",
    "Supply_Air_Damper_OpenClosed": "Damper_Position_Status",
    "Exhaust_Air_Damper_OpenClosed": "Damper_Position_Status",
    "Relief_or_Exhaust_Damper_OpenClosed": "Damper_Position_Status",

    # Zone
    "Zone_or_Return_Air_Temperature": "Zone_Air_Temperature_Sensor",
    "Zone_CO2": "CO2_Sensor",
    "Zone_Setpoint_Adjustment": "Temperature_Setpoint",

    # Heating / cooling meter circuits
    "Heating_Meter_Instantaneous_Power": "Power_Sensor",
    "Heating_Water_Flow": "Water_Flow_Sensor",
    "Heating_Supply_Temperature": "Water_Temperature_Sensor",
    "Heating_Return_Temperature": "Water_Temperature_Sensor",
    "Cooling_Meter_Instantaneous_Power": "Power_Sensor",
    "Cooling_Water_Flow": "Water_Flow_Sensor",
    "Cooling_Supply_Temperature": "Water_Temperature_Sensor",
    "Cooling_Return_Temperature": "Water_Temperature_Sensor",

    # Subcircuits
    "Ventilation_Heating_Pump_Power": "Power_Sensor",
    "Ventilation_Heating_Differential_Pressure": "Differential_Pressure_Sensor",
    "Ventilation_Heating_Supply_Temperature": "Water_Temperature_Sensor",
    "Ventilation_Heating_Valve_Command": "Valve_Position_Command",
    "Cooling_Pump_Power": "Power_Sensor",
    "Cooling_Differential_Pressure": "Differential_Pressure_Sensor",
    "Cooling_Valve_Command": "Valve_Position_Command",
}


UNIT_MAP_BY_ROLE: dict[str, URIRef] = {
    "Outdoor_Air_Temperature": UNIT.DEG_C,
    "Outdoor_Air_Temperature_AHU": UNIT.DEG_C,
    "Supply_Air_Temperature": UNIT.DEG_C,
    "Temperature_After_Heat_Recovery": UNIT.DEG_C,
    "Return_or_Exhaust_Air_Temperature": UNIT.DEG_C,
    "Frost_Protection_Temperature": UNIT.DEG_C,
    "Zone_or_Return_Air_Temperature": UNIT.DEG_C,

    "Supply_Airflow": UNIT["L-PER-SEC"],
    "Exhaust_Airflow": UNIT["L-PER-SEC"],
    "Zone_Supply_Airflow": UNIT["L-PER-SEC"],
    "Zone_Exhaust_Airflow": UNIT["L-PER-SEC"],

    "Supply_Duct_Static_Pressure": UNIT.PA,
    "Exhaust_Duct_Static_Pressure": UNIT.PA,
    "Ventilation_Heating_Differential_Pressure": UNIT.KiloPA,
    "Cooling_Differential_Pressure": UNIT.KiloPA,

    "Zone_CO2": UNIT.PPM,
    "Specific_Fan_Power": UNIT["KiloW-PER-M3-PER-SEC"],
    "AHU_Specific_Fan_Power": UNIT["KiloW-PER-M3-PER-SEC"],

    "Supply_Fan_Frequency": UNIT.HZ,
    "Return_Fan_Frequency": UNIT.HZ,
    "Supply_Fan_Power": UNIT.KiloW,
    "Return_Fan_Power": UNIT.KiloW,
    "Ventilation_Heating_Pump_Power": UNIT.KiloW,
    "Cooling_Pump_Power": UNIT.KiloW,

    "Heat_Recovery_Command": UNIT.PERCENT,
    "Heat_Recovery_Efficiency": UNIT.PERCENT,
    "Heating_Coil_Valve_Command": UNIT.PERCENT,
    "Cooling_Coil_Valve_Command": UNIT.PERCENT,
    "Zone_Heating_Valve_Command": UNIT.PERCENT,
    "Ventilation_Heating_Valve_Command": UNIT.PERCENT,
    "Cooling_Valve_Command": UNIT.PERCENT,

    "Heating_Meter_Instantaneous_Power": UNIT.KiloW,
    "Cooling_Meter_Instantaneous_Power": UNIT.KiloW,
    "Total_AHU_Electricity": UNIT.KiloW_HR,
    "Heating_Water_Flow": UNIT["L-PER-SEC"],
    "Cooling_Water_Flow": UNIT["L-PER-SEC"],
    "Heating_Supply_Temperature": UNIT.DEG_C,
    "Heating_Return_Temperature": UNIT.DEG_C,
    "Cooling_Supply_Temperature": UNIT.DEG_C,
    "Cooling_Return_Temperature": UNIT.DEG_C,
}


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def safe_id(text: str) -> str:
    text = text.strip()
    text = text.replace("KTH_A0043032_", "")
    text = text.replace("43-32/", "")
    text = re.sub(r"[^A-Za-z0-9_]+", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_")


def literal_label(text: str) -> Literal:
    return Literal(text.replace("_", " "))


def floor_from_room_id(room_id: str) -> str:
    # RU420_420 -> Floor_4, RU550_550 -> Floor_5
    m = re.search(r"(\d)", room_id)
    return f"Floor_{m.group(1)}" if m else "Floor_Unknown"


def normalize_raw_tag(raw_tag: str) -> str:
    # Defensive only; you said you already fixed this typo in JSON.
    return raw_tag.replace("LB10N", "LB101")


def add_entity(g: Graph, uri: URIRef, brick_class: str, label: str | None = None) -> None:
    g.add((uri, RDF.type, BRICK[brick_class]))
    if label:
        g.add((uri, RDFS.label, Literal(label)))


# ---------------------------------------------------------------------
# 2. One unique node per raw SCADA tag
# ---------------------------------------------------------------------

class BrickBuilder:
    def __init__(self) -> None:
        self.g = Graph()
        self.point_registry: dict[str, URIRef] = {}

        self.g.bind("brick", BRICK)
        self.g.bind("bldg", BLDG)
        self.g.bind("mvp", MVP)
        self.g.bind("rdfs", RDFS)
        self.g.bind("unit", UNIT)

    def add_point(
        self,
        owner: URIRef,
        raw_tag: str,
        role: str,
        *,
        category: str | None = None,
        subsection: str | None = None,
        ownership: str = "primary",
    ) -> URIRef:
        raw_tag = normalize_raw_tag(raw_tag)
        point_uri = BLDG[safe_id(raw_tag)]

        if raw_tag in self.point_registry:
            point_uri = self.point_registry[raw_tag]
            self.g.add((point_uri, MVP.alsoRole, Literal(role)))
            self.g.add((owner, MVP.usesPoint, point_uri))
            return point_uri

        self.point_registry[raw_tag] = point_uri

        point_class = POINT_CLASS_MAP.get(role, "Point")

        # Materialize both generic and specific type for easier Neo4j queries.
        self.g.add((point_uri, RDF.type, BRICK.Point))
        self.g.add((point_uri, RDF.type, BRICK[point_class]))
        self.g.add((point_uri, RDFS.label, literal_label(role)))
        self.g.add((point_uri, MVP.rawTag, Literal(raw_tag)))
        self.g.add((point_uri, MVP.role, Literal(role)))

        if category:
            self.g.add((point_uri, MVP.category, Literal(category)))
        if subsection:
            self.g.add((point_uri, MVP.subsection, Literal(subsection)))

        unit = UNIT_MAP_BY_ROLE.get(role)
        if unit:
            self.g.add((point_uri, MVP.unit, unit))

        if ownership == "primary":
            self.g.add((owner, BRICK.hasPoint, point_uri))
            self.g.add((point_uri, BRICK.isPointOf, owner))
        else:
            self.g.add((owner, MVP.usesPoint, point_uri))

        self.link_point_to_reasoning_variable(point_uri, role)
        return point_uri

    # -----------------------------------------------------------------
    # 6. Physical AHU decomposition
    # -----------------------------------------------------------------

    def build_base_assets(self, building_id: str) -> dict[str, URIRef]:
        building = BLDG[building_id]
        add_entity(self.g, building, "Building", "KTH A0043032")

        floors = {
            "Floor_4": BLDG.Floor_4,
            "Floor_5": BLDG.Floor_5,
            "Floor_6": BLDG.Floor_6,
        }

        for label, uri in floors.items():
            add_entity(self.g, uri, "Floor", label.replace("_", " "))
            self.g.add((building, BRICK.hasPart, uri))
            self.g.add((uri, BRICK.isPartOf, building))

        ahu = BLDG.AHU_LB101
        add_entity(self.g, ahu, "AHU", "LB101")

        ahu_parts = {
            "Supply_Fan_LB101": "Supply_Fan",
            "Return_Fan_LB101": "Return_Fan",
            "Heat_Recovery_LB101": "Heat_Exchanger",
            "Heating_Coil_LB101": "Heating_Coil",
            "Cooling_Coil_LB101": "Cooling_Coil",
            "Outdoor_Air_Damper_LB101": "Outside_Damper",
            "Supply_Air_Damper_LB101": "Damper",
            "Exhaust_Air_Damper_LB101": "Exhaust_Damper",
            "Relief_Air_Damper_LB101": "Relief_Damper",
        }

        asset_uris = {
            "building": building,
            "ahu": ahu,
            **floors,
        }

        self.g.add((building, BRICK.hasPart, ahu))
        self.g.add((ahu, BRICK.isPartOf, building))

        for local_name, brick_class in ahu_parts.items():
            uri = BLDG[local_name]
            add_entity(self.g, uri, brick_class, local_name.replace("_", " "))
            self.g.add((ahu, BRICK.hasPart, uri))
            self.g.add((uri, BRICK.isPartOf, ahu))
            asset_uris[local_name] = uri

        return asset_uris

    def owner_for_ahu_role(self, role: str, assets: dict[str, URIRef]) -> URIRef:
        mapping = {
            "Supply_Fan_Frequency": "Supply_Fan_LB101",
            "Supply_Fan_Power": "Supply_Fan_LB101",
            "Return_Fan_Frequency": "Return_Fan_LB101",
            "Return_Fan_Power": "Return_Fan_LB101",

            "Heat_Recovery_Command": "Heat_Recovery_LB101",
            "Heat_Recovery_Efficiency": "Heat_Recovery_LB101",

            "Heating_Coil_Valve_Command": "Heating_Coil_LB101",
            "Cooling_Coil_Valve_Command": "Cooling_Coil_LB101",

            "Outdoor_Air_Damper_OpenClosed": "Outdoor_Air_Damper_LB101",
            "Supply_Air_Damper_OpenClosed": "Supply_Air_Damper_LB101",
            "Exhaust_Air_Damper_OpenClosed": "Exhaust_Air_Damper_LB101",
            "Relief_or_Exhaust_Damper_OpenClosed": "Relief_Air_Damper_LB101",
        }
        return assets.get(mapping.get(role, ""), assets["ahu"])

    # -----------------------------------------------------------------
    # 7. Energy system separation
    # -----------------------------------------------------------------

    def build_energy_systems(self, building: URIRef, assets: dict[str, URIRef]) -> dict[str, URIRef]:
        energy_system = BLDG.Energy_System
        add_entity(self.g, energy_system, "Energy_System", "Energy System")
        self.g.add((building, BRICK.hasPart, energy_system))
        self.g.add((energy_system, BRICK.isPartOf, building))

        systems = {
            "ahu_electricity": ("AHU_Electricity", "Electrical_System", "AHU electricity / fan energy"),
            "heating_circuit": ("Heating_Circuit_VP101", "Heating_System", "Heating meter circuit VP101"),
            "cooling_circuit": ("Cooling_Circuit_KP101", "Cooling_System", "Cooling meter circuit KP101"),
            "ventilation_heating_subcircuit": (
                "Ventilation_Heating_Subcircuit_VS101",
                "Heating_System",
                "Ventilation heating subcircuit VS101",
            ),
            "cooling_subcircuit": (
                "Cooling_Subcircuit_KB101",
                "Cooling_System",
                "Cooling subcircuit KB101",
            ),
        }

        result: dict[str, URIRef] = {"energy_system": energy_system}

        for key, (local_name, brick_class, label) in systems.items():
            uri = BLDG[local_name]
            add_entity(self.g, uri, brick_class, label)
            self.g.add((energy_system, BRICK.hasPart, uri))
            self.g.add((uri, BRICK.isPartOf, energy_system))
            result[key] = uri

        # Hydronic topology toward AHU coils.
        self.g.add((result["heating_circuit"], BRICK.feeds, assets["Heating_Coil_LB101"]))
        self.g.add((result["ventilation_heating_subcircuit"], BRICK.feeds, assets["Heating_Coil_LB101"]))
        self.g.add((result["cooling_circuit"], BRICK.feeds, assets["Cooling_Coil_LB101"]))
        self.g.add((result["cooling_subcircuit"], BRICK.feeds, assets["Cooling_Coil_LB101"]))

        return result

    # -----------------------------------------------------------------
    # 8–9. Role naming + causal/reasoning overlay
    # -----------------------------------------------------------------

    def add_variable(self, name: str, label: str | None = None) -> URIRef:
        var = BLDG[f"Variable_{safe_id(name)}"]
        self.g.add((var, RDF.type, MVP.Variable))
        self.g.add((var, RDFS.label, Literal(label or name.replace("_", " "))))
        return var

    def add_causal_edge(self, src: str, pred: URIRef, dst: str, reason: str) -> None:
        src_var = self.add_variable(src)
        dst_var = self.add_variable(dst)
        self.g.add((src_var, pred, dst_var))

        edge_note = BLDG[f"Causal_Note_{safe_id(src)}_{safe_id(dst)}"]
        self.g.add((edge_note, RDF.type, MVP.Causal_Assumption))
        self.g.add((edge_note, MVP.sourceVariable, src_var))
        self.g.add((edge_note, MVP.targetVariable, dst_var))
        self.g.add((edge_note, MVP.reason, Literal(reason)))

    def build_reasoning_overlay(self) -> None:
        diagnosis = BLDG.Ventilation_Comfort_Energy_Diagnosis
        self.g.add((diagnosis, RDF.type, MVP.Analysis_Context))
        self.g.add((diagnosis, RDFS.label, Literal("Ventilation comfort to energy diagnosis")))

        chains = [
            ("Zone_CO2", MVP.increases, "Airflow_Demand", "High CO2 should increase ventilation demand."),
            ("Zone_Temperature_Error", MVP.increases, "Airflow_Demand", "Temperature deviation can increase ventilation or conditioning demand."),
            ("Airflow_Demand", MVP.increases, "Zone_Supply_Airflow", "Demand-controlled ventilation should increase zone airflow."),
            ("Zone_Supply_Airflow", MVP.rollsUpTo, "AHU_Supply_Airflow", "Zone airflow contributes to total AHU airflow."),
            ("AHU_Supply_Airflow", MVP.increases, "Fan_Power", "Higher airflow generally requires higher fan power."),
            ("Fan_Power", MVP.contributesTo, "Total_AHU_Electricity", "Fan power contributes to AHU electricity use."),
            ("Heating_Valve_Command", MVP.increases, "Heating_Energy", "Open heating valves indicate heating demand."),
            ("Cooling_Valve_Command", MVP.increases, "Cooling_Energy", "Open cooling valves indicate cooling demand."),
        ]

        for src, pred, dst, reason in chains:
            self.add_causal_edge(src, pred, dst, reason)

    def link_point_to_reasoning_variable(self, point_uri: URIRef, role: str) -> None:
        role_to_variables = {
            "Zone_CO2": ["Zone_CO2"],
            "Zone_or_Return_Air_Temperature": ["Zone_Temperature", "Zone_Temperature_Error"],
            "Zone_Supply_Airflow": ["Zone_Supply_Airflow"],
            "Supply_Airflow": ["AHU_Supply_Airflow"],
            "Specific_Fan_Power": ["Specific_Fan_Power"],
            "AHU_Specific_Fan_Power": ["Specific_Fan_Power"],
            "Supply_Fan_Power": ["Fan_Power"],
            "Return_Fan_Power": ["Fan_Power"],
            "Total_AHU_Electricity": ["Total_AHU_Electricity"],
            "Heating_Coil_Valve_Command": ["Heating_Valve_Command"],
            "Zone_Heating_Valve_Command": ["Heating_Valve_Command"],
            "Ventilation_Heating_Valve_Command": ["Heating_Valve_Command"],
            "Cooling_Coil_Valve_Command": ["Cooling_Valve_Command"],
            "Cooling_Valve_Command": ["Cooling_Valve_Command"],
            "Heating_Meter_Instantaneous_Power": ["Heating_Energy"],
            "Cooling_Meter_Instantaneous_Power": ["Cooling_Energy"],
        }

        for var_name in role_to_variables.get(role, []):
            var = self.add_variable(var_name)
            self.g.add((point_uri, MVP.observes, var))
            self.g.add((var, MVP.observedBy, point_uri))

    # -----------------------------------------------------------------
    # Main build
    # -----------------------------------------------------------------

    def build(self, data: dict[str, Any]) -> Graph:
        assets = self.build_base_assets(data["building"])
        building = assets["building"]
        ahu = assets["ahu"]
        energy_assets = self.build_energy_systems(building, assets)

        categories = data["categories"]

        # Outdoor
        for raw_tag, meta in categories.get("outdoor", {}).get("points", {}).items():
            self.add_point(
                building,
                raw_tag,
                meta["name"],
                category="outdoor",
                subsection="outdoor",
            )

        # AHU air-side points with richer ownership
        ahu_sections = categories["ahu_airside"]["subsections"]
        for subsection_key, subsection in ahu_sections.items():
            for raw_tag, meta in subsection.get("points", {}).items():
                role = meta["name"]
                owner = self.owner_for_ahu_role(role, assets)
                self.add_point(
                    owner,
                    raw_tag,
                    role,
                    category="ahu_airside",
                    subsection=subsection_key,
                )

        # Zones and rooms
        rooms = categories["zones"]["rooms"]
        for room_id, room_meta in rooms.items():
            floor_id = floor_from_room_id(room_id)
            floor = assets.get(floor_id, BLDG[floor_id])

            room = BLDG[f"Room_{safe_id(room_id)}"]
            zone = BLDG[f"Zone_{safe_id(room_id)}"]

            add_entity(self.g, room, "Room", room_meta.get("label", room_id))
            add_entity(self.g, zone, "HVAC_Zone", f"HVAC zone for {room_meta.get('label', room_id)}")

            # 3. Canonical Brick direction: Floor hasPart Room; Zone hasPart Room.
            self.g.add((floor, BRICK.hasPart, room))
            self.g.add((room, BRICK.isPartOf, floor))
            self.g.add((zone, BRICK.hasPart, room))
            self.g.add((room, BRICK.isPartOf, zone))

            # AHU topology
            self.g.add((ahu, BRICK.feeds, zone))
            self.g.add((zone, BRICK.isFedBy, ahu))

            for raw_tag, meta in room_meta.get("points", {}).items():
                self.add_point(
                    zone,
                    raw_tag,
                    meta["name"],
                    category="zones",
                    subsection=room_id,
                )

        # Energy and hydronic points
        energy_sections = categories["energy"]["subsections"]
        for subsection_key, subsection in energy_sections.items():
            owner = energy_assets.get(subsection_key, energy_assets["energy_system"])

            for raw_tag, meta in subsection.get("points", {}).items():
                role = meta["name"]

                # 2. SFP is physically an AHU KPI; energy analysis uses it.
                if normalize_raw_tag(raw_tag) == "KTH_A0043032_LB101_130_SFP_MV":
                    ownership = "analysis"
                else:
                    ownership = "primary"

                self.add_point(
                    owner,
                    raw_tag,
                    role,
                    category="energy",
                    subsection=subsection_key,
                    ownership=ownership,
                )

        # Explicit analysis contexts
        ahu_electricity_analysis = BLDG.AHU_Electricity_Analysis
        self.g.add((ahu_electricity_analysis, RDF.type, MVP.Analysis_Context))
        self.g.add((ahu_electricity_analysis, RDFS.label, Literal("AHU electricity analysis")))

        for raw_tag in [
            "KTH_A0043032_LB101_130_SFP_MV",
            "KTH_A0043032_LB101_130_U201_P",
            "KTH_A0043032_LB101_130_U202_P",
            "KTH_A0043032_AS101_120_MX41_EM",
        ]:
            p = self.point_registry.get(normalize_raw_tag(raw_tag))
            if p:
                self.g.add((ahu_electricity_analysis, MVP.usesPoint, p))

        self.build_reasoning_overlay()
        return self.g


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default="config/selected_sensors.json",
        help="Path to your selected sensors JSON file.",
    )
    parser.add_argument(
        "--output",
        default="ontology/building.ttl",
        help="Output Turtle file.",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)

    data = json.loads(input_path.read_text(encoding="utf-8"))

    builder = BrickBuilder()
    graph = builder.build(data)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    graph.serialize(destination=str(output_path), format="turtle")

    print(f"Wrote {output_path}")
    print(f"Triples: {len(graph)}")
    print(f"Unique raw SCADA points: {len(builder.point_registry)}")


if __name__ == "__main__":
    main()