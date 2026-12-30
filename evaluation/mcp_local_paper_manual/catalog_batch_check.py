"""Metadata-only check across independently reviewed L1 candidate catalogs.

No grant/plan creation, query federation, database, source artifact reads.
Each supplied catalog must already have independently verified metadata.
"""
def inspect_batch_set(batches):
    deployments, catalog_ids, identities, artifacts = set(), set(), {}, {}
    report = []
    for deployment, catalog in batches:
        if deployment in deployments or catalog.id in catalog_ids:
            raise ValueError("Distinct independent deployment and catalog required")
        deployments.add(deployment)
        catalog_ids.add(catalog.id)
        sources = {}
        for row in catalog.entries.values():
            previous = sources.setdefault(row.source_key, row.artifact_sha)
            if previous != row.artifact_sha:
                raise ValueError("Competing source editions inside catalog")
        for source, edition in sources.items():
            if source in identities:
                raise ValueError("Overlapping source identity or competing edition across catalogs")
            if edition in artifacts:
                raise ValueError("Duplicate artifact bytes across catalogs")
            identities[source] = edition
            artifacts[edition] = source
        report.append({"deployment":deployment,"catalog_sha256":catalog.sha,
                       "source_count":len(sources),"excerpt_count":len(catalog.entries)})
    if not report:
        raise ValueError("No independent catalog supplied")
    return {"status":"METADATA_SCOPE_ONLY","separate_deployments_required":True,
            "unified_search_supported":False,"release_authority":False,
            "total_sources":len(identities),"total_excerpts":sum(x["excerpt_count"] for x in report),
            "batches":report}
