"""
rag_pipeline.py — Retrieval-Augmented Generation Pipeline

Local RAG over internal knowledge base using:
  - ChromaDB (local persistent vector store)
  - sentence-transformers (offline embeddings: all-MiniLM-L6-v2)
  - Knowledge base: runbooks, topology docs, past incidents

Zero external network dependency — all models and indexes run locally.
"""

import os
import json
import glob
from typing import List, Tuple, Optional, Dict, Any
from pathlib import Path

KB_DIR     = "llm/knowledge_base"
VECTOR_DIR = "data/vector_db"
os.makedirs(VECTOR_DIR, exist_ok=True)

# ── Embedding Model ───────────────────────────────────────────────────────────

class EmbeddingModel:
    """
    Wraps sentence-transformers for offline embedding generation.
    Falls back to TF-IDF if sentence-transformers unavailable.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model = None
        self._tfidf = None
        self._tfidf_fitted = False
        self._docs: List[str] = []
        self._use_st = self._try_load_st(model_name)

    def _try_load_st(self, model_name: str) -> bool:
        try:
            from sentence_transformers import SentenceTransformer
            cache_dir = "data/embedding_model"
            os.makedirs(cache_dir, exist_ok=True)
            model_path = os.path.join(cache_dir, model_name.replace("/", "_"))
            if os.path.exists(model_path):
                self._model = SentenceTransformer(model_path)
                print(f"[RAG] Sentence-transformer loaded from cache: {model_name}")
                return True
            else:
                # Only download if explicitly in setup mode (pre-airgap)
                if os.environ.get("NOC_SETUP_MODE") == "1":
                    print(f"[RAG] [SETUP] Downloading embedding model {model_name} (one-time pre-airgap)...")
                    self._model = SentenceTransformer(model_name)
                    self._model.save(model_path)
                    print(f"[RAG] Model cached at {model_path} — airgap safe after this.")
                    return True
                else:
                    print(f"[RAG] Embedding model not found at {model_path}")
                    print(f"[RAG] Run with NOC_SETUP_MODE=1 during setup to cache it.")
                    print(f"[RAG] Falling back to TF-IDF (offline-safe, lower quality).")
                    return False
        except ImportError:
            print("[RAG] sentence-transformers not installed — using TF-IDF fallback")
            return False
        except Exception as e:
            print(f"[RAG] Warning loading embeddings: {e} — using TF-IDF fallback")
            return False

    def encode(self, texts: List[str]) -> List[List[float]]:
        if self._use_st and self._model:
            vectors = self._model.encode(texts, convert_to_numpy=True)
            return vectors.tolist()
        else:
            return self._tfidf_encode(texts)

    def _tfidf_encode(self, texts: List[str]) -> List[List[float]]:
        """TF-IDF based fallback encoding."""
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            if not self._tfidf_fitted and self._docs:
                self._tfidf = TfidfVectorizer(max_features=256)
                self._tfidf.fit(self._docs)
                self._tfidf_fitted = True
            if self._tfidf and self._tfidf_fitted:
                return self._tfidf.transform(texts).toarray().tolist()
        except ImportError:
            pass
        # Minimal fallback: character hash
        return [[float(ord(c)) / 128.0 for c in text[:64].ljust(64)] for text in texts]

    def register_corpus(self, docs: List[str]):
        """Register corpus for TF-IDF fitting."""
        self._docs = docs
        self._tfidf_fitted = False


# ── Vector Store ──────────────────────────────────────────────────────────────

class LocalVectorStore:
    """
    ChromaDB-based local vector store.
    Falls back to cosine similarity search over numpy arrays if ChromaDB unavailable.
    """

    def __init__(self, collection_name: str = "noc_knowledge_base"):
        self.collection_name = collection_name
        self._chroma = None
        self._collection = None
        self._fallback_docs: List[dict] = []
        self._fallback_embeddings = None
        self._use_chroma = self._init_chroma()

    def _init_chroma(self) -> bool:
        try:
            import chromadb
            client = chromadb.PersistentClient(path=VECTOR_DIR)
            self._chroma = client
            self._collection = client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            print(f"[RAG] ChromaDB initialized at {VECTOR_DIR}")
            return True
        except ImportError:
            print("[RAG] ChromaDB not installed — using numpy cosine fallback")
            return False
        except Exception as e:
            print(f"[RAG] ChromaDB init warning: {e}")
            return False

    def add_documents(self, documents: List[dict], embeddings: List[List[float]]):
        """
        Add documents to vector store.
        
        documents: List of {"id": str, "text": str, "metadata": dict}
        """
        if self._use_chroma and self._collection:
            ids   = [d["id"] for d in documents]
            texts = [d["text"] for d in documents]
            metas = [d.get("metadata", {}) for d in documents]
            # Add in batches to avoid ChromaDB limits
            batch_size = 100
            for i in range(0, len(ids), batch_size):
                self._collection.upsert(
                    ids=ids[i:i+batch_size],
                    documents=texts[i:i+batch_size],
                    embeddings=embeddings[i:i+batch_size],
                    metadatas=metas[i:i+batch_size],
                )
        else:
            import numpy as np
            self._fallback_docs = documents
            self._fallback_embeddings = np.array(embeddings) if embeddings else None

    def query(self, query_embedding: List[float], n_results: int = 5) -> List[dict]:
        """Return top-N most relevant documents."""
        if self._use_chroma and self._collection:
            try:
                results = self._collection.query(
                    query_embeddings=[query_embedding],
                    n_results=min(n_results, max(1, self._collection.count())),
                )
                docs = []
                for i, (doc, meta, dist) in enumerate(zip(
                    results["documents"][0],
                    results["metadatas"][0],
                    results["distances"][0],
                )):
                    docs.append({
                        "text": doc,
                        "metadata": meta,
                        "score": 1 - dist,  # cosine similarity
                        "rank": i + 1,
                    })
                return docs
            except Exception as e:
                print(f"[RAG] Query warning: {e}")
                return []
        else:
            return self._numpy_query(query_embedding, n_results)

    def _numpy_query(self, query_emb: List[float], n: int) -> List[dict]:
        import numpy as np
        if self._fallback_embeddings is None or len(self._fallback_docs) == 0:
            return []
        q = np.array(query_emb)
        q_norm = q / (np.linalg.norm(q) + 1e-9)
        norms = np.linalg.norm(self._fallback_embeddings, axis=1, keepdims=True)
        E_norm = self._fallback_embeddings / (norms + 1e-9)
        sims = E_norm @ q_norm
        top_idx = np.argsort(-sims)[:n]
        return [{
            "text": self._fallback_docs[i]["text"],
            "metadata": self._fallback_docs[i].get("metadata", {}),
            "score": float(sims[i]),
            "rank": rank + 1,
        } for rank, i in enumerate(top_idx)]

    def count(self) -> int:
        if self._use_chroma and self._collection:
            return self._collection.count()
        return len(self._fallback_docs)


# ── Knowledge Base Loader ─────────────────────────────────────────────────────

class KnowledgeBaseLoader:
    """Loads all local knowledge base documents from the KB directory."""

    def load_all(self) -> List[dict]:
        docs = []
        docs += self._load_runbooks()
        docs += self._load_incidents()
        docs += self._load_topology()
        docs += self._load_protocol_refs()
        print(f"[RAG] Knowledge base loaded: {len(docs)} documents")
        return docs

    def _load_runbooks(self) -> List[dict]:
        docs = []
        rb_dir = os.path.join(KB_DIR, "runbooks")
        for path in glob.glob(f"{rb_dir}/**/*.md", recursive=True) + \
                    glob.glob(f"{rb_dir}/**/*.txt", recursive=True):
            try:
                with open(path, encoding="utf-8") as f:
                    content = f.read()
                name = os.path.basename(path)
                # Chunk long documents
                chunks = self._chunk_text(content, max_chars=600)
                for i, chunk in enumerate(chunks):
                    docs.append({
                        "id": f"runbook_{name}_{i}",
                        "text": chunk,
                        "metadata": {"source": "runbook", "file": name, "chunk": i},
                    })
            except Exception:
                pass
        return docs

    def _load_incidents(self) -> List[dict]:
        docs = []
        inc_dir = os.path.join(KB_DIR, "incidents")
        for path in glob.glob(f"{inc_dir}/**/*.json", recursive=True):
            try:
                with open(path) as f:
                    incident = json.load(f)
                text = (f"INCIDENT: {incident.get('title','')}\n"
                        f"Type: {incident.get('fault_type','')}\n"
                        f"Root Cause: {incident.get('root_cause','')}\n"
                        f"Resolution: {incident.get('resolution','')}\n"
                        f"Duration: {incident.get('duration_minutes','?')} minutes")
                doc_id = incident.get('id')
                if not doc_id:
                    doc_id = os.path.basename(path).replace(".json", "")
                docs.append({
                    "id": f"incident_{doc_id}",
                    "text": text,
                    "metadata": {"source": "incident", "fault_type": incident.get("fault_type","")},
                })
            except Exception:
                pass
        return docs

    def _load_topology(self) -> List[dict]:
        docs = []
        topo_dir = os.path.join(KB_DIR, "topology")
        for path in glob.glob(f"{topo_dir}/**/*.md", recursive=True) + \
                    glob.glob(f"{topo_dir}/**/*.json", recursive=True):
            try:
                with open(path, encoding="utf-8") as f:
                    content = f.read()
                name = os.path.basename(path)
                chunks = self._chunk_text(content, max_chars=500)
                for i, chunk in enumerate(chunks):
                    docs.append({
                        "id": f"topology_{name}_{i}",
                        "text": chunk,
                        "metadata": {"source": "topology", "file": name},
                    })
            except Exception:
                pass
        # Add hardcoded topology summary
        docs.append({
            "id": "topology_summary",
            "text": """NETWORK TOPOLOGY SUMMARY:
