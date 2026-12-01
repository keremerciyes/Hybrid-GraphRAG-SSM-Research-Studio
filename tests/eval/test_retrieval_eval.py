"""Phase 2 gated retrieval & extractive pruner evaluation suite (30-question SSM gold set)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ssm_studio.core.config import Settings
from ssm_studio.core.contracts.common import ModelProfileName
from ssm_studio.core.contracts.documents import (
    ChunkDraft,
    ChunkType,
    DocumentSource,
    DocumentUpsert,
    EmbeddedChunk,
)
from ssm_studio.core.contracts.kg import (
    KGEdgeInsert,
    KGEntityDraft,
    KGEntityType,
    KGEntityUpsert,
    KGRelationType,
)
from ssm_studio.core.contracts.retrieval import RetrievalQuery
from ssm_studio.core.logs import get_logger
from ssm_studio.graphrag.bundle import assign_citations
from ssm_studio.graphrag.pruner import ContextPruner
from ssm_studio.graphrag.retriever import HybridGraphRetriever
from ssm_studio.ingestion.hashing import sha256_text
from ssm_studio.ingestion.kg.resolver import normalize_entity_name
from ssm_studio.llm.gateway import ModelGateway
from ssm_studio.llm.prompts.builder import PromptBuilder
from ssm_studio.llm.tokens import CalibratedTokenCounter
from tests.fakes.embedder import ConceptSemanticEmbedder
from tests.fakes.llm import ScriptedChatProvider
from tests.fakes.store import InMemoryGraphStore

# Recorded Phase 2 thresholds (never lower silently; update walkthrough if changed)
MIN_RECALL_AT_10 = 0.85
MIN_MRR = 0.60
MIN_TOKEN_REDUCTION = 0.50
MIN_GOLD_CITATION_RETENTION = 0.90

_GOLD_DATASET_PATH = (
    Path(__file__).resolve().parents[2] / "evals" / "datasets" / "retrieval_gold.jsonl"
)

_FILLER_TAIL = (
    " Empirical benchmarks report wall-clock runtime, throughput, and validation loss curves "
    "across standard training epochs, batch sizes, and random seeds on accelerator clusters, "
    "alongside checkpointing intervals, optimizer schedules, and precision comparisons. "
    "Additional hardware profiling logs memory bandwidth utilization, kernel launch latency, "
    "activation recomputation overhead, tensor layout padding ratios, and distributed data "
    "parallel communication timings across multi-node training clusters and evaluation splits. "
    "Supplementary hyperparameter tables list learning rate warmup steps, cosine decay floors, "
    "weight decay coefficients, dropout rates, and gradient clipping thresholds per dataset."
)


@dataclass(frozen=True)
class _GoldQuestion:
    qid: str
    category: str
    query: str
    target_entities: tuple[str, ...]
    gold_chunk_keys: tuple[str, ...]


@dataclass(frozen=True)
class _ModeSpec:
    enable_vector: bool
    enable_fts: bool
    enable_graph: bool


async def _build_eval_corpus() -> tuple[
    InMemoryGraphStore, ConceptSemanticEmbedder, dict[str, str]
]:
    store = InMemoryGraphStore()
    embedder = ConceptSemanticEmbedder(dimensions=768)
    await store.ensure_embedding_space(embedder.fingerprint)

    papers = {
        "hippo": "HiPPO (Gu et al., 2020)",
        "s4": "S4 (Gu et al., 2022)",
        "s5": "S5 (Smith et al., 2023)",
        "h3": "H3 (Fu et al., 2023)",
        "mamba": "Mamba (Gu & Dao, 2023)",
        "mamba2": "Mamba-2 (Dao & Gu, 2024)",
    }
    doc_ids: dict[str, str] = {}
    for key, title in papers.items():
        rec, _ = await store.upsert_document(
            DocumentUpsert(
                title=title,
                file_hash=sha256_text(f"eval-{key}"),
                source=DocumentSource.LOCAL,
                pipeline_version="v1",
            )
        )
        doc_ids[key] = rec.id

    # 10 core gold chunks + 14 realistic distractor chunks (24 total > top_k=10).
    chunk_specs: list[tuple[str, str, int, str, ChunkType, str]] = [
        (
            "hippo_eq",
            "hippo",
            2,
            "2. HiPPO-LegS Projection",
            ChunkType.EQUATION,
            "HiPPO-LegS projects continuous history onto orthogonal Legendre polynomials.\n"
            "$$\nA_{n,k} = -(2n+1)^{1/2}(2k+1)^{1/2} \\text{ (Legendre measure)} \\tag{1}\n$$\n"
            + _FILLER_TAIL,
        ),
        (
            "hippo_zoh",
            "hippo",
            4,
            "3. Discretization",
            ChunkType.TEXT,
            "Continuous state dynamics convert to discrete recurrences via zero-order hold and "
            "bilinear transform step size Delta_t = softplus(W x_t + b)." + _FILLER_TAIL,
        ),
        (
            "s4_dplr",
            "s4",
            3,
            "3.1 DPLR Parameterization",
            ChunkType.EQUATION,
            "S4 parameterizes state matrices as Diagonal Plus Low-Rank Lambda - P Q^* using the "
            "Woodbury identity and Cauchy kernel in Fourier domain in O(N log N) time."
            + _FILLER_TAIL,
        ),
        (
            "s4_stability",
            "s4",
            5,
            "3.2 Stability Initialization",
            ChunkType.TEXT,
            "Hurwitz stability requires eigenvalue real parts Re(lambda_i) <= -1e-4 during "
            "recurrent parameter initialization to prevent exponential blow-up." + _FILLER_TAIL,
        ),
        (
            "s5_mimo",
            "s5",
            3,
            "2. MIMO Parallel Scan",
            ChunkType.TEXT,
            "S5 replaces SISO convolution with a diagonalized MIMO state space using "
            "Blelloch parallel_scan_op with N=64 and H=256 in subquadratic time." + _FILLER_TAIL,
        ),
        (
            "h3_gating",
            "h3",
            3,
            "3. Multiplicative Gating",
            ChunkType.EQUATION,
            "H3 stacks shift and diagonal SSMs with multiplicative gating "
            "q_t circ (SSM_shift(k_t) * v_t) to solve synthetic induction head associative recall."
            + _FILLER_TAIL,
        ),
        (
            "mamba_selective",
            "mamba",
            4,
            "3.2 Selective S6 Layer",
            ChunkType.TEXT,
            "Mamba introduces input-dependent time-varying selection parameters (Delta, B, C) "
            "with defaults d_state=16 d_conv=4 expand=2 in SelectiveScanBlock for linear-time "
            "filtering." + _FILLER_TAIL,
        ),
        (
            "mamba_hardware",
            "mamba",
            6,
            "3.3 Hardware-Aware Scan",
            ChunkType.TEXT,
            "Hardware-aware SRAM kernel fusion fused_selective_scan_fwd with chunk_size=256 "
            "avoids HBM materialization of expanded recurrent states." + _FILLER_TAIL,
        ),
        (
            "mamba2_ssd",
            "mamba2",
            4,
            "3. State Space Duality",
            ChunkType.EQUATION,
            "State Space Duality links 1-semiseparable matrices and masked attention via "
            "Y = (L circ (Q K^T)) V with headdim=64 on tensor cores." + _FILLER_TAIL,
        ),
        (
            "mamba2_code",
            "mamba2",
            7,
            "5. SSD PyTorch Module",
            ChunkType.CODE,
            "```python\nclass SSDLayer(nn.Module):\n"
            "    def forward(self, x, A_log, dt):\n        return x * dt\n```\n" + _FILLER_TAIL,
        ),
        # 14 distractor chunks across the 6 papers
        (
            "hippo_intro",
            "hippo",
            1,
            "1. Introduction",
            ChunkType.TEXT,
            "Online function approximation summarizes streaming observations across "
            "time-series benchmarks such as permuted MNIST classification." + _FILLER_TAIL,
        ),
        (
            "hippo_appendix",
            "hippo",
            10,
            "A. Proofs and Datasets",
            ChunkType.TEXT,
            "Dataset preprocessing pipelines split character streams and trajectory lengths "
            "for synthetic memorization benchmarks." + _FILLER_TAIL,
        ),
        (
            "s4_intro",
            "s4",
            1,
            "1. Background",
            ChunkType.TEXT,
            "Long-range sequence modeling evaluates convolutional and recurrent perspectives "
            "on Path-X, ListOps, and speech classification tasks." + _FILLER_TAIL,
        ),
        (
            "s4_lra",
            "s4",
            8,
            "4. Experimental Setup",
            ChunkType.TABLE,
            "On Long Range Arena, S4 achieves strong accuracy with AdamW optimizer, "
            "dropout 0.1, and 200 training epochs across six modalities." + _FILLER_TAIL,
        ),
        (
            "s5_intro",
            "s5",
            1,
            "1. Motivation",
            ChunkType.TEXT,
            "State space layers benefit from simplified multi-channel formulations that avoid "
            "custom frequency-domain Cauchy kernel implementations." + _FILLER_TAIL,
        ),
        (
            "s5_eval",
            "s5",
            7,
            "4. Empirical Results",
            ChunkType.TABLE,
            "Across speech commands and Path-X benchmarks, S5 matches deep S4 baselines "
            "while running efficiently on JAX accelerators." + _FILLER_TAIL,
        ),
        (
            "h3_intro",
            "h3",
            1,
            "1. Language Modeling",
            ChunkType.TEXT,
            "Autoregressive language modeling compares hybrid attention and state space layers "
            "on OpenWebText and The Pile pretraining splits." + _FILLER_TAIL,
        ),
        (
            "h3_eval",
            "h3",
            7,
            "4. Perplexity Tables",
            ChunkType.TABLE,
            "Adding two local FlashAttention layers to H3 closes perplexity gaps on "
            "125M to 2.7B parameter transformer baselines." + _FILLER_TAIL,
        ),
        (
            "mamba_intro",
            "mamba",
            1,
            "1. Motivation",
            ChunkType.TEXT,
            "Time-invariant LTI state space models struggle with content-based reasoning "
            "and selective copying on discrete token sequences." + _FILLER_TAIL,
        ),
        (
            "mamba_dna",
            "mamba",
            8,
            "4.2 Genomics & Audio",
            ChunkType.TEXT,
            "On HG38 DNA and YouTubeMix audio modeling, Mamba scales smoothly up to "
            "million-length sequences with steady perplexity gains." + _FILLER_TAIL,
        ),
        (
            "mamba2_intro",
            "mamba2",
            1,
            "1. Overview",
            ChunkType.TEXT,
            "Structured state space models share deep algebraic ties with linear attention "
            "variants through block-matrix factorizations." + _FILLER_TAIL,
        ),
        (
            "mamba2_bench",
            "mamba2",
            9,
            "6. Throughput Benchmarks",
            ChunkType.TABLE,
            "At 2K and 8K context lengths, SSD achieves 2-8x faster training throughput "
            "than FlashAttention-2 and Mamba-1 on A100 GPUs." + _FILLER_TAIL,
        ),
        (
            "mamba2_ablation",
            "mamba2",
            11,
            "7. Head Dimension Ablations",
            ChunkType.TEXT,
            "Larger state expansion factors and multi-head parameter sharing stabilize "
            "large-scale 2.7B language model pretraining runs." + _FILLER_TAIL,
        ),
        (
            "s4_related",
            "s4",
            9,
            "5. Related Work",
            ChunkType.TEXT,
            "Prior recurrent networks, gated CNNs, and linear transformers explore "
            "trade-offs between parallel training and O(1) step decoding." + _FILLER_TAIL,
        ),
    ]

    texts = [spec[5] for spec in chunk_specs]
    vecs = await embedder.embed_documents(texts)
    chunk_ids: dict[str, str] = {}
    for idx, (key, doc_key, page, section, ctype, content) in enumerate(chunk_specs):
        stored = (
            await store.upsert_chunks(
                doc_ids[doc_key],
                [
                    EmbeddedChunk(
                        draft=ChunkDraft(
                            chunk_index=idx,
                            content=content,
                            content_hash=sha256_text(content),
                            page_number=page,
                            section_title=section,
                            chunk_type=ctype,
                            token_count=max(40, len(content) // 4),
                        ),
                        embedding=tuple(vecs[idx]),
                        embedding_model=embedder.fingerprint.model,
                    )
                ],
            )
        )[0]
        chunk_ids[key] = stored.id

    async def _ent(name: str, etype: KGEntityType, aliases: tuple[str, ...] = ()) -> str:
        rec = await store.upsert_entity(
            KGEntityUpsert(
                draft=KGEntityDraft(name=name, entity_type=etype, aliases=aliases),
                normalized_name=normalize_entity_name(name),
            )
        )
        return rec.id

    e_hippo = await _ent("HiPPO-LegS", KGEntityType.EQUATION)
    e_zoh = await _ent("ZOH-Bilinear", KGEntityType.EQUATION)
    e_s4 = await _ent("S4", KGEntityType.ARCHITECTURE)
    e_s4_stab = await _ent("S4-Stability", KGEntityType.HYPERPARAMETER)
    e_s5 = await _ent("S5", KGEntityType.ARCHITECTURE)
    e_bscan = await _ent("BlellochScan", KGEntityType.ALGORITHM)
    e_h3 = await _ent("H3", KGEntityType.ARCHITECTURE)
    e_m1 = await _ent("Mamba", KGEntityType.ARCHITECTURE, aliases=("S6",))
    e_sscan = await _ent("SelectiveScanBlock", KGEntityType.CODE_MODULE)
    e_fused_scan = await _ent("FusedSRAMScan", KGEntityType.ALGORITHM)
    e_m2 = await _ent("Mamba-2", KGEntityType.ARCHITECTURE, aliases=("SSD",))
    e_ssd_layer = await _ent("SSDLayer", KGEntityType.CODE_MODULE)

    mentions = [
        (e_hippo, chunk_ids["hippo_eq"]),
        (e_zoh, chunk_ids["hippo_zoh"]),
        (e_s4, chunk_ids["s4_dplr"]),
        (e_s4_stab, chunk_ids["s4_stability"]),
        (e_s5, chunk_ids["s5_mimo"]),
        (e_bscan, chunk_ids["s5_mimo"]),
        (e_h3, chunk_ids["h3_gating"]),
        (e_m1, chunk_ids["mamba_selective"]),
        (e_fused_scan, chunk_ids["mamba_hardware"]),
        (e_sscan, chunk_ids["mamba_selective"]),
        (e_m2, chunk_ids["mamba2_ssd"]),
        (e_ssd_layer, chunk_ids["mamba2_code"]),
    ]
    for eid, cid in mentions:
        await store.record_entity_mention(entity_id=eid, chunk_id=cid)

    edges = [
        (e_m2, e_m1, KGRelationType.EXTENDS, 0.96, chunk_ids["mamba2_ssd"]),
        (e_m2, e_h3, KGRelationType.REPLACES, 0.88, chunk_ids["mamba2_ssd"]),
        (e_ssd_layer, e_m1, KGRelationType.IMPLEMENTS, 0.95, chunk_ids["mamba2_code"]),
        (e_m1, e_s4, KGRelationType.EXTENDS, 0.94, chunk_ids["mamba_selective"]),
        (e_m1, e_h3, KGRelationType.REPLACES, 0.90, chunk_ids["mamba_selective"]),
        (e_m1, e_fused_scan, KGRelationType.IMPLEMENTS, 0.93, chunk_ids["mamba_hardware"]),
        (e_sscan, e_m1, KGRelationType.IMPLEMENTS, 0.94, chunk_ids["mamba_selective"]),
        (e_s5, e_s4, KGRelationType.EXTENDS, 0.93, chunk_ids["s5_mimo"]),
        (e_bscan, e_s5, KGRelationType.IMPLEMENTS, 0.95, chunk_ids["s5_mimo"]),
        (e_h3, e_s4, KGRelationType.EXTENDS, 0.91, chunk_ids["h3_gating"]),
        (e_s4, e_hippo, KGRelationType.USES_EQUATION, 0.95, chunk_ids["hippo_eq"]),
        (e_s4, e_zoh, KGRelationType.USES_EQUATION, 0.91, chunk_ids["hippo_zoh"]),
        (e_s4, e_s4_stab, KGRelationType.USES_EQUATION, 0.90, chunk_ids["s4_stability"]),
    ]
    for src, tgt, rel, wt, cid in edges:
        await store.upsert_edge(
            KGEdgeInsert(
                source_entity_id=src,
                target_entity_id=tgt,
                relation_type=rel,
                weight=wt,
                source_chunk_id=cid,
                evidence_quote=store.chunks[cid].content[:60],
                extractor_model="eval-fixture",
            )
        )
    return store, embedder, chunk_ids


def _load_gold_questions() -> list[_GoldQuestion]:
    rows: list[_GoldQuestion] = []
    for line in _GOLD_DATASET_PATH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            raw = json.loads(line)
            rows.append(
                _GoldQuestion(
                    qid=str(raw["id"]),
                    category=str(raw["category"]),
                    query=str(raw["query"]),
                    target_entities=tuple(str(t) for t in raw["target_entities"]),
                    gold_chunk_keys=tuple(str(k) for k in raw["gold_chunk_keys"]),
                )
            )
    return rows


async def _evaluate_mode(
    *,
    retriever: HybridGraphRetriever,
    questions: list[_GoldQuestion],
    chunk_ids: dict[str, str],
    mode: _ModeSpec,
) -> tuple[float, float, dict[str, float]]:
    recalls: list[float] = []
    rrs: list[float] = []
    cat_recalls: dict[str, list[float]] = {}

    for q in questions:
        gold_ids = {chunk_ids[k] for k in q.gold_chunk_keys}
        res = await retriever.retrieve(
            RetrievalQuery(
                text=q.query,
                target_entities=q.target_entities,
                enable_vector=mode.enable_vector,
                enable_fts=mode.enable_fts,
                enable_graph=mode.enable_graph,
                max_hops=2,
                top_k=10,
            )
        )
        ranked = [h.chunk_id for h in res.hits[:10]]
        hit = 1.0 if any(cid in gold_ids for cid in ranked) else 0.0
        recalls.append(hit)
        cat_recalls.setdefault(q.category, []).append(hit)

        rr = 0.0
        for rank, cid in enumerate(ranked, start=1):
            if cid in gold_ids:
                rr = 1.0 / rank
                break
        rrs.append(rr)

    mean_recall = sum(recalls) / len(recalls)
    mean_mrr = sum(rrs) / len(rrs)
    cat_means = {k: sum(v) / len(v) for k, v in cat_recalls.items()}
    return mean_recall, mean_mrr, cat_means


async def test_phase2_retrieval_and_pruner_eval_thresholds(test_settings: Settings) -> None:
    logger = get_logger(__name__)
    store, embedder, chunk_ids = await _build_eval_corpus()
    retriever = HybridGraphRetriever(store=store, embedder=embedder)
    questions = _load_gold_questions()
    assert len(questions) == 30

    hyb_recall, hyb_mrr, hyb_cats = await _evaluate_mode(
        retriever=retriever,
        questions=questions,
        chunk_ids=chunk_ids,
        mode=_ModeSpec(enable_vector=True, enable_fts=True, enable_graph=True),
    )
    vec_recall, vec_mrr, _ = await _evaluate_mode(
        retriever=retriever,
        questions=questions,
        chunk_ids=chunk_ids,
        mode=_ModeSpec(enable_vector=True, enable_fts=False, enable_graph=False),
    )
    fts_recall, fts_mrr, _ = await _evaluate_mode(
        retriever=retriever,
        questions=questions,
        chunk_ids=chunk_ids,
        mode=_ModeSpec(enable_vector=False, enable_fts=True, enable_graph=False),
    )
    no_graph_recall, no_graph_mrr, no_graph_cats = await _evaluate_mode(
        retriever=retriever,
        questions=questions,
        chunk_ids=chunk_ids,
        mode=_ModeSpec(enable_vector=True, enable_fts=True, enable_graph=False),
    )

    pruner = ContextPruner(token_counter=CalibratedTokenCounter())
    reductions: list[float] = []
    retentions: list[float] = []
    for q in questions:
        gold_ids = {chunk_ids[k] for k in q.gold_chunk_keys}
        res = await retriever.retrieve(
            RetrievalQuery(text=q.query, target_entities=q.target_entities, max_hops=2, top_k=10)
        )
        bundle = await pruner.prune(q.query, res, max_tokens=400)
        reductions.append(bundle.reduction_ratio)
        retained_ids = {item.citation.chunk_id for item in bundle.items}
        retentions.append(1.0 if (gold_ids & retained_ids) else 0.0)

    mean_reduction = sum(reductions) / len(reductions)
    mean_retention = sum(retentions) / len(retentions)

    logger.info(
        "phase2.eval.metrics",
        hyb_recall=round(hyb_recall, 4),
        hyb_mrr=round(hyb_mrr, 4),
        vec_recall=round(vec_recall, 4),
        vec_mrr=round(vec_mrr, 4),
        fts_recall=round(fts_recall, 4),
        fts_mrr=round(fts_mrr, 4),
        no_graph_recall=round(no_graph_recall, 4),
        no_graph_mrr=round(no_graph_mrr, 4),
        two_hop_graph_on=round(hyb_cats["two_hop_graph"], 4),
        two_hop_graph_off=round(no_graph_cats["two_hop_graph"], 4),
        pruner_token_reduction=round(mean_reduction, 4),
        pruner_gold_retention=round(mean_retention, 4),
    )

    assert hyb_recall >= MIN_RECALL_AT_10
    assert hyb_mrr >= MIN_MRR
    assert hyb_recall >= max(vec_recall, fts_recall)
    assert hyb_mrr >= max(vec_mrr, fts_mrr)
    assert hyb_recall > no_graph_recall
    assert hyb_cats["two_hop_graph"] > no_graph_cats["two_hop_graph"]
    assert mean_reduction >= MIN_TOKEN_REDUCTION
    assert mean_retention >= MIN_GOLD_CITATION_RETENTION

    # Also verify scripted LOCAL_FAST extractive pruner retains gold citation with >=50% reduction
    sample_q = questions[0]
    sample_res = await retriever.retrieve(RetrievalQuery(text=sample_q.query, top_k=10))
    gold_cid = chunk_ids[sample_q.gold_chunk_keys[0]]
    temp_items = assign_citations(sample_res.hits[:10], CalibratedTokenCounter())
    gold_ref = next(item.citation.ref for item in temp_items if item.citation.chunk_id == gold_cid)
    scripted = ScriptedChatProvider(
        [
            json.dumps(
                {
                    "selections": [
                        {
                            "ref": gold_ref,
                            "keep_all": False,
                            "verbatim_spans": [
                                "HiPPO-LegS projects continuous history onto orthogonal "
                                "Legendre polynomials."
                            ],
                        }
                    ]
                }
            )
        ]
    )
    gw = ModelGateway(test_settings.llm, providers={ModelProfileName.LOCAL_FAST: scripted})
    llm_pruner = ContextPruner(
        token_counter=CalibratedTokenCounter(),
        gateway=gw,
        prompt_builder=PromptBuilder(),
    )
    llm_bundle = await llm_pruner.prune(sample_q.query, sample_res, max_tokens=400)
    assert llm_bundle.pruner_profile == ModelProfileName.LOCAL_FAST
    assert llm_bundle.reduction_ratio >= MIN_TOKEN_REDUCTION
    assert gold_cid in {item.citation.chunk_id for item in llm_bundle.items}
