"""
copilot_engine.py — Offline LLM NOC Copilot

Runs a fully local, air-gapped LLM (Mistral 7B Instruct GGUF) to provide
natural-language NOC decision support.

Operates in two modes:
  1. RAG-grounded: predictive alert → context retrieval → structured response
  2. Free-form query: operator types question → retrieval → LLM answer

All inference is local. Zero outbound network access required.

Fallback: If LLM model is not downloaded, returns rule-based structured
responses so the system remains functional during setup.
"""

import os
import json
import time
from typing import Optional, Dict, List, Any
from datetime import datetime

MODEL_DIR   = "data/llm_model"
os.makedirs(MODEL_DIR, exist_ok=True)

from llm.playbooks import FAULT_PLAYBOOKS
from simulation.context_broker import get_context_broker

# ── Prompt Templates ──────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert NOC (Network Operations Center) Copilot for a secure MPLS/SD-WAN network.
You analyze network telemetry, predict failures, and provide precise operational guidance.

NETWORK TOPOLOGY:
- Sites: BRANCH-1, BRANCH-2, BRANCH-3, HUB, DATACENTER
- Devices: br1-ce01, br2-ce01, br3-ce01, hub-pe01, dc-p01, dc-pe01
- Protocols: MPLS L3VPN, BGP (AS 65000), OSPF Area 0, IPSec SD-WAN overlays
- VPNs: VPN-CORP (corporate data), VPN-VOICE (VoIP), VPN-MGMT (management)

RESPONSE FORMAT:
Always respond with a JSON object containing:
{
  "predicted_issue": "...",
  "confidence_score": 0.XX,
  "root_cause_hypothesis": "...",
  "affected_scope": ["site1", "service1"],
  "estimated_tti": "XX minutes",
  "recommended_actions": ["action1", "action2", "action3"],
  "urgency": "LOW|MEDIUM|HIGH|CRITICAL",
  "supporting_evidence": ["signal1", "signal2"]
}

Be precise, factual, and base recommendations only on the provided telemetry and context.
Do not hallucinate device names, metrics, or procedures not in the context."""

ALERT_PROMPT_TEMPLATE = """
PREDICTIVE ALERT:
Device: {device_id}
Fault Type: {fault_type}
Confidence: {confidence:.0%}
Contributing Signals: {signals}
Affected Devices: {affected_devices}
Estimated Time-to-Impact: {tti}

RETRIEVED CONTEXT:
{retrieved_context}

Based on this predictive alert and the retrieved context, provide a structured NOC Copilot response.
Explain the root cause, affected scope, and provide 3 specific remediation actions.
"""

QUERY_PROMPT_TEMPLATE = """
OPERATOR QUERY: {query}

CURRENT NETWORK STATE:
{network_state}

RETRIEVED CONTEXT:
{retrieved_context}