Sites: BRANCH-1 (br1-ce01, 10.1.1.0/24), BRANCH-2 (br2-ce01, 10.1.2.0/24), 
       BRANCH-3 (br3-ce01, 10.1.3.0/24), HUB (hub-pe01, 10.10.0.0/24), 
       DATACENTER (dc-p01, dc-pe01, 10.100.0.0/24)
Underlay: MPLS L3VPN, OSPF Area 0, LDP label distribution
Overlay: IPSec SD-WAN tunnels, Branch-to-Hub topology
BGP AS: 65000 (iBGP full mesh via route reflector at hub-pe01)
VPNs: VPN-CORP (65000:100), VPN-VOICE (65000:200), VPN-MGMT (65000:900)
QoS: EF (VoIP/30%), AF41 (Video/25%), AF21 (Business/20%), BE (25%)
Link capacities: Branch-Hub=100Mbps, Hub-DC=1Gbps, DC-internal=10Gbps""",
            "metadata": {"source": "topology", "file": "summary"},
        })
        return docs

    def _load_protocol_refs(self) -> List[dict]:
        """Built-in protocol reference knowledge."""
        refs = [
            {
                "id": "ref_bgp_troubleshoot",
                "text": """BGP TROUBLESHOOTING GUIDE:
Common BGP states: IDLE (no attempt), CONNECT (TCP connecting), ACTIVE (retry), 
OPENSENT, OPENCONFIRM, ESTABLISHED (operational).
Key commands: show bgp summary, show bgp neighbors, debug ip bgp.
BGP NOTIFICATION codes: 1=Header Error, 2=OPEN Error, 3=UPDATE Error, 4=Hold Timer Expired.
Route flapping: apply dampening with 'bgp dampening half-life reuse suppress max-suppress-time'.
Keepalive default: 60s, holdtime: 180s. For faster detection: keepalive 10, holdtime 30.""",
                "metadata": {"source": "protocol_ref", "protocol": "BGP"},
            },
            {
                "id": "ref_mpls_troubleshoot",
                "text": """MPLS TROUBLESHOOTING GUIDE:
