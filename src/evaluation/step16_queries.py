"""Stored-direction Cypher patterns for the approved Step 16 instance questions."""

# Paths retain source-local IDs. The consumer joins endpoint roles through D-16 only.
USE = "(p:Paper)-[:reports*0..1]->(m)-[:usesModel]->(x) WHERE m:Paper OR m:Method"
STUDY = "(p:Paper)-[:reports*0..1]->(m)-[:studiesFeature]->"
DATA = "(p:Paper)-[:usesDataset]->(d:DatasetResource)"
DOC = "(p:DocumentationPage)-[:describesTool|describes|describesModel]->(x)"
INVERSE = "(x)-[:documentedBy]->(p:DocumentationPage)"
TOOLS = dict(
    description=DOC + " WHERE x:Tool",
    inverse=INVERSE + " WHERE x:Tool",
    implementation="(x:Tool)-[:implementedBy]->(r:Repository)",
)
PRODUCT = dict(description=DOC, inverse=INVERSE, catalog="(p:DocumentationPage)-[:catalogs]->(x)")
IDENTIFIER = "(s)-[:hasIdentifier]->(i:Identifier)"
QUERIES = {
    1: dict(
        method="(:Paper)-[:reports]->(:Method)", chain="(:Paper)-[:reports]->(:Method)-[:produces]->(:Finding)"
    ),
    2: dict(use=USE, mention="(:Paper)-[:mentionsModel]->(x)"),
    3: dict(
        implementation="(:Repository)-[:implementsMethod]->(:Method)",
        chain="(:Repository)-[:implementsMethod]->(:Method)<-[:reports]-(:Paper)",
    ),
    4: dict(
        watershed=STUDY + "(:Watershed)", dataset=DATA, unresolved="(:Paper)-[:usesDataset]->(:DatasetMention)"
    ),
    5: TOOLS,
    6: dict(
        repository="(:Repository)-[:usesDataset]->(:DatasetResource)",
        use=DATA,
        citation="(:Paper)-[:referencesDataset]->(:DatasetResource)",
    ),
    7: dict(
        contributor="(:Repository)-[:hasContributor]->(:Person)",
        author="(:Paper)-[:hasAuthor]->(a) WHERE a:Author OR a:Person",
        identifier=IDENTIFIER + " WHERE s:Person OR s:Author",
    ),
    8: {
        r: f"(a)-[:{r}]->(b)"
        for r in ("implementsMethod", "usesModel", "usesDataset", "produces", "implementedBy", "generatedBy")
    },
    9: dict(
        **PRODUCT,
        procedure="(:DocumentationPage)-[:hasProcedure]->(:Procedure)",
        steps="(:DocumentationPage)-[:hasProcedure]->(:Procedure)-[:hasStep]->(:Step)",
    ),
    10: TOOLS,
    11: dict(
        reach=STUDY + "(:RiverReach)",
        identifier=IDENTIFIER + " WHERE s:RiverReach",
        variable="(:Paper)-[:reports*0..1]->(a)-[:mentionsVariable]->(:Variable) WHERE a:Paper OR a:DataDescription",
    ),
    12: dict(generation="(:DatasetResource)-[:generatedBy]->(:Repository)"),
    13: dict(
        test="(p:Paper)-[:reports]->(:Hypothesis)-[:testedBy]->(m) WHERE m:Method OR m:Experiment",
        support="(p:Paper)-[:reports]->(s)-[:supports]->(c:Claim)<-[:reports]-(p) WHERE s <> c AND (s:Finding OR s:Claim)",
    ),
    14: dict(
        **PRODUCT,
        component="(x)-[:hasComponent]->(y)",
        repository="(x)-[:implementedBy]->(:Repository)",
        paper="(x)-[:describedInPaper]->(:Paper)",
        dataset="(:DocumentationPage)-[:referencesDataset]->(:DatasetResource)",
    ),
    16: dict(
        use=USE.replace("(x)", "(x:ProcessBasedModel)"),
        repository="(:ProcessBasedModel)-[:implementedBy]->(:Repository)",
        description=DOC + " WHERE x:ProcessBasedModel",
        inverse=INVERSE + " WHERE x:ProcessBasedModel",
        targets="(x:ProcessBasedModel)",
    ),
    17: dict(
        file="(:Repository)-[:hasFile]->(f) WHERE f:File OR f:RepoFile",
        dependency="(:Repository)-[:dependsOn]->(:Dependency)",
    ),
    18: dict(
        function="(:Repository)-[:describesFunction]->(:Function)",
        algorithm="(:Repository)-[:describesAlgorithm]->(:Algorithm)",
    ),
    19: dict(
        member="(:DatasetResource)-[:isMemberOf]->(:DatasetResource)",
        collection="(:DatasetResource)-[:hasMember]->(:DatasetResource)",
        config="(d:DatasetResource)-[:hasToolConfig]->(:ToolConfiguration) WHERE d.attr_resourceType IN ['ToolResource','Tool']",
        launch="(d:DatasetResource)-[:hasToolConfig]->(:ToolConfiguration)-[:launchesApp]->(:Tool) WHERE d.attr_resourceType IN ['ToolResource','Tool']",
    ),
    20: dict(
        announcement="(p:DocumentationPage)-[:announces]->(x) WHERE p.attr_pageType='release-note' AND p.curationStatus='curated'"
    ),
    21: dict(
        feature="(:DatasetResource)-[:referencesFeature]->(f)",
        geometry="(:DatasetResource)-[:hasSpatialCoverage]->(:SpatialCoverage)",
        use=DATA,
        place="(:Paper)-[:reports*0..1]->(m)-[:studiesPlace]->(:NamedPlace) WHERE m:Paper OR m:Method",
    ),
    22: dict(
        funding="(s)-[:fundedBy]->(t) WHERE s:Paper OR s:DatasetResource",
        agency="(s)-[:fundedBy]->(:Award)-[:fundedBy]->(:Organization) WHERE s:Paper OR s:DatasetResource",
        identifier=IDENTIFIER + " WHERE s:Organization",
    ),
    23: dict(
        applied="(:Method)-[:appliesTo]->(x)",
        algorithm="(x)<-[:appliesTo]-(:Method)-[:usesAlgorithm]->(:Algorithm)",
    ),
    24: dict(
        metric="(:EvaluationMetric)-[:evaluates]->(x)",
        experiment="(:Experiment)-[:reportsMetric]->(:EvaluationMetric)",
        finding="(s)-[:produces]->(:Finding)-[:reportsMetric]->(:EvaluationMetric) WHERE s:Method OR s:Experiment",
    ),
    25: dict(
        parameter="(m)-[:hasParameter]->(:Parameter) WHERE m:ProcessBasedModel OR m:Method OR m:Experiment",
        report="(:Paper)-[:reports]->(m) WHERE m:Method OR m:Experiment",
        model="(m)-[:appliesTo|usesModel]->(:ProcessBasedModel) WHERE m:Method OR m:Paper OR m:Repository OR m:Experiment",
        repository="(:Repository)-[:usesParameter]->(:Parameter)",
    ),
    26: dict(
        software="(:Paper)-[:mentionsTool]->(:Tool)",
        archive="(:Repository)-[:archivedAs]->(:Identifier)",
        identifier=IDENTIFIER + " WHERE s:Repository",
    ),
}

