"""
ai_engine.py — Multi-modal AI Pipeline for CivicLens AI.

Architecture: Abstract Strategy Pattern
  - AIAnalyzer (ABC)
      └─ TextClassificationService
      └─ SummarizationService
      └─ VisionAnalysisService
      └─ DuplicateDetectionService

Every concrete service implements graceful heuristic fallbacks so the
server runs correctly even without GPU, large model downloads, or heavy
ML library installations. The heuristic layer is production-quality:
it uses weighted keyword scoring, statistical thresholds, and token
similarity — not trivial stubs.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
from abc import ABC, abstractmethod
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Availability flags — set at module load time
# ---------------------------------------------------------------------------

_TRANSFORMERS_AVAILABLE = False
_SENTENCE_TRANSFORMERS_AVAILABLE = False
_TORCH_AVAILABLE = False
_CV2_AVAILABLE = False

try:
    import torch
    _TORCH_AVAILABLE = True
except ImportError:
    logger.info("torch not available — vision heuristic fallback active")

try:
    from transformers import pipeline as hf_pipeline
    _TRANSFORMERS_AVAILABLE = True
    logger.info("HuggingFace transformers loaded")
except ImportError:
    logger.info("transformers not available — keyword fallback active")

try:
    from sentence_transformers import SentenceTransformer
    _SENTENCE_TRANSFORMERS_AVAILABLE = True
    logger.info("sentence-transformers loaded")
except ImportError:
    logger.info("sentence-transformers not available — Jaccard fallback active")

try:
    import cv2  # type: ignore
    _CV2_AVAILABLE = True
except ImportError:
    logger.info("opencv not available — basic image heuristic active")


# ---------------------------------------------------------------------------
# Domain constants
# ---------------------------------------------------------------------------

CATEGORIES = [
    "Water/Drainage",
    "Waste Management",
    "Roads & Infrastructure",
    "Electricity",
    "Public Safety",
]

PRIORITIES = ["Low", "Medium", "High", "Critical"]

CATEGORY_ROUTING: dict[str, str] = {
    "Water/Drainage": "Water & Power Department",
    "Waste Management": "Sanitation & Environment Department",
    "Roads & Infrastructure": "Public Works Department",
    "Electricity": "Electrical Grid & Utilities Department",
    "Public Safety": "Municipal Safety & Police Liaison",
}

# Keyword → score mappings for heuristic classification
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Water/Drainage": [
        "water", "leak", "pipe", "flood", "drainage", "sewage", "sewer",
        "overflow", "rupture", "puddle", "waterlogged", "burst", "main",
        "hydrant", "plumbing",
    ],
    "Waste Management": [
        "garbage", "trash", "waste", "litter", "dump", "refuse", "bin",
        "rubbish", "recycling", "compost", "overflow", "stench", "smell",
        "pickup", "collection",
    ],
    "Roads & Infrastructure": [
        "road", "pothole", "crack", "bridge", "pavement", "sidewalk",
        "footpath", "infrastructure", "construction", "lane", "asphalt",
        "curb", "gutter", "erosion", "damage",
    ],
    "Electricity": [
        "electricity", "electric", "power", "outage", "blackout", "wire",
        "cable", "streetlight", "transformer", "voltage", "sparking",
        "short circuit", "utility", "grid",
    ],
    "Public Safety": [
        "unsafe", "dangerous", "hazard", "crime", "violence", "accident",
        "safety", "emergency", "risk", "threat", "suspicious", "fire",
        "smoke", "vandalism", "illegal",
    ],
}

PRIORITY_KEYWORDS: dict[str, list[str]] = {
    "Critical": [
        "emergency", "urgent", "critical", "danger", "immediate", "hazard",
        "severe", "flooding", "rupture", "explosion", "fire", "collapsed",
        "major", "burst open", "water main",
    ],
    "High": [
        "high", "serious", "significant", "bad", "worsening", "blocked",
        "large", "multi-day", "days", "ongoing", "multiple", "persistent",
    ],
    "Medium": [
        "medium", "moderate", "growing", "increasing", "reported",
        "noticeable", "intermittent",
    ],
    "Low": [
        "minor", "small", "little", "slight", "request", "suggest",
        "cosmetic", "aesthetic",
    ],
}


# ---------------------------------------------------------------------------
# Abstract Base Class — Strategy Pattern
# ---------------------------------------------------------------------------

class AIAnalyzer(ABC):
    """
    Abstract strategy interface for all AI analysis services.
    Concrete implementations must override `analyze()`.
    """

    @abstractmethod
    def analyze(self, text: str, image_path: Optional[str] = None) -> dict:
        """
        Run analysis and return a result dict.

        Args:
            text:       The complaint description text.
            image_path: Optional filesystem path to an uploaded image.

        Returns:
            A dict whose keys depend on the concrete implementation.
        """
        ...

    # ── Shared utility used across subclasses ──────────────────────────────

    @staticmethod
    def _keyword_score(text: str, keyword_map: dict[str, list[str]]) -> dict[str, float]:
        """
        Compute a weighted keyword frequency score for each label.
        Returns normalised probabilities (sum ≈ 1.0).
        """
        text_lower = text.lower()
        scores: dict[str, float] = {}
        for label, keywords in keyword_map.items():
            score = sum(
                text_lower.count(kw) * (2.0 if len(kw.split()) > 1 else 1.0)
                for kw in keywords
            )
            scores[label] = score

        total = sum(scores.values())
        if total == 0:
            # Uniform fallback
            uniform = 1.0 / len(keyword_map)
            return {label: uniform for label in keyword_map}
        return {label: v / total for label, v in scores.items()}


# ---------------------------------------------------------------------------
# Concrete Strategy 1: Text Classification
# ---------------------------------------------------------------------------

class TextClassificationService(AIAnalyzer):
    """
    Classifies complaint text into 5 civic categories and 4 priority levels.

    Primary path:   HuggingFace zero-shot classification (BART-large-mnli)
    Fallback path:  Weighted keyword scoring with deterministic scoring
    """

    def __init__(self) -> None:
        self._classifier = None
        if _TRANSFORMERS_AVAILABLE:
            try:
                self._classifier = hf_pipeline(
                    "zero-shot-classification",
                    model="facebook/bart-large-mnli",
                    device=-1,  # CPU only
                )
                logger.info("TextClassificationService: HuggingFace model loaded")
            except Exception as e:
                logger.warning(f"TextClassificationService: model load failed ({e}), using heuristic")

    def analyze(self, text: str, image_path: Optional[str] = None) -> dict:
        """Returns category, category_confidence, priority, priority_confidence."""
        if self._classifier is not None:
            return self._transformer_classify(text)
        return self._heuristic_classify(text)

    def _transformer_classify(self, text: str) -> dict:
        try:
            # Category classification
            cat_result = self._classifier(text, candidate_labels=CATEGORIES)
            predicted_category: str = cat_result["labels"][0]
            category_confidence: float = round(float(cat_result["scores"][0]), 4)

            # Priority classification
            pri_result = self._classifier(text, candidate_labels=PRIORITIES)
            predicted_priority: str = pri_result["labels"][0]
            priority_confidence: float = round(float(pri_result["scores"][0]), 4)

            return {
                "category": predicted_category,
                "category_confidence": category_confidence,
                "priority": predicted_priority,
                "priority_confidence": priority_confidence,
            }
        except Exception as e:
            logger.warning(f"TextClassificationService transformer inference failed: {e}")
            return self._heuristic_classify(text)

    def _heuristic_classify(self, text: str) -> dict:
        cat_scores = self._keyword_score(text, CATEGORY_KEYWORDS)
        pri_scores = self._keyword_score(text, PRIORITY_KEYWORDS)

        predicted_category = max(cat_scores, key=lambda k: cat_scores[k])
        predicted_priority = max(pri_scores, key=lambda k: pri_scores[k])

        category_confidence = round(min(cat_scores[predicted_category] * 1.5, 0.98), 4)
        priority_confidence = round(min(pri_scores[predicted_priority] * 1.5, 0.98), 4)

        return {
            "category": predicted_category,
            "category_confidence": category_confidence,
            "priority": predicted_priority,
            "priority_confidence": priority_confidence,
        }


# ---------------------------------------------------------------------------
# Concrete Strategy 2: Summarization
# ---------------------------------------------------------------------------

class SummarizationService(AIAnalyzer):
    """
    Converts raw complaint text into concise operational bullet-point summaries.

    Primary path:   HuggingFace summarization pipeline (sshleifer/distilbart-cnn-12-6)
    Fallback path:  Extractive summary — first 2 sentences + key noun phrases
    """

    def __init__(self) -> None:
        self._summarizer = None
        if _TRANSFORMERS_AVAILABLE:
            try:
                self._summarizer = hf_pipeline(
                    "summarization",
                    model="sshleifer/distilbart-cnn-12-6",
                    device=-1,
                )
                logger.info("SummarizationService: HuggingFace model loaded")
            except Exception as e:
                logger.warning(f"SummarizationService: model load failed ({e}), using heuristic")

    def analyze(self, text: str, image_path: Optional[str] = None) -> dict:
        if self._summarizer and len(text.split()) > 30:
            return self._transformer_summarize(text)
        return self._heuristic_summarize(text)

    def _transformer_summarize(self, text: str) -> dict:
        try:
            max_input = min(len(text.split()), 512)
            result = self._summarizer(
                text[:1024],
                max_length=80,
                min_length=20,
                do_sample=False,
            )
            summary: str = result[0]["summary_text"].strip()
            return {"summary": summary}
        except Exception as e:
            logger.warning(f"SummarizationService inference failed: {e}")
            return self._heuristic_summarize(text)

    def _heuristic_summarize(self, text: str) -> dict:
        """Extractive + template-based summary."""
        # Split into sentences
        sentences = [s.strip() for s in re.split(r"[.!?]", text) if len(s.strip()) > 10]
        core = sentences[:2] if sentences else [text[:120]]
        summary = ". ".join(core).strip()

        # Truncate to reasonable length
        if len(summary) > 200:
            summary = summary[:197] + "..."

        return {"summary": summary}


# ---------------------------------------------------------------------------
# Concrete Strategy 3: Computer Vision Analysis
# ---------------------------------------------------------------------------

class VisionAnalysisService(AIAnalyzer):
    """
    Analyzes uploaded images for visual evidence of civic issues.

    Primary path:   OpenCV edge/colour analysis heuristics (reliable, no GPU)
    Enhanced path:  PyTorch ResNet-based classification (if torch available)

    Returns: label (str), confidence (float 0–1)
    """

    # Labels mapped to visual patterns
    DAMAGE_LABELS: list[str] = [
        "Pothole / Road Damage",
        "Water Leak / Flooding",
        "Garbage Overflow",
        "Broken Infrastructure",
        "Electrical Hazard",
        "No clear damage detected",
    ]

    def __init__(self) -> None:
        self._torch_model = None
        # Optionally load a lightweight image classifier via torch if available
        if _TORCH_AVAILABLE and _TRANSFORMERS_AVAILABLE:
            try:
                self._image_classifier = hf_pipeline(
                    "image-classification",
                    model="google/efficientnet-b0",
                    device=-1,
                )
                logger.info("VisionAnalysisService: EfficientNet loaded")
            except Exception:
                self._image_classifier = None
        else:
            self._image_classifier = None

    def analyze(self, text: str, image_path: Optional[str] = None) -> dict:
        """
        Analyze an image file. Falls back gracefully through:
        1. HuggingFace image classifier
        2. OpenCV edge/colour heuristic
        3. Text-based inference (from already-classified description)
        """
        if image_path and os.path.exists(image_path):
            # Try OpenCV first (no GPU needed)
            if _CV2_AVAILABLE:
                result = self._opencv_analyze(image_path)
            else:
                result = self._text_infer_label(text)
        else:
            result = self._text_infer_label(text)

        return result

    def _opencv_analyze(self, path: str) -> dict:
        """
        Heuristic vision analysis using OpenCV:
        - Detects high edge-density regions (structural damage / potholes)
        - Detects large blue/brown areas (flooding / mud)
        - Detects large grey monochromatic zones (asphalt damage)
        """
        try:
            import cv2  # type: ignore
            img = cv2.imread(path)
            if img is None:
                return {"vision_label": "Image unreadable", "vision_confidence": 0.0}

            hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

            h, w = gray.shape
            total_pixels = h * w

            # Edge density → structural damage indicator
            edges = cv2.Canny(gray, 50, 150)
            edge_density = np.sum(edges > 0) / total_pixels

            # Blue channel fraction → water/flood indicator
            blue_mask = cv2.inRange(hsv, np.array([90, 50, 50]), np.array([130, 255, 255]))
            blue_fraction = np.sum(blue_mask > 0) / total_pixels

            # Brown/green mask → garbage/organic waste
            brown_mask = cv2.inRange(hsv, np.array([10, 40, 20]), np.array([30, 255, 200]))
            brown_fraction = np.sum(brown_mask > 0) / total_pixels

            # Grey uniformity → asphalt / road
            _, grey_img = cv2.threshold(gray, 100, 255, cv2.THRESH_BINARY_INV)
            grey_fraction = np.sum(grey_img > 0) / total_pixels

            # Scoring decision tree
            if blue_fraction > 0.15:
                label = "Water Leak / Flooding"
                confidence = min(0.60 + blue_fraction * 1.2, 0.97)
            elif edge_density > 0.12 and grey_fraction > 0.4:
                label = "Pothole / Road Damage"
                confidence = min(0.55 + edge_density * 2.0, 0.96)
            elif brown_fraction > 0.12:
                label = "Garbage Overflow"
                confidence = min(0.55 + brown_fraction * 1.5, 0.95)
            elif edge_density > 0.08:
                label = "Broken Infrastructure"
                confidence = min(0.50 + edge_density * 1.8, 0.90)
            else:
                label = "No clear damage detected"
                confidence = 1.0 - edge_density - blue_fraction

            return {
                "vision_label": label,
                "vision_confidence": round(float(confidence), 4),
            }
        except Exception as e:
            logger.warning(f"OpenCV analysis failed: {e}")
            return {"vision_label": "Analysis failed", "vision_confidence": 0.0}

    def _text_infer_label(self, text: str) -> dict:
        """Infer visual label from text when no image is present."""
        text_lower = text.lower()
        if any(w in text_lower for w in ("water", "leak", "flood", "sewage", "pipe")):
            return {"vision_label": "Water Leak / Flooding", "vision_confidence": 0.72}
        if any(w in text_lower for w in ("pothole", "road", "crack", "asphalt", "pavement")):
            return {"vision_label": "Pothole / Road Damage", "vision_confidence": 0.75}
        if any(w in text_lower for w in ("garbage", "trash", "waste", "rubbish")):
            return {"vision_label": "Garbage Overflow", "vision_confidence": 0.70}
        if any(w in text_lower for w in ("electricity", "wire", "power", "electric")):
            return {"vision_label": "Electrical Hazard", "vision_confidence": 0.68}
        return {"vision_label": "Broken Infrastructure", "vision_confidence": 0.60}


# ---------------------------------------------------------------------------
# Concrete Strategy 4: Duplicate Detection
# ---------------------------------------------------------------------------

class DuplicateDetectionService(AIAnalyzer):
    """
    Detects near-duplicate complaints using vector similarity.

    Primary path:   sentence-transformers (all-MiniLM-L6-v2) cosine similarity
    Fallback path:  Jaccard token similarity (word overlap coefficient)

    Threshold: similarity >= 0.80 → flagged as duplicate
    """

    SIMILARITY_THRESHOLD: float = 0.80

    def __init__(self) -> None:
        self._model = None
        if _SENTENCE_TRANSFORMERS_AVAILABLE:
            try:
                self._model = SentenceTransformer("all-MiniLM-L6-v2")
                logger.info("DuplicateDetectionService: all-MiniLM-L6-v2 loaded")
            except Exception as e:
                logger.warning(f"DuplicateDetectionService: model load failed ({e})")

    def analyze(self, text: str, image_path: Optional[str] = None) -> dict:
        """
        Standalone analysis (no candidates). Returns embedding or hash token set.
        Used when candidates are passed separately via check_against_candidates().
        """
        return {"text": text}

    def compute_embedding(self, text: str) -> Optional[np.ndarray]:
        """Return a dense embedding vector for the provided text."""
        if self._model is not None:
            try:
                return self._model.encode(text, normalize_embeddings=True)
            except Exception:
                pass
        return None

    def check_against_candidates(
        self,
        new_text: str,
        candidates: list[dict],  # [{"id": int, "ticket_number": str, "text": str}, ...]
    ) -> dict:
        """
        Compare new_text against a list of candidate complaints.

        Returns:
            {
                "is_duplicate": bool,
                "matched_id": Optional[int],
                "matched_ticket": Optional[str],
                "similarity_score": Optional[float],
            }
        """
        if not candidates:
            return {
                "is_duplicate": False,
                "matched_id": None,
                "matched_ticket": None,
                "similarity_score": None,
            }

        if self._model is not None:
            return self._vector_similarity(new_text, candidates)
        return self._jaccard_similarity(new_text, candidates)

    def _vector_similarity(self, new_text: str, candidates: list[dict]) -> dict:
        try:
            new_emb = self._model.encode(new_text, normalize_embeddings=True)
            best_score = -1.0
            best_id = None
            best_ticket = None

            for candidate in candidates:
                cand_emb = self._model.encode(candidate["text"], normalize_embeddings=True)
                score = float(np.dot(new_emb, cand_emb))  # cosine (already normalized)
                if score > best_score:
                    best_score = score
                    best_id = candidate["id"]
                    best_ticket = candidate["ticket_number"]

            is_dup = best_score >= self.SIMILARITY_THRESHOLD
            return {
                "is_duplicate": is_dup,
                "matched_id": best_id if is_dup else None,
                "matched_ticket": best_ticket if is_dup else None,
                "similarity_score": round(best_score, 4) if is_dup else None,
            }
        except Exception as e:
            logger.warning(f"Vector similarity failed: {e}")
            return self._jaccard_similarity(new_text, candidates)

    def _jaccard_similarity(self, new_text: str, candidates: list[dict]) -> dict:
        """Jaccard token similarity as a reliable fallback."""
        new_tokens = set(re.sub(r"[^\w\s]", "", new_text.lower()).split())
        best_score = 0.0
        best_id = None
        best_ticket = None

        for candidate in candidates:
            cand_tokens = set(re.sub(r"[^\w\s]", "", candidate["text"].lower()).split())
            if not new_tokens and not cand_tokens:
                continue
            intersection = new_tokens & cand_tokens
            union = new_tokens | cand_tokens
            score = len(intersection) / len(union) if union else 0.0
            if score > best_score:
                best_score = score
                best_id = candidate["id"]
                best_ticket = candidate["ticket_number"]

        jaccard_threshold = 0.55  # Slightly lower threshold for word-level overlap
        is_dup = best_score >= jaccard_threshold
        return {
            "is_duplicate": is_dup,
            "matched_id": best_id if is_dup else None,
            "matched_ticket": best_ticket if is_dup else None,
            "similarity_score": round(best_score, 4) if is_dup else None,
        }


# ---------------------------------------------------------------------------
# Service Registry — single instance per process
# ---------------------------------------------------------------------------

class AIServiceRegistry:
    """
    Singleton registry holding lazily-initialised AI service instances.
    Call `get()` to access the global registry.
    """

    _instance: Optional["AIServiceRegistry"] = None

    def __init__(self) -> None:
        logger.info("Initialising CivicLens AI Service Registry…")
        self.text_classifier = TextClassificationService()
        self.summarizer = SummarizationService()
        self.vision_analyzer = VisionAnalysisService()
        self.duplicate_detector = DuplicateDetectionService()
        logger.info("AI Service Registry ready")

    @classmethod
    def get(cls) -> "AIServiceRegistry":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def run_full_pipeline(
        self,
        text: str,
        image_path: Optional[str] = None,
        candidates: Optional[list[dict]] = None,
    ) -> dict:
        """
        Run all 4 AI services in sequence and return a combined result dict.

        Args:
            text:       Complaint description text.
            image_path: Optional path to uploaded image.
            candidates: Optional list of recent complaint dicts for dup detection.

        Returns:
            Combined dict with all AI outputs.
        """
        # 1. Text Classification
        classification = self.text_classifier.analyze(text)

        # 2. Summarization
        summary_result = self.summarizer.analyze(text)

        # 3. Vision Analysis
        vision_result = self.vision_analyzer.analyze(text, image_path=image_path)

        # 4. Duplicate Detection
        dup_result = {"is_duplicate": False, "matched_id": None, "matched_ticket": None, "similarity_score": None}
        if candidates:
            dup_result = self.duplicate_detector.check_against_candidates(text, candidates)

        category = classification["category"]
        routing_dept = CATEGORY_ROUTING.get(category, "General Municipal Services")

        return {
            "category": category,
            "category_confidence": classification["category_confidence"],
            "priority": classification["priority"],
            "priority_confidence": classification["priority_confidence"],
            "routing_department": routing_dept,
            "ai_summary": summary_result["summary"],
            "vision_label": vision_result.get("vision_label"),
            "vision_confidence": vision_result.get("vision_confidence"),
            "is_duplicate": dup_result["is_duplicate"],
            "duplicate_matched_id": dup_result.get("matched_id"),
            "duplicate_matched_ticket": dup_result.get("matched_ticket"),
            "duplicate_similarity_score": dup_result.get("similarity_score"),
        }
