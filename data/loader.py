"""
data/loader.py
Loads jee_pyq_db.json with the exact schema structure:

Top-level: dict keyed by chapter-slug
  {
    "trigonometric-ratio-and-identites": {
      "parent_subject": "Mathematics",
      "name": "chapter-slug",
      "question_dict": {
        "0": {
          "question_id":     "3BKJ6l1wQpkLN7tB",   ← primary key
          "subject":         "mathematics",          ← lowercase
          "chpaterGroup":    "trigonometry",         ← note the typo in source data
          "chapter":         "trigonometric-ratio-and-identites",
          "year":            2004,
          "difficulty":      "medium",               ← lowercase
          "topic":           "addition-and-subtraction-formula",
          "type":            "mcq",                  ← lowercase
          "question":        "...(LaTeX with &lt; escapes)...",
          "options":         [{"identifier":"A","content":"..."}],
          "correct_options": ["D"],
          "explanation":     "...",
          ...
        }
      }
    }
  }

Internal representation normalised to:
  {
    "id":       question_id,
    "question": question text,
    "options":  [{"identifier":"A","content":"..."}, ...],
    "answer":   "D",              ← first element of correct_options
    "explanation": "...",
    "metadata": {
      "subject":    "Mathematics",   ← Title-cased for display
      "chapter":    "trigonometric-ratio-and-identites",
      "chapter_display": "Trigonometric Ratio And Identites",
      "chapterGroup": "trigonometry",
      "topic":      "addition-and-subtraction-formula",
      "topic_display": "Addition And Subtraction Formula",
      "difficulty": "Medium",        ← Title-cased
      "type":       "MCQ",           ← Upper-cased
      "year":       2004,
      "exam":       "jee-main",
    }
  }
"""

import html
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

# ── Paths ─────────────────────────────────────────────────────────────────────
PROJECT_ROOT   = Path(__file__).parent.parent
DATA_DIR = Path(os.environ.get("JEE_DATA_DIR", PROJECT_ROOT))
ENV_DB_PATH = os.environ.get("JEE_DB_PATH")
DEFAULT_DB_PATH = Path(ENV_DB_PATH) if ENV_DB_PATH else DATA_DIR / "jee_pyq_db.json"


def _slug_to_display(slug: str) -> str:
    """Convert 'trigonometric-ratio-and-identites' → 'Trigonometric Ratio And Identites'"""
    return " ".join(word.capitalize() for word in slug.replace("-", " ").split())


