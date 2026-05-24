CREATE CONSTRAINT n10s_unique_uri IF NOT EXISTS
FOR (r:Resource)
REQUIRE r.uri IS UNIQUE;

CALL n10s.graphconfig.init({
  handleVocabUris: "SHORTEN",
  handleRDFTypes: "LABELS_AND_NODES",
  keepLangTag: false
});

CALL n10s.rdf.import.fetch(
  "file:///var/lib/neo4j/import/building.ttl",
  "Turtle"
);