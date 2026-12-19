import logging
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Agent,
    Cluster,
    ClusterChangeLog,
    ClusterMember,
    Location,
    PriceCurrent,
    Product,
    Retailer,
    RetailerCluster,
)
from app.services.config_service import get_config_value

logger = logging.getLogger(__name__)


@dataclass
class CandidateCluster:
    sku_id: int
    method: str
    min_price: float
    max_price: float
    avg_price: float
    silhouette: Optional[float]
    members: List[Tuple[int, int]]  # (sku_id, location_id)
    districts: List[str]
    label: str


def _build_cluster_label(product: Product, districts: List[str], min_p: float, max_p: float) -> str:
    unique_districts = sorted(set(districts))
    if len(unique_districts) <= 2:
        loc_part = "-".join(unique_districts)
    else:
        loc_part = f"{'-'.join(unique_districts[:2])}+{len(unique_districts) - 2}"
    min_str = f"{int(round(min_p))}" if abs(min_p - round(min_p)) < 0.05 else f"{min_p:.2f}"
    max_str = f"{int(round(max_p))}" if abs(max_p - round(max_p)) < 0.05 else f"{max_p:.2f}"
    return f"{product.name} | {loc_part} | Rs. {min_str}-{max_str}"


def _pick_least_loaded_agent(db: Session) -> Optional[int]:
    """Select active agent with fewest active clusters for balanced workload."""
    active_agents = db.query(Agent).filter(Agent.active.is_(True)).order_by(Agent.id.asc()).all()
    if not active_agents:
        return None
    counts = dict(
        db.query(Cluster.agent_id, func.count(Cluster.id))
        .filter(Cluster.is_active.is_(True), Cluster.agent_id.isnot(None))
        .group_by(Cluster.agent_id)
        .all()
    )
    best = min(active_agents, key=lambda a: (counts.get(a.id, 0), a.id))
    return best.id


def _sync_retailer_cluster_subscriptions(db: Session, cluster: Cluster, districts: List[str]) -> None:
    """Link retailers in matching districts to newly created clusters if not already linked."""
    if not districts:
        return
    district_set = set(districts)
    retailers = db.query(Retailer).filter(Retailer.district.in_(district_set)).all()
    if not retailers:
        return
    existing_ids = {
        rc.retailer_id
        for rc in db.query(RetailerCluster).filter(RetailerCluster.cluster_id == cluster.id).all()
    }
    for r in retailers:
        if r.id not in existing_ids:
            # Link retailers in the district to at least their primary product tiers
            db.add(RetailerCluster(retailer_id=r.id, cluster_id=cluster.id))


def _cluster_single_sku_group(
    df_group: pd.DataFrame,
    product: Product,
    default_k: int,
    random_state: int,
) -> List[CandidateCluster]:
    """
    Cluster SKU-location prices for a single comparable SKU group using K-Means.
    Handles small sample sizes and uniform prices with a documented fallback.
    """
    n_samples = len(df_group)
    prices = df_group["price"].astype(float).values
    unique_prices = len(set(round(p, 2) for p in prices))

    # Small-group or zero-variance fallback
    if n_samples < 2 or unique_prices < 2 or default_k < 2:
        min_p = float(np.min(prices))
        max_p = float(np.max(prices))
        avg_p = float(np.mean(prices))
        districts = df_group["district"].tolist()
        members = [(int(row.sku_id), int(row.location_id)) for row in df_group.itertuples()]
        return [
            CandidateCluster(
                sku_id=product.id,
                method="single_group_fallback",
                min_price=round(min_p, 2),
                max_price=round(max_p, 2),
                avg_price=round(avg_p, 2),
                silhouette=None,
                members=members,
                districts=districts,
                label=_build_cluster_label(product, districts, min_p, max_p),
            )
        ]

    effective_k = min(default_k, n_samples, unique_prices)
    if effective_k < 2:
        effective_k = 1

    # Feature engineering: raw price + normalized deviation from SKU reference median price
    ref_price = float(np.median(prices)) or 1.0
    norm_dev = (prices - ref_price) / ref_price
    X = np.column_stack([prices, norm_dev])
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    kmeans = KMeans(n_clusters=effective_k, random_state=random_state, n_init=10)
    raw_labels = kmeans.fit_predict(X_scaled)

    sil: Optional[float] = None
    if 2 <= effective_k <= n_samples - 1:
        try:
            sil = round(float(silhouette_score(X_scaled, raw_labels)), 4)
        except Exception:
            sil = None

    df_work = df_group.copy()
    df_work["raw_cluster"] = raw_labels

    candidates: List[CandidateCluster] = []
    for _, sub in df_work.groupby("raw_cluster"):
        sub_prices = sub["price"].astype(float).values
        min_p = float(np.min(sub_prices))
        max_p = float(np.max(sub_prices))
        avg_p = float(np.mean(sub_prices))
        districts = sub["district"].tolist()
        members = [(int(row.sku_id), int(row.location_id)) for row in sub.itertuples()]
        candidates.append(
            CandidateCluster(
                sku_id=product.id,
                method=f"kmeans_k{effective_k}",
                min_price=round(min_p, 2),
                max_price=round(max_p, 2),
                avg_price=round(avg_p, 2),
                silhouette=sil,
                members=members,
                districts=districts,
                label=_build_cluster_label(product, districts, min_p, max_p),
            )
        )

    # Sort deterministically by avg_price ascending so ordering never depends on KMeans random label ids
    candidates.sort(key=lambda c: (c.avg_price, c.min_price))
    return candidates


