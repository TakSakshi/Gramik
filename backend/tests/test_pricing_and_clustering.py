from app.models import Cluster, ClusterChangeLog, ClusterMember, PriceCurrent, PriceHistory, PriceRun
from app.services.clustering_service import recalculate_clusters
from app.services.price_simulator import run_price_ingestion


def test_price_ingestion_and_history_preservation(db, seeded_core):
    """Tests #1 & #3: Price ingestion creates PriceRun, updates PriceCurrent, and preserves PriceHistory."""
    dap = seeded_core["dap"]
    l_lko = seeded_core["locations"][0]

    res1 = run_price_ingestion(
        db,
        trigger_alerts=False,
        price_overrides={(dap.id, l_lko.id): 1390.00},
    )
    assert res1["status"] == "COMPLETED"
    assert res1["rows_in"] == 5
    assert res1["rows_changed"] == 1

    res2 = run_price_ingestion(
        db,
        trigger_alerts=False,
        price_overrides={(dap.id, l_lko.id): 1410.00},
    )
    assert res2["rows_changed"] == 1

    history = (
        db.query(PriceHistory)
        .filter(PriceHistory.sku_id == dap.id, PriceHistory.location_id == l_lko.id)
        .order_by(PriceHistory.id.asc())
        .all()
    )
    assert len(history) == 2
    assert float(history[0].previous_price) == 1340.0
    assert float(history[0].price) == 1390.0
    assert float(history[1].previous_price) == 1390.0
    assert float(history[1].price) == 1410.0

    current = (
        db.query(PriceCurrent)
        .filter(PriceCurrent.sku_id == dap.id, PriceCurrent.location_id == l_lko.id)
        .first()
    )
    assert float(current.price) == 1410.0


def test_duplicate_price_run_prevention(db, seeded_core):
    """Test #2: Processing the same PriceRun ID twice skips duplicate PriceHistory writes."""
    res1 = run_price_ingestion(db, trigger_alerts=False, price_overrides={})
    run_id = res1["run_id"]
    count_before = db.query(PriceHistory).filter(PriceHistory.run_id == run_id).count()

    res_dup = run_price_ingestion(db, trigger_alerts=False, existing_run_id=run_id)
    count_after = db.query(PriceHistory).filter(PriceHistory.run_id == run_id).count()

    assert res_dup["status"] == "SKIPPED_DUPLICATE"
    assert count_before == count_after == 5


def test_kmeans_clustering_and_small_group_fallback(db, seeded_core):
    """Tests #4 & #5: Comparable SKU K-Means clustering + small group fallback without mixing unrelated SKUs."""
    run = PriceRun(status="COMPLETED", rows_in=5, rows_changed=0)
    db.add(run)
    db.flush()

    summary = recalculate_clusters(db, run_id=run.id, k_override=2)
    db.commit()

    dap = seeded_core["dap"]
    urea = seeded_core["urea"]

    dap_clusters = (
        db.query(Cluster)
        .filter(Cluster.sku_id == dap.id, Cluster.is_active.is_(True))
        .order_by(Cluster.avg_price.asc())
        .all()
    )
    urea_clusters = (
        db.query(Cluster)
        .filter(Cluster.sku_id == urea.id, Cluster.is_active.is_(True))
        .all()
    )

    assert len(dap_clusters) == 2
    assert dap_clusters[0].method == "kmeans_k2"
    assert float(dap_clusters[0].max_price) < float(dap_clusters[1].min_price)
    assert "DAP 50kg" in dap_clusters[0].label

    # Small group (1 location for Urea) uses documented fallback
    assert len(urea_clusters) == 1
    assert urea_clusters[0].method == "single_group_fallback"
    assert summary["clusters_active"] == 3


def test_cluster_membership_changes_and_change_logging(db, seeded_core):
    """Tests #6 & #7: Moving a dark store price into the upper tier logs MEMBER_MOVED & RANGE_CHANGED."""
    dap = seeded_core["dap"]
    l_lko = seeded_core["locations"][0]

    # Run 1: establish initial clusters (LKO & BBK in low cluster, STP & KNP in high cluster)
    run_price_ingestion(db, trigger_alerts=False, price_overrides={})
    low_before = (
        db.query(ClusterMember)
        .filter(ClusterMember.sku_id == dap.id, ClusterMember.location_id == l_lko.id)
        .first()
    )
    old_cluster_id = low_before.cluster_id

    # Run 2: spike Lucknow price from 1340 to 1430 so it moves to the high price cluster
    res2 = run_price_ingestion(
        db,
        trigger_alerts=False,
        price_overrides={(dap.id, l_lko.id): 1430.00},
    )

    low_after = (
        db.query(ClusterMember)
        .filter(ClusterMember.sku_id == dap.id, ClusterMember.location_id == l_lko.id)
        .first()
    )
    assert low_after.cluster_id != old_cluster_id

    logs = (
        db.query(ClusterChangeLog)
        .filter(ClusterChangeLog.run_id == res2["run_id"])
        .all()
    )
    change_types = {l.change_type for l in logs}
    assert "MEMBER_MOVED" in change_types
    assert "RANGE_CHANGED" in change_types