ROOTS = """MATCH (r:Repository) WHERE r.curationStatus='curated'
AND r.attr_repoId IS NOT NULL AND 'github' IN r.sourceFamilies RETURN DISTINCT r.id AS id, r.attr_htmlUrl AS url"""
IDENTITIES = """MATCH (a)-[r:consolidatesTo]->(b) RETURN a.id AS member,b.id AS canonical,r.id AS edge"""
SUPPORT = """MATCH ()-[r]->() WHERE r.id IN $ids
RETURN r.id AS id, r.recordJson AS record, r.supportJson AS supportJson,
r.supportCount AS supportCount, r.supportRoutes AS supportRoutes"""
PROJECTION = """RETURN [n IN nodes(path) | n{.id, details: CASE WHEN n:Tool OR n:Identifier OR n:EvaluationMetric OR n:Parameter OR n:ProcessBasedModel THEN n.recordJson END,.class,.curationStatus,.preferredLabel,
.attr_label,.attr_name,.attr_title,.attr_value,.attr_range,.attr_units,.attr_unit,.attr_calibrationStatus,
.attr_idType,.attr_identifierType,.attr_normalizedValue,.attr_identifierValue,.attr_orcid,.attr_ror,
.attr_comid,.attr_COMID,.attr_path,.attr_fileRole,.attr_pageType,.attr_launchURL,.attr_htmlUrl,
.attr_doi,.attr_version,.attr_resourceType,.attr_geometry,.attr_type,
.attr_east,.attr_north,.attr_eastlimit,.attr_northlimit,.attr_southlimit,.attr_westlimit,.attr_projection}] AS ns,
[e IN relationships(path) | e{.id,.source,.target,.relation,.attr_announcementTargetType,
.attr_pullRequestNumber,.attr_targetUrl}] AS es"""


def query(pattern: str) -> str:
    """Select every eligible path without limiting the population."""
    return "MATCH path = " + pattern + "\n" + PROJECTION