def recalculate_clusters(
    db: Session,
    run_id: int,
    k_override: Optional[int] = None,
) -> Dict[str, object]:
    """
    Recompute K-Means price clusters across all current SKU-location prices,
    match new clusters to previous active clusters via member overlap (not raw K-Means IDs),
    update Cluster / ClusterMember / PriceCurrent, and log all ClusterChangeLog events.
    """
    default_k = k_override if k_override is not None else int(
        float(get_config_value(db, "clustering_default_k") or 2)
    )
    random_state = int(float(get_config_value(db, "clustering_random_state") or 42))

    rows = (
        db.query(
            PriceCurrent.id,
            PriceCurrent.sku_id,
            PriceCurrent.location_id,
            PriceCurrent.price,
            PriceCurrent.cluster_id,
            Location.district,
        )
        .join(Location, PriceCurrent.location_id == Location.id)
        .all()
    )

    if not rows:
        return {"clusters_active": 0, "changes_logged": 0}

    df = pd.DataFrame(
        [
            {
                "price_current_id": r.id,
                "sku_id": r.sku_id,
                "location_id": r.location_id,
                "price": float(r.price),
                "old_cluster_id": r.cluster_id,
                "district": r.district,
            }
            for r in rows
        ]
    )

    products_by_id: Dict[int, Product] = {
        p.id: p for p in db.query(Product).all()
    }

    # Map existing active clusters and their current member sets
    old_clusters: List[Cluster] = db.query(Cluster).filter(Cluster.is_active.is_(True)).all()
    old_clusters_by_sku: Dict[int, List[Cluster]] = {}
    old_member_sets: Dict[int, Set[Tuple[int, int]]] = {}
    old_member_to_cluster: Dict[Tuple[int, int], Cluster] = {}

    for oc in old_clusters:
        old_clusters_by_sku.setdefault(oc.sku_id, []).append(oc)
        m_rows = db.query(ClusterMember).filter(ClusterMember.cluster_id == oc.id).all()
        m_set = {(m.sku_id, m.location_id) for m in m_rows}
        old_member_sets[oc.id] = m_set
        for key in m_set:
            old_member_to_cluster[key] = oc

    changes_logged = 0
    active_cluster_count = 0

    for sku_id, df_sku in df.groupby("sku_id"):
        product = products_by_id.get(int(sku_id))
        if not product:
            continue

        candidates = _cluster_single_sku_group(df_sku, product, default_k, random_state)
        sku_old_clusters = old_clusters_by_sku.get(product.id, [])

        # Bipartite overlap matching between sku_old_clusters and candidates
        pairs: List[Tuple[int, float, int, int]] = []
        for oi, oc in enumerate(sku_old_clusters):
            o_set = old_member_sets.get(oc.id, set())
            for ci, cand in enumerate(candidates):
                c_set = set(cand.members)
                overlap = len(o_set & c_set)
                if overlap > 0:
                    price_diff = abs(float(oc.avg_price) - cand.avg_price)
                    pairs.append((overlap, -price_diff, oi, ci))

        # Sort highest overlap first, then closest avg_price
        pairs.sort(reverse=True)
        matched_old: Dict[int, int] = {}
        matched_cand: Dict[int, Cluster] = {}

        for overlap, _, oi, ci in pairs:
            if oi in matched_old or ci in matched_cand:
                continue
            oc = sku_old_clusters[oi]
            matched_old[oi] = ci
            matched_cand[ci] = oc

        # Update matched clusters and create unmatched new clusters
        for ci, cand in enumerate(candidates):
            active_cluster_count += 1
            if ci in matched_cand:
                cluster_obj = matched_cand[ci]
                old_min = float(cluster_obj.min_price)
                old_max = float(cluster_obj.max_price)
                old_label = cluster_obj.label

                cluster_obj.label = cand.label
                cluster_obj.method = cand.method
                cluster_obj.min_price = Decimal(str(cand.min_price))
                cluster_obj.max_price = Decimal(str(cand.max_price))
                cluster_obj.avg_price = Decimal(str(cand.avg_price))
                cluster_obj.member_count = len(cand.members)
                cluster_obj.silhouette_score = cand.silhouette
                cluster_obj.is_active = True
                if cluster_obj.agent_id is None:
                    cluster_obj.agent_id = _pick_least_loaded_agent(db)

                if abs(old_min - cand.min_price) >= 0.01 or abs(old_max - cand.max_price) >= 0.01:
                    db.add(
                        ClusterChangeLog(
                            run_id=run_id,
                            cluster_id=cluster_obj.id,
                            sku_id=product.id,
                            change_type="RANGE_CHANGED",
                            old_value=f"Rs. {old_min:.2f}-{old_max:.2f}",
                            new_value=f"Rs. {cand.min_price:.2f}-{cand.max_price:.2f}",
                            details=f"Cluster price range updated from '{old_label}' to '{cand.label}'",
                        )
                    )
                    changes_logged += 1
            else:
                agent_id = _pick_least_loaded_agent(db)
                stable_key = f"SKU-{product.sku_code}-{uuid.uuid4().hex[:8]}"
                cluster_obj = Cluster(
                    stable_cluster_key=stable_key,
                    label=cand.label,
                    sku_id=product.id,
                    method=cand.method,
                    min_price=Decimal(str(cand.min_price)),
                    max_price=Decimal(str(cand.max_price)),
                    avg_price=Decimal(str(cand.avg_price)),
                    member_count=len(cand.members),
                    silhouette_score=cand.silhouette,
                    agent_id=agent_id,
                    is_active=True,
                )
                db.add(cluster_obj)
                db.flush()

                _sync_retailer_cluster_subscriptions(db, cluster_obj, cand.districts)

                db.add(
                    ClusterChangeLog(
                        run_id=run_id,
                        cluster_id=cluster_obj.id,
                        sku_id=product.id,
                        change_type="CREATED",
                        old_value=None,
                        new_value=cand.label,
                        details=f"New cluster created with {len(cand.members)} locations via {cand.method}",
                    )
                )
                changes_logged += 1

            # Reconcile cluster members and detect MEMBER_MOVED
            db.query(ClusterMember).filter(ClusterMember.cluster_id == cluster_obj.id).delete()
            db.flush()
            for sku_m, loc_m in cand.members:
                prev_cluster = old_member_to_cluster.get((sku_m, loc_m))
                since_run = run_id
                if prev_cluster and prev_cluster.id == cluster_obj.id:
                    since_run = run_id  # keep or update
                elif prev_cluster and prev_cluster.id != cluster_obj.id:
                    db.add(
                        ClusterChangeLog(
                            run_id=run_id,
                            cluster_id=cluster_obj.id,
                            sku_id=sku_m,
                            location_id=loc_m,
                            change_type="MEMBER_MOVED",
                            old_value=prev_cluster.label,
                            new_value=cluster_obj.label,
                            details=f"Location {loc_m} moved from cluster #{prev_cluster.id} to #{cluster_obj.id}",
                        )
                    )
                    changes_logged += 1

                db.add(
                    ClusterMember(
                        cluster_id=cluster_obj.id,
                        sku_id=sku_m,
                        location_id=loc_m,
                        since_run_id=since_run,
                    )
                )
                # Update PriceCurrent.cluster_id
                pc = (
                    db.query(PriceCurrent)
                    .filter(PriceCurrent.sku_id == sku_m, PriceCurrent.location_id == loc_m)
                    .first()
                )
                if pc:
                    pc.cluster_id = cluster_obj.id

        # Deactivate unmatched old clusters
        for oi, oc in enumerate(sku_old_clusters):
            if oi not in matched_old:
                oc.is_active = False
                oc.member_count = 0
                db.query(ClusterMember).filter(ClusterMember.cluster_id == oc.id).delete()
                db.add(
                    ClusterChangeLog(
                        run_id=run_id,
                        cluster_id=oc.id,
                        sku_id=product.id,
                        change_type="REMOVED",
                        old_value=oc.label,
                        new_value=None,
                        details=f"Cluster #{oc.id} retired after price regrouping",
                    )
                )
                changes_logged += 1

    db.flush()
    return {"clusters_active": active_cluster_count, "changes_logged": changes_logged}
