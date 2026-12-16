from neo4j import AsyncSession

INIT_CYPHER_CONSTRAINTS = [
    "DROP CONSTRAINT dev_email IF EXISTS;",
    "CREATE CONSTRAINT dev_email_org IF NOT EXISTS FOR (d:Developer) REQUIRE (d.org_id, d.email) IS UNIQUE;",
    "DROP CONSTRAINT repo_fullname IF EXISTS;",
    "CREATE CONSTRAINT repo_fullname_org IF NOT EXISTS FOR (r:Repository) REQUIRE (r.org_id, r.full_name) IS UNIQUE;",
    "DROP CONSTRAINT service_name IF EXISTS;",
    "CREATE CONSTRAINT service_name_org IF NOT EXISTS FOR (s:Microservice) REQUIRE (s.org_id, s.name) IS UNIQUE;",
    "CREATE CONSTRAINT pr_id IF NOT EXISTS FOR (pr:PullRequest) REQUIRE pr.pr_id IS UNIQUE;",
    "CREATE CONSTRAINT issue_id IF NOT EXISTS FOR (i:Issue) REQUIRE i.issue_id IS UNIQUE;",
    "CREATE CONSTRAINT deployment_id IF NOT EXISTS FOR (dep:Deployment) REQUIRE dep.deployment_id IS UNIQUE;",
    "CREATE CONSTRAINT incident_id IF NOT EXISTS FOR (inc:Incident) REQUIRE inc.incident_id IS UNIQUE;",
    "DROP CONSTRAINT team_name IF EXISTS;",
    "CREATE CONSTRAINT team_name_org IF NOT EXISTS FOR (t:Team) REQUIRE (t.org_id, t.name) IS UNIQUE;",
]


async def init_neo4j_schema(session: AsyncSession):
    """
    Initializes Neo4j database schema constraints and indexes for high-speed O(1) lookups.
    """
    for query in INIT_CYPHER_CONSTRAINTS:
        try:
            await session.run(query)
        except Exception as e:
            print(f"Warning: Failed to execute schema constraint query '{query}': {e}")