def _normalise_question(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert one raw question dict (from question_dict values) into
    the internal normalised format used throughout the app.
    """
    # ── answer ────────────────────────────────────────────────────────────────
    correct_opts = raw.get("correct_options") or []
    answer = correct_opts[0] if correct_opts else (raw.get("answer") or "")

    # ── options ───────────────────────────────────────────────────────────────
    # Already in [{identifier, content}] format — keep as-is.
    options = raw.get("options") or []

    # ── question text: unescape HTML entities (&lt; → <, etc.) ───────────────
    question_text = html.unescape(raw.get("question") or "")
    explanation   = html.unescape(raw.get("explanation") or "")

    # ── normalise metadata values to Title/Upper case for display ─────────────
    subj  = (raw.get("subject") or "").strip()
    subj_display = subj.title()               # "mathematics" → "Mathematics"

    diff  = (raw.get("difficulty") or "medium").strip()
    diff_display = diff.title()               # "medium" → "Medium"

    qtype = (raw.get("type") or "mcq").strip()
    qtype_display = qtype.upper()             # "mcq" → "MCQ"

    chapter     = raw.get("chapter") or ""
    chapterGroup = raw.get("chpaterGroup") or raw.get("chapterGroup") or ""  # handle typo
    topic       = raw.get("topic") or ""
    year        = raw.get("year")
    try:
        year = int(year) if year is not None else None
    except (ValueError, TypeError):
        year = None

    is_image = bool(
        raw.get("isimage")
        or raw.get("isImage")
        or raw.get("is_image")
        or raw.get("hasImage")
        or False
    )

    return {
        "id":          raw["question_id"],
        "question":    question_text,
        "options":     options,
        "answer":      answer,
        "explanation": explanation,
        "metadata": {
            # Raw slugs (used for filtering)
            "subject":         subj_display,
            "chapter":         chapter,
            "chapterGroup":    chapterGroup,
            "topic":           topic,
            # Display-friendly versions
            "chapter_display": _slug_to_display(chapter),
            "topic_display":   _slug_to_display(topic),
            # Other fields
            "difficulty":      diff_display,
            "type":            qtype_display,
            "year":            year,
            "exam":            raw.get("exam") or "",
            "paperTitle":      raw.get("paperTitle") or "",
            "isOutOfSyllabus": raw.get("isOutOfSyllabus", False),
            "isBonus":         raw.get("isBonus", False),
            "isImage":         is_image,
        },
    }


class QuestionLoader:
    """
    Loads jee_pyq_db.json once and exposes fast lookup + filtering.

    Internal store: Dict[question_id → normalised_question_dict]
    """

    def __init__(self, db_path=None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self._db: Dict[str, Dict[str, Any]] = {}          # question_id → question
        self._metadata_index: Dict[str, Set] = defaultdict(set)
        self._load()

    # ── Loading ───────────────────────────────────────────────────────────────

    def _load(self):
        if not self.db_path.exists():
            print(f"[QuestionLoader] WARNING: {self.db_path} not found — using demo data.")
            self._db = self._generate_demo_data()
        else:
            with open(self.db_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self._parse(raw)

        self._build_index()
        print(f"[QuestionLoader] Loaded {len(self._db)} questions.")

    def _parse(self, raw: Any):
        """
        Handle the actual schema:
          dict keyed by chapter-slug → {parent_subject, name, question_dict: {idx: question}}
        Also accepts a flat list of normalised questions (the vector JSON format).
        """
        self._db = {}

        # ── Format A: chapter-slug dict (jee_pyq_db.json) ────────────────────
        if isinstance(raw, dict):
            # Check if it looks like our chapter-keyed format
            # (values have "question_dict" key)
            first_val = next(iter(raw.values()), {})
            if isinstance(first_val, dict) and "question_dict" in first_val:
                for chapter_slug, chapter_data in raw.items():
                    q_dict = chapter_data.get("question_dict") or {}
                    for idx, q_raw in q_dict.items():
                        if not isinstance(q_raw, dict):
                            continue
                        if not q_raw.get("question_id"):
                            continue
                        try:
                            normed = _normalise_question(q_raw)
                            self._db[normed["id"]] = normed
                        except Exception as e:
                            print(f"[QuestionLoader] Skipping question at {chapter_slug}[{idx}]: {e}")
                return

            # Fallback: dict keyed by question_id directly
            for qid, q_raw in raw.items():
                if isinstance(q_raw, dict) and q_raw.get("question_id"):
                    try:
                        normed = _normalise_question(q_raw)
                        self._db[normed["id"]] = normed
                    except Exception as e:
                        print(f"[QuestionLoader] Skipping {qid}: {e}")
            return

        # ── Format B: flat list (vector JSON, already normalised) ─────────────
        if isinstance(raw, list):
            for item in raw:
                if not isinstance(item, dict):
                    continue
                # Already normalised (has "id" key, not "question_id")
                if "id" in item and "question_id" not in item:
                    self._db[item["id"]] = item
                elif item.get("question_id"):
                    try:
                        normed = _normalise_question(item)
                        self._db[normed["id"]] = normed
                    except Exception as e:
                        print(f"[QuestionLoader] Skipping list item: {e}")

    def _build_index(self):
        """Build fast lookup sets for each metadata field."""
        for q in self._db.values():
            m = q.get("metadata", {})
            for field in ["subject", "chapter", "chapterGroup", "topic", "difficulty", "type"]:
                val = m.get(field)
                if val:
                    self._metadata_index[field].add(str(val))
            yr = m.get("year")
            if yr is not None:
                self._metadata_index["year"].add(int(yr))

    # ── Demo Data (fallback when no JSON present) ─────────────────────────────

    def _generate_demo_data(self) -> Dict[str, Dict]:
        """
        Minimal demo with correct JEE hierarchy so dropdowns make sense.
        Subject → chapterGroup → chapter → topic
        """
        import random

        hierarchy = {
            "Mathematics": {
                "algebra": {
                    "complex-numbers-and-quadratic-equations": ["complex-numbers", "quadratic-equations", "roots-of-equations"],
                    "matrices-and-determinants": ["matrix-operations", "determinants", "inverse-of-matrix"],
                    "sequences-and-series": ["ap-gp-hp", "sum-of-series", "special-series"],
                    "permutations-and-combinations": ["fundamental-principle", "permutations", "combinations"],
                    "binomial-theorem": ["general-term", "middle-term", "binomial-coefficients"],
                },
                "calculus": {
                    "limits-continuity-differentiability": ["limits", "continuity", "differentiability"],
                    "differentiation": ["chain-rule", "product-rule", "implicit-differentiation"],
                    "integration": ["indefinite-integration", "definite-integration", "integration-by-parts"],
                    "differential-equations": ["order-and-degree", "variable-separable", "linear-ode"],
                    "application-of-derivatives": ["maxima-minima", "tangents-normals", "rate-of-change"],
                },
                "trigonometry": {
                    "trigonometric-ratio-and-identites": ["addition-and-subtraction-formula", "range-of-trigonometric-functions", "trigonometric-identities"],
                    "trigonometric-equations": ["general-solution", "principal-solution"],
                    "inverse-trigonometric-functions": ["domain-and-range", "properties"],
                    "properties-of-triangles": ["sine-rule", "cosine-rule", "area-of-triangle"],
                },
                "coordinate-geometry": {
                    "straight-lines": ["slope", "angle-between-lines", "distance-from-point"],
                    "circles": ["equation-of-circle", "tangent-to-circle", "chord-of-contact"],
                    "parabola": ["equation-of-parabola", "tangent-and-normal"],
                    "ellipse": ["equation-of-ellipse", "eccentricity"],
                    "hyperbola": ["equation-of-hyperbola", "asymptotes"],
                    "three-dimensional-geometry": ["direction-cosines", "planes", "lines-in-3d"],
                },
                "vectors-and-3d": {
                    "vector-algebra": ["dot-product", "cross-product", "scalar-triple-product"],
                },
                "statistics-and-probability": {
                    "probability": ["classical-probability", "conditional-probability", "bayes-theorem"],
                    "statistics": ["mean-median-mode", "variance-and-sd"],
                },
            },
            "Physics": {
                "mechanics": {
                    "kinematics": ["motion-in-a-straight-line", "projectile-motion", "relative-motion"],
                    "laws-of-motion": ["newtons-laws", "friction", "circular-motion"],
                    "work-energy-power": ["work-energy-theorem", "conservation-of-energy", "power"],
                    "rotational-motion": ["moment-of-inertia", "angular-momentum", "torque"],
                    "gravitation": ["keplers-laws", "gravitational-potential", "satellites"],
                    "simple-harmonic-motion": ["shm-equations", "energy-in-shm", "spring-mass"],
                    "waves": ["wave-equation", "superposition", "doppler-effect"],
                },
                "heat-and-thermodynamics": {
                    "thermodynamics": ["first-law", "second-law", "carnot-engine"],
                    "kinetic-theory-of-gases": ["kinetic-theory", "mean-free-path", "specific-heats"],
                    "heat-transfer": ["conduction", "convection", "radiation"],
                },
                "electrostatics": {
                    "electric-charges-and-fields": ["coulombs-law", "electric-field", "gauss-law"],
                    "electrostatic-potential-and-capacitance": ["potential", "capacitors", "dielectrics"],
                },
                "current-electricity": {
                    "current-electricity": ["ohms-law", "kirchhoffs-laws", "wheatstone-bridge"],
                },
                "magnetism": {
                    "moving-charges-and-magnetism": ["biot-savart", "amperes-law", "lorentz-force"],
                    "electromagnetic-induction": ["faradays-law", "lenz-law", "self-mutual-inductance"],
                    "alternating-current": ["ac-circuits", "resonance", "transformers"],
                },
                "optics": {
                    "ray-optics": ["reflection", "refraction", "lenses-and-mirrors"],
                    "wave-optics": ["interference", "diffraction", "polarisation"],
                },
                "modern-physics": {
                    "dual-nature-of-matter": ["photoelectric-effect", "de-broglie-wavelength"],
                    "atoms-and-nuclei": ["bohr-model", "nuclear-reactions", "radioactivity"],
                    "semiconductors": ["p-n-junction", "transistors", "logic-gates"],
                },
            },
            "Chemistry": {
                "physical-chemistry": {
                    "mole-concept-and-stoichiometry": ["mole-concept", "stoichiometry", "limiting-reagent"],
                    "atomic-structure": ["bohrs-model", "quantum-numbers", "orbitals"],
                    "chemical-bonding": ["ionic-bond", "covalent-bond", "vsepr"],
                    "states-of-matter": ["ideal-gas", "real-gas", "liquids"],
                    "thermodynamics-chemistry": ["enthalpy", "entropy", "gibbs-energy"],
                    "equilibrium": ["chemical-equilibrium", "le-chatelier", "ionic-equilibrium"],
                    "electrochemistry": ["galvanic-cells", "nernst-equation", "electrolysis"],
                    "chemical-kinetics": ["rate-of-reaction", "order-of-reaction", "arrhenius-equation"],
                    "solutions": ["concentration-terms", "colligative-properties", "raoults-law"],
                },
                "organic-chemistry": {
                    "general-organic-chemistry": ["isomerism", "inductive-effect", "resonance"],
                    "hydrocarbons": ["alkanes", "alkenes", "alkynes", "benzene"],
                    "haloalkanes-and-haloarenes": ["nucleophilic-substitution", "elimination"],
                    "alcohols-phenols-ethers": ["reactions-of-alcohols", "phenols"],
                    "aldehydes-ketones-carboxylic-acids": ["nucleophilic-addition", "aldol-condensation"],
                    "amines": ["basicity", "diazonium-salts"],
                    "biomolecules-and-polymers": ["carbohydrates", "proteins", "nucleic-acids"],
                },
                "inorganic-chemistry": {
                    "periodic-table-and-periodicity": ["periodic-trends", "atomic-radius", "ionisation-energy"],
                    "s-block-elements": ["alkali-metals", "alkaline-earth-metals"],
                    "p-block-elements": ["group-13-14", "group-15-16", "group-17-18"],
                    "d-and-f-block-elements": ["transition-elements", "lanthanides-actinides"],
                    "coordination-compounds": ["werner-theory", "vbt", "crystal-field-theory"],
                },
            },
        }

        templates = [
            {
                "question": r"If $\sin\alpha + \sin\beta = -\frac{21}{65}$ and $\cos\alpha + \cos\beta = -\frac{27}{65}$, then $\cos\frac{\alpha-\beta}{2}$ is:",
                "options": [{"identifier":"A","content":r"$\frac{-6}{65}$"}, {"identifier":"B","content":r"$\frac{3}{\sqrt{130}}$"}, {"identifier":"C","content":r"$\frac{6}{65}$"}, {"identifier":"D","content":r"$-\frac{3}{\sqrt{130}}$"}],
                "answer": "D",
                "explanation": r"Squaring and adding the two equations gives $4\cos^2\frac{\alpha-\beta}{2} = \frac{9}{130}$. Since $\frac{\pi}{2} < \frac{\alpha-\beta}{2} < \frac{3\pi}{2}$, cosine is negative, so the answer is $-\frac{3}{\sqrt{130}}$.",
            },
            {
                "question": r"The value of $\int_0^{\pi/2} \sin^2 x\, dx$ is:",
                "options": [{"identifier":"A","content":r"$\frac{\pi}{4}$"}, {"identifier":"B","content":r"$\frac{\pi}{2}$"}, {"identifier":"C","content":r"$1$"}, {"identifier":"D","content":r"$\frac{1}{2}$"}],
                "answer": "A",
                "explanation": r"Using $\sin^2 x = \frac{1-\cos 2x}{2}$, the integral becomes $\frac{\pi}{4}$.",
            },
            {
                "question": r"A body of mass $m$ is moving with velocity $v$. Its kinetic energy is:",
                "options": [{"identifier":"A","content":r"$mv$"}, {"identifier":"B","content":r"$\frac{1}{2}mv^2$"}, {"identifier":"C","content":r"$mv^2$"}, {"identifier":"D","content":r"$\frac{mv^2}{4}$"}],
                "answer": "B",
                "explanation": r"Kinetic energy $KE = \frac{1}{2}mv^2$ by definition.",
            },
            {
                "question": r"The number of moles in 44 g of $\text{CO}_2$ is:",
                "options": [{"identifier":"A","content":r"$0.5$"}, {"identifier":"B","content":r"$1$"}, {"identifier":"C","content":r"$2$"}, {"identifier":"D","content":r"$44$"}],
                "answer": "B",
                "explanation": r"Molar mass of $\text{CO}_2 = 44$ g/mol. So $\frac{44}{44} = 1$ mole.",
            },
        ]

        import random, string
        questions = {}
        years = list(range(2002, 2025))
        difficulties = ["easy", "medium", "hard"]

        id_counter = 0
        for subject, chapter_groups in hierarchy.items():
            for cg_slug, chapters in chapter_groups.items():
                for chap_slug, topics in chapters.items():
                    for topic_slug in topics:
                        for _ in range(random.randint(2, 5)):
                            # Generate a random 16-char alphanumeric ID like the real data
                            qid = "DEMO_" + "".join(random.choices(string.ascii_letters + string.digits, k=11))
                            tmpl = random.choice(templates)
                            diff = random.choice(difficulties)
                            year = random.choice(years)

                            questions[qid] = {
                                "id": qid,
                                "question": tmpl["question"],
                                "options": tmpl["options"],
                                "answer": tmpl["answer"],
                                "explanation": tmpl["explanation"],
                                "metadata": {
                                    "subject":          subject,
                                    "chapter":          chap_slug,
                                    "chapter_display":  _slug_to_display(chap_slug),
                                    "chapterGroup":     cg_slug,
                                    "topic":            topic_slug,
                                    "topic_display":    _slug_to_display(topic_slug),
                                    "difficulty":       diff.title(),
                                    "type":             "MCQ",
                                    "year":             year,
                                    "exam":             "jee-main",
                                    "paperTitle":       f"JEE Main {year}",
                                    "isOutOfSyllabus":  False,
                                    "isBonus":          False,
                                    "isImage":          False,
                                },
                            }
                            id_counter += 1

        return questions

    # ── Public Lookup API ─────────────────────────────────────────────────────

    def get_question(self, question_id: str) -> Optional[Dict[str, Any]]:
        return self._db.get(question_id)

    def get_questions(self, question_ids: List[str]) -> List[Dict[str, Any]]:
        return [self._db[qid] for qid in question_ids if qid in self._db]

    def get_all_questions(self) -> List[Dict[str, Any]]:
        return list(self._db.values())

    def get_all_ids(self) -> List[str]:
        return list(self._db.keys())

    def __len__(self):
        return len(self._db)

    # ── Filter Dropdown Helpers ───────────────────────────────────────────────

    def get_subjects(self) -> List[str]:
        return sorted(self._metadata_index.get("subject", set()))

    def get_chapter_groups(self, subject: Optional[str] = None) -> List[str]:
        """Return chapterGroup slugs (e.g. 'algebra', 'calculus') for a subject."""
        results = set()
        for q in self._db.values():
            m = q["metadata"]
            if subject and m.get("subject") != subject:
                continue
            cg = m.get("chapterGroup")
            if cg:
                results.add(cg)
        return sorted(results)

    def get_chapters(self, subject: Optional[str] = None, chapter_group: Optional[str] = None) -> List[str]:
        """Return chapter slugs, optionally filtered by subject and chapterGroup."""
        results = set()
        for q in self._db.values():
            m = q["metadata"]
            if subject and m.get("subject") != subject:
                continue
            if chapter_group and m.get("chapterGroup") != chapter_group:
                continue
            ch = m.get("chapter")
            if ch:
                results.add(ch)
        return sorted(results)

    def get_topics(self, chapter: Optional[str] = None, subject: Optional[str] = None) -> List[str]:
        results = set()
        for q in self._db.values():
            m = q["metadata"]
            if subject and m.get("subject") != subject:
                continue
            if chapter and m.get("chapter") != chapter:
                continue
            t = m.get("topic")
            if t:
                results.add(t)
        return sorted(results)

    def get_year_range(self):
        years = {y for y in self._metadata_index.get("year", set()) if isinstance(y, int)}
        if not years:
            return 2002, 2024
        return min(years), max(years)

    def get_difficulties(self) -> List[str]:
        """Return display-cased difficulties in logical order."""
        order = ["Easy", "Medium", "Hard"]
        present = self._metadata_index.get("difficulty", set())
        return [d for d in order if d in present] or sorted(present)

    def get_question_types(self) -> List[str]:
        return sorted(self._metadata_index.get("type", {"MCQ", "Integer"}))

    # ── Filtering ─────────────────────────────────────────────────────────────

    def filter_questions(
        self,
        subject:        Optional[str]       = None,
        chapter_group:  Optional[str]       = None,
        chapter:        Optional[str]       = None,
        topic:          Optional[str]       = None,
        year_range:     Optional[tuple]     = None,
        difficulties:   Optional[List[str]] = None,
        types:          Optional[List[str]] = None,
        exclude_ids:    Optional[Set[str]]  = None,
        include_out_of_syllabus: bool       = False,
        is_image:       Optional[bool]     = None,
    ) -> List[Dict[str, Any]]:
        results = []
        for qid, q in self._db.items():
            if exclude_ids and qid in exclude_ids:
                continue
            m = q.get("metadata", {})
            if not include_out_of_syllabus and m.get("isOutOfSyllabus"):
                continue
            if is_image is not None:
                has_image = m.get("isImage")
                if has_image is None:
                    has_image = m.get("isimage")
                if bool(has_image) != bool(is_image):
                    continue
            if subject and m.get("subject") != subject:
                continue
            if chapter_group and m.get("chapterGroup") != chapter_group:
                continue
            if chapter and m.get("chapter") != chapter:
                continue
            if topic and m.get("topic") != topic:
                continue
            if year_range:
                yr = m.get("year")
                if yr is None or not (year_range[0] <= int(yr) <= year_range[1]):
                    continue
            if difficulties:
                if m.get("difficulty") not in difficulties:
                    continue
            if types:
                if m.get("type") not in types:
                    continue
            results.append(q)
        return results