Verify LDP sessions: show mpls ldp neighbor, show mpls ldp bindings.
Check label forwarding: show mpls forwarding-table, show mpls ip binding.
RSVP-TE tunnel status: show mpls traffic-eng tunnels brief.
Common issues: LDP session drop (check UDP 646/TCP 646), label space exhaustion,
MTU mismatch (MPLS adds 4-byte label per hop, ensure MTU ≥ 1504 on MPLS links).
P-router CEF: show ip cef detail <prefix>.
VRF routing: show ip route vrf <vrf-name>, show ip bgp vpnv4 vrf <name>.""",
                "metadata": {"source": "protocol_ref", "protocol": "MPLS"},
            },
            {
                "id": "ref_ipsec_troubleshoot",
                "text": """IPSEC/SD-WAN TROUBLESHOOTING:
IKE phase 1 (ISAKMP): show crypto isakmp sa - check QM_IDLE state.
IKE phase 2 (IPSec): show crypto ipsec sa - verify enc/dec packet counters increasing.
Common failures: mismatched proposals, pre-shared key mismatch, NAT-T issues.
MTU/fragmentation: set ip tcp adjust-mss 1350 on tunnel interfaces.
Rekey: default 86400s (24h) for SA lifetime. Monitor with: debug crypto isakmp.
Packet loss: check 'packets dropped' in 'show crypto ipsec sa'. 
If increasing, check underlay congestion or MTU issues first.""",
                "metadata": {"source": "protocol_ref", "protocol": "IPSec"},
            },
            {
                "id": "ref_qos_policy",
                "text": """QOS POLICY REFERENCE:
