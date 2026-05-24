from __future__ import annotations

from neo4j import GraphDatabase


class Neo4jGraphStore:
    def __init__(self, uri: str, username: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(username, password))

    def close(self):
        self.driver.close()

    def query(self, cypher: str, params: dict | None = None):
        with self.driver.session() as session:
            result = session.run(cypher, params or {})
            return [record.data() for record in result]

    def get_zone_points(self, zone_id: str):
        cypher = """
        MATCH (zone:Resource)
        WHERE zone.uri CONTAINS $zone_id
        OPTIONAL MATCH (zone)-[r]->(p:Resource)
        WHERE type(r) ENDS WITH "hasPoint"
        RETURN
          zone.uri AS zone_uri,
          collect({
            uri: p.uri,
            labels: labels(p),
            rawTag: p.ns0__rawTag,
            role: p.ns0__role,
            unit: p.ns0__unit
          }) AS points
        """
        return self.query(cypher, {"zone_id": zone_id})

    def get_feeding_ahu(self, zone_id: str):
        cypher = """
        MATCH (ahu:Resource)-[r]->(zone:Resource)
        WHERE type(r) ENDS WITH "feeds"
          AND zone.uri CONTAINS $zone_id
        RETURN ahu.uri AS ahu_uri, zone.uri AS zone_uri
        """
        return self.query(cypher, {"zone_id": zone_id})

    def get_ahu_context(self, ahu_id: str = "AHU_LB101"):
        cypher = """
        MATCH (ahu:Resource)
        WHERE ahu.uri CONTAINS $ahu_id
        OPTIONAL MATCH (ahu)-[partRel]->(part:Resource)
        WHERE type(partRel) ENDS WITH "hasPart"
        OPTIONAL MATCH (part)-[pointRel]->(p:Resource)
        WHERE type(pointRel) ENDS WITH "hasPoint"
        RETURN
          ahu.uri AS ahu,
          collect(DISTINCT {
            equipment: part.uri,
            point: p.uri,
            role: p.ns0__role,
            rawTag: p.ns0__rawTag,
            labels: labels(p)
          }) AS equipment_points
        """
        return self.query(cypher, {"ahu_id": ahu_id})

    def get_relevant_raw_tags_for_room(self, zone_id: str):
        zone_rows = self.get_zone_points(zone_id)
        ahu_rows = self.get_feeding_ahu(zone_id)

        raw_tags = []

        for row in zone_rows:
            for p in row.get("points", []):
                if p.get("rawTag"):
                    raw_tags.append(p["rawTag"])

        for ahu_row in ahu_rows:
            ahu_uri = ahu_row["ahu_uri"]
            ahu_id = ahu_uri.split("#")[-1]
            for ctx in self.get_ahu_context(ahu_id):
                for p in ctx.get("equipment_points", []):
                    if p.get("rawTag"):
                        raw_tags.append(p["rawTag"])

        return sorted(set(raw_tags))