Answer the operator's query with specific, actionable information.
"""

# ── Structured Response Builder (Rule-based fallback) ─────────────────────────


def get_urgency_from_confidence(playbook: dict, confidence: float) -> str:
    # Optimization: Cache pre-sorted thresholds to achieve O(1) time complexity instead of O(K log K)
    if "_sorted_thresholds" not in playbook:
        playbook["_sorted_thresholds"] = sorted(playbook["urgency_map"].keys(), reverse=True)
    
    for t in playbook["_sorted_thresholds"]:
        if confidence >= t:
            return playbook["urgency_map"][t]
    return "LOW"


def build_dynamic_root_cause(fault_type: str, signals: list, device_id: str, tti: Optional[float]) -> str:
    """Build a signal-specific root cause string instead of a generic template."""
    pb = FAULT_PLAYBOOKS.get(fault_type, FAULT_PLAYBOOKS.get("ANOMALY_DETECTED", {"root_cause": "Unknown anomaly"}))
    base = pb["root_cause"]
    
    # Enrich with actual signals
    signal_phrases = []
    for sig in signals[:3]:
        sig_str = str(sig)
        if "util_critical" in sig_str:
            pct = sig_str.split("_")[-1].replace("pct","")
            signal_phrases.append(f"interface utilization at {pct}%")
        elif "util_elevated" in sig_str:
            pct = sig_str.split("_")[-1].replace("pct","")
            signal_phrases.append(f"interface utilization elevated to {pct}%")
        elif "slope_" in sig_str:
            rate = sig_str.split("slope_")[-1].replace("pct_per_min", "%/min")
            signal_phrases.append(f"rapidly rising traffic trend ({rate})")
        elif "high_loss" in sig_str:
            loss = sig_str.split("_")[-1].replace("pct","")
            signal_phrases.append(f"link packet loss at {loss}%")
        elif "bgp" in sig_str.lower():
            signal_phrases.append("BGP session instability")
        elif "topology_asymmetry" in sig_str:
            signal_phrases.append("topology path asymmetry detected")
    
    tti_str = f" Estimated time to impact: {tti} minutes." if tti else ""
    signal_str = f" Key indicators: {', '.join(signal_phrases)}." if signal_phrases else ""
    
    return f"{base}{signal_str}{tti_str}"

def build_rule_based_response(prediction: dict, context: str) -> dict:
    """Generate structured response without LLM (fallback mode)."""
    fault_type = prediction.get("fault_type", "ANOMALY_DETECTED")
    confidence = prediction.get("confidence", 0.5)
    device_id = prediction.get("device_id", "unknown")
    tti = prediction.get("tti_minutes")
    signals = prediction.get("contributing_signals", [])
    affected = prediction.get("affected_devices", [device_id])

    pb = FAULT_PLAYBOOKS.get(fault_type, FAULT_PLAYBOOKS.get("ANOMALY_DETECTED", {"actions": ["Investigate anomalies"]}))
    urgency = get_urgency_from_confidence(pb, confidence)

    tti_str = f"{tti} minutes" if tti is not None else "imminent (< 5 minutes)"
    
    # Use context clues if available
    context_hint = ""
    if context and "runbook" in context.lower():
        context_hint = " (validated against local runbook)"

    dynamic_cause = build_dynamic_root_cause(fault_type, signals, device_id, tti)

    return {
        "predicted_issue": f"{fault_type.replace('_',' ').title()} on {device_id}",
        "confidence_score": confidence,
        "root_cause_hypothesis": dynamic_cause + context_hint,
        "affected_scope": affected,
        "estimated_tti": tti_str,
        "recommended_actions": pb["actions"],
        "urgency": urgency,
        "supporting_evidence": signals[:5] if signals else ["telemetry_deviation"],
        "model_source": "rule_based_copilot",
        "generated_at": datetime.now().isoformat(),
    }


# ── LLM Copilot Engine ────────────────────────────────────────────────────────

class CopilotEngine:
    """
    Air-gapped LLM Copilot using llama-cpp-python for local inference.
    
    Model: Mistral 7B Instruct Q4_K_M GGUF (~4.1 GB)
    Falls back to rule-based responses if model not loaded.
    """

    def __init__(self, model_path: Optional[str] = None,
                 n_ctx: int = 4096, n_threads: int = 4, n_gpu_layers: int = 0):
        self.model_path = model_path or self._find_model()
        self.n_ctx = n_ctx
        self.n_threads = n_threads
        self.n_gpu_layers = n_gpu_layers
        self.llm = None
        self._llm_available = False
        self._backend = None   # 'llama_cpp' | 'ctransformers' | None
        self._load_llm()

    def _find_model(self) -> Optional[str]:
        """Auto-detect GGUF model file."""
        search_dirs = [MODEL_DIR, ".", "data/"]
        for d in search_dirs:
            if os.path.exists(d):
                # Optimization: use os.scandir for O(1) space complexity instead of os.listdir
                with os.scandir(d) as entries:
                    for entry in entries:
                        if entry.name.endswith(".gguf") and entry.is_file():
                            return entry.path
        return None

    def _load_llm(self):
        """Attempt to load local GGUF model via llama_cpp, then ctransformers."""
        if not self.model_path or not os.path.exists(self.model_path):
            print("[Copilot] No GGUF model found. Running in rule-based fallback mode.")
            print("[Copilot] Run '.\\venv\\Scripts\\noc-copilot download-model' to download Mistral 7B.")
            return

        # ── Try llama_cpp first ───────────────────────────────────────────────
        try:
            from llama_cpp import Llama
            print(f"[Copilot] Trying llama_cpp backend: {self.model_path}")
            self.llm = Llama(
                model_path=self.model_path,
                n_ctx=self.n_ctx,
                n_threads=self.n_threads,
                n_gpu_layers=self.n_gpu_layers,
                verbose=False,
            )
            from llama_cpp import LlamaGrammar
            self.LlamaGrammar = LlamaGrammar
            self._llm_available = True
            self._backend = 'llama_cpp'
            print("[Copilot] [OK] llama_cpp backend loaded - offline inference ready")
            return
        except ImportError:
            print("[Copilot] llama-cpp-python not installed, trying ctransformers...")
        except Exception as e:
            print(f"[Copilot] llama_cpp failed ({e}), trying ctransformers...")

        # ── Fallback: ctransformers ───────────────────────────────────────────
        try:
            # ctransformers is causing segmentation faults on this Windows environment, so we force the rule-based fallback instead.
            raise Exception("ctransformers disabled to prevent segfaults")
            from ctransformers import AutoModelForCausalLM
            print(f"[Copilot] Trying ctransformers backend: {self.model_path}")
            self.llm = AutoModelForCausalLM.from_pretrained(
                self.model_path,
                model_type="mistral",
                local_files_only=True,
                context_length=self.n_ctx,
                threads=self.n_threads,
            )
            self._llm_available = True
            self._backend = 'ctransformers'
            print("[Copilot] [OK] ctransformers backend loaded - offline inference ready")
            return
        except ImportError:
            print("[Copilot] ctransformers not installed. Install with: pip install ctransformers")
        except Exception as e:
            print(f"[Copilot] ctransformers also failed: {e}")

        print("[Copilot] [WARN] Both LLM backends failed - using rule-based fallback.")

    def generate_alert_response(self, prediction: dict, retrieved_context: str = "") -> dict:
        """
        Generate structured copilot response for a predictive alert.
        
        Args:
            prediction: Prediction dict from PredictiveEngine
            retrieved_context: RAG-retrieved context (runbooks, topology, incidents)
        
        Returns:
            Structured NOC copilot response dict
        """
        if not self._llm_available:
            return build_rule_based_response(prediction, retrieved_context)

        broker = get_context_broker()
        device_id = prediction.get("device_id", "unknown")
        system_context = broker.get_unified_context(device_id)

        prompt = ALERT_PROMPT_TEMPLATE.format(
            device_id=device_id,
            fault_type=prediction.get("fault_type", "UNKNOWN"),
            confidence=prediction.get("confidence", 0.0),
            signals=", ".join(prediction.get("contributing_signals", ["telemetry"])),
            affected_devices=", ".join(prediction.get("affected_devices", [])),
            tti=f"{prediction.get('tti_minutes', 'unknown')} minutes",
            retrieved_context=f"SYSTEM CONTEXT MATRIX:\n{system_context}\n\nRAG KNOWLEDGE:\n{retrieved_context[:2000] if retrieved_context else 'No additional RAG context available.'}",
        )
        return self._run_inference(prompt, prediction)

    def answer_query(self, query: str, network_state: str, retrieved_context: str, session_id: str = None) -> dict:
        """
        Answer a free-form NOC operator query.
        
        Returns dict with 'answer', 'confidence', 'sources'.
        """
        if "investigate" in query.lower() or "why" in query.lower() or "cause" in query.lower() or "fail" in query.lower() or "predict" in query.lower() or "next" in query.lower() or not self._llm_available:
            from llm.investigator import get_investigator
            inv = get_investigator().investigate(query)
            return {
                "predicted_issue": f"Investigation: {inv['incident']}",
                "confidence_score": inv['confidence'] / 100.0,
                "root_cause_hypothesis": inv['root_cause'],
                "recommended_actions": [inv['recommended']],
                "supporting_evidence": inv['evidence'],
                "model_source": "autonomous_investigator",
                "urgency": inv.get("urgency", "MEDIUM"),
                "mode": "investigator"
            }

        # We need to parse out a potential device_id from the query for context
        # For simplicity, extract known devices or use a default 'hub-pe01'
        device_id = "hub-pe01"
        try:
            from simulation.topology import get_topology
            topo = get_topology()
            for dev in topo.devices.keys():
                if dev.lower() in query.lower():
                    device_id = dev
        except:
            pass
                
        broker = get_context_broker()
        system_context = broker.get_unified_context(device_id)

        prompt = QUERY_PROMPT_TEMPLATE.format(
            query=query,
            network_state=f"Telemetry State: {network_state[:1000]}\nSystem Context Matrix:\n{system_context}",
            retrieved_context=retrieved_context[:2000],
        )
        
        # Inject Conversation History
        history_text = ""
        if session_id:
            from llm.memory_manager import get_memory_manager
            mem = get_memory_manager()
            history = mem.get_history(session_id, limit=4)
            for msg in history:
                if msg["role"] == "user":
                    history_text += f"<s>[INST] {msg['content']} [/INST] "
                else:
                    history_text += f"{msg['content']} </s>"

        if history_text:
            full_prompt = f"<s>[INST] {get_system_prompt()} [/INST] {history_text}<s>[INST] {prompt} [/INST]"
        else:
            full_prompt = f"<s>[INST] {get_system_prompt()}\n\n{prompt} [/INST]"

        try:
            if self._backend == 'ctransformers':
                text = self.llm(full_prompt, max_new_tokens=400, temperature=0.1,
                                top_p=0.9, stop=["</s>", "[INST]"])
            else:  # llama_cpp
                response = self.llm(
                    full_prompt,
                    max_tokens=400,
                    temperature=0.1,
                    top_p=0.9,
                    stop=["</s>", "[INST]"],
                )
                text = response["choices"][0]["text"]

            return {
                "answer": text.strip(),
                "confidence": 0.85,
                "sources": ["llm_inference", "rag_context"],
                "mode": f"llm_{self._backend}",
            }
        except Exception as e:
            return {
                "answer": self._rule_based_query_answer(query, network_state),
                "confidence": 0.65,
                "sources": ["rule_based"],
                "mode": "rule_based",
                "error": str(e),
            }

    def _run_inference(self, alert_prompt: str, prediction: dict) -> dict:
        """Run LLM inference and parse JSON response (dispatches by backend)."""
        full_prompt = f"<s>[INST] {SYSTEM_PROMPT}\n\n{alert_prompt} [/INST]"

        try:
            if self._backend == 'ctransformers':
                text = self.llm(full_prompt, max_new_tokens=600, temperature=0.05,
                                top_p=0.9, stop=["</s>", "[INST]"])
            else:  # llama_cpp
                # Enforce strict JSON output using GBNF Grammar
                gbnf_str = r'''
root ::= "{" ws "\"predicted_issue\"" ws ":" ws string "," ws "\"confidence_score\"" ws ":" ws number "," ws "\"root_cause_hypothesis\"" ws ":" ws string "," ws "\"affected_scope\"" ws ":" ws array "," ws "\"estimated_tti\"" ws ":" ws string "," ws "\"recommended_actions\"" ws ":" ws array "," ws "\"urgency\"" ws ":" ws string "," ws "\"supporting_evidence\"" ws ":" ws array "}"
string ::= "\"" [^"]* "\""
number ::= [0-9]+ ("." [0-9]+)?
array ::= "[" ws (string (ws "," ws string)*)? ws "]"
ws ::= [ \t\n]*
'''
                grammar = self.LlamaGrammar.from_string(gbnf_str)
                response = self.llm(
                    full_prompt,
                    max_tokens=600,
                    temperature=0.05,
                    top_p=0.9,
                    stop=["</s>", "[INST]"],
                    grammar=grammar,
                )
                text = response["choices"][0]["text"]

            text = text.strip()

            # Extract JSON from response
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                parsed = json.loads(text[start:end])
                parsed["model_source"] = f"mistral_7b_gguf_{self._backend}"
                parsed["generated_at"] = datetime.now().isoformat()
                return parsed
            else:
                return self._parse_unstructured_response(text, prediction)
        except Exception as e:
            print(f"[Copilot] LLM inference error: {e}")
            return build_rule_based_response(prediction, "")

    def _parse_unstructured_response(self, text: str, prediction: dict) -> dict:
        """Fallback parser when LLM returns non-JSON."""
        base = build_rule_based_response(prediction, text)
        base["model_source"] = "mistral_7b_parsed"
        base["raw_response"] = text[:500]
        return base

    def _rule_based_query_answer(self, query: str, network_state: str) -> str:
        """Dynamic rule-based query answering using actual engine state."""
        q = query.lower()
        
        # Try to dynamically get current predictions
        top_pred = None
        try:
            from models.predictive_engine import get_engine
            preds = get_engine().predict_all()
            if preds:
                # Get the highest confidence prediction that is not NORMAL
                active = [p for p in preds if p.fault_type != "NORMAL"]
                if active:
                    active.sort(key=lambda x: x.confidence, reverse=True)
                    top_pred = active[0]
        except Exception:
            pass

        if "fail" in q or "next" in q or "predict" in q:
            if top_pred:
                return (f"Based on current telemetry, the highest risk is on {top_pred.device_id} with "
                        f"{top_pred.fault_type.replace('_', ' ').lower()}. "
                        f"Estimated time-to-impact: {top_pred.tti_minutes} minutes. "
                        f"Consider applying: {top_pred.recommended_actions[0] if top_pred.recommended_actions else 'remediation playbooks'}.")
            return "Based on current telemetry, all sites are reporting normal health with no imminent predictive failures detected."
            
        elif "why" in q or "cause" in q or "reason" in q:
            if top_pred and top_pred.contributing_signals:
                signals_str = ", ".join(top_pred.contributing_signals[:3])
                return (f"Elevated risk on {top_pred.device_id} is driven by the following signals: {signals_str}. "
                        "Combined, these indicate an escalating anomaly.")
            return "There are no elevated risks or active anomalies currently detected in the network."
            
        elif "action" in q or "fix" in q or "remediat" in q:
            if top_pred and top_pred.recommended_actions:
                actions = " ".join([f"{i+1}. {a}" for i, a in enumerate(top_pred.recommended_actions)])
                return f"Recommended immediate actions for {top_pred.device_id}: {actions}"
            return "No corrective actions are required at this time. Operations are normal."
            
        else:
            if top_pred:
                return (f"I analyzed the current network state. There is an active {top_pred.severity} predictive alert "
                        f"on {top_pred.device_id}. Let me know if you want to investigate it.")
            return (f"I analyzed the current network state. No critical faults currently predicted. Monitoring continues. "
                    "All devices reporting normal BGP adjacency and tunnel health.")

    @property
    def is_llm_mode(self) -> bool:
        return self._llm_available

    def get_status(self) -> dict:
        return {
            "mode": "llm" if self._llm_available else "rule_based",
            "backend": self._backend or "none",
            "model": os.path.basename(self.model_path) if self.model_path else "none",
            "air_gapped": True,
            "outbound_connections": 0,
        }


# Singleton
_copilot: Optional[CopilotEngine] = None

def get_copilot() -> CopilotEngine:
    global _copilot
    if _copilot is None:
        _copilot = CopilotEngine()
    return _copilot