DSCP values: EF=46 (VoIP, strict priority), AF41=34 (Video, 25% guaranteed),
AF21=18 (Business critical, 20% guaranteed), CS0/BE=0 (best effort, 25%).
Verify queue stats: show policy-map interface <intf>.
Signs of QoS issues: EF queue drops (voice degradation), AF41 drops (video pixelation).
Rate-limiting bulk: apply 'police rate 20000000 bps' on BE class.
DSCP remarking check: verify trust dscp on ingress ports, no remark on transit.
SD-WAN policy: verify controller policy version matches device running config.""",
                "metadata": {"source": "protocol_ref", "protocol": "QoS"},
            },
        ]
        return [{"id": r["id"], "text": r["text"], "metadata": r["metadata"]} for r in refs]

    def _chunk_text(self, text: str, max_chars: int = 600) -> List[str]:
        """Split text into overlapping chunks."""
        if len(text) <= max_chars:
            return [text]
        chunks = []
        words = text.split()
        current, length = [], 0
        for word in words:
            if length + len(word) + 1 > max_chars and current:
                chunks.append(" ".join(current))
                current = current[-20:]  # 20-word overlap
                length = sum(len(w) + 1 for w in current)
            current.append(word)
            length += len(word) + 1
        if current:
            chunks.append(" ".join(current))
        return chunks


# ── RAG Pipeline ──────────────────────────────────────────────────────────────

class RAGPipeline:
    """
    End-to-end RAG pipeline:
    1. Load knowledge base documents
    2. Embed and index into ChromaDB
    3. Retrieve relevant context for each query
    """

    def __init__(self):
        self.embedder = EmbeddingModel()
        self.store = LocalVectorStore()
        self._indexed = False
        self.tfidf = None
        self.tfidf_matrix = None
        self.tfidf_docs = []
        self._auto_index()

    def _auto_index(self):
        """Index knowledge base on startup if not already done."""
        if self.store.count() > 0:
            print(f"[RAG] Vector store loaded ({self.store.count()} docs)")
            self._indexed = True
            return
        self.rebuild_index()

    def rebuild_index(self):
        """(Re)build the vector index from knowledge base documents."""
        print("[RAG] Building knowledge base index...")
        loader = KnowledgeBaseLoader()
        docs = loader.load_all()

        if not docs:
            print("[RAG] Warning: No knowledge base documents found")
            return

        texts = [d["text"] for d in docs]
        self.embedder.register_corpus(texts)

        print(f"[RAG] Embedding {len(docs)} documents...")
        embeddings = self.embedder.encode(texts)
        self.store.add_documents(docs, embeddings)
        
        # Build TF-IDF Lexical Index for Hybrid Search
        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            self.tfidf = TfidfVectorizer(stop_words='english', max_features=1000)
            self.tfidf_matrix = self.tfidf.fit_transform(texts)
            self.tfidf_docs = docs
            print("[RAG] TF-IDF lexical index built.")
        except ImportError:
            print("[RAG] Warning: scikit-learn not installed, lexical search disabled.")
            
        self._indexed = True
        print(f"[RAG] Index built: {self.store.count()} documents")

    def retrieve(self, query: str, n_results: int = 5) -> Tuple[str, List[dict]]:
        """
        Retrieve relevant context for a query.
        
        Returns: (formatted_context_str, raw_results)
        """
        if not self._indexed or self.store.count() == 0:
            return "No context available.", []

        q_emb = self.embedder.encode([query])[0]
        semantic_results = self.store.query(q_emb, n_results=n_results * 2)

        hybrid_results = []
        if self.tfidf and self.tfidf_matrix is not None:
            # Perform Lexical Search
            try:
                import numpy as np
                q_vec = self.tfidf.transform([query])
                cosine_similarities = (self.tfidf_matrix * q_vec.T).toarray().flatten()
                top_lex_idx = np.argsort(-cosine_similarities)[:n_results * 2]
                
                lexical_results = []
                for rank, idx in enumerate(top_lex_idx):
                    if cosine_similarities[idx] > 0.05: # threshold
                        lexical_results.append({
                            "doc_id": self.tfidf_docs[idx]["id"],
                            "text": self.tfidf_docs[idx]["text"],
                            "metadata": self.tfidf_docs[idx]["metadata"],
                            "rank": rank + 1
                        })
                
                # Reciprocal Rank Fusion (RRF)
                rrf_scores = {}
                k = 60 # RRF constant
                
                # Add semantic scores
                for r in semantic_results:
                    doc_id = r.get("metadata", {}).get("id", r["text"][:20]) # pseudo-id if needed
                    rrf_scores[doc_id] = rrf_scores.get(doc_id, 0) + (1.0 / (k + r["rank"]))
                    
                # Add lexical scores
                for r in lexical_results:
                    doc_id = r["doc_id"]
                    rrf_scores[doc_id] = rrf_scores.get(doc_id, 0) + (1.0 / (k + r["rank"]))
                    
                # We need a unified dict to lookup text and metadata
                doc_lookup = {}
                for r in semantic_results: doc_lookup[r.get("metadata", {}).get("id", r["text"][:20])] = r
                for r in lexical_results: doc_lookup[r["doc_id"]] = r
                
                # Sort by RRF score
                sorted_docs = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)[:n_results]
                
                for doc_id in sorted_docs:
                    hybrid_results.append(doc_lookup[doc_id])
                    
            except Exception as e:
                print(f"[RAG] Hybrid search failed: {e}. Falling back to semantic only.")
                hybrid_results = semantic_results[:n_results]
        else:
            hybrid_results = semantic_results[:n_results]

        if not hybrid_results:
            return "No relevant context found.", []

        context_parts = []
        for r in hybrid_results:
            source = r.get("metadata", {}).get("source", "unknown")
            # score might not be present if pulled from lexical only, so default
            score  = r.get("score", 0.99) 
            context_parts.append(
                f"[{source.upper()} | relevance: {score:.2f}]\n{r['text']}"
            )
        return "\n\n---\n\n".join(context_parts), hybrid_results

    def retrieve_for_fault(self, fault_type: str, device_id: str,
                            signals: List[str]) -> str:
        """Build targeted retrieval query for a specific fault."""
        query = (f"Network fault {fault_type.replace('_',' ')} on {device_id}. "
                 f"Signals: {', '.join(signals[:3])}. "
                 f"Troubleshooting runbook remediation steps.")
        context, _ = self.retrieve(query, n_results=4)
        return context
        
    def ingest_incident(self, incident: dict):
        """Dynamically add a resolved incident to the knowledge base memory."""
        import time
        doc_id = f"incident_{incident.get('id', int(time.time()))}"
        text = (f"INCIDENT: {incident.get('title','')}\n"
                f"Type: {incident.get('fault_type','')}\n"
                f"Root Cause: {incident.get('root_cause','')}\n"
                f"Resolution: {incident.get('resolution','')}\n"
                f"Time saved: {incident.get('time_saved','?')}")
        doc = {
            "id": doc_id,
            "text": text,
            "metadata": {"source": "incident", "fault_type": incident.get("fault_type","")}
        }
        emb = self.embedder.encode([text])
        self.store.add_documents([doc], emb)
        print(f"[RAG] Memory updated: Ingested incident {doc_id}")

# Singleton
_rag: Optional[RAGPipeline] = None

def get_rag() -> RAGPipeline:
    global _rag
    if _rag is None:
        _rag = RAGPipeline()
    return _rag


if __name__ == "__main__":
    rag = RAGPipeline()
    print(f"\nVector store size: {rag.store.count()}")
    ctx, results = rag.retrieve("BGP route flap troubleshooting steps", n_results=3)
    print(f"\nTop-3 results for BGP query:\n{ctx[:800]}